"""One post editor (/today as Create, /create as Custom post) and activation events E2E.

Verifies at 375 px and 1440 px:
1. One Create nav item pointing to /today, marked aria-current="page" on both /today and /create.
2. /today opens on the post: #postHook starts within first 900 px on 375 px phone for a seller
   with a saved website; "Change item" is closed then, and open by itself when no website or
   item is set; only one visible "Add photo" button; first-visit empty-listings note appears
   inside "Change item" and says "below", not "above".
3. Move handoffs (ranked move links + topMoveHref) land on /today and show #todayMoveBanner with
   "Why this fits:" or "Heads up:" (for over_budget), and "Custom post with more options ->"
   carries the handoff to /create.
4. /create ("Custom post") has no "Open Today's post" link, shows quiet "<- Quick post" in intro,
   hides the step-1 workspace switch for signed-in own accounts, collapses saved website to
   "Website: <site> · Change", and shows "Free draft".
5. Activation events (post_copied, post_downloaded, post_marked_posted, result_logged) fire with
   allowlisted keys only and never include post text, names, links, prices, or amounts.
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

PHOTO = Path(__file__).resolve().parent / "fixtures/product_photo.png"


def _workspace_doc(
    *,
    business_name: str,
    website_url: str,
    minutes_per_week: int,
) -> dict[str, Any]:
    shop_urls = [website_url] if website_url else []
    return {
        "onboarding": {
            "business_name": business_name,
            "business_type": "products",
            "website_url": website_url,
            "shop_urls": shop_urls,
            "completed": True,
            "completed_at": "2026-11-15T10:00:00Z",
            "competitors": [],
        },
        "preferences": {
            "goal": "More shop visits",
            "experience": "some",
            "access": {
                "minutes_per_week": minutes_per_week,
                "channels": ["instagram", "facebook", "website"],
                "can_change_prices": True,
                "ads_budget_band": "none",
            },
            "taste": {"tone": "warm_personal", "subjects_to_avoid": ""},
            "version": 1,
        },
        "outcomes": [],
    }


@pytest.fixture
def one_editor_server(monkeypatch: pytest.MonkeyPatch):
    stores: dict[str, dict[str, Any]] = {
        "saved-site": {
            "document": _workspace_doc(
                business_name="Kiln & Wheel Pottery",
                website_url="https://kilnandwheel.test",
                minutes_per_week=120,
            ),
            "version": 1,
            "owner_id": "saved-site",
        },
        "no-site": {
            "document": _workspace_doc(
                business_name="Cedar Loom Studio",
                website_url="",
                minutes_per_week=60,
            ),
            "version": 1,
            "owner_id": "no-site",
        },
        "tight-budget": {
            "document": _workspace_doc(
                business_name="Wild Meadow Prints",
                website_url="https://wildmeadow.test",
                minutes_per_week=5,
            ),
            "version": 1,
            "owner_id": "tight-budget",
        },
    }
    sessions = {
        uid: AccountSession(
            user_id=uid,
            email=f"{uid}@muse.test",
            email_verified=True,
            access_token=f"tok-{uid}",
            session_id=None,
        )
        for uid in stores
    }
    calls = {"muse": 0}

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
        calls["muse"] += 1
        raise AssertionError("No live Muse calls allowed in one-editor E2E")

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
        mod = importlib.import_module(name)
        for attr, fake in fakes.items():
            if hasattr(mod, attr):
                monkeypatch.setattr(mod, attr, fake)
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
        yield f"http://127.0.0.1:{port}", calls
    finally:
        server.should_exit = True
        thread.join(timeout=3)


def test_one_editor_layout_handoffs_and_activation_events_e2e(one_editor_server) -> None:
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    base_url, calls = one_editor_server
    script = f"""
import json
from playwright.sync_api import sync_playwright

