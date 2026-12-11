import hmac
import os
import secrets
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Literal
from uuid import UUID

import psycopg
from authlib.integrations.base_client.errors import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi import Depends, FastAPI, Header, HTTPException, Path as ApiPath, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.middleware.sessions import SessionMiddleware

import operations
from database import get_db_connection


ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")
APP_ENV = os.getenv("APP_ENV", "production").strip().lower()
SESSION_SECRET = os.getenv("SESSION_SECRET")
if not SESSION_SECRET:
    if APP_ENV == "development":
        SESSION_SECRET = secrets.token_urlsafe(32)
    else:
        raise RuntimeError("SESSION_SECRET must be set outside development.")

app = FastAPI(title="Biashara PWA API", docs_url=None, redoc_url=None)
app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    session_cookie="biashara_session",
    max_age=7 * 24 * 60 * 60,
    same_site="lax",
    https_only=APP_ENV != "development",
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self'; style-src 'self'; "
        "script-src 'self'; connect-src 'self'; object-src 'none'; "
        "base-uri 'self'; frame-ancestors 'none'"
    )
    return response


class APIModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BusinessCreate(APIModel):
    business_name: str = Field(min_length=1, max_length=160)
    business_type: Literal[
        "Grocery", "Hardware", "Electrical", "Cereal", "Retail shop", "Other"
    ]

    @field_validator("business_name")
    @classmethod
    def trim_business_name(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Business name is required.")
        return value


class ProductCreate(APIModel):
    product_name: str = Field(min_length=1, max_length=200)
    buying_price: float = Field(ge=0, allow_inf_nan=False)
    selling_price: float = Field(ge=0, allow_inf_nan=False)
    stock_quantity: float = Field(ge=0, allow_inf_nan=False)
    reorder_level: float = Field(default=5, ge=0, allow_inf_nan=False)

    @field_validator("product_name")
    @classmethod
    def trim_product_name(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Product name is required.")
        return value


class SaleItem(APIModel):
    product_id: int = Field(gt=0)
    quantity: float = Field(gt=0, allow_inf_nan=False)
    unit_price: float = Field(ge=0, allow_inf_nan=False)


class SaleCreate(APIModel):
    items: list[SaleItem] = Field(min_length=1, max_length=100)
    payment_method: Literal[
        "Cash", "M-Pesa", "Visa / Card", "Bank Transfer"
    ] = "Cash"
    payment_reference: str | None = Field(default=None, max_length=100)

    @field_validator("payment_reference")
    @classmethod
    def normalize_reference(cls, value):
        return value.strip().upper() or None if value else None


class OfflineSale(SaleCreate):
    client_sale_id: UUID
    created_at: datetime


class OfflineSalesSync(APIModel):
    sales: list[OfflineSale] = Field(min_length=1, max_length=50)


def current_owner(request: Request):
    owner_email = request.session.get("owner_email")
    if not owner_email:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    if operations.get_user_account_status(owner_email) == "suspended":
        request.session.clear()
        raise HTTPException(
            status_code=403,
            detail="This account has been suspended. Contact Biashara support.",
        )
    return owner_email


def require_csrf(
    request: Request,
    csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
):
    expected = request.session.get("csrf_token")
    if not expected or not csrf_token or not hmac.compare_digest(expected, csrf_token):
        raise HTTPException(status_code=403, detail="Refresh the app and try again.")


def assert_business_owner(business_id: int, owner_email: str):
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT COALESCE(sub.status, 'active') AS subscription_status
                FROM businesses b
                LEFT JOIN subscriptions sub ON sub.business_id = b.business_id
                WHERE b.business_id = %s AND b.owner_email = %s
                """,
                (business_id, owner_email),
            )
            row = cursor.fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Business not found.")
            if row["subscription_status"] == "suspended":
                raise HTTPException(
                    status_code=403,
                    detail="This business has been suspended. Contact Biashara support.",
                )
    finally:
        conn.close()


def query_businesses(owner_email: str):
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT business_id, business_name, business_type
                FROM businesses
                WHERE owner_email = %s
                ORDER BY business_id
                """,
                (owner_email,),
            )
            return cursor.fetchall()
    finally:
        conn.close()


def query_products(business_id: int, owner_email: str):
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT p.product_id, p.product_name, p.buying_price,
                       p.selling_price, p.stock_quantity, p.reorder_level,
                       p.offline_product_id::text AS offline_product_id
                FROM products p
                JOIN businesses b ON b.business_id = p.business_id
                WHERE p.business_id = %s AND b.owner_email = %s
                ORDER BY p.product_name
                """,
                (business_id, owner_email),
            )
            return cursor.fetchall()
    finally:
        conn.close()


def query_overview(business_id: int, owner_email: str):
    today = date.today()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    COALESCE((
                        SELECT SUM(s.total_amount)
                        FROM sales s
                        WHERE s.business_id = %s
                          AND s.sale_date >= %s
                          AND s.sale_date < %s + INTERVAL '1 day'
                    ), 0) AS todays_sales,
                    COALESCE((
                        SELECT SUM(e.amount)
                        FROM expenses e
                        WHERE e.business_id = %s
                          AND e.expense_date >= %s
                          AND e.expense_date < %s + INTERVAL '1 day'
                    ), 0) AS todays_expenses
                FROM businesses b
                WHERE b.business_id = %s AND b.owner_email = %s
                """,
                (
                    business_id,
                    today,
                    today,
                    business_id,
                    today,
                    today,
                    business_id,
                    owner_email,
                ),
            )
            totals = cursor.fetchone()
            if totals is None:
                raise HTTPException(status_code=404, detail="Business not found.")
            cursor.execute(
                """
                SELECT sale_id, sale_day, sale_date, product_name, quantity,
                       unit_price, total, payment_method
                FROM daily_sales_view
                WHERE business_id = %s
                ORDER BY sale_date DESC
                LIMIT 8
                """,
                (business_id,),
            )
            recent_sales = cursor.fetchall()
        products = query_products(business_id, owner_email)
        return {
            **totals,
            "recent_sales": recent_sales,
            "products": products,
        }
    finally:
        conn.close()


