"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState, type FormEvent } from "react";

import { JobAccessPanel } from "@/components/job-access-panel";
import { ComplaintForm } from "@/components/staff-operations-panel";
import { PlatformPageHeader } from "@/components/platform-page-header";
import { ApplyForm } from "@/components/applications-panel";
import { apiRequest } from "@/lib/api";
import { translate, type Locale, type MessageKey } from "@/lib/i18n";
import { useJobSkills } from "@/lib/job-skills";
import { isSkillLevel, skillLevels, type SkillLevel } from "@/lib/skill-levels";

const skillPractice = [
  ["bug-reporting", "shop-lab", "jobs.bugReportingLab"],
  ["requirements-analysis", "booking-lab", "practice.booking.title"],
  ["test-design", "orders-lab", "practice.orders.title"],
] as const;

type Mode = "public" | "manage" | "moderate" | "opportunities";
type Opportunity = {
  job: Job;
  confirmed: string[];
  missing: string[];
  level_matches: boolean | null;
  format_matches: boolean | null;
  language_matches: boolean | null;
};
type Content = {
  title: string;
  level: string;
  location: string;
  work_format: string;
  employment: string;
  salary_min: number | null;
  salary_max: number | null;
  currency: string;
  required_skills: string[];
  required_skill_levels?: Partial<Record<string, SkillLevel>>;
  preferred_skills: string[];
  languages: string[];
  closes_at: string | null;
  stages: string[];
  application_policy: string;
};
type Job = { id: string; organization_id: string; state: string; revision: number; content: Content };
type Organization = { id: string; name: string; is_verified: boolean };
type Change = { revision: number; state: string; content: Content; reason: string; created_at: string };
type Labels = (key: string) => string;

const actions: Record<string, string[]> = {
  draft: ["submit", "close"],
  pending_review: ["close"],
  published: ["pause", "close"],
  paused: ["resume", "close"],
  rejected: ["submit", "close"],
  expired: ["close"],
};
const choices = {
  level: ["intern", "junior", "middle", "senior", "lead"],
  work_format: ["onsite", "hybrid", "remote"],
  employment: ["full_time", "part_time", "contract", "internship"],
  application_policy: ["verified_required", "open"],
};
const jobLists = ["job-lists"];

function errorLabel(t: Labels, error: Error) {
  if (["forbidden", "unauthenticated"].includes(error.message)) return t("denied");
  if (error.message === "validation_failed") return t("invalid");
  return t("error");
}

function SelectField({ name, t, value }: { name: keyof typeof choices; t: Labels; value?: string }) {
  return (
    <label>{t(name)}
      <select name={name} defaultValue={value}>
        {choices[name].map((option) => <option key={option} value={option}>{t(option)}</option>)}
      </select>
    </label>
  );
}

