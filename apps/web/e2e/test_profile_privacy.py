import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid

from accessibility import assert_accessible, assert_expanded_copy_fits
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


def check_home_fallbacks(browser: Browser) -> None:
    mark("home without WebGL")
    unavailable = browser.new_context(viewport={"width": 1280, "height": 800})
    unavailable.add_init_script("""
        const original = HTMLCanvasElement.prototype.getContext;
        HTMLCanvasElement.prototype.getContext = function (type, ...args) {
            if (type.startsWith("webgl")) return null;
            return original.call(this, type, ...args);
        };
    """)
    page = unavailable.new_page()
    assert goto_ready(page, "/") == 200
    assert page.locator(".home-scene").get_attribute("data-scene") == "static"
    assert page.locator("main h1").is_visible()
    assert page.locator(".home-chapter h2").count() == 3
    mark("home keyboard demo without WebGL")
    page.locator('.home-entry a[href="#defect"]').click()
    page.locator('input[value="include"]').focus()
    page.keyboard.press("Space")
    page.keyboard.press("Tab")
    assert page.locator(".home-demo button:focus").count() == 1
    page.keyboard.press("Enter")
    page.locator('.home-demo-result[data-correct="true"]').wait_for()
    result = page.locator(".home-demo-result")
    expect(result).to_be_focused()
    assert result.get_attribute("aria-label") == result.inner_text()
    mark("home to lab as guest")
    page.locator(".home-intro a.home-primary").click()
    page.wait_for_url("**/lab")
    page.get_by_test_id("lab-start").click()
    page.locator('.lab-actions a[href="/register"]').wait_for()
    unavailable.close()

    mark("home with reduced motion")
    reduced = browser.new_context(
        reduced_motion="reduce", viewport={"width": 1280, "height": 800}
    )
    page = reduced.new_page()
    assert goto_ready(page, "/") == 200
    assert page.locator(".home-scene").get_attribute("data-scene") == "static"
    assert page.locator(".home-scene").evaluate("node => getComputedStyle(node).position") == "absolute"
    assert page.locator(".home-intro a.home-primary").is_visible()
    assert_accessible(page)
    assert_expanded_copy_fits(page)
    for locale in ("ru-UZ", "en"):
        mark(f"home long copy in {locale}")
        reduced.add_cookies([{"name": "qa_uz_locale", "value": locale, "url": BASE_URL}])
        assert goto_ready(page, "/") == 200
        assert page.locator("html").get_attribute("lang") == locale
        assert_expanded_copy_fits(page)
    reduced.close()


def check_animated_home(browser: Browser) -> None:
    mark("home with WebGL")
    context = browser.new_context(
        reduced_motion="no-preference", viewport={"width": 1280, "height": 800}
    )
    page = context.new_page()
    assert goto_ready(page, "/") == 200
    page.locator('.home-scene[data-scene="webgl"]').wait_for()
    page.locator('.home-act-links a[href="#proof"]').click()
    page.locator('.home-scene[data-phase="2"]').wait_for()
    context.close()


def run() -> None:
    mark("service readiness")
    wait_for_http(BASE_URL)
    wait_for_http(MAILPIT_API_URL)
    clear_mailpit()
    email = f"privacy-{uuid.uuid4().hex[:12]}@example.invalid"
    display_name = "Privacy Demo Candidate"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True, args=["--enable-unsafe-swiftshader", "--use-angle=swiftshader"]
        )
        check_animated_home(browser)
        check_home_fallbacks(browser)
        owner = browser.new_context()
        page = owner.new_page()
        console_errors: list[str] = []
        page.on("console", lambda message: console_errors.append(message.type) if message.type == "error" else None)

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
        page.locator('form.auth-form [role="status"]').wait_for()

        mark("notification preferences retry")
        retry_page = owner.new_page()
        endpoint = "**/api/v1/me/notification-preferences"
        retry_page.route(
            endpoint,
            lambda route: route.fulfill(status=429, json={"code": "rate_limited"}),
            times=1,
        )
        goto_ready(retry_page, "/account/notifications")
        preferences_error = retry_page.locator("main [role=alert]")
        preferences_error.wait_for()
        assert preferences_error.inner_text()
        retry_page.locator("main .notification-preferences button").press("Enter")
        retry_page.locator('input[name="contact_requests"]').wait_for()
        retry_page.close()

        mark("notification preferences")
        goto_ready(page, "/account/notifications")
        preference = page.locator('input[name="contact_requests"]')
        preference.wait_for()
        assert preference.is_checked()
        assert_accessible(page)
        assert_expanded_copy_fits(page)
        preference.press("Space")
        assert not preference.is_checked()
        page.keyboard.press("Tab")
        page.keyboard.press("Enter")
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
