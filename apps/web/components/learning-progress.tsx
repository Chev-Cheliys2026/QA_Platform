"use client";

import Link from "next/link";
import { useState } from "react";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiRequest } from "@/lib/api";
import { LabUnlockRequirements } from "@/components/lab-unlock-requirements";
import { useReportSubmissions } from "@/components/report-panel";
import { type LabCatalogEntry, labCatalogKey } from "@/lib/lab-unlocks";
import { dictionaries, type Locale, type MessageKey, translate } from "@/lib/i18n";
import { bookingPracticePath, bookingReportsPath, firstPracticeStep, learningTopics, refundsLabPath, refundsLabSlug } from "@/lib/learning";

const path = "/me/learning-progress";
const queryKey = ["personal-learning-progress"];
const lessonCount = learningTopics.length + 1;
type Lesson = (typeof learningTopics)[number] | "http-request";
type Achievement = "foundations" | "first-report" | "two-labs";
type Progress = {
  lessons: Lesson[];
  labs: number;
  level: number;
  points: number;
  next_level_at: number | null;
  achievements: Achievement[];
};

type PointEntry = {
  event: "lesson" | "report" | "platform_evidence";
  source_label: string;
  points: number;
  earned_at: string;
};
type History = { entries: PointEntry[]; has_next: boolean; page: number };

function localizedSource(locale: Locale, key: string, fallback: string) {
  return key in dictionaries["uz-Latn-UZ"] ? translate(locale, key as MessageKey) : fallback;
}

function PointHistory({ locale }: { locale: Locale }) {
  const [page, setPage] = useState(1);
  const history = useQuery({
    queryKey: ["learning-point-history", page],
    queryFn: () => apiRequest<History>(`/me/learning-points?page=${page}`),
    retry: false,
  });
  const date = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeZone: "Asia/Tashkent" });

  return (
    <>
      <h3>{translate(locale, "progress.history")}</h3>
      {history.isPending && <p role="status">{translate(locale, "progress.loading")}</p>}
      {history.isError && <p role="alert">{translate(locale, "progress.error")} <button
        type="button" onClick={() => void history.refetch()}
      >{translate(locale, "progress.retry")}</button></p>}
      {history.data?.entries.length === 0 && <p>{translate(locale, "progress.historyEmpty")}</p>}
      {history.data && history.data.entries.length > 0 && (
        <ul>
          {history.data.entries.map((entry, index) => (
            <li key={`${entry.earned_at}-${index}`}>
              <time dateTime={entry.earned_at}>{date.format(new Date(entry.earned_at))}</time>
              {" · "}{translate(locale, `progress.event_${entry.event}`)}
              {" · "}{localizedSource(locale, `progress.source.${entry.source_label}`, entry.source_label)}
              {" · +"}{entry.points}
            </li>
          ))}
        </ul>
      )}
      {(page > 1 || history.data?.has_next) && (
        <div className="account-actions">
          <button type="button" disabled={page <= 1} onClick={() => setPage(page - 1)}>
            {translate(locale, "progress.previous")}
          </button>
          <span>{page}</span>
          <button type="button" disabled={!history.data?.has_next} onClick={() => setPage(page + 1)}>
            {translate(locale, "progress.next")}
          </button>
        </div>
      )}
    </>
  );
}

function useProgress() {
  return useQuery({
    queryKey,
    queryFn: () => apiRequest<Progress>(path),
    retry: false,
  });
}

const firstPracticeLinks = {
  lesson: "/learn/wiki/requirements",
  practice: bookingPracticePath,
  draft: bookingReportsPath,
  review: bookingReportsPath,
  feedback: bookingReportsPath,
  revision: bookingReportsPath,
  revisionDraft: bookingReportsPath,
  passport: "/passport",
} as const;

export function FirstPracticePanel({ locale, fromBookingDemo }: { locale: Locale; fromBookingDemo: boolean }) {
  const progress = useProgress();
  const reports = useReportSubmissions();
  const step = progress.data && reports.data ? firstPracticeStep(progress.data.lessons, reports.data) : null;
  const catalog = useQuery({
    queryKey: labCatalogKey,
    queryFn: () => apiRequest<LabCatalogEntry[]>("/labs"),
    enabled: step === "passport",
  });
  if (progress.isError || reports.isError) {
    return <div role="alert">
      <p>{translate(locale, "progress.error")}</p>
      <button type="button" onClick={() => { void progress.refetch(); void reports.refetch(); }}>
        {translate(locale, "progress.retry")}
      </button>
    </div>;
  }
  if (!step) {
    return <p role="status">{translate(locale, "progress.loading")}</p>;
  }
  const refundsAvailable = step === "passport" && catalog.data?.some(({ slug, locked }) => slug === refundsLabSlug && !locked);
  const mainAction = refundsAvailable ? "firstPractice.refunds" : `firstPractice.${step}` as const;
  const body = fromBookingDemo && step === "lesson" ? "home.booking.resume" : `${mainAction}.body` as const;
  return (
    <section aria-labelledby="first-practice-title">
      <h2 id="first-practice-title">{translate(locale, "firstPractice.title")}</h2>
      <p>{translate(locale, body)}</p>
      <Link className="journey-primary" href={refundsAvailable ? refundsLabPath : firstPracticeLinks[step]}>
        {translate(locale, `${mainAction}.action`)}
      </Link>
      {step === "passport" && <div className="review-links">
        {refundsAvailable && <Link href="/passport">{translate(locale, "firstPractice.passport.action")}</Link>}
        <Link href={bookingReportsPath}>{translate(locale, "firstPractice.feedback.action")}</Link>
      </div>}
    </section>
  );
}

