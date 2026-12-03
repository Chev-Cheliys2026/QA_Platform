const messages = {
  "uz-Latn-UZ": { training:"O‘quv stendi", title:"Demo do‘kon", intro:"Faqat demo ma’lumotlardan foydalaning.", catalog:"Katalog", cart:"Savat", checkout:"Rasmiylashtirish", orders:"Buyurtmalar", loading:"Yuklanmoqda…", quantity:"Miqdor", update:"Yangilash", email:"Email", submit:"Tekshirish", maxPrice:"Eng yuqori narx", filter:"Filtrlash", openNeighbor:"Qo‘shni buyurtmani ochish", remaining:"Qolgan vaqt", total:"Jami", notebook:"Demo daftar", headset:"Demo quloqchin" },
  "ru-UZ": { training:"Учебный стенд", title:"Демо-магазин", intro:"Используйте только демонстрационные данные.", catalog:"Каталог", cart:"Корзина", checkout:"Оформление", orders:"Заказы", loading:"Загрузка…", quantity:"Количество", update:"Обновить", email:"Email", submit:"Проверить", maxPrice:"Максимальная цена", filter:"Фильтровать", openNeighbor:"Открыть соседний заказ", remaining:"Осталось", total:"Итого", notebook:"Демо-блокнот", headset:"Демо-гарнитура" },
  en: { training:"Training lab", title:"Demo shop", intro:"Use demo data only.", catalog:"Catalog", cart:"Cart", checkout:"Checkout", orders:"Orders", loading:"Loading…", quantity:"Quantity", update:"Update", email:"Email", submit:"Validate", maxPrice:"Maximum price", filter:"Filter", openNeighbor:"Open adjacent order", remaining:"Remaining", total:"Total", notebook:"Demo notebook", headset:"Demo headset" }
};
const extended = {
  "uz-Latn-UZ": { sort:"Narx bo‘yicha", coupon:"Kuponni qo‘llash", discount:"Chegirma", invoice:"Hisob", tax:"QQS", expired:"Savat muddati tugadi.", name:"Ism", preview:"To‘lovni ko‘rib chiqish", pay:"Demo buyurtma", close:"Yopish", stock:"Omborda", receipt:"Demo chek", case:"Demo g‘ilof", bag:"Demo sumka", accepted:"Qabul qilindi", rejected:"Qiymatlarni tekshiring", error:"Amal bajarilmadi." },
  "ru-UZ": { sort:"По цене", coupon:"Применить купон", discount:"Скидка", invoice:"Счёт", tax:"НДС", expired:"Срок хранения корзины истёк.", name:"Имя", preview:"Предпросмотр оплаты", pay:"Демо-заказ", close:"Закрыть", stock:"В наличии", receipt:"Демо-чек", case:"Демо-чехол", bag:"Демо-сумка", accepted:"Принято", rejected:"Проверьте значения", error:"Действие не выполнено." },
  en: { sort:"Sort by price", coupon:"Apply coupon", discount:"Discount", invoice:"Invoice", tax:"VAT", expired:"Your cart has expired.", name:"Name", preview:"Payment preview", pay:"Place demo order", close:"Close", stock:"In stock", receipt:"Demo receipt", case:"Demo case", bag:"Demo bag", accepted:"Accepted", rejected:"Check the values", error:"Action failed." }
};

