"""ASM-003 / EVD-001 / EVD-005 / JOB-004: Review and employer decision acceptance."""

import json
import os
import sys
import uuid
from pathlib import Path

from playwright.sync_api import Browser, Page, expect, sync_playwright

from test_booking_journey import assert_no_evidence, dashboard_action, launch_browser, login, submit_booking_report
from test_lab_isolation import APP_URL
from visual_snapshots import capture

REVIEW_FEEDBACK = "Tekshiruv dalilida amaldagi natijani aniqroq yozing."
REVISED_IMPACT = "Mijoz bandlov qoidasida ko‘rsatilmagan to‘lovni ko‘radi."
REFUNDS_ACTION = "Pulni qaytarish vazifasini ochish"
REFUNDS_SLUG = "booking-refunds-lab"


def get_api(page: Page, path: str):
    return page.evaluate(
        """async (path) => {
            const response = await fetch('/api/v1' + path);
            if (!response.ok) throw new Error(path + ': HTTP ' + response.status);
            return response.json();
        }""",
        path,
    )


def actor_page(browser: Browser, session: str) -> Page:
    context = browser.new_context()
    context.add_cookies([{"name": "qa_uz_session", "value": session, "url": APP_URL}])
    return context.new_page()


def finalize_review(
    staff: Page, reviewer: Page, reviewer_id: str, report_id: str, title: str, *, revision: bool
) -> None:
    staff.goto(f"{APP_URL}/review")
    staff.get_by_role("button", name="Tekshiruvchilarni tayinlash", exact=True).click()
    form = staff.locator('form:has([name="reviewer"])').filter(has_text=report_id)
    form.locator('[name="reviewer"]').fill(reviewer_id)
    with staff.expect_response(
        lambda response: response.url.endswith(f"/{report_id}/assign")
    ) as assigned:
        form.locator('button[type="submit"]').click()
    assert assigned.value.status == 201

    reviewer.goto(f"{APP_URL}/review")
    review = reviewer.locator("article").filter(
        has=reviewer.get_by_role("heading", name=title, exact=True)
    )
    expect(review).to_be_visible()
    fields = review.locator('input[type="number"]').all()
    assert fields
    for field in fields:
        score = "10" if field.get_attribute("name") == "reproduction" else field.get_attribute("max")
        assert score is not None
        field.fill(score)
    review.locator('[name="notes"]').fill(
        REVIEW_FEEDBACK if revision else "Tekshiruv natijasi va server izi bir-biriga mos."
    )
    review.get_by_label("Kerakli yigʻilmada takrorlanishni tasdiqlayman").check()
    if revision:
        review.locator('[name="verdict"]').select_option("revision")
    with reviewer.expect_response(
        lambda response: response.url.endswith("/finalize") and response.request.method == "POST"
    ) as finalized:
        review.get_by_role("button", name="Qarorni saqlash", exact=True).click()
    assert finalized.value.status == 204


def verify_revision(candidate: Page, report_id: str) -> None:
    dashboard_action(
        candidate, "/lab/booking#submissions-heading", "Izohlarni ko‘rish va hisobotni tuzatish"
    ).click()
    candidate.wait_for_url("**/lab/booking#submissions-heading")
    notes = candidate.get_by_text(REVIEW_FEEDBACK, exact=True)
    submit = candidate.get_by_role("button", name="Tekshiruvga yuborish", exact=True)
    availability = candidate.get_by_text("Qoralamani hozir saqlab", exact=False)
    report = get_api(candidate, f"/submissions/{report_id}")
    assert report["state"] == "needs_revision" and report["next_attempt_at"]
    expect(availability.locator("time")).to_have_attribute("datetime", report["next_attempt_at"])
    expect(submit).to_be_disabled()
    expect(notes).to_be_visible()

    candidate.get_by_role("button", name="Hisobotni tuzatish", exact=True).click()
    expect(notes).to_be_visible()
    expect(candidate.locator('form.s4-form [name="title"]')).to_be_focused()
    candidate.locator('form.s4-form [name="impact"]').fill(REVISED_IMPACT)
    with candidate.expect_response(
        lambda response: response.url.endswith(f"/submissions/{report_id}")
        and response.request.method == "PATCH"
    ) as saved:
        candidate.get_by_role("button", name="Qoralamani saqlash", exact=True).click()
    assert saved.value.ok
    revised = saved.value.json()
    assert revised["version"] == report["version"] + 1
    assert revised["next_attempt_at"] == report["next_attempt_at"]
    assert revised["report"]["impact"] == REVISED_IMPACT
    assert revised["revision_feedback"] == REVIEW_FEEDBACK
    assert revised["result"] is None

    dashboard_action(
        candidate, "/lab/booking#submissions-heading", "Tuzatilgan hisobotni ochish"
    ).click()
    expect(notes).to_be_visible()
    expect(submit).to_be_disabled()
    candidate.get_by_role("button", name="Hisobotni tuzatish", exact=True).click()
    expect(candidate.locator('form.s4-form [name="impact"]')).to_have_value(REVISED_IMPACT)
    print("PASS returned report: feedback, cooldown, and persistent revised draft.", flush=True)


