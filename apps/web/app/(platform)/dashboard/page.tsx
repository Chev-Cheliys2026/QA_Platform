import { cookies } from "next/headers";
import Link from "next/link";

import { FirstPracticePanel, LearningProgressPanel } from "@/components/learning-progress";
import { currentLocale } from "@/components/site-shell";
import { bookingDemoCompleted, bookingDemoCookie } from "@/lib/booking-demo";
import { translate } from "@/lib/i18n";

const actions = [
  { href: "/learn", key: "learn", label: "learn.title" },
  { href: "/lab", key: "practice", label: "nav.lab" },
  { href: "/passport", key: "passport", label: "nav.passport" },
] as const;

export default async function DashboardPage() {
  const [locale, cookieStore] = await Promise.all([currentLocale(), cookies()]);
  const fromBookingDemo = cookieStore.get(bookingDemoCookie)?.value === bookingDemoCompleted;
  const t = (key: Parameters<typeof translate>[1]) => translate(locale, key);
  return (
    <main className="page journey-dashboard">
      <header className="journey-hero">
        <h1>{t("journey.welcome")}</h1>
        <p>{t("journey.intro")}</p>
        <FirstPracticePanel locale={locale} fromBookingDemo={fromBookingDemo} />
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
