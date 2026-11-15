import { describe, expect, it } from "vitest";

import { fragmentToken } from "./api";

describe("auth fragment tokens [AUTH-002, AUTH-003, AUTH-007]", () => {
  it("TC-WEB-AUTH-001 reads tokens only from the fragment", () => {
    expect(fragmentToken("#token=opaque-value")).toBe("opaque-value");
    expect(fragmentToken("?token=must-not-be-read")).toBeUndefined();
  });
});
