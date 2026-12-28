# ruff: noqa: E501
"""Dec 6 Part 3 tests: Rebuilt logged-out demo on merged Step 1 + Research Run.

Verifies:
- Step 1 calls guarded POST /api/v1/profile/scan inline under the hero input (through
  reserve_scan_crawls; zero new public endpoints, zero in-memory run store; 429 detail verbatim).
- Custom links NEVER get sample audiences, sample competitors, or canned captions under the
  visitor's business name.
- Sign-in card sits between Step 1 and Steps 2-4 (guests never call /setup/market or /setup/posts).
- Sample shop dossier is labelled "Sample shop · Nov 3" on every section, never displays the
  visitor's business name on sample results, carries Sample/Estimate/Live on numbers, and
  includes the working format picker (Feed 4:5, Story 9:16, Square 1:1).
- Activation events send ONLY safe fields ({page, step, kind}); never URLs or text.
- Carry-over uses muse.signup_handoff.v1 and calls startStep2 only when the seller asked for it.
- Copy uses "we" (never "Muse"), zero em dashes, and leaves <title> & positioning line untouched.
- Captures 375 px and 1440 px screenshots with zero horizontal overflow and >=44px tap targets.
"""

from __future__ import annotations

import importlib
import os
import re
import shutil
import socket
import subprocess
import sys
import textwrap
import threading
import time
from copy import deepcopy
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.api.main import app
from src.config import get_settings
from src.models.research_run import (
    BuyerSearchPhrase,
    ResearchPresets,
    VerifiedAudienceCard,
    VerifiedOfferBullet,
    VerifiedOfferCard,
    VerifiedPreset,
    VerifiedSimilarBusiness,
)
from src.models.seller import SellerMemoryEntry
from src.services.accounts import AccountSession
from src.services.research_run import MarketResearchResult

REPO_ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = REPO_ROOT / "src" / "api" / "static"
FIXTURES_DIR = (
    Path(__file__).resolve().parent / "fixtures" / "profile_sites" / "fractional_services"
)
SHOT_DIR = REPO_ROOT / "docs" / "launch" / "screenshots" / "logged-out-demo-v2-dec06"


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


def _sample_market_result() -> MarketResearchResult:
    return MarketResearchResult(
        offer=VerifiedOfferCard(
            title="Fractional GTM leadership for seed-stage software teams",
            bullets=[
                VerifiedOfferBullet(
                    text="Hands-on GTM strategy and messaging sprints",
                    source_url="https://nplusalpha.com/services",
                )
            ],
        ),
        buyer_searches=[
            BuyerSearchPhrase(
                phrase="fractional head of marketing B2B",
                why="Founders looking for part-time marketing leadership.",
            )
        ],
        similar_businesses=[
            VerifiedSimilarBusiness(
                id="similar-kalungi",
                name="Kalungi",
                domain="kalungi.com",
                url="https://kalungi.com",
                why_similar="Fractional B2B SaaS marketing agency.",
            )
        ],
        presets=ResearchPresets(
            business_type=VerifiedPreset(
                value="services",
                reason="Your site lists advisory services.",
                source_url="https://nplusalpha.com/services",
            ),
            goal=VerifiedPreset(
                value="leads",
                reason="Your homepage invites visitors to book an audit.",
                source_url="https://nplusalpha.com/",
            ),
        ),
        audiences=[
            VerifiedAudienceCard(
                id="aud-founders",
                name="Seed-stage SaaS founders",
                what_to_make="Positioning teardowns",
                why_they_buy="Need senior marketing leadership before hiring full-time.",
                fit_signs=["Early revenue via founder network"],
                where_they_are="LinkedIn",
                example_types=["B2B software founders"],
                source_url="https://nplusalpha.com/services",
            )
        ],
        cards=[
            SellerMemoryEntry(
                id="setup-run-offer-summary",
                key="offer.summary",
                label="What you offer",
                value="Fractional GTM leadership for seed-stage software teams",
                title="Fractional GTM leadership for seed-stage software teams",
                kind="observation",
                source="setup_run",
                source_url="https://nplusalpha.com/services",
                status="proposed",
                confidence="observed",
            )
        ],
        log=["Checked your saved profile.", "Found similar businesses."],
        cost_usd=0.02,
        model_id="gemini-2.5-pro-internal",
    )


