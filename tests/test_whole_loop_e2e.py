# ruff: noqa: E501  (embedded Playwright script)
"""Whole-loop E2E rehearsal as a stranger sees it across 3 reference sellers (Dec 23).

Walks one continuous journey per seller on a local 127.0.0.1 server with all network
and Muse calls faked:
1. Guest home (/): paste site, preview grounded post, edit opening, Save my starter.
2. Sign up and setup (/welcome): confirm starter, see edited words, keep kind and goal.
3. Starter in Create (/today?from=starter): copy words and mark posted without a photo.
4. Setup research (/welcome): Steps 1 to 4 faked -> Market -> Use this idea -> campaign.
5. Campaign Post 1 in Create -> Copy -> I posted this -> Log how it did -> Results (/progress)
   using round 10's typed form -> verify saved outcome via API.
6. Home (/), campaign card (/profile#campaigns), Post 2 of 3 in Create, and the campaign's
   generated next post (cpost_) in Create: next_change matches the result, UTC date matches
   today, evidence beside the draft shows the typed result, uncounted fields never show as 0.

Runs art shop, consultant services, and independent author at 375x812, plus consultant
services at 1440x900.
"""

from __future__ import annotations

import copy
import importlib
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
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
from tests.e2e_helpers import with_cpu_throttle
from tests.setup_ledger_fixture import install_setup_ledger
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
SHOT_DIR = REPO_ROOT / "docs" / "launch" / "screenshots" / "whole-loop-dec23"


def _find_playwright_python() -> str | None:
    for candidate in (os.environ.get("PLAYWRIGHT_PYTHON"), "/usr/bin/python3", sys.executable):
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


