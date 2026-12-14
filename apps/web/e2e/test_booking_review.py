"""ASM-003 / EVD-001 / EVD-005 / JOB-004: Review and employer decision acceptance."""

import json
import os
import sys
import uuid
from pathlib import Path

from playwright.sync_api import Browser, Page, expect, sync_playwright

from test_booking_journey import assert_no_evidence, dashboard_action, launch_browser, learning_action, login, submit_booking_report
from test_lab_isolation import APP_URL
from visual_snapshots import capture

REVIEW_FEEDBACK = "Tekshiruv dalilida amaldagi natijani aniqroq yozing."
REVISED_ACTUAL = "Stend bandlovni bekor qilish uchun qoidaga zid natija ko‘rsatdi."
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
    staff: Page, reviewer: Page, reviewer_id: str, report_id: str, title: str, *,
    revision: bool, criterion: str = "expected_actual", feedback: str = REVIEW_FEEDBACK,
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
        feedback if revision else "Tekshiruv natijasi va server izi bir-biriga mos."
    )
    review.get_by_label("Kerakli yigʻilmada takrorlanishni tasdiqlayman").check()
    if revision:
        review.locator('[name="verdict"]').select_option("revision")
        review.locator('[name="revision_criterion"]').select_option(criterion)
    with reviewer.expect_response(
        lambda response: response.url.endswith("/finalize") and response.request.method == "POST"
    ) as finalized:
        review.get_by_role("button", name="Qarorni saqlash", exact=True).click()
    assert finalized.value.status == 204


def revision_snapshot(candidate: Page, state: str) -> None:
    output = os.environ.get("REVISION_SCREENSHOTS")
    if output:
        # Freeze only the date and seeded case copy for reproducible visual comparisons.
        hide_history = ".report-history { display: none; }" if state.startswith("revision-") else ""
        style = candidate.add_style_tag(content=hide_history + """
            #submissions-heading ~ article time { visibility: hidden; }
            .report-history-versions time {
                display: inline-block;
                inline-size: 8.5rem;
                white-space: nowrap;
            }
            #submissions-heading ~ article h3:first-child,
            #submissions-heading ~ article .s4-form :is(
                [name="title"], [name="requirement"], [name="steps"], [name="expected"], [name="actual"]
            ) { color: transparent; }
            #submissions-heading ~ article .s4-form label:first-of-type + label + p { visibility: hidden; }
            .report-history [data-history-field]:is(
                [data-history-field="title"], [data-history-field="steps"],
                [data-history-field="expected"], [data-history-field="actual"]
            ) dd { color: transparent; }
        """)
        capture(candidate, Path(output), state, '#submissions-heading ~ article')
        style.evaluate("node => node.remove()")


def open_report_history(candidate: Page, result: str):
    history = candidate.locator(".report-history")
    summary = history.locator("summary")
    expect(summary).to_have_text("Versiyalar tarixi")
    summary.press("Enter")
    revised = history.get_by_role("listitem").filter(has=candidate.get_by_role("button", name="Versiya 2", exact=True))
    expect(revised).to_contain_text(result)
    previous = history.get_by_role("listitem").filter(has=candidate.get_by_role("button", name="Versiya 1", exact=True))
    expect(previous).to_contain_text("Tuzatish uchun qaytarildi")
    return history


