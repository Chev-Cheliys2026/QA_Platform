const text = {
  "uz-Latn-UZ": {
    refunds: "Bron uchun pul qaytarish", refund_full: "120 000 so‘m qaytariladi", refund_half: "60 000 so‘m qaytariladi", refund_none: "Pul qaytarilmaydi",
    booking: "Sinov broni", orders: "Sinov buyurtmasi", hours: "Bron boshlanishigacha",
    state: "Yangi holat", ready: "Faol", cancelled: "Bekor qilindi", packed: "Qadoqlandi",
    shipped: "Jo‘natildi", blocked: "Amal rad etildi", apply: "Tekshirish", error: "Sessiya mavjud emas",
    hour: "soat",
  },
  "ru-UZ": {
    refunds: "Возврат оплаты за бронь", refund_full: "К возврату 120 000 сумов", refund_half: "К возврату 60 000 сумов", refund_none: "Возврата нет",
    booking: "Тестовая бронь", orders: "Тестовый заказ", hours: "До начала брони",
    state: "Новый статус", ready: "Активно", cancelled: "Отменена", packed: "Упакован",
    shipped: "Отправлен", blocked: "Действие отклонено", apply: "Проверить", error: "Сессия недоступна",
    hour: "ч",
  },
  en: {
    refunds: "Booking refunds", refund_full: "Refund of UZS 120,000", refund_half: "Refund of UZS 60,000", refund_none: "No refund",
    booking: "Demo booking", orders: "Demo order", hours: "Time before booking",
    state: "New status", ready: "Active", cancelled: "Cancelled", packed: "Packed",
    shipped: "Shipped", blocked: "Action rejected", apply: "Check", error: "Session unavailable",
    hour: "h",
  },
};

const mode = { "/booking": "booking", "/booking-refunds": "refunds" }[location.pathname] ?? "orders";
const form = document.querySelector("#practice-form");
const result = document.querySelector("#practice-result");
const button = form.querySelector("button");
const heading = document.querySelector("#heading");
let labels = text["uz-Latn-UZ"];
heading.textContent = labels[mode];

async function request(options) {
  const response = await fetch("/api/practice", options);
  if (!response.ok) throw new Error("practice_unavailable");
  return response.json();
}

request().then(({ state, locale }) => {
  labels = text[locale] ?? labels;
  document.documentElement.lang = text[locale] ? locale : "uz-Latn-UZ";
  heading.textContent = labels[mode];
  document.querySelector("#field-label").textContent = labels[mode === "orders" ? "state" : "hours"];
  button.textContent = labels.apply;
  const choices = { booking: [23, 24, 25], refunds: [24, 6, 5], orders: ["packed", "shipped"] }[mode];
  for (const value of choices) {
    form.elements.value.add(new Option(labels[value] ?? `${value} ${labels.hour}`, value));
  }
  result.textContent = mode === "refunds" && state === "ready" ? "" : labels[state];
  form.hidden = false;
}).catch(() => { result.textContent = labels.error; });

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const choice = form.elements.value.value;
  button.disabled = true;
  try {
    const data = await request({
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ value: mode === "orders" ? choice : Number(choice) }),
    });
    result.textContent = data.result === "blocked"
      ? `${labels.blocked} · ${labels[data.state]}`
      : labels[data.state];
  } catch {
    result.textContent = labels.error;
  } finally {
    button.disabled = false;
  }
});
