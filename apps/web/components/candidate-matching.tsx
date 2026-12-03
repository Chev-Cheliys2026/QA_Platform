"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { apiRequest } from "@/lib/api";
import { type Locale, translate } from "@/lib/i18n";
import { isSkillLevel, skillLevels, type SkillLevel } from "@/lib/skill-levels";

type Vacancy = { id: string; title: string };
type Confirmation = {
  skill_slug: string;
  confirmed_level: SkillLevel;
  issuer_type: "platform" | "employer";
  issuer_organization_name: string | null;
  employer_task_title: string | null;
  valid_until: string;
  verification_path: string;
  assignment_path: string | null;
  expiring_soon: boolean;
  needs_attention: boolean;
};
type Candidate = {
  profile_id: string;
  display_name: string;
  confirmed: string[];
  missing: string[];
  evidence: Confirmation[];
};
type Result = {
  job_title: string;
  required_skills: string[];
  count: number;
  page: number;
  pages: number;
  results: Candidate[];
};

export function MatchingJobs({ locale }: { locale: Locale }) {
  const jobs = useQuery({
    queryKey: ["hr-matching-jobs"],
    queryFn: ({ signal }) => apiRequest<Vacancy[]>("/me/candidate-matching/jobs", { cache: "no-store", signal }),
    gcTime: 0,
    retry: false,
  });
  return (
    <main className="page">
      <p><Link href="/jobs/manage">{translate(locale, "jobs.manage")}</Link></p>
      <h1 className="title">{translate(locale, "matching.jobs")}</h1>
      {jobs.isPending && <p role="status">{translate(locale, "jobs.loading")}</p>}
      {jobs.isError && <p role="alert">{translate(locale, "jobs.error")}</p>}
      {jobs.isSuccess && jobs.data.length === 0 && <p>{translate(locale, "matching.noJobs")}</p>}
      {jobs.isSuccess && jobs.data.length > 0 && (
        <ul>
          {jobs.data.map((job) => (
            <li key={job.id}><Link href={`/jobs/manage/candidates/${job.id}`}>{job.title}</Link></li>
          ))}
        </ul>
      )}
    </main>
  );
}

export function CandidateMatchingPanel({ locale, jobId }: { locale: Locale; jobId: string }) {
  const [page, setPage] = useState(1);
  const [minimum, setMinimum] = useState<SkillLevel | "">("");
  const [platformOnly, setPlatformOnly] = useState(false);
  const params = new URLSearchParams({ page: String(page), platform_only: String(platformOnly) });
  if (minimum) params.set("minimum_level", minimum);
  const request = useQuery({
    queryKey: ["hr-matching", jobId, page, minimum, platformOnly],
    queryFn: ({ signal }) => apiRequest<Result>(
      `/me/jobs/${encodeURIComponent(jobId)}/candidates?${params}`, { cache: "no-store", signal },
    ),
    gcTime: 0,
    retry: false,
  });
  const taxonomy = useQuery({
    queryKey: ["jobs-taxonomy", locale],
    queryFn: () => apiRequest<{ skills: { slug: string; name: string }[] }>(`/skills?locale=${locale}`),
  });
  const skillName = (slug: string) => taxonomy.data?.skills.find((entry) => entry.slug === slug)?.name ?? slug;
  const date = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeZone: "Asia/Tashkent" });

  return (
    <main className="page">
      <p><Link href="/jobs/manage/candidates">{translate(locale, "matching.jobs")}</Link></p>
      <h1 className="title">{translate(locale, "matching.candidates")}</h1>
      {request.isSuccess && <p className="lede">{request.data.job_title}</p>}
      <div className="claim-form">
        <label>
          {translate(locale, "jobs.minimumSkillLevel")}
          <select value={minimum} onChange={(event) => {
            setPage(1);
            const value = event.currentTarget.value;
            setMinimum(isSkillLevel(value) ? value : "");
          }}>
            <option value="">{translate(locale, "jobs.anySkillLevel")}</option>
            {skillLevels.map((level) => (
              <option key={level} value={level}>{translate(locale, `passport.${level}`)}</option>
            ))}
          </select>
        </label>
        <label><input type="checkbox" checked={platformOnly} onChange={(event) => {
          setPage(1);
          setPlatformOnly(event.currentTarget.checked);
        }} /> {translate(locale, "matching.platformOnly")}</label>
      </div>
      {request.isPending && <p role="status">{translate(locale, "jobs.loading")}</p>}
      {request.isError && <p role="alert">{translate(
        locale, ["not_found", "forbidden"].includes(request.error.message) ? "matching.unavailable" : "jobs.error",
      )}</p>}
      {request.isSuccess && (
        <>
          <p role="status">{translate(locale, "matching.results")} · {request.data.count}</p>
          {request.data.results.length === 0 && <p>{translate(locale, "matching.empty")}</p>}
          {request.data.results.map((candidate) => (
            <article className="passport-section" key={candidate.profile_id}>
              <h2><Link href={`/candidate/${candidate.profile_id}`}>
                {candidate.display_name || translate(locale, "candidate.anonymous")}
              </Link></h2>
              <p>{translate(locale, "jobs.coverage")} {candidate.confirmed.length}/{request.data.required_skills.length}</p>
              {candidate.missing.length > 0 && (
                <p>{translate(locale, "matching.missing")} · {candidate.missing.map(skillName).join(", ")}</p>
              )}
              {candidate.evidence.length > 0 && (
                <ul>
                  {candidate.evidence.map((evidence) => (
                    <li key={evidence.verification_path}>
                      <p>
                        <strong>{skillName(evidence.skill_slug)}</strong>
                        {" · "}{translate(locale, `passport.${evidence.confirmed_level}`)}
                        {" · "}{translate(locale, `assessment.issuer_${evidence.issuer_type}`)}
                        {evidence.issuer_organization_name && ` · ${evidence.issuer_organization_name}`}
                        {evidence.employer_task_title && ` · ${evidence.employer_task_title}`}
                      </p>
                      <p>
                        {translate(locale, "matching.validUntil")}{" "}
                        <time dateTime={evidence.valid_until}>{date.format(new Date(evidence.valid_until))}</time>
                        {evidence.expiring_soon && ` · ${translate(locale, "matching.expiring")}`}
                        {evidence.needs_attention && ` · ${translate(locale, "matching.attention")}`}
                      </p>
                      <p>
                        <Link href={evidence.verification_path}>{translate(locale, "assessment.verify")}</Link>
                        {evidence.assignment_path && <>{" · "}<Link href={evidence.assignment_path}>
                          {translate(locale, "matching.assignment")}
                        </Link></>}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </article>
          ))}
          {request.data.pages > 1 && (
            <div className="account-actions">
              <button type="button" disabled={page <= 1} onClick={() => setPage(page - 1)}>
                {translate(locale, "matching.previous")}
              </button>
              <span>{request.data.page}/{request.data.pages}</span>
              <button type="button" disabled={page >= request.data.pages} onClick={() => setPage(page + 1)}>
                {translate(locale, "matching.next")}
              </button>
            </div>
          )}
        </>
      )}
    </main>
  );
}
