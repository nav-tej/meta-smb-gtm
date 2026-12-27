"""Products + services ("both") walkthrough, maker wording, and legal analytics switch E2E.

Verifies:
1. Seller who sells products AND services (business_type="both", "Kiln & Wheel Pottery")
   across /welcome?edit=1, /, /today, /create, /first-ad, /digest, and /progress at 375
   and 1440 px (zero sideways scroll, zero page errors, zero live Muse calls).
2. Non-artist maker/shop wording in src/services/seller_memory.py for "products" and
   "both", while keeping "services" and business_type=None (sample artist) unchanged.
3. Legal pages (/static/legal/privacy.html, terms.html, refunds.html) mount the footer
   "Turn off analytics" / "Turn on analytics" switch in switch-only mode with ZERO
   requests to /api/v1/analytics/config and ZERO PostHog requests.
4. Under Do Not Track, footers render plain text "Analytics off (Do Not Track)" instead
   of a button reading "Turn off analytics".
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
from src.services.seller_memory import (
    SellerPreferences,
    rank_seller_recommendations,
)
from tests.test_api_calls_per_page_e2e import _find_playwright_python

REPO_ROOT = Path(__file__).resolve().parents[1]
COMP1_URL = "https://claycraftstudio.test"


def test_both_walkthrough_script_versions() -> None:
    """Changed scripts are bumped to 20261128-ag4; legal pages use switch-only mode."""
    for page in (
        "index.html",
        "welcome.html",
        "today.html",
        "creator.html",
        "first-ad.html",
        "digest.html",
        "progress.html",
        "profile.html",
    ):
        html = (REPO_ROOT / f"src/api/static/{page}").read_text(encoding="utf-8")
        assert "analytics.js?v=20261209-ea1" in html, page
        assert "account.js?v=20261207-cp2" in html, page
        assert "muse-shell.js?v=20261227-fp1" in html, page

    assert "today.js?v=20261227-fp1" in (REPO_ROOT / "src/api/static/today.html").read_text(
        encoding="utf-8"
    )
    assert "creator.js?v=20261227-fp1" in (REPO_ROOT / "src/api/static/creator.html").read_text(
        encoding="utf-8"
    )
    assert "first-ad.js?v=20261227-fp1" in (REPO_ROOT / "src/api/static/first-ad.html").read_text(
        encoding="utf-8"
    )
    assert "digest.js?v=20261207-cp2" in (REPO_ROOT / "src/api/static/digest.html").read_text(
        encoding="utf-8"
    )

    for legal in ("privacy.html", "terms.html", "refunds.html"):
        html = (REPO_ROOT / f"src/api/static/legal/{legal}").read_text(encoding="utf-8")
        assert 'src="/static/analytics.js?v=20261209-ea1" data-analytics="switch-only"' in html, (
            legal
        )


def _rank_for_type(
    business_type: str | None,
    *,
    business_name: str,
    goal: str,
) -> dict[str, Any]:
    return rank_seller_recommendations(
        business_name=business_name,
        business_type=business_type,
        preferences=SellerPreferences.model_validate(
            {
                "goal": goal,
                "access": {
                    "minutes_per_week": 45,
                    "channels": ["instagram", "facebook"],
                },
            }
        ),
    )


def test_seller_memory_maker_words_by_business_type() -> None:
    """Non-artist products and both avoid studio/artist words; services and sample stay intact."""
    prod = _rank_for_type("products", business_name="Ember & Wick", goal="Share our story")
    prod_blob = json.dumps(prod).lower()
    assert "studio story" not in prod_blob
    assert "featured work" not in prod_blob
    assert "studio storytelling" not in prod_blob
    assert "inspiring studios" not in prod_blob
    assert "custom commissions" not in prod_blob
    assert "entry work" not in prod_blob
    assert "ember & wick's best seller" in prod_blob
    assert "share the story behind" in prod_blob
    assert "read the story" in prod_blob
    assert "matches your storytelling focus" in prod_blob
    assert "invite custom orders for ember & wick" in prod_blob
    assert "product not specified. choose an item to feature." in prod_blob

    both = _rank_for_type("both", business_name="Kiln & Wheel Pottery", goal="More bookings")
    both_blob = json.dumps(both).lower()
    assert "studio story" not in both_blob
    assert "featured work" not in both_blob
    assert "studio storytelling" not in both_blob
    assert "inspiring studios" not in both_blob
    assert "custom commissions" not in both_blob
    assert "kiln & wheel pottery's best seller" in both_blob
    assert "share the story behind" in both_blob
    assert "read the story" in both_blob
    assert "invite bookings or custom orders for kiln & wheel pottery" in both_blob
    assert "gift or class angle" in both_blob
    assert "offer not specified. choose a product or service." in both_blob
    assert "matches your goal of more bookings or inquiries" in both_blob

    svc = _rank_for_type(
        "services", business_name="Northstar Advisory", goal="More client inquiries"
    )
    svc_blob = json.dumps(svc).lower()
    assert "northstar advisory's main service" in svc_blob
    assert "matches your goal of more inquiries" in svc_blob
    assert "service not named: choose the service or offer to promote." in svc_blob

    sample = _rank_for_type(None, business_name="SikhiArt", goal="Share our story")
    sample_blob = json.dumps(sample).lower()
    assert "sikhiart featured work" in sample_blob
    assert "share your studio story behind sikhiart featured work" in sample_blob
    assert "read studio story" in sample_blob
    assert "matches your studio storytelling focus" in sample_blob
    assert "invite custom commissions for sikhiart" in sample_blob
    assert "product not specified. choose a product or artwork." in sample_blob


def _potter_both_doc() -> dict[str, Any]:
    return {
        "onboarding": {
            "business_name": "Kiln & Wheel Pottery",
            "business_type": "both",
            "website_url": "https://kilnandwheel.test",
            "shop_urls": ["https://kilnandwheel.test"],
            "completed": True,
            "completed_at": "2026-11-15T10:00:00Z",
            "competitors": [
                {
                    "name": "Claycraft Studio",
                    "url": COMP1_URL,
                    "role": "similar_audience",
                    "rationale": "Sells stoneware mugs and Saturday beginner wheel workshops.",
                    "analysis_takeaway": "Pairs mug drops with weekend wheel class signups.",
                    "analyzed_at": "2026-11-24T12:00:00Z",
                    "ad_library_page_id": "314159265358",
                    "selected": True,
                }
            ],
        },
        "preferences": {
            "goal": "More bookings",
            "experience": "some",
            "access": {
                "minutes_per_week": 45,
                "channels": ["instagram", "facebook"],
                "can_change_prices": True,
                "ads_budget_band": "none",
            },
            "taste": {"tone": "warm_personal", "subjects_to_avoid": ""},
            "research_focus": "Stoneware mugs and weekend pottery wheel classes",
            "competitor_entries": [
                {
                    "name": "Claycraft Studio",
                    "url": COMP1_URL,
                    "role": "similar_audience",
                    "rationale": "Sells stoneware mugs and Saturday beginner wheel workshops.",
                    "analysis_takeaway": "Pairs mug drops with weekend wheel class signups.",
                    "analyzed_at": "2026-11-24T12:00:00Z",
                    "ad_library_page_id": "314159265358",
                    "selected": True,
                }
            ],
            "version": 1,
        },
        "outcomes": [
            {
                "id": "out_mug_class",
                "title": "Saturday wheel class + mug restock reel",
                "date": "2026-11-23",
                "channel": "instagram",
                "minutes": 30,
                "reach": 620,
                "clicks": 19,
                "orders": 4,
                "revenue": 260.0,
                "created_at": "2026-11-23T18:00:00Z",
            }
        ],
    }


def test_both_walkthrough_and_legal_analytics_e2e(monkeypatch: pytest.MonkeyPatch) -> None:
    """Walk all pages as a 'both' seller and verify legal switch-only + DNT text at 375/1440."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    stores: dict[str, dict[str, Any]] = {
        "both-potter": {"document": _potter_both_doc(), "version": 1},
    }
    sessions = {
        "both-potter": AccountSession(
            user_id="both-potter",
            email="hello@kilnandwheel.test",
            email_verified=True,
            access_token="tok-kwp",
            session_id=None,
        ),
    }

    async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = False):
        uid = request.cookies.get("muse_e2e_user")
        if uid in sessions:
            return sessions[uid]
        if require_verified:
            raise HTTPException(401, "Sign in required")
        return None

    async def fake_load(session: AccountSession) -> dict[str, Any]:
        return json.loads(json.dumps(stores[session.user_id]))

    async def fake_save(session, doc, expected_version=None, expected_owner=None):
        slot = stores[session.user_id]
        slot["document"] = json.loads(json.dumps(doc))
        slot["version"] = int(slot["version"]) + 1
        return json.loads(json.dumps(slot))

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

    async def no_crawl(*_args: Any, **_kwargs: Any) -> tuple[list[Any], list[str]]:
        return [], []

    def no_muse(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("no live Muse calls in this test")

    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("META_MODEL_API_KEY", "")
    monkeypatch.setenv("DEMO_KEY", "")
    monkeypatch.setenv("POSTHOG_KEY", "phc_both_test_key")
    monkeypatch.setenv("POSTHOG_HOST", "https://us.i.posthog.com")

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
        "src.api.digest_email",
        "src.api.intel",
        "src.api.media",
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

    base = f"http://127.0.0.1:{port}"
    script = f"""
import sys
from playwright.sync_api import sync_playwright

BASE = {base!r}

STUB_PH = '''
window.posthog = window.posthog || [];
window.posthog.init = function(key, opts) {{
  window.__phInitOpts = opts;
  window.posthog.__inited = true;
}};
window.posthog.capture = function() {{}};
window.posthog.identify = function() {{}};
window.posthog.reset = function() {{}};
window.posthog.opt_out_capturing = function() {{ window.__phOptedOut = true; }};
window.posthog.opt_in_capturing = function() {{ window.__phOptedOut = false; }};
'''

def intercept_posthog(ctx, hits):
    def handle(route):
        hits.append(route.request.url)
        route.fulfill(status=200, content_type='application/javascript', body=STUB_PH)
    ctx.route('**/*posthog.com/**', handle)

def check_no_overflow(page, label, width):
    overflow = page.evaluate('() => document.documentElement.scrollWidth - window.innerWidth')
    assert overflow <= 2, f'Sideways scroll on {{label}} at {{width}}px: {{overflow}}px'

with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        for width in (375, 1440):
            # --- Part 1: "both" seller walkthrough across all 7 pages ---
            ctx = browser.new_context(viewport={{'width': width, 'height': 900}})
            intercept_posthog(ctx, [])
            ctx.add_cookies([{{'name': 'muse_e2e_user', 'value': 'both-potter', 'url': BASE}}])
            page = ctx.new_page()
            page.add_init_script(
                "try {{ localStorage.setItem('muse.autoimport.tried.v1:both-potter', '1'); }}"
                " catch (_) {{}}"
            )
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))

            # /welcome?edit=1 opens profile directly in Setup v2
            page.goto(BASE + '/welcome?edit=1', wait_until='networkidle', timeout=20000)
            page.wait_for_selector('#wkScreenProfile:not([hidden])', timeout=15000)
            welcome_text = page.locator('body').inner_text()
            assert 'Kiln & Wheel Pottery' in welcome_text, welcome_text[:400]
            assert 'studio story' not in welcome_text.lower()
            assert 'featured work' not in welcome_text.lower()
            check_no_overflow(page, '/welcome?edit=1', width)

            # /
            page.goto(BASE + '/', wait_until='networkidle', timeout=20000)
            page.wait_for_function(
                "() => (document.body.innerText || '').includes('Kiln & Wheel Pottery')"
            )
            home_text = page.locator('body').inner_text()
            assert 'SikhiArt' not in home_text
            assert 'studio story' not in home_text.lower()
            assert 'featured work' not in home_text.lower()
            check_no_overflow(page, '/', width)

            # /today
            page.goto(BASE + '/today', wait_until='networkidle', timeout=20000)
            page.wait_for_function(
                "() => document.documentElement.dataset.museMode === 'account_own'"
                " && (document.body.innerText || '').includes('Kiln & Wheel Pottery')"
            )
            today_text = page.locator('body').inner_text()
            assert 'SikhiArt' not in today_text
            assert 'studio story' not in today_text.lower()
            assert 'featured work' not in today_text.lower()
            if page.locator('#todayWebsiteBar').is_hidden():
                page.locator('#changeItemToggle').click()
            assert page.locator('#quickFindItems').inner_text().strip() == 'Find items or pages'
            assert page.locator('#quickShopUrl').get_attribute('placeholder') == (
                'https://your-website.com'
            )
            # Open results details and check both-aware copy + counts
            page.click('#todayMore > summary')  # results, sources and the paid switch wait here
            page.evaluate("() => {{ document.getElementById('resultsDetails').open = true; }}")
            res_text = page.locator('#resultsDetails').inner_text()
            assert 'From your channel insights, shop or website.' in res_text
            page.fill('#clicks', '12')
            page.fill('#sales', '3')
            page.locator('#resultsForm button.secondary').click()
            page.wait_for_function(
                "() => (document.getElementById('insightTitle')?.textContent || '')"
                ".includes('sales or bookings')"
            )
            insight = page.locator('#insightTitle').inner_text()
            assert '12 link clicks' in insight
            assert '3 sales or bookings' in insight
            # Open item settings dialog and check both-aware fields
            if page.locator('#todayWebsiteBar').is_hidden():
                page.locator('#changeItemToggle').click()
            page.locator('#todayManualBtn').click()
            page.wait_for_function("() => document.getElementById('setup')?.open === true")
            modal_text = page.locator('#setup').inner_text()
            assert 'Your name / business' in modal_text
            assert 'Website or shop link' in modal_text
            assert 'Use this page or listing' in modal_text
            assert 'Weekly sales or bookings goal (optional)' in modal_text
            prod_ph = page.locator('#productName').get_attribute('placeholder')
            assert prod_ph == 'Name the product or service'
            visits_opt = page.locator('#goal option[value="visits"]').inner_text()
            assert visits_opt == 'Website or shop visits'
            page.locator('#closeSetup').click()
            check_no_overflow(page, '/today', width)

            # /create
            page.goto(BASE + '/create', wait_until='networkidle', timeout=20000)
            page.wait_for_function(
                "() => document.title === 'Custom post | Muse Growth Studio'"
            )
            if page.locator('#creatorImportPanel').is_hidden():
                page.locator('#creatorChangeWebsiteBtn').click()
            assert (page.locator('#importProducts').text_content() or '').strip() == (
                'Find items & pages'
            )
            assert (page.locator('#saveWebsiteOnlyBtn').text_content() or '').strip() == (
                'Save website'
            )
            seller_ph = page.locator('#sellerName').get_attribute('placeholder')
            assert seller_ph == 'Your business or shop'
            assert (page.locator('label[for="sellerName"]').text_content() or '').strip() == (
                'Your business or shop name'
            )
            assert page.locator('#shopUrl').get_attribute('placeholder') == (
                'https://your-website.com'
            )
            link_ph = page.locator('#productLink').get_attribute('placeholder') or ''
            assert link_ph == 'https://your-website.com/offer'
            desc_ph = page.locator('#productDescription').get_attribute('placeholder') or ''
            assert 'product or service' in desc_ph
            assert 'Your offer' in (page.locator('[data-step="0"]').text_content() or '')
            assert 'Bring people to my website' in (
                page.locator('[data-goal="visit"]').text_content() or ''
            )
            assert (page.locator('#generateButton').text_content() or '').strip() == (
                'Preview a scene'
            )
            assert 'selected destination, price and wording' in (
                page.locator('#reviewedLabelText').text_content() or ''
            )
            assert 'sales, bookings and reach' in (
                page.locator('#postingPlanNote').text_content() or ''
            )
            check_no_overflow(page, '/create', width)

            # /first-ad
            page.goto(BASE + '/first-ad', wait_until='networkidle', timeout=20000)
            page.wait_for_function(
                "() => (document.getElementById('faProductName')?.placeholder || '')"
                ".includes('weekend class')"
            )
            fa_text = page.locator('body').inner_text()
            assert 'custom orders, class bookings, or inquiries' in fa_text
            assert 'products, classes, or booking pages' in fa_text
            fa_name_ph = page.locator('#faProductName').get_attribute('placeholder') or ''
            assert 'AI growth audit' not in fa_name_ph
            assert fa_name_ph == 'e.g., Featured product, weekend class, or custom order'
            fa_cta_ph = page.locator('#faCta').get_attribute('placeholder')
            assert fa_cta_ph == 'e.g., Shop now, Book a spot, Send message'
            fa_aud_ph = page.locator('#faAudience').get_attribute('placeholder')
            assert fa_aud_ph == (
                'e.g., Local shoppers looking for handmade goods, classes, or gifts'
            )
            check_no_overflow(page, '/first-ad', width)

            # /digest
            page.goto(BASE + '/digest', wait_until='networkidle', timeout=20000)
            page.wait_for_function(
                "() => document.title === 'Digest | Muse Growth Studio'"
            )
            digest_text = page.locator('body').inner_text()
            assert 'Claycraft Studio' in digest_text
            assert 'SikhiArt' not in digest_text
            check_no_overflow(page, '/digest', width)

            # /progress
            page.goto(BASE + '/progress', wait_until='networkidle', timeout=20000)
            page.wait_for_function(
                "() => (document.body.innerText || '').includes('Saturday wheel class')"
            )
            prog_text = page.locator('body').inner_text()
            assert 'Clicks / inquiries' in prog_text
            assert 'Orders / bookings' in prog_text
            check_no_overflow(page, '/progress', width)

            assert errors == [], f'Page errors in both walkthrough at {{width}}px: {{errors}}'
            ctx.close()

            # --- Part 3a: Legal pages switch-only mode (0 config fetches, 0 PostHog loads) ---
            lctx = browser.new_context(
                viewport={{'width': width, 'height': 900}},
                timezone_id='America/Los_Angeles',
            )
            ph_hits = []
            config_hits = []
            intercept_posthog(lctx, ph_hits)
            lpage = lctx.new_page()
            lerrors = []
            lpage.on('pageerror', lambda e: lerrors.append(str(e)))
            lpage.on(
                'request',
                lambda req: config_hits.append(req.url)
                if '/api/v1/analytics/config' in req.url
                else None,
            )

            for legal_path in (
                '/static/legal/privacy.html',
                '/static/legal/terms.html',
                '/static/legal/refunds.html',
            ):
                lpage.goto(BASE + legal_path, wait_until='networkidle', timeout=20000)
                lpage.wait_for_timeout(200)
                check_no_overflow(lpage, legal_path, width)
                btn = lpage.locator('footer.site-footer button[data-analytics-toggle]')
                assert btn.count() == 1, f'Missing analytics toggle on {{legal_path}}'
                assert btn.is_visible(), f'Toggle not visible on {{legal_path}}'
                assert btn.inner_text() == 'Turn off analytics', (
                    f'Wrong initial label on {{legal_path}}: {{btn.inner_text()}}'
                )
                # Toggle off
                btn.click()
                assert btn.inner_text() == 'Turn on analytics'
                opt_val = lpage.evaluate("() => localStorage.getItem('muse.analytics.optout.v1')")
                assert opt_val == '1'
                # Persists across reload
                lpage.reload(wait_until='networkidle', timeout=20000)
                btn = lpage.locator('footer.site-footer button[data-analytics-toggle]')
                assert btn.inner_text() == 'Turn on analytics'
                # Toggle back on — MUST NOT fetch config or load PostHog on a legal page!
                btn.click()
                lpage.wait_for_timeout(250)
                assert btn.inner_text() == 'Turn off analytics'
                opt_val2 = lpage.evaluate("() => localStorage.getItem('muse.analytics.optout.v1')")
                assert opt_val2 is None

            assert config_hits == [], f'Legal page fetched config: {{config_hits}}'
            assert ph_hits == [], f'Legal page loaded PostHog: {{ph_hits}}'
            assert lpage.evaluate('() => window.__phInitOpts || null') is None

            # Opting out on a legal page carries over to the app pages
            lpage.locator('footer.site-footer button[data-analytics-toggle]').click()
            opt_val3 = lpage.evaluate("() => localStorage.getItem('muse.analytics.optout.v1')")
            assert opt_val3 == '1'
            lpage.goto(BASE + '/', wait_until='networkidle', timeout=20000)
            lpage.wait_for_timeout(250)
            assert ph_hits == [], f'PostHog loaded on / after legal-page opt-out: {{ph_hits}}'
            home_toggle = lpage.locator('footer.site-footer button[data-analytics-toggle]')
            assert home_toggle.inner_text() == 'Turn on analytics'
            assert lerrors == [], f'Page errors on legal pages at {{width}}px: {{lerrors}}'
            lctx.close()

            # --- Part 3b: Do Not Track shows plain text, not a button ---
            dctx = browser.new_context(
                viewport={{'width': width, 'height': 900}},
                timezone_id='America/Los_Angeles',
            )
            dnt_ph_hits = []
            dnt_cfg_hits = []
            intercept_posthog(dctx, dnt_ph_hits)
            dpage = dctx.new_page()
            dpage.add_init_script(
                "Object.defineProperty(navigator, 'doNotTrack', {{ get: () => '1' }});"
            )
            dpage.on(
                'request',
                lambda req: dnt_cfg_hits.append(req.url)
                if '/api/v1/analytics/config' in req.url
                else None,
            )
            derrors = []
            dpage.on('pageerror', lambda e: derrors.append(str(e)))

            for dnt_path in ('/', '/static/legal/privacy.html'):
                dpage.goto(BASE + dnt_path, wait_until='networkidle', timeout=20000)
                dpage.wait_for_timeout(250)
                check_no_overflow(dpage, f'DNT {{dnt_path}}', width)
                note = dpage.locator('footer.site-footer span[data-analytics-dnt]')
                assert note.count() == 1, f'Missing DNT span on {{dnt_path}}'
                assert note.is_visible(), f'DNT span not visible on {{dnt_path}}'
                assert note.inner_text() == 'Analytics off (Do Not Track)', (
                    f'Wrong DNT text: {{note.inner_text()}}'
                )
                btn_cnt = dpage.locator('footer.site-footer button[data-analytics-toggle]').count()
                assert btn_cnt == 0, f'Footer showed toggle button under DNT on {{dnt_path}}'
                footer_text = dpage.locator('footer.site-footer').inner_text()
                assert 'Turn off analytics' not in footer_text
                assert 'Turn on analytics' not in footer_text

            assert dnt_cfg_hits == [], f'Config fetched under DNT: {{dnt_cfg_hits}}'
            assert dnt_ph_hits == [], f'PostHog loaded under DNT: {{dnt_ph_hits}}'
            assert derrors == [], f'DNT page errors at {{width}}px: {{derrors}}'
            dctx.close()

        print('BOTH_WALKTHROUGH_AND_LEGAL_ANALYTICS_E2E_OK')
    finally:
        browser.close()
"""
    try:
        res = subprocess.run([pw_python, "-c", script], capture_output=True, text=True, timeout=180)
    finally:
        server.should_exit = True
        thread.join(timeout=5)
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert "BOTH_WALKTHROUGH_AND_LEGAL_ANALYTICS_E2E_OK" in res.stdout
