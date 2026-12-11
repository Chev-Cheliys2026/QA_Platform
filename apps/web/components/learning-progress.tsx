"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiRequestError, apiRequest } from "@/lib/api";
import { LabUnlockRequirements } from "@/components/lab-unlock-requirements";
import { useReportSubmissions } from "@/components/report-panel";
import { type LabCatalogEntry, labCatalogKey } from "@/lib/lab-unlocks";
import { dictionaries, type Locale, type MessageKey, translate } from "@/lib/i18n";
import { bookingPracticePath, bookingReportsPath, firstPracticeStep, learningTopics, refundsLabPath, refundsLabSlug, requirementsLessonPath, verifiedSkillsPath } from "@/lib/learning";

const path = "/me/learning-progress";
const queryKey = ["personal-learning-progress"];
const lessonCount = learningTopics.length + 1;
type Lesson = (typeof learningTopics)[number] | "http-request";
type Achievement = "foundations" | "first-report" | "two-labs" | "first-accepted-report";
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
  lesson: requirementsLessonPath,
  lessonInProgress: requirementsLessonPath,
  practice: bookingPracticePath,
  draft: bookingReportsPath,
  review: bookingReportsPath,
  feedback: bookingReportsPath,
  revision: bookingReportsPath,
  revisionDraft: bookingReportsPath,
  passport: verifiedSkillsPath,
} as const;

const evidenceSteps = ["lesson", "practice", "review", "evidence"] as const;
const stepBeforeEvidence = {
  lesson: "lesson",
  lessonInProgress: "lesson",
  practice: "practice",
  draft: "practice",
  review: "review",
  feedback: "review",
  revision: "review",
  revisionDraft: "review",
  passport: "evidence",
} as const;

function useFirstPractice(startedRequirements: boolean) {
  const progress = useProgress();
  const reports = useReportSubmissions();
  const error = progress.error ?? reports.error;
  const step = progress.data && reports.data
    ? firstPracticeStep(progress.data.lessons, reports.data, startedRequirements)
    : null;
  return {
    error,
    step,
    lessonComplete: progress.data?.lessons.includes("requirements") ?? false,
    retry: () => { void progress.refetch(); void reports.refetch(); },
  } as const;
}

function PracticeFeedback({ locale, error, retry }: {
  locale: Locale;
  error: Error | null;
  retry: () => void;
}) {
  if (!error) return <p className="dashboard-next" role="status">{translate(locale, "progress.loading")}</p>;
  if (error.message === "unauthenticated" || error.message === "forbidden") {
    return <div className="dashboard-next" role="alert">
      <p>{translate(locale, error.message === "unauthenticated" ? "shell.sessionExpired" : "shell.denied")}</p>
      {error.message === "unauthenticated" && <Link href="/login">{translate(locale, "nav.login")}</Link>}
    </div>;
  }
  return <div className="dashboard-next" role="alert">
    <p>{translate(locale, error.message === "rate_limited" ? "shell.rateLimited" : "progress.error")}</p>
    <button type="button" onClick={retry}>{translate(locale, "progress.retry")}</button>
  </div>;
}

export function FirstPracticePanel({ locale, fromBookingDemo, startedRequirements }: {
  locale: Locale;
  fromBookingDemo: boolean;
  startedRequirements: boolean;
}) {
  const { error, step, retry } = useFirstPractice(startedRequirements);
  const catalog = useQuery({
    queryKey: labCatalogKey,
    queryFn: () => apiRequest<LabCatalogEntry[]>("/labs"),
    enabled: step === "passport",
  });
  if (error || !step) return <PracticeFeedback locale={locale} error={error} retry={retry} />;
  const refundsAvailable = step === "passport" && catalog.data?.some(({ slug, locked }) => slug === refundsLabSlug && !locked);
  if (step === "passport" && catalog.isPending) {
    return <p className="dashboard-next" role="status">{translate(locale, "progress.loading")}</p>;
  }
  const mainAction = refundsAvailable ? "firstPractice.refunds" : `firstPractice.${step}` as const;
  const body = fromBookingDemo && step === "lesson" ? "home.booking.resume" : `${mainAction}.body` as const;
  return (
    <section className="dashboard-next" aria-labelledby="first-practice-title">
      <h2 id="first-practice-title">{translate(locale, "firstPractice.title")}</h2>
      <p id="first-practice-reason">{translate(locale, body)}</p>
      <Link className="journey-primary" aria-describedby="first-practice-reason"
        href={refundsAvailable ? refundsLabPath : firstPracticeLinks[step]}>
        {translate(locale, `${mainAction}.action`)}
      </Link>
      <ol className="dashboard-evidence-steps" aria-label={translate(locale, "shell.evidencePath")}>
        {evidenceSteps.map((phase, index) => (
          <li key={phase} aria-current={phase === stepBeforeEvidence[step] ? "step" : undefined}>
            {index < evidenceSteps.indexOf(stepBeforeEvidence[step]) && <span className="sr-only">
              {translate(locale, "shell.phaseComplete")}{" "}
            </span>}
            {translate(locale, `shell.phase.${phase}`)}
          </li>
        ))}
      </ol>
      {step === "passport" && <div className="review-links">
        {refundsAvailable && <Link href={verifiedSkillsPath}>{translate(locale, "firstPractice.passport.action")}</Link>}
        <Link href={bookingReportsPath}>{translate(locale, "firstPractice.feedback.action")}</Link>
      </div>}
    </section>
  );
}

