"""Capture and compare journey screenshots (UX-003, ASM-009, LAB-012)."""

import argparse
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import Page, expect

VIEWPORTS = {"phone": (320, 800), "desktop": (1440, 900)}
STATES = (
    "landing-start", "landing-demo", "landing-story", "register-mission",
    "booking-task", "dashboard-draft", "dashboard-first",
    "requirements-lesson", "requirements-feedback", "requirements-resume", "requirements-transfer",
    "workspace-professional", "workspace-story", "passport-empty",
    "learning-start", "learning-resume", "learning-revision",
)
CHANNEL_TOLERANCE = 24
CHANGED_PIXEL_LIMIT = 0.003
CLASSIC_SCROLLBAR_WIDTH = 15


def assert_no_horizontal_overflow(
    page: Page, state: str, device: str, width: int, height: int
) -> None:
    """Model the content width left by a classic non-overlay scrollbar."""
    available_width = width - CLASSIC_SCROLLBAR_WIDTH
    page.set_viewport_size({"width": available_width, "height": height})
    try:
        page.wait_for_function(
            "(expected) => innerWidth === expected", arg=available_width
        )
        page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        content_width, viewport_width = page.evaluate(
            "() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]"
        )
        assert content_width <= viewport_width, (
            f"{state}-{device} has horizontal overflow at the content width left by "
            f"a classic scrollbar: scrollWidth={content_width}, clientWidth={viewport_width}"
        )
    finally:
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_function("(expected) => innerWidth === expected", arg=width)


def capture(page: Page, output: Path, state: str, selector: str | None = None) -> None:
    output.mkdir(parents=True, exist_ok=True)
    original_viewport = page.viewport_size
    for device, (width, height) in VIEWPORTS.items():
        page.set_viewport_size({"width": width, "height": height})
        page.mouse.move(0, 0)
        page.evaluate("document.fonts.ready")
        target = page.locator(selector) if selector else page
        if selector:
            expect(page.locator(selector)).to_be_visible()
        else:
            page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_function("(width) => innerWidth === width", arg=width)
        assert_no_horizontal_overflow(page, state, device, width, height)
        path = output / f"{state}-{device}.png"
        options = {"path": path, "animations": "disabled", "caret": "hide", "scale": "css"}
        if state.startswith("landing-"):
            page.screenshot(full_page=True, **options)
        else:
            target.screenshot(**options)
    if original_viewport:
        page.set_viewport_size(original_viewport)


def compare(actual_dir: Path, baseline_dir: Path, states: tuple[str, ...] = STATES) -> None:
    failures = []
    for state in states:
        for device in VIEWPORTS:
            name = f"{state}-{device}"
            actual_path = actual_dir / f"{name}.png"
            baseline_path = baseline_dir / f"{name}.png"
            missing = [str(path) for path in (actual_path, baseline_path) if not path.is_file()]
            if missing:
                failures.append(f"{name}: missing {', '.join(missing)}")
                continue
            with Image.open(actual_path) as actual_png, Image.open(baseline_path) as baseline_png:
                actual, baseline = actual_png.convert("RGB"), baseline_png.convert("RGB")
            if actual.size != baseline.size:
                failures.append(f"{name}: expected size {baseline.size}, got {actual.size}")
                continue
            red, green, blue = ImageChops.difference(actual, baseline).split()
            difference = ImageChops.lighter(ImageChops.lighter(red, green), blue)
            changed = difference.point(lambda value: 255 if value > CHANNEL_TOLERANCE else 0)
            count = changed.histogram()[255]
            ratio = count / (actual.width * actual.height)
            print(f"{name}: {ratio:.2%} of pixels changed", flush=True)
            if ratio > CHANGED_PIXEL_LIMIT:
                highlighted = Image.composite(Image.new("RGB", actual.size, "#ff3344"), actual, changed)
                highlighted.save(actual_dir / f"{name}-diff.png")
                failures.append(f"{name}: {ratio:.2%} exceeds {CHANGED_PIXEL_LIMIT:.2%}")
    if failures:
        raise SystemExit("\n".join(failures))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("actual", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("--states", nargs="+", default=STATES)
    arguments = parser.parse_args()
    compare(arguments.actual, arguments.baseline, tuple(arguments.states))
