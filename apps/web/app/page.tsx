import Link from "next/link";

import { FirstCheckDemo } from "@/components/first-check-demo";
import { HomeScene } from "@/components/home-scene";
import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";

import "./home.css";

const chapters = ["requirement", "defect", "proof", "signal"] as const;

export default async function HomePage() {
  const locale = await currentLocale();
  const t = (key: Parameters<typeof translate>[1]) => translate(locale, key);
  return (
    <main className="home">
      <section className="home-story" aria-label={t("home.story")}>
        <HomeScene />
        <div className="home-chapters">
          <section id="requirement" className="home-chapter home-intro">
            <div className="home-copy">
              <p className="home-kicker">{t("home.eyebrow")}</p>
              <h1>{t("home.title")}</h1>
              <p className="home-summary">{t("home.body")}</p>
              <div className="home-entry">
                <Link className="home-primary" href="/lab">{t("home.cta")} <span aria-hidden="true">↗</span></Link>
                <a className="home-outline" href="#defect">{t("home.tryDemo")} <span aria-hidden="true">↓</span></a>
              </div>
              <nav className="home-act-links" aria-label={t("home.story")}>
                {chapters.map((chapter) => (
                  <a href={`#${chapter}`} key={chapter}>{t(`home.act_${chapter}`)}</a>
                ))}
              </nav>
            </div>
          </section>
          <section id="defect" className="home-chapter home-defect">
            <div className="home-copy">
              <p className="home-kicker">{t("home.act_defect")}</p>
              <h2>{t("home.defectTitle")}</h2>
              <p className="home-summary">{t("home.defectBody")}</p>
              <FirstCheckDemo locale={locale} />
            </div>
          </section>
          <section id="proof" className="home-chapter home-proof">
            <div className="home-copy">
              <p className="home-kicker">{t("home.act_proof")}</p>
              <h2>{t("home.proofTitle")}</h2>
              <p className="home-summary">{t("home.proofBody")}</p>
              <dl className="home-example">
                <div><dt>{t("home.examplePassport")}</dt><dd>{t("home.exampleSkill")}</dd></div>
                <div><dt>{t("home.exampleBasis")}</dt><dd>{t("home.exampleReview")}</dd></div>
              </dl>
              <Link className="home-text-link" href="/passport">{t("home.openPassport")} <span aria-hidden="true">↗</span></Link>
            </div>
          </section>
          <section id="signal" className="home-chapter home-signal">
            <div className="home-copy">
              <p className="home-kicker">{t("home.act_signal")}</p>
              <h2>{t("home.signalTitle")}</h2>
              <p className="home-summary">{t("home.signalBody")}</p>
              <div className="home-entry">
                <Link className="home-primary" href="/jobs">{t("home.openJobs")} <span aria-hidden="true">↗</span></Link>
                <Link className="home-outline" href="/organizations">{t("home.openOrganizations")}</Link>
              </div>
            </div>
          </section>
        </div>
      </section>
      <section className="home-trust">
        <h2>{t("home.trustTitle")}</h2>
        <div>
          <p>{t("home.trustReview")}</p>
          <p>{t("home.trustPrivacy")}</p>
          <p>{t("home.trustAccess")}</p>
          <Link className="home-primary" href="/lab">{t("home.cta")} <span aria-hidden="true">↗</span></Link>
        </div>
      </section>
    </main>
  );
}
