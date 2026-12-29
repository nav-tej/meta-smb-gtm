# ruff: noqa: E501
"""Dec 6 Part 1 & Part 2 tests:
- Part 1: GET /api/v1/profile returns allowlisted saved research only for signed-in owners
  when RESEARCH_RUN_LIVE is on (never cost/model_id/playbook_cell_id/onboarding_calls_used,
  never for guests/sample, absent when flag is off). Reloading /welcome restores steps 2-4
  with 0 /setup/market or /setup/posts calls, switches step-2/step-4 entry buttons to "Continue",
  and wires explicit "Run again (uses 1 run)" (rerun: true) with verbatim server refusal detail.
- Part 2: Two-way sync between "What we remember" (seller-memory.js) and "What we know"
  (profile.js) via muse:workspace-version (zero extra network calls, zero 404s, zero 409s),
  plus plain-language profile.py 409 ("We", never "Muse") and 404 (no entry_id) messages.
"""

from __future__ import annotations

import importlib
import json
import os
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
from src.models.research_posts import VerifiedPostDraft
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
from src.services.research_posts import FirstPostsResult
from src.services.research_run import MarketResearchResult
from src.services.seller_profile import build_profile_payload

FIXTURES_DIR = (
    Path(__file__).resolve().parent / "fixtures" / "profile_sites" / "fractional_services"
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


def _sample_market_result() -> MarketResearchResult:
    offer = VerifiedOfferCard(
        title="Fractional GTM leadership for seed-stage software teams",
        bullets=[
            VerifiedOfferBullet(
                text="Hands-on GTM strategy and messaging sprints",
                source_url="https://nplusalpha.com/services",
            ),
        ],
    )
    return MarketResearchResult(
        offer=offer,
        buyer_searches=[
            BuyerSearchPhrase(
                phrase="fractional head of marketing B2B",
                why="Founders looking for senior part-time help.",
            )
        ],
        similar_businesses=[
            VerifiedSimilarBusiness(
                id="similar-kalungi",
                name="Kalungi",
                domain="kalungi.com",
                url="https://kalungi.com",
                why_similar="Fractional B2B SaaS marketing agency.",
            ),
        ],
        presets=ResearchPresets(
            business_type=VerifiedPreset(
                value="services",
                reason="Your site lists advisory services.",
                source_url="https://nplusalpha.com/services",
            ),
            goal=VerifiedPreset(
                value="leads",
                reason="Your main button asks visitors to book an audit.",
                source_url="https://nplusalpha.com/",
            ),
        ),
        audiences=[
            VerifiedAudienceCard(
                id="aud-founders",
                name="Seed-stage SaaS founders",
                what_to_make="Short positioning teardowns",
                why_they_buy="Need senior marketing leadership before hiring full-time.",
                fit_signs=["Booked a few customers via founder network"],
                where_they_are="LinkedIn and founder Slack groups",
                example_types=["B2B software founders"],
                source_url="https://nplusalpha.com/services",
            ),
            VerifiedAudienceCard(
                id="aud-vp-sales",
                name="Heads of sales at small teams",
                what_to_make="Pipeline bottleneck checklists",
                why_they_buy="Need cleaner positioning to close deals faster.",
                fit_signs=["Outbound replies stalled"],
                where_they_are="LinkedIn",
                example_types=["Sales leaders"],
                source_url="https://nplusalpha.com/",
            ),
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
        log=["Checked your saved profile.", "Found similar businesses and buyers."],
        cost_usd=0.0234,
        model_id="gemini-2.5-pro-internal",
    )


def _sample_posts_result() -> FirstPostsResult:
    drafts = [
        VerifiedPostDraft(
            id="first-post-1",
            variant_index=1,
            structure_id="teardown-1",
            structure_name="Teardown",
            format="text_post",
            channel="linkedin",
            audience_id="aud-founders",
            audience_name="Seed-stage SaaS founders",
            offer_ref="GTM Audit",
            hook="Why seed-stage positioning stalls after the first ten customers",
            caption="Most founders explain features instead of the bottleneck buyers already feel.",
            cta="Reply AUDIT if you want a 15-minute teardown of your homepage.",
            why_this_post="Speaks directly to seed-stage founders comparing options.",
        ),
        VerifiedPostDraft(
            id="first-post-2",
            variant_index=2,
            structure_id="checklist-2",
            structure_name="Checklist",
            format="text_post",
            channel="linkedin",
            audience_id="aud-founders",
            audience_name="Seed-stage SaaS founders",
            offer_ref="Positioning Sprint",
            hook="Three signs your homepage is written for investors, not buyers",
            caption="Check whether a first-time visitor can name your buyer in five seconds.",
            cta="Comment CHECKLIST for the one-page scorecard.",
            why_this_post="Matches how founders search for messaging help.",
        ),
        VerifiedPostDraft(
            id="first-post-3",
            variant_index=3,
            structure_id="story-3",
            structure_name="Story",
            format="text_post",
            channel="linkedin",
            audience_id="aud-founders",
            audience_name="Seed-stage SaaS founders",
            offer_ref="Fractional CMO",
            hook="What we changed first when a 12-person software team paused paid ads",
            caption="Before spending on ads, we clarified the landing page headline and demo flow.",
            cta="Message me if your landing page needs a quick look.",
            why_this_post="Builds trust with real operational proof.",
        ),
    ]
    return FirstPostsResult(
        drafts=drafts,
        cards=[],
        log=["Picked LinkedIn B2B services playbook.", "Drafted your first 3 posts."],
        playbook_cell_id="pb-services-linkedin-leads",
        audience_id="aud-founders",
        audience_name="Seed-stage SaaS founders",
        channel="linkedin",
        cost_usd=0.0198,
        model_id="gemini-2.5-pro-internal",
    )


# ---------------------------------------------------------------------------
# Part 1 Unit Tests: build_profile_payload + GET /api/v1/profile
# ---------------------------------------------------------------------------


def test_profile_research_payload_allowlist_flag_and_guest_guards(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Saved research returns allowlisted keys only for signed-in owners when flag is on."""
    raw_research = {
        "offer": {"title": "Fractional GTM", "bullets": []},
        "buyer_searches": [{"phrase": "fractional cmo", "why": "Direct buyer intent"}],
        "similar_businesses": [
            {
                "id": "sim-1",
                "name": "Kalungi",
                "domain": "kalungi.com",
                "url": "https://kalungi.com",
            }
        ],
        "audiences": [{"id": "aud-1", "name": "Founders"}],
        "presets": {"goal": {"value": "leads", "reason": "CTA", "source_url": "https://x.test"}},
        "first_posts": [
            {"id": "p1", "hook": "H1", "posted": True, "posted_at": "2026-12-06T10:00:00+00:00"}
        ],
        "selected_audience_id": "aud-1",
        "market_completed_at": "2026-12-06T09:00:00+00:00",
        "posts_completed_at": "2026-12-06T09:05:00+00:00",
        # Forbidden internal fields that must NEVER leak:
        "cost_usd": 0.04,
        "onboarding_cost_usd": 0.0432,
        "model_id": "gemini-2.5-pro-internal",
        "playbook_cell_id": "pb-cell-secret",
        "onboarding_calls_used": 2,
    }
    meta = {"website_url": "https://nplusalpha.com", "research": raw_research}

    # 1. Flag ON + signed-in owner -> allowlisted research only
    monkeypatch.setenv("RESEARCH_RUN_LIVE", "true")
    get_settings.cache_clear()
    try:
        payload = build_profile_payload(
            entries=[],
            business_name="N+Alpha",
            creator_kind="services",
            business_type="services",
            goal="leads",
            profile_meta=meta,
            version=3,
            owner_id="owner-1",
        )
        assert payload["research_run"] is True
        assert "research" in payload
        res = payload["research"]
        assert res["offer"] == raw_research["offer"]
        assert res["buyer_searches"] == raw_research["buyer_searches"]
        assert res["similar_businesses"] == raw_research["similar_businesses"]
        assert res["audiences"] == raw_research["audiences"]
        assert res["presets"] == raw_research["presets"]
        assert res["first_posts"][0]["posted"] is True
        assert res["selected_audience_id"] == "aud-1"
        assert res["market_completed_at"] == "2026-12-06T09:00:00+00:00"
        assert res["posts_completed_at"] == "2026-12-06T09:05:00+00:00"
        for forbidden in (
            "cost_usd",
            "onboarding_cost_usd",
            "model_id",
            "playbook_cell_id",
            "onboarding_calls_used",
        ):
            assert forbidden not in res, f"Forbidden key '{forbidden}' leaked into profile research"

        # 2. Flag ON + guest / sample (owner_id=None) -> NEVER include research
        guest_payload = build_profile_payload(
            entries=[],
            business_name="Sample Shop",
            creator_kind="art",
            business_type="products",
            goal=None,
            profile_meta=meta,
            version=0,
            owner_id=None,
        )
        assert "research" not in guest_payload

        # 3. Flag OFF + signed-in owner -> research key MUST be absent
        monkeypatch.setenv("RESEARCH_RUN_LIVE", "false")
        get_settings.cache_clear()
        off_payload = build_profile_payload(
            entries=[],
            business_name="N+Alpha",
            creator_kind="services",
            business_type="services",
            goal="leads",
            profile_meta=meta,
            version=3,
            owner_id="owner-1",
        )
        assert off_payload["research_run"] is False
        assert "research" not in off_payload
    finally:
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Part 2 Unit Tests: profile.py 409 & 404 messages
# ---------------------------------------------------------------------------


def test_profile_entry_error_messages_copy_and_no_entry_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /api/v1/profile/entries/{id} uses 'We' (never 'Muse') on 409 and hides entry_id on 404."""
    uid = "msg-check-owner"
    session = AccountSession(
        user_id=uid,
        email="owner@msg.test",
        email_verified=True,
        access_token="tok",
        session_id=None,
    )
    store = {
        "owner_id": uid,
        "version": 4,
        "document": {
            "onboarding": {"business_name": "Test Studio", "business_type": "products"},
            "preferences": {
                "memory_entries": [
                    {
                        "id": "entry-alive-1",
                        "key": "offer.entry",
                        "label": "Main offer",
                        "value": "Canvas prints",
                        "kind": "observation",
                        "source": "shop_scan",
                        "status": "proposed",
                        "confidence": "observed",
                    }
                ]
            },
            "voice_profile": {},
        },
    }

    async def fake_resolve(_req: Any, _resp: Any = None, require_verified: bool = False):
        return session

    async def fake_load(_acc: AccountSession) -> dict[str, Any]:
        return deepcopy(store)

    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setattr("src.api.profile.resolve_account", fake_resolve)
    monkeypatch.setattr("src.api.seller_memory.load_workspace", fake_load)

    client = TestClient(app)
    headers = {"X-Muse-Owner": uid}

    # 1. Stale version -> 409 with "We" and NO "Muse"
    resp_409 = client.post(
        "/api/v1/profile/entries/entry-alive-1",
        headers=headers,
        json={"action": "accept", "expected_owner": uid, "expected_version": 1},
    )
    assert resp_409.status_code == 409
    detail_409 = resp_409.json()["detail"]
    assert "We could not update this profile item" in detail_409
    assert "muse" not in detail_409.lower()

    # 2. Missing / deleted entry -> 404 with plain message, NO entry_id, NO "Muse"
    secret_entry_id = "obs-deleted-internal-8821"
    resp_404 = client.post(
        f"/api/v1/profile/entries/{secret_entry_id}",
        headers=headers,
        json={"action": "accept", "expected_owner": uid, "expected_version": 4},
    )
    assert resp_404.status_code == 404
    detail_404 = resp_404.json()["detail"]
    assert secret_entry_id not in detail_404
    assert "muse" not in detail_404.lower()
    assert detail_404 == "This item was removed. Reload to see your profile."


# ---------------------------------------------------------------------------
# Part 1 E2E Test: /welcome reload keeps steps 2-4 + Continue + Run again
# ---------------------------------------------------------------------------


@pytest.fixture
def research_reload_server(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Local 127.0.0.1 server for testing /welcome research reload, Continue, and rerun."""
    uid = "reload-owner-1"
    stores: dict[str, dict[str, Any]] = {
        uid: {
            "owner_id": uid,
            "version": 1,
            "document": {
                "onboarding": {
                    "business_name": "N+Alpha Advisory",
                    "business_type": "services",
                    "creator_kind": "services",
                    "shop_urls": ["https://nplusalpha.com"],
                },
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
    state_bag: dict[str, Any] = {
        "market_calls": [],
        "posts_calls": [],
        "refuse_market_rerun_detail": None,
        "flag_live": True,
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

    async def fake_run_market(
        entries: list[Any],
        *,
        website_url: str,
        business_name: str,
        research_meta: dict[str, Any],
        rerun: bool = False,
        user_id: str | None = None,
        admit_scan_batch: Any = None,
    ) -> MarketResearchResult:
        state_bag["market_calls"].append({"rerun": rerun, "website_url": website_url})
        if rerun and state_bag["refuse_market_rerun_detail"]:
            from src.services.research_run import ResearchRunError

            raise ResearchRunError(state_bag["refuse_market_rerun_detail"], status_code=429)
        return _sample_market_result()

    async def fake_run_posts(
        entries: list[Any],
        *,
        research_meta: dict[str, Any],
        business_name: str,
        creator_kind: str | None = None,
        goal: str | None = None,
        channel: str | None = None,
        audience_id: str | None = None,
        rerun: bool = False,
        user_id: str | None = None,
        **_extra: Any,
    ) -> FirstPostsResult:
        state_bag["posts_calls"].append({"rerun": rerun, "audience_id": audience_id})
        return _sample_posts_result()

    async def fake_open_op(*_args: Any, **_kwargs: Any) -> str:
        return "op-test-1"

    async def fake_finish_op(*_args: Any, **_kwargs: Any) -> None:
        return None

    async def fake_reserve_scan(*_args: Any, **_kwargs: Any) -> None:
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
        "src.api.intel",
        "src.api.onboarding",
        "src.api.preferences",
        "src.api.seller_memory",
        "src.api.profile",
        "src.api.setup_steps",
        "src.api.campaigns",
        "src.services.accounts",
    ):
        mod = importlib.import_module(mod_name)
        for attr, fn in fakes.items():
            if hasattr(mod, attr):
                monkeypatch.setattr(mod, attr, fn)

    monkeypatch.setattr("src.api.profile.scan_site_for_profile", fake_scan)
    monkeypatch.setattr("src.api.setup_steps.run_market_research", fake_run_market)
    monkeypatch.setattr("src.api.setup_steps.run_first_posts", fake_run_posts)
    monkeypatch.setattr("src.api.setup_steps._open_operation", fake_open_op)
    monkeypatch.setattr("src.services.usage_meter.finish_operation", fake_finish_op)
    monkeypatch.setattr("src.api.profile.reserve_scan_crawls", lambda *_a, **_k: None)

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
    yield {
        "url": f"http://127.0.0.1:{port}",
        "uid": uid,
        "stores": stores,
        "bag": state_bag,
    }
    server.should_exit = True
    thread.join(timeout=5)
    get_settings.cache_clear()


def test_setup_reload_keeps_step2_and_step4_and_rerun_e2e(
    research_reload_server: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reloading /welcome restores saved Step 2 & Step 4 with 0 setup POSTs, shows Continue,
    sends rerun:true on explicit Run again, shows server refusal detail verbatim, and omits
    saved research when RESEARCH_RUN_LIVE is off."""
    pw_py = _find_playwright_python()
    if pw_py is None:
        pytest.skip("Playwright Python runtime unavailable")

    base_url = research_reload_server["url"]
    uid = research_reload_server["uid"]
    bag = research_reload_server["bag"]

    script = textwrap.dedent(
        """
        import json, sys
        from playwright.sync_api import sync_playwright

        base_url, uid = sys.argv[1], sys.argv[2]

        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx = browser.new_context(viewport={"width": 1280, "height": 900})
            ctx.add_cookies([{"name": "muse_e2e_user", "value": uid, "url": base_url}])
            page = ctx.new_page()

            market_posts = []
            posts_posts = []
            errors = []
            page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
            page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)

            def on_req(req):
                if req.method == "POST" and req.url.endswith("/api/v1/setup/market"):
                    market_posts.append(req.post_data_json)
                elif req.method == "POST" and req.url.endswith("/api/v1/setup/posts"):
                    posts_posts.append(req.post_data_json)

            page.on("request", on_req)

            # 1. Step 1 scan -> Step 2 market research
            page.goto(f"{base_url}/welcome", wait_until="networkidle")
            page.fill("#wkWorkLink", "https://nplusalpha.com")
            page.click("#wkReadPagesBtn")
            page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
            assert page.locator("#wkStartMarketBtn").inner_text().strip() == "Find who buys & similar businesses"
            assert page.locator("#wkRerunMarketBtn").is_hidden()

            page.click("#wkStartMarketBtn")
            page.wait_for_selector("#wkScreenMarket:not([hidden])", timeout=15000)
            page.wait_for_selector("#wkOfferCard .wk-offer-card", timeout=10000)
            assert len(market_posts) == 1
            assert market_posts[0].get("rerun") is False

            # 2. Reload /welcome after Step 2 -> lands on Step 2 with ZERO /setup/market POSTs
            page.reload(wait_until="networkidle")
            page.wait_for_selector("#wkScreenMarket:not([hidden])", timeout=15000)
            page.wait_for_selector("#wkOfferCard .wk-offer-card", timeout=10000)
            assert len(market_posts) == 1, f"Reload must not re-POST /setup/market, got {len(market_posts)}"
            assert "Fractional GTM leadership" in page.locator("#wkOfferCard").inner_text()
            assert "Kalungi" in page.locator("#wkSimilarGrid").inner_text()

            # 3. Back to Step 1 -> button says Continue (0 POSTs) + Run again visible
            page.click("#wkMarketBackBtn")
            page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=10000)
            assert page.locator("#wkStartMarketBtn").inner_text().strip() == "Continue"
            assert page.locator("#wkRerunMarketBtn").is_visible()
            assert page.locator("#wkRerunMarketBtn").inner_text().strip() == "Run again (uses 1 run)"

            page.click("#wkStartMarketBtn")
            page.wait_for_selector("#wkScreenMarket:not([hidden])", timeout=10000)
            assert len(market_posts) == 1, "Continue must not POST /setup/market"

            # 4. Step 3 -> Step 4 posts -> mark Draft 1 posted
            page.click("#wkToAudiencesBtn")
            page.wait_for_selector("#wkScreenAudiences:not([hidden])", timeout=10000)
            assert page.locator("#wkStartPostsBtn").inner_text().strip() == "Write my first 3 posts"
            assert page.locator("#wkRerunPostsBtn").is_hidden()

            page.click("#wkStartPostsBtn")
            page.wait_for_selector("#wkScreenPosts:not([hidden])", timeout=15000)
            page.wait_for_selector("#wkPostsList .wk-post-card", timeout=10000)
            assert len(posts_posts) == 1
            assert posts_posts[0].get("rerun") is False

            posted_btn = page.locator('#wkPostsList .wk-post-card').first.locator('button[data-post-action="posted"]')
            posted_btn.click()
            page.wait_for_function(
                "() => document.querySelector('#wkPostsList .wk-post-card button[data-post-action=posted]').textContent.includes('Posted')"
            )

            # 5. Reload /welcome after Step 4 -> lands on Step 4 with saved posts + Posted state and 0 setup POSTs
            page.reload(wait_until="networkidle")
            page.wait_for_selector("#wkScreenPosts:not([hidden])", timeout=15000)
            page.wait_for_selector("#wkPostsList .wk-post-card", timeout=10000)
            assert len(market_posts) == 1, f"Reload after Step 4 called /setup/market: {len(market_posts)}"
            assert len(posts_posts) == 1, f"Reload after Step 4 called /setup/posts: {len(posts_posts)}"
            assert page.locator("#wkPostsList .wk-post-card").count() == 3
            reloaded_posted = page.locator('#wkPostsList .wk-post-card').first.locator('button[data-post-action="posted"]')
            assert "Posted" in reloaded_posted.inner_text()
            assert reloaded_posted.is_disabled()

            # 6. Back to Step 3 -> Continue (0 POSTs) + Run again (rerun: true)
            page.click("#wkPostsBackBtn")
            page.wait_for_selector("#wkScreenAudiences:not([hidden])", timeout=10000)
            assert page.locator("#wkStartPostsBtn").inner_text().strip() == "Continue"
            assert page.locator("#wkRerunPostsBtn").is_visible()
            page.click("#wkStartPostsBtn")
            page.wait_for_selector("#wkScreenPosts:not([hidden])", timeout=10000)
            assert len(posts_posts) == 1, "Continue on Step 3 must not POST /setup/posts"

            page.click("#wkPostsBackBtn")
            page.wait_for_selector("#wkScreenAudiences:not([hidden])", timeout=10000)
            page.click("#wkRerunPostsBtn")
            page.wait_for_selector("#wkScreenPosts:not([hidden])", timeout=15000)
            page.wait_for_function("() => document.querySelectorAll('#wkPostsList .wk-post-card').length === 3")
            assert len(posts_posts) == 2
            assert posts_posts[1].get("rerun") is True

            assert not errors, f"Browser errors: {errors}"
            browser.close()
        """
    )

    proc = subprocess.run(
        [pw_py, "-c", script, base_url, uid],
        capture_output=True,
        text=True,
        check=False,
        timeout=90,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert len(bag["market_calls"]) == 1
    assert len(bag["posts_calls"]) == 2
    assert bag["posts_calls"][1]["rerun"] is True

    # 7. Refusal check: when server refuses rerun, UI shows server's exact detail verbatim
    refusal_msg = "You have used your monthly runs for now. Open your account to add more runs."
    bag["refuse_market_rerun_detail"] = refusal_msg

    refusal_script = textwrap.dedent(
        """
        import sys
        from playwright.sync_api import sync_playwright

        base_url, uid, expected_detail = sys.argv[1], sys.argv[2], sys.argv[3]
        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx = browser.new_context(viewport={"width": 1280, "height": 900})
            ctx.add_cookies([{"name": "muse_e2e_user", "value": uid, "url": base_url}])
            page = ctx.new_page()
            page.goto(f"{base_url}/welcome?edit=1", wait_until="networkidle")
            page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
            assert page.locator("#wkRerunMarketBtn").is_visible()
            page.click("#wkRerunMarketBtn")
            page.wait_for_selector("#wkMarketError:not([hidden])", timeout=15000)
            shown = page.locator("#wkMarketError").inner_text().strip()
            assert shown == expected_detail, f"Expected verbatim refusal '{expected_detail}', got '{shown}'"
            browser.close()
        """
    )
    proc2 = subprocess.run(
        [pw_py, "-c", refusal_script, base_url, uid, refusal_msg],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert proc2.returncode == 0, f"STDOUT:\n{proc2.stdout}\nSTDERR:\n{proc2.stderr}"

    # 8. Flag off: GET /api/v1/profile omits research and /welcome does not open saved step 4
    monkeypatch.setenv("RESEARCH_RUN_LIVE", "false")
    get_settings.cache_clear()
    off_resp = httpx.get(
        f"{base_url}/api/v1/profile",
        cookies={"muse_e2e_user": uid},
        headers={"X-Muse-Owner": uid},
        timeout=10,
    )
    assert off_resp.status_code == 200
    off_data = off_resp.json()
    assert off_data["research_run"] is False
    assert "research" not in off_data

    # 9. Guest / sample never gets saved research even when flag is ON
    monkeypatch.setenv("RESEARCH_RUN_LIVE", "true")
    get_settings.cache_clear()
    guest_profile_resp = httpx.get(f"{base_url}/api/v1/profile", timeout=10)
    assert guest_profile_resp.status_code == 401
    guest_scan_resp = httpx.post(
        f"{base_url}/api/v1/profile/scan",
        json={"website_url": "https://nplusalpha.com", "persist": False},
        timeout=15,
    )
    assert guest_scan_resp.status_code == 200
    assert "research" not in guest_scan_resp.json()


# ---------------------------------------------------------------------------
# Part 2 E2E Test: Two-way sync between "What we remember" and "What we know"
# ---------------------------------------------------------------------------


def _make_sync_stores() -> dict[str, dict[str, Any]]:
    stores: dict[str, dict[str, Any]] = {}
    specs = [
        ("own-products", "Products Studio", "products", "art", "https://products.test"),
        ("own-services", "Advisory Co", "services", "services", "https://advisory.test"),
        ("own-both", "Studio & Workshops", "both", "mix", "https://both.test"),
        ("own-author", "Mira Books", "products", "author", "https://mira.test"),
    ]
    for uid, name, btype, ckind, url in specs:
        stores[uid] = {
            "owner_id": uid,
            "version": 1,
            "document": {
                "onboarding": {
                    "business_name": name,
                    "business_type": btype,
                    "creator_kind": ckind,
                    "shop_urls": [url],
                    "goal": "Get more steady buyers",
                    "completed_at": "2026-12-06T00:00:00+00:00",
                },
                "preferences": {
                    "goal": "Get more steady buyers",
                    "access": {"minutes_per_week": 30, "channels": ["instagram"]},
                    "memory_entries": [
                        {
                            "id": f"obs-offer-{uid}",
                            "key": "offer.entry",
                            "label": "Main offer",
                            "value": f"Signature Offer for {uid}",
                            "title": f"Signature Offer for {uid}",
                            "kind": "observation",
                            "source": "shop_scan",
                            "source_url": f"{url}/offer",
                            "status": "proposed",
                            "confidence": "observed",
                        },
                        {
                            "id": f"obs-who-{uid}",
                            "key": "audience.who",
                            "label": "Who it's for",
                            "value": f"Core buyers for {uid}",
                            "kind": "interpretation",
                            "source": "shop_scan",
                            "source_url": f"{url}/",
                            "status": "proposed",
                            "confidence": "inferred",
                        },
                    ],
                },
                "voice_profile": {},
            },
        }
    return stores


@pytest.fixture
def profile_sync_server(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Local 127.0.0.1 server with 4 own accounts for Part 2 two-way card sync testing."""
    stores = _make_sync_stores()
    sessions = {
        uid: AccountSession(
            user_id=uid,
            email=f"{uid}@sync.test",
            email_verified=True,
            access_token="tok",
            session_id=None,
        )
        for uid in stores
    }

    async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = False):
        uid = request.cookies.get("muse_e2e_user")
        if uid in sessions:
            return sessions[uid]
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
            "live_available": False,
        }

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
    for mod_name in (
        "src.api.accounts",
        "src.api.intel",
        "src.api.onboarding",
        "src.api.preferences",
        "src.api.seller_memory",
        "src.api.profile",
        "src.api.campaigns",
        "src.services.accounts",
    ):
        mod = importlib.import_module(mod_name)
        for attr, fn in fakes.items():
            if hasattr(mod, attr):
                monkeypatch.setattr(mod, attr, fn)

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
    yield f"http://127.0.0.1:{port}", list(stores.keys())
    server.should_exit = True
    thread.join(timeout=5)


def test_profile_two_way_memory_card_sync_e2e(profile_sync_server: tuple[str, list[str]]) -> None:
    """Across 4 own accounts at 375 and 1440 px: editing or forgetting an entry in
    'What we remember' updates 'What we know' immediately with 0 extra /api/v1/profile GETs,
    0 404s, and 0 409s; reverse card-confirm + goal-save also succeeds with 0 409s."""
    pw_py = _find_playwright_python()
    if pw_py is None:
        pytest.skip("Playwright Python runtime unavailable")

    base_url, account_ids = profile_sync_server

    script = textwrap.dedent(
        """
        import json, sys
        from playwright.sync_api import sync_playwright

        base_url = sys.argv[1]
        accounts = json.loads(sys.argv[2])

        with sync_playwright() as p:
            browser = p.chromium.launch()
            for idx, uid in enumerate(accounts):
                width, height = (375, 812) if idx % 2 == 0 else (1440, 900)
                ctx = browser.new_context(viewport={"width": width, "height": height})
                ctx.add_cookies([{"name": "muse_e2e_user", "value": uid, "url": base_url}])
                page = ctx.new_page()

                bad_statuses = []
                profile_gets = []
                errors = []
                page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
                page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)

                def on_resp(resp):
                    if resp.status in (404, 409) and "/api/" in resp.url:
                        bad_statuses.append((resp.status, resp.url))
                    if resp.request.method == "GET" and resp.url.endswith("/api/v1/profile"):
                        profile_gets.append(resp.url)

                page.on("response", on_resp)

                page.goto(f"{base_url}/profile", wait_until="networkidle")
                page.wait_for_selector(f'[data-entry-id="obs-offer-{uid}"]', timeout=10000)
                page.wait_for_selector(f'[data-entry-id="obs-who-{uid}"]', timeout=10000)
                page.wait_for_selector("#smOpenMemoryBtn", timeout=10000)
                initial_profile_gets = len(profile_gets)

                # 1. Edit obs-offer in "What we remember" -> card immediately shows new text, 0 GETs
                page.click("#smOpenMemoryBtn")
                page.wait_for_selector(f'[data-modal-entry-id="obs-offer-{uid}"]', timeout=10000)
                offer_row = page.locator(f'[data-modal-entry-id="obs-offer-{uid}"]')
                edited_text = f"Updated Signature Offer for {uid}"
                offer_row.locator("input.sm-memory-input").fill(edited_text)
                offer_row.get_by_role("button", name="Save edit").click()
                page.wait_for_function(
                    "([id, expected]) => { const el = [...document.querySelectorAll('[data-entry-id]')].find((n) => n.dataset.entryId === id); const v = el && el.querySelector('.pf-entry-value'); return Boolean(v && v.textContent.trim() === expected); }",
                    arg=[f"obs-offer-{uid}", edited_text],
                    timeout=10000,
                )
                assert len(profile_gets) == initial_profile_gets, (
                    f"{uid}: editing memory triggered extra GET /api/v1/profile"
                )

                # 2. Forget obs-who in "What we remember" -> card leaves "What we know" immediately, 0 GETs
                page.locator(f'[data-forget-entry="obs-who-{uid}"]').click()
                page.wait_for_function(
                    "(id) => ![...document.querySelectorAll('[data-entry-id]')].some((n) => n.dataset.entryId === id)",
                    arg=f"obs-who-{uid}",
                    timeout=10000,
                )
                assert len(profile_gets) == initial_profile_gets, (
                    f"{uid}: forgetting memory triggered extra GET /api/v1/profile"
                )

                # 2b. Part 4 (Dec 7): Add a new item in "What we remember" -> appears on a card immediately, 0 GETs
                page.fill("#smFreeContextInput", "Keep captions short and friendly.")
                page.click("#smInterpretTextBtn")
                page.wait_for_selector("#smApproveProposalsBtn", timeout=10000)
                cards_before_add = page.locator("#pfCardsGrid .pf-entry").count()
                with page.expect_response(
                    lambda r: "/api/v1/seller-memory" in r.url and r.request.method == "PUT",
                    timeout=10000,
                ) as add_put:
                    page.click("#smApproveProposalsBtn")
                assert add_put.value.status == 200, f"{uid}: add memory PUT failed: {add_put.value.status}"
                page.wait_for_function(
                    "(prev) => document.querySelectorAll('#pfCardsGrid .pf-entry').length > prev",
                    arg=cards_before_add,
                    timeout=10000,
                )
                assert len(profile_gets) == initial_profile_gets, (
                    f"{uid}: adding memory triggered extra GET /api/v1/profile"
                )

                # Verify unmapped accepted key lands in "Also on your profile" and proposed/dismissed are NEVER placed
                page.evaluate(
                    "(owner) => { window.dispatchEvent(new CustomEvent('muse:workspace-version', { detail: { owner, version: 999, memoryEntries: [{ id: 'obs-offer-' + owner, key: 'offer.entry', value: 'Updated Signature Offer for ' + owner, status: 'accepted' }, { id: 'new-unmapped-acc', key: 'custom.note', value: 'Studio open Saturdays', status: 'accepted' }, { id: 'new-proposed-skip', key: 'story.draft', value: 'Should not appear', status: 'proposed' }, { id: 'new-dismissed-skip', key: 'story.gone', value: 'Dismissed item', status: 'dismissed' }] } })); }",
                    uid,
                )
                page.wait_for_selector('#pfCardsGrid [data-card-id="also_on_profile"] [data-entry-id="new-unmapped-acc"]', timeout=5000)
                assert page.locator('#pfCardsGrid [data-entry-id="new-proposed-skip"]').count() == 0
                assert page.locator('#pfCardsGrid [data-entry-id="new-dismissed-skip"]').count() == 0
                assert len(profile_gets) == initial_profile_gets

                # Restore real page state cleanly before reverse-direction version check
                page.reload(wait_until="networkidle")
                page.wait_for_selector(f'[data-entry-id="obs-offer-{uid}"]', timeout=10000)

                # 3. Reverse direction: confirm remaining card -> save goal in "Your context", 0 409s
                page.locator(f'[data-entry-id="obs-offer-{uid}"] button[data-entry-action="accept"]').click()
                page.wait_for_selector("#pfProfileStatus:not([hidden])", timeout=10000)

                page.fill("#smCtxGoal", f"Steady inquiries for {uid}")
                with page.expect_response(
                    lambda r: "/api/v1/seller-memory" in r.url and r.request.method == "PUT",
                    timeout=10000,
                ) as put_resp:
                    page.click("#smSaveDefaultBtn")
                assert put_resp.value.status == 200, f"{uid}: expected 200 PUT, got {put_resp.value.status}"

                assert not bad_statuses, f"{uid} ({width}px): unexpected API errors: {bad_statuses}"
                assert not errors, f"{uid} ({width}px): browser errors: {errors}"
                ctx.close()
            browser.close()
        """
    )

    proc = subprocess.run(
        [pw_py, "-c", script, base_url, json.dumps(account_ids)],
        capture_output=True,
        text=True,
        check=False,
        timeout=90,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
