import streamlit as st
import pandas as pd
from datetime import date
import hashlib
import json
from pathlib import Path
import psycopg
import setup_biashara
import operations
from translations import get_text
from streamlit.errors import StreamlitSecretNotFoundError

# ------------------------------------------------------------
# BIASHARA — PostgreSQL-Backed Business Manager & POS
# ------------------------------------------------------------
st.set_page_config(
    page_title="Biashara | Business Manager",
    page_icon="logo.png",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.session_state.setdefault("biashara_theme", "dark")


def toggle_biashara_theme():
    st.session_state["biashara_theme"] = (
        "light" if st.session_state.get("biashara_theme", "dark") == "dark" else "dark"
    )


@st.fragment
def render_theme_control(language):
    theme = st.session_state.get("biashara_theme", "dark")
    is_dark = theme == "dark"
    if language == "sw":
        help_text = "Badili kwenda mwonekano mwepesi" if is_dark else "Badili kwenda mwonekano wa giza"
    else:
        help_text = "Switch to light mode" if is_dark else "Switch to dark mode"

    st.button(
        "☀️" if is_dark else "🌙",
        key="biashara_theme_toggle",
        help=help_text,
        on_click=toggle_biashara_theme,
    )

    palette = (
        {
            "color_scheme": "dark",
            "background": "#111813",
            "panel": "#1c2b21",
            "text": "#eef5ef",
            "border": "rgba(180, 200, 185, 0.2)",
            "browser": "#111813",
        }
        if is_dark
        else {
            "color_scheme": "light",
            "background": "#f5f8f6",
            "panel": "#ffffff",
            "text": "#17231b",
            "border": "rgba(35, 65, 45, 0.16)",
            "browser": "#f5f8f6",
        }
    )
    st.html(
        f"""<script>
        (() => {{
          const palette = {json.dumps(palette)};
          const root = document.documentElement;
          const tokens = {{
            '--biz-bg': palette.background,
            '--biz-panel': palette.panel,
            '--biz-text': palette.text,
            '--biz-border': palette.border,
            '--background-color': palette.background,
            '--secondary-background-color': palette.panel,
            '--text-color': palette.text,
            '--border-color': palette.border
          }};
          for (const [name, value] of Object.entries(tokens)) {{
            root.style.setProperty(name, value);
          }}
          root.style.colorScheme = palette.color_scheme;
          const themeMeta = document.querySelector('meta[name="theme-color"]');
          if (themeMeta) themeMeta.setAttribute('content', palette.browser);
        }})();
        </script>""",
        unsafe_allow_javascript=True,
    )

# ---------- Custom Mobile App Icon & PWA Manifest Links ----------
# These tags must live in the outer page head (not Streamlit's component frame)
# for mobile browsers to use Biashara's icon when adding it to a home screen.
st.html("""
<script>
(() => {
  let hostDocument = document;
  try { hostDocument = window.parent.document; } catch (_) {}
  const upsert = (selector, tag, attributes) => {
    let element = hostDocument.head.querySelector(selector);
    if (!element) {
      element = hostDocument.createElement(tag);
      hostDocument.head.appendChild(element);
    }
    for (const [name, value] of Object.entries(attributes)) {
      element.setAttribute(name, value);
    }
  };
  const appStaticUrl = (file) => new URL(`app/static/${file}`, window.location.href).href;

  upsert('meta[name="viewport"]', 'meta', {
    name: 'viewport',
    content: 'width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no, viewport-fit=cover'
  });
  upsert('link[rel="manifest"]', 'link', {
    rel: 'manifest', href: appStaticUrl('manifest.json?v=6')
  });
  upsert('link[rel="icon"]', 'link', {
    rel: 'icon', type: 'image/png', href: appStaticUrl('icon-192.png?v=6')
  });
  upsert('link[rel="apple-touch-icon"]', 'link', {
    rel: 'apple-touch-icon', sizes: '180x180',
    href: appStaticUrl('apple-touch-icon.png?v=6')
  });
  upsert('meta[name="apple-mobile-web-app-capable"]', 'meta', {
    name: 'apple-mobile-web-app-capable', content: 'yes'
  });
  upsert('meta[name="apple-mobile-web-app-title"]', 'meta', {
    name: 'apple-mobile-web-app-title', content: 'Biashara'
  });
  upsert('meta[name="apple-mobile-web-app-status-bar-style"]', 'meta', {
    name: 'apple-mobile-web-app-status-bar-style', content: 'black-translucent'
  });
  upsert('meta[name="theme-color"]', 'meta', {
    name: 'theme-color', content: '#111813'
  });

  // Community Cloud adds creator and Streamlit links outside the app frame.
  // Hide those chrome links without affecting Biashara's own navigation.
  try {
    const styleId = 'biashara-hide-host-badges';
    let style = hostDocument.getElementById(styleId);
    if (!style) {
      style = hostDocument.createElement('style');
      style.id = styleId;
      hostDocument.head.appendChild(style);
    }
    style.textContent = `
      #GithubIcon, #MainMenu, #viewerBadge,
      [data-testid="stAppDeployButton"],
      [data-testid="stStatusWidget"],
      [data-testid="stFooter"],
      .viewerBadge_container__1QSob,
      .styles_viewerBadge__1yB5_,
      .viewerBadge_link__1S137,
      .viewerBadge_text__1JaDK,
      [class*="viewerBadge_container"],
      [class*="viewerBadge_link"],
      a[href*="share.streamlit.io/user/"],
      a[href*="streamlit.io/cloud"] {
        display: none !important;
        visibility: hidden !important;
        pointer-events: none !important;
      }
    `;
  } catch (_) {
    // The app remains usable if its hosting wrapper blocks parent access.
  }
})();
</script>
""", unsafe_allow_javascript=True)

# ---------- Forest-Green & Clean Card Styling (Light/Dark Mode Compatible) ----------
st.markdown("""
<style>
:root {
  --green:#16764a; --biz-bg:#111813; --biz-panel:#1c2b21;
  --biz-text:#eef5ef; --biz-border:rgba(180, 200, 185, 0.2);
  color-scheme:dark;
}
html, body, .stApp, [data-testid="stAppViewContainer"] {
  background-color:var(--biz-bg) !important; color:var(--biz-text) !important;
}
[data-testid="stSidebar"], [data-testid="stSidebarContent"] {
  background-color:var(--biz-panel) !important; color:var(--biz-text) !important;
}
[data-testid="stHeader"] { background-color:var(--biz-bg) !important; }
.block-container { padding-top:1.5rem; padding-bottom:3rem; max-width:1500px; }
div[data-testid="stMetric"] {
  border:1px solid var(--biz-border); background:var(--biz-panel); padding:16px;
  border-radius:14px;
}
.stButton > button, .stFormSubmitButton > button {
  border-radius:10px; min-height:42px; font-weight:600;
}
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {
  background:#16764a !important; border-color:#16764a !important; color:white !important;
}
/* Ensure button labels remain crisp white in both light and dark mode */
.stButton > button,
[data-testid="stFormSubmitButton"] > button {
    background-color: #0E763F !important;
    color: #FFFFFF !important;
    border: none !important;
}
.stButton > button:hover,
[data-testid="stFormSubmitButton"] > button:hover {
    background-color: #0B5D32 !important;
    color: #FFFFFF !important;
}
.stButton > button p,
[data-testid="stFormSubmitButton"] > button p {
    color: #FFFFFF !important;
}
.small-muted { color:#718078 !important; font-size:0.88rem; }
div[data-testid="stDataFrame"] { border-radius:12px; }
/* Keep page changes steady instead of animating each newly rendered block. */
[data-testid="stAppViewContainer"], [data-testid="stAppViewBlockContainer"],
[data-testid="stElementContainer"], [data-testid="stSidebar"],
[data-testid="stSidebarContent"] {
  animation:none !important; transition:none !important;
}
[data-testid="stToolbarActions"] { display:none !important; }
[data-testid="stFooter"], [data-testid="stStatusWidget"],
[data-testid="stAppDeployButton"], #GithubIcon, #MainMenu, #viewerBadge,
.viewerBadge_container__1QSob, .styles_viewerBadge__1yB5_,
.viewerBadge_link__1S137, .viewerBadge_text__1JaDK,
[class*="viewerBadge_container"], [class*="viewerBadge_link"] {
  display:none !important; visibility:hidden !important; pointer-events:none !important;
}
footer { display:none !important; }
@media (max-width: 640px) {
  html, body, [data-testid="stAppViewContainer"] {
    min-height:100vh; min-height:100dvh; overflow-x:hidden;
  }
  .block-container {
    padding-top:max(1rem, env(safe-area-inset-top));
    padding-right:1rem; padding-bottom:max(2rem, env(safe-area-inset-bottom));
    padding-left:1rem;
  }
  section[data-testid="stSidebar"][aria-expanded="true"] {
    width:min(86vw, 340px) !important;
    min-width:min(86vw, 340px) !important;
  }
  [data-testid="stSidebarContent"] {
    padding-top:max(0.75rem, env(safe-area-inset-top));
    padding-bottom:max(1rem, env(safe-area-inset-bottom));
  }
  [data-testid="stSidebarCollapseButton"],
  [data-testid="stSidebar"] button[aria-label*="sidebar"] {
    min-width:48px !important; min-height:48px !important;
  }
  [data-testid="stSidebar"] [data-testid="stRadio"] label {
    min-height:48px; padding:8px 10px; box-sizing:border-box;
    align-items:center; font-size:1rem; white-space:normal;
  }
  [data-testid="stSidebar"] [data-testid="stRadio"] label p {
    font-size:1rem; line-height:1.3; white-space:normal; overflow-wrap:anywhere;
  }
  input, textarea, select { font-size:16px !important; }
  .stButton > button, .stFormSubmitButton > button { min-height:48px; }
}
</style>
""", unsafe_allow_html=True)

# ---------- Bilingual Translation Helper ----------
UI_STRINGS = {
    "en": {
        "tagline": "Your business, made simpler.",
        "current_biz": "CURRENT BUSINESS",
        "add_first_biz": "Add your first business to get started.",
        "sidebar_footer_1": "Simple tools for everyday business.",
        "sidebar_footer_2": "Biashara • Connected to Supabase",
        "nav_overview": "🏠  Overview",
        "nav_businesses": "🏪  My businesses",
        "nav_products": "📦  Products & stock",
        "nav_sales": "🛒  Record a sale",
        "nav_expenses": "💸  Expenses",
        "nav_restocks": "📦  Supplier restocks",
        "nav_daily": "📅  Daily records",
        "nav_reports": "📊  Reports",
        "nav_admin": "🛡️  Admin dashboard",
        "warn_no_biz": "Add your first business using **🏪 My businesses** in the sidebar.",
        "overview_title": "Hello 👋",
        "overview_sub": "Here's what's happening at {biz} today.",
        "todays_sales": "Today's sales",
        "todays_expenses": "Today's expenses",
        "products_count": "Products",
        "low_stock_items": "Low-stock items",
        "recent_sales": "Recent sales",
        "no_sales_yet": "No sales recorded yet. Use **🛒 Record a sale** in the sidebar to log your first transaction.",
        "stock_to_check": "Stock to check",
        "all_caught_up": "You're all caught up. No low-stock alerts.",
        "biz_title": "My businesses",
        "biz_sub": "Manage all the businesses connected to your Biashara database.",
        "your_businesses": "Your businesses",
        "no_biz_yet": "You haven't added a business yet.",
        "add_a_biz": "Add a business",
        "biz_name_lbl": "Business name",
        "biz_cat_lbl": "Business category",
        "add_biz_btn": "＋ Add business",
        "biz_caption": "Each business maintains its own separate inventory, sales, and expense records in Supabase.",
        "prod_title": "Products & stock",
        "prod_sub": "Keep track of what {biz} sells.",
        "tab_prod_list": "📦 Product list",
        "tab_add_prod": "＋ Add product",
        "tab_custom_attr": "🏷️ Custom attributes",
        "no_prods_yet": "No products yet. Add your first product in the **＋ Add product** tab.",
        "prod_name_lbl": "Product name / pack size",
        "opening_stock": "Opening stock (packs/items)",
        "low_stock_at": "Low-stock alert at (packs/items)",
        "buying_price": "Buying price per pack/item (KSh)",
        "selling_price": "Selling price per pack/item (KSh)",
        "save_prod_btn": "Save product",
        "prod_pack_help": "Add each size as a separate product (e.g. Sugar 500 g, Sugar 1 kg, Cooking oil 500 ml, and Cooking oil 2 L). Each size has its own stock and price; sale quantity is the number of packs/items.",
        "prod_name_placeholder": "e.g. Cooking oil 500 ml",
        "sales_title": "Record a sale",
        "sales_sub": "Log a sale quickly, select payment method, and keep stock updated.",
        "new_sale_entry": "New sale entry",
        "what_did_you_sell": "What did you sell?",
        "qty_sold": "Quantity sold (packs/items)",
        "unit_price_lbl": "Selling price per pack/item (KSh)",
        "confirm_sale_btn": "Confirm sale",
        "exp_title": "Expenses",
        "exp_sub": "Keep an eye on the money going out.",
        "add_an_exp": "Add an expense",
        "exp_for_lbl": "What was the expense for?",
        "exp_cat_lbl": "Expense category",
        "amount_lbl": "Amount (KSh)",
        "save_exp_btn": "Save expense",
        "exp_history": "Expense history",
        "total_rec_exp": "Total recorded expenses",
        "restock_title": "Supplier restocks",
        "restock_sub": "Record incoming stock deliveries to replenish inventory.",
        "select_prod_restock": "Select product restocked",
        "qty_received": "Quantity received (packs/items)",
        "delivery_note": "Supplier or delivery note",
        "confirm_restock_btn": "Confirm restock",
        "daily_title": "Daily records",
        "daily_sub": "Review a specific day's sales, expenses, and overall ledger summary.",
        "choose_date": "Choose a date",
        "sales_on_date": "Sales on date",
        "exp_on_date": "Expenses on date",
        "sales_less_exp": "Sales less expenses",
        "sales_col_date": "Date",
        "sales_col_product": "Product",
        "sales_col_quantity": "Qty",
        "sales_col_unit_price": "Unit Price",
        "sales_col_total": "Total (KSh)",
        "sales_col_payment": "Payment",
        "sales_col_payment_reference": "Reference / Code",
        "reports_title": "Reports & insights",
        "reports_sub": "Overall performance for {biz}.",
        "total_sales_rev": "Total sales revenue",
        "est_gross_profit": "Estimated gross profit",
        "total_expenses": "Total expenses",
        "net_cash_pos": "Net cash position",
        "footer_caption": "Biashara • Built for everyday businesses",
    },
    "sw": {
        "tagline": "Biashara yako, imerahisishwa.",
        "current_biz": "BIASHARA YA SASA",
        "add_first_biz": "Ongeza biashara yako ya kwanza ili kuanza.",
        "sidebar_footer_1": "Zana rahisi kwa biashara ya kila siku.",
        "sidebar_footer_2": "Biashara • Imeunganishwa na Supabase",
        "nav_overview": "🏠  Muhtasari",
        "nav_businesses": "🏪  Biashara zangu",
        "nav_products": "📦  Bidhaa na stoo",
        "nav_sales": "🛒  Rekodi mauzo",
        "nav_expenses": "💸  Matumizi",
        "nav_restocks": "📦  Kuongeza stoo",
        "nav_daily": "📅  Rekodi za kila siku",
        "nav_reports": "📊  Ripoti",
        "nav_admin": "🛡️  Dashibodi ya msimamizi",
        "warn_no_biz": "Ongeza biashara yako ya kwanza kupitia **🏪 Biashara zangu** pembeni.",
        "overview_title": "Habari 👋",
        "overview_sub": "Haya ndiyo yanayoendelea katika {biz} leo.",
        "todays_sales": "Mauzo ya leo",
        "todays_expenses": "Matumizi ya leo",
        "products_count": "Bidhaa",
        "low_stock_items": "Bidhaa zinazokaribia kuisha",
        "recent_sales": "Mauzo ya hivi karibuni",
        "no_sales_yet": "Hakuna mauzo yaliyorekodiwa bado. Tumia **🛒 Rekodi mauzo** kurekodi muamala wako wa kwanza.",
        "stock_to_check": "Stoo ya kukagua",
        "all_caught_up": "Kila kitu kiko sawa. Hakuna tahadhari za upungufu wa stoo.",
        "biz_title": "Biashara zangu",
        "biz_sub": "Simamia biashara zote zilizounganishwa kwenye mfumo wako wa Biashara.",
        "your_businesses": "Biashara zako",
        "no_biz_yet": "Bado hujaongeza biashara yoyote.",
        "add_a_biz": "Ongeza biashara",
        "biz_name_lbl": "Jina la biashara",
        "biz_cat_lbl": "Aina ya biashara",
        "add_biz_btn": "＋ Ongeza biashara",
        "biz_caption": "Kila biashara ina stoo, mauzo, na rekodi zake za matumizi kipekee katika Supabase.",
        "prod_title": "Bidhaa na stoo",
        "prod_sub": "Fuatilia bidhaa zinazouzwa na {biz}.",
        "tab_prod_list": "📦 Orodha ya bidhaa",
        "tab_add_prod": "＋ Ongeza bidhaa",
        "tab_custom_attr": "🏷️ Sifa maalum",
        "no_prods_yet": "Hakuna bidhaa bado. Ongeza bidhaa yako ya kwanza katika **＋ Ongeza bidhaa**.",
        "prod_name_lbl": "Jina la bidhaa / ukubwa wa pakiti",
        "opening_stock": "Stoo ya kuanzia (pakiti/vipande)",
        "low_stock_at": "Tahadhari stoo ikifikia (pakiti/vipande)",
        "buying_price": "Bei ya kununua kwa pakiti/kipande (KSh)",
        "selling_price": "Bei ya kuuza kwa pakiti/kipande (KSh)",
        "save_prod_btn": "Hifadhi bidhaa",
        "prod_pack_help": "Ongeza kila ukubwa kama bidhaa tofauti (mf. Sukari 500 g, Sukari 1 kg, Mafuta 500 ml, na Mafuta 2 L). Kila ukubwa una stoo na bei yake; idadi ya mauzo ni pakiti/vipande.",
        "prod_name_placeholder": "mf. Mafuta ya kupika 500 ml",
        "sales_title": "Rekodi mauzo",
        "sales_sub": "Rekodi mauzo haraka, chagua njia ya malipo, na usasishe stoo.",
        "new_sale_entry": "Ingiza mauzo mapya",
        "what_did_you_sell": "Umeuza nini?",
        "qty_sold": "Idadi iliyouzwa (pakiti/vipande)",
        "unit_price_lbl": "Bei ya kuuza kwa pakiti/kipande (KSh)",
        "confirm_sale_btn": "Thibitisha mauzo",
        "exp_title": "Matumizi",
        "exp_sub": "Fuatilia pesa zinazotoka nje ya biashara.",
        "add_an_exp": "Ongeza matumizi",
        "exp_for_lbl": "Matumizi yalikuwa ya nini?",
        "exp_cat_lbl": "Kundi la matumizi",
        "amount_lbl": "Kiasi (KSh)",
        "save_exp_btn": "Hifadhi matumizi",
        "exp_history": "Historia ya matumizi",
        "total_rec_exp": "Jumla ya matumizi yaliyorekodiwa",
        "restock_title": "Kuongeza stoo",
        "restock_sub": "Rekodi mizigo mipya iliyoingia kuongeza stoo.",
        "select_prod_restock": "Chagua bidhaa iliyoongezwa",
        "qty_received": "Idadi iliyopokelewa (pakiti/vipande)",
        "delivery_note": "Maelezo ya msambazaji au mzigo",
        "confirm_restock_btn": "Thibitisha mzigo",
        "daily_title": "Rekodi za kila siku",
        "daily_sub": "Kagua mauzo, matumizi, na muhtasari wa siku mahususi.",
        "choose_date": "Chagua tarehe",
        "sales_on_date": "Mauzo ya tarehe hii",
        "exp_on_date": "Matumizi ya tarehe hii",
        "sales_less_exp": "Mauzo baada ya matumizi",
        "sales_col_date": "Tarehe",
        "sales_col_product": "Bidhaa",
        "sales_col_quantity": "Idadi",
        "sales_col_unit_price": "Bei",
        "sales_col_total": "Jumla (KSh)",
        "sales_col_payment": "Malipo",
        "sales_col_payment_reference": "Kumbukumbu",
        "reports_title": "Ripoti na takwimu",
        "reports_sub": "Utendaji wa jumla wa {biz}.",
        "total_sales_rev": "Jumla ya mapato ya mauzo",
        "est_gross_profit": "Makadirio ya faida ghafi",
        "total_expenses": "Jumla ya matumizi",
        "net_cash_pos": "Salio halisi la fedha",
        "footer_caption": "Biashara • Imejengwa kwa ajili ya biashara za kila siku",
    }
}


def t(key, lang="en", **kwargs):
    text = UI_STRINGS.get(lang, UI_STRINGS["en"]).get(key)
    if text is None:
        text = get_text(key, lang=lang)
    return text.format(**kwargs) if kwargs else text


OFFLINE_SYNC_COMPONENT = st.components.v2.component(
    "biashara_offline_sync",
    html="<div aria-hidden='true'></div>",
    js=(Path(__file__).parent / "static" / "offline" / "bridge.js").read_text(
        encoding="utf-8"
    ),
)

def require_signed_in_owner():
    required_settings = {
        "redirect_uri",
        "cookie_secret",
        "client_id",
        "client_secret",
        "server_metadata_url",
    }
    try:
        auth_settings = st.secrets["auth"]
    except (KeyError, StreamlitSecretNotFoundError):
        auth_settings = None

    if not auth_settings or any(
        not str(auth_settings.get(key, "")).strip() for key in required_settings
    ):
        st.error(
            "Google sign-in is not configured. Add the [auth] settings from "
            ".streamlit/secrets.toml.example to Streamlit Cloud Secrets."
        )
        st.stop()

    if not st.user.is_logged_in:
        st.title("Biashara Manager")
        st.write("Sign in with Google to access your business records.")
        st.button("Continue with Google", on_click=st.login, type="primary")
        st.stop()

    owner_email = str(st.user.get("email", "")).strip().lower()
    if not owner_email or not st.user.get("email_verified", False):
        st.error("Sign in with a Google account that has a verified email address.")
        st.stop()
    return owner_email


owner_email = require_signed_in_owner()

# Keep offline checkout scoped to the account currently signed into this
# browser. IndexedDB may contain catalogs from other accounts on this device.
st.html(
    f"""<script>
    (() => {{
      try {{
        window.parent.localStorage.setItem(
          "biashara-offline-active-owner-v1", {json.dumps(owner_email)}
        );
      }} catch (_) {{}}
    }})();
    </script>""",
    unsafe_allow_javascript=True,
)


@st.cache_resource
def initialize_biashara_database(schema_fingerprint):
    setup_biashara.create_biashara_database()


# Re-run cached initialization whenever the database migration code changes.
_migration_bytes = b"".join(
    p.read_bytes()
    for p in sorted((Path(__file__).parent / "migrations").glob("*.sql"))
)
schema_fingerprint = hashlib.sha256(
    (Path(__file__).parent / "setup_biashara.py").read_bytes() + _migration_bytes
).hexdigest()

try:
    initialize_biashara_database(schema_fingerprint)
except RuntimeError as error:
    st.error(str(error))
    st.stop()

signed_in_name = str(st.user.get("name", "")).strip()
if st.session_state.get("_biashara_logged_login_email") != owner_email:
    operations.record_user_login(
        owner_email, display_name=signed_in_name, source="streamlit"
    )
    st.session_state["_biashara_logged_login_email"] = owner_email

admin_role = operations.get_admin_role(owner_email)
account_status = operations.get_user_account_status(owner_email)
if account_status == "suspended" and not admin_role:
    ui_lang = st.session_state.get("lang", "en")
    st.error(
        "Your Biashara account is currently suspended. Please contact support."
        if ui_lang == "en"
        else "Akaunti yako ya Biashara imesitishwa kwa sasa. Tafadhali wasiliana na msaada.",
        icon=":material/block:",
    )
    st.button(
        "Sign out" if ui_lang == "en" else "Toka",
        on_click=st.logout,
        width="stretch",
    )
    st.stop()

def get_conn():
    return operations.get_db_connection()


def is_duplicate_reference(payment_ref: str, owner_email: str) -> bool:
    if not payment_ref:
        return False
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT 1
            FROM sales s
            JOIN businesses b ON b.business_id = s.business_id
            WHERE b.owner_email = %s
              AND UPPER(TRIM(s.payment_reference)) = %s
            LIMIT 1
            """,
            (owner_email, payment_ref.strip().upper()),
        )
        return cur.fetchone() is not None
    finally:
        conn.close()


def money(value):
    return f"KSh {float(value or 0):,.2f}"


# ---------- Database Helper Queries ----------
@st.cache_data(ttl=10, show_spinner=False)
def get_all_businesses(owner_email):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                b.business_id,
                b.business_name,
                b.business_type,
                COALESCE(sub.plan_type, 'free') AS plan_type,
                COALESCE(sub.status, 'active') AS subscription_status
            FROM businesses b
            LEFT JOIN subscriptions sub ON sub.business_id = b.business_id
            WHERE b.owner_email = %s
            ORDER BY b.business_id ASC
            """,
            (owner_email,),
        )
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


