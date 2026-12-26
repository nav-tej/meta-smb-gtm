# ruff: noqa: E501  (embedded Playwright scripts)
"""Part 2 E2E: Campaigns, Destinations, Editor Handoff, Results Continuity & Isolation.

Verifies every acceptance criterion in docs/launch/antigravity-campaign-workspace-dec09.md,
docs/launch/EXPLEE_UTILITY_SPRINT_DEC09.md, and docs/launch/CAMPAIGN_CONTRACT_DEC09.md
against a real local 127.0.0.1 FastAPI server with the synthetic art, services and author
fixtures, zero model calls, zero run debits, and zero external network traffic.
"""

from __future__ import annotations

import importlib
import json
import os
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
SHOTS_DIR = REPO_ROOT / "docs" / "launch" / "screenshots" / "campaign-workspace-dec09"


def _load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES_DIR / f"{name}.json").read_text(encoding="utf-8"))


def _start_campaign_server(
    monkeypatch: pytest.MonkeyPatch,
    stores: dict[str, dict[str, Any]],
    *,
    live_calls: list[str],
    research_live: bool = False,
):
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
        raise AssertionError("Zero model calls allowed in campaign workspace tests")

    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("META_MODEL_API_KEY", "")
    monkeypatch.setenv("DEMO_KEY", "")
    monkeypatch.setenv("YOUTUBE_API_KEY", "")
    monkeypatch.setenv("RESEARCH_RUN_LIVE", "true" if research_live else "false")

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
        "src.api.setup_steps",
        "src.api.starter_posts",
        "src.services.accounts",
        "src.services.outcomes",
        "src.services.starter_posts",
    ):
        module = importlib.import_module(name)
        for attr, fake in fakes.items():
            if hasattr(module, attr):
                monkeypatch.setattr(module, attr, fake)
    monkeypatch.setattr("src.api.intel.collect_entries", no_crawl)
    monkeypatch.setattr("src.api.seller_memory.collect_entries", no_crawl)
    monkeypatch.setattr("src.clients.meta.get_meta_client", no_muse)
    monkeypatch.setattr("src.api.campaigns._research_live", lambda: research_live)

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
    return f"http://127.0.0.1:{port}", server, thread


def test_five_action_journey_all_three_fixtures_375_and_1440_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """5-action journey from saved workspace to editable draft, export!=posted, Results & reload."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    capture = os.environ.get("CAPTURE_CAMPAIGN_SHOTS") == "1"
    if capture:
        SHOTS_DIR.mkdir(parents=True, exist_ok=True)

    stores: dict[str, dict[str, Any]] = {
        "u-art-375": {"document": _load_fixture("art"), "version": 3, "owner_id": "u-art-375"},
        "u-art-1440": {"document": _load_fixture("art"), "version": 3, "owner_id": "u-art-1440"},
        "u-svc-375": {"document": _load_fixture("services"), "version": 2, "owner_id": "u-svc-375"},
        "u-svc-1440": {
            "document": _load_fixture("services"),
            "version": 2,
            "owner_id": "u-svc-1440",
        },
        "u-auth-375": {"document": _load_fixture("author"), "version": 4, "owner_id": "u-auth-375"},
        "u-auth-1440": {
            "document": _load_fixture("author"),
            "version": 4,
            "owner_id": "u-auth-1440",
        },
    }
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=False
    )

    script = f"""
import json
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from playwright.sync_api import sync_playwright

BASE = {base!r}
CAPTURE = {capture!r}
SHOTS_DIR = Path({str(SHOTS_DIR)!r})

CLIPBOARD_FAILS = (
    "Object.defineProperty(navigator, 'clipboard', "
    "{{ value: {{ writeText: async () => {{ throw new Error('denied'); }} }}, configurable: true }});"
)

def check_no_overflow(page, label, width):
    ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    assert ov <= 2, f"Horizontal overflow on {{label}}@{{width}}: {{ov}}px"

