"""UX-003 / LAB-006: a new candidate completes the first booking report."""

import os
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Browser, Locator, Page, Playwright, expect, sync_playwright

from test_lab_isolation import APP_URL, PASSWORD, verification_link
from visual_snapshots import capture


def launch_browser(playwright: Playwright) -> Browser:
    proxy = os.getenv("E2E_PROXY_URL", "http://gateway:8080")
    return playwright.chromium.launch(
        executable_path=os.getenv("E2E_CHROMIUM_EXECUTABLE"),
        proxy={"server": proxy} if proxy else None,
        args=["--proxy-bypass-list=<-loopback>"] if proxy else [],
    )


def submit_login(page: Page, email: str) -> None:
    page.locator('[name="email"]').fill(email)
    page.locator('[name="password"]').fill(PASSWORD)
    page.locator('form button[type="submit"]').click()


def login(page: Page, email: str) -> None:
    page.goto(f"{APP_URL}/login")
    submit_login(page, email)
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
    assert_primary_visible(page, action, label)
    return action


def assert_primary_visible(page: Page, action: Locator, label: str | None) -> None:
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



def learning_action(page: Page, href: str, label: str, state: str, screenshots: Path | None = None) -> Locator:
    """TC-UX-005: the learning index exposes one action for the current state."""
    page.goto(f"{APP_URL}/learn")
    route = page.locator(".learning-route")
    action = route.locator(".journey-primary")
    expect(action).to_have_count(1)
    expect(action).to_have_attribute("href", href)
    expect(action).to_have_text(label)
    expect(action).to_have_attribute("aria-describedby", "learning-route-reason")
    current = route.locator('[aria-current="step"]')
    expect(current).to_contain_text(state)
    expect(current).to_contain_text("Joriy bosqich")
    expect(page.locator("#wiki-topics")).to_be_visible()
    assert_primary_visible(page, action, label)
    if screenshots:
        capture(page, screenshots, {
            "Darsni boshlash": "learning-start",
            "Darsni davom ettirish": "learning-resume",
            "Izohlarni ko‘rish va hisobotni tuzatish": "learning-revision",
        }[label], ".learning-index")
    return action


def verify_learning_error(page: Page) -> None:
    def unavailable(route):
        route.fulfill(status=503, json={"code": "request_failed"})

    endpoint = "**/api/v1/me/learning-progress"
    page.route(endpoint, unavailable)
    try:
        page.goto(f"{APP_URL}/learn")
        alert = page.locator(".learning-index [role=alert]")
        expect(alert).to_be_visible()
        expect(page.locator(".learning-route")).to_have_count(0)
        expect(page.locator(".wiki-grid a[href='/learn/wiki/requirements']")).to_be_visible()
    finally:
        page.unroute(endpoint, unavailable)
    alert.get_by_role("button").press("Enter")
    expect(page.locator(".learning-route")).to_be_visible()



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


def assert_no_evidence(page: Page) -> None:
    passport = page.evaluate(
        """async () => {
          const response = await fetch('/api/v1/me/passport');
          if (!response.ok) throw new Error(`Passport returned ${response.status}`);
          return response.json();
        }"""
    )
    assert passport["evidence"] == [] and passport["verified"] == []


