"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { type FormEvent, type ReactNode, useState } from "react";

import { apiRequest } from "@/lib/api";
import { type Locale, type MessageKey, translate } from "@/lib/i18n";
import { isSkillLevel, skillLevels, type SkillLevel } from "@/lib/skill-levels";

type Task = {
  id: string;
  organization_id: string;
  organization_label: string;
  job_id: string | null;
  application_id: string | null;
  title: string;
  description: string;
  criteria: string;
  deadline: string;
  status: "active" | "expired";
  skills: Record<string, SkillLevel>;
};
type Assignment = {
  id: string;
  task: Task;
  state: "assigned" | "submitted" | "passed" | "failed" | "closed";
  feedback: string;
  work: string;
  offers: {
    id: string;
    skill_slug: string;
    level: SkillLevel;
    state: "pending" | "accepted" | "declined" | "withdrawn";
  }[];
};
type Job = { id: string; title: string; organization_id: string };
type Organization = { id: string; name: string; is_verified: boolean };
type Application = { id: string; job_id: string; job_title: string; profile_snapshot: { display_name?: string } };
type Taxonomy = { skills: { slug: string; name: string }[] };
type Labels = (key: string) => string;

const taskKey = ["employer-tasks"];
const assignmentApi = "/me/employer-assignments";
const taskApi = "/me/employer-tasks";
const reasons = ["assessment_error", "integrity_issue", "policy_violation"] as const;

function taskLabels(locale: Locale): Labels {
  return (key) => translate(locale, `tasks.${key}` as MessageKey);
}

function useTaskMutation<Action>(mutationFn: (action: Action) => Promise<unknown>) {
  const cache = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: () => cache.invalidateQueries({ queryKey: taskKey }),
  });
}

function send(path: string, payload: unknown, key?: string) {
  return apiRequest(path, {
    method: "POST",
    headers: key ? { "Idempotency-Key": key } : undefined,
    body: JSON.stringify(payload),
  });
}

function dateLabel(value: string, locale: Locale) {
  return new Intl.DateTimeFormat(locale, {
    dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Tashkent",
  }).format(new Date(value));
}

function useSkillNames(locale: Locale) {
  const taxonomy = useQuery({
    queryKey: ["jobs-taxonomy", locale],
    queryFn: () => apiRequest<Taxonomy>(`/skills?locale=${locale}`),
  });
  const name = (slug: string) => taxonomy.data?.skills.find((skill) => skill.slug === slug)?.name ?? slug;
  return { taxonomy, name };
}

function TaskDescription({ task, locale }: { task: Task; locale: Locale }) {
  const t = taskLabels(locale);
  const { name } = useSkillNames(locale);
  return (
    <>
      <p>{task.organization_label}</p>
      <p className="task-text">{task.description}</p>
      <h4>{t("criteria")}</h4><p className="task-text">{task.criteria}</p>
      <p>{t("deadline")} · <time dateTime={task.deadline}>{dateLabel(task.deadline, locale)}</time></p>
      <ul>{Object.entries(task.skills).map(([slug, level]) => (
        <li key={slug}>{name(slug)} · {translate(locale, `passport.${level}`)}</li>
      ))}</ul>
    </>
  );
}

