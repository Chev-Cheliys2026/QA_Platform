export const learningTopics = ["requirements", "test-cases", "bug-reports"] as const;

type JourneyReport = {
  state: string;
  report: { build: string };
  result: { band: string } | null;
};

export function firstPracticeStep(lessons: readonly string[], reports: readonly JourneyReport[]) {
  const report = reports.find((item) => item.report.build.startsWith("booking-lab@"));
  switch (report?.state) {
    case "draft":
      return "draft";
    case "submitted":
    case "in_review":
    case "second_review":
    case "appealed":
      return "review";
    case "needs_revision":
      return "feedback";
    case "finalized":
      return report.result?.band === "pass" || report.result?.band === "excellent"
        ? "passport" : "feedback";
    default:
      return lessons.includes("requirements") ? "practice" : "lesson";
  }
}
