"""Real Chromium E2E tests for the Setup Research Run & Explee Parity Phase 1 (375px & 1440px).

Runs strictly offline against local loopback FastAPI + mocked site fixtures (zero external traffic,
zero live Muse calls). Also captures 375 px verification screenshots into
``docs/launch/screenshots/research-run-dec03/``.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from fastapi import HTTPException

from src.api.main import app
from src.config import get_settings
from src.services import setup_research
from src.services.accounts import AccountSession
from tests.test_setup_research_run import (
    FIXTURES_DIR,
    _FakeMetaClient,
    _fixture_transport,
    _public_resolver,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
SHOTS_DIR = REPO_ROOT / "docs" / "launch" / "screenshots" / "research-run-dec03"


def _find_playwright_python() -> str | None:
    for candidate in (
        os.environ.get("PLAYWRIGHT_PYTHON"),
        "/usr/bin/python3",
        sys.executable,
        shutil.which("python3") or "",
    ):
        if not candidate or not os.path.exists(candidate):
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


def test_research_run_static_contracts_and_style_c() -> None:
    """Verify Style C tokens, self-hosted Figtree, version parity, and zero banned setup copy."""
    welcome_html = (REPO_ROOT / "src/api/static/welcome.html").read_text(encoding="utf-8")
    index_html = (REPO_ROOT / "src/api/static/index.html").read_text(encoding="utf-8")

    # Style C tokens + matching version pins across pages
    assert "tokens.css?v=20261203-rr1" in welcome_html
    assert "tokens.css?v=20261203-rr1" in index_html
    assert "research-run.js?v=20261203-rr1" in welcome_html
    assert "research-run.js?v=20261203-rr1" in index_html
    assert "fonts.googleapis.com" not in welcome_html

    # Old 4-step wizard markers are replaced by the rail research run
    assert 'id="wkStep1"' not in welcome_html
    assert 'id="rrMain"' in welcome_html
    assert 'id="rrRail"' in welcome_html

    # Zero banned jargon or em-dashes in welcome.html main area
    main_html = welcome_html[welcome_html.index("<main") : welcome_html.index("</main>")]
    low = main_html.lower()
    for banned in ("crawl", "watchlist", "digest", "handoff", "placement", "muse spark", "—"):
        assert banned not in low, f"Banned token {banned!r} found in welcome.html <main>"


@pytest.fixture
def research_run_server(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Run local FastAPI server with offline fixtures and cookie-switched verified account."""
    runs_dir = tmp_path / "setup_runs"
    monkeypatch.setenv("SETUP_RUNS_DIR", str(runs_dir))
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("META_MODEL_API_KEY", "")
    monkeypatch.setenv("DEMO_KEY", "")
    get_settings.cache_clear()

    stores: dict[str, dict[str, Any]] = {
        "rr-u1": {"version": 1, "document": {}, "owner_id": "rr-u1"},
    }
    account = AccountSession(
        user_id="rr-u1",
        email="founder@ridgeline-advisory.test",
        email_verified=True,
        access_token="tok-rr-u1",
        session_id=None,
    )

    async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = False):
        if request.cookies.get("muse_e2e_user") == "rr-u1":
            return account
        if require_verified:
            raise HTTPException(401, "Sign in required")
        return None

    async def fake_load(session: AccountSession) -> dict[str, Any]:
        return json.loads(json.dumps(stores[session.user_id]))

    async def fake_save(session: AccountSession, doc: dict[str, Any], **_kw: Any) -> dict[str, Any]:
        slot = stores[session.user_id]
        slot["document"] = json.loads(json.dumps(doc))
        slot["version"] += 1
        return json.loads(json.dumps(slot))

    async def fake_snapshot(session: AccountSession | None) -> dict[str, Any]:
        if session is None:
            return {"configured": True, "user": None, "usage": None, "live_available": False}
        return {
            "configured": True,
            "user": {"id": session.user_id, "email": session.email, "email_verified": True},
            "usage": {"plan": "starter", "used": 0, "limit": 3, "remaining": 3},
            "runs_remaining": 3,
            "live_available": True,
        }

    transport = _fixture_transport(
        {
            "ridgeline-advisory.test": FIXTURES_DIR / "fractional_services",
            "cedar-ridge-prints.test": FIXTURES_DIR / "art_shop",
        },
        extra_html={
            "peer-advisory.test/": (
                "<html><head><title>Peer Growth Advisory | Fractional CMO</title>"
                '<meta name="description" content="Fractional CMO and launch sprint advisory '
                'for climate B2B startups."></head><body><h1>Fractional CMO & Launch Sprints</h1>'
                '<a href="https://linkedin.com/company/peer-growth">LinkedIn</a></body></html>'
            ),
            "peer-advisory.test/robots.txt": "User-agent: *\nAllow: /\n",
        },
    )

    real_step_site = setup_research.run_step_site
    real_step_market = setup_research.run_step_market
    real_step_posts = setup_research.run_step_posts

    async def patched_site(run: Any, **kw: Any) -> Any:
        async with httpx.AsyncClient(transport=transport) as http:
            return await real_step_site(
                run,
                authenticated=kw.get("authenticated", False),
                http_client=http,
                resolver=_public_resolver,
            )

    async def patched_market(run: Any, **kw: Any) -> Any:
        kind = "art" if (run.creator_kind == "art") else "services"
        fake_meta = _FakeMetaClient(kind=kind)
        async with httpx.AsyncClient(transport=transport) as http:
            return await real_step_market(
                run,
                authenticated=kw.get("authenticated", True),
                extra_candidates=kw.get("extra_candidates"),
                force=kw.get("force", False),
                client=fake_meta,  # type: ignore[arg-type]
                http_client=http,
                resolver=_public_resolver,
            )

    async def patched_posts(run: Any, **kw: Any) -> Any:
        kind = "art" if (run.creator_kind == "art") else "services"
        fake_meta = _FakeMetaClient(kind=kind)
        return await real_step_posts(
            run,
            authenticated=kw.get("authenticated", True),
            audience_id=kw.get("audience_id"),
            force=kw.get("force", False),
            client=fake_meta,  # type: ignore[arg-type]
        )

    import importlib

    for name in (
        "src.api.accounts",
        "src.api.setup_runs",
        "src.api.onboarding",
        "src.api.seller_memory",
        "src.api.profile",
        "src.services.accounts",
    ):
        mod = importlib.import_module(name)
        if hasattr(mod, "resolve_account"):
            monkeypatch.setattr(mod, "resolve_account", fake_resolve)
        if hasattr(mod, "load_workspace"):
            monkeypatch.setattr(mod, "load_workspace", fake_load)
        if hasattr(mod, "save_workspace"):
            monkeypatch.setattr(mod, "save_workspace", fake_save)
        if hasattr(mod, "snapshot"):
            monkeypatch.setattr(mod, "snapshot", fake_snapshot)

    monkeypatch.setattr("src.api.setup_runs.run_step_site", patched_site)
    monkeypatch.setattr("src.api.setup_runs.run_step_market", patched_market)
    monkeypatch.setattr("src.api.setup_runs.run_step_posts", patched_posts)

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
        thread.join(timeout=3)
        get_settings.cache_clear()


