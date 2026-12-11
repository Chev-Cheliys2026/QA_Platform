import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { LearningRoute } from "./learning-progress";

function renderRoute(lessons: string[], report?: { state: string; band?: string }, started = false) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  queryClient.setQueryData(["personal-learning-progress"], { lessons });
  queryClient.setQueryData(["submissions"], report ? [{
    state: report.state,
    report: { build: "booking-lab@1.1.0-17" },
    result: report.band ? { band: report.band } : null,
  }] : []);
  render(<QueryClientProvider client={queryClient}>
    <LearningRoute locale="en" startedRequirements={started} />
  </QueryClientProvider>);
  return screen.getByRole("region", { name: "Your learning route" });
}

afterEach(cleanup);

describe("UX-005 learning route", () => {
  it("offers the first lesson without a fabricated completion", () => {
    const route = renderRoute([]);
    expect(within(route).getByRole("link").getAttribute("href")).toBe("/learn/wiki/requirements");
    expect(route.querySelector('[aria-current="step"]')?.textContent).toContain("Requirements and clarifying questions");
    expect(within(route).getByText("Current step").closest("li")?.getAttribute("aria-current")).toBe("step");
    expect(within(route).queryByText("Completed")).toBeNull();
  });

  it("resumes the existing lesson in its current sign-in session", () => {
    const route = renderRoute([], undefined, true);
    expect(within(route).getByRole("link", { name: "Continue the lesson" })).toBeTruthy();
  });

  it("prioritizes the saved report without completing a missing lesson", () => {
    const route = renderRoute([], { state: "needs_revision", band: "needs_revision" }, true);
    expect(within(route).getByRole("link").getAttribute("href")).toBe("/lab/booking#submissions-heading");
    expect(route.querySelector('[aria-current="step"]')?.textContent).toContain("Independent review");
    expect(within(route).queryByText("Requirements and clarifying questions")?.closest("li")?.textContent)
      .toBe("Requirements and clarifying questions");
  });

  it("describes acceptance and directs the candidate to check evidence in the passport", () => {
    const route = renderRoute(["requirements"], { state: "finalized", band: "pass" });
    expect(within(route).getByRole("link").getAttribute("href")).toBe("/passport#verified-skills");
    expect(route.querySelector('[aria-current="step"]')?.textContent).toContain("Skill passport");
    expect(within(route).getByText(/check the current evidence/)).toBeTruthy();
  });
});
