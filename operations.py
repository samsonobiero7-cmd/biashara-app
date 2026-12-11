import json
import math
from datetime import datetime, timezone
from uuid import UUID

from database import get_db_connection


def _normalized_email(owner_email):
    normalized = (owner_email or "").strip().lower()
    if not normalized:
        raise ValueError("A signed-in owner email is required.")
    return normalized


def _assert_business_owner(cursor, business_id, owner_email):
    cursor.execute(
        """
        SELECT 1
        FROM businesses
        WHERE business_id = %s AND owner_email = %s
        """,
        (business_id, owner_email),
    )
    if cursor.fetchone() is None:
        raise PermissionError("Business not found or access denied.")

# New Admin Security Helper
def get_admin_role(email):
    email = _normalized_email(email)
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT role FROM administrators WHERE owner_email = %s AND status = 'active'",
                (email,),
            )
            row = cur.fetchone()
            return row["role"] if row else None

def _insert_admin_log(cursor, email, action, entity_type, entity_id, details=None):
    cursor.execute(
        """
        INSERT INTO admin_activity_logs
        (admin_email, action_type, affected_entity_type, affected_entity_id, details)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (
            _normalized_email(email),
            action,
            entity_type,
            str(entity_id) if entity_id is not None else None,
            json.dumps(details, default=str) if details is not None else None,
        ),
    )


def _require_admin(cursor, admin_email, allowed_roles=None):
    email = _normalized_email(admin_email)
    cursor.execute(
        "SELECT role FROM administrators WHERE owner_email = %s AND status = 'active'",
        (email,),
    )
    row = cursor.fetchone()
    if row is None:
        raise PermissionError("Administrator privileges required.")
    role = row["role"]
    if allowed_roles is not None and role not in allowed_roles:
        raise PermissionError(f"Role '{role}' is not permitted for this action.")
    return role


def log_admin_action(email, action, entity_type, entity_id, details=None):
    with get_db_connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                _insert_admin_log(cur, email, action, entity_type, entity_id, details)


def record_user_login(email, display_name=None, source="streamlit"):
    """Upsert a signed-in user's login record and return their account status."""
    email = _normalized_email(email)
    cleaned_name = (display_name or "").strip() or None
    cleaned_source = (source or "streamlit").strip().lower()[:32]
    conn = get_db_connection()
    try:
        with conn.transaction():
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO user_accounts (
                        owner_email, display_name, account_status,
                        first_login_at, last_login_at, login_count, last_login_source
                    )
                    VALUES (%s, %s, 'active', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 1, %s)
                    ON CONFLICT (owner_email) DO UPDATE
                    SET display_name = COALESCE(
                            NULLIF(EXCLUDED.display_name, ''),
                            user_accounts.display_name
                        ),
                        last_login_at = CURRENT_TIMESTAMP,
                        login_count = user_accounts.login_count + 1,
                        last_login_source = EXCLUDED.last_login_source
                    RETURNING owner_email, display_name, account_status,
                              first_login_at, last_login_at, login_count, last_login_source
                    """,
                    (email, cleaned_name, cleaned_source),
                )
                return dict(cursor.fetchone())
    finally:
        conn.close()


def get_user_account_status(email):
    """Return 'active' or 'suspended' for an owner email."""
    email = _normalized_email(email)
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT account_status FROM user_accounts WHERE owner_email = %s",
                (email,),
            )
            row = cursor.fetchone()
            return row["account_status"] if row else "active"
    finally:
        conn.close()


def get_business_subscription_status(business_id, owner_email):
    """Return the plan_type and status for a business owned by owner_email."""
    owner_email = _normalized_email(owner_email)
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            _assert_business_owner(cursor, business_id, owner_email)
            cursor.execute(
                """
                SELECT plan_type, status, end_date
                FROM subscriptions
                WHERE business_id = %s
                """,
                (business_id,),
            )
            row = cursor.fetchone()
            if row is None:
                return {"plan_type": "free", "status": "active", "end_date": None}
            return dict(row)
    finally:
        conn.close()


def register_business(business_name, business_type, owner_email, lang="en"):
    owner_email = _normalized_email(owner_email)
    conn = get_db_connection()
    try:
        with conn.transaction():
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO businesses (owner_email, business_name, business_type)
                    VALUES (%s, %s, %s)
                    RETURNING business_id
                    """,
                    (owner_email, business_name.strip(), business_type),
                )
                business_id = cursor.fetchone()["business_id"]
                cursor.execute(
                    """
                    INSERT INTO subscriptions (business_id, plan_type, status)
                    VALUES (%s, 'free', 'active')
                    ON CONFLICT (business_id) DO NOTHING
                    """,
                    (business_id,),
                )
        return business_id
    finally:
        conn.close()


