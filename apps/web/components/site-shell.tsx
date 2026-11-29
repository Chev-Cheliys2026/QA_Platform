import Link from "next/link";
import { cookies } from "next/headers";

import { LanguageSwitcher } from "@/components/language-switcher";
import { type Locale, type MessageKey, locales, resolveLocale, translate } from "@/lib/i18n";

const localeNameKeys: Record<Locale, MessageKey> = {
  "uz-Latn-UZ": "locale.uz",
  "ru-UZ": "locale.ru",
  en: "locale.en",
};

export async function currentLocale(): Promise<Locale> {
  const cookieStore = await cookies();
  return resolveLocale(cookieStore.get("qa_uz_locale")?.value);
}

export async function SiteHeader() {
  const locale = await currentLocale();
  const names = Object.fromEntries(
    locales.map((candidate) => [candidate, translate(locale, localeNameKeys[candidate])]),
  ) as Record<Locale, string>;

  return (
    <header className="site-header">
      <Link className="brand" href="/">
        {translate(locale, "brand.name")}
      </Link>
      <nav aria-label={translate(locale, "brand.name")} className="site-nav">
        <Link href="/">{translate(locale, "nav.home")}</Link>
        <Link href="/lab">{translate(locale, "nav.lab")}</Link>
        <Link href="/review">{translate(locale, "assessment.reviewQueue")}</Link>
        <Link href="/jobs">{translate(locale, "jobs.public")}</Link>
        <Link href="/passport">{translate(locale, "nav.passport")}</Link>
        <Link href="/account/profile">{translate(locale, "nav.candidate")}</Link>
        <Link href="/login">{translate(locale, "nav.login")}</Link>
      </nav>
      <LanguageSwitcher
        label={translate(locale, "locale.label")}
        locale={locale}
        names={names}
      />
    </header>
  );
}
