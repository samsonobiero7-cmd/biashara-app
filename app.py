import streamlit as st
import pandas as pd
from datetime import date, timedelta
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

try:
    saved_theme = st.context.cookies.get("biashara_theme", "")
except Exception:
    saved_theme = ""
if saved_theme not in {"dark", "light"}:
    saved_theme = "dark"
st.session_state.setdefault("biashara_theme", saved_theme)


def toggle_biashara_theme():
    st.session_state["biashara_theme"] = (
        "light" if st.session_state.get("biashara_theme", "dark") == "dark" else "dark"
    )


@st.fragment
def render_theme_control(language):
    is_dark = st.session_state.get("biashara_theme", "dark") == "dark"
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
            "color_scheme": "dark", "background": "#111813", "panel": "#1c2b21",
            "text": "#eef5ef", "border": "rgba(180, 200, 185, 0.2)",
        }
        if is_dark
        else {
            "color_scheme": "light", "background": "#f5f8f6", "panel": "#ffffff",
            "text": "#17231b", "border": "rgba(35, 65, 45, 0.16)",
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
          const tokenTargets = [
            root,
            ...document.querySelectorAll(
              '[data-testid="stApp"], [data-testid="stAppViewContainer"], ' +
              '[data-testid="stSidebar"], [data-testid="stSidebarContent"]'
            )
          ];
          for (const target of tokenTargets) {{
            for (const [name, value] of Object.entries(tokens)) target.style.setProperty(name, value);
          }}
          root.style.colorScheme = palette.color_scheme;
          const themeMeta = document.querySelector('meta[name="theme-color"]');
          if (themeMeta) themeMeta.setAttribute('content', palette.background);
          try {{
            const host = window.parent.document;
            host.documentElement.style.backgroundColor = palette.background;
            host.documentElement.style.colorScheme = palette.color_scheme;
            if (host.body) host.body.style.backgroundColor = palette.background;
            let hostStyle = host.getElementById('biashara-host-theme');
            if (!hostStyle) {{
              hostStyle = host.createElement('style');
              hostStyle.id = 'biashara-host-theme';
              host.head.appendChild(hostStyle);
            }}
            hostStyle.textContent = `html,body,#root,.stApp,[data-testid="stApp"],[data-testid="stAppViewContainer"]{{background-color:${{palette.background}}!important;color-scheme:${{palette.color_scheme}}!important}}`;
            const hostThemeMeta = host.head.querySelector('meta[name="theme-color"]');
            if (hostThemeMeta) hostThemeMeta.setAttribute('content', palette.background);
            const statusMeta = host.head.querySelector('meta[name="apple-mobile-web-app-status-bar-style"]');
            if (statusMeta) statusMeta.setAttribute('content', palette.color_scheme === 'light' ? 'default' : 'black');
          }} catch (_) {{}}
          try {{ localStorage.setItem('biashara-offline-theme-mode-v2', palette.color_scheme === 'light' ? 'light' : 'dark'); }} catch (_) {{}}
          try {{
            const host = window.parent;
            const secure = host.location.protocol === 'https:' ? '; Secure' : '';
            host.document.cookie = 'biashara_theme=' + palette.color_scheme +
              '; Max-Age=31536000; Path=/; SameSite=Lax' + secure;
            const manifest = host.document.head.querySelector('link[rel="manifest"]');
            if (manifest) {{
              manifest.href = new URL(
                'app/static/' + (palette.color_scheme === 'light' ? 'manifest-light.json?v=9' : 'manifest.json?v=9'),
                window.location.href
              ).href;
            }}
          }} catch (_) {{}}
        }})();
        </script>""",
        unsafe_allow_javascript=True,
    )

# ---------- Custom Mobile App Icon & PWA Manifest Links ----------
# These tags must be in the document head for browsers to use Biashara's
# manifest and icons when adding the app to a home screen. st.markdown places
# HTML in the body, so use trusted JavaScript to update the real document head.
st.html("""
<script>
(() => {
  let hostDocument = document;
  let hostWindow = window;
  try { hostWindow = window.parent; hostDocument = hostWindow.document; } catch (_) {}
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
  let savedTheme = '';
  try {
    const themeCookie = hostDocument.cookie.split(';')
      .map((part) => part.trim())
      .find((part) => part.startsWith('biashara_theme='));
    savedTheme = themeCookie ? themeCookie.split('=')[1] : '';
  } catch (_) {}
  if (!savedTheme) {
    try { savedTheme = hostWindow.localStorage.getItem('biashara-offline-theme-mode-v2') || ''; } catch (_) {}
  }
  const isLightTheme = savedTheme === 'light';
  const hostBackground = isLightTheme ? '#f5f8f6' : '#111813';
  const hostColorScheme = isLightTheme ? 'light' : 'dark';
  hostDocument.documentElement.style.backgroundColor = hostBackground;
  hostDocument.documentElement.style.colorScheme = hostColorScheme;
  if (hostDocument.body) hostDocument.body.style.backgroundColor = hostBackground;
  const hostThemeStyle = hostDocument.createElement('style');
  hostThemeStyle.id = 'biashara-host-theme';
  hostThemeStyle.textContent = `html,body,#root,.stApp,[data-testid="stApp"],[data-testid="stAppViewContainer"]{background-color:${hostBackground}!important;color-scheme:${hostColorScheme}!important}`;
  if (!hostDocument.getElementById(hostThemeStyle.id)) hostDocument.head.appendChild(hostThemeStyle);

  upsert('meta[name="viewport"]', 'meta', {
    name: 'viewport',
    content: 'width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no, viewport-fit=cover'
  });
  upsert('link[rel="manifest"]', 'link', {
    rel: 'manifest', href: appStaticUrl(isLightTheme ? 'manifest-light.json?v=9' : 'manifest.json?v=9')
  });
  upsert('link[rel="icon"]', 'link', {
    rel: 'icon', type: 'image/png', href: appStaticUrl('icon-192.png?v=8')
  });
  upsert('link[rel="apple-touch-icon"]', 'link', {
    rel: 'apple-touch-icon', sizes: '180x180',
    href: appStaticUrl('apple-touch-icon.png?v=8')
  });
  upsert('meta[name="apple-mobile-web-app-capable"]', 'meta', {
    name: 'apple-mobile-web-app-capable', content: 'yes'
  });
  upsert('meta[name="apple-mobile-web-app-title"]', 'meta', {
    name: 'apple-mobile-web-app-title', content: 'Biashara'
  });
  upsert('meta[name="apple-mobile-web-app-status-bar-style"]', 'meta', {
    name: 'apple-mobile-web-app-status-bar-style',
    content: isLightTheme ? 'default' : 'black'
  });
  upsert('meta[name="theme-color"]', 'meta', {
    name: 'theme-color', content: hostBackground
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
      [data-testid*="viewerBadge"],
      [class*="viewerBadge"],
      [class*="stDeployButton"],
      a[href*="share.streamlit.io/user/"],
      a[href*="streamlit.io/cloud"] {
        display: none !important;
        visibility: hidden !important;
        pointer-events: none !important;
      }
    `;
    const hideHostCredits = () => {
      hostDocument.querySelectorAll(
        'footer, #viewerBadge, [data-testid*="viewerBadge"], [class*="viewerBadge"], ' +
        '[data-testid="stAppDeployButton"], [class*="stDeployButton"], ' +
        'a[href*="streamlit.io"], a[href*="github.com"]'
      ).forEach((element) => {
        const text = (element.innerText || element.getAttribute('aria-label') || '').trim();
        const href = element.getAttribute('href') || '';
        if (element.tagName === 'FOOTER' || /streamlit|github/i.test(href) ||
            /created by|made with streamlit|streamlit community cloud|fork/i.test(text)) {
          element.style.setProperty('display', 'none', 'important');
          element.style.setProperty('visibility', 'hidden', 'important');
        }
      });
    };
    hideHostCredits();
    if (!hostWindow.__biasharaHostCreditsObserver) {
      hostWindow.__biasharaHostCreditsObserver = new hostWindow.MutationObserver(hideHostCredits);
      hostWindow.__biasharaHostCreditsObserver.observe(hostDocument.documentElement, {
        childList: true, subtree: true
      });
    }
  } catch (_) {
    // The app remains usable if its hosting wrapper blocks parent access.
  }
})();
</script>
""", unsafe_allow_javascript=True)

# ---------- Forest-Green & Clean Card Styling (Light/Dark Mode Compatible) ----------
initial_theme_dark = st.session_state.get("biashara_theme", "dark") == "dark"
initial_theme = (
    {
        "background": "#111813",
        "panel": "#1c2b21",
        "text": "#eef5ef",
        "border": "rgba(180, 200, 185, 0.2)",
        "scheme": "dark",
    }
    if initial_theme_dark
    else {
        "background": "#f5f8f6",
        "panel": "#ffffff",
        "text": "#17231b",
        "border": "rgba(35, 65, 45, 0.16)",
        "scheme": "light",
    }
)
st.markdown(
    f"""<style>
    :root {{
      --biz-theme-bg:{initial_theme['background']};
      --biz-theme-panel:{initial_theme['panel']};
      --biz-theme-text:{initial_theme['text']};
      --biz-theme-border:{initial_theme['border']};
      --biz-theme-scheme:{initial_theme['scheme']};
    }}
    </style>""",
    unsafe_allow_html=True,
)
st.markdown("""
<style>
:root {
  --green:#16764a;
  --biz-bg:var(--biz-theme-bg, #111813);
  --biz-panel:var(--biz-theme-panel, #1c2b21);
  --biz-text:var(--biz-theme-text, #eef5ef);
  --biz-border:var(--biz-theme-border, rgba(180, 200, 185, 0.2));
  color-scheme:var(--biz-theme-scheme, dark);
}
html, body, .stApp, [data-testid="stAppViewContainer"] {
  background-color:var(--biz-bg) !important; color:var(--biz-text) !important;
}
[data-testid="stSidebar"], [data-testid="stSidebarContent"] {
  background-color:var(--biz-panel) !important; color:var(--biz-text) !important;
}
[data-testid="stSidebarCollapsedControl"] button,
[data-testid="stSidebarCollapseButton"] button,
[data-testid="stSidebar"] button[aria-label*="Collapse sidebar"],
[data-testid="stSidebar"] button[aria-label*="Expand sidebar"] {
  color:var(--biz-text) !important;
  opacity:1 !important;
}
[data-testid="stSidebarCollapsedControl"] button svg,
[data-testid="stSidebarCollapseButton"] button svg,
[data-testid="stSidebar"] button[aria-label*="Collapse sidebar"] svg,
[data-testid="stSidebar"] button[aria-label*="Expand sidebar"] svg {
  color:var(--biz-text) !important;
  stroke:currentColor !important;
  opacity:1 !important;
}
[data-testid="stSidebarContent"] {
  overflow-y:auto !important; -webkit-overflow-scrolling:touch;
  overscroll-behavior-y:contain; scrollbar-width:thin;
}
[data-testid="stSidebar"] [data-testid="stWidgetLabel"],
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] *,
[data-testid="stSidebar"] [data-testid="stRadio"] label,
[data-testid="stSidebar"] [data-testid="stRadio"] label *,
[data-testid="stSidebar"] [data-testid="stSelectbox"] label,
[data-testid="stSidebar"] [data-testid="stSelectbox"] label * {
  color:var(--biz-text) !important;
}
[data-testid="stSidebar"] [data-testid="stSelectbox"] [data-baseweb="select"] > div {
  background:var(--biz-panel) !important; color:var(--biz-text) !important;
  border-color:var(--biz-border) !important;
}
[data-testid="stSidebar"] [data-testid="stSelectbox"] [data-baseweb="select"] *,
[data-baseweb="popover"] [role="listbox"] [role="option"] {
  color:var(--biz-text) !important;
}
.st-key-biashara_gesture_controls {
  position:fixed !important; left:-10000px !important; top:0 !important;
  width:1px !important; height:1px !important; overflow:hidden !important;
  opacity:0 !important; pointer-events:none !important;
}
[data-testid="stHeader"] { background-color:var(--biz-bg) !important; }
.block-container { padding-top:1.5rem; padding-bottom:3rem; max-width:1500px; }
div[data-testid="stMetric"] {
  border:1px solid var(--biz-border); background:var(--biz-panel); padding:16px;
  border-radius:14px;
}
div[data-testid="stMetric"] [data-testid="stMetricLabel"],
div[data-testid="stMetric"] [data-testid="stMetricLabel"] *,
div[data-testid="stMetric"] [data-testid="stMetricValue"],
div[data-testid="stMetric"] [data-testid="stMetricValue"] * {
  color:var(--biz-text) !important;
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
    width:100%; max-width:100%; overflow-x:hidden;
  }
  [data-testid="stMain"] { min-width:0 !important; }
  [data-testid="stSidebar"][aria-expanded="true"] {
    width:min(86vw, 320px) !important;
    min-width:min(86vw, 320px) !important;
    max-width:320px !important;
    height:100vh !important;
    height:100dvh !important;
  }
  /* A collapsed sidebar must not leave a narrow panel over the page edge. */
  [data-testid="stSidebar"][aria-expanded="false"] {
    width:0 !important;
    min-width:0 !important;
    max-width:0 !important;
    flex-basis:0 !important;
    overflow:hidden !important;
  }
  .block-container {
    width:100%; min-width:0; box-sizing:border-box;
    padding-left:max(1rem, env(safe-area-inset-left, 0px));
    padding-right:max(1rem, env(safe-area-inset-right, 0px));
  }
  [data-testid="stSidebarContent"] {
    max-height:100vh !important;
    max-height:100dvh !important;
    padding-top:max(12px, env(safe-area-inset-top, 0px)) !important;
    padding-bottom:max(16px, env(safe-area-inset-bottom, 0px)) !important;
  }
  [data-testid="stSidebarCollapseButton"] {
    min-width:48px !important; min-height:48px !important;
    margin-top:calc(14px + env(safe-area-inset-top, 0px)) !important;
    z-index:1001 !important;
  }
  [data-testid="stSidebarCollapsedControl"] {
    top:calc(14px + env(safe-area-inset-top, 0px)) !important;
    z-index:1001 !important;
  }
  [data-testid="stSidebarCollapsedControl"] button {
    min-width:52px !important; min-height:52px !important;
    border-radius:12px !important;
  }
  [data-testid="stHeader"] {
    background:var(--biz-bg) !important;
    padding-top:env(safe-area-inset-top, 0px) !important;
  }
  [data-testid="stSidebar"] [data-testid="stRadio"] label {
    min-height:48px; padding:8px 10px; box-sizing:border-box;
    align-items:center; font-size:1rem;
  }
  [data-testid="stSidebar"] [data-testid="stRadio"] label p { font-size:1rem; }
  input, textarea, select { font-size:16px !important; }
  .stButton > button, .stFormSubmitButton > button { min-height:48px; }
}
</style>
""", unsafe_allow_html=True)

st.html("""
<script>
(() => {
  if (window.__biasharaEdgeGesturesInstalled) return;
  window.__biasharaEdgeGesturesInstalled = true;
  let start = null;
  const ignored = 'input,textarea,select,button,a,[contenteditable="true"],[role="slider"]';
  const trigger = (label) => {
    const button = [...document.querySelectorAll('button')].find((item) => item.textContent.trim() === label);
    button?.click();
  };
  document.addEventListener('touchstart', (event) => {
    if (event.touches.length !== 1) { start = null; return; }
    const touch = event.touches[0];
    start = { x: touch.clientX, y: touch.clientY, target: event.target, width: window.innerWidth };
  }, { passive: true, capture: true });
  document.addEventListener('touchend', (event) => {
    if (!start || event.changedTouches.length !== 1) { start = null; return; }
    const end = event.changedTouches[0], began = start;
    const dx = end.clientX - began.x, dy = end.clientY - began.y;
    start = null;
    if (Math.abs(dx) < 72 || Math.abs(dx) < Math.abs(dy) * 1.3 || began.target.closest(ignored)) return;
    const sidebar = document.querySelector('[data-testid="stSidebar"]');
    const sidebarOpen = sidebar && getComputedStyle(sidebar).transform === 'matrix(1, 0, 0, 1, 0, 0)';
    if (began.x <= 26 && dx > 0) trigger('BIASHARASWIPEBACK');
    else if (began.x >= began.width - 26 && dx < 0) trigger('BIASHARASWIPEFORWARD');
    else if (!sidebarOpen && began.x >= 26 && began.x <= 110 && dx > 0) {
      document.querySelector('[data-testid="stSidebarCollapsedControl"] button')?.click();
    } else if (sidebarOpen && began.target.closest('[data-testid="stSidebar"]') && dx < 0) {
      sidebar.querySelector('button[aria-label*="Collapse"]')?.click();
    }
  }, { passive: true, capture: true });
})();
</script>
""", unsafe_allow_javascript=True)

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
        "nav_reports": "📊  Dashboard",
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
        "opening_stock": "Opening stock (selected unit)",
        "low_stock_at": "Low-stock alert (selected unit)",
        "buying_price": "Buying price per unit (KSh)",
        "selling_price": "Selling price per unit (KSh)",
        "save_prod_btn": "Save product",
        "prod_pack_help": "Choose the unit used to count this product, such as kg, litre, bag, bottle, or piece. Stock, sales, and restocks will use that unit.",
        "prod_name_placeholder": "e.g. Cooking oil 500 ml",
        "sales_title": "Record a sale",
        "sales_sub": "Log a sale quickly, select payment method, and keep stock updated.",
        "new_sale_entry": "New sale entry",
        "what_did_you_sell": "What did you sell?",
        "qty_sold": "Quantity sold",
        "unit_price_lbl": "Selling price per unit (KSh)",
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
        "qty_received": "Quantity received",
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
        "reports_title": "Business dashboard",
        "reports_sub": "See how {biz} is doing at a glance.",
        "total_sales_rev": "Total sales revenue",
        "est_gross_profit": "Estimated gross profit",
        "total_expenses": "Total expenses",
        "net_cash_pos": "Net cash position",
        "report_sales_total": "Money from sales",
        "report_stock_cost": "Money spent on stock",
        "report_other_cost": "Other business costs",
        "report_cash_left": "Money left (estimate)",
        "report_cash_help": "Sales minus stock purchases and other recorded costs.",
        "report_cash_positive": "After recorded stock and other costs, about {amount} remains.",
        "report_cash_negative": "Recorded stock and other costs are about {amount} more than recorded sales.",
        "report_all_time": "Totals include all records since you started using Biashara.",
        "report_details": "See simple breakdowns",
        "report_payment": "Sales by payment method",
        "report_products": "Products bringing in the most money",
        "report_expenses": "Where the business spent money",
        "report_profit": "Estimated profit on products sold",
        "report_profit_help": "Sales less the buying cost of the items sold, before other costs.",
        "report_no_data": "There are no sales or expenses yet. Once you record them, this page will show a simple summary.",
        "dashboard_sales_trend": "Sales for the last 7 days",
        "dashboard_sales_trend_help": "Each bar shows the money recorded from sales that day.",
        "dashboard_payment_title": "How customers paid",
        "dashboard_cost_title": "Recorded costs",
        "dashboard_no_recent_sales": "No sales recorded in the last 7 days.",
        "dashboard_sales_alt": "Daily sales in Kenyan shillings over the last seven days.",
        "dashboard_payments_alt": "Sales totals grouped by payment method.",
        "dashboard_costs_alt": "Recorded stock and other business costs in Kenyan shillings.",
        "dashboard_products_alt": "Sales totals for the five products bringing in the most money.",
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
        "nav_reports": "📊  Dashibodi",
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
        "opening_stock": "Stoo ya kuanzia (kipimo kilichochaguliwa)",
        "low_stock_at": "Tahadhari ya stoo (kipimo kilichochaguliwa)",
        "buying_price": "Bei ya kununua kwa kipimo (KSh)",
        "selling_price": "Bei ya kuuza kwa kipimo (KSh)",
        "save_prod_btn": "Hifadhi bidhaa",
        "prod_pack_help": "Chagua kipimo cha kuhesabia bidhaa hii, kama kg, lita, gunia, chupa au kipande. Stoo, mauzo na mizigo itatumia kipimo hicho.",
        "prod_name_placeholder": "mf. Mafuta ya kupika 500 ml",
        "sales_title": "Rekodi mauzo",
        "sales_sub": "Rekodi mauzo haraka, chagua njia ya malipo, na usasishe stoo.",
        "new_sale_entry": "Ingiza mauzo mapya",
        "what_did_you_sell": "Umeuza nini?",
        "qty_sold": "Idadi iliyouzwa",
        "unit_price_lbl": "Bei ya kuuza kwa kipimo (KSh)",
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
        "qty_received": "Idadi iliyopokelewa",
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
        "reports_title": "Dashibodi ya biashara",
        "reports_sub": "Angalia hali ya {biz} kwa haraka.",
        "total_sales_rev": "Jumla ya mapato ya mauzo",
        "est_gross_profit": "Makadirio ya faida ghafi",
        "total_expenses": "Jumla ya matumizi",
        "net_cash_pos": "Salio halisi la fedha",
        "report_sales_total": "Pesa zilizopatikana kwa mauzo",
        "report_stock_cost": "Pesa zilizotumika kununua stoo",
        "report_other_cost": "Matumizi mengine ya biashara",
        "report_cash_left": "Makadirio ya pesa iliyobaki",
        "report_cash_help": "Mauzo ukitoa ununuzi wa stoo na matumizi mengine yaliyorekodiwa.",
        "report_cash_positive": "Baada ya stoo na matumizi yaliyorekodiwa, karibu {amount} imebaki.",
        "report_cash_negative": "Stoo na matumizi yaliyorekodiwa yanazidi mauzo kwa karibu {amount}.",
        "report_all_time": "Jumla inajumuisha rekodi zote tangu uanze kutumia Biashara.",
        "report_details": "Angalia maelezo rahisi zaidi",
        "report_payment": "Mauzo kwa njia ya malipo",
        "report_products": "Bidhaa zilizoingiza pesa nyingi zaidi",
        "report_expenses": "Matumizi ya biashara yalikuwa wapi",
        "report_profit": "Makadirio ya faida kwa bidhaa zilizouzwa",
        "report_profit_help": "Mauzo ukitoa bei ya kununua bidhaa zilizouzwa, kabla ya matumizi mengine.",
        "report_no_data": "Bado hakuna mauzo au matumizi. Ukiziingiza, ukurasa huu utaonyesha muhtasari rahisi.",
        "dashboard_sales_trend": "Mauzo ya siku 7 zilizopita",
        "dashboard_sales_trend_help": "Kila nguzo inaonyesha pesa zilizorekodiwa kutokana na mauzo ya siku hiyo.",
        "dashboard_payment_title": "Wateja walilipa vipi",
        "dashboard_cost_title": "Matumizi yaliyorekodiwa",
        "dashboard_no_recent_sales": "Hakuna mauzo yaliyorekodiwa katika siku 7 zilizopita.",
        "dashboard_sales_alt": "Mauzo ya kila siku kwa shilingi za Kenya katika siku saba zilizopita.",
        "dashboard_payments_alt": "Jumla ya mauzo kulingana na njia ya malipo.",
        "dashboard_costs_alt": "Gharama za stoo na biashara zilizorekodiwa kwa shilingi za Kenya.",
        "dashboard_products_alt": "Jumla ya mauzo ya bidhaa tano zilizoingiza pesa nyingi zaidi.",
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
account_name = str(st.user.get("given_name") or st.user.get("name") or "").strip()
account_first_name = account_name.split()[0] if account_name else "there"
offline_deletions = {
    "businesses": st.session_state.pop("_biashara_offline_removed_businesses", []),
    "products": st.session_state.pop("_biashara_offline_removed_products", []),
}

st.html(f"""
<script>
(() => {{
  const ownerKey = 'biashara-offline-active-owner-v1';
  const removals = {json.dumps(offline_deletions)};
  let hostWindow = window;
  try {{ hostWindow = window.parent; }} catch (_) {{}}
  try {{ hostWindow.localStorage.setItem(ownerKey, {json.dumps(owner_email)}); }} catch (_) {{}}
  for (const item of removals.businesses) {{
    if (item.owner_email !== {json.dumps(owner_email)}) continue;
    const key = 'biashara-offline-hidden-businesses-v1:' + item.owner_email.toLowerCase();
    try {{
      const hidden = new Set(JSON.parse(hostWindow.localStorage.getItem(key) || '[]').map(Number));
      hidden.add(Number(item.business_id));
      hostWindow.localStorage.setItem(key, JSON.stringify([...hidden]));
    }} catch (_) {{}}
  }}
  for (const item of removals.products) {{
    if (item.owner_email !== {json.dumps(owner_email)}) continue;
    const key = 'biashara-offline-hidden-products-v1:' + item.owner_email.toLowerCase() + ':' + item.business_id;
    try {{
      const hidden = new Set(JSON.parse(hostWindow.localStorage.getItem(key) || '[]').map(Number));
      hidden.add(Number(item.product_id));
      hostWindow.localStorage.setItem(key, JSON.stringify([...hidden]));
    }} catch (_) {{}}
  }}
  if (!hostWindow.__biasharaOwnerListenerInstalled) {{
    hostWindow.__biasharaOwnerListenerInstalled = true;
    hostWindow.document.addEventListener('click', (event) => {{
      const button = event.target.closest('button');
      if (button && /Switch or add Google account|Switch Google account|Badili akaunti ya Google/.test(button.textContent)) {{
        try {{ hostWindow.localStorage.removeItem(ownerKey); }} catch (_) {{}}
      }}
    }}, true);
  }}
}})();
</script>
""", unsafe_allow_javascript=True)


@st.cache_resource
def initialize_biashara_database(schema_fingerprint):
    setup_biashara.create_biashara_database()


# Re-run cached initialization whenever the database migration code changes.
schema_fingerprint = hashlib.sha256(
    (Path(__file__).parent / "setup_biashara.py").read_bytes()
).hexdigest()

try:
    initialize_biashara_database(schema_fingerprint)
except RuntimeError as error:
    st.error(str(error))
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


def quantity_unit_choices(business_type, product_name="", current_unit=""):
    shop = str(business_type or "").strip().casefold()
    product = str(product_name or "").strip().casefold()
    common = [
        "piece", "kg", "g", "mg", "tonne", "litre", "ml", "cl", "pack",
        "packet", "sachet", "bag", "sack", "box", "carton", "bottle", "jerrycan",
        "can", "bucket", "tin", "cup", "crate", "tray", "bunch", "dozen",
        "pair", "set", "portion", "metre", "cm", "mm", "inch", "foot",
        "roll", "coil", "length", "sheet", "square metre", "cubic metre",
    ]
    by_shop = {
        "cereal": ["kg", "g", "sack", "bag", "debe", "gorogoro", "tin", "cup", "packet", "bucket", "piece"],
        "grocery": ["piece", "kg", "g", "litre", "ml", "bottle", "packet", "bag", "tin", "crate", "bunch", "tray"],
        "hardware": ["piece", "pair", "set", "box", "packet", "bag", "kg", "g", "tonne", "metre", "cm", "mm", "inch", "foot", "roll", "sheet", "litre"],
        "electrical": ["piece", "pair", "set", "box", "pack", "metre", "cm", "mm", "inch", "foot", "roll", "coil", "length"],
        "retail shop": common + ["dozen", "carton", "crate", "roll", "metre"],
        "wholesale": ["piece", "carton", "crate", "box", "pack", "packet", "dozen", "kg", "g", "litre", "ml", "bag", "sack", "bottle", "jerrycan"],
        "clothing": ["piece", "pair", "set", "dozen", "metre", "roll", "pack"],
        "pharmacy": ["piece", "pack", "strip", "box", "bottle", "ml", "litre", "mg", "g", "tube"],
        "agrovet": ["piece", "kg", "g", "bag", "packet", "sachet", "bottle", "ml", "litre"],
        "restaurant": ["portion", "piece", "kg", "g", "litre", "ml", "bottle", "tray", "pack"],
        "cosmetics": ["piece", "pack", "box", "bottle", "ml", "litre", "tube", "sachet"],
    }
    choices = by_shop.get(shop, common + ["sack", "tin", "debe", "dozen", "carton", "metre", "roll", "sheet"])
    if any(word in product for word in ("maize", "rice", "beans", "flour", "cereal", "sugar", "wheat", "millet", "sorghum")):
        choices = ["kg", "g", "sack", "bag", "debe", "gorogoro", "tin", "cup", "packet", "bucket", "piece"] + choices
    elif any(word in product for word in ("oil", "milk", "water", "juice", "paint", "fuel", "soda")):
        choices = ["litre", "ml", "bottle", "jerrycan", "can", "carton"] + choices
    elif any(word in product for word in ("wire", "cable", "pipe", "rope", "chain", "hose")):
        choices = ["metre", "cm", "mm", "roll", "coil", "length", "piece"] + choices
    result = list(dict.fromkeys([*choices, "item"]))
    current_unit = str(current_unit or "").strip()
    if current_unit and current_unit.casefold() not in {item.casefold() for item in result}:
        result.append(current_unit)
    return result


def quantity_step(unit):
    discrete_units = {
        "item", "items", "piece", "pieces", "pc", "pcs", "pair", "pairs",
        "set", "sets", "box", "boxes", "pack", "packs", "packet", "packets",
        "sachet", "sachets", "bottle", "bottles", "jerrycan", "jerrycans", "can",
        "cans", "bag", "bags", "sack", "sacks", "debe", "debes", "gorogoro",
        "gorogoros", "tin", "tins", "cup", "cups", "bucket", "buckets", "tray",
        "trays", "crate", "crates", "carton", "cartons", "dozen", "sheet", "sheets",
        "portion", "portions",
    }
    return 1.0 if str(unit or "").strip().casefold() in discrete_units else 0.1


def quantity_unit_input(label, business_type, product_name, default, key):
    choices = quantity_unit_choices(business_type, product_name, default)
    custom_choice = "Other unit…"
    options = [*choices, custom_choice]
    default_value = str(default or "").strip()
    selected = st.selectbox(
        label,
        options,
        index=next(
            (index for index, value in enumerate(options) if value.casefold() == default_value.casefold()),
            0,
        ),
        key=f"{key}_choice",
        help=(
            "Suggestions depend on this shop and product. Choose Other unit to type any measurement you use."
            if lang == "en"
            else "Mapendekezo hutegemea aina ya biashara na bidhaa. Chagua kipimo kingine kuandika kipimo chochote unachotumia."
        ),
    )
    if selected == custom_choice:
        return st.text_input(
            "Type the unit" if lang == "en" else "Andika kipimo",
            value=default_value if default_value and default_value.casefold() not in {item.casefold() for item in choices} else "",
            placeholder="e.g. litres, 20-litre jerrycan, coil",
            key=f"{key}_custom",
        ).strip()
    return selected


def product_picker_label(product):
    attributes = product.get("attributes") or {}
    details = ", ".join(
        f"{name}: {value}"
        for name, value in attributes.items()
        if str(value or "").strip()
    ) if isinstance(attributes, dict) else ""
    unit = product.get("quantity_unit") or "item"
    label = product.get("product_name", "Product")
    if details:
        label += f" — {details}"
    label += f" ({product.get('stock_quantity', 0):g} {unit})"
    return label


# ---------- Database Helper Queries ----------
@st.cache_data(ttl=10, show_spinner=False)
def get_all_businesses(owner_email):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT business_id, business_name, business_type
            FROM businesses
            WHERE owner_email = %s
            ORDER BY business_id ASC
            """,
            (owner_email,),
        )
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


@st.cache_data(ttl=3, show_spinner=False)
def get_business_products(bid, owner_email):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT p.product_id, p.product_name, p.buying_price, p.selling_price,
                   p.stock_quantity, p.reorder_level, p.quantity_unit,
                   p.offline_product_id::text AS offline_product_id,
                   COALESCE((
                       SELECT jsonb_object_agg(bf.field_name, pfv.field_value)
                       FROM product_field_values pfv
                       JOIN business_fields bf ON bf.field_id = pfv.field_id
                       WHERE pfv.product_id = p.product_id
                   ), '{}'::jsonb) AS attributes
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
            SELECT v.sale_id, v.sale_day, v.sale_date, v.product_name, v.quantity_unit,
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
                   p.stock_quantity, p.reorder_level, p.quantity_unit,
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
                quantity_unit=product.get("quantity_unit", "item"),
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
                sale_item = {
                    "product_id": product_id,
                    "quantity": quantity,
                    "unit_price": unit_price,
                }
                if item.get("quantity_unit") is not None:
                    sale_item["quantity_unit"] = str(item["quantity_unit"])
                if item.get("unit_buying_price") is not None:
                    sale_item["unit_buying_price"] = float(item["unit_buying_price"])
                sale_items.append(sale_item)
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
                SELECT sale_id, sale_day, sale_date, product_name, quantity, quantity_unit,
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
                SELECT sale_id, sale_day, sale_date, product_name, quantity, quantity_unit,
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


def get_business_restocks(bid, owner_email, start_day, end_day):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT pu.purchase_id, pu.purchase_date::date AS purchase_day,
                   pu.purchase_date, p.product_name, pi.quantity_added,
                   COALESCE(pi.quantity_unit, p.quantity_unit, 'item') AS quantity_unit,
                   pi.unit_buying_price,
                   pi.quantity_added * pi.unit_buying_price AS line_total,
                   pu.notes
            FROM purchases pu
            JOIN businesses b ON b.business_id = pu.business_id
            JOIN purchase_items pi ON pi.purchase_id = pu.purchase_id
            JOIN products p ON p.product_id = pi.product_id
            WHERE pu.business_id = %s AND b.owner_email = %s
              AND pu.purchase_date >= %s AND pu.purchase_date < %s
            ORDER BY pu.purchase_date DESC, p.product_name
            """,
            (bid, owner_email, start_day, end_day),
        )
        rows = [dict(row) for row in cur.fetchall()]
        for row in rows:
            row["purchase_day"] = row["purchase_day"].isoformat()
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
        if st.session_state.get("business_selector") not in names:
            active_name = st.session_state.get("active_business")
            st.session_state["business_selector"] = active_name if active_name in names else names[0]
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
    page_labels = {page_name: label for label, page_name in pages.items()}

    def set_navigation_page(page_name):
        current_page = st.session_state.get("biashara_page", "Overview")
        if current_page != page_name:
            history = st.session_state.setdefault("_biashara_page_history", [])
            if not history or history[-1] != current_page:
                history.append(current_page)
            del history[:-20]
            st.session_state.setdefault("_biashara_forward_history", []).clear()
        st.session_state["biashara_page"] = page_name
        st.session_state["_biashara_last_page"] = page_name

    def navigate_to_page(page_name):
        set_navigation_page(page_name)

    def go_back():
        history = st.session_state.setdefault("_biashara_page_history", [])
        current_page = st.session_state.get("biashara_page", "Overview")
        forward = st.session_state.setdefault("_biashara_forward_history", [])
        if current_page != (history[-1] if history else "Overview"):
            forward.append(current_page)
        page_name = history.pop() if history else "Overview"
        st.session_state["biashara_page"] = page_name
        st.session_state["_biashara_last_page"] = page_name

    def go_forward():
        forward = st.session_state.setdefault("_biashara_forward_history", [])
        if not forward:
            return
        current_page = st.session_state.get("biashara_page", "Overview")
        st.session_state.setdefault("_biashara_page_history", []).append(current_page)
        page_name = forward.pop()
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
        st.session_state.setdefault("_biashara_forward_history", []).clear()
        st.session_state["_biashara_last_page"] = page
    with st.container(key="biashara_gesture_controls"):
        st.button("BIASHARASWIPEBACK", on_click=go_back, key="gesture_back")
        st.button("BIASHARASWIPEFORWARD", on_click=go_forward, key="gesture_forward")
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
    st.caption(f"Signed in as {owner_email}")
    st.caption(
        "Google will show accounts already on this phone. Choose one, or tap "
        "'Use another account' to add a different Google account."
        if lang == "en"
        else "Google itaonyesha akaunti zilizopo kwenye simu hii. Chagua moja, au gusa "
        "'Tumia akaunti nyingine' kuongeza akaunti tofauti."
    )
    st.button(
        "Switch or add Google account" if lang == "en" else "Badili au ongeza akaunti ya Google",
        on_click=st.login,
        use_container_width=True,
    )

if not biz and page not in ("Businesses", "Overview"):
    st.warning(t("warn_no_biz", lang))
    st.stop()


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
    greeting = (
        f"Hello, {account_first_name} 👋" if lang == "en"
        else f"Habari, {account_first_name} 👋"
    )
    if not biz:
        welcome = (
            "Welcome to Biashara. Add your first business to get started."
            if lang == "en"
            else "Karibu Biashara. Ongeza biashara yako ya kwanza ili kuanza."
        )
        page_header(greeting, welcome)
        a, b, c, d = st.columns(4)
        a.metric(t("todays_sales", lang), money(0))
        b.metric(t("todays_expenses", lang), money(0))
        c.metric(t("products_count", lang), 0)
        d.metric(t("low_stock_items", lang), 0)
        st.button(
            t("add_a_biz", lang),
            key="overview_add_first_business",
            type="primary",
            on_click=navigate_to_page,
            args=("Businesses",),
        )
        st.stop()

    page_header(greeting, t("overview_sub", lang, biz=biz["business_name"]))
    overview = get_business_overview_data(
        biz["business_id"], owner_email, date.today()
    )
    recent_sales = overview["recent_sales"]
    products = overview["products"]
    low_stock = [p for p in products if p["stock_quantity"] <= p["reorder_level"]]
    a, b = st.columns(2)
    c, d = st.columns(2)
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
                "sale_day", "product_name", "quantity", "quantity_unit", "unit_price", "total", "payment_method"
            ]].rename(
                columns={
                    "sale_day": "Date" if lang == "en" else "Tarehe",
                    "product_name": "Product" if lang == "en" else "Bidhaa",
                    "quantity": "Qty" if lang == "en" else "Idadi",
                    "quantity_unit": "Unit" if lang == "en" else "Kipimo",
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
                    unit = p.get("quantity_unit") or "item"
                    st.warning(f"**{p['product_name']}** — {p['stock_quantity']:g} {unit} left (Alert below {p['reorder_level']:g} {unit})")
                else:
                    unit = p.get("quantity_unit") or "kipimo"
                    st.warning(f"**{p['product_name']}** — Zimebaki {p['stock_quantity']:g} {unit} (Tahadhari chini ya {p['reorder_level']:g} {unit})")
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
                    f"Delete {business['business_name']}" if lang == "en" else f"Futa {business['business_name']}",
                    expanded=False,
                ):
                    st.error(
                        "This permanently deletes the business, products, sales, expenses, and restock history. Any unsynced offline sales for it will no longer sync."
                        if lang == "en"
                        else "Hii itafuta kabisa biashara, bidhaa, mauzo, matumizi na historia ya stoo. Mauzo ambayo hayajasawazishwa kutoka nje ya mtandao hayataweza kusawazishwa."
                    )
                    with st.form(f"delete_business_form_{business['business_id']}"):
                        typed_business_name = st.text_input(
                            "Type this business name to confirm" if lang == "en" else "Andika jina hili la biashara kuthibitisha",
                            key=f"delete_business_name_{business['business_id']}",
                        )
                        delete_business_clicked = st.form_submit_button(
                            "Permanently delete business" if lang == "en" else "Futa biashara kabisa",
                            type="secondary",
                            use_container_width=True,
                        )
                    if delete_business_clicked:
                        if typed_business_name.strip().casefold() != business["business_name"].strip().casefold():
                            st.error("The name does not match." if lang == "en" else "Jina uliloandika halilingani.")
                        else:
                            st.session_state.setdefault("_biashara_offline_removed_businesses", []).append(
                                {"owner_email": owner_email, "business_id": business["business_id"]}
                            )
                            operations.delete_business(business["business_id"], owner_email)
                            get_all_businesses.clear()
                            get_business_products.clear()
                            remaining = [item for item in businesses if item["business_id"] != business["business_id"]]
                            st.session_state.active_business = remaining[0]["business_name"] if remaining else ""
                            st.session_state.business_delete_notice = (
                                f"{business['business_name']} and its records have been deleted."
                                if lang == "en"
                                else f"{business['business_name']} na rekodi zake zimefutwa."
                            )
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
                ["Grocery", "Hardware", "Electrical", "Cereal", "Retail shop", "Wholesale", "Clothing", "Pharmacy", "Agrovet", "Restaurant", "Cosmetics", "Other"],
                key="new_business_type",
            )
            st.form_submit_button(
                t("add_biz_btn", lang), type="primary", use_container_width=True,
                on_click=add_business,
            )
    st.caption(t("biz_caption", lang))
    if st.session_state.get("business_delete_notice"):
        st.success(st.session_state.pop("business_delete_notice"))

# ============================================================
# 3. PRODUCTS & STOCK
# ============================================================
elif page == "Products":
    page_header(t("prod_title", lang), t("prod_sub", lang, biz=biz["business_name"]))
    products = get_business_products(biz["business_id"], owner_email)
    extra_fields = operations.get_business_fields(biz["business_id"], owner_email)
    product_field_values = operations.get_business_product_field_values(
        biz["business_id"], owner_email
    )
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
                "stock_quantity": "In stock" if lang == "en" else "Stoo",
                "reorder_level": "Alert below" if lang == "en" else "Tahadhari chini ya"
            })
            product_units = {int(p["product_id"]): p.get("quantity_unit") or "item" for p in products}
            df.insert(
                df.columns.get_loc("In stock" if lang == "en" else "Stoo") + 1,
                "Unit" if lang == "en" else "Kipimo",
                df["ID"].map(product_units),
            )
            for field_name in extra_fields:
                df[field_name] = df["ID"].map(
                    lambda product_id: product_field_values.get(int(product_id), {}).get(field_name, "")
                )
            st.dataframe(df, use_container_width=True, hide_index=True)
            with st.expander("＋ Add stock" if lang == "en" else "＋ Ongeza stoo"):
                products_by_id = {int(item["product_id"]): item for item in products}
                stock_product_id = st.selectbox(
                    "Choose product" if lang == "en" else "Chagua bidhaa",
                    list(products_by_id),
                    format_func=lambda product_id: product_picker_label(products_by_id[product_id]),
                    key=f"quick_restock_product_{biz['business_id']}",
                )
                stock_product = products_by_id[stock_product_id]
                stock_unit = stock_product.get("quantity_unit") or "item"
                st.caption(
                    f"Current stock: {stock_product['stock_quantity']:g} {stock_unit}. Add stock in the same unit."
                    if lang == "en"
                    else f"Stoo ya sasa: {stock_product['stock_quantity']:g} {stock_unit}. Ongeza kwa kipimo hicho hicho."
                )
                with st.form(f"quick_restock_form_{biz['business_id']}"):
                    add_stock_quantity = st.number_input(
                        f"Quantity to add ({stock_unit})" if lang == "en" else f"Kiasi cha kuongeza ({stock_unit})",
                        min_value=0.01,
                        value=1.0,
                        step=quantity_step(stock_unit),
                        key=f"quick_restock_quantity_{biz['business_id']}_{stock_product_id}",
                    )
                    add_stock_cost = st.number_input(
                        f"Buying price per {stock_unit} (KSh)" if lang == "en" else f"Bei ya kununua kwa {stock_unit} (KSh)",
                        min_value=0.0,
                        value=float(stock_product["buying_price"]),
                        step=1.0,
                        key=f"quick_restock_cost_{biz['business_id']}_{stock_product_id}",
                    )
                    add_stock_notes = st.text_input(
                        "Supplier or delivery note" if lang == "en" else "Msambazaji au maelezo ya mzigo"
                    )
                    save_added_stock = st.form_submit_button(
                        "Add to stock" if lang == "en" else "Ongeza stoo",
                        type="primary",
                        use_container_width=True,
                    )
                if save_added_stock:
                    try:
                        operations.record_purchase(
                            business_id=biz["business_id"],
                            purchase_items_list=[{
                                "product_id": stock_product_id,
                                "quantity_added": add_stock_quantity,
                                "unit_buying_price": add_stock_cost,
                            }],
                            owner_email=owner_email,
                            notes=add_stock_notes.strip() or "Quick stock addition",
                            lang=lang,
                        )
                    except (PermissionError, ValueError) as error:
                        st.error(str(error))
                    else:
                        get_business_products.clear()
                        st.session_state.product_edit_notice = (
                            f"Added {add_stock_quantity:g} {stock_unit} of {stock_product['product_name']}."
                            if lang == "en"
                            else f"Imeongezwa {add_stock_quantity:g} {stock_unit} ya {stock_product['product_name']}."
                        )
                        st.rerun()
            with st.expander("Edit a product" if lang == "en" else "Hariri bidhaa"):
                selected_edit_id = st.selectbox(
                    "Choose a product to edit" if lang == "en" else "Chagua bidhaa ya kuhariri",
                    list(products_by_id),
                    format_func=lambda product_id: product_picker_label(products_by_id[product_id]),
                    key=f"edit_product_select_{biz['business_id']}",
                )
                selected_edit_product = products_by_id[selected_edit_id]
                edited_name = st.text_input(
                    "Product name" if lang == "en" else "Jina la bidhaa",
                    value=selected_edit_product["product_name"],
                    key=f"edit_product_name_{selected_edit_id}",
                )
                edited_unit = quantity_unit_input(
                    "Quantity unit" if lang == "en" else "Kipimo cha idadi",
                    biz["business_type"],
                    edited_name,
                    selected_edit_product.get("quantity_unit") or "item",
                    f"edit_product_unit_{selected_edit_id}",
                )
                with st.form(f"edit_product_form_{biz['business_id']}_{selected_edit_id}"):
                    st.caption(
                        "Sync offline sales before changing the unit. Current stock will use the selected unit; old transactions keep their recorded units."
                        if lang == "en"
                        else "Sawazisha mauzo ya nje ya mtandao kabla ya kubadilisha kipimo. Stoo ya sasa itatumia kipimo kipya; miamala ya zamani itahifadhi vipimo vyake."
                    )
                    edit_col1, edit_col2 = st.columns(2)
                    edited_stock = edit_col1.number_input(
                        f"Current stock ({edited_unit.strip() or 'unit'})" if lang == "en" else f"Stoo ya sasa ({edited_unit.strip() or 'kipimo'})",
                        min_value=0.0,
                        value=float(selected_edit_product["stock_quantity"]),
                        step=quantity_step(edited_unit),
                    )
                    edited_reorder = edit_col2.number_input(
                        f"Low-stock alert ({edited_unit.strip() or 'unit'})" if lang == "en" else f"Tahadhari ya stoo ({edited_unit.strip() or 'kipimo'})",
                        min_value=0.0,
                        value=float(selected_edit_product["reorder_level"]),
                        step=quantity_step(edited_unit),
                    )
                    edit_col3, edit_col4 = st.columns(2)
                    edited_buying_price = edit_col3.number_input(
                        f"Buying price per {edited_unit.strip() or 'unit'} (KSh)" if lang == "en" else f"Bei ya kununua kwa {edited_unit.strip() or 'kipimo'} (KSh)",
                        min_value=0.0,
                        value=float(selected_edit_product["buying_price"]),
                        step=1.0,
                    )
                    edited_selling_price = edit_col4.number_input(
                        f"Selling price per {edited_unit.strip() or 'unit'} (KSh)" if lang == "en" else f"Bei ya kuuza kwa {edited_unit.strip() or 'kipimo'} (KSh)",
                        min_value=0.0,
                        value=float(selected_edit_product["selling_price"]),
                        step=1.0,
                    )
                    edited_fields = {}
                    for index, field_name in enumerate(extra_fields):
                        field_value = product_field_values.get(selected_edit_id, {}).get(field_name, "")
                        edited_fields[field_name] = st.text_input(
                            field_name,
                            value=field_value,
                            key=f"edit_product_attribute_{selected_edit_id}_{index}",
                        )
                    update_product_clicked = st.form_submit_button(
                        "Save product changes" if lang == "en" else "Hifadhi mabadiliko",
                        type="primary",
                        use_container_width=True,
                    )
                if update_product_clicked:
                    try:
                        operations.update_product_with_custom_fields(
                            business_id=biz["business_id"],
                            product_id=selected_edit_id,
                            product_name=edited_name,
                            buying_price=edited_buying_price,
                            selling_price=edited_selling_price,
                            stock_quantity=edited_stock,
                            reorder_level=edited_reorder,
                            quantity_unit=edited_unit,
                            owner_email=owner_email,
                            custom_fields=edited_fields,
                        )
                    except ValueError as error:
                        st.error(str(error))
                    else:
                        get_business_products.clear()
                        st.session_state.product_edit_notice = (
                            f"{edited_name.strip()} was updated."
                            if lang == "en"
                            else f"{edited_name.strip()} imesasishwa."
                        )
                        st.rerun()
            with st.expander("Delete a product" if lang == "en" else "Futa bidhaa"):
                st.warning(
                    "Products already used in sales or restocks are protected so their history stays complete. Sync any offline sales before deleting a product."
                    if lang == "en"
                    else "Bidhaa zilizotumika kwenye mauzo au kuongeza stoo zinalindwa ili historia ibaki kamili. Sawazisha mauzo ya nje ya mtandao kabla ya kufuta bidhaa."
                )
                products_by_id = {int(item["product_id"]): item for item in products}
                with st.form(f"delete_product_form_{biz['business_id']}"):
                    selected_product_id = st.selectbox(
                        "Product" if lang == "en" else "Bidhaa",
                        list(products_by_id),
                        format_func=lambda product_id: product_picker_label(products_by_id[product_id]),
                        key=f"delete_product_select_{biz['business_id']}",
                    )
                    typed_product_name = st.text_input(
                        "Type the product name to confirm" if lang == "en" else "Andika jina la bidhaa kuthibitisha",
                        key=f"delete_product_name_{biz['business_id']}",
                    )
                    delete_product_clicked = st.form_submit_button(
                        "Delete product" if lang == "en" else "Futa bidhaa",
                        use_container_width=True,
                    )
                if delete_product_clicked:
                    chosen_product = products_by_id[selected_product_id]
                    if typed_product_name.strip().casefold() != chosen_product["product_name"].strip().casefold():
                        st.error("The name does not match." if lang == "en" else "Jina uliloandika halilingani.")
                    else:
                        try:
                            operations.delete_product(biz["business_id"], selected_product_id, owner_email)
                        except ValueError as error:
                            st.error(str(error))
                        else:
                            get_business_products.clear()
                            st.session_state.setdefault("_biashara_offline_removed_products", []).append(
                                {
                                    "owner_email": owner_email,
                                    "business_id": biz["business_id"],
                                    "product_id": selected_product_id,
                                }
                            )
                            st.session_state.product_delete_notice = (
                                f"{chosen_product['product_name']} has been deleted."
                                if lang == "en"
                                else f"{chosen_product['product_name']} imefutwa."
                            )
                            st.rerun()
        else:
            st.info(t("no_prods_yet", lang))
        if st.session_state.get("product_delete_notice"):
            st.success(st.session_state.pop("product_delete_notice"))
        if st.session_state.get("product_edit_notice"):
            st.success(st.session_state.pop("product_edit_notice"))
    with tab2:
        add_product_name_key = f"add_product_name_{biz['business_id']}"
        reset_add_form = st.session_state.pop("_reset_add_product_form", False)
        if reset_add_form:
            st.session_state[add_product_name_key] = ""
            st.session_state[f"add_product_unit_{biz['business_id']}_choice"] = quantity_unit_choices(
                biz["business_type"], "", ""
            )[0]
            st.session_state[f"add_product_unit_{biz['business_id']}_custom"] = ""
        name = st.text_input(
            t("prod_name_lbl", lang),
            placeholder=t("prod_name_placeholder", lang),
            key=add_product_name_key,
        )
        quantity_unit = quantity_unit_input(
            "Quantity unit" if lang == "en" else "Kipimo cha idadi",
            biz["business_type"],
            name,
            "",
            f"add_product_unit_{biz['business_id']}",
        )
        unit_label = quantity_unit.strip() or ("unit" if lang == "en" else "kipimo")
        st.caption(
            f"Stock, alert levels, buying price and selling price below use {unit_label}."
            if lang == "en"
            else f"Stoo, tahadhari, bei ya kununua na kuuza hapa chini zitatumia {unit_label}."
        )
        st.caption(t("prod_pack_help", lang))
        with st.form("add_product", clear_on_submit=True):
            col1, col2 = st.columns(2)
            qty = col1.number_input(f"Opening stock ({unit_label})" if lang == "en" else f"Stoo ya mwanzo ({unit_label})", min_value=0.0, step=quantity_step(quantity_unit), value=10.0)
            reorder = col2.number_input(f"Low-stock alert at ({unit_label})" if lang == "en" else f"Tahadhari ya stoo chini ya ({unit_label})", min_value=0.0, step=quantity_step(quantity_unit), value=5.0)
            col3, col4 = st.columns(2)
            buy = col3.number_input(f"Buying price per {unit_label} (KSh)" if lang == "en" else f"Bei ya kununua kwa {unit_label} (KSh)", min_value=0.0, step=1.0)
            sell = col4.number_input(f"Selling price per {unit_label} (KSh)" if lang == "en" else f"Bei ya kuuza kwa {unit_label} (KSh)", min_value=0.0, step=1.0)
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
                elif not quantity_unit.strip():
                    st.error("Please enter the unit, such as kg or piece." if lang == "en" else "Tafadhali weka kipimo, kama kg au kipande.")
                else:
                    if sell < buy:
                        st.warning("Note: Selling price is lower than buying price." if lang == "en" else "Angalizo: Bei ya kuuza ni ndogo kuliko bei ya kununua.")
                    try:
                        operations.add_product_with_custom_fields(
                            business_id=biz["business_id"],
                            product_name=name.strip(),
                            buying_price=buy,
                            selling_price=sell,
                            stock_quantity=qty,
                            owner_email=owner_email,
                            reorder_level=reorder,
                            quantity_unit=quantity_unit.strip(),
                            custom_fields=extras if extras else None
                        )
                    except ValueError as error:
                        st.error(str(error))
                    else:
                        get_business_products.clear()
                        st.session_state["_reset_add_product_form"] = True
                        st.success(f"'{name.strip()}' saved to database." if lang == "en" else f"'{name.strip()}' imehifadhiwa.")
                        st.rerun()
    with tab3:
        st.markdown("### Give this business its own product fields" if lang == "en" else "### Weka sifa maalum za bidhaa")
        st.caption("For example: brand, size, wattage, grain variety, colour or model." if lang == "en" else "Kwa mfano: kampuni, ukubwa, rangi au aina.")
        st.caption(
            "This list is for extra details. A measurement like kg or litres belongs to a product; change it under Edit a product."
            if lang == "en"
            else "Orodha hii ni ya maelezo ya ziada. Kipimo kama kg au lita ni cha bidhaa; kibadilishe kwenye Hariri bidhaa."
        )
        current = extra_fields
        if current:
            st.write(("Current attributes: **" if lang == "en" else "Sifa za sasa: **") + ", ".join(current) + "**")
            with st.expander("Edit or delete an attribute" if lang == "en" else "Hariri au futa sifa"):
                selected_attribute = st.selectbox(
                    "Choose attribute" if lang == "en" else "Chagua sifa",
                    current,
                    key=f"manage_attribute_{biz['business_id']}",
                )
                with st.form(f"rename_attribute_{biz['business_id']}"):
                    renamed_attribute = st.text_input(
                        "New attribute name" if lang == "en" else "Jina jipya la sifa",
                        value=selected_attribute,
                        key=f"rename_attribute_value_{biz['business_id']}_{selected_attribute}",
                    )
                    rename_attribute_clicked = st.form_submit_button(
                        "Save attribute name" if lang == "en" else "Hifadhi jina la sifa",
                        type="primary",
                    )
                if rename_attribute_clicked:
                    try:
                        operations.rename_business_field(
                            biz["business_id"], selected_attribute, renamed_attribute, owner_email
                        )
                    except ValueError as error:
                        st.error(str(error))
                    else:
                        get_business_products.clear()
                        st.success(
                            "Attribute renamed. Existing product values were kept."
                            if lang == "en"
                            else "Sifa imepewa jina jipya. Thamani za bidhaa zimehifadhiwa."
                        )
                        st.rerun()
                st.warning(
                    "Deleting an attribute also deletes its saved value from every product in this business."
                    if lang == "en"
                    else "Kufuta sifa pia kunafuta thamani yake iliyohifadhiwa kwa kila bidhaa ya biashara hii."
                )
                confirm_attribute_delete = st.checkbox(
                    "I understand; delete this attribute and its saved values"
                    if lang == "en"
                    else "Nimeelewa; futa sifa hii na thamani zake",
                    key=f"delete_attribute_confirm_{biz['business_id']}_{selected_attribute}",
                )
                delete_attribute_clicked = st.button(
                    "Delete selected attribute" if lang == "en" else "Futa sifa iliyochaguliwa",
                    key=f"delete_attribute_button_{biz['business_id']}_{selected_attribute}",
                    disabled=not confirm_attribute_delete,
                )
                if delete_attribute_clicked and confirm_attribute_delete:
                    try:
                        operations.delete_business_field(
                            biz["business_id"], selected_attribute, owner_email
                        )
                    except ValueError as error:
                        st.error(str(error))
                    else:
                        get_business_products.clear()
                        st.success(
                            f"'{selected_attribute}' was deleted from this business."
                            if lang == "en"
                            else f"'{selected_attribute}' imefutwa kwa biashara hii."
                        )
                        st.rerun()
        else:
            st.info("No custom attributes added yet for this shop." if lang == "en" else "Hakuna sifa maalum zilizoongezwa bado.")
        attribute_input_version = st.session_state.get(
            f"attribute_input_version_{biz['business_id']}", 0
        )
        attribute_input_key = (
            f"new_attribute_{biz['business_id']}_{attribute_input_version}"
        )
        attr = st.text_input(
            "New attribute" if lang == "en" else "Sifa mpya",
            placeholder="e.g. Brand",
            key=attribute_input_key,
        )
        if st.button(
            "＋ Add attribute" if lang == "en" else "＋ Ongeza sifa",
            type="primary",
            key=f"add_attribute_button_{biz['business_id']}",
        ):
            normalized_attr = attr.strip()
            if not normalized_attr:
                st.error("Enter an attribute name." if lang == "en" else "Weka jina la sifa.")
            elif normalized_attr.casefold() in {x.casefold() for x in current}:
                st.warning("That attribute already exists." if lang == "en" else "Sifa hiyo tayari ipo.")
            else:
                try:
                    operations.register_business_fields(
                        biz["business_id"], [normalized_attr], owner_email
                    )
                except Exception as error:
                    st.error(
                        f"Could not add this attribute: {error}"
                        if lang == "en"
                        else f"Imeshindikana kuongeza sifa hii: {error}"
                    )
                else:
                    get_business_products.clear()
                    st.session_state[
                        f"attribute_input_version_{biz['business_id']}"
                    ] = attribute_input_version + 1
                    st.success(f"'{normalized_attr}' will now appear when adding products." if lang == "en" else f"'{normalized_attr}' itaonekana sasa ukiongeza bidhaa.")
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
            products_by_id = {int(product["product_id"]): product for product in products}
            chosen_product_id = st.selectbox(
                t("what_did_you_sell", lang),
                list(products_by_id),
                format_func=lambda product_id: product_picker_label(products_by_id[product_id]),
            )
            chosen_product = products_by_id[chosen_product_id]
            if lang == "en":
                st.caption(
                    f"Available: **{chosen_product['stock_quantity']:g} {chosen_product.get('quantity_unit') or 'item'}** • "
                    f"Standard price: **{money(chosen_product['selling_price'])}** per {chosen_product.get('quantity_unit') or 'item'}"
                )
            else:
                st.caption(
                    f"Zilizopo: **{chosen_product['stock_quantity']:g} {chosen_product.get('quantity_unit') or 'kipimo'}** • "
                    f"Bei ya kawaida: **{money(chosen_product['selling_price'])}** kwa {chosen_product.get('quantity_unit') or 'kipimo'}"
                )
            with st.form("record_sale_form", clear_on_submit=True):
                quantity_unit = chosen_product.get("quantity_unit") or "item"
                qty = st.number_input(f"Quantity sold ({quantity_unit})" if lang == "en" else f"Idadi iliyouzwa ({quantity_unit})", min_value=0.01, value=1.0, step=quantity_step(quantity_unit), key=f"sale_quantity_{chosen_product_id}")
                unit_price = st.number_input(
                    f"Selling price per {quantity_unit} (KSh)"
                    if lang == "en"
                    else f"Bei ya kuuza kwa {quantity_unit} (KSh)",
                    min_value=0.0,
                    value=float(chosen_product["selling_price"]),
                    step=1.0,
                    key=f"sale_unit_price_{chosen_product_id}",
                )
                payment_options = ["Cash", "M-Pesa", "Visa / Card", "Bank Transfer"]
                payment_method = st.selectbox(get_text("payment_method", lang=lang), payment_options)
                payment_reference = st.text_input(
                    get_text("payment_ref", lang=lang),
                    placeholder="e.g., QGH87XYZ12 (Required for M-Pesa/Card)"
                )
                clean_ref = payment_reference.strip().upper() if payment_reference else ""
                if payment_method == "Cash" and clean_ref:
                    payment_method = "M-Pesa"
                total = qty * unit_price
                if lang == "en":
                    st.info(f"Sale total: **{money(total)}** | Paid via: **{payment_method}**")
                else:
                    st.info(f"Jumla ya mauzo: **{money(total)}** | Malipo: **{payment_method}**")
                submit = st.form_submit_button(t("confirm_sale_btn", lang), type="primary", use_container_width=True)
                if submit:
                    if qty > chosen_product["stock_quantity"]:
                        st.error(f"Insufficient stock. Only {chosen_product['stock_quantity']:g} {quantity_unit} available." if lang == "en" else f"Stoo haitoshi. Zimebaki {chosen_product['stock_quantity']:g} {quantity_unit} pekee.")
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
                        try:
                            sale_id = operations.record_sale_secure(
                                business_id=biz["business_id"],
                                sale_items_list=sale_items,
                                owner_email=owner_email,
                                payment_method=payment_method,
                                payment_reference=clean_ref or None,
                                lang=lang
                            )
                        except ValueError as error:
                            st.error(str(error))
                        else:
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
                "sale_day", "product_name", "quantity", "quantity_unit", "unit_price", "total", "payment_method", "payment_reference"
            ]].rename(
                columns={
                    "sale_day": "Date" if lang == "en" else "Tarehe",
                    "product_name": "Product" if lang == "en" else "Bidhaa",
                    "quantity": "Qty" if lang == "en" else "Idadi",
                    "quantity_unit": "Unit" if lang == "en" else "Kipimo",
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
        products_by_id = {int(product["product_id"]): product for product in products}
        chosen_product_id = st.selectbox(
            t("select_prod_restock", lang),
            list(products_by_id),
            format_func=lambda product_id: product_picker_label(products_by_id[product_id]),
        )
        chosen_p = products_by_id[chosen_product_id]
        with st.form("restock_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            quantity_unit = chosen_p.get("quantity_unit") or "item"
            qty_added = c1.number_input(f"Quantity received ({quantity_unit})" if lang == "en" else f"Idadi iliyopokelewa ({quantity_unit})", min_value=0.01, value=10.0, step=quantity_step(quantity_unit), key=f"restock_quantity_{chosen_product_id}")
            buy_cost = c2.number_input(
                f"Buying price per {quantity_unit} (KSh)" if lang == "en" else f"Bei ya kununua kwa {quantity_unit} (KSh)",
                min_value=0.0,
                value=float(chosen_p["buying_price"]),
                step=1.0,
                key=f"restock_cost_{chosen_product_id}",
            )
            notes = st.text_input(t("delivery_note", lang), placeholder="e.g. Wholesale delivery")
            submit = st.form_submit_button(t("confirm_restock_btn", lang), type="primary")
            if submit:
                try:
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
                except (PermissionError, ValueError) as error:
                    st.error(str(error))
                else:
                    get_business_products.clear()
                    st.success(f"Added {qty_added:g} {quantity_unit} of {chosen_p['product_name']} to stock." if lang == "en" else f"Zimeongezwa {qty_added:g} {quantity_unit} ya {chosen_p['product_name']} kwenye stoo.")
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
    next_day = chosen_date + timedelta(days=1)
    month_start = chosen_date.replace(day=1)
    next_month_start = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
    daily_restocks = get_business_restocks(
        biz["business_id"], owner_email, chosen_date, next_day
    )
    month_restocks = get_business_restocks(
        biz["business_id"], owner_email, month_start, next_month_start
    )
    sales_sum = sum(s["total"] for s in sales)
    exp_sum = sum(e["amount"] for e in expenses)
    daily_restock_total = sum(float(row["line_total"]) for row in daily_restocks)
    month_restock_total = sum(float(row["line_total"]) for row in month_restocks)
    a, b = st.columns(2)
    a.metric(t("sales_on_date", lang), money(sales_sum))
    b.metric(t("exp_on_date", lang), money(exp_sum))
    c, d = st.columns(2)
    c.metric("Restock costs" if lang == "en" else "Gharama za kuongeza stoo", money(daily_restock_total))
    d.metric(
        "Left after expenses and restocks" if lang == "en" else "Salio baada ya matumizi na stoo",
        money(sales_sum - exp_sum - daily_restock_total),
    )
    st.caption("Daily totals include recorded restocks. The monthly section follows the month of the selected date." if lang == "en" else "Jumla ya siku inajumuisha bidhaa zilizoongezwa stoo. Sehemu ya mwezi hutumia mwezi wa tarehe iliyochaguliwa.")
    with st.expander("See sales for this date" if lang == "en" else "Angalia mauzo ya tarehe hii", expanded=True):
        if sales:
            sales_df = pd.DataFrame(sales)[
                ["sale_date", "product_name", "quantity", "quantity_unit", "unit_price", "total", "payment_method", "payment_reference"]
            ].copy()
            sales_df["payment_details"] = [
                f"{method} — {reference}"
                if method != "Cash" and reference
                else method
                for method, reference in zip(
                    sales_df["payment_method"], sales_df["payment_reference"]
                )
            ]
            sales_df = sales_df.drop(columns=["payment_method", "payment_reference"]).rename(
                columns={
                    "sale_date": t("sales_col_date", lang),
                    "product_name": t("sales_col_product", lang),
                    "quantity": t("sales_col_quantity", lang),
                    "quantity_unit": "Unit" if lang == "en" else "Kipimo",
                    "unit_price": t("sales_col_unit_price", lang),
                    "total": t("sales_col_total", lang),
                    "payment_details": t("sales_col_payment", lang),
                }
            )
            st.dataframe(
                sales_df,
                use_container_width=True,
                hide_index=True
            )
        else:
            st.write("No sales recorded on this date." if lang == "en" else "Hakuna mauzo yaliyorekodiwa tarehe hii.")
    with st.expander("Restocks for this date" if lang == "en" else "Bidhaa zilizoongezwa tarehe hii", expanded=True):
        st.metric("Total restock cost" if lang == "en" else "Jumla ya gharama ya stoo", money(daily_restock_total))
        if daily_restocks:
            restock_df = pd.DataFrame(daily_restocks)[
                ["purchase_date", "product_name", "quantity_added", "quantity_unit", "unit_buying_price", "line_total", "notes"]
            ].rename(columns={
                "purchase_date": "Time" if lang == "en" else "Muda",
                "product_name": "Product" if lang == "en" else "Bidhaa",
                "quantity_added": "Quantity added" if lang == "en" else "Kiasi kilichoongezwa",
                "quantity_unit": "Unit" if lang == "en" else "Kipimo",
                "unit_buying_price": "Cost per unit (KSh)" if lang == "en" else "Gharama kwa kipimo (KSh)",
                "line_total": "Restock cost (KSh)" if lang == "en" else "Gharama ya stoo (KSh)",
                "notes": "Supplier / note" if lang == "en" else "Msambazaji / maelezo",
            })
            st.dataframe(restock_df, use_container_width=True, hide_index=True)
        else:
            st.write("No restocks recorded on this date." if lang == "en" else "Hakuna bidhaa zilizoongezwa tarehe hii.")
    with st.expander("See expenses for this date" if lang == "en" else "Angalia matumizi ya tarehe hii", expanded=True):
        if expenses:
            st.dataframe(
                pd.DataFrame(expenses)[["expense_date", "category", "description", "amount"]],
                use_container_width=True,
                hide_index=True
            )
        else:
            st.write("No expenses recorded on this date." if lang == "en" else "Hakuna matumizi yaliyorekodiwa tarehe hii.")
    month_title = chosen_date.strftime("%B %Y")
    with st.expander(
        f"Restocks this month — {month_title}" if lang == "en" else f"Stoo iliyoongezwa mwezi huu — {month_title}",
        expanded=True,
    ):
        st.metric("Restock costs this month" if lang == "en" else "Gharama ya stoo mwezi huu", money(month_restock_total))
        if month_restocks:
            month_df = pd.DataFrame(month_restocks)
            monthly_products = (
                month_df.groupby(["product_name", "quantity_unit"], as_index=False)
                .agg(quantity_added=("quantity_added", "sum"), restock_cost=("line_total", "sum"))
                .rename(columns={
                    "product_name": "Product" if lang == "en" else "Bidhaa",
                    "quantity_unit": "Unit" if lang == "en" else "Kipimo",
                    "quantity_added": "Quantity added" if lang == "en" else "Kiasi kilichoongezwa",
                    "restock_cost": "Restock cost (KSh)" if lang == "en" else "Gharama ya stoo (KSh)",
                })
            )
            st.dataframe(monthly_products, use_container_width=True, hide_index=True)
        else:
            st.write("No restocks recorded this month." if lang == "en" else "Hakuna bidhaa zilizoongezwa mwezi huu.")

# ============================================================
# 8. REPORTS
# ============================================================
elif page == "Reports":
    page_header(t("reports_title", lang), t("reports_sub", lang, biz=biz["business_name"]))
    report_data = get_business_report_data(biz["business_id"], owner_email)
    summary = report_data["summary"]
    top_products = report_data["top_products"]
    payment_methods = report_data["payment_methods"]
    expenses_by_category = report_data["expenses_by_category"]
    total_sales = summary.get("total_revenue", 0.0) if summary else 0.0
    total_expenses = summary.get("total_expenses", 0.0) if summary else sum(row["amount"] for row in expenses_by_category)
    total_restocks = summary.get("total_restock_cost", 0.0) if summary else 0.0
    total_sales = total_sales if total_sales is not None else 0.0
    total_expenses = total_expenses if total_expenses is not None else 0.0
    total_restocks = total_restocks if total_restocks is not None else 0.0
    total_profit = report_data["total_profit"]
    money_left = total_sales - total_expenses - total_restocks
    st.caption(t("report_all_time", lang))
    with st.container(border=True):
        st.metric(
            t("report_cash_left", lang), money(money_left),
            help=t("report_cash_help", lang),
        )
        if not (total_sales or total_expenses or total_restocks):
            st.info(t("report_no_data", lang))
        elif money_left >= 0:
            st.success(t("report_cash_positive", lang, amount=money(money_left)))
        else:
            st.warning(t("report_cash_negative", lang, amount=money(abs(money_left))))

    sales_col, stock_col = st.columns(2)
    costs_col, profit_col = st.columns(2)
    sales_col.metric(t("report_sales_total", lang), money(total_sales))
    stock_col.metric(t("report_stock_cost", lang), money(total_restocks))
    costs_col.metric(t("report_other_cost", lang), money(total_expenses))
    profit_col.metric(
        t("report_profit", lang), money(total_profit),
        help=t("report_profit_help", lang),
    )

    st.markdown(f"### {t('dashboard_sales_trend', lang)}")
    st.caption(t("dashboard_sales_trend_help", lang))
    today = date.today()
    chart_days = pd.date_range(end=pd.Timestamp(today), periods=7, freq="D")
    daily_sales = pd.DataFrame(report_data["daily_sales"])
    if not daily_sales.empty:
        daily_sales["sale_day"] = pd.to_datetime(daily_sales["sale_day"])
        daily_sales["total"] = pd.to_numeric(daily_sales["total"], errors="coerce").fillna(0)
        daily_sales = daily_sales[
            daily_sales["sale_day"].dt.date >= chart_days[0].date()
        ]
        daily_sales = daily_sales[
            daily_sales["sale_day"].dt.date <= chart_days[-1].date()
        ]
        daily_sales = daily_sales.groupby(daily_sales["sale_day"].dt.normalize())["total"].sum()
    else:
        daily_sales = pd.Series(dtype="float64")
    recent_sales = pd.DataFrame(
        {"Sales (KSh)" if lang == "en" else "Mauzo (KSh)": daily_sales.reindex(chart_days, fill_value=0)},
        index=chart_days,
    )
    if float(recent_sales.iloc[:, 0].sum()) > 0:
        st.bar_chart(recent_sales, width="stretch", alt=t("dashboard_sales_alt", lang))
    else:
        st.info(t("dashboard_no_recent_sales", lang))

    chart_left, chart_right = st.columns(2)
    with chart_left:
        st.markdown(f"#### {t('dashboard_payment_title', lang)}")
        if payment_methods:
            payment_chart = pd.DataFrame(payment_methods)
            payment_chart["total"] = pd.to_numeric(payment_chart["total"], errors="coerce").fillna(0)
            payment_chart = payment_chart.set_index("payment_method")[["total"]]
            payment_chart.columns = ["Sales (KSh)" if lang == "en" else "Mauzo (KSh)"]
            st.bar_chart(payment_chart, width="stretch", alt=t("dashboard_payments_alt", lang))
        else:
            st.caption(t("dashboard_no_recent_sales", lang))
    with chart_right:
        st.markdown(f"#### {t('dashboard_cost_title', lang)}")
        cost_rows = [
            {"Cost": t("report_stock_cost", lang), "Amount": float(total_restocks or 0)},
            {"Cost": t("report_other_cost", lang), "Amount": float(total_expenses or 0)},
        ]
        cost_chart = pd.DataFrame(cost_rows).set_index("Cost")
        cost_chart.columns = ["KSh"]
        st.bar_chart(cost_chart, width="stretch", alt=t("dashboard_costs_alt", lang))

    if top_products:
        st.markdown(f"#### {t('report_products', lang)}")
        product_chart = pd.DataFrame(top_products[:5])
        product_chart["total"] = pd.to_numeric(product_chart["total"], errors="coerce").fillna(0)
        product_chart = product_chart.set_index("product_name")[["total"]]
        product_chart.columns = ["Sales (KSh)" if lang == "en" else "Mauzo (KSh)"]
        st.bar_chart(product_chart, width="stretch", alt=t("dashboard_products_alt", lang))
