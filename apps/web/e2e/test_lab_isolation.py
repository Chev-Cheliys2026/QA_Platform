import json
import os
import re
import time
import urllib.request
import uuid

from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

APP_URL = os.getenv("E2E_BASE_URL", "http://app.localhost")
MAILPIT_URL = os.getenv("MAILPIT_API_URL", "http://mail:8025")
PASSWORD = "Demo-Playwright-Password-2026!"


def mail(path: str, method: str = "GET") -> dict[str, object]:
    request = urllib.request.Request(f"{MAILPIT_URL}{path}", method=method)
    with urllib.request.urlopen(request, timeout=5) as response:
        body = response.read()
        return json.loads(body) if method == "GET" and body else {}


def verification_link(email: str) -> str:
    for _ in range(30):
        messages = mail("/api/v1/messages").get("messages")
        if isinstance(messages, list):
            for entry in messages:
                if not any(recipient["Address"] == email for recipient in entry["To"]):
                    continue
                message = mail(f"/api/v1/message/{entry['ID']}")
                match = re.search(r"https?://[^\s]+/verify-email#token=[^\s]+", str(message.get("Text", "")))
                if match:
                    return match.group(0)
        time.sleep(1)
    raise AssertionError("verification delivery timeout")


def verification_token(email: str) -> str:
    return urlsplit(verification_link(email)).fragment.removeprefix("token=")


def run() -> None:
    mail("/api/v1/messages", "DELETE")
    email = f"lab-{uuid.uuid4().hex[:12]}@example.invalid"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            proxy={"server": "http://gateway:8080"},
            args=["--proxy-bypass-list=<-loopback>"],
        )
        context = browser.new_context()
        page = context.new_page()
        page.goto(f"{APP_URL}/register")
        page.locator('input[name="email"]').fill(email)
        page.locator('input[name="password"]').fill(PASSWORD)
        page.locator(".consent-check input").check()
        page.locator('button[type="submit"]').click()
        page.locator('[role="status"]').wait_for()
        token = verification_token(email)
        page.goto(f"{APP_URL}/verify-email#token={token}")
        page.locator('button[type="submit"]').click()
        page.locator('[role="status"]').wait_for()
        page.goto(f"{APP_URL}/login")
        page.locator('input[name="email"]').fill(email)
        page.locator('input[name="password"]').fill(PASSWORD)
        page.locator('button[type="submit"]').click()
        page.wait_for_url("**/dashboard")

        platform_cookie = next(
            cookie for cookie in context.cookies() if cookie["name"] == "qa_uz_session"
        )
        assert platform_cookie["domain"] == "app.localhost"
        requests: list[str] = []
        context.on(
            "request",
            lambda request: requests.append(request.headers.get("cookie", ""))
            if request.url.startswith("http://lab.localhost")
            else None,
        )
        page.goto(f"{APP_URL}/lab")
        page.locator('[data-lab="shop-lab"] summary').click()
        brief = page.locator(".lab-brief")
        brief.wait_for(state="visible")
        assert brief.locator("ul li").count() == 3
        assert brief.locator("ol li").count() == 3
        shop_start = page.locator('[data-lab="shop-lab"] [data-testid="lab-start"]')
        shop_start.click()
        page.get_by_test_id("lab-open").wait_for()
        page.reload()
        session = page.locator(".lab-session-action")
        session.wait_for()
        assert shop_start.is_disabled()
        session.locator(".lab-actions button").last.click()
        session.wait_for(state="hidden")
        shop_start.click()
        page.locator('[data-testid="lab-open"]').wait_for()
        with page.expect_popup() as popup_info:
            page.locator('[data-testid="lab-open"]').click()
        lab = popup_info.value
        lab.wait_for_url("http://lab.localhost/")
        lab.wait_for_load_state("networkidle")
        assert requests
        assert all("qa_uz_session=" not in header for header in requests)
        cookies = context.cookies()
        assert next(c for c in cookies if c["name"] == "qa_uz_lab")["domain"] == "lab.localhost"

        cors_result = lab.evaluate(
            """async () => {
              try {
                await fetch('http://app.localhost/api/v1/labs', {credentials: 'include'});
                return 'unexpected-success';
              } catch (error) {
                return error instanceof TypeError ? 'blocked' : 'other-error';
              }
            }"""
        )
        assert cors_result == "blocked"

        # LAB-004: a fresh session exposes the S6 controls without exposing its seed selection.
        state = lab.evaluate("async () => (await fetch('/api/session')).json()")
        assert re.fullmatch(r"shop-lab@1\.0\.0-s6-\d+", state["build"])
        assert set(state) == {"build", "expires_at", "locale"}
        lab.locator('input[name="sort"]').check()
        with lab.expect_response(lambda response: "sort=price" in response.url):
            lab.locator("#filter button").click()
        assert lab.locator(".grid article").count() == 4
        lab.locator('[data-view="cart"]').click()
        lab.locator("#coupon").click()
        lab.locator("#cart-count").wait_for()
        lab.locator('[data-view="checkout"]').click()
        lab.locator('#checkout input[name="name"]').fill("Aziz")
        lab.locator('#checkout input[name="email"]').fill("demo@example.test")
        lab.locator("#checkout button").click()
        lab.wait_for_function("document.querySelector('#status').textContent.length > 0")
        lab.set_viewport_size({"width": 320, "height": 720})
        lab.locator("#payment-preview").press("Enter")
        lab.locator("dialog[open]").wait_for()
        lab.locator("dialog button").click()
        lab.locator("#demo-pay").dblclick()
        lab.locator("#demo-receipts li").first.wait_for()
        context.close()
        browser.close()


if __name__ == "__main__":
    run()
