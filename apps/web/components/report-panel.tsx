"use client";

import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useRef, useState } from "react";

import { ReportHistory } from "@/components/report-history";
import { apiRequest } from "@/lib/api";
import { type Locale, type MessageKey, translate } from "@/lib/i18n";
import { isBookingBuild, refundsLabPath, supportsGuidedRevision, verifiedSkillsPath } from "@/lib/learning";

export type Report = {
  title: string;
  severity: string;
  preconditions: string;
  environment: string;
  build: string;
  steps: string[];
  expected: string;
  actual: string;
  evidence_refs: string[];
  impact: string;
  reproducibility: string;
  area: string;
  requirement: string;
};

type Submission = {
  id: string;
  state: string;
  version: number;
  report: Report;
  rubric: string;
  attempt_remaining: number;
  next_attempt_at: string | null;
  can_appeal: boolean;
  revision_feedback: string | null;
  revision_guidance?: { criterion: string; reviewed_version: number; notes: string } | null;
  result: { band: string; total: number; criteria: Record<string, number>; notes: string; reproduced: boolean } | null;
};

type SubmissionAvailability = Pick<Submission, "attempt_remaining" | "next_attempt_at">;

const submissionsKey = ["submissions"] as const;

export function useReportSubmissions() {
  return useQuery({
    queryKey: submissionsKey,
    queryFn: () => apiRequest<Submission[]>("/me/submissions"),
    refetchInterval: 15000,
  });
}

export function SubmissionAvailabilityNotice({ locale, availability }: {
  locale: Locale;
  availability?: SubmissionAvailability;
}) {
  if (!availability) return null;
  const t = (key: string) => assessmentLabel(locale, key);
  if (availability.attempt_remaining === 0) {
    return <p role="status">{t("attemptsExhausted")}</p>;
  }
  const next = availability.next_attempt_at;
  if (!next) return null;
  const date = new Intl.DateTimeFormat(locale, {
    day: "numeric", month: "short", year: "numeric",
    hour: "2-digit", minute: "2-digit", timeZone: "Asia/Tashkent", timeZoneName: "short",
  }).format(new Date(next));
  return <p role="status">{t("nextAttempt")} <time dateTime={next}>{date}</time>. {t("draftWhileWaiting")}</p>;
}

type Session = { id: string; report_build: string };
type Labels = (key: string) => string;

const shopRequirements = [
  ["cart", "SHOP-CART-PRICE-001"],
  ["cart", "SHOP-CART-QTY-002"],
  ["catalog", "SHOP-FILTER-PRICE-004"],
  ["checkout", "SHOP-CHECKOUT-EMAIL-006"],
  ["orders", "SHOP-ORDER-AUTH-009"],
] as const;

function requirementsFor(build: string): readonly (readonly [string, string])[] {
  if (build.startsWith("booking-refunds-lab@")) {
    return [["booking", "BOOKING-REFUND-001"], ["booking", "BOOKING-REFUND-002"], ["booking", "BOOKING-REFUND-003"]];
  }
  if (build.startsWith("booking-lab@1.1.0-")) {
    return [["booking", "BOOKING-CANCEL-001"], ["booking", "BOOKING-CANCEL-002"], ["booking", "BOOKING-CANCEL-003"]];
  }
  if (build.startsWith("orders-lab@1.1.0-")) {
    return [["orders", "ORDER-STATE-001"], ["orders", "ORDER-STATE-002"], ["orders", "ORDER-STATE-003"]];
  }
  if (build.startsWith("booking-lab@")) return [["booking", "BOOKING-CANCEL-001"]];
  if (build.startsWith("orders-lab@")) return [["orders", "ORDER-STATE-001"]];
  return shopRequirements;
}

const longFields = ["preconditions", "steps", "expected", "actual", "evidence_refs", "impact"] as const;
const criterionFields = new Map<string, readonly string[]>([
  ["reproduction", ["preconditions", "steps"]],
  ["expected_actual", ["expected", "actual"]],
  ["evidence", ["evidence_refs"]],
  ["impact", ["impact"]],
  ["environment", ["environment"]],
  ["structure", ["title"]],
]);

