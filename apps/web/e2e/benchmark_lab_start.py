import argparse
import asyncio
import json
import math
import statistics
import time
from pathlib import Path

from playwright.async_api import Browser, async_playwright

APP = "http://app.localhost"
LAB = "http://lab.localhost/"


async def run_one(browser: Browser, session: str, ready: asyncio.Barrier | None = None):
    context = await browser.new_context()
    try:
        await context.add_cookies(
            [
                {
                    "name": "qa_uz_session",
                    "value": session,
                    "url": APP,
                    "httpOnly": True,
                    "sameSite": "Lax",
                }
            ]
        )
        page = await context.new_page()
        await page.goto(APP + "/lab")
        start = page.get_by_test_id("lab-start")
        await start.wait_for()
        if ready is not None:
            await ready.wait()
        begin = time.perf_counter()
        await start.click()
        launch = page.get_by_test_id("lab-open")
        await launch.wait_for()
        provisioned = time.perf_counter()
        async with page.expect_popup() as popup:
            await launch.click()
        lab = await popup.value
        await lab.wait_for_url(LAB)
        await lab.locator(".grid article").first.wait_for(state="visible")
        end = time.perf_counter()
        assert await lab.locator(".grid article").count() == 4
        assert await lab.locator('input[name="max"]').is_enabled()
        return ((provisioned - begin) * 1000, (end - begin) * 1000)
    finally:
        await context.close()


async def main(sessions: list[str], chromium: str | None) -> None:
    if len(sessions) < 22 or len(set(sessions)) != len(sessions):
        raise ValueError("Provide at least 22 distinct local demo session cookies.")

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            executable_path=chromium,
            headless=True,
            args=[
                "--no-sandbox",
                "--no-proxy-server",
                "--disable-background-networking",
            ],
        )
        await run_one(browser, sessions[0])
        await run_one(browser, sessions[1])
        values = []
        for group_start in range(2, 22, 5):
            ready = asyncio.Barrier(5)
            values.extend(
                await asyncio.wait_for(
                    asyncio.gather(
                        *(
                            run_one(browser, session, ready)
                            for session in sessions[group_start : group_start + 5]
                        )
                    ),
                    timeout=60,
                )
            )
        for index, label in enumerate(
            ("platform start to launch control", "platform start to catalog ready")
        ):
            samples = sorted(value[index] for value in values)
            p95 = samples[math.ceil(len(samples) * 0.95) - 1]
            print(
                f"{label}: n={len(samples)}, median={statistics.median(samples):.1f} ms, p95={p95:.1f} ms, max={max(samples):.1f} ms"
            )
            if index == 1:
                assert p95 <= 10000
        await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Measure Shop Lab launch on a localhost test stack."
    )
    parser.add_argument(
        "sessions_file",
        type=Path,
        help="Private JSON array of local demo session cookies.",
    )
    parser.add_argument(
        "--chromium", help="Optional path to a matching Chromium executable."
    )
    options = parser.parse_args()
    asyncio.run(
        main(
            json.loads(options.sessions_file.read_text(encoding="utf-8")),
            options.chromium,
        )
    )
