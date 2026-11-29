"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState, type FormEvent } from "react";

import { apiRequest } from "@/lib/api";
import { translate, type Locale, type MessageKey } from "@/lib/i18n";

type Labels = (key: string) => string;
type Complaint = { id: string; target_type: string; target_id: string; reason: string; status: string };
type AuditEntry = { id: string; action: string; target_type: string; target_id: string; actor_id: string; reason: string; created_at: string };
type Registry = {
  labs: { id: string; template__slug: string; version: string; build: string; is_published: boolean }[];
  rubrics: { code: string; is_published: boolean; weights: Record<string, number> }[];
};

function labels(locale: Locale): Labels {
  return (key) => translate(locale, `staff.${key}` as MessageKey);
}

function DecisionForm({ t, path, options }: {
  t: Labels;
  path: string;
  options: { label: string; data: Record<string, string | boolean> }[];
}) {
  const queryClient = useQueryClient();
  const [reason, setReason] = useState("");
  const decision = useMutation({
    mutationFn: (data: Record<string, string | boolean>) => apiRequest(path, {
      method: "PUT", body: JSON.stringify({ ...data, reason: reason.trim() }),
    }),
    onSuccess: async () => {
      setReason("");
      await queryClient.invalidateQueries({ queryKey: ["staff-operations"] });
    },
  });
  return (
    <>
      <label>{t("reason")}<input value={reason} onChange={(event) => setReason(event.target.value)} maxLength={80} /></label>
      <div className="account-actions">
        {options.map(({ label, data }) => (
          <button key={label} type="button" disabled={decision.isPending || !/^[-a-zA-Z0-9_]+$/.test(reason.trim())}
            onClick={() => decision.mutate(data)}>{t(label)}</button>
        ))}
      </div>
      {decision.isError && <p role="alert">{t("error")}</p>}
    </>
  );
}

export function ComplaintForm({ jobId, organizationId, locale }: {
  jobId: string; organizationId: string; locale: Locale;
}) {
  const t = labels(locale);
  const [open, setOpen] = useState(false);
  const complaint = useMutation({
    mutationFn: (form: FormData) => {
      const target = String(form.get("target"));
      return apiRequest("/complaints", {
        method: "POST", body: JSON.stringify({
          target_type: target, target_id: target === "job" ? jobId : organizationId,
          reason: String(form.get("reason")),
        }),
      });
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    complaint.mutate(new FormData(event.currentTarget));
  }
  if (complaint.isSuccess) return <p role="status">{t("reported")}</p>;
  return (
    <>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>{t("report")}</button>
      {open && <form className="claim-form s4-form" onSubmit={submit}>
        <label>{t("target")}<select name="target">
          <option value="job">{t("job")}</option><option value="organization">{t("organization")}</option>
        </select></label>
        <label>{t("reason")}<select name="reason">
          <option value="misleading">{t("misleading")}</option>
          <option value="inappropriate">{t("inappropriate")}</option>
          <option value="other">{t("other")}</option>
        </select></label>
        <button type="submit" disabled={complaint.isPending}>{t("send")}</button>
        {complaint.error?.message === "unauthenticated" && <Link href="/login">{t("signIn")}</Link>}
        {complaint.isError && complaint.error.message !== "unauthenticated" && <p role="alert">{t("error")}</p>}
      </form>}
    </>
  );
}

export function StaffOperationsPanel({ locale }: { locale: Locale }) {
  const t = labels(locale);
  const complaints = useQuery({ queryKey: ["staff-operations", "complaints"], queryFn: () => apiRequest<Complaint[]>("/admin/complaints"), retry: false });
  const audit = useQuery({ queryKey: ["staff-operations", "audit"], queryFn: () => apiRequest<AuditEntry[]>("/admin/audit"), retry: false });
  const registry = useQuery({ queryKey: ["staff-operations", "registry"], queryFn: () => apiRequest<Registry>("/admin/registry"), retry: false });
  const error = complaints.error ?? audit.error ?? registry.error;
  const date = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "medium" });
  if (error) return <p role="alert">{t(["unauthenticated", "forbidden"].includes(error.message) ? "denied" : "error")}</p>;
  if (!complaints.isSuccess || !audit.isSuccess || !registry.isSuccess) return <p role="status">{t("loading")}</p>;
  return (
    <>
      <section className="passport-section s4-hash">
        <h2>{t("complaints")}</h2>
        {complaints.data.length === 0 && <p>{t("empty")}</p>}
        {complaints.data.map((item) => <article key={item.id}>
          <h3>{t(item.target_type)} · {item.target_id}</h3>
          <p>{t(item.status)} · {item.reason}</p>
          {item.status === "open" && <DecisionForm t={t} path={`/admin/complaints/${item.id}`} options={[
            { label: "resolve", data: { status: "resolved" } }, { label: "dismiss", data: { status: "dismissed" } },
          ]} />}
        </article>)}
      </section>
      <section className="passport-section s4-hash">
        <h2>{t("registry")}</h2>
        {registry.data.labs.map((item) => <article key={item.id}>
          <h3>{item.template__slug} · {item.version}</h3><p>{item.build} · {t(item.is_published ? "published" : "unpublished")}</p>
          <DecisionForm t={t} path={`/admin/registry/labs/${item.id}`} options={[
            { label: item.is_published ? "revoke" : "publish", data: { published: !item.is_published } },
          ]} />
        </article>)}
        {registry.data.rubrics.map((item) => <article key={item.code}>
          <h3>{item.code}</h3><p>{t(item.is_published ? "published" : "unpublished")}</p>
          <ul>{Object.entries(item.weights).map(([key, value]) => (
            <li key={key}>{translate(locale, `assessment.${key}` as MessageKey)} · {value}</li>
          ))}</ul>
          <DecisionForm t={t} path={`/admin/registry/rubrics/${encodeURIComponent(item.code)}`} options={[
            { label: item.is_published ? "revoke" : "publish", data: { published: !item.is_published } },
          ]} />
        </article>)}
      </section>
      <section className="passport-section s4-hash">
        <h2>{t("audit")}</h2>
        {audit.data.length === 0 && <p>{t("empty")}</p>}
        <ol>{audit.data.map((item) => <li key={item.id}>
          <time dateTime={item.created_at}>{date.format(new Date(item.created_at))}</time> · {item.action} · {item.target_type}/{item.target_id}
          <div>{t("actor")} {item.actor_id} · {t("reason")} {item.reason}</div>
        </li>)}</ol>
      </section>
    </>
  );
}
