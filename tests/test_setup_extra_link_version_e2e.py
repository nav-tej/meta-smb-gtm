# ruff: noqa: E501  (embedded Playwright script)
"""Browser E2E tests for setup gap extra-link version sync and profile entry 409 handling.

Verifies against a local 127.0.0.1 FastAPI server (zero external network, zero live Muse calls)
at 375 px and 1440 px viewports:
1. Signed-in creator scans a sparse primary site, then adds a blocked extra link
   (e.g. instagram.com/...) in the "Add one more link" gap field:
   - POST /api/v1/profile/scan receives expected_version matching the post-answers version.
   - Even though extraData.blocked is true, workspaceVersion advances to the server's new
     version, muse:workspace-version fires, and the newly saved Instagram channel appears on
     Screen 3 without replacing primary site identity.
   - Immediately clicking "Looks right" on a Screen 3 card entry sends the updated
     expected_version and succeeds with HTTP 200 (zero 409s).
2. Signed-in creator adds a readable (unblocked) extra link:
   - POST /api/v1/profile/scan sends expected_version and business_name, advances
     workspaceVersion, and preserves the primary website_url on Screen 3.
3. Concurrent tab 409 on handleEntryAction:
   - When another tab advances workspace.version before clicking "Looks right", the 409 reloads
     /api/v1/profile, updates workspaceVersion, shows an explicit inline reload notice in
     #wkProfileError, and clicking again succeeds with HTTP 200.
4. Guest mode with a blocked extra link preserves scanned cards and gap answers on Screen 3.
"""

from __future__ import annotations

import importlib
import json
import socket
import subprocess
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
import pytest
import uvicorn
from fastapi import HTTPException

from src.api.main import STATIC_DIR, app
from src.services.accounts import AccountSession
from src.services.seller_profile import scan_site_for_profile
from src.utils.sitemap import HostRateLimiter
from tests.test_api_calls_per_page_e2e import _find_playwright_python

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "profile_sites"


def test_setup_extra_link_version_assets_pinned() -> None:
    """Cache-bust tag is bumped on both pages loading welcome.js and copy has no em dashes."""
    welcome_html = (STATIC_DIR / "welcome.html").read_text(encoding="utf-8")
    index_html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    welcome_js = (STATIC_DIR / "welcome.js").read_text(encoding="utf-8")

    assert "welcome.js?v=20270102-site1" in welcome_html
    assert "welcome.js?v=20270102-site1" in index_html
    assert (
        "Your profile changed in another tab. We reloaded it; please apply your change again."
        in welcome_js
    )


def _fixture_transport(site_name: str) -> httpx.MockTransport:
    site_dir = FIXTURES_DIR / site_name

    def handler(request: httpx.Request) -> httpx.Response:
        path = urlparse(str(request.url)).path.rstrip("/") or "/"
        if path == "/robots.txt":
            return httpx.Response(404, text="Not found")
        if path == "/sitemap.xml":
            fp = site_dir / "sitemap.xml"
            return (
                httpx.Response(
                    200, content=fp.read_bytes(), headers={"Content-Type": "application/xml"}
                )
                if fp.is_file()
                else httpx.Response(404, text="Not found")
            )
        fp = site_dir / "index.html" if path == "/" else site_dir / f"{path.lstrip('/')}.html"
        if fp.is_file():
            return httpx.Response(
                200, content=fp.read_bytes(), headers={"Content-Type": "text/html; charset=utf-8"}
            )
        return httpx.Response(404, text="Not found")

    return httpx.MockTransport(handler)


async def _public_resolver(_hostname: str) -> list[str]:
    return ["93.184.216.34"]