def register_business_fields(business_id, field_names, owner_email):
    owner_email = _normalized_email(owner_email)
    conn = get_db_connection()
    try:
        with conn.transaction():
            with conn.cursor() as cursor:
                _assert_business_owner(cursor, business_id, owner_email)
                for name in field_names:
                    field_name = name.strip()
                    if field_name:
                     cursor.execute(
                    """
                        INSERT INTO business_fields (business_id, field_name)
                        VALUES (%s, %s)
                        ON CONFLICT (business_id, field_name)
                            DO NOTHING
                        """,
                        (business_id, field_name),
                    )
    finally:
        conn.close()


def get_business_fields(business_id, owner_email):
    owner_email = _normalized_email(owner_email)
    conn = get_db_connection()
    try:
            with conn.cursor() as cursor:
                _assert_business_owner(cursor, business_id, owner_email)
                cursor.execute(
                    """
                SELECT field_name
                FROM business_fields
                WHERE business_id = %s
                ORDER BY field_id
                """,
                (business_id,),
                        )
            return [row["field_name"] for row in cursor.fetchall()]
    finally:
        conn.close()


def delete_product(business_id, product_id, owner_email):
    """Delete a product only when it has no recorded sales or restocks."""
    owner_email = _normalized_email(owner_email)
    conn = get_db_connection()
    try:
        with conn.transaction():
            with conn.cursor() as cursor:
                _assert_business_owner(cursor, business_id, owner_email)
                cursor.execute(
                        """
                    SELECT product_id
                    FROM products
                    WHERE product_id = %s AND business_id = %s
                        """,
                    (product_id, business_id),
                    )
                if cursor.fetchone() is None:
                    raise ValueError("Product not found in this business.")

                cursor.execute(
                    """
                    SELECT EXISTS (
                        SELECT 1 FROM sale_items WHERE product_id = %s
                        UNION ALL
                        SELECT 1 FROM purchase_items WHERE product_id = %s
                    ) AS has_history
                    """,
                    (product_id, product_id),
                        )
                if cursor.fetchone()["has_history"]:
                    raise ValueError(
                        "This product has sales or restock history and cannot be deleted."
                    )

                cursor.execute(
                    "DELETE FROM product_field_values WHERE product_id = %s",
                    (product_id,),
                    )
                cursor.execute(
                    "DELETE FROM products WHERE product_id = %s AND business_id = %s",
                    (product_id, business_id),
                )
        return True
    finally:
        conn.close()


def delete_business(business_id, owner_email):
    """Permanently remove an owned business and all of its linked records."""
    owner_email = _normalized_email(owner_email)
    conn = get_db_connection()
    try:
        with conn.transaction():
            with conn.cursor() as cursor:
                _assert_business_owner(cursor, business_id, owner_email)

                cursor.execute(
                    """
                    DELETE FROM sale_items
                    WHERE sale_id IN (
                        SELECT sale_id FROM sales WHERE business_id = %s
        )
                    """,
                    (business_id,),
                )
                cursor.execute(
                    """
                    DELETE FROM purchase_items
                    WHERE purchase_id IN (
                        SELECT purchase_id FROM purchases WHERE business_id = %s
                    )
                    """,
                    (business_id,),
                )
                cursor.execute(
                    """
                    DELETE FROM product_field_values
                    WHERE product_id IN (
                        SELECT product_id FROM products WHERE business_id = %s
                    )
                    """,
                    (business_id,),
                )
                for table in ("sales", "expenses", "purchases", "business_fields", "products"):
                    cursor.execute(
                        f"DELETE FROM {table} WHERE business_id = %s",
                        (business_id,),
                    )
                cursor.execute(
                    "DELETE FROM businesses WHERE business_id = %s AND owner_email = %s",
                    (business_id, owner_email),
                )
        return True
    finally:
        conn.close()


