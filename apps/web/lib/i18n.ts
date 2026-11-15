import en from "@/messages/en.json";
import ru from "@/messages/ru-UZ.json";
import uz from "@/messages/uz-Latn-UZ.json";

export const locales = ["uz-Latn-UZ", "ru-UZ", "en"] as const;
export type Locale = (typeof locales)[number];
export type MessageKey = keyof typeof uz;

export const dictionaries: Record<Locale, Record<string, string>> = {
  "uz-Latn-UZ": uz,
  "ru-UZ": ru,
  en,
};

export const fallbackChains: Record<Locale, readonly Locale[]> = {
  "uz-Latn-UZ": ["uz-Latn-UZ", "ru-UZ", "en"],
  "ru-UZ": ["ru-UZ", "uz-Latn-UZ", "en"],
  en: ["en", "ru-UZ", "uz-Latn-UZ"],
};

export function resolveLocale(value: string | undefined): Locale {
  return locales.find((locale) => locale === value) ?? "uz-Latn-UZ";
}

export function translate(locale: Locale, key: MessageKey): string {
  for (const candidate of fallbackChains[locale]) {
    const value = dictionaries[candidate][key];
    if (value) return value;
  }
  throw new Error(`Missing i18n key: ${key}`);
}
