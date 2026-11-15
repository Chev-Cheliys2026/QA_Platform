import { describe, expect, it } from "vitest";

import { dictionaries, fallbackChains, locales } from "./i18n";

describe("i18n catalog [I18N-001]", () => {
  it("TC-I18N-001 has every Uzbek key in every locale", () => {
    const requiredKeys = Object.keys(dictionaries["uz-Latn-UZ"]);

    for (const locale of locales) {
      expect(Object.keys(dictionaries[locale]).sort()).toEqual(requiredKeys.sort());
    }
  });

  it("TC-I18N-002 contains no empty or unreviewed production strings", () => {
    for (const dictionary of Object.values(dictionaries)) {
      for (const value of Object.values(dictionary)) {
        expect(value.trim()).not.toBe("");
        expect(value).not.toContain("__TODO_REVIEW__");
      }
    }
  });

  it("TC-I18N-003 follows ASSUMPTION(Q-16) fallback order", () => {
    expect(fallbackChains).toEqual({
      "uz-Latn-UZ": ["uz-Latn-UZ", "ru-UZ", "en"],
      "ru-UZ": ["ru-UZ", "uz-Latn-UZ", "en"],
      en: ["en", "ru-UZ", "uz-Latn-UZ"],
    });
  });
});
