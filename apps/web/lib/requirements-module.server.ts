import type { Locale } from "@/lib/i18n";
import type { ExerciseStage } from "@/lib/requirements-module";

const answers = {
  retrieval: { actor: true, style: false, observation: false },
  trainer: { screen: false, timing: true, boundary: true },
} as const;

const feedback: Record<Locale, {
  retrieval: [string, string];
  trainer: [string, string];
  practice: string;
}> = {
  "uz-Latn-UZ": {
    retrieval: [
      "Kim va qanday shartda amal bajarishini, so‘ng qanday natija kuzatilishini aniqlang. Ekran uslubi bu qoidani aniqlashtirmaydi.",
      "Shart va kuzatiladigan natija tekshiruvni aniq qiladi. Endi savol tanlang.",
    ],
    trainer: [
      "Ekran joylashuvi muddatni belgilamaydi. Savolda vaqt qayerdan hisoblanishi va chegaraga qanday munosabatda bo‘linishi aniqlansin.",
      "Savol xizmat egasidan muddat, hisoblash boshlanishi va chegara shartini aniqlashga yordam beradi.",
    ],
    practice: "Kutubxona javobi: joy bron boshlanishidan 10 daqiqa yoki ko‘proq kechikilganda bo‘shaydi. 9 daqiqada joy saqlanadi, roppa-rosa 10 daqiqada bo‘shaydi. Savolingiz shart, hisoblash boshlanishi va chegarani aniqlashtirganini tekshiring.",
  },
  "ru-UZ": {
    retrieval: [
      "Уточни, кто и при каком условии действует, и какой результат можно наблюдать. Внешний вид экрана не уточняет это правило.",
      "Условие и наблюдаемый результат делают проверку конкретной. Теперь выбери уточняющий вопрос.",
    ],
    trainer: [
      "Расположение экрана не определяет срок. Уточни точку отсчёта, величину срока и поведение на границе.",
      "Вопрос помогает владельцу сервиса уточнить срок, точку отсчёта и правило на границе.",
    ],
    practice: "Ответ библиотеки: место освобождается при опоздании на 10 минут и больше, отсчёт от начала брони. При опоздании на 9 минут место остаётся, ровно на 10 минут — освобождается. Проверь, уточнил ли твой вопрос условие, точку отсчёта и включённость границы.",
  },
  en: {
    retrieval: [
      "Identify who acts, under what condition, and what result you can observe. Screen styling cannot clarify the rule.",
      "The condition and observable result make the check specific. Now choose a clarifying question.",
    ],
    trainer: [
      "Screen placement does not define a deadline. Ask about the cutoff, when the clock starts and what happens at the boundary.",
      "The question helps the service owner specify the cutoff, its starting point and the boundary rule.",
    ],
    practice: "Library reply: the seat is released when the reader is at least 10 minutes late, measured from the reservation start. At 9 minutes the seat stays booked. At exactly 10 minutes it is released. Check if your question clarified the condition, the starting point and whether the boundary counts.",
  },
};

export function checkRequirementsExercise(stage: ExerciseStage, choice: string, locale: Locale) {
  const options: Readonly<Record<string, boolean>> = answers[stage];
  if (!Object.hasOwn(options, choice)) return null;
  const accepted = options[choice];
  return { accepted, message: feedback[locale][stage][accepted ? 1 : 0] };
}

export function requirementsPracticeExample(locale: Locale) {
  return feedback[locale].practice;
}
