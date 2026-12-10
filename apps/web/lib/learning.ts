export const learningTopics = ["requirements", "test-cases", "bug-reports"] as const;

export const requirementsLessonPath = "/learn/wiki/requirements";
export const verifiedSkillsPath = "/passport#verified-skills";
export const bookingPracticePath = "/lab/booking";
export const ordersPracticePath = "/lab/orders";
export const ordersLabSlug = "orders-lab";
export const bookingLabSlug = "booking-lab";
export const refundsLabSlug = "booking-refunds-lab";
export const refundsLabPath = `/lab#lab-${refundsLabSlug}`;
export const bookingReportsPath = `${bookingPracticePath}#submissions-heading`;

export function isBookingBuild(build: string) {
  return build.startsWith(`${bookingLabSlug}@`);
}

export function isOrdersBuild(build: string) {
  return build.startsWith(`${ordersLabSlug}@`);
}

export function supportsGuidedRevision(build: string) {
  return isBookingBuild(build) || isOrdersBuild(build);
}

type JourneyReport = {
  state: string;
  report: { build: string };
  result: { band: string } | null;
};

export function firstPracticeStep(
  lessons: readonly string[], reports: readonly JourneyReport[], startedRequirements = false,
) {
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
      return report.result ? "revision" : "revisionDraft";
    case "finalized":
      return report.result?.band === "pass" || report.result?.band === "excellent"
        ? "passport" : "feedback";
    default:
      if (lessons.includes("requirements")) return "practice";
      return startedRequirements ? "lessonInProgress" : "lesson";
  }
}