BASE = {base_url!r}
PHOTO = {str(PHOTO)!r}
EXPECTED_NAV = ["Home", "Create", "Results", "Profile"]
SECRET_HOOK = "SECRET_HOOK_SENTINEL_XYZ"
SECRET_CAPTION = "SECRET_CAPTION_BODY_98765 https://secret-link.test $999"
SECRET_TITLE = "SECRET_RESULT_TITLE_4321"

def assert_no_overflow(page, label):
    ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    assert ov <= 2, f"Horizontal overflow on {{label}}: {{ov}}px"

def assert_nav_create_current(page, label):
    items = page.locator("header.ms-topbar .topbar-nav a.ms-nav-link").evaluate_all(
        "nodes => nodes.map(n => ({{label: n.textContent.trim(), href: n.getAttribute('href'), "
        "cur: n.getAttribute('aria-current')}}))"
    )
    assert [i["label"] for i in items] == EXPECTED_NAV, (label, items)
    assert "Today" not in [i["label"] for i in items], (label, items)
    create_items = [i for i in items if i["label"] == "Create"]
    assert len(create_items) == 1 and create_items[0]["href"].startswith("/today"), (
        label, create_items
    )
    current = [i["label"] for i in items if i["cur"] == "page"]
    assert current == ["Create"], (label, items)

