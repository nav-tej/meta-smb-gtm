# ruff: noqa: E501
"""Step C E2E tests: Research Run UI in /welcome (Steps 1-4) at 375 px and 1440 px (Dec 3)."""

from __future__ import annotations

import base64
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
from src.models.research_run import VerifiedPreset, VerifiedSimilarBusiness
from src.services import research_posts, research_run, seller_profile
from src.services.accounts import AccountSession
from src.utils.sitemap import HostRateLimiter

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "profile_sites" / "fractional_services"
CALL1_FIXTURE = Path(__file__).parent / "fixtures" / "research_run" / "nplusalpha_call1.json"
SCREENSHOT_DIR = (
    Path(__file__).resolve().parent.parent
    / "docs"
    / "launch"
    / "screenshots"
    / "research-run-step-c-dec03"
)

BANNED_SETUP_RE = re.compile(
    r"\b(?:runs?|crawl(?:ed|ing|s)?|watchlist|digest|handoff|placement|muse\s+spark|muse\s+image)\b",
    re.IGNORECASE,
)

# Valid 1x1 forest-green PNG for offline Step 1 photo rendering in Step 4 post cards.
SAMPLE_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGMQZfIHAAEKAF3S3H2GAAAAAElFTkSuQmCC"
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


def _nplusalpha_transport(photo_url: str) -> httpx.MockTransport:
    """Serve fractional_services fixture pages under nplusalpha.com plus a local Step 1 photo."""
    index_html = (FIXTURES_DIR / "index.html").read_text(encoding="utf-8")
    index_html = index_html.replace(
        "</head>",
        f'<meta property="og:image" content="{photo_url}" /></head>',
    )
    index_html = index_html.replace(
        "</main>",
        (
            '<a href="/tools/funnel-velocity">Funnel Velocity Tool</a>'
            f'<img src="{photo_url}" alt="Founder working with GTM dashboard" /></main>'
        ),
    )
    services_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": "Fractional CMO Advisory",
            "url": "https://nplusalpha.com/services",
            "image": photo_url,
            "offers": {"@type": "Offer", "price": "4500", "priceCurrency": "USD"},
        }
    )
    tool_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": "Funnel Velocity Calculator",
            "url": "https://nplusalpha.com/tools/funnel-velocity",
            "image": photo_url,
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        }
    )
    services_html = (FIXTURES_DIR / "services.html").read_text(encoding="utf-8")
    services_html = services_html.replace(
        "</head>",
        (
            f'<meta property="og:image" content="{photo_url}" />'
            f'<script type="application/ld+json">{services_ld}</script></head>'
        ),
    )
    about_html = (FIXTURES_DIR / "about.html").read_text(encoding="utf-8")
    tool_html = (
        "<!doctype html><html><head>"
        "<title>Funnel Velocity Tool | N+Alpha</title>"
        f'<meta property="og:image" content="{photo_url}" />'
        f'<script type="application/ld+json">{tool_ld}</script>'
        "</head><body><main>"
        "<h1>Funnel Velocity Calculator</h1>"
        "<h3>Funnel Velocity Audit</h3>"
        "<p>Free tool to start talks with software founders and marketing heads.</p>"
        f'<img src="{photo_url}" alt="Funnel Velocity dashboard" />'
        "</main></body></html>"
    )
    outbound_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": "Agentic Outbound Playbook",
            "url": "https://nplusalpha.com/resources/agentic-outbound",
            "image": photo_url,
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        }
    )
    outbound_html = (
        "<!doctype html><html><head>"
        "<title>Agentic Outbound Playbook | N+Alpha</title>"
        f'<script type="application/ld+json">{outbound_ld}</script>'
        "</head><body><main>"
        "<h1>Agentic Outbound Playbook</h1>"
        "<p>Launch outreach guide for teams entering new markets.</p>"
        "</main></body></html>"
    )
    sitemap_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<url><loc>https://nplusalpha.com/</loc></url>"
        "<url><loc>https://nplusalpha.com/services</loc></url>"
        "<url><loc>https://nplusalpha.com/about</loc></url>"
        "<url><loc>https://nplusalpha.com/tools/funnel-velocity</loc></url>"
        "<url><loc>https://nplusalpha.com/resources/agentic-outbound</loc></url>"
        "</urlset>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        path = urlparse(str(request.url)).path.rstrip("/") or "/"
        if path == "/robots.txt":
            return httpx.Response(404, text="Not found")
        if path == "/sitemap.xml":
            return httpx.Response(
                200,
                content=sitemap_xml.encode("utf-8"),
                headers={"Content-Type": "application/xml"},
            )
        pages = {
            "/": index_html,
            "/services": services_html,
            "/about": about_html,
            "/tools/funnel-velocity": tool_html,
            "/resources/agentic-outbound": outbound_html,
        }
        if path in pages:
            return httpx.Response(
                200,
                content=pages[path].encode("utf-8"),
                headers={"Content-Type": "text/html; charset=utf-8"},
            )
        return httpx.Response(404, text="Not found")

    return httpx.MockTransport(handler)


