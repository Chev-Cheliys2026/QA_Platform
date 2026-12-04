"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRef, useState, type FormEvent } from "react";

import { trainingLabTitle } from "@/components/confirmed-skill-levels";
import { apiRequest } from "@/lib/api";
import { translate, type Locale, type MessageKey } from "@/lib/i18n";
import { useJobSkills } from "@/lib/job-skills";
import { isSkillLevel } from "@/lib/skill-levels";

type Application = {
  id: string;
  job_title: string;
  status: string;
  version: number;
  allowed_statuses: string[];
  cover_letter: string;
  profile_snapshot: { display_name?: string; city?: string };
  evidence_snapshot: {
    id: string; skill_slug: string; issuer: string; issuer_type?: "platform" | "employer";
    confirmed_level?: string; issued_at: string; valid_until: string;
  }[];
  evidence_context?: Record<string, { training_lab?: string | null; verification_published?: boolean }>;
  relevance: { confirmed: string[]; missing: string[]; required_levels?: Record<string, string> } | null;
  contact_status: string | null;
  contact_email: string | null;
  can_request_contact: boolean;
  history: { version: number; status: string; created_at: string }[];
};

function labels(locale: Locale) {
  return (key: string) => translate(locale, `applications.${key}` as MessageKey);
}

function requestError(error: Error, t: ReturnType<typeof labels>) {
  if (error.message === "unauthenticated") return t("loginRequired");
  if (error.message === "forbidden") return t("forbidden");
  return t("error");
}

export function ApplyForm({ jobId, locale }: { jobId: string; locale: Locale }) {
  const t = labels(locale);
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const request = useRef<{ cover: string; key: string } | null>(null);
  const mutation = useMutation({
    mutationFn: ({ cover, key }: { cover: string; key: string }) => apiRequest(`/jobs/${jobId}/apply`, {
      method: "POST",
      headers: { "Idempotency-Key": key },
      body: JSON.stringify({ cover_letter: cover, share_profile: true }),
    }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["candidate-applications"] }),
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (!form.get("consent")) return;
    const cover = String(form.get("cover") ?? "").trim();
    if (!request.current || request.current.cover !== cover) {
      request.current = { cover, key: crypto.randomUUID() };
    }
    mutation.mutate(request.current);
  }
  if (mutation.isSuccess) return <p role="status">{t("sent")} <Link href="/jobs/applications">{t("mine")}</Link></p>;
  return (
    <>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>{t("apply")}</button>
      {open && <form className="claim-form s4-form" onSubmit={submit}>
        <label>{t("cover")}<textarea name="cover" rows={4} maxLength={4000} /></label>
        <label><input type="checkbox" name="consent" required /> {t("consent")}</label>
        <button type="submit" disabled={mutation.isPending}>{t("send")}</button>
        {mutation.isError && <p role="alert">{requestError(mutation.error, t)}</p>}
        {mutation.error?.message === "unauthenticated" && <Link href="/login">{t("login")}</Link>}
      </form>}
    </>
  );
}

