const DB_NAME = "biashara-offline";
const DB_VERSION = 2;
const CATALOGS = "catalogs";
const SALES = "sales";
const PRODUCTS = "products";
const PAYMENT_METHODS = ["Cash", "M-Pesa", "Visa / Card", "Bank Transfer"];

const state = {
  authenticated: false,
  email: null,
  csrfToken: null,
  businesses: [],
  business: null,
  products: [],
  catalog: null,
  view: "overview",
  cart: [],
  installPrompt: null,
  sales: [],
};
const productsBySuggestion = new Map();

class APIError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.status = status;
  }
}

function openDatabase() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, DB_VERSION);
    request.onupgradeneeded = () => {
      const database = request.result;
      if (!database.objectStoreNames.contains(CATALOGS)) {
        database.createObjectStore(CATALOGS, { keyPath: "key" });
      }
      if (!database.objectStoreNames.contains(SALES)) {
        database.createObjectStore(SALES, { keyPath: "client_sale_id" });
      }
      if (!database.objectStoreNames.contains(PRODUCTS)) {
        database.createObjectStore(PRODUCTS, { keyPath: "client_product_id" });
      }
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

function requestResult(request) {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function getAll(storeName) {
  const database = await openDatabase();
  try {
    const transaction = database.transaction(storeName, "readonly");
    return await requestResult(transaction.objectStore(storeName).getAll());
  } finally {
    database.close();
  }
}

async function getCatalog(key) {
  const database = await openDatabase();
  try {
    const transaction = database.transaction(CATALOGS, "readonly");
    return await requestResult(transaction.objectStore(CATALOGS).get(key));
  } finally {
    database.close();
  }
}

async function writeRecords(storeName, records) {
  const database = await openDatabase();
  try {
    await new Promise((resolve, reject) => {
      const transaction = database.transaction(storeName, "readwrite");
      const store = transaction.objectStore(storeName);
      records.forEach((record) => {
        if (record.remove) store.delete(record.key);
        else store.put(record.value);
      });
      transaction.oncomplete = resolve;
      transaction.onerror = () => reject(transaction.error);
      transaction.onabort = () => reject(transaction.error);
    });
  } finally {
    database.close();
  }
}

async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (options.body !== undefined) headers.set("Content-Type", "application/json");
  if (options.method && options.method !== "GET" && state.csrfToken) {
    headers.set("X-CSRF-Token", state.csrfToken);
  }

  let response;
  try {
    response = await fetch(path, {
      ...options,
      headers,
      credentials: "same-origin",
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    });
  } catch (error) {
    throw new APIError(`Could not reach Biashara: ${error.message}`, 0);
  }

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new APIError(data.detail || `Request failed (${response.status}).`, response.status);
  }
  return data;
}

function el(id) {
  return document.getElementById(id);
}