export function assessmentLabel(locale: Locale, key: string): string {
  return translate(locale, `assessment.${key}` as MessageKey);
}

function ReportForm({ initial, build, t, locale, availability, busy, onSave, onCancel, fromObservation = false, guidance }: {
  initial?: Report; build: string; t: Labels; locale: Locale;
  availability?: SubmissionAvailability; busy: boolean; fromObservation?: boolean;
  guidance?: { criterion: string; descriptionId: string };
  onSave: (report: Report) => void; onCancel: () => void;
}) {
  const requirements = requirementsFor(build);
  const formRef = useRef<HTMLFormElement>(null);
  const targets = guidance ? criterionFields.get(guidance.criterion) ?? ["title"] : ["title"];
  const firstTarget = targets[0];
  useEffect(() => {
    formRef.current?.querySelector<HTMLElement>(`[name="${firstTarget}"]`)?.focus();
  }, [firstTarget]);

  function describedBy(field: string) {
    return targets.includes(field) ? guidance?.descriptionId : undefined;
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const field = (name: string) => String(form.get(name) ?? "").trim();
    const lines = (name: string) => field(name).split("\n").map((part) => part.trim()).filter(Boolean);
    const requirement = field("requirement");
    const area = requirements.find((item) => item[1] === requirement)?.[0] ?? "";
    onSave({
      title: field("title"), severity: field("severity"), preconditions: field("preconditions"),
      environment: field("environment"), build, steps: lines("steps"), expected: field("expected"),
      actual: field("actual"), evidence_refs: lines("evidence_refs"), impact: field("impact"),
      reproducibility: field("reproducibility"), area, requirement,
    });
  }

  const metadata = <>
      <label>{t("environment")}<input name="environment" aria-describedby={describedBy("environment")} defaultValue={initial?.environment} maxLength={240} required /></label>
      <p>{t("build")} · {build}</p>
      <label>{t("requirement")}
        <select name="requirement" defaultValue={initial?.requirement ?? ""} required>
          <option value="">{t("chooseRequirement")}</option>
          {requirements.map(([, id]) => <option key={id} value={id}>{t(id)}</option>)}
        </select>
      </label>
      <label>{t("severity")}
        <select name="severity" defaultValue={initial?.severity ?? "medium"}>
          {["low", "medium", "high", "critical"].map((value) => <option key={value} value={value}>{t(value)}</option>)}
        </select>
      </label>
      <label>{t("reproducibility")}
        <select name="reproducibility" defaultValue={initial?.reproducibility ?? "always"}>
          {["always", "sometimes", "once"].map((value) => <option key={value} value={value}>{t(value)}</option>)}
        </select>
      </label>
  </>;

  return (
    <form className="claim-form s4-form" ref={formRef} data-guided-revision={guidance ? "" : undefined} onSubmit={submit}>
      <p>{t("demo")}</p>
      <SubmissionAvailabilityNotice locale={locale} availability={availability} />
      <label>{t("title")}<input name="title" aria-describedby={describedBy("title")} defaultValue={initial?.title} maxLength={160} required /></label>
      {fromObservation ? (
        <details className="report-metadata">
          <summary>{translate(locale, "workbench.reportDetails")}</summary>
          {metadata}
        </details>
      ) : metadata}
      {longFields.map((field) => {
        const value = initial?.[field];
        return (
          <label key={field}>{t(field)}
            <textarea name={field} aria-describedby={describedBy(field)} defaultValue={Array.isArray(value) ? value.join("\n") : value}
              maxLength={field === "steps" ? 6000 : field === "evidence_refs" ? 2000 : 1500}
              required={field !== "evidence_refs"} rows={3} />
          </label>
        );
      })}
      <div className="lab-actions">
        <button disabled={busy} type="submit">{t("save")}</button>
        <button disabled={busy} type="button" onClick={onCancel}>{t("cancel")}</button>
      </div>
    </form>
  );
}

