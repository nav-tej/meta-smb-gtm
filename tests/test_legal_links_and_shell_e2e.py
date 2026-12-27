"""E2E tests for legal links, sign-up/plans notices, Manage subscription, analytics & shell copy.

Verifies at 375 and 1440 px on a local server (zero overflow, zero page errors):
1. Sign-up dialog shows the exact terms/age-16 notice with Terms & Privacy links (no checkbox),
   sign-in keeps plain Terms · Privacy links, invalid email hint uses name@example.com,
   signed-in account shows "Edit setup".
2. Plans dialog shows the exact auto-renewal/age-18 notice with Terms & Refund links (+ Privacy)
   next to "Secure checkout via Stripe".
3. "Manage subscription" appears only for paid plans (hidden on trial, signed out, and sample),
   posts to /api/v1/billing/portal and follows the returned URL, and handles 409 cleanly.
4. /first-ad, /progress, and /welcome include the site footer with all 3 legal links + analytics
   toggle, and every legal link resolves to HTTP 200.
5. /today's brief logged results show human channel names ("LinkedIn", "Website or direct")
   and singular/plural counts ("1 order", "2 orders", "1 click"); sample mode stays unchanged.
6. Analytics (with PostHog host route-intercepted): loads on page load with no click;
   Europe/Berlin initializes cookieless with nothing stored on device; America/Los_Angeles loads
   normally; "Turn off analytics" opts out and survives reload, "Turn on analytics" restores it;
   Do Not Track prevents PostHog from loading.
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

EXPECTED_SIGNUP_NOTICE = (
    "By creating an account or continuing with Google, you agree to the "
    "Terms of Service and Privacy Policy, and confirm you're at least 16."
)
EXPECTED_PLANS_NOTICE = (
    "Plans renew automatically until you cancel. Cancel anytime in Account, "
    "Manage subscription. By subscribing, you agree to the Terms of Service "
    "and Refund Policy and confirm you're 18 or older."
)


def test_account_shell_and_analytics_versions_and_notices_contract() -> None:
    """Script versions are pinned (analytics.js 20261128-ag4, others 20261128-ag3).

    The exact notices live in JS.
    """
    for page in (
        "index.html",
        "today.html",
        "creator.html",
        "digest.html",
        "first-ad.html",
        "progress.html",
        "profile.html",
        "welcome.html",
    ):
        html = (REPO_ROOT / f"src/api/static/{page}").read_text(encoding="utf-8")
        assert "analytics.js?v=20261209-ea1" in html, page
        assert "account.js?v=20261207-cp2" in html, page
        assert "muse-shell.js?v=20261227-fp1" in html, page

    account_js = (REPO_ROOT / "src/api/static/account.js").read_text(encoding="utf-8")
    shell_js = (REPO_ROOT / "src/api/static/muse-shell.js").read_text(encoding="utf-8")
    assert "By creating an account or continuing with Google, you agree to the " in account_js
    assert "Plans renew automatically until you cancel." in shell_js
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
    sessions = {
        "lls-trial": AccountSession(
            user_id="lls-trial",
            email="trial@northstar.test",
            email_verified=True,
            access_token="tok-trial",
            session_id=None,
        ),
        "lls-paid": AccountSession(
            user_id="lls-paid",
            email="paid@northstar.test",
            email_verified=True,
            access_token="tok-paid",
            session_id=None,
        ),
    }
    store = {"document": _workspace_doc(), "version": 1}

    async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = False):
        uid = request.cookies.get("muse_e2e_user")
        if uid in sessions:
            return sessions[uid]
        if require_verified:
            raise HTTPException(401, "Sign in required")
        return None

    async def fake_load(account: AccountSession) -> dict[str, Any]:
        return {**json.loads(json.dumps(store)), "owner_id": account.user_id}

    async def fake_snapshot(account: AccountSession | None) -> dict[str, Any]:
        if account is None:
            return {"configured": True, "user": None, "usage": None, "live_available": False}
        is_paid = account.user_id == "lls-paid"
        return {
            "configured": True,
            "user": {"id": account.user_id, "email": account.email, "email_verified": True},
            "usage": {
                "plan": "starter" if is_paid else "trial",
                "used": 0,
                "limit": 20 if is_paid else 3,
                "remaining": 20 if is_paid else 3,
            },
            "runs_remaining": 20 if is_paid else 3,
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
    monkeypatch.setenv("POSTHOG_KEY", "phc_local_test_key")
    monkeypatch.setenv("POSTHOG_HOST", "https://us.i.posthog.com")
    from src.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setattr("src.api.billing.billing_available", lambda: True)
    fakes = {
        "resolve_account": fake_resolve,
        "load_workspace": fake_load,
        "snapshot": fake_snapshot,
    }
    for name in (
        "src.api.accounts",
        "src.api.billing",
        "src.api.onboarding",
        "src.api.preferences",
        "src.api.seller_memory",
        "src.api.daily_brief",
        "src.api.outcomes",
        "src.api.campaigns",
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
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        get_settings.cache_clear()


def test_legal_links_and_shell_leftovers_e2e(legal_links_server: str) -> None:
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    script = f"""
import json
from playwright.sync_api import sync_playwright

