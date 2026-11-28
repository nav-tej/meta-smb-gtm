"""E2E tests for legal links in dialogs/footers and leftover shop-word fixes in shell/account.

Verifies at 375 and 1440 px on a local server (zero overflow, zero page errors):
1. Sign-up/sign-in dialog (account.js) has Terms & Privacy links opening in a new tab,
   no "you agree" wording or checkbox, "name@example.com" hint, and "Edit setup" link.
2. Plans dialog (muse-shell.js) has Terms, Privacy, and Refunds links next to
   "Secure checkout via Stripe", each opening in a new tab.
3. /first-ad, /progress, and /welcome have the site footer with all 3 legal links, each
   resolving to HTTP 200.
4. /today's brief logged results show human channel labels ("LinkedIn", "Website or direct")
   and singular/plural orders ("1 order", "2 orders"), while sample mode stays unchanged.
"""

from __future__ import annotations

import importlib
import json
import socket
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from fastapi import HTTPException

from src.api.main import app
from src.services.accounts import AccountSession
from tests.test_api_calls_per_page_e2e import _find_playwright_python

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_account_and_shell_script_versions_and_links_only_contract() -> None:
    """Script tags are bumped to 20261128-ag3 everywhere; dialogs add links only."""
    for page in (
        "index.html",
        "today.html",
        "creator.html",
        "digest.html",
        "first-ad.html",
        "progress.html",
        "welcome.html",
    ):
        html = (REPO_ROOT / f"src/api/static/{page}").read_text(encoding="utf-8")
        assert "account.js?v=20261128-ag3" in html, page
        if page != "welcome.html":
            assert "muse-shell.js?v=20261128-ag3" in html, page

    account_js = (REPO_ROOT / "src/api/static/account.js").read_text(encoding="utf-8")
    shell_js = (REPO_ROOT / "src/api/static/muse-shell.js").read_text(encoding="utf-8")
    assert "you agree" not in account_js.lower()
    assert "you agree" not in shell_js.lower()
    assert "name@shop.com" not in account_js
    assert "Edit shop setup" not in account_js


def _workspace_doc() -> dict[str, Any]:
    return {
        "onboarding": {
            "business_name": "Northstar Advisory",
            "business_type": "services",
            "website_url": "https://northstar.test",
            "shop_urls": ["https://northstar.test"],
            "completed": True,
            "completed_at": "2026-11-10T10:00:00Z",
            "competitors": [],
        },
        "preferences": {
            "goal": "More client inquiries",
            "access": {"minutes_per_week": 60, "channels": ["linkedin", "website"]},
        },
        "outcomes": [
            {
                "id": "out_li",
                "title": "LinkedIn teardown post",
                "date": "2026-11-22",
                "channel": "linkedin",
                "minutes": 30,
                "reach": 850,
                "clicks": 14,
                "orders": 2,
                "revenue": 1200.0,
                "created_at": "2026-11-22T15:00:00Z",
            },
            {
                "id": "out_direct",
                "title": "Homepage pricing FAQ refresh",
                "date": "2026-11-24",
                "channel": "shop_direct",
                "minutes": 20,
                "reach": 410,
                "clicks": 1,
                "orders": 1,
                "revenue": 600.0,
                "created_at": "2026-11-24T17:00:00Z",
            },
        ],
    }