function ApplicationCard({ item, candidate, locale, queryKey, skillName }: {
  item: Application;
  candidate: boolean;
  locale: Locale;
  queryKey: string[];
  skillName: (slug: string) => string;
}) {
  const t = labels(locale);
  const status = (value: string) => t(candidate ? `candidate_${value}` : value);
  const client = useQueryClient();
  const mutation = useMutation({
    mutationFn: (value: string) => apiRequest(`/applications/${item.id}/status`, {
      method: "PUT",
      body: JSON.stringify({ status: value, version: item.version }),
    }),
    onSettled: () => client.invalidateQueries({ queryKey }),
  });
  const contact = useMutation({
    mutationFn: (decision?: string) => apiRequest(`/applications/${item.id}/contact`, decision ? {
      method: "PUT", body: JSON.stringify({ decision }),
    } : { method: "POST" }),
    onSettled: () => client.invalidateQueries({ queryKey }),
  });
  const date = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Tashkent" });
  const shortDate = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeZone: "Asia/Tashkent" });
  const relevance = item.relevance;
  return (
    <article className="passport-section s4-hash">
      <h2>{item.job_title}</h2>
      <p role="status">{status(item.status)}</p>
      {!candidate && item.status === "withdrawn" && <p>{t("withdrawalNotice")}</p>}
      {item.profile_snapshot.display_name && <p>{item.profile_snapshot.display_name}</p>}
      {item.profile_snapshot.city && <p>{item.profile_snapshot.city}</p>}
      {item.cover_letter && <p>{t("cover")} — {item.cover_letter}</p>}
      {relevance && relevance.confirmed.length + relevance.missing.length > 0 && (
        <div className="application-evidence">
          <h3>{t("snapshotCoverage")}</h3>
          <ul>
            {(["confirmed", "missing"] as const).flatMap((state) => relevance[state].map((slug) => {
              const level = relevance.required_levels?.[slug];
              return <li key={slug}>
                <strong>{skillName(slug)}</strong>
                {level && isSkillLevel(level) && <> · {translate(locale, `passport.${level}`)}</>}
                {" · "}{t(state === "confirmed" ? "requirementMet" : "requirementMissing")}
              </li>;
            }))}
          </ul>
        </div>
      )}
      {item.evidence_snapshot.length > 0 && (
        <div className="application-evidence">
          <h3>{t("evidence")}</h3>
          <ul className="application-evidence-list">
            {item.evidence_snapshot.map((entry) => {
              const context = item.evidence_context?.[entry.id];
              return <li key={entry.id}>
                <h4>{skillName(entry.skill_slug)}</h4>
                {entry.confirmed_level && isSkillLevel(entry.confirmed_level) && (
                  <p>{translate(locale, `passport.${entry.confirmed_level}`)}</p>
                )}
                <p>{entry.issuer_type ? translate(locale, `assessment.issuer_${entry.issuer_type}`) : entry.issuer}
                  {entry.issuer_type === "employer" && <> · {entry.issuer}</>}
                </p>
                {context?.training_lab && <p>{t("trainingLab")} · {trainingLabTitle(locale, context.training_lab)}</p>}
                <p>{t("snapshotValidUntil")} <time dateTime={entry.valid_until}>{shortDate.format(new Date(entry.valid_until))}</time></p>
                {context?.verification_published && (
                  <Link href={`/verify/${encodeURIComponent(entry.id)}`}>
                    {t("verifyEvidence")} <span className="sr-only">{skillName(entry.skill_slug)}</span>
                  </Link>
                )}
              </li>;
            })}
          </ul>
        </div>
      )}
      <div className="account-actions">
        {item.allowed_statuses.map((target) => <button key={target} type="button"
          disabled={mutation.isPending} onClick={() => mutation.mutate(target)}>
          {target === "withdrawn" ? t("withdraw") : status(target)}
        </button>)}
      </div>
      {mutation.isError && <p role="alert">{requestError(mutation.error, t)}</p>}
      {item.contact_status && <p>{t(`contact_${item.contact_status}`)}</p>}
      {item.contact_email && <p><a href={`mailto:${item.contact_email}`}>{item.contact_email}</a></p>}
      {item.can_request_contact &&
        <button type="button" disabled={contact.isPending} onClick={() => contact.mutate(undefined)}>{t("requestContact")}</button>}
      {candidate && item.contact_status === "pending" && <div className="account-actions">
        <button type="button" disabled={contact.isPending} onClick={() => contact.mutate("approved")}>{t("approveContact")}</button>
        <button type="button" disabled={contact.isPending} onClick={() => contact.mutate("declined")}>{t("declineContact")}</button>
      </div>}
      {candidate && item.contact_status === "approved" &&
        <button type="button" disabled={contact.isPending} onClick={() => contact.mutate("revoked")}>{t("revokeContact")}</button>}
      {contact.isError && <p role="alert">{requestError(contact.error, t)}</p>}
      <h3>{t("history")}</h3>
      <ol>{item.history.map((entry) => <li key={entry.version}>
        <time dateTime={entry.created_at}>{date.format(new Date(entry.created_at))}</time> · {status(entry.status)}
      </li>)}</ol>
    </article>
  );
}

export function ApplicationsPanel({ candidate, locale }: { candidate: boolean; locale: Locale }) {
  const t = labels(locale);
  const queryKey = [candidate ? "candidate-applications" : "company-applications"];
  const taxonomy = useJobSkills(locale);
  const skillName = (slug: string) => taxonomy.data?.skills.find((entry) => entry.slug === slug)?.name ?? slug;
  const list = useQuery({
    queryKey,
    queryFn: () => apiRequest<Application[]>(candidate ? "/me/applications" : "/me/company-applications"),
    retry: false,
    refetchInterval: 15000,
  });
  return (
    <main className="page">
      <h1 className="title">{t(candidate ? "mine" : "inbox")}</h1>
      <p><Link href="/jobs/tasks">{translate(locale, "tasks.title")}</Link></p>
      <p><Link href={candidate ? "/jobs/opportunities" : "/jobs/manage"}>
        {translate(locale, candidate ? "jobs.opportunities" : "jobs.manage")}
      </Link></p>
      {list.isPending && <p role="status">{t("loading")}</p>}
      {list.isError && <p role="alert">{requestError(list.error, t)}</p>}
      {list.isSuccess && list.data.length === 0 && <p>{t("empty")}</p>}
      {list.isSuccess && list.data.map((item) => <ApplicationCard key={item.id} item={item}
        candidate={candidate} locale={locale} queryKey={queryKey} skillName={skillName} />)}
    </main>
  );
}
