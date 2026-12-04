"use client";

import { useQuery } from "@tanstack/react-query";

import { EvidenceIssuer, trainingLabTitle, type EvidenceIssuerDetails } from "@/components/confirmed-skill-levels";
import { assessmentLabel } from "@/components/report-panel";
import { apiRequest } from "@/lib/api";
import { type Locale, translate } from "@/lib/i18n";
import type { SkillLevel } from "@/lib/skill-levels";

export type Verification = EvidenceIssuerDetails & {
  skill: string;
  training_lab?: string | null;
  confirmed_level: SkillLevel;
  issued_at: string;
  valid_until: string;
  status: "active" | "revoked" | "expired" | "invalid";
};

export function VerifyPanel({
  evidenceId,
  locale,
  initialRecord,
}: {
  evidenceId: string;
  locale: Locale;
  initialRecord?: Verification;
}) {
  const t = (key: string) => assessmentLabel(locale, key);
  const record = useQuery({
    queryKey: ["verify", evidenceId, locale],
    queryFn: () => apiRequest<Verification>(`/verify/${encodeURIComponent(evidenceId)}?locale=${locale}`),
    initialData: initialRecord,
    retry: false,
  });
  if (record.isPending) return <p role="status">{t("loading")}</p>;
  if (record.isError) return (
    <>
      <p role="alert">{t(record.error.message === "not_found" ? "unavailable" : "error")}</p>
      {record.error.message !== "not_found" && <button type="button" onClick={() => void record.refetch()}>{t("retry")}</button>}
    </>
  );
  const data = record.data;
  const date = (value: string) => new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeZone: "Asia/Tashkent" }).format(new Date(value));
  return (
    <article className="passport-section">
      <h2>{data.skill}</h2>
      <p role="status">{t(`evidence_${data.status}`)}</p>
      <p>{translate(locale, `verification.${data.status}`)}</p>
      <dl className="s4-details">
        <dt>{t("issuer")}</dt><dd id={data.employer_task_title ? "employer-task" : undefined}><EvidenceIssuer entry={data} locale={locale} /></dd>
        <dt>{translate(locale, "assessment.confirmedLevel")}</dt>
        <dd>{translate(locale, `passport.${data.confirmed_level}`)}</dd>
        {data.training_lab && <>
          <dt>{translate(locale, "applications.trainingLab")}</dt>
          <dd>{trainingLabTitle(locale, data.training_lab)}</dd>
        </>}
        <dt>{t("issued")}</dt><dd><time dateTime={data.issued_at}>{date(data.issued_at)}</time></dd>
        <dt>{t("validUntil")}</dt><dd><time dateTime={data.valid_until}>{date(data.valid_until)}</time></dd>
      </dl>
    </article>
  );
}
