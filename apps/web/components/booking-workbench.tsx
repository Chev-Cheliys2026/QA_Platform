"use client";

import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import type { Report } from "@/components/report-panel";
import { apiRequest } from "@/lib/api";
import { type Locale, type MessageKey, translate } from "@/lib/i18n";

const cases = [23, 24, 25] as const;
type Hours = (typeof cases)[number];
type Result = "cancelled" | "blocked";

function expectedFor(hours: Hours): Result {
  return hours < 24 ? "blocked" : "cancelled";
}

export function BookingWorkbench({ locale, getSession, onDraft }: {
  locale: Locale;
  getSession: () => Promise<{ id: string; report_build: string }>;
  onDraft: (report: Report) => void;
}) {
  const t = (key: MessageKey) => translate(locale, key);
  const [hours, setHours] = useState<Hours>(24);
  const [observations, setObservations] = useState<Partial<Record<Hours, { result: Result; build: string }>>>({});
  const [latest, setLatest] = useState<Hours>();
  const check = useMutation({
    mutationFn: async (value: Hours) => {
      const session = await getSession();
      const response = await apiRequest<{ result: Result }>(`/lab-sessions/${session.id}/booking-check`, {
        method: "POST", body: JSON.stringify({ hours: value }),
      });
      return { value, result: response.result, build: session.report_build };
    },
    onSuccess: ({ value, result, build }) => {
      setObservations((current) => {
        const sameSession = Object.values(current).every((item) => item.build === build);
        return { ...(sameSession ? current : {}), [value]: { result, build } };
      });
      setLatest(value);
    },
  });

  function prepareDraft(value: Hours, observed: Result, build: string) {
    const time = t(`workbench.at${value}`);
    onDraft({
      title: time, severity: "medium", preconditions: t("workbench.ready"), environment: t("workbench.environment"),
      build, steps: [time, t("workbench.run")], expected: t(`workbench.${expectedFor(value)}`),
      actual: t(`workbench.${observed}`), evidence_refs: [], impact: "", reproducibility: "always", area: "booking",
      requirement: { 23: "BOOKING-CANCEL-002", 24: "BOOKING-CANCEL-001", 25: "BOOKING-CANCEL-003" }[value],
    });
  }

  return (
    <section className="booking-workspace-panel workbench" aria-labelledby="booking-stand">
      <h2 id="booking-stand">{t("workspace.stand")}</h2>
      <form onSubmit={(event) => { event.preventDefault(); check.mutate(hours); }}>
        <fieldset disabled={check.isPending}>
          <legend>{t("workbench.choose")}</legend>
          <div className="workbench-choices">
            {cases.map((value) => (
              <label key={value}>
                <input type="radio" name="booking-hours" value={value} checked={hours === value} onChange={() => setHours(value)} />
                <span>{t(`workbench.hours${value}`)}</span>
              </label>
            ))}
          </div>
          <button className="journey-primary" data-testid="booking-run" type="submit">
            {t(check.isPending ? "lab.starting" : "workbench.run")}
          </button>
        </fieldset>
      </form>
      <p className="workbench-status" role="status">
        {latest !== undefined && observations[latest] && (
          <>{t(`workbench.at${latest}`)} · {t(`workbench.${observations[latest].result}`)}</>
        )}
      </p>
      {check.isError && <p role="alert">{t("workbench.error")}</p>}
      {latest !== undefined && (
        <ul className="workbench-results" aria-label={t("workbench.observations")}>
          {cases.map((value) => {
            const observation = observations[value];
            if (!observation) return null;
            const expected = expectedFor(value);
            const mismatch = observation.result !== expected;
            return (
              <li key={value} data-testid={`booking-result-${value}`} data-mismatch={mismatch}>
                <strong>{t(`workbench.at${value}`)} · {t(mismatch ? "workbench.mismatch" : "workbench.matches")}</strong>
                <dl>
                  <div><dt>{t("workbench.expected")}</dt><dd>{t(`workbench.${expected}`)}</dd></div>
                  <div><dt>{t("workbench.actual")}</dt><dd>{t(`workbench.${observation.result}`)}</dd></div>
                </dl>
                {mismatch && <button className="journey-primary" type="button"
                  onClick={() => prepareDraft(value, observation.result, observation.build)}>{t("workbench.draft")}</button>}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