@st.cache_data(ttl=15, show_spinner=False)
def load_admin_summary(caller_email):
    return operations.get_admin_platform_summary(caller_email)


@st.cache_data(ttl=15, show_spinner=False)
def load_admin_users(caller_email):
    return operations.get_admin_users_overview(caller_email)


@st.cache_data(ttl=15, show_spinner=False)
def load_admin_businesses(caller_email):
    return operations.get_admin_businesses_overview(caller_email)


@st.cache_data(ttl=15, show_spinner=False)
def load_admin_team(caller_email):
    return operations.get_admin_list(caller_email)


@st.cache_data(ttl=15, show_spinner=False)
def load_admin_logs(caller_email):
    return operations.get_admin_activity_logs(caller_email, limit=150)


def clear_admin_caches():
    load_admin_summary.clear()
    load_admin_users.clear()
    load_admin_businesses.clear()
    load_admin_team.clear()
    load_admin_logs.clear()
    get_all_businesses.clear()


@st.cache_data(ttl=3, show_spinner=False)
def get_business_products(bid, owner_email):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT p.product_id, p.product_name, p.buying_price, p.selling_price,
                   p.stock_quantity, p.reorder_level,
                   p.offline_product_id::text AS offline_product_id
            FROM products p
            JOIN businesses b ON b.business_id = p.business_id
            WHERE p.business_id = %s AND b.owner_email = %s
            ORDER BY p.product_name ASC
        """, (bid, owner_email))
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def get_business_overview_data(bid, owner_email, today):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                COALESCE((
                    SELECT SUM(s.total_amount)
                    FROM sales s
                    JOIN businesses b ON b.business_id = s.business_id
                    WHERE s.business_id = %s
                      AND b.owner_email = %s
                      AND s.sale_date >= %s
                      AND s.sale_date < %s + INTERVAL '1 day'
                ), 0) AS todays_sales,
                COALESCE((
                    SELECT SUM(e.amount)
                    FROM expenses e
                    JOIN businesses b ON b.business_id = e.business_id
                    WHERE e.business_id = %s
                      AND b.owner_email = %s
                      AND e.expense_date >= %s
                      AND e.expense_date < %s + INTERVAL '1 day'
                ), 0) AS todays_expenses
            """,
            (bid, owner_email, today, today, bid, owner_email, today, today),
        )
        totals = dict(cur.fetchone())

        cur.execute(
            """
            SELECT v.sale_id, v.sale_day, v.sale_date, v.product_name,
                   v.quantity, v.unit_price, v.buying_price, v.total,
                   v.estimated_profit, v.payment_method, v.payment_reference
            FROM daily_sales_view v
            JOIN businesses b ON b.business_id = v.business_id
            WHERE v.business_id = %s AND b.owner_email = %s
            ORDER BY v.sale_date DESC
            LIMIT 8
            """,
            (bid, owner_email),
        )
        recent_sales = [dict(row) for row in cur.fetchall()]
        for row in recent_sales:
            row["sale_day"] = row["sale_day"].isoformat()

        cur.execute(
            """
            SELECT p.product_id, p.product_name, p.buying_price, p.selling_price,
                   p.stock_quantity, p.reorder_level,
                   p.offline_product_id::text AS offline_product_id
            FROM products p
            JOIN businesses b ON b.business_id = p.business_id
            WHERE p.business_id = %s AND b.owner_email = %s
            ORDER BY p.product_name ASC
            """,
            (bid, owner_email),
        )
        products = [dict(row) for row in cur.fetchall()]
        return {
            **totals,
            "recent_sales": recent_sales,
            "products": products,
        }
    finally:
        conn.close()


