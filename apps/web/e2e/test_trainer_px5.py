"""TC-LRN-007: both PX5 scenarios work through the same sandbox UI."""

import os
import re
import uuid
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from test_booking_journey import (
    assert_no_evidence,
    launch_browser,
    register_from_mission,
    verify_guest_mission,
)
from test_lab_isolation import APP_URL
from visual_snapshots import capture


def run() -> None:
    with sync_playwright() as playwright:
        browser = launch_browser(playwright)
        page = browser.new_page(viewport={"width": 320, "height": 800}, reduced_motion="reduce")
        email = f"px5-ci-{uuid.uuid4().hex[:12]}@example.invalid"
        register_from_mission(page, email, verify_guest_mission(page, None), None)
        page.goto(f"{APP_URL}/learn/wiki/requirements")
        page.get_by_role("link", name="Aniqlashtiruvchi savollar mashqi").click()
        expect(page.locator("#sandbox-history-title")).to_be_visible()
        expect(page.get_by_text("Hali urinish yo‘q.")).to_be_visible()
        output = os.environ.get("TRAINER_SCREENSHOTS")
        screenshots = Path(output) if output else None
        if screenshots:
            capture(page, screenshots, "trainer-empty", ".sandbox-trainer")

        def fail_start(route):
            if route.request.method == "POST":
                route.abort()
            else:
                route.continue_()

        start = page.get_by_role("button", name=re.compile("^Yangi urinish.*Mashg‘ulotni ko‘chirish$"))
        page.route("**/api/v1/me/trainer-attempts", fail_start)
        try:
            start.press("Enter")
            alert = page.locator(".sandbox-trainer").get_by_role("alert")
            expect(alert).to_contain_text("So‘rov bajarilmadi")
            if screenshots:
                capture(page, screenshots, "trainer-error", ".sandbox-trainer")
        finally:
            page.unroute("**/api/v1/me/trainer-attempts", fail_start)
        for scenario, choice, fragment in (
            ("Mashg‘ulotni ko‘chirish", "cutoff", "muddat"),
            ("Kutubxonadagi joy bandlovi", "seat-window", "kechikish"),
        ):
            start = page.get_by_role("button", name=re.compile(f"^Yangi urinish.*{scenario}$"))
            start.press("Enter")
            title = page.locator("#sandbox-attempt-title")
            expect(title).to_have_text(scenario)
            expect(title).to_be_focused()
            page.reload()
            expect(title).to_have_text(scenario)
            page.locator(f'input[value="{choice}"]').press("Space")
            page.get_by_role("button", name="Javobni tekshirish", exact=True).press("Enter")
            expect(page.get_by_test_id("trainer-feedback")).to_contain_text(fragment)
            assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
        expect(page.locator(".sandbox-trainer-history li")).to_have_count(2)
        if screenshots:
            capture(page, screenshots, "trainer-feedback", ".sandbox-trainer")
        for locale, text in (("RU", "Вопрос уточняет"), ("EN", "The question clarifies")):
            page.get_by_role("button", name=locale, exact=True).click()
            expect(page.get_by_test_id("trainer-feedback")).to_contain_text(text)
        for width, height in ((320, 800), (1440, 900), (720, 450)):
            page.set_viewport_size({"width": width, "height": height})
            page.evaluate("document.fonts.ready")
            assert page.evaluate(
                "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
            )
            expect(page.locator("#sandbox-attempt-title")).to_be_visible()
        assert_no_evidence(page)
        page.set_viewport_size({"width": 320, "height": 800})
        booking = page.locator(".sandbox-trainer").get_by_role("link", name="Open the booking task", exact=True)
        booking.press("Enter")
        page.wait_for_url("**/lab/booking")
        expect(page.locator('section[aria-labelledby="booking-brief"]')).to_contain_text("24 hours")
        expect(page.get_by_test_id("booking-run")).to_be_enabled()
        print("PASS PX5 keyboard, both scenarios, reload, history, three locales, evidence isolation and booking transfer")
        browser.close()


if __name__ == "__main__":
    run()