def add_product_with_custom_fields(
    business_id,
    product_name,
    buying_price,
    selling_price,
    stock_quantity,
    owner_email,
    supplier_id=None,
    reorder_level=5.0,
    custom_fields=None,
):
    owner_email = _normalized_email(owner_email)
    conn = get_db_connection()
    try:
        with conn.transaction():
            with conn.cursor() as cursor:
                _assert_business_owner(cursor, business_id, owner_email)
                cursor.execute(
                    """
                    INSERT INTO products (
                        business_id, product_name, buying_price, selling_price,
                        stock_quantity, reorder_level
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING product_id
                    """,
                    (
                        business_id,
                        product_name.strip(),
                        buying_price,
                        selling_price,
                        stock_quantity,
                        reorder_level,
                    ),
                )
                product_id = cursor.fetchone()["product_id"]

                for field_name, value in (custom_fields or {}).items():
                    field_name = field_name.strip()
                    if not field_name:
                        continue
                    cursor.execute(
                        """
                        INSERT INTO business_fields (business_id, field_name)
                        VALUES (%s, %s)
                        ON CONFLICT (business_id, field_name)
                        DO UPDATE SET field_name = EXCLUDED.field_name
                        RETURNING field_id
                        """,
                        (business_id, field_name),
                    )
                    field_id = cursor.fetchone()["field_id"]
                    cursor.execute(
                        """
                        INSERT INTO product_field_values (product_id, field_id, field_value)
                        VALUES (%s, %s, %s)
                        ON CONFLICT (product_id, field_id)
                        DO UPDATE SET field_value = EXCLUDED.field_value
                        """,
                        (product_id, field_id, str(value)),
                    )
        return product_id
    finally:
        conn.close()


def add_offline_product(
    business_id,
    product_name,
    buying_price,
    selling_price,
    stock_quantity,
    owner_email,
    offline_product_id,
    reorder_level=5.0,
):
    owner_email = _normalized_email(owner_email)
    try:
        offline_product_id = UUID(str(offline_product_id))
        product_name = str(product_name or "").strip()
        buying_price = float(buying_price)
        selling_price = float(selling_price)
        stock_quantity = float(stock_quantity)
        reorder_level = float(reorder_level)
    except (TypeError, ValueError, AttributeError) as error:
        raise ValueError("Offline product details are invalid.") from error

    if not product_name:
        raise ValueError("Offline product name is required.")
    if any(
        not math.isfinite(value) or value < 0
        for value in (buying_price, selling_price, stock_quantity, reorder_level)
    ):
        raise ValueError("Offline product values must be finite and zero or greater.")

    conn = get_db_connection()
    try:
        with conn.transaction():
            with conn.cursor() as cursor:
                _assert_business_owner(cursor, business_id, owner_email)
                cursor.execute(
                    """
                    SELECT product_id, business_id
                    FROM products
                    WHERE offline_product_id = %s
                    """,
                    (offline_product_id,),
                )
                existing_product = cursor.fetchone()
                if existing_product is not None:
                    if existing_product["business_id"] != business_id:
                        raise PermissionError(
                            "Offline product ID is already used by another business."
                        )
                    return existing_product["product_id"]

                cursor.execute(
                    """
                    SELECT 1
                    FROM products
                    WHERE business_id = %s
                      AND LOWER(BTRIM(product_name)) = LOWER(%s)
                    LIMIT 1
                    """,
                    (business_id, product_name),
                )
                if cursor.fetchone() is not None:
                    raise ValueError(
                        "A product with this name already exists. Refresh the "
                        "offline catalog and select the existing product."
                    )

                cursor.execute(
                    """
                    INSERT INTO products (
                        business_id, product_name, buying_price, selling_price,
                        stock_quantity, reorder_level, offline_product_id
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (offline_product_id)
                        WHERE offline_product_id IS NOT NULL
                    DO NOTHING
                    RETURNING product_id
                    """,
                    (
                        business_id,
                        product_name,
                        buying_price,
                        selling_price,
                        stock_quantity,
                        reorder_level,
                        offline_product_id,
                    ),
                )
                inserted_product = cursor.fetchone()
                if inserted_product is not None:
                    return inserted_product["product_id"]

                cursor.execute(
                    """
                    SELECT product_id, business_id
                    FROM products
                    WHERE offline_product_id = %s
                    """,
                    (offline_product_id,),
                )
                existing_product = cursor.fetchone()
                if existing_product is None:
                    raise RuntimeError(
                        "Offline product could not be found after a duplicate insert."
                    )
                if existing_product["business_id"] != business_id:
                    raise PermissionError(
                        "Offline product ID is already used by another business."
                    )
                return existing_product["product_id"]
    finally:
        conn.close()


