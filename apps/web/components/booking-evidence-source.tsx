"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { trainingLabTitle } from "@/components/confirmed-skill-levels";
import { apiRequest } from "@/lib/api";
import { type Locale, type MessageKey, translate } from "@/lib/i18n";
import { bookingPracticePath } from "@/lib/learning";

type Source = {
  mission: string;
  template_version: string;
  report_version: number;
  reviewed_at: string;
  rubric_version: string;
};

function SourceContents({ id, locale }: { id: string; locale: Locale }) {
  const t = (key: MessageKey) => translate(locale, key);
  const source = useQuery({
    queryKey: ["private-evidence-source", id],
    queryFn: ({ signal }) => apiRequest<Source>(`/me/evidence/${id}/source`, { signal }),
    retry: false,
    gcTime: 0,
  });
  if (source.isPending) return <p role="status">{t("assessment.loading")}</p>;
  if (source.isError) {
    const unavailable = source.error.message === "not_found";
    return <>
      <p role={unavailable ? "status" : "alert"}>
        {t(unavailable ? "assessment.sourceUnavailable" : "assessment.error")}
      </p>
      {!unavailable && <button type="button" onClick={() => void source.refetch()}>{t("assessment.retry")}</button>}
    </>;
  }
  const data = source.data;
  const reviewed = new Intl.DateTimeFormat(locale, {
    dateStyle: "medium", timeZone: "Asia/Tashkent",
  }).format(new Date(data.reviewed_at));
  return <>
    <dl className="s4-details">
      <dt>{t("applications.trainingLab")}</dt><dd>{trainingLabTitle(locale, data.mission)}</dd>
      <dt>{t("assessment.sourceTaskVersion")}</dt><dd>{data.template_version}</dd>
      <dt>{t("assessment.sourceReportVersion")}</dt><dd>{data.report_version}</dd>
      <dt>{t("assessment.sourceReviewDate")}</dt>
      <dd><time dateTime={data.reviewed_at}>{reviewed}</time></dd>
      <dt>{t("assessment.sourceRubric")}</dt><dd>{data.rubric_version}</dd>
    </dl>
    <Link href={bookingPracticePath}>{t("firstPractice.practice.action")}</Link>
  </>;
}

export function BookingEvidenceSource({ id, locale }: { id: string; locale: Locale }) {
  const [open, setOpen] = useState(false);
  return <details className="evidence-source" onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary>{translate(locale, "assessment.sourceOpen")}</summary>
    {open && <SourceContents id={id} locale={locale} />}
  </details>;
}
