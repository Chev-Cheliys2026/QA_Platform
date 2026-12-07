import Link from "next/link";
import { cookies } from "next/headers";

import { FirstCheckDemo } from "@/components/first-check-demo";
import { currentLocale } from "@/components/site-shell";
import { bookingDemoCookie, bookingDemoCompleted } from "@/lib/booking-demo";
import { translate } from "@/lib/i18n";
import { currentSession } from "@/lib/server-session";

import "./home.css";

export default async function HomePage() {
  const [locale, session, jar] = await Promise.all([currentLocale(), currentSession(), cookies()]);
  const completed = jar.get(bookingDemoCookie)?.value === bookingDemoCompleted;
  const t = (key: Parameters<typeof translate>[1]) => translate(locale, key);
  return (
    <main className="home">
      <section className="home-intro" aria-labelledby="home-title">
        <div className="home-copy">
          <h1 id="home-title">{t("home.title")}</h1>
          <p className="home-summary">{t("home.body")}</p>
          <div className="home-entry">
            <a className="home-primary" href="#booking-demo">{t("home.tryDemo")}</a>
            {session && <Link className="home-outline" href="/dashboard">{t("nav.dashboard")}</Link>}
          </div>
          <p className="home-note">{t("home.booking.noAccount")}</p>
        </div>
        <FirstCheckDemo locale={locale} signedIn={Boolean(session)} completed={completed} />
      </section>
      <section className="home-outcomes" aria-labelledby="home-outcomes-title">
        <div>
          <h2 id="home-outcomes-title">{t("home.proofTitle")}</h2>
          <p>{t("home.proofBody")}</p>
          <dl className="home-example">
            <div><dt>{t("home.examplePassport")}</dt><dd>{t("journey.booking")}</dd></div>
            <div><dt>{t("home.exampleBasis")}</dt><dd>{t("home.exampleReview")}</dd></div>
          </dl>
        </div>
        <div>
          <h2>{t("home.signalTitle")}</h2>
          <p>{t("home.signalBody")}</p>
          <p>{t("home.trustPrivacy")}</p>
        </div>
      </section>
    </main>
  );
}