function money(value) {
  return `KSh ${Number(value || 0).toLocaleString("en-KE", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function message(text, kind = "success") {
  const notice = el("notice");
  notice.textContent = text;
  notice.className = `notice${kind === "error" ? " error" : kind === "warning" ? " warning" : ""}`;
  notice.hidden = !text;
}

function setConnectionStatus() {
  const online = navigator.onLine;
  el("connection-label").textContent = online ? "Internet available" : "Offline — sales save here";
  document.querySelector(".connection-dot").classList.toggle("offline", !online);
}

function selectView(view) {
  state.view = view;
  document.querySelectorAll(".view").forEach((section) => {
    section.classList.toggle("active", section.id === `view-${view}`);
  });
  document.querySelectorAll(".nav-item").forEach((button) => {
    button.classList.toggle("active", button.dataset.view === view);
  });
  const section = el(`view-${view}`);
  el("page-title").textContent = section?.dataset.title || "Overview";
  renderBusinessState();
}

function renderBusinessState() {
  const hasBusiness = Boolean(state.business);
  const showEmpty = !hasBusiness && state.view !== "businesses";
  el("empty-business-state").hidden = !showEmpty;
  document.querySelectorAll(".view").forEach((section) => {
    section.hidden = !hasBusiness && section.id !== "view-businesses";
  });
  el("business-select").disabled = !state.businesses.length;
}

function renderBusinessPicker(cachedCatalogs = []) {
  const select = el("business-select");
  const known = new Map();
  [...state.businesses, ...cachedCatalogs].forEach((business) => {
    const id = Number(business.business_id);
    if (!known.has(id)) known.set(id, business);
  });
  const businesses = [...known.values()];
  select.replaceChildren();
  businesses.forEach((business) => {
    const option = document.createElement("option");
    option.value = String(business.business_id);
    option.textContent = business.business_name;
    select.append(option);
  });
  if (!businesses.length) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "No businesses yet";
    select.append(option);
    state.business = null;
    renderBusinessState();
    return;
  }
  const savedId = localStorage.getItem("biashara-pwa-business-id");
  const chosen =
    businesses.find((business) => Number(business.business_id) === Number(savedId)) ||
    (state.business && businesses.find(
      (business) => Number(business.business_id) === Number(state.business.business_id),
    )) ||
    businesses[0];
  select.value = String(chosen.business_id);
  state.business = chosen;
  localStorage.setItem("biashara-pwa-business-id", String(chosen.business_id));
  renderBusinessState();
}

async function cachedCatalogs() {
  const catalogs = await getAll(CATALOGS);
  if (!state.email) return [];
  return catalogs.filter((catalog) => catalog.owner_email === state.email);
}

function pendingFor(businessId, ownerEmail) {
  return getAll(SALES).then((sales) =>
    sales.filter(
      (sale) =>
        Number(sale.business_id) === Number(businessId) &&
        (!ownerEmail || sale.owner_email === ownerEmail),
    ),
  );
}

async function saveCatalog(products, accountForPendingSales = true) {
  if (!state.business) return;
  const ownerEmail = state.email || state.business.owner_email;
  if (!ownerEmail) return;
  const pending = accountForPendingSales
    ? await pendingFor(state.business.business_id, ownerEmail)
    : [];
  const soldByProduct = new Map();
  pending.forEach((sale) => {
    (sale.items || []).forEach((item) => {
      if (item.product_id) {
        const key = Number(item.product_id);
        soldByProduct.set(key, (soldByProduct.get(key) || 0) + Number(item.quantity));
      }
    });
  });
  const catalog = {
    key: `${ownerEmail}::${Number(state.business.business_id)}`,
    owner_email: ownerEmail,
    business_id: Number(state.business.business_id),
    business_name: state.business.business_name,
    updated_at: new Date().toISOString(),
    products: products.map((product) => ({
      ...product,
      stock_quantity:
        Number(product.stock_quantity) -
        (soldByProduct.get(Number(product.product_id)) || 0),
    })),
  };
  await writeRecords(CATALOGS, [{ value: catalog }]);
  state.catalog = catalog;
  state.products = catalog.products;
  localStorage.setItem("biashara-offline-catalog", catalog.key);
  renderProducts();
}

async function restoreCatalogs() {
  const catalogs = await cachedCatalogs();
  renderBusinessPicker(catalogs);
  if (!state.business) return false;
  const catalog = catalogs.find(
    (item) => Number(item.business_id) === Number(state.business.business_id),
  );
  if (!catalog) return false;
  state.catalog = catalog;
  state.products = catalog.products || [];
  renderProducts();
  return true;
}

function offlineSaleItems(sale, products) {
  const productIds = new Map(
    products
      .filter((product) => product.offline_product_id)
      .map((product) => [String(product.offline_product_id), Number(product.product_id)]),
  );
  return (sale.items || []).map((item) => {
    const productId = item.product_id || productIds.get(String(item.client_product_id || ""));
    if (!productId) throw new Error("An offline sale refers to a product that has not synced.");
    return {
      product_id: Number(productId),
      quantity: Number(item.quantity),
      unit_price: Number(item.unit_price),
    };
  });
}

async function syncPendingSales(products = state.products) {
  if (!state.authenticated || !state.business || !navigator.onLine) return { accepted: 0 };
  const pending = await pendingFor(state.business.business_id, state.email);
  if (!pending.length) return { accepted: 0 };
  const sales = [];
  const localErrors = [];
  for (const sale of pending) {
    if (sales.length === 50) break;
    try {
      sales.push({
        client_sale_id: sale.client_sale_id,
        created_at: sale.created_at,
        items: offlineSaleItems(sale, products),
        payment_method: sale.payment_method || "Cash",
        payment_reference: sale.payment_reference || null,
      });
    } catch (error) {
      localErrors.push(error.message);
    }
  }
  if (!sales.length) {
    if (localErrors.length) {
      message(`${localErrors[0]} Unsynced sales remain saved on this device.`, "warning");
    }
    return { accepted: 0 };
  }
  const result = await api(`/api/businesses/${state.business.business_id}/sales/sync`, {
    method: "POST",
    body: { sales },
  });
  await writeRecords(
    SALES,
    result.accepted.map((item) => ({
      key: item.client_sale_id,
      remove: true,
    })),
  );
  const allErrors = [...localErrors, ...result.errors.map((error) => error.message)];
  if (allErrors.length) {
    message(
      `${result.accepted.length} sale(s) synced. ${allErrors[0]} Unsynced sales remain saved on this device.`,
      "warning",
    );
  } else if (result.accepted.length) {
    message(`${result.accepted.length} offline sale(s) synced.`);
  }
  renderPendingSales();
  return { accepted: result.accepted.length, errors: allErrors.length };
}

async function refreshBusiness() {
  if (!state.business || !state.authenticated || !navigator.onLine) return;
  const businessId = Number(state.business.business_id);
  const products = await api(`/api/businesses/${businessId}/products`);
  state.products = products;
  const syncResult = await syncPendingSales(products);
  if (syncResult.accepted) {
    state.products = await api(`/api/businesses/${businessId}/products`);
  }
  await saveCatalog(state.products);
  const [overview, sales] = await Promise.all([
    api(`/api/businesses/${businessId}/overview`),
    api(`/api/businesses/${businessId}/sales`),
  ]);
  state.sales = sales;
  renderOverview(overview);
  renderHistory(sales);
  renderBusinesses();
  renderPendingSales();
}

function renderOverview(data) {
  const products = state.products.length ? state.products : data.products;
  const lowStock = products.filter(
    (product) => Number(product.stock_quantity) <= Number(product.reorder_level),
  );
  el("metric-sales").textContent = money(data.todays_sales);
  el("metric-expenses").textContent = money(data.todays_expenses);
  el("metric-products").textContent = String(products.length);
  el("metric-low-stock").textContent = String(lowStock.length);
  el("business-greeting").textContent = state.business
    ? `Hello, ${state.business.business_name}`
    : "Welcome to Biashara";
  el("today-label").textContent = new Intl.DateTimeFormat("en-KE", {
    dateStyle: "medium",
  }).format(new Date());
  renderSalesRows(el("recent-sales"), (data.recent_sales || []).slice(0, 8), true);

  const list = el("low-stock-list");
  list.replaceChildren();
  if (!lowStock.length) {
    list.textContent = "All products are above their reorder level.";
    list.className = "list-stack empty-state";
    return;
  }
  list.className = "list-stack";
  lowStock.slice(0, 8).forEach((product) => {
    const row = document.createElement("div");
    row.className = "list-row";
    const name = document.createElement("div");
    name.className = "list-row-main";
    const title = document.createElement("strong");
    title.textContent = product.product_name;
    const stock = document.createElement("small");
    stock.textContent = `Alert below ${product.reorder_level}`;
    name.append(title, stock);
    const badge = document.createElement("span");
    badge.className = "stock-badge";
    badge.textContent = `${product.stock_quantity} left`;
    row.append(name, badge);
    list.append(row);
  });
}

function renderSalesRows(target, sales, showPayment = false) {
  target.replaceChildren();
  if (!sales.length) {
    target.textContent = "Your recorded sales will appear here.";
    target.className = "list-stack empty-state";
    return;
  }
  target.className = "list-stack";
  sales.forEach((sale) => {
    const row = document.createElement("div");
    row.className = "list-row";
    const main = document.createElement("div");
    main.className = "list-row-main";
    const name = document.createElement("strong");
    name.textContent = sale.product_name || `Sale #${sale.sale_id}`;
    const details = document.createElement("small");
    const dateValue = sale.sale_date || sale.sale_day;
    details.textContent = [
      Number(sale.quantity || 0) ? `Qty ${sale.quantity}` : "",
      sale.payment_method || "",
      dateValue ? new Date(dateValue).toLocaleString("en-KE", { dateStyle: "medium", timeStyle: "short" }) : "",
      showPayment ? "" : sale.payment_reference || "",
    ].filter(Boolean).join(" · ");
    main.append(name, details);
    const amount = document.createElement("span");
    amount.className = "list-row-amount";
    amount.textContent = money(sale.total);
    row.append(main, amount);
    target.append(row);
  });
}