BASE = {legal_links_server!r}
EXPECTED_SIGNUP_NOTICE = {EXPECTED_SIGNUP_NOTICE!r}
EXPECTED_PLANS_NOTICE = {EXPECTED_PLANS_NOTICE!r}

# Lightweight fake PostHog array.js so no real external PostHog traffic ever leaves localhost.
FAKE_POSTHOG_JS = '''
window.__phBoot = window.__phBoot || [];
if (window.posthog && Array.isArray(window.posthog._i)) {{
  window.__phBoot = window.posthog._i.slice();
  const opts = (window.posthog._i[0] && window.posthog._i[0][1]) || {{}};
  window.__phInitOpts = opts;
  window.__phOptedOut = false;
  window.posthog.opt_out_capturing = () => {{ window.__phOptedOut = true; }};
  window.posthog.opt_in_capturing = () => {{ window.__phOptedOut = false; }};
  window.posthog.capture = () => {{}};
  window.posthog.register = () => {{}};
  window.posthog.identify = () => {{}};
  window.posthog.reset = () => {{}};
  if (opts.cookieless_mode !== 'always' && opts.persistence !== 'memory') {{
    try {{ localStorage.setItem('ph_local_test_cookie_marker', '1'); }} catch {{}}
    document.cookie = 'ph_local_test=1; path=/';
  }}
}}
'''

def check_no_overflow(page, label):
    sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
    assert sw <= iw + 1, f"{{label}} overflow: scrollWidth={{sw}} > innerWidth={{iw}}"

def intercept_posthog(ctx, hits):
    def handle(route):
        hits.append(route.request.url)
        route.fulfill(status=200, content_type="application/javascript", body=FAKE_POSTHOG_JS)
    ctx.route("**/*posthog.com/**", handle)