def verify_refunds_transition(candidate: Page) -> None:
    dashboard_action(candidate, f"/lab#lab-{REFUNDS_SLUG}", REFUNDS_ACTION)
    candidate.locator('.review-links a[href="/passport#verified-skills"]').click()
    candidate.wait_for_url("**/passport#verified-skills")
    expect(candidate.locator("#verified-skills .skill-row")).to_be_in_viewport()
    dashboard_action(candidate, f"/lab#lab-{REFUNDS_SLUG}", REFUNDS_ACTION).click()
    candidate.wait_for_url(f"**/lab#lab-{REFUNDS_SLUG}")
    refunds = candidate.locator(f'[data-lab="{REFUNDS_SLUG}"]')
    refunds.locator('a[href="#lab-session-controls"]').click()
    candidate.get_by_role("button", name="Sessiyani yakunlash", exact=True).click()
    refunds.get_by_test_id("lab-start").click()
    with candidate.expect_popup() as popup:
        candidate.get_by_test_id("lab-open").click()
    expect(popup.value.locator("#practice-form")).to_be_visible()
    assert "/booking-refunds" in popup.value.url
    popup.value.close()
    candidate.goto(f"{APP_URL}/passport")
    evidence = candidate.locator(".verified .skill-row")
    expect(evidence).to_have_count(1)
    expect(evidence).to_contain_text("Platforma tasdiqlagan")
    expect(evidence).to_contain_text("Boshlang‘ich")
    items = get_api(candidate, "/me/passport")["evidence"]
    assert len(items) == 1
    assert items[0]["skill_slug"] == "requirements-analysis"
    assert items[0]["issuer_type"] == "platform" and items[0]["status"] == "active"
    print("PASS successful review: passport evidence and a working refunds lab.", flush=True)


def apply(candidate: Page, job_id: str, title: str, motivation: str) -> None:
    candidate.goto(f"{APP_URL}/jobs")
    job = candidate.locator("article").filter(
        has=candidate.get_by_role("heading", name=title, exact=True)
    )
    job.get_by_role("button", name="Ariza berish", exact=True).click()
    job.locator('[name="cover"]').fill(motivation)
    job.locator('[name="consent"]').check()
    with candidate.expect_response(
        lambda response: response.url.endswith(f"/jobs/{job_id}/apply")
    ) as applied:
        job.get_by_role("button", name="Arizani yuborish", exact=True).click()
    assert applied.value.status == 201


def verify_application_layout(lead: Page, job_title: str) -> None:
    vacancy = lead.get_by_role("region", name=job_title, exact=True)
    cards = vacancy.get_by_role("article")
    expect(cards).to_have_count(2)
    names = vacancy.get_by_role("heading", level=3)
    expect(names).to_have_count(2)
    labels = names.all_text_contents()
    assert len(set(labels)) == 2, labels
    history = cards.first.locator("details.application-history")
    history.locator("summary").click()
    expect(history.locator("time").first).to_be_visible()
    history.locator("summary").click()

    for width, height in ((1440, 900), (360, 800)):
        lead.set_viewport_size({"width": width, "height": height})
        lead.evaluate("scrollTo(0, 0)")
        assert lead.evaluate("document.documentElement.scrollWidth === innerWidth")
        first, second = (card.bounding_box() for card in cards.all())
        assert first is not None and second is not None
        if width == 1440:
            assert first["y"] == second["y"] and first["x"] < second["x"]
            expect(vacancy.locator('[data-coverage="confirmed"]')).to_be_in_viewport()
            expect(vacancy.locator('[data-coverage="missing"]')).to_be_in_viewport()
        else:
            assert first["x"] == second["x"] and first["y"] < second["y"]


