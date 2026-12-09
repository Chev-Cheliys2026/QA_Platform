"use client";

import Link from "next/link";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useRef, useState } from "react";

import { BookingEvidenceSource } from "@/components/booking-evidence-source";
import { assessmentLabel } from "@/components/report-panel";
import { ConfirmedSkillLevels, EvidenceIssuer, type VerifiedSkill } from "@/components/confirmed-skill-levels";
import type { Verification } from "@/components/verify-panel";
import { apiRequest } from "@/lib/api";
import { type Locale, translate } from "@/lib/i18n";

type Skill = { id: string; slug: string; name: string };
type Claim = Skill & { skill_id: string; level: string; source: string };
type Evidence = Verification & { id: string; published: boolean; rubric_version: string; integrity_hash: string; source_available?: boolean };
type Passport = { claimed: Claim[]; course: Skill[]; verified: VerifiedSkill[]; evidence: Evidence[] };
type Taxonomy = { version: string; skills: Skill[] };

export function PassportPanel({ locale, labels }: Readonly<{ locale: Locale; labels: Record<string, string> }>) {
  const [tab, setTab] = useState<"candidate" | "employer">("candidate");
  const queryClient = useQueryClient();
  const passport = useQuery({ queryKey: ["passport"], queryFn: () => apiRequest<Passport>("/me/passport") });
  const t = (key: string) => assessmentLabel(locale, key);
  const visibility = useMutation({
    mutationFn: ({ id, published }: { id: string; published: boolean }) =>
      apiRequest(`/me/evidence/${id}/visibility`, { method: "PUT", body: JSON.stringify({ published }) }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["passport"] }),
  });
  const taxonomy = useQuery({ queryKey: ["skills", locale], queryFn: () => apiRequest<Taxonomy>(`/skills?locale=${locale}`) });
  const addClaim = useMutation({
    mutationFn: (payload: Record<string, unknown>) => apiRequest("/me/claims", { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["passport"] }),
  });
  const removeClaim = useMutation({
    mutationFn: (id: string) => apiRequest(`/me/claims/${id}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["passport"] }),
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    addClaim.mutate({ skill_id: data.get("skillId"), level: data.get("level"), source: data.get("source") });
  }
  const verified = useRef<HTMLElement>(null);
  const loaded = passport.isSuccess && taxonomy.isSuccess;
  useEffect(() => {
    if (loaded && window.location.hash === "#verified-skills") {
      verified.current?.focus({ preventScroll: true });
      verified.current?.scrollIntoView();
    }
  }, [loaded]);

  if (passport.isPending || taxonomy.isPending) return <p role="status">{labels.loading}</p>;
  if (passport.isError || taxonomy.isError) return <p role="alert">{labels.error}</p>;
  const data = passport.data ?? { claimed: [], course: [], verified: [], evidence: [] };
  const evidence = data.evidence.filter((entry) => tab === "candidate" || (entry.published && entry.status === "active"));
  const count = tab === "candidate" ? data.verified.length : new Set(evidence.map((entry) => entry.skill)).size;
  const formatDate = (value: string) => new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeZone: "Asia/Tashkent" }).format(new Date(value));
  return (
    <div>
      <div className="tabs" role="tablist"><button aria-selected={tab === "candidate"} onClick={() => setTab("candidate")} role="tab" type="button">{labels.candidateTab}</button><button aria-selected={tab === "employer"} onClick={() => setTab("employer")} role="tab" type="button">{labels.employerTab}</button></div>
      {tab === "candidate" && <form className="claim-form" onSubmit={submit}><label><span>{labels.skill}</span><select name="skillId" required>{taxonomy.data?.skills.map((skill) => <option key={skill.id} value={skill.id}>{skill.name}</option>)}</select></label><label><span>{labels.level}</span><select name="level"><option value="beginner">{labels.beginner}</option><option value="intermediate">{labels.intermediate}</option><option value="advanced">{labels.advanced}</option></select></label><label><span>{labels.source}</span><select name="source"><option value="self">{labels.self}</option><option value="work">{labels.work}</option><option value="education">{labels.education}</option></select></label><button disabled={addClaim.isPending} type="submit">{labels.addClaim}</button></form>}
      {tab === "employer" && <p className="privacy-note">{labels.employerExplanation}</p>}
      <section className="passport-section"><h2>{labels.claimed} · {data.claimed.length}</h2>{data.claimed.length ? data.claimed.map((claim) => <article className="skill-row" key={claim.id}><div><strong>{claim.name}</strong><p>{labels[claim.level]} · {labels[claim.source]}</p></div>{tab === "candidate" && <button onClick={() => removeClaim.mutate(claim.id)} type="button">{labels.remove}</button>}</article>) : <p>{labels.empty}</p>}</section>
      <section className="passport-section"><h2>{labels.course} · {data.course.length}</h2><p>{labels.courseEmpty}</p></section>
      <section id="verified-skills" className="passport-section verified" ref={verified} tabIndex={-1}>
        <h2>{labels.verified} · {count}</h2>
        {tab === "candidate" && (
          <p><Link href="/jobs/opportunities">{translate(locale, "jobs.opportunities")}</Link></p>
        )}
        {tab === "candidate" && data.verified.length > 0 && (
          <ConfirmedSkillLevels skills={data.verified} locale={locale} />
        )}
        {evidence.length === 0 && <p>{labels.verifiedEmpty}</p>}
        {evidence.map((entry) => (
          <article className="skill-row" key={entry.id}>
            <div>
              <strong>{entry.skill}</strong>
              <p>{t(`evidence_${entry.status}`)} · <EvidenceIssuer entry={entry} locale={locale} /> · {labels[entry.confirmed_level]}</p>
              <p>{t("issued")} <time dateTime={entry.issued_at}>{formatDate(entry.issued_at)}</time> · {t("validUntil")} <time dateTime={entry.valid_until}>{formatDate(entry.valid_until)}</time></p>
              {tab === "candidate" && entry.source_available && <BookingEvidenceSource id={entry.id} locale={locale} />}
              {entry.published && <Link href={`/verify/${entry.id}`}>{t("verify")}</Link>}
              {tab === "candidate" && <details><summary>{t("integrity")}</summary><code className="s4-hash">{entry.integrity_hash}</code></details>}
            </div>
            {tab === "candidate" && <button type="button" disabled={visibility.isPending}
              onClick={() => visibility.mutate({ id: entry.id, published: !entry.published })}>
              {t(entry.published ? "unpublish" : "publish")}
            </button>}
          </article>
        ))}
      </section>
      {(addClaim.isError || removeClaim.isError || visibility.isError) && <p role="alert">{labels.error}</p>}
    </div>
  );
}
