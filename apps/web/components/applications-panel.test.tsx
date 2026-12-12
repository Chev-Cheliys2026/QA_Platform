import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { ApplicationsPanel } from "./applications-panel";

function application(id: string, revision = 1, canCompare = true) {
  return {
    id,
    job_id: "demo-job",
    job_title: "Demo vacancy",
    job_revision: revision,
    status: "submitted",
    version: 1,
    allowed_statuses: [],
    cover_letter: "",
    profile_snapshot: { display_name: id },
    evidence_snapshot: [],
    evidence_context: {},
    relevance: { confirmed: [], missing: ["bug-reporting"], required_levels: {} },
    contact_status: null,
    contact_email: null,
    can_request_contact: false,
    can_compare: canCompare,
    history: [],
  };
}

function renderInbox(items: ReturnType<typeof application>[]) {
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  client.setQueryData(["company-applications"], items);
  client.setQueryData(["jobs-taxonomy", "en"], { skills: [] });
  render(<QueryClientProvider client={client}>
    <ApplicationsPanel candidate={false} locale="en" />
  </QueryClientProvider>);
  const region = screen.getByRole("region", { name: "Compare applications · Demo vacancy" });
  return { client, comparison: within(region) };
}

afterEach(cleanup);

describe("UX-007 application comparison", () => {
  it("allows an eligible applicant without evidence and clears selection when access is withdrawn", async () => {
    const first = application("First applicant");
    const second = application("Second applicant");
    const { client, comparison } = renderInbox([first, second, application("Restricted", 1, false)]);
    expect(comparison.queryByRole("button", { name: "Restricted" })).toBeNull();
    fireEvent.click(comparison.getByRole("button", { name: first.id }));
    fireEvent.click(comparison.getByRole("button", { name: second.id }));
    expect(comparison.getAllByRole("button", { pressed: true })).toHaveLength(2);
    expect(comparison.getByRole("heading", { name: "bug-reporting" })).toBeTruthy();

    client.setQueryData(["company-applications"], [first, { ...second, can_compare: false }]);
    await waitFor(() => expect(comparison.queryByRole("heading", { name: "bug-reporting" })).toBeNull());
    expect(comparison.getByRole("status").textContent).toContain("Two available applications are needed");
  });

  it("keeps requirements separate when applications have different vacancy revisions", () => {
    const { comparison } = renderInbox([application("First applicant"), application("Second applicant", 2)]);
    fireEvent.click(comparison.getByRole("button", { name: "First applicant" }));
    fireEvent.click(comparison.getByRole("button", { name: "Second applicant" }));
    expect(comparison.getByText(/use different versions of the vacancy/)).toBeTruthy();
    expect(comparison.queryByRole("heading", { name: "bug-reporting" })).toBeNull();
  });
});