def sync_offline_sales(business, products, lang):
    bid = int(business["business_id"])
    ack_ids = set(st.session_state.get("offline_ack_ids", []))
    ack_product_ids = set(st.session_state.get("offline_ack_product_ids", []))
    component_key = f"offline-sync-{bid}"
    component_state = st.session_state.get(component_key, {})
    pending_signature = component_state.get("pending_signature", "[]")
    pending_products_signature = component_state.get(
        "pending_products_signature", "[]"
    )
    result = OFFLINE_SYNC_COMPONENT(
        data={
            "owner_email": owner_email,
            "business_id": bid,
            "business_name": business["business_name"],
            "products": products,
            "ack_ids": sorted(ack_ids),
            "ack_product_ids": sorted(ack_product_ids),
            "pending_signature": pending_signature,
            "pending_products_signature": pending_products_signature,
        },
        default={
            "catalog_ready": component_state.get("catalog_ready", False),
            "pending_sales": component_state.get("pending_sales", []),
            "pending_signature": pending_signature,
            "pending_products": component_state.get("pending_products", []),
            "pending_products_signature": pending_products_signature,
            "bridge_error": component_state.get("bridge_error"),
        },
        on_catalog_ready_change=lambda: None,
        on_pending_sales_change=lambda: None,
        on_pending_signature_change=lambda: None,
        on_pending_products_change=lambda: None,
        on_pending_products_signature_change=lambda: None,
        on_bridge_error_change=lambda: None,
        key=component_key,
    )

    notice = st.session_state.pop("offline_sync_notice", None)
    product_notice = st.session_state.pop("offline_product_sync_notice", None)
    product_errors_notice = st.session_state.pop(
        "offline_product_sync_errors", None
    )
    if product_notice:
        st.success(
            f"Synced {product_notice} offline product(s)."
            if lang == "en"
            else f"Bidhaa {product_notice} za nje ya mtandao zimesawazishwa."
        )
    if product_errors_notice:
        st.error("Offline products need attention: " + " ".join(product_errors_notice))
    if notice:
        if notice["stock_conflict"]:
            st.warning(
                f"Synced {notice['count']} offline sale(s). Some stock is now below zero; "
                "please check the stock levels."
                if lang == "en"
                else f"Mauzo {notice['count']} ya nje ya mtandao yamesawazishwa. "
                "Baadhi ya stoo iko chini ya sifuri; tafadhali kagua viwango vya stoo."
            )
        else:
            st.success(
                f"Synced {notice['count']} offline sale(s)."
                if lang == "en"
                else f"Mauzo {notice['count']} ya nje ya mtandao yamesawazishwa."
            )

    bridge_error = getattr(result, "bridge_error", None)
    if bridge_error:
        st.error(f"Offline storage error: {bridge_error}")
        return
    if getattr(result, "catalog_ready", False):
        st.caption(
            "This device's product list is saved for offline checkout."
            if lang == "en"
            else "Orodha ya bidhaa ya kifaa hiki imehifadhiwa kwa mauzo ya nje ya mtandao."
        )

    pending_products = getattr(result, "pending_products", None)
    if pending_products is None:
        return
    if not isinstance(pending_products, list):
        st.error("Offline products could not be read. They remain saved on this device.")
        return
    if not pending_products:
        st.session_state["offline_ack_product_ids"] = []

    product_errors = []
    accepted_product_ids = set()
    product_ids_by_client_id = {
        str(product["offline_product_id"]): int(product["product_id"])
        for product in products
        if product.get("offline_product_id")
    }
    for product in pending_products:
        if not isinstance(product, dict):
            product_errors.append("An offline product has an invalid format.")
            continue
        client_product_id = product.get("client_product_id")
        if not isinstance(client_product_id, str):
            product_errors.append("An offline product has an invalid ID.")
            continue
        if client_product_id in ack_product_ids:
            continue
        if product.get("owner_email") != owner_email:
            product_errors.append(
                "An offline product belongs to a different signed-in account."
            )
            continue
        try:
            product_business_id = int(product.get("business_id", -1))
        except (TypeError, ValueError):
            product_errors.append("An offline product has an invalid business ID.")
            continue
        if product_business_id != bid:
            product_errors.append("An offline product belongs to a different business.")
            continue

        try:
            product_id = operations.add_offline_product(
                business_id=bid,
                product_name=product.get("product_name"),
                buying_price=product.get("buying_price"),
                selling_price=product.get("selling_price"),
                stock_quantity=product.get("stock_quantity"),
                owner_email=owner_email,
                offline_product_id=client_product_id,
                reorder_level=product.get("reorder_level", 5.0),
            )
        except (PermissionError, ValueError) as error:
            product_errors.append(str(error))
            continue

        product_ids_by_client_id[client_product_id] = int(product_id)
        accepted_product_ids.add(client_product_id)

    if accepted_product_ids:
        get_business_products.clear()
        st.session_state["offline_ack_product_ids"] = sorted(
            ack_product_ids | accepted_product_ids
        )
        st.session_state["offline_product_sync_notice"] = len(
            accepted_product_ids
        )
        if product_errors:
            st.session_state["offline_product_sync_errors"] = product_errors
        st.rerun()

    if product_errors:
        st.error("Offline products need attention: " + " ".join(product_errors))

    pending_sales = getattr(result, "pending_sales", None)
    if pending_sales is None:
        return
    if not isinstance(pending_sales, list):
        st.error("Offline sales could not be read. They remain saved on this device.")
        return

    if not pending_sales:
        st.session_state["offline_ack_ids"] = []
        return

    accepted_ids = set()
    errors = []
    for sale in pending_sales:
        if not isinstance(sale, dict):
            errors.append("An offline sale has an invalid format.")
            continue
        client_sale_id = sale.get("client_sale_id")
        if not isinstance(client_sale_id, str):
            errors.append("An offline sale has an invalid ID.")
            continue
        if client_sale_id in ack_ids:
            continue
        if sale.get("owner_email") != owner_email:
            errors.append("An offline sale belongs to a different signed-in account.")
            continue
        try:
            sale_business_id = int(sale.get("business_id", -1))
        except (TypeError, ValueError):
            errors.append("An offline sale has an invalid business ID.")
            continue
        if sale_business_id != bid:
            errors.append("An offline sale belongs to a different business.")
            continue

        raw_items = sale.get("items")
        if not isinstance(raw_items, list) or not raw_items:
            errors.append("An offline sale has no products and was not synced.")
            continue

        sale_items = []
        missing_offline_product = False
        try:
            for item in raw_items:
                if not isinstance(item, dict):
                    raise ValueError
                if "product_id" in item:
                    product_id = int(item["product_id"])
                elif isinstance(item.get("client_product_id"), str):
                    product_id = product_ids_by_client_id.get(
                        item["client_product_id"]
                    )
                    if product_id is None:
                        missing_offline_product = True
                        raise ValueError
                else:
                    raise ValueError
                quantity = float(item["quantity"])
                unit_price = float(item["unit_price"])
                if product_id <= 0 or quantity <= 0 or unit_price < 0:
                    raise ValueError
                sale_items.append(
                    {
                        "product_id": product_id,
                        "quantity": quantity,
                        "unit_price": unit_price,
                    }
                )
        except (KeyError, TypeError, ValueError):
            if missing_offline_product:
                errors.append(
                    "An offline sale uses a new product that has not synced yet; "
                    "it remains saved on this device."
                )
            else:
                errors.append("An offline sale has invalid product details.")
            continue

        payment_method = sale.get("payment_method", "Cash")
        if payment_method not in ["Cash", "M-Pesa", "Visa / Card", "Bank Transfer"]:
            errors.append("An offline sale has an unsupported payment method.")
            continue
        payment_reference = sale.get("payment_reference")
        if payment_reference:
            payment_reference = str(payment_reference).strip().upper()
        else:
            payment_reference = None
        if payment_method != "Cash" and not payment_reference:
            errors.append(
                f"Add a payment reference to the offline {payment_method} sale."
            )
            continue

        try:
            sale_id = operations.record_sale_secure(
                business_id=bid,
                sale_items_list=sale_items,
                owner_email=owner_email,
                payment_method=payment_method,
                payment_reference=payment_reference,
                lang=lang,
                offline_sale_id=client_sale_id,
                offline_sale_date=sale.get("created_at"),
            )
        except (PermissionError, ValueError) as error:
            errors.append(str(error))
            continue
        except psycopg.errors.UniqueViolation:
            errors.append(
                "An offline sale has a duplicate payment reference and remains saved "
                "on this device."
            )
            continue

        if sale_id is None:
            errors.append(
                "An offline sale refers to a product that no longer exists in this business."
            )
            continue
        accepted_ids.add(client_sale_id)

    if accepted_ids:
        get_business_products.clear()
        st.session_state["offline_ack_ids"] = sorted(ack_ids | accepted_ids)
        refreshed_products = get_business_products(bid, owner_email)
        has_negative_stock = any(
            float(product["stock_quantity"]) < 0 for product in refreshed_products
        )
        st.session_state["offline_sync_notice"] = {
            "count": len(accepted_ids),
            "stock_conflict": has_negative_stock,
        }
        st.rerun()

    if errors:
        st.error("Offline sales need attention: " + " ".join(errors))


