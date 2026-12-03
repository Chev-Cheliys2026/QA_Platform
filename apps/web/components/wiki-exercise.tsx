"use client";

import { useState } from "react";

import { type Locale, translate } from "@/lib/i18n";
import { learningTopics } from "@/lib/learning";

type Topic = (typeof learningTopics)[number];

export function WikiExercise({ locale, topic }: { locale: Locale; topic: Topic }) {
  const [choice, setChoice] = useState<"a" | "b">();
  const t = (key: Parameters<typeof translate>[1]) => translate(locale, key);
  return (
    <section className="wiki-exercise" aria-labelledby="wiki-exercise-title">
      <h2 id="wiki-exercise-title">{t("wiki.try")}</h2>
      <fieldset>
        <legend>{t(`wiki.${topic}.question`)}</legend>
        {(["a", "b"] as const).map((value) => (
          <label key={value}>
            <input type="radio" name="wiki-choice" checked={choice === value} onChange={() => setChoice(value)} />
            {t(`wiki.${topic}.${value}`)}
          </label>
        ))}
      </fieldset>
      <p role="status">{choice && t(`wiki.${topic}.${choice === "a" ? "correct" : "retry"}`)}</p>
    </section>
  );
}