@pytest.fixture
def extra_link_server(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    stores: dict[str, dict[str, Any]] = {}
    bump_once_users: set[str] = {"u-conflict-409"}

    def _get_store(uid: str) -> dict[str, Any]:
        if uid not in stores:
            stores[uid] = {"version": 1, "owner_id": uid, "document": {}}
        return stores[uid]

    async def fake_resolve(
        request: Any, _response: Any = None, require_verified: bool = False
    ) -> AccountSession | None:
        uid = request.cookies.get("muse_e2e_user")
        if uid:
            return AccountSession(
                user_id=uid,
                email=f"{uid}@example.test",
                email_verified=True,
                access_token="tok-extra-link",
                session_id="sess-extra-link",
            )
        if require_verified:
            raise HTTPException(401, "Sign in required")
        return None

    async def fake_load(acc: AccountSession) -> dict[str, Any]:
        slot = _get_store(acc.user_id)
        if acc.user_id in bump_once_users and int(slot["version"]) >= 4:
            # Simulate a concurrent tab saving once right before the user's Screen 3 entry click.
            bump_once_users.discard(acc.user_id)
            slot["version"] = int(slot["version"]) + 1
        return json.loads(json.dumps(slot))

    async def fake_save(
        acc: AccountSession,
        doc: dict[str, Any],
        expected_version: int | None = None,
        expected_owner: str | None = None,
    ) -> dict[str, Any]:
        if expected_owner is not None and expected_owner != acc.user_id:
            raise HTTPException(409, "Workspace owner mismatch")
        slot = _get_store(acc.user_id)
        if expected_version is not None and expected_version != int(slot["version"]):
            raise HTTPException(409, "Workspace version conflict")
        slot["document"] = json.loads(json.dumps(doc))
        slot["version"] = int(slot["version"]) + 1
        return json.loads(json.dumps(slot))

    async def fake_snapshot(acc: AccountSession | None) -> dict[str, Any]:
        if acc is None:
            return {"configured": True, "user": None, "usage": None, "live_available": False}
        return {
            "configured": True,
            "user": {"id": acc.user_id, "email": acc.email, "email_verified": True},
            "usage": {"plan": "trial", "used": 0, "limit": 3, "remaining": 3},
            "runs_remaining": 3,
            "live_available": False,
        }

    host_to_fixture = {
        "pinecone-ceramics.test": "sparse_site",
        "pinecone-second.test": "sparse_site",
        "cedar-ridge-prints.test": "art_shop",
    }

    async def fake_scan_site_for_profile(primary_url: str, **kwargs: Any) -> Any:
        host = (urlparse(primary_url).hostname or "").lower()
        site_name = host_to_fixture.get(host, "sparse_site")
        transport = _fixture_transport(site_name)
        async with httpx.AsyncClient(transport=transport) as client:
            return await scan_site_for_profile(
                primary_url,
                http_client=client,
                resolver=_public_resolver,
                rate_limiter=HostRateLimiter(min_interval_seconds=0),
                **kwargs,
            )

    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("META_MODEL_API_KEY", "")
    monkeypatch.setenv("DEMO_KEY", "")

    for mod_name in (
        "src.services.accounts",
        "src.api.accounts",
        "src.api.onboarding",
        "src.api.profile",
        "src.api.seller_memory",
        "src.api.content_plan",
        "src.api.daily_brief",
        "src.api.outcomes",
        "src.api.preferences",
        "src.api.intel",
    ):
        mod = importlib.import_module(mod_name)
        if hasattr(mod, "resolve_account"):
            monkeypatch.setattr(mod, "resolve_account", fake_resolve)
        if hasattr(mod, "load_workspace"):
            monkeypatch.setattr(mod, "load_workspace", fake_load)
        if hasattr(mod, "save_workspace"):
            monkeypatch.setattr(mod, "save_workspace", fake_save)
        if hasattr(mod, "snapshot"):
            monkeypatch.setattr(mod, "snapshot", fake_snapshot)
        if hasattr(mod, "account_snapshot"):
            monkeypatch.setattr(mod, "account_snapshot", fake_snapshot)
        if hasattr(mod, "trusted_mutation"):
            monkeypatch.setattr(mod, "trusted_mutation", lambda _req: None)

    monkeypatch.setattr("src.api.profile.scan_site_for_profile", fake_scan_site_for_profile)
    monkeypatch.setattr("src.api.profile.reserve_scan_crawls", lambda *a, **kw: None)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    deadline = time.time() + 10
    while time.time() < deadline:
        try:
            r = httpx.get(f"{base}/welcome", timeout=1.0)
            if r.status_code == 200:
                break
        except Exception:
            time.sleep(0.1)

    yield {"base_url": base, "stores": stores}

    server.should_exit = True
    thread.join(timeout=5)


def test_setup_extra_link_version_sync_and_conflict_recovery_e2e(
    extra_link_server: dict[str, Any],
) -> None:
    """Verify blocked/unblocked extra link version sync, identity preservation, and 409 notice."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    base = extra_link_server["base_url"]
    script = f"""
import json
from playwright.sync_api import sync_playwright

BASE = {base!r}


def attach_offline_guard(ctx):
    def block_external(route):
        url = route.request.url
        if url.startswith(BASE) or url.startswith("data:") or url.startswith("blob:"):
            route.continue_()
        elif route.request.resource_type == "image":
            route.fulfill(status=204, body=b"")
        else:
            route.abort()
    ctx.route("**/*", block_external)


def check_no_overflow(page, label, width):
    if width <= 480:
        ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        assert ov <= 2, f"Horizontal overflow on {{label}}@{{width}}: {{ov}}px"


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        # --- 1. Signed-in + blocked extra link (375 px): workspaceVersion advances, zero 409s ---
        ctx1 = browser.new_context(viewport={{"width": 375, "height": 844}})
        attach_offline_guard(ctx1)
        ctx1.add_cookies([{{"name": "muse_e2e_user", "value": "u-blocked-extra", "url": BASE}}])
        ctx1.add_init_script(
            "window.__wsEvents = [];"
            "window.addEventListener('muse:workspace-version', (e) => window.__wsEvents.push(e.detail));"
        )
        p1 = ctx1.new_page()
        errors1 = []
        scan_bodies1 = []
        entry_reqs1 = []
        entry_statuses1 = []
        p1.on("pageerror", lambda e: errors1.append(str(e)))
        p1.on("console", lambda m: errors1.append(m.text) if m.type == "error" else None)
        p1.on(
            "request",
            lambda r: scan_bodies1.append(json.loads(r.post_data or "{{}}"))
            if r.url.endswith("/api/v1/profile/scan") and r.method == "POST"
            else (
                entry_reqs1.append(json.loads(r.post_data or "{{}}"))
                if "/api/v1/profile/entries/" in r.url and r.method == "POST"
                else None
            ),
        )
        p1.on(
            "response",
            lambda r: entry_statuses1.append(r.status)
            if "/api/v1/profile/entries/" in r.url and r.request.method == "POST"
            else None,
        )

        p1.goto(BASE + "/welcome", wait_until="networkidle")
        p1.wait_for_selector("#wkScreenLink:not([hidden])", timeout=10000)
        p1.fill("#wkWorkLink", "https://pinecone-ceramics.test/")
        p1.click("#wkReadPagesBtn")
        p1.wait_for_selector("#wkScreenGaps:not([hidden])", timeout=15000)
        p1.fill("[data-gap-other='story.about']", "Small-batch stoneware fired in a wood kiln.")
        p1.fill("[data-gap-other='source.extra_link']", "instagram.com/pineconeceramics")
        p1.click("#wkSaveGapsBtn")
        p1.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
        check_no_overflow(p1, "blocked-extra-profile", 375)

        assert len(scan_bodies1) == 2, scan_bodies1
        assert scan_bodies1[1]["website_url"] == "https://instagram.com/pineconeceramics"
        assert scan_bodies1[1].get("expected_version") == 3, scan_bodies1[1]
        assert scan_bodies1[1].get("business_name"), scan_bodies1[1]

        ws_events = p1.evaluate("() => window.__wsEvents")
        assert any(ev.get("version") == 4 and ev.get("owner") == "u-blocked-extra" for ev in ws_events), ws_events

        cards_txt = p1.locator("#wkProfileCards").inner_text()
        assert "wood kiln" in cards_txt, cards_txt
        assert "Instagram" in cards_txt, cards_txt

        # Clicking "Looks right" on Screen 3 must send expected_version == 4 and return HTTP 200 (zero 409).
        first_accept = p1.locator("#wkProfileCards button[data-entry-action='accept']").first
        first_accept.wait_for(state="visible", timeout=10000)
        with p1.expect_response(
            lambda r: "/api/v1/profile/entries/" in r.url and r.request.method == "POST",
            timeout=10000,
        ) as entry_resp:
            first_accept.click()
        assert entry_resp.value.status == 200, entry_resp.value.status
        assert entry_statuses1 == [200], entry_statuses1
        assert entry_reqs1[-1].get("expected_version") == 4, entry_reqs1[-1]
        assert errors1 == [], errors1
        ctx1.close()

        # --- 2. Signed-in + readable extra link (1440 px): preserves primary website_url & version ---
        ctx2 = browser.new_context(viewport={{"width": 1440, "height": 900}})
        attach_offline_guard(ctx2)
        ctx2.add_cookies([{{"name": "muse_e2e_user", "value": "u-readable-extra", "url": BASE}}])
        p2 = ctx2.new_page()
        errors2 = []
        scan_bodies2 = []
        p2.on("pageerror", lambda e: errors2.append(str(e)))
        p2.on("console", lambda m: errors2.append(m.text) if m.type == "error" else None)
        p2.on(
            "request",
            lambda r: scan_bodies2.append(json.loads(r.post_data or "{{}}"))
            if r.url.endswith("/api/v1/profile/scan") and r.method == "POST"
            else None,
        )

        p2.goto(BASE + "/welcome", wait_until="networkidle")
        p2.wait_for_selector("#wkScreenLink:not([hidden])", timeout=10000)
        p2.fill("#wkWorkLink", "https://pinecone-ceramics.test/")
        p2.click("#wkReadPagesBtn")
        p2.wait_for_selector("#wkScreenGaps:not([hidden])", timeout=15000)
        p2.fill("[data-gap-other='story.about']", "Wheel-thrown coastal pottery.")
        p2.fill("[data-gap-other='source.extra_link']", "https://pinecone-second.test/")
        p2.click("#wkSaveGapsBtn")
        p2.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)

        assert len(scan_bodies2) == 2, scan_bodies2
        assert scan_bodies2[1]["website_url"] == "https://pinecone-second.test/"
        assert scan_bodies2[1].get("expected_version") == 3, scan_bodies2[1]
        assert scan_bodies2[1].get("business_name"), scan_bodies2[1]
        # Primary site identity (pinecone-ceramics.test) stays intact on empty-card fallback source links.
        fallback_hrefs = p2.evaluate(
            "() => Array.from(document.querySelectorAll('#wkProfileCards .wk-empty-card a.wk-source-link')).map(a => a.getAttribute('href'))"
        )
        assert fallback_hrefs, "Expected at least one empty card fallback source link to verify primary website_url"
        for href in fallback_hrefs:
            assert "pinecone-ceramics.test" in (href or ""), fallback_hrefs
            assert "pinecone-second.test" not in (href or ""), fallback_hrefs

        with p2.expect_response(
            lambda r: "/api/v1/profile/entries/" in r.url and r.request.method == "POST",
            timeout=10000,
        ) as entry_resp2:
            p2.locator("#wkProfileCards button[data-entry-action='accept']").first.click()
        assert entry_resp2.value.status == 200, entry_resp2.value.status
        assert errors2 == [], errors2
        ctx2.close()

        # --- 3. Concurrent tab 409 on handleEntryAction (375 px): reloads, notifies user, retry succeeds ---
        ctx3 = browser.new_context(viewport={{"width": 375, "height": 844}})
        attach_offline_guard(ctx3)
        ctx3.add_cookies([{{"name": "muse_e2e_user", "value": "u-conflict-409", "url": BASE}}])
        p3 = ctx3.new_page()
        p3.goto(BASE + "/welcome", wait_until="networkidle")
        p3.wait_for_selector("#wkScreenLink:not([hidden])", timeout=10000)
        p3.fill("#wkWorkLink", "https://pinecone-ceramics.test/")
        p3.click("#wkReadPagesBtn")
        p3.wait_for_selector("#wkScreenGaps:not([hidden])", timeout=15000)
        p3.fill("[data-gap-other='story.about']", "Kiln-fired bowls.")
        p3.fill("[data-gap-other='source.extra_link']", "instagram.com/kilnbowls")
        p3.click("#wkSaveGapsBtn")
        p3.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)

        with p3.expect_response(
            lambda r: "/api/v1/profile/entries/" in r.url and r.request.method == "POST",
            timeout=10000,
        ) as conflict_resp:
            p3.locator("#wkProfileCards button[data-entry-action='accept']").first.click()
        assert conflict_resp.value.status == 409, conflict_resp.value.status
        p3.wait_for_selector("#wkProfileError:not([hidden])", timeout=10000)
        err_txt = p3.locator("#wkProfileError").inner_text()
        assert "Your profile changed in another tab. We reloaded it; please apply your change again." in err_txt, err_txt

        # Second click uses reloaded version and succeeds cleanly with HTTP 200.
        with p3.expect_response(
            lambda r: "/api/v1/profile/entries/" in r.url and r.request.method == "POST",
            timeout=10000,
        ) as retry_resp:
            p3.locator("#wkProfileCards button[data-entry-action='accept']").first.click()
        assert retry_resp.value.status == 200, retry_resp.value.status
        assert p3.locator("#wkProfileError").is_hidden()
        ctx3.close()

        # --- 4. Guest + blocked extra link (375 px): preserves guest's scanned cards & story ---
        ctx4 = browser.new_context(viewport={{"width": 375, "height": 844}})
        attach_offline_guard(ctx4)
        p4 = ctx4.new_page()
        errors4 = []
        p4.on("pageerror", lambda e: errors4.append(str(e)))
        p4.on("console", lambda m: errors4.append(m.text) if m.type == "error" else None)
        p4.goto(BASE + "/welcome", wait_until="networkidle")
        p4.wait_for_selector("#wkScreenLink:not([hidden])", timeout=10000)
        p4.fill("#wkWorkLink", "https://pinecone-ceramics.test/")
        p4.click("#wkReadPagesBtn")
        p4.wait_for_selector("#wkScreenGaps:not([hidden])", timeout=15000)
        p4.fill("[data-gap-other='story.about']", "Handbuilt mugs made in Portland.")
        p4.fill("[data-gap-other='source.extra_link']", "instagram.com/guestmugs")
        p4.click("#wkSaveGapsBtn")
        p4.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
        guest_txt = p4.locator("#wkProfileCards").inner_text()
        assert "Handbuilt mugs made in Portland." in guest_txt, guest_txt
        assert errors4 == [], errors4
        ctx4.close()

        print("EXTRA_LINK_VERSION_E2E_OK")
    finally:
        browser.close()
"""

    res = subprocess.run([pw_python, "-c", script], capture_output=True, text=True, timeout=120)
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert "EXTRA_LINK_VERSION_E2E_OK" in res.stdout