def record_sale_secure(
    business_id,
    sale_items_list,
    owner_email,
    payment_method="Cash",
    payment_reference=None,
    lang="en",
    offline_sale_id=None,
    offline_sale_date=None,
):
    owner_email = _normalized_email(owner_email)
    if not sale_items_list:
        raise ValueError("A sale must contain at least one item.")
    if any(
        not math.isfinite(float(item["quantity"])) or float(item["quantity"]) <= 0
        for item in sale_items_list
    ):
        raise ValueError("Sale quantities must be greater than zero.")
    if any(
        not math.isfinite(float(item["unit_price"])) or float(item["unit_price"]) < 0
        for item in sale_items_list
    ):
        raise ValueError("Sale prices must be zero or greater.")
    if offline_sale_id is not None:
        try:
            offline_sale_id = UUID(str(offline_sale_id))
        except (TypeError, ValueError, AttributeError) as error:
            raise ValueError("Offline sale ID must be a valid UUID.") from error
        if offline_sale_date is not None:
            try:
                offline_sale_date = datetime.fromisoformat(
                    str(offline_sale_date).replace("Z", "+00:00")
                )
            except ValueError as error:
                raise ValueError("Offline sale date must be a valid ISO timestamp.") from error
            if offline_sale_date.tzinfo is None:
                offline_sale_date = offline_sale_date.replace(tzinfo=timezone.utc)

    conn = get_db_connection()
    try:
        with conn.transaction():
            with conn.cursor() as cursor:
                _assert_business_owner(cursor, business_id, owner_email)
                if offline_sale_id is not None:
                    cursor.execute(
                        """
                        SELECT sale_id, business_id
                        FROM sales
                        WHERE offline_sale_id = %s
                        """,
                        (offline_sale_id,),
                    )
                    existing_sale = cursor.fetchone()
                    if existing_sale is not None:
                        if existing_sale["business_id"] != business_id:
                            raise PermissionError(
                                "Offline sale ID is already used by another business."
                            )
                        return existing_sale["sale_id"]

                quantities_by_product = {}
                for item in sale_items_list:
                    product_id = item["product_id"]
                    quantities_by_product[product_id] = (
                        quantities_by_product.get(product_id, 0)
                        + float(item["quantity"])
                    )

                for product_id, quantity in quantities_by_product.items():
                    cursor.execute(
                        """
                        SELECT stock_quantity
                        FROM products
                        WHERE product_id = %s AND business_id = %s
                        FOR UPDATE
                        """,
                        (product_id, business_id),
                    )
                    product = cursor.fetchone()
                    if product is None or (
                        offline_sale_id is None
                        and quantity > product["stock_quantity"]
                    ):
                        return None

                total_amount = sum(
                    float(item["quantity"]) * float(item["unit_price"])
                    for item in sale_items_list
                )
                if not math.isfinite(total_amount):
                    raise ValueError("Sale total must be a finite amount.")
                clean_reference = (
                    payment_reference.strip().upper() if payment_reference else None
                )
                if offline_sale_id is None:
                    cursor.execute(
                        """
                        INSERT INTO sales (
                            business_id, total_amount, payment_method, payment_reference
                        )
                        VALUES (%s, %s, %s, %s)
                        RETURNING sale_id
                        """,
                        (business_id, total_amount, payment_method, clean_reference),
                    )
                    sale_id = cursor.fetchone()["sale_id"]
                else:
                    cursor.execute(
                        """
                        INSERT INTO sales (
                            business_id, total_amount, payment_method,
                            payment_reference, offline_sale_id, sale_date
                        )
                        VALUES (%s, %s, %s, %s, %s, COALESCE(%s, CURRENT_TIMESTAMP))
                        ON CONFLICT (offline_sale_id)
                            WHERE offline_sale_id IS NOT NULL
                        DO NOTHING
                        RETURNING sale_id
                        """,
                        (
                            business_id,
                            total_amount,
                            payment_method,
                            clean_reference,
                            offline_sale_id,
                            offline_sale_date,
                        ),
                    )
                    inserted_sale = cursor.fetchone()
                    if inserted_sale is None:
                        cursor.execute(
                            """
                            SELECT sale_id, business_id
                            FROM sales
                            WHERE offline_sale_id = %s
                            """,
                            (offline_sale_id,),
                        )
                        existing_sale = cursor.fetchone()
                        if existing_sale is None:
                            raise RuntimeError(
                                "Offline sale could not be found after a duplicate insert."
                            )
                        if existing_sale["business_id"] != business_id:
                            raise PermissionError(
                                "Offline sale ID is already used by another business."
                            )
                        return existing_sale["sale_id"]
                    sale_id = inserted_sale["sale_id"]

                for item in sale_items_list:
                    quantity = float(item["quantity"])
                    cursor.execute(
                        """
                        INSERT INTO sale_items (sale_id, product_id, quantity, unit_price)
                        VALUES (%s, %s, %s, %s)
                        """,
                        (sale_id, item["product_id"], quantity, item["unit_price"]),
                    )
                    cursor.execute(
                        """
                        UPDATE products
                        SET stock_quantity = stock_quantity - %s
                        WHERE product_id = %s AND business_id = %s
                        """,
                        (quantity, item["product_id"], business_id),
                    )
        return sale_id
    finally:
        conn.close()


