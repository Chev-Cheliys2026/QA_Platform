"""TC-LAB-012: complete and submit an Orders mission through the browser."""

import os
from pathlib import Path

from playwright.sync_api import Page, expect, sync_playwright

from test_booking_journey import (
    assert_no_evidence,
    launch_browser,
    register_from_mission,
    verify_guest_mission,
)
from test_lab_isolation import APP_URL
from visual_snapshots import capture


def transition(stand: Page, target: str) -> str:
    stand.locator('select[name="value"]').select_option(target)
    with stand.expect_response(
        lambda response: response.url.endswith("/api/practice")
        and response.request.method == "POST"
    ) as check:
        stand.locator("#practice-form button").press("Enter")
    assert check.value.ok
    result = check.value.json()["result"]
    label = {"blocked": "Amal rad etildi", "packed": "Qadoqlandi", "shipped": "Jo‘natildi"}[result]
    expect(stand.locator("#practice-result")).to_contain_text(label)
    return result


def run() -> None:
    shots = os.environ.get("ORDERS_SCREENSHOTS")
    screenshots = Path(shots) if shots else None
    email = os.environ["ORDERS_E2E_EMAIL"]
    with sync_playwright() as playwright:
        browser = launch_browser(playwright)
        page = browser.new_page(viewport={"width": 320, "height": 800}, reduced_motion="reduce")
        register_from_mission(page, email, verify_guest_mission(page, None), None)
        page.goto(f"{APP_URL}/lab")
        shop = page.locator('[data-lab="shop-lab"]')
        shop.get_by_test_id("lab-start").click()
        expect(page.get_by_test_id("lab-open")).to_be_visible()
        page.locator('[data-lab="orders-lab"]').get_by_role("link").press("Enter")
        page.wait_for_url("**/lab/orders")
        expect(page.locator("#orders-brief")).to_have_text("Ombor jamoasining vazifasi")
        expect(page.locator('a[href="/lab#lab-session-controls"]')).to_be_visible()
        page.locator('a[href="/lab#lab-session-controls"]').click()
        page.locator("#lab-session-controls .lab-actions button").last.click()
        expect(page.locator("#lab-session-controls")).to_have_count(0)
        page.locator('[data-lab="orders-lab"]').get_by_role("link").press("Enter")
        page.wait_for_url("**/lab/orders")
        expect(page.locator("#orders-stand")).to_have_text("Buyurtmalar sinov stendi")
        for locale, brief, stand_title in (
            ("RU", "Задача команды склада", "Стенд заказов"),
            ("EN", "Warehouse brief", "Orders test stand"),
        ):
            page.get_by_role("button", name=locale, exact=True).click()
            expect(page.locator("#orders-brief")).to_have_text(brief)
            expect(page.locator("#orders-stand")).to_have_text(stand_title)
        assert page.evaluate("fetch('/api/v1/me/lab-sessions/active').then(r => r.json())") == []
        start = page.get_by_role("button", name="Start the Orders workspace", exact=True)
        expect(start).to_be_enabled()
        if screenshots:
            capture(page, screenshots, "orders-brief", "main.orders-workspace")

        def fail_start(route):
            route.abort()

        pattern = "**/api/v1/labs/*/sessions"
        page.route(pattern, fail_start)
        try:
            start.press("Enter")
            expect(page.locator('section[aria-labelledby="orders-stand"]').get_by_role("alert")).to_be_visible()
        finally:
            page.unroute(pattern, fail_start)
        start.press("Enter")
        expect(page.locator("#lab-session-controls")).to_be_focused()
        with page.expect_popup() as opened:
            page.get_by_test_id("lab-open").press("Enter")
        stand = opened.value
        stand.wait_for_url("**/orders-practice")
        expect(stand.locator("#practice-result")).to_have_text("Faol")
        expect(page.get_by_test_id("orders-reopen")).to_be_visible(timeout=12000)
        stand.close()
        page.reload()
        with page.expect_popup() as reopened:
            page.get_by_test_id("orders-reopen").press("Enter")
        stand = reopened.value
        expect(stand.locator("#practice-result")).to_have_text("Faol")
        if screenshots:
            style = page.add_style_tag(content=".orders-workspace #lab-session-controls time, .orders-workspace [data-orders-time] { visibility: hidden; } .report-history { display: none; }")
            capture(page, screenshots, "orders-active", "main.orders-workspace")
            style.evaluate("node => node.remove()")

        skip = transition(stand, "shipped")
        page.get_by_role("button", name="Reset stand", exact=True).press("Enter")
        with page.expect_response(lambda response: response.url.endswith("/reset")) as reset:
            page.get_by_role("button", name="Confirm stand reset").press("Enter")
        assert reset.value.ok and reset.value.json()["reset_count"] == 1
        stand.reload()
        expect(stand.locator("#practice-result")).to_have_text("Faol")
        pack = transition(stand, "packed")
        ship = transition(stand, "shipped") if pack == "packed" else None
        observations = [
            ("ORDER-STATE-001", "From Active, select Shipped.", "Shipping directly is rejected.", skip, "blocked"),
            ("ORDER-STATE-002", "From Active, select Packed.", "The order becomes packed.", pack, "packed"),
            ("ORDER-STATE-003", "From Packed, select Shipped.", "The order becomes shipped.", ship, "shipped"),
        ]
        mismatch = [item for item in observations if item[3] is not None and item[3] != item[4]]
        assert len(mismatch) == 1, "The seeded Orders session should expose one reproducible mismatch."
        requirement, steps, expected, actual, _ = mismatch[0]
        stand.close()

        report_panel = page.locator('section[aria-labelledby="submissions-heading"]')
        report_panel.get_by_role("button", name="Write a report", exact=True).press("Enter")
        title = "Orders status transition differs from the warehouse rule"
        fields = {
            "title": title, "environment": "Chromium demo workspace", "preconditions": "A demo order is ready.",
            "steps": steps, "expected": expected, "actual": f"The resulting check was {actual}.",
            "impact": "The fulfilment workflow can show an incorrect order status.",
        }
        for field, value in fields.items():
            report_panel.locator(f'[name="{field}"]').fill(value)
        report_panel.locator('[name="requirement"]').select_option(requirement)
        with page.expect_response(lambda response: response.request.method == "POST" and response.url.endswith("/submissions")) as saved:
            report_panel.get_by_role("button", name="Save draft", exact=True).press("Enter")
        assert saved.value.ok
        page.reload()
        report = report_panel.get_by_role("article").filter(has_text=title)
        expect(report).to_be_visible()
        expect(report_panel.get_by_role("article")).to_have_count(1)
        page.set_viewport_size({"width": 720, "height": 450})
        assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
        page.set_viewport_size({"width": 320, "height": 800})
        if screenshots:
            style = page.add_style_tag(content=".orders-workspace #lab-session-controls time, .orders-workspace [data-orders-time] { visibility: hidden; } .report-history { display: none; }")
            capture(page, screenshots, "orders-draft", "main.orders-workspace")
            style.evaluate("node => node.remove()")
        report.get_by_role("button", name="Edit report", exact=True).press("Enter")
        expect(report.locator('[name="steps"]')).to_have_value(steps)
        report.get_by_role("button", name="Cancel", exact=True).press("Enter")
        with page.expect_response(lambda response: response.url.endswith("/submit")) as submitted:
            report.get_by_role("button", name="Send for review", exact=True).press("Enter")
        assert submitted.value.ok
        expect(report.get_by_role("status")).to_contain_text("Sent for independent review")
        assert_no_evidence(page)
        browser.close()
    print("PASS LAB-012: Orders brief, existing session guard, retry, launch, reopen, reset, draft and submission")


if __name__ == "__main__":
    run()