def verify_guest_mission(page: Page, screenshots: Path | None) -> Locator:
    page.goto(APP_URL)
    assert page.evaluate("fetch('/api/v1/me/passport').then(response => response.status)") == 401
    demo = page.locator("#booking-demo")
    story = demo.get_by_role("button", name="Hikoya", exact=True)
    professional = demo.get_by_role("button", name="Ish vazifasi", exact=True)
    before = demo.locator('[data-case="before"]')
    boundary = demo.locator('[data-case="boundary"]')
    results = demo.locator("[data-case] dd")
    register = demo.locator('a[href="/register"]')
    requests = []

    def capture_write(request):
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            requests.append(request.method)
    page.on("request", capture_write)

    expect(professional).to_have_attribute("aria-pressed", "true")
    expect(register).to_have_count(0)
    if screenshots:
        capture(page, screenshots, "landing-start")
    before.get_by_role("button").press("Space")
    expect(before).to_have_attribute("data-result", "free")
    assert not any(cookie["name"] == "qa_uz_booking_demo" for cookie in page.context.cookies())
    story.press("Enter")
    expect(story).to_be_focused()
    assert story.evaluate("element => getComputedStyle(element).outlineStyle") == "solid"
    expect(story).to_have_attribute("aria-pressed", "true")
    expect(before).to_have_attribute("data-result", "free")
    expect(register).to_have_count(0)

    boundary.get_by_role("button").press("Enter")
    expect(boundary).to_have_attribute("data-result", "paid")
    expect(results).to_have_text(["Bepul", "Bepul", "Bepul", "To‘lov olindi"])
    expect(demo.locator("#booking-next")).to_contain_text("24 soatlik")
    expect(register).to_be_visible()
    if screenshots:
        capture(page, screenshots, "landing-story")

    professional.press("Space")
    expect(professional).to_have_attribute("aria-pressed", "true")
    expect(results).to_have_text(["Bepul", "Bepul", "Bepul", "To‘lov olindi"])
    expect(register).to_have_attribute("href", "/register")
    if screenshots:
        capture(page, screenshots, "landing-demo")
        for button, locale, label, story_label, skill in (
            ("RU", "ru-UZ", "Рабочая задача", "Сюжет", "Анализ требований"),
            ("EN", "en", "Professional", "Story", "Requirements analysis"),
            ("UZ", "uz-Latn-UZ", "Ish vazifasi", "Hikoya", "Talablarni tahlil qilish"),
        ):
            page.get_by_role("button", name=button, exact=True).click()
            expect(page.locator("html")).to_have_attribute("lang", locale)
            expect(page.locator(".home-example")).to_contain_text(skill)
            expect(demo.get_by_role("button", name=label, exact=True)).to_have_attribute(
                "aria-pressed", "true"
            )
            demo.get_by_role("button", name=story_label, exact=True).press("Space")
            expect(before).to_have_attribute("data-result", "free")
            expect(boundary).to_have_attribute("data-result", "paid")
            expect(register).to_have_attribute("href", "/register")
    markers = [cookie["value"] for cookie in page.context.cookies() if cookie["name"] == "qa_uz_booking_demo"]
    assert markers == ["completed"] and not requests
    assert page.evaluate("fetch('/api/v1/me/passport').then(response => response.status)") == 401
    assert not any(cookie["name"] == "qa_uz_session" for cookie in page.context.cookies())
    page.remove_listener("request", capture_write)
    if screenshots:
        tab = page.context.new_page()
        tab.goto(APP_URL)
        expect(tab.locator('#booking-demo a[href="/register"]')).to_be_visible()
        tab.close()
    return register


def register_from_mission(
    page: Page, email: str, register: Locator, screenshots: Path | None
) -> None:
    register.click()
    expect(page.locator("#auth-intro")).to_contain_text("Talablarni tahlil qilish")
    if screenshots:
        expect(page.locator(".consent-check input")).to_be_enabled()
        capture(page, screenshots, "register-mission")
        page.go_back()
        expect(register).to_be_visible()
        register.click()
        expect(page.locator("#auth-intro")).to_contain_text("Talablarni tahlil qilish")
    page.locator('[name="email"]').fill(email)
    page.locator('[name="password"]').fill(PASSWORD)
    page.locator(".consent-check input").check()
    with page.expect_response(lambda response: response.url.endswith("/auth/register")) as registered:
        page.locator('form button[type="submit"]').click()
    assert registered.value.status == 202
    page.locator("form [role=status]").wait_for()
    link = urlsplit(verification_link(email))
    assert link.path == "/verify-email" and link.fragment.startswith("token=")
    # Use the mail's exact path and fragment on the test gateway origin.
    verification_url = f"{APP_URL}{link.path}#{link.fragment}"
    if screenshots:
        page.goto(f"{APP_URL}/verify-email#token=invalid-demo-test-token")
        with page.expect_response(lambda response: response.url.endswith("/auth/verify-email")) as invalid:
            page.get_by_role("button", name="Emailni tasdiqlash", exact=True).click()
        assert invalid.value.status == 400
        expect(page.locator("form [role=alert]")).to_be_visible()
        expect(page.locator('form a[href="/resend-verification"]')).to_be_visible()
        assert not any(cookie["name"] == "qa_uz_session" for cookie in page.context.cookies())
        page.goto(f"{APP_URL}/register")

    page.goto(verification_url)
    expect(page.locator("#auth-intro")).to_contain_text("talablarni tahlil qilish")
    expect(page.get_by_role("button", name="Emailni tasdiqlash", exact=True)).to_be_visible()
    page.goto(f"{APP_URL}/login")
    with page.expect_response(lambda response: response.url.endswith("/auth/login")) as unconfirmed:
        submit_login(page, email)
    assert unconfirmed.value.status == 401
    assert not any(cookie["name"] == "qa_uz_session" for cookie in page.context.cookies())

    page.goto(verification_url)
    with page.expect_response(lambda response: response.url.endswith("/auth/verify-email")) as verified:
        page.get_by_role("button", name="Emailni tasdiqlash", exact=True).click()
    assert verified.value.status == 200
    expect(page.locator("form [role=status]")).to_have_text("Email tasdiqlandi.")
    page.locator('form a[href="/login"]').click()
    expect(page.locator("#auth-intro")).to_contain_text("Talablarni tahlil qilish")
    submit_login(page, email)
    page.wait_for_url("**/dashboard")
    assert_no_evidence(page)
    print("PASS guest demo, Mailpit link, explicit email confirmation, sign-in, and empty passport.", flush=True)


