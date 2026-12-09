"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { assessmentLabel, type Report } from "@/components/report-panel";
import { apiRequest } from "@/lib/api";
import type { Locale } from "@/lib/i18n";
import { supportsGuidedRevision } from "@/lib/learning";

type Assignment = {
  id: string; stage: string; report: Report; rubric: string; weights: Record<string, number>;
  similarity: {report_id: string; score: number} | null;
  suggested_score: number; trace_supported: boolean; scored: boolean; appeal_reason: string | null;
};
type StaffItem = { id: string; state: string };

function ReviewForm({ item, locale }: { item: Assignment; locale: Locale }) {
  const t = (key: string) => assessmentLabel(locale, key);
  const client = useQueryClient();
  const [verdict, setVerdict] = useState(item.trace_supported ? "rubric" : "revision");
  const guided = verdict === "revision" && supportsGuidedRevision(item.report.build);
  const send = useMutation({
    mutationFn: async (form: FormData) => {
      const base = `/review/${item.id}`;
      if (!item.scored) {
        const criteria = Object.fromEntries(Object.keys(item.weights).map((key) => [key, Number(form.get(key))]));
        await apiRequest(`${base}/scores`, { method: "POST", body: JSON.stringify({ criteria, notes: form.get("notes") }) });
      }
      await apiRequest(`${base}/finalize`, {
        method: "POST", body: JSON.stringify({
          confirmed: form.get("confirmed") === "on",
          return_for_revision: form.get("verdict") === "revision",
          revision_criterion: form.get("revision_criterion") ?? undefined,
        }),
      });
    },
    onSettled: () => client.invalidateQueries({ queryKey: ["review"] }),
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    send.mutate(new FormData(event.currentTarget));
  }
  const report = item.report;
  return (
    <article className="passport-section">
      <h2>{report.title}</h2>
      <p>{t(item.stage)} · {item.rubric}</p>
      <dl className="s4-details">
        <dt>{t("requirement")}</dt><dd>{t(report.requirement)}</dd>
        <dt>{t("severity")}</dt><dd>{t(report.severity)}</dd>
        <dt>{t("reproducibility")}</dt><dd>{t(report.reproducibility)}</dd>
        {(["build", "environment", "preconditions", "expected", "actual", "impact"] as const).map((key) => (
          <div key={key}><dt>{t(key)}</dt><dd>{report[key]}</dd></div>
        ))}
        <dt>{t("steps")}</dt><dd><ol>{report.steps.map((step, index) => <li key={index}>{step}</li>)}</ol></dd>
        {report.evidence_refs.length > 0 && <><dt>{t("evidence_refs")}</dt><dd>{report.evidence_refs.join("\n")}</dd></>}
        {item.appeal_reason && <><dt>{t("appealReason")}</dt><dd>{item.appeal_reason}</dd></>}
      </dl>
      <p>{t("advisory")} {item.suggested_score}/100</p>
      <p>{t(item.trace_supported ? "traceSupported" : "traceMissing")}</p>
      {item.similarity && <p className="privacy-note">
        {t("similarityNotice")} <code className="s4-hash">{item.similarity.report_id}</code>
        {" · "}{new Intl.NumberFormat(locale, { style: "percent" }).format(item.similarity.score / 100)}
      </p>}
      <form className="claim-form s4-form" onSubmit={submit}>
        {!item.scored && (
          <>
            {Object.entries(item.weights).map(([key, max]) => (
              <label key={key}>{t(key)} · 0–{max}<input type="number" name={key} min={0} max={max} required /></label>
            ))}
            <label>{t("notes")}<textarea name="notes" required maxLength={2000} rows={3} /></label>
          </>
        )}
        <label><input type="checkbox" name="confirmed" disabled={!item.trace_supported} /> {t("confirmTrace")}</label>
        <label>{t("decision")}
          <select name="verdict" value={verdict} onChange={(event) => setVerdict(event.target.value)}>
            <option value="rubric">{t("applyRubric")}</option>
            <option value="revision">{t("requestRevision")}</option>
          </select>
        </label>
        {guided && <label>{t("revisionCriterion")}
          <select name="revision_criterion" defaultValue="" required>
            <option value="">{t("chooseRevisionCriterion")}</option>
            {Object.keys(item.weights).map((key) => <option value={key} key={key}>{t(key)}</option>)}
          </select>
        </label>}
        <button type="submit" disabled={send.isPending}>{t("finalizeReview")}</button>
        {send.isError && <p role="alert">{t(send.error.message === "gate_not_reproduced" ? "notReproduced" : "error")}</p>}
      </form>
    </article>
  );
}

function StaffPanel({ locale }: { locale: Locale }) {
  const t = (key: string) => assessmentLabel(locale, key);
  const client = useQueryClient();
  const queue = useQuery({
    queryKey: ["staff-review"], queryFn: () => apiRequest<StaffItem[]>("/admin/review/queue"), retry: false,
  });
  const assign = useMutation({
    mutationFn: ({ id, reviewer }: { id: string; reviewer: FormDataEntryValue | null }) =>
      apiRequest(`/admin/submissions/${id}/assign`, { method: "POST", body: JSON.stringify({ reviewer_id: reviewer }) }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["staff-review"] }),
  });
  if (queue.isPending) return <p role="status">{t("loading")}</p>;
  if (queue.isError) return <p role="alert">{t(queue.error.message === "forbidden" ? "forbidden" : "error")}</p>;
  return (
    <section>
      <h2>{t("staffQueue")}</h2>
      {queue.data.length === 0 && <p>{t("emptyQueue")}</p>}
      {queue.data.map((item) => (
        <form key={item.id} className="claim-form" onSubmit={(event) => {
          event.preventDefault();
          assign.mutate({ id: item.id, reviewer: new FormData(event.currentTarget).get("reviewer") });
        }}>
          <p>{t(item.state)} · {item.id}</p>
          <label>{t("reviewerId")}<input name="reviewer" required /></label>
          <button disabled={assign.isPending} type="submit">{t("assign")}</button>
        </form>
      ))}
      {assign.isError && <p role="alert">{t("error")}</p>}
    </section>
  );
}

export function ReviewPanel({ locale }: { locale: Locale }) {
  const t = (key: string) => assessmentLabel(locale, key);
  const [staff, setStaff] = useState(false);
  const queue = useQuery({
    queryKey: ["review"], queryFn: () => apiRequest<Assignment[]>("/review/queue"), retry: false,
    refetchInterval: 15000,
  });
  return (
    <>
      <button type="button" aria-expanded={staff} onClick={() => setStaff((value) => !value)}>{t("staffQueue")}</button>
      {staff && <StaffPanel locale={locale} />}
      {queue.isPending && <p role="status">{t("loading")}</p>}
      {queue.isError && <p role="alert">{t(queue.error.message === "unauthenticated" ? "unauthenticated" : "error")}</p>}
      {queue.data?.length === 0 && <p>{t("emptyQueue")}</p>}
      {queue.data?.map((item) => <ReviewForm key={item.id} item={item} locale={locale} />)}
    </>
  );
}