def get_business_sales(bid, owner_email, day_str=None, limit=None, offset=0):
    conn = get_conn()
    try:
        cur = conn.cursor()
        if day_str:
            query = """
                SELECT sale_id, sale_day, sale_date, product_name, quantity,
                       unit_price, buying_price, total, estimated_profit,
                       payment_method, payment_reference
                FROM daily_sales_view v
                JOIN businesses b ON b.business_id = v.business_id
                WHERE v.business_id = %s AND b.owner_email = %s AND v.sale_day = %s
                ORDER BY sale_date DESC
            """
            params = (bid, owner_email, date.fromisoformat(day_str))
        else:
            query = """
                SELECT sale_id, sale_day, sale_date, product_name, quantity,
                       unit_price, buying_price, total, estimated_profit,
                       payment_method, payment_reference
                FROM daily_sales_view v
                JOIN businesses b ON b.business_id = v.business_id
                WHERE v.business_id = %s AND b.owner_email = %s
                ORDER BY sale_date DESC
            """
            params = (bid, owner_email)
        if limit is not None:
            query += " LIMIT %s OFFSET %s"
            params += (int(limit) + 1, max(0, int(offset)))
        cur.execute(query, params)
        rows = [dict(row) for row in cur.fetchall()]
        for row in rows:
            row["sale_day"] = row["sale_day"].isoformat()
        return rows
    finally:
        conn.close()


def get_business_expenses(bid, owner_email, day_str=None, limit=None, offset=0):
    conn = get_conn()
    try:
        cur = conn.cursor()
        total_column = ", SUM(e.amount) OVER() AS business_total" if limit is not None and not day_str else ""
        query = f"""
            SELECT e.expense_id, e.expense_date::date AS expense_day,
                   e.expense_date, e.category, e.amount, e.description{total_column}
            FROM expenses e
            JOIN businesses b ON b.business_id = e.business_id
            WHERE e.business_id = %s AND b.owner_email = %s
        """
        params = (bid, owner_email)
        if day_str:
            chosen_day = date.fromisoformat(day_str)
            query += """
                AND e.expense_date >= %s
                AND e.expense_date < %s + INTERVAL '1 day'
            """
            params += (chosen_day, chosen_day)
        query += " ORDER BY e.expense_date DESC"
        if limit is not None:
            query += " LIMIT %s OFFSET %s"
            params += (int(limit) + 1, max(0, int(offset)))
        cur.execute(query, params)
        rows = [dict(row) for row in cur.fetchall()]
        for row in rows:
            row["expense_day"] = row["expense_day"].isoformat()
        return rows
    finally:
        conn.close()