journeys = []

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for width in (375, 1440):
            # --- 1. ART FIXTURE (Pinterest, missing photo -> add_photo, original photo preserved) ---
            uid = f"u-art-{{width}}"
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
            ctx.add_init_script("try {{ localStorage.setItem('muse.autoimport.tried.v1:" + uid + "', 'today,create'); }} catch (_) {{}}")
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            t0 = time.monotonic()
            actions = []

            page.goto(BASE + "/", wait_until="networkidle", timeout=20000)
            page.wait_for_selector("#msStageBar:not([hidden])", timeout=10000)
            check_no_overflow(page, "art home", width)

            # Action 1: Open Market via header stage bar
            page.locator('#msStageBar .ms-stage-step[data-stage="market"]').click()
            page.wait_for_selector("#cwMarketOpportunities .cw-opp-card", state="visible", timeout=15000)
            actions.append("Click Market in stage bar")
            check_no_overflow(page, "art market", width)
            if CAPTURE:
                page.screenshot(path=str(SHOTS_DIR / f"after-profile-market-{{width}}.png"), full_page=True)

            # Action 2: Open existing Gift buyers campaign from Market
            page.locator('a[data-open-campaign="cmp_a1b2c3d4e5f6"]').click()
            page.wait_for_selector('.cw-campaign-card[data-campaign-id="cmp_a1b2c3d4e5f6"]', state="visible", timeout=10000)
            actions.append("Click Open campaign on Gift buyers for coffee lovers")
            cmp_card = page.locator('.cw-campaign-card[data-campaign-id="cmp_a1b2c3d4e5f6"]')
            cmp_text = cmp_card.inner_text()
            assert "Speckled stoneware mug" in cmp_text
            assert "Pinterest" in cmp_text
            assert "45 min / week" in cmp_text
            primary = cmp_card.locator('a[data-next-action="add_photo"]')
            assert "Add a photo to post 2" in primary.inner_text()
            href = primary.get_attribute("href") or ""
            assert "post=art-post-2" in href and "campaign=cmp_a1b2c3d4e5f6" in href, href

            # Action 3: Click primary next_action to open editable draft
            primary.click()
            page.wait_for_selector("#postHook", state="visible", timeout=15000)
            page.wait_for_function("() => (document.getElementById('postHook')?.value || '').includes('speckles')")
            actions.append("Click Add a photo to post 2")
            elapsed_ms = round((time.monotonic() - t0) * 1000)
            assert len(actions) <= 5
            journeys.append({{"fixture": "art", "width": width, "actions": actions, "elapsed_ms": elapsed_ms}})

            # Verify campaign handoff id, Pinterest channel (NOT Instagram), 2:3 canvas, add-photo action
            q = parse_qs(urlsplit(page.url).query)
            assert q.get("campaign") == ["cmp_a1b2c3d4e5f6"], page.url
            assert q.get("post") == ["art-post-2"], page.url
            assert page.locator("#todayCampaignBar").is_visible()
            assert "Gift buyers for coffee lovers" in page.locator("#todayCampaignBar").inner_text()
            assert page.locator('[data-channel="pinterest"]').get_attribute("aria-pressed") == "true"
            assert page.locator('[data-channel="instagram"]').get_attribute("aria-pressed") == "false"
            assert page.evaluate("() => [document.getElementById('postCanvas').width, document.getElementById('postCanvas').height]") == [1080, 1620]
            assert page.locator("#noPhoto").is_visible(), "Missing photo post must show concrete Add photo action"
            check_no_overflow(page, "art editor", width)
            if CAPTURE:
                page.screenshot(path=str(SHOTS_DIR / f"after-editor-handoff-{{width}}.png"), full_page=True)

            # Edit caption, click Back to campaign, reload & return -> edits preserved!
            edited_caption = "Iron speckles appear when the kiln hits cone 6."
            page.fill("#postCaption", edited_caption)
            page.wait_for_timeout(150)
            page.locator("#backToCampaignLink").click()
            page.wait_for_selector('.cw-campaign-card[data-campaign-id="cmp_a1b2c3d4e5f6"]', state="visible", timeout=15000)
            assert "campaign=cmp_a1b2c3d4e5f6" in page.url

            # Open post 1 (which has original artwork photo) and verify photo is preserved
            page.locator('.cw-campaign-card[data-campaign-id="cmp_a1b2c3d4e5f6"] a[data-open-draft="art-post-1"]').click()
            page.wait_for_function("() => window.museDailySnapshot?.().setupPostId === 'art-post-1'", timeout=15000)
            snap1 = page.evaluate("() => window.museDailySnapshot()")
            assert snap1["channel"] == "pinterest", snap1
            assert snap1["campaignId"] == "cmp_a1b2c3d4e5f6", snap1
            assert snap1["postState"] == "posted", snap1
            assert page.evaluate("() => document.getElementById('noPhoto').hidden") is True

            # New campaign (Small cafe owners) links directly to Create with no research_off block
            page.locator('#msStageBar .ms-stage-step[data-stage="market"]').click()
            page.wait_for_selector('button[data-use-idea="aud-cafe-owners"]', state="visible", timeout=15000)
            page.locator('button[data-use-idea="aud-cafe-owners"]').click()
            cafe_card = page.locator('.cw-campaign-card[data-campaign-status="active"]', has_text="Small cafe owners")
            cafe_card.wait_for(state="visible", timeout=15000)
            assert cafe_card.locator('[data-blocked-by="research_off"]').count() == 0
            assert cafe_card.locator('a[data-next-action="prepare_draft"]').is_visible()
            assert errors == [], f"Art errors@{{width}}: {{errors}}"
            ctx.close()

            # --- 2. CONSULTANT FIXTURE (services, LinkedIn, create campaign from Market + Results link) ---
            uid = f"u-svc-{{width}}"
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
            ctx.add_init_script("try {{ localStorage.setItem('muse.autoimport.tried.v1:" + uid + "', 'today,create'); }} catch (_) {{}}")
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            t0 = time.monotonic()
            actions = []

            page.goto(BASE + "/", wait_until="networkidle", timeout=20000)
            page.wait_for_selector("#msStageBar:not([hidden])", timeout=10000)

            # Action 1: Open Market
            page.locator('#msStageBar .ms-stage-step[data-stage="market"]').click()
            page.wait_for_selector('button[data-use-idea="aud-ops-leads"]', state="visible", timeout=15000)
            actions.append("Click Market in stage bar")

            # Action 2: Choose Revenue operations leads -> Use this idea
            page.locator('button[data-use-idea="aud-ops-leads"]').click()
            ops_card = page.locator('.cw-campaign-card[data-campaign-status="active"]', has_text="Revenue operations leads")
            ops_card.wait_for(state="visible", timeout=15000)
            actions.append("Click Use this idea on Revenue operations leads")
            new_cmp_id = ops_card.get_attribute("data-campaign-id")
            assert new_cmp_id and new_cmp_id.startswith("cmp_")

            # Action 3: Click Write the first post -> editable LinkedIn draft for GTM audit
            ops_card.locator('a[data-next-action="prepare_draft"]').click()
            page.wait_for_selector("#postHook", state="visible", timeout=15000)
            page.wait_for_function("() => window.museDailySnapshot?.().product?.title === 'GTM audit'", timeout=15000)
            actions.append("Click Write the first post")
            elapsed_ms = round((time.monotonic() - t0) * 1000)
            assert len(actions) <= 5
            journeys.append({{"fixture": "services", "width": width, "actions": actions, "elapsed_ms": elapsed_ms}})

            svc_snap = page.evaluate("() => window.museDailySnapshot()")
            assert svc_snap["channel"] == "linkedin", svc_snap
            assert svc_snap["campaignId"] == new_cmp_id, svc_snap
            assert svc_snap["product"]["title"] == "GTM audit", svc_snap
            assert page.locator('[data-channel="linkedin"]').get_attribute("aria-pressed") == "true"
            assert page.locator("#todayCampaignBar").is_visible()
            check_no_overflow(page, "services editor", width)

            # Check existing Seed-stage founders log_result link carries all 4 params
            page.locator("#backToCampaignLink").click()
            page.wait_for_selector('.cw-campaign-card[data-campaign-id="cmp_b1c2d3e4f5a6"]', state="visible", timeout=15000)
            log_btn = page.locator('.cw-campaign-card[data-campaign-id="cmp_b1c2d3e4f5a6"] a[data-next-action="log_result"]')
            log_href = log_btn.get_attribute("href") or ""
            lq = parse_qs(urlsplit(log_href).query)
            assert lq.get("title") == ["GTM audit"], log_href
            assert lq.get("channel") == ["linkedin"], log_href
            assert lq.get("post") == ["svc-post-3"], log_href
            assert lq.get("campaign") == ["cmp_b1c2d3e4f5a6"], log_href
            assert errors == [], f"Services errors@{{width}}: {{errors}}"
            ctx.close()

            # --- 3. AUTHOR FIXTURE (Newsletter email, 3 states: Ready -> Copied != Posted -> Marked posted -> Results -> Second browser!) ---
            uid = f"u-auth-{{width}}"
            ctx = browser.new_context(viewport={{"width": width, "height": 900}}, accept_downloads=True)
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
            ctx.add_init_script("try {{ localStorage.setItem('muse.autoimport.tried.v1:" + uid + "', 'today,create'); }} catch (_) {{}}")
            ctx.add_init_script(CLIPBOARD_FAILS)
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            t0 = time.monotonic()
            actions = []

            page.goto(BASE + "/", wait_until="networkidle", timeout=20000)
            page.wait_for_selector("#msStageBar:not([hidden])", timeout=10000)

            # Action 1: Open Market
            page.locator('#msStageBar .ms-stage-step[data-stage="market"]').click()
            page.wait_for_selector('a[data-open-campaign="cmp_d1e2f3a4b5c6"]', state="visible", timeout=15000)
            actions.append("Click Market in stage bar")

            # Action 2: Open Cozy mystery readers campaign
            page.locator('a[data-open-campaign="cmp_d1e2f3a4b5c6"]').click()
            auth_card = page.locator('.cw-campaign-card[data-campaign-id="cmp_d1e2f3a4b5c6"]')
            auth_card.wait_for(state="visible", timeout=15000)
            actions.append("Click Open campaign on Cozy mystery readers")
            # Stale campaign shows review state
            stale_card = page.locator('.cw-campaign-card[data-campaign-id="cmp_e1f2a3b4c5d6"]')
            assert "Needs review" in stale_card.inner_text()
            assert stale_card.locator('a[data-next-action="review"]').is_visible()

            # Action 3: Click Finish post 1 of 3 -> Newsletter editor
            auth_card.locator('a[data-next-action="finish_draft"]').click()
            page.wait_for_function("() => window.museDailySnapshot?.().setupPostId === 'book-post-1'", timeout=15000)
            actions.append("Click Finish post 1 of 3")
            elapsed_ms = round((time.monotonic() - t0) * 1000)
            assert len(actions) <= 5
            journeys.append({{"fixture": "author", "width": width, "actions": actions, "elapsed_ms": elapsed_ms}})

            auth_snap = page.evaluate("() => window.museDailySnapshot()")
            assert auth_snap["channel"] == "email", auth_snap
            assert auth_snap["format"] == "text", auth_snap
            assert auth_snap["campaignId"] == "cmp_d1e2f3a4b5c6", auth_snap
            assert page.locator('[data-channel="email"]').get_attribute("aria-pressed") == "true"

            # State 1: Ready
            assert page.locator("#postedStatus").get_attribute("data-post-state") == "ready"
            assert "Ready" in page.locator("#postedStatus").inner_text()

            # Edit newsletter & export (.txt download since clipboard fails) -> State 2: Copied, NOT posted!
            custom_line = "Storm clouds gathered above Cedar Lighthouse."
            page.fill("#postCaption", custom_line)
            page.check("#reviewed")
            with page.expect_download() as dl_info:
                page.click("#getPost")
            dl_path = dl_info.value.path()
            dl_text = Path(dl_path).read_text(encoding="utf-8")
            assert custom_line in dl_text, dl_text
            assert "Chapter one opens in a storm" in dl_text, dl_text
            assert "email" in dl_info.value.suggested_filename, dl_info.value.suggested_filename

            assert page.locator("#postedStatus").get_attribute("data-post-state") == "copied"
            assert "not posted yet" in page.locator("#postedStatus").inner_text().lower()
            # Verify server still reports drafts_posted == 0 (export NEVER counts as posted!)
            cmp_after_export = page.evaluate(
                "async () => (await fetch('/api/v1/campaigns', {{ headers: {{ 'X-Muse-Owner': window.museAccount.getSnapshot().user.id }} }})).json()"
            )
            cozy_after_export = [v for v in cmp_after_export["campaigns"] if v["campaign"]["id"] == "cmp_d1e2f3a4b5c6"][0]
            assert cozy_after_export["drafts_posted"] == 0, cozy_after_export

            # Reload preserves edited newsletter copy + copied state + campaignId!
            page.reload(wait_until="networkidle", timeout=20000)
            page.wait_for_function("() => window.museDailySnapshot?.().setupPostId === 'book-post-1'", timeout=15000)
            assert custom_line in page.input_value("#postCaption")
            assert page.locator("#postedStatus").get_attribute("data-post-state") == "copied"
            assert page.locator("#todayCampaignBar").is_visible()

            # State 3: Explicitly mark posted -> server updated + Log result carries all 4 params
            page.check("#reviewed")
            with page.expect_response(
                lambda r: "/api/v1/setup/posts/book-post-1/posted" in r.url and r.request.method == "POST",
                timeout=10000,
            ) as posted_resp:
                page.click("#markPosted")
            assert posted_resp.value.status == 200
            assert page.locator("#postedStatus").get_attribute("data-post-state") == "posted"
            assert "You marked posted" in page.locator("#postedStatus").inner_text()

            log_link = page.locator("#logResultLink")
            log_href = log_link.get_attribute("href") or ""
            lq = parse_qs(urlsplit(log_href).query)
            assert lq.get("post") == ["book-post-1"], log_href
            assert lq.get("campaign") == ["cmp_d1e2f3a4b5c6"], log_href
            assert lq.get("channel") == ["email"], log_href

            # Open Results via log link, save result, verify campaign badge on Results
            log_link.click()
            page.wait_for_function("() => document.getElementById('pgLogModal')?.open === true", timeout=15000)
            page.wait_for_selector("#pgModalCampaignNote:not([hidden])", timeout=10000)
            assert "Cozy mystery readers" in page.locator("#pgModalCampaignNote").inner_text()
            assert page.input_value("#pgFormChannel") == "email"
            page.fill("#pgGoalCount", "3")
            page.fill("#pgFormRevenue", "45")
            with page.expect_response(
                lambda r: r.url.endswith("/api/v1/outcomes") and r.request.method == "POST",
                timeout=10000,
            ) as out_resp:
                page.click("#pgSubmitBtn")
            assert out_resp.value.status == 200
            page.wait_for_selector('#pgTimelineList a[data-result-campaign-id="cmp_d1e2f3a4b5c6"]', state="visible", timeout=10000)
            assert "Campaign: Cozy mystery readers" in page.locator("#pgTimelineList").inner_text()
            check_no_overflow(page, "author results", width)
            if CAPTURE:
                page.screenshot(path=str(SHOTS_DIR / f"after-results-{{width}}.png"), full_page=True)
            assert errors == [], f"Author errors@{{width}}: {{errors}}"
            ctx.close()

            # Second fresh authenticated browser context sees updated campaign progress & next action!
            ctx2 = browser.new_context(viewport={{"width": width, "height": 900}})
            ctx2.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
            page2 = ctx2.new_page()
            page2.goto(BASE + "/profile?campaign=cmp_d1e2f3a4b5c6#campaigns", wait_until="networkidle", timeout=20000)
            c2 = page2.locator('.cw-campaign-card[data-campaign-id="cmp_d1e2f3a4b5c6"]')
            c2.wait_for(state="visible", timeout=15000)
            assert "1 of 3 marked posted · 1 logged" in c2.inner_text()
            assert "Finish post 2 of 3" in c2.locator('a[data-next-action="finish_draft"]').inner_text()
            assert c2.locator('li[data-draft-id="book-post-1"][data-draft-state="posted"]').is_visible()
            assert c2.locator('li[data-draft-id="book-post-2"][data-draft-state="ready"]').is_visible()
            ctx2.close()

        print("JOURNEYS_JSON:" + json.dumps(journeys))
        print("FIVE_ACTION_E2E_OK")
    finally:
        browser.close()