def assert_no_sensitive_props(events):
    blob = json.dumps(events)
    for secret in (
        SECRET_HOOK, SECRET_CAPTION, SECRET_TITLE, "secret-link.test",
        "$999", "Kiln & Wheel", "Wild Meadow", "999", "4321",
    ):
        assert secret not in blob, f"Sensitive value {{secret!r}} leaked into analytics: {{events}}"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        # 1. Saved website at 375 px & 1440 px: nav, /today opens on post, /create Custom post
        for width in (375, 1440):
            ctx = browser.new_context(viewport={{"width": width, "height": 844}})
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": "saved-site", "url": BASE}}])
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.add_init_script(
                "try {{ localStorage.setItem("
                "'muse.autoimport.tried.v1:saved-site', 'today,create'); }} catch (_) {{}}"
            )

            # /today
            page.goto(BASE + "/today", wait_until="networkidle", timeout=20000)
            page.wait_for_function(
                "() => document.documentElement.dataset.museMode === 'account_own'"
            )
            assert page.title() == "Create | Muse Growth Studio", page.title()
            assert page.locator("main h1").inner_text().strip() == "Make this week’s post"
            assert "TODAY'S POST" not in page.locator("main").inner_text()
            assert_nav_create_current(page, f"/today@{{width}}")
            assert_no_overflow(page, f"/today@{{width}}")

            # Change item is closed when website is saved
            assert page.locator("#todayWebsiteBar").is_hidden(), (
                f"Change item should be closed by default at {{width}}px"
            )
            assert page.locator("#changeItemToggle").get_attribute("aria-expanded") == "false"

            # Exactly ONE visible "Add photo" button
            add_photo_count = page.evaluate('''() => {{
                return [...document.querySelectorAll('button, label')].filter(el => {{
                    if ((el.textContent || '').trim() !== 'Add photo') return false;
                    const r = el.getBoundingClientRect();
                    return r.width > 0 && r.height > 0 && !el.closest('[hidden]');
                }}).length;
            }}''')
            assert add_photo_count == 1, f"Expected 1 Add photo button, got {{add_photo_count}}"

            # On phone (375 px), #postHook starts inside the first 900 px
            hook_top = page.locator("#postHook").bounding_box()["y"]
            if width == 375:
                assert hook_top < 900, f"#postHook too low on 375px phone: {{hook_top}}px"

            # Opening Change item reveals website bar
            page.click("#changeItemToggle")
            assert page.locator("#todayWebsiteBar").is_visible()
            assert page.locator("#changeItemToggle").get_attribute("aria-expanded") == "true"

            # /create (Custom post)
            page.goto(BASE + "/create", wait_until="networkidle", timeout=20000)
            page.wait_for_function(
                "() => document.documentElement.dataset.museMode === 'account_own'"
            )
            assert page.title() == "Custom post | Muse Growth Studio", page.title()
            assert page.locator("main h1").inner_text().strip() == "A custom post"
            intro_text = page.locator("main .intro").inner_text()
            assert "Step by step: what to promote, the idea, your words, then share." in intro_text
            assert "Open Today" not in intro_text
            assert "Something you made" not in page.locator("body").inner_text()
            assert page.locator("#quickPostBackLink").is_visible()
            assert page.locator("#quickPostBackLink").inner_text().strip() == "← Quick post"
            assert page.locator("#modeBadge").inner_text().strip() == "Free draft"
            assert_nav_create_current(page, f"/create@{{width}}")
            assert_no_overflow(page, f"/create@{{width}}")

            # No workspace switch in step 1 for signed-in own seller; website collapsed
            assert page.locator("#workspaceChoices").is_hidden(), (
                "Workspace switch should be hidden in step 1 for own seller"
            )
            assert page.locator("#creatorSavedWebsiteBar").is_visible()
            assert "kilnandwheel.test" in page.locator("#creatorSavedWebsiteBar").inner_text()
            assert page.locator("#creatorImportPanel").is_hidden()

            assert not errors, errors
            ctx.close()

        # 2. Seller with NO saved website and NO item: Change item opens by itself
        ctx_no = browser.new_context(viewport={{"width": 375, "height": 844}})
        ctx_no.add_cookies([{{"name": "muse_e2e_user", "value": "no-site", "url": BASE}}])
        page_no = ctx_no.new_page()
        page_no.goto(BASE + "/today", wait_until="networkidle", timeout=20000)
        page_no.wait_for_function(
            "() => document.documentElement.dataset.museMode === 'account_own'"
        )
        assert page_no.locator("#todayWebsiteBar").is_visible(), (
            "Change item should open by itself when seller has neither website nor item"
        )
        assert page_no.locator("#changeItemToggle").get_attribute("aria-expanded") == "true"
        ctx_no.close()

        # 3. First-visit import finds no listings -> shows compact one-line failure without
        #    opening the full website-import panel (Setup v2 contract).
        ctx_fv = browser.new_context(viewport={{"width": 375, "height": 844}})
        ctx_fv.add_cookies([{{"name": "muse_e2e_user", "value": "saved-site", "url": BASE}}])
        page_fv = ctx_fv.new_page()
        page_fv.goto(BASE + "/today", wait_until="networkidle", timeout=20000)
        page_fv.wait_for_selector("#todayImportFailLine:not([hidden])", timeout=15000)
        fail_text = page_fv.locator("#todayImportFailLine").inner_text()
        assert "couldn't read" in fail_text.lower(), fail_text
        assert "add an item yourself" in fail_text.lower(), fail_text
        assert page_fv.locator("#todayWebsiteBar").is_hidden()
        ctx_fv.close()

        # 4. Move handoffs (both fitting and over_budget) land on /today with banner, and
        #    "Custom post with more options" carries the handoff to /create
        for uid, expected_prefix, wrong_prefix in (
            ("saved-site", "Why this fits:", "Heads up:"),
            ("tight-budget", "Heads up:", "Why this fits:"),
        ):
            ctx_m = browser.new_context(viewport={{"width": 1440, "height": 900}})
            ctx_m.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
            page_m = ctx_m.new_page()
            page_m.goto(BASE + "/", wait_until="networkidle", timeout=20000)
            page_m.wait_for_selector("#thisWeekPostBtn[href*='sm_handoff=']", timeout=15000)
            top_href = page_m.locator("#thisWeekPostBtn").get_attribute("href") or ""
            assert top_href.startswith("/today?sm_handoff="), (uid, top_href)

            page_m.locator("#thisWeekPostBtn").click()
            page_m.wait_for_url("**/today?sm_handoff=*")
            page_m.wait_for_selector("#todayMoveBanner:not([hidden])", timeout=15000)
            reason = page_m.locator("#todayMoveReason").inner_text().strip()
            assert reason.startswith(expected_prefix) and wrong_prefix not in reason, (
                uid, reason
            )

            # Carry handoff to /create via "Custom post with more options"
            custom_link = page_m.locator("#customPostLink")
            assert "Custom post with more options" in custom_link.inner_text()
            custom_href = custom_link.get_attribute("href") or ""
            assert custom_href.startswith("/create?") and "sm_handoff=" in custom_href, custom_href
            custom_link.click()
            page_m.wait_for_url("**/create*sm_handoff=*")
            page_m.wait_for_function(
                "() => document.documentElement.dataset.museMode === 'account_own'"
            )
            if not (page_m.input_value("#productName") or "").strip():
                page_m.fill("#productName", "Meadow print")
            page_m.locator("#productPhoto").set_input_files(PHOTO)
            page_m.wait_for_function(
                "() => (document.getElementById('productImage')?.getAttribute('src') || '')"
                ".length > 0"
            )
            page_m.locator("#nextButton").click()
            page_m.wait_for_selector("#handoffGuidanceBox:not([hidden])", timeout=15000)
            create_why = page_m.locator("#handoffWhyFits").inner_text().strip()
            assert create_why.startswith(expected_prefix) and wrong_prefix not in create_why, (
                uid, create_why
            )
            ctx_m.close()

        # 5. Activation events on /today, /create, and /progress with allowlisted props only
        ctx_ev = browser.new_context(
            viewport={{"width": 1440, "height": 900}}, accept_downloads=True
        )
        ctx_ev.add_cookies([{{"name": "muse_e2e_user", "value": "saved-site", "url": BASE}}])
        page_ev = ctx_ev.new_page()
        page_ev.add_init_script(
            "try {{ localStorage.setItem("
            "'muse.autoimport.tried.v1:saved-site', 'today,create'); }} catch (_) {{}}"
        )
        page_ev.goto(BASE + "/today", wait_until="networkidle", timeout=20000)
        page_ev.wait_for_function(
            "() => document.documentElement.dataset.museMode === 'account_own'"
        )
        page_ev.evaluate('''() => {{
            window.__tracked = [];
            window.museTrack = (name, props) => window.__tracked.push([name, props]);
            Object.defineProperty(navigator, 'clipboard', {{
                value: {{ writeText: async () => {{}} }},
                configurable: true,
            }});
        }}''')
        page_ev.set_input_files("#photo", PHOTO)
        page_ev.wait_for_selector("#noPhoto", state="hidden", timeout=10000)
        page_ev.fill("#postHook", SECRET_HOOK)
        page_ev.fill("#postCaption", SECRET_CAPTION)
        page_ev.check("#reviewed")
        page_ev.click("#copyOnly")
        page_ev.wait_for_timeout(150)
        with page_ev.expect_download():
            page_ev.click("#getPost")
        page_ev.wait_for_timeout(150)
        page_ev.click("#markPosted")
        page_ev.wait_for_timeout(150)
        today_events = page_ev.evaluate("window.__tracked")
        by_name_today = {{n: pr for n, pr in today_events}}
        for ev_name in ("post_copied", "post_downloaded", "post_marked_posted"):
            assert ev_name in by_name_today, (ev_name, today_events)
            pr = by_name_today[ev_name]
            expected_keys = {{"page", "workspace", "platform", "from_move"}}
            if ev_name == "post_marked_posted":
                expected_keys.add("edited_share")
                assert pr["edited_share"] in ("none", "under_half", "over_half"), pr
            assert set(pr.keys()) == expected_keys, (ev_name, pr)
            assert pr["page"] == "today" and pr["workspace"] == "own", (ev_name, pr)
            assert pr["platform"] == "instagram" and isinstance(pr["from_move"], bool), pr
        assert_no_sensitive_props(today_events)

        # /create activation events
        page_ev.goto(BASE + "/create", wait_until="networkidle", timeout=20000)
        page_ev.wait_for_function(
            "() => document.documentElement.dataset.museMode === 'account_own'"
        )
        page_ev.evaluate('''() => {{
            window.__tracked = [];
            window.museTrack = (name, props) => window.__tracked.push([name, props]);
            Object.defineProperty(navigator, 'clipboard', {{
                value: {{ writeText: async () => {{}} }},
                configurable: true,
            }});
        }}''')
        page_ev.fill("#productName", "Kiln Mug")
        page_ev.set_input_files("#productPhoto", PHOTO)
        page_ev.wait_for_function(
            "() => (document.getElementById('productImage')?.getAttribute('src') || '').length > 0"
        )
        page_ev.click('[data-step="2"]')
        page_ev.fill("#headline", SECRET_HOOK)
        page_ev.fill("#caption", SECRET_CAPTION)
        page_ev.check("#reviewed")
        page_ev.click('[data-step="3"]')
        page_ev.click("#copyCaption")
        page_ev.wait_for_timeout(150)
        with page_ev.expect_download():
            page_ev.click("#downloadFeed")
        page_ev.wait_for_timeout(150)
        page_ev.click("#markPostedCreate")
        page_ev.wait_for_timeout(150)
        create_events = page_ev.evaluate("window.__tracked")
        by_name_create = {{n: pr for n, pr in create_events}}
        for ev_name in ("post_copied", "post_downloaded", "post_marked_posted"):
            assert ev_name in by_name_create, (ev_name, create_events)
            pr = by_name_create[ev_name]
            expected_keys = {{"page", "workspace", "platform", "from_move"}}
            if ev_name == "post_marked_posted":
                expected_keys.add("edited_share")
                assert pr["edited_share"] in ("none", "under_half", "over_half"), pr
            assert set(pr.keys()) == expected_keys, (ev_name, pr)
            assert pr["page"] == "create" and pr["workspace"] == "own", (ev_name, pr)
            assert isinstance(pr["from_move"], bool), pr
        assert_no_sensitive_props(create_events)

        # /progress result_logged activation event
        page_ev.goto(BASE + "/progress", wait_until="networkidle", timeout=20000)
        page_ev.evaluate('''() => {{
            window.__tracked = [];
            window.museTrack = (name, props) => window.__tracked.push([name, props]);
        }}''')
        page_ev.click("#pgOpenLogBtn")
        page_ev.fill("#pgFormTitle", SECRET_TITLE)
        page_ev.select_option("#pgFormChannel", "instagram_feed")
        # Dec 23: the form is typed with or without a post link, and this seller's question is
        # orders (no goal saved, products), so the orders count is the question's own box.
        if page_ev.locator("#pgGoalCount").is_visible():
            page_ev.fill("#pgGoalCount", "2")
        else:
            page_ev.fill("#pgFormOrders", "2")
        page_ev.fill("#pgFormRevenue", "999")
        page_ev.click("#pgSubmitBtn")
        page_ev.wait_for_timeout(200)
        prog_events = page_ev.evaluate("window.__tracked")
        logged = [pr for n, pr in prog_events if n == "result_logged"]
        assert len(logged) == 1, prog_events
        assert set(logged[0].keys()) == {{
            "page", "workspace", "channel", "has_orders", "counted", "saved_to"
        }}, logged[0]
        # The server saved it, so the event says the account has it (Dec 9 audit).
        assert logged[0] == {{
            "page": "progress",
            "workspace": "own",
            "channel": "instagram_feed",
            "has_orders": True,
            "counted": "yes",
            "saved_to": "account",
        }}, logged[0]
        assert_no_sensitive_props(prog_events)
        ctx_ev.close()

        print("ONE_EDITOR_E2E_OK")
    finally:
        browser.close()
"""
    res = subprocess.run([pw_python, "-c", script], capture_output=True, text=True, timeout=240)
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert "ONE_EDITOR_E2E_OK" in res.stdout
    assert calls["muse"] == 0