export function ReportPanel({ locale, session, reports, filterBuild, refundsAvailable = false, prepared, onDraftClose }: {
  locale: Locale; session?: Session; reports: ReturnType<typeof useReportSubmissions>;
  filterBuild?: (build: string) => boolean;
  refundsAvailable?: boolean;
  prepared?: Report;
  onDraftClose?: () => void;
}) {
  const t = (key: string) => assessmentLabel(locale, key);
  const client = useQueryClient();
  const [editor, setEditing] = useState<Submission | "new" | null>(null);
  const editing = editor ?? (prepared ? "new" : null);
  function closeEditor() {
    setEditing(null);
    onDraftClose?.();
  }
  const retryKey = useRef<{ body: string; key: string } | null>(null);
  const save = useMutation({
    mutationFn: (report: Report) => {
      const body = JSON.stringify(report);
      if (editing && editing !== "new") {
        return apiRequest(`/submissions/${editing.id}`, {
          method: "PATCH", body, headers: { "If-Match": `"${editing.version}"` },
        });
      }
      if (session === undefined) throw new Error("request_failed");
      if (retryKey.current?.body !== body) retryKey.current = { body, key: crypto.randomUUID() };
      return apiRequest(`/lab-sessions/${session.id}/submissions`, {
        method: "POST", body, headers: { "Idempotency-Key": retryKey.current.key },
      });
    },
    onSuccess: () => {
      retryKey.current = null;
      closeEditor();
      return client.invalidateQueries({ queryKey: submissionsKey });
    },
  });
  const action = useMutation({
    mutationFn: ({ id, operation, data }: { id: string; operation: "submit" | "appeal"; data: object }) =>
      apiRequest(`/submissions/${id}/${operation}`, { method: "POST", body: JSON.stringify(data) }),
    onSuccess: () => client.invalidateQueries({ queryKey: submissionsKey }),
    onError: (error) => {
      if (error.message === "quota_exceeded") void client.invalidateQueries({ queryKey: submissionsKey });
    },
  });
  const error = (save.error ?? action.error ?? reports.error)?.message;
  const message = error && ["quota_exceeded", "unauthenticated", "validation_failed", "rate_limited", "conflict"].includes(error)
    ? error : "error";

  const shownReports = filterBuild
    ? reports.data?.filter(({ report }) => filterBuild(report.build))
    : reports.data;

  return (
    <section className="passport-section" aria-labelledby="submissions-heading">
      <h2 id="submissions-heading" tabIndex={-1}>{t("reports")}</h2>
      {save.isSuccess && !editing && <p role="status">{translate(locale, "workspace.saved")}</p>}
      {reports.isPending && <p role="status">{t("loading")}</p>}
      {error && <p role="alert">{t(message)}</p>}
      {reports.isError && <button type="button" onClick={() => void reports.refetch()}>{t("retry")}</button>}
      {session && !editing && <button type="button" onClick={() => { save.reset(); setEditing("new"); }}>{t("new")}</button>}
      {editing === "new" && session && (
        <ReportForm key={prepared?.requirement ?? "new"} initial={prepared} fromObservation={Boolean(prepared)} build={session.report_build} t={t}
          locale={locale} availability={reports.data?.[0]} busy={save.isPending} onSave={(report) => save.mutate(report)} onCancel={closeEditor} />
      )}
      {shownReports?.length === 0 && !editing && <p>{t("empty")}</p>}
      {shownReports?.map((entry) => {
        const editable = entry.state === "draft" || entry.state === "needs_revision";
        const revision = entry.state === "needs_revision";
        const queued = revision && entry.result !== null;
        const guidance = revision && supportsGuidedRevision(entry.report.build) ? entry.revision_guidance : null;
        const guidanceId = `revision-guidance-${entry.id}`;
        const editingThis = editing !== null && editing !== "new" && editing.id === entry.id;
        const passed = entry.state === "finalized" && (entry.result?.band === "pass" || entry.result?.band === "excellent");
        const delayed = entry.next_attempt_at !== null;
        return (
          <article key={entry.id} className="passport-section">
            <h3>{entry.report.title}</h3>
            <p role="status">{t(entry.state)} · {t("version")} {entry.version}</p>
            <p>{t("remaining")} {entry.attempt_remaining}</p>
            {editable && <SubmissionAvailabilityNotice locale={locale} availability={entry} />}
            {guidance && (
              <section className="review-outcome" data-band="needs_revision" aria-labelledby={`${guidanceId}-title`}>
                <h4 id={`${guidanceId}-title`}>{t("revisionPriority")}</h4>
                <p>{t("reviewedVersion").replace("{version}", String(guidance.reviewed_version))} · {t(guidance.criterion)}</p>
                <p className="review-notes" id={guidanceId}>{guidance.notes}</p>
              </section>
            )}
            {!guidance && entry.revision_feedback && (
              <div className="review-outcome" data-band="needs_revision">
                <h4>{t("notes")}</h4>
                <p className="review-notes">{entry.revision_feedback}</p>
              </div>
            )}
            {entry.result && (
              <div className="review-outcome" data-band={entry.result.band}>
                <h4>{t(entry.result.band)}</h4>
                <p>{entry.result.total}/100 · {t(entry.result.reproduced ? "reproduced" : "notReproduced")}</p>
                {!guidance && entry.result.notes && <div>
                  <h5>{t("notes")}</h5>
                  <p className="review-notes">{entry.result.notes}</p>
                </div>}
                <details>
                  <summary>{translate(locale, "reviewOutcome.criteria")}</summary>
                  <dl>{Object.entries(entry.result.criteria).map(([key, value]) => <div key={key}><dt>{t(key)}</dt><dd>{value}</dd></div>)}</dl>
                </details>
                {passed && supportsGuidedRevision(entry.report.build) && <div className="review-links">
                  {refundsAvailable && isBookingBuild(entry.report.build) && <Link className="journey-primary" href={refundsLabPath}>{translate(locale, "firstPractice.refunds.action")}</Link>}
                  <Link href={verifiedSkillsPath}>{translate(locale, "firstPractice.passport.action")}</Link>
                </div>}
              </div>
            )}
            {editingThis && (
              <ReportForm key={editing.id} initial={editing.report} build={editing.report.build} t={t}
                locale={locale} busy={save.isPending} onSave={(report) => save.mutate(report)} onCancel={closeEditor}
                guidance={guidance ? { criterion: guidance.criterion, descriptionId: guidanceId } : undefined} />
            )}
            {editingThis && guidance && save.error?.message === "conflict" && (
              <a href="#submissions-heading" target="_blank" rel="noopener">{t("openCurrentRevision")}</a>
            )}
            {editable && !editing && (
              <div className="lab-actions">
                <button className={revision ? "journey-primary" : undefined} type="button" onClick={() => { save.reset(); setEditing(entry); }}>
                  {revision ? translate(locale, "reviewOutcome.revise") : t("edit")}
                </button>
                <button type="button" disabled={Boolean(delayed) || queued || entry.attempt_remaining === 0 || action.isPending}
                  onClick={() => action.mutate({ id: entry.id, operation: "submit", data: { version: entry.version } })}>{t("submit")}</button>
              </div>
            )}
            {queued && <p>{translate(locale, "reviewOutcome.revisionHint")}</p>}
            {supportsGuidedRevision(entry.report.build) && <ReportHistory id={entry.id} currentVersion={entry.version} locale={locale} />}
            {entry.can_appeal && (
              <form className="claim-form s4-form" onSubmit={(event) => {
                event.preventDefault();
                const reason = new FormData(event.currentTarget).get("reason");
                action.mutate({ id: entry.id, operation: "appeal", data: { reason } });
              }}>
                <label>{t("appealReason")}<textarea name="reason" required maxLength={1500} rows={2} /></label>
                <button type="submit" disabled={action.isPending}>{t("appeal")}</button>
              </form>
            )}
          </article>
        );
      })}
    </section>
  );
}