def test_research_run_and_home_hero_e2e_375_and_1440(research_run_server: str) -> None:
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright Python runtime unavailable")

    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    from tests.e2e_helpers import with_cpu_throttle

    script = with_cpu_throttle(
        f"""
        import json
        from playwright.sync_api import sync_playwright

        BASE = {research_run_server!r}
        SHOTS = {str(SHOTS_DIR)!r}

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            for width in (375, 1440):
                ctx = browser.new_context(viewport={{"width": width, "height": 844}})
                page = ctx.new_page()
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.route(
                    lambda u: (
                        not u.startswith(BASE)
                        and not u.startswith("data:")
                        and not u.startswith("blob:")
                    ),
                    lambda r: r.abort(),
                )

                def check_fit(label):
                    over = page.evaluate(
                        "document.documentElement.scrollWidth > window.innerWidth"
                    )
                    assert not over, f"{{label}} overflow {{width}}"

                # 1. Guest Home Hero: website box + real clickable examples + inline Step 1
                page.goto(BASE + "/", wait_until="domcontentloaded")
                page.wait_for_selector("#homeHeroSiteUrl:visible", timeout=15000)
                check_fit("home")
                hero_title = page.locator("#loggedOutHeroTitle").inner_text()
                assert "Your first week of posts" in hero_title

                # Switch real example tabs (zero API calls)
                page.click('#homeExampleTabs button[data-example="services"]')
                assert "n+α Ventures" in page.locator("#homeExampleCard").inner_text()
                page.click('#homeExampleTabs button[data-example="author"]')
                assert "Harbor Press Fiction" in page.locator("#homeExampleCard").inner_text()

                # Submit site inline right on home page before any sign-up!
                page.fill("#homeHeroSiteUrl", "https://ridgeline-advisory.test")
                page.click("#homeHeroStartBtn")
                page.wait_for_selector("#homeHeroContinueRunBtn:visible", timeout=15000)
                preview_text = page.locator("#homeHeroPreview").inner_text()
                assert "Ridgeline Advisory" in preview_text, preview_text
                if width == 375:
                    page.locator("#homeHeroPreview").scroll_into_view_if_needed()
                    page.screenshot(
                        path=f"{{SHOTS}}/home-hero-step1-375.png", full_page=False
                    )
                check_fit("home preview")

                # Click through to /welcome?run_id=...&step=2 -> resumes Step 1 + sign-in gate
                page.click("#homeHeroContinueRunBtn")
                page.wait_for_selector("#rrSiteCard:visible", timeout=15000)
                assert "Ridgeline Advisory" in page.locator("#rrSiteHeading").inner_text()
                assert page.locator("#rrSignInGate").is_visible()
                check_fit("welcome step1")

                # Apply a Fix to business name and reload -> Fix survives reload!
                page.click("#rrSiteFixToggleBtn")
                page.wait_for_selector("#rrFixBizNameInput:visible", timeout=10000)
                page.fill("#rrFixBizNameInput", "Ridgeline GTM Studio")
                page.click("#rrSaveSiteFixBtn")
                page.wait_for_function(
                    "() => (document.querySelector('#rrSiteHeading')?.textContent || '')"
                    ".includes('Ridgeline GTM Studio')",
                    timeout=10000,
                )
                page.reload(wait_until="domcontentloaded")
                page.wait_for_selector("#rrSiteHeading:visible", timeout=15000)
                assert "Ridgeline GTM Studio" in page.locator("#rrSiteHeading").inner_text()
                if width == 375:
                    page.evaluate("window.scrollTo(0, 0)")
                    page.screenshot(
                        path=f"{{SHOTS}}/welcome-step1-rail-375.png", full_page=False
                    )

                # Sign in (verified session cookie) -> reload claims run & unlocks Step 2!
                ctx.add_cookies([{{"name": "muse_e2e_user", "value": "rr-u1", "url": BASE}}])
                page.reload(wait_until="domcontentloaded")
                page.wait_for_selector(
                    "#rrRunMarketBtn:visible, #rrOfferSummaryCard:visible", timeout=15000
                )
                if page.locator("#rrRunMarketBtn").is_visible():
                    page.click("#rrRunMarketBtn")

                # Step 2: Offer summary + verified similar business with 3 fit scores (0-5)
                page.wait_for_selector("#rrSimilarSection:visible", timeout=15000)
                sim_text = page.locator("#rrSimilarSection").inner_text()
                assert "peer-advisory.test" in sim_text, sim_text
                assert "/ 5" in sim_text, sim_text
                assert "Offer match" in sim_text and "Buyer overlap" in sim_text, sim_text
                check_fit("step2")
                if width == 375:
                    page.locator("#rrSimilarSection").scroll_into_view_if_needed()
                    page.screenshot(
                        path=f"{{SHOTS}}/welcome-step2-fit-375.png", full_page=False
                    )

                # Step 3: Audiences as campaigns + What's next state
                page.click("#rrGoAudiencesBtn")
                page.wait_for_selector("#rrAudiencesGrid:visible", timeout=15000)
                aud_text = page.locator("#rrAudiencesGrid").inner_text()
                assert "linkedin.post.leads" in aud_text, aud_text
                assert "What's next:" in aud_text, aud_text
                check_fit("step3")
                if width == 375:
                    page.evaluate("window.scrollTo(0, 0)")
                    page.screenshot(
                        path=f"{{SHOTS}}/welcome-step3-audiences-375.png", full_page=False
                    )

                # Step 4: First post + 3 playbook variants + Approve week + I posted this
                page.click("#rrRunPostsBtn")
                page.wait_for_selector("#rrActivePostCard:visible", timeout=15000)
                tabs = page.locator(".rr-variant-tabs [role='tab']")
                assert tabs.count() == 3, tabs.count()
                why_text = page.locator("#rrWhyThisPost").inner_text()
                assert "linkedin.post.leads" in why_text, why_text
                # Post card surface must be white/stone, never mint (#eef7ea)
                post_bg = page.evaluate(
                    "getComputedStyle(document.querySelector('#rrActivePostCard'))"
                    ".backgroundColor"
                )
                assert post_bg != "rgb(238, 247, 234)", post_bg

                # Switch to Option 2 variant
                tabs.nth(1).click()
                assert tabs.nth(1).get_attribute("aria-selected") == "true"

                # Approve this week's plan -> What's next flips to Post due Thursday
                page.click("#rrApproveWeekBtn")
                page.wait_for_selector("#rrOpenWorkspaceBtn:visible", timeout=15000)
                wn_after_approve = page.locator("#rrPostsWhatsNextPill").inner_text()
                assert "Post due" in wn_after_approve, wn_after_approve
                if width == 375:
                    page.evaluate("window.scrollTo(0, 0)")
                    page.screenshot(
                        path=f"{{SHOTS}}/welcome-step4-posts-375.png", full_page=False
                    )

                # Mark posted -> What's next flips to Log how it did
                page.click("#rrMarkedPostedBtn")
                page.wait_for_function(
                    "() => (document.querySelector('#rrPostsWhatsNextPill')?.textContent || '')"
                    ".includes('Log how it did')",
                    timeout=10000,
                )
                check_fit("step4")

                # Verify /today opens on a REAL service from the profile & names playbook cell!
                page.goto(BASE + "/today", wait_until="domcontentloaded")
                page.wait_for_function(
                    "() => (document.querySelector('#dailyReason')?.textContent || '')"
                    ".includes('linkedin.post.leads')",
                    timeout=15000,
                )
                check_fit("today")

                # Test one-sentence description UI on fresh /welcome
                page.evaluate("sessionStorage.clear()")
                page.goto(BASE + "/welcome?describe=1", wait_until="domcontentloaded")
                page.wait_for_selector("#rrSentenceInput:visible", timeout=15000)
                page.fill(
                    "#rrSentenceInput",
                    "I paint handmade prints ($45 to $95) for family gifts on Instagram.",
                )
                page.click("#rrDescribeBtn")
                page.wait_for_selector("#rrStartFromSentenceBtn:visible", timeout=10000)
                assert "Kind: art" in page.locator("#rrDescPreview").inner_text()
                check_fit("describe")

                assert not errors, f"width={{width}} JS errors: {{errors}}"
                ctx.close()

            browser.close()
        print("RESEARCH_RUN_E2E_OK")
        """
    )
    proc = subprocess.run(
        [pw_python, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        timeout=240,
    )
    assert proc.returncode == 0 and "RESEARCH_RUN_E2E_OK" in proc.stdout, (
        f"STDOUT:\n{proc.stdout[-3000:]}\nSTDERR:\n{proc.stderr[-3000:]}"
    )