def verify_revision(candidate: Page, report_id: str) -> None:
    dashboard_action(
        candidate, "/lab/booking#submissions-heading", "Izohlarni ko‘rish va hisobotni tuzatish"
    )
    output = os.environ.get("BOOKING_SCREENSHOTS")
    learning_action(
        candidate, "/lab/booking#submissions-heading", "Izohlarni ko‘rish va hisobotni tuzatish",
        "Mustaqil tekshiruv", Path(output) if output else None,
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
    guidance = candidate.get_by_role("region", name="Asosiy tuzatish", exact=True)
    expect(guidance).to_contain_text("1-versiya tekshirildi")
    expect(guidance).to_contain_text("Kutilgan va haqiqiy natijalar")
    assert report["revision_guidance"] == {
        "criterion": "expected_actual", "reviewed_version": 1, "notes": REVIEW_FEEDBACK,
    }
    revision_snapshot(candidate, "revision-returned")

    candidate.get_by_role("button", name="Hisobotni tuzatish", exact=True).click()
    expect(notes).to_be_visible()
    expected = candidate.locator('form.s4-form [name="expected"]')
    expect(expected).to_be_focused()
    expect(expected).to_have_attribute("aria-describedby", f"revision-guidance-{report_id}")
    revision_snapshot(candidate, "revision-editing")
    candidate.locator('form.s4-form [name="actual"]').fill(REVISED_ACTUAL)
    with candidate.expect_response(
        lambda response: response.url.endswith(f"/submissions/{report_id}")
        and response.request.method == "PATCH"
    ) as saved:
        candidate.get_by_role("button", name="Qoralamani saqlash", exact=True).click()
    assert saved.value.ok
    revised = saved.value.json()
    assert revised["version"] == report["version"] + 1
    assert revised["next_attempt_at"] == report["next_attempt_at"]
    assert revised["report"]["actual"] == REVISED_ACTUAL
    assert revised["revision_guidance"] == report["revision_guidance"]
    assert revised["revision_feedback"] == REVIEW_FEEDBACK
    assert revised["result"] is None

    dashboard_action(
        candidate, "/lab/booking#submissions-heading", "Tuzatilgan hisobotni ochish"
    ).click()
    expect(notes).to_be_visible()
    expect(submit).to_be_disabled()
    expect(guidance).to_contain_text("1-versiya tekshirildi")
    revision_snapshot(candidate, "revision-saved")
    revision_snapshot(candidate, "history-closed")
    history = open_report_history(candidate, "Qoralama saqlandi")
    revision_snapshot(candidate, "history-list")
    version_button = history.get_by_role("button", name="Versiya 1", exact=True)
    version_button.press("Enter")
    previous = history.get_by_role("region", name="Versiya 1 · Faqat o‘qish uchun")
    expect(previous.get_by_role("heading")).to_be_focused()
    expect(previous.get_by_text(REVIEW_FEEDBACK, exact=True)).to_be_visible()
    expect(previous.locator('[data-history-field="actual"] dd')).to_have_text(report["report"]["actual"])
    revision_snapshot(candidate, "history-selected")
    previous.get_by_role("button", name="Saqlangan versiyani yopish").press("Enter")
    expect(version_button).to_be_focused()
    history.get_by_role("button", name="Joriy hisobotga qaytish").press("Enter")
    expect(history.locator("summary")).to_be_focused()

    candidate.get_by_role("button", name="Hisobotni tuzatish", exact=True).click()
    actual = candidate.locator('form.s4-form [name="actual"]')
    expect(actual).to_have_value(REVISED_ACTUAL)
    actual.fill("Hali saqlanmagan tahrir.")
    history.locator("summary").press("Enter")
    history.get_by_role("button", name="Versiya 1", exact=True).press("Enter")
    expect(previous).to_be_visible()
    history.get_by_role("button", name="Joriy hisobotga qaytish").press("Enter")
    expect(actual).to_have_value("Hali saqlanmagan tahrir.")
    for button, caption, reviewed, history_label in (
        ("RU", "Главная правка", "Проверена версия 1", "История версий"),
        ("EN", "Priority revision", "Reviewed version 1", "Version history"),
        ("UZ", "Asosiy tuzatish", "1-versiya tekshirildi", "Versiyalar tarixi"),
    ):
        candidate.get_by_role("button", name=button, exact=True).click()
        localized = candidate.get_by_role("region", name=caption, exact=True)
        expect(localized).to_contain_text(reviewed)
        expect(localized).to_contain_text(REVIEW_FEEDBACK)
        expect(history.locator("summary")).to_have_text(history_label)
    candidate.set_viewport_size({"width": 720, "height": 450})
    assert candidate.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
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
    names = cards.get_by_role("heading", level=3)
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
    comparison = lead.get_by_role(
        "region", name=f'Arizalarni taqqoslash · {actors["job_title"]}', exact=True
    )
    choices = comparison.locator("button[aria-pressed]")
    expect(choices).to_have_count(2)
    choices.first.press("Enter")
    expect(choices.first).to_have_attribute("aria-pressed", "true")
    choices.last.press("Enter")
    expect(comparison.locator('[data-coverage="confirmed"]')).to_have_count(1)
    expect(comparison.locator('[data-coverage="missing"]')).to_have_count(1)
    expect(comparison.get_by_text("Ochiq tekshiruv mavjud emas", exact=True)).to_be_visible()
    expect(comparison.locator('a[href^="mailto:"]')).to_have_count(0)
    lead.set_viewport_size({"width": 320, "height": 800})
    assert lead.evaluate(
        "document.documentElement.scrollWidth === document.documentElement.clientWidth"
    )
    choices.last.press("Enter")
    expect(comparison.locator('[data-coverage="confirmed"]')).to_have_count(0)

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
        learning_action(
            accepted, "/passport#verified-skills", "Ko‘nikmalar pasportini ochish", "Ko‘nikmalar pasporti",
        ).press("Enter")
        accepted.wait_for_url("**/passport#verified-skills")
        expect(accepted.locator("#verified-skills .skill-row")).to_have_count(1)
        print("PASS UX-005: accepted report leads from learning to the passport.", flush=True)
        verify_refunds_transition(accepted)

        returned = browser.new_page(viewport={"width": 360, "height": 800})
        email = os.environ.get("BOOKING_REVISION_E2E_EMAIL") or (
            f"booking-revision-{uuid.uuid4().hex[:12]}@example.invalid"
        )
        report_id, title = submit_booking_report(returned, email)
        finalize_review(staff, reviewer, actors["reviewer_id"], report_id, title, revision=True)
        verify_revision(returned, report_id)
        assert_no_evidence(returned)
        assert "first-accepted-report" not in get_api(returned, "/me/learning-progress")["achievements"]
        verify_qa_lead(browser, accepted, returned, actors)
        browser.close()


def evidence_snapshot(
    page: Page, output: str, state: str, selector: str = "#verified-skills article.skill-row"
) -> None:
    # The hidden issue and expiry dates must still reserve a stable inline width.
    style = page.add_style_tag(content=f"""
        {selector} time {{ visibility: hidden; }}
        {selector} time {{ display: inline-block; inline-size: 5.5rem; white-space: nowrap; }}
    """)
    try:
        capture(page, Path(output), state, selector)
    finally:
        style.evaluate("element => element.remove()")


def verify_evidence_source(page: Page, browser: Browser, requests: list[str]) -> None:
    passport = get_api(page, "/me/passport")
    assert len(passport["evidence"]) == 1
    evidence = passport["evidence"][0]
    assert evidence["source_available"] and requests == []
    card = page.locator("#verified-skills article.skill-row")
    source = card.locator(".evidence-source")
    output = os.environ.get("EVIDENCE_SOURCE_SCREENSHOTS")
    expect(card.locator(".passport-publication [role=status]")).to_contain_text("Havola yopiq")
    if output:
        evidence_snapshot(page, output, "passport-private")
    source.locator("summary").press("Enter")
    expect(source).to_contain_text("Hisobot versiyasi")
    expect(source.locator("dd").nth(2)).to_have_text("2")
    endpoint = f"/me/evidence/{evidence['id']}/source"
    data = get_api(page, endpoint)
    assert set(data) == {"mission", "template_version", "report_version", "reviewed_at", "rubric_version"}
    assert data["mission"] == "booking-lab" and data["report_version"] == 2
    if output:
        evidence_snapshot(page, output, "evidence-source-open")
    source.locator("summary").press("Enter")
    expect(source.locator("dl")).to_have_count(0)
    url_pattern = f"**/api/v1{endpoint}"

    def unavailable(route):
        route.fulfill(status=404, json={"code": "not_found"})

    page.route(url_pattern, unavailable)
    try:
        source.locator("summary").press("Enter")
        expect(source.get_by_role("status")).to_have_text("Tasdiq asosi haqidagi ma’lumotlar mavjud emas.")
        if output:
            evidence_snapshot(page, output, "evidence-source-unavailable")
    finally:
        page.unroute(url_pattern, unavailable)
    source.locator("summary").press("Enter")

    public_path = f"/verify/{evidence['id']}"
    public = browser.new_page()
    assert public.goto(APP_URL + public_path).status == 404
    open_link = card.get_by_role("button", name="Tekshiruv havolasini ochish", exact=True)
    expect(open_link).to_have_accessible_description("Havola yopiq · ochiq tekshiruv mavjud emas")
    publication_endpoint = "**/api/v1/me/evidence/*/visibility"

    def fail_publication(route):
        route.fulfill(status=503, json={"code": "request_failed"})

    page.route(publication_endpoint, fail_publication)
    try:
        open_link.press("Enter")
        expect(card.get_by_role("alert")).to_contain_text("Havola sozlamasi saqlanmadi")
        expect(card.locator(f'a[href="{public_path}"]')).to_have_count(0)
    finally:
        page.unroute(publication_endpoint, fail_publication)
    with page.expect_response(lambda response: response.url.endswith("/visibility")) as published:
        open_link.press("Enter")
    assert published.value.ok
    expect(card.locator(".passport-publication [role=status]")).to_contain_text("Havola ochiq")
    close_link = card.get_by_role("button", name="Tekshiruv havolasini yopish", exact=True)
    expect(close_link).to_be_focused()
    expect(close_link).to_have_accessible_description("Havola ochiq · havolasi bor har kim tekshira oladi")
    if output:
        evidence_snapshot(page, output, "passport-published")
    page.get_by_role("button", name="E’lon qilingan amaldagi tasdiqlar", exact=True).press("Enter")
    expect(card).to_be_visible()
    expect(card.locator(".evidence-source")).to_have_count(0)
    expect(page.locator(".passport-section")).to_have_count(1)
    expect(card.locator(".s4-hash")).to_have_count(0)
    expect(card.locator(f'a[href="{public_path}"]')).to_be_visible()
    assert public.goto(APP_URL + public_path).status == 200
    expect(public.locator(".evidence-source")).to_have_count(0)
    assert public.evaluate("(path) => fetch('/api/v1' + path).then(response => response.status)", endpoint) == 401
    verify = get_api(public, public_path)
    assert "source_available" not in verify and "report_version" not in verify
    if output:
        evidence_snapshot(public, output, "passport-public", "main article.passport-section")
    page.get_by_role("button", name="Mening pasportim", exact=True).press("Enter")
    with page.expect_response(lambda response: response.url.endswith("/visibility")) as hidden:
        card.get_by_role("button", name="Tekshiruv havolasini yopish", exact=True).press("Enter")
    assert hidden.value.ok
    expect(card.locator(".passport-publication [role=status]")).to_contain_text("Havola yopiq")
    expect(card.locator(f'a[href="{public_path}"]')).to_have_count(0)
    assert public.goto(APP_URL + public_path).status == 404
    public.close()
    print("PASS UX-006: evidence publication, retry, owner-only source and public 404.", flush=True)
    for button, label in (
        ("RU", "За какую работу выдано"),
        ("EN", "What earned this confirmation?"),
        ("UZ", "Tasdiq qaysi ish uchun berilgan?"),
    ):
        page.get_by_role("button", name=button, exact=True).click()
        expect(source.locator("summary")).to_have_text(label)
    print("PASS EVD-008: version two is the private source of Booking evidence.", flush=True)


def complete_revision() -> None:
    actors = json.load(sys.stdin)
    with sync_playwright() as playwright:
        browser = launch_browser(playwright)
        page = browser.new_page(viewport={"width": 320, "height": 800}, reduced_motion="reduce")
        login(page, os.environ["BOOKING_REVISION_E2E_EMAIL"])
        reports = get_api(page, "/me/submissions")
        assert len(reports) == 1
        report = reports[0]
        assert report["state"] == "needs_revision" and report["version"] == 2
        assert report["report"]["actual"] == REVISED_ACTUAL and report["next_attempt_at"] is None
        assert_no_evidence(page)
        page.goto(f"{APP_URL}/lab/booking#submissions-heading")
        with page.expect_response(lambda response: response.url.endswith(f"/{report['id']}/submit")) as sent:
            page.get_by_role("button", name="Tekshiruvga yuborish", exact=True).press("Enter")
        assert sent.value.ok
        assert sent.value.json()["id"] == report["id"]
        assert sent.value.json()["state"] == "submitted"
        assert sent.value.json()["version"] == 2
        assert sent.value.json()["revision_guidance"] is None
        assert_no_evidence(page)

        staff = actor_page(browser, actors["staff"])
        reviewer = actor_page(browser, actors["reviewer"])
        finalize_review(
            staff, reviewer, actors["reviewer_id"], report["id"], report["report"]["title"],
            revision=False,
        )
        page.reload()
        history = open_report_history(page, "Tekshiruvdan oʻtdi")
        history.get_by_role("button", name="Versiya 1", exact=True).press("Enter")
        expect(history.get_by_role("region", name="Versiya 1 · Faqat o‘qish uchun")).to_contain_text(REVIEW_FEEDBACK)
        history.get_by_role("button", name="Joriy hisobotga qaytish").press("Enter")
        print("PASS ASM-010: the original return and final decision remain on their own versions.", flush=True)
        source_requests: list[str] = []
        page.on("request", lambda request: source_requests.append(request.url)
                if "/me/evidence/" in request.url and request.url.endswith("/source") else None)
        page.locator('.review-links a[href="/passport#verified-skills"]').press("Enter")
        page.wait_for_url("**/passport#verified-skills")
        expect(page.locator("#verified-skills .skill-row")).to_have_count(1)
        assert [skill["slug"] for skill in get_api(page, "/me/passport")["verified"]] == [
            "requirements-analysis"
        ]
        verify_evidence_source(page, browser, source_requests)
        print("PASS ASM-009: same Booking report resubmitted and independently verified.", flush=True)
        browser.close()


if __name__ == "__main__":
    if sys.argv[1:] == ["--complete-revision"]:
        complete_revision()
    else:
        run()