function TaskCreateForm({ locale }: { locale: Locale }) {
  const t = taskLabels(locale);
  const [job, setJob] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [requestKey, setRequestKey] = useState("");
  const { taxonomy } = useSkillNames(locale);
  const organizations = useQuery({
    queryKey: ["task-organizations"],
    queryFn: () => apiRequest<Organization[]>("/me/job-organizations"),
  });
  const jobs = useQuery({
    queryKey: ["hr-matching-jobs"],
    queryFn: () => apiRequest<Job[]>("/me/candidate-matching/jobs"),
  });
  const applications = useQuery({
    queryKey: ["task-applications"],
    queryFn: () => apiRequest<Application[]>("/me/company-applications"),
    enabled: Boolean(job),
  });
  const selectedJob = jobs.data?.find(({ id }) => id === job);
  const mutation = useTaskMutation(({ payload, key }: { payload: unknown; key: string }) => send(`${taskApi}/manage`, payload, key));

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const key = requestKey || Array.from(crypto.getRandomValues(new Uint8Array(16)), byte =>
      byte.toString(16).padStart(2, "0"),
    ).join("");
    setRequestKey(key);
    mutation.mutate({
      key,
      payload: {
        organization_id: selectedJob?.organization_id ?? data.get("organization"),
        job_id: job || null,
        application_id: data.get("application") || null,
        title: data.get("title"), description: data.get("description"), criteria: data.get("criteria"),
        deadline: new Date(String(data.get("deadline"))).toISOString(),
        skills: Object.fromEntries(selected.flatMap(slug => {
          const level = String(data.get(`level-${slug}`));
          return isSkillLevel(level) ? [[slug, level]] : [];
        })),
      },
    }, { onSuccess: () => { form.reset(); setJob(""); setSelected([]); setRequestKey(""); } });
  }

  const verified = organizations.data?.filter(item => item.is_verified) ?? [];
  return (
    <form className="claim-form s4-form" onSubmit={submit} onChange={() => {
      if (mutation.isError) setRequestKey("");
    }}>
      <h3>{t("create")}</h3>
      <label>{t("job")}<select value={job} onChange={event => setJob(event.currentTarget.value)}>
        <option value="">{t("noJob")}</option>
        {jobs.data?.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
      </select></label>
      {selectedJob ? <label>{t("application")}<select name="application">
        <option value="">{t("noApplication")}</option>
        {applications.data?.filter(app => app.job_id === job).map(app => (
          <option key={app.id} value={app.id}>{app.profile_snapshot.display_name || app.id.slice(0, 8)}</option>
        ))}
      </select></label> : <label>{t("organization")}<select name="organization" required>
        <option value="">{t("chooseOrganization")}</option>
        {verified.map(org => <option key={org.id} value={org.id}>{org.name}</option>)}
      </select></label>}
      <label>{t("name")}<input name="title" maxLength={160} required /></label>
      <label>{t("description")}<textarea name="description" maxLength={8000} required /></label>
      <label>{t("criteria")}<textarea name="criteria" maxLength={4000} required /></label>
      <label>{t("deadline")}<input name="deadline" type="datetime-local" required /></label>
      <label>{t("skills")}<select required multiple value={selected} onChange={event =>
        setSelected(Array.from(event.currentTarget.selectedOptions, option => option.value))
      }>
        {taxonomy.data?.skills.map(skill => <option key={skill.slug} value={skill.slug}>{skill.name}</option>)}
      </select></label>
      {taxonomy.data?.skills.filter(skill => selected.includes(skill.slug)).map(skill => (
        <label key={skill.slug}>{skill.name}<select name={`level-${skill.slug}`}>
          {skillLevels.map(level => <option key={level} value={level}>{translate(locale, `passport.${level}`)}</option>)}
        </select></label>
      ))}
      {mutation.isError && <p role="alert">{t("error")}</p>}
      <button type="submit" disabled={mutation.isPending || !taxonomy.isSuccess || (!job && verified.length === 0)}>{t("save")}</button>
    </form>
  );
}

