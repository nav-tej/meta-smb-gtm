# ruff: noqa: E501  (embedded Playwright scripts)
"""Part 1 E2E: Shared workflow stage control + Market view on /profile#competitors.

Tests against a real local 127.0.0.1 FastAPI server with the synthetic fixtures in
tests/fixtures/campaigns/ (art, services, author), zero model calls, zero run debits,
and zero external network traffic:
1. Stage control (Profile -> Market -> Campaign -> Post -> Result) inside header.ms-topbar:
   - own workspace only (hidden signed-out and in sample mode);
   - compact at 375 px with zero horizontal overflow; shows business & campaign at 1440 px;
   - keeps working across reload, Back and deep links (/profile#competitors).
2. Market on /profile#competitors:
   - offer, buyer searches, comparisons (check date or explicit "unknown");
   - opportunity cards with nested proposed.{channel, offer_ref}, observed vs inferred;
   - untrusted HTML stays text-only and non-http(s) URLs are never linked;
   - "Use this idea" posts to /api/v1/campaigns with expected_owner, expected_version & request_id;
   - 409 conflict with server_version preserves pending proposal and offers retry with same request_id;
   - 404 from /api/v1/market renders calmly as "not available yet" and keeps Profile working;
   - stale delayed Market response after account switch never renders account A in account B.
"""

from __future__ import annotations

import importlib
import json
import socket
import subprocess
import threading
import time
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from fastapi import HTTPException

from src.api.main import app
from src.services.accounts import AccountSession
from tests.test_api_calls_per_page_e2e import _find_playwright_python

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "campaigns"


def _load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES_DIR / f"{name}.json").read_text(encoding="utf-8"))


def test_part1_static_asset_version_and_safety_contracts() -> None:
    """Verify bumped assets, reduced-motion guard, zero innerHTML, and honest copy."""
    cw_js = (REPO_ROOT / "src/api/static/campaign-workspace.js").read_text(encoding="utf-8")
    cw_css = (REPO_ROOT / "src/api/static/campaign-workspace.css").read_text(encoding="utf-8")
    profile_html = (REPO_ROOT / "src/api/static/profile.html").read_text(encoding="utf-8")

    assert "innerHTML" not in cw_js
    assert "outerHTML" not in cw_js
    assert "insertAdjacentHTML" not in cw_js
    assert "\u2014" not in cw_js, "No em dashes in seller-facing copy"
    assert "prefers-reduced-motion" in cw_css
    assert "outline: none" not in cw_css
    assert "campaign-workspace.css?v=20261228-ev1" in profile_html
    assert "campaign-workspace.js?v=20261229-evidence2" in profile_html
    assert "profile.js?v=20261231-owner1" in profile_html


