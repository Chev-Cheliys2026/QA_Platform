"use client";

import Link from "next/link";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useRef, useState } from "react";

import { BookingEvidenceSource } from "@/components/booking-evidence-source";
import { assessmentLabel } from "@/components/report-panel";
import { ConfirmedSkillLevels, EvidenceIssuer, type VerifiedSkill } from "@/components/confirmed-skill-levels";
import type { Verification } from "@/components/verify-panel";
import { apiRequest } from "@/lib/api";
import { bookingPracticePath } from "@/lib/learning";
import { type Locale, translate } from "@/lib/i18n";

type Skill = { id: string; slug: string; name: string };
type Claim = Skill & { skill_id: string; level: string; source: string };
type Evidence = Verification & { id: string; published: boolean; rubric_version: string; integrity_hash: string; source_available?: boolean };
type Passport = { claimed: Claim[]; course: Skill[]; verified: VerifiedSkill[]; evidence: Evidence[] };
type Taxonomy = { version: string; skills: Skill[] };

export function PassportPanel({ locale, labels }: Readonly<{ locale: Locale; labels: Record<string, string> }>) {
  const [view, setView] = useState<"owner" | "published">("owner");
  const owner = view === "owner";
  const queryClient = useQueryClient();
  const passport = useQuery({ queryKey: ["passport"], queryFn: () => apiRequest<Passport>("/me/passport") });
  const t = (key: string) => assessmentLabel(locale, key);
  const visibility = useMutation({
    mutationFn: ({ id, published }: { id: string; published: boolean }) =>
      apiRequest(`/me/evidence/${id}/visibility`, { method: "PUT", body: JSON.stringify({ published }) }),
    onSuccess: (_response, { id, published }) => {
      queryClient.setQueryData<Passport>(["passport"], (data) => data && ({
        ...data,
        evidence: data.evidence.map((entry) => entry.id === id ? { ...entry, published } : entry),
      }));
      return queryClient.invalidateQueries({ queryKey: ["passport"] });
    },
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
  const loaded = passport.isSuccess;
  useEffect(() => {
    if (loaded && window.location.hash === "#verified-skills") {
      verified.current?.focus({ preventScroll: true });
      verified.current?.scrollIntoView();
    }
  }, [loaded]);

  if (passport.isPending) return <p role="status">{labels.loading}</p>;
  if (passport.isError) {
    const expired = passport.error.message === "unauthenticated";
    const denied = passport.error.message === "forbidden";
    return (
      <div role="alert">
        <p>{expired ? translate(locale, "shell.sessionExpired") : denied ? translate(locale, "shell.denied") : labels.error}</p>
        {expired && <Link href="/login">{translate(locale, "nav.login")}</Link>}
        {!expired && !denied && <button type="button" onClick={() => void passport.refetch()}>{t("retry")}</button>}
      </div>
    );
  }

  const data = passport.data;
  const evidence = owner ? data.evidence : data.evidence.filter((entry) => entry.published && entry.status === "active");
  const dateFormat = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeZone: "Asia/Tashkent" });
  const formatDate = (value: string) => dateFormat.format(new Date(value));

  return (
    <div>
      <div className="tabs passport-views" role="group" aria-label={translate(locale, "passport.views")}>
        <button aria-pressed={owner} onClick={() => setView("owner")} type="button">{translate(locale, "passport.ownerView")}</button>
        <button aria-pressed={!owner} onClick={() => setView("published")} type="button">{translate(locale, "passport.publishedView")}</button>
      </div>
      <section id="verified-skills" className="passport-section verified" ref={verified} tabIndex={-1} aria-labelledby="verified-skills-title">
        <h2 id="verified-skills-title">{owner ? labels.verified : translate(locale, "passport.publishedView")}</h2>
        {!owner && <p className="privacy-note">{translate(locale, "passport.publishedExplanation")}</p>}
        {owner && data.verified.length > 0 && <ConfirmedSkillLevels skills={data.verified} locale={locale} />}
        {evidence.length === 0 && (
          <>
            <p>{owner ? labels.verifiedEmpty : translate(locale, "passport.publishedEmpty")}</p>
            {owner && <p><Link href={bookingPracticePath}>{translate(locale, "firstPractice.practice.action")}</Link></p>}
          </>
        )}
        {evidence.map((entry) => {
          const publicationStatusId = `passport-publication-${entry.id}`;
          const changingThis = visibility.isPending && visibility.variables.id === entry.id;
          const failedThis = visibility.isError && visibility.variables.id === entry.id;
          return (
            <article className="skill-row passport-evidence" key={entry.id} aria-labelledby={`passport-evidence-${entry.id}`}>
              <div>
                <h3 id={`passport-evidence-${entry.id}`}>{entry.skill}</h3>
                <p>{t(`evidence_${entry.status}`)} · <EvidenceIssuer entry={entry} locale={locale} /> · {labels[entry.confirmed_level]}</p>
                <p>{t("issued")} <time dateTime={entry.issued_at}>{formatDate(entry.issued_at)}</time> · {t("validUntil")} <time dateTime={entry.valid_until}>{formatDate(entry.valid_until)}</time></p>
                {owner && entry.source_available && <BookingEvidenceSource id={entry.id} locale={locale} />}
                {owner && <details><summary>{t("integrity")}</summary><code className="s4-hash">{entry.integrity_hash}</code></details>}
              </div>
              <div className="passport-publication">
                {owner && (
                  <>
                    <p id={publicationStatusId} role="status">{translate(locale, entry.published ? "passport.linkOn" : "passport.linkOff")}</p>
                    <button type="button" aria-describedby={publicationStatusId} aria-busy={changingThis} aria-disabled={visibility.isPending}
                      onClick={() => {
                        if (!visibility.isPending) visibility.mutate({ id: entry.id, published: !entry.published });
                      }}
                    >{t(entry.published ? "unpublish" : "publish")}</button>
                    {failedThis && <p role="alert">{translate(locale, "passport.publicationError")}</p>}
                  </>
                )}
                {entry.published && <Link href={`/verify/${entry.id}`}>{t("verify")}</Link>}
              </div>
            </article>
          );
        })}
        {owner && <div className="passport-related">
          <Link href="/account/profile">{translate(locale, "passport.profileVisibility")}</Link>
          <Link href="/jobs/opportunities">{translate(locale, "jobs.opportunities")}</Link>
        </div>}
      </section>
      {owner && (
        <>
          <section className="passport-section">
            <h2>{labels.course} · {data.course.length}</h2>
            {data.course.length ? <ul>{data.course.map((skill) => <li key={skill.id}>{skill.name}</li>)}</ul> : <p>{labels.courseEmpty}</p>}
          </section>
          <section className="passport-section">
            <h2>{labels.claimed} · {data.claimed.length}</h2>
            {data.claimed.length ? data.claimed.map((claim) => (
              <article className="skill-row" key={claim.id}>
                <div><strong>{claim.name}</strong><p>{labels[claim.level]} · {labels[claim.source]}</p></div>
                <button onClick={() => removeClaim.mutate(claim.id)} type="button">{labels.remove}</button>
              </article>
            )) : <p>{labels.empty}</p>}
            {taxonomy.isPending && <p role="status">{labels.loading}</p>}
            {taxonomy.isError && <p role="alert">{labels.error} <button type="button" onClick={() => void taxonomy.refetch()}>{t("retry")}</button></p>}
            {taxonomy.isSuccess && <form className="claim-form" onSubmit={submit}>
              <label><span>{labels.skill}</span><select name="skillId" required>{taxonomy.data.skills.map((skill) => <option key={skill.id} value={skill.id}>{skill.name}</option>)}</select></label>
              <label><span>{labels.level}</span><select name="level"><option value="beginner">{labels.beginner}</option><option value="intermediate">{labels.intermediate}</option><option value="advanced">{labels.advanced}</option></select></label>
              <label><span>{labels.source}</span><select name="source"><option value="self">{labels.self}</option><option value="work">{labels.work}</option><option value="education">{labels.education}</option></select></label>
              <button disabled={addClaim.isPending} type="submit">{labels.addClaim}</button>
            </form>}
            {(addClaim.isError || removeClaim.isError) && <p role="alert">{labels.error}</p>}
          </section>
        </>
      )}
    </div>
  );
}
