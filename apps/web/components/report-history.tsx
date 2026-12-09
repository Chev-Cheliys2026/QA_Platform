"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState } from "react";

import { apiRequest } from "@/lib/api";
import { type Locale, type MessageKey, translate } from "@/lib/i18n";

type VersionSummary = {
  number: number;
  created_at: string;
  submitted_at: string | null;
  reviewed_at: string | null;
  verdict: "fail" | "needs_revision" | "pass" | null;
};
type VersionPage = { versions: VersionSummary[]; next_before: number | null };
type VersionDetails = VersionSummary & {
  report: {
    title: string; environment: string; preconditions: string; steps: string[];
    expected: string; actual: string; impact: string;
  };
  notes: string | null;
};

const reportFields = ["title", "environment", "preconditions", "steps", "expected", "actual", "impact"] as const;

function HistoryContents({ id, currentVersion, locale }: {
  id: string; currentVersion: number; locale: Locale;
}) {
  const t = (key: MessageKey) => translate(locale, key);
  const [cursors, setCursors] = useState<(number | null)[]>([null]);
  const before = cursors.at(-1);
  const [selected, setSelected] = useState<number>();
  const detailsHeading = useRef<HTMLHeadingElement>(null);
  const selectedButton = useRef<HTMLButtonElement>(null);
  const selectionHeadingId = useId();
  const endpoint = `/submissions/${id}/versions`;
  const history = useQuery({
    queryKey: ["report-history", id, before, currentVersion],
    queryFn: ({ signal }) => apiRequest<VersionPage>(before ? `${endpoint}?before=${before}` : endpoint, { signal }),
    retry: false,
    gcTime: 0,
  });
  const details = useQuery({
    queryKey: ["report-version", id, selected, currentVersion],
    queryFn: ({ signal }) => apiRequest<VersionDetails>(`${endpoint}/${selected}`, { signal }),
    enabled: selected !== undefined,
    retry: false,
    gcTime: 0,
  });
  const selection = details.data;
  const older = history.data?.next_before ?? null;
  useEffect(() => {
    if (selection) detailsHeading.current?.focus();
  }, [selection]);

  const date = new Intl.DateTimeFormat(locale, {
    dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Tashkent",
  });
  const versionLabel = (number: number) => `${t("assessment.version")} ${number}`;
  const decision = (version: VersionSummary) => version.verdict
    ? t(`assessment.${version.verdict}`)
    : t(version.submitted_at ? "assessment.submitted" : "assessment.draft");

  return <div className="report-history-content">
    {history.isPending && <p role="status">{t("assessment.loading")}</p>}
    {history.isError && <p role="alert">{t("assessment.error")}{" "}
      <button type="button" onClick={() => void history.refetch()}>{t("assessment.retry")}</button>
    </p>}
    {history.data?.versions.length === 0 && <p>{t("assessment.historyEmpty")}</p>}
    {history.data && <>
      <ul className="report-history-versions">
        {history.data.versions.map((version) => <li key={version.number}>
          <button type="button" aria-pressed={selected === version.number}
            onClick={(event) => { selectedButton.current = event.currentTarget; setSelected(version.number); }}>
            {versionLabel(version.number)}
          </button>
          <p>{version.number === currentVersion && <>{t("assessment.historyCurrent")} · </>}
            <time dateTime={version.created_at}>{date.format(new Date(version.created_at))}</time> · {decision(version)}</p>
        </li>)}
      </ul>
      <div className="lab-actions">
        {cursors.length > 1 && <button type="button" onClick={() => {
          setSelected(undefined); setCursors((pages) => pages.slice(0, -1));
        }}>{t("assessment.historyNewer")}</button>}
        {older !== null && <button type="button" onClick={() => {
          setSelected(undefined); setCursors((pages) => [...pages, older]);
        }}>{t("assessment.historyOlder")}</button>}
      </div>
    </>}
    {selected !== undefined && details.isPending && <p role="status">{t("assessment.loading")}</p>}
    {details.isError && <p role="alert">{t("assessment.error")}{" "}
      <button type="button" onClick={() => void details.refetch()}>{t("assessment.retry")}</button>
    </p>}
    {selection && <section className="review-outcome" aria-labelledby={selectionHeadingId}>
      <h4 id={selectionHeadingId} tabIndex={-1} ref={detailsHeading}>{versionLabel(selection.number)} · {t("assessment.historyReadOnly")}</h4>
      <p>{decision(selection)}{selection.reviewed_at && <> · <time dateTime={selection.reviewed_at}>{date.format(new Date(selection.reviewed_at))}</time></>}</p>
      {selection.notes && <p className="review-notes">{selection.notes}</p>}
      <dl className="s4-details">
        {reportFields.map((field) => {
          const value = selection.report[field];
          return <div key={field} data-history-field={field}><dt>{t(`assessment.${field}`)}</dt><dd>
            {Array.isArray(value) ? <ol>{value.map((step, index) => <li key={index}>{step}</li>)}</ol> : value}
          </dd></div>;
        })}
      </dl>
      <button type="button" onClick={() => { setSelected(undefined); selectedButton.current?.focus(); }}>
        {t("assessment.historyCloseVersion")}
      </button>
    </section>}
  </div>;
}

export function ReportHistory({ id, currentVersion, locale }: {
  id: string; currentVersion: number; locale: Locale;
}) {
  const [open, setOpen] = useState(false);
  const summary = useRef<HTMLElement>(null);
  return <details className="report-history" open={open} onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary ref={summary}>{translate(locale, "assessment.history")}</summary>
    {open && <>
      <HistoryContents id={id} currentVersion={currentVersion} locale={locale} />
      <button type="button" onClick={() => { setOpen(false); summary.current?.focus(); }}>
        {translate(locale, "assessment.historyReturn")}
      </button>
    </>}
  </details>;
}
