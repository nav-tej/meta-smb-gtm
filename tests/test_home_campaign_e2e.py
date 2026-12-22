"""Home's "This week's plan" follows the seller's active campaign (Dec 22).

Before, the Post row offered the next unposted setup post and then a generic ranked move, and
the Result row's log link carried no campaign, so a returning creator never saw their campaign's
next step on Home and a result logged from Home never moved the campaign. Now, only when the
workspace holds an active campaign, Home reads `GET /api/v1/campaigns` once and uses the
server-made next step (the Monday email's choice: stored order, a review-only campaign last).
"""

from __future__ import annotations

import shutil
import socket
import subprocess
import sys
import textwrap
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
import uvicorn

from src.api.main import STATIC_DIR, app


@pytest.fixture(scope="module")
def live_server_url() -> Iterator[str]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(50):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                break
        except OSError:
            time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True


def _find_playwright_python() -> str | None:
    for candidate in (sys.executable, "/usr/bin/python3", shutil.which("python3") or ""):
        if not candidate or not Path(candidate).exists():
            continue
        probe = subprocess.run(
            [candidate, "-c", "import playwright.sync_api"],
            capture_output=True,
            text=True,
            check=False,
        )
        if probe.returncode == 0:
            return candidate
    return None


def test_home_campaign_wiring() -> None:
    home = (STATIC_DIR / "welcome.js").read_text(encoding="utf-8")
    fn = home[home.index("function syncFirstMoveCard(") : home.index("let setupHeroHidLoggedOut")]
    assert "campaignOrder(campaignViews)" in fn and "sameSiteHref(" in fn
    assert "from_campaign: fromCampaign" in fn
    assert "—" not in fn
    # The campaigns read happens before the page draws the new owner's workspace, so one
    # owner's card never shows beside another's (Codex review, Dec 22), and the error paths
    # empty the card.
    mode = home[home.index("async function applyHomeModeState(") :]
    mode = mode[: mode.index("let homeModeSubscribed")]
    assert mode.index("await loadActiveCampaigns(") < mode.index("renderSignedInHomeWorkspace(")
    assert mode.count("syncFirstMoveCard(false);") >= 3
    start = home.index("async function loadActiveCampaigns(")
    loader = home[start : home.index("function syncFirstMoveCard(")]
    assert "c.status === 'active'" in loader and "'/api/v1/campaigns'" in loader