export function LearningProgressPanel({ locale }: { locale: Locale }) {
  const progress = useProgress();
  const heading = translate(locale, "progress.title");
  const catalog = useQuery({
    queryKey: labCatalogKey,
    queryFn: () => apiRequest<LabCatalogEntry[]>("/labs"),
  });
  const locked = catalog.data?.filter((lab) => lab.locked && lab.unlock_rule) ?? [];
  const taxonomy = useQuery({
    queryKey: ["jobs-taxonomy", locale],
    queryFn: () => apiRequest<{ skills: { slug: string; name: string }[] }>(`/skills?locale=${locale}`),
    enabled: locked.some((lab) => lab.unlock_rule?.skill_slug),
  });
  return (
    <section className="passport-section" aria-labelledby="learning-progress-title">
      <h2 id="learning-progress-title">{heading}</h2>
      {progress.isPending && <p role="status">{translate(locale, "progress.loading")}</p>}
      {progress.isError && <p role="alert">{translate(locale, "progress.error")}{" "}
        <button type="button" onClick={() => void progress.refetch()}>{translate(locale, "progress.retry")}</button>
      </p>}
      {progress.data && <>
        <p>{translate(locale, "progress.level")} {progress.data.level}</p>
        <p>{translate(locale, "progress.points")} · {progress.data.points}</p>
        {progress.data.next_level_at === null ? <p>{translate(locale, "progress.maxLevel")}</p> : (
          <>
            <label>
              {translate(locale, "progress.toNext")} · {progress.data.next_level_at - progress.data.points}
              <progress value={progress.data.points} max={progress.data.next_level_at} />
            </label>
          </>
        )}
        <p>{translate(locale, "progress.lessons")} {progress.data.lessons.length}/{lessonCount}</p>
        <p>{translate(locale, "progress.labs")} {progress.data.labs}</p>
        <h3>{translate(locale, "progress.achievements")}</h3>
        {progress.data.achievements.length ? <ul>{progress.data.achievements.map((achievement) => (
          <li key={achievement}>{translate(locale, `progress.${achievement}`)}</li>
        ))}</ul> : <p>{translate(locale, "progress.empty")}</p>}
        <h3>{translate(locale, "progress.unlocks")}</h3>
        {catalog.isPending && <p role="status">{translate(locale, "progress.loading")}</p>}
        {catalog.isError && <p role="alert">{translate(locale, "progress.error")} <button
          type="button" onClick={() => void catalog.refetch()}
        >{translate(locale, "progress.retry")}</button></p>}
        {catalog.isSuccess && locked.length === 0 && <p>{translate(locale, "progress.unlocksEmpty")}</p>}
        {locked.map((lab) => lab.unlock_rule && (
          <div key={lab.id}>
            <Link href={`/lab#lab-${lab.slug}`}>{localizedSource(locale, lab.title_key, lab.slug)}</Link>
            <LabUnlockRequirements
              rule={lab.unlock_rule}
              locale={locale}
              skillName={taxonomy.data?.skills.find(({ slug }) => slug === lab.unlock_rule?.skill_slug)?.name}
            />
          </div>
        ))}
        <PointHistory locale={locale} />
      </>}
    </section>
  );
}

export function CompleteLesson({ lesson, locale }: { lesson: Lesson; locale: Locale }) {
  const progress = useProgress();
  const query = useQueryClient();
  const completion = useMutation({
    mutationFn: () => apiRequest<Progress>(path, {
      method: "POST",
      body: JSON.stringify({ lesson }),
    }),
    onSuccess: (data) => {
      query.setQueryData(queryKey, data);
      void query.invalidateQueries({ queryKey: ["learning-point-history"] });
      void query.invalidateQueries({ queryKey: labCatalogKey });
    },
  });
  if (progress.data?.lessons.includes(lesson)) {
    return <p role="status">{translate(locale, "progress.complete")}</p>;
  }
  return (
    <div>
      <button type="button" disabled={completion.isPending} onClick={() => completion.mutate()}>
        {translate(locale, completion.isPending ? "progress.loading" : "progress.mark")}
      </button>
      {completion.isError && <p role="alert">{translate(locale, "progress.error")}</p>}
    </div>
  );
}
