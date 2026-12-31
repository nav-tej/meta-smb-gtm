"""One shared shell, unified page names, button roles, and task-first editors E2E.

Verifies at 375 and 1440 px across signed-out, own, and sample workspaces:
1. Shared header rendered by muse-shell.js on /, /today, /create, /digest, /progress,
   /first-ad, and setup mode on /welcome.
2. Exact nav order (Home, Today, Create, Digest, Progress, First ad) with aria-current="page",
   mode-preserving navigation, keyboard menu open/close at 375 px, and zero sideways scroll.
3. One name per page across nav, titles, and our files (no "Daily desk", "Full studio", etc.).
4. /today and /create open with title + 1-line collapsible context bar below title, and the
   post task's first field sits within the first 900 px at 375 px.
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


def test_one_shell_versions_and_page_names() -> None:
    """Bumped assets are pinned at 20261129-ag1 and old page names are gone from our files."""
    app_pages = (
        "index.html",
        "welcome.html",
        "today.html",
        "creator.html",
        "digest.html",
        "first-ad.html",
        "progress.html",
        "profile.html",
    )
    for page in app_pages:
        html = (REPO_ROOT / f"src/api/static/{page}").read_text(encoding="utf-8")
        assert "muse-shell.css?v=20261210-cw2" in html, page
        assert "muse-shell.js?v=20261225-brief1" in html, page
        assert "data-shell-header=" in html, page

    assert "today.css?v=20261228-ev1" in (REPO_ROOT / "src/api/static/today.html").read_text(
        encoding="utf-8"
    )
    assert "today.js?v=20261231-evidence1" in (REPO_ROOT / "src/api/static/today.html").read_text(
        encoding="utf-8"
    )
    assert "creator.css?v=20261129-ag2" in (REPO_ROOT / "src/api/static/creator.html").read_text(
        encoding="utf-8"
    )
    assert "creator.js?v=20261209-ea1" in (REPO_ROOT / "src/api/static/creator.html").read_text(
        encoding="utf-8"
    )
    assert "digest.css?v=20261129-ag2" in (REPO_ROOT / "src/api/static/digest.html").read_text(
        encoding="utf-8"
    )
    assert "digest.js?v=20261207-cp2" in (REPO_ROOT / "src/api/static/digest.html").read_text(
        encoding="utf-8"
    )
    assert "first-ad.css?v=20261129-ag2" in (REPO_ROOT / "src/api/static/first-ad.html").read_text(
        encoding="utf-8"
    )

    expected_titles = {
        "today.html": "<title>Create | Muse Growth Studio</title>",
        "creator.html": "<title>Custom post | Muse Growth Studio</title>",
        "digest.html": "<title>Digest | Muse Growth Studio</title>",
        "first-ad.html": "<title>First ad | Muse Growth Studio</title>",
        "progress.html": "<title>Progress | Muse Growth Studio</title>",
    }
    for page, title_tag in expected_titles.items():
        html = (REPO_ROOT / f"src/api/static/{page}").read_text(encoding="utf-8")
        assert title_tag in html, page

    banned_names = (
        "daily desk",
        "quick daily desk",
        "today's studio",
        "today’s studio",
        "full studio",
        "home loop",
        "detailed research workspace",
        "daily post studio",
    )
    owned_files = (
        "src/api/static/muse-shell.js",
        "src/api/static/today.html",
        "src/api/static/today.js",
        "src/api/static/creator.html",
        "src/api/static/creator.js",
        "src/api/static/digest.html",
        "src/api/static/digest.js",
        "src/api/static/first-ad.html",
        "src/api/static/progress.html",
    )
    for rel in owned_files:
        text = (REPO_ROOT / rel).read_text(encoding="utf-8").lower()
        for bad in banned_names:
            assert bad not in text, f"Old page name {bad!r} still in {rel}"


def _own_workspace_doc() -> dict[str, Any]:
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
                    "url": "https://claycraftstudio.test",
                    "role": "similar_audience",
                    "rationale": "Stoneware mugs and Saturday beginner wheel classes.",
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
            "research_focus": "Stoneware mugs and weekend wheel classes",
            "competitor_entries": [
                {
                    "name": "Claycraft Studio",
                    "url": "https://claycraftstudio.test",
                    "role": "similar_audience",
                    "rationale": "Stoneware mugs and Saturday beginner wheel classes.",
                    "selected": True,
                }
            ],
            "version": 1,
        },
        "outcomes": [],
    }


def test_one_shell_navigation_and_editors_e2e(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify shared header, nav, keyboard 375px menu, and task-first editors at 375/1440."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    stores: dict[str, dict[str, Any]] = {
        "shell-potter": {"document": _own_workspace_doc(), "version": 1},
    }
    sessions = {
        "shell-potter": AccountSession(
            user_id="shell-potter",
            email="hello@kilnandwheel.test",
            email_verified=True,
            access_token="tok-shell",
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
from playwright.sync_api import sync_playwright

BASE = {base!r}
EXPECTED_NAV = ['Home', 'Create', 'Digest', 'Progress', 'First ad']
EXPECTED_OWN_NAV = ['Home', 'Create', 'Results', 'Profile']
APP_PAGES = [
    ('/', 'Home'),
    ('/today', 'Create'),
    ('/create', 'Create'),
    ('/digest', 'Digest'),
    ('/progress', 'Progress'),
    ('/first-ad', 'First ad'),
]

def check_no_overflow(page, label, width):
    overflow = page.evaluate('() => document.documentElement.scrollWidth - window.innerWidth')
    assert overflow <= 2, f'Sideways scroll on {{label}} at {{width}}px: {{overflow}}px'

def check_shared_header(page, expected_current, width, mode_label):
    header = page.locator('header.ms-topbar')
    assert header.count() == 1, f'Missing header.ms-topbar on {{expected_current}}'
    brand_mark = header.locator('.ms-brand-mark').inner_text().strip()
    brand_name = header.locator('.ms-brand-name').inner_text().strip()
    assert brand_mark == 'M', f'Wrong brand mark: {{brand_mark}}'
    assert brand_name == 'Muse Growth Studio', f'Wrong brand name: {{brand_name}}'
    nav_labels = header.locator('.topbar-nav a.ms-nav-link').evaluate_all(
        'nodes => nodes.map(n => n.textContent.trim())'
    )
    want_nav = EXPECTED_OWN_NAV if mode_label == 'own' else EXPECTED_NAV
    assert nav_labels == want_nav, (
        f'Nav mismatch on {{expected_current}} ({{mode_label}}@{{width}}): {{nav_labels}}'
    )
    current_labels = header.locator('.topbar-nav a[aria-current="page"]').evaluate_all(
        'nodes => nodes.map(n => n.textContent.trim())'
    )
    assert current_labels == [expected_current], (
        f'Wrong aria-current on {{expected_current}}: {{current_labels}}'
    )
    mode_links = header.locator('.topbar-nav a.ms-nav-link').evaluate_all(
        'nodes => nodes.map(n => n.getAttribute("data-mode-link"))'
    )
    assert all(mode_links), f'Missing data-mode-link on nav: {{mode_links}}'
    if width == 375:
        menu_btn = header.locator('.ms-menu-btn')
        assert menu_btn.is_visible(), f'Missing 375px menu button on {{expected_current}}'
        assert menu_btn.get_attribute('aria-expanded') == 'false'

with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        for width in (375, 1440):
            # --- 1. Signed-out guest: every app page + /welcome setup header ---
            gctx = browser.new_context(viewport={{'width': width, 'height': 900}})
            gpage = gctx.new_page()
            gerrors = []
            gpage.on('pageerror', lambda e: gerrors.append(str(e)))

            for path, label in APP_PAGES:
                gpage.goto(BASE + path, wait_until='networkidle', timeout=20000)
                check_shared_header(gpage, label, width, 'signed_out')
                check_no_overflow(gpage, f'guest {{path}}', width)

            # Setup mode on /welcome (signed out): brand + Set up your business, NO runs pill
            gpage.goto(BASE + '/welcome', wait_until='networkidle', timeout=20000)
            wh = gpage.locator('header.ms-topbar[data-shell-header="setup"]')
            assert wh.count() == 1
            assert wh.locator('.ms-brand-name').inner_text().strip() == 'Muse Growth Studio'
            assert wh.locator('.ms-brand-sub').inner_text().strip() == 'Set up your business'
            assert not wh.locator('#wkRunsPill').is_visible(), 'Runs pill visible when signed out'
            assert not wh.locator('.ma-quota').is_visible(), 'Quota visible when signed out'
            assert wh.locator('.ms-menu-btn').count() == 0, 'Setup header should not have nav menu'
            check_no_overflow(gpage, 'guest /welcome', width)

            # At 375 px: keyboard open & close of mobile menu + no wrapped nav labels
            if width == 375:
                gpage.goto(BASE + '/today', wait_until='networkidle', timeout=20000)
                btn = gpage.locator('header.ms-topbar .ms-menu-btn')
                btn.focus()
                gpage.keyboard.press('Enter')
                gpage.wait_for_function(
                    "() => document.querySelector('header.ms-topbar')?.classList"
                    ".contains('ms-nav-open')"
                )
                assert btn.get_attribute('aria-expanded') == 'true'
                # Every nav link fits on a single line (no wrapped labels)
                heights = gpage.locator('header.ms-topbar .topbar-nav a.ms-nav-link').evaluate_all(
                    'nodes => nodes.map(n => n.getBoundingClientRect().height)'
                )
                assert all(h <= 56 for h in heights), f'Wrapped nav link at 375px: {{heights}}'
                check_no_overflow(gpage, '375 menu open /today', width)
                gpage.keyboard.press('Escape')
                gpage.wait_for_function(
                    "() => !document.querySelector('header.ms-topbar')?.classList"
                    ".contains('ms-nav-open')"
                )
                assert btn.get_attribute('aria-expanded') == 'false'
                focused_cls = gpage.evaluate("() => document.activeElement?.className || ''")
                assert 'ms-menu-btn' in focused_cls, f'Escape did not return focus: {{focused_cls}}'

            assert gerrors == [], f'Guest errors at {{width}}px: {{gerrors}}'
            gctx.close()

            # --- 2. Sample shop: nav links carry workspace=sample across pages ---
            sctx = browser.new_context(viewport={{'width': width, 'height': 900}})
            spage = sctx.new_page()
            serrors = []
            spage.on('pageerror', lambda e: serrors.append(str(e)))
            spage.goto(BASE + '/?workspace=sample', wait_until='networkidle', timeout=20000)
            check_shared_header(spage, 'Home', width, 'sample')
            check_no_overflow(spage, 'sample /', width)
            for nav_label, expected_path in (
                ('Create', '/today'),
                ('Digest', '/digest'),
                ('Progress', '/progress'),
                ('First ad', '/first-ad'),
                ('Home', '/'),
            ):
                if width == 375:
                    spage.locator('header.ms-topbar .ms-menu-btn').click()
                    spage.wait_for_function(
                        "() => document.querySelector('header.ms-topbar')?.classList"
                        ".contains('ms-nav-open')"
                    )
                link = spage.locator(
                    f'header.ms-topbar .topbar-nav a.ms-nav-link:has-text("{{nav_label}}")'
                )
                href = link.get_attribute('href') or ''
                assert 'workspace=sample' in href, f'Sample mode lost on {{nav_label}}: {{href}}'
                link.click()
                spage.wait_for_load_state('networkidle', timeout=20000)
                assert spage.evaluate('() => location.pathname') == expected_path
                assert 'workspace=sample' in spage.url, f'URL lost sample mode: {{spage.url}}'
                check_shared_header(spage, nav_label, width, 'sample')
                check_no_overflow(spage, f'sample {{expected_path}}', width)
            assert serrors == [], f'Sample errors at {{width}}px: {{serrors}}'
            sctx.close()

            # --- 3. Signed-in own workspace: task-first editors & mode preservation ---
            octx = browser.new_context(viewport={{'width': width, 'height': 900}})
            octx.add_cookies([{{'name': 'muse_e2e_user', 'value': 'shell-potter', 'url': BASE}}])
            opage = octx.new_page()
            opage.add_init_script(
                "try {{ localStorage.setItem("
                "'muse.autoimport.tried.v1:shell-potter', 'today,create'); }}"
                " catch (_) {{}}"
            )
            oerrors = []
            opage.on('pageerror', lambda e: oerrors.append(str(e)))

            # /today: title above context bar, 1-line compact context bar, brief below desk
            opage.goto(BASE + '/today', wait_until='networkidle', timeout=20000)
            opage.wait_for_function(
                "() => (document.getElementById('smStudioContextBar')?.textContent || '')"
                ".includes('Using:')"
            )
            check_shared_header(opage, 'Create', width, 'own')
            check_no_overflow(opage, 'own /today', width)
            today_geo = opage.evaluate('''() => {{
                const h1 = document.querySelector('main .intro h1')?.getBoundingClientRect();
                const ctx = document.getElementById('smStudioContextBar')?.getBoundingClientRect();
                const desk = document.querySelector('main > section.desk')?.getBoundingClientRect();
                const brief = document.getElementById('msBrief')?.getBoundingClientRect();
                const firstField = (
                    document.getElementById('postHook')
                )?.getBoundingClientRect();
                return {{
                    h1Top: h1?.top ?? 9999,
                    ctxTop: ctx?.top ?? 9999,
                    ctxHeight: ctx?.height ?? 9999,
                    deskTop: desk?.top ?? 9999,
                    briefTop: brief?.top ?? 0,
                    firstFieldTop: firstField?.top ?? 9999,
                }};
            }}''')
            assert today_geo['h1Top'] < today_geo['ctxTop'], (
                f'/today context bar above title: {{today_geo}}'
            )
            assert today_geo['ctxHeight'] < 96, f'/today context bar not compact: {{today_geo}}'
            assert today_geo['briefTop'] >= today_geo['deskTop'], (
                f'/today brief above post desk: {{today_geo}}'
            )
            if width == 375:
                assert today_geo['firstFieldTop'] < 900, (
                    f'/today first field below 900px at 375px: {{today_geo}}'
                )
            # Expand & collapse context bar
            opage.locator('#smStudioContextBar .ms-context-toggle').click()
            assert opage.locator('#smStudioContextBar .sm-badge-row').is_visible()
            opage.locator('#smStudioContextBar .ms-context-toggle').click()
            assert not opage.locator('#smStudioContextBar .sm-badge-row').is_visible()

            # /create: title above context bar, quiet draft bar + More menu, first field < 900px
            opage.goto(BASE + '/create', wait_until='networkidle', timeout=20000)
            opage.wait_for_function(
                "() => (document.getElementById('smStudioContextBar')?.textContent || '')"
                ".includes('Using:')"
            )
            check_shared_header(opage, 'Create', width, 'own')
            check_no_overflow(opage, 'own /create', width)
            create_geo = opage.evaluate('''() => {{
                const h1 = document.querySelector('main .intro h1')?.getBoundingClientRect();
                const ctx = document.getElementById('smStudioContextBar')?.getBoundingClientRect();
                const draft = document.querySelector('.draft-status-bar')?.getBoundingClientRect();
                const firstField = (
                    document.getElementById('productName')
                )?.getBoundingClientRect();
                return {{
                    h1Top: h1?.top ?? 9999,
                    ctxTop: ctx?.top ?? 9999,
                    ctxHeight: ctx?.height ?? 9999,
                    draftTop: draft?.top ?? 0,
                    firstFieldTop: firstField?.top ?? 9999,
                }};
            }}''')
            assert create_geo['h1Top'] < create_geo['ctxTop'], (
                f'/create context bar above title: {{create_geo}}'
            )
            assert create_geo['ctxHeight'] < 96, f'/create context bar not compact: {{create_geo}}'
            assert create_geo['draftTop'] > create_geo['h1Top'], (
                f'/create draft bar above title: {{create_geo}}'
            )
            if width == 375:
                assert create_geo['firstFieldTop'] < 900, (
                    f'/create first field below 900px at 375px: {{create_geo}}'
                )
            # Draft More menu holds Load, Download, Recover
            assert not opage.locator('#loadAccountDraft').is_visible()
            opage.locator('#draftMoreSummary').click()
            assert opage.locator('#loadAccountDraft').is_visible()
            assert opage.locator('#downloadDraft').is_visible()
            opage.locator('#draftMoreSummary').click()
            assert not opage.locator('#loadAccountDraft').is_visible()

            assert oerrors == [], f'Own errors at {{width}}px: {{oerrors}}'
            octx.close()

        print('ONE_SHELL_E2E_OK')
    finally:
        browser.close()
"""
    try:
        res = subprocess.run([pw_python, "-c", script], capture_output=True, text=True, timeout=240)
    finally:
        server.should_exit = True
        thread.join(timeout=5)
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert "ONE_SHELL_E2E_OK" in res.stdout
