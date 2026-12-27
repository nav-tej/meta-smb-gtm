# ruff: noqa: E501  (embedded Playwright scripts)
"""Round 8 Part 1 E2E: Week-2 campaign posts loop on /profile and /today.

Built like tests/test_research_to_result_e2e.py and reusing its fixtures and local-server
helpers against a single 127.0.0.1 FastAPI server per module, with zero external network
traffic and zero paid Muse calls.

Covers:
1. Week-2 rehearsal for services, art and author at 375 px and 1440 px:
   - setup steps 1-4 -> Market -> start campaign -> post & log the 3 setup posts;
   - campaign card links to Create ("Write the next post") with zero POST from the card;
   - Create makes the campaign post via POST, updates URL via replaceState, fills editor
     and displays plain origin & structure guidance (never saying it is new research);
   - editing + copying PATCHes dirty words without marking posted (Mutation #1 guard);
   - reload and a second browser context see the exact saved words (Mutation #3 guard);
   - "I posted this" PATCHes status=posted, opens read-only with "Posted <date>", and shows
     log link carrying both post and campaign ids (Mutation #4 guard);
   - logging the result moves the card back to "Write the next post";
   - clicking "Write the next post" again creates post 2 with a rotated structure_id.
2. Edge cases & safety:
   - skip this post and bring back from the campaign card;
   - two tabs opening the same campaign link simultaneously make ONE post (Mutation #2 guard);
   - untrusted hook `<img src=x onerror=alert(1)>` renders as text only in Create and on the
     campaign card (Mutation #5 guard);
   - revisit notice, cell_match=none copy, 409 conflict (different words vs unrelated version
     bump), own page photo PATCH, 422 photo refusal kept local, local upload never sent,
     and POST refusal fallback to plain campaign handoff.
"""

from __future__ import annotations

import importlib
import json
import re
import socket
import subprocess
import threading
import time
from collections.abc import Iterator
from copy import deepcopy
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from fastapi import HTTPException
from fastapi.responses import Response as FastAPIResponse

