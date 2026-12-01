"use client";

import { useState } from "react";

import { CompleteLesson } from "@/components/learning-progress";
import { type Locale, translate } from "@/lib/i18n";

import styles from "./http-request-lesson.module.css";

const scenarios = ["success", "missing", "unavailable"] as const;
const stages = ["browser", "api", "database", "response"] as const;
const codes = { success: 200, missing: 404, unavailable: 503 } as const;
type Scenario = (typeof scenarios)[number];

export function HttpRequestLesson({ locale }: Readonly<{ locale: Locale }>) {
  const [scenario, setScenario] = useState<Scenario>("success");
  const [index, setIndex] = useState(0);
  const stage = stages[index];
  const last = stage === "response";
  const t = (key: Parameters<typeof translate>[1]) => translate(locale, key);

  return (
    <section className={styles.lesson}>
      <fieldset className={styles.scenarios}>
        <legend>{t("httpLesson.scenario")}</legend>
        {scenarios.map((value) => (
          <label key={value}>
            <input
              type="radio"
              name="http-lesson-scenario"
              checked={scenario === value}
              onChange={() => { setScenario(value); setIndex(0); }}
            />
            {t(`httpLesson.${value}`)}
          </label>
        ))}
      </fieldset>

      <ol className={styles.stages} aria-label={t("httpLesson.path")}>
        {stages.map((value) => (
          <li key={value} aria-current={stage === value ? "step" : undefined}>
            {t(`httpLesson.${value}`)}
          </li>
        ))}
      </ol>

      <div className={styles.detail} role="status">
        <h2>{t(`httpLesson.${stage}`)}</h2>
        {stage === "browser" && <code>GET /api/books/42</code>}
        <p>{t(stage === "database" || last
          ? `httpLesson.${stage}.${scenario}`
          : `httpLesson.${stage}.detail`)}</p>
        {last && <code>HTTP {codes[scenario]}</code>}
      </div>

      {last && <CompleteLesson locale={locale} lesson="http-request" />}
      <div className={styles.actions}>
        <button type="button" aria-disabled={index === 0} onClick={() => setIndex(Math.max(0, index - 1))}>
          {t("httpLesson.previous")}
        </button>
        <button type="button" onClick={() => setIndex(last ? 0 : index + 1)}>
          {t(last ? "httpLesson.restart" : index === 0 ? "httpLesson.send" : "httpLesson.next")}
        </button>
      </div>
    </section>
  );
}
