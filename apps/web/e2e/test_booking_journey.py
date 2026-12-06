"""UX-003 / LAB-006: a new candidate completes the first booking report."""

import os
import uuid
from pathlib import Path

from playwright.sync_api import Browser, Page, Playwright, expect, sync_playwright

from test_lab_isolation import APP_URL, PASSWORD, verification_token
from visual_snapshots import capture


def launch_browser(playwright: Playwright) -> Browser:
    proxy = os.getenv("E2E_PROXY_URL", "http://gateway:8080")
    return playwright.chromium.launch(
        executable_path=os.getenv("E2E_CHROMIUM_EXECUTABLE"),
        proxy={"server": proxy} if proxy else None,
        args=["--proxy-bypass-list=<-loopback>"] if proxy else [],
    )


def login(page: Page, email: str) -> None:
    page.goto(f"{APP_URL}/login")
    page.locator('[name="email"]').fill(email)
    page.locator('[name="password"]').fill(PASSWORD)
    page.locator('form button[type="submit"]').click()
    page.wait_for_url("**/dashboard")


def submit_booking_report(
    page: Page, email: str, screenshots: Path | None = None
) -> tuple[str, str]:
    page.goto(APP_URL)
    demo = page.locator("#booking-demo")
    demo.get_by_role("button").nth(0).click()
    demo.get_by_role("button").nth(1).click()
    if screenshots:
        capture(page, screenshots, "landing-demo", "#booking-demo")
    demo.locator('a[href="/register"]').click()
    page.locator('[name="email"]').fill(email)
    page.locator('[name="password"]').fill(PASSWORD)
    page.locator(".consent-check input").check()
    page.locator('form button[type="submit"]').click()
    page.locator("form [role=status]").wait_for()
    token = verification_token(email)
    page.goto(f"{APP_URL}/verify-email#token={token}")
    page.locator('form button[type="submit"]').click()
    page.locator("form [role=status]").wait_for()
    login(page, email)

    next_step = page.locator('#first-practice-title + p + a')
    next_step.click()
    page.wait_for_url("**/learn/wiki/requirements")
    with page.expect_response(
        lambda response: response.request.method in ("POST", "PUT")
        and response.url.endswith("/me/learning-progress")
    ) as completed:
        page.get_by_role("button", name="Darsni tugallangan deb belgilash", exact=True).click()
    assert completed.value.ok
    page.locator('main a[href="/lab/booking"]').click()
    page.wait_for_url("**/lab/booking")
    run_check = page.get_by_test_id("booking-run")
    expect(run_check).to_be_in_viewport()
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    page.set_viewport_size({"width": 1440, "height": 900})
    expect(run_check).to_be_in_viewport()
    assert page.locator("#booking-brief").bounding_box()["x"] < run_check.bounding_box()["x"]
    page.set_viewport_size({"width": 360, "height": 800})

    if screenshots:
        capture(page, screenshots, "booking-task")

    for hours in (23, 24, 25):
        page.locator(f'input[name="booking-hours"][value="{hours}"]').check()
        with page.expect_response(lambda response: response.url.endswith("/booking-check")) as check:
            run_check.click()
        assert check.value.ok
        assert set(check.value.json()) == {"result"}
        expect(page.get_by_test_id(f"booking-result-{hours}")).to_be_visible()
    assert len(page.context.pages) == 1
    mismatch = page.locator(".workbench-results li[data-mismatch=true]")
    expect(mismatch).to_have_count(1)
    mismatch.get_by_role("button").click()
    form = page.locator("form.s4-form")
    expect(form.locator('[name="title"]')).to_be_focused()
    assert form.locator('[name="expected"]').input_value() != form.locator('[name="actual"]').input_value()
    form.locator('[name="impact"]').fill("Mijoz bandlovni bekor qilish qoidasiga tayana olmaydi.")
    with page.expect_response(lambda response: "/lab-sessions/" in response.url and response.url.endswith("/submissions")) as saved:
        form.get_by_role("button", name="Qoralamani saqlash", exact=True).click()
    assert saved.value.status == 201
    report_id = saved.value.json()["id"]
    title = saved.value.json()["report"]["title"]

    page.goto(f"{APP_URL}/dashboard")
    expect(next_step).to_have_attribute("href", "/lab/booking#submissions-heading")
    if screenshots:
        capture(page, screenshots, "dashboard-draft", 'section[aria-labelledby="first-practice-title"]')
    next_step.click()
    page.wait_for_url("**/lab/booking#submissions-heading")
    draft = page.locator("article").filter(has=page.get_by_role("heading", name=title, exact=True))
    expect(draft).to_be_visible()
    with page.expect_response(lambda response: response.url.endswith(f"/{report_id}/submit")) as sent:
        draft.get_by_role("button", name="Tekshiruvga yuborish", exact=True).click()
    assert sent.value.ok and sent.value.json()["state"] == "submitted"
    page.goto(f"{APP_URL}/dashboard")
    expect(next_step).to_have_attribute("href", "/lab/booking#submissions-heading")
    return report_id, title


def run() -> None:
    email = os.getenv("BOOKING_E2E_EMAIL") or f"booking-workbench-{uuid.uuid4().hex[:12]}@example.invalid"
    with sync_playwright() as playwright:
        browser = launch_browser(playwright)
        page = browser.new_page(viewport={"width": 360, "height": 800})
        output = os.getenv("BOOKING_SCREENSHOTS")
        submit_booking_report(page, email, Path(output) if output else None)
        print("Booking journey passed from landing to a submitted report.", flush=True)
        browser.close()


if __name__ == "__main__":
    run()
