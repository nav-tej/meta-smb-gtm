"""A seller who just finished setup is told what to do first, and the first analysis is real.

Right after setup the dashboard offered about fifteen controls at equal weight and no next step.
It opened with a "Start here" card; since Nov 30 (pass 20, DESIGN_CRITIQUE_NOV30.md) that card
is "This week's plan": Changed (free competitor checks, plus analyzing a competitor for 1 run,
free to view once saved), Move (the top ranked move), Post (the only filled button, free) and
Result (the newest logged result). It replaces the separate "Top next move" card. The
seller-memory panel shows one line until Muse remembers something.
Also covered: "Analyze seller" in the seller's own workspace used to send the row's first link,
the Meta Ad Library search, as the shop to analyze.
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


def test_first_move_wiring_and_copy() -> None:
    home = (STATIC_DIR / "welcome.js").read_text(encoding="utf-8")
    fn = home[home.index("function syncFirstMoveCard(") : home.index("let setupHeroHidLoggedOut")]
    assert "This week's plan" in fn
    for label in ("'Changed'", "'Move'", "'Post'", "'Result'"):
        assert label in fn, label
    assert "Viewing it is free." in fn and "Uses 1 run" in fn
    assert "—" not in fn
    assert "li.dataset.url = competitorUrl(comp.url);" in home
    assert "syncFirstMoveCard(false);" in home

    memory = (STATIC_DIR / "seller-memory.js").read_text(encoding="utf-8")
    assert "id: 'smExpandContextBtn'" in memory and "'Set your goal'" in memory

    service = Path("src/services/seller_memory.py").read_text(encoding="utf-8")
    assert "across 5 listings" not in service
    assert "for up to 5 listings on" in service


def test_first_move_card_e2e(live_server_url: str) -> None:
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    runner_script = textwrap.dedent(
        f"""
        import json
        from playwright.sync_api import sync_playwright

        BASE = "{live_server_url}"
        USER = {{"id": "u-first-2", "email": "maker@mountainpottery.example",
                "email_verified": True}}
        COMP = {{"name": "Kiln Row Ceramics", "url": "https://kilnrow.example",
                "reason": "Similar mugs", "selected": True}}

        def setup(competitors):
            return {{"business_name": "Mountain Pottery Studio",
                    "shop_urls": ["https://mountainpottery.example/"],
                    "competitors": competitors, "completed_at": "2026-11-17T18:00:00Z",
                    "used_run": False,
                    "crawl_summary": {{"sample_titles": ["Speckled stoneware mug"],
                                      "price_range": "$28-$64"}}}}

        def open_page(browser, width, doc, signed_in=True):
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            page = ctx.new_page()
            s = {{"analyzed": []}}
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            def reply(route, payload, status=200):
                route.fulfill(status=status, content_type="application/json",
                              body=json.dumps(payload))

            def handle(route):
                url = route.request.url.split("?")[0]
                if url.endswith("/api/v1/account/me"):
                    if not signed_in:
                        return reply(route, {{"configured": True, "user": None, "usage": None,
                                             "live_available": False}})
                    return reply(route, {{"configured": True, "user": USER, "live_available": True,
                                         "usage": {{"plan": "trial", "used": 0, "limit": 3,
                                                   "remaining": 3, "resets_at": None}}}})
                if "/api/v1/account/workspace" in url and signed_in:
                    return reply(route, {{"document": doc, "version": 1, "owner_id": USER["id"]}})
                if url.endswith("/api/v1/analyze-competitors"):
                    s["analyzed"].append(json.loads(route.request.post_data or "{{}}"))
                    return reply(route, {{"detail": "Test stops here."}}, 503)
                return route.continue_()

            page.route("**/api/v1/**", handle)
            page.route(lambda u: not u.startswith(BASE) and not u.startswith("data:"),
                       lambda r: r.abort())
            return ctx, page, s, errors

        def card_text(page):
            return page.locator("#firstMoveCard").inner_text()

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            # 1. Just set up, one competitor, nothing analyzed: the card leads to the analysis,
            #    and the analysis is of the competitor's own site.
            for width in (375, 1440):
                ctx, page, s, errors = open_page(browser, width, {{"onboarding": setup([COMP])}})
                page.goto(BASE + "/", wait_until="networkidle")
                page.wait_for_selector("#firstMoveCard:not([hidden])", timeout=15000)
                # Seller memory ranks the moves after the card is drawn; the card redraws.
                page.wait_for_function(
                    "(() => {{ const m = document.querySelector("
                    "'#firstMoveCard [data-row=move] strong');"
                    " return m && !/picking/.test(m.textContent); }})()", timeout=15000)
                text = card_text(page)
                assert "This week's plan" in text, text
                assert "(you have 3 left)" in text, text
                labels = page.locator("#firstMoveCard .tw-label").all_inner_texts()
                assert labels == ["Changed", "Move", "Post", "Result"], labels
                assert "Kiln Row Ceramics: not checked yet." in text, text
                assert "No results logged yet." in text, text
                btn = page.locator("#firstMoveCompetitorBtn")
                assert btn.inner_text() == "Analyze Kiln Row Ceramics · 1 run", btn.inner_text()
                # One filled button: the post, opening the top move in the editor.
                assert page.locator("#firstMoveCard .first-move-btn.primary").count() == 1
                post = page.locator("#thisWeekPostBtn")
                assert post.inner_text() == "Make this post", post.inner_text()
                assert post.get_attribute("href").startswith("/today?sm_handoff="), (
                    post.get_attribute("href"))
                top = page.evaluate(
                    "window.museSellerMemory.getState().recommendResult.recommendations[0].title")
                assert top in text, (top, text)
                assert not page.locator("#smTopMovePreview").is_visible()
                hrefs = page.evaluate(
                    "Array.from(document.querySelectorAll('#firstMoveCard a'))"
                    ".map((a) => a.getAttribute('href'))")
                assert "/digest" in hrefs and "/progress" in hrefs, hrefs
                for box in page.locator("#firstMoveCard .tw-actions > *").all():
                    assert box.bounding_box()["height"] >= 44, (width, box.inner_text())
                assert not page.evaluate(
                    "document.documentElement.scrollWidth > document.documentElement.clientWidth"
                ), width
                # Nav D3: own Home shows This week's plan + What changed at sites you watch.
                assert page.locator("#ownHomeChangesCard").is_visible()
                assert btn.get_attribute("href") == "/profile#competitors"
                if width == 1440:
                    # Analyze competitor lives on /profile with sellerContextForAnalysis().
                    page.goto(BASE + "/profile", wait_until="networkidle")
                    page.wait_for_selector("#competitors .pf-analyze-btn", timeout=15000)
                    pf_btn = page.locator("#competitors .pf-analyze-btn").first
                    with page.expect_request(lambda r: "analyze-competitors" in r.url,
                                             timeout=20000):
                        pf_btn.click()
                    page.wait_for_timeout(300)
                    assert [a["competitor_url"].rstrip("/") for a in s["analyzed"]] == [
                        "https://kilnrow.example"], s["analyzed"]
                    context = s["analyzed"][0]["seller_context"]
                    assert "Mountain Pottery Studio" in context, context
                    assert "Speckled stoneware mug" in context and "$28-$64" in context, context
                    assert "Sikh" not in context and "artist" not in context, context
                    assert "facebook.com" not in s["analyzed"][-1]["competitor_url"], (
                        s["analyzed"])
                    # Return to own Home for the activation funnel check below.
                    page.goto(BASE + "/", wait_until="networkidle")
                    page.wait_for_selector("#firstMoveCard:not([hidden])", timeout=15000)
                # Activation funnel: the card reports which row was used, never names or text.
                page.evaluate(
                    "window.__events = [];"
                    " window.museTrack = (n, p) => window.__events.push([n, p]);"
                    " document.addEventListener('click', (e) => e.preventDefault(), true);")
                page.click("#thisWeekPostBtn")
                page.locator("#firstMoveCard [data-row=result]").get_by_role(
                    "link", name="Log how it did", exact=True).click()
                page.get_by_role("link", name="Check for changes").click()
                # The Move row's link (since Dec 4) went out as an event named "undefined".
                page.locator("#firstMoveCard [data-row=move] a").click()
                events = page.evaluate("window.__events")
                no_camp = {{"from_move": True, "from_campaign": False}}
                assert events == [["this_week_post_opened", no_camp],
                                  ["this_week_result_opened", no_camp],
                                  ["this_week_changes_opened", no_camp],
                                  ["this_week_move_opened", no_camp]], events
                assert not errors, errors
                ctx.close()

            # 2. Already analyzed: viewing is free and no run is asked for.
            doc = {{"onboarding": setup([COMP]),
                   "briefs": {{"https://kilnrow.example": {{"summary": "saved"}}}}}}
            ctx, page, s, errors = open_page(browser, 1440, doc)
            page.goto(BASE + "/", wait_until="networkidle")
            page.wait_for_selector("#firstMoveCard:not([hidden])", timeout=15000)
            assert page.locator("#firstMoveCompetitorBtn").inner_text() == "View analysis"
            assert page.locator("#firstMoveCompetitorBtn").get_attribute("href") == (
                "/profile#competitors")
            assert "Viewing it is free." in card_text(page)
            # Sample mode keeps its Nov 3 snapshot note unchanged.
            page.goto(BASE + "/?workspace=sample", wait_until="networkidle")
            page.wait_for_function(
                "document.documentElement.dataset.museMode === 'account_sample'", timeout=15000)
            page.wait_for_timeout(1500)
            note = page.locator("#competitorSnapshotsNote").inner_text()
            assert note.startswith("Saved public snapshots from Nov 3, 2026."), note
            assert not errors, errors
            ctx.close()

            # 3. No competitor yet: one place asks for one, "What changed at sites you watch"
            #    under the plan (Dec 27; the card asked too). The plan has no Hide.
            ctx, page, s, errors = open_page(browser, 1440, {{"onboarding": setup([])}})
            page.goto(BASE + "/", wait_until="networkidle")
            page.wait_for_selector("#firstMoveCard:not([hidden])", timeout=15000)
            assert page.locator("#firstMoveCard .first-move-hide").count() == 0
            assert page.locator("#firstMoveCompetitorBtn").count() == 0
            labels = page.locator("#firstMoveCard .tw-label").all_inner_texts()
            assert labels == ["Move", "Post", "Result"], labels
            asks = page.locator('main a[href="/profile#competitors"]:visible')
            assert asks.count() == 1, asks.all_inner_texts()
            assert page.locator('#ownHomeChangesCard a[href="/profile#competitors"]').is_visible()
            assert not errors, errors
            ctx.close()

            # 3b. A checked watchlist and a logged result: the card says what changed and what
            #     the last post did, from the saved workspace only.
            doc = {{"onboarding": setup([COMP]),
                   "preferences": {{"competitor_checks": {{"https://kilnrow.example": {{
                       "name": "Kiln Row Ceramics", "url": "https://kilnrow.example",
                       "status": "changed", "checked_at": "2026-11-24T15:00:00Z",
                       "summary": "3 new pages"}}}}}},
                   "outcomes": [
                       {{"title": "Older post", "date": "2026-11-10", "orders": 0}},
                       {{"title": "Mug giveaway post", "date": "2026-11-21", "orders": 2,
                         "clicks": 1}}]}}
            ctx, page, s, errors = open_page(browser, 375, doc)
            page.goto(BASE + "/", wait_until="networkidle")
            page.wait_for_selector("#firstMoveCard:not([hidden])", timeout=15000)
            text = card_text(page)
            assert "New or updated pages at Kiln Row Ceramics." in text, text
            assert "Checked Nov 24." in text, text
            assert "Last logged: Mug giveaway post (2 orders, 1 click)." in text, text
            assert page.get_by_role("link", name="See what changed").get_attribute("href") == (
                "/digest")
            assert not page.evaluate(
                "document.documentElement.scrollWidth > document.documentElement.clientWidth")
            assert not errors, errors
            ctx.close()

            # 3c. A setup post is waiting: the Post button opens it, not the ranked move, so
            #     this_week_post_opened says from_move false while a move is on the card
            #     (Dec 9 audit).
            doc = {{"onboarding": setup([COMP]),
                   "preferences": {{"profile_meta": {{"research": {{"first_posts": [
                       {{"id": "fp_mug_1", "hook": "Your first mug post", "channel": "instagram",
                         "posted": False}}]}}}}}}}}
            ctx, page, s, errors = open_page(browser, 1440, doc)
            page.goto(BASE + "/", wait_until="networkidle")
            page.wait_for_selector("#firstMoveCard:not([hidden])", timeout=15000)
            page.wait_for_function(
                "(() => {{ const m = document.querySelector("
                "'#firstMoveCard [data-row=move] strong');"
                " return m && !/picking/.test(m.textContent); }})()", timeout=15000)
            post = page.locator("#thisWeekPostBtn")
            assert post.inner_text() == "Open this post", post.inner_text()
            assert "from=setup&post=fp_mug_1" in (post.get_attribute("href") or ""), (
                post.get_attribute("href"))
            page.evaluate(
                "window.__events = [];"
                " window.museTrack = (n, p) => window.__events.push([n, p]);"
                " document.addEventListener('click', (e) => e.preventDefault(), true);")
            page.click("#thisWeekPostBtn")
            page.locator("#firstMoveCard [data-row=result]").get_by_role(
                "link", name="Log how it did", exact=True).click()
            events = page.evaluate("window.__events")
            assert events == [
                ["this_week_post_opened", {{"from_move": False, "from_campaign": False}}],
                ["this_week_result_opened", {{"from_move": True, "from_campaign": False}}]], events
            assert not errors, errors
            ctx.close()

            # 4. Guests and sellers who have not finished setup do not see it.
            for signed_in, doc in ((False, {{}}), (True, {{}})):
                ctx, page, s, errors = open_page(browser, 1440, doc, signed_in=signed_in)
                page.goto(BASE + "/", wait_until="networkidle")
                page.wait_for_timeout(1500)
                assert page.locator("#firstMoveCard").is_hidden(), signed_in
                ctx.close()
            browser.close()
        print("FIRST_MOVE_OK")
        """
    )
    proc = subprocess.run(
        [python_bin, "-c", runner_script], capture_output=True, text=True, timeout=240, check=False
    )
    assert proc.returncode == 0, f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
    assert "FIRST_MOVE_OK" in proc.stdout
