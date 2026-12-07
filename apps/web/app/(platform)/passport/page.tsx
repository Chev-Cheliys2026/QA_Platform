import Link from "next/link";

import { PlatformPageHeader } from "@/components/platform-page-header";
import { currentLocale } from "@/components/site-shell";
import { PassportPanel } from "@/components/passport-panel";
import { type MessageKey, translate } from "@/lib/i18n";

const keys = ["loading", "error", "candidateTab", "employerTab", "skill", "level", "beginner", "intermediate", "advanced", "source", "self", "work", "education", "addClaim", "employerExplanation", "claimed", "course", "verified", "remove", "empty", "courseEmpty", "verifiedEmpty"] as const;

export default async function PassportPage() {
  const locale = await currentLocale();
  const labels = Object.fromEntries(keys.map((key) => [key, translate(locale, `passport.${key}` as MessageKey)]));
  return (
    <main className="page passport-page">
      <PlatformPageHeader locale={locale} title={translate(locale, "passport.title")}
        description={translate(locale, "passport.body")} />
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