function renderHistory(sales) {
  renderSalesRows(el("sales-history"), sales);
}

function renderProducts() {
  const datalist = el("product-options");
  datalist.replaceChildren();
  productsBySuggestion.clear();
  const productTable = el("products-list");
  productTable.replaceChildren();
  if (!state.products.length) {
    productTable.textContent = "No products yet. Add your first product.";
    productTable.className = "table-wrap empty-state";
    renderCart();
    return;
  }
  productTable.className = "table-wrap";
  const table = document.createElement("table");
  const header = document.createElement("thead");
  const headingRow = document.createElement("tr");
  ["Product", "In stock", "Buy", "Sell"].forEach((label) => {
    const heading = document.createElement("th");
    heading.textContent = label;
    headingRow.append(heading);
  });
  header.append(headingRow);
  const body = document.createElement("tbody");
  const nameCounts = new Map();
  state.products.forEach((product) => {
    const key = product.product_name.trim().toLocaleLowerCase();
    nameCounts.set(key, (nameCounts.get(key) || 0) + 1);
  });
  state.products.forEach((product) => {
    const nameKey = product.product_name.trim().toLocaleLowerCase();
    let suggestion = product.product_name;
    if (nameCounts.get(nameKey) > 1) {
      suggestion += ` — ${product.stock_quantity} in stock, ${money(product.selling_price)}`;
    }
    const baseSuggestion = suggestion;
    let suffix = 2;
    while (productsBySuggestion.has(suggestion.trim().toLocaleLowerCase())) {
      suggestion = `${baseSuggestion} (${suffix})`;
      suffix += 1;
    }
    const option = document.createElement("option");
    option.value = suggestion;
    option.label = `${product.product_name} — ${product.stock_quantity} in stock`;
    datalist.append(option);
    productsBySuggestion.set(suggestion.trim().toLocaleLowerCase(), product);

    const row = document.createElement("tr");
    [product.product_name, product.stock_quantity, money(product.buying_price), money(product.selling_price)]
      .forEach((value) => {
        const cell = document.createElement("td");
        cell.textContent = String(value);
        row.append(cell);
      });
    body.append(row);
  });
  table.append(header, body);
  productTable.append(table);
  renderCart();
}