def complete_requirements_module(page: Page, email: str, screenshots: Path | None) -> None:
    """TC-LRN-003 [LRN-001/002/003]: transfer a practice result to the Booking journey."""
    module = page.locator("[data-module-stage]")
    submit = page.get_by_test_id("requirements-submit")
    advance = page.get_by_test_id("requirements-continue")
    feedback = page.get_by_test_id("requirements-feedback")
    expect(module).to_have_attribute("data-module-stage", "lesson")
    if screenshots:
        capture(page, screenshots, "requirements-lesson", ".requirements-layout")
    submit.press("Enter")
    expect(module).to_have_attribute("data-module-stage", "retrieval")
    expect(page.locator("#requirements-module-title")).to_be_focused()
    page.locator('input[value="actor"]').check()
    submit.press("Enter")
    expect(advance).to_be_visible()
    advance.press("Enter")
    expect(module).to_have_attribute("data-module-stage", "trainer")
    page.locator('input[value="screen"]').check()
    submit.press("Enter")
    expect(feedback).to_contain_text("muddat")
    expect(advance).to_have_count(0)
    if screenshots:
        capture(page, screenshots, "requirements-feedback", ".requirements-layout")
        for label, locale, prompt in (
            ("RU", "ru-UZ", "Какой вопрос"),
            ("EN", "en", "Which question"),
            ("UZ", "uz-Latn-UZ", "Qaysi savol"),
        ):
            page.get_by_role("button", name=label, exact=True).click()
            expect(page.locator("html")).to_have_attribute("lang", locale)
            expect(module).to_have_attribute("data-module-stage", "trainer")
            expect(page.locator(".requirements-panel legend")).to_contain_text(prompt)
        page.reload()
        expect(module).to_have_attribute("data-module-stage", "trainer")
        learning_action(
            page, "/learn/wiki/requirements", "Darsni davom ettirish",
            "Talablar va aniqlashtiruvchi savollar", screenshots,
        ).press("Enter")
        page.wait_for_url("**/learn/wiki/requirements")
        expect(module).to_have_attribute("data-module-stage", "trainer")
        capture(page, screenshots, "requirements-resume", ".requirements-layout")
        assert "joy bron boshlanishidan 10 daqiqa" not in page.content()
        assert not page.evaluate(
            """async () => {
              const scripts = Array.from(document.scripts).filter(
                script => script.src && new URL(script.src).origin === location.origin
              );
              const chunks = await Promise.all(scripts.map(
                async ({src}) => (await fetch(src)).text()
              ));
              return chunks.some(chunk => chunk.includes("joy bron boshlanishidan 10 daqiqa"));
            }"""
        )
        original = page.viewport_size
        page.set_viewport_size({"width": 720, "height": 450})
        assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
        expect(submit).to_be_visible()
        if original:
            page.set_viewport_size(original)
    equivalent = page.locator('input[value="boundary"]')
    equivalent.check()
    if screenshots:
        def interrupt_answer(route):
            if route.request.method == "POST":
                route.abort()
            else:
                route.continue_()

        page.route("**/learn/wiki/requirements", interrupt_answer)
        try:
            submit.press("Enter")
            expect(module.get_by_role("alert")).to_contain_text("Ulanish uzildi")
            expect(equivalent).to_be_checked()
        finally:
            page.unroute("**/learn/wiki/requirements", interrupt_answer)
    submit.press("Enter")
    expect(advance).to_be_visible()
    advance.press("Enter")
    expect(module).to_have_attribute("data-module-stage", "practice")
    submit.press("Enter")
    expect(feedback).to_contain_text("10 daqiqa")
    advance.press("Enter")
    expect(module).to_have_attribute("data-module-stage", "ready")
    assert_no_evidence(page)
    complete_button = page.get_by_role("button", name="Darsni tugallangan deb belgilash", exact=True)
    if screenshots:
        def limit_completion(route):
            if route.request.method == "POST":
                route.fulfill(status=429, json={"code": "rate_limited"}, headers={"Retry-After": "2"})
            else:
                route.continue_()

        page.route("**/api/v1/me/learning-progress", limit_completion)
        try:
            complete_button.click()
            expect(module.get_by_role("alert")).to_contain_text("So‘rovlar juda ko‘p")
            expect(complete_button).to_be_disabled()
        finally:
            page.unroute("**/api/v1/me/learning-progress", limit_completion)
        expect(complete_button).to_be_enabled()
    with page.expect_response(
        lambda response: response.request.method == "POST"
        and response.url.endswith("/me/learning-progress")
    ) as completed:
        complete_button.click()
    assert completed.value.ok
    payload = completed.value.json()
    assert payload["lessons"].count("requirements") == 1
    expect(module.locator('a[href="/lab/booking"]')).to_be_visible()
    if screenshots:
        capture(page, screenshots, "requirements-transfer", ".requirements-layout")
        browser = page.context.browser
        assert browser is not None
        fresh_context = browser.new_context()
        try:
            fresh = fresh_context.new_page()
            login(fresh, email)
            learning_action(
                fresh, "/lab/booking", "Bronlash vazifasini ochish", "Bronlash laboratoriyasi va hisobot",
            )
            fresh.goto(f"{APP_URL}/learn/wiki/requirements")
            expect(fresh.locator("[data-module-stage]")).to_have_attribute("data-module-stage", "lesson")
            saved = fresh.evaluate("fetch('/api/v1/me/learning-progress').then(response => response.json())")
            assert saved["lessons"].count("requirements") == 1
        finally:
            fresh_context.close()
    assert_no_evidence(page)


