import Link from "next/link";

import { LearningProgressPanel } from "@/components/learning-progress";
import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";

const actions = [
  { href: "/learn", key: "learn", label: "learn.title" },
  { href: "/lab", key: "practice", label: "nav.lab" },
  { href: "/passport", key: "passport", label: "nav.passport" },
] as const;

export default async function DashboardPage() {
  const locale = await currentLocale();
  const t = (key: Parameters<typeof translate>[1]) => translate(locale, key);
  return (
    <main className="page journey-dashboard">
      <header className="journey-hero">
        <h1>{t("journey.welcome")}</h1>
        <p>{t("journey.intro")}</p>
        <Link className="journey-primary" href="/lab">{t("journey.pickLab")}</Link>
      </header>
      <section aria-labelledby="journey-next">
        <h2 id="journey-next">{t("journey.next")}</h2>
        <div className="journey-grid">
          {actions.map(({ href, key, label }) => (
            <Link href={href} className="journey-tile" key={key}>
              <strong>{t(label)}</strong>
              <span>{t(`journey.${key}`)}</span>
            </Link>
          ))}
        </div>
      </section>
      <LearningProgressPanel locale={locale} />
    </main>
  );
}
