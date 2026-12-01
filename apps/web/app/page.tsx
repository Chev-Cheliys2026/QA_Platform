import Link from "next/link";

import { currentLocale } from "@/components/site-shell";
import { translate } from "@/lib/i18n";
import { currentSession } from "@/lib/server-session";

import "./home.css";

export default async function HomePage() {
  const [locale, session] = await Promise.all([currentLocale(), currentSession()]);
  const t = (key: Parameters<typeof translate>[1]) => translate(locale, key);
  return (
    <main className="home">
      <section className="home-chapter home-intro">
        <div className="home-copy">
          <h1>{t("home.title")}</h1>
          <p className="home-summary">{t("home.body")}</p>
          <div className="home-entry">
            <Link className="home-primary" href={session ? "/dashboard" : "/register"}>
              {t(session ? "nav.dashboard" : "home.start")}
            </Link>
            {!session && <Link className="home-outline" href="/login">{t("nav.login")}</Link>}
          </div>
        </div>
      </section>
    </main>
  );
}