def record_expense(business_id, category, amount, description, owner_email):
    owner_email = _normalized_email(owner_email)
    if float(amount) <= 0:
        raise ValueError("Expense amount must be greater than zero.")
    conn = get_db_connection()
    try:
        with conn.transaction():
            with conn.cursor() as cursor:
                _assert_business_owner(cursor, business_id, owner_email)
                cursor.execute(
                    """
                    INSERT INTO expenses (business_id, category, amount, description)
                    VALUES (%s, %s, %s, %s)
                    RETURNING expense_id
                    """,
                    (business_id, category, amount, description),
                )
                return cursor.fetchone()["expense_id"]
    finally:
        conn.close()


def record_purchase(
    business_id,
    purchase_items_list,
    owner_email,
    supplier_id=None,
    notes=None,
    lang="en",
):
    owner_email = _normalized_email(owner_email)
    if not purchase_items_list:
        raise ValueError("A purchase must contain at least one item.")
    if any(float(item["quantity_added"]) <= 0 for item in purchase_items_list):
        raise ValueError("Restock quantities must be greater than zero.")

    conn = get_db_connection()
    try:
        with conn.transaction():
            with conn.cursor() as cursor:
                _assert_business_owner(cursor, business_id, owner_email)
                for item in purchase_items_list:
                    cursor.execute(
                        """
                        SELECT 1 FROM products
                        WHERE product_id = %s AND business_id = %s
                        FOR UPDATE
                        """,
                        (item["product_id"], business_id),
                    )
                    if cursor.fetchone() is None:
                        raise PermissionError("Product not found in this business.")

                total_cost = sum(
                    float(item["quantity_added"])
                    * float(item["unit_buying_price"])
                    for item in purchase_items_list
                )
                cursor.execute(
                    """
                    INSERT INTO purchases (business_id, total_cost, notes)
                    VALUES (%s, %s, %s)
                    RETURNING purchase_id
                    """,
                    (business_id, total_cost, notes),
                )
                purchase_id = cursor.fetchone()["purchase_id"]

                for item in purchase_items_list:
                    quantity = float(item["quantity_added"])
                    cursor.execute(
                        """
                        INSERT INTO purchase_items (
                            purchase_id, product_id, quantity_added,
                            unit_buying_price
                        )
                        VALUES (%s, %s, %s, %s)
                        """,
                        (
                            purchase_id,
                            item["product_id"],
                            quantity,
                            item["unit_buying_price"],
                        ),
                    )
                    cursor.execute(
                        """
                        UPDATE products
                        SET stock_quantity = stock_quantity + %s,
                            buying_price = %s
                        WHERE product_id = %s AND business_id = %s
                        """,
                        (
                            quantity,
                            item["unit_buying_price"],
                            item["product_id"],
                            business_id,
                        ),
                    )
        return purchase_id
    finally:
        conn.close()


