"""UX-003 / LAB-006: a new candidate completes the first booking report."""

import os
import uuid
from pathlib import Path

from playwright.sync_api import Browser, Locator, Page, Playwright, expect, sync_playwright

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


def dashboard_action(page: Page, href: str, label: str | None = None) -> Locator:
    page.goto(f"{APP_URL}/dashboard")
    action = page.locator(".dashboard-next .journey-primary")
    expect(action).to_have_count(1)
    expect(action).to_have_attribute("href", href)
    if label:
        expect(action).to_have_text(label)
    expect(page.locator("#first-practice-reason")).not_to_be_empty()
    expect(page.locator(".dashboard-evidence-steps [aria-current=step]")).to_have_count(1)
    expect(action).to_have_attribute("aria-describedby", "first-practice-reason")
    original = page.viewport_size
    for width, height in ((320, 800), (1440, 900)):
        page.set_viewport_size({"width": width, "height": height})
        page.evaluate("document.fonts.ready")
        page.evaluate("scrollTo(0, 0)")
        bounds = action.bounding_box()
        assert bounds is not None, label
        assert bounds["x"] >= 0 and bounds["x"] + bounds["width"] <= width, (label, bounds)
        assert bounds["y"] >= 0 and bounds["y"] + bounds["height"] <= height, (label, bounds)
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    if original:
        page.set_viewport_size(original)
    return action


def verify_navigation(page: Page) -> None:
    page.set_viewport_size({"width": 320, "height": 800})
    nav = page.get_by_role("navigation", name="Asosiy navigatsiya")
    expect(nav.get_by_role("link", name="Bugun")).to_have_attribute("aria-current", "page")
    page.keyboard.press("Tab")
    skip = page.get_by_role("link", name="Asosiy mazmunga o‘tish", exact=True)
    expect(skip).to_be_focused()
    assert skip.evaluate("element => getComputedStyle(element).outlineStyle") == "solid"
    page.keyboard.press("Enter")
    expect(page.locator("#main-content")).to_be_focused()
    toggle = nav.get_by_role("button", name="Menyu", exact=True)
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(nav.get_by_role("link", name="Amaliyot")).to_have_count(0)
    toggle.focus()
    page.keyboard.press("Enter")
    expect(toggle).to_have_attribute("aria-expanded", "true")
    expect(nav.get_by_role("link", name="Mening tashkilotlarim")).to_have_count(0)
    page.keyboard.press("Tab")
    expect(nav.get_by_role("link", name="Amaliyot")).to_be_focused()
    page.keyboard.press("Escape")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(toggle).to_be_focused()
    learn = nav.get_by_role("link", name="Ta’lim", exact=True)
    learn.focus()
    page.keyboard.press("Enter")
    page.wait_for_url("**/learn")
    expect(learn).to_have_attribute("aria-current", "page")
    assert page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches")


def verify_locales(page: Page) -> None:
    for button, locale, title, action in (
        ("RU", "ru-UZ", "Сегодня", "Начать урок"),
        ("EN", "en", "Today", "Start the lesson"),
        ("UZ", "uz-Latn-UZ", "Bugun", "Darsni boshlash"),
    ):
        page.get_by_role("button", name=button, exact=True).click()
        expect(page.locator("html")).to_have_attribute("lang", locale)
        expect(page.get_by_role("heading", level=1, name=title)).to_be_visible()
        dashboard_action(page, "/learn/wiki/requirements", action)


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

    next_step = dashboard_action(page, "/learn/wiki/requirements", "Darsni boshlash")
    if screenshots:
        verify_navigation(page)
        dashboard_action(page, "/learn/wiki/requirements")
        verify_locales(page)
        expect(page.get_by_text("Hali ball olinmagan.", exact=True)).to_be_visible()
        expect(page.get_by_role("link", name="Bronlash · Pulni qaytarish", exact=True)).to_be_visible()
        capture(page, screenshots, "dashboard-first")
    with page.expect_response(
        lambda response: response.request.method == "POST"
        and response.url.endswith("/learn/wiki/requirements")
    ) as lesson_visit:
        next_step.click()
    assert lesson_visit.value.ok
    page.wait_for_url("**/learn/wiki/requirements")
    breadcrumbs = page.get_by_role("navigation", name="Sahifa yo‘li")
    expect(breadcrumbs.get_by_role("link", name="Ta’lim")).to_have_attribute("href", "/learn")
    expect(breadcrumbs.locator('[aria-current="page"]')).to_have_text(
        page.get_by_role("heading", level=1).inner_text()
    )
    dashboard_action(page, "/learn/wiki/requirements", "Darsni davom ettirish").click()
    page.wait_for_url("**/learn/wiki/requirements")
    with page.expect_response(
        lambda response: response.request.method in ("POST", "PUT")
        and response.url.endswith("/me/learning-progress")
    ) as completed:
        page.get_by_role("button", name="Darsni tugallangan deb belgilash", exact=True).click()
    assert completed.value.ok
    dashboard_action(page, "/lab/booking", "Bronlash vazifasini ochish").click()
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

    next_step = dashboard_action(page, "/lab/booking#submissions-heading", "Qoralamaga qaytish")
    if screenshots:
        capture(page, screenshots, "dashboard-draft", 'section[aria-labelledby="first-practice-title"]')
    next_step.click()
    page.wait_for_url("**/lab/booking#submissions-heading")
    draft = page.locator("article").filter(has=page.get_by_role("heading", name=title, exact=True))
    expect(draft).to_be_visible()
    with page.expect_response(lambda response: response.url.endswith(f"/{report_id}/submit")) as sent:
        draft.get_by_role("button", name="Tekshiruvga yuborish", exact=True).click()
    assert sent.value.ok and sent.value.json()["state"] == "submitted"
    dashboard_action(page, "/lab/booking#submissions-heading", "Hisobot holatini ko‘rish")
    return report_id, title


def run() -> None:
    email = os.getenv("BOOKING_E2E_EMAIL") or f"booking-workbench-{uuid.uuid4().hex[:12]}@example.invalid"
    with sync_playwright() as playwright:
        browser = launch_browser(playwright)
        page = browser.new_page(viewport={"width": 360, "height": 800}, reduced_motion="reduce")
        output = os.getenv("BOOKING_SCREENSHOTS")
        submit_booking_report(page, email, Path(output) if output else None)
        print("Booking journey passed from landing to a submitted report.", flush=True)
        browser.close()


if __name__ == "__main__":
    run()