function renderBusinesses() {
  const list = el("businesses-list");
  list.replaceChildren();
  if (!state.businesses.length) {
    list.textContent = "Sign in online to create a business.";
    list.className = "list-stack empty-state";
    return;
  }
  list.className = "list-stack";
  state.businesses.forEach((business) => {
    const row = document.createElement("div");
    row.className = "list-row";
    const main = document.createElement("div");
    main.className = "list-row-main";
    const name = document.createElement("strong");
    name.textContent = business.business_name;
    const type = document.createElement("small");
    type.textContent = business.business_type;
    main.append(name, type);
    row.append(main);
    list.append(row);
  });
}

async function renderPendingSales() {
  const target = el("pending-sales");
  target.replaceChildren();
  if (!state.business) {
    target.textContent = "Select a business to view its queue.";
    target.className = "list-stack empty-state";
    return;
  }
  const ownerEmail = state.email || state.business.owner_email;
  const pending = await pendingFor(state.business.business_id, ownerEmail);
  if (!pending.length) {
    target.textContent = "No unsynced sales.";
    target.className = "list-stack empty-state";
    return;
  }
  target.className = "list-stack";
  pending.forEach((sale) => {
    const row = document.createElement("div");
    row.className = "list-row";
    const main = document.createElement("div");
    main.className = "list-row-main";
    const title = document.createElement("strong");
    title.textContent = `${(sale.items || []).length} item(s) · waiting to sync`;
    const details = document.createElement("small");
    details.textContent = new Date(sale.created_at).toLocaleString("en-KE");
    main.append(title, details);
    const amount = document.createElement("span");
    amount.className = "list-row-amount";
    amount.textContent = money(
      (sale.items || []).reduce(
        (sum, item) => sum + Number(item.quantity) * Number(item.unit_price),
        0,
      ),
    );
    row.append(main, amount);
    target.append(row);
  });
}