# ---------------------------------------------------------------------------
# 1. Static, Copy & Architecture Guards
# ---------------------------------------------------------------------------


def test_logged_out_demo_v2_static_and_copy_contracts() -> None:
    """No new public run endpoint, no em dashes or 'Muse' in demo copy, title & positioning untouched."""
    # No in-memory setup_runs endpoint/service re-introduced
    assert not (REPO_ROOT / "src" / "api" / "setup_runs.py").exists()
    assert not (REPO_ROOT / "src" / "services" / "setup_runs.py").exists()

    index_html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    demo_js = (STATIC_DIR / "demo-run.js").read_text(encoding="utf-8")
    demo_css = (STATIC_DIR / "demo-run.css").read_text(encoding="utf-8")

    # Page <title> and positioning line untouched (Nav's call)
    assert (
        "<title>Muse Growth Studio | AI marketing help for small businesses and creators</title>"
        in index_html
    )
    assert '<h1 id="loggedOutHeroTitle">Your week’s marketing, drafted for you.</h1>' in index_html
    assert (
        "We check what similar sellers changed, pick one move that fits your time, and draft the post."
        in index_html
    )

    # Versioned assets loaded
    assert "/static/pricing-modal.css?v=20261207-sl1" in index_html
    assert "/static/demo-run.css?v=20261223-wl1" in index_html
    assert "/static/demo-run.js?v=20261227-return1" in index_html

    # Zero em dashes in new demo files and hero entry box
    assert "\u2014" not in demo_js, "Em dash found in demo-run.js"
    assert "\u2014" not in demo_css, "Em dash found in demo-run.css"
    entry_match = re.search(
        r'<div class="demo-entry-box".*?</div>\s*<!-- Nov 30 critique',
        index_html,
        re.DOTALL,
    )
    assert entry_match, "Missing #demoEntryBox in index.html"
    entry_html = entry_match.group(0)
    assert "\u2014" not in entry_html, "Em dash found in #demoEntryBox"
    assert "No account. No card. Nothing is posted for you." in entry_html
    assert not re.search(r"\bmuse\b", entry_html, re.IGNORECASE), (
        "Hero demo entry copy must say 'we', never 'Muse'"
    )

    # Check string literals in demo-run.js (excluding block/line comments) never address the seller as "Muse"
    demo_js_no_comments = re.sub(r"/\*.*?\*/", "", demo_js, flags=re.DOTALL)
    demo_js_no_comments = re.sub(r"//.*", "", demo_js_no_comments)
    literals = re.findall(r"'([^'\\]*(?:\\.[^'\\]*)*)'", demo_js_no_comments)
    for lit in literals:
        if lit.startswith(("muse.", "X-Muse-", "muse:")):
            continue
        assert not re.search(r"\bmuse\b", lit, re.IGNORECASE), (
            f"Demo JS copy must say 'we', never 'Muse': {lit!r}"
        )


# ---------------------------------------------------------------------------
# 2. Backend Guard: POST /api/v1/profile/scan goes through reserve_scan_crawls
# ---------------------------------------------------------------------------