with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        for width in (375, 1440):
            # 1. Signed-out visitor (America/Los_Angeles): dialogs, notices, footers & normal PH
            us_hits = []
            gctx = browser.new_context(
                viewport={{"width": width, "height": 900}},
                timezone_id="America/Los_Angeles",
            )
            intercept_posthog(gctx, us_hits)
            gpage = gctx.new_page()
            gerrors = []
            gpage.on("pageerror", lambda e: gerrors.append(str(e)))

            gpage.goto(BASE + "/", wait_until="networkidle", timeout=20000)
            gpage.wait_for_function("() => Boolean(window.__phInitOpts)", timeout=10000)
            assert len(us_hits) >= 1, "PostHog should load automatically with no click"
            us_opts = gpage.evaluate("() => window.__phInitOpts")
            assert us_opts.get("cookieless_mode") != "always", us_opts
            assert us_opts.get("respect_dnt") is True, us_opts

            # Sign-up mode: exact terms notice + links, no checkbox
            gpage.evaluate("window.museAccount.open('signup')")
            dlg = gpage.locator(".ma-dialog")
            dlg.wait_for(state="visible", timeout=10000)
            signup_terms = dlg.locator(".ma-signup-terms")
            assert signup_terms.is_visible()
            assert signup_terms.inner_text().strip() == EXPECTED_SIGNUP_NOTICE, (
                signup_terms.inner_text()
            )
            assert dlg.locator("input[type='checkbox']").count() == 0
            assert not dlg.locator(".ma-manage-sub").is_visible()
            slinks = signup_terms.locator("a").evaluate_all(
                "els => els.map(e => [e.textContent.trim(), e.getAttribute('href'), "
                "e.getAttribute('target')])"
            )
            assert slinks == [
                ["Terms of Service", "/static/legal/terms.html", "_blank"],
                ["Privacy Policy", "/static/legal/privacy.html", "_blank"],
            ], slinks

            # Switch to sign-in mode: plain Terms · Privacy links only
            dlg.locator(".ma-tabs button", has_text="Sign in").click()
            assert not signup_terms.is_visible()
            legal_links = dlg.locator(".ma-legal a").evaluate_all(
                "els => els.map(e => [e.textContent.trim(), e.getAttribute('href'), "
                "e.getAttribute('target')])"
            )
            assert legal_links == [
                ["Terms", "/static/legal/terms.html", "_blank"],
                ["Privacy", "/static/legal/privacy.html", "_blank"],
            ], legal_links

            # Invalid email hint uses name@example.com
            gpage.fill("#ma-email", "not-an-email")
            gpage.click(".ma-dialog button[type='submit']")
            msg = gpage.locator(".ma-dialog .ma-message").inner_text()
            assert "name@example.com" in msg and "name@shop.com" not in msg, msg
            if width == 375:
                check_no_overflow(gpage, "auth-dialog@375")
            gpage.click(".ma-dialog .ma-close")

            # Plans dialog: exact renewal notice + Terms, Refund, Privacy links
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
            assert EXPECTED_PLANS_NOTICE in pnote, pnote
            assert pdlg.locator("input[type='checkbox']").count() == 0
            plinks = pdlg.locator(".ms-muted a").evaluate_all(
                "els => els.map(e => [e.textContent.trim(), e.getAttribute('href'), "
                "e.getAttribute('target')])"
            )
            assert plinks == [
                ["Terms of Service", "/static/legal/terms.html", "_blank"],
                ["Refund Policy", "/static/legal/refunds.html", "_blank"],
                ["Privacy", "/static/legal/privacy.html", "_blank"],
            ], plinks
            if width == 375:
                check_no_overflow(gpage, "pricing-dialog@375")
            gpage.click(".ms-pricing .ms-close")

            # Footer opt-out toggle: Turn off analytics -> persists on reload -> Turn on analytics
            toggle = gpage.locator("footer.site-footer [data-analytics-toggle]")
            toggle.wait_for(state="visible", timeout=10000)
            assert toggle.inner_text() == "Turn off analytics"
            toggle.click()
            assert toggle.inner_text() == "Turn on analytics"
            assert gpage.evaluate("() => localStorage.getItem('muse.analytics.optout.v1')") == "1"
            assert gpage.evaluate("() => window.__phOptedOut") is True

            # Reload: PostHog must NOT load while opted out
            before_reload_hits = len(us_hits)
            gpage.reload(wait_until="networkidle", timeout=20000)
            gpage.wait_for_timeout(300)
            assert len(us_hits) == before_reload_hits, "PostHog loaded despite stored opt-out"
            assert gpage.evaluate("() => window.__phInitOpts || null") is None
            toggle = gpage.locator("footer.site-footer [data-analytics-toggle]")
            assert toggle.inner_text() == "Turn on analytics"

            # Click "Turn on analytics": clears opt-out and loads PostHog again
            toggle.click()
            gpage.wait_for_function("() => Boolean(window.__phInitOpts)", timeout=10000)
            assert toggle.inner_text() == "Turn off analytics"
            assert gpage.evaluate("() => localStorage.getItem('muse.analytics.optout.v1')") is None
            assert len(us_hits) > before_reload_hits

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
                assert gpage.locator("footer.site-footer [data-analytics-toggle]").is_visible()
                for _, href, _ in flinks:
                    verified_hrefs.add(href)
                if width == 375:
                    check_no_overflow(gpage, f"{{path}}@375")

            for href in sorted(verified_hrefs):
                r = gpage.goto(BASE + href, wait_until="domcontentloaded", timeout=20000)
                assert r is not None and r.status == 200, (href, r and r.status)

            assert not gerrors, f"Guest page errors at {{width}}: {{gerrors}}"
            gctx.close()

            # 2. Europe/Berlin timezone: PostHog loads cookieless, zero device storage/cookies
            eu_hits = []
            ectx = browser.new_context(
                viewport={{"width": width, "height": 900}},
                timezone_id="Europe/Berlin",
            )
            intercept_posthog(ectx, eu_hits)
            epage = ectx.new_page()
            epage.goto(BASE + "/", wait_until="networkidle", timeout=20000)
            epage.wait_for_function("() => Boolean(window.__phInitOpts)", timeout=10000)
            eu_opts = epage.evaluate("() => window.__phInitOpts")
            assert eu_opts.get("cookieless_mode") == "always", eu_opts
            assert eu_opts.get("persistence") == "memory", eu_opts
            ph_ls = epage.evaluate(
                "() => Object.keys(localStorage).filter(k => k.includes('ph_'))"
            )
            ph_cookies = [c["name"] for c in ectx.cookies() if "ph_" in c["name"]]
            assert ph_ls == [], f"Europe cookieless wrote localStorage: {{ph_ls}}"
            assert ph_cookies == [], f"Europe cookieless wrote cookies: {{ph_cookies}}"
            # PostHog ignores opt_out_capturing() in cookieless mode, so turning analytics off
            # must drop every event (autocapture, pageviews) in before_send on the same page.
            sample = (
                "() => window.__phInitOpts.before_send("
                "{{event: '$autocapture', properties: {{}}}})"
            )
            assert epage.evaluate(sample) is not None, "before_send dropped events while opted in"
            epage.locator("footer.site-footer [data-analytics-toggle]").click()
            assert epage.evaluate(sample) is None, "events still sent after Turn off analytics"
            ectx.close()

            # 3. Do Not Track: PostHog never loads
            dnt_hits = []
            dctx = browser.new_context(
                viewport={{"width": width, "height": 900}},
                timezone_id="America/Los_Angeles",
            )
            intercept_posthog(dctx, dnt_hits)
            dpage = dctx.new_page()
            dpage.add_init_script(
                "Object.defineProperty(navigator, 'doNotTrack', {{ get: () => '1' }});"
            )
            dpage.goto(BASE + "/", wait_until="networkidle", timeout=20000)
            dpage.wait_for_timeout(300)
            assert dnt_hits == [], f"PostHog loaded under Do Not Track: {{dnt_hits}}"
            assert dpage.evaluate("() => window.__phInitOpts || null") is None
            dctx.close()

            # 4. Trial signed-in account: logged-results labels, Edit setup, NO Manage subscription
            tctx = browser.new_context(viewport={{"width": width, "height": 900}})
            intercept_posthog(tctx, [])
            tctx.add_cookies([{{"name": "muse_e2e_user", "value": "lls-trial", "url": BASE}}])
            tpage = tctx.new_page()
            tpage.add_init_script(
                "try {{ localStorage.setItem('muse.autoimport.tried.v1:lls-trial', '1'); }}"
                " catch (_) {{}}"
            )
            terrors = []
            tpage.on("pageerror", lambda e: terrors.append(str(e)))

            tpage.goto(BASE + "/today", wait_until="networkidle", timeout=20000)
            tpage.click("#msBrief.is-folded .ms-brief-toggle")  # one tap opens the brief
            tpage.wait_for_function(
                "() => (document.getElementById('msBrief')?.innerText || '')"
                ".includes('LinkedIn teardown post')",
                timeout=15000,
            )
            brief_text = tpage.locator("#msBrief").inner_text()
            assert "LinkedIn" in brief_text, brief_text
            assert "Website or direct" in brief_text, brief_text
            assert "shop_direct" not in brief_text, brief_text
            assert "1 order" in brief_text and "1 orders" not in brief_text, brief_text
            assert "2 orders" in brief_text, brief_text
            assert "1 click" in brief_text and "1 clicks" not in brief_text, brief_text
            if width == 375:
                check_no_overflow(tpage, "/today-brief@375")

            tpage.evaluate("window.museAccount.open('account')")
            setup_link = tpage.locator(".ma-dialog a.ma-setup-link")
            setup_link.wait_for(state="visible", timeout=10000)
            assert setup_link.inner_text() == "Edit setup"
            assert not tpage.locator(".ma-dialog .ma-manage-sub").is_visible(), (
                "Manage subscription must be hidden on trial accounts"
            )
            assert not terrors, f"Trial page errors at {{width}}: {{terrors}}"
            tctx.close()

            # 5. Paid signed-in account: Manage subscription visible, posts to /billing/portal,
            #    handles 409 message, and stays hidden in ?workspace=sample.
            pctx = browser.new_context(viewport={{"width": width, "height": 900}})
            intercept_posthog(pctx, [])
            pctx.add_cookies([{{"name": "muse_e2e_user", "value": "lls-paid", "url": BASE}}])
            ppage = pctx.new_page()
            portal_calls = []
            portal_mode = {{"kind": "409"}}

            def handle_portal(route):
                portal_calls.append(route.request.method)
                if portal_mode["kind"] == "409":
                    route.fulfill(
                        status=409,
                        content_type="application/json",
                        body=json.dumps({{"detail": "No billing account yet."}}),
                    )
                else:
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps({{"url": BASE + "/static/legal/refunds.html"}}),
                    )

            ppage.route("**/api/v1/billing/portal", handle_portal)
            ppage.goto(BASE + "/", wait_until="networkidle", timeout=20000)
            ppage.evaluate("window.museAccount.open('account')")
            manage_btn = ppage.locator(".ma-dialog .ma-manage-sub")
            manage_btn.wait_for(state="visible", timeout=10000)
            assert manage_btn.inner_text() == "Manage subscription"

            # 409 case
            manage_btn.click()
            ppage.wait_for_function(
                "() => (document.querySelector('.ma-dialog .ma-message')?.textContent || '')"
                ".includes('This account has no subscription yet.')",
                timeout=10000,
            )
            assert portal_calls == ["POST"], portal_calls

            # Success redirect case
            portal_mode["kind"] = "ok"
            manage_btn.click()
            ppage.wait_for_url("**/static/legal/refunds.html", timeout=10000)
            assert portal_calls == ["POST", "POST"], portal_calls

            # Hidden in sample shop even for paid account
            ppage.goto(BASE + "/?workspace=sample", wait_until="networkidle", timeout=20000)
            ppage.evaluate("window.museAccount.open('account')")
            ppage.locator(".ma-dialog").wait_for(state="visible", timeout=10000)
            assert not ppage.locator(".ma-dialog .ma-manage-sub").is_visible(), (
                "Manage subscription must be hidden in sample shop"
            )
            pctx.close()

        # 6. Sample mode /today keeps Performance trends wording unchanged
        sctx = browser.new_context(viewport={{"width": 1440, "height": 900}})
        intercept_posthog(sctx, [])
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