function JobForm({ organizations, job, t, locale, done }: {
  organizations: Organization[];
  job?: Job;
  t: Labels;
  locale: Locale;
  done: () => void;
}) {
  const client = useQueryClient();
  const content = job?.content;
  const [required, setRequired] = useState(content?.required_skills ?? []);
  const taxonomy = useJobSkills(locale);
  const save = useMutation({
    mutationFn: (form: FormData) => {
      const text = (name: string) => String(form.get(name) ?? "");
      const lines = (name: string) => text(name).split("\n").map((line) => line.trim()).filter(Boolean);
      const amount = (name: string) => text(name) === "" ? null : Number(text(name));
      const closesAt = text("closes_at");
      const body: Content = {
        title: text("title"), level: text("level"), location: text("location"),
        work_format: text("work_format"), employment: text("employment"),
        salary_min: amount("salary_min"), salary_max: amount("salary_max"),
        currency: text("currency").trim().toUpperCase(),
        required_skills: required,
        required_skill_levels: Object.fromEntries(required.flatMap((slug) => {
          const level = text(`skill-level:${slug}`);
          return isSkillLevel(level) ? [[slug, level] as const] : [];
        })),
        preferred_skills: form.getAll("preferred_skills").map(String),
        languages: lines("languages"), stages: lines("stages"),
        closes_at: closesAt ? new Date(closesAt).toISOString() : null,
        application_policy: text("application_policy"),
      };
      return apiRequest<Job>(job ? `/me/jobs/${job.id}` : `/orgs/${text("organization")}/jobs`, {
        method: job ? "PUT" : "POST",
        body: JSON.stringify(job ? { ...body, revision: job.revision } : body),
      });
    },
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: jobLists });
      done();
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    save.mutate(new FormData(event.currentTarget));
  }
  function localDateTime(value: string) {
    const date = new Date(value);
    return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
  }
  return (
    <form className="claim-form s4-form" onSubmit={submit}>
      {!job && <label>{t("organization")}
        <select name="organization" required>
          {organizations.map((org) => <option key={org.id} value={org.id}>{org.name}</option>)}
        </select>
      </label>}
      <label>{t("title")}<input name="title" required maxLength={160} defaultValue={content?.title} /></label>
      <SelectField name="level" t={t} value={content?.level} />
      <label>{t("location")}<input name="location" maxLength={120} defaultValue={content?.location} /></label>
      <SelectField name="work_format" t={t} value={content?.work_format} />
      <SelectField name="employment" t={t} value={content?.employment} />
      <label>{t("salary_min")}<input name="salary_min" type="number" min={0} max={10 ** 12} defaultValue={content?.salary_min ?? ""} /></label>
      <label>{t("salary_max")}<input name="salary_max" type="number" min={0} max={10 ** 12} defaultValue={content?.salary_max ?? ""} /></label>
      <label>{t("currency")}<input name="currency" maxLength={3} pattern="[A-Za-z]{3}" defaultValue={content?.currency} /></label>
      {taxonomy.isSuccess && <>
        <label>{t("required_skills")}
          <select multiple value={required}
            onChange={(event) => setRequired(Array.from(event.currentTarget.selectedOptions, ({ value }) => value))}>
            {taxonomy.data.skills.map((skill) => <option key={skill.slug} value={skill.slug}>{skill.name}</option>)}
          </select>
        </label>
        {taxonomy.data.skills.filter(({ slug }) => required.includes(slug)).map(({ slug, name }) => (
          <label key={slug}>{t("minimumSkillLevel")} · {name}
            <select name={`skill-level:${slug}`} defaultValue={content?.required_skill_levels?.[slug] ?? ""}>
              <option value="">{t("anySkillLevel")}</option>
              {skillLevels.map((level) => <option key={level} value={level}>{translate(locale, `passport.${level}`)}</option>)}
            </select>
          </label>
        ))}
        <label>{t("preferred_skills")}
          <select name="preferred_skills" multiple defaultValue={content?.preferred_skills ?? []}>
            {taxonomy.data.skills.map((skill) => <option key={skill.slug} value={skill.slug}>{skill.name}</option>)}
          </select>
        </label>
      </>}
      <label>{t("languages")}<textarea name="languages" rows={3} defaultValue={content?.languages.join("\n")} /></label>
      <label>{t("stages")}<textarea name="stages" rows={3} defaultValue={content?.stages.join("\n")} /></label>
      <label>{t("closes_at")}<input type="datetime-local" name="closes_at" defaultValue={content?.closes_at ? localDateTime(content.closes_at) : ""} /></label>
      <SelectField name="application_policy" t={t} value={content?.application_policy} />
      {taxonomy.isError && <p role="alert">{t("error")}</p>}
      {save.isError && <p role="alert">{errorLabel(t, save.error)}</p>}
      <button type="submit" disabled={save.isPending || !taxonomy.isSuccess}>{t("save")}</button>
      <button type="button" disabled={save.isPending} onClick={done}>{t("cancel")}</button>
    </form>
  );
}

