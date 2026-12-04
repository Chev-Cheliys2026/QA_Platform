import Link from "next/link";

import { currentLocale } from "@/components/site-shell";
import { PassportPanel } from "@/components/passport-panel";
import { type MessageKey, translate } from "@/lib/i18n";

const keys = ["loading", "error", "candidateTab", "employerTab", "skill", "level", "beginner", "intermediate", "advanced", "source", "self", "work", "education", "addClaim", "employerExplanation", "claimed", "course", "verified", "remove", "empty", "courseEmpty", "verifiedEmpty"] as const;

export default async function PassportPage() {
  const locale = await currentLocale();
  const labels = Object.fromEntries(keys.map((key) => [key, translate(locale, `passport.${key}` as MessageKey)]));
  return (
    <main className="page passport-page">
      <p className="eyebrow">{translate(locale, "passport.eyebrow")}</p>
      <h1 className="title">{translate(locale, "passport.title")}</h1>
      <p className="lede">{translate(locale, "passport.body")}</p>
      <section className="verification-path">
        <h2>{translate(locale, "journey.courseTitle")}</h2>
        <ol>
          {(["flowLab", "flowReport", "flowReview", "flowEvidence"] as const).map((key) => (
            <li key={key}>{translate(locale, `journey.${key}`)}</li>
          ))}
        </ol>
        <p><Link href="/lab#submissions-heading">{translate(locale, "assessment.reports")}</Link></p>
      </section>
      <PassportPanel labels={labels} locale={locale} />
    </main>
  );
}