async def _public_resolver(_hostname: str) -> list[str]:
    return ["93.184.216.34"]


class _FakeCall1Client:
    spark_model = "Llama-4-Maverick-17B-128E-Instruct-FP8"

    def __init__(self, raw_payload: dict[str, Any]) -> None:
        self._raw = raw_payload
        self.calls = 0

    async def chat_structured(self, *, messages: Any, response_model: Any, **kwargs: Any) -> Any:
        self.calls += 1
        return response_model.model_validate(self._raw)


class _FakeCall2Client:
    spark_model = "Llama-4-Maverick-17B-128E-Instruct-FP8"

    def __init__(self, captured_prompts: list[str]) -> None:
        self._captured_prompts = captured_prompts
        self.calls = 0

    async def chat_structured(self, *, messages: Any, response_model: Any, **kwargs: Any) -> Any:
        self.calls += 1
        prompt_text = "\n".join(str(m.get("content") or "") for m in (messages or []))
        self._captured_prompts.append(prompt_text)
        # Extract the exact structure_ids offered by the curated playbook in the prompt
        ids = re.findall(r'"structure_id"\s*:\s*"([^"]+)"', prompt_text)
        s0 = ids[0] if len(ids) > 0 else "linkedin_lead_breakdown"
        s1 = ids[1] if len(ids) > 1 else "linkedin_case_lesson"
        s2 = ids[2] if len(ids) > 2 else "linkedin_tool_walkthrough"
        drafts = [
            {
                "structure_id": s0,
                "hook": "Why most Series A teams misread their pipeline reports",
                "caption": (
                    "Marketing and sales heads often inherit three dashboards that disagree. "
                    "Start by fixing stage definitions before buying another tool."
                ),
                "cta": "Comment PIPELINE if you want our 1-page funnel audit checklist.",
            },
            {
                "structure_id": s1,
                "hook": "Three signs your sales tools are slowing down launches",
                "caption": (
                    "When weekly pipeline reviews turn into spreadsheet debates, teams lose "
                    "a month of launch momentum. Clean handoffs beat complex dashboards."
                ),
                "cta": "Send a message if your team wants a clear launch plan this quarter.",
            },
            {
                "structure_id": s2,
                "hook": "How we map a new market launch in one afternoon",
                "caption": (
                    "We start with the four phrases buyers actually type when looking for help, "
                    "then align sales and marketing around one scorecard."
                ),
                "cta": "Try the free Funnel Velocity tool on our site and tell us what stands out.",
            },
        ]
        return response_model.model_validate({"drafts": drafts})


def test_step_c_welcome_html_preserves_setup_v2_and_has_no_banned_words() -> None:
    """Step C preserves Setup v2 screens, adds Steps 2-4 containers, and keeps zero banned words."""
    welcome_html = (STATIC_DIR / "welcome.html").read_text(encoding="utf-8")
    index_html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")

    for marker in (
        'id="wkScreenLink"',
        'id="wkScreenReading"',
        'id="wkScreenGaps"',
        'id="wkScreenProfile"',
        'id="wkKindGuess"',
        'id="wkResearchRail"',
        'id="wkRailMobileBar"',
        'id="wkGuestResearchGate"',
        'id="wkStartMarketBtn"',
        'id="wkScreenMarket"',
        'id="wkScreenAudiences"',
        'id="wkScreenPosts"',
    ):
        assert marker in welcome_html, f"Missing Step C marker in welcome.html: {marker}"

    assert "Create your free account to see who buys from you and your first posts" in welcome_html

    # Version pin parity between welcome.html and index.html.
    m_welcome = re.search(r"welcome\.js\?v=([A-Za-z0-9._-]+)", welcome_html)
    m_index = re.search(r"welcome\.js\?v=([A-Za-z0-9._-]+)", index_html)
    assert m_welcome and m_index
    assert m_welcome.group(1) == m_index.group(1)

    main_html = welcome_html[welcome_html.index("<main") : welcome_html.index("</main>")]
    visible_text = re.sub(r"<[^>]+>", " ", main_html)
    banned = BANNED_SETUP_RE.search(visible_text)
    assert banned is None, f"Banned word '{banned.group(0)}' found in welcome.html main copy"


