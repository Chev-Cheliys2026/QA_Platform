import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { ReportPanel, useReportSubmissions } from "./report-panel";

const returnedReport = {
  id: "booking-report",
  version: 1,
  state: "needs_revision",
  attempt_remaining: 2,
  next_attempt_at: "2099-01-01T00:00:00Z",
  can_appeal: false,
  report: { title: "Booking cancellation report", build: "booking-lab@1.1.0-17" },
  result: { band: "needs_revision", total: 60, criteria: { reproduction: 10 }, notes: "Include the exact time before check-in.", reproduced: true },
};

function Panel({ refundsAvailable }: { refundsAvailable: boolean }) {
  const reports = useReportSubmissions();
  return <ReportPanel locale="en" reports={reports} refundsAvailable={refundsAvailable} />;
}

type ReportFixture = Omit<typeof returnedReport, "result"> & {
  result: typeof returnedReport.result | null;
  revision_guidance?: { criterion: string; reviewed_version: number; notes: string };
};

function renderReport(report: ReportFixture, refundsAvailable = false) {
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  client.setQueryData(["submissions"], [report]);
  render(<QueryClientProvider client={client}><Panel refundsAvailable={refundsAvailable} /></QueryClientProvider>);
}

afterEach(cleanup);

describe("booking review outcome", () => {
  it("shows the notes next to the revision form and keeps sending disabled during the cooldown", () => {
    renderReport(returnedReport);
    const notes = screen.getByText(returnedReport.result.notes);
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Send for review" }).disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Revise report" }));
    const title = screen.getByDisplayValue(returnedReport.report.title);
    expect(document.activeElement).toBe(title);
    expect(notes.closest("article")).toBe(title.closest("article"));
  });

  it("keeps the reviewed version and focuses its requested correction after saving", () => {
    renderReport({
      ...returnedReport,
      version: 2,
      result: null,
      revision_guidance: { criterion: "expected_actual", reviewed_version: 1, notes: returnedReport.result.notes },
    });
    const guidance = screen.getByRole("region", { name: "Priority revision" });
    expect(guidance.textContent).toContain("Reviewed version 1");
    expect(guidance.textContent).toContain("Expected and actual results");
    fireEvent.click(screen.getByRole("button", { name: "Revise report" }));
    const expected = screen.getByLabelText("Expected result");
    const actual = screen.getByLabelText("Actual result");
    expect(document.activeElement).toBe(expected);
    expect(actual.getAttribute("aria-describedby")).toBe("revision-guidance-booking-report");
  });

  it.each([false, true])("shows the passport and honors the refunds unlock (unlocked: %s)", (refundsAvailable) => {
    renderReport({ ...returnedReport, state: "finalized", result: { ...returnedReport.result, band: "pass" } }, refundsAvailable);
    expect(screen.getByRole("link", { name: "Open the skill passport" }).getAttribute("href")).toBe("/passport#verified-skills");
    expect(screen.queryByRole("link", { name: "Open the refunds task" })?.getAttribute("href"))
      .toBe(refundsAvailable ? "/lab#lab-booking-refunds-lab" : undefined);
  });
});
