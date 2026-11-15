"use client";

import type { Locale } from "@/lib/i18n";

type LanguageSwitcherProps = {
  locale: Locale;
  label: string;
  names: Record<Locale, string>;
};

export function LanguageSwitcher({ locale, label, names }: LanguageSwitcherProps) {
  function selectLocale(nextLocale: Locale) {
    // eslint-disable-next-line react-hooks/immutability -- The user-selected locale must persist.
    document.cookie = `qa_uz_locale=${nextLocale};path=/;max-age=31536000;samesite=lax`;
    window.location.reload();
  }

  return (
    <div className="language-switcher" role="group" aria-label={label}>
      {Object.entries(names).map(([value, name]) => (
        <button
          aria-pressed={value === locale}
          className="language-button"
          key={value}
          onClick={() => selectLocale(value as Locale)}
          type="button"
        >
          {name}
        </button>
      ))}
    </div>
  );
}

