"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { apiRequest } from "@/lib/api";
import type { Locale } from "@/lib/i18n";

type Skill = { id: string; slug: string; name: string };
type Claim = Skill & { skill_id: string; level: string; source: string };
type Passport = { claimed: Claim[]; course: Skill[]; verified: Skill[] };
type Taxonomy = { version: string; skills: Skill[] };

export function PassportPanel({ locale, labels }: Readonly<{ locale: Locale; labels: Record<string, string> }>) {
  const [tab, setTab] = useState<"candidate" | "employer">("candidate");
  const queryClient = useQueryClient();
  const passport = useQuery({ queryKey: ["passport"], queryFn: () => apiRequest<Passport>("/me/passport") });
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
  if (passport.isPending || taxonomy.isPending) return <p role="status">{labels.loading}</p>;
  if (passport.isError || taxonomy.isError) return <p role="alert">{labels.error}</p>;
  const data = passport.data ?? { claimed: [], course: [], verified: [] };
  return (
    <div>
      <div className="tabs" role="tablist"><button aria-selected={tab === "candidate"} onClick={() => setTab("candidate")} role="tab" type="button">{labels.candidateTab}</button><button aria-selected={tab === "employer"} onClick={() => setTab("employer")} role="tab" type="button">{labels.employerTab}</button></div>
      {tab === "candidate" && <form className="claim-form" onSubmit={submit}><label><span>{labels.skill}</span><select name="skillId" required>{taxonomy.data?.skills.map((skill) => <option key={skill.id} value={skill.id}>{skill.name}</option>)}</select></label><label><span>{labels.level}</span><select name="level"><option value="beginner">{labels.beginner}</option><option value="intermediate">{labels.intermediate}</option><option value="advanced">{labels.advanced}</option></select></label><label><span>{labels.source}</span><select name="source"><option value="self">{labels.self}</option><option value="work">{labels.work}</option><option value="education">{labels.education}</option></select></label><button disabled={addClaim.isPending} type="submit">{labels.addClaim}</button></form>}
      {tab === "employer" && <p className="privacy-note">{labels.employerExplanation}</p>}
      <section className="passport-section"><h2>{labels.claimed} · {data.claimed.length}</h2>{data.claimed.length ? data.claimed.map((claim) => <article className="skill-row" key={claim.id}><div><strong>{claim.name}</strong><p>{labels[claim.level]} · {labels[claim.source]}</p></div>{tab === "candidate" && <button onClick={() => removeClaim.mutate(claim.id)} type="button">{labels.remove}</button>}</article>) : <p>{labels.empty}</p>}</section>
      <section className="passport-section"><h2>{labels.course} · {data.course.length}</h2><p>{labels.courseEmpty}</p></section>
      <section className="passport-section verified"><h2>{labels.verified} · {data.verified.length}</h2><p>{labels.verifiedEmpty}</p></section>
      {(addClaim.isError || removeClaim.isError) && <p role="alert">{labels.error}</p>}
    </div>
  );
}