@pytest.fixture(scope="module")
def wl_server() -> Any:
    """Local 127.0.0.1 FastAPI server for the whole-loop rehearsal. Zero network traffic."""
    mp = pytest.MonkeyPatch()
    mp.setenv("DEMO_MODE", "true")
    mp.setenv("ACCOUNTS_REQUIRED", "true")
    mp.setenv("RESEARCH_RUN_LIVE", "true")
    mp.setenv("META_MODEL_API_KEY", "")
    mp.setenv("DEMO_KEY", "")
    mp.setenv("YOUTUBE_API_KEY", "")
    mp.setenv("ABUSE_CONTROLS_DB_ENABLED", "false")
    mp.setenv("LIFECYCLE_EMAIL_ENABLED", "false")
    get_settings.cache_clear()

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    base_url = f"http://127.0.0.1:{port}"
    photo_url = f"{base_url}/_test_wl_photo.png"

    route_added = False
    if not any(getattr(r, "path", None) == "/_test_wl_photo.png" for r in app.routes):

        @app.get("/_test_wl_photo.png")
        async def _wl_photo() -> FastAPIResponse:
            return FastAPIResponse(content=SAMPLE_PNG_BYTES, media_type="image/png")

        route_added = True

    call1_payloads = {
        key: json.loads((RESEARCH_DIR / cfg["call1_fixture"]).read_text(encoding="utf-8"))
        for key, cfg in BUSINESSES.items()
    }
    call2_payloads = {
        key: json.loads((RESEARCH_DIR / cfg["call2_fixture"]).read_text(encoding="utf-8"))
        for key, cfg in BUSINESSES.items()
    }
    stores: dict[str, dict[str, Any]] = {}
    ops: dict[str, dict[str, Any]] = {}
    user_runs_completed: dict[str, int] = {}
    call1_clients: dict[str, _FakeCall1Client] = {}
    call2_clients: dict[str, _FakeCall2Client] = {}
    state: dict[str, Any] = {"live_leaks": []}

    def _get_store(uid: str) -> dict[str, Any]:
        if uid not in stores:
            stores[uid] = {"owner_id": uid, "version": 1, "document": {}}
        return stores[uid]

    async def fake_resolve(
        request: Any, _response: Any = None, *, require_verified: bool = False
    ) -> AccountSession | None:
        uid = request.cookies.get("muse_e2e_user")
        if not uid:
            if require_verified:
                raise HTTPException(401, "Sign in required")
            return None
        return AccountSession(
            user_id=uid,
            email=f"{uid}@example.test",
            email_verified=True,
            access_token=f"tok-{uid}",
            session_id=f"sess-{uid}",
        )

    async def fake_load(session: AccountSession) -> dict[str, Any]:
        return copy.deepcopy(_get_store(session.user_id))

    async def fake_save(
        session: AccountSession,
        doc: dict[str, Any],
        *,
        expected_version: int | None = None,
        expected_owner: str | None = None,
    ) -> dict[str, Any]:
        if expected_owner and expected_owner != session.user_id:
            raise HTTPException(403, "Workspace owner mismatch")
        slot = _get_store(session.user_id)
        if expected_version is not None and int(slot["version"]) != int(expected_version):
            raise HTTPException(409, "Version conflict")
        slot["document"] = copy.deepcopy(doc)
        slot["version"] = int(slot["version"]) + 1
        return copy.deepcopy(slot)

    async def fake_snapshot(session: AccountSession | None) -> dict[str, Any]:
        if session is None:
            return {"configured": True, "user": None, "usage": None, "live_available": False}
        used = user_runs_completed.get(session.user_id, 0)
        remaining = max(0, 3 - used)
        return {
            "configured": True,
            "user": {"id": session.user_id, "email": session.email, "email_verified": True},
            "usage": {"plan": "trial", "used": used, "limit": 3, "remaining": remaining},
            "runs_remaining": remaining,
            "live_available": False,
        }

    async def fake_authorize(
        user_id: str, ip_hash: str, req_id: str, session_id: str | None = None
    ) -> str:
        op_id = f"op-{user_id}-{len(ops) + 1}"
        ops[op_id] = {"user_id": user_id, "status": "open"}
        return op_id

    async def fake_finish(status: str, *, operation_id: str | None = None, **_kw: Any) -> None:
        if not operation_id or operation_id not in ops:
            return
        entry = ops[operation_id]
        entry["status"] = status
        if status == "completed":
            uid = entry["user_id"]
            user_runs_completed[uid] = user_runs_completed.get(uid, 0) + 1

    async def fake_scan(primary_url: str, **kwargs: Any) -> Any:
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

    async def fake_verify_similar(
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
            slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:24]
            verified.append(
                VerifiedSimilarBusiness(
                    id=f"similar-{idx}-{slug}",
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

    async def wrapped_run_market(*args: Any, **kwargs: Any) -> Any:
        uid = str(kwargs.get("user_id") or "")
        biz = (
            _business_key_for_user(uid)
            if uid
            else _business_key_for_url(str(kwargs.get("website_url") or ""))
        )
        client = call1_clients.setdefault(uid, _FakeCall1Client(call1_payloads[biz]))
        return await real_run_market(*args, **kwargs, client=client)

    async def wrapped_run_posts(*args: Any, **kwargs: Any) -> Any:
        uid = str(kwargs.get("user_id") or "")
        biz = _business_key_for_user(uid)
        client = call2_clients.setdefault(uid, _FakeCall2Client(call2_payloads[biz]))
        return await real_run_posts(*args, **kwargs, client=client)

    async def _no_crawl(*_a: Any, **_kw: Any) -> tuple[list[Any], list[str]]:
        return [], []

    async def _noop_admit() -> None:
        return None

    async def _guard_live(*args: Any, **kwargs: Any) -> None:
        state["live_leaks"].append((args, kwargs))
        raise AssertionError("Unexpected live Muse call")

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
        "src.api.daily_brief",
        "src.api.outcomes",
        "src.api.digest_email",
        "src.api.intel",
        "src.api.billing",
        "src.api.media",
        "src.api.profile",
        "src.api.setup_steps",
        "src.api.campaigns",
        "src.api.starter_posts",
        "src.services.accounts",
        "src.services.daily_brief",
        "src.services.digest_preview",
        "src.services.outcomes",
        "src.services.campaigns",
        "src.services.starter_posts",
    ):
        module = importlib.import_module(mod_name)
        for attr, fake in fakes.items():
            if hasattr(module, attr):
                mp.setattr(module, attr, fake)

    install_setup_ledger(mp)
    mp.setattr("src.services.usage_meter.authorize_operation", fake_authorize)
    mp.setattr("src.services.usage_meter.finish_operation", fake_finish)
    mp.setattr("src.api.profile.reserve_scan_crawls", lambda *_a, **_kw: None)
    mp.setattr("src.api.profile.scan_site_for_profile", fake_scan)
    mp.setattr("src.api.setup_steps.reserve_scan_crawls", lambda *_a, **_kw: None)
    mp.setattr("src.api.setup_steps.scan_guard.admit_scan_batch", _noop_admit)
    mp.setattr("src.services.research_run.verify_similar_businesses", fake_verify_similar)
    mp.setattr("src.api.setup_steps.run_market_research", wrapped_run_market)
    mp.setattr("src.api.setup_steps.run_first_posts", wrapped_run_posts)
    mp.setattr("src.api.intel.collect_entries", _no_crawl)
    mp.setattr("src.clients.meta.MetaClient.chat_structured", _guard_live)
    mp.setattr("src.clients.meta.MetaClient._create_chat_completion", _guard_live)
    mp.setattr("src.clients.meta.MetaClient.generate_image", _guard_live)
    mp.setattr("src.clients.meta.MetaClient.generate_image_workflow", _guard_live)

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                break
        except OSError:
            time.sleep(0.05)

    try:
        yield {
            "url": base_url,
            "stores": stores,
            "state": state,
            "photo_url": photo_url,
        }
    finally:
        server.should_exit = True
        thread.join(timeout=3)
        if route_added:
            app.router.routes[:] = [
                r for r in app.router.routes if getattr(r, "path", None) != "/_test_wl_photo.png"
            ]
        mp.undo()
        get_settings.cache_clear()


def test_whole_loop_version_pins() -> None:
    """Every edited asset carries its current ?v= token on every page that loads it."""
    index_html = (REPO_ROOT / "src/api/static/index.html").read_text(encoding="utf-8")
    welcome_html = (REPO_ROOT / "src/api/static/welcome.html").read_text(encoding="utf-8")
    today_html = (REPO_ROOT / "src/api/static/today.html").read_text(encoding="utf-8")
    profile_html = (REPO_ROOT / "src/api/static/profile.html").read_text(encoding="utf-8")

    assert "/static/demo-run.css?v=20261227-fp1" in index_html
    assert "/static/demo-run.js?v=20261227-fp1" in index_html
    assert "/static/welcome.js?v=20261227-fp1" in index_html
    assert "/static/welcome.css?v=20261227-fp1" in welcome_html
    assert "/static/welcome.js?v=20261227-fp1" in welcome_html
    assert "/static/today.css?v=20261227-fp1" in today_html
    assert "/static/today.js?v=20261227-fp1" in today_html
    assert "/static/campaign-workspace.js?v=20261226-recheck1" in profile_html
    assert ">Log how it did<" in today_html


def test_whole_loop_all_sellers_e2e(wl_server: dict[str, Any]) -> None:
    """Walk the full 6-step loop for art, services (375 + 1440), and author."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright Python runtime unavailable")

    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    today_utc_label = datetime.now(UTC).strftime("%b %-d")

    cases = [
        {
            "uid": "u-wl-art-375",
            "slug": "art-375",
            "width": 375,
            "height": 812,
            "site": "https://cedar-ridge-prints.test/",
            "pick_goal_radio": None,
            "expected_kind": "art",
            "expected_goal": "sales",
            "expected_goal_text": "more sales",
            "expected_channel": "instagram",
            "expected_channel_label": "Instagram",
            "edited_opening": "Misty Harbor Archival Print. Signed by hand in Portland this week.",
            "result_field": "orders",
            "result_count": 2,
            "expected_metric_text": "2 orders",
            "expected_next_change_snippet": "It brought in 2 orders.",
        },
        {
            "uid": "u-wl-services-375",
            "slug": "services-375",
            "width": 375,
            "height": 812,
            "site": "https://nplusalpha.com/",
            "pick_goal_radio": None,
            "expected_kind": "services",
            "expected_goal": "leads",
            "expected_goal_text": "more client inquiries",
            "expected_channel": "linkedin",
            "expected_channel_label": "LinkedIn",
            "edited_opening": "Funnel Velocity Calculator. See where B2B deals stall in two minutes.",
            "result_field": "inquiries",
            "result_count": 2,
            "expected_metric_text": "2 inquiries",
            "expected_next_change_snippet": "It brought in 2 inquiries.",
        },
        {
            "uid": "u-wl-services-1440",
            "slug": "services-1440",
            "width": 1440,
            "height": 900,
            "site": "https://nplusalpha.com/",
            "pick_goal_radio": None,
            "expected_kind": "services",
            "expected_goal": "leads",
            "expected_goal_text": "more client inquiries",
            "expected_channel": "linkedin",
            "expected_channel_label": "LinkedIn",
            "edited_opening": "Funnel Velocity Calculator. Map your quarterly pipeline bottleneck fast.",
            "result_field": "inquiries",
            "result_count": 2,
            "expected_metric_text": "2 inquiries",
            "expected_next_change_snippet": "It brought in 2 inquiries.",
        },
        {
            "uid": "u-wl-author-375",
            "slug": "author-375",
            "width": 375,
            "height": 812,
            "site": "https://claire-bennett-books.test/",
            "pick_goal_radio": "#demoGoal_subscribers",
            "expected_kind": "books",
            "expected_goal": "subscribers",
            "expected_goal_text": "more email subscribers",
            "expected_channel": "email",
            "expected_channel_label": "Newsletter",
            "edited_opening": "Lanterns at Low Tide. Join my monthly letter for chapter notes.",
            "result_field": "signups",
            "result_count": 3,
            "expected_metric_text": "3 new subscribers",
            "expected_next_change_snippet": "3 people signed up.",
        },
    ]

    script = with_cpu_throttle(
        f"""
import json, re
from urllib.parse import parse_qs, urlsplit
from playwright.sync_api import sync_playwright

BASE = {wl_server["url"]!r}
SHOT_DIR = {str(SHOT_DIR)!r}
TODAY_UTC = {today_utc_label!r}
CASES = json.loads({json.dumps(cases)!r})

MUSE_VERBS = (
    "can", "can't", "cannot", "could", "couldn't", "is", "checks", "reads",
    "finds", "prepares", "walks", "will", "did", "didn't", "does", "doesn't",
    "never", "understood", "returned", "finished", "took",
)
MUSE_VERB_RE = re.compile(
    r"\\bMuse\\s+(?:" + "|".join(re.escape(v) for v in MUSE_VERBS) + r")\\b",
    re.IGNORECASE,
)
ALLOWLIST = (
    re.compile(r"\\bMuse\\s+Growth\\s+Studio\\b"),
    re.compile(r"\\bMuse\\s+(?:Spark|Image|Vision)\\b"),
    re.compile(r"A live request sends it to Muse only when you choose to generate\\."),
)

FILLED_JS = '''(scopeSel) => {{
  const root = scopeSel ? document.querySelector(scopeSel) : document;
  if (!root) return [];
  return Array.from(root.querySelectorAll(
    'button, a[class*="btn"], a[class*="primary"], .first-move-btn, .demo-entry-submit'
  ))
    .filter((b) => !b.closest('header') && !b.closest('dialog:not([open])') && !b.hasAttribute('aria-pressed'))
    .filter((b) => {{
      const r = b.getBoundingClientRect();
      const s = getComputedStyle(b);
      return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
    }})
    .filter((b) => {{
      const bg = getComputedStyle(b).backgroundColor;
      const m = (bg.match(/[0-9.]+/g) || []).map(Number);
      const [r, g, bl, a = 1] = m;
      return a > 0 && !(r > 235 && g > 235 && bl > 235);
    }})
    .map((b) => b.id || b.textContent.trim().slice(0, 40));
}}'''

def audit_view(page, label, width, *, max_filled=1, scope=None, expected_filled=None):
    # Clear pointer hover so outlined hover states do not masquerade as filled primary buttons.
    page.mouse.move(0, 0)
    page.wait_for_timeout(40)
    overflow = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    assert overflow <= 1, f"{{label}} overflow={{overflow}}px at width={{width}}"

    body_text = page.evaluate("() => (document.body.innerText || '')")
    assert "\\u2014" not in body_text, f"{{label}} contains em dash in visible text"
    for m in MUSE_VERB_RE.finditer(body_text):
        line_start = body_text.rfind("\\n", 0, m.start()) + 1
        line_end = body_text.find("\\n", m.end())
        line = body_text[line_start : (len(body_text) if line_end == -1 else line_end)]
        allowed = any(
            (am.start() <= m.start() - line_start <= am.end()) or ("sends it to Muse only" in pat.pattern and pat.search(line))
            for pat in ALLOWLIST
            for am in pat.finditer(line)
        )
        assert allowed, f"{{label}} used Muse as actor: {{line!r}}"

    # Every page offers at least one visible clickable next step (no dead end).
    has_next = page.evaluate('''() => Array.from(document.querySelectorAll(':is(main, [role=main]) :is(a, button)')).some((el) => {{
      const r = el.getBoundingClientRect();
      const s = getComputedStyle(el);
      return !el.disabled && r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
    }})''')
    assert has_next, f"{{label}} has no visible next step"

    filled = page.evaluate(FILLED_JS, scope)
    if expected_filled is not None:
        assert set(filled) == set(expected_filled), f"{{label}} filled={{filled}}, expected={{expected_filled}}"
    elif max_filled is not None:
        assert len(filled) <= max_filled, f"{{label}} has {{len(filled)}} filled buttons (max {{max_filled}}): {{filled}}"
    return filled

def copy_words(page):
    # A text post has one button for its words, the main one. The others also offer "Copy text".
    copy = page.locator("#copyOnly")
    (copy if copy.is_visible() else page.locator("#getPost")).click()

def assert_no_uncounted_zeros(text, label, reported_field):
    forbidden = []
    if reported_field != "orders":
        forbidden.append("0 orders")
    if reported_field != "inquiries":
        forbidden.append("0 inquiries")
    if reported_field != "signups":
        forbidden.append("0 new subscribers")
    forbidden.extend(["0 clicks", "0 reached", "$0 revenue", "0 bookings"])
    lower = text.lower()
    for bad in forbidden:
        assert bad not in lower, f"{{label}} showed uncounted metric as zero ({{bad!r}}): {{text!r}}"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for case in CASES:
            slug = case["slug"]
            width = case["width"]
            height = case["height"]
            uid = case["uid"]

            ctx = browser.new_context(viewport={{"width": width, "height": height}})
            ctx.add_init_script(
                "Object.defineProperty(navigator, 'clipboard', "
                "{{ value: {{ writeText: async (t) => {{ window.__lastCopied = t; }} }}, configurable: true }});"
            )
            page = ctx.new_page()
            page_errors = []
            console_errors_pre_setup = []
            console_errors_post_setup = []
            server_5xx = []
            setup_finished = [False]

            page.on("pageerror", lambda e: page_errors.append(str(e)))
            def on_console(m):
                if m.type == "error":
                    if setup_finished[0]:
                        console_errors_post_setup.append(m.text)
                    else:
                        console_errors_pre_setup.append(m.text)
            page.on("console", on_console)
            page.on("response", lambda r: server_5xx.append((r.status, r.url)) if r.status >= 500 else None)
            page.route(
                lambda u: not u.startswith(BASE) and not u.startswith("data:") and not u.startswith("blob:"),
                lambda r: r.abort(),
            )

            # ---- STEP 1: Guest home (/) ----
            page.goto(BASE + "/", wait_until="networkidle", timeout=20000)
            audit_view(page, f"{{slug}}:1a-guest-entry", width, expected_filled=["demoRunBtn"])

            page.fill("#demoShopUrlInput", case["site"])
            page.click("#demoRunBtn")
            page.wait_for_selector("#demoPreviewCard", state="visible", timeout=15000)
            if case["pick_goal_radio"]:
                page.check(case["pick_goal_radio"])
            page.fill("#demoPreviewOpening", case["edited_opening"])
            audit_view(page, f"{{slug}}:1b-guest-preview", width, expected_filled=["demoSaveStarterBtn"])
            page.screenshot(path=f"{{SHOT_DIR}}/{{slug}}-1-guest-preview.png")

            page.click("#demoSaveStarterBtn")
            handoff = page.evaluate("() => JSON.parse(localStorage.getItem('muse.signup_handoff.v1'))")
            assert handoff and handoff["from"] == "home_starter", handoff
            assert handoff["goal"] == case["expected_goal"], handoff

            # ---- STEP 2: Sign up and setup (/welcome) ----
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
            ctx.add_init_script("try {{ localStorage.setItem('muse.autoimport.tried.v1:" + uid + "', 'today,create'); }} catch (_) {{}}")
            page.goto(BASE + "/welcome", wait_until="networkidle", timeout=20000)
            page.wait_for_selector("#wkStarterPanel[data-state=confirm]", state="visible", timeout=15000)
            confirm_text = page.locator("#wkStarterPanel").inner_text()
            assert "Did you make a starter post in this browser?" in confirm_text, confirm_text
            assert case["edited_opening"] not in confirm_text, "Starter words leaked before confirmation"
            audit_view(page, f"{{slug}}:2a-welcome-confirm", width, expected_filled=["wkStarterYes"])

            # Yes is the whole answer: setup reads the site their post came from without asking again.
            with page.expect_response(lambda r: r.url.endswith("/api/v1/profile/scan"), timeout=15000) as read:
                page.click("#wkStarterYes")
            assert urlsplit(read.value.request.post_data_json["website_url"]).hostname == urlsplit(case["site"]).hostname
            page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
            page.wait_for_selector("#wkStarterPanel[data-state=review]", state="visible", timeout=10000)
            review_text = page.locator("#wkStarterPanel").inner_text()
            assert case["edited_opening"] in review_text, review_text
            checked_kind = page.evaluate("() => document.querySelector('input[name=wkKind]:checked')?.value || null")
            assert checked_kind == case["expected_kind"], (slug, checked_kind, case["expected_kind"])
            audit_view(page, f"{{slug}}:2b-welcome-review", width, expected_filled=["wkStartMarketBtn"])
            page.screenshot(path=f"{{SHOT_DIR}}/{{slug}}-2-welcome-review.png")

            # ---- STEP 4a: Open starter in Create -> Copy -> I posted this ----
            page.click("#wkStarterOpenCreate")
            page.wait_for_url("**/today**", timeout=15000)
            page.wait_for_function(
                "() => window.museDailySnapshot?.().source === 'From your starter post'",
                timeout=15000,
            )
            starter_words = page.input_value("#postHook") + " " + page.input_value("#postCaption")
            assert case["edited_opening"][:25] in starter_words, starter_words
            assert page.evaluate("() => location.search") == "", "Starter query param should be dropped"
            audit_view(page, f"{{slug}}:4a-starter-in-create", width, expected_filled=["getPost"])

            page.check("#reviewed")
            copy_words(page)
            page.wait_for_function(
                "() => document.getElementById('postedStatus')?.dataset?.postState === 'copied'",
                timeout=10000,
            )
            assert re.search("Post copied|Text ready", page.locator("#notice").inner_text())

            with page.expect_response(lambda r: r.url.endswith("/api/v1/starter-posts") and r.status == 200, timeout=15000) as starter_saved:
                page.click("#markPosted")
            starter_body = starter_saved.value.request.post_data_json
            assert set(starter_body) == {{"flow_id", "title", "channel", "expected_owner", "starter_goal"}}
            assert starter_body["starter_goal"] == handoff["starter"]["goal"], starter_body
            starter_id = starter_saved.value.json()["post_id"]
            page.wait_for_function(
                "() => document.getElementById('postedStatus')?.dataset?.postState === 'posted'",
                timeout=10000,
            )
            starter_log = page.locator("#logResultLink")
            starter_log.wait_for(state="visible", timeout=10000)
            assert starter_log.inner_text().strip() == "Log how it did", starter_log.inner_text()
            starter_q = parse_qs(urlsplit(starter_log.get_attribute("href") or "").query)
            assert starter_q.get("post") == [starter_id] and "campaign" not in starter_q, starter_q
            page.screenshot(path=f"{{SHOT_DIR}}/{{slug}}-3-starter-in-create.png")

            # ---- STEP 3: Setup research (/welcome) -> Market -> Campaign ----
            page.goto(BASE + "/welcome", wait_until="networkidle", timeout=20000)
            # Coming back opens what we read, not the link box.
            page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
            goal_banner = page.locator("#wkProfileGoalBanner").inner_text()
            assert case["expected_goal_text"] in goal_banner, (slug, goal_banner)
            audit_view(page, f"{{slug}}:3a-welcome-profile", width, max_filled=1)

            page.click("#wkStartMarketBtn")
            page.wait_for_selector("#wkScreenMarket:not([hidden])", timeout=15000)
            page.wait_for_selector("#wkOfferCard .wk-offer-card", state="visible", timeout=15000)
            assert page.locator("#wkStarterPanel").is_hidden(), "Starter panel should hide once setup moves to Market"
            presets_text = page.locator("#wkResearchPresets").inner_text()
            assert case["expected_goal_text"] in presets_text, (slug, presets_text)
            if case["expected_channel"] == "email":
                assert "Newsletter." in presets_text, presets_text
                assert "Email newsletter" not in presets_text, presets_text
            audit_view(page, f"{{slug}}:3b-welcome-market", width, max_filled=1)

            page.click("#wkToAudiencesBtn")
            page.wait_for_selector("#wkScreenAudiences:not([hidden])", timeout=15000)
            audit_view(page, f"{{slug}}:3c-welcome-audiences", width, expected_filled=["wkStartPostsBtn"])

            with page.expect_response(lambda r: "/api/v1/onboarding/build" in r.url and r.status == 200, timeout=15000):
                page.click("#wkStartPostsBtn")
            page.wait_for_selector("#wkScreenPosts:not([hidden])", timeout=15000)
            page.wait_for_selector("#wkPostsList .wk-post-card", timeout=15000)
            assert page.locator("#wkStarterPanel").count() == 0, "Starter panel should be removed after setup completes"
            setup_finished[0] = True
            audit_view(page, f"{{slug}}:3d-welcome-posts", width, max_filled=1)

            # Open Home from Step 4 Posts, then open Market via the stage bar and create a campaign
            page.click("#wkPostsOpenHomeBtn")
            page.wait_for_selector("#msStageBar:not([hidden])", timeout=15000)
            page.locator('#msStageBar .ms-stage-step[data-stage="market"]').click()
            page.wait_for_selector("#cwMarketOpportunities .cw-opp-card", state="visible", timeout=15000)
            # Market opportunity cards use outlined buttons so 3 cards do not create 3 filled primaries.
            audit_view(page, f"{{slug}}:3e-profile-market", width, max_filled=0, scope="#competitors")

            first_opp = page.locator("#cwMarketOpportunities .cw-opp-card").first
            first_aud_id = first_opp.get_attribute("data-audience-id")
            first_opp.locator(f'button[data-use-idea="{{first_aud_id}}"]').click()
            page.wait_for_selector(".cw-campaign-card", state="visible", timeout=15000)
            cmp_card = page.locator(".cw-campaign-card").first
            cmp_id = cmp_card.get_attribute("data-campaign-id")
            assert cmp_id and cmp_id.startswith("cmp_"), cmp_id
            audit_view(page, f"{{slug}}:3f-profile-campaign-new", width, max_filled=1, scope="#campaigns")

            # ---- STEP 4b: Campaign Post 1 in Create -> Copy -> I posted this ----
            primary_btn = cmp_card.locator("a[data-campaign-primary]")
            assert "post 1" in primary_btn.inner_text().lower()
            primary_btn.click()
            page.wait_for_function("() => Boolean(window.museDailySnapshot?.().setupPostId)", timeout=15000)
            post1_id = page.evaluate("() => window.museDailySnapshot().setupPostId")
            audit_view(page, f"{{slug}}:4b-campaign-post1-create", width, expected_filled=["getPost"])

            page.check("#reviewed")
            copy_words(page)
            page.wait_for_function(
                "() => document.getElementById('postedStatus')?.dataset?.postState === 'copied'",
                timeout=10000,
            )
            with page.expect_response(lambda r: "/api/v1/setup/posts/" in r.url and r.status == 200, timeout=15000):
                page.click("#markPosted")
            page.wait_for_function(
                "() => document.getElementById('postedStatus')?.dataset?.postState === 'posted'",
                timeout=10000,
            )
            assert "Marked posted. Log how it did" in page.locator("#notice").inner_text()
            log_link = page.locator("#logResultLink")
            log_link.wait_for(state="visible", timeout=10000)
            assert log_link.inner_text().strip() == "Log how it did", log_link.inner_text()
            log_q = parse_qs(urlsplit(log_link.get_attribute("href") or "").query)
            assert log_q.get("post") == [post1_id], log_q
            assert log_q.get("campaign") == [cmp_id], log_q

            # ---- STEP 5: Results (/progress) using round 10's stable ids, verified via API ----
            log_link.click()
            page.wait_for_url("**/progress**", timeout=15000)
            page.wait_for_selector('#pgLogForm[data-workspace-loaded="1"]', timeout=15000)
            assert page.locator("#pgLogModal").evaluate("d => d.open") is True
            assert page.locator("#pgGoalCount").get_attribute("data-goal-field") == case["result_field"]
            page.fill("#pgGoalCount", str(case["result_count"]))
            with page.expect_response(lambda r: r.url.endswith("/api/v1/outcomes") and r.request.method == "POST" and r.status == 200, timeout=15000):
                page.click("#pgSubmitBtn")
            page.wait_for_function("() => !document.getElementById('pgLogModal')?.open", timeout=10000)

            saved_outcomes = page.evaluate(
                '''async (ownerId) => {{
                    const r = await fetch('/api/v1/outcomes', {{ credentials: 'same-origin', headers: {{ 'X-Muse-Owner': ownerId }} }});
                    return await r.json();
                }}''',
                uid,
            )
            outcomes_list = saved_outcomes.get("outcomes") or []
            assert len(outcomes_list) == 1, outcomes_list
            o1 = outcomes_list[0]
            assert o1["post_id"] == post1_id, o1
            assert o1["campaign_id"] == cmp_id, o1
            assert o1["status"] == "reported", o1
            # This later post came from setup. It must keep its own campaign question.
            assert o1.get("starter_goal") is None, o1
            assert o1["measured"] == [case["result_field"]], o1
            assert o1[case["result_field"]] == case["result_count"], o1
            for other_field in ("orders", "inquiries", "bookings", "signups", "reach", "clicks", "revenue"):
                if other_field != case["result_field"]:
                    assert o1.get(other_field) is None, (other_field, o1)

            # ---- STEP 6a: Back on Home (/) ----
            page.goto(BASE + "/", wait_until="networkidle", timeout=20000)
            page.wait_for_selector("[data-home-next-change]", state="visible", timeout=15000)
            nc_home = page.locator("[data-home-next-change]").inner_text()
            assert case["expected_next_change_snippet"] in nc_home, (slug, nc_home)
            assert_no_uncounted_zeros(nc_home, f"{{slug}}:home-next-change", case["result_field"])

            res_row = page.locator('#firstMoveCard li[data-row="result"]').inner_text()
            assert case["expected_metric_text"] in res_row, (slug, res_row)
            assert f"On {{TODAY_UTC}}." in res_row, (slug, TODAY_UTC, res_row)
            assert_no_uncounted_zeros(res_row, f"{{slug}}:home-result-row", case["result_field"])
            audit_view(page, f"{{slug}}:6a-home-after-result", width, expected_filled=["thisWeekPostBtn"])
            page.screenshot(path=f"{{SHOT_DIR}}/{{slug}}-4-home-after-result.png")

            # ---- STEP 6b: Back on campaign card (/profile#campaigns) ----
            page.goto(BASE + "/profile#campaigns", wait_until="networkidle", timeout=20000)
            page.wait_for_selector(".cw-campaign-card", state="visible", timeout=15000)
            cmp_card = page.locator(".cw-campaign-card").first
            card_ev = cmp_card.locator("[data-campaign-evidence]").inner_text()
            assert case["expected_metric_text"] in card_ev, (slug, card_ev)
            assert TODAY_UTC in card_ev, (slug, TODAY_UTC, card_ev)
            assert case["expected_channel_label"] in card_ev, (slug, card_ev)
            assert_no_uncounted_zeros(card_ev, f"{{slug}}:card-evidence", case["result_field"])

            card_nc = cmp_card.locator("[data-campaign-next-change]").inner_text()
            assert case["expected_next_change_snippet"] in card_nc, (slug, card_nc)
            assert_no_uncounted_zeros(card_nc, f"{{slug}}:card-next-change", case["result_field"])
            audit_view(page, f"{{slug}}:6b-campaign-card-after-result", width, max_filled=1, scope="#campaigns")
            page.screenshot(path=f"{{SHOT_DIR}}/{{slug}}-5-campaign-card.png")

            # ---- STEP 6c: Open Post 2 of 3 in Create -> evidence box shows Post 1's result ----
            post2_btn = cmp_card.locator("a[data-campaign-primary]")
            assert "post 2" in post2_btn.inner_text().lower()
            post2_btn.click()
            page.wait_for_selector("#campaignPostEvidence", state="visible", timeout=15000)
            p2_ev = page.locator("#campaignPostEvidence").inner_text()
            assert case["expected_metric_text"] in p2_ev, (slug, p2_ev)
            assert TODAY_UTC in p2_ev, (slug, TODAY_UTC, p2_ev)
            assert "numbers not reported" not in p2_ev.lower(), (slug, p2_ev)
            assert_no_uncounted_zeros(p2_ev, f"{{slug}}:create-post2-evidence", case["result_field"])
            audit_view(page, f"{{slug}}:6c-create-post2-evidence", width, expected_filled=["getPost"])

            # ---- STEP 6d: Finish remaining setup drafts -> open campaign's next post (cpost_) ----
            page.evaluate(
                '''async ({{ ownerId, cmpId, field, count, ch }}) => {{
                    const wsResp = await fetch('/api/v1/account/workspace', {{ credentials: 'same-origin', headers: {{ 'X-Muse-Owner': ownerId }} }});
                    const ws = await wsResp.json();
                    const posts = ws.document?.preferences?.profile_meta?.research?.first_posts || [];
                    for (const p of posts.slice(1)) {{
                        await fetch(`/api/v1/setup/posts/${{encodeURIComponent(p.id)}}/posted`, {{
                            method: 'POST', credentials: 'same-origin',
                            headers: {{ 'Content-Type': 'application/json', 'X-Muse-Owner': ownerId }},
                            body: JSON.stringify({{ expected_owner: ownerId }}),
                        }});
                        const payload = {{
                            title: p.hook || 'Follow-up post',
                            channel: ch,
                            post_id: p.id,
                            campaign_id: cmpId,
                            status: 'reported',
                            measured: [field],
                            [field]: count,
                            expected_owner: ownerId,
                        }};
                        const res = await fetch('/api/v1/outcomes', {{
                            method: 'POST', credentials: 'same-origin',
                            headers: {{ 'Content-Type': 'application/json', 'X-Muse-Owner': ownerId }},
                            body: JSON.stringify(payload),
                        }});
                        if (!res.ok) throw new Error('Outcome save failed: ' + res.status);
                    }}
                }}''',
                {{
                    "ownerId": uid,
                    "cmpId": cmp_id,
                    "field": case["result_field"],
                    "count": case["result_count"],
                    "ch": case["expected_channel"],
                }},
            )

            page.goto(BASE + "/profile#campaigns", wait_until="networkidle", timeout=20000)
            page.wait_for_selector('.cw-campaign-card a[data-next-action="next_post"]', state="visible", timeout=15000)
            next_btn = page.locator('.cw-campaign-card a[data-next-action="next_post"]').first
            assert "next post" in next_btn.inner_text().lower()
            next_btn.click()
            page.wait_for_selector("#campaignPostGuide", state="visible", timeout=15000)
            page.wait_for_selector("#campaignPostEvidence", state="visible", timeout=15000)
            cpost_id = page.evaluate("() => window.museDailySnapshot?.().campaignPostId")
            assert cpost_id and cpost_id.startswith("cpost_"), cpost_id

            cpost_ev = page.locator("#campaignPostEvidence").inner_text()
            assert case["expected_metric_text"] in cpost_ev, (slug, cpost_ev)
            assert case["expected_channel_label"] in cpost_ev, (slug, cpost_ev)
            assert TODAY_UTC in cpost_ev, (slug, TODAY_UTC, cpost_ev)
            assert "numbers not reported" not in cpost_ev.lower(), (slug, cpost_ev)
            assert_no_uncounted_zeros(cpost_ev, f"{{slug}}:create-cpost-evidence", case["result_field"])
            audit_view(page, f"{{slug}}:6d-create-cpost-evidence", width, expected_filled=["getPost"])
            page.locator("#campaignPostEvidence").scroll_into_view_if_needed()
            page.screenshot(path=f"{{SHOT_DIR}}/{{slug}}-6-create-next-post-evidence.png")

            # Assertions on errors & server stability
            assert not server_5xx, f"{{slug}} had 5xx responses: {{server_5xx}}"
            assert not page_errors, f"{{slug}} had page errors: {{page_errors}}"
            assert not console_errors_post_setup, f"{{slug}} had console errors after setup: {{console_errors_post_setup}}"
            assert not console_errors_pre_setup, f"{{slug}} had console errors before setup: {{console_errors_pre_setup}}"
            ctx.close()
    finally:
        browser.close()

print("WHOLE_LOOP_ALL_SELLERS_OK")
"""
    )

    proc = subprocess.run(
        [pw_python, "-c", script],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "WHOLE_LOOP_ALL_SELLERS_OK" in proc.stdout
    assert wl_server["state"]["live_leaks"] == []


def test_create_evidence_shows_unknown_result_without_zeros_e2e(wl_server: dict[str, Any]) -> None:
    """When a seller logs 'I don't know yet' (status='unknown'), Create evidence says
    'numbers not known yet' and never displays any uncounted metric as 0."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright Python runtime unavailable")

    uid = "u-wl-art-375"
    slot = wl_server["stores"].setdefault(uid, {"owner_id": uid, "version": 1, "document": {}})
    # Seed a clean workspace with one campaign, one cpost_, and one status="unknown" outcome.
    saved_slot = copy.deepcopy(slot)
    cmp_id = "cmp_112233445566"
    cpost_id = "cpost_aabbccddeeff"
    slot["document"] = {
        "onboarding": {
            "business_name": "Cedar Ridge Prints",
            "business_type": "products",
            "creator_kind": "art",
            "goal": "sales",
            "shop_urls": ["https://cedar-ridge-prints.test/"],
            "completed_at": "2026-12-23T10:00:00Z",
        },
        "preferences": {
            "profile_meta": {
                "research": {
                    "market_completed_at": "2026-12-23T10:00:00Z",
                    "offer": {
                        "title": "Misty Harbor Archival Print",
                        "source_url": "https://cedar-ridge-prints.test/products/misty-harbor-print",
                    },
                    "audiences": [
                        {
                            "id": "aud-1",
                            "name": "Quiet living room decorators",
                            "what_to_make": "Show the print framed on a wall.",
                            "why_they_buy": "Calm coastal color palette.",
                        }
                    ],
                }
            }
        },
        "campaigns": [
            {
                "id": cmp_id,
                "audience_id": "aud-1",
                "audience_name": "Quiet living room decorators",
                "offer_ref": "Misty Harbor Archival Print",
                "channel": "instagram",
                "goal": "sales",
                "weekly_minutes": 30,
                "status": "active",
                "request_id": "cmp_req_11223344",
                "draft_ids": [],
                "created_at": "2026-12-23T10:05:00Z",
                "updated_at": "2026-12-23T10:05:00Z",
            }
        ],
        "campaign_posts": [
            {
                "id": cpost_id,
                "campaign_id": cmp_id,
                "request_id": f"next-{cmp_id}-0",
                "status": "draft",
                "channel": "instagram",
                "format": "feed",
                "offer_ref": "Misty Harbor Archival Print",
                "destination_url": "https://cedar-ridge-prints.test/products/misty-harbor-print",
                "hook": "Framed beside morning light",
                "caption": "Hand-signed archival print.",
                "cta": "See the print",
                "cell_match": "exact",
                "created_at": "2026-12-23T10:10:00Z",
                "updated_at": "2026-12-23T10:10:00Z",
            }
        ],
        "outcomes": [
            {
                "id": "out-unk-1",
                "date": "2026-12-23",
                "title": "Misty Harbor Archival Print",
                "channel": "instagram",
                "campaign_id": cmp_id,
                "status": "unknown",
                "measured": [],
            }
        ],
    }
    slot["version"] = int(slot["version"]) + 1

    script = with_cpu_throttle(
        f"""
from playwright.sync_api import sync_playwright

BASE = {wl_server["url"]!r}
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    ctx = browser.new_context(viewport={{"width": 375, "height": 812}})
    ctx.add_cookies([{{"name": "muse_e2e_user", "value": {uid!r}, "url": BASE}}])
    ctx.add_init_script("try {{ localStorage.setItem('muse.autoimport.tried.v1:{uid}', 'today,create'); }} catch (_) {{}}")
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.goto(BASE + "/today?from=campaign&campaign={cmp_id}&post={cpost_id}", wait_until="networkidle", timeout=20000)
    ev = page.locator("#campaignPostEvidence")
    ev.wait_for(state="visible", timeout=15000)
    text = ev.inner_text()
    assert "numbers not known yet" in text, text
    assert "numbers not reported" not in text, text
    for bad in ("0 orders", "0 clicks", "0 reached", "$0 revenue", "0 inquiries", "0 new subscribers"):
        assert bad not in text.lower(), text
    assert not errors, errors
    ctx.close()
    browser.close()
print("UNKNOWN_EVIDENCE_OK")
"""
    )

    try:
        proc = subprocess.run(
            [pw_python, "-c", script],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        assert "UNKNOWN_EVIDENCE_OK" in proc.stdout
    finally:
        slot.clear()
        slot.update(saved_slot)
