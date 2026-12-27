# ruff: noqa: E501
"""Phase B E2E tests: Setup v2 and Create (/today) from the seller memory profile (Dec 1)."""

from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import textwrap
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
import pytest
import uvicorn

from src.api.main import STATIC_DIR, app
from src.services.accounts import AccountSession
from src.services.seller_profile import scan_site_for_profile
from src.utils.sitemap import HostRateLimiter

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "profile_sites"

BANNED_SETUP_RE = re.compile(
    r"\b(?:runs?|crawl(?:ed|ing|s)?|watchlist|digest|handoff|placement|muse\s+spark|muse\s+image)\b",
    re.IGNORECASE,
)


def _find_playwright_python() -> str | None:
    for candidate in (
        os.environ.get("PLAYWRIGHT_PYTHON"),
        "/usr/bin/python3",
        sys.executable,
        shutil.which("python3") or "",
    ):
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


def _fixture_transport(site_name: str, *, blocked: bool = False) -> httpx.MockTransport:
    site_dir = FIXTURES_DIR / site_name

    def handler(request: httpx.Request) -> httpx.Response:
        path = urlparse(str(request.url)).path.rstrip("/") or "/"
        if path == "/robots.txt":
            if blocked:
                return httpx.Response(200, text="User-agent: *\nDisallow: /\n")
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


def test_setup_v2_html_has_no_four_step_wizard_or_banned_words() -> None:
    """Mutation check #3 guard: Setup v2 replaces the 4-step stepper and removes banned words."""
    html_text = (STATIC_DIR / "welcome.html").read_text(encoding="utf-8")
    assert 'id="wkScreenLink"' in html_text
    assert 'id="wkScreenReading"' in html_text
    assert 'id="wkScreenGaps"' in html_text
    assert 'id="wkScreenProfile"' in html_text
    assert 'id="wkScreenRecs"' in html_text
    # Four-step setup must not exist.
    for old_marker in (
        'id="wkStep1"',
        'id="wkStep2"',
        'id="wkStep3"',
        'id="wkStep4"',
        "Step 1 of 4",
        "Your socials",
    ):
        assert old_marker not in html_text, f"Old 4-step marker still in welcome.html: {old_marker}"
    # Strip <head>/<script>/<link>/<footer tags and check visible setup text for banned words.
    main_html = html_text[html_text.index("<main") : html_text.index("</main>")]
    visible_text = re.sub(r"<[^>]+>", " ", main_html)
    m = BANNED_SETUP_RE.search(visible_text)
    assert m is None, f"Banned word '{m.group(0)}' found in welcome.html main copy"