from src.api.main import app
from src.config import get_settings
from src.models.research_run import VerifiedSimilarBusiness
from src.services import research_posts, research_run, seller_profile
from src.services.accounts import AccountSession
from src.utils.sitemap import HostRateLimiter
from tests.setup_ledger_fixture import install_setup_ledger
from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_research_to_result_e2e import (
    BUSINESSES,
    RESEARCH_DIR,
    SAMPLE_PNG_BYTES,
    SITES_DIR,
    _business_key_for_url,
    _business_key_for_user,
    _FakeCall1Client,
    _FakeCall2Client,
    _public_resolver,
    _services_transport,
    _site_dir_transport,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
CAMPAIGN_FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "campaigns"


def _load_campaign_fixture(name: str) -> dict[str, Any]:
    return json.loads((CAMPAIGN_FIXTURES_DIR / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def cp_server() -> Iterator[dict[str, Any]]:
    """Run ONE local 127.0.0.1 FastAPI server for this module with fake accounts & Muse."""
    mp = pytest.MonkeyPatch()

    stores: dict[str, dict[str, Any]] = {}
    call1_clients: dict[str, _FakeCall1Client] = {}
    call2_clients: dict[str, _FakeCall2Client] = {}
    live_leaks: list[str] = []

    call1_payloads = {
        key: json.loads((RESEARCH_DIR / cfg["call1_fixture"]).read_text(encoding="utf-8"))
        for key, cfg in BUSINESSES.items()
    }
    call2_payloads = {
        key: json.loads((RESEARCH_DIR / cfg["call2_fixture"]).read_text(encoding="utf-8"))
        for key, cfg in BUSINESSES.items()
    }

    def _get_store(uid: str) -> dict[str, Any]:
        if uid not in stores:
            stores[uid] = {"version": 1, "owner_id": uid, "document": {}}
        return stores[uid]

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    base_url = f"http://127.0.0.1:{port}"
    photo_url = f"{base_url}/_test_cp_photo.png"
    photo_url_2 = f"{base_url}/_test_cp_photo_2.png"

    async def _serve_test_photo() -> FastAPIResponse:
        return FastAPIResponse(content=SAMPLE_PNG_BYTES, media_type="image/png")

    app.add_api_route("/_test_cp_photo.png", _serve_test_photo, methods=["GET"])
    app.add_api_route("/_test_cp_photo_2.png", _serve_test_photo, methods=["GET"])

    async def _fake_resolve(
        request: Any, response: Any = None, *, require_verified: bool = False
    ) -> Any:
        uid = request.cookies.get("muse_e2e_user")
        if not uid:
            if require_verified:
                raise HTTPException(status_code=401, detail="Please sign in.")
            return None
        return AccountSession(
            user_id=uid,
            email=f"{uid}@example.test",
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
        return deepcopy(_get_store(account.user_id))

    async def _fake_save(
        account: AccountSession,
        document: dict[str, Any],
        *,
        expected_version: int | None = None,
        expected_owner: str | None = None,
    ) -> dict[str, Any]:
        slot = _get_store(account.user_id)
        if expected_version is not None and int(expected_version) != int(slot["version"]):
            raise HTTPException(409, "Workspace conflict")
        slot["version"] = int(slot["version"]) + 1
        slot["document"] = deepcopy(document)
        return deepcopy(slot)

    async def _fake_authorize(
        user_id: str, ip_hash: str, req_id: str, session_id: str | None = None
    ) -> str:
        return f"op-{user_id}"

    async def _fake_finish(status: str, *, operation_id: str | None = None, **_kw: Any) -> None:
        return None

    async def _fake_scan(primary_url: str, **kwargs: Any) -> Any:
        biz = _business_key_for_url(primary_url)
        if biz == "services":
            transport = _services_transport(photo_url)
        else:
            transport = _site_dir_transport(SITES_DIR / BUSINESSES[biz]["site_dir"], photo_url)
        async with httpx.AsyncClient(transport=transport) as client:
            return await seller_profile.scan_site_for_profile(
                primary_url,
                http_client=client,
                resolver=_public_resolver,
                rate_limiter=HostRateLimiter(min_interval_seconds=0.0),
                **kwargs,
            )

    async def _fake_verify_similar(
        candidates: list[Any], **kwargs: Any
    ) -> tuple[list[VerifiedSimilarBusiness], list[str]]:
        verified: list[VerifiedSimilarBusiness] = []
        for idx, cand in enumerate(candidates[:3], 1):
            get = cand.get if isinstance(cand, dict) else lambda k, d="", _c=cand: getattr(_c, k, d)
            name = str(get("name") or f"Similar {idx}")
            domain = (
                str(get("website") or f"similar-{idx}.test")
                .replace("https://", "")
                .replace("http://", "")
                .strip("/")
            )
            why = str(get("why_similar") or "Similar independent business.")
            verified.append(
                VerifiedSimilarBusiness(
                    id=f"similar-{idx}-{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')[:24]}",
                    name=name,
                    domain=domain,
                    url=f"https://{domain}/",
                    why_similar=why,
                    page_title=name,
                    page_description=why,
                )
            )
        return verified, [f"Checked {len(verified)} similar websites"]

    real_run_market = research_run.run_market_research
    real_run_posts = research_posts.run_first_posts

    async def _wrapped_run_market(*args: Any, **kwargs: Any) -> Any:
        uid = str(kwargs.get("user_id") or "")
        biz = (
            _business_key_for_user(uid)
            if uid
            else _business_key_for_url(str(kwargs.get("website_url") or ""))
        )
        client = call1_clients.setdefault(uid, _FakeCall1Client(call1_payloads[biz]))
        return await real_run_market(*args, **kwargs, client=client)

    async def _wrapped_run_posts(*args: Any, **kwargs: Any) -> Any:
        uid = str(kwargs.get("user_id") or "")
        biz = _business_key_for_user(uid)
        client = call2_clients.setdefault(uid, _FakeCall2Client(call2_payloads[biz]))
        return await real_run_posts(*args, **kwargs, client=client)

    async def _no_crawl(*_args: Any, **_kwargs: Any) -> tuple[list[Any], list[str]]:
        live_leaks.append("crawl")
        return [], []

    def _no_real_muse(*_args: Any, **_kwargs: Any) -> Any:
        live_leaks.append("muse")
        raise AssertionError("No live Muse calls allowed in offline campaign posts test")

    mp.setenv("DEMO_MODE", "true")
    mp.setenv("ACCOUNTS_REQUIRED", "true")
    mp.setenv("META_MODEL_API_KEY", "")
    mp.setenv("DEMO_KEY", "")
    mp.setenv("YOUTUBE_API_KEY", "")
    mp.setenv("RESEARCH_RUN_LIVE", "true")
    get_settings.cache_clear()
    install_setup_ledger(mp)

    fakes = {
        "resolve_account": _fake_resolve,
        "load_workspace": _fake_load,
        "save_workspace": _fake_save,
        "snapshot": _fake_snapshot,
    }
    for mod_path in (
        "src.api.accounts",
        "src.api.billing",
        "src.api.campaigns",
        "src.api.daily_brief",
        "src.api.digest_email",
        "src.api.intel",
        "src.api.media",
        "src.api.onboarding",
        "src.api.outcomes",
        "src.api.preferences",
        "src.api.profile",
        "src.api.seller_memory",
        "src.api.setup_steps",
        "src.services.accounts",
        "src.services.daily_brief",
        "src.services.digest_preview",
        "src.services.outcomes",
    ):
        mod = importlib.import_module(mod_path)
        for attr, fake in fakes.items():
            if hasattr(mod, attr):
                mp.setattr(mod, attr, fake)

    mp.setattr("src.services.usage_meter.authorize_operation", _fake_authorize)
    mp.setattr("src.services.usage_meter.finish_operation", _fake_finish)
    mp.setattr("src.api.profile.scan_site_for_profile", _fake_scan)
    mp.setattr("src.services.research_run.verify_similar_businesses", _fake_verify_similar)
    mp.setattr("src.api.setup_steps.run_market_research", _wrapped_run_market)
    mp.setattr("src.api.setup_steps.run_first_posts", _wrapped_run_posts)
    mp.setattr("src.api.intel.collect_entries", _no_crawl)
    mp.setattr("src.api.seller_memory.collect_entries", _no_crawl)
    mp.setattr("src.clients.meta.get_meta_client", _no_real_muse)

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
        yield {
            "base_url": base_url,
            "photo_url": photo_url,
            "photo_url_2": photo_url_2,
            "stores": stores,
            "live_leaks": live_leaks,
        }
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        app.router.routes[:] = [
            r
            for r in app.router.routes
            if getattr(r, "path", None) not in {"/_test_cp_photo.png", "/_test_cp_photo_2.png"}
        ]
        mp.undo()
        get_settings.cache_clear()


def test_week2_campaign_posts_rehearsal_all_three_businesses_375_and_1440_e2e(
    cp_server: dict[str, Any],
) -> None:
    """For services, art and author at 375 and 1440 px:
    post and log setup posts -> Write the next post -> edit -> copy never posts ->
    reload + second browser see same words -> I posted this -> read-only Posted <date> ->
    log result -> card offers Write the next post again -> second post rotates structure."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    base_url = cp_server["base_url"]
    specs = [
        {
            "key": key,
            "site_url": cfg["site_url"],
            "expected_channel": cfg["expected_channel"],
            "expected_results_channel": (
                "instagram_feed"
                if cfg["expected_channel"] == "instagram"
                else cfg["expected_channel"]
            ),
            "log_orders": cfg["log_orders"],
            "log_revenue": cfg["log_revenue"],
        }
        for key, cfg in BUSINESSES.items()
    ]

    script = f"""
import json
from urllib.parse import parse_qs, urlparse, urlsplit
from playwright.sync_api import sync_playwright

BASE = {base_url!r}
SPECS = {json.dumps(specs)}

CLIPBOARD_OK = (
    "Object.defineProperty(navigator, 'clipboard', "
    "{{ value: {{ writeText: async () => {{}} }}, configurable: true }});"
)


def copy_words(page):
    # A text post has one button for its words, the main one. The others also offer "Copy text".
    copy = page.locator("#copyOnly")
    (copy if copy.is_visible() else page.locator("#getPost")).click()

def check_no_overflow(page, label, width):
    if width <= 480:
        ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        assert ov <= 2, f"Horizontal overflow on {{label}}@{{width}}: {{ov}}px"


def block_external(route):
    url = route.request.url
    if url.startswith(BASE) or url.startswith("data:") or url.startswith("blob:"):
        route.continue_()
    else:
        route.abort()


results = []

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for spec in SPECS:
            for width in (375, 1440):
                uid = f"u-cp-{{spec['key']}}-{{width}}"
                ctx = browser.new_context(viewport={{"width": width, "height": 900}})
                ctx.route("**/*", block_external)
                ctx.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
                ctx.add_init_script(CLIPBOARD_OK)
                page = ctx.new_page()

                errors = []
                card_posts = []
                page.on("pageerror", lambda e: errors.append(f"pageerror: {{e}}"))
                page.on("console", lambda m: errors.append(f"console.error: {{m.text}}") if m.type == "error" else None)
                page.on(
                    "request",
                    lambda r: card_posts.append((r.method, urlparse(r.url).path))
                    if r.method == "POST" and "/posts" in urlparse(r.url).path and "/profile" in page.url
                    else None,
                )

                # 1. Finish setup steps 1-4 -> Market -> start campaign
                page.goto(BASE + "/welcome", wait_until="networkidle", timeout=20000)
                page.fill("#wkWorkLink", spec["site_url"])
                page.click("#wkReadPagesBtn")
                page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
                page.click("#wkStartMarketBtn")
                page.wait_for_selector("#wkScreenMarket:not([hidden])", timeout=15000)
                page.click("#wkToAudiencesBtn")
                page.wait_for_selector("#wkScreenAudiences:not([hidden])", timeout=15000)
                page.click("#wkStartPostsBtn")
                page.wait_for_selector("#wkScreenPosts:not([hidden])", timeout=15000)
                page.wait_for_selector("#wkPostsList .wk-post-card", timeout=10000)
                run1_ids = page.locator("#wkPostsList .wk-post-card").evaluate_all(
                    "els => els.map(e => e.dataset.postId)"
                )
                assert len(run1_ids) == 3

                page.goto(BASE + "/profile#competitors", wait_until="networkidle", timeout=20000)
                first_opp = page.locator("#cwMarketOpportunities .cw-opp-card").first
                first_opp.wait_for(state="visible", timeout=15000)
                aud_id = first_opp.get_attribute("data-audience-id")
                first_opp.locator(f'button[data-use-idea="{{aud_id}}"]').click()
                cmp_card = page.locator(".cw-campaign-card").first
                cmp_card.wait_for(state="visible", timeout=15000)
                cmp_id = cmp_card.get_attribute("data-campaign-id")
                assert cmp_id and cmp_id.startswith("cmp_")

                # 2. Post and log all 3 setup posts
                for idx, pid in enumerate(run1_ids, 1):
                    r_post = page.evaluate(
                        '''async ([uid, pid]) => {{
                            const r = await fetch(`/api/v1/setup/posts/${{encodeURIComponent(pid)}}/posted`, {{
                                method: 'POST',
                                headers: {{ 'Content-Type': 'application/json', 'X-Muse-Owner': uid }},
                                body: JSON.stringify({{ expected_owner: uid }}),
                            }});
                            return r.status;
                        }}''',
                        [uid, pid],
                    )
                    assert r_post == 200, (spec["key"], pid, r_post)
                    r_out = page.evaluate(
                        '''async ([uid, pid, cmpId, ch, idx]) => {{
                            const r = await fetch('/api/v1/outcomes', {{
                                method: 'POST',
                                headers: {{ 'Content-Type': 'application/json', 'X-Muse-Owner': uid }},
                                body: JSON.stringify({{
                                    title: `Setup post ${{idx}}`,
                                    channel: ch,
                                    minutes: 15,
                                    reach: 100,
                                    clicks: 5,
                                    orders: 1,
                                    revenue: 25,
                                    post_id: pid,
                                    campaign_id: cmpId,
                                }}),
                            }});
                            return r.status;
                        }}''',
                        [uid, pid, cmp_id, spec["expected_results_channel"], idx],
                    )
                    assert r_out == 200, (spec["key"], pid, r_out)

                # Reload campaign card -> must offer "Write the next post" linking to /today?from=campaign&campaign=<id>
                page.reload(wait_until="networkidle", timeout=20000)
                cmp_card = page.locator(f'.cw-campaign-card[data-campaign-id="{{cmp_id}}"]')
                cmp_card.wait_for(state="visible", timeout=15000)
                next_btn = cmp_card.locator('a[data-next-action="next_post"]')
                assert next_btn.is_visible(), cmp_card.inner_text()
                assert "Write the next post" in next_btn.inner_text()
                next_href = next_btn.get_attribute("href") or ""
                assert f"from=campaign&campaign={{cmp_id}}" in next_href, next_href
                assert "post=" not in next_href, next_href
                check_no_overflow(page, f"{{spec['key']}} profile-before-next", width)

                # 3. Click "Write the next post" -> card makes NO POST; Create creates post 1 & updates URL via replaceState
                card_posts.clear()
                with page.expect_response(
                    lambda r: f"/api/v1/campaigns/{{cmp_id}}/posts" in r.url and r.request.method == "POST",
                    timeout=15000,
                ) as create_resp:
                    next_btn.click()
                assert create_resp.value.status == 200
                created_body = create_resp.value.json()
                cpost1 = created_body["post"]
                cpost1_id = cpost1["id"]
                assert cpost1_id.startswith("cpost_"), cpost1
                assert card_posts == [], f"Card must not POST: {{card_posts}}"

                page.wait_for_function(
                    f"() => window.museDailySnapshot?.().campaignPostId === {{json.dumps(cpost1_id)}}",
                    timeout=15000,
                )
                # URL updated with post=<id> via history.replaceState
                q_after = parse_qs(urlsplit(page.url).query)
                assert q_after.get("post") == [cpost1_id], page.url
                assert q_after.get("campaign") == [cmp_id], page.url

                # Verify editor filled + origin & structure guidance shown honestly (never says new research)
                snap1 = page.evaluate("() => window.museDailySnapshot()")
                assert snap1["channel"] == spec["expected_channel"], (spec["key"], snap1)
                assert snap1["campaignId"] == cmp_id, snap1
                assert snap1["campaignPostStatus"] == "draft", snap1
                structure1_id = snap1["campaignPostStructureId"]
                assert structure1_id, (spec["key"], snap1)

                guide = page.locator("#campaignPostGuide")
                assert guide.is_visible()
                guide_text = guide.inner_text()
                assert "where this draft came from" in guide_text.lower(), guide_text
                assert "no new research was run" in guide_text.lower(), guide_text
                assert cpost1["structure_name"] in guide_text, (cpost1["structure_name"], guide_text)
                assert guide.locator("ol.today-cpost-steps li").count() == len(cpost1["structure_steps"])
                check_no_overflow(page, f"{{spec['key']}} create-cpost1", width)

                # If the post opened without a photo on a photo channel (e.g. art when research.offer
                # title differs from first_posts offer_ref), pick one of the seller's own page photos.
                if page.locator("#noPhoto").is_visible():
                    page.click("#noPhotoSavedBtn")
                    page.wait_for_selector(
                        "#todayImageCandidatesGrid button[data-use-image-id]",
                        state="visible",
                        timeout=10000,
                    )
                    with page.expect_response(
                        lambda r: f"/api/v1/campaigns/{{cmp_id}}/posts/{{cpost1_id}}" in r.url and r.request.method == "PATCH",
                        timeout=10000,
                    ) as art_photo_patch:
                        page.locator("#todayImageCandidatesGrid button[data-use-image-id]").first.click()
                    assert art_photo_patch.value.status == 200
                    assert art_photo_patch.value.json()["post"]["photo_url"]
                    assert page.locator("#noPhoto").is_hidden()

                # 4. Edit words & destination, then Copy -> PATCHes words, NEVER marks posted!
                edited_hook = f"Week 2 {{spec['key']}} hook {{width}}"
                edited_caption = f"Week 2 {{spec['key']}} edited body for width {{width}}."
                edited_dest = "https://example.test/week2-offer"
                if spec["key"] == "author":
                    # A partially edited newsletter can still carry its subject prompt.
                    assert cpost1["structure_steps"][0].startswith("subject")
                    page.fill("#postHook", "This week: [Subject]")
                    page.fill("#postCaption", edited_caption)
                    page.check("#reviewed")
                    copy_words(page)
                    assert "Replace the prompt in brackets" in page.locator("#notice").inner_text()
                    assert page.evaluate("document.activeElement.id") == "postHook"
                    assert page.evaluate("window.museDailySnapshot().campaignPostStatus") == "draft"
                    edited_hook += " [preview]"
                page.fill("#postHook", edited_hook)
                page.fill("#postCaption", edited_caption)
                page.fill("#campaignPostDestUrl", edited_dest)
                page.check("#reviewed")

                with page.expect_response(
                    lambda r: f"/api/v1/campaigns/{{cmp_id}}/posts/{{cpost1_id}}" in r.url and r.request.method == "PATCH",
                    timeout=10000,
                ) as copy_patch:
                    copy_words(page)
                assert copy_patch.value.status == 200
                patched_after_copy = copy_patch.value.json()["post"]
                assert patched_after_copy["hook"] == edited_hook
                assert patched_after_copy["caption"] == edited_caption
                assert patched_after_copy["destination_url"] == edited_dest
                assert patched_after_copy["status"] == "draft", f"Copy must NEVER mark posted: {{patched_after_copy}}"
                assert patched_after_copy["posted_at"] is None
                page.wait_for_function(
                    "() => document.getElementById('postedStatus')?.dataset?.postState === 'copied'",
                    timeout=10000,
                )

                # 5. Reload and a second fresh browser context both see the exact edited words & campaign post
                page.reload(wait_until="networkidle", timeout=20000)
                page.wait_for_function(
                    f"() => window.museDailySnapshot?.().campaignPostId === {{json.dumps(cpost1_id)}}",
                    timeout=15000,
                )
                assert page.input_value("#postHook") == edited_hook
                assert page.input_value("#postCaption") == edited_caption
                assert page.input_value("#campaignPostDestUrl") == edited_dest
                assert page.locator("#campaignPostGuide").is_visible()

                ctx2 = browser.new_context(viewport={{"width": width, "height": 900}})
                ctx2.route("**/*", block_external)
                ctx2.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
                page2 = ctx2.new_page()
                page2.goto(BASE + f"/today?from=campaign&campaign={{cmp_id}}&post={{cpost1_id}}", wait_until="networkidle", timeout=20000)
                page2.wait_for_function(
                    f"() => window.museDailySnapshot?.().campaignPostId === {{json.dumps(cpost1_id)}}",
                    timeout=15000,
                )
                assert page2.input_value("#postHook") == edited_hook
                assert page2.input_value("#postCaption") == edited_caption
                assert page2.input_value("#campaignPostDestUrl") == edited_dest
                assert page2.locator("#campaignPostGuide").is_visible()
                ctx2.close()

                # 6. Click "I posted this" -> PATCHes status=posted, opens read-only, shows log link with post + campaign
                page.check("#reviewed")
                with page.expect_response(
                    lambda r: f"/api/v1/campaigns/{{cmp_id}}/posts/{{cpost1_id}}" in r.url and r.request.method == "PATCH",
                    timeout=10000,
                ) as mark_patch:
                    page.click("#markPosted")
                assert mark_patch.value.status == 200
                posted_post = mark_patch.value.json()["post"]
                assert posted_post["status"] == "posted" and posted_post["posted_at"]

                page.wait_for_function(
                    "() => window.museDailySnapshot?.().campaignPostStatus === 'posted'",
                    timeout=10000,
                )
                assert page.locator("#postHook").evaluate("el => el.readOnly") is True
                assert page.locator("#postCaption").evaluate("el => el.readOnly") is True
                assert "Posted " in page.locator("#postedStatus").inner_text()
                assert page.locator("#campaignPostGuide [data-cpost-readonly='true']").is_visible()
                # Copy still works on a read-only posted post!
                copy_words(page)
                page.wait_for_function(
                    "() => /Post copied|Text ready/.test(document.getElementById('notice')?.textContent || '')",
                    timeout=10000,
                )

                log_link = page.locator("#logResultLink")
                assert log_link.is_visible()
                log_href = log_link.get_attribute("href") or ""
                lq = parse_qs(urlsplit(log_href).query)
                assert lq.get("post") == [cpost1_id], log_href
                assert lq.get("campaign") == [cmp_id], log_href

                # Reload posted post -> still opens read-only with Posted <date> and working log link
                page.reload(wait_until="networkidle", timeout=20000)
                page.wait_for_function(
                    "() => window.museDailySnapshot?.().campaignPostStatus === 'posted'",
                    timeout=15000,
                )
                assert page.locator("#postHook").evaluate("el => el.readOnly") is True
                assert "Posted " in page.locator("#postedStatus").inner_text()
                assert page.locator("#logResultLink").is_visible()

                # 7. Log the result via log link -> return to campaign card -> offers "Write the next post" again
                page.locator("#logResultLink").click()
                page.wait_for_function("() => document.getElementById('pgLogModal')?.open === true", timeout=15000)
                page.fill("#pgGoalCount", spec["log_orders"])
                page.fill("#pgFormRevenue", spec["log_revenue"])
                with page.expect_response(
                    lambda r: r.url.endswith("/api/v1/outcomes") and r.request.method == "POST",
                    timeout=10000,
                ) as out_resp:
                    page.click("#pgSubmitBtn")
                assert out_resp.value.status == 200
                saved_out = out_resp.value.json()["outcome"]
                assert saved_out["post_id"] == cpost1_id, saved_out
                assert saved_out["campaign_id"] == cmp_id, saved_out

                res_cmp_link = page.locator(f'#pgTimelineList a[data-result-campaign-id="{{cmp_id}}"]').first
                res_cmp_link.wait_for(state="visible", timeout=10000)
                res_cmp_link.click()

                cmp_card = page.locator(f'.cw-campaign-card[data-campaign-id="{{cmp_id}}"]')
                cmp_card.wait_for(state="visible", timeout=15000)
                cpost_row = cmp_card.locator(f'li[data-campaign-post-id="{{cpost1_id}}"]')
                assert cpost_row.is_visible()
                assert edited_hook in cpost_row.inner_text()
                assert "Posted " in cpost_row.locator('[data-campaign-post-status-pill="posted"]').inner_text()
                assert "Result logged" in cpost_row.inner_text()

                next_btn2 = cmp_card.locator('a[data-next-action="next_post"]')
                assert next_btn2.is_visible()
                assert "Write the next post" in next_btn2.inner_text()
                check_no_overflow(page, f"{{spec['key']}} profile-after-cpost1", width)

                # 8. Click "Write the next post" a second time -> rotates structure!
                with page.expect_response(
                    lambda r: f"/api/v1/campaigns/{{cmp_id}}/posts" in r.url and r.request.method == "POST",
                    timeout=15000,
                ) as create2_resp:
                    next_btn2.click()
                assert create2_resp.value.status == 200
                cpost2 = create2_resp.value.json()["post"]
                assert cpost2["id"] != cpost1_id
                assert cpost2["structure_id"] != structure1_id, (
                    spec["key"],
                    structure1_id,
                    cpost2["structure_id"],
                )
                page.wait_for_function(
                    f"() => window.museDailySnapshot?.().campaignPostId === {{json.dumps(cpost2['id'])}}",
                    timeout=15000,
                )

                assert errors == [], f"Errors for {{spec['key']}}@{{width}}: {{errors}}"
                results.append({{
                    "business": spec["key"],
                    "width": width,
                    "cpost1_id": cpost1_id,
                    "structure1_id": structure1_id,
                    "cpost2_id": cpost2["id"],
                    "structure2_id": cpost2["structure_id"],
                }})
                ctx.close()

        print("WEEK2_JSON:" + json.dumps(results))
        print("WEEK2_REHEARSAL_OK")
    finally:
        browser.close()
"""
    res = subprocess.run([pw_python, "-c", script], capture_output=True, text=True, timeout=240)
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert "WEEK2_REHEARSAL_OK" in res.stdout
    assert cp_server["live_leaks"] == []


def test_campaign_posts_skip_bring_back_two_tabs_xss_conflicts_and_photos_e2e(
    cp_server: dict[str, Any],
) -> None:
    """Covers skip & bring back, simultaneous two-tab idempotency, XSS text-only rendering,
    revisit & cell_match=none copy, 409 conflict recovery, own-page photos, 422 refusal,
    local upload isolation, and POST refusal fallback."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    base_url = cp_server["base_url"]
    photo_url = cp_server["photo_url"]
    photo_url_2 = cp_server["photo_url_2"]

    # 1. Seed a clean services workspace ready for next_post (all 3 setup posts posted & logged)
    svc_ready = _load_campaign_fixture("services")
    svc_ready["outcomes"].append(
        {
            "id": "out-svc-3",
            "title": "GTM audit",
            "date": "2026-12-05",
            "channel": "linkedin",
            "minutes": 20,
            "reach": 300,
            "clicks": 5,
            "orders": 1,
            "revenue": 1000.0,
            "notes": None,
            "post_id": "svc-post-3",
            "campaign_id": "cmp_b1c2d3e4f5a6",
            "created_at": "2026-12-05T10:00:00+00:00",
        }
    )
    svc_ready.setdefault("preferences", {})["memory_entries"] = [
        {
            "id": "obs-svc-photo",
            "key": "offer.item.1",
            "label": "Service",
            "value": "GTM audit",
            "title": "GTM audit",
            "image": photo_url_2,
            "source_url": "https://northside.test/services",
            "status": "accepted",
        },
        {
            "id": "obs-svc-photo-alt",
            "key": "offer.item.2",
            "label": "Service alt",
            "value": "GTM workshop",
            "title": "GTM workshop",
            "image": photo_url,
            "source_url": "https://northside.test/workshop",
            "status": "accepted",
        },
    ]
    cp_server["stores"]["u-cp-edge"] = {
        "document": deepcopy(svc_ready),
        "version": 5,
        "owner_id": "u-cp-edge",
    }

    # 2. Seed a workspace for two-tab concurrent creation
    cp_server["stores"]["u-cp-tabs"] = {
        "document": deepcopy(svc_ready),
        "version": 5,
        "owner_id": "u-cp-tabs",
    }

    # 3. Seed an art workspace with goal=sponsors -> cell_match=none
    art_none = _load_campaign_fixture("art")
    art_none["campaigns"][0]["goal"] = "sponsors"
    for p in art_none["preferences"]["profile_meta"]["research"]["first_posts"]:
        p["posted"] = True
        p["posted_at"] = "2026-12-03T15:00:00+00:00"
    art_none["outcomes"] = [
        {
            "id": f"out-art-{i}",
            "title": "Speckled stoneware mug",
            "date": "2026-12-04",
            "channel": "pinterest",
            "minutes": 15,
            "reach": 100,
            "clicks": 5,
            "orders": 1,
            "revenue": 48.0,
            "notes": None,
            "post_id": f"art-post-{i}",
            "campaign_id": "cmp_a1b2c3d4e5f6",
            "created_at": "2026-12-04T18:00:00+00:00",
        }
        for i in (1, 2, 3)
    ]
    cp_server["stores"]["u-cp-none"] = {
        "document": deepcopy(art_none),
        "version": 4,
        "owner_id": "u-cp-none",
    }

    script = f"""
import asyncio
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from playwright.async_api import async_playwright
from playwright.sync_api import sync_playwright

BASE = {base_url!r}
PHOTO_URL = {photo_url!r}
PHOTO_URL_2 = {photo_url_2!r}
SAMPLE_PNG = {str(REPO_ROOT / "tests/fixtures/product_photo.png")!r}


def block_external(route):
    url = route.request.url
    if url.startswith(BASE) or url.startswith("data:") or url.startswith("blob:"):
        route.continue_()
    else:
        route.abort()


async def run_two_tabs_race():
    async with async_playwright() as ap:
        abrowser = await ap.chromium.launch(headless=True)
        try:
            ctx_tabs = await abrowser.new_context(viewport={{"width": 1440, "height": 900}})
            await ctx_tabs.add_cookies([{{"name": "muse_e2e_user", "value": "u-cp-tabs", "url": BASE}}])
            both_posted = asyncio.Event()
            seen_posts = []

            async def gate_tabs(route):
                req = route.request
                u = req.url
                if not (u.startswith(BASE) or u.startswith("data:") or u.startswith("blob:")):
                    await route.abort()
                    return
                if req.method == "POST" and u.endswith("/api/v1/campaigns/cmp_b1c2d3e4f5a6/posts"):
                    seen_posts.append(req.post_data_json)
                    if len(seen_posts) >= 2:
                        both_posted.set()
                    else:
                        try:
                            await asyncio.wait_for(both_posted.wait(), timeout=8.0)
                        except asyncio.TimeoutError:
                            pass
                await route.continue_()

            await ctx_tabs.route("**/*", gate_tabs)
            t1 = await ctx_tabs.new_page()
            t2 = await ctx_tabs.new_page()
            url = BASE + "/today?from=campaign&campaign=cmp_b1c2d3e4f5a6"
            await asyncio.gather(
                t1.goto(url, wait_until="domcontentloaded", timeout=20000),
                t2.goto(url, wait_until="domcontentloaded", timeout=20000),
            )
            await asyncio.gather(
                t1.wait_for_function("() => Boolean(window.museDailySnapshot?.().campaignPostId)", timeout=15000),
                t2.wait_for_function("() => Boolean(window.museDailySnapshot?.().campaignPostId)", timeout=15000),
            )
            id1 = await t1.evaluate("() => window.museDailySnapshot().campaignPostId")
            id2 = await t2.evaluate("() => window.museDailySnapshot().campaignPostId")
            assert len(seen_posts) >= 2, f"Expected both tabs to POST concurrently, saw: {{seen_posts}}"
            assert id1 == id2 and id1.startswith("cpost_"), (id1, id2, seen_posts)
            cmp_list_tabs = await t1.evaluate(
                "async () => (await fetch('/api/v1/campaigns', {{ headers: {{ 'X-Muse-Owner': 'u-cp-tabs' }} }})).json()"
            )
            svc_view = [v for v in cmp_list_tabs["campaigns"] if v["campaign"]["id"] == "cmp_b1c2d3e4f5a6"][0]
            assert len(svc_view["posts"]) == 1, f"Two tabs created more than one post: {{svc_view['posts']}}"
            await ctx_tabs.close()
        finally:
            await abrowser.close()


asyncio.run(run_two_tabs_race())

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        # --- B. Skip, bring back, XSS, revisit, 409 conflict, photos, local upload, refusal fallback ---
        ctx = browser.new_context(viewport={{"width": 1440, "height": 900}})
        ctx.route("**/*", block_external)
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-cp-edge", "url": BASE}}])
        page = ctx.new_page()
        dialogs = []
        errors = []
        page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
        page.on("pageerror", lambda e: errors.append(str(e)))

        # Open campaign link -> creates post 1
        page.goto(BASE + "/today?from=campaign&campaign=cmp_b1c2d3e4f5a6", wait_until="networkidle", timeout=20000)
        page.wait_for_function("() => Boolean(window.museDailySnapshot?.().campaignPostId)", timeout=15000)
        p1_id = page.evaluate("() => window.museDailySnapshot().campaignPostId")

        # XSS payload in hook: saves cleanly and renders as text only in Create and on the campaign card
        xss_hook = "<img src=x onerror=alert(1)>"
        page.fill("#postHook", xss_hook)
        with page.expect_response(
            lambda r: f"/api/v1/campaigns/cmp_b1c2d3e4f5a6/posts/{{p1_id}}" in r.url and r.request.method == "PATCH",
            timeout=10000,
        ) as xss_patch:
            page.click("#saveAccountDraft")
        assert xss_patch.value.status == 200
        assert dialogs == [], f"XSS alert fired on Create: {{dialogs}}"

        # Skip this post -> PATCHes status=skipped and links back to campaign
        with page.expect_response(
            lambda r: f"/api/v1/campaigns/cmp_b1c2d3e4f5a6/posts/{{p1_id}}" in r.url and r.request.method == "PATCH",
            timeout=10000,
        ) as skip_patch:
            page.click("#skipCampaignPost")
        assert skip_patch.value.status == 200
        assert skip_patch.value.json()["post"]["status"] == "skipped"
        assert "Back to campaign" in page.locator("#notice").inner_text()

        # Open campaign card -> XSS hook renders as literal text (no <img> child), Skipped pill + Bring back button
        page.locator("#notice a.notice-action").click()
        card = page.locator('.cw-campaign-card[data-campaign-id="cmp_b1c2d3e4f5a6"]')
        card.wait_for(state="visible", timeout=15000)
        assert dialogs == [], f"XSS alert fired on campaign card: {{dialogs}}"
        p1_row = card.locator(f'li[data-campaign-post-id="{{p1_id}}"]')
        assert p1_row.is_visible()
        words_el = p1_row.locator("[data-campaign-post-words]")
        assert words_el.inner_text().strip() == xss_hook, words_el.inner_text()
        assert words_el.locator("img").count() == 0, "Hook rendered as HTML instead of text!"
        assert p1_row.locator('[data-campaign-post-status-pill="skipped"]').inner_text().strip() == "Skipped"
        # Skipped post does not block next_post
        assert card.locator('a[data-next-action="next_post"]').is_visible()

        # Click Bring back -> PATCHes status=draft, card switches to Draft and finish_draft
        with page.expect_response(
            lambda r: f"/api/v1/campaigns/cmp_b1c2d3e4f5a6/posts/{{p1_id}}" in r.url and r.request.method == "PATCH",
            timeout=10000,
        ) as bring_patch:
            p1_row.locator(f'button[data-bring-back-post="{{p1_id}}"]').click()
        assert bring_patch.value.status == 200
        card.locator(f'li[data-campaign-post-id="{{p1_id}}"][data-campaign-post-status="draft"]').wait_for(
            state="visible", timeout=10000
        )
        assert "Draft" in card.locator(f'li[data-campaign-post-id="{{p1_id}}"] [data-campaign-post-status-pill="draft"]').inner_text()
        assert card.locator('a[data-next-action="finish_draft"]').is_visible()

        # Re-open post 1 in Create: test own-page photo PATCH, 422 photo refusal, and local upload never sent
        card.locator(f'a[data-open-campaign-post="{{p1_id}}"]').click()
        page.wait_for_function(
            f"() => window.museDailySnapshot?.().campaignPostId === {{json.dumps(p1_id)}}",
            timeout=15000,
        )
        assert page.input_value("#postHook") == xss_hook
        assert dialogs == []

        # Open Change item -> pick seller's own saved page photo -> PATCHes photo_url (200)
        page.click("#changeItemToggle")
        page.wait_for_selector("#todayImageCandidatesGrid button[data-use-image-id]", state="visible", timeout=10000)
        with page.expect_response(
            lambda r: f"/api/v1/campaigns/cmp_b1c2d3e4f5a6/posts/{{p1_id}}" in r.url and r.request.method == "PATCH",
            timeout=10000,
        ) as photo_patch:
            page.locator("#todayImageCandidatesGrid button[data-use-image-id]").first.click()
        assert photo_patch.value.status == 200
        assert photo_patch.value.json()["post"]["photo_url"] == PHOTO_URL_2

        # Local photo upload stays on device and NEVER sends a PATCH
        upload_patches = []
        page.on(
            "request",
            lambda r: upload_patches.append(r.url)
            if r.method == "PATCH" and "/posts/" in r.url
            else None,
        )
        page.set_input_files("#photo", SAMPLE_PNG)
        page.wait_for_function(
            "() => (document.getElementById('notice')?.textContent || '').includes('Photo ready')",
            timeout=10000,
        )
        page.wait_for_timeout(300)
        assert upload_patches == [], f"Local upload sent PATCH: {{upload_patches}}"

        # 409 conflict when server words changed on another device -> keeps seller text + exact message
        page.fill("#postHook", "My local unsaved hook")
        # Simulate another device updating the post on the server first
        cur_list = page.evaluate(
            "async () => (await fetch('/api/v1/campaigns', {{ headers: {{ 'X-Muse-Owner': 'u-cp-edge' }} }})).json()"
        )
        cur_ver = cur_list["version"]
        other_res = page.evaluate(
            '''async ([ver, pid]) => {{
                const r = await fetch(`/api/v1/campaigns/cmp_b1c2d3e4f5a6/posts/${{pid}}`, {{
                    method: 'PATCH',
                    headers: {{ 'Content-Type': 'application/json', 'X-Muse-Owner': 'u-cp-edge' }},
                    body: JSON.stringify({{ hook: 'Edited on another phone', expected_owner: 'u-cp-edge', expected_version: ver }}),
                }});
                return r.status;
            }}''',
            [cur_ver, p1_id],
        )
        assert other_res == 200
        page.click("#saveAccountDraft")
        page.wait_for_function(
            "() => (document.getElementById('notice')?.textContent || '').includes('This post changed on another device. Reload to see it.')",
            timeout=10000,
        )
        assert page.input_value("#postHook") == "My local unsaved hook", "Seller text must be kept on 409!"

        # Reload sees the other device's words; now bump version WITHOUT changing words (pause/resume another campaign) -> save retries & succeeds!
        page.reload(wait_until="networkidle", timeout=20000)
        page.wait_for_function(
            "() => (document.getElementById('postHook')?.value || '') === 'Edited on another phone'",
            timeout=15000,
        )
        cur_list2 = page.evaluate(
            "async () => (await fetch('/api/v1/campaigns', {{ headers: {{ 'X-Muse-Owner': 'u-cp-edge' }} }})).json()"
        )
        bump_status = page.evaluate(
            '''async ([ver]) => {{
                const r = await fetch('/api/v1/campaigns/cmp_c1d2e3f4a5b6', {{
                    method: 'PATCH',
                    headers: {{ 'Content-Type': 'application/json', 'X-Muse-Owner': 'u-cp-edge' }},
                    body: JSON.stringify({{ weekly_minutes: 45, expected_owner: 'u-cp-edge', expected_version: ver }}),
                }});
                return r.status;
            }}''',
            [cur_list2["version"]],
        )
        assert bump_status == 200
        page.fill("#postHook", "Clean retry after unrelated bump")
        page.click("#saveAccountDraft")
        page.wait_for_function(
            "() => (document.getElementById('notice')?.textContent || '').includes('saved to your account')",
            timeout=10000,
        )

        # Create 2 more posts via API to exhaust the 2 LinkedIn structures -> 3rd post shows revisit notice!
        cur_list3 = page.evaluate(
            "async () => (await fetch('/api/v1/campaigns', {{ headers: {{ 'X-Muse-Owner': 'u-cp-edge' }} }})).json()"
        )
        v = cur_list3["version"]
        for req_i in (1, 2):
            c_res = page.evaluate(
                '''async ([ver, reqId]) => {{
                    const r = await fetch('/api/v1/campaigns/cmp_b1c2d3e4f5a6/posts', {{
                        method: 'POST',
                        headers: {{ 'Content-Type': 'application/json', 'X-Muse-Owner': 'u-cp-edge' }},
                        body: JSON.stringify({{ request_id: reqId, expected_owner: 'u-cp-edge', expected_version: ver }}),
                    }});
                    return r.json();
                }}''',
                [v, f"revisit_req_{{req_i}}"],
            )
            v = c_res["version"]
            revisit_post_id = c_res["post"]["id"]
        page.goto(
            BASE + f"/today?post={{revisit_post_id}}",
            wait_until="networkidle",
            timeout=20000,
        )
        page.wait_for_function(
            f"() => window.museDailySnapshot?.().campaignPostId === {{json.dumps(revisit_post_id)}}",
            timeout=15000,
        )
        assert page.locator("#campaignPostGuide [data-cpost-revisit='true']").is_visible()
        assert "comes back to this one" in page.locator("#campaignPostGuide").inner_text()

        # 422 photo refusal via route interception shows server sentence and keeps photo local
        def refuse_photo_422(route):
            if route.request.method == "PATCH" and "/posts/" in route.request.url:
                body = route.request.post_data_json or {{}}
                if "photo_url" in body:
                    route.fulfill(status=422, json={{"detail": "Choose one of your saved photos."}})
                    return
            route.continue_()
        page.route("**/api/v1/campaigns/**", refuse_photo_422)
        page.click("#changeItemToggle")
        page.wait_for_selector("#todayImageCandidatesGrid button[data-use-image-id]", state="visible", timeout=10000)
        page.locator("#todayImageCandidatesGrid button[data-use-image-id]").nth(1).click()
        page.wait_for_function(
            "() => (document.getElementById('notice')?.textContent || '').includes('Choose one of your saved photos.')",
            timeout=10000,
        )
        assert page.evaluate("() => document.getElementById('noPhoto').hidden") is True, "Photo must stay local on 422!"
        page.unroute("**/api/v1/campaigns/**", refuse_photo_422)

        # POST refusal fallback shows server detail sentence and keeps plain campaign handoff
        def refuse_post_create(route):
            if route.request.method == "POST" and route.request.url.endswith("/posts"):
                route.fulfill(status=409, json={{"detail": "This campaign has all the posts it can hold."}})
                return
            route.continue_()
        # Skip the revisit post first so next_action is next_post, or open paused campaign?
        # Even simpler: use u-cp-none or intercept GET/POST on a fresh campaign link!
        page.route("**/api/v1/campaigns/**", refuse_post_create)
        page.route(
            "**/api/v1/campaigns",
            lambda route: route.fulfill(
                status=200,
                json={{
                    "version": v,
                    "campaigns": [
                        {{
                            "campaign": cur_list3["campaigns"][0]["campaign"],
                            "next_action": {{"kind": "next_post", "label": "Write the next post", "href": "/today?from=campaign&campaign=cmp_b1c2d3e4f5a6", "post_id": None}},
                            "blocked_by": [],
                            "posts": [],
                        }}
                    ],
                }},
            ) if route.request.method == "GET" else route.continue_(),
        )
        page.goto(BASE + "/today?from=campaign&campaign=cmp_b1c2d3e4f5a6", wait_until="networkidle", timeout=20000)
        page.wait_for_function(
            "() => (document.getElementById('notice')?.textContent || '').includes('This campaign has all the posts it can hold.')",
            timeout=10000,
        )
        assert page.locator("#todayCampaignBar").is_visible()
        assert page.evaluate("() => window.museDailySnapshot().campaignPostId") is None
        assert errors == [], errors
        ctx.close()

        # --- C. cell_match === "none" plain wording ---
        ctx_none = browser.new_context(viewport={{"width": 375, "height": 900}})
        ctx_none.route("**/*", block_external)
        ctx_none.add_cookies([{{"name": "muse_e2e_user", "value": "u-cp-none", "url": BASE}}])
        p_none = ctx_none.new_page()
        p_none.goto(BASE + "/today?from=campaign&campaign=cmp_a1b2c3d4e5f6", wait_until="networkidle", timeout=20000)
        p_none.wait_for_function("() => Boolean(window.museDailySnapshot?.().campaignPostId)", timeout=15000)
        assert p_none.evaluate("() => window.museDailySnapshot().campaignPostCellMatch") == "none"
        none_guide = p_none.locator("#campaignPostGuide")
        assert none_guide.is_visible()
        assert "no playbook for this channel and goal yet" in none_guide.inner_text().lower()
        assert "saved research only" in none_guide.inner_text().lower()
        assert "No new research was run" in none_guide.inner_text()
        ctx_none.close()

        print("EDGE_CASES_OK")
    finally:
        browser.close()
"""
    res = subprocess.run([pw_python, "-c", script], capture_output=True, text=True, timeout=240)
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert "EDGE_CASES_OK" in res.stdout
    assert cp_server["live_leaks"] == []
    # Server-side check: two simultaneous tabs created exactly ONE campaign post
    assert len(cp_server["stores"]["u-cp-tabs"]["document"].get("campaign_posts") or []) == 1