function JobCard({ job, mode, t, locale, edit, opportunity, skillName }: {
  job: Job; mode: Mode; t: Labels; locale: Locale; edit: () => void; opportunity?: Opportunity;
  skillName: (slug: string) => string;
}) {
  const client = useQueryClient();
  const [history, showHistory] = useState(false);
  const [access, showAccess] = useState(false);
  const [reason, setReason] = useState("");
  const changes = useQuery({
    queryKey: ["job-history", job.id, job.revision],
    queryFn: () => apiRequest<Change[]>(`/jobs/${job.id}/history`),
    enabled: history,
    retry: false,
  });
  const mutation = useMutation({
    mutationFn: (action: string) => apiRequest<Job>(`/jobs/${job.id}/actions`, {
      method: "POST", body: JSON.stringify({ action, reason: reason.trim(), revision: job.revision }),
    }),
    onSettled: () => client.invalidateQueries({ queryKey: jobLists }),
  });
  const available = mode === "moderate" ? ["publish", "reject"] : (actions[job.state] ?? []);
  const content = job.content;
  const isCandidate = mode === "public" || mode === "opportunities";
  const list = (values: string[]) => values.join(", ");
  const date = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" });
  return (
    <article className="passport-section s4-hash">
      <h2>{content.title}</h2>
      <p>{t(content.level)} · {t(content.work_format)} · {t(content.employment)}</p>
      {content.location && <p>{content.location}</p>}
      {content.salary_min !== null && <p>{content.salary_min}–{content.salary_max} {content.currency}</p>}
      {content.required_skills.length > 0 && <p>{t("required_skills")} — {list(content.required_skills.map((slug) => {
        const level = content.required_skill_levels?.[slug];
        return level ? `${skillName(slug)} (${translate(locale, `passport.${level}`)})` : skillName(slug);
      }))}</p>}
      {content.preferred_skills.length > 0 && <p>{t("preferred_skills")} — {list(content.preferred_skills.map(skillName))}</p>}
      {content.languages.length > 0 && <p>{t("languagesLabel")} — {list(content.languages)}</p>}
      {content.stages.length > 0 && <p>{t("stagesLabel")} — {list(content.stages)}</p>}
      {content.closes_at && <p>{t("closes_at")} — <time dateTime={content.closes_at}>{date.format(new Date(content.closes_at))}</time></p>}
      <p>{t(content.application_policy)}</p>
      {opportunity && <section>
        <p>
          {t("coverage")} {opportunity.confirmed.length}/{opportunity.confirmed.length + opportunity.missing.length}
          {opportunity.confirmed.length > 0 && <> — {list(opportunity.confirmed.map(skillName))}</>}
        </p>
        {opportunity.missing.length > 0 && <p>{t("missing")} — {list(opportunity.missing.map(skillName))}</p>}
        {skillPractice.filter(([skill]) => opportunity.missing.includes(skill)).map(([skill, lab, label]) => (
          <p key={skill}><Link href={`/lab#lab-${lab}`}>{translate(locale, label)}</Link></p>
        ))}
        {(["level", "format", "language"] as const).map((factor) => {
          const matched = opportunity[`${factor}_matches`];
          return matched !== null && <p key={factor}>{t(`${factor}Factor`)} — {t(matched ? "match" : "mismatch")}</p>;
        })}
      </section>}
      {isCandidate && <div className="account-actions">
        <ApplyForm jobId={job.id} locale={locale} />
        <ComplaintForm jobId={job.id} organizationId={job.organization_id} locale={locale} />
      </div>}
      {!isCandidate && <>
        <p role="status">{t(job.state)}</p>
        {mode === "moderate" && (
          <label>{t("reason")}<input value={reason} onChange={(event) => setReason(event.target.value)} maxLength={80} /></label>
        )}
        <div className="account-actions">
          {mode === "manage" && <button type="button" aria-expanded={access} onClick={() => showAccess(!access)}>{t("teamAccess")}</button>}
          {mode === "manage" && <Link href={`/jobs/manage/candidates/${job.id}`}>{translate(locale, "matching.candidates")}</Link>}
          {mode === "manage" && job.state !== "closed" && <button type="button" onClick={edit}>{t("edit")}</button>}
          {available.map((action) => <button type="button" key={action}
            disabled={mutation.isPending || (mode === "moderate" && !/^[-a-zA-Z0-9_]+$/.test(reason.trim()))}
            onClick={() => mutation.mutate(action)}>{t(action)}</button>)}
          <button type="button" aria-expanded={history} onClick={() => showHistory(!history)}>{t("history")}</button>
        </div>
        {access && <JobAccessPanel jobId={job.id} locale={locale} />}
        {mutation.isError && <p role="alert">{errorLabel(t, mutation.error)}</p>}
        {history && changes.isPending && <p role="status">{t("loading")}</p>}
        {history && changes.isError && <p role="alert">{t("error")}</p>}
        {history && <ol>{changes.data?.map((change) => <li key={change.revision}>
          <time dateTime={change.created_at}>{date.format(new Date(change.created_at))}</time>
          {" · "}{t(change.state)}{" · "}{change.content.title}{change.reason && ` · ${change.reason}`}
        </li>)}</ol>}
      </>}
    </article>
  );
}