def get_google_client():
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "").strip()
    if not client_id or not client_secret or not redirect_uri:
        raise HTTPException(
            status_code=503,
            detail=(
                "Google sign-in is not configured for the PWA. Set "
                "GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, and GOOGLE_REDIRECT_URI."
            ),
        )
    return _build_google_client(client_id, client_secret, redirect_uri)


@lru_cache(maxsize=4)
def _build_google_client(client_id, client_secret, redirect_uri):
    oauth = OAuth()
    oauth.register(
        name="google",
        client_id=client_id,
        client_secret=client_secret,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )
    return oauth.create_client("google")


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/auth/login")
async def login(request: Request):
    client = get_google_client()
    redirect_uri = os.environ["GOOGLE_REDIRECT_URI"].strip()
    return await client.authorize_redirect(request, redirect_uri)


@app.get("/auth/callback")
async def auth_callback(request: Request):
    client = get_google_client()
    try:
        token = await client.authorize_access_token(request)
    except OAuthError as error:
        raise HTTPException(status_code=401, detail="Google sign-in failed.") from error
    user = token.get("userinfo") or {}
    email = str(user.get("email", "")).strip().lower()
    verified = user.get("email_verified") is True
    if not email or not verified:
        raise HTTPException(
            status_code=403,
            detail="Sign in with a Google account that has a verified email.",
        )
    login_info = operations.record_user_login(
        email, display_name=user.get("name"), source="pwa"
    )
    if login_info.get("account_status") == "suspended":
        request.session.clear()
        raise HTTPException(
            status_code=403,
            detail="This account has been suspended. Contact Biashara support.",
        )
    request.session.clear()
    request.session["owner_email"] = email
    request.session["csrf_token"] = secrets.token_urlsafe(32)
    return RedirectResponse("/", status_code=303)


@app.get("/api/session")
def get_session(request: Request):
    owner_email = request.session.get("owner_email")
    if not owner_email:
        return {"authenticated": False}
    csrf_token = request.session.get("csrf_token")
    if not csrf_token:
        csrf_token = secrets.token_urlsafe(32)
        request.session["csrf_token"] = csrf_token
    return {
        "authenticated": True,
        "email": owner_email,
        "csrf_token": csrf_token,
        "businesses": query_businesses(owner_email),
    }


@app.post("/api/auth/logout", dependencies=[Depends(require_csrf)])
def logout(request: Request):
    request.session.clear()
    return {"authenticated": False}


@app.get("/api/businesses")
def businesses(owner_email: str = Depends(current_owner)):
    return query_businesses(owner_email)


@app.post(
    "/api/businesses",
    dependencies=[Depends(require_csrf)],
    status_code=201,
)
def create_business(
    payload: BusinessCreate,
    owner_email: str = Depends(current_owner),
):
    business_id = operations.register_business(
        business_name=payload.business_name,
        business_type=payload.business_type,
        owner_email=owner_email,
    )
    return {"business_id": business_id}


