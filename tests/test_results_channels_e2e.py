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


def test_results_send_the_links_post_and_campaign_e2e(legal_links_server: str) -> None:  # noqa: F811
    """A signed-in result logged from a link carries its post and campaign ids (Dec 9)."""
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    script = f"""
import json
from urllib.parse import urlencode
from playwright.sync_api import sync_playwright

BASE = {legal_links_server!r}

with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        ctx = browser.new_context(viewport={{"width": 375, "height": 900}})
        ctx.route("**/*posthog.com/**", lambda route: route.abort())
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": "lls-trial", "url": BASE}}])
        sent = []

        def outcomes(route):
            if route.request.method != "POST":
                return route.continue_()
            body = json.loads(route.request.post_data or "{{}}")
            sent.append(body)
            outcome = {{"id": "o1", "title": body["title"], "date": "2026-12-09",
                        "channel": body["channel"], "created_at": "2026-12-09T12:00:00Z"}}
            summary = {{"moves_count": 1, "has_logged_result": True}}
            route.fulfill(status=200, content_type="application/json",
                          body=json.dumps({{"outcome": outcome, "summary": summary}}))

        ctx.route("**/api/v1/outcomes", outcomes)
        page = ctx.new_page()
        for params, want_post, want_campaign in (
            ({{"post": "art-post-3", "campaign": "cmp_a1b2c3d4e5f6"}}, "art-post-3",
             "cmp_a1b2c3d4e5f6"),
            ({{"post": "<script>", "campaign": "cmp_nothex"}}, None, None),
        ):
            query = urlencode({{"title": "Speckled mug", "channel": "pinterest", **params}})
            page.goto(BASE + "/progress?" + query, wait_until="networkidle", timeout=20000)
            page.wait_for_selector("#pgFormTitle", state="visible", timeout=10000)
            page.wait_for_function(
                "() => Boolean(window.museAccount?.getSnapshot?.()?.user)", timeout=10000
            )
            before = len(sent)
            if page.locator("#pgGoalCount").is_visible():
                page.fill("#pgGoalCount", "0")
            page.locator("#pgLogForm button[type='submit']").click()
            page.wait_for_timeout(500)
            assert len(sent) == before + 1, sent
            body = sent[-1]
            assert body.get("post_id") == want_post, body
            assert body.get("campaign_id") == want_campaign, body
            assert body["channel"] == "pinterest", body
        ctx.close()
    finally:
        browser.close()
print("RESULTS_LINK_IDS_OK")
"""
    result = subprocess.run(
        [python_bin, "-c", script], capture_output=True, text=True, timeout=240, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "RESULTS_LINK_IDS_OK" in result.stdout