"""
    try:
        res = subprocess.run([pw_python, "-c", script], capture_output=True, text=True, timeout=300)
    finally:
        server.should_exit = True
        thread.join(timeout=5)
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert "FIVE_ACTION_E2E_OK" in res.stdout
    assert live_calls == [], f"Unexpected live calls: {live_calls}"
    if capture:
        for line in res.stdout.splitlines():
            if line.startswith("JOURNEYS_JSON:"):
                print(line)


def test_campaign_lifecycle_destinations_conflicts_past_posts_and_upstream_edits_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pause/Resume/Archive, channel edit preserves drafts, destinations XSS/kind/DELETE body, 409, past_posts."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    art_doc = _load_fixture("art")
    # Add a retained past_posts draft + an untrusted stored destination (unknown kind/elig + HTML)
    art_doc["preferences"]["profile_meta"]["research"]["past_posts"] = [
        {
            "id": "art-past-post-0",
            "variant_index": 1,
            "channel": "pinterest",
            "format": "pin",
            "hook": "Last season stoneware batch",
            "caption": "Kept from an earlier setup run.",
            "cta": "Visit shop.",
            "photo_url": "/samples/fixture-mug.webp",
            "offer_ref": "Speckled stoneware mug",
            "audience_id": "aud-gift-buyers",
            "audience_name": "Gift buyers for coffee lovers",
            "posted": True,
            "posted_at": "2026-11-28T10:00:00+00:00",
        }
    ]
    art_doc["campaigns"][0]["destinations"] = [
        {
            "id": "dst_0123456789ab",
            "url": "https://makers.test/holiday-thread",
            "kind": "future_kind_v2",
            "name": "<img src=x onerror=window.__dstXss=1>Makers Thread",
            "fit_reason": "<b>Gift buyers browse here</b>",
            "how_to_take_part": "<script>window.__dstXss=2</script>Post on Friday",
            "eligibility": "future_elig_v2",
            "added_by": "seller",
            "added_at": "2026-12-03T10:00:00+00:00",
        }
    ]
    # Add one profile memory entry so we can test upstream profile edit never rewrites drafts
    art_doc["preferences"]["memory_entries"] = [
        {
            "id": "obs-art-mug",
            "key": "offer.item.1",
            "label": "Product",
            "value": "Speckled stoneware mug",
            "title": "Speckled stoneware mug",
            "kind": "observation",
            "source": "shop_scan",
            "source_url": "https://saffronclay.test/shop",
            "status": "proposed",
            "confidence": "observed",
        }
    ]

    stores = {"u-life": {"document": art_doc, "version": 5, "owner_id": "u-life"}}
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=True
    )

    script = f"""
