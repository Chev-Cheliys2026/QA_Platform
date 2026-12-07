import Link from "next/link";
import { cookies } from "next/headers";

import { currentSession } from "@/lib/server-session";
import { PlatformNavigation } from "@/components/platform-navigation";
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
  const session = await currentSession();
  const names = Object.fromEntries(
    locales.map((candidate) => [candidate, translate(locale, localeNameKeys[candidate])]),
  ) as Record<Locale, string>;

  const t = (key: MessageKey) => translate(locale, key);
  return (
    <header className={session ? "site-header platform-header" : "site-header"}>
      {session && <a href="#main-content" className="platform-skip">{t("shell.skip")}</a>}
      <Link className="brand" href="/">{t("brand.name")}</Link>
      {session ? <PlatformNavigation label={t("shell.navigation")} menu={t("shell.menu")} items={[
        { href: "/dashboard", label: t("shell.today"), primary: true },
        { href: "/learn", label: t("shell.learn"), primary: true },
        { href: "/lab", label: t("shell.practice") },
        { href: "/passport", label: t("shell.evidence") },
        { href: "/jobs", label: t("shell.career") },
        { href: "/account/profile", section: "/account", label: t("shell.profile") },
        ...(session.is_employer ? [
          { href: "/organizations", label: t("registration.title") },
          { href: "/jobs/manage", label: t("jobs.manage") },
        ] : []),
        ...(session.is_reviewer || session.is_staff ? [
          { href: "/review", label: t("assessment.reviewQueue") },
        ] : []),
      ]} /> : (
        <nav aria-label={t("brand.name")} className="site-nav">
          <Link href="/register">{t("auth.register.title")}</Link>
          <Link href="/login">{t("nav.login")}</Link>
        </nav>
      )}
      <LanguageSwitcher label={t("locale.label")} locale={locale} names={names} />
    </header>
  );
}
