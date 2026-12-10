import { describe, expect, it } from "vitest";

import { locales } from "./i18n";
import { checkRequirementsExercise, requirementsPracticeExample } from "./requirements-module.server";

describe("LRN-003 requirements exercise", () => {
  it.each(locales)("TC-LRN-001 accepts equivalent questions and localizes feedback in %s", (locale) => {
    const primary = checkRequirementsExercise("trainer", "timing", locale);
    expect(primary?.accepted).toBe(true);
    expect(checkRequirementsExercise("trainer", "boundary", locale)).toEqual(primary);
    const wrong = checkRequirementsExercise("trainer", "screen", locale);
    expect(wrong?.accepted).toBe(false);
    expect(wrong?.message).not.toBe(primary?.message);
    expect(requirementsPracticeExample(locale)).toContain("10");
  });

  it("TC-LRN-002 rejects unrelated options and prototype names", () => {
    expect(checkRequirementsExercise("retrieval", "actor", "en")?.accepted).toBe(true);
    expect(checkRequirementsExercise("retrieval", "style", "en")?.accepted).toBe(false);
    expect(checkRequirementsExercise("retrieval", "timing", "en")).toBeNull();
    expect(checkRequirementsExercise("trainer", "__proto__", "en")).toBeNull();
  });
});