function AssignmentCard({ item, locale, manage }: { item: Assignment; locale: Locale; manage: boolean }) {
  const t = taskLabels(locale);
  const { name } = useSkillNames(locale);
  const path = `${assignmentApi}/${item.id}`;
  const mutation = useTaskMutation(({ url, payload }: { url: string; payload: unknown }) => send(url, payload));
  const doAction = (action: string, payload: unknown) => mutation.mutate({ url: `${path}/${action}`, payload });
  const offered = new Set(item.offers.map(offer => offer.skill_slug));
  return (
    <article className="passport-section" id={`assignment-${item.id}`}>
      <h3><Link href={`/jobs/tasks/assignment/${item.id}`}>{item.task.title}</Link></h3>
      <p>{t(item.state)}{manage && ` · ${item.id.slice(0, 8)}`}</p>
      {!manage && <TaskDescription task={item.task} locale={locale} />}
      {item.work && <><h4>{t("work")}</h4><p className="task-text">{item.work}</p></>}
      {item.feedback && <><h4>{t("feedback")}</h4><p className="task-text">{item.feedback}</p></>}
      {!manage && item.state === "assigned" && item.task.status === "active" && <form
        className="claim-form" onSubmit={event => {
          event.preventDefault();
          doAction("submit", { work: new FormData(event.currentTarget).get("work") });
        }}
      >
        <label>{t("work")}<textarea name="work" maxLength={16000} required /></label>
        <button type="submit" disabled={mutation.isPending}>{t("submit")}</button>
      </form>}
      {manage && item.state === "submitted" && <form className="claim-form" onSubmit={event => {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        doAction("review", { passed: data.get("verdict") === "pass", feedback: data.get("feedback") });
      }}>
        <label>{t("feedback")}<textarea name="feedback" required maxLength={4000} /></label>
        <label>{t("result")}<select name="verdict"><option value="pass">{t("passed")}</option><option value="fail">{t("failed")}</option></select></label>
        <button type="submit" disabled={mutation.isPending}>{t("saveReview")}</button>
      </form>}
      {manage && item.state === "passed" && Object.entries(item.task.skills)
        .filter(([slug]) => !offered.has(slug)).map(([slug, level]) => (
          <p key={slug}><button type="button" disabled={mutation.isPending} onClick={() => doAction("offers", { skill: slug })}>
            {t("offer")} · {name(slug)} · {translate(locale, `passport.${level}`)}
          </button></p>
        ))}
      {item.offers.length > 0 && <ul>{item.offers.map(offer => (
        <li key={offer.id}>
          <p>{name(offer.skill_slug)} · {translate(locale, `passport.${offer.level}`)} · {t(offer.state)}</p>
          {!manage && offer.state === "pending" && <div className="account-actions">
            <button type="button" disabled={mutation.isPending} onClick={() => doAction(`offers/${offer.id}/decide`, { accept: true })}>{t("accept")}</button>
            <button type="button" disabled={mutation.isPending} onClick={() => doAction(`offers/${offer.id}/decide`, { accept: false })}>{t("decline")}</button>
          </div>}
          {manage && ["pending", "accepted"].includes(offer.state) && <form className="claim-form"
            onSubmit={event => {
              event.preventDefault();
              doAction(`offers/${offer.id}/withdraw`, { reason: new FormData(event.currentTarget).get("reason") });
            }}>
            <label>{t("reason")}<select name="reason">
              {reasons.map(reason => <option key={reason} value={reason}>{t(reason)}</option>)}
            </select></label>
            <button type="submit" disabled={mutation.isPending}>{t("withdraw")}</button>
          </form>}
        </li>
      ))}</ul>}
      {!manage && item.offers.some(offer => offer.state === "accepted") && <Link href="/passport">{translate(locale, "nav.passport")}</Link>}
      {mutation.isError && <p role="alert">{t("error")}</p>}
    </article>
  );
}

