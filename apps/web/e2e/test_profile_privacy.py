import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid

from playwright.sync_api import Browser, BrowserContext, Page, expect, sync_playwright

BASE_URL = os.getenv("E2E_BASE_URL", "http://localhost:3000")
MAILPIT_API_URL = os.getenv("MAILPIT_API_URL", "http://localhost:8025")
PASSWORD = "Demo-Playwright-Password-2026!"
CURRENT_STEP = "startup"


def mark(step: str) -> None:
    global CURRENT_STEP
    CURRENT_STEP = step


def wait_for_http(url: str) -> None:
    for _ in range(60):
        try:
            with urllib.request.urlopen(url, timeout=2):
                return
        except (OSError, urllib.error.URLError):
            time.sleep(1)
    raise AssertionError("service readiness timeout")


def mailpit_json(path: str) -> dict[str, object]:
    with urllib.request.urlopen(f"{MAILPIT_API_URL}{path}", timeout=5) as response:
        payload: dict[str, object] = json.load(response)
    return payload


def clear_mailpit() -> None:
    request = urllib.request.Request(f"{MAILPIT_API_URL}/api/v1/messages", method="DELETE")
    with urllib.request.urlopen(request, timeout=5):
        pass


def verification_token() -> str:
    for _ in range(20):
        listing = mailpit_json("/api/v1/messages")
        messages = listing.get("messages")
        if isinstance(messages, list) and messages:
            message_id = messages[0]["ID"]
            message = mailpit_json(f"/api/v1/message/{message_id}")
            text = message.get("Text")
            if isinstance(text, str):
                match = re.search(r"#token=([^\s]+)", text)
                if match:
                    return match.group(1)
        time.sleep(1)
    raise AssertionError("verification delivery timeout")


def goto_ready(page: Page, path: str) -> int:
    response = page.goto(f"{BASE_URL}{path}")
    page.wait_for_load_state("networkidle")
    return response.status if response is not None else 0


def public_id(page: Page) -> str:
    text = page.locator(".mono-line").inner_text()
    match = re.search(r"[0-9a-f]{8}-[0-9a-f-]{27,}", text, re.IGNORECASE)
    if not match:
        raise AssertionError("public id missing")
    return match.group(0)


def set_visibility(page: Page, mode: str) -> str:
    with page.expect_response(
        lambda response: response.request.method == "PUT"
        and response.url.endswith("/api/v1/me/visibility")
    ) as response_info:
        page.locator(".profile-settings select").first.select_option(mode)
    payload = response_info.value.json()
    page.wait_for_load_state("networkidle")
    return str(payload["public_id"])


def assert_concealed(context: BrowserContext, profile_id: str, display_name: str) -> None:
    page = context.new_page()
    status = goto_ready(page, f"/candidate/{profile_id}")
    content = page.content()
    assert status == 404
    assert display_name not in content
    assert "@example.invalid" not in content
    page.close()


def check_guest_entry(browser: Browser) -> None:
    mark("public landing and protected routes")
    context = browser.new_context(viewport={"width": 320, "height": 720})
    page = context.new_page()
    assert goto_ready(page, "/") == 200
    assert page.locator("main h1").is_visible()
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert page.locator("header nav a").evaluate_all("(links) => links.map(link => link.pathname)") == [
        "/register", "/login",
    ]
    demo = page.locator("#booking-demo")
    registration = demo.locator('a[href="/register"]')
    expect(registration).to_have_count(0)
    page.locator('main a[href="#booking-demo"]').click()
    page.wait_for_url("**/#booking-demo")
    demo.locator('[data-case="before"]').get_by_role("button").click()
    expect(demo.locator('[data-result="free"]')).to_be_visible()
    expect(registration).to_have_count(0)
    demo.locator('[data-case="boundary"]').get_by_role("button").click()
    expect(demo.locator('[data-result="paid"]')).to_be_visible()
    registration.click()
    page.wait_for_url("**/register")
    for path in ("/dashboard", "/learn", "/learn/wiki/requirements", "/lab", "/lab/booking", "/jobs", "/passport", "/account/profile", "/review"):
        assert goto_ready(page, path) == 200
        assert page.url == f"{BASE_URL}/login"
    context.close()