function selectedProduct() {
  return productsBySuggestion.get(
    el("sale-product").value.trim().toLocaleLowerCase(),
  );
}

function updateProductHint() {
  const product = selectedProduct();
  if (!product) {
    el("selected-product-note").textContent = el("sale-product").value
      ? "Choose an existing product from this business. Add new products while online."
      : "Choose a saved product to see its stock and price.";
    return;
  }
  el("sale-price").value = Number(product.selling_price || 0);
  el("selected-product-note").textContent =
    `${product.stock_quantity} packs/items available · Standard price ${money(product.selling_price)}.`;
}

function renderCart() {
  const list = el("cart-items");
  list.replaceChildren();
  let total = 0;
  state.cart.forEach((item, index) => {
    const product = state.products.find(
      (candidate) => Number(candidate.product_id) === Number(item.product_id),
    );
    if (!product) return;
    const row = document.createElement("div");
    row.className = "cart-item";
    const label = document.createElement("span");
    label.textContent = `${product.product_name} × ${item.quantity} · ${money(item.quantity * item.unit_price)}`;
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "remove-item";
    remove.textContent = "Remove";
    remove.addEventListener("click", () => {
      state.cart.splice(index, 1);
      renderCart();
    });
    total += item.quantity * item.unit_price;
    row.append(label, remove);
    list.append(row);
  });
  if (!state.cart.length) {
    list.textContent = "No items added yet.";
    list.className = "list-stack empty-state";
  } else {
    list.className = "list-stack";
  }
  el("cart-total").textContent = money(total);
  el("save-sale").disabled = state.cart.length === 0;
}

function addToCart() {
  const product = selectedProduct();
  const quantity = Number(el("sale-quantity").value);
  const unitPrice = Number(el("sale-price").value);
  if (!product) throw new Error("Select a product from the saved list.");
  if (!Number.isFinite(quantity) || quantity <= 0) throw new Error("Quantity must be greater than zero.");
  if (!Number.isFinite(unitPrice) || unitPrice < 0) throw new Error("Enter a valid selling price.");
  const alreadyAdded = state.cart
    .filter((item) => Number(item.product_id) === Number(product.product_id))
    .reduce((sum, item) => sum + item.quantity, 0);
  if (quantity + alreadyAdded > Number(product.stock_quantity)) {
    throw new Error(`Only ${product.stock_quantity} packs/items are available on this device.`);
  }
  state.cart.push({
    product_id: Number(product.product_id),
    quantity,
    unit_price: unitPrice,
  });
  el("sale-product").value = "";
  el("sale-quantity").value = "1";
  el("sale-price").value = "";
  el("selected-product-note").textContent = "Item added. Search for another product or save the sale.";
  renderCart();
}