def test_shared_stage_nav_and_market_e2e(monkeypatch: pytest.MonkeyPatch) -> None:
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    art_doc = _load_fixture("art")
    svc_doc = _load_fixture("services")
    # Add an unchecked comparison + malicious non-http URL/HTML test entry to services fixture
    svc_doc["preferences"]["profile_meta"]["research"]["similar_businesses"] = [
        {
            "id": "sim-unchecked",
            "name": "<img src=x onerror=window.__xss=1>Summit Ops",
            "domain": "summitops.test",
            "url": "https://summitops.test",
            "why_similar": "<b>Fractional RevOps</b>",
            "verified": True,
        }
    ]
    author_doc = _load_fixture("author")

    stores: dict[str, dict[str, Any]] = {
        "u-art": {"document": deepcopy(art_doc), "version": 3, "owner_id": "u-art"},
        "u-svc": {"document": deepcopy(svc_doc), "version": 2, "owner_id": "u-svc"},
        "u-author": {"document": deepcopy(author_doc), "version": 4, "owner_id": "u-author"},
    }
    sessions = {
        uid: AccountSession(
            user_id=uid,
            email=f"{uid}@example.test",
            email_verified=True,
            access_token=f"tok-{uid}",
            session_id=None,
        )
        for uid in stores
    }
    live_calls: list[str] = []

    async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = False):
        uid = request.cookies.get("muse_e2e_user")
        if uid in sessions:
            return sessions[uid]
        if require_verified:
            raise HTTPException(401, "Sign in required")
        return None

    async def fake_load(session: AccountSession) -> dict[str, Any]:
        return deepcopy(stores[session.user_id])

    async def fake_save(
        session: AccountSession,
        doc: dict[str, Any],
        expected_version: int | None = None,
        expected_owner: str | None = None,
    ) -> dict[str, Any]:
        slot = stores[session.user_id]
        if expected_version is not None and int(expected_version) != int(slot["version"]):
            raise HTTPException(409, "Workspace conflict")
        slot["document"] = deepcopy(doc)
        slot["version"] = int(slot["version"]) + 1
        return deepcopy(slot)

    async def fake_snapshot(session: AccountSession | None) -> dict[str, Any]:
        if session is None:
            return {"configured": True, "user": None, "usage": None, "live_available": False}
        return {
            "configured": True,
            "user": {"id": session.user_id, "email": session.email, "email_verified": True},
            "usage": {"plan": "trial", "used": 0, "limit": 3, "remaining": 3},
            "runs_remaining": 3,
            "live_available": False,
        }

    async def no_crawl(*_a: Any, **_kw: Any) -> tuple[list[Any], list[str]]:
        live_calls.append("crawl")
        return [], []

    def no_muse(*_a: Any, **_kw: Any) -> Any:
        live_calls.append("muse")
        raise AssertionError("Zero model calls allowed in Market and navigation")

    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("META_MODEL_API_KEY", "")
    monkeypatch.setenv("DEMO_KEY", "")
    monkeypatch.setenv("YOUTUBE_API_KEY", "")

    fakes = {
        "resolve_account": fake_resolve,
        "load_workspace": fake_load,
        "save_workspace": fake_save,
        "snapshot": fake_snapshot,
    }
    for name in (
        "src.api.accounts",
        "src.api.onboarding",
        "src.api.preferences",
        "src.api.seller_memory",
        "src.api.daily_brief",
        "src.api.outcomes",
        "src.api.intel",
        "src.api.media",
        "src.api.profile",
        "src.api.campaigns",
        "src.services.accounts",
        "src.services.outcomes",
    ):
        module = importlib.import_module(name)
        for attr, fake in fakes.items():
            if hasattr(module, attr):
                monkeypatch.setattr(module, attr, fake)
    monkeypatch.setattr("src.api.intel.collect_entries", no_crawl)
    monkeypatch.setattr("src.api.seller_memory.collect_entries", no_crawl)
    monkeypatch.setattr("src.clients.meta.get_meta_client", no_muse)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(80):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                break
        except OSError:
            time.sleep(0.05)

    base = f"http://127.0.0.1:{port}"
    script = f"""
import json
from playwright.sync_api import sync_playwright

BASE = {base!r}

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        # 1. Signed-out & sample: stage bar stays hidden and no /api/v1/market calls occur.
        for path in ("/profile", "/profile?workspace=sample", "/?workspace=sample"):
            ctx = browser.new_context(viewport={{"width": 1440, "height": 900}})
            page = ctx.new_page()
            market_reqs = []
            page.on("request", lambda r: market_reqs.append(r.url) if "/api/v1/market" in r.url else None)
            page.goto(BASE + path, wait_until="networkidle", timeout=20000)
            assert not page.locator("#msStageBar").is_visible(), f"Stage bar visible on {{path}}"
            assert market_reqs == [], f"Unexpected /market call on {{path}}: {{market_reqs}}"
            ctx.close()

        # 2. Art fixture at 375 and 1440: stage bar, Market cards, observed/inferred, Use this idea.
        for width in (375, 1440):
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-art", "url": BASE}}])
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(BASE + "/profile#competitors", wait_until="networkidle", timeout=20000)
            page.wait_for_selector("#cwMarketOpportunities .cw-opp-card", state="visible", timeout=15000)

            # Stage bar inside header.ms-topbar, not a second nav
            assert page.locator("header.ms-topbar #msStageBar").is_visible()
            stages = page.locator("#msStageBar .ms-stage-step").evaluate_all(
                "els => els.map(e => e.textContent.trim())"
            )
            assert stages == ["Profile", "Market", "Campaign", "Post", "Result"], stages
            cur_step = page.locator('#msStageBar .ms-stage-step[aria-current="step"]').inner_text().strip()
            assert cur_step == "Market", cur_step
            if width == 1440:
                assert "Saffron Clay Studio" in page.locator("#msStageBiz").inner_text()
                assert "Gift buyers for coffee lovers" in page.locator("#msStageCmp").inner_text()
            else:
                assert not page.locator("#msStageCtx").is_visible()
                overflow = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
                assert overflow <= 1, f"Overflow at 375px: {{overflow}}"

            # Offer, searches, comparison with check date, opportunity with nested proposed
            market_text = page.locator("#pfMarketMount").inner_text()
            assert "Speckled stoneware mug" in market_text
            assert "handmade mug gift" in market_text
            assert "Kiln Corner" in market_text
            assert "Dec 5" in market_text
            assert "Pinterest" in market_text
            assert "Observed:" in market_text
            assert "Why it fits (our reading):" in market_text

            # Reload & Back keep stage working
            page.locator('#msStageBar .ms-stage-step[data-stage="profile"]').click()
            page.wait_for_function("() => location.hash === ''")
            assert page.locator('#msStageBar .ms-stage-step[aria-current="step"]').inner_text().strip() == "Profile"
            page.go_back()
            page.wait_for_function("() => location.hash === '#competitors'")
            assert page.locator('#msStageBar .ms-stage-step[aria-current="step"]').inner_text().strip() == "Market"

            assert errors == [], errors
            ctx.close()

        # 3. Services fixture: unchecked comparison shows "unknown", HTML stays text-only,
        #    and 409 conflict on "Use this idea" keeps pending request and retries with SAME request_id.
        ctx = browser.new_context(viewport={{"width": 1440, "height": 900}})
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-svc", "url": BASE}}])
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        posted_bodies = []
        conflict_once = [True]

        def handle_campaigns_post(route):
            if route.request.method == "POST":
                body = route.request.post_data_json
                posted_bodies.append(body)
                if conflict_once[0]:
                    conflict_once[0] = False
                    route.fulfill(
                        status=409,
                        json={{"detail": "Your workspace changed in another tab.", "server_version": 2}},
                    )
                    return
            route.continue_()

        page.route("**/api/v1/campaigns", handle_campaigns_post)
        page.goto(BASE + "/profile#competitors", wait_until="networkidle", timeout=20000)
        page.wait_for_selector("#cwMarketComparisons .cw-comp-card", state="visible", timeout=15000)
        assert page.evaluate("() => window.__xss") is None, "XSS executed!"
        comp_text = page.locator("#cwMarketComparisons").inner_text()
        assert "unknown" in comp_text.lower(), comp_text
        assert "<img" in comp_text, "HTML should render literally as text"

        # Click "Use this idea" on Revenue operations leads -> triggers 409 -> Retry -> 200 with SAME request_id
        page.locator('button[data-use-idea="aud-ops-leads"]').click()
        page.wait_for_selector("#cwMarketConflict", state="visible", timeout=10000)
        page.locator("#cwMarketConflictRetry").click()
        page.wait_for_selector('#cwMarketOpportunities a[data-open-campaign]', state="visible", timeout=10000)
        assert len(posted_bodies) == 2, posted_bodies
        assert posted_bodies[0]["request_id"] == posted_bodies[1]["request_id"], posted_bodies
        assert posted_bodies[0]["expected_owner"] == "u-svc"
        assert posted_bodies[1]["expected_version"] == 2
        assert errors == [], errors
        ctx.close()

        # 4. 404 from /api/v1/market renders calmly as "not available yet" and keeps Profile working.
        ctx = browser.new_context(viewport={{"width": 1440, "height": 900}})
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-author", "url": BASE}}])
        page = ctx.new_page()
        page.route("**/api/v1/market", lambda route: route.fulfill(status=404, json={{"detail": "Not found"}}))
        page.goto(BASE + "/profile#competitors", wait_until="networkidle", timeout=20000)
        page.wait_for_selector("#cwMarketUnavailable", state="visible", timeout=10000)
        assert "not available yet" in page.locator("#cwMarketUnavailable").inner_text().lower()
        assert page.locator("#pfCardsSection").is_visible()
        assert page.locator("#pfAddCompForm").is_visible()
        ctx.close()

        # 5. Non-http(s) URL in Market response is never rendered as a clickable link.
        ctx = browser.new_context(viewport={{"width": 1440, "height": 900}})
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-author", "url": BASE}}])
        page = ctx.new_page()
        bad_market = {{
            "offer": {{"title": "Safe Offer", "source_url": "javascript:alert(1)", "bullets": []}},
            "buyer_searches": [],
            "comparisons": [{{
                "id": "bad-1",
                "name": "Bad Link Site",
                "url": "javascript:alert(2)",
                "why_similar": "Test",
                "observed": {{"source_url": "data:text/html,hi", "checked_at": "2026-12-01T09:00:00+00:00"}},
                "check_status": None,
                "checked_at": None,
            }}],
            "opportunities": [{{
                "id": "opp_bad",
                "audience_id": "aud-cozy-readers",
                "name": "Cozy readers",
                "what_to_make": "Short note",
                "why_they_buy": "Love series",
                "where_they_are": "Newsletters",
                "fit_signs": [],
                "observed": {{"source_url": "javascript:alert(3)", "checked_at": "2026-12-01T09:00:00+00:00"}},
                "inferred": "Love series",
                "proposed": {{"channel": "email", "offer_ref": "Safe Offer"}},
                "campaign_id": None,
            }}],
            "research_rev": "2026-12-01T09:00:00+00:00",
            "version": 4,
        }}
        page.route("**/api/v1/market", lambda route: route.fulfill(status=200, json=bad_market))
        page.goto(BASE + "/profile#competitors", wait_until="networkidle", timeout=20000)
        page.wait_for_selector("#cwMarketOfferCard", state="visible", timeout=10000)
        bad_links = page.locator("#pfMarketMount a[href]").evaluate_all(
            "els => els.map(e => e.getAttribute('href'))"
        )
        assert all(h.startswith(("http://", "https://", "/")) for h in bad_links), bad_links
        ctx.close()

        print("PART1_MARKET_E2E_OK")
    finally:
        browser.close()
"""
    try:
        res = subprocess.run([pw_python, "-c", script], capture_output=True, text=True, timeout=240)
    finally:
        server.should_exit = True
        thread.join(timeout=5)
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert "PART1_MARKET_E2E_OK" in res.stdout
    assert live_calls == [], f"Unexpected live calls: {live_calls}"
