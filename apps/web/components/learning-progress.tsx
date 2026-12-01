"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiRequest } from "@/lib/api";
import { type Locale, translate } from "@/lib/i18n";
import { learningTopics } from "@/lib/learning";

const path = "/me/learning-progress";
const queryKey = ["personal-learning-progress"];
const lessonCount = learningTopics.length + 1;
type Lesson = (typeof learningTopics)[number] | "http-request";
type Achievement = "foundations" | "first-report" | "two-labs";
type Progress = {
  lessons: Lesson[];
  labs: number;
  level: number;
  achievements: Achievement[];
};

function useProgress() {
  return useQuery({
    queryKey,
    queryFn: () => apiRequest<Progress>(path),
    retry: false,
  });
}

export function LearningProgressPanel({ locale }: { locale: Locale }) {
  const progress = useProgress();
  const heading = translate(locale, "progress.title");
  return (
    <section className="passport-section" aria-labelledby="learning-progress-title">
      <h2 id="learning-progress-title">{heading}</h2>
      {progress.isPending && <p role="status">{translate(locale, "progress.loading")}</p>}
      {progress.isError && <p role="alert">{translate(locale, "progress.error")}{" "}
        <button type="button" onClick={() => void progress.refetch()}>{translate(locale, "progress.retry")}</button>
      </p>}
      {progress.data && <>
        <p>{translate(locale, "progress.level")} {progress.data.level}</p>
        <p>{translate(locale, "progress.levelRule")}</p>
        <p>{translate(locale, "progress.lessons")} {progress.data.lessons.length}/{lessonCount}</p>
        <p>{translate(locale, "progress.labs")} {progress.data.labs}</p>
        <h3>{translate(locale, "progress.achievements")}</h3>
        {progress.data.achievements.length ? <ul>{progress.data.achievements.map((achievement) => (
          <li key={achievement}>{translate(locale, `progress.${achievement}`)}</li>
        ))}</ul> : <p>{translate(locale, "progress.empty")}</p>}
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
    onSuccess: (data) => query.setQueryData(queryKey, data),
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