export function LearningRoute({ locale, startedRequirements }: { locale: Locale; startedRequirements: boolean }) {
  const { error, step, lessonComplete, retry } = useFirstPractice(startedRequirements);
  const t = (key: MessageKey) => translate(locale, key);

  if (error || !step) return <PracticeFeedback locale={locale} error={error} retry={retry} />;

  const current = stepBeforeEvidence[step];
  const completed = {
    lesson: lessonComplete,
    practice: current === "review" || current === "evidence",
    review: current === "evidence",
    evidence: false,
  };

  return (
    <section className="dashboard-next learning-route" aria-labelledby="learning-route-title">
      <h2 id="learning-route-title">{t("learningRoute.title")}</h2>
      <p id="learning-route-reason">{t(step === "passport" ? "learningRoute.accepted" : `firstPractice.${step}.body`)}</p>
      <Link className="journey-primary" href={firstPracticeLinks[step]} aria-describedby="learning-route-reason">
        {t(`firstPractice.${step}.action`)}
      </Link>
      <ol className="learning-route-steps" aria-label={t("learningRoute.title")}>
        {evidenceSteps.map((phase) => (
          <li key={phase} aria-current={phase === current ? "step" : undefined}>
            <span>{t(`learningRoute.${phase}`)}</span>
            {(phase === current || completed[phase]) && (
              <span className="learning-route-state">
                {t(phase === current ? "learningRoute.current" : "learningRoute.done")}
              </span>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}

export function CandidateWorkspace({ locale }: { locale: Locale }) {
  const progress = useProgress();
  const [presentation, setPresentation] = useState<"professional" | "story">("professional");
  const t = (key: MessageKey) => translate(locale, key);

  if (!progress.isSuccess) return null;

  const unlocked = progress.data.achievements.includes("first-accepted-report");

  return (
    <section className="candidate-workspace" aria-labelledby="candidate-workspace-title">
      <div className="candidate-workspace-copy">
        <h2 id="candidate-workspace-title">{t("workspaceStation.title")}</h2>
        <p className="candidate-workspace-status">
          {t(unlocked ? "progress.first-accepted-report" : "workspaceStation.locked")}
        </p>
        {unlocked && (
          <>
            <p>{t("workspaceStation.unlocked")}</p>
            <Link href={verifiedSkillsPath}>{t("workspaceStation.passport")}</Link>
            <div className="candidate-workspace-modes" role="group" aria-label={t("workspaceStation.presentation")}>
              {(["professional", "story"] as const).map((mode) => (
                <button key={mode} type="button" aria-pressed={presentation === mode}
                  onClick={() => setPresentation(mode)}
                >{t(`workspaceStation.${mode}`)}</button>
              ))}
            </div>
          </>
        )}
      </div>
      {unlocked && presentation === "story" && (
        <div className="candidate-workspace-illustration" aria-hidden="true">
          <span className="candidate-workspace-journal" />
          <span className="candidate-workspace-monitor" />
        </div>
      )}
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

export function CompleteLesson({ lesson, locale, children, showLoading }: {
  lesson: Lesson;
  locale: Locale;
  children?: React.ReactNode;
  showLoading?: boolean;
}) {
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
  const error = completion.error ?? progress.error;
  const retryAt = showLoading && error instanceof ApiRequestError ? error.retryAt : undefined;
  const [expiredRetry, setExpiredRetry] = useState<number>();
  useEffect(() => {
    if (retryAt === undefined) return;
    const timeout = window.setTimeout(() => setExpiredRetry(retryAt), Math.max(0, retryAt - Date.now()));
    return () => window.clearTimeout(timeout);
  }, [retryAt]);
  const waiting = retryAt !== undefined && expiredRetry !== retryAt;
  const rateLimited = showLoading && error instanceof ApiRequestError && error.status === 429;

  if (showLoading && error instanceof ApiRequestError && error.status === 401) {
    return <p role="alert">{translate(locale, "requirements.signIn")} <Link href="/login">{translate(locale, "nav.login")}</Link></p>;
  }
  if (showLoading && error instanceof ApiRequestError && error.status === 403) {
    return <p role="alert">{translate(locale, "requirements.denied")} <Link href="/learn">{translate(locale, "learn.return")}</Link></p>;
  }
  if (progress.data?.lessons.includes(lesson)) {
    return <><p role="status">{translate(locale, "progress.complete")}</p>{children}</>;
  }
  if (showLoading && progress.isPending) {
    return <p role="status">{translate(locale, "progress.loading")}</p>;
  }
  if (showLoading && progress.isError) {
    return <div>
      <p role="alert">{translate(locale, rateLimited ? "requirements.rateLimited" : "progress.error")}</p>
      <button type="button" className="journey-primary" disabled={waiting} onClick={() => void progress.refetch()}>{translate(locale, "requirements.retry")}</button>
    </div>;
  }
  return (
    <div>
      <button type="button" className={showLoading ? "journey-primary" : undefined}
        disabled={completion.isPending || waiting} onClick={() => completion.mutate()}>
        {translate(locale, completion.isPending ? "progress.loading" : "progress.mark")}
      </button>
      {completion.isError && <p role="alert">{translate(locale, rateLimited ? "requirements.rateLimited" : "progress.error")}</p>}
    </div>
  );
}
