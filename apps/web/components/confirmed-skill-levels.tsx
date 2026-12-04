import { dictionaries, type Locale, translate } from "@/lib/i18n";
import type { SkillLevel } from "@/lib/skill-levels";

export function trainingLabTitle(locale: Locale, slug: string) {
  return dictionaries[locale][`progress.source.${slug}`] ?? slug;
}

export type VerifiedSkill = {
  id: string;
  name: string;
  platform_level: SkillLevel | null;
  employer_level: SkillLevel | null;
};

export type EvidenceIssuerDetails = {
  issuer: string;
  issuer_type: "platform" | "employer";
  issuer_organization_name: string | null;
  employer_task_title: string | null;
};

export function EvidenceIssuer({ entry, locale }: { entry: EvidenceIssuerDetails; locale: Locale }) {
  const issuerType = translate(locale, `assessment.issuer_${entry.issuer_type}`);
  return <>
    {issuerType} · {entry.issuer_organization_name ?? entry.issuer}
    {entry.employer_task_title && (
      <> · <span>{translate(locale, "tasks.relatedTask")} {entry.employer_task_title}</span></>
    )}
  </>;
}

export function ConfirmedSkillLevels({ skills, locale }: { skills: VerifiedSkill[]; locale: Locale }) {
  return (
    <ul>
      {skills.map((skill) => (
        <li key={skill.id}>
          <strong>{skill.name}</strong>
          {skill.platform_level && (
            <p>{translate(locale, "assessment.issuer_platform")} · {translate(locale, `passport.${skill.platform_level}`)}</p>
          )}
          {skill.employer_level && (
            <p>{translate(locale, "assessment.issuer_employer")} · {translate(locale, `passport.${skill.employer_level}`)}</p>
          )}
        </li>
      ))}
    </ul>
  );
}
