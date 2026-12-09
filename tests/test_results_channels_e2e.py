"""Results logs every channel Create posts to, and the log links pick the post's channel.

Setup writes first posts for Pinterest and Google Business Profile, and Create posts to them
(Dec 8), but Results' "Log a result" form offered neither: a pin's result was saved as an
Instagram feed post, the form's first choice. Create's "I posted this" and Home's "Log how it
did" now pass the post's channel (`/progress?title=…&channel=…`, Create ids). Local server only
(127.0.0.1), signed out (results stay on the device), at 375 and 1440.
"""

from __future__ import annotations

import subprocess

import pytest

from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_legal_links_and_shell_e2e import legal_links_server  # noqa: F401 (fixture)


def test_results_log_every_create_channel_e2e(legal_links_server: str) -> None:  # noqa: F811
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    script = f"""
from urllib.parse import urlencode
from playwright.sync_api import sync_playwright

BASE = {legal_links_server!r}

def no_overflow(page, label):
    sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
    assert sw <= iw + 1, f"{{label}} overflow: {{sw}} > {{iw}}"

def open_log(page, **params):
    page.goto(BASE + "/progress?" + urlencode(params), wait_until="networkidle", timeout=20000)
    page.wait_for_selector("#pgFormTitle", state="visible", timeout=10000)
    return page.locator("#pgFormTitle").input_value(), page.locator("#pgFormChannel").input_value()

with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        for width in (375, 1440):
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            ctx.route("**/*posthog.com/**", lambda route: route.abort())
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            # Create's channel ids pick the form's choice; feed posts for Instagram and Facebook.
            cases = [
                ("pinterest", "pinterest"),
                ("google_business", "google_business"),
                ("email", "email"),
                ("linkedin", "linkedin"),
                ("instagram", "instagram_feed"),
                ("facebook", "facebook_feed"),
                ("x", "x"),
            ]
            for create_id, form_value in cases:
                title, channel = open_log(page, title="Speckled mug", channel=create_id)
                assert title == "Speckled mug", (create_id, title)
                assert channel == form_value, (create_id, channel)

            # An unknown channel, or none, leaves the form's first choice alone.
            first = page.locator("#pgFormChannel option").first.get_attribute("value")
            assert open_log(page, title="Speckled mug", channel="myspace")[1] == first
            assert open_log(page, title="Speckled mug")[1] == first

            labels = page.locator("#pgFormChannel option").all_inner_texts()
            assert "Pinterest" in labels and "Google Business Profile" in labels, labels
            if width == 375:
                no_overflow(page, "results-log@375")

            # A logged pin shows as Pinterest in the list, not as an Instagram post.
            open_log(page, title="Speckled mug pin", channel="pinterest")
            page.fill("#pgFormReach", "120")
            page.locator("#pgLogForm button[type='submit']").click()
            page.wait_for_function(
                "() => !document.getElementById('pgTimelineList').hidden",
                timeout=10000,
            )
            items = page.locator("#pgTimelineList li").all_inner_texts()
            pin = [t for t in items if "Speckled mug pin" in t]
            assert pin and "Channel: Pinterest" in pin[0], items
            assert "Instagram" not in pin[0], pin
            assert errors == [], errors
            ctx.close()
    finally:
        browser.close()
print("RESULTS_CHANNELS_OK")
"""
    result = subprocess.run(
        [python_bin, "-c", script], capture_output=True, text=True, timeout=240, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "RESULTS_CHANNELS_OK" in result.stdout