def get_owner_backup(owner_email):
    owner_email = _normalized_email(owner_email)
    table_queries = {
        "businesses": """
            SELECT business_id, owner_email, business_name, business_type, created_at
            FROM businesses WHERE owner_email = %s ORDER BY business_id
        """,
        "products": """
            SELECT p.* FROM products p
            JOIN businesses b ON b.business_id = p.business_id
            WHERE b.owner_email = %s ORDER BY p.product_id
        """,
        "sales": """
            SELECT s.* FROM sales s
            JOIN businesses b ON b.business_id = s.business_id
            WHERE b.owner_email = %s ORDER BY s.sale_id
        """,
        "sale_items": """
            SELECT si.* FROM sale_items si
            JOIN sales s ON s.sale_id = si.sale_id
            JOIN businesses b ON b.business_id = s.business_id
            WHERE b.owner_email = %s ORDER BY si.sale_item_id
        """,
        "expenses": """
            SELECT e.* FROM expenses e
            JOIN businesses b ON b.business_id = e.business_id
            WHERE b.owner_email = %s ORDER BY e.expense_id
        """,
        "purchases": """
            SELECT p.* FROM purchases p
            JOIN businesses b ON b.business_id = p.business_id
            WHERE b.owner_email = %s ORDER BY p.purchase_id
        """,
        "purchase_items": """
            SELECT pi.* FROM purchase_items pi
            JOIN purchases p ON p.purchase_id = pi.purchase_id
            JOIN businesses b ON b.business_id = p.business_id
            WHERE b.owner_email = %s ORDER BY pi.purchase_item_id
        """,
        "business_fields": """
            SELECT bf.* FROM business_fields bf
            JOIN businesses b ON b.business_id = bf.business_id
            WHERE b.owner_email = %s ORDER BY bf.field_id
        """,
        "product_field_values": """
            SELECT pfv.* FROM product_field_values pfv
            JOIN products p ON p.product_id = pfv.product_id
            JOIN businesses b ON b.business_id = p.business_id
            WHERE b.owner_email = %s ORDER BY pfv.product_id, pfv.field_id
        """,
    }

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            backup = {}
            for table, query in table_queries.items():
                cursor.execute(query, (owner_email,))
                backup[table] = cursor.fetchall()
        backup_data = {
            "format_version": 1,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "owner_email": owner_email,
            "tables": backup,
        }
        return json.dumps(backup_data, default=str, ensure_ascii=False, indent=2).encode(
            "utf-8"
        )
    finally:
        conn.close()


# ============================================================
# ADMIN DASHBOARD QUERIES & CONTROLS
# ============================================================
VALID_ADMIN_ROLES = ("super_admin", "platform_support", "platform_analyst")
VALID_ADMIN_STATUSES = ("active", "suspended")
VALID_ACCOUNT_STATUSES = ("active", "suspended")
VALID_SUBSCRIPTION_PLANS = ("free", "starter", "standard", "business")
VALID_SUBSCRIPTION_STATUSES = ("active", "expired", "suspended")


def get_admin_platform_summary(admin_email):
    """Return platform-wide summary metrics and 14-day sales activity for admins."""
    admin_email = _normalized_email(admin_email)
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            _require_admin(cursor, admin_email)
            cursor.execute(
                """
                WITH all_owners AS (
                    SELECT owner_email FROM user_accounts
                    UNION
                    SELECT owner_email FROM businesses
                )
                SELECT
                    (SELECT COUNT(*) FROM all_owners) AS total_users,
                    (SELECT COUNT(*) FROM user_accounts
                     WHERE last_login_at >= CURRENT_TIMESTAMP - INTERVAL '7 days')
                        AS active_users_7d,
                    (SELECT COUNT(*) FROM user_accounts
                     WHERE account_status = 'suspended') AS suspended_users,
                    (SELECT COUNT(*) FROM businesses) AS total_businesses,
                    (SELECT COUNT(*) FROM subscriptions
                     WHERE status = 'suspended') AS suspended_businesses,
                    (SELECT COUNT(*) FROM sales) AS total_sales_count,
                    (SELECT COALESCE(SUM(total_amount), 0) FROM sales)
                        AS total_sales_revenue
                """
            )
            totals = dict(cursor.fetchone())
            cursor.execute(
                """
                SELECT
                    sale_date::date AS sale_day,
                    COUNT(*) AS transactions,
                    COALESCE(SUM(total_amount), 0) AS revenue
                FROM sales
                WHERE sale_date >= CURRENT_DATE - INTERVAL '13 days'
                GROUP BY sale_date::date
                ORDER BY sale_day ASC
                """
            )
            totals["daily_sales_14d"] = [dict(row) for row in cursor.fetchall()]
            return totals
    finally:
        conn.close()


