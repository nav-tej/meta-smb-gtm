# ruff: noqa: E501
"""Dec 7 PR 1 E2E tests: setup results hand off to the weekly loop and test metrics.

Covers all 4 own account types (products, services, both, books) at 375 and 1440 px
with RESEARCH_RUN_LIVE=true and Codex's durable ledger fixture (tests/setup_ledger_fixture.py):
1. Step 2 similar businesses show "Watch for changes (free)" checkboxes (verified checked,
   unverified unchecked with reason). Clicking Continue saves checked sites sequentially via
   PUT /api/v1/competitors/saved, skips unchecked ones, updates Home's "Changed" row
   ("N sites: not checked yet. Checking is free."), and surfaces server detail on a failed
   save while still keeping other checked sites.
2. Step 4 "Edit in Create" opens /today?from=setup&post=<id>, loading the setup post text
   and channel from the already-loaded workspace with ZERO extra GETs (missing post opens
   Create normally with no error); "Open Create" links to the first unposted post.
3. "I posted this" in /today marks the setup post posted via POST /api/v1/setup/posts/{id}/posted
   (never creating a zero-number outcome) and fires post_marked_posted with edited_share
   ("none" / "under_half" / "over_half") and zero draft text.
4. Home's "This week's plan" shows "Post 2 of 3 is ready" (linking to post 2) and Result row
   'You posted "<title>". Log how it did' linking to /progress?title=<title>, which prefills
   #pgFormTitle on /progress.
5. Both optional feedback questions under the first posts save to research.feedback via
   POST /api/v1/setup/feedback and fire setup_feedback with ONLY {profile_right, post_as_is};
   setup_completed fires with ONLY {minutes} in (under_5, under_10, under_20, over_20).
6. With RESEARCH_RUN_LIVE=false, POST /api/v1/setup/feedback answers 404.
7. Captures 375 and 1440 px screenshots in docs/launch/screenshots/setup-loop-dec07/.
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
from tests.setup_ledger_fixture import install_setup_ledger

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_ROOT = REPO_ROOT / "tests" / "fixtures" / "profile_sites"
SHOT_DIR = REPO_ROOT / "docs" / "launch" / "screenshots" / "setup-loop-dec07"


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


ACCOUNTS: dict[str, dict[str, Any]] = {
    "products": {
        "uid": "loop-owner-products",
        "email": "ceramics@oakclay.test",
        "business_name": "Oak & Clay Ceramics",
        "business_type": "products",
        "site_url": "https://oakclay.test",
        "fixture": "art_shop",
        "channel": "instagram",
        "edit_mode": "none",
        "expected_edit_share": "none",
        "include_bad_competitor": False,
        "offer_title": "Wheel-thrown stoneware mugs and tableware",
        "audience_name": "Home cooks buying handmade gifts",
        "similar": [
            {
                "id": "sim-prod-1",
                "name": "East Fork Pottery",
                "domain": "eastfork.test",
                "url": "https://eastfork.test",
                "why_similar": "Small-batch stoneware mugs sold direct to home cooks.",
                "verified": True,
            },
            {
                "id": "sim-prod-2",
                "name": "Heath Clay Studio",
                "domain": "heathclay.test",
                "url": "https://heathclay.test",
                "why_similar": "Handmade ceramic dinnerware sets with seasonal glazes.",
                "verified": True,
            },
            {
                "id": "sim-prod-3",
                "name": "Kiln & Table",
                "domain": "kilntable.test",
                "url": "https://kilntable.test",
                "why_similar": "Artisan pottery studio with gift bundles.",
                "verified": True,
            },
            {
                "id": "sim-prod-unverified",
                "name": "Hidden Glaze Workshop",
                "domain": "hiddenglaze.test",
                "url": "https://hiddenglaze.test",
                "why_similar": "Local ceramicist mentioned in a directory.",
                "verified": False,
            },
        ],
        "posts": [
            (
                "prod-post-1",
                "Speckled Latte Mug",
                "Fresh out of Friday's glaze kiln: 14 speckled stoneware mugs",
                "Each mug holds 12 oz, fits comfortably in two hands, and is dishwasher safe.",
                "Shop the small batch before Sunday night via the link in bio.",
            ),
            (
                "prod-post-2",
                "Dinnerware Starter Set",
                "Why our four-piece stoneware set replaces mismatched bowls",
                "Stackable plates and wide pasta bowls glazed in warm oat and river clay.",
                "Tap the link to see the two glaze colors in stock this week.",
            ),
            (
                "prod-post-3",
                "Gift Box Bundle",
                "Packing two espresso cups for a housewarming gift takes 60 seconds",
                "We wrap every order in recycled kraft honeycomb so it arrives ready to gift.",
                "Order by Wednesday for weekend delivery.",
            ),
        ],
    },
    "services": {
        "uid": "loop-owner-services",
        "email": "founder@nplusalpha.test",
        "business_name": "N+Alpha Advisory",
        "business_type": "services",
        "site_url": "https://nplusalpha.test",
        "fixture": "fractional_services",
        "channel": "linkedin",
        "edit_mode": "under_half",
        "expected_edit_share": "under_half",
        "include_bad_competitor": False,
        "offer_title": "Fractional GTM leadership for seed-stage software teams",
        "audience_name": "Seed-stage SaaS founders",
        "similar": [
            {
                "id": "sim-svc-1",
                "name": "Kalungi",
                "domain": "kalungi.test",
                "url": "https://kalungi.test",
                "why_similar": "Fractional B2B SaaS marketing agency.",
                "verified": True,
            },
            {
                "id": "sim-svc-2",
                "name": "ScalePath GTM",
                "domain": "scalepath.test",
                "url": "https://scalepath.test",
                "why_similar": "Part-time positioning sprints for technical founders.",
                "verified": True,
            },
            {
                "id": "sim-svc-3",
                "name": "LaunchGrid Advisory",
                "domain": "launchgrid.test",
                "url": "https://launchgrid.test",
                "why_similar": "Go-to-market consulting for early B2B teams.",
                "verified": True,
            },
            {
                "id": "sim-svc-unverified",
                "name": "Stealth GTM Guild",
                "domain": "stealthgtm.test",
                "url": "https://stealthgtm.test",
                "why_similar": "Boutique advisory with a blocked robots file.",
                "verified": False,
            },
        ],
        "posts": [
            (
                "svc-post-1",
                "Homepage Positioning Audit",
                "Why seed-stage positioning stalls after the first ten customers",
                "Most founders list features instead of naming the exact bottleneck buyers feel.",
                "Reply AUDIT if you want a 15-minute teardown of your homepage.",
            ),
            (
                "svc-post-2",
                "Positioning Sprint",
                "Three signs your homepage is written for investors, not buyers",
                "Check whether a first-time visitor can name your buyer in five seconds.",
                "Comment CHECKLIST for the one-page scorecard.",
            ),
            (
                "svc-post-3",
                "Fractional CMO",
                "What we changed first when a 12-person software team paused ads",
                "Before spending on ads, we tightened the landing page headline and demo flow.",
                "Message me if your landing page needs a quick look.",
            ),
        ],
    },
    "both": {
        "uid": "loop-owner-both",
        "email": "studio@harborprint.test",
        "business_name": "Harbor Print & Workshops",
        "business_type": "both",
        "site_url": "https://harborprint.test",
        "fixture": "art_shop",
        "channel": "instagram",
        "edit_mode": "over_half",
        "expected_edit_share": "over_half",
        "include_bad_competitor": False,
        "offer_title": "Fine-art archival prints and weekend linocut workshops",
        "audience_name": "Collectors and local weekend makers",
        "similar": [
            {
                "id": "sim-both-1",
                "name": "Pine Block Press",
                "domain": "pineblock.test",
                "url": "https://pineblock.test",
                "why_similar": "Sells numbered prints and Saturday carving classes.",
                "verified": True,
            },
            {
                "id": "sim-both-2",
                "name": "Saltwater Ink Studio",
                "domain": "saltwaterink.test",
                "url": "https://saltwaterink.test",
                "why_similar": "Coastal printmaker offering editions and studio sessions.",
                "verified": True,
            },
            {
                "id": "sim-both-3",
                "name": "Cedar Press Collective",
                "domain": "cedarpress.test",
                "url": "https://cedarpress.test",
                "why_similar": "Print shop and community workshop space.",
                "verified": True,
            },
            {
                "id": "sim-both-unverified",
                "name": "Quiet Ink Loft",
                "domain": "quietink.test",
                "url": "https://quietink.test",
                "why_similar": "Small studio listed in a neighborhood guide.",
                "verified": False,
            },
        ],
        "posts": [
            (
                "both-post-1",
                "Saturday Linocut Workshop",
                "Four seats left for Saturday's two-hour linocut print workshop",
                "You carve your own block, pull five archival prints, and take home the tools.",
                "Reserve a bench spot through the workshop link today.",
            ),
            (
                "both-post-2",
                "Harbor Fog Print Edition",
                "Pulling edition number 12 of Harbor Fog on cotton rag paper",
                "Hand-inked in Prussian blue and signed in pencil before drying overnight.",
                "See available framed and unframed sizes in the shop.",
            ),
            (
                "both-post-3",
                "Private Studio Night",
                "Bring four friends for a private printmaking evening next month",
                "We provide blocks, inks, cotton paper, and step-by-step guidance.",
                "Send a message with your preferred Friday evening.",
            ),
        ],
    },
    "books": {
        "uid": "loop-owner-books",
        "email": "author@pinepress.test",
        "business_name": "Pine Press Books",
        "business_type": "books",
        "site_url": "https://pinepress.test",
        "fixture": "author",
        "channel": "email",
        "post_format": "newsletter",
        "edit_mode": "under_half",
        "expected_edit_share": "under_half",
        "include_bad_competitor": True,
        "offer_title": "Historical mystery novels set in the Pacific Northwest",
        "audience_name": "Readers of atmospheric coastal mysteries",
        "similar": [
            {
                "id": "sim-book-1",
                "name": "Tidewater Press",
                "domain": "tidewaterpress.test",
                "url": "https://tidewaterpress.test",
                "why_similar": "Independent publisher of coastal historical mysteries.",
                "verified": True,
            },
            {
                "id": "sim-book-2",
                "name": "Fogline Mysteries",
                "domain": "fogline.test",
                "url": "https://fogline.test",
                "why_similar": "Author site selling signed hardcovers and reader editions.",
                "verified": True,
            },
            {
                "id": "sim-book-bad-social",
                "name": "Social Only Rival",
                "domain": "instagram.com",
                "url": "https://instagram.com/social-only-rival",
                "why_similar": "Triggers real 422 social-link refusal on PUT /competitors/saved.",
                "verified": True,
            },
            {
                "id": "sim-book-unverified",
                "name": "Archive Bookhouse",
                "domain": "archivebookhouse.test",
                "url": "https://archivebookhouse.test",
                "why_similar": "Small bookshop site that timed out during check.",
                "verified": False,
            },
        ],
        "posts": [
            (
                "book-post-1",
                "The Cedar Lighthouse Mystery",
                "Chapter one opens in a 1924 storm off the Oregon coast",
                "A missing harbor ledger pulls a retired mapmaker back into a quiet town.",
                "Read the free first chapter on the website and grab a signed paperback.",
            ),
            (
                "book-post-2",
                "Signed Reader Edition",
                "Signing twenty clothbound copies of The Cedar Lighthouse tonight",
                "Each book includes a folded coastal map bookmark tucked inside the cover.",
                "Order directly from the author shop while this printing lasts.",
            ),
            (
                "book-post-3",
                "Book Club Discussion Guide",
                "Running a mystery book club this month? Here is our free question pack",
                "Ten spoiler-safe questions plus historical notes from the lighthouse archives.",
                "Download the PDF from the Books page for free.",
            ),
        ],
    },
}


def _market_result_for(cfg: dict[str, Any]) -> MarketResearchResult:
    site = cfg["site_url"]
    return MarketResearchResult(
        offer=VerifiedOfferCard(
            title=cfg["offer_title"],
            bullets=[
                VerifiedOfferBullet(text=cfg["offer_title"], source_url=site),
            ],
        ),
        buyer_searches=[
            BuyerSearchPhrase(
                phrase=f"{cfg['business_type']} near me",
                why="Direct buyer intent matching the main offer.",
            )
        ],
        similar_businesses=[VerifiedSimilarBusiness(**s) for s in cfg["similar"]],
        presets=ResearchPresets(
            business_type=VerifiedPreset(
                value=cfg["business_type"],
                reason="Matched from your homepage copy.",
                source_url=site,
            ),
            goal=VerifiedPreset(
                value="sales" if cfg["business_type"] in ("products", "books") else "leads",
                reason="Matched from your main button.",
                source_url=site,
            ),
        ),
        audiences=[
            VerifiedAudienceCard(
                id=f"aud-{cfg['business_type']}-1",
                name=cfg["audience_name"],
                what_to_make="Short behind-the-scenes posts with one clear next step",
                why_they_buy="Looking for trustworthy, real craft and clear proof.",
                fit_signs=["Searches directly for this category"],
                where_they_are="Instagram and direct search",
                example_types=[cfg["audience_name"]],
                source_url=site,
            ),
        ],
        cards=[
            SellerMemoryEntry(
                # The id build_market_profile_entries always gives the offer card; Continue on
                # step 2 accepts it by this id.
                id="setup-run-offer-summary",
                key="offer.summary",
                label="What you offer",
                value=cfg["offer_title"],
                title=cfg["offer_title"],
                kind="observation",
                source="setup_run",
                source_url=site,
                status="proposed",
                confidence="observed",
            )
        ],
        log=["Checked your saved profile.", "Found similar businesses and buyers."],
        cost_usd=0.018,
        model_id="internal-test-model",
    )


def _posts_result_for(cfg: dict[str, Any]) -> FirstPostsResult:
    aud_id = f"aud-{cfg['business_type']}-1"
    cell_id, structure_id, angle = {
        "instagram": ("instagram.feed.sales", "scene-detail-cta", "scene_or_use"),
        "linkedin": ("linkedin.post.leads", "myth-reality", "belief_vs_reality"),
        "email": ("email.newsletter.readers", "note-excerpt-link", "excerpt"),
    }[cfg["channel"]]
    drafts = [
        VerifiedPostDraft(
            id=pid,
            variant_index=idx + 1,
            structure_id=structure_id,
            lineage_tag={"cell_id": cell_id, "variant_id": structure_id},
            angle=angle,
            hook_source="suggestion",
            structure_name=f"Angle {idx + 1}",
            format=cfg.get("post_format", "text_post"),
            channel=cfg["channel"],
            audience_id=aud_id,
            audience_name=cfg["audience_name"],
            offer_ref=offer_ref,
            hook=hook,
            caption=caption,
            cta=cta,
            why_this_post="Matches what buyers look for first.",
        )
        for idx, (pid, offer_ref, hook, caption, cta) in enumerate(cfg["posts"])
    ]
    return FirstPostsResult(
        drafts=drafts,
        cards=[],
        log=["Drafted your first 3 posts."],
        playbook_cell_id=f"pb-{cfg['business_type']}",
        audience_id=aud_id,
        audience_name=cfg["audience_name"],
        channel=cfg["channel"],
        cost_usd=0.015,
        model_id="internal-test-model",
    )


# ---------------------------------------------------------------------------
# Unit / API Test: POST /api/v1/setup/feedback 404 when RESEARCH_RUN_LIVE=false
# ---------------------------------------------------------------------------


def test_setup_feedback_flag_off_404_and_flag_on_saves(monkeypatch: pytest.MonkeyPatch) -> None:
    """POST /api/v1/setup/feedback returns 404 with RESEARCH_RUN_LIVE off and saves when on."""
    uid = "fb-owner-1"
    session = AccountSession(
        user_id=uid,
        email="fb@example.test",
        email_verified=True,
        access_token="tok",
        session_id=None,
    )
    store: dict[str, Any] = {
        "owner_id": uid,
        "version": 3,
        "document": {
            "onboarding": {"business_name": "Test Studio", "business_type": "products"},
            "preferences": {"profile_meta": {"research": {"first_posts": []}}},
        },
    }

    async def fake_resolve(_req: Any, _res: Any = None, require_verified: bool = False):
        return session

    async def fake_load(_acc: AccountSession) -> dict[str, Any]:
        return deepcopy(store)

    async def fake_save(
        acc: AccountSession, doc: dict[str, Any], expected_version=None, expected_owner=None
    ) -> dict[str, Any]:
        if expected_owner and expected_owner != acc.user_id:
            raise HTTPException(409, "Workspace owner mismatch")
        if expected_version is not None and int(expected_version) != int(store["version"]):
            raise HTTPException(409, "Workspace version conflict")
        store["document"] = deepcopy(doc)
        store["version"] = int(store["version"]) + 1
        return deepcopy(store)

    for mod_name in (
        "src.api.setup_steps",
        "src.api.seller_memory",
        "src.api.profile",
        "src.services.accounts",
    ):
        mod = importlib.import_module(mod_name)
        if hasattr(mod, "resolve_account"):
            monkeypatch.setattr(mod, "resolve_account", fake_resolve)
        if hasattr(mod, "load_workspace"):
            monkeypatch.setattr(mod, "load_workspace", fake_load)
        if hasattr(mod, "save_workspace"):
            monkeypatch.setattr(mod, "save_workspace", fake_save)

    client = TestClient(app)
    headers = {"X-Muse-Owner": uid, "Origin": "http://testserver"}

    # Flag OFF -> 404
    monkeypatch.setenv("RESEARCH_RUN_LIVE", "false")
    get_settings.cache_clear()
    resp_off = client.post(
        "/api/v1/setup/feedback",
        headers=headers,
        json={
            "profile_right": "yes",
            "post_as_is": "with_edits",
            "expected_owner": uid,
            "expected_version": 3,
        },
    )
    assert resp_off.status_code == 404, resp_off.text

    # Flag ON -> 200 and persists research.feedback + started_at
    monkeypatch.setenv("RESEARCH_RUN_LIVE", "true")
    get_settings.cache_clear()
    resp_on = client.post(
        "/api/v1/setup/feedback",
        headers=headers,
        json={
            "profile_right": "mostly",
            "post_as_is": "with_edits",
            "started_at": "2026-12-07T12:00:00Z",
            "expected_owner": uid,
            "expected_version": 3,
        },
    )
    assert resp_on.status_code == 200, resp_on.text
    body = resp_on.json()
    assert body["version"] == 4
    assert body["feedback"]["profile_right"] == "mostly"
    assert body["feedback"]["post_as_is"] == "with_edits"
    assert body["feedback"]["answered_at"]
    saved_res = store["document"]["preferences"]["profile_meta"]["research"]
    assert saved_res["feedback"]["profile_right"] == "mostly"
    assert saved_res["feedback"]["post_as_is"] == "with_edits"
    assert saved_res["started_at"] == "2026-12-07T12:00:00Z"


# ---------------------------------------------------------------------------
# Full E2E Test: 4 own accounts, 375 & 1440 px, ledger fixture, screenshots
# ---------------------------------------------------------------------------


@pytest.fixture
def setup_loop_server(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Local 127.0.0.1 server with 4 own accounts + Codex's durable setup ledger fixture."""
    install_setup_ledger(monkeypatch)
    monkeypatch.setenv("RESEARCH_RUN_LIVE", "true")
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("META_MODEL_API_KEY", "")
    monkeypatch.setenv("DEMO_KEY", "")
    get_settings.cache_clear()

    stores: dict[str, dict[str, Any]] = {}
    sessions_by_uid: dict[str, AccountSession] = {}
    cfg_by_uid: dict[str, dict[str, Any]] = {}

    for cfg in ACCOUNTS.values():
        uid = cfg["uid"]
        cfg_by_uid[uid] = cfg
        sessions_by_uid[uid] = AccountSession(
            user_id=uid,
            email=cfg["email"],
            email_verified=True,
            access_token=f"tok-{uid}",
            session_id=None,
        )
        stores[uid] = {
            "owner_id": uid,
            "version": 1,
            "document": {
                "onboarding": {
                    "business_name": cfg["business_name"],
                    "business_type": cfg["business_type"],
                    "creator_kind": cfg["business_type"],
                    "shop_urls": [cfg["site_url"]],
                },
                "preferences": {"memory_entries": []},
                "voice_profile": {},
            },
        }

    async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = False):
        cookie_uid = request.cookies.get("muse_e2e_user")
        if cookie_uid and cookie_uid in sessions_by_uid:
            return sessions_by_uid[cookie_uid]
        if require_verified:
            raise HTTPException(401, "Sign in required")
        return None

    async def fake_load(acc: AccountSession) -> dict[str, Any]:
        return deepcopy(stores[acc.user_id])

    async def fake_save(
        acc: AccountSession, doc: dict[str, Any], expected_version=None, expected_owner=None
    ) -> dict[str, Any]:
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

    host_to_fixture: dict[str, Path] = {}
    for cfg in ACCOUNTS.values():
        host = cfg["site_url"].replace("https://", "").rstrip("/")
        host_to_fixture[host] = FIXTURES_ROOT / cfg["fixture"]
    host_to_fixture["example-guest.test"] = FIXTURES_ROOT / "art_shop"

    import re

    def fake_transport(request: httpx.Request) -> httpx.Response:
        host = request.url.host or ""
        fdir = host_to_fixture.get(host, FIXTURES_ROOT / "art_shop")
        path = (request.url.path or "/").rstrip("/") or "/"
        if path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n", request=request)
        if path == "/sitemap.xml":
            sm_file = fdir / "sitemap.xml"
            if sm_file.exists():
                sm_text = re.sub(
                    r"https://[^/<]+",
                    f"https://{host}",
                    sm_file.read_text(encoding="utf-8"),
                )
            else:
                sm_text = (
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    f"<url><loc>https://{host}/</loc></url>"
                    "</urlset>"
                )
            return httpx.Response(
                200,
                text=sm_text,
                headers={"content-type": "application/xml"},
                request=request,
            )
        rel = path.lstrip("/")
        candidates = (
            [fdir / "index.html"]
            if not rel
            else [fdir / f"{rel}.html", fdir / rel / "index.html", fdir / rel]
        )
        for cand in candidates:
            if cand.is_file():
                return httpx.Response(
                    200,
                    text=cand.read_text(encoding="utf-8"),
                    headers={"content-type": "text/html"},
                    request=request,
                )
        return httpx.Response(404, text="Not found", request=request)

    async def _public_resolver(_host: str) -> list[str]:
        return ["93.184.216.34"]

    real_scan = _sp.scan_site_for_profile

    async def fake_scan(url: str, **kwargs: Any) -> Any:
        async with httpx.AsyncClient(transport=httpx.MockTransport(fake_transport)) as client:
            return await real_scan(
                url,
                http_client=client,
                resolver=_public_resolver,
                rate_limiter=HostRateLimiter(min_interval_seconds=0.0),
                **kwargs,
            )

    async def fake_run_market_research(
        entries: list[Any],
        *,
        website_url: str,
        business_name: str,
        research_meta: dict[str, Any],
        rerun: bool = False,
        user_id: str | None = None,
        admit_scan_batch: Any = None,
    ) -> MarketResearchResult:
        blob = (website_url + " " + business_name).lower()
        for cfg in ACCOUNTS.values():
            host = cfg["site_url"].replace("https://", "")
            if host in blob or cfg["business_name"].lower() in blob:
                return _market_result_for(cfg)
        return _market_result_for(ACCOUNTS["products"])

    async def fake_run_first_posts(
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
        blob = (
            str(business_name or "") + " " + str(creator_kind or "") + " " + str(audience_id or "")
        ).lower()
        for cfg in ACCOUNTS.values():
            if (
                cfg["business_name"].lower() in blob
                or f"aud-{cfg['business_type']}-1" in blob
                or cfg["business_type"] == (creator_kind or "").lower()
            ):
                return _posts_result_for(cfg)
        return _posts_result_for(ACCOUNTS["products"])

    async def fake_open_op(*_args: Any, **_kwargs: Any) -> str:
        return "op-setup-loop-1"

    async def fake_finish_op(*_args: Any, **_kwargs: Any) -> None:
        return None

    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    get_settings.cache_clear()

    fakes = {
        "resolve_account": fake_resolve,
        "load_workspace": fake_load,
        "save_workspace": fake_save,
        "snapshot": fake_snapshot,
    }
    for mod_name in (
        "src.api.accounts",
        "src.api.ad_accounts",
        "src.api.billing",
        "src.api.content_plan",
        "src.api.daily_brief",
        "src.api.demo",
        "src.api.digest_email",
        "src.api.directives",
        "src.api.intel",
        "src.api.media",
        "src.api.onboarding",
        "src.api.outcomes",
        "src.api.preferences",
        "src.api.profile",
        "src.api.seller_memory",
        "src.api.setup_steps",
        "src.api.voice",
        "src.services.accounts",
        "src.services.daily_brief",
        "src.services.digest_preview",
        "src.services.outcomes",
        "src.services.watchlist_store",
    ):
        mod = importlib.import_module(mod_name)
        for attr, fn in fakes.items():
            if hasattr(mod, attr):
                monkeypatch.setattr(mod, attr, fn)

    monkeypatch.setattr("src.api.profile.scan_site_for_profile", fake_scan)
    monkeypatch.setattr("src.api.setup_steps.run_market_research", fake_run_market_research)
    monkeypatch.setattr("src.api.setup_steps.run_first_posts", fake_run_first_posts)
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
    yield f"http://127.0.0.1:{port}", stores
    server.should_exit = True
    thread.join(timeout=5)


def test_setup_loop_four_accounts_and_screenshots_e2e(setup_loop_server: Any) -> None:
    """Full setup -> watchlist -> Create -> posted -> Home -> Progress -> feedback loop across 4 accounts at 375 and 1440 px."""
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    base_url, stores = setup_loop_server
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    accounts_json = json.dumps(ACCOUNTS)

    script = textwrap.dedent(
        f"""
        import json
        from playwright.sync_api import sync_playwright

        BASE = {base_url!r}
        SHOT_DIR = {str(SHOT_DIR)!r}
        ACCOUNTS = json.loads({accounts_json!r})

        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                # 1. Guest hero screenshots (before & after scan) at 375 and 1440 px
                for width, height in ((375, 812), (1440, 900)):
                    ctx = browser.new_context(viewport={{"width": width, "height": height}})
                    page = ctx.new_page()
                    page.goto(BASE + "/", wait_until="networkidle", timeout=20000)
                    page.wait_for_selector("#demoRunBtn", state="visible", timeout=10000)
                    page.screenshot(path=f"{{SHOT_DIR}}/hero-before-{{width}}.png")
                    page.fill("#demoShopUrlInput", "https://example-guest.test")
                    page.click("#demoRunBtn")
                    page.wait_for_selector("#demoStep1Result .demo-type-chip", state="visible", timeout=15000)
                    page.locator("#demoStep1Result").scroll_into_view_if_needed()
                    page.wait_for_timeout(150)
                    page.screenshot(path=f"{{SHOT_DIR}}/hero-after-{{width}}.png")
                    ctx.close()

                # 2. All 4 own accounts through the complete setup -> weekly loop
                #    Run products & books at 1440 + 375 (capturing screenshots on products),
                #    services at 375, both at 1440, so all 4 accounts and both widths are tested.
                run_matrix = [
                    ("products", 1440, 900, True),
                    ("services", 375, 812, False),
                    ("both", 1440, 900, False),
                    ("books", 375, 812, False),
                ]

                for key, width, height, take_shots in run_matrix:
                    cfg = ACCOUNTS[key]
                    uid = cfg["uid"]
                    ctx = browser.new_context(viewport={{"width": width, "height": height}})
                    ctx.add_cookies([{{
                        "name": "muse_e2e_user",
                        "value": uid,
                        "url": BASE,
                    }}])
                    page = ctx.new_page()
                    page.add_init_script(
                        "window.__ev = [];"
                        "window.museTrack = (n, p) => {{ window.__ev.push({{name: n, props: p || {{}}}}); }};"
                    )
                    errors = []
                    bad_statuses = []
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.on("response", lambda r: bad_statuses.append((r.url, r.status)) if (r.status >= 500 or r.status in (401, 409)) else None)

                    # Step 1: /welcome scan -> Step 2 (similar businesses)
                    page.goto(BASE + "/welcome", wait_until="networkidle", timeout=20000)
                    page.wait_for_selector("#wkWorkLink", state="visible", timeout=10000)
                    page.fill("#wkWorkLink", cfg["site_url"])
                    page.click("#wkReadPagesBtn")
                    page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
                    page.click("#wkStartMarketBtn")
                    page.wait_for_selector("#wkScreenMarket:not([hidden])", timeout=15000)
                    page.wait_for_selector("[data-watch-similar]", timeout=15000)

                    # Check watch checkboxes: verified start checked, unverified start unchecked + reason
                    boxes = page.evaluate(
                        "Array.from(document.querySelectorAll('[data-watch-similar]')).map(el => ({{id: el.dataset.watchSimilar, checked: el.checked}}))"
                    )
                    assert len(boxes) == 4, (key, boxes)
                    by_id = {{b["id"]: b["checked"] for b in boxes}}
                    for sim in cfg["similar"]:
                        assert by_id[sim["id"]] is sim["verified"], (key, sim["id"], by_id)
                    unverified_note = page.locator(".wk-watch-unverified").inner_text()
                    assert "starts unchecked" in unverified_note.lower(), (key, unverified_note)

                    if take_shots:
                        page.locator("#wkSimilarGrid").scroll_into_view_if_needed()
                        page.wait_for_timeout(150)
                        page.screenshot(path=f"{{SHOT_DIR}}/step2-watch-1440.png")
                        page.set_viewport_size({{"width": 375, "height": 812}})
                        page.locator("#wkSimilarGrid").scroll_into_view_if_needed()
                        page.wait_for_timeout(150)
                        sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
                        assert sw <= iw + 1, f"step2 overflow at 375: {{sw}} > {{iw}}"
                        page.screenshot(path=f"{{SHOT_DIR}}/step2-watch-375.png")
                        page.set_viewport_size({{"width": width, "height": height}})
                        page.wait_for_timeout(100)

                    # Uncheck the 3rd verified site on normal accounts (leave bad social checked on books)
                    if not cfg["include_bad_competitor"]:
                        third_id = cfg["similar"][2]["id"]
                        page.locator(f'input[data-watch-similar="{{third_id}}"]').uncheck()
                    else:
                        # On books, unverified is unchecked; the 3rd site is the social URL that fails with 422
                        pass

                    # Click Continue -> saves checked sites sequentially via PUT /api/v1/competitors/saved
                    put_calls = []
                    page.on(
                        "response",
                        lambda r: put_calls.append((r.url, r.status))
                        if r.request.method == "PUT" and "/api/v1/competitors/saved" in r.url
                        else None,
                    )
                    page.click("#wkToAudiencesBtn")

                    if cfg["include_bad_competitor"]:
                        page.wait_for_selector("#wkMarketError:not([hidden])", timeout=15000)
                        assert len(put_calls) == 3, (key, put_calls)
                        statuses = [s for _, s in put_calls]
                        assert statuses.count(200) == 2 and statuses.count(422) == 1, (key, put_calls)
                        err_text = page.locator("#wkMarketError").inner_text()
                        assert "website" in err_text.lower() or "social" in err_text.lower(), (key, err_text)
                        # Uncheck the failing social-link site and continue; already-saved sites are kept
                        bad_id = cfg["similar"][2]["id"]
                        page.locator(f'input[data-watch-similar="{{bad_id}}"]').uncheck()
                        page.click("#wkToAudiencesBtn")
                        page.wait_for_selector("#wkScreenAudiences:not([hidden])", timeout=15000)
                        assert len(put_calls) == 3, (key, put_calls)
                    else:
                        page.wait_for_selector("#wkScreenAudiences:not([hidden])", timeout=15000)
                        assert len(put_calls) == 2, (key, put_calls)
                        assert all(s == 200 for _, s in put_calls), (key, put_calls)

                    # Step 3 -> Step 4 (first posts)
                    page.click("#wkStartPostsBtn")
                    page.wait_for_selector("#wkScreenPosts:not([hidden])", timeout=15000)
                    page.wait_for_selector("#wkPostsList .wk-post-card", timeout=15000)

                    # Verify setup_completed event fired with ONLY {{minutes}} bucket
                    events_step4 = page.evaluate("window.__ev")
                    completed_evs = [e for e in events_step4 if e["name"] == "setup_completed"]
                    assert len(completed_evs) >= 1, (key, events_step4)
                    c_props = completed_evs[-1]["props"]
                    assert set(c_props.keys()) == {{"minutes"}}, (key, c_props)
                    assert c_props["minutes"] in ("under_5", "under_10", "under_20", "over_20"), (key, c_props)

                    # Verify "Open Create" links to first unposted post and each card has "Edit in Create"
                    first_post_id = cfg["posts"][0][0]
                    open_create_href = page.locator("#wkPostsOpenCreateBtn").get_attribute("href") or ""
                    assert f"from=setup&post={{first_post_id}}" in open_create_href, (key, open_create_href)
                    edit_links = page.locator('#wkPostsList a:has-text("Edit in Create")').evaluate_all(
                        "els => els.map(e => e.getAttribute('href') || '')"
                    )
                    assert len(edit_links) == 3, (key, edit_links)
                    for idx, (pid, *_rest) in enumerate(cfg["posts"]):
                        assert f"from=setup&post={{pid}}" in edit_links[idx], (key, edit_links)

                    # Answer both optional feedback questions under the first posts
                    page.wait_for_selector("#wkPostsFeedbackCard:not([hidden])", timeout=10000)
                    page.click('#wkPostsFeedbackCard button[data-feedback-question="profile_right"][data-feedback-value="yes"]')
                    page.wait_for_function(
                        "() => window.__ev.filter(e => e.name === 'setup_feedback').length >= 1",
                        timeout=10000,
                    )
                    page.click('#wkPostsFeedbackCard button[data-feedback-question="post_as_is"][data-feedback-value="with_edits"]')
                    page.wait_for_function(
                        "() => window.__ev.filter(e => e.name === 'setup_feedback').length >= 2",
                        timeout=10000,
                    )

                    events_fb = page.evaluate("window.__ev")
                    fb_evs = [e for e in events_fb if e["name"] == "setup_feedback"]
                    assert len(fb_evs) >= 2, (key, fb_evs)
                    last_fb = fb_evs[-1]["props"]
                    assert set(last_fb.keys()) == {{"profile_right", "post_as_is"}}, (key, last_fb)
                    assert last_fb["profile_right"] == "yes", (key, last_fb)
                    assert last_fb["post_as_is"] == "with_edits", (key, last_fb)

                    # Click "Edit in Create" on Post 1 -> /today?from=setup&post=<post1_id>
                    today_gets = []
                    page.on(
                        "request",
                        lambda req: today_gets.append(req.url)
                        if req.method == "GET" and "/api/v1/" in req.url
                        else None,
                    )
                    today_gets.clear()
                    page.locator('#wkPostsList a:has-text("Edit in Create")').first.click()
                    page.wait_for_url(f"**/today?from=setup&post={{first_post_id}}**", timeout=15000)
                    page.wait_for_selector("#postCaption", state="visible", timeout=10000)
                    # Wait until #postHook and #postCaption populate from Post 1
                    hook_1 = cfg["posts"][0][2]
                    caption_1 = cfg["posts"][0][3]
                    page.wait_for_function(
                        "(c) => (document.getElementById('postCaption')?.value || '').includes(c)",
                        arg=caption_1,
                        timeout=10000,
                    )
                    loaded_hook = page.locator("#postHook").input_value()
                    loaded_caption = page.locator("#postCaption").input_value()
                    assert hook_1 in loaded_hook, (key, loaded_hook)
                    assert caption_1 in loaded_caption, (key, loaded_caption)
                    # Dec 8: Create opens on the setup post's channel (LinkedIn for services,
                    # Newsletter/email for books).
                    pressed = page.locator('[data-channel][aria-pressed="true"]')
                    assert pressed.count() == 1, (key, pressed.count())
                    assert pressed.get_attribute("data-channel") == cfg["channel"], (
                        key,
                        pressed.get_attribute("data-channel"),
                    )
                    if cfg["channel"] == "email":
                        assert page.input_value("#format") == "text", (
                            key,
                            page.input_value("#format"),
                        )
                        assert "email text" in page.locator("#channelTip").inner_text().lower()

                    # ZERO extra GETs (no /api/v1/profile or /api/v1/setup/* GETs on /today)
                    extra_gets = [u for u in today_gets if "/api/v1/profile" in u or "/api/v1/setup" in u]
                    assert not extra_gets, (key, extra_gets, today_gets)

                    if take_shots:
                        page.screenshot(path=f"{{SHOT_DIR}}/today-from-setup-1440.png")
                        page.set_viewport_size({{"width": 375, "height": 812}})
                        page.wait_for_timeout(150)
                        sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
                        assert sw <= iw + 1, f"today overflow at 375: {{sw}} > {{iw}}"
                        page.screenshot(path=f"{{SHOT_DIR}}/today-from-setup-375.png")
                        page.set_viewport_size({{"width": width, "height": height}})
                        page.wait_for_timeout(100)

                    # Edit caption per account edit_mode and click "I posted this"
                    sentinel_secret = f"SECRET_DRAFT_SENTINEL_{{key}}"
                    if cfg["edit_mode"] == "under_half":
                        page.fill("#postCaption", loaded_caption + f" Quick note {{sentinel_secret}}.")
                    elif cfg["edit_mode"] == "over_half":
                        page.fill("#postHook", f"Fresh brand new headline {{sentinel_secret}}")
                        page.fill(
                            "#postCaption",
                            f"Completely rewritten brand new text about our weekend workshop {{sentinel_secret}} with zero shared phrasing.",
                        )

                    posted_api_calls = []
                    page.on(
                        "response",
                        lambda r: posted_api_calls.append((r.url, r.status))
                        if f"/api/v1/setup/posts/{{first_post_id}}/posted" in r.url
                        else None,
                    )
                    page.check("#reviewed")
                    page.click("#markPosted")
                    page.wait_for_function(
                        "() => window.__ev.some(e => e.name === 'post_marked_posted')",
                        timeout=10000,
                    )
                    page.wait_for_timeout(300)
                    assert any(s == 200 for _, s in posted_api_calls), (key, posted_api_calls)

                    today_evs = page.evaluate("window.__ev")
                    pmp = [e for e in today_evs if e["name"] == "post_marked_posted"]
                    assert len(pmp) == 1, (key, pmp)
                    pmp_props = pmp[0]["props"]
                    assert pmp_props.get("edited_share") == cfg["expected_edit_share"], (key, pmp_props)
                    assert pmp_props["hook_source"] == "suggestion"
                    assert (pmp_props["cell_id"], pmp_props["structure_id"], pmp_props["angle"]) == {{
                        "instagram": ("instagram.feed.sales", "scene-detail-cta", "scene_or_use"),
                        "linkedin": ("linkedin.post.leads", "myth-reality", "belief_vs_reality"),
                        "email": ("email.newsletter.readers", "note-excerpt-link", "excerpt"),
                    }}[cfg["channel"]]
                    # Never leak draft text in event payload!
                    props_blob = json.dumps(pmp_props)
                    assert sentinel_secret not in props_blob, (key, props_blob)
                    assert hook_1 not in props_blob, (key, props_blob)
                    assert set(pmp_props.keys()) <= {{
                        "page", "workspace", "platform", "from_move", "edited_share",
                        "angle", "hook_source", "cell_id", "structure_id",
                    }}, (key, pmp_props)

                    # Verify missing setup post opens /today normally with no error
                    page.goto(BASE + "/today?from=setup&post=does-not-exist-999", wait_until="networkidle", timeout=20000)
                    page.wait_for_selector("#postCaption", state="visible", timeout=10000)

                    # Home ("This week's plan"): Changed row, Post 2 of 3 is ready, Result row -> /progress?title=
                    page.goto(BASE + "/", wait_until="networkidle", timeout=20000)
                    page.wait_for_selector('#firstMoveCard:not([hidden])', timeout=15000)
                    plan_text = page.locator("#firstMoveCard").inner_text()
                    assert "2 sites: not checked yet." in plan_text, (key, plan_text)
                    assert "Checking is free." in plan_text, (key, plan_text)
                    assert "Add a competitor" not in plan_text, (key, plan_text)
                    assert "Post 2 of 3 is ready" in plan_text, (key, plan_text)
                    post2_id = cfg["posts"][1][0]
                    post_btn_href = page.locator("#thisWeekPostBtn").get_attribute("href") or ""
                    assert f"from=setup&post={{post2_id}}" in post_btn_href, (key, post_btn_href)

                    expected_title = cfg["posts"][0][1]
                    assert f'You posted "{{expected_title}}". Log how it did' in plan_text, (key, plan_text)

                    if take_shots:
                        page.screenshot(path=f"{{SHOT_DIR}}/home-plan-after-setup-1440.png")
                        page.set_viewport_size({{"width": 375, "height": 812}})
                        page.wait_for_timeout(150)
                        sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
                        assert sw <= iw + 1, f"home overflow at 375: {{sw}} > {{iw}}"
                        page.screenshot(path=f"{{SHOT_DIR}}/home-plan-after-setup-375.png")
                        page.set_viewport_size({{"width": width, "height": height}})
                        page.wait_for_timeout(100)

                    # Click "Log how it did" -> /progress?title=<title> prefills #pgFormTitle
                    page.locator('#firstMoveCard a:has-text("Log how it did")').click()
                    page.wait_for_url("**/progress?title=**", timeout=15000)
                    # ...naming the posted setup post, so the result links to it (Dec 9).
                    assert "post=" in page.url, (key, page.url)
                    page.wait_for_selector("#pgFormTitle", state="visible", timeout=10000)
                    prefilled = page.locator("#pgFormTitle").input_value()
                    assert prefilled == expected_title, (key, prefilled, expected_title)
                    # ...and the post's channel (Create ids; Instagram posts are feed posts).
                    log_channel = page.locator("#pgFormChannel").input_value()
                    want_channel = {{"instagram": "instagram_feed"}}.get(
                        cfg["channel"], cfg["channel"]
                    )
                    assert log_channel == want_channel, (key, log_channel, want_channel)

                    sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
                    assert sw <= iw + 1, f"progress overflow at {{width}}: {{sw}} > {{iw}}"
                    assert not errors, (key, errors)
                    assert not bad_statuses, (key, bad_statuses)
                    ctx.close()
            finally:
                browser.close()
        print("SETUP_LOOP_E2E_OK")
        """
    )

    proc = subprocess.run(
        [python_bin, "-c", script],
        capture_output=True,
        text=True,
        timeout=240,
        check=False,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "SETUP_LOOP_E2E_OK" in proc.stdout

    # Verify durable workspace state across all 4 own accounts
    for key, cfg in ACCOUNTS.items():
        doc = stores[cfg["uid"]]["document"]
        comps = doc.get("onboarding", {}).get("competitors") or []
        saved_urls = {c.get("url") for c in comps}
        expected_saved = {cfg["similar"][0]["url"], cfg["similar"][1]["url"]}
        excluded = {cfg["similar"][2]["url"], cfg["similar"][3]["url"]}
        assert saved_urls == expected_saved, (key, saved_urls, expected_saved)
        assert not (saved_urls & excluded), (key, saved_urls, excluded)

        # Post 1 is marked posted; zero-number outcome was NEVER created
        research = doc["preferences"]["profile_meta"]["research"]
        posts = research["first_posts"]
        assert posts[0]["posted"] is True, (key, posts[0])
        assert posts[1].get("posted") is not True, (key, posts[1])
        assert not doc.get("outcomes"), (key, doc.get("outcomes"))

        # Dec 8: Continue on step 2 keeps the offer summary the seller didn't fix or drop.
        offer_cards = [
            e
            for e in doc["preferences"]["memory_entries"]
            if e.get("id") == "setup-run-offer-summary"
        ]
        assert [e["status"] for e in offer_cards] == ["accepted"], (key, offer_cards)

        # Dec 8: the first posts' channel becomes the seller's channel (Home's move followed
        # Instagram for a LinkedIn consultant when nothing was saved).
        assert doc["preferences"]["access"]["channels"] == [cfg["channel"]], (
            key,
            doc["preferences"].get("access"),
        )

        # Feedback saved cleanly
        fb = research["feedback"]
        assert fb["profile_right"] == "yes", (key, fb)
        assert fb["post_as_is"] == "with_edits", (key, fb)
        assert fb.get("answered_at"), (key, fb)

    # Verify all 10 screenshots exist and are non-empty
    for name in (
        "hero-before-375.png",
        "hero-before-1440.png",
        "hero-after-375.png",
        "hero-after-1440.png",
        "step2-watch-375.png",
        "step2-watch-1440.png",
        "today-from-setup-375.png",
        "today-from-setup-1440.png",
        "home-plan-after-setup-375.png",
        "home-plan-after-setup-1440.png",
    ):
        shot = SHOT_DIR / name
        assert shot.exists() and shot.stat().st_size > 1024, shot