def test_logged_out_demo_scan_uses_reserve_scan_crawls_and_returns_429(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Public Step 1 scan goes through reserve_scan_crawls and surfaces 429 detail verbatim."""
    calls: list[dict[str, Any]] = []
    refusal = "Too many site checks from this browser right now. Wait a few minutes and try again."

    def fake_reserve(*args: Any, **kwargs: Any) -> None:
        calls.append({"args": args, "kwargs": kwargs})
        raise HTTPException(429, refusal)

    async def fake_resolve(_req: Any, _resp: Any = None, require_verified: bool = False):
        return None

    monkeypatch.setattr("src.api.profile.resolve_account", fake_resolve)
    monkeypatch.setattr("src.api.profile.reserve_scan_crawls", fake_reserve)

    client = TestClient(app)
    resp = client.post(
        "/api/v1/profile/scan",
        json={"website_url": "https://nplusalpha.com", "persist": False},
    )
    assert len(calls) == 1, "POST /api/v1/profile/scan MUST go through reserve_scan_crawls"
    assert resp.status_code == 429
    assert resp.json()["detail"] == refusal


# ---------------------------------------------------------------------------
# 3. Full Browser E2E (375 px & 1440 px): Step 1, Gate, Sample Dossier, 429, Handoff
# ---------------------------------------------------------------------------


@pytest.fixture
def demo_v2_server(monkeypatch: pytest.MonkeyPatch) -> Any:
    uid = "demo-v2-verified-user"
    stores: dict[str, dict[str, Any]] = {
        uid: {
            "owner_id": uid,
            "version": 1,
            "document": {
                "onboarding": {},
                "preferences": {"memory_entries": []},
                "voice_profile": {},
            },
        }
    }
    session = AccountSession(
        user_id=uid,
        email="owner@nplusalpha.test",
        email_verified=True,
        access_token="tok",
        session_id=None,
    )
    bag: dict[str, Any] = {
        "reserve_calls": 0,
        "force_429_detail": None,
        "market_calls": 0,
    }

    async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = False):
        if request.cookies.get("muse_e2e_user") == uid:
            return session
        if require_verified:
            raise HTTPException(401, "Sign in required")
        return None

    async def fake_load(acc: AccountSession) -> dict[str, Any]:
        return deepcopy(stores[acc.user_id])

    async def fake_save(
        acc: AccountSession, doc: dict[str, Any], expected_version=None, expected_owner=None
    ):
        slot = stores[acc.user_id]
        if expected_owner and expected_owner != acc.user_id:
            raise HTTPException(409, "Workspace owner mismatch")
        if expected_version is not None and int(expected_version) != int(slot["version"]):
            raise HTTPException(409, "Workspace version conflict")
        slot["document"] = deepcopy(doc)
        slot["version"] = int(slot["version"]) + 1
        return deepcopy(slot)

    async def fake_snapshot(acc: AccountSession | None) -> dict[str, Any]:
        if acc is None:
            return {"configured": True, "user": None, "usage": None, "live_available": False}
        return {
            "configured": True,
            "user": {"id": acc.user_id, "email": acc.email, "email_verified": True},
            "usage": {"plan": "starter", "used": 0, "limit": 3, "remaining": 3},
            "runs_remaining": 3,
            "live_available": True,
        }

    def fake_reserve(*_args: Any, **_kwargs: Any) -> None:
        bag["reserve_calls"] += 1
        if bag["force_429_detail"]:
            raise HTTPException(429, bag["force_429_detail"])

    from src.services import seller_profile as _sp
    from src.utils.sitemap import HostRateLimiter

    index_html = (FIXTURES_DIR / "index.html").read_text(encoding="utf-8")
    services_html = (FIXTURES_DIR / "services.html").read_text(encoding="utf-8")
    about_html = (FIXTURES_DIR / "about.html").read_text(encoding="utf-8")
    sitemap_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<url><loc>https://nplusalpha.com/</loc></url>"
        "<url><loc>https://nplusalpha.com/services</loc></url>"
        "<url><loc>https://nplusalpha.com/about</loc></url>"
        "</urlset>"
    )

    def fake_transport(request: httpx.Request) -> httpx.Response:
        path = (request.url.path or "/").rstrip("/") or "/"
        if path == "/sitemap.xml":
            return httpx.Response(
                200, text=sitemap_xml, headers={"content-type": "application/xml"}
            )
        pages = {"/": index_html, "/services": services_html, "/about": about_html}
        if path in pages:
            return httpx.Response(200, text=pages[path], headers={"content-type": "text/html"})
        return httpx.Response(404, text="not found")

    real_scan = _sp.scan_site_for_profile

    async def _public_resolver(_host: str) -> list[str]:
        return ["93.184.216.34"]

    async def fake_scan(url: str, **kwargs: Any) -> Any:
        async with httpx.AsyncClient(transport=httpx.MockTransport(fake_transport)) as client:
            return await real_scan(
                url,
                http_client=client,
                resolver=_public_resolver,
                rate_limiter=HostRateLimiter(min_interval_seconds=0.0),
                **kwargs,
            )

    async def fake_run_market(*_args: Any, **_kwargs: Any) -> MarketResearchResult:
        bag["market_calls"] += 1
        return _sample_market_result()

    async def fake_open_op(*_args: Any, **_kwargs: Any) -> str:
        return "op-demo-v2"

    async def fake_finish_op(*_args: Any, **_kwargs: Any) -> None:
        return None

    # Free setup calls go through the setup_runs ledger RPCs (Codex, PR #28).
    from tests.setup_ledger_fixture import install_setup_ledger

    install_setup_ledger(monkeypatch)
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("RESEARCH_RUN_LIVE", "true")
    monkeypatch.setenv("META_MODEL_API_KEY", "")
    monkeypatch.setenv("DEMO_KEY", "")
    get_settings.cache_clear()

    fakes = {
        "resolve_account": fake_resolve,
        "load_workspace": fake_load,
        "save_workspace": fake_save,
        "snapshot": fake_snapshot,
    }
    for mod_name in (
        "src.api.accounts",
        "src.api.onboarding",
        "src.api.preferences",
        "src.api.seller_memory",
        "src.api.profile",
        "src.api.setup_steps",
        "src.services.accounts",
    ):
        mod = importlib.import_module(mod_name)
        for attr, fn in fakes.items():
            if hasattr(mod, attr):
                monkeypatch.setattr(mod, attr, fn)

    monkeypatch.setattr("src.api.profile.reserve_scan_crawls", fake_reserve)
    monkeypatch.setattr("src.api.profile.scan_site_for_profile", fake_scan)
    monkeypatch.setattr("src.api.setup_steps.run_market_research", fake_run_market)
    monkeypatch.setattr("src.api.setup_steps._open_operation", fake_open_op)
    monkeypatch.setattr("src.services.usage_meter.finish_operation", fake_finish_op)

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

    yield {"url": f"http://127.0.0.1:{port}", "uid": uid, "bag": bag, "stores": stores}
    server.should_exit = True
    thread.join(timeout=5)
    get_settings.cache_clear()


def test_logged_out_demo_v2_step1_gate_sample_dossier_and_handoff_e2e(
    demo_v2_server: dict[str, Any],
) -> None:
    """Full logged-out demo v2 E2E at 375 and 1440 px + screenshots + 429 + safe events + handoff."""
    pw_py = _find_playwright_python()
    if pw_py is None:
        pytest.skip("Playwright Python runtime unavailable")

    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    base_url = demo_v2_server["url"]
    uid = demo_v2_server["uid"]
    bag = demo_v2_server["bag"]

    script = textwrap.dedent(
        """
        import json, sys
        from playwright.sync_api import sync_playwright

        base_url, uid, shot_dir = sys.argv[1], sys.argv[2], sys.argv[3]

        with sync_playwright() as p:
            browser = p.chromium.launch()

            for width, height in ((375, 812), (1440, 900)):
                ctx = browser.new_context(viewport={"width": width, "height": height})
                page = ctx.new_page()

                errors = []
                setup_posts = []
                page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
                page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
                page.on("request", lambda r: setup_posts.append(r.url) if "/api/v1/setup/" in r.url else None)

                # Capture activation events to verify only safe fields (page, step, kind) are sent.
                # Headless Chromium refuses the clipboard; first_post_copied fires only on a real
                # copy since Dec 9, so the clipboard is stubbed as working.
                page.add_init_script(
                    "window.__capturedEvents = [];"
                    "window.museTrack = (name, props) => { window.__capturedEvents.push({ name, props }); };"
                    "Object.defineProperty(navigator, 'clipboard', { value: { writeText: async () => {} }, configurable: true });"
                )

                page.goto(f"{base_url}/", wait_until="networkidle")

                # Positioning title untouched; zero overflow
                assert page.locator("#loggedOutHeroTitle").inner_text().strip() == "Your week’s marketing, drafted for you."
                assert page.locator("[data-hero-subtitle]").inner_text().strip().startswith("We check what similar sellers changed")
                assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth"), f"Overflow at {width}px"

                # Part 1 (Dec 7): ONE filled button in .logged-out-hero ("Read my pages")
                filled_in_hero = page.evaluate(
                    "() => Array.from(document.querySelectorAll('#loggedOutHero button, #loggedOutHero a')).filter((b) => { const r = b.getBoundingClientRect(); const s = getComputedStyle(b); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; }).filter((b) => { const s = getComputedStyle(b); const m = (s.backgroundColor.match(/[0-9.]+/g) || []).map(Number); const [r, g, bl, a = 1] = m; const hasFill = a > 0 && !(r > 235 && g > 235 && bl > 235); const hasGrad = Boolean(s.backgroundImage && s.backgroundImage !== 'none'); return hasFill || hasGrad; }).map((b) => b.id || b.textContent.trim().slice(0, 40))"
                )
                assert filled_in_hero == ["demoRunBtn"], f"Expected only demoRunBtn filled in hero at {width}px, got {filled_in_hero}"

                # Part 1 (Dec 7): no business-type chip visible before a scan
                assert page.locator(".demo-type-chip:visible").count() == 0, f"Chips must stay hidden before scan at {width}px"

                # Part 1 (Dec 7): "Read my pages" sits above the fold at 375x812
                run_box = page.locator("#demoRunBtn").bounding_box()
                assert run_box and run_box["height"] >= 44, f"#demoRunBtn height {run_box} < 44px at {width}px"
                if width == 375:
                    assert run_box["y"] + run_box["height"] <= 812, f"#demoRunBtn below fold at 375x812: {run_box}"

                page.screenshot(path=f"{shot_dir}/hero-entry-{width}.png")

                # Tap target >=44px on input, submit, and sample link
                for sel in ("#demoShopUrlInput", "#demoRunBtn", "#demoExploreSampleBtn", "#heroStartFreeBtn"):
                    box = page.locator(sel).bounding_box()
                    assert box and box["height"] >= 44, f"{sel} height {box} < 44px at {width}px"

                # 1. Step 1 inline scan for custom business (nplusalpha.com) — scan's own guess decides
                page.fill("#demoShopUrlInput", "https://nplusalpha.com")
                page.click("#demoRunBtn")

                page.wait_for_selector("#demoStep1Result", timeout=15000)
                page.wait_for_selector("#demoPreviewCard", timeout=15000)

                # Part 1 (Dec 7): business-type chips appear AFTER scan under "Not right? Pick one:"
                assert "Not right? Pick one:" in page.locator("#demoStep1Result .demo-chips-row").inner_text()
                assert page.locator("#demoStep1Result .demo-type-chip:visible").count() >= 4
                page.click('#demoStep1Result .demo-type-chip[data-shop-type="services"]')
                assert page.get_attribute('#demoStep1Result .demo-type-chip[data-shop-type="services"]', "aria-pressed") == "true"

                step1_text = page.locator("#demoStep1Result").inner_text()
                gate_text = page.locator("#demoPreviewCard").inner_text()
                assert "Live" in step1_text
                assert "services or consulting" in step1_text

                # CRITICAL HONESTY GUARD: custom link NEVER gets sample audiences/competitors under visitor name
                for banned in ("Art of Sarabjit", "SikhiArt", "Thoughtful gift buyers", "Every piece is reviewed", "4.5/5"):
                    assert banned.lower() not in step1_text.lower(), f"Banned '{banned}' leaked into Step 1"
                    assert banned.lower() not in gate_text.lower(), f"Banned '{banned}' leaked into Step 2 gate"
                assert "muse" not in step1_text.lower(), f"'Muse' leaked into Step 1: {step1_text}"
                assert "muse" not in gate_text.lower(), f"'Muse' leaked into Step 2 gate: {gate_text}"
                assert not setup_posts, f"Guest must never call /api/v1/setup/*: {setup_posts}"
                assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth"), f"Step 1 overflow at {width}px"

                page.locator("#demoStage").scroll_into_view_if_needed()
                page.screenshot(path=f"{shot_dir}/step1-custom-{width}.png")

                # 2. Guest past Step 1 opens labelled Sample Shop dossier
                page.click("#demoViewSampleDossierBtn")
                page.wait_for_selector("#demoSampleDossier", timeout=10000)

                for sec_sel in ("#demoSampleOverview", "#demoSamplePrices", "#demoSamplePost"):
                    sec_text = page.locator(sec_sel).inner_text()
                    assert "Sample shop" in sec_text and "Nov 3" in sec_text, f"{sec_sel} missing Sample shop / Nov 3 label"
                    assert "nplusalpha" not in sec_text.lower(), f"Visitor URL/name leaked onto sample section {sec_sel}"
                    assert "n plus alpha" not in sec_text.lower(), f"Visitor name leaked onto sample section {sec_sel}"
                    assert "muse" not in sec_text.lower(), f"'Muse' leaked into sample section {sec_sel}"

                # Format picker switches visual preview + caption
                assert page.get_attribute("#demoPostPreviewFrame", "data-format-id") == "feed_4x5"
                page.click('.demo-format-btn[data-format-id="story_9x16"]')
                assert page.get_attribute("#demoPostPreviewFrame", "data-format-id") == "story_9x16"
                assert "Naam Japo" in page.locator("#demoSamplePostHook").inner_text()

                page.click('.demo-format-btn[data-format-id="square_1x1"]')
                assert page.get_attribute("#demoPostPreviewFrame", "data-format-id") == "square_1x1"
                assert "Kirat Karo" in page.locator("#demoSamplePostHook").inner_text()

                # Copy sample caption fires first_post_copied
                page.click("#demoCopySampleCaptionBtn")
                page.wait_for_selector("#demoSampleCopyStatus:not([hidden])", timeout=5000)
                assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth"), f"Sample dossier overflow at {width}px"

                page.locator("#demoSampleDossier").scroll_into_view_if_needed()
                page.screenshot(path=f"{shot_dir}/sample-dossier-{width}.png")

                # 3. "Save my starter" keeps the preview in muse.signup_handoff.v1; research never starts on its own (Dec 22)
                page.click("#demoSaveStarterBtn")
                handoff = page.evaluate("() => JSON.parse(localStorage.getItem('muse.signup_handoff.v1') || 'null')")
                assert handoff and handoff.get("from") == "home_starter", f"Bad handoff: {handoff}"
                assert "nplusalpha.com" in str(handoff.get("website_url") or "")
                assert handoff.get("creator_kind") == "services"
                assert handoff.get("want_research") is False
                assert (handoff.get("starter") or {}).get("offer", {}).get("title"), f"No starter offer: {handoff}"

                # 4. Activation events guard: ONLY safe fields {page, step, kind}
                events = page.evaluate("() => window.__capturedEvents")
                # The gate click is demo_signup_clicked (named demo_account_created until Dec 9).
                demo_event_names = ("demo_started", "demo_completed", "first_post_copied", "demo_signup_clicked")
                demo_events = [e for e in events if e.get("name") in demo_event_names]
                names = {e["name"] for e in demo_events}
                for req_ev in demo_event_names:
                    assert req_ev in names, f"Missing activation event {req_ev}; got {names}"
                for ev in demo_events:
                    props = ev.get("props") or {}
                    assert set(props.keys()).issubset({"page", "step", "kind"}), f"Unsafe props on {ev}"
                    blob = json.dumps(props).lower()
                    assert "nplusalpha" not in blob and "http" not in blob, f"URL/text leaked in event {ev}"

                assert not errors, f"Browser errors at {width}px: {errors}"
                ctx.close()

            # 5. Carry-over guard A: want_research=False MUST NOT spend a Step 2 call on /welcome
            ctx_no = browser.new_context(viewport={"width": 1280, "height": 900})
            ctx_no.add_cookies([{"name": "muse_e2e_user", "value": uid, "url": base_url}])
            page_no = ctx_no.new_page()
            page_no.goto(f"{base_url}/", wait_until="domcontentloaded")
            page_no.evaluate(
                "() => localStorage.setItem('muse.signup_handoff.v1', JSON.stringify({at: Date.now(), from:'home_demo', website_url:'https://nplusalpha.com', creator_kind:'services', want_research:false}))"
            )
            page_no.goto(f"{base_url}/welcome", wait_until="networkidle")
            page_no.wait_for_selector("#wkScreenLink:not([hidden])", timeout=10000)
            assert "nplusalpha.com" in page_no.input_value("#wkWorkLink")
            ctx_no.close()

            # 6. Carry-over guard B: want_research=True (seller asked for Step 2) runs Step 1 + startStep2
            ctx_yes = browser.new_context(viewport={"width": 1280, "height": 900})
            ctx_yes.add_cookies([{"name": "muse_e2e_user", "value": uid, "url": base_url}])
            page_yes = ctx_yes.new_page()
            page_yes.goto(f"{base_url}/", wait_until="domcontentloaded")
            page_yes.evaluate(
                "() => localStorage.setItem('muse.signup_handoff.v1', JSON.stringify({at: Date.now(), from:'home_demo', website_url:'https://nplusalpha.com', creator_kind:'services', want_research:true}))"
            )
            page_yes.goto(f"{base_url}/welcome", wait_until="networkidle")
            page_yes.wait_for_selector("#wkScreenMarket:not([hidden])", timeout=15000)
            page_yes.wait_for_selector("#wkOfferCard .wk-offer-card", timeout=10000)
            assert "Fractional GTM leadership" in page_yes.locator("#wkOfferCard").inner_text()
            ctx_yes.close()

            browser.close()
        """
    )

    proc = subprocess.run(
        [pw_py, "-c", script, base_url, uid, str(SHOT_DIR)],
        capture_output=True,
        text=True,
        check=False,
        timeout=90,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert bag["reserve_calls"] >= 2, (
        f"Expected reserve_scan_crawls called, got {bag['reserve_calls']}"
    )
    assert bag["market_calls"] == 1, (
        f"Expected exactly 1 Step 2 call (only when asked), got {bag['market_calls']}"
    )

    # 7. 429 UI check: shows server's exact detail verbatim
    msg_429 = "Too many site checks from this browser right now. Wait a few minutes and try again."
    bag["force_429_detail"] = msg_429
    script_429 = textwrap.dedent(
        """
        import sys
        from playwright.sync_api import sync_playwright

        base_url, expected = sys.argv[1], sys.argv[2]
        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx = browser.new_context(viewport={"width": 1280, "height": 900})
            page = ctx.new_page()
            page.goto(f"{base_url}/", wait_until="networkidle")
            page.fill("#demoShopUrlInput", "https://nplusalpha.com")
            page.click("#demoRunBtn")
            page.wait_for_selector("#demoEntryError:not([hidden])", timeout=10000)
            shown = page.locator("#demoEntryError").inner_text().strip()
            assert shown == expected, f"Expected '{expected}', got '{shown}'"
            browser.close()
        """
    )
    proc2 = subprocess.run(
        [pw_py, "-c", script_429, base_url, msg_429],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert proc2.returncode == 0, f"STDOUT:\n{proc2.stdout}\nSTDERR:\n{proc2.stderr}"