def submit_booking_report(
    page: Page, email: str, screenshots: Path | None = None
) -> tuple[str, str]:
    register_from_mission(page, email, verify_guest_mission(page, screenshots), screenshots)

    dashboard_action(page, "/learn/wiki/requirements", "Darsni boshlash")
    reason = page.locator("#first-practice-reason")
    expect(reason).to_contain_text("48 soatlik")
    expect(reason).to_contain_text("24 soatlik")
    if screenshots:
        verify_navigation(page)
        dashboard_action(page, "/learn/wiki/requirements")
        verify_locales(page)
        expect(page.get_by_text("Hali ball olinmagan.", exact=True)).to_be_visible()
        expect(page.get_by_role("link", name="Bronlash · Pulni qaytarish", exact=True)).to_be_visible()
        expect(page.locator(".candidate-workspace")).to_contain_text("Mustaqil tekshiruvchi")
        capture(page, screenshots, "dashboard-first")
        page.goto(f"{APP_URL}/passport#verified-skills")
        verified = page.get_by_role("region", name="Mustaqil tekshiruv bilan tasdiqlangan")
        expect(verified).to_be_focused()
        expect(verified.locator(".passport-evidence")).to_have_count(0)
        expect(verified.locator('a[href="/lab/booking"]')).to_be_visible()
        capture(page, screenshots, "passport-empty", ".passport-page")
        page.context.clear_cookies(name="qa_uz_booking_demo")
        dashboard_action(page, "/learn/wiki/requirements", "Darsni boshlash")
        expect(reason).not_to_contain_text("48 soatlik")
        # Return through the completed exercise in the same signed-in browser.
        page.goto(APP_URL)
        demo = page.locator("#booking-demo")
        demo.locator('[data-case="boundary"]').get_by_role("button").click()
        expect(demo.locator('[data-case="boundary"]')).to_have_attribute("data-result", "paid")
        expect(demo.locator('a[href="/dashboard"]')).to_have_count(0)
        demo.locator('[data-case="before"]').get_by_role("button").click()
        expect(demo.locator('[data-case="before"]')).to_have_attribute("data-result", "free")
        page.locator('#booking-demo a[href="/dashboard"]').click()
        dashboard_action(page, "/learn/wiki/requirements", "Darsni boshlash")
        expect(reason).to_contain_text("48 soatlik")
    if screenshots:
        verify_learning_error(page)
    start = learning_action(
        page, "/learn/wiki/requirements", "Darsni boshlash",
        "Talablar va aniqlashtiruvchi savollar", screenshots,
    )
    if screenshots:
        for button, title in (
            ("RU", "Ваш учебный маршрут"), ("EN", "Your learning route"), ("UZ", "O‘quv yo‘lingiz"),
        ):
            page.get_by_role("button", name=button, exact=True).click()
            expect(page.get_by_role("region", name=title)).to_be_visible()
            expect(start).to_have_attribute("href", "/learn/wiki/requirements")
    with page.expect_response(
        lambda response: response.request.method == "POST"
        and response.url.endswith("/learn/wiki/requirements")
    ) as lesson_visit:
        start.press("Enter")
    assert lesson_visit.value.ok
    page.wait_for_url("**/learn/wiki/requirements")
    breadcrumbs = page.get_by_role("navigation", name="Sahifa yo‘li")
    expect(breadcrumbs.get_by_role("link", name="Ta’lim")).to_have_attribute("href", "/learn")
    expect(breadcrumbs.locator('[aria-current="page"]')).to_have_text(
        page.get_by_role("heading", level=1).inner_text()
    )
    resume = dashboard_action(page, "/learn/wiki/requirements", "Darsni davom ettirish")
    expect(reason).not_to_contain_text("48 soatlik")
    resume.click()
    page.wait_for_url("**/learn/wiki/requirements")
    complete_requirements_module(page, email, screenshots)
    dashboard_action(page, "/lab/booking", "Bronlash vazifasini ochish")
    learning_action(
        page, "/lab/booking", "Bronlash vazifasini ochish", "Bronlash laboratoriyasi va hisobot",
    ).click()
    page.wait_for_url("**/lab/booking")
    run_check = page.get_by_test_id("booking-run")
    rule = page.locator('section[aria-labelledby="booking-brief"]')
    expect(rule).to_contain_text("24 soat")
    expect(rule).not_to_contain_text("48 soat")
    expect(page.locator('input[name="booking-hours"]')).to_have_count(3)
    assert page.locator('input[name="booking-hours"]').evaluate_all(
        "(inputs) => inputs.map(input => input.value)"
    ) == ["23", "24", "25"]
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
        result = page.get_by_test_id(f"booking-result-{hours}")
        expect(result).to_be_visible()
        expect(result.locator("dd").first).to_have_text(
            "Bekor qilish rad etildi" if hours == 23 else "Bandlov bekor qilindi"
        )
    assert len(page.context.pages) == 1
    mismatch = page.locator(".workbench-results li[data-mismatch=true]")
    expect(mismatch).to_have_count(1)
    expected, actual = mismatch.locator("dd").all_text_contents()
    assert expected != actual
    mismatch.get_by_role("button").click()
    form = page.locator("form.s4-form")
    expect(form.locator('[name="title"]')).to_be_focused()
    expect(form.locator('[name="expected"]')).to_have_value(expected)
    expect(form.locator('[name="actual"]')).to_have_value(actual)
    # I18N-005: native select options must fit inside their report label.
    page.set_viewport_size({"width": 320, "height": 800})
    details = form.locator(".report-metadata summary")
    details.click()
    requirement = form.locator('select[name="requirement"]')
    expect(requirement).to_be_visible()
    assert requirement.evaluate("""select => {
        const option = select.selectedOptions[0];
        const original = option.textContent;
        try {
            option.textContent = original + " " + "Qo‘shimcha izoh ".repeat(8);
            const label = select.closest("label");
            return select.getBoundingClientRect().width <= label.clientWidth
                && label.scrollWidth <= label.clientWidth + 1;
        } finally {
            option.textContent = original;
        }
    }""")
    details.click()
    page.set_viewport_size({"width": 360, "height": 800})
    form.locator('[name="impact"]').fill("Mijoz bandlovni bekor qilish qoidasiga tayana olmaydi.")
    with page.expect_response(lambda response: "/lab-sessions/" in response.url and response.url.endswith("/submissions")) as saved:
        form.get_by_role("button", name="Qoralamani saqlash", exact=True).click()
    assert saved.value.status == 201
    report_id = saved.value.json()["id"]
    title = saved.value.json()["report"]["title"]

    dashboard_action(page, "/lab/booking#submissions-heading", "Qoralamaga qaytish")
    expect(reason).not_to_contain_text("48 soatlik")
    if screenshots:
        capture(page, screenshots, "dashboard-draft", 'section[aria-labelledby="first-practice-title"]')
    learning_action(
        page, "/lab/booking#submissions-heading", "Qoralamaga qaytish", "Bronlash laboratoriyasi va hisobot",
    ).click()
    page.wait_for_url("**/lab/booking#submissions-heading")
    draft = page.locator("article").filter(has=page.get_by_role("heading", name=title, exact=True))
    expect(draft).to_be_visible()
    with page.expect_response(lambda response: response.url.endswith(f"/{report_id}/submit")) as sent:
        draft.get_by_role("button", name="Tekshiruvga yuborish", exact=True).click()
    assert sent.value.ok and sent.value.json()["state"] == "submitted"
    dashboard_action(page, "/lab/booking#submissions-heading", "Hisobot holatini ko‘rish")
    learning_action(
        page, "/lab/booking#submissions-heading", "Hisobot holatini ko‘rish", "Mustaqil tekshiruv",
    )
    assert_no_evidence(page)
    print("PASS 24-hour lab report submitted with no verified evidence.", flush=True)
    return report_id, title


