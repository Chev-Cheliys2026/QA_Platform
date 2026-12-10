"use client";

import Link from "next/link";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { apiRequest, ApiRequestError } from "@/lib/api";
import { bookingPracticePath } from "@/lib/learning";
import { translate, type Locale, type MessageKey } from "@/lib/i18n";

const scenarios = ["class-pass", "library-seat"] as const;
type Scenario = (typeof scenarios)[number];
type Option = "location" | "cutoff" | "last-minute" | "wording" | "seat-window" |
  "decoration" | "seat-limit" | "reminder";
type Attempt = {
  id: string;
  scenario: Scenario;
  options: Option[];
  choice: Option | "";
  accepted: boolean | null;
  explanation: string | null;
};
type History = { entries: Attempt[]; has_next: boolean };
type Action = { scenario: Scenario; key: string } | { id: string; choice: Option };

const endpoint = "/me/trainer-attempts";

export function SandboxTrainer({ locale }: { locale: Locale }) {
  const [historyPage, setHistoryPage] = useState(1);
  const [selectedId, setSelectedId] = useState<string>();
  const [savedAttempt, setSavedAttempt] = useState<Attempt>();
  const [choice, setChoice] = useState<Option>();
  const startIntent = useRef<{ scenario: Scenario; key: string }>(undefined);
  const title = useRef<HTMLHeadingElement>(null);
  const headers = { "Accept-Language": locale };
  const t = (key: MessageKey) => translate(locale, key);

  const history = useQuery({
    queryKey: ["sandbox-trainer", locale, historyPage],
    queryFn: () => apiRequest<History>(`${endpoint}?page=${historyPage}`, { headers }),
    retry: false,
  });
  const pageEntries = history.data?.entries ?? [];
  const attempt = selectedId
    ? (savedAttempt?.id === selectedId ? savedAttempt : pageEntries.find((row) => row.id === selectedId))
    : pageEntries[0];
  const update = useMutation({
    mutationFn: (action: Action) => "scenario" in action
      ? apiRequest<Attempt>(endpoint, {
        method: "POST", headers: { ...headers, "Idempotency-Key": action.key },
        body: JSON.stringify({ scenario: action.scenario }),
      })
      : apiRequest<Attempt>(`${endpoint}/${action.id}/answer`, {
        method: "PUT", headers, body: JSON.stringify({ choice: action.choice }),
      }),
    onSuccess: (result, action) => {
      setSavedAttempt(result);
      setSelectedId(result.id);
      setChoice(undefined);
      if ("scenario" in action) {
        startIntent.current = undefined;
        requestAnimationFrame(() => title.current?.focus());
      }
      void history.refetch();
    },
  });

  function start(scenario: Scenario) {
    if (startIntent.current?.scenario !== scenario) {
      startIntent.current = { scenario, key: crypto.randomUUID() };
    }
    update.mutate(startIntent.current);
  }

  const error = update.error ?? history.error;
  const blocked = error instanceof ApiRequestError && (error.status === 401 || error.status === 404);
  const pending = update.isPending;
  if (blocked) {
    return <p role="alert">{t(error.status === 401 ? "requirements.signIn" : "trainer.unavailable")}</p>;
  }

  return (
    <div className="sandbox-trainer">
      <section className="verification-path" aria-labelledby="sandbox-attempt-title">
        <h2 id="sandbox-attempt-title" ref={title} tabIndex={-1}>
          {attempt ? t(`trainer.scenario.${attempt.scenario}`) : t("trainer.choose")}
        </h2>
        {history.isPending && <p role="status">{t("progress.loading")}</p>}
        <div className="sandbox-trainer-actions">
          {scenarios.map((scenario) => (
            <button className={attempt ? undefined : "journey-primary"} type="button"
              key={scenario} disabled={pending || history.isPending || history.isError}
              onClick={() => start(scenario)}>
              {t("trainer.new")} · {t(`trainer.scenario.${scenario}`)}
            </button>
          ))}
        </div>
        {attempt && <>
          <p>{t(`trainer.prompt.${attempt.scenario}`)}</p>
          <fieldset disabled={pending || attempt.accepted !== null}>
            <legend>{t("trainer.chooseQuestion")}</legend>
            {attempt.options.map((option) => (
              <label key={option}>
                <input type="radio" name="sandbox-trainer-choice" value={option}
                  checked={(attempt.choice || choice) === option} onChange={() => setChoice(option)} />
                {t(`trainer.option.${option}`)}
              </label>
            ))}
          </fieldset>
          {attempt.accepted === null && (
            <button className="journey-primary" type="button" disabled={pending || !choice}
              onClick={() => choice && update.mutate({ id: attempt.id, choice })}>
              {t("requirements.check")}
            </button>
          )}
        </>}
        <div className="sandbox-trainer-message" role="status" data-testid="trainer-feedback">
          {pending ? t("requirements.pending") : attempt?.explanation}
        </div>
        {error && <p role="alert">{t("trainer.error")}</p>}
        {history.isError && <button type="button" onClick={() => void history.refetch()}>
          {t("requirements.retry")}
        </button>}
        <Link href={bookingPracticePath}>{t("firstPractice.practice.action")}</Link>
      </section>
      <section className="verification-path" aria-labelledby="sandbox-history-title">
        <h2 id="sandbox-history-title">{t("trainer.history")}</h2>
        {history.isSuccess && pageEntries.length === 0 && <p>{t("trainer.empty")}</p>}
        <ol className="sandbox-trainer-history">
          {pageEntries.map((row) => (
            <li key={row.id}>
              <button type="button" disabled={pending} aria-pressed={row.id === attempt?.id}
                onClick={() => { setSelectedId(row.id); setSavedAttempt(row); setChoice(undefined); update.reset(); }}>
                {t(`trainer.scenario.${row.scenario}`)} · {t(row.accepted === null ? "trainer.open" : "trainer.answered")}
              </button>
            </li>
          ))}
        </ol>
        <div className="sandbox-trainer-actions">
          {historyPage > 1 && <button type="button" disabled={pending}
            onClick={() => setHistoryPage(historyPage - 1)}>{t("trainer.previous")}</button>}
          {history.data?.has_next && <button type="button" disabled={pending}
            onClick={() => setHistoryPage(historyPage + 1)}>{t("trainer.next")}</button>}
        </div>
      </section>
    </div>
  );
}