def get_business_summary(bid, owner_email):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT *
            FROM daily_business_summary
            WHERE business_id = %s AND owner_email = %s
            """,
            (bid, owner_email),
        )
        row = cur.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_business_report_data(bid, owner_email):
    """Fetch compact chart aggregates instead of every historical transaction."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT total_revenue, total_expenses, total_restock_cost
            FROM daily_business_summary
            WHERE business_id = %s AND owner_email = %s
            """,
            (bid, owner_email),
        )
        summary = cur.fetchone()

        cur.execute(
            """
            SELECT sale_day, product_name, payment_method,
                   SUM(total) AS total,
                   SUM(estimated_profit) AS estimated_profit,
                   GROUPING(sale_day, product_name, payment_method) AS group_mask
            FROM daily_sales_view
            WHERE business_id = %s
            GROUP BY GROUPING SETS (
                (sale_day), (product_name), (payment_method), ()
            )
            """,
            (bid,),
        )
        daily_sales = []
        top_products = []
        payment_methods = []
        total_profit = 0.0
        for row in cur.fetchall():
            row = dict(row)
            if row["group_mask"] == 3:
                daily_sales.append(row)
            elif row["group_mask"] == 5:
                top_products.append(row)
            elif row["group_mask"] == 6:
                payment_methods.append(row)
            elif row["group_mask"] == 7:
                total_profit = row["estimated_profit"] or 0.0
        daily_sales.sort(key=lambda row: row["sale_day"])
        top_products.sort(key=lambda row: row["total"], reverse=True)
        payment_methods.sort(key=lambda row: row["payment_method"])

        cur.execute(
            """
            SELECT category, SUM(amount) AS amount
            FROM expenses
            WHERE business_id = %s
            GROUP BY category
            ORDER BY category
            """,
            (bid,),
        )
        expenses_by_category = [dict(row) for row in cur.fetchall()]

        return {
            "summary": dict(summary) if summary else None,
            "daily_sales": daily_sales,
            "top_products": top_products,
            "payment_methods": payment_methods,
            "expenses_by_category": expenses_by_category,
            "total_profit": total_profit,
        }
    finally:
        conn.close()


# ---------- Sidebar ----------
businesses = get_all_businesses(owner_email)
business_names = {business["business_name"] for business in businesses}
if st.session_state.get("active_business") not in business_names:
    st.session_state.active_business = next(iter(business_names), None)
if (
    "business_selector" in st.session_state
    and st.session_state.business_selector not in business_names
):
    st.session_state.pop("business_selector", None)
with st.sidebar:
    logo_col, title_col, theme_col = st.columns([1, 3.6, 0.8])
    with logo_col:
        st.image("logo.png", width=40)
    with title_col:
        st.markdown("## Biashara")
    with theme_col:
        render_theme_control(st.session_state.get("lang", "en"))
    lang_choice = st.selectbox(
        "Language / Lugha",
        ["English", "Kiswahili"],
        index=0 if st.session_state.get("lang", "en") == "en" else 1,
        label_visibility="collapsed"
    )
    lang = "en" if lang_choice == "English" else "sw"
    st.session_state.lang = lang

    st.divider()
    if businesses:
        biz_map = {b["business_name"]: b for b in businesses}
        names = list(biz_map.keys())
        default_idx = names.index(st.session_state["active_business"]) if st.session_state.get("active_business") in names else 0
        chosen_name = st.selectbox(
            t("current_biz", lang), names, index=default_idx,
            key="business_selector",
        )
        st.session_state.active_business = chosen_name
        biz = biz_map[chosen_name]
    else:
        biz = None
        st.info(t("add_first_biz", lang))
    st.divider()
    pages = {
        t("nav_overview", lang): "Overview",
        t("nav_businesses", lang): "Businesses",
        t("nav_products", lang): "Products",
        t("nav_sales", lang): "Sales",
        t("nav_expenses", lang): "Expenses",
        t("nav_restocks", lang): "Restocks",
        t("nav_daily", lang): "Daily records",
        t("nav_reports", lang): "Reports",
    }
    if admin_role:
        pages[t("nav_admin", lang)] = "Admin"
    page_labels = {page_name: label for label, page_name in pages.items()}

    def set_navigation_page(page_name):
        current_page = st.session_state.get("biashara_page", "Overview")
        if current_page != page_name:
            history = st.session_state.setdefault("_biashara_page_history", [])
            if not history or history[-1] != current_page:
                history.append(current_page)
            del history[:-20]
        st.session_state["biashara_page"] = page_name
        st.session_state["_biashara_last_page"] = page_name

    def navigate_to_page(page_name):
        set_navigation_page(page_name)

    def go_back():
        history = st.session_state.setdefault("_biashara_page_history", [])
        page_name = history.pop() if history else "Overview"
        st.session_state["biashara_page"] = page_name
        st.session_state["_biashara_last_page"] = page_name

    def open_business(business_name):
        st.session_state.active_business = business_name
        st.session_state.business_selector = business_name
        set_navigation_page("Products")

    def add_business():
        name = st.session_state["new_business_name"].strip()
        if not name:
            st.session_state.new_business_error = (
                "Please enter a business name."
                if lang == "en" else "Tafadhali weka jina la biashara."
            )
            return
        kind = st.session_state["new_business_type"]
        new_id = operations.register_business(
            business_name=name,
            business_type=kind,
            owner_email=owner_email,
        )
        get_all_businesses.clear()
        st.session_state.active_business = name
        st.session_state.business_selector = name
        st.session_state.new_business_notice = (
            f"{name} has been added (ID: {new_id})."
            if lang == "en" else f"{name} imeongezwa (ID: {new_id})."
        )

    page = st.radio(
        "MENU",
        list(page_labels),
        format_func=lambda page_name: page_labels[page_name],
        key="biashara_page",
        bind="query-params",
        label_visibility="collapsed",
    )
    last_page = st.session_state.get("_biashara_last_page")
    if last_page is None:
        st.session_state["_biashara_last_page"] = page
    elif last_page != page:
        history = st.session_state.setdefault("_biashara_page_history", [])
        if not history or history[-1] != last_page:
            history.append(last_page)
        del history[:-20]
        st.session_state["_biashara_last_page"] = page
    st.divider()
    st.download_button(
        "Download my data backup",
        data=lambda: operations.get_owner_backup(owner_email),
        file_name=f"biashara-backup-{date.today().isoformat()}.json",
        mime="application/json",
        use_container_width=True,
    )
    st.link_button(
        "Install Biashara app" if lang == "en" else "Sakinisha programu ya Biashara",
        "./app/static/manager-install/index.html",
        width="stretch",
    )
    signed_in_email = owner_email
    st.caption(
        f"Signed in as **{signed_in_name or signed_in_email}**"
        if lang == "en"
        else f"Umeingia kama **{signed_in_name or signed_in_email}**"
    )
    if admin_role:
        st.badge(
            f"Admin: {admin_role}",
            color="green",
            icon=":material/admin_panel_settings:",
        )
    st.caption(
        "Switching opens Google’s account picker. Choose an account already on this phone or add another one."
        if lang == "en"
        else "Kubadilisha hufungua orodha ya akaunti za Google. Chagua akaunti iliyo kwenye simu au ongeza nyingine."
    )
    if st.button(
        "Switch or add Google account" if lang == "en" else "Badili au ongeza akaunti ya Google",
        key="switch_google_account",
        use_container_width=True,
    ):
        st.login()
    st.button("Sign out", on_click=st.logout, use_container_width=True)

if not biz and page not in ("Businesses", "Admin"):
    st.warning(t("warn_no_biz", lang))
    st.stop()

if biz and page not in ("Businesses", "Admin"):
    biz_sub_status = biz.get("subscription_status", "active")
    if biz_sub_status == "suspended":
        st.error(
            f"Access to **{biz['business_name']}** is currently suspended. Contact Biashara support."
            if lang == "en"
            else f"Ufikiaji wa **{biz['business_name']}** umesitishwa kwa sasa. Wasiliana na msaada wa Biashara.",
            icon=":material/block:",
        )
        st.stop()
    elif biz_sub_status == "expired":
        st.warning(
            f"The subscription for **{biz['business_name']}** has expired. Renew your plan to keep full access."
            if lang == "en"
            else f"Usajili wa **{biz['business_name']}** umeisha muda wake. Huisha mpango wako.",
            icon=":material/warning:",
        )


# ---------- Header Helper ----------
def page_header(title, subtitle):
    c1, c2 = st.columns([4, 1])
    with c1:
        if page != "Overview":
            st.button(
                "← Back" if lang == "en" else "← Rudi",
                key=f"page_back_{page}",
                on_click=go_back,
            )
        st.title(title)
        st.caption(subtitle)
    with c2:
        st.write("")
        st.write(f"**{date.today().strftime('%d %b %Y')}**")
    st.divider()


# ============================================================
# 1. OVERVIEW
# ============================================================
if page == "Overview":
    profile_name = str(st.user.get("name", "")).strip().split()
    profile_name = profile_name[0] if profile_name else owner_email.split("@", 1)[0]
    greeting = (
        f"Hello, {profile_name} 👋" if lang == "en" else f"Habari, {profile_name} 👋"
    )
    page_header(greeting, t("overview_sub", lang, biz=biz["business_name"]))
    overview = get_business_overview_data(
        biz["business_id"], owner_email, date.today()
    )
    recent_sales = overview["recent_sales"]
    products = overview["products"]
    low_stock = [p for p in products if p["stock_quantity"] <= p["reorder_level"]]
    a, b, c, d = st.columns(4)
    a.metric(t("todays_sales", lang), money(overview["todays_sales"]))
    b.metric(t("todays_expenses", lang), money(overview["todays_expenses"]))
    c.metric(t("products_count", lang), len(products))
    d.metric(t("low_stock_items", lang), len(low_stock))
    st.markdown("### Quick actions" if lang == "en" else "### Hatua za haraka")
    st.button(
        "＋  Record a sale" if lang == "en" else "＋  Rekodi mauzo",
        key="overview_record_sale",
        type="primary",
        use_container_width=True,
        on_click=navigate_to_page,
        args=("Sales",),
    )
    st.write("")
    left, right = st.columns([1.4, 1], gap="large")
    with left:
        st.markdown(f"### {t('recent_sales', lang)}")
        if recent_sales:
            df_recent = pd.DataFrame(recent_sales)[[
                "sale_day", "product_name", "quantity", "unit_price", "total", "payment_method"
            ]].rename(
                columns={
                    "sale_day": "Date" if lang == "en" else "Tarehe",
                    "product_name": "Product" if lang == "en" else "Bidhaa",
                    "quantity": "Qty" if lang == "en" else "Idadi",
                    "unit_price": "Unit Price" if lang == "en" else "Bei",
                    "total": "Total (KSh)" if lang == "en" else "Jumla (KSh)",
                    "payment_method": "Paid Via" if lang == "en" else "Malipo"
                }
            )
            st.dataframe(df_recent, use_container_width=True, hide_index=True)
        else:
            st.info(t("no_sales_yet", lang))
    with right:
        st.markdown(f"### {t('stock_to_check', lang)}")
        if low_stock:
            for p in low_stock[:6]:
                if lang == "en":
                    st.warning(f"**{p['product_name']}** — {p['stock_quantity']:g} packs/items left (Alert below {p['reorder_level']:g})")
                else:
                    st.warning(f"**{p['product_name']}** — Zimebaki pakiti/vipande {p['stock_quantity']:g} (Tahadhari chini ya {p['reorder_level']:g})")
        else:
            st.success(t("all_caught_up", lang))

# ============================================================
# 2. MY BUSINESSES
# ============================================================
elif page == "Businesses":
    page_header(t("biz_title", lang), t("biz_sub", lang))
    if st.session_state.get("new_business_error"):
        st.error(st.session_state.pop("new_business_error"))
    if st.session_state.get("new_business_notice"):
        st.success(st.session_state.pop("new_business_notice"))
    left, right = st.columns([1.15, 1], gap="large")
    with left:
        st.markdown(f"### {t('your_businesses', lang)}")
        if businesses:
            st.caption(
                "Open a business to manage its products, stock, and sales." if lang == "en"
                else "Fungua biashara ili kudhibiti bidhaa, stoo na mauzo yake."
            )
            for business in businesses:
                with st.container(border=True):
                    business_col, action_col = st.columns([3, 1])
                    with business_col:
                        st.markdown(f"**{business['business_name']}**")
                        st.caption(business["business_type"])
                    with action_col:
                        st.button(
                            "Open" if lang == "en" else "Fungua",
                            key=f"open_business_{business['business_id']}",
                            type="primary",
                            use_container_width=True,
                            on_click=open_business,
                            args=(business["business_name"],),
                        )
                with st.expander(
                    (f"Delete {business['business_name']}" if lang == "en" else f"Futa {business['business_name']}"),
                    icon="🗑️",
                ):
                    st.warning(
                        "Deleting a business permanently removes its products, sales, expenses, restocks, and reports."
                        if lang == "en"
                        else "Kufuta biashara kutaondoa kabisa bidhaa, mauzo, matumizi, mizigo na ripoti zake."
                    )
                    with st.form(f"delete_business_{business['business_id']}"):
                        business_confirmation = st.text_input(
                            f"Type **{business['business_name']}** to confirm" if lang == "en"
                            else f"Andika **{business['business_name']}** kuthibitisha"
                        )
                        delete_business_submit = st.form_submit_button(
                            "Permanently delete business" if lang == "en" else "Futa biashara kabisa",
                            type="primary",
                            use_container_width=True,
                        )
                    if delete_business_submit:
                        if business_confirmation.strip().casefold() != business["business_name"].strip().casefold():
                            st.error("The name does not match. Nothing was deleted." if lang == "en" else "Jina halilingani. Hakuna kilichofutwa.")
                        else:
                            operations.delete_business(business["business_id"], owner_email)
                            get_all_businesses.clear()
                            get_business_products.clear()
                            st.session_state.active_business = None
                            st.session_state._biashara_page_history = []
                            st.rerun()
        else:
            st.info(t("no_biz_yet", lang))
    with right:
        st.markdown(f"### {t('add_a_biz', lang)}")
        with st.form("add_business", clear_on_submit=True):
            name = st.text_input(
                t("biz_name_lbl", lang), placeholder="e.g. Mama Njeri's Shop",
                key="new_business_name",
            )
            kind = st.selectbox(
                t("biz_cat_lbl", lang),
                ["Grocery", "Hardware", "Electrical", "Cereal", "Retail shop", "Other"],
                key="new_business_type",
            )
            st.form_submit_button(
                t("add_biz_btn", lang), type="primary", use_container_width=True,
                on_click=add_business,
            )
    st.caption(t("biz_caption", lang))

# ============================================================
# 3. PRODUCTS & STOCK
# ============================================================
elif page == "Products":
    page_header(t("prod_title", lang), t("prod_sub", lang, biz=biz["business_name"]))
    products = get_business_products(biz["business_id"], owner_email)
    extra_fields = operations.get_business_fields(biz["business_id"], owner_email)
    tab1, tab2, tab3 = st.tabs([t("tab_prod_list", lang), t("tab_add_prod", lang), t("tab_custom_attr", lang)])
    with tab1:
        if products:
            df = pd.DataFrame(products)[[
                "product_id",
                "product_name",
                "buying_price",
                "selling_price",
                "stock_quantity",
                "reorder_level",
            ]].rename(columns={
                "product_id": "ID",
                "product_name": "Product" if lang == "en" else "Bidhaa",
                "buying_price": "Buying price (KSh)" if lang == "en" else "Bei ya kununua (KSh)",
                "selling_price": "Selling price (KSh)" if lang == "en" else "Bei ya kuuza (KSh)",
                "stock_quantity": "In stock (packs/items)" if lang == "en" else "Stoo (pakiti/vipande)",
                "reorder_level": "Alert below" if lang == "en" else "Tahadhari chini ya"
            })
            st.dataframe(df, use_container_width=True, hide_index=True)
            with st.expander("Delete a product" if lang == "en" else "Futa bidhaa", icon="🗑️"):
                st.warning(
                    "Products with sales or restock history are protected so old records stay accurate. Sync offline sales before deleting products."
                    if lang == "en"
                    else "Bidhaa zenye historia ya mauzo au mizigo zinalindwa ili rekodi za zamani zibaki sahihi. Sawazisha mauzo ya nje ya mtandao kabla ya kufuta."
                )
                product_by_id = {int(product["product_id"]): product for product in products}
                with st.form(f"delete_product_{biz['business_id']}"):
                    selected_product_id = st.selectbox(
                        "Product" if lang == "en" else "Bidhaa",
                        list(product_by_id),
                        format_func=lambda product_id: product_by_id[product_id]["product_name"],
                    )
                    selected_product_name = product_by_id[selected_product_id]["product_name"]
                    product_confirmation = st.text_input(
                        f"Type **{selected_product_name}** to confirm" if lang == "en"
                        else f"Andika **{selected_product_name}** kuthibitisha"
                    )
                    delete_product_submit = st.form_submit_button(
                        "Delete product" if lang == "en" else "Futa bidhaa",
                        type="primary",
                        use_container_width=True,
                    )
                if delete_product_submit:
                    if product_confirmation.strip().casefold() != selected_product_name.strip().casefold():
                        st.error("The name does not match. Nothing was deleted." if lang == "en" else "Jina halilingani. Hakuna kilichofutwa.")
                    else:
                        try:
                            operations.delete_product(
                                biz["business_id"], selected_product_id, owner_email
                            )
                        except ValueError as error:
                            st.error(str(error))
                        else:
                            get_business_products.clear()
                            st.success(
                                f"{selected_product_name} was deleted." if lang == "en"
                                else f"{selected_product_name} imefutwa."
                            )
                            st.rerun()
        else:
            st.info(t("no_prods_yet", lang))
    with tab2:
        with st.form("add_product", clear_on_submit=True):
            name = st.text_input(
                t("prod_name_lbl", lang),
                placeholder=t("prod_name_placeholder", lang)
            )
            st.caption(t("prod_pack_help", lang))
            col1, col2 = st.columns(2)
            qty = col1.number_input(t("opening_stock", lang), min_value=0.0, step=1.0, value=10.0)
            reorder = col2.number_input(t("low_stock_at", lang), min_value=0.0, step=1.0, value=5.0)
            col3, col4 = st.columns(2)
            buy = col3.number_input(t("buying_price", lang), min_value=0.0, step=1.0)
            sell = col4.number_input(t("selling_price", lang), min_value=0.0, step=1.0)
            extras = {}
            if extra_fields:
                st.markdown("**Business-specific details**" if lang == "en" else "**Maelezo maalum ya biashara**")
                cols = st.columns(2)
                for i, attr in enumerate(extra_fields):
                    val = cols[i % 2].text_input(attr)
                    if val.strip():
                        extras[attr] = val.strip()
            save = st.form_submit_button(t("save_prod_btn", lang), type="primary", use_container_width=True)
            if save:
                if not name.strip():
                    st.error("Please enter a product name." if lang == "en" else "Tafadhali weka jina la bidhaa.")
                else:
                    if sell < buy:
                        st.warning("Note: Selling price is lower than buying price." if lang == "en" else "Angalizo: Bei ya kuuza ni ndogo kuliko bei ya kununua.")
                    operations.add_product_with_custom_fields(
                        business_id=biz["business_id"],
                        product_name=name.strip(),
                        buying_price=buy,
                        selling_price=sell,
                        stock_quantity=qty,
                        owner_email=owner_email,
                        reorder_level=reorder,
                        custom_fields=extras if extras else None
                    )
                    get_business_products.clear()
                    st.success(f"'{name.strip()}' saved to database." if lang == "en" else f"'{name.strip()}' imehifadhiwa.")
                    st.rerun()
    with tab3:
        st.markdown("### Give this business its own product fields" if lang == "en" else "### Weka sifa maalum za bidhaa")
        st.caption("For example: brand, size, wattage, grain variety, colour or model." if lang == "en" else "Kwa mfano: kampuni, ukubwa, rangi au aina.")
        current = extra_fields
        if current:
            st.write(("Current attributes: **" if lang == "en" else "Sifa za sasa: **") + ", ".join(current) + "**")
        else:
            st.info("No custom attributes added yet for this shop." if lang == "en" else "Hakuna sifa maalum zilizoongezwa bado.")
        with st.form("add_attribute", clear_on_submit=True):
            attr = st.text_input("New attribute" if lang == "en" else "Sifa mpya", placeholder="e.g. Brand")
            add = st.form_submit_button("＋ Add attribute" if lang == "en" else "＋ Ongeza sifa", type="primary")
            if add:
                if not attr.strip():
                    st.error("Enter an attribute name." if lang == "en" else "Weka jina la sifa.")
                elif attr.strip().lower() in [x.lower() for x in current]:
                    st.warning("That attribute already exists." if lang == "en" else "Sifa hiyo tayari ipo.")
                else:
                    operations.register_business_fields(
                        biz["business_id"], [attr.strip()], owner_email
                    )
                    st.success(f"'{attr.strip()}' will now appear when adding products." if lang == "en" else f"'{attr.strip()}' itaonekana sasa ukiongeza bidhaa.")
                    st.rerun()

# ============================================================
# 4. RECORD A SALE
# ============================================================
elif page == "Sales":
    page_header(t("sales_title", lang), t("sales_sub", lang))
    st.info(
        f"Recording sales for **{biz['business_name']}**. Choose another business in the sidebar to switch its products and sales." if lang == "en"
        else f"Unarekodi mauzo ya **{biz['business_name']}**. Chagua biashara nyingine pembeni kubadilisha bidhaa na mauzo yake."
    )
    products = get_business_products(biz["business_id"], owner_email)
    st.caption(
        "Offline sales save on this device. Open this page while online to keep its "
        "product list up to date. Open offline checkout once while online to prepare "
        "the page for a connection drop."
        if lang == "en"
        else "Mauzo ya nje ya mtandao huhifadhiwa kwenye kifaa hiki. Fungua ukurasa huu "
        "ukiwa mtandaoni kusasisha bidhaa. Fungua mauzo ya nje ya mtandao mara moja "
        "ukiwa mtandaoni ili kuandaa ukurasa intaneti ikikatika."
    )
    st.link_button(
        "Open offline checkout" if lang == "en" else "Fungua mauzo ya nje ya mtandao",
        "./app/static/offline/index.html",
        width="stretch",
    )
    sync_offline_sales(biz, products, lang)
    left, right = st.columns([1, 1.15], gap="large")
    with left:
        st.markdown(f"### {t('new_sale_entry', lang)}")
        if not products:
            st.info("Add products under **📦 Products & stock** before recording sales." if lang == "en" else "Ongeza bidhaa chini ya **📦 Bidhaa na stoo** kwanza.")
        else:
            product_map = {p["product_name"]: p for p in products}
            chosen_name = st.selectbox(t("what_did_you_sell", lang), list(product_map.keys()))
            chosen_product = product_map[chosen_name]
            if lang == "en":
                st.caption(
                    f"Available: **{chosen_product['stock_quantity']:g} packs/items** • "
                    f"Standard price: **{money(chosen_product['selling_price'])}** per pack/item"
                )
            else:
                st.caption(
                    f"Zilizopo: **{chosen_product['stock_quantity']:g} pakiti/vipande** • "
                    f"Bei ya kawaida: **{money(chosen_product['selling_price'])}** kwa pakiti/kipande"
                )
            with st.form("record_sale_form", clear_on_submit=True):
                qty = st.number_input(t("qty_sold", lang), min_value=1.0, value=1.0, step=1.0)
                unit_price = st.number_input(
                    t("unit_price_lbl", lang),
                    min_value=0.0,
                    value=float(chosen_product["selling_price"]),
                    step=1.0
                )
                payment_options = ["Cash", "M-Pesa", "Visa / Card", "Bank Transfer"]
                payment_method = st.selectbox(get_text("payment_method", lang=lang), payment_options)
                payment_reference = st.text_input(
                    get_text("payment_ref", lang=lang),
                    placeholder="e.g., QGH87XYZ12 (Required for M-Pesa/Card)"
                )
                total = qty * unit_price
                if lang == "en":
                    st.info(f"Sale total: **{money(total)}** | Paid via: **{payment_method}**")
                else:
                    st.info(f"Jumla ya mauzo: **{money(total)}** | Malipo: **{payment_method}**")
                clean_ref = payment_reference.strip().upper() if payment_reference else ""
                submit = st.form_submit_button(t("confirm_sale_btn", lang), type="primary", use_container_width=True)
                if submit:
                    if qty > chosen_product["stock_quantity"]:
                        st.error(f"Insufficient stock. Only {chosen_product['stock_quantity']:g} packs/items available." if lang == "en" else f"Stoo haitoshi. Zimebaki pakiti/vipande {chosen_product['stock_quantity']:g} pekee.")
                    elif payment_method in ["M-Pesa", "Visa / Card", "Bank Transfer"] and not clean_ref:
                        st.error(f"Please provide a transaction reference code for {payment_method}." if lang == "en" else f"Tafadhali weka nambari ya muamala kwa {payment_method}.")
                    elif clean_ref and is_duplicate_reference(clean_ref, owner_email):
                        st.warning(f"Duplicate payment reference '{clean_ref}' already exists." if lang == "en" else f"Nambari ya muamala '{clean_ref}' tayari imetumika.")
                    else:
                        sale_items = [{
                            "product_id": chosen_product["product_id"],
                            "quantity": qty,
                            "unit_price": unit_price
                        }]
                        sale_id = operations.record_sale_secure(
                            business_id=biz["business_id"],
                            sale_items_list=sale_items,
                            owner_email=owner_email,
                            payment_method=payment_method,
                            payment_reference=clean_ref or None,
                            lang=lang
                        )
                        if sale_id:
                            get_business_products.clear()
                            st.session_state[f"sales_history_page_{biz['business_id']}"] = 0
                            st.success(f"Sale #{sale_id} recorded successfully! Total: {money(total)} ({payment_method})" if lang == "en" else f"Mauzo #{sale_id} yamerekodiwa! Jumla: {money(total)} ({payment_method})")
                            st.rerun()
                        else:
                            st.error("Could not record sale. Please verify stock levels." if lang == "en" else "Imeshindikana kurekodi mauzo. Hakikisha stoo ipo.")
    with right:
        st.markdown(f"### {t('recent_sales', lang)}")
        sales_page_key = f"sales_history_page_{biz['business_id']}"
        sales_page = int(st.session_state.get(sales_page_key, 0))
        history_page_size = 50
        sales = get_business_sales(
            biz["business_id"], owner_email,
            limit=history_page_size, offset=sales_page * history_page_size,
        )
        sales_has_more = len(sales) > history_page_size
        sales = sales[:history_page_size]
        if sales:
            df_sales = pd.DataFrame(sales)[[
                "sale_day", "product_name", "quantity", "unit_price", "total", "payment_method", "payment_reference"
            ]].rename(
                columns={
                    "sale_day": "Date" if lang == "en" else "Tarehe",
                    "product_name": "Product" if lang == "en" else "Bidhaa",
                    "quantity": "Qty" if lang == "en" else "Idadi",
                    "unit_price": "Unit Price" if lang == "en" else "Bei",
                    "total": "Total (KSh)" if lang == "en" else "Jumla (KSh)",
                    "payment_method": "Payment" if lang == "en" else "Malipo",
                    "payment_reference": "Reference / Code" if lang == "en" else "Kumbukumbu"
                }
            )
            st.dataframe(df_sales, use_container_width=True, hide_index=True)
        else:
            st.info("Your recorded sales will appear here." if lang == "en" else "Mauzo yako yaliyorekodiwa yataonekana hapa.")
        if sales_page > 0 or sales_has_more:
            previous_col, page_col, next_col = st.columns([1, 1, 1])
            if previous_col.button(
                "← Previous" if lang == "en" else "← Nyuma",
                key=f"sales_previous_{biz['business_id']}",
                disabled=sales_page == 0,
                use_container_width=True,
            ):
                st.session_state[sales_page_key] = sales_page - 1
                st.rerun()
            page_col.caption((f"Page {sales_page + 1}" if lang == "en" else f"Ukurasa {sales_page + 1}"))
            if next_col.button(
                "Next →" if lang == "en" else "Mbele →",
                key=f"sales_next_{biz['business_id']}",
                disabled=not sales_has_more,
                use_container_width=True,
            ):
                st.session_state[sales_page_key] = sales_page + 1
                st.rerun()

# ============================================================
# 5. EXPENSES
# ============================================================
elif page == "Expenses":
    page_header(t("exp_title", lang), t("exp_sub", lang))
    left, right = st.columns([1, 1.15], gap="large")
    with left:
        st.markdown(f"### {t('add_an_exp', lang)}")
        with st.form("add_expense", clear_on_submit=True):
            description = st.text_input(t("exp_for_lbl", lang), placeholder="e.g. Delivery boda boda")
            category = st.selectbox(
                t("exp_cat_lbl", lang),
                ["Transport", "Rent", "Wages", "Utilities", "Packaging", "Other"]
            )
            amount = st.number_input(t("amount_lbl", lang), min_value=0.0, step=50.0)
            submit = st.form_submit_button(t("save_exp_btn", lang), type="primary", use_container_width=True)
            if submit:
                if not description.strip() or amount <= 0:
                    st.error("Enter a description and an amount greater than zero." if lang == "en" else "Weka maelezo na kiasi zaidi ya sifuri.")
                else:
                    operations.record_expense(
                        business_id=biz["business_id"],
                        category=category,
                        amount=amount,
                        description=description.strip(),
                        owner_email=owner_email,
                    )
                    st.session_state[f"expenses_history_page_{biz['business_id']}"] = 0
                    st.success("Expense saved." if lang == "en" else "Matumizi yamehifadhiwa.")
                    st.rerun()
    with right:
        expenses_page_key = f"expenses_history_page_{biz['business_id']}"
        expenses_page = int(st.session_state.get(expenses_page_key, 0))
        history_page_size = 50
        expenses = get_business_expenses(
            biz["business_id"], owner_email,
            limit=history_page_size, offset=expenses_page * history_page_size,
        )
        expenses_has_more = len(expenses) > history_page_size
        expenses_total = float(expenses[0]["business_total"]) if expenses else 0.0
        expenses = expenses[:history_page_size]
        st.markdown(f"### {t('exp_history', lang)}")
        if expenses:
            st.metric(t("total_rec_exp", lang), money(expenses_total))
            df_exp = pd.DataFrame(expenses)[["expense_day", "description", "category", "amount"]].rename(
                columns={
                    "expense_day": "Date" if lang == "en" else "Tarehe",
                    "description": "Description" if lang == "en" else "Maelezo",
                    "category": "Category" if lang == "en" else "Kundi",
                    "amount": "Amount (KSh)" if lang == "en" else "Kiasi (KSh)"
                }
            )
            st.dataframe(df_exp, use_container_width=True, hide_index=True)
        else:
            st.info("No expenses recorded yet." if lang == "en" else "Hakuna matumizi yaliyorekodiwa bado.")
        if expenses_page > 0 or expenses_has_more:
            previous_col, page_col, next_col = st.columns([1, 1, 1])
            if previous_col.button(
                "← Previous" if lang == "en" else "← Nyuma",
                key=f"expenses_previous_{biz['business_id']}",
                disabled=expenses_page == 0,
                use_container_width=True,
            ):
                st.session_state[expenses_page_key] = expenses_page - 1
                st.rerun()
            page_col.caption((f"Page {expenses_page + 1}" if lang == "en" else f"Ukurasa {expenses_page + 1}"))
            if next_col.button(
                "Next →" if lang == "en" else "Mbele →",
                key=f"expenses_next_{biz['business_id']}",
                disabled=not expenses_has_more,
                use_container_width=True,
            ):
                st.session_state[expenses_page_key] = expenses_page + 1
                st.rerun()

# ============================================================
# 6. SUPPLIER RESTOCKS
# ============================================================
elif page == "Restocks":
    page_header(t("restock_title", lang), t("restock_sub", lang))
    products = get_business_products(biz["business_id"], owner_email)
    if not products:
        st.info("Add products under **📦 Products & stock** before recording restocks." if lang == "en" else "Ongeza bidhaa chini ya **📦 Bidhaa na stoo** kwanza.")
    else:
        product_map = {p["product_name"]: p for p in products}
        chosen_name = st.selectbox(t("select_prod_restock", lang), list(product_map.keys()))
        chosen_p = product_map[chosen_name]
        with st.form("restock_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            qty_added = c1.number_input(t("qty_received", lang), min_value=1.0, value=10.0, step=1.0)
            buy_cost = c2.number_input(
                t("buying_price", lang),
                min_value=0.0,
                value=float(chosen_p["buying_price"]),
                step=1.0
            )
            notes = st.text_input(t("delivery_note", lang), placeholder="e.g. Wholesale delivery")
            submit = st.form_submit_button(t("confirm_restock_btn", lang), type="primary")
            if submit:
                operations.record_purchase(
                    business_id=biz["business_id"],
                    supplier_id=None,
                    purchase_items_list=[{
                        "product_id": chosen_p["product_id"],
                        "quantity_added": qty_added,
                        "unit_buying_price": buy_cost
                    }],
                    notes=notes.strip(),
                    owner_email=owner_email,
                    lang=lang
                )
                get_business_products.clear()
                st.success(f"Added {qty_added:g} packs/items of {chosen_name} to stock." if lang == "en" else f"Zimeongezwa pakiti/vipande {qty_added:g} vya {chosen_name} kwenye stoo.")
                st.rerun()

# ============================================================
# 7. DAILY RECORDS
# ============================================================
elif page == "Daily records":
    page_header(t("daily_title", lang), t("daily_sub", lang))
    chosen_date = st.date_input(t("choose_date", lang), value=date.today())
    ds = chosen_date.isoformat()
    sales = get_business_sales(biz["business_id"], owner_email, day_str=ds)
    expenses = get_business_expenses(biz["business_id"], owner_email, day_str=ds)
    sales_sum = sum(s["total"] for s in sales)
    exp_sum = sum(e["amount"] for e in expenses)
    a, b, c = st.columns(3)
    a.metric(t("sales_on_date", lang), money(sales_sum))
    b.metric(t("exp_on_date", lang), money(exp_sum))
    c.metric(t("sales_less_exp", lang), money(sales_sum - exp_sum))
    st.caption("This is a daily cashflow summary. Inventory restock costs and credit balances are tracked separately." if lang == "en" else "Huu ni muhtasari wa mtiririko wa fedha wa siku.")
    with st.expander("See sales for this date" if lang == "en" else "Angalia mauzo ya tarehe hii", expanded=True):
        if sales:
            sales_df = pd.DataFrame(sales)[
                ["sale_date", "product_name", "quantity", "unit_price", "total", "payment_method", "payment_reference"]
            ].rename(
                columns={
                    "sale_date": t("sales_col_date", lang),
                    "product_name": t("sales_col_product", lang),
                    "quantity": t("sales_col_quantity", lang),
                    "unit_price": t("sales_col_unit_price", lang),
                    "total": t("sales_col_total", lang),
                    "payment_method": t("sales_col_payment", lang),
                    "payment_reference": t("sales_col_payment_reference", lang),
                }
            )
            st.dataframe(
                sales_df,
                use_container_width=True,
                hide_index=True
            )
        else:
            st.write("No sales recorded on this date." if lang == "en" else "Hakuna mauzo yaliyorekodiwa tarehe hii.")
    with st.expander("See expenses for this date" if lang == "en" else "Angalia matumizi ya tarehe hii", expanded=True):
        if expenses:
            st.dataframe(
                pd.DataFrame(expenses)[["expense_date", "category", "description", "amount"]],
                use_container_width=True,
                hide_index=True
            )
        else:
            st.write("No expenses recorded on this date." if lang == "en" else "Hakuna matumizi yaliyorekodiwa tarehe hii.")

# ============================================================
# 8. REPORTS
# ============================================================
elif page == "Reports":
    page_header(t("reports_title", lang), t("reports_sub", lang, biz=biz["business_name"]))
    report_data = get_business_report_data(biz["business_id"], owner_email)
    summary = report_data["summary"]
    daily_sales = report_data["daily_sales"]
    top_products_data = report_data["top_products"]
    payment_methods_data = report_data["payment_methods"]
    expenses_by_category = report_data["expenses_by_category"]
    total_sales = summary.get("total_revenue", 0.0) if summary else sum(row["total"] for row in daily_sales)
    total_expenses = summary.get("total_expenses", 0.0) if summary else sum(row["amount"] for row in expenses_by_category)
    total_restocks = summary.get("total_restock_cost", 0.0) if summary else 0.0
    total_sales = total_sales if total_sales is not None else 0.0
    total_expenses = total_expenses if total_expenses is not None else 0.0
    total_restocks = total_restocks if total_restocks is not None else 0.0
    total_profit = report_data["total_profit"]
    a, b, c, d = st.columns(4)
    a.metric(t("total_sales_rev", lang), money(total_sales))
    b.metric(t("est_gross_profit", lang), money(total_profit))
    c.metric(t("total_expenses", lang), money(total_expenses))
    d.metric(t("net_cash_pos", lang), money(total_sales - total_expenses - total_restocks))
    if daily_sales:
        st.markdown("### Daily sales trend" if lang == "en" else "### Mwenendo wa mauzo ya kila siku")
        daily = pd.DataFrame(daily_sales)[["sale_day", "total"]]
        st.line_chart(daily.set_index("sale_day"))
        col_l, col_r = st.columns(2)
        with col_l:
            st.markdown("### Top selling products" if lang == "en" else "### Bidhaa zinazouzwa zaidi")
            top_prods = pd.DataFrame(top_products_data).set_index("product_name")[["total"]]
            st.bar_chart(top_prods)
        with col_r:
            st.markdown("### Sales by Payment Method" if lang == "en" else "### Mauzo kwa njia ya malipo")
            pay_methods = pd.DataFrame(payment_methods_data).set_index("payment_method")[["total"]]
            st.bar_chart(pay_methods)
    else:
        st.info("Once you record sales, your charts and insights will appear here." if lang == "en" else "Ukirekodi mauzo, chati na takwimu zitaonekana hapa.")
    if expenses_by_category:
        st.markdown("### Expenses by category" if lang == "en" else "### Matumizi kwa makundi")
        expdf = pd.DataFrame(expenses_by_category).set_index("category")[["amount"]]
        st.bar_chart(expdf)

# ============================================================
# 9. ADMIN DASHBOARD
# ============================================================
elif page == "Admin":
    if not admin_role:
        st.error("Administrator access required.", icon=":material/lock:")
        st.stop()

    with st.container(horizontal=True, vertical_alignment="center"):
        with st.container(gap=None):
            st.title(
                "Admin dashboard" if lang == "en" else "Dashibodi ya msimamizi",
                anchor=False,
            )
            st.caption(
                f"Platform control center · Signed in as {owner_email} ({admin_role})"
                if lang == "en"
                else f"Kituo cha udhibiti wa jukwaa · {owner_email} ({admin_role})"
            )
        with st.container(horizontal=True, horizontal_alignment="right", width="content"):
            st.button(
                "Refresh data" if lang == "en" else "Sasisha data",
                key="admin_refresh_btn",
                icon=":material/refresh:",
                on_click=clear_admin_caches,
            )

    st.divider()

    summary_data = load_admin_summary(owner_email)
    with st.container(horizontal=True):
        st.metric(
            "Signed-in owners" if lang == "en" else "Wamiliki walioingia",
            int(summary_data["total_users"] or 0),
            border=True,
        )
        st.metric(
            "Active (last 7 days)" if lang == "en" else "Hai (siku 7 zilizopita)",
            int(summary_data["active_users_7d"] or 0),
            border=True,
        )
        st.metric(
            "Businesses" if lang == "en" else "Biashara zilizosajiliwa",
            int(summary_data["total_businesses"] or 0),
            border=True,
        )
        st.metric(
            "Platform sales revenue" if lang == "en" else "Jumla ya mauzo yote",
            money(summary_data["total_sales_revenue"]),
            border=True,
        )

    suspended_users_count = int(summary_data.get("suspended_users") or 0)
    suspended_biz_count = int(summary_data.get("suspended_businesses") or 0)
    if suspended_users_count or suspended_biz_count:
        st.info(
            f"Currently suspended: {suspended_users_count} owner account(s), "
            f"{suspended_biz_count} business subscription(s).",
            icon=":material/info:",
        )

    admin_section = st.segmented_control(
        "Admin section",
        ["users", "businesses", "admins", "logs"],
        default="users",
        required=True,
        format_func=lambda key: {
            "users": ":material/group: Logged-in users",
            "businesses": ":material/storefront: Businesses & plans",
            "admins": ":material/shield_person: Admin team",
            "logs": ":material/history: Activity log",
        }[key],
        key="admin_active_section",
        label_visibility="collapsed",
    )

    if admin_section == "users":
        users_rows = load_admin_users(owner_email)
        with st.container(horizontal=True, vertical_alignment="bottom"):
            user_search = st.text_input(
                "Search owners by email, name, or business",
                placeholder="e.g. gmail.com or shop name",
                key="admin_user_search",
            )
            user_status_filter = st.segmented_control(
                "Account status filter",
                ["All", "active", "suspended"],
                default="All",
                required=True,
                key="admin_user_status_filter",
            )

        filtered_users = users_rows
        if user_search.strip():
            needle = user_search.strip().lower()
            filtered_users = [
                u
                for u in filtered_users
                if needle in (u["owner_email"] or "").lower()
                or needle in (u.get("display_name") or "").lower()
                or needle in (u.get("business_names") or "").lower()
            ]
        if user_status_filter != "All":
            filtered_users = [
                u for u in filtered_users if u["account_status"] == user_status_filter
            ]

        if filtered_users:
            users_df = pd.DataFrame(filtered_users)[
                [
                    "owner_email",
                    "display_name",
                    "account_status",
                    "login_count",
                    "last_login_at",
                    "last_login_source",
                    "business_count",
                    "business_names",
                    "first_login_at",
                ]
            ]
            st.dataframe(
                users_df,
                hide_index=True,
                alt="Signed-in and registered business owners with login timestamps and account status",
                column_config={
                    "owner_email": st.column_config.TextColumn("Owner email", pinned=True),
                    "display_name": st.column_config.TextColumn("Name"),
                    "account_status": st.column_config.TextColumn("Account status"),
                    "login_count": st.column_config.NumberColumn("Logins", format="%d"),
                    "last_login_at": st.column_config.DatetimeColumn(
                        "Last login", format="distance"
                    ),
                    "last_login_source": st.column_config.TextColumn("Source"),
                    "business_count": st.column_config.NumberColumn("Businesses", format="%d"),
                    "business_names": st.column_config.TextColumn("Business names"),
                    "first_login_at": st.column_config.DatetimeColumn(
                        "First login", format="MMM D, YYYY"
                    ),
                },
            )
        else:
            st.info("No matching owner accounts found.")

        if admin_role in ("super_admin", "platform_support") and users_rows:
            with st.container(border=True):
                st.subheader("Control owner access")
                controllable_emails = [
                    u["owner_email"]
                    for u in users_rows
                    if u["owner_email"] != owner_email
                ]
                if not controllable_emails:
                    st.caption("No other owner accounts are registered yet.")
                else:
                    user_by_email = {u["owner_email"]: u for u in users_rows}
                    selected_owner = st.selectbox(
                        "Owner account",
                        controllable_emails,
                        key="admin_target_owner",
                    )
                    current_status = user_by_email[selected_owner]["account_status"]
                    st.caption(
                        f"Current status: **{current_status}** · "
                        f"Logins: **{user_by_email[selected_owner]['login_count']}** · "
                        f"Businesses: **{user_by_email[selected_owner]['business_count']}**"
                    )
                    c1, c2 = st.columns([1, 2], vertical_alignment="bottom")
                    with c1:
                        new_account_status = st.segmented_control(
                            "New account status",
                            list(operations.VALID_ACCOUNT_STATUSES),
                            default=current_status,
                            required=True,
                            key=f"admin_new_account_status_{selected_owner}",
                        )
                    with c2:
                        status_reason = st.text_input(
                            "Reason (logged to audit trail)",
                            placeholder="Optional reason for suspending or reactivating",
                            key="admin_account_status_reason",
                        )
                    if st.button(
                        "Update owner access",
                        key="admin_update_owner_access_btn",
                        type="primary",
                        icon=":material/manage_accounts:",
                    ):
                        try:
                            operations.admin_set_user_account_status(
                                owner_email,
                                selected_owner,
                                new_account_status,
                                reason=status_reason,
                            )
                        except (ValueError, PermissionError) as exc:
                            st.error(str(exc))
                        else:
                            clear_admin_caches()
                            st.success(
                                f"Updated {selected_owner} to {new_account_status}."
                            )
                            st.rerun()
        elif admin_role == "platform_analyst":
            st.caption("Read-only view (`platform_analyst` role).")

    elif admin_section == "businesses":
        daily_14d = summary_data.get("daily_sales_14d") or []
        if daily_14d:
            with st.container(border=True):
                st.markdown("**Platform sales (last 14 days)**")
                daily_df = pd.DataFrame(daily_14d)
                daily_df["sale_day"] = pd.to_datetime(daily_df["sale_day"]).dt.strftime(
                    "%Y-%m-%d"
                )
                st.echarts_chart(
                    {
                        "tooltip": {"trigger": "axis", "valueFormatter": "localized"},
                        "dataset": {"source": daily_df[["sale_day", "revenue", "transactions"]]},
                        "xAxis": {"type": "category"},
                        "yAxis": {"type": "value"},
                        "series": [
                            {
                                "type": "bar",
                                "name": "Revenue (KSh)",
                                "encode": {"x": "sale_day", "y": "revenue"},
                            }
                        ],
                    },
                    height=260,
                    alt="Platform daily sales revenue across all businesses over the last 14 days",
                )

        biz_rows = load_admin_businesses(owner_email)
        with st.container(horizontal=True, vertical_alignment="bottom"):
            biz_search = st.text_input(
                "Search businesses or owners",
                placeholder="Filter by business name, type, or owner email",
                key="admin_biz_search",
            )
            sub_filter = st.segmented_control(
                "Subscription status filter",
                ["All", "active", "expired", "suspended"],
                default="All",
                required=True,
                key="admin_sub_status_filter",
            )

        filtered_biz = biz_rows
        if biz_search.strip():
            needle = biz_search.strip().lower()
            filtered_biz = [
                b
                for b in filtered_biz
                if needle in (b["business_name"] or "").lower()
                or needle in (b["owner_email"] or "").lower()
                or needle in (b["business_type"] or "").lower()
            ]
        if sub_filter != "All":
            filtered_biz = [
                b for b in filtered_biz if b["subscription_status"] == sub_filter
            ]

        if filtered_biz:
            biz_df = pd.DataFrame(filtered_biz)[
                [
                    "business_id",
                    "business_name",
                    "business_type",
                    "owner_email",
                    "owner_account_status",
                    "owner_last_login_at",
                    "plan_type",
                    "subscription_status",
                    "subscription_end_date",
                    "products_count",
                    "sales_count",
                    "total_revenue",
                    "last_sale_at",
                ]
            ]
            st.dataframe(
                biz_df,
                hide_index=True,
                alt="All registered businesses with owner login activity, subscription status, and sales totals",
                column_config={
                    "business_id": st.column_config.NumberColumn("ID", format="%d"),
                    "business_name": st.column_config.TextColumn("Business", pinned=True),
                    "business_type": st.column_config.TextColumn("Category"),
                    "owner_email": st.column_config.TextColumn("Owner email"),
                    "owner_account_status": st.column_config.TextColumn("Owner status"),
                    "owner_last_login_at": st.column_config.DatetimeColumn(
                        "Owner last login", format="distance"
                    ),
                    "plan_type": st.column_config.TextColumn("Plan"),
                    "subscription_status": st.column_config.TextColumn("Subscription"),
                    "subscription_end_date": st.column_config.DatetimeColumn(
                        "Plan ends", format="MMM D, YYYY"
                    ),
                    "products_count": st.column_config.NumberColumn("Products", format="%d"),
                    "sales_count": st.column_config.NumberColumn("Sales", format="%d"),
                    "total_revenue": st.column_config.NumberColumn(
                        "Revenue", format="KSh %.2f"
                    ),
                    "last_sale_at": st.column_config.DatetimeColumn(
                        "Last sale", format="distance"
                    ),
                },
            )
        else:
            st.info("No matching businesses found.")

        if admin_role in ("super_admin", "platform_support") and biz_rows:
            with st.container(border=True):
                st.subheader("Control business subscription")
                biz_options = {
                    f"{b['business_name']} (ID {b['business_id']} · {b['owner_email']})": b
                    for b in biz_rows
                }
                selected_biz_label = st.selectbox(
                    "Business",
                    list(biz_options),
                    key="admin_target_business",
                )
                target_biz = biz_options[selected_biz_label]
                c1, c2 = st.columns(2)
                with c1:
                    new_plan = st.segmented_control(
                        "Subscription plan",
                        list(operations.VALID_SUBSCRIPTION_PLANS),
                        default=target_biz["plan_type"],
                        required=True,
                        key=f"admin_new_plan_{target_biz['business_id']}",
                    )
                with c2:
                    new_sub_status = st.segmented_control(
                        "Subscription status",
                        list(operations.VALID_SUBSCRIPTION_STATUSES),
                        default=target_biz["subscription_status"],
                        required=True,
                        key=f"admin_new_sub_status_{target_biz['business_id']}",
                    )
                default_end = (
                    target_biz["subscription_end_date"].date()
                    if target_biz.get("subscription_end_date")
                    else None
                )
                c3, c4 = st.columns([1, 2])
                with c3:
                    end_date_val = st.date_input(
                        "Plan end date (optional)",
                        value=default_end,
                        key=f"admin_sub_end_date_{target_biz['business_id']}",
                    )
                with c4:
                    sub_notes = st.text_input(
                        "Notes (logged to audit trail)",
                        placeholder="Optional payment or support note",
                        key="admin_sub_notes",
                    )
                if st.button(
                    "Save subscription",
                    key="admin_save_sub_btn",
                    type="primary",
                    icon=":material/save:",
                ):
                    try:
                        operations.admin_update_business_subscription(
                            owner_email,
                            target_biz["business_id"],
                            new_plan,
                            new_sub_status,
                            end_date=end_date_val,
                            notes=sub_notes,
                        )
                    except (ValueError, PermissionError) as exc:
                        st.error(str(exc))
                    else:
                        clear_admin_caches()
                        st.success(
                            f"Updated {target_biz['business_name']} to {new_plan} ({new_sub_status})."
                        )
                        st.rerun()

    elif admin_section == "admins":
        admin_rows = load_admin_team(owner_email)
        if admin_rows:
            st.dataframe(
                pd.DataFrame(admin_rows)[
                    ["owner_email", "role", "status", "created_at"]
                ],
                hide_index=True,
                alt="Platform administrators and their assigned roles",
                column_config={
                    "owner_email": st.column_config.TextColumn("Admin email", pinned=True),
                    "role": st.column_config.TextColumn("Role"),
                    "status": st.column_config.TextColumn("Status"),
                    "created_at": st.column_config.DatetimeColumn(
                        "Added", format="MMM D, YYYY"
                    ),
                },
            )
        if admin_role == "super_admin":
            with st.container(border=True):
                st.subheader("Add or update administrator")
                with st.form("admin_upsert_form"):
                    target_admin_email = st.text_input(
                        "Google email address",
                        placeholder="teammate@example.com",
                    )
                    c1, c2 = st.columns(2)
                    with c1:
                        target_admin_role = st.selectbox(
                            "Role",
                            list(operations.VALID_ADMIN_ROLES),
                        )
                    with c2:
                        target_admin_status = st.segmented_control(
                            "Status",
                            list(operations.VALID_ADMIN_STATUSES),
                            default="active",
                            required=True,
                        )
                    submitted_admin = st.form_submit_button(
                        "Save administrator",
                        type="primary",
                        icon=":material/person_add:",
                    )
                if submitted_admin:
                    try:
                        operations.admin_upsert_administrator(
                            owner_email,
                            target_admin_email,
                            target_admin_role,
                            target_admin_status,
                        )
                    except (ValueError, PermissionError) as exc:
                        st.error(str(exc))
                    else:
                        clear_admin_caches()
                        st.success(
                            f"Saved administrator {target_admin_email.strip().lower()}."
                        )
                        st.rerun()
        else:
            st.info("Only a `super_admin` can add or modify administrators.")

    elif admin_section == "logs":
        log_rows = load_admin_logs(owner_email)
        if log_rows:
            logs_df = pd.DataFrame(log_rows)
            if "details" in logs_df.columns:
                logs_df["details"] = logs_df["details"].apply(
                    lambda d: json.dumps(d) if isinstance(d, (dict, list)) else (str(d) if d is not None else "")
                )
            st.dataframe(
                logs_df[
                    [
                        "created_at",
                        "admin_email",
                        "action_type",
                        "affected_entity_type",
                        "affected_entity_id",
                        "details",
                    ]
                ],
                hide_index=True,
                alt="Recent administrative actions recorded in the audit log",
                column_config={
                    "created_at": st.column_config.DatetimeColumn(
                        "Timestamp", format="MMM D, YYYY h:mm A"
                    ),
                    "admin_email": st.column_config.TextColumn("Admin"),
                    "action_type": st.column_config.TextColumn("Action"),
                    "affected_entity_type": st.column_config.TextColumn("Target type"),
                    "affected_entity_id": st.column_config.TextColumn("Target ID"),
                    "details": st.column_config.TextColumn("Details"),
                },
            )
        else:
            st.info("No administrative actions have been logged yet.")
