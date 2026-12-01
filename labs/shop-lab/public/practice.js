const text = {
  "uz-Latn-UZ": {
    booking: "Sinov broni", orders: "Sinov buyurtmasi", hours: "Bron boshlanishigacha",
    state: "Yangi holat", ready: "Faol", cancelled: "Bekor qilindi", packed: "Qadoqlandi",
    shipped: "Jo‘natildi", blocked: "Amal rad etildi", apply: "Tekshirish", error: "Sessiya mavjud emas",
    hour: "soat",
  },
  "ru-UZ": {
    booking: "Тестовая бронь", orders: "Тестовый заказ", hours: "До начала брони",
    state: "Новый статус", ready: "Активно", cancelled: "Отменена", packed: "Упакован",
    shipped: "Отправлен", blocked: "Действие отклонено", apply: "Проверить", error: "Сессия недоступна",
    hour: "ч",
  },
  en: {
    booking: "Demo booking", orders: "Demo order", hours: "Time before booking",
    state: "New status", ready: "Active", cancelled: "Cancelled", packed: "Packed",
    shipped: "Shipped", blocked: "Action rejected", apply: "Check", error: "Session unavailable",
    hour: "h",
  },
};

const mode = location.pathname === "/booking" ? "booking" : "orders";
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
  document.querySelector("#field-label").textContent = labels[mode === "booking" ? "hours" : "state"];
  button.textContent = labels.apply;
  const choices = mode === "booking" ? [23, 24, 25] : ["packed", "shipped"];
  for (const value of choices) {
    form.elements.value.add(new Option(labels[value] ?? `${value} ${labels.hour}`, value));
  }
  result.textContent = labels[state];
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
      body: JSON.stringify({ value: mode === "booking" ? Number(choice) : choice }),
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