@pytest.fixture
def legal_links_server(monkeypatch: pytest.MonkeyPatch):
    session = AccountSession(
        user_id="lls-u1",
        email="owner@northstar.test",
        email_verified=True,
        access_token="tok-lls",
        session_id=None,
    )
    store = {"document": _workspace_doc(), "version": 1, "owner_id": session.user_id}

    async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = False):
        if request.cookies.get("muse_e2e_user") == session.user_id:
            return session
        if require_verified:
            raise HTTPException(401, "Sign in required")
        return None

    async def fake_load(_account: AccountSession) -> dict[str, Any]:
        return json.loads(json.dumps(store))

    async def fake_snapshot(account: AccountSession | None) -> dict[str, Any]:
        if account is None:
            return {"configured": True, "user": None, "usage": None, "live_available": False}
        return {
            "configured": True,
            "user": {"id": account.user_id, "email": account.email, "email_verified": True},
            "usage": {"plan": "trial", "used": 0, "limit": 3, "remaining": 3},
            "runs_remaining": 3,
            "live_available": False,
        }

    async def no_crawl(*_args: Any, **_kwargs: Any) -> tuple[list[Any], list[str]]:
        return [], []

    def no_muse(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("no live Muse calls in this test")

    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("META_MODEL_API_KEY", "")
    monkeypatch.setenv("DEMO_KEY", "")
    monkeypatch.setattr("src.api.billing.billing_available", lambda: True)
    fakes = {
        "resolve_account": fake_resolve,
        "load_workspace": fake_load,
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
        "src.services.accounts",
        "src.services.outcomes",
        "src.services.daily_brief",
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
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


def test_legal_links_and_shell_leftovers_e2e(legal_links_server: str) -> None:
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    script = f"""
from playwright.sync_api import sync_playwright

BASE = {legal_links_server!r}

def check_no_overflow(page, label):
    sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
    assert sw <= iw + 1, f"{{label}} overflow: scrollWidth={{sw}} > innerWidth={{iw}}"

with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        for width in (375, 1440):
            # Signed-out visitor: check signup/signin dialog + pricing dialog + footers
            gctx = browser.new_context(viewport={{"width": width, "height": 900}})
            gpage = gctx.new_page()
            gerrors = []
            gpage.on("pageerror", lambda e: gerrors.append(str(e)))

            gpage.goto(BASE + "/", wait_until="networkidle", timeout=20000)
            gpage.evaluate("window.museAccount.open('signup')")
            dlg = gpage.locator(".ma-dialog")
            dlg.wait_for(state="visible", timeout=10000)
            legal_links = dlg.locator(".ma-legal a").evaluate_all(
                "els => els.map(e => [e.textContent.trim(), e.getAttribute('href'), "
                "e.getAttribute('target')])"
            )
            assert legal_links == [
                ["Terms", "/static/legal/terms.html", "_blank"],
                ["Privacy", "/static/legal/privacy.html", "_blank"],
            ], legal_links
            dlg_text = dlg.inner_text()
            assert "you agree" not in dlg_text.lower(), dlg_text
            assert dlg.locator("input[type='checkbox']").count() == 0

            # Invalid email hint uses name@example.com
            gpage.fill("#ma-email", "not-an-email")
            gpage.click(".ma-dialog button[type='submit']")
            msg = gpage.locator(".ma-dialog .ma-message").inner_text()
            assert "name@example.com" in msg and "name@shop.com" not in msg, msg
            if width == 375:
                check_no_overflow(gpage, "auth-dialog@375")
            gpage.click(".ma-dialog .ma-close")

            # Plans / pricing dialog: Terms, Privacy, Refunds next to Secure checkout via Stripe
            gpage.evaluate("window.museShell.openPricing()")
            pdlg = gpage.locator(".ms-pricing")
            pdlg.wait_for(state="visible", timeout=10000)
            gpage.wait_for_function(
                "() => (document.querySelector('.ms-pricing .ms-muted')?.textContent || '')"
                ".includes('Secure checkout via Stripe')",
                timeout=10000,
            )
            pnote = pdlg.locator(".ms-muted").inner_text()
            assert "Secure checkout via Stripe" in pnote, pnote
            assert "you agree" not in pnote.lower(), pnote
            assert pdlg.locator("input[type='checkbox']").count() == 0
            plinks = pdlg.locator(".ms-pricing-legal a").evaluate_all(
                "els => els.map(e => [e.textContent.trim(), e.getAttribute('href'), "
                "e.getAttribute('target')])"
            )
            assert plinks == [
                ["Terms", "/static/legal/terms.html", "_blank"],
                ["Privacy", "/static/legal/privacy.html", "_blank"],
                ["Refunds", "/static/legal/refunds.html", "_blank"],
            ], plinks
            if width == 375:
                check_no_overflow(gpage, "pricing-dialog@375")
            gpage.click(".ms-pricing .ms-close")

            # Three newly footed pages: /first-ad, /progress, /welcome
            verified_hrefs = set()
            for path in ("/first-ad", "/progress", "/welcome"):
                resp = gpage.goto(BASE + path, wait_until="networkidle", timeout=20000)
                assert resp is not None and resp.status == 200, path
                flinks = gpage.locator("footer.site-footer a").evaluate_all(
                    "els => els.map(e => [e.textContent.trim(), e.getAttribute('href'), "
                    "e.getAttribute('target')]).filter(x => x[1].startsWith('/static/legal/'))"
                )
                assert flinks == [
                    ["Terms", "/static/legal/terms.html", "_blank"],
                    ["Privacy", "/static/legal/privacy.html", "_blank"],
                    ["Refunds", "/static/legal/refunds.html", "_blank"],
                ], (path, flinks)
                for _, href, _ in flinks:
                    verified_hrefs.add(href)
                if width == 375:
                    check_no_overflow(gpage, f"{{path}}@375")

            # Verify every legal link resolves to HTTP 200
            for href in sorted(verified_hrefs):
                r = gpage.goto(BASE + href, wait_until="domcontentloaded", timeout=20000)
                assert r is not None and r.status == 200, (href, r and r.status)

            assert not gerrors, f"Guest page errors at {{width}}: {{gerrors}}"
            gctx.close()

            # Signed-in account: Edit setup + /today brief logged-results channel & plural labels
            uctx = browser.new_context(viewport={{"width": width, "height": 900}})
            uctx.add_cookies([{{"name": "muse_e2e_user", "value": "lls-u1", "url": BASE}}])
            upage = uctx.new_page()
            upage.add_init_script(
                "try {{ localStorage.setItem('muse.autoimport.tried.v1:lls-u1', '1'); }}"
                " catch (_) {{}}"
            )
            uerrors = []
            upage.on("pageerror", lambda e: uerrors.append(str(e)))

            upage.goto(BASE + "/today", wait_until="networkidle", timeout=20000)
            upage.wait_for_function(
                "() => (document.getElementById('msBrief')?.innerText || '')"
                ".includes('LinkedIn teardown post')",
                timeout=15000,
            )
            brief_text = upage.locator("#msBrief").inner_text()
            assert "LinkedIn" in brief_text, brief_text
            assert "Website or direct" in brief_text, brief_text
            assert "shop_direct" not in brief_text, brief_text
            assert "1 order" in brief_text and "1 orders" not in brief_text, brief_text
            assert "2 orders" in brief_text, brief_text
            assert "1 click" in brief_text and "1 clicks" not in brief_text, brief_text
            if width == 375:
                check_no_overflow(upage, "/today-brief@375")

            upage.evaluate("window.museAccount.open('account')")
            setup_link = upage.locator(".ma-dialog a.ma-setup-link")
            setup_link.wait_for(state="visible", timeout=10000)
            assert setup_link.inner_text() == "Edit setup"
            assert not uerrors, f"Signed-in page errors at {{width}}: {{uerrors}}"
            uctx.close()

        # Sample mode /today keeps Performance trends wording unchanged
        sctx = browser.new_context(viewport={{"width": 1440, "height": 900}})
        spage = sctx.new_page()
        spage.goto(BASE + "/today?workspace=sample", wait_until="networkidle", timeout=20000)
        spage.wait_for_function(
            "() => (document.getElementById('msBrief')?.textContent || '')"
            ".includes('Performance trends')",
            timeout=15000,
        )
        assert "Performance trends" in (spage.locator("#msBrief").text_content() or "")
        sctx.close()
    finally:
        browser.close()
print("LEGAL_LINKS_SHELL_OK")
"""
    proc = subprocess.run(
        [python_bin, "-c", script],
        capture_output=True,
        text=True,
        timeout=240,
        check=False,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "LEGAL_LINKS_SHELL_OK" in proc.stdout
