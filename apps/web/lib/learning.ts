export const learningTopics = ["requirements", "test-cases", "bug-reports"] as const;

export const bookingPracticePath = "/lab/booking";
export const bookingLabSlug = "booking-lab";

export function isBookingBuild(build: string) {
  return build.startsWith(`${bookingLabSlug}@`);
}

type JourneyReport = {
  state: string;
  report: { build: string };
  result: { band: string } | null;
};

export function firstPracticeStep(lessons: readonly string[], reports: readonly JourneyReport[]) {
  const report = reports.find((item) => isBookingBuild(item.report.build));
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