def verify_zoom_reflow(browser: Browser) -> None:
    # A 1440px desktop at 200% zoom exposes 720 CSS px at device scale 2.
    context = browser.new_context(
        viewport={"width": 720, "height": 450}, device_scale_factor=2, reduced_motion="reduce"
    )
    page = context.new_page()
    page.goto(APP_URL)
    assert page.evaluate("innerWidth === 720 && devicePixelRatio === 2")
    demo = page.locator("#booking-demo")
    demo.get_by_role("button", name="Hikoya", exact=True).press("Space")
    for case in demo.locator("[data-case]").all():
        case.get_by_role("button").press("Enter")
        expect(case.locator("dl")).to_be_visible()
    cta = demo.locator('a[href="/register"]')
    cta.press("Tab")
    expect(cta).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert demo.evaluate(
        "element => parseFloat(getComputedStyle(element).animationDuration)"
    ) <= 0.01
    context.close()
    print("PASS reflow at 200% scale, keyboard, and reduced motion.", flush=True)


def run() -> None:
    email = os.getenv("BOOKING_E2E_EMAIL") or f"booking-workbench-{uuid.uuid4().hex[:12]}@example.invalid"
    with sync_playwright() as playwright:
        browser = launch_browser(playwright)
        context = browser.new_context(viewport={"width": 360, "height": 800}, reduced_motion="reduce")
        page = context.new_page()
        output = os.getenv("BOOKING_SCREENSHOTS")
        verify_zoom_reflow(browser)
        submit_booking_report(page, email, Path(output) if output else None)
        print("Booking journey passed from landing to a submitted report.", flush=True)
        browser.close()


if __name__ == "__main__":
    run()
