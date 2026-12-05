"use client";

import Link from "next/link";
import { useState } from "react";

import { bookingDemoCompleted, bookingDemoCookie } from "@/lib/booking-demo";
import { translate, type Locale } from "@/lib/i18n";

const cases = [
  { id: "before", expected: "free", observed: "free" },
  { id: "boundary", expected: "free", observed: "paid" },
] as const;

type CaseId = (typeof cases)[number]["id"];

export function FirstCheckDemo({ locale, signedIn }: { locale: Locale; signedIn: boolean }) {
  const [checked, setChecked] = useState<CaseId[]>([]);
  const [latest, setLatest] = useState<CaseId>();
  const t = (key: Parameters<typeof translate>[1]) => translate(locale, key);
  const complete = checked.length === cases.length;

  function run(id: CaseId) {
    setChecked((previous) => previous.includes(id) ? previous : [...previous, id]);
    setLatest(id);
  }

  function rememberDemo() {
    const secure = window.location.protocol === "https:" ? "; Secure" : "";
    document.cookie = `${bookingDemoCookie}=${bookingDemoCompleted}; Path=/; Max-Age=86400; SameSite=Lax${secure}`;
  }

  return (
    <section className="booking-demo" id="booking-demo" aria-labelledby="booking-demo-title">
      <header className="booking-demo-header">
        <p className="home-kicker">{t("home.booking.preview")}</p>
        <h2 id="booking-demo-title">{t("home.booking.title")}</h2>
      </header>
      <div className="booking-demo-body">
        <p className="booking-rule"><strong>{t("home.act_requirement")}</strong>{t("home.booking.rule")}</p>
        <p className="booking-hint">{t("home.booking.prompt")}</p>
        <div className="booking-cases">
          {cases.map(({ id, expected, observed }) => {
            const revealed = checked.includes(id);
            return (
              <article className="booking-case" key={id} data-result={revealed ? observed : undefined}>
                <h3>{t(`home.booking.${id}`)}</h3>
                <dl aria-hidden={!revealed}>
                  <dt>{t("home.booking.expected")}</dt>
                  <dd>{revealed ? t(`home.booking.${expected}`) : "—"}</dd>
                  <dt>{t("home.booking.observed")}</dt>
                  <dd>{revealed ? t(`home.booking.${observed}`) : "—"}</dd>
                </dl>
                <button type="button" className="home-outline" onClick={() => run(id)}>
                  {t(`home.booking.run_${id}`)}
                </button>
              </article>
            );
          })}
        </div>
        <div className="booking-demo-footer">
          <p role="status">{latest && t(complete ? "home.booking.complete" : `home.booking.result_${latest}`)}</p>
          {complete && (
            <Link className="home-primary" href={signedIn ? "/dashboard" : "/register"} onClick={rememberDemo} prefetch={false}>
              {t(signedIn ? "home.booking.continue" : "home.booking.register")}
            </Link>
          )}
        </div>
      </div>
    </section>
  );
}