async function saveOfflineSale() {
  if (!state.business || !state.catalog) throw new Error("Open this business online once to prepare offline sales.");
  const paymentMethod = el("payment-method").value;
  const paymentReference = el("payment-reference").value.trim().toUpperCase() || null;
  if (!PAYMENT_METHODS.includes(paymentMethod)) throw new Error("Choose a supported payment method.");
  if (paymentMethod !== "Cash" && !paymentReference) {
    throw new Error(`Add a payment reference for ${paymentMethod}.`);
  }
  const sale = {
    client_sale_id: crypto.randomUUID(),
    owner_email: state.email || state.catalog.owner_email,
    business_id: Number(state.business.business_id),
    items: state.cart.map((item) => ({ ...item })),
    payment_method: paymentMethod,
    payment_reference: paymentReference,
    created_at: new Date().toISOString(),
  };
  await writeRecords(SALES, [{ value: sale }]);
  const sold = new Map();
  sale.items.forEach((item) => {
    sold.set(item.product_id, (sold.get(item.product_id) || 0) + item.quantity);
  });
  const updatedProducts = state.products.map((product) => ({
    ...product,
    stock_quantity:
      Number(product.stock_quantity) - (sold.get(Number(product.product_id)) || 0),
  }));
  state.cart = [];
  await saveCatalog(updatedProducts, false);
  await renderPendingSales();
  renderCart();
  el("payment-reference").value = "";
  message("Sale saved on this device. It will sync when you're online.", "warning");
}

async function saveSale(event) {
  event.preventDefault();
  if (!state.cart.length) throw new Error("Add at least one product to the sale.");
  const paymentMethod = el("payment-method").value;
  const paymentReference = el("payment-reference").value.trim().toUpperCase() || null;
  if (paymentMethod !== "Cash" && !paymentReference) {
    throw new Error(`Add a payment reference for ${paymentMethod}.`);
  }
  const payload = {
    items: state.cart.map((item) => ({ ...item })),
    payment_method: paymentMethod,
    payment_reference: paymentReference,
  };
  if (!state.authenticated || !navigator.onLine) {
    await saveOfflineSale();
    return;
  }
  try {
    await api(`/api/businesses/${state.business.business_id}/sales`, {
      method: "POST",
      body: payload,
    });
    state.cart = [];
    el("payment-reference").value = "";
    await refreshBusiness();
    renderCart();
    message("Sale recorded successfully.");
  } catch (error) {
    if (error.status !== 0) throw error;
    await saveOfflineSale();
  }
}

async function setBusiness(businessId) {
  const businesses = await cachedCatalogs();
  const allBusinesses = [...state.businesses, ...businesses];
  const chosen = allBusinesses.find(
    (business) => Number(business.business_id) === Number(businessId),
  );
  if (!chosen) return;
  state.business = chosen;
  localStorage.setItem("biashara-pwa-business-id", String(chosen.business_id));
  state.cart = [];
  if (state.authenticated && navigator.onLine) {
    try {
      await refreshBusiness();
    } catch (error) {
      const restored = await restoreCatalogs();
      if (!restored) throw error;
      message(`Showing saved data. ${error.message}`, "warning");
    }
  } else {
    await restoreCatalogs();
  }
  renderBusinessPicker(businesses);
  renderBusinessState();
  renderBusinesses();
  renderCart();
  await renderPendingSales();
}

async function initializeOnlineSession() {
  const session = await api("/api/session");
  state.authenticated = session.authenticated;
  state.email = session.email || null;
  state.csrfToken = session.csrf_token || null;
  state.businesses = session.businesses || [];
  if (state.email) {
    localStorage.setItem("biashara-pwa-owner-email", state.email);
  } else {
    localStorage.removeItem("biashara-pwa-owner-email");
  }
  el("signin-panel").hidden = state.authenticated;
  el("sign-in-button").hidden = state.authenticated;
  el("sign-out-button").hidden = !state.authenticated;
  el("account-label").textContent = state.email || "";
  const catalogs = await cachedCatalogs();
  renderBusinessPicker(catalogs);
  renderBusinesses();
  if (state.business && state.authenticated) await refreshBusiness();
}

function showOfflineFallback(error) {
  state.authenticated = false;
  state.email = localStorage.getItem("biashara-pwa-owner-email");
  state.csrfToken = null;
  state.businesses = [];
  el("signin-panel").hidden = false;
  el("sign-in-button").hidden = false;
  el("sign-out-button").hidden = true;
  el("account-label").textContent = "";
  restoreCatalogs()
    .then((restored) => {
      if (restored) {
        renderBusinessPicker([state.catalog]);
        message("Showing saved data. Sign in when online to sync.", "warning");
      } else {
        message(`Could not load Biashara data: ${error.message}`, "error");
      }
      renderPendingSales();
      renderBusinesses();
    })
    .catch((storageError) => {
      message(`Saved data could not be opened: ${storageError.message}`, "error");
    });
}