def run() -> None:
    mark("service readiness")
    wait_for_http(BASE_URL)
    wait_for_http(MAILPIT_API_URL)
    clear_mailpit()
    email = f"privacy-{uuid.uuid4().hex[:12]}@example.invalid"
    display_name = "Privacy Demo Candidate"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        check_guest_entry(browser)
        owner = browser.new_context()
        page = owner.new_page()
        mark("registration")
        goto_ready(page, "/register")
        page.locator('input[name="email"]').fill(email)
        page.locator('input[name="password"]').fill(PASSWORD)
        page.locator(".consent-check input").check()
        page.locator('form.auth-form button[type="submit"]').click()
        page.locator('form.auth-form [role="status"]').wait_for()

        mark("email verification")
        token = verification_token()
        goto_ready(page, f"/verify-email#token={token}")
        page.locator('form.auth-form button[type="submit"]').click()
        page.locator('form.auth-form [role="status"]').wait_for()

        mark("login")
        goto_ready(page, "/login")
        page.locator('input[name="email"]').fill(email)
        page.locator('input[name="password"]').fill(PASSWORD)
        page.locator('form.auth-form button[type="submit"]').click()

        page.wait_for_url("**/dashboard")
        assert page.locator('header nav a[href="/lab"]').is_visible()
        assert page.locator('header nav a[href="/review"]').count() == 0
        assert goto_ready(page, "/review") == 404
        assert goto_ready(page, "/admin/operations") == 404

        console_errors: list[str] = []
        page.on("console", lambda message: console_errors.append(message.type) if message.type == "error" else None)

        mark("Uzbek introduction and reference links")
        goto_ready(page, "/dashboard")
        page.locator('header nav a[href="/learn"]').click()
        page.wait_for_url("**/learn")
        assert page.locator("main h1").inner_text() == "Boshlovchilar uchun QA amaliyoti"
        expect(page.locator(".learning-route .journey-primary")).to_have_attribute(
            "href", "/learn/wiki/requirements"
        )
        for topic in ("requirements", "test-cases", "bug-reports"):
            mark(f"learning reference link: {topic}")
            goto_ready(page, "/learn")
            page.locator(f'.wiki-grid a[href="/learn/wiki/{topic}"]').click()
            page.wait_for_url(f"**/learn/wiki/{topic}")
            if topic == "requirements":
                expect(page.locator("[data-module-stage]")).to_have_attribute("data-module-stage", "lesson")
                expect(page.get_by_test_id("requirements-submit")).to_be_visible()
                continue
            exercise = page.locator(".wiki-exercise")
            for index in (1, 0):
                exercise.get_by_role("radio").nth(index).focus()
                page.keyboard.press("Space")
                assert exercise.get_by_role("radio").nth(index).is_checked()
                feedback = exercise.get_by_role("status").inner_text()
                assert feedback
                if index == 1:
                    retry = feedback
                else:
                    assert feedback != retry
        page.locator('main a[href="/lab#lab-shop-lab"]').click()
        page.wait_for_url("**/lab#lab-shop-lab")
        page.locator('[data-lab="shop-lab"] summary').click()
        page.locator('.lab-brief a[href="/learn/wiki/bug-reports"]').wait_for()

        mark("interactive HTTP lesson")
        goto_ready(page, "/learn")
        page.locator('main a[href="/learn/http-request"]').click()
        page.wait_for_url("**/learn/http-request")
        main = page.locator("main")
        for label, code in (("Kitob topildi", 200), ("Kitob topilmadi", 404),
                            ("Baza vaqtincha ishlamayapti", 503)):
            radio = main.get_by_role("radio", name=label)
            radio.focus()
            page.keyboard.press("Space")
            for name in ("So‘rov yuborish", "Keyingi qadam", "Keyingi qadam"):
                button = main.get_by_role("button", name=name)
                button.focus()
                page.keyboard.press("Enter")
            assert main.locator('[role="status"] code').inner_text() == f"HTTP {code}"
            assert main.locator('[aria-current="step"]').inner_text() == "Brauzerga javob"
            main.get_by_role("button", name="Qaytadan boshlash").click()

        mark("booking practice workspace")
        goto_ready(page, "/dashboard")
        next_step = page.locator('section[aria-labelledby="first-practice-title"] a.journey-primary')
        expect(next_step).to_have_attribute("href", "/learn/wiki/requirements")
        next_step.click()
        page.locator('main a[href="/lab/booking"]').click()
        page.wait_for_url("**/lab/booking")
        expect(page.locator('section[aria-labelledby="booking-brief"]')).to_be_visible()
        expect(page.locator('section[aria-labelledby="booking-stand"]').get_by_test_id("booking-run")).to_be_enabled()
        expect(page.locator("#submissions-heading")).to_be_visible()
        page.locator('main a[href="/learn/wiki/requirements"]').click()
        page.wait_for_url("**/learn/wiki/requirements")

        mark("notification preferences")
        goto_ready(page, "/account/notifications")
        preference = page.locator('input[name="contact_requests"]')
        preference.wait_for()
        assert preference.is_checked()
        preference.uncheck()
        page.locator('form.auth-form button[type="submit"]').click()
        page.locator('form.auth-form [role="status"]').wait_for()
        goto_ready(page, "/account/notifications")
        preference.wait_for()
        assert not preference.is_checked()
        assert page.locator('input[name="assessment_results"]').is_checked()

        mark("profile edit")
        goto_ready(page, "/account/profile")
        page.locator('input[name="displayName"]').fill(display_name)
        page.locator('input[name="city"]').fill("Toshkent")
        page.locator('select[name="goal"]').select_option("first_job")
        page.locator('input[name="openToOffers"]').check()
        page.locator('form.auth-form button[type="submit"]').click()
        page.locator('[role="status"]').wait_for()

        mark("data export download")
        with page.expect_download() as download_info:
            page.get_by_test_id("data-export").press("Enter")
        download = download_info.value
        assert download.suggested_filename == "qa-uz-data-export.json"
        exported = json.loads(download.path().read_text(encoding="utf-8"))
        assert exported["format_version"] == 1
        assert exported["account"][0]["identity__email_normalized"] == email
        assert exported["profile"][0]["display_name"] == display_name
        download.delete()

        mark("data export retry")
        export_page = owner.new_page()
        export_page.route(
            "**/api/v1/me/data-export",
            lambda route: route.fulfill(status=503, json={"code": "unavailable"}),
            times=1,
        )
        goto_ready(export_page, "/account/profile")
        export_page.get_by_test_id("data-export").press("Enter")
        export_page.locator(".security-actions [role=alert]").wait_for()
        with export_page.expect_download() as retry_info:
            export_page.get_by_test_id("data-export").press("Enter")
        assert retry_info.value.suggested_filename == "qa-uz-data-export.json"
        retry_info.value.delete()
        export_page.close()

        mark("private concealment")
        original_id = public_id(page)
        anonymous = browser.new_context()
        assert_concealed(anonymous, original_id, display_name)

        mark("link visibility")
        link_id = set_visibility(page, "link")
        assert link_id != original_id
        public_page = anonymous.new_page()
        assert goto_ready(public_page, f"/candidate/{link_id}") == 200
        assert display_name in public_page.locator("h1").inner_text()
        assert email not in public_page.content()
        robots = public_page.locator('meta[name="robots"]').get_attribute("content") or ""
        assert "noindex" in robots
        public_page.close()

        mark("link revocation")
        set_visibility(page, "private")
        assert_concealed(anonymous, link_id, display_name)
        mark("public visibility")
        set_visibility(page, "public")
        public_page = anonymous.new_page()
        assert goto_ready(public_page, f"/candidate/{link_id}") == 200
        assert email not in public_page.content()
        public_page.close()

        mark("unavailable evidence page")
        unavailable = anonymous.new_page()
        unavailable.set_viewport_size({"width": 320, "height": 720})
        assert goto_ready(unavailable, f"/verify/{uuid.uuid4()}") == 404
        assert unavailable.evaluate("document.documentElement.scrollWidth === innerWidth")
        unavailable.close()

        mark("data deletion request")
        goto_ready(page, "/account/profile")
        deletion = page.locator("section[aria-labelledby=data-deletion-title]")
        send = deletion.locator('button[type="submit"]')
        send.wait_for()
        assert send.is_disabled()
        deletion.locator('input[name="confirm-data-deletion"]').press("Space")
        with page.expect_response(
            lambda response: response.request.method == "POST"
            and response.url.endswith("/api/v1/me/data-deletion")
        ) as deletion_response:
            send.press("Enter")
        assert deletion_response.value.status == 201
        send.wait_for(state="detached")
        goto_ready(page, "/account/profile")
        deletion.locator('[role="status"]').wait_for()
        assert send.count() == 0

        mark("passport categories")
        goto_ready(page, "/passport")
        page.locator('.claim-form button[type="submit"]').click()
        page.locator(".skill-row").wait_for()
        assert page.locator(".passport-section").count() == 3
        assert not console_errors
        anonymous.close()
        owner.close()
        browser.close()


if __name__ == "__main__":
    try:
        run()
    except Exception:
        print(f"profile privacy e2e failed at {CURRENT_STEP}; sensitive details suppressed", file=sys.stderr)
        raise SystemExit(1)
    print("profile privacy e2e passed")