@pytest.fixture
def setup_v2_server(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[str, dict[str, dict[str, Any]]]]:
    """Run local 127.0.0.1 FastAPI server with per-user workspaces & offline fixture scanning."""
    stores: dict[str, dict[str, Any]] = {}

    def _get_store(uid: str) -> dict[str, Any]:
        if uid not in stores:
            stores[uid] = {"version": 1, "owner_id": uid, "document": {}}
        return stores[uid]

    # Seed a seller whose website fails auto-import on /today (Mutation #4 guard).
    stores["u-fail-import"] = {
        "version": 1,
        "owner_id": "u-fail-import",
        "document": {
            "onboarding": {
                "business_name": "Broken Shop",
                "business_type": "products",
                "creator_kind": "art",
                "website_url": "https://blocked-shop.test/",
                "shop_urls": ["https://blocked-shop.test/"],
                "completed": True,
                "completed_at": "2026-12-01T10:00:00Z",
            },
            "preferences": {"memory_entries": []},
        },
    }

    # Seed a seller with a dismissed entry and an accepted entry + voice traits/samples (Mutation #2 guard).
    stores["u-dismissed-check"] = {
        "version": 2,
        "owner_id": "u-dismissed-check",
        "document": {
            "onboarding": {
                "business_name": "Cedar Ridge Prints",
                "business_type": "products",
                "creator_kind": "art",
                "website_url": "https://cedar-ridge-prints.test/",
                "shop_urls": ["https://cedar-ridge-prints.test/"],
                "completed": True,
                "completed_at": "2026-12-01T10:00:00Z",
            },
            "preferences": {
                "memory_entries": [
                    {
                        "id": "scan-offer-dismissed",
                        "key": "offer.item.1",
                        "label": "Item 1",
                        "value": "DISMISSED PAINTING DO NOT USE ($999)",
                        "title": "DISMISSED PAINTING DO NOT USE",
                        "price": "$999",
                        "image": "https://cedar-ridge-prints.test/images/misty-harbor.jpg",
                        "url": "https://cedar-ridge-prints.test/products/dismissed",
                        "source": "shop_scan",
                        "source_url": "https://cedar-ridge-prints.test/products/dismissed",
                        "status": "dismissed",
                        "confidence": "observed",
                    },
                    {
                        "id": "scan-offer-accepted",
                        "key": "offer.item.2",
                        "label": "Item 2",
                        "value": "Misty Harbor Archival Print ($48)",
                        "title": "Misty Harbor Archival Print",
                        "price": "$48",
                        "url": "https://cedar-ridge-prints.test/products/misty-harbor-print",
                        "source": "shop_scan",
                        "source_url": "https://cedar-ridge-prints.test/products/misty-harbor-print",
                        "status": "accepted",
                        "confidence": "observed",
                    },
                    {
                        "id": "v-trait-1",
                        "key": "voice.trait.1",
                        "label": "Voice trait",
                        "value": "quiet and coastal",
                        "source": "user_input",
                        "status": "accepted",
                    },
                    {
                        "id": "v-trait-proposed",
                        "key": "voice.trait.2",
                        "label": "Voice trait",
                        "value": "LOUD UNCONFIRMED TRAIT",
                        "source": "shop_scan",
                        "status": "proposed",
                    },
                    {
                        "id": "v-sample-1",
                        "key": "voice.sample.1",
                        "label": "Voice sample",
                        "value": "Painted on cotton rag paper at morning low tide.",
                        "source": "user_input",
                        "status": "accepted",
                    },
                ]
            },
        },
    }

    stores["u-bad-link"] = {
        "version": 2,
        "owner_id": "u-bad-link",
        "document": {
            "onboarding": {
                "business_name": "Cedar Ridge Prints",
                "business_type": "products",
                "creator_kind": "art",
                "website_url": "https://cedar-ridge-prints.test/",
                "shop_urls": ["https://cedar-ridge-prints.test/"],
                "completed": True,
                "completed_at": "2026-12-01T10:00:00Z",
            },
            "preferences": {
                "memory_entries": [
                    {
                        "id": "scan-offer-bad-link",
                        "key": "offer.item.1",
                        "label": "Item 1",
                        "value": "Harbor Print ($48)",
                        "title": "Harbor Print",
                        "url": "javascript:alert(1)",
                        "source": "shop_scan",
                        "source_url": "javascript:alert(1)",
                        "status": "proposed",
                        "confidence": "observed",
                    }
                ]
            },
        },
    }

    async def fake_resolve(
        request: Any, _response: Any = None, require_verified: bool = False
    ) -> AccountSession | None:
        uid = request.cookies.get("muse_e2e_user")
        if uid:
            return AccountSession(
                user_id=uid,
                email=f"{uid}@example.test",
                email_verified=True,
                access_token="tok-setup-v2",
                session_id="sess-setup-v2",
            )
        if require_verified:
            from fastapi import HTTPException

            raise HTTPException(401, "Sign in required")
        return None

    async def fake_load(acc: AccountSession) -> dict[str, Any]:
        return json.loads(json.dumps(_get_store(acc.user_id)))

    async def fake_save(
        acc: AccountSession,
        doc: dict[str, Any],
        expected_version: int | None = None,
        expected_owner: str | None = None,
    ) -> dict[str, Any]:
        slot = _get_store(acc.user_id)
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
        "cedar-ridge-prints.test": ("art_shop", False),
        "northstar-ops.test": ("consultant", False),
        "claire-bennett-books.test": ("author", False),
        "pinecone-ceramics.test": ("sparse_site", False),
        "blocked-site.test": ("art_shop", True),
    }

    async def fake_scan_site_for_profile(primary_url: str, **kwargs: Any) -> Any:
        host = (urlparse(primary_url).hostname or "").lower()
        site_name, is_blocked = host_to_fixture.get(host, ("sparse_site", False))
        transport = _fixture_transport(site_name, blocked=is_blocked)
        async with httpx.AsyncClient(transport=transport) as client:
            return await scan_site_for_profile(
                primary_url,
                http_client=client,
                resolver=_public_resolver,
                rate_limiter=HostRateLimiter(min_interval_seconds=0),
                **kwargs,
            )

    async def fake_collect_entries(*_args: Any, **_kwargs: Any) -> tuple[list[Any], list[str]]:
        return [], []

    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("META_MODEL_API_KEY", "")
    monkeypatch.setenv("DEMO_KEY", "")

    import importlib

    for mod_name in (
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
    monkeypatch.setattr("src.api.profile.scan_site_for_profile", fake_scan_site_for_profile)
    monkeypatch.setattr("src.api.intel.collect_entries", fake_collect_entries)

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
    yield f"http://127.0.0.1:{port}", stores
    server.should_exit = True


def test_setup_v2_full_browser_flows_at_375_and_1440(
    setup_v2_server: tuple[str, dict[str, dict[str, Any]]],
) -> None:
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright Python runtime unavailable")

    base_url, stores = setup_v2_server
    shots_dir = ""
    if os.environ.get("CAPTURE_SETUP_V2_SHOTS") == "1":
        out = (
            Path(__file__).resolve().parents[1]
            / "docs"
            / "launch"
            / "screenshots"
            / "setup-v2-dec01"
        )
        out.mkdir(parents=True, exist_ok=True)
        shots_dir = str(out)

    script = textwrap.dedent(
        f"""
        import json, os, re
        from playwright.sync_api import sync_playwright

        BASE = {base_url!r}
        SHOTS = {shots_dir!r}
        BANNED = re.compile(
            r"\\b(?:runs?|crawl(?:ed|ing|s)?|watchlist|digest|handoff|placement|muse\\s+spark|muse\\s+image)\\b",
            re.IGNORECASE,
        )

        def check_no_banned_on_setup(page, label):
            txt = page.locator("main#wkMain").inner_text()
            m = BANNED.search(txt)
            assert m is None, f"Banned word {{m.group(0)!r}} on {{label}}: {{txt[:300]}}"

        def check_no_overflow(page, label):
            over = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 2")
            assert not over, f"Horizontal overflow on {{label}}"

        def check_every_card_has_source_link(page, label):
            cards = page.locator("#wkProfileCards .wk-profile-card")
            count = cards.count()
            assert 1 <= count <= 6, f"Expected 1..6 cards on {{label}}, got {{count}}"
            for i in range(count):
                card = cards.nth(i)
                links = card.locator("a.wk-source-link[href]")
                assert links.count() >= 1, f"Card {{i}} missing source link on {{label}}"
                href = links.first.get_attribute("href") or ""
                assert href.startswith("http"), f"Card {{i}} invalid source href {{href!r}} on {{label}}"

        def open_everything_we_read(page):
            # Folded on a first setup (Dec 27): the summary is the step, one tap opens every card.
            fold = page.locator("#wkProfileDetails")
            assert fold.evaluate("el => el.open") is False, "the cards must start folded"
            assert not page.locator("#wkProfileCards").is_visible()
            page.click("#wkProfileDetails > summary")
            page.wait_for_selector("#wkProfileCards .wk-profile-card", state="visible")

        def attach_offline_guard(ctx):
            ctx.route(lambda u: not u.startswith(BASE) and not u.startswith("data:"), lambda r: r.abort())

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            for width in (375, 1440):
                # --- 1. Art shop fixture: 1 link -> 1 click to profile -> Looks right / Edit / Remove persist -> Make this post ---
                uid = f"u-art-{{width}}"
                ctx = browser.new_context(viewport={{"width": width, "height": 844}})
                attach_offline_guard(ctx)
                ctx.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
                page = ctx.new_page()
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))

                page.goto(BASE + "/welcome", wait_until="domcontentloaded")
                page.wait_for_selector("#wkScreenLink:not([hidden])")
                check_no_banned_on_setup(page, f"art-link-{{width}}")
                check_no_overflow(page, f"art-link-{{width}}")
                if SHOTS and width == 375:
                    page.screenshot(path=os.path.join(SHOTS, "screen1-link-375.png"), full_page=True)

                page.fill("#wkWorkLink", "https://cedar-ridge-prints.test/")
                # Dec 3: nothing is preselected, so the scan decides from evidence on the site.
                assert page.locator("input[name='wkKind']:checked").count() == 0, "No chip may be preselected"
                # Click 1: Read my pages (free) -> reaches profile!
                with page.expect_request(lambda r: "/api/v1/profile/scan" in r.url) as scan_req:
                    page.click("#wkReadPagesBtn")
                scan_body = json.loads(scan_req.value.post_data or "{{}}")
                assert scan_body.get("creator_kind") is None and scan_body.get("business_type") is None, scan_body
                page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
                guess = page.locator("#wkKindGuess").inner_text()
                assert "We think you offer products." in guess and "Misty Harbor" in guess, guess
                guess_href = page.locator("#wkKindGuess a.wk-source-link").get_attribute("href") or ""
                assert guess_href.startswith("https://cedar-ridge-prints.test/"), guess_href
                assert page.locator("#wkKindGuess .wk-kind-guess-options").is_hidden()
                assert page.locator("input[name='wkKind'][value='art']").is_checked()
                check_no_banned_on_setup(page, f"art-profile-{{width}}")
                check_no_overflow(page, f"art-profile-{{width}}")
                open_everything_we_read(page)
                check_no_banned_on_setup(page, f"art-profile-open-{{width}}")
                check_no_overflow(page, f"art-profile-open-{{width}}")
                check_every_card_has_source_link(page, f"art-profile-{{width}}")

                # Goal chip present; What people say visible with 2 quotes; Who it's for labelled as a guess.
                assert "Looks like you want" in page.locator("#wkProfileGoalBanner").inner_text()
                assert page.locator("#wkProfileCards [data-card-id='what_people_say']").is_visible()
                who_card = page.locator("#wkProfileCards [data-card-id='who_its_for']")
                if who_card.count():
                    assert "guess" in who_card.inner_text().lower()

                if SHOTS and width == 375:
                    page.screenshot(path=os.path.join(SHOTS, "screen3-profile-375.png"), full_page=True)

                # Looks right on item 1, Edit item 2, Remove item 3 -> reload /welcome?edit=1 and verify persistence!
                row1 = page.locator("[data-entry-id='scan-offer-item-1']")
                row1.locator("[data-entry-action='accept']").click()
                page.wait_for_function('''() => document.querySelector("[data-entry-id='scan-offer-item-1']")?.dataset.entryStatus === 'accepted' ''')

                row2 = page.locator("[data-entry-id='scan-offer-item-2']")
                row2.locator("[data-entry-action='edit']").click()
                row2.locator(".wk-entry-editor input").fill("Alpine Morning Framed Edition ($340)")
                row2.locator(".wk-entry-editor button.wk-btn-primary").click()
                page.wait_for_function('''() => (document.querySelector("[data-entry-id='scan-offer-item-2'] .wk-entry-value")?.textContent || '').includes('Framed Edition')''')

                row3 = page.locator("[data-entry-id='scan-offer-item-3']")
                row3.locator("[data-entry-action='dismiss']").click()
                page.wait_for_function('''() => !document.querySelector("[data-entry-id='scan-offer-item-3']")''')

                # Reload /welcome?edit=1 -> opens profile directly with all 3 mutations persisted!
                page.goto(BASE + "/welcome?edit=1", wait_until="domcontentloaded")
                page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
                assert page.locator("[data-entry-id='scan-offer-item-1']").get_attribute("data-entry-status") == "accepted"
                assert "Framed Edition" in page.locator("[data-entry-id='scan-offer-item-2']").inner_text()
                assert page.locator("[data-entry-id='scan-offer-item-3']").count() == 0
                # RESEARCH_RUN_LIVE is off here: setup stays the step-1 flow (no rail, no steps 2-4).
                assert page.locator("#wkResearchRail").is_hidden()
                assert page.locator("#wkStartMarketBtn").is_hidden()
                assert page.locator("#wkGuestResearchGate").is_hidden()
                assert "wk-btn-primary" in (page.locator("#wkToRecsBtn").get_attribute("class") or "")

                # Proceed to Screen 4: Three things to start with -> Make this post -> Create (/today)
                page.click("#wkToRecsBtn")
                page.wait_for_selector("#wkScreenRecs:not([hidden])", timeout=15000)
                check_no_banned_on_setup(page, f"art-recs-{{width}}")
                check_no_overflow(page, f"art-recs-{{width}}")
                assert page.locator("#wkRecsList .wk-rec-card").count() == 3
                if SHOTS and width == 375:
                    page.screenshot(path=os.path.join(SHOTS, "screen4-recs-375.png"), full_page=True)

                page.locator("#wkRecsList .wk-rec-card.is-first-post a").click()
                page.wait_for_url("**/today**", timeout=15000)
                page.wait_for_function("() => (document.querySelector('#itemTitle')?.textContent || '').includes('Misty Harbor')", timeout=15000)
                check_no_overflow(page, f"art-today-{{width}}")

                # Opening line (#postHook) in first 900 px on 375 px phone!
                if width == 375:
                    hook_y = page.locator("#postHook").bounding_box()["y"]
                    assert hook_y < 900, f"#postHook too low on 375px phone: {{hook_y}}px"
                    if SHOTS:
                        page.screenshot(path=os.path.join(SHOTS, "create-today-375.png"), full_page=True)

                # Exactly ONE edit control at top of /today (not three: Edit details / Edit / Change item!)
                top_edit_labels = page.evaluate('''() => {{
                    const topEls = Array.from(document.querySelectorAll(
                        '.intro button, #smStudioContextBar button, #todayItemBar button'
                    ));
                    return topEls.filter(el => {{
                        if (el.hidden) return false;
                        const r = el.getBoundingClientRect();
                        if (r.width <= 0 || r.height <= 0) return false;
                        const t = (el.textContent || '').trim();
                        return t.startsWith('Edit') || t.startsWith('Change');
                    }}).map(el => (el.textContent || '').trim());
                }}''')
                assert top_edit_labels == ["Change item"], f"Expected 1 top edit control on /today, got {{top_edit_labels}}"
                assert page.locator(".intro #openSetup").count() == 0, "#openSetup should not sit in top .intro"
                assert not errors, errors
                ctx.close()

                # --- 2. Consultant fixture: no prices, What people say hidden, leads goal ---
                ctx_c = browser.new_context(viewport={{"width": width, "height": 844}})
                attach_offline_guard(ctx_c)
                ctx_c.add_cookies([{{"name": "muse_e2e_user", "value": f"u-cons-{{width}}", "url": BASE}}])
                pc = ctx_c.new_page()
                pc.goto(BASE + "/welcome", wait_until="domcontentloaded")
                pc.wait_for_selector("#wkScreenLink:not([hidden])")
                pc.fill("#wkWorkLink", "https://northstar-ops.test/")
                pc.locator("input[name='wkKind'][value='services']").check(force=True)
                pc.click("#wkReadPagesBtn")
                pc.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
                assert pc.locator("#wkKindGuess").inner_text().startswith("You offer services."), pc.locator("#wkKindGuess").inner_text()
                open_everything_we_read(pc)
                check_no_banned_on_setup(pc, f"consultant-profile-{{width}}")
                check_every_card_has_source_link(pc, f"consultant-profile-{{width}}")
                assert pc.locator("#wkProfileCards [data-card-id='what_people_say']").count() == 0
                assert "Five systems behind" in pc.locator("#wkProfileCards [data-card-id='articles_you_wrote']").inner_text()
                assert "LinkedIn · david-alvarez-ops" in pc.locator("#wkProfileCards [data-card-id='where_you_sell']").inner_text()
                assert "LinkedIn · david-alvarez-ops" in pc.locator("#wkProfileSummary").inner_text()
                assert pc.locator("#wkProfileCards [data-card-id='policies']").count() == 0
                banner_txt = pc.locator("#wkProfileGoalBanner").inner_text()
                assert "client inquiries" in banner_txt.lower(), banner_txt
                assert 'your services page: "Two-Week Operations Audit"' in banner_txt, banner_txt
                ctx_c.close()

                # --- 3. Author fixture: books cards + book wording preserved on /today ---
                ctx_a = browser.new_context(viewport={{"width": width, "height": 844}})
                attach_offline_guard(ctx_a)
                ctx_a.add_cookies([{{"name": "muse_e2e_user", "value": f"u-auth-{{width}}", "url": BASE}}])
                pa = ctx_a.new_page()
                pa.goto(BASE + "/welcome", wait_until="domcontentloaded")
                pa.wait_for_selector("#wkScreenLink:not([hidden])")
                pa.fill("#wkWorkLink", "https://claire-bennett-books.test/")
                pa.locator("input[name='wkKind'][value='books']").check(force=True)
                pa.click("#wkReadPagesBtn")
                pa.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
                open_everything_we_read(pa)
                check_no_banned_on_setup(pa, f"author-profile-{{width}}")
                check_every_card_has_source_link(pa, f"author-profile-{{width}}")
                assert "Your books" in pa.locator("#wkProfileCards").inner_text()
                pa.click("#wkToRecsBtn")
                pa.wait_for_selector("#wkScreenRecs:not([hidden])", timeout=15000)
                pa.locator("#wkRecsList .wk-rec-card.is-first-post a").click()
                pa.wait_for_url("**/today**", timeout=15000)
                pa.wait_for_function("() => (document.querySelector('#itemTitle')?.textContent || '').includes('Lanterns at Low Tide')", timeout=15000)
                assert pa.locator("#changeItemToggle").inner_text().strip() == "Change book"
                ctx_a.close()

            # --- 4. Blocked site at 375 px: one line + "Add my items myself" ---
            ctx_b = browser.new_context(viewport={{"width": 375, "height": 844}})
            attach_offline_guard(ctx_b)
            ctx_b.add_cookies([{{"name": "muse_e2e_user", "value": "u-blocked", "url": BASE}}])
            pb = ctx_b.new_page()
            pb.goto(BASE + "/welcome", wait_until="domcontentloaded")
            pb.wait_for_selector("#wkScreenLink:not([hidden])")
            pb.fill("#wkWorkLink", "https://blocked-site.test/")
            pb.click("#wkReadPagesBtn")
            pb.wait_for_selector("#wkBlockedBox:not([hidden])", timeout=15000)
            assert pb.locator("#wkAddMyselfBtn").inner_text().strip() == "Add my items myself"
            check_no_banned_on_setup(pb, "blocked-375")
            if SHOTS:
                pb.screenshot(path=os.path.join(SHOTS, "screen2-reading-blocked-375.png"), full_page=True)
            pb.click("#wkAddMyselfBtn")
            pb.wait_for_selector("#wkScreenGaps:not([hidden])", timeout=10000)
            ctx_b.close()

            # --- 5. Sparse site at 375 px: "Help us fill in the gaps" with pre-selected chips -> fills cards ---
            ctx_s = browser.new_context(viewport={{"width": 375, "height": 844}})
            attach_offline_guard(ctx_s)
            ctx_s.add_cookies([{{"name": "muse_e2e_user", "value": "u-sparse", "url": BASE}}])
            ps = ctx_s.new_page()
            ps.goto(BASE + "/welcome", wait_until="domcontentloaded")
            ps.wait_for_selector("#wkScreenLink:not([hidden])")
            ps.fill("#wkWorkLink", "https://pinecone-ceramics.test/")
            ps.click("#wkReadPagesBtn")
            ps.wait_for_selector("#wkScreenGaps:not([hidden])", timeout=15000)
            assert "Help us fill in the gaps" in ps.locator("#wkGapsTitle").inner_text()
            # Dec 7: only evidence is pre-selected (the style default, plus channels we found).
            # Never a product type, price or buyer the seller didn't give.
            for gap_key in ("offer.focus", "offer.price_range", "audience.who"):
                pressed = ps.locator(
                    f"#wkGapsList [data-gap-key='{{gap_key}}'] .wk-chip[aria-pressed='true']"
                ).count()
                assert pressed == 0, f"{{gap_key}} must not be pre-selected without evidence"
            tone_pressed = ps.locator(
                "#wkGapsList [data-gap-key='voice.tone'] .wk-chip[aria-pressed='true']"
            ).count()
            assert tone_pressed == 1, tone_pressed
            # No evidence on the site: we ask, with nothing chosen, and the seller's pick sticks.
            kind_box = ps.locator("#wkGapsKindGuess")
            assert "What do you offer?" in kind_box.inner_text(), kind_box.inner_text()
            assert ps.locator("#wkGapsKindGuess input:checked").count() == 0
            ps.locator("#wkGapsKindGuess input[value='services']").check(force=True)
            assert kind_box.inner_text().startswith("You offer services."), kind_box.inner_text()
            check_no_banned_on_setup(ps, "sparse-gaps-375")
            if SHOTS:
                ps.screenshot(path=os.path.join(SHOTS, "screen3a-gaps-375.png"), full_page=True)
            # The questions a first post needs come first. The rest wait in one fold (Dec 27).
            assert not ps.locator("[data-gap-other='story.about']").is_visible()
            ps.click("#wkGapsMore > summary")
            ps.fill("[data-gap-other='story.about']", "Small-batch stoneware fired in a wood kiln.")
            ps.click("#wkSaveGapsBtn")
            ps.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
            open_everything_we_read(ps)
            assert "wood kiln" in ps.locator("#wkProfileCards").inner_text()
            assert ps.locator("#wkKindGuess").inner_text().startswith("You offer services.")
            # Guest with RESEARCH_RUN_LIVE off: no sign-up gate for steps that don't exist yet.
            assert ps.locator("#wkGuestResearchGate").is_hidden()
            assert ps.locator("#wkResearchRail").is_hidden()
            ps.click("#wkToRecsBtn")
            ps.wait_for_selector("#wkScreenRecs:not([hidden])", timeout=15000)
            ctx_s.close()

            # --- 6. Mutation #2 guard: Create NEVER uses a dismissed entry; uses accepted item + voice ---
            ctx_d = browser.new_context(viewport={{"width": 375, "height": 844}})
            attach_offline_guard(ctx_d)
            ctx_d.add_cookies([{{"name": "muse_e2e_user", "value": "u-dismissed-check", "url": BASE}}])
            pd = ctx_d.new_page()
            plan_bodies = []
            pd.on("request", lambda r: plan_bodies.append(r.post_data or "") if "/api/v1/content-plan" in r.url else None)
            pd.goto(BASE + "/today?from=profile&item=scan-offer-dismissed", wait_until="domcontentloaded")
            pd.wait_for_function("() => (document.querySelector('#itemTitle')?.textContent || '').includes('Misty Harbor')", timeout=15000)
            page_txt = pd.locator("main").inner_text()
            assert "DISMISSED PAINTING DO NOT USE" not in page_txt
            assert pd.locator("#itemSource").inner_text().strip().lower() == "from your profile"
            assert "cotton rag paper" in pd.locator("#postCaption").input_value()
            # Only confirmed voice traits reach the post planner (Claude's review, Dec 3).
            assert plan_bodies and any("quiet and coastal" in b for b in plan_bodies), plan_bodies
            assert not any("LOUD UNCONFIRMED TRAIT" in b for b in plan_bodies), plan_bodies
            ctx_d.close()

            # --- 6b. A scanned entry's javascript: link never becomes a clickable source link ---
            ctx_b = browser.new_context(viewport={{"width": 375, "height": 844}})
            attach_offline_guard(ctx_b)
            ctx_b.add_cookies([{{"name": "muse_e2e_user", "value": "u-bad-link", "url": BASE}}])
            pb = ctx_b.new_page()
            pb.goto(BASE + "/welcome?step=3", wait_until="domcontentloaded")
            pb.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
            pb.wait_for_function("() => document.querySelectorAll('#wkProfileCards a.wk-source-link').length > 0", timeout=15000)
            hrefs = pb.evaluate("Array.from(document.querySelectorAll('#wkProfileCards a[href]')).map((a) => a.getAttribute('href'))")
            assert hrefs and not any(h.strip().lower().startswith("javascript:") for h in hrefs), hrefs
            ctx_b.close()

            # --- 7. Mutation #4 guard: Failed import on /today is ONE LINE, not the 6-control panel ---
            ctx_f = browser.new_context(viewport={{"width": 375, "height": 844}})
            attach_offline_guard(ctx_f)
            ctx_f.add_cookies([{{"name": "muse_e2e_user", "value": "u-fail-import", "url": BASE}}])
            pf = ctx_f.new_page()
            pf.goto(BASE + "/today", wait_until="domcontentloaded")
            pf.wait_for_selector("#todayImportFailLine:not([hidden])", timeout=15000)
            fail_txt = pf.locator("#todayImportFailLine").inner_text()
            assert "We couldn't read your shop." in fail_txt, fail_txt
            assert "Add an item yourself" in fail_txt, fail_txt
            assert pf.locator("#todayWebsiteBar").is_hidden(), "Import failure must NOT open the 6-control #todayWebsiteBar panel"
            ctx_f.close()

            browser.close()
        print("SETUP_V2_E2E_OK")
        """
    )

    env = {**os.environ, "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"}
    proc = subprocess.run(
        [pw_python, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
        env=env,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "SETUP_V2_E2E_OK" in proc.stdout
    # The sparse seller picked "Services and expertise" on the gaps screen; setup saved that.
    sparse_onb = stores["u-sparse"]["document"].get("onboarding") or {}
    assert sparse_onb.get("business_type") == "services", sparse_onb
    assert sparse_onb.get("creator_kind") == "services", sparse_onb