function registerEvents() {
  document.querySelectorAll(".nav-item").forEach((button) => {
    button.addEventListener("click", () => selectView(button.dataset.view));
  });
  document.querySelectorAll("[data-go]").forEach((button) => {
    button.addEventListener("click", () => selectView(button.dataset.go));
  });
  el("sign-in-button").addEventListener("click", () => {
    window.location.assign("/api/auth/login");
  });
  el("sign-out-button").addEventListener("click", async () => {
    try {
      await api("/api/auth/logout", { method: "POST", body: {} });
      localStorage.removeItem("biashara-pwa-owner-email");
      window.location.assign("/");
    } catch (error) {
      message(error.message, "error");
    }
  });
  el("business-select").addEventListener("change", (event) => {
    setBusiness(Number(event.target.value)).catch((error) => message(error.message, "error"));
  });
  el("sale-product").addEventListener("input", updateProductHint);
  el("add-to-cart").addEventListener("click", () => {
    try {
      addToCart();
      message("");
    } catch (error) {
      message(error.message, "error");
    }
  });
  el("sale-form").addEventListener("submit", (event) => {
    saveSale(event).catch((error) => message(error.message, "error"));
  });
  el("product-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      if (!state.authenticated || !state.business) throw new Error("Sign in and select a business to add products.");
      await api(`/api/businesses/${state.business.business_id}/products`, {
        method: "POST",
        body: {
          product_name: el("product-name").value,
          buying_price: Number(el("buying-price").value),
          selling_price: Number(el("selling-price").value),
          stock_quantity: Number(el("opening-stock").value),
          reorder_level: Number(el("reorder-level").value),
        },
      });
      event.target.reset();
      await refreshBusiness();
      message("Product saved to your catalog.");
    } catch (error) {
      message(error.message, "error");
    }
  });
  el("business-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      if (!state.authenticated) throw new Error("Sign in online to add a business.");
      const created = await api("/api/businesses", {
        method: "POST",
        body: {
          business_name: el("business-name").value,
          business_type: el("business-type").value,
        },
      });
      event.target.reset();
      localStorage.setItem("biashara-pwa-business-id", String(created.business_id));
      await initializeOnlineSession();
      message("Business added.");
      selectView("overview");
    } catch (error) {
      message(error.message, "error");
    }
  });
  el("sync-button").addEventListener("click", async () => {
    try {
      const result = await syncPendingSales();
      if (result.accepted) await refreshBusiness();
      else if (!state.authenticated) message("Sign in online to sync this device's pending sales.", "warning");
    } catch (error) {
      message(error.message, "error");
    }
  });
  window.addEventListener("online", async () => {
    setConnectionStatus();
    try {
      await initializeOnlineSession();
      message("Back online. Biashara is up to date.");
    } catch (error) {
      showOfflineFallback(error);
    }
  });
  window.addEventListener("offline", setConnectionStatus);
}

async function start() {
  registerEvents();
  setConnectionStatus();
  el("today-label").textContent = new Intl.DateTimeFormat("en-KE", { dateStyle: "medium" }).format(new Date());
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch((error) => {
      message(`Offline app shell could not be prepared: ${error.message}`, "warning");
    });
  }
  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    state.installPrompt = event;
    el("install-button").hidden = false;
  });
  el("install-button").addEventListener("click", async () => {
    if (!state.installPrompt) return;
    await state.installPrompt.prompt();
    state.installPrompt = null;
    el("install-button").hidden = true;
  });

  try {
    await initializeOnlineSession();
    await renderPendingSales();
  } catch (error) {
    showOfflineFallback(error);
  }
  renderBusinessState();
}

start().catch((error) => message(`Biashara could not start: ${error.message}`, "error"));
