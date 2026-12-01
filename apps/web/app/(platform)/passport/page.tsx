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
      <PassportPanel labels={labels} locale={locale} />
    </main>
  );
}
