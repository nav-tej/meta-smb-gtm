"""A saved post is available on a fresh device even before setup is complete."""

import subprocess
from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest

from src.models.starter_posts import StarterPostRequest
from src.services import starter_posts
from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _start_campaign_server

_BROWSER = """
import sys
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright

base, pid = sys.argv[1:]
with sync_playwright() as pw:
    browser = pw.chromium.launch()

    def fresh_page(width, errors):
        ctx = browser.new_context(viewport={"width": width, "height": 900})
        ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base + "/")
                  else r.abort())
        cookie = {"name": "muse_e2e_user", "value": f"owner{width}", "url": base}
        ctx.add_cookies([cookie])
        page = ctx.new_page()
        page.set_default_timeout(8000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        card = page.locator("#firstMoveCard")
        page.goto(base + "/")
        card.wait_for()
        return ctx, page, card

    for width in (375, 1440):
        errors = []
        ctx, page, card = fresh_page(width, errors)
        assert page.locator("html").get_attribute("data-muse-mode") == "account_own"
        assert "My studio newsletter" in card.inner_text()
        assert "Shop" not in page.locator("#journeyTitle").inner_text()
        assert "Sarabjit" not in page.locator("body").inner_text()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2")
        assert card.locator("[data-row=setup] a").get_attribute("href") == "/welcome"
        result = card.locator("[data-row=result] a")
        link = urlsplit(result.get_attribute("href"))
        assert link.path == "/progress" and parse_qs(link.query)["post"] == [pid]
        result.click()
        page.wait_for_selector('#pgLogForm[data-workspace-loaded="1"]')
        assert page.locator("#pgFormTitle").input_value() == "My studio newsletter"
        assert page.locator("#pgGoalQuestion").inner_text().strip() == "How many new subscribers?"
        page.check("#pgChoiceUnknown")
        page.click("#pgSubmitBtn")
        page.wait_for_selector("#pgLogModal", state="hidden")

        page.goto(base + "/?workspace=sample")
        page.wait_for_selector("html[data-muse-mode=account_sample]")
        assert not card.is_visible()
        assert "My studio newsletter" not in page.locator("body").inner_text()
        assert page.locator("a[href*='" + pid + "']").count() == 0
        ctx.close()

        # An unknown count can be filled in later, even across devices.
        ctx, page, card = fresh_page(width, errors)
        result = card.locator("[data-row=result] a")
        assert "Update result" in result.inner_text()
        assert parse_qs(urlsplit(result.get_attribute("href")).query)["post"] == [pid]

        # An account change must remove the old post from the DOM without a reload.
        ctx.clear_cookies()
        page.evaluate("() => window.museAccount.refresh()")
        page.wait_for_selector("html[data-muse-mode=guest_entry]")
        assert not card.text_content() and not card.is_visible()
        assert page.locator("a[href*='" + pid + "']").count() == 0
        ctx.add_cookies([{"name": "muse_e2e_user", "value": "empty", "url": base}])
        page.goto(base + "/")
        page.wait_for_selector("html[data-muse-mode=account_sample]")
        assert not card.is_visible()
        assert not errors, errors
        ctx.close()
    browser.close()
"""


def test_pre_setup_owner_can_resume_on_a_fresh_device(monkeypatch):
    python = _find_playwright_python()
    if not python:
        pytest.skip("Playwright is unavailable")
    doc, post, _ = starter_posts.with_post(
        {},
        StarterPostRequest(
            flow_id="freshowner12",
            title="My studio newsletter",
            channel="email",
            starter_goal="subscribers",
        ),
        datetime.now(UTC) - timedelta(days=10),
    )
    stores = {
        "owner375": {"owner_id": "owner375", "version": 1, "document": deepcopy(doc)},
        "owner1440": {"owner_id": "owner1440", "version": 1, "document": deepcopy(doc)},
        "empty": {"owner_id": "empty", "version": 1, "document": {}},
    }
    live_calls = []
    base, server, thread = _start_campaign_server(monkeypatch, stores, live_calls=live_calls)
    try:
        run = subprocess.run(
            [python, "-c", _BROWSER, base, post["id"]],
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )
        assert run.returncode == 0, run.stdout + run.stderr
        assert not live_calls
    finally:
        server.should_exit = True
        thread.join(timeout=5)