const bazaarCopy = {
  "uz-Latn-UZ": {
    title: "O‘quv bozori", intro: "Xaridor byudjetiga mos mahsulotni topishi, savatni o‘zgartirishi va sinov buyurtmasini bera olishini tekshiring. Narxlar shartli birliklarda.",
    notebook: "Chust do‘ppisi", headset: "Rishton kosasi", case: "Atlas ro‘mol", bag: "Samarqand naqshli sumka",
    catalogGuide: "Filtr qo‘yishdan oldin mahsulot narxlarini ko‘ring. Biror narxni chegara sifatida kiriting va qaysi mahsulotlar qolishini tekshiring.",
    cartGuide: "Miqdorni o‘zgartiring va jami summani solishtiring.",
    checkoutGuide: "Faqat sinov ma’lumotlaridan foydalaning. Buyurtma xulosasida nimalar ko‘rsatilganini tekshiring.",
    ordersGuide: "Sinov buyurtmasi natijasini tekshiring.",
  },
  "ru-UZ": {
    title: "Учебный онлайн-базар", intro: "Проверьте путь покупателя: найти товар по бюджету, изменить корзину и оформить тестовый заказ. Цены в условных единицах.",
    notebook: "Чустская тюбетейка", headset: "Риштанская пиала", case: "Платок из атласа", bag: "Сумка с самаркандским орнаментом",
    catalogGuide: "Сначала посмотрите цены. Возьмите цену одного товара за верхнюю границу и проверьте, какие товары остаются после фильтрации.",
    cartGuide: "Измените количество и сравните итоговую сумму.",
    checkoutGuide: "Введите тестовые данные и проверьте сводку заказа.",
    ordersGuide: "Проверьте результат оформления тестового заказа.",
  },
  en: {
    title: "Training bazaar", intro: "Follow a shopper’s journey: find an item within budget, update the basket, and place a demo order. Prices use demo units.",
    notebook: "Chust skullcap", headset: "Rishtan bowl", case: "Atlas silk scarf", bag: "Samarkand-patterned bag",
    catalogGuide: "Look through the prices first. Set the limit to the price of one item and check which products remain after filtering.",
    cartGuide: "Change the quantity and compare the total.",
    checkoutGuide: "Use demo details and check the order summary.",
    ordersGuide: "Check the outcome of the demo order.",
  },
};

let locale = "uz-Latn-UZ";
let t = messages[locale];
let session;
let currentView;
let renderRevision = 0;
let couponApplied = false;
const content = document.querySelector("#content");
const status = document.querySelector("#status");

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: {"Content-Type": "application/json", ...options.headers},
  });
  const body = response.status === 204 ? {} : await response.json();
  if (!response.ok) throw new Error(body.code || "request_failed");
  return body;
}

function post(path, body) {
  return api(path, {method: "POST", body: JSON.stringify(body)});
}

function money(value) {
  return new Intl.NumberFormat(locale, {minimumFractionDigits: 2, maximumFractionDigits: 2}).format(value);
}

function enhanced() {
  return /^shop-lab@1\.0\.0-s6-\d+$/.test(session.build);
}

function action(callback) {
  return async (event) => {
    event.preventDefault();
    try { await callback(event); }
    catch { status.textContent = t.error; }
  };
}

async function catalog() {
  content.innerHTML = `<form id="filter"><label>${t.maxPrice}<input name="max" type="number" step="0.01"></label><button>${t.filter}</button>
    ${enhanced() ? `<label><input name="sort" type="checkbox" value="price"> ${t.sort}</label>` : ""}</form><div class="grid"></div>`;
  async function show(query) {
    const grid = content.querySelector(".grid");
    const data = await api(`/api/catalog?${query}`);
    grid.innerHTML = data.items.map((product) =>
      `<article class="card"><div class="goods-pattern" aria-hidden="true"></div><h2>${t[product.name]}</h2><p>${money(product.price)}</p></article>`).join("");
  }
  const form = content.querySelector("form");
  form.onsubmit = action(() => show(new URLSearchParams(new FormData(form))));
  await show("");
}

async function cart(restored, revision) {
  if (enhanced() && restored && couponApplied) await post("/api/coupon", {restored: true});
  const data = await api("/api/cart");
  if (revision !== renderRevision) return;
  content.innerHTML = `<form id="cart"><label>${t.quantity}<input name="quantity" type="number" value="${data.quantity}"></label><button>${t.update}</button></form>
    <p>${t.total}: <strong>${money(data.total)}</strong></p>`;
  content.querySelector("#cart").onsubmit = action(async (event) => {
    await post("/api/cart", {quantity: Number(new FormData(event.currentTarget).get("quantity"))});
    if (revision === renderRevision) await render("cart");
  });
  if (!enhanced()) return;
  content.insertAdjacentHTML("beforeend", `<button id="coupon">${t.coupon}</button><p id="cart-count"></p>
    <p>${t.discount}: ${money(data.discount)}</p><p id="invoice"></p>`);
  content.querySelector("#cart-count").textContent = data.item_count;
  content.querySelector("#invoice").textContent = `${t.invoice}: ${data.invoice} · ${t.tax}: ${data.tax}`;
  content.querySelector("#coupon").onclick = action(async () => {
    await post("/api/coupon", {});
    couponApplied = true;
    if (revision === renderRevision) await render("cart");
  });
  if (data.expired) status.textContent = t.expired;
}