import json
from playwright.sync_api import sync_playwright

BASE = {base!r}

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        ctx = browser.new_context(viewport={{"width": 1440, "height": 900}})
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-life", "url": BASE}}])
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        patch_conflict_once = [True]
        delete_bodies = []

        def intercept_campaigns(route):
            req = route.request
            if req.method == "PATCH" and patch_conflict_once[0]:
                patch_conflict_once[0] = False
                route.fulfill(
                    status=409,
                    json={{"detail": "Your workspace changed in another tab.", "server_version": 5}},
                )
                return
            if req.method == "DELETE" and "/destinations/" in req.url:
                delete_bodies.append(req.post_data_json)
            route.continue_()

        page.route("**/api/v1/campaigns/**", intercept_campaigns)

        page.goto(BASE + "/profile#campaigns", wait_until="networkidle", timeout=20000)
        card = page.locator('.cw-campaign-card[data-campaign-id="cmp_a1b2c3d4e5f6"]')
        card.wait_for(state="visible", timeout=15000)

        # 1. Retained past_posts entry is visible & linked
        assert card.locator('li[data-draft-id="art-past-post-0"]').is_visible()
        assert "From earlier run" in card.locator('li[data-draft-id="art-past-post-0"]').inner_text()

        # 2. Untrusted destination renders text-only, unknown kind -> Other, unknown eligibility -> unknown
        assert page.evaluate("() => window.__dstXss") is None, "Destination XSS executed!"
        dst_row = card.locator('li[data-destination-id="dst_0123456789ab"]')
        assert "<img" in dst_row.inner_text()
        assert "<b>Gift buyers" in dst_row.inner_text()
        assert "<script>" in dst_row.inner_text()
        assert dst_row.locator("[data-dest-kind]").inner_text().strip() == "Other"
        assert "unknown" in dst_row.locator("[data-dest-eligibility]").inner_text().lower()

        # 3. Add a destination (refuse private URL first, then save valid public URL)
        card.locator('button[data-add-dest-toggle="cmp_a1b2c3d4e5f6"]').click()
        dform = card.locator('form[data-dest-form="cmp_a1b2c3d4e5f6"]')
        dform.locator('input[name="url"]').fill("http://localhost:8000/admin")
        dform.locator('button[type="submit"]').click()
        dform.locator('[data-dest-error="cmp_a1b2c3d4e5f6"]').wait_for(state="visible", timeout=5000)
        assert "public web address" in dform.locator('[data-dest-error="cmp_a1b2c3d4e5f6"]').inner_text().lower()

        dform.locator('input[name="url"]').fill("claysguild.test/events#spring")
        dform.locator('input[name="name"]').fill("Clay Guild Events")
        dform.locator('select[name="kind"]').select_option("event")
        dform.locator('input[name="fit_reason"]').fill("Ceramics gift shoppers")
        dform.locator('input[name="how_to_take_part"]').fill("Submit to calendar")
        dform.locator('button[type="submit"]').click()
        page.wait_for_function("() => document.querySelectorAll('.cw-dest-row').length === 2", timeout=10000)
        assert "Clay Guild Events" in card.inner_text()

        # 4. Remove destination sends JSON body with expected_owner & expected_version
        dst_row.locator('button[data-remove-dest="dst_0123456789ab"]').click()
        page.wait_for_function("() => document.querySelectorAll('.cw-dest-row').length === 1", timeout=10000)
        assert len(delete_bodies) == 1, delete_bodies
        assert delete_bodies[0]["expected_owner"] == "u-life", delete_bodies
        assert isinstance(delete_bodies[0]["expected_version"], int), delete_bodies

        # 5. Pause (hits 409 once -> Retry my change succeeds), Resume, Archive, Resume
        card.locator('button[data-campaign-action="pause"]').click()
        page.wait_for_selector("#cwCampaignConflict", state="visible", timeout=10000)
        page.locator("#cwCampaignConflictRetry").click()
        page.wait_for_selector('.cw-campaign-card[data-campaign-id="cmp_a1b2c3d4e5f6"][data-campaign-status="paused"]', timeout=10000)
        assert card.locator('a[data-campaign-primary]').count() == 0

        card.locator('button[data-campaign-action="resume"]').click()
        page.wait_for_selector('.cw-campaign-card[data-campaign-id="cmp_a1b2c3d4e5f6"][data-campaign-status="active"]', timeout=10000)

        # Edit campaign settings (channel -> instagram) never rewrites existing Pinterest draft
        card.locator('button[data-campaign-settings-btn="cmp_a1b2c3d4e5f6"]').click()
        sform = card.locator('form[data-campaign-settings-form="cmp_a1b2c3d4e5f6"]')
        sform.locator('select[name="channel"]').select_option("instagram")
        sform.locator('input[name="weekly_minutes"]').fill("60")
        sform.locator('button[type="submit"]').click()
        page.wait_for_selector('.cw-campaign-card[data-campaign-id="cmp_a1b2c3d4e5f6"][data-campaign-channel="instagram"]', timeout=10000)
        assert "60 min / week" in card.inner_text()
        assert "Pinterest" in card.locator('li[data-draft-id="art-post-2"]').inner_text()

        # Archive -> appears in Archived details -> Resume
        card.locator('button[data-campaign-action="archive"]').click()
        page.wait_for_selector("#cwArchivedCampaigns", state="visible", timeout=10000)
        page.locator("#cwArchivedCampaigns summary").click()
        page.locator('#cwArchivedCampaigns button[data-campaign-action="resume"]').click()
        page.wait_for_selector('.cw-campaign-card[data-campaign-id="cmp_a1b2c3d4e5f6"][data-campaign-status="active"]', timeout=10000)

        # 6. Upstream Profile edit stays version-synced and never rewrites campaign drafts
        entry_li = page.locator('#pfCardsGrid .pf-entry[data-entry-id="obs-art-mug"]')
        entry_li.locator('[data-entry-action="edit"]').click()
        entry_li.locator(".pf-entry-editor input").fill("Speckled stoneware mug (revised)")
        with page.expect_response(lambda r: "/api/v1/profile/entries/obs-art-mug" in r.url, timeout=10000) as pr:
            entry_li.locator(".pf-entry-editor button.pf-btn-primary").click()
        assert pr.value.status == 200
        # Draft text is untouched
        assert "Why speckles happen" in card.locator('li[data-draft-id="art-post-2"]').inner_text()

        assert errors == [], errors
        ctx.close()
        print("LIFECYCLE_DESTINATIONS_OK")
    finally:
        browser.close()