def get_admin_users_overview(admin_email):
    """Return all signed-in owners and business owners with login and status metadata."""
    admin_email = _normalized_email(admin_email)
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            _require_admin(cursor, admin_email)
            cursor.execute(
                """
                WITH all_owners AS (
                    SELECT owner_email FROM user_accounts
                    UNION
                    SELECT owner_email FROM businesses
                ),
                owner_businesses AS (
                    SELECT
                        owner_email,
                        COUNT(*) AS business_count,
                        STRING_AGG(business_name, ', ' ORDER BY business_id)
                            AS business_names
                    FROM businesses
                    GROUP BY owner_email
                )
                SELECT
                    ao.owner_email,
                    ua.display_name,
                    COALESCE(ua.account_status, 'active') AS account_status,
                    ua.first_login_at,
                    ua.last_login_at,
                    COALESCE(ua.login_count, 0) AS login_count,
                    ua.last_login_source,
                    COALESCE(ob.business_count, 0) AS business_count,
                    COALESCE(ob.business_names, '') AS business_names,
                    adm.role AS admin_role,
                    adm.status AS admin_status
                FROM all_owners ao
                LEFT JOIN user_accounts ua ON ua.owner_email = ao.owner_email
                LEFT JOIN owner_businesses ob ON ob.owner_email = ao.owner_email
                LEFT JOIN administrators adm ON adm.owner_email = ao.owner_email
                ORDER BY ua.last_login_at DESC NULLS LAST, ao.owner_email ASC
                """
            )
            return [dict(row) for row in cursor.fetchall()]
    finally:
        conn.close()


def get_admin_businesses_overview(admin_email):
    """Return all businesses with owner login info, subscription, and activity totals."""
    admin_email = _normalized_email(admin_email)
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            _require_admin(cursor, admin_email)
            cursor.execute(
                """
                SELECT
                    b.business_id,
                    b.business_name,
                    b.business_type,
                    b.owner_email,
                    b.created_at,
                    ua.display_name AS owner_display_name,
                    COALESCE(ua.account_status, 'active') AS owner_account_status,
                    ua.last_login_at AS owner_last_login_at,
                    COALESCE(ua.login_count, 0) AS owner_login_count,
                    COALESCE(sub.plan_type, 'free') AS plan_type,
                    COALESCE(sub.status, 'active') AS subscription_status,
                    sub.end_date AS subscription_end_date,
                    (SELECT COUNT(*) FROM products p
                     WHERE p.business_id = b.business_id) AS products_count,
                    (SELECT COUNT(*) FROM sales s
                     WHERE s.business_id = b.business_id) AS sales_count,
                    (SELECT COALESCE(SUM(s.total_amount), 0) FROM sales s
                     WHERE s.business_id = b.business_id) AS total_revenue,
                    (SELECT MAX(s.sale_date) FROM sales s
                     WHERE s.business_id = b.business_id) AS last_sale_at
                FROM businesses b
                LEFT JOIN user_accounts ua ON ua.owner_email = b.owner_email
                LEFT JOIN subscriptions sub ON sub.business_id = b.business_id
                ORDER BY b.created_at DESC, b.business_id DESC
                """
            )
            return [dict(row) for row in cursor.fetchall()]
    finally:
        conn.close()


def get_admin_list(admin_email):
    """Return all administrator accounts."""
    admin_email = _normalized_email(admin_email)
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            _require_admin(cursor, admin_email)
            cursor.execute(
                """
                SELECT admin_id, owner_email, role, status, created_at
                FROM administrators
                ORDER BY created_at ASC, admin_id ASC
                """
            )
            return [dict(row) for row in cursor.fetchall()]
    finally:
        conn.close()


def get_admin_activity_logs(admin_email, limit=100):
    """Return recent administrative audit log entries."""
    admin_email = _normalized_email(admin_email)
    safe_limit = max(1, min(int(limit), 500))
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            _require_admin(cursor, admin_email)
            cursor.execute(
                """
                SELECT log_id, admin_email, action_type, affected_entity_type,
                       affected_entity_id, details, created_at
                FROM admin_activity_logs
                ORDER BY created_at DESC, log_id DESC
                LIMIT %s
                """,
                (safe_limit,),
            )
            return [dict(row) for row in cursor.fetchall()]
    finally:
        conn.close()


