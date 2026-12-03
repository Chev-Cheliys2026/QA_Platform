import { type Locale, translate } from "@/lib/i18n";
import type { LabUnlockRule } from "@/lib/lab-unlocks";

export function LabUnlockRequirements({ rule, locale, skillName }: {
  rule: LabUnlockRule;
  locale: Locale;
  skillName?: string;
}) {
  return (
    <ul>
      {rule.minimum_level !== null && (
        <li>{translate(locale, "lab.unlockLearningLevel")} {rule.minimum_level}</li>
      )}
      {rule.confirmed_level && rule.skill_slug && (
        <li>
          {translate(locale, "assessment.issuer_platform")} · {skillName ?? rule.skill_slug} ·{" "}
          {translate(locale, `passport.${rule.confirmed_level}`)}
        </li>
      )}
    </ul>
  );
}