@pytest.fixture
def step_c_server(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[dict[str, Any]]:
    """Run local 127.0.0.1 FastAPI server with offline Step 1 scan + recorded Call 1 & fake Call 2."""
    stores: dict[str, dict[str, Any]] = {}
    captured_call2_prompts: list[str] = []
    market_requests: list[dict[str, Any]] = []
    preset_override: dict[str, Any] = {"inject_uncited_channel": False}

    def _get_store(uid: str) -> dict[str, Any]:
        if uid not in stores:
            stores[uid] = {"version": 1, "owner_id": uid, "document": {}}
        return stores[uid]

    # Pick a free localhost port first so the Step 1 photo URL points to this test server.
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    base_url = f"http://127.0.0.1:{port}"
    photo_url = f"{base_url}/api/v1/_test_step_c_photo.png"

    # Register a tiny offline PNG route on the app for deterministic screenshot rendering.
    from fastapi.responses import Response as FastAPIResponse

    async def _serve_test_photo() -> FastAPIResponse:
        return FastAPIResponse(content=SAMPLE_PNG_BYTES, media_type="image/png")

    app.add_api_route("/api/v1/_test_step_c_photo.png", _serve_test_photo, methods=["GET"])

    async def _fake_resolve(
        request: Any, response: Any = None, *, require_verified: bool = False
    ) -> Any:
        uid = request.cookies.get("muse_e2e_user")
        if not uid:
            if require_verified:
                from fastapi import HTTPException

                raise HTTPException(status_code=401, detail="Please sign in.")
            return None
        return AccountSession(
            user_id=uid,
            email=f"{uid}@nplusalpha.com",
            email_verified=True,
            access_token=f"tok-{uid}",
            session_id=f"sess-{uid}",
        )

    async def _fake_snapshot(acc: AccountSession | None) -> dict[str, Any]:
        if acc is None:
            return {"configured": True, "user": None, "usage": None, "live_available": False}
        return {
            "configured": True,
            "user": {"id": acc.user_id, "email": acc.email, "email_verified": True},
            "usage": {"plan": "trial", "used": 0, "limit": 3, "remaining": 3},
            "runs_remaining": 3,
            "live_available": False,
        }

    async def _fake_load(account: AccountSession) -> dict[str, Any]:
        st = _get_store(account.user_id)
        return {
            "version": st["version"],
            "owner_id": st["owner_id"],
            "document": json.loads(json.dumps(st["document"])),
        }

    async def _fake_save(
        account: AccountSession,
        document: dict[str, Any],
        *,
        expected_version: int | None = None,
        expected_owner: str | None = None,
    ) -> dict[str, Any]:
        st = _get_store(account.user_id)
        st["version"] += 1
        st["document"] = json.loads(json.dumps(document))
        return {
            "version": st["version"],
            "owner_id": st["owner_id"],
            "document": json.loads(json.dumps(st["document"])),
        }

    async def _fake_scan(primary_url: str, **kwargs: Any) -> Any:
        async with httpx.AsyncClient(transport=_nplusalpha_transport(photo_url)) as client:
            return await seller_profile.scan_site_for_profile(
                primary_url,
                http_client=client,
                resolver=_public_resolver,
                rate_limiter=HostRateLimiter(min_interval_seconds=0.0),
                **kwargs,
            )

    raw_call1 = json.loads(CALL1_FIXTURE.read_text(encoding="utf-8"))
    call1_client = _FakeCall1Client(raw_call1)
    call2_client = _FakeCall2Client(captured_call2_prompts)

    async def _fake_verify_similar(
        candidates: list[dict[str, Any]], **kwargs: Any
    ) -> tuple[list[VerifiedSimilarBusiness], list[str]]:
        return (
            [
                VerifiedSimilarBusiness(
                    id="similar-kalungi",
                    name="Kalungi",
                    domain="kalungi.com",
                    url="https://kalungi.com/",
                    why_similar="Helps software firms with part time marketing help.",
                    page_title="Kalungi — B2B SaaS Marketing Agency",
                    page_description="Fractional CMO and marketing services for B2B SaaS.",
                ),
                VerifiedSimilarBusiness(
                    id="similar-gtmpartners",
                    name="GTM Partners",
                    domain="gtmpartners.com",
                    url="https://gtmpartners.com/",
                    why_similar="Sells growth help for tech firms.",
                    page_title="GTM Partners",
                    page_description="Go-to-market advisory for software leaders.",
                ),
                VerifiedSimilarBusiness(
                    id="similar-winningbydesign",
                    name="Winning by Design",
                    domain="winningbydesign.com",
                    url="https://winningbydesign.com/",
                    why_similar="Helps software teams with sales and growth.",
                    page_title="Winning by Design",
                    page_description="Revenue architecture for recurring revenue teams.",
                ),
            ],
            ["Checked 3 similar websites"],
        )

    real_run_market = research_run.run_market_research

    async def _wrapped_run_market(*args: Any, **kwargs: Any) -> Any:
        market_requests.append({"website_url": kwargs.get("website_url")})
        res = await real_run_market(
            *args,
            **kwargs,
            client=call1_client,
        )
        if preset_override["inject_uncited_channel"]:
            # Simulate an uncited preset (bad non-http URL) reaching the browser UI.
            res.presets.main_channel = VerifiedPreset.model_construct(
                value="linkedin",
                reason="Uncited guess with no page link.",
                source_url="not-a-valid-page-url",
            )
        return res

    real_run_posts = research_posts.run_first_posts

    async def _wrapped_run_posts(*args: Any, **kwargs: Any) -> Any:
        return await real_run_posts(
            *args,
            **kwargs,
            client=call2_client,
        )

    import importlib

    monkeypatch.setenv("DEMO_MODE", "true")
    from tests.setup_ledger_fixture import install_setup_ledger

    install_setup_ledger(monkeypatch)
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("RESEARCH_RUN_LIVE", "true")
    monkeypatch.setenv("META_MODEL_API_KEY", "")
    monkeypatch.setenv("DEMO_KEY", "")

    for mod_path in (
        "src.api.accounts",
        "src.api.intel",
        "src.api.onboarding",
        "src.api.profile",
        "src.api.seller_memory",
        "src.api.setup_steps",
    ):
        mod = importlib.import_module(mod_path)
        if hasattr(mod, "resolve_account"):
            monkeypatch.setattr(mod, "resolve_account", _fake_resolve)
        if hasattr(mod, "load_workspace"):
            monkeypatch.setattr(mod, "load_workspace", _fake_load)
        if hasattr(mod, "save_workspace"):
            monkeypatch.setattr(mod, "save_workspace", _fake_save)
        if hasattr(mod, "snapshot"):
            monkeypatch.setattr(mod, "snapshot", _fake_snapshot)

    # Setup's free calls open and close a run-ledger operation (no Supabase in tests).
    async def _fake_authorize(*_args: Any, **_kwargs: Any) -> str:
        return "op-step-c"

    async def _fake_finish(*_args: Any, **_kwargs: Any) -> None:
        return None

    monkeypatch.setattr("src.services.usage_meter.authorize_operation", _fake_authorize)
    monkeypatch.setattr("src.services.usage_meter.finish_operation", _fake_finish)
    monkeypatch.setattr("src.api.profile.scan_site_for_profile", _fake_scan)
    monkeypatch.setattr("src.services.research_run.verify_similar_businesses", _fake_verify_similar)
    monkeypatch.setattr("src.api.setup_steps.run_market_research", _wrapped_run_market)
    monkeypatch.setattr("src.api.setup_steps.run_first_posts", _wrapped_run_posts)

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(50):
        if server.started:
            break
        time.sleep(0.1)

    try:
        yield {
            "base_url": base_url,
            "stores": stores,
            "captured_call2_prompts": captured_call2_prompts,
            "market_requests": market_requests,
            "preset_override": preset_override,
            "call1_client": call1_client,
            "call2_client": call2_client,
        }
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        app.router.routes[:] = [
            r
            for r in app.router.routes
            if getattr(r, "path", None) != "/api/v1/_test_step_c_photo.png"
        ]


@pytest.mark.parametrize("viewport", [(375, 812), (1440, 900)])
def test_step_c_full_flow_guest_gate_carryover_and_posts(
    step_c_server: dict[str, Any],
    viewport: tuple[int, int],
) -> None:
    """Full Step 1 -> guest gate -> startStep2 hook -> Step 2 -> Step 3 -> Step 4 E2E flow."""
    pw_py = _find_playwright_python()
    if not pw_py:
        pytest.skip("Playwright not installed in available Python runtimes")

    width, height = viewport
    base_url = step_c_server["base_url"]
    uid = f"u-step-c-{width}"
    save_shots = width == 375
    if save_shots:
        SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    # Also test client-side uncited-preset guard on the 375 px run!
    step_c_server["preset_override"]["inject_uncited_channel"] = True
    step_c_server["captured_call2_prompts"].clear()
    step_c_server["market_requests"].clear()

    script = textwrap.dedent(
        """
        import json, re, sys
        from playwright.sync_api import sync_playwright

        base_url = sys.argv[1]
        width = int(sys.argv[2])
        height = int(sys.argv[3])
        uid = sys.argv[4]
        shot_dir = sys.argv[5]
        save_shots = bool(shot_dir)

        BANNED_RE = re.compile(
            r"\\b(?:runs?|crawl(?:ed|ing|s)?|watchlist|digest|handoff|placement|muse\\s+spark|muse\\s+image)\\b",
            re.IGNORECASE,
        )

        def check_page_hygiene(page, label):
            overflow = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")
            assert not overflow, f"[{label} {width}px] Horizontal overflow detected"
            visible_primary = page.evaluate('''() => {
                return [...document.querySelectorAll('.wk-btn-primary')].filter((el) => {
                    const st = getComputedStyle(el);
                    return st.display !== 'none' && st.visibility !== 'hidden' && el.offsetParent !== null;
                }).length;
            }''')
            assert visible_primary <= 1, f"[{label} {width}px] Expected <=1 primary button, got {visible_primary}"
            main_text = page.locator("main").inner_text()
            m = BANNED_RE.search(main_text)
            assert m is None, f"[{label} {width}px] Banned word '{m.group(0)}' in main text"

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            ctx = browser.new_context(viewport={"width": width, "height": height})
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)

            # 1. Guest Step 1 on /welcome
            page.goto(f"{base_url}/welcome", wait_until="networkidle")
            checked_kind = page.evaluate("() => document.querySelectorAll('input[name=wkKind]:checked').length")
            assert checked_kind == 0, f"Fresh /welcome must leave kind chips unchecked, got {checked_kind}"

            page.fill("#wkWorkLink", "https://nplusalpha.com/")
            page.click("#wkReadPagesBtn")
            page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)

            # Claude's kind guess banner stays intact
            assert page.locator("#wkKindGuess").is_visible(), "Expected Claude's #wkKindGuess to stay visible"
            # Guest stops at the gate; Start Market button is hidden
            gate = page.locator("#wkGuestResearchGate")
            assert gate.is_visible(), "Guest must see #wkGuestResearchGate after Step 1"
            assert "Create your free account to see who buys from you and your first posts" in gate.inner_text()
            assert not page.locator("#wkStartMarketBtn").is_visible(), "Guest must not see #wkStartMarketBtn"
            check_page_hygiene(page, "step1-guest")
            if save_shots:
                page.evaluate("window.scrollTo(0, 0)")
                page.screenshot(path=f"{shot_dir}/step1-guest-gate-375.png", full_page=True)

            # 2. Simulate Claude's sign-up carry-over calling window.museSetupResearch.startStep2(account)
            ctx.add_cookies([{"name": "muse_e2e_user", "value": uid, "url": base_url}])
            hook_ok = page.evaluate(f'''async () => {{
                if (!window.museSetupResearch || typeof window.museSetupResearch.startStep2 !== 'function') {{
                    return false;
                }}
                const res = await window.museSetupResearch.startStep2({{
                    id: {json.dumps(uid)},
                    email: {json.dumps(uid + "@nplusalpha.com")},
                    email_verified: true,
                }});
                return Boolean(res && res.offer && res.audiences && res.audiences.length);
            }}''')
            assert hook_ok, "window.museSetupResearch.startStep2 hook did not complete Step 2"
            page.wait_for_selector("#wkScreenMarket:not([hidden])", timeout=15000)
            page.wait_for_selector("#wkOfferCard .wk-offer-card", timeout=10000)

            # Rail check: compact bar at 375 px, left rail at 1440 px
            if width <= 860:
                assert page.locator("#wkRailMobileBar").is_visible(), "Compact top rail must show at 375px"
            else:
                assert page.locator("#wkResearchRail").is_visible(), "Left rail must show at 1440px"
                rail_text = page.locator("#wkRailSteps").inner_text()
                for lbl in ("Your business", "Similar businesses", "Who buys", "Posts"):
                    assert lbl in rail_text, f"Missing rail step '{lbl}'"

            # Presets: business_type + goal shown with reason & Change; uncited main_channel MUST NOT show!
            preset_keys = page.evaluate(
                "() => [...document.querySelectorAll('#wkResearchPresets .wk-preset-row')].map(el => el.dataset.presetKey)"
            )
            assert "business_type" in preset_keys and "goal" in preset_keys, f"Expected cited presets, got {preset_keys}"
            assert "main_channel" not in preset_keys, "Uncited main_channel preset must NEVER be rendered"

            # Saved answers win: change goal preset to 'subscribers'
            goal_row = page.locator('#wkResearchPresets .wk-preset-row[data-preset-key="goal"]')
            goal_row.get_by_role("button", name="Change").click()
            goal_row.locator('button[data-preset-value="subscribers"]').click()
            assert "Keeping your saved goal." in goal_row.inner_text()

            # Step 2 card actions: Fix offer title + drop one similar business with Not me
            offer_card = page.locator("#wkOfferCard .wk-offer-card")
            offer_card.locator('button[data-card-action="fix"]').click()
            offer_card.locator(".wk-entry-editor input").fill("Fractional marketing leader for B2B software")
            offer_card.get_by_role("button", name="Save fix").click()
            assert "Fractional marketing leader for B2B software" in offer_card.inner_text()

            sim_before = page.locator("#wkSimilarGrid .wk-similar-card").count()
            assert sim_before == 3, f"Expected 3 similar sites, got {sim_before}"
            # Dec 8: Continue keeps what wasn't fixed or dropped, so step 2 has no per-card
            # "Right", similar sites say "Not similar", and the next step stays in reach.
            right_count = page.locator('#wkScreenMarket button[data-card-action="right"]').count()
            assert right_count == 0, ("right buttons on step 2", right_count)
            not_similar = page.locator('#wkSimilarGrid button[data-card-action="not_me"]').first.inner_text()
            assert not_similar == "Not similar", ("site dismiss label", not_similar)
            actions_position = page.evaluate("getComputedStyle(document.querySelector('#wkScreenMarket > .wk-actions')).position")
            assert actions_position == "sticky", ("step 2 actions", actions_position)
            page.locator('#wkSimilarGrid .wk-similar-card[data-similar-id="similar-winningbydesign"] button[data-card-action="not_me"]').click()
            sim_after = page.locator("#wkSimilarGrid .wk-similar-card").count()
            assert sim_after == 2, f"Expected 2 similar sites after Not me, got {sim_after}"
            check_page_hygiene(page, "step2-market")
            if save_shots:
                page.evaluate("window.scrollTo(0, 0)")
                page.screenshot(path=f"{shot_dir}/step2-market-presets-375.png", full_page=True)

            # 3. Step 3: Who buys
            page.click("#wkToAudiencesBtn")
            page.wait_for_selector("#wkScreenAudiences:not([hidden])", timeout=10000)
            assert page.locator("#wkAudiencesGrid .wk-audience-card").count() == 3

            # Dismiss first audience ('Software founders') via Not me, confirm second ('Marketing and sales heads')
            first_aud = page.locator("#wkAudiencesGrid .wk-audience-card").first
            assert "Software founders" in first_aud.inner_text()
            first_aud.locator('button[data-card-action="not_me"]').click()
            assert page.locator("#wkAudiencesGrid .wk-audience-card").count() == 2
            assert "Software founders" not in page.locator("#wkAudiencesGrid").inner_text()

            second_aud = page.locator("#wkAudiencesGrid .wk-audience-card").first
            assert "Marketing and sales heads" in second_aud.inner_text()
            pick_label = second_aud.locator('button[data-card-action="right"]').inner_text()
            assert pick_label in ("Use this one", "Using this one ✓"), ("audience pick label", pick_label)
            second_aud.locator('button[data-card-action="right"]').click()
            check_page_hygiene(page, "step3-audiences")
            if save_shots:
                page.evaluate("window.scrollTo(0, 0)")
                page.screenshot(path=f"{shot_dir}/step3-audiences-375.png", full_page=True)

            # 4. Step 4: Your first 3 posts
            page.click("#wkStartPostsBtn")
            page.wait_for_selector("#wkScreenPosts:not([hidden])", timeout=15000)
            page.wait_for_selector("#wkPostsList .wk-post-card", timeout=15000)
            post_cards = page.locator("#wkPostsList .wk-post-card")
            assert post_cards.count() == 3, f"Expected 3 post drafts, got {post_cards.count()}"

            # White/stone card surface (no mint fill), Step 1 photo loaded, Why this post, dismissed audience absent
            posts_text = page.locator("#wkPostsList").inner_text()
            assert "Software founders" not in posts_text, "Dismissed audience appeared in Step 4 drafts!"
            assert "Why this post:" in posts_text
            assert "Marketing and sales heads" in posts_text

            card_bg = post_cards.first.evaluate("el => getComputedStyle(el).backgroundColor")
            assert card_bg != "rgb(238, 247, 234)", f"Post card must not be mint-filled: {card_bg}"
            img_loaded = post_cards.first.locator("img").evaluate("img => img.complete && img.naturalWidth > 0")
            assert img_loaded, "Step 1 photo did not load inside Step 4 post card"

            # Copy, Download, and I posted this
            post_cards.first.locator('button[data-post-action="copy"]').click()
            page.wait_for_function(
                "() => document.querySelector('#wkPostsList .wk-post-card button[data-post-action=copy]').textContent.includes('Copied')"
            )
            assert post_cards.first.locator('button[data-post-action="download"]').is_visible()

            posted_btn = post_cards.first.locator('button[data-post-action="posted"]')
            posted_btn.click()
            page.wait_for_function(
                "() => document.querySelector('#wkPostsList .wk-post-card button[data-post-action=posted]').textContent.includes('Posted')"
            )
            assert page.locator("#wkPostsNextBanner").is_visible()
            check_page_hygiene(page, "step4-posts")
            if save_shots:
                page.evaluate("window.scrollTo(0, 0)")
                page.screenshot(path=f"{shot_dir}/step4-posts-375.png", full_page=True)

            assert not errors, f"Browser console/page errors: {errors}"
            browser.close()
        """
    )

    proc = subprocess.run(
        [
            pw_py,
            "-c",
            script,
            base_url,
            str(width),
            str(height),
            uid,
            str(SCREENSHOT_DIR) if save_shots else "",
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=90,
    )
    assert proc.returncode == 0, (
        f"Playwright failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )

    # Server-side verification: Call 1 ran once, Call 2 ran once, and dismissed audience NEVER reached Call 2!
    assert len(step_c_server["market_requests"]) == 1
    assert len(step_c_server["captured_call2_prompts"]) == 1
    assert "Software founders" not in step_c_server["captured_call2_prompts"][0]
    assert "Marketing and sales heads" in step_c_server["captured_call2_prompts"][0]

    # Verify dismissed audience persisted as status='dismissed' so it can never reach Call 2
    saved_doc = step_c_server["stores"][uid]["document"]
    saved_entries = saved_doc["preferences"]["memory_entries"]
    dismissed_auds = [e for e in saved_entries if "software-founders" in str(e.get("id") or "")]
    assert dismissed_auds and dismissed_auds[0].get("status") == "dismissed"

    # Verify posted=True persisted in the seller workspace
    saved_drafts = saved_doc["preferences"]["profile_meta"]["research"]["first_posts"]
    assert any(d.get("posted") is True for d in saved_drafts)