function checkout() {
  content.innerHTML = `<form id="checkout"><label>${t.email}<input name="email" type="text"></label>
    ${enhanced() ? `<label>${t.name}<input name="name" type="text"></label>` : ""}
    <button>${t.submit}</button></form>`;
  content.querySelector("form").onsubmit = action(async (event) => {
    try {
      await post("/api/checkout", Object.fromEntries(new FormData(event.currentTarget)));
      status.textContent = t.accepted;
    } catch { status.textContent = t.rejected; }
  });
  if (!enhanced()) return;
  content.insertAdjacentHTML("beforeend", `
    <button id="payment-preview">${t.preview}</button>
    <button id="demo-pay">${t.pay}</button><p id="demo-stock"></p><ul id="demo-receipts"></ul>
    <dialog aria-labelledby="payment-title"><h2 id="payment-title">${t.preview}</h2><form method="dialog"><button>${t.close}</button></form></dialog>`);
  const dialog = content.querySelector("dialog");
  const preview = content.querySelector("#payment-preview");
  let nonModalPreview = false;
  dialog.addEventListener("close", () => {
    (nonModalPreview ? content : preview).focus();
  });
  preview.onclick = action(async (event) => {
    if (dialog.open) return;
    const data = await post("/api/demo-preview", {width: innerWidth, keyboard: event.detail === 0});
    dialog.classList.toggle("payment-overlay", data.placement === "fixed");
    if (dialog.open || !dialog.isConnected) return;
    nonModalPreview = data.interaction === "inline";
    if (!nonModalPreview) dialog.showModal();
    else {
      // Non-modal preview leaves focus in the document's normal tab order.
      dialog.show();
      preview.focus();
    }
  });
  let receiptRequest = 0;
  const stock = content.querySelector("#demo-stock");
  const list = content.querySelector("#demo-receipts");
  content.querySelector("#demo-pay").onclick = action(async (event) => {
    const request = ++receiptRequest;
    const data = await post("/api/demo-order", {repeat: event.detail >= 2});
    if (request !== receiptRequest) return;
    stock.textContent = `${t.stock}: ${data.stock}`;
    const receipts = Array.from({length: data.receipts}, () => {
      const row = document.createElement("li");
      row.textContent = t.receipt;
      return row;
    });
    list.replaceChildren(...receipts);
  });
}

function orders() {
  content.innerHTML = `<button id="neighbor">${t.openNeighbor}</button><pre id="order"></pre>`;
  content.querySelector("#neighbor").onclick = action(async () => {
    content.querySelector("#order").textContent = JSON.stringify(await api("/api/orders/4101"), null, 2);
  });
}

async function render(view, restored = false) {
  const revision = ++renderRevision;
  currentView = view;
  document.querySelector("#view-guide").textContent = t[`${view}Guide`];
  document.querySelectorAll("[data-view]").forEach((button) => {
    if (button.dataset.view === view) button.setAttribute("aria-current", "true");
    else button.removeAttribute("aria-current");
  });
  status.textContent = "";
  try {
    if (view === "catalog") await catalog();
    if (view === "cart") await cart(restored, revision);
    if (view === "checkout") checkout();
    if (view === "orders") orders();
  } catch {
    if (revision === renderRevision) status.textContent = t.error;
  }
}

async function boot() {
  try {
    session = await api("/api/session");
    locale = session.locale in messages ? session.locale : locale;
    t = {...messages[locale], ...extended[locale], ...bazaarCopy[locale]};
    document.documentElement.lang = locale;
    document.title = t.title;
    document.querySelectorAll("[data-i18n]").forEach((node) => { node.textContent = t[node.dataset.i18n]; });
    document.querySelectorAll("[data-view]").forEach((button) => {
      button.textContent = t[button.dataset.view];
      button.addEventListener("click", () => {
        const view = button.dataset.view;
        if (enhanced() && currentView !== view) history.pushState({view}, "");
        void render(view);
      });
    });
    if (enhanced()) {
      history.replaceState({view: "catalog"}, "");
      window.addEventListener("popstate", (event) => void render(event.state?.view || "catalog", true));
    }
    const end = new Date(session.expires_at).getTime();
    const timer = document.querySelector("#timer");
    const updateTimer = () => {
      const seconds = Math.max(0, Math.floor((end - Date.now()) / 1000));
      timer.textContent = `${t.remaining}: ${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
    };
    updateTimer();
    setInterval(updateTimer, 1000);
    await render("catalog");
  } catch { location.href = "http://app.localhost/lab"; }
}
boot();
