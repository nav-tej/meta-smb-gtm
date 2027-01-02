# ruff: noqa: E501  (embedded Playwright scripts)
"""Browser E2E tests for removing watched sites on /profile and setup's Market step revisit.

Runs against a local 127.0.0.1 uvicorn server with Supabase faked, at both 375 x 812 and
1440 x 900 viewports:
- /profile "Sites you watch": every watched site has an outline/text (never filled) Remove
  button with accessible name "Remove <site name>".
- Clicking Remove sends POST /api/v1/competitors/saved/remove with {urls: [<url>]} and
  X-Muse-Owner set to the owner the page loaded for, removes the row, shows
  "<site name> removed from your watchlist.", publishes muse:workspace-version so the next
  context save has zero 409s and does not resurrect the removed site.
- A 409 gets one retry after a fresh workspace read. Both screens remove saved aliases
  together while preserving different paths and queries on the same host.
- Any other failure keeps the row and says "We couldn't remove <site name>. Try again."
- An account or mode switch mid-request ignores the late response and leaves the new view
  untouched.
- Setup's Market step on a revisit (both reload and same-session Back): "Not similar" or
  unticking "Watch for changes (free)" on a saved site removes it on Continue; a never-saved
  site makes no remove call.
"""

from __future__ import annotations

import importlib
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
STATIC = REPO_ROOT / "src" / "api" / "static"


def test_remove_site_assets_and_copy_guards() -> None:
    """Version pins are bumped on every loading page and seller copy has no Muse or em dashes."""
    profile_html = (STATIC / "profile.html").read_text(encoding="utf-8")
    welcome_html = (STATIC / "welcome.html").read_text(encoding="utf-8")
    index_html = (STATIC / "index.html").read_text(encoding="utf-8")
    profile_js = (STATIC / "profile.js").read_text(encoding="utf-8")
    welcome_js = (STATIC / "welcome.js").read_text(encoding="utf-8")

    assert "profile.js?v=20270102-site1" in profile_html
    assert "welcome.js?v=20270102-site1" in welcome_html
    assert "welcome.js?v=20270102-site1" in index_html

    assert "removed from your watchlist." in profile_js
    assert "We couldn't remove ${siteName}. Try again." in profile_js
    assert "`Remove ${siteName}`" in profile_js
    assert "\u2014" not in profile_js
    assert "/api/v1/competitors/saved/remove" in welcome_js


def _make_base_profile_doc(
    uid: str,
    biz_name: str,
    competitors: list[dict[str, Any]],
    *,
    include_pref_entries: bool = True,
) -> dict[str, Any]:
    prefs: dict[str, Any] = {
        "goal": "More sales",
        "weekly_time_minutes": 45,
        "memory_entries": [
            {
                "id": f"obs-item-{uid}",
                "key": "offer.item.1",
                "label": "Main item",
                "value": f"Handcrafted goods by {biz_name}",
                "title": f"Handcrafted goods by {biz_name}",
                "kind": "observation",
                "source": "shop_scan",
                "source_url": f"https://{uid}.test/",
                "status": "accepted",
                "confidence": "observed",
            }
        ],
    }
    if include_pref_entries:
        prefs["competitor_entries"] = [
            {
                "name": c["name"],
                "url": c["url"],
                "role": "similar_audience",
                "rationale": c.get("rationale", ""),
                "reason": c.get("reason", ""),
                "selected": True,
            }
            for c in competitors
        ]
    return {
        "onboarding": {
            "business_name": biz_name,
            "business_type": "products",
            "creator_kind": "art",
            "website_url": f"https://{uid}.test",
            "shop_urls": [f"https://{uid}.test"],
            "completed_at": "2026-12-20T10:00:00Z",
            "competitors": deepcopy(competitors),
            "goal": "sales",
        },
        "preferences": prefs,
    }


def _make_setup_revisit_doc(
    uid: str,
    *,
    saved_competitors: list[dict[str, Any]],
    similar_businesses: list[dict[str, Any]],
    completed_at: str | None = None,
    posts_completed_at: str | None = None,
) -> dict[str, Any]:
    research: dict[str, Any] = {
        "started_at": "2026-12-30T10:00:00Z",
        "market_completed_at": "2026-12-30T10:02:00Z",
        "offer": {
            "title": "Hand-poured stoneware mugs",
            "bullets": [
                {"text": "Wheel-thrown ceramic mugs", "source_url": f"https://{uid}.test/"}
            ],
        },
        "buyer_searches": [
            {"phrase": "handmade ceramic mug", "why": "Direct buyer search"},
        ],
        "similar_businesses": deepcopy(similar_businesses),
        "audiences": [
            {
                "id": "aud-1",
                "name": "Morning coffee ritual buyers",
                "why_they_buy": "Want sturdy handmade mugs",
                "where_they_are": ["Instagram"],
            }
        ],
        "presets": {},
    }
    if posts_completed_at:
        research["posts_completed_at"] = posts_completed_at
    prefs: dict[str, Any] = {
        "profile_meta": {"research": research},
        "memory_entries": [
            {
                "id": "setup-run-offer-summary",
                "key": "offer.summary",
                "label": "Your offer",
                "value": "Hand-poured stoneware mugs",
                "title": "Hand-poured stoneware mugs",
                "kind": "observation",
                "source": "shop_scan",
                "source_url": f"https://{uid}.test/",
                "status": "accepted",
                "confidence": "observed",
            }
        ],
    }
    if saved_competitors:
        prefs["competitor_entries"] = [
            {
                "name": c["name"],
                "url": c["url"],
                "role": "similar_audience",
                "rationale": "",
                "reason": "Saved from setup",
                "selected": True,
            }
            for c in saved_competitors
        ]
    onb: dict[str, Any] = {
        "business_name": "Oak & Kiln",
        "business_type": "products",
        "creator_kind": "art",
        "website_url": f"https://{uid}.test",
        "shop_urls": [f"https://{uid}.test"],
        "competitors": deepcopy(saved_competitors),
        "goal": "sales",
    }
    if completed_at:
        onb["completed_at"] = completed_at
    return {"onboarding": onb, "preferences": prefs}


