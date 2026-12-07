"use client";

import Link from "next/link";
import { useState } from "react";

import { rememberBookingDemo } from "@/lib/booking-demo";
import { translate, type Locale } from "@/lib/i18n";

const cases = [
  { id: "before", expected: "free", observed: "free" },
  { id: "boundary", expected: "free", observed: "paid" },
] as const;

type CaseId = (typeof cases)[number]["id"];
const presentations = ["professional", "story"] as const;
type Presentation = (typeof presentations)[number];

export function FirstCheckDemo({ locale, signedIn, completed }: {
  locale: Locale;
  signedIn: boolean;
  completed: boolean;
}) {
  const [presentation, setPresentation] = useState<Presentation>("professional");
  const [checked, setChecked] = useState<CaseId[]>(() => completed ? cases.map(({ id }) => id) : []);
  const [latest, setLatest] = useState<CaseId>();
  const t = (key: Parameters<typeof translate>[1]) => translate(locale, key);
  const complete = checked.length === cases.length;

  function run(id: CaseId) {
    if (!checked.includes(id)) {
      const next = [...checked, id];
      setChecked(next);
      if (next.length === cases.length) rememberBookingDemo();
    }
    setLatest(id);
  }

  return (
    <section className="booking-demo" id="booking-demo" aria-labelledby="booking-demo-title">
      <header className="booking-demo-header">
        <p className="home-kicker">{t("home.booking.preview")}</p>
        <h2 id="booking-demo-title">{t("home.booking.title")}</h2>
      </header>
      <div className="booking-demo-body">
        <div className="booking-presentations" role="group" aria-label={t("home.booking.presentation")}>
          {presentations.map((mode) => (
            <button key={mode} type="button" className="home-outline"
              aria-pressed={presentation === mode} onClick={() => setPresentation(mode)}>
              {t(`home.booking.${mode}`)}
            </button>
          ))}
        </div>
        <p className="booking-intro">{t(`home.booking.${presentation}Brief`)}</p>
        <p className="booking-rule"><strong>{t("home.act_requirement")}</strong>{t("home.booking.rule")}</p>
        <p className="booking-hint">{t("home.booking.prompt")}</p>
        <div className="booking-cases">
          {cases.map(({ id, expected, observed }) => {
            const revealed = checked.includes(id);
            return (
              <article className="booking-case" key={id} data-case={id}
                data-result={revealed ? observed : undefined}>
                <h3>{t(`home.booking.${id}`)}</h3>
                <dl aria-hidden={!revealed}>
                  <dt>{t("home.booking.expected")}</dt>
                  <dd>{revealed ? t(`home.booking.${expected}`) : "—"}</dd>
                  <dt>{t("home.booking.observed")}</dt>
                  <dd>{revealed ? t(`home.booking.${observed}`) : "—"}</dd>
                </dl>
                {revealed && <p className="booking-case-outcome">
                  {t(expected === observed ? "home.booking.matches" : "home.booking.differs")}
                </p>}
                <button type="button" className="home-outline" onClick={() => run(id)}>
                  {t(`home.booking.run_${id}`)}
                </button>
              </article>
            );
          })}
        </div>
        <div className="booking-demo-footer">
          <p role="status">{complete ? t("home.booking.complete") : latest && t(`home.booking.result_${latest}`)}</p>
          {complete && (
            <>
              <p className="booking-next" id="booking-next">{t("home.booking.next")}</p>
              <Link className="home-primary" href={signedIn ? "/dashboard" : "/register"}
                aria-describedby="booking-next" prefetch={false}>
                {t(signedIn ? "home.booking.continue" : "home.booking.register")}
              </Link>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
