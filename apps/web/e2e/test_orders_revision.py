"""TC-ASM-011: review and resubmit the same trace-backed Orders report."""

import json
import os
import sys

from playwright.sync_api import Page, expect, sync_playwright

from test_booking_journey import assert_no_evidence, launch_browser, login
from test_booking_review import actor_page, finalize_review, get_api, revision_snapshot
from test_lab_isolation import APP_URL

FEEDBACK = "Boshlang‘ich holat va kuzatilgan o‘tishni qadamlar bilan yozing."
REVISED_STEPS = "Dastlabki holatni tekshiring.\nYangi holatni tanlang va natijani yozing."


def assert_history(page: Page, *, revised_status: str) -> None:
    history = page.locator(".report-history")
    history.locator("summary").press("Enter")
    for version, status in ((2, revised_status), (1, "Tuzatish uchun qaytarildi")):
        button = page.get_by_role("button", name=f"Versiya {version}", exact=True)
        expect(history.get_by_role("listitem").filter(has=button)).to_contain_text(status)
    history.get_by_role("button", name="Versiya 1", exact=True).press("Enter")
    archived = history.get_by_role("region", name="Versiya 1 · Faqat o‘qish uchun")
    expect(archived).to_contain_text(FEEDBACK)
    expect(archived.get_by_role("heading")).to_be_focused()
    history.get_by_role("button", name="Joriy hisobotga qaytish").press("Enter")
    expect(history.locator("summary")).to_be_focused()


def run() -> None:
    actors = json.load(sys.stdin)
    complete = sys.argv[1:] == ["--complete"]
    with sync_playwright() as playwright:
        browser = launch_browser(playwright)
        page = browser.new_page(viewport={"width": 320, "height": 800}, reduced_motion="reduce")
        login(page, os.environ["ORDERS_E2E_EMAIL"])
        reports = get_api(page, "/me/submissions")
        assert len(reports) == 1 and reports[0]["report"]["build"].startswith("orders-lab@")
        report = reports[0]
        report_id, title = report["id"], report["report"]["title"]
        staff = actor_page(browser, actors["staff"])
        reviewer = actor_page(browser, actors["reviewer"])
        assert_no_evidence(page)
        page.goto(f"{APP_URL}/lab/orders#submissions-heading")
        submission = page.locator("#submissions-heading ~ article")
        send = submission.get_by_role("button", name="Tekshiruvga yuborish", exact=True)
        if complete:
            assert report["state"] == "needs_revision" and report["version"] == 2
            assert report["next_attempt_at"] is None
            assert report["report"]["steps"] == REVISED_STEPS.splitlines()
            with page.expect_response(lambda response: response.url.endswith(f"/{report_id}/submit")) as sent:
                send.press("Enter")
            assert sent.value.ok and sent.value.json()["id"] == report_id
            assert sent.value.json()["version"] == 2 and sent.value.json()["state"] == "submitted"
            assert_no_evidence(page)
            finalize_review(staff, reviewer, actors["reviewer_id"], report_id, title, revision=False)
            page.reload()
            assert_history(page, revised_status="Tekshiruvdan oʻtdi")
            page.locator('.review-links a[href="/passport#verified-skills"]').press("Enter")
            page.wait_for_url("**/passport#verified-skills")
            passport = get_api(page, "/me/passport")
            assert [skill["slug"] for skill in passport["verified"]] == ["test-design"]
            assert len(passport["evidence"]) == 1 and not passport["evidence"][0]["source_available"]
            print("PASS ASM-011: the same Orders report was resubmitted and approved for Test design.")
        else:
            assert report["state"] == "submitted" and report["version"] == 1
            finalize_review(
                staff, reviewer, actors["reviewer_id"], report_id, title,
                revision=True, criterion="reproduction", feedback=FEEDBACK,
            )
            page.reload()
            guidance = submission.get_by_role("region", name="Asosiy tuzatish", exact=True)
            expect(guidance).to_contain_text(FEEDBACK)
            expect(guidance).to_contain_text("1-versiya tekshirildi")
            expect(guidance).to_contain_text("Takrorlash")
            expect(send).to_be_disabled()
            revision_snapshot(page, "orders-revision-returned")
            submission.get_by_role("button", name="Hisobotni tuzatish", exact=True).press("Enter")
            preconditions = submission.locator('[name="preconditions"]')
            expect(preconditions).to_be_focused()
            expect(preconditions).to_have_attribute("aria-describedby", f"revision-guidance-{report_id}")
            revision_snapshot(page, "orders-revision-editing")
            submission.locator('[name="steps"]').fill(REVISED_STEPS)
            with page.expect_response(
                lambda response: response.url.endswith(f"/submissions/{report_id}")
                and response.request.method == "PATCH"
            ) as saved:
                submission.get_by_role("button", name="Qoralamani saqlash", exact=True).press("Enter")
            assert saved.value.ok and saved.value.json()["version"] == 2
            page.reload()
            expect(send).to_be_disabled()
            expect(guidance).to_contain_text(FEEDBACK)
            revision_snapshot(page, "orders-revision-saved")
            assert_history(page, revised_status="Qoralama saqlandi")
            for code, label in (
                ("RU", "Главная правка"),
                ("EN", "Priority revision"),
                ("UZ", "Asosiy tuzatish"),
            ):
                page.get_by_role("button", name=code, exact=True).click()
                expect(submission.get_by_role("region", name=label, exact=True)).to_contain_text(FEEDBACK)
            assert_no_evidence(page)
            print("PASS ASM-011: feedback, focus, private history, draft and submission cooldown.")
        browser.close()


if __name__ == "__main__":
    run()