function ManagedTask({ task, locale }: { task: Task; locale: Locale }) {
  const t = taskLabels(locale);
  const [open, setOpen] = useState(false);
  const path = `${taskApi}/${task.id}/assignments`;
  const assignments = useQuery({
    queryKey: [...taskKey, task.id],
    queryFn: () => apiRequest<Assignment[]>(path),
    enabled: open,
  });
  const applications = useQuery({
    queryKey: ["task-applications"],
    queryFn: () => apiRequest<Application[]>("/me/company-applications"),
    enabled: open && !task.application_id,
  });
  const mutation = useTaskMutation((payload: unknown) => send(path, payload));
  return (
    <article className="passport-section">
      <h3>{task.title}</h3>
      <p>{t(task.status)}</p>
      <TaskDescription task={task} locale={locale} />
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>{t("manageAssignments")}</button>
      {open && <>
        {task.status === "active" && <form className="claim-form" onSubmit={event => {
          event.preventDefault();
          const data = new FormData(event.currentTarget);
          const application = data.get("application");
          mutation.mutate({ application_id: application || null, candidate_profile_id: application ? null : (data.get("candidate") || null) });
        }}>
          {!task.application_id && <>
            <label>{t("application")}<select name="application"><option value="">{t("noApplication")}</option>
              {applications.data?.filter(app => !task.job_id || app.job_id === task.job_id).map(app => (
                <option key={app.id} value={app.id}>{app.profile_snapshot.display_name || app.job_title}</option>
              ))}
            </select></label>
            <label>{t("candidateId")}<input name="candidate" placeholder="00000000-0000-0000-0000-000000000000" /></label>
          </>}
          <button type="submit" disabled={mutation.isPending}>{t("assign")}</button>
        </form>}
        {(mutation.isError || assignments.isError) && <p role="alert">{t("error")}</p>}
        {assignments.isPending && <p role="status">{t("loading")}</p>}
        {assignments.data?.map(assignment => <AssignmentCard key={assignment.id} item={assignment} locale={locale} manage />)}
      </>}
    </article>
  );
}

function Results<T>({ loading, error, rows, render, t }: {
  loading: boolean; error: boolean; rows?: T[]; render: (row: T) => ReactNode; t: Labels;
}) {
  if (loading) return <p role="status">{t("loading")}</p>;
  if (error) return <p role="alert">{t("error")}</p>;
  if (!rows?.length) return <p>{t("empty")}</p>;
  return rows.map(render);
}

export function EmployerTasks({ locale, employer }: { locale: Locale; employer: boolean }) {
  const t = taskLabels(locale);
  const tasks = useQuery({
    queryKey: [...taskKey, "manage"], enabled: employer,
    queryFn: () => apiRequest<Task[]>(`${taskApi}/manage`),
  });
  const assignments = useQuery({
    queryKey: [...taskKey, "mine"],
    queryFn: () => apiRequest<Assignment[]>(assignmentApi),
  });
  return (
    <main className="page">
      <h1 className="title">{t("title")}</h1>
      <section>
        <h2>{t("mine")}</h2>
        <Results loading={assignments.isPending} error={assignments.isError} rows={assignments.data} t={t}
          render={item => <AssignmentCard key={item.id} item={item} locale={locale} manage={false} />} />
      </section>
      {employer && <section>
        <h2>{t("manage")}</h2>
        <TaskCreateForm locale={locale} />
        <Results loading={tasks.isPending} error={tasks.isError} rows={tasks.data} t={t}
          render={task => <ManagedTask key={task.id} task={task} locale={locale} />} />
      </section>}
    </main>
  );
}

export function EmployerAssignmentDetail({ id, locale }: { id: string; locale: Locale }) {
  const t = taskLabels(locale);
  const assignment = useQuery({
    queryKey: [...taskKey, "detail", id],
    queryFn: () => apiRequest<Assignment>(`${assignmentApi}/${encodeURIComponent(id)}`, { cache: "no-store" }),
    retry: false,
    gcTime: 0,
  });
  return (
    <main className="page">
      <p><Link href="/jobs/tasks">{t("title")}</Link></p>
      {assignment.isPending && <p role="status">{t("loading")}</p>}
      {assignment.isError && <p role="alert">{t("error")}</p>}
      {assignment.data && <>
        <h1 className="title">{assignment.data.task.title}</h1>
        <TaskDescription task={assignment.data.task} locale={locale} />
        {assignment.data.work && <><h2>{t("work")}</h2><p className="task-text">{assignment.data.work}</p></>}
        {assignment.data.feedback && <><h2>{t("feedback")}</h2><p className="task-text">{assignment.data.feedback}</p></>}
      </>}
    </main>
  );
}