def verify_qa_lead(browser: Browser, accepted: Page, returned: Page, actors: dict[str, str]) -> None:
    accepted_note = "Men bandlov chegarasini sinab ko‘rdim."
    returned_note = "Men hisobot dalillarini qayta ishlayapman."
    apply(accepted, actors["job_id"], actors["job_title"], accepted_note)
    apply(returned, actors["job_id"], actors["job_title"], returned_note)
    lead = actor_page(browser, actors["lead"])
    inbox = f"{APP_URL}/jobs/inbox"
    lead.goto(inbox)
    confirmed = lead.locator("article").filter(has_text=accepted_note)
    missing = lead.locator("article").filter(has_text=returned_note)
    expect(confirmed).to_contain_text("Talab ariza yuborilganda tasdiqlangan")
    expect(missing).to_contain_text("Ariza yuborilganda talab qilingan daraja tasdiqlanmagan")
    expect(confirmed).to_contain_text("Boshlang‘ich")
    expect(confirmed).to_contain_text("Platforma tasdiqlagan")
    expect(lead.locator(".candidate-workspace")).to_have_count(0)
    expect(lead.locator('main a[href^="mailto:"]')).to_have_count(0)
    expect(lead.get_by_role("button", name="Kontaktni so‘rash", exact=True)).to_have_count(0)
    expect(confirmed.locator('a[href^="/verify/"]')).to_have_count(0)
    verify_application_layout(lead, actors["job_title"])

    outsider = actor_page(browser, actors["outsider"])
    outsider.goto(inbox)
    expect(outsider.get_by_text("Hali arizalar yo‘q.", exact=True)).to_be_visible()

    accepted.goto(f"{APP_URL}/passport")
    proof = get_api(accepted, "/me/passport?locale=uz-Latn-UZ")["evidence"][0]
    public_path = f"/verify/{proof['id']}"
    public = browser.new_page()
    assert public.goto(APP_URL + public_path).status == 404
    for label, published in (
        ("Tekshiruv havolasini ochish", True),
        ("Tekshiruv havolasini yopish", False),
    ):
        evidence = accepted.locator(".verified .skill-row")
        with accepted.expect_response(
            lambda response: response.url.endswith("/visibility") and response.request.method == "PUT"
        ) as changed:
            evidence.get_by_role("button", name=label, exact=True).click()
        assert changed.value.status == 204
        lead.reload()
        expect(confirmed).to_contain_text("Talab ariza yuborilganda tasdiqlangan")
        link = confirmed.locator(f'a[href="{public_path}"]')
        if published:
            expect(link).to_be_visible()
            link.click()
            lead.wait_for_url(f"**{public_path}")
            expect(lead.get_by_text("Dalil berilgan va amal qiladi", exact=True)).to_be_visible()
            lead.goto(inbox)
        else:
            expect(link).to_have_count(0)
        assert public.goto(APP_URL + public_path).status == (200 if published else 404)
        expect(public.locator(".candidate-workspace")).to_have_count(0)
    print("PASS QA Lead: two candidates, scoped access, private contact, and live publication.", flush=True)


def verify_workspace(candidate: Page) -> None:
    """TC-UX-004: the same earned milestone appears in both presentations."""
    action = dashboard_action(candidate, f"/lab#lab-{REFUNDS_SLUG}", REFUNDS_ACTION)
    workspace = candidate.locator(".candidate-workspace")
    success = "Birinchi laboratoriya hisoboti qabul qilindi"
    expect(workspace).to_contain_text(success)
    assert get_api(candidate, "/me/learning-progress")["achievements"].count("first-accepted-report") == 1
    expect(workspace.get_by_role("link")).to_have_attribute("href", "/passport#verified-skills")
    professional = workspace.get_by_role("button", name="Ish uslubi")
    story = workspace.get_by_role("button", name="Hikoya uslubi")
    expect(professional).to_have_attribute("aria-pressed", "true")
    output = os.environ.get("BOOKING_SCREENSHOTS")
    if output:
        capture(candidate, Path(output), "workspace-professional", ".candidate-workspace")
    story.press("Enter")
    expect(story).to_be_focused()
    expect(story).to_have_attribute("aria-pressed", "true")
    expect(workspace).to_contain_text(success)
    expect(action).to_have_attribute("href", f"/lab#lab-{REFUNDS_SLUG}")
    if output:
        capture(candidate, Path(output), "workspace-story", ".candidate-workspace")
    candidate.reload()
    expect(professional).to_have_attribute("aria-pressed", "true")
    expect(workspace).to_contain_text(success)
    for locale_button, heading in (
        ("RU", "Стенд воспроизведения"),
        ("EN", "Reproduction workstation"),
        ("UZ", "Xatoni qayta hosil qilish stendi"),
    ):
        candidate.get_by_role("button", name=locale_button, exact=True).click()
        expect(workspace.get_by_role("heading", name=heading)).to_be_visible()
    print("PASS UX-004: accepted report unlocks the private station in both presentations.")


def run() -> None:
    actors = json.load(sys.stdin)
    with sync_playwright() as playwright:
        browser = launch_browser(playwright)
        staff = actor_page(browser, actors["staff"])
        reviewer = actor_page(browser, actors["reviewer"])
        accepted = browser.new_page(viewport={"width": 360, "height": 800})
        login(accepted, os.environ["BOOKING_E2E_EMAIL"])
        reports = get_api(accepted, "/me/submissions")
        assert len(reports) == 1 and reports[0]["state"] == "submitted"
        expect(accepted.locator(".candidate-workspace")).to_contain_text("Mustaqil tekshiruvchi")
        locked = get_api(accepted, "/labs")
        assert next(lab for lab in locked if lab["slug"] == REFUNDS_SLUG)["locked"]
        report = reports[0]
        finalize_review(
            staff, reviewer, actors["reviewer_id"], report["id"], report["report"]["title"],
            revision=False,
        )
        verify_workspace(accepted)
        verify_refunds_transition(accepted)

        returned = browser.new_page(viewport={"width": 360, "height": 800})
        email = f"booking-revision-{uuid.uuid4().hex[:12]}@example.invalid"
        report_id, title = submit_booking_report(returned, email)
        finalize_review(staff, reviewer, actors["reviewer_id"], report_id, title, revision=True)
        verify_revision(returned, report_id)
        assert_no_evidence(returned)
        assert "first-accepted-report" not in get_api(returned, "/me/learning-progress")["achievements"]
        verify_qa_lead(browser, accepted, returned, actors)
        browser.close()


if __name__ == "__main__":
    run()
