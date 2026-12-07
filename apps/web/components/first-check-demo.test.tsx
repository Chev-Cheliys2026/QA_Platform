import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { FirstCheckDemo } from "./first-check-demo";
import { translate, type MessageKey } from "@/lib/i18n";

const t = (key: MessageKey) => translate("en", key);

afterEach(cleanup);

describe("public booking demo", () => {
  it.each([false, true])("asks for both distinct checks before offering a next step (signed in: %s)", (signedIn) => {
    render(<FirstCheckDemo locale="en" signedIn={signedIn} completed={false} />);
    const continuation = t(signedIn ? "home.booking.continue" : "home.booking.register");
    const boundary = screen.getByRole("button", { name: t("home.booking.run_boundary") });

    expect(screen.queryByRole("link", { name: continuation })).toBeNull();
    fireEvent.click(boundary);
    fireEvent.click(boundary);
    expect(screen.getByRole("status").textContent).toBe(t("home.booking.result_boundary"));
    expect(screen.queryByRole("link", { name: continuation })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: t("home.booking.story") }));
    expect(screen.getByRole("status").textContent).toBe(t("home.booking.result_boundary"));
    expect(screen.queryByRole("link", { name: continuation })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: t("home.booking.run_before") }));
    expect(screen.getByRole("status").textContent).toBe(t("home.booking.complete"));
    const href = signedIn ? "/dashboard" : "/register";
    expect(screen.getByRole("link", { name: continuation }).getAttribute("href")).toBe(href);
    fireEvent.click(screen.getByRole("button", { name: t("home.booking.professional") }));
    expect(screen.getByRole("status").textContent).toBe(t("home.booking.complete"));
    expect(screen.getByRole("link", { name: continuation }).getAttribute("href")).toBe(href);
  });
  it("restores both completed cases from the boolean demo marker", () => {
    render(<FirstCheckDemo locale="en" signedIn={false} completed />);
    expect(screen.getByRole("status").textContent).toBe(t("home.booking.complete"));
    expect(screen.getByRole("link", { name: t("home.booking.register") }).getAttribute("href")).toBe("/register");
  });
});