"""
    try:
        res = subprocess.run([pw_python, "-c", script], capture_output=True, text=True, timeout=240)
    finally:
        server.should_exit = True
        thread.join(timeout=5)
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert "LIFECYCLE_DESTINATIONS_OK" in res.stdout
    assert live_calls == [], f"Unexpected live calls: {live_calls}"


def test_account_isolation_and_stale_response_guard_e2e(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mutation #4 guard: delayed response from Account A never renders after switching to Account B."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    stores = {
        "acct-a": {"document": _load_fixture("art"), "version": 3, "owner_id": "acct-a"},
        "acct-b": {"document": _load_fixture("services"), "version": 2, "owner_id": "acct-b"},
    }
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=False
    )

    script = f"""
import threading
from playwright.sync_api import sync_playwright

BASE = {base!r}

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        ctx = browser.new_context(viewport={{"width": 1440, "height": 900}})
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": "acct-a", "url": BASE}}])
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        # First load Account A normally
        page.goto(BASE + "/profile#campaigns", wait_until="networkidle", timeout=20000)
        page.wait_for_selector('.cw-campaign-card[data-campaign-id="cmp_a1b2c3d4e5f6"]', state="visible", timeout=15000)
        assert "Saffron Clay Studio" in page.locator("#msStageBiz").inner_text()

        # Intercept Account A's slow /api/v1/campaigns & /api/v1/market while switching to Account B
        delayed_a_payload_campaigns = page.evaluate(
            "async () => (await fetch('/api/v1/campaigns', {{ headers: {{ 'X-Muse-Owner': 'acct-a' }} }})).json()"
        )
        delayed_a_payload_market = page.evaluate(
            "async () => (await fetch('/api/v1/market', {{ headers: {{ 'X-Muse-Owner': 'acct-a' }} }})).json()"
        )

        # Trigger a delayed Account A sync in JS, then immediately switch to Account B before it settles
        page.evaluate(
            '''([aMarket, aCampaigns]) => {{
                const origFetch = window.fetch;
                let releaseA = null;
                window.__releaseDelayedA = () => {{ if (releaseA) releaseA(); }};
                let interceptOnce = 2;
                window.fetch = function(url, init) {{
                    const u = typeof url === 'string' ? url : (url?.url || '');
                    const owner = new Headers(init?.headers || {{}}).get('X-Muse-Owner');
                    if (owner === 'acct-a' && interceptOnce > 0 && (u.includes('/api/v1/market') || u.includes('/api/v1/campaigns'))) {{
                        interceptOnce -= 1;
                        return new Promise((resolve) => {{
                            const prev = releaseA;
                            releaseA = () => {{
                                if (prev) prev();
                                resolve(new Response(JSON.stringify(u.includes('/market') ? aMarket : aCampaigns), {{
                                    status: 200,
                                    headers: {{ 'Content-Type': 'application/json' }},
                                }}));
                            }};
                        }});
                    }}
                    return origFetch.apply(this, arguments);
                }};
                // Start an in-flight Account A sync whose responses are held
                window.museCampaignWorkspace.sync({{
                    ownerId: 'acct-a',
                    doc: {{}},
                    version: 3,
                    bizName: 'Saffron Clay Studio',
                }});
            }}''',
            [delayed_a_payload_market, delayed_a_payload_campaigns],
        )

        # Switch browser session cookie to Account B and refresh account
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": "acct-b", "url": BASE}}])
        page.evaluate("() => window.museAccount.refresh()")
        page.wait_for_selector('.cw-campaign-card[data-campaign-id="cmp_b1c2d3e4f5a6"]', state="visible", timeout=15000)

        # Now release Account A's stale in-flight responses!
        page.evaluate("() => window.__releaseDelayedA && window.__releaseDelayedA()")
        page.wait_for_timeout(400)

        # Verify ZERO data from Account A rendered anywhere in Account B
        body_text = page.locator("body").inner_text()
        for leaked in ("Saffron Clay Studio", "Speckled stoneware mug", "Gift buyers for coffee lovers", "Kiln Corner"):
            assert leaked not in body_text, f"Leaked Account A term {{leaked!r}} into Account B!"
        assert "Northside Advice" in page.locator("#msStageBiz").inner_text()
        assert "Seed-stage founders" in page.locator("#pfCampaignsMount").inner_text()

        # Verify signed-out visitor sees none of A or B
        ctx.clear_cookies()
        page.evaluate("() => window.museAccount.refresh()")
        page.wait_for_selector("#pfGuestNotice:not([hidden])", timeout=10000)
        assert not page.locator("#msStageBar").is_visible()
        assert not page.locator("#pfCampaignsMount").is_visible()
        signed_out_text = page.locator("body").inner_text()
        for leaked in ("Saffron Clay Studio", "Northside Advice", "Seed-stage founders", "Gift buyers"):
            assert leaked not in signed_out_text, f"Signed-out leaked {{leaked!r}}"

        # Verify sample mode stays explicitly separate
        page.goto(BASE + "/profile?workspace=sample", wait_until="networkidle", timeout=20000)
        assert not page.locator("#msStageBar").is_visible()
        assert "Sample shop" in page.locator("#pfEyebrow").inner_text()
        sample_text = page.locator("body").inner_text()
        for leaked in ("Saffron Clay Studio", "Northside Advice", "Seed-stage founders", "Gift buyers"):
            assert leaked not in sample_text, f"Sample mode leaked {{leaked!r}}"

        assert errors == [], errors
        ctx.close()
        print("ISOLATION_STALE_GUARD_OK")
    finally:
        browser.close()
"""
    try:
        res = subprocess.run([pw_python, "-c", script], capture_output=True, text=True, timeout=180)
    finally:
        server.should_exit = True
        thread.join(timeout=5)
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert "ISOLATION_STALE_GUARD_OK" in res.stdout
    assert live_calls == [], f"Unexpected live calls: {live_calls}"
