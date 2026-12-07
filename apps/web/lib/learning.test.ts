import { describe, expect, it } from "vitest";

import { firstPracticeStep } from "./learning";

const booking = { build: "booking-lab@1.1.0-17" };

describe("first booking practice", () => {
  it("starts with the lesson, then opens the matching lab", () => {
    expect(firstPracticeStep([], [])).toBe("lesson");
    expect(firstPracticeStep([], [], true)).toBe("lessonInProgress");
    expect(firstPracticeStep(["requirements"], [], true)).toBe("practice");
  });

  it("keeps the learner on the booking task even when another lab has newer work", () => {
    expect(firstPracticeStep([], [
      { state: "finalized", report: { build: "booking-refunds-lab@1.0.0-12" }, result: { band: "pass" } },
      { state: "draft", report: booking, result: null },
    ])).toBe("draft");
  });

  it.each(["submitted", "in_review", "second_review", "appealed"])("shows pending review for %s", (state) => {
    expect(firstPracticeStep([], [{ state, report: booking, result: null }])).toBe("review");
  });

  it("distinguishes a return for revision, a failed review and a pass", () => {
    expect(firstPracticeStep([], [{ state: "needs_revision", report: booking, result: { band: "needs_revision" } }])).toBe("revision");
    expect(firstPracticeStep([], [{ state: "needs_revision", report: booking, result: null }])).toBe("revisionDraft");
    expect(firstPracticeStep([], [{ state: "finalized", report: booking, result: { band: "fail" } }])).toBe("feedback");
    expect(firstPracticeStep([], [{ state: "finalized", report: booking, result: { band: "pass" } }])).toBe("passport");
  });
});
