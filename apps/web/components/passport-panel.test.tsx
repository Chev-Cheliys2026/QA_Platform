import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { PassportPanel } from "./passport-panel";

const labels = {
  verified: "Independently verified",
  claimed: "Self-declared",
  course: "Course records",
  beginner: "Beginner",
  self: "Self",
  empty: "No declared skills",
  courseEmpty: "No course results",
  verifiedEmpty: "No independent evidence",
};

function evidence(id: string, skill: string, status: string, published: boolean) {
  return {
    id, skill, status, published, issued_at: "2026-11-20T00:00:00Z", valid_until: "2027-11-20T00:00:00Z",
    confirmed_level: "beginner", issuer: "QA Uz", issuer_type: "platform",
    source_available: true, integrity_hash: "synthetic-integrity-hash",
  };
}

afterEach(cleanup);

describe("UX-006 passport views", () => {
  it("separates public active evidence from other records and owner-only content", () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
    queryClient.setQueryData(["skills", "en"], { skills: [] });
    queryClient.setQueryData(["passport"], {
      claimed: [{ id: "declared", name: "Declared QA skill", level: "beginner", source: "self" }],
      course: [{ id: "learning", name: "Course result" }],
      verified: [],
      evidence: [
        evidence("shared", "Shared skill", "active", true),
        evidence("private", "Private skill", "active", false),
        evidence("expired", "Expired skill", "expired", true),
        evidence("revoked", "Revoked skill", "revoked", true),
        evidence("invalid", "Invalid skill", "invalid", true),
      ],
    });
    render(<QueryClientProvider client={queryClient}><PassportPanel labels={labels} locale="en" /></QueryClientProvider>);

    const owner = screen.getByRole("region", { name: "Independently verified" });
    expect(within(owner).getAllByRole("article")).toHaveLength(5);
    expect(within(owner).getByRole("article", { name: "Expired skill" }).querySelector("a")?.getAttribute("href"))
      .toBe("/verify/expired");
    expect(within(owner).getByRole("article", { name: "Private skill" }).querySelector("a")).toBeNull();
    expect(screen.getByText("Declared QA skill")).toBeTruthy();
    expect(screen.getByText("Course result")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Published active evidence" }));
    const published = screen.getByRole("region", { name: "Published active evidence" });
    expect(within(published).getAllByRole("article")).toHaveLength(1);
    expect(within(published).getByRole("link").getAttribute("href")).toBe("/verify/shared");
    expect(published.querySelector(".evidence-source, .s4-hash")).toBeNull();
    expect(screen.queryByText("Declared QA skill")).toBeNull();
    expect(screen.queryByText("Course result")).toBeNull();
  });
});
