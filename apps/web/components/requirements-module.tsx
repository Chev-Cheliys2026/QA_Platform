"use client";

import Link from "next/link";
import { useEffect, useState, useTransition } from "react";

import { CompleteLesson } from "@/components/learning-progress";
import { bookingPracticePath } from "@/lib/learning";
import { translate, type Locale, type MessageKey } from "@/lib/i18n";
import { moduleStages, type ModuleFeedback, type ModuleStage } from "@/lib/requirements-module";

const exerciseOptions = {
  retrieval: ["style", "actor", "observation"],
  trainer: ["timing", "screen", "boundary"],
} as const;

export function RequirementsModule({ locale, initial, rememberAction, submitAction }: {
  locale: Locale;
  initial: ModuleStage;
  rememberAction: () => Promise<void>;
  submitAction: (stage: string, choice: string) => Promise<ModuleFeedback>;
}) {
  const [stage, setStage] = useState(initial);
  const [choice, setChoice] = useState("");
  const [feedback, setFeedback] = useState<ModuleFeedback>();
  const [networkError, setNetworkError] = useState(false);
  const [pending, startTransition] = useTransition();
  const t = (key: MessageKey) => translate(locale, key);

  useEffect(() => {
    void rememberAction().catch(() => undefined);
  }, [rememberAction]);

  const exercise = stage === "retrieval" || stage === "trainer" ? stage : undefined;
  const advancement = feedback?.status === "advance" ? feedback : undefined;

  function continueTo(next: ModuleStage) {
    setStage(next);
    setChoice("");
    setFeedback(undefined);
    document.getElementById("requirements-module-title")?.focus();
  }

  function submit() {
    startTransition(async () => {
      setNetworkError(false);
      try {
        const response = await submitAction(stage, choice);
        if (response.status === "advance" && !response.message) continueTo(response.next);
        else setFeedback(response);
      } catch {
        setNetworkError(true);
      }
    });
  }

  return (
    <div className="requirements-layout" data-module-stage={stage}>
      <nav className="requirements-steps" aria-label={t("requirements.steps")}>
        <ol>
          {moduleStages.map((step, index) => (
            <li key={step} value={index + 1} aria-current={stage === step ? "step" : undefined}>{t(`requirements.stage.${step}`)}</li>
          ))}
        </ol>
      </nav>
      <section className="wiki-exercise requirements-panel" aria-labelledby="requirements-module-title">
        <h2 id="requirements-module-title" tabIndex={-1}>{t(`requirements.stage.${stage}`)}</h2>
        {stage === "lesson" && <>
          <p>{t("requirements.lesson")}</p>
          <p>{t("requirements.example")}</p>
          <p>{t("requirements.counterexample")}</p>
        </>}
        {exercise && (
          <fieldset disabled={pending || Boolean(advancement)}>
            <legend>{t(`requirements.${exercise}.prompt`)}</legend>
            {exerciseOptions[exercise].map((option) => (
              <label key={option}>
                <input type="radio" name="requirements-choice" value={option} checked={choice === option}
                  onChange={() => setChoice(option)} />
                {t(`requirements.choice.${option}`)}
              </label>
            ))}
          </fieldset>
        )}
        {stage === "practice" && <p>{t("requirements.practice")}</p>}
        <div data-testid="requirements-feedback" role="status">
          {feedback && "message" in feedback && feedback.message}
        </div>
        {networkError && <p role="alert">{t("requirements.networkError")}</p>}
        {feedback?.status === "invalid" && <p role="alert">{t("requirements.invalid")}</p>}
        {feedback?.status === "signIn" && (
          <p role="alert">{t("requirements.signIn")} <Link href="/login">{t("nav.login")}</Link></p>
        )}
        {stage !== "ready" && (advancement ? (
          <button type="button" className="journey-primary" data-testid="requirements-continue"
            onClick={() => continueTo(advancement.next)}>{t("requirements.continue")}</button>
        ) : (
          <button type="button" className="journey-primary" data-testid="requirements-submit"
            disabled={pending || Boolean(exercise && !choice) || feedback?.status === "signIn"}
            onClick={submit}>
            {t(pending ? "requirements.pending" : networkError ? "requirements.retry" :
              exercise ? "requirements.check" : stage === "practice" ? "requirements.reveal" : "requirements.start")}
          </button>
        ))}
        {stage === "ready" && <>
          <p>{t("requirements.transfer")}</p>
          <CompleteLesson lesson="requirements" locale={locale} showLoading>
            <Link className="journey-primary" href={bookingPracticePath}>{t("firstPractice.practice.action")}</Link>
          </CompleteLesson>
        </>}
        {stage !== "ready" && <p>
          <Link href={bookingPracticePath}>{t("requirements.openLabDirect")}</Link>
        </p>}
        {stage !== "lesson" && <details>
          <summary>{t("requirements.revisit")}</summary>
          <p>{t("requirements.lesson")}</p>
          <p>{t("requirements.example")}</p>
        </details>}
        <details open={stage === "lesson" || stage === "ready"}>
          <summary>{t("requirements.criteria.title")}</summary>
          <p>{t("requirements.criteria.body")}</p>
          <p>{t("requirements.career")}</p>
        </details>
      </section>
    </div>
  );
}
