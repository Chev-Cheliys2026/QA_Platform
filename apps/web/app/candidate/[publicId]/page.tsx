import type { Metadata } from "next";
import Link from "next/link";
import { headers } from "next/headers";
import { notFound } from "next/navigation";

import { ConfirmedSkillLevels, EvidenceIssuer, type VerifiedSkill } from "@/components/confirmed-skill-levels";
import type { Verification } from "@/components/verify-panel";
import { currentLocale } from "@/components/site-shell";
import { type MessageKey, translate } from "@/lib/i18n";

const API_TARGET = process.env.API_INTERNAL_BASE_URL ?? "http://localhost:8000/api/v1";
type Profile = { display_name: string; city: string; goal: string; open_to_offers: boolean; contact_email?: string };
type Claim = { id: string; name: string; level: string; source: string };
type Passport = {
  claimed: Claim[];
  course: Claim[];
  verified: VerifiedSkill[];
  evidence: (Verification & { id: string; published: boolean })[];
};

export const dynamic = "force-dynamic";
export const revalidate = 0;

export const metadata: Metadata = { robots: { index: false, follow: false } };

async function privateFetch(path: string) {
  const incoming = await headers();
  return fetch(`${API_TARGET}${path}`, {
    cache: "no-store",
    headers: { cookie: incoming.get("cookie") ?? "" },
  });
}

export default async function CandidatePage({ params }: Readonly<{ params: Promise<{ publicId: string }> }>) {
  const { publicId } = await params;
  const locale = await currentLocale();
  const profileResponse = await privateFetch(`/candidates/${publicId}`);
  if (!profileResponse.ok) notFound();
  const passportResponse = await privateFetch(`/candidates/${publicId}/passport?locale=${locale}`);
  if (!passportResponse.ok) notFound();
  const profile = (await profileResponse.json()) as Profile;
  const passport = (await passportResponse.json()) as Passport;
  return (
    <main className="page passport-page">
      <p className="eyebrow">{translate(locale, "candidate.eyebrow")}</p>
      <h1 className="auth-title">{profile.display_name || translate(locale, "candidate.anonymous")}</h1>
      <p className="lede">{profile.city || translate(locale, "candidate.cityHidden")}</p>
      {profile.contact_email && <p className="privacy-note">{translate(locale, "candidate.contact")}: {profile.contact_email}</p>}
      <section className="passport-section"><h2>{translate(locale, "passport.claimed")} · {passport.claimed.length}</h2>{passport.claimed.length ? passport.claimed.map((claim) => <article className="skill-row" key={claim.id}><strong>{claim.name}</strong><p>{translate(locale, `passport.${claim.level}` as MessageKey)} · {translate(locale, `passport.${claim.source}` as MessageKey)}</p></article>) : <p>{translate(locale, "passport.empty")}</p>}</section>
      <section className="passport-section"><h2>{translate(locale, "passport.course")} · {passport.course.length}</h2><p>{translate(locale, "passport.courseEmpty")}</p></section>
      <section className="passport-section verified">
        <h2>{translate(locale, "passport.verified")} · {passport.verified.length}</h2>
        {passport.verified.length > 0 ? (
          <ConfirmedSkillLevels skills={passport.verified} locale={locale} />
        ) : <p>{translate(locale, "passport.verifiedEmpty")}</p>}
        {passport.evidence.filter((entry) => entry.published && entry.status === "active").map((entry) => (
          <article className="skill-row" key={entry.id}>
            <div>
              <strong>{entry.skill}</strong>
              <p><EvidenceIssuer entry={entry} locale={locale} /> · {translate(locale, `passport.${entry.confirmed_level}`)}</p>
              <Link href={`/verify/${entry.id}`}>{translate(locale, "assessment.verify")}</Link>
            </div>
          </article>
        ))}
      </section>
    </main>
  );
}