def _start_local_server(
    monkeypatch: pytest.MonkeyPatch,
    stores: dict[str, dict[str, Any]],
    *,
    research_run_live: bool = False,
) -> tuple[str, list[tuple[str, list[str]]], uvicorn.Server, threading.Thread]:
    sessions = {
        uid: AccountSession(
            user_id=uid,
            email=f"{uid}@remove-ui.test",
            email_verified=True,
            access_token="tok",
            session_id=None,
        )
        for uid in stores
    }
    forgotten: list[tuple[str, list[str]]] = []

    async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = False):
        uid = request.cookies.get("muse_e2e_user")
        if uid in sessions:
            return sessions[uid]
        if require_verified:
            raise HTTPException(401, "Sign in required")
        return None

    async def fake_load(session: AccountSession) -> dict[str, Any]:
        return deepcopy(stores[session.user_id])

    async def fake_save(session, doc, expected_version=None, expected_owner=None):
        slot = stores[session.user_id]
        if expected_owner and expected_owner != session.user_id:
            raise HTTPException(409, "Workspace owner mismatch")
        if expected_version is not None and int(expected_version) != int(slot["version"]):
            raise HTTPException(409, "Workspace version conflict")
        slot["document"] = deepcopy(doc)
        slot["version"] = int(slot["version"]) + 1
        return deepcopy(slot)

    async def fake_snapshot(session: AccountSession | None) -> dict[str, Any]:
        if session is None:
            return {"configured": True, "user": None, "usage": None, "live_available": False}
        return {
            "configured": True,
            "user": {"id": session.user_id, "email": session.email, "email_verified": True},
            "usage": {"plan": "starter", "used": 0, "limit": 3, "remaining": 3},
            "runs_remaining": 3,
            "live_available": False,
        }

    async def fake_forget(user_id: str, site_urls: Any) -> dict[str, Any]:
        urls = [str(u) for u in site_urls]
        forgotten.append((user_id, urls))
        return {"deleted": len(urls)}

    async def no_crawl(*_args: Any, **_kwargs: Any) -> tuple[list[Any], list[str]]:
        return [], []

    def no_muse(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("no live Muse calls in this test")

    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("META_MODEL_API_KEY", "")
    monkeypatch.setenv("DEMO_KEY", "")
    monkeypatch.setenv("RESEARCH_RUN_LIVE", "true" if research_run_live else "false")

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
        "src.services.accounts",
        "src.services.outcomes",
    ):
        module = importlib.import_module(name)
        for attr, fake in fakes.items():
            if hasattr(module, attr):
                monkeypatch.setattr(module, attr, fake)

    monkeypatch.setattr("src.services.watchlist_store.forget_sites", fake_forget)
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
    return f"http://127.0.0.1:{port}", forgotten, server, thread