def test_home_follows_the_active_campaign_e2e(live_server_url: str) -> None:
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    runner_script = textwrap.dedent(
        f"""
        import json
        from playwright.sync_api import sync_playwright

        BASE = "{live_server_url}"
        USER = {{"id": "u-home-camp", "email": "maker@lotusprints.example",
                "email_verified": True}}
        CID = "cmp_a1b2c3d4e5f6"
        POST = "cpost_0123456789ab"
        ONBOARDING = {{"business_name": "Lotus Prints", "shop_urls": ["https://lotusprints.example/"],
                      "competitors": [], "completed_at": "2026-12-01T18:00:00Z", "used_run": False}}

        def stored(status="active"):
            return {{"id": CID, "status": status, "audience_id": "aud-1",
                    "audience_name": "Collectors who gift prints", "channel": "pinterest"}}

        def view(kind, label, href, log_href=None, audience="Collectors who gift prints",
                 status="active"):
            camp = dict(stored(status), audience_name=audience)
            return {{"campaign": camp, "next_action": {{"kind": kind, "label": label, "href": href,
                    "post_id": POST if "post=" in (href or "") else None}},
                    "blocked_by": [], "needs_review": False, "drafts_total": 4, "drafts_posted": 3,
                    "results_logged": 3, "posts": [], "log_href": log_href}}

        LOG = "/progress?" + "title=Lotus+print&channel=pinterest&post=" + POST + "&campaign=" + CID

        def open_home(browser, width, doc, views=None, status=200):
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            page = ctx.new_page()
            s = {{"campaign_reads": 0}}
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            def reply(route, payload, code=200):
                route.fulfill(status=code, content_type="application/json",
                              body=json.dumps(payload))

            def handle(route):
                url = route.request.url.split("?")[0]
                if url.endswith("/api/v1/account/me"):
                    return reply(route, {{"configured": True, "user": USER, "live_available": True,
                                         "usage": {{"plan": "trial", "used": 0, "limit": 3,
                                                   "remaining": 3, "resets_at": None}}}})
                if url.endswith("/api/v1/account/workspace"):
                    return reply(route, {{"document": doc, "version": 3, "owner_id": USER["id"]}})
                if url.endswith("/api/v1/campaigns"):
                    s["campaign_reads"] += 1
                    if status != 200:
                        return reply(route, {{"detail": "Try again."}}, status)
                    return reply(route, {{"campaigns": views or [], "version": 3}})
                return route.continue_()

            page.route("**/api/v1/**", handle)
            page.route(lambda u: not u.startswith(BASE) and not u.startswith("data:"),
                       lambda r: r.abort())
            page.goto(BASE + "/", wait_until="networkidle")
            page.wait_for_selector("#firstMoveCard:not([hidden]) [data-row=post]", timeout=15000)
            return ctx, page, s, errors

        def row_text(page, name):
            return page.locator(f"#firstMoveCard [data-row={{name}}]").inner_text()

        def primaries(page):
            return page.locator("#firstMoveCard .first-move-btn.primary").count()

        active_doc = {{"onboarding": ONBOARDING, "campaigns": [stored()]}}

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            # 1. A campaign post to finish: the Post button opens it, once, at both widths.
            for width in (375, 1440):
                href = "/today?from=campaign&campaign=" + CID + "&post=" + POST
                ctx, page, s, errors = open_home(
                    browser, width, active_doc, [view("finish_draft", "Finish post 4 of 4", href)])
                post = page.locator("#thisWeekPostBtn")
                assert post.inner_text() == "Open this post", post.inner_text()
                assert post.get_attribute("href") == href, post.get_attribute("href")
                text = row_text(page, "post")
                assert "Finish post 4 of 4" in text, text
                assert "Collectors who gift prints on Pinterest" in text, text
                tagged = f"#firstMoveCard [data-row=post][data-campaign='{{CID}}']"
                assert page.locator(tagged).count() == 1
                assert primaries(page) == 1
                assert s["campaign_reads"] == 1, s
                assert not page.evaluate(
                    "document.documentElement.scrollWidth > document.documentElement.clientWidth"
                ), width
                page.evaluate(
                    "window.__events = [];"
                    " window.museTrack = (n, p) => window.__events.push([n, p]);"
                    " document.addEventListener('click', (e) => e.preventDefault(), true);")
                page.click("#thisWeekPostBtn")
                events = page.evaluate("window.__events")
                assert events[-1][0] == "this_week_post_opened", events
                assert events[-1][1]["from_campaign"] is True, events
                assert not errors, errors
                ctx.close()

            # 2. Every post posted and logged: write the next one, free, from saved research.
            href = "/today?from=campaign&campaign=" + CID
            ctx, page, s, errors = open_home(
                browser, 375, active_doc, [view("next_post", "Write the next post", href)])
            post = page.locator("#thisWeekPostBtn")
            assert post.inner_text() == "Write the next post" and post.get_attribute("href") == href
            assert "Free: we build it from your saved research." in row_text(page, "post")
            assert primaries(page) == 1 and not errors, errors
            ctx.close()

            # 3. A posted post waits for its result: the Result link is the one filled button and
            #    carries the post and campaign ids; the Post row has no button.
            ctx, page, s, errors = open_home(
                browser, 375, active_doc, [view("log_result", "Log how post 3 did", LOG, LOG)])
            assert page.locator("#firstMoveCard [data-row=post] a").count() == 0
            assert "Log how your last post did first." in row_text(page, "post")
            result = page.locator("#firstMoveCard [data-row=result] a")
            assert result.get_attribute("href") == LOG, result.get_attribute("href")
            assert "primary" in result.get_attribute("class")
            assert 'You posted "Lotus print". Log how it did' in row_text(page, "result")
            assert primaries(page) == 1 and not errors, errors
            page.evaluate(
                "window.__events = [];"
                " window.museTrack = (n, p) => window.__events.push([n, p]);"
                " document.addEventListener('click', (e) => e.preventDefault(), true);")
            result.click()
            events = page.evaluate("window.__events")
            assert events[-1][0] == "this_week_result_opened", events
            assert events[-1][1]["from_campaign"] is True, events
            ctx.close()

            # 4. A later post to finish while an earlier one waits: both, one filled button.
            href = "/today?from=campaign&campaign=" + CID + "&post=" + POST
            ctx, page, s, errors = open_home(
                browser, 375, active_doc, [view("finish_draft", "Finish post 4 of 4", href, LOG)])
            result = page.locator("#firstMoveCard [data-row=result] a")
            assert result.get_attribute("href") == LOG
            assert "primary" not in result.get_attribute("class")
            assert primaries(page) == 1 and not errors, errors
            ctx.close()

            # 5. No active campaign (paused only): no campaigns read, the old card.
            ctx, page, s, errors = open_home(
                browser, 375, {{"onboarding": ONBOARDING, "campaigns": [stored("paused")]}})
            assert s["campaign_reads"] == 0, s
            assert page.locator("#firstMoveCard [data-row=post][data-campaign]").count() == 0
            assert primaries(page) == 1 and not errors, errors
            ctx.close()

            # 6. The campaigns read fails: the old card, no error on the page.
            ctx, page, s, errors = open_home(browser, 375, active_doc, None, status=500)
            assert s["campaign_reads"] == 1, s
            assert page.locator("#firstMoveCard [data-row=post][data-campaign]").count() == 0
            assert primaries(page) == 1 and not errors, errors
            ctx.close()

            # 6b. The only active campaign asks for a review: Home says so, as the email does,
            #     instead of promoting an unrelated draft.
            ctx, page, s, errors = open_home(browser, 375, active_doc, [view(
                "review", "Your research changed. Review this campaign", "/profile#competitors")])
            post = page.locator("#thisWeekPostBtn")
            assert post.inner_text() == "Review the campaign", post.inner_text()
            assert post.get_attribute("href") == "/profile#competitors"
            assert "Your research changed." in row_text(page, "post")
            assert primaries(page) == 1 and not errors, errors
            ctx.close()

            # 7. Words are text, and only site paths are followed.
            hostile = '<img src=x onerror="window.__xss=1">'
            ctx, page, s, errors = open_home(browser, 375, active_doc, [
                view("next_post", "Write the next post", "javascript:alert(1)", audience=hostile)])
            assert page.locator("#firstMoveCard [data-row=post][data-campaign]").count() == 0
            ctx.close()
            href = "/today?from=campaign&campaign=" + CID
            ctx, page, s, errors = open_home(browser, 375, active_doc, [
                view("next_post", "Write the next post", href, audience=hostile)])
            assert hostile in row_text(page, "post")
            assert page.evaluate("window.__xss") is None
            assert page.locator("#firstMoveCard img").count() == 0
            ctx.close()

            browser.close()
        print("OK")
        """
    )
    result = subprocess.run(
        [python_bin, "-c", runner_script], capture_output=True, text=True, timeout=240
    )
    assert result.returncode == 0 and "OK" in result.stdout, result.stdout + result.stderr