@app.get("/api/businesses/{business_id}/products")
def products(
    business_id: int = ApiPath(gt=0),
    owner_email: str = Depends(current_owner),
):
    assert_business_owner(business_id, owner_email)
    return query_products(business_id, owner_email)


@app.post(
    "/api/businesses/{business_id}/products",
    dependencies=[Depends(require_csrf)],
    status_code=201,
)
def create_product(
    payload: ProductCreate,
    business_id: int = ApiPath(gt=0),
    owner_email: str = Depends(current_owner),
):
    product_id = operations.add_product_with_custom_fields(
        business_id=business_id,
        product_name=payload.product_name,
        buying_price=payload.buying_price,
        selling_price=payload.selling_price,
        stock_quantity=payload.stock_quantity,
        owner_email=owner_email,
        reorder_level=payload.reorder_level,
    )
    return {"product_id": product_id}


@app.get("/api/businesses/{business_id}/overview")
def overview(
    business_id: int = ApiPath(gt=0),
    owner_email: str = Depends(current_owner),
):
    assert_business_owner(business_id, owner_email)
    return query_overview(business_id, owner_email)


@app.get("/api/businesses/{business_id}/sales")
def recent_sales(
    business_id: int = ApiPath(gt=0),
    owner_email: str = Depends(current_owner),
):
    assert_business_owner(business_id, owner_email)
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT sale_id, sale_day, sale_date, product_name, quantity,
                       unit_price, total, payment_method, payment_reference
                FROM daily_sales_view v
                JOIN businesses b ON b.business_id = v.business_id
                WHERE v.business_id = %s AND b.owner_email = %s
                ORDER BY sale_date DESC
                LIMIT 40
                """,
                (business_id, owner_email),
            )
            return cursor.fetchall()
    finally:
        conn.close()


def record_sale(
    business_id: int,
    payload: SaleCreate,
    owner_email: str,
    offline_sale: OfflineSale | None = None,
):
    reference = payload.payment_reference
    if payload.payment_method != "Cash" and not reference:
        raise HTTPException(
            status_code=422,
            detail=f"Add a payment reference for {payload.payment_method}.",
        )
    try:
        sale_id = operations.record_sale_secure(
            business_id=business_id,
            sale_items_list=[item.model_dump() for item in payload.items],
            owner_email=owner_email,
            payment_method=payload.payment_method,
            payment_reference=reference,
            offline_sale_id=str(offline_sale.client_sale_id)
            if offline_sale
            else None,
            offline_sale_date=offline_sale.created_at.isoformat()
            if offline_sale
            else None,
        )
    except psycopg.errors.UniqueViolation as error:
        raise HTTPException(
            status_code=409,
            detail="That payment reference has already been used.",
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except PermissionError as error:
        raise HTTPException(status_code=404, detail="Business or product not found.") from error
    if sale_id is None:
        raise HTTPException(
            status_code=409,
            detail="The sale could not be recorded. Check the product stock.",
        )
    return sale_id


@app.post(
    "/api/businesses/{business_id}/sales",
    dependencies=[Depends(require_csrf)],
    status_code=201,
)
def create_sale(
    payload: SaleCreate,
    business_id: int = ApiPath(gt=0),
    owner_email: str = Depends(current_owner),
):
    assert_business_owner(business_id, owner_email)
    sale_id = record_sale(business_id, payload, owner_email)
    return {"sale_id": sale_id}


@app.post(
    "/api/businesses/{business_id}/sales/sync",
    dependencies=[Depends(require_csrf)],
)
def sync_sales(
    payload: OfflineSalesSync,
    business_id: int = ApiPath(gt=0),
    owner_email: str = Depends(current_owner),
):
    assert_business_owner(business_id, owner_email)
    accepted = []
    errors = []
    for sale in payload.sales:
        try:
            sale_id = record_sale(business_id, sale, owner_email, sale)
        except HTTPException as error:
            errors.append(
                {
                    "client_sale_id": str(sale.client_sale_id),
                    "message": error.detail,
                }
            )
            continue
        accepted.append(
            {"client_sale_id": str(sale.client_sale_id), "sale_id": sale_id}
        )
    return {"accepted": accepted, "errors": errors}


app.mount(
    "/assets",
    StaticFiles(directory=ROOT / "static", check_dir=False),
    name="assets",
)
app.mount(
    "/",
    StaticFiles(directory=ROOT / "static" / "manager-pwa", html=True),
    name="pwa",
)