def test_profile_remove_site_flows_e2e(monkeypatch: pytest.MonkeyPatch) -> None:
    """Profile remove button at 375x812 and 1440x900: remove + context save with zero 409s,
    409 one-retry after fresh read, failure keeps row with retry copy, mid-request account and
    mode switch leave the new view untouched."""
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    stores: dict[str, dict[str, Any]] = {}
    for vp in ("mobile", "desktop"):
        # Primary remove + context save (sites in onboarding only to also verify fallback sync)
        stores[f"rm-ok-{vp}"] = {
            "document": _make_base_profile_doc(
                f"rm-ok-{vp}",
                "Cedar Goods",
                [
                    {"name": "Cedar Studio", "url": "https://cedarstudio.test"},
                    {"name": "Loom Craft", "url": "https://loomcraft.test"},
                ],
                include_pref_entries=(vp == "desktop"),
            ),
            "version": 2,
            "owner_id": f"rm-ok-{vp}",
        }
        # 409 retry account
        stores[f"rm-409-{vp}"] = {
            "document": _make_base_profile_doc(
                f"rm-409-{vp}",
                "Alder Shop",
                [
                    {"name": "Pine Press", "url": "https://pinepress.test/Shop?ref=East"},
                    {"name": "Pine Books", "url": "https://pinepress.test/shop?ref=East"},
                    {"name": "Pine Goods", "url": "https://pinepress.test/Shop?ref=east"},
                    {"name": "Pine Arts", "url": "https://pinepress.test/Shop?ref=East/"},
                    {"name": "Birch Studio", "url": "https://birchstudio.test"},
                ],
            ),
            "version": 4,
            "owner_id": f"rm-409-{vp}",
        }
        # A single Profile row can represent distinct saved addresses in the two lists.
        prefs = stores[f"rm-409-{vp}"]["document"]["preferences"]
        prefs["competitor_entries"][0]["url"] = "https://www.pinepress.test/Shop/?ref=East#top"
        # Mid-request switch accounts
        stores[f"rm-sw-a-{vp}"] = {
            "document": _make_base_profile_doc(
                f"rm-sw-a-{vp}",
                "Account A",
                [
                    {"name": "Maple Loom", "url": "https://mapleloom.test"},
                    {"name": "Spruce Ink", "url": "https://spruceink.test"},
                ],
            ),
            "version": 3,
            "owner_id": f"rm-sw-a-{vp}",
        }
        stores[f"rm-sw-b-{vp}"] = {
            "document": _make_base_profile_doc(
                f"rm-sw-b-{vp}",
                "Account B",
                [
                    {"name": "River Clay", "url": "https://riverclay.test"},
                    {"name": "North Kiln", "url": "https://northkiln.test"},
                ],
            ),
            "version": 5,
            "owner_id": f"rm-sw-b-{vp}",
        }
        # Mode switch mid-request account
        stores[f"rm-mode-{vp}"] = {
            "document": _make_base_profile_doc(
                f"rm-mode-{vp}",
                "Mode Switch Shop",
                [
                    {"name": "Stoneware Co", "url": "https://stonewareco.test"},
                ],
            ),
            "version": 2,
            "owner_id": f"rm-mode-{vp}",
        }

    base_url, forgotten, server, thread = _start_local_server(monkeypatch, stores)
    try:
        script = f"""
import json
from playwright.sync_api import sync_playwright

BASE = {base_url!r}
VIEWPORTS = [("mobile", 375, 812), ("desktop", 1440, 900)]

def is_unfilled(page, locator):
    return locator.evaluate('''(el) => {{
        const s = getComputedStyle(el);
        const m = (s.backgroundColor.match(/[0-9.]+/g) || []).map(Number);
        const [r, g, b, a = 1] = m;
        return a === 0 || (r > 235 && g > 235 && b > 235);
    }}''')

with sync_playwright() as p:
    browser = p.chromium.launch()
    for vp_name, width, height in VIEWPORTS:
        # 1) Remove a site + immediate context save (0 409s, no resurrection) + failure keeps row
        ctx = browser.new_context(viewport={{"width": width, "height": height}})
        uid = f"rm-ok-{{vp_name}}"
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
        page = ctx.new_page()
        errors = []
        remove_reqs = []
        memory_puts = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route(lambda u: not u.startswith(BASE) and not u.startswith("data:"), lambda r: r.abort())

        def on_req(req):
            if req.method == "POST" and "/api/v1/competitors/saved/remove" in req.url:
                remove_reqs.append((req.headers.get("x-muse-owner"), req.headers.get("content-type"), req.post_data))

        def on_resp(resp):
            if resp.request.method == "PUT" and "/api/v1/seller-memory" in resp.url:
                memory_puts.append(resp.status)

        page.on("request", on_req)
        page.on("response", on_resp)

        page.goto(BASE + "/profile", wait_until="networkidle", timeout=20000)
        page.wait_for_selector("#pfCompList .pf-comp-card", timeout=15000)
        assert page.locator("#pfCompList .pf-comp-card").count() == 2, vp_name

        # No horizontal overflow
        sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        assert sw <= iw + 1, f"{{vp_name}} overflow: {{sw}} > {{iw}}"

        # Accessible name + never filled
        rm_cedar = page.locator("#pfCompList").get_by_role("button", name="Remove Cedar Studio")
        rm_loom = page.locator("#pfCompList").get_by_role("button", name="Remove Loom Craft")
        assert rm_cedar.is_visible() and rm_loom.is_visible(), vp_name
        assert is_unfilled(page, rm_cedar), f"{{vp_name}} remove button must not be filled"
        assert is_unfilled(page, rm_loom), f"{{vp_name}} remove button must not be filled"

        # Another tab can add a site after this page loaded. The immediate context save
        # below must not drop that site when adopting the removal's newer version.
        expected_rows = 1
        if vp_name == "desktop":
            other = ctx.request.put(BASE + "/api/v1/competitors/saved",
                headers={{"X-Muse-Owner": uid}},
                data={{"competitor_url": "https://westink.test", "name": "West Ink"}})
            assert other.ok
            expected_rows = 2

        # Click Remove Cedar Studio
        rm_cedar.click()
        page.wait_for_function("!document.querySelector('#pfCompList').innerText.includes('Cedar Studio')", timeout=10000)
        assert page.locator("#pfCompList .pf-comp-card").count() == expected_rows, vp_name
        status_text = page.locator("#pfCompStatus").inner_text().strip()
        assert status_text == "Cedar Studio removed from your watchlist.", (vp_name, status_text)
        assert "muse" not in status_text.lower() and "\u2014" not in status_text
        assert "Loom Craft" in page.locator("#pfCompList").inner_text()
        assert "Cedar Studio" not in page.locator("#pfCompList").inner_text()

        assert len(remove_reqs) == 1, (vp_name, remove_reqs)
        owner_hdr, ct_hdr, body_raw = remove_reqs[0]
        assert owner_hdr == uid, (vp_name, owner_hdr)
        assert ct_hdr and "application/json" in ct_hdr.lower(), (vp_name, ct_hdr)
        parsed = json.loads(body_raw or "{{}}")
        assert parsed == {{"urls": ["https://cedarstudio.test"]}}, (vp_name, parsed)

        # Immediately save context in #smContextPanel -> ZERO 409s
        if page.locator("#smExpandContextBtn").count() and page.locator("#smExpandContextBtn").is_visible():
            page.locator("#smExpandContextBtn").click()
        page.wait_for_selector("#smCtxGoal", state="visible", timeout=10000)
        page.fill("#smCtxGoal", f"Double direct orders {{vp_name}}")
        with page.expect_response(lambda r: r.request.method == "PUT" and "/api/v1/seller-memory" in r.url, timeout=10000):
            page.locator("#smSaveDefaultBtn").click()
        assert memory_puts == [200], (vp_name, memory_puts)

        # Reload and confirm Cedar Studio stays removed (was not re-added by context save)
        page.reload(wait_until="networkidle", timeout=20000)
        page.wait_for_selector("#pfCompList .pf-comp-card", timeout=15000)
        assert page.locator("#pfCompList .pf-comp-card").count() == expected_rows, vp_name
        assert "Cedar Studio" not in page.locator("#pfCompList").inner_text()
        assert "Loom Craft" in page.locator("#pfCompList").inner_text()

        # 2) Failed remove (500) keeps row and shows retry copy
        def fail_remove(route):
            if route.request.method == "POST":
                route.fulfill(status=500, content_type="application/json", body=json.dumps({{"detail": "Server error"}}))
            else:
                route.continue_()

        page.route("**/api/v1/competitors/saved/remove", fail_remove)
        rm_loom_again = page.locator("#pfCompList").get_by_role("button", name="Remove Loom Craft")
        rm_loom_again.click()
        page.wait_for_selector("#pfCompStatus.is-error", timeout=10000)
        err_text = page.locator("#pfCompStatus").inner_text().strip()
        assert err_text == "We couldn't remove Loom Craft. Try again.", (vp_name, err_text)
        assert page.locator("#pfCompList .pf-comp-card").count() == expected_rows, vp_name
        assert "Loom Craft" in page.locator("#pfCompList").inner_text()
        assert rm_loom_again.is_enabled(), vp_name
        assert rm_loom_again.inner_text().strip() == "Remove", vp_name
        assert not errors, (vp_name, errors)
        ctx.close()

        # 3) 409 gets one retry after a fresh workspace read
        ctx409 = browser.new_context(viewport={{"width": width, "height": height}})
        uid409 = f"rm-409-{{vp_name}}"
        ctx409.add_cookies([{{"name": "muse_e2e_user", "value": uid409, "url": BASE}}])
        p409 = ctx409.new_page()
        errors409 = []
        p409.on("pageerror", lambda e: errors409.append(str(e)))
        p409.route(lambda u: not u.startswith(BASE) and not u.startswith("data:"), lambda r: r.abort())
        p409.goto(BASE + "/profile", wait_until="networkidle", timeout=20000)
        p409.wait_for_selector("#pfCompList .pf-comp-card", timeout=15000)

        # Even a 200 can be a no-op: leave the merged row available for retry.
        pine = p409.locator("#pfCompList").get_by_role("button", name="Remove Pine Press")
        p409.route("**/api/v1/competitors/saved/remove",
                   lambda route: route.fulfill(status=200, json={{"removed": []}}), times=1)
        pine.click()
        p409.wait_for_selector("#pfCompStatus.is-error", timeout=3000)
        assert pine.is_enabled()
        assert p409.locator("#pfCompList .pf-comp-card").count() == 5

        seq = []
        remove_attempts = []
        first_409_done = [False]

        def handle_409_once(route):
            if route.request.method == "POST":
                remove_attempts.append(route.request.post_data_json["urls"])
                if not first_409_done[0]:
                    first_409_done[0] = True
                    seq.append("remove:409")
                    route.fulfill(status=409, content_type="application/json", body=json.dumps({{"detail": "Workspace changed"}}))
                    return
                seq.append("remove:retry")
            route.continue_()

        def track_ws(req):
            if req.method == "GET" and "/api/v1/account/workspace" in req.url:
                seq.append("workspace:get")

        p409.on("request", track_ws)
        p409.route("**/api/v1/competitors/saved/remove", handle_409_once)
        p409.locator("#pfCompList").get_by_role("button", name="Remove Pine Press").click()
        p409.wait_for_function("document.querySelectorAll('#pfCompList .pf-comp-card').length === 4", timeout=10000)
        assert seq == ["remove:409", "workspace:get", "remove:retry"], (vp_name, seq)
        aliases = ["https://pinepress.test/Shop?ref=East", "https://www.pinepress.test/Shop/?ref=East#top"]
        assert remove_attempts == [aliases, aliases], remove_attempts
        assert p409.locator("#pfCompStatus").inner_text().strip() == "Pine Press removed from your watchlist."
        # The next context save rewrites both lists from the page's remaining entries.
        if p409.locator("#smExpandContextBtn").is_visible():
            p409.locator("#smExpandContextBtn").click()
        p409.fill("#smCtxGoal", "Keep separate store pages")
        with p409.expect_response(lambda r: r.request.method == "PUT" and "/api/v1/seller-memory" in r.url) as saved:
            p409.locator("#smSaveDefaultBtn").click()
        assert saved.value.status == 200
        assert not errors409, (vp_name, errors409)
        ctx409.close()

        # 4) Account switch mid-request leaves the new account's list untouched
        ctx_sw = browser.new_context(viewport={{"width": width, "height": height}})
        uid_a = f"rm-sw-a-{{vp_name}}"
        uid_b = f"rm-sw-b-{{vp_name}}"
        ctx_sw.add_cookies([{{"name": "muse_e2e_user", "value": uid_a, "url": BASE}}])
        p_sw = ctx_sw.new_page()
        errors_sw = []
        p_sw.on("pageerror", lambda e: errors_sw.append(str(e)))
        p_sw.route(lambda u: not u.startswith(BASE) and not u.startswith("data:"), lambda r: r.abort())
        p_sw.goto(BASE + "/profile", wait_until="networkidle", timeout=20000)
        p_sw.wait_for_selector("#pfCompList .pf-comp-card", timeout=15000)
        assert "Maple Loom" in p_sw.locator("#pfCompList").inner_text()

        # Gate the remove response in the page so we can switch account while it is in flight
        p_sw.evaluate('''() => {{
            const origFetch = window.fetch;
            window.__removeInFlight = false;
            window.__releaseRemove = null;
            window.fetch = async (input, init) => {{
                const url = typeof input === 'string' ? input : (input && input.url) || '';
                if (url.includes('/api/v1/competitors/saved/remove') && (init?.method || 'GET').toUpperCase() === 'POST') {{
                    const resp = await origFetch(input, init);
                    window.__removeInFlight = true;
                    await new Promise((resolve) => {{ window.__releaseRemove = resolve; }});
                    return resp;
                }}
                return origFetch(input, init);
            }};
        }}''')

        p_sw.locator("#pfCompList").get_by_role("button", name="Remove Maple Loom").click()
        p_sw.wait_for_function("window.__removeInFlight === true", timeout=10000)

        # Switch to Account B while Account A's remove response is still pending
        ctx_sw.add_cookies([{{"name": "muse_e2e_user", "value": uid_b, "url": BASE}}])
        p_sw.evaluate("window.museAccount.refresh()")
        p_sw.wait_for_function(
            "document.querySelector('#pfCompList') && document.querySelector('#pfCompList').innerText.includes('River Clay')",
            timeout=15000,
        )
        assert p_sw.locator("#pfCompList .pf-comp-card").count() == 2, vp_name

        # Release Account A's late response -> Account B's list and status must stay untouched
        p_sw.evaluate("window.__releaseRemove && window.__releaseRemove()")
        p_sw.wait_for_timeout(300)
        list_text_b = p_sw.locator("#pfCompList").inner_text()
        assert "River Clay" in list_text_b and "North Kiln" in list_text_b, (vp_name, list_text_b)
        assert "Maple Loom" not in list_text_b, (vp_name, list_text_b)
        assert p_sw.locator("#pfCompList .pf-comp-card").count() == 2, vp_name
        assert p_sw.locator("#pfCompStatus").is_hidden() or "Maple Loom" not in p_sw.locator("#pfCompStatus").inner_text()
        # Account B can still save context with zero 409s and keeps its own sites
        if p_sw.locator("#smExpandContextBtn").count() and p_sw.locator("#smExpandContextBtn").is_visible():
            p_sw.locator("#smExpandContextBtn").click()
        p_sw.wait_for_selector("#smCtxGoal", state="visible", timeout=10000)
        p_sw.fill("#smCtxGoal", f"Grow local studio {{vp_name}}")
        with p_sw.expect_response(lambda r: r.request.method == "PUT" and "/api/v1/seller-memory" in r.url, timeout=10000) as b_save:
            p_sw.locator("#smSaveDefaultBtn").click()
        assert b_save.value.status == 200, (vp_name, b_save.value.status)
        assert not errors_sw, (vp_name, errors_sw)
        ctx_sw.close()

        # 5) Mode switch (own -> sample) mid-request ignores late response
        ctx_m = browser.new_context(viewport={{"width": width, "height": height}})
        uid_m = f"rm-mode-{{vp_name}}"
        ctx_m.add_cookies([{{"name": "muse_e2e_user", "value": uid_m, "url": BASE}}])
        p_m = ctx_m.new_page()
        errors_m = []
        p_m.on("pageerror", lambda e: errors_m.append(str(e)))
        p_m.route(lambda u: not u.startswith(BASE) and not u.startswith("data:"), lambda r: r.abort())
        p_m.goto(BASE + "/profile", wait_until="networkidle", timeout=20000)
        p_m.wait_for_selector("#pfCompList .pf-comp-card", timeout=15000)
        p_m.evaluate('''() => {{
            const origFetch = window.fetch;
            window.__removeInFlight = false;
            window.__releaseRemove = null;
            window.fetch = async (input, init) => {{
                const url = typeof input === 'string' ? input : (input && input.url) || '';
                if (url.includes('/api/v1/competitors/saved/remove') && (init?.method || 'GET').toUpperCase() === 'POST') {{
                    const resp = await origFetch(input, init);
                    window.__removeInFlight = true;
                    await new Promise((resolve) => {{ window.__releaseRemove = resolve; }});
                    return resp;
                }}
                return origFetch(input, init);
            }};
        }}''')
        p_m.locator("#pfCompList").get_by_role("button", name="Remove Stoneware Co").click()
        p_m.wait_for_function("window.__removeInFlight === true", timeout=10000)
        p_m.evaluate("window.museModes.enterSampleMode()")
        p_m.wait_for_selector("#pfGuestNotice:not([hidden])", timeout=10000)
        p_m.evaluate("window.__releaseRemove && window.__releaseRemove()")
        p_m.wait_for_timeout(300)
        assert p_m.locator("#competitors").is_hidden(), vp_name
        assert p_m.locator("#pfCompStatus").is_hidden(), vp_name
        assert not errors_m, (vp_name, errors_m)
        ctx_m.close()

    browser.close()
print("PROFILE_REMOVE_E2E_OK")
"""
        proc = subprocess.run(
            [python_bin, "-c", script], capture_output=True, text=True, timeout=180, check=False
        )
        assert proc.returncode == 0 and "PROFILE_REMOVE_E2E_OK" in proc.stdout, (
            f"STDOUT:\n{proc.stdout[-4000:]}\nSTDERR:\n{proc.stderr[-4000:]}"
        )

        # Verify server-side workspace state & forget_sites calls
        for vp in ("mobile", "desktop"):
            doc_ok = stores[f"rm-ok-{vp}"]["document"]
            expected = ["https://loomcraft.test"]
            if vp == "desktop":
                expected.append("https://westink.test")
            assert [c["url"].rstrip("/") for c in doc_ok["onboarding"]["competitors"]] == expected
            assert [
                c["url"].rstrip("/") for c in doc_ok["preferences"]["competitor_entries"]
            ] == expected
            assert doc_ok["preferences"]["goal"] == f"Double direct orders {vp}"

            uid = f"rm-409-{vp}"
            doc_409 = stores[uid]["document"]
            assert doc_409["preferences"]["goal"] == "Keep separate store pages"
            for saved in (
                doc_409["onboarding"]["competitors"],
                doc_409["preferences"]["competitor_entries"],
            ):
                assert [c["url"] for c in saved] == [
                    "https://pinepress.test/shop?ref=East",
                    "https://pinepress.test/Shop?ref=east",
                    "https://pinepress.test/Shop?ref=East/",
                    "https://birchstudio.test",
                ]
            assert sorted(url for user, urls in forgotten if user == uid for url in urls) == [
                "https://pinepress.test/Shop?ref=East",
                "https://www.pinepress.test/Shop?ref=East",
            ]

            # Account B was completely untouched (except its own goal save)
            doc_b = stores[f"rm-sw-b-{vp}"]["document"]
            assert [c["url"].rstrip("/") for c in doc_b["onboarding"]["competitors"]] == [
                "https://riverclay.test",
                "https://northkiln.test",
            ]
            assert doc_b["preferences"]["goal"] == f"Grow local studio {vp}"
        assert any(uid == "rm-ok-mobile" for uid, _ in forgotten)
        assert any(uid == "rm-ok-desktop" for uid, _ in forgotten)
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def test_setup_market_revisit_remove_site_e2e(monkeypatch: pytest.MonkeyPatch) -> None:
    """Setup Market step on revisit (375x812 and 1440x900):
    - Reload revisit: 'Not similar' and unticking 'Watch for changes (free)' on already-saved
      sites removes them on Continue; a never-saved site makes no remove call.
    - Same-session revisit (Continue -> Back -> edit -> Continue): removing saved sites calls
      POST /api/v1/competitors/saved/remove; never-saved site makes no call.
    - First visit: 'Not similar' / unticking a never-saved site makes no remove call.
    """
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    similar_items = [
        {
            "id": "sim-cedar",
            "name": "Cedar Studio",
            "domain": "cedarstudio.test",
            "url": "https://cedarstudio.test",
            "why_similar": "Small-batch ceramic mugs",
            "verified": True,
        },
        {
            "id": "sim-quiet",
            "name": "Quiet Loom",
            "domain": "quietloom.test",
            "url": "https://quietloom.test",
            "why_similar": "Minimalist table pottery",
            "verified": True,
        },
        {
            "id": "sim-moss",
            "name": "Moss Goods",
            "domain": "mossgoods.test",
            "url": "https://mossgoods.test",
            "why_similar": "Rustic kitchenware",
            "verified": True,
        },
        {
            "id": "sim-fog",
            "name": "Fog Craft",
            "domain": "fogcraft.test",
            "url": "https://fogcraft.test",
            "why_similar": "Could not auto-check",
            "verified": False,
        },
    ]

    stores: dict[str, dict[str, Any]] = {}
    for vp in ("mobile", "desktop"):
        # Case A: Reload revisit where Cedar Studio + Quiet Loom were already saved, Moss + Fog never saved
        stores[f"revisit-reload-{vp}"] = {
            "document": _make_setup_revisit_doc(
                f"revisit-reload-{vp}",
                saved_competitors=[
                    {"name": "Cedar Studio", "url": "https://cedarstudio.test"},
                    {"name": "Quiet Loom", "url": "https://quietloom.test"},
                ],
                similar_businesses=similar_items,
            ),
            "version": 3,
            "owner_id": f"revisit-reload-{vp}",
        }
        # Case C: preserve other storefronts on a host even when removing both www aliases.
        uid = f"revisit-alias-{vp}"
        similar_stores = deepcopy(similar_items)
        similar_stores[1]["url"] = "https://quietloom.test/Store?item=A"
        aliases = _make_setup_revisit_doc(
            uid,
            saved_competitors=[
                {"name": "Cedar Studio", "url": "https://www.cedarstudio.test/"},
                {"name": "Quiet Loom", "url": "https://quietloom.test/Store?item=A"},
                {"name": "Cedar East", "url": "https://cedarstudio.test/?shop=east"},
                {"name": "Quiet Craft", "url": "https://quietloom.test/store?item=A"},
                {"name": "Quiet Yarn", "url": "https://quietloom.test/Store?item=a"},
            ],
            similar_businesses=similar_stores,
        )
        aliases["preferences"]["competitor_entries"][1]["url"] = (
            "https://www.quietloom.test/Store?item=A"
        )
        stores[uid] = {"document": aliases, "version": 3, "owner_id": uid}

        # Case B: Same-session revisit (starts unsaved -> Continue saves verified -> Back -> remove)
        stores[f"revisit-back-{vp}"] = {
            "document": _make_setup_revisit_doc(
                f"revisit-back-{vp}",
                saved_competitors=[],
                similar_businesses=similar_items[:3],
            ),
            "version": 2,
            "owner_id": f"revisit-back-{vp}",
        }

    base_url, forgotten, server, thread = _start_local_server(
        monkeypatch, stores, research_run_live=True
    )
    try:
        script = f"""
import json
from playwright.sync_api import sync_playwright

BASE = {base_url!r}
VIEWPORTS = [("mobile", 375, 812), ("desktop", 1440, 900)]

with sync_playwright() as p:
    browser = p.chromium.launch()
    for vp_name, width, height in VIEWPORTS:
        # Case A: Reload revisit -> Cedar Studio (saved, Not similar) + Quiet Loom (saved, untick)
        # + Moss Goods (never saved, Not similar) -> Continue removes ONLY Cedar + Quiet
        ctx = browser.new_context(viewport={{"width": width, "height": height}})
        uid = f"revisit-reload-{{vp_name}}"
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
        page = ctx.new_page()
        errors = []
        remove_calls = []
        put_calls = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route(lambda u: not u.startswith(BASE) and not u.startswith("data:"), lambda r: r.abort())

        def on_req(req):
            if req.method == "POST" and "/api/v1/competitors/saved/remove" in req.url:
                remove_calls.append((req.headers.get("x-muse-owner"), json.loads(req.post_data or "{{}}")))
            elif req.method == "PUT" and "/api/v1/competitors/saved" in req.url:
                put_calls.append(json.loads(req.post_data or "{{}}"))

        page.on("request", on_req)
        page.goto(BASE + "/welcome", wait_until="networkidle", timeout=20000)
        page.wait_for_selector("#wkScreenMarket:not([hidden])", timeout=15000)
        assert not remove_calls, (vp_name, remove_calls)

        # Saved sites start checked; never-saved sites start unchecked on revisit
        assert page.locator('input[data-watch-similar="sim-cedar"]').is_checked(), vp_name
        assert page.locator('input[data-watch-similar="sim-quiet"]').is_checked(), vp_name
        assert not page.locator('input[data-watch-similar="sim-moss"]').is_checked(), vp_name
        assert not page.locator('input[data-watch-similar="sim-fog"]').is_checked(), vp_name

        # Press "Not similar" on Cedar Studio (saved) and Moss Goods (never saved)
        page.locator('[data-similar-id="sim-cedar"]').get_by_role("button", name="Not similar").click()
        page.locator('[data-similar-id="sim-moss"]').get_by_role("button", name="Not similar").click()
        # Untick "Watch for changes (free)" on Quiet Loom (saved)
        page.locator('input[data-watch-similar="sim-quiet"]').uncheck()

        # Click Continue -> calls remove for Cedar + Quiet only, never Moss or Fog
        page.click("#wkToAudiencesBtn")
        page.wait_for_selector("#wkScreenAudiences:not([hidden])", timeout=15000)
        assert len(remove_calls) == 1, (vp_name, remove_calls)
        owner_hdr, payload = remove_calls[0]
        assert owner_hdr == uid, (vp_name, owner_hdr)
        assert sorted(payload["urls"]) == ["https://cedarstudio.test", "https://quietloom.test"], (vp_name, payload)
        assert put_calls == [], (vp_name, put_calls)
        assert not errors, (vp_name, errors)
        ctx.close()

        # Case C: an empty result keeps the pending edit on Market. A retry removes the
        # actual stored addresses, preserving a new selection and another tab's addition.
        ctx = browser.new_context(viewport={{"width": width, "height": height}})
        uid = f"revisit-alias-{{vp_name}}"
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
        page = ctx.new_page()
        page.route(lambda u: not u.startswith(BASE) and not u.startswith("data:"), lambda r: r.abort())
        page.goto(BASE + "/welcome", wait_until="networkidle", timeout=20000)
        page.wait_for_selector("#wkScreenMarket:not([hidden])", timeout=15000)
        for site in ("sim-cedar", "sim-quiet"):
            watch = page.locator(f'input[data-watch-similar="{{site}}"]')
            assert watch.is_checked()
            watch.uncheck()
        page.locator('input[data-watch-similar="sim-moss"]').check()
        other = ctx.request.put(BASE + "/api/v1/competitors/saved",
            headers={{"X-Muse-Owner": uid}},
            data={{"competitor_url": "https://fogcraft.test", "name": "Fog Craft"}})
        assert other.ok
        remove_calls = []
        put_calls = []
        page.on("request", on_req)
        page.route("**/api/v1/competitors/saved/remove",
                   lambda route: route.fulfill(status=200, json={{"removed": []}}), times=1)
        page.click("#wkToAudiencesBtn")
        page.wait_for_selector("#wkMarketError:visible", timeout=5000)
        assert page.locator("#wkScreenMarket").is_visible()
        assert put_calls == []
        page.click("#wkToAudiencesBtn")
        page.wait_for_selector("#wkScreenAudiences:not([hidden])", timeout=10000)
        expected = ["https://www.cedarstudio.test/", "https://quietloom.test/Store?item=A", "https://www.quietloom.test/Store?item=A"]
        assert remove_calls == [(uid, {{"urls": expected}})] * 2, remove_calls
        assert [p["competitor_url"] for p in put_calls] == ["https://mossgoods.test"]
        ctx.close()

        # Case B: First visit + same-session Back revisit
        ctx2 = browser.new_context(viewport={{"width": width, "height": height}})
        uid2 = f"revisit-back-{{vp_name}}"
        ctx2.add_cookies([{{"name": "muse_e2e_user", "value": uid2, "url": BASE}}])
        p2 = ctx2.new_page()
        errors2 = []
        rm2 = []
        puts2 = []
        p2.on("pageerror", lambda e: errors2.append(str(e)))
        p2.route(lambda u: not u.startswith(BASE) and not u.startswith("data:"), lambda r: r.abort())

        def on_req2(req):
            if req.method == "POST" and "/api/v1/competitors/saved/remove" in req.url:
                rm2.append(json.loads(req.post_data or "{{}}"))
            elif req.method == "PUT" and "/api/v1/competitors/saved" in req.url:
                puts2.append(json.loads(req.post_data or "{{}}"))

        p2.on("request", on_req2)
        p2.goto(BASE + "/welcome", wait_until="networkidle", timeout=20000)
        p2.wait_for_selector("#wkScreenMarket:not([hidden])", timeout=15000)

        # First visit: uncheck Moss Goods (never saved) before pressing Continue -> NO remove call!
        p2.locator('input[data-watch-similar="sim-moss"]').uncheck()
        p2.click("#wkToAudiencesBtn")
        p2.wait_for_selector("#wkScreenAudiences:not([hidden])", timeout=15000)
        assert rm2 == [], (vp_name, rm2)
        assert sorted(x["competitor_url"] for x in puts2) == ["https://cedarstudio.test", "https://quietloom.test"], (vp_name, puts2)

        # Revisit Market via Back button
        p2.click("#wkAudiencesBackBtn")
        p2.wait_for_selector("#wkScreenMarket:not([hidden])", timeout=15000)
        # Press "Not similar" on Moss Goods (still never saved) and Cedar Studio (saved)
        p2.locator('[data-similar-id="sim-moss"]').get_by_role("button", name="Not similar").click()
        p2.locator('[data-similar-id="sim-cedar"]').get_by_role("button", name="Not similar").click()
        # Untick Quiet Loom (saved)
        p2.locator('input[data-watch-similar="sim-quiet"]').uncheck()

        p2.click("#wkToAudiencesBtn")
        p2.wait_for_selector("#wkScreenAudiences:not([hidden])", timeout=15000)
        assert len(rm2) == 1, (vp_name, rm2)
        assert sorted(rm2[0]["urls"]) == ["https://cedarstudio.test", "https://quietloom.test"], (vp_name, rm2)

        # Go Back and Continue again -> no duplicate remove calls
        p2.click("#wkAudiencesBackBtn")
        p2.wait_for_selector("#wkScreenMarket:not([hidden])", timeout=15000)
        p2.click("#wkToAudiencesBtn")
        p2.wait_for_selector("#wkScreenAudiences:not([hidden])", timeout=15000)
        assert len(rm2) == 1, (vp_name, rm2)
        assert not errors2, (vp_name, errors2)
        ctx2.close()

    browser.close()
print("SETUP_REVISIT_REMOVE_E2E_OK")
"""
        proc = subprocess.run(
            [python_bin, "-c", script], capture_output=True, text=True, timeout=180, check=False
        )
        assert proc.returncode == 0 and "SETUP_REVISIT_REMOVE_E2E_OK" in proc.stdout, (
            f"STDOUT:\n{proc.stdout[-4000:]}\nSTDERR:\n{proc.stderr[-4000:]}"
        )

        for vp in ("mobile", "desktop"):
            uid = f"revisit-alias-{vp}"
            doc = stores[uid]["document"]
            for saved in (
                doc["onboarding"]["competitors"],
                doc["preferences"]["competitor_entries"],
            ):
                assert sorted(c["url"] for c in saved) == [
                    "https://cedarstudio.test/?shop=east",
                    "https://fogcraft.test",
                    "https://mossgoods.test",
                    "https://quietloom.test/Store?item=a",
                    "https://quietloom.test/store?item=A",
                ]
            assert sorted(url for user, urls in forgotten if user == uid for url in urls) == [
                "https://quietloom.test/Store?item=A",
                "https://www.cedarstudio.test",
                "https://www.quietloom.test/Store?item=A",
            ]
            for prefix in ("revisit-reload", "revisit-back"):
                uid = f"{prefix}-{vp}"
                doc = stores[uid]["document"]
                assert doc["onboarding"]["competitors"] == [], (uid, doc["onboarding"])
                assert doc["preferences"].get("competitor_entries", []) == [], (
                    uid,
                    doc["preferences"],
                )
        assert any(uid == "revisit-reload-mobile" for uid, _ in forgotten)
        assert any(uid == "revisit-back-desktop" for uid, _ in forgotten)
    finally:
        server.should_exit = True
        thread.join(timeout=5)