export function JobsPanel({ locale, mode }: { locale: Locale; mode: Mode }) {
  const t = (key: string) => translate(locale, `jobs.${key}` as MessageKey);
  const [editing, setEditing] = useState<Job | "new" | null>(null);
  const [preferences, setPreferences] = useState("");
  const taxonomy = useJobSkills(locale);
  const skillName = (slug: string) => taxonomy.data?.skills.find((entry) => entry.slug === slug)?.name ?? slug;
  const path = { public: "/jobs", manage: "/me/jobs", moderate: "/admin/jobs", opportunities: "" }[mode];
  const jobs = useQuery({ queryKey: [...jobLists, mode], queryFn: () => apiRequest<Job[]>(path), enabled: mode !== "opportunities", retry: false });
  const opportunities = useQuery({
    queryKey: [...jobLists, "opportunities", preferences],
    queryFn: () => apiRequest<Opportunity[]>(`/me/opportunities?${preferences}`),
    enabled: mode === "opportunities", retry: false,
  });
  function updatePreferences(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new URLSearchParams();
    for (const [key, value] of new FormData(event.currentTarget)) {
      if (String(value).trim()) values.set(key, String(value).trim());
    }
    setPreferences(values.toString());
  }
  const organizations = useQuery({
    queryKey: ["job-organizations"],
    queryFn: () => apiRequest<Organization[]>("/me/job-organizations"),
    enabled: mode === "manage", retry: false,
  });
  const results = mode === "opportunities" ? opportunities : jobs;
  const failure = results.error ?? organizations.error;
  return (
    <main className="page">
      {mode === "public" ? <PlatformPageHeader locale={locale} title={t(mode)} /> : <h1 className="title">{t(mode)}</h1>}
      {(mode === "manage" || mode === "public") && (
        <p><Link href="/jobs/tasks">{translate(locale, "tasks.title")}</Link></p>
      )}
      {mode === "public" && <p><Link href="/organizations">{translate(locale, "registration.title")}</Link></p>}
      {mode === "public" && <p>
        <Link href="/jobs/applications">{translate(locale, "applications.mine")}</Link>{" · "}
        <Link href="/jobs/opportunities">{t("opportunities")}</Link>
      </p>}
      {mode === "opportunities" && <p>
        <Link href="/passport">{translate(locale, "nav.passport")}</Link>{" · "}
        <Link href="/jobs">{t("public")}</Link>{" · "}
        <Link href="/jobs/applications">{translate(locale, "applications.mine")}</Link>
      </p>}
      {mode === "manage" && <p>
        <Link href="/jobs/inbox">{translate(locale, "applications.inbox")}</Link>{" · "}
        <Link href="/jobs/manage/candidates">{translate(locale, "matching.jobs")}</Link>{" · "}
        <Link href="/organizations">{translate(locale, "registration.title")}</Link>
      </p>}
      {failure && <p role="alert">{errorLabel(t, failure)}</p>}
      {(results.isPending || (mode === "manage" && organizations.isPending)) && <p role="status">{t("loading")}</p>}
      {mode === "manage" && !editing && !!organizations.data?.length &&
        <button type="button" onClick={() => setEditing("new")}>{t("new")}</button>}
      {mode === "manage" && organizations.data?.length === 0 && <p>{t("noOrganizations")}</p>}
      {editing && <JobForm key={editing === "new" ? "new" : editing.id}
        organizations={organizations.data ?? []} job={editing === "new" ? undefined : editing}
        t={t} locale={locale} done={() => setEditing(null)} />}
      {mode === "opportunities" && <form className="claim-form s4-form" onSubmit={updatePreferences}>
        {(["level", "work_format"] as const).map((name) => (
          <label key={name}>{t(name)}
            <select name={name} defaultValue="">
              <option value="">{t("noPreference")}</option>
              {choices[name].map((option) => <option key={option} value={option}>{t(option)}</option>)}
            </select>
          </label>
        ))}
        <label>{t("preferredLanguages")}<input name="languages" maxLength={200} /></label>
        <button type="submit">{t("updateMap")}</button>
      </form>}
      {results.data?.length === 0 && <p>{t("empty")}</p>}
      {mode === "opportunities" && opportunities.isSuccess && opportunities.data.map((entry) => (
        <JobCard key={entry.job.id} job={entry.job} opportunity={entry} mode={mode} t={t}
          locale={locale} skillName={skillName} edit={() => undefined} />
      ))}
      {jobs.data?.map((job) => <JobCard key={job.id} job={job} mode={mode} t={t}
        locale={locale} skillName={skillName} edit={() => setEditing(job)} />)}
    </main>
  );
}