def admin_set_user_account_status(admin_email, target_email, account_status, reason=None):
    """Suspend or reactivate an owner's account."""
    admin_email = _normalized_email(admin_email)
    target_email = _normalized_email(target_email)
    if account_status not in VALID_ACCOUNT_STATUSES:
        raise ValueError("Invalid account status.")
    if target_email == admin_email:
        raise ValueError("You cannot change your own account status.")

    conn = get_db_connection()
    try:
        with conn.transaction():
            with conn.cursor() as cursor:
                caller_role = _require_admin(
                    cursor, admin_email, allowed_roles=("super_admin", "platform_support")
                )
                cursor.execute(
                    "SELECT role FROM administrators WHERE owner_email = %s AND status = 'active'",
                    (target_email,),
                )
                target_admin = cursor.fetchone()
                if (
                    target_admin is not None
                    and target_admin["role"] == "super_admin"
                    and caller_role != "super_admin"
                ):
                    raise PermissionError(
                        "Only a super admin can change another super admin's account status."
                    )

                cursor.execute(
                    """
                    INSERT INTO user_accounts (owner_email, account_status, login_count)
                    VALUES (%s, %s, 0)
                    ON CONFLICT (owner_email) DO UPDATE
                    SET account_status = EXCLUDED.account_status
                    """,
                    (target_email, account_status),
                )
                _insert_admin_log(
                    cursor,
                    admin_email,
                    "set_account_status",
                    "user_account",
                    target_email,
                    {"account_status": account_status, "reason": (reason or "").strip() or None},
                )
    finally:
        conn.close()


def admin_update_business_subscription(
    admin_email, business_id, plan_type, status, end_date=None, notes=None
):
    """Create or update a business's subscription plan and status."""
    admin_email = _normalized_email(admin_email)
    if plan_type not in VALID_SUBSCRIPTION_PLANS:
        raise ValueError("Invalid subscription plan.")
    if status not in VALID_SUBSCRIPTION_STATUSES:
        raise ValueError("Invalid subscription status.")

    conn = get_db_connection()
    try:
        with conn.transaction():
            with conn.cursor() as cursor:
                _require_admin(
                    cursor, admin_email, allowed_roles=("super_admin", "platform_support")
                )
                cursor.execute(
                    "SELECT business_name, owner_email FROM businesses WHERE business_id = %s",
                    (business_id,),
                )
                biz_row = cursor.fetchone()
                if biz_row is None:
                    raise ValueError("Business not found.")

                cursor.execute(
                    """
                    INSERT INTO subscriptions (
                        business_id, plan_type, status, end_date, last_payment_date, updated_at
                    )
                    VALUES (
                        %s,
                        %s,
                        %s,
                        %s,
                        CASE WHEN %s <> 'free' AND %s = 'active' THEN CURRENT_TIMESTAMP ELSE NULL END,
                        CURRENT_TIMESTAMP
                    )
                    ON CONFLICT (business_id) DO UPDATE
                    SET plan_type = EXCLUDED.plan_type,
                        status = EXCLUDED.status,
                        end_date = EXCLUDED.end_date,
                        last_payment_date = CASE
                            WHEN EXCLUDED.plan_type <> 'free' AND EXCLUDED.status = 'active'
                            THEN CURRENT_TIMESTAMP
                            ELSE subscriptions.last_payment_date
                        END,
                        updated_at = CURRENT_TIMESTAMP
                    """,
                    (business_id, plan_type, status, end_date, plan_type, status),
                )
                _insert_admin_log(
                    cursor,
                    admin_email,
                    "update_subscription",
                    "business",
                    business_id,
                    {
                        "business_name": biz_row["business_name"],
                        "owner_email": biz_row["owner_email"],
                        "plan_type": plan_type,
                        "status": status,
                        "end_date": end_date.isoformat() if end_date else None,
                        "notes": (notes or "").strip() or None,
                    },
                )
    finally:
        conn.close()


def admin_upsert_administrator(admin_email, target_email, role, status="active"):
    """Grant or update administrator privileges (super_admin only)."""
    admin_email = _normalized_email(admin_email)
    target_email = _normalized_email(target_email)
    if role not in VALID_ADMIN_ROLES:
        raise ValueError("Invalid administrator role.")
    if status not in VALID_ADMIN_STATUSES:
        raise ValueError("Invalid administrator status.")
    if target_email == admin_email and (role != "super_admin" or status != "active"):
        raise ValueError("You cannot demote or suspend your own super admin access.")

    conn = get_db_connection()
    try:
        with conn.transaction():
            with conn.cursor() as cursor:
                _require_admin(cursor, admin_email, allowed_roles=("super_admin",))
                cursor.execute(
                    """
                    INSERT INTO administrators (owner_email, role, status)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (owner_email) DO UPDATE
                    SET role = EXCLUDED.role,
                        status = EXCLUDED.status
                    """,
                    (target_email, role, status),
                )
                _insert_admin_log(
                    cursor,
                    admin_email,
                    "upsert_administrator",
                    "administrator",
                    target_email,
                    {"role": role, "status": status},
                )
    finally:
        conn.close()


