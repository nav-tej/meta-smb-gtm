# ruff: noqa: E501
"""Goal-specific Results UI (/progress) E2E and contract tests (Dec 22).

Verifies the goal-specific Results contract in `docs/launch/antigravity-goal-results-dec22.md`
against synthetic author, artist, and consultant workspaces at 375 px and 1440 px:

1. Campaign, post, and channel stay attached from valid links, while the goal comes only
   from the current owner's loaded workspace (never from a query string alone).
2. Leads with the campaign's main result first and separates email signups, qualified
   inquiries, bookings, orders (or copies sold for books), clicks, reach, and revenue.
3. Preserves explicit 0 vs unknown (blank), refuses blank/minutes-only submissions, and
   keeps "Check later" strictly non-submitting (zero POST, zero saved results, zero events).
4. Shows reported revenue and coverage honestly without ever turning unknown revenue into a
   loss or replacing a null `net_roi_usd` with local revenue minus plan cost.
5. Renders legacy v1 combined records recognizably without fabricating historical signups,
   inquiries, or bookings.
6. Shows deterministic, non-causal suggested next steps (including campaign return links)
   for clicks-with-zero-signups, unknown primary metric, zero clicks, and reported orders
   or bookings.
7. Protects retry idempotency (`request_id` reused on identical retry, deduplicated by
   outcome ID, rotated on edited submission), rejects stale links / mismatched owners /
   lossy old v1 server responses without losing the form, isolates cross-account switches,
   and adds zero extra page-load API calls.

Automatically uses the real v2 `/api/v1/outcomes` Python implementation whenever present
(`codex/goal-outcomes-dec22` merged), and uses an exact contract-faithful local v2 route
emulator when run standalone on `gemini/goal-results-dec22` before the combined merge.
"""

from __future__ import annotations

import copy
import os
import re
import socket
import subprocess
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
import uvicorn
from fastapi import HTTPException

from src.api.main import app
from src.models.outcome import Outcome
from src.services import campaigns as campaign_svc
from src.services.accounts import AccountSession
from tests.test_api_calls_per_page_e2e import _find_playwright_python

REPO_ROOT = Path(__file__).resolve().parents[1]
PROGRESS_HTML = REPO_ROOT / "src/api/static/progress.html"

METRICS = (
    "reach",
    "clicks",
    "signups",
    "qualified_inquiries",
    "bookings",
    "orders",
    "revenue",
)
REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def _synthetic_workspaces() -> dict[str, dict[str, Any]]:
    """Build synthetic author, artist, and consultant workspaces (no real third-party text)."""
    return {
        "author-sub": {
            "version": 4,
            "owner_id": "author-sub",
            "document": {
                "onboarding": {
                    "business_name": "Claire Bennett Books",
                    "business_type": "products",
                    "creator_kind": "books",
                    "website_url": "https://claire-bennett-books.test",
                    "shop_urls": ["https://claire-bennett-books.test"],
                    "completed": True,
                    "completed_at": "2026-12-10T10:00:00Z",
                },
                "preferences": {
                    "profile_meta": {
                        "research": {
                            "audiences": [
                                {
                                    "id": "aud-mystery",
                                    "name": "Mystery readers",
                                }
                            ],
                            "first_posts": [
                                {
                                    "id": "auth-post-1",
                                    "audience_id": "aud-mystery",
                                    "title": "Opening chapter",
                                    "channel": "instagram",
                                    "posted": True,
                                    "posted_at": "2026-12-18T12:00:00Z",
                                },
                                {
                                    "id": "auth-post-2",
                                    "audience_id": "aud-mystery",
                                    "title": "Reader Q&A",
                                    "channel": "instagram",
                                    "posted": True,
                                    "posted_at": "2026-12-19T12:00:00Z",
                                },
                            ],
                            "past_posts": [],
                        }
                    }
                },
                "campaigns": [
                    {
                        "id": "cmp_1111111111aa",
                        "audience_id": "aud-mystery",
                        "audience_name": "Mystery readers",
                        "offer_ref": "Chapter one sample",
                        "channel": "instagram",
                        "goal": "subscribers",
                        "weekly_minutes": 30,
                        "draft_ids": ["auth-post-1", "auth-post-2"],
                        "destinations": [],
                        "status": "active",
                        "request_id": "req_auth_cmp_01",
                        "research_rev": "rev_1",
                        "created_at": "2026-12-15T10:00:00Z",
                        "updated_at": "2026-12-15T10:00:00Z",
                    }
                ],
                "outcomes": [
                    {
                        "id": "legacy_auth_1",
                        "title": "Earlier book note",
                        "date": "2026-12-12",
                        "channel": "facebook_feed",
                        "minutes": 15,
                        "clicks": 11,
                        "orders": 1,
                        "revenue": 18.0,
                        "created_at": "2026-12-12T15:00:00Z",
                    }
                ],
            },
        },
        "artist-ord": {
            "version": 4,
            "owner_id": "artist-ord",
            "document": {
                "onboarding": {
                    "business_name": "Cedar Ridge Prints",
                    "business_type": "products",
                    "creator_kind": "art",
                    "website_url": "https://cedar-ridge-prints.test",
                    "shop_urls": ["https://cedar-ridge-prints.test"],
                    "completed": True,
                    "completed_at": "2026-12-10T10:00:00Z",
                },
                "preferences": {
                    "profile_meta": {
                        "research": {
                            "audiences": [
                                {
                                    "id": "aud-kitchen",
                                    "name": "Kitchen print buyers",
                                }
                            ],
                            "first_posts": [
                                {
                                    "id": "art-post-3",
                                    "audience_id": "aud-kitchen",
                                    "title": "Ceramic mug studio pin",
                                    "channel": "pinterest",
                                    "posted": True,
                                    "posted_at": "2026-12-18T12:00:00Z",
                                }
                            ],
                            "past_posts": [],
                        }
                    }
                },
                "campaigns": [
                    {
                        "id": "cmp_a1b2c3d4e5f6",
                        "audience_id": "aud-kitchen",
                        "audience_name": "Kitchen print buyers",
                        "offer_ref": "Speckled stoneware mug",
                        "channel": "pinterest",
                        "goal": "sales",
                        "weekly_minutes": 30,
                        "draft_ids": ["art-post-3"],
                        "destinations": [],
                        "status": "active",
                        "request_id": "req_art_cmp_01",
                        "research_rev": "rev_1",
                        "created_at": "2026-12-15T10:00:00Z",
                        "updated_at": "2026-12-15T10:00:00Z",
                    }
                ],
                "outcomes": [],
            },
        },
        "consult-lead": {
            "version": 4,
            "owner_id": "consult-lead",
            "document": {
                "onboarding": {
                    "business_name": "North Star Advisory",
                    "business_type": "services",
                    "creator_kind": "services",
                    "website_url": "https://northstar-advisory.test",
                    "shop_urls": ["https://northstar-advisory.test"],
                    "completed": True,
                    "completed_at": "2026-12-10T10:00:00Z",
                },
                "preferences": {
                    "profile_meta": {
                        "research": {
                            "audiences": [
                                {
                                    "id": "aud-founders",
                                    "name": "B2B SaaS founders",
                                }
                            ],
                            "first_posts": [
                                {
                                    "id": "svc-post-1",
                                    "audience_id": "aud-founders",
                                    "title": "Pipeline review checklist",
                                    "channel": "linkedin",
                                    "posted": True,
                                    "posted_at": "2026-12-18T12:00:00Z",
                                }
                            ],
                            "past_posts": [],
                        }
                    }
                },
                "campaigns": [
                    {
                        "id": "cmp_2222222222bb",
                        "audience_id": "aud-founders",
                        "audience_name": "B2B SaaS founders",
                        "offer_ref": "30-minute pipeline audit",
                        "channel": "linkedin",
                        "goal": "leads",
                        "weekly_minutes": 30,
                        "draft_ids": ["svc-post-1"],
                        "destinations": [],
                        "status": "active",
                        "request_id": "req_svc_cmp_01",
                        "research_rev": "rev_1",
                        "created_at": "2026-12-15T10:00:00Z",
                        "updated_at": "2026-12-15T10:00:00Z",
                    }
                ],
                "outcomes": [
                    {
                        "id": "legacy_svc_1",
                        "title": "Old LinkedIn post",
                        "date": "2026-12-11",
                        "channel": "linkedin",
                        "minutes": 20,
                        "clicks": 7,
                        "orders": 1,
                        "created_at": "2026-12-11T16:00:00Z",
                    }
                ],
            },
        },
    }


def _v2_summarize(records: list[dict[str, Any]], plan_cost_usd: float = 12.0) -> dict[str, Any]:
    """Mirror codex/goal-outcomes-dec22 summarize_outcomes for standalone UI testing."""
    moves_count = len(records)
    reported_counts: dict[str, int] = {}
    totals: dict[str, int | float | None] = {}
    for key in METRICS:
        vals = [r[key] for r in records if r.get(key) is not None]
        reported_counts[key] = len(vals)
        totals[key] = sum(vals) if vals or not records else None
    rev = totals["revenue"]
    total_rev = round(float(rev), 2) if rev is not None else None
    net_roi = (
        round(total_rev - plan_cost_usd, 2)
        if moves_count and reported_counts["revenue"] == moves_count and total_rev is not None
        else None
    )
    return {
        "moves_count": moves_count,
        "total_revenue_usd": total_rev,
        "total_minutes": sum(int(r.get("minutes") or 15) for r in records),
        "total_reach": totals["reach"],
        "total_clicks": totals["clicks"],
        "total_orders": totals["orders"],
        "total_signups": totals["signups"],
        "total_qualified_inquiries": totals["qualified_inquiries"],
        "total_bookings": totals["bookings"],
        "reported_counts": reported_counts,
        "plan_cost_usd": plan_cost_usd,
        "net_roi_usd": net_roi,
        "has_logged_result": moves_count > 0,
    }


def _normalize_stored_v2(raw: dict[str, Any]) -> dict[str, Any]:
    """Mirror codex/goal-outcomes-dec22 Outcome serialization (missing -> None, version 1 default)."""
    return {
        "id": raw.get("id") or str(uuid4()),
        "title": raw["title"],
        "date": raw.get("date") or datetime.now(UTC).date().isoformat(),
        "channel": raw.get("channel") or "site",
        "minutes": raw["minutes"] if raw.get("minutes") is not None else 15,
        "metrics_version": raw.get("metrics_version", 1),
        "primary_metric": raw.get("primary_metric"),
        "reach": raw.get("reach"),
        "clicks": raw.get("clicks"),
        "signups": raw.get("signups"),
        "qualified_inquiries": raw.get("qualified_inquiries"),
        "bookings": raw.get("bookings"),
        "orders": raw.get("orders"),
        "revenue": raw.get("revenue"),
        "request_id": raw.get("request_id"),
        "notes": raw.get("notes"),
        "post_id": raw.get("post_id"),
        "campaign_id": raw.get("campaign_id"),
        "created_at": raw.get("created_at") or datetime.now(UTC).isoformat(),
    }


def test_progress_html_static_goal_results_contract() -> None:
    """progress.html keeps pinned metadata/copy rules and exposes goal-specific controls."""
    html = PROGRESS_HTML.read_text(encoding="utf-8")
    assert "<title>Progress | Muse Growth Studio</title>" in html
    assert "—" not in html, "Em dash found in progress.html"
    assert "Moves Completed" in html
    assert "Logged Revenue" in html
    assert "Transparent ROI Rule" in html
    assert "Log one result to see your ROI" in html
    for elem_id in (
        'id="pgFormPrimaryMetric"',
        'id="pgPrimaryQuestion"',
        'id="pgPrimarySlot"',
        'id="pgFormSignups"',
        'id="pgFormQualifiedInquiries"',
        'id="pgFormBookings"',
        'id="pgFormOrders"',
        'id="pgFormOrdersLabel"',
        'id="pgFormClicks"',
        'id="pgFormReach"',
        'id="pgFormRevenue"',
        'id="pgFormNotes"',
        'id="pgCheckLaterBtn"',
        'id="pgDeferredBanner"',
        'id="pgNextActionCard"',
        'id="pgReportedSummary"',
    ):
        assert elem_id in html, f"Missing {elem_id} in progress.html"


@pytest.fixture
def goal_results_server(monkeypatch: pytest.MonkeyPatch):
    """Run local 127.0.0.1 FastAPI server for author, artist, and consultant accounts.

    Uses real `src.api.outcomes` directly when the v2 Outcome model is present; otherwise
    registers a local v2-contract shim matching `codex/goal-outcomes-dec22` so this branch
    can verify full v2 behavior before the combined merge without modifying Python app files.
    """
    stores = _synthetic_workspaces()
    users = {
        uid: AccountSession(
            user_id=uid,
            email=f"{uid}@example.test",
            email_verified=True,
            access_token=f"tok-{uid}",
            session_id=None,
        )
        for uid in stores
    }
    has_real_v2 = "metrics_version" in Outcome.model_fields

    async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = False):
        uid = request.cookies.get("muse_e2e_user")
        acc = users.get(uid) if uid else None
        if acc is None:
            if require_verified:
                raise HTTPException(401, "Sign in required")
            return None
        return acc

    async def fake_snapshot(account: AccountSession | None) -> dict[str, Any]:
        if account is None:
            return {"configured": True, "user": None, "usage": None, "live_available": False}
        return {
            "configured": True,
            "user": {"id": account.user_id, "email": account.email, "email_verified": True},
            "usage": {"plan": "starter", "used": 0, "limit": 3, "remaining": 3},
            "runs_remaining": 3,
            "live_available": False,
        }

    async def fake_load(account: AccountSession) -> dict[str, Any]:
        return copy.deepcopy(stores[account.user_id])

    async def fake_save(
        account: AccountSession,
        doc: dict[str, Any],
        expected_version: int | None = None,
        expected_owner: str | None = None,
    ) -> dict[str, Any]:
        if expected_owner and expected_owner != account.user_id:
            raise HTTPException(409, "Account mismatch")
        slot = stores[account.user_id]
        if expected_version is not None and expected_version != slot["version"]:
            raise HTTPException(409, "Workspace version conflict")
        slot["document"] = copy.deepcopy(doc)
        slot["version"] += 1
        return copy.deepcopy(slot)

    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("META_MODEL_API_KEY", "")
    monkeypatch.setenv("DEMO_KEY", "")

    for mod in (
        "src.api.accounts",
        "src.api.campaigns",
        "src.api.outcomes",
        "src.api.onboarding",
        "src.api.preferences",
        "src.api.seller_memory",
        "src.services.accounts",
        "src.services.outcomes",
    ):
        monkeypatch.setattr(f"{mod}.resolve_account", fake_resolve, raising=False)
        monkeypatch.setattr(f"{mod}.snapshot", fake_snapshot, raising=False)
        monkeypatch.setattr(f"{mod}.load_workspace", fake_load, raising=False)
        monkeypatch.setattr(f"{mod}.save_workspace", fake_save, raising=False)

    # Stand-in v2 route layer ONLY when running before codex/goal-outcomes-dec22 is merged.
    from starlette.requests import Request
    from starlette.responses import JSONResponse

    async def v2_get_outcomes(request: Request) -> JSONResponse:
        acc = await fake_resolve(request, require_verified=False)
        if not acc:
            return JSONResponse({"outcomes": [], "summary": _v2_summarize([], 0.0)})
        owner_hdr = request.headers.get("x-muse-owner")
        if owner_hdr and owner_hdr != acc.user_id:
            return JSONResponse(
                {"detail": "Signed-in account changed. Reload and try again."}, status_code=409
            )
        ws = await fake_load(acc)
        raw = list((ws.get("document") or {}).get("outcomes") or [])
        records = [_normalize_stored_v2(item) for item in raw if isinstance(item, dict)]
        return JSONResponse({"outcomes": records, "summary": _v2_summarize(records, 12.0)})

    async def v2_post_outcomes(request: Request) -> JSONResponse:
        acc = await fake_resolve(request, require_verified=True)
        assert acc is not None
        owner_hdr = request.headers.get("x-muse-owner")
        if not owner_hdr or owner_hdr != acc.user_id:
            return JSONResponse(
                {"detail": "Signed-in account changed. Reload and try again."}, status_code=409
            )
        body = await request.json()
        if not isinstance(body, dict):
            return JSONResponse({"detail": "Invalid body"}, status_code=422)
        mv = body.get("metrics_version", 1)
        if mv != 2:
            return JSONResponse(
                {"detail": "Use metrics_version 2 for goal-specific results."}, status_code=422
            )
        pm = body.get("primary_metric")
        if pm not in METRICS:
            return JSONResponse(
                {"detail": "Choose a goal and report at least one measurement."},
                status_code=422,
            )
        for key in METRICS:
            val = body.get(key)
            if val is None:
                continue
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                return JSONResponse(
                    {"detail": "Enter a number or leave this measurement blank."},
                    status_code=422,
                )
            if val < 0:
                return JSONResponse({"detail": "Values must be 0 or higher."}, status_code=422)
            if key != "revenue" and not isinstance(val, int):
                return JSONResponse({"detail": "Counts must be whole numbers."}, status_code=422)
        if all(body.get(key) is None for key in METRICS):
            return JSONResponse(
                {"detail": "Choose a goal and report at least one measurement."},
                status_code=422,
            )
        req_id = body.get("request_id")
        if req_id is not None and (not isinstance(req_id, str) or not REQUEST_ID_RE.match(req_id)):
            return JSONResponse({"detail": "Invalid request_id"}, status_code=422)

        ws = await fake_load(acc)
        doc = dict(ws.get("document") or {})
        raw_list = list(doc.get("outcomes") or [])
        candidate = _normalize_stored_v2(
            {
                **body,
                "id": str(uuid4()),
                "created_at": datetime.now(UTC).isoformat(),
            }
        )
        if req_id:
            for row in raw_list:
                if isinstance(row, dict) and row.get("request_id") == req_id:
                    prior = _normalize_stored_v2(row)
                    cmp_keys = [k for k in prior if k not in {"id", "created_at", "date"}]
                    if any(prior[k] != candidate[k] for k in cmp_keys):
                        return JSONResponse(
                            {"detail": "This submission was already used for a different result."},
                            status_code=409,
                        )
                    records = [_normalize_stored_v2(r) for r in raw_list if isinstance(r, dict)]
                    return JSONResponse({"outcome": prior, "summary": _v2_summarize(records, 12.0)})

        req_post = body.get("post_id")
        req_cmp = body.get("campaign_id")
        known_post = campaign_svc.known_post_id(doc, req_post)
        known_cmp = campaign_svc.known_campaign_id(doc, req_cmp)
        if (known_post, known_cmp) != (req_post, req_cmp):
            return JSONResponse(
                {"detail": "This post or campaign changed. Reopen it before saving."},
                status_code=409,
            )
        if known_post and known_cmp:
            posts = campaign_svc.first_posts(doc)
            cmp_obj = next((c for c in campaign_svc.campaigns(doc) if c.id == known_cmp), None)
            if not cmp_obj or not any(
                str(p.get("id")) == known_post for p in campaign_svc.campaign_drafts(cmp_obj, posts)
            ):
                return JSONResponse(
                    {"detail": "Reopen this post from its campaign before saving."},
                    status_code=409,
                )

        stored_row = {k: v for k, v in candidate.items() if v is not None}
        stored_row.setdefault("notes", None)
        raw_list.append(stored_row)
        doc["outcomes"] = raw_list
        await fake_save(
            acc,
            doc,
            expected_version=ws["version"],
            expected_owner=acc.user_id,
        )
        records = [_normalize_stored_v2(r) for r in raw_list if isinstance(r, dict)]
        return JSONResponse({"outcome": candidate, "summary": _v2_summarize(records, 12.0)})

    async def asgi_shim(scope: Any, receive: Any, send: Any) -> None:
        if (
            not has_real_v2
            and scope.get("type") == "http"
            and scope.get("path") == "/api/v1/outcomes"
        ):
            method = scope.get("method", "").upper()
            req = Request(scope, receive=receive)
            if method == "GET":
                resp = await v2_get_outcomes(req)
                await resp(scope, receive, send)
                return
            if method == "POST":
                try:
                    resp = await v2_post_outcomes(req)
                except HTTPException as exc:
                    resp = JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
                await resp(scope, receive, send)
                return
        await app(scope, receive, send)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    served_app: Any = app if has_real_v2 else asgi_shim
    server = uvicorn.Server(
        uvicorn.Config(served_app, host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(80):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                break
        except OSError:
            time.sleep(0.05)

    try:
        yield f"http://127.0.0.1:{port}", stores, has_real_v2
    finally:
        server.should_exit = True
        thread.join(timeout=3)


def test_goal_specific_results_full_matrix_e2e(goal_results_server: Any) -> None:
    """Exercise author, artist, consultant, failure, retry, legacy, and account-switch paths at 375 and 1440 px."""
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    base_url, stores, has_real_v2 = goal_results_server
    shot_dir = os.environ.get("MUSE_GOAL_RESULTS_SHOT_DIR", "")

    script = f"""
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlencode
from playwright.sync_api import sync_playwright

BASE = {base_url!r}
SHOT_DIR = {shot_dir!r}
TRACK_INIT = "window.museTrack = (name, props) => {{ (window.__tracked ||= []).push([name, props]); }};"
FORBIDDEN_BOOK_WORDS = re.compile(r"\\b(products?|shops?|artworks?|orders?)\\b", re.I)
REQ_ID_RE = re.compile(r"^[A-Za-z0-9_-]{{8,64}}$")
ALLOWED_EVENT_KEYS = {{"page", "workspace", "channel", "has_orders", "saved_to"}}


def no_overflow(page, label):
    sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
    assert sw <= iw + 1, f"{{label}} horizontal overflow: {{sw}} > {{iw}}"


def save_shot(page, name):
    if not SHOT_DIR:
        return
    Path(SHOT_DIR).mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(Path(SHOT_DIR) / name), full_page=True)


def tracked(page, name=None):
    evs = page.evaluate("() => window.__tracked || []")
    return [e for e in evs if name is None or e[0] == name]


def new_ctx(browser, width, user=None):
    ctx = browser.new_context(viewport={{"width": width, "height": 900}})
    ctx.route("**/*posthog.com/**", lambda route: route.abort())
    if user:
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": user, "url": BASE}}])
    ctx.add_init_script(TRACK_INIT)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    return ctx, page, errors


with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        for width in (375, 1440):
            # ===============================================================
            # 1. AUTHOR (subscribers): 18 clicks + 0 signups, legacy v1,
            #    untrusted ?goal=, Check later, blank rejection, unknown primary
            # ===============================================================
            ctx, page, errors = new_ctx(browser, width, user="author-sub")
            sent_author = []
            load_api_calls = []

            def on_req_author(req):
                if "/api/v1/" in req.url:
                    load_api_calls.append((req.method, req.url))
                if req.url.endswith("/api/v1/outcomes") and req.method == "POST":
                    sent_author.append(json.loads(req.post_data or "{{}}"))

            page.on("request", on_req_author)

            # Untrusted query param &goal=orders must NEVER override campaign's subscribers goal.
            author_q = urlencode({{
                "title": "Opening chapter",
                "channel": "instagram",
                "post": "auth-post-1",
                "campaign": "cmp_1111111111aa",
                "goal": "orders",
            }})
            page.goto(BASE + "/progress?" + author_q, wait_until="networkidle", timeout=20000)
            page.wait_for_function(
                "() => document.getElementById('pgLogModal')?.open === true && "
                "(document.getElementById('pgModalCampaignNote')?.textContent || '').includes('Mystery readers')",
                timeout=15000,
            )
            assert len(load_api_calls) <= 5, f"Extra page-load calls for author@{{width}}: {{load_api_calls}}"

            # Main result is signups from workspace campaign, NOT orders from query string.
            assert page.input_value("#pgFormPrimaryMetric") == "signups", page.input_value("#pgFormPrimaryMetric")
            assert page.locator("#pgPrimaryQuestion").inner_text().strip() == "How many new signups?"
            assert page.locator("#pgPrimarySlot #pgFormSignups").is_visible()
            assert page.locator("#pgFormOrdersLabel").inner_text().strip() == "Copies sold"
            no_overflow(page, f"author-modal@{{width}}")
            if width == 375:
                save_shot(page, "author-modal-375.png")

            # Book-safe visible copy check inside modal.
            modal_visible = page.evaluate("() => document.body.innerText")
            assert not FORBIDDEN_BOOK_WORDS.search(modal_visible), modal_visible

            # "Check later" defers cleanly: zero POST, zero events, zero logged results, URL preserved.
            post_count_before_defer = len(sent_author)
            page.click("#pgCheckLaterBtn")
            page.wait_for_function("() => !document.getElementById('pgLogModal')?.open", timeout=5000)
            assert len(sent_author) == post_count_before_defer
            assert tracked(page, "result_logged") == []
            assert page.locator("#pgDeferredBanner").is_visible()
            assert "post=auth-post-1" in page.url and "campaign=cmp_1111111111aa" in page.url, page.url

            # Legacy v1 record is recognizable, never fabricates historical signups/inquiries/bookings.
            if width == 375:
                legacy_item = page.locator("#pgTimelineList li[data-metrics-version='1']").first
                legacy_text = legacy_item.inner_text()
                assert "Earlier format (combined counts)" in legacy_text, legacy_text
                assert "Clicks / inquiries (combined): 11" in legacy_text, legacy_text
                assert "1 copy sold" in legacy_text, legacy_text
                assert "Email signups" not in legacy_text and "Qualified inquiries" not in legacy_text

            # Reopen via deferred CTA, submit blank (minutes=15 only) -> rejected, form stays open.
            page.click("#pgReopenDeferredBtn")
            page.wait_for_function("() => document.getElementById('pgLogModal')?.open === true", timeout=5000)
            page.click("#pgSubmitBtn")
            page.wait_for_selector("#pgFormError:not([hidden])", timeout=5000)
            assert page.locator("#pgLogModal").evaluate("d => d.open")
            assert tracked(page, "result_logged") == []

            # Now log 18 clicks and explicit 0 signups (revenue/orders/bookings/inquiries/reach blank).
            if width == 375:
                page.fill("#pgFormSignups", "0")
                page.fill("#pgFormClicks", "18")
                with page.expect_response(
                    lambda r: r.url.endswith("/api/v1/outcomes") and r.request.method == "POST",
                    timeout=10000,
                ) as resp_a:
                    page.click("#pgSubmitBtn")
                assert resp_a.value.status == 200, resp_a.value.text()
                page.wait_for_function("() => !document.getElementById('pgLogModal')?.open", timeout=10000)

                last_body = sent_author[-1]
                assert last_body["metrics_version"] == 2, last_body
                assert last_body["primary_metric"] == "signups", last_body
                assert last_body["signups"] == 0, last_body
                assert last_body["clicks"] == 18, last_body
                assert last_body["post_id"] == "auth-post-1", last_body
                assert last_body["campaign_id"] == "cmp_1111111111aa", last_body
                assert REQ_ID_RE.match(last_body.get("request_id", "")), last_body
                for omitted in ("revenue", "orders", "bookings", "qualified_inquiries", "reach"):
                    assert omitted not in last_body, (omitted, last_body)

                # Analytics hygiene: zero IDs or raw counts leaked.
                evs = tracked(page, "result_logged")
                assert len(evs) == 1, evs
                assert set(evs[0][1].keys()) == ALLOWED_EVENT_KEYS, evs[0][1]
                assert evs[0][1]["saved_to"] == "account" and evs[0][1]["has_orders"] is False

                # Saved record shows explicit 0 signups, 18 clicks, unknown revenue, partial revenue coverage, null net ROI.
                v2_card = page.locator("#pgTimelineList li[data-metrics-version='2']").first
                v2_text = v2_card.inner_text()
                assert "Main result · Email signups: 0" in v2_text, v2_text
                assert "Email signups: 0" in v2_text, v2_text
                assert "Clicks: 18" in v2_text, v2_text
                assert "Revenue: Unknown" in v2_text, v2_text
                assert "Mystery readers" in v2_text, v2_text
                assert page.locator("#pgNetReturn").inner_text().strip() == "-"
                assert "Reported on 1 of 2 results (1 unknown)" in page.locator("#pgRevenueSub").inner_text()
                next_text = page.locator("#pgNextActionCard").inner_text()
                assert "Check the signup promise and form on mobile" in next_text, next_text
                assert "guaranteed" not in next_text.lower()
                assert page.locator("#pgNextActionCampaignLink").get_attribute("href") == "/profile?campaign=cmp_1111111111aa#campaigns"

                # Zero forbidden non-book words on saved author page.
                saved_visible = page.evaluate("() => document.body.innerText")
                assert not FORBIDDEN_BOOK_WORDS.search(saved_visible), saved_visible
                no_overflow(page, "author-saved@375")
                save_shot(page, "author-saved-375.png")

                # Blank primary metric stays unknown even when clicks are reported -> "Check how you measure this action".
                q2 = urlencode({{
                    "title": "Reader Q&A",
                    "channel": "instagram",
                    "post": "auth-post-2",
                    "campaign": "cmp_1111111111aa",
                }})
                page.goto(BASE + "/progress?" + q2, wait_until="networkidle", timeout=20000)
                page.wait_for_function(
                    "() => document.getElementById('pgLogModal')?.open === true && "
                    "document.getElementById('pgFormPrimaryMetric')?.value === 'signups'",
                    timeout=10000,
                )
                page.fill("#pgFormClicks", "12")
                with page.expect_response(
                    lambda r: r.url.endswith("/api/v1/outcomes") and r.request.method == "POST",
                    timeout=10000,
                ) as resp_unk:
                    page.click("#pgSubmitBtn")
                assert resp_unk.value.status == 200
                page.wait_for_function("() => !document.getElementById('pgLogModal')?.open", timeout=10000)
                unk_body = sent_author[-1]
                assert unk_body["primary_metric"] == "signups" and "signups" not in unk_body and unk_body["clicks"] == 12
                top_item = page.locator("#pgTimelineList li").first.inner_text()
                assert "Unknown (not reported)" in top_item, top_item
                assert "Check how you measure this action" in page.locator("#pgNextActionCard").inner_text()

                # Zero clicks -> "Check reach and the link".
                page.click("#pgOpenLogBtn")
                page.wait_for_function("() => document.getElementById('pgLogModal')?.open === true", timeout=5000)
                page.select_option("#pgFormPrimaryMetric", "clicks")
                page.fill("#pgFormTitle", "Chapter link check")
                page.fill("#pgFormClicks", "0")
                with page.expect_response(
                    lambda r: r.url.endswith("/api/v1/outcomes") and r.request.method == "POST",
                    timeout=10000,
                ) as resp_zero_clicks:
                    page.click("#pgSubmitBtn")
                assert resp_zero_clicks.value.status == 200
                page.wait_for_function("() => !document.getElementById('pgLogModal')?.open", timeout=10000)
                assert "Check reach and the link" in page.locator("#pgNextActionCard").inner_text()
            else:
                # 1440 px desktop view of the already-saved author results + reload check.
                page.click("#pgCancelBtn")
                page.wait_for_function("() => !document.getElementById('pgLogModal')?.open", timeout=5000)
                assert "Main result · Email signups: 0" in page.locator("#pgTimelineList").inner_text()
                no_overflow(page, "author-saved@1440")
                save_shot(page, "author-saved-1440.png")

            assert errors == [], f"Author page errors @{{width}}: {{errors}}"
            ctx.close()

            # ===============================================================
            # 2. ARTIST (sales/orders): 2 orders + unknown revenue, offline,
            #    identical retry (same request_id + dedupe), edited retry
            #    (new request_id), stale link 409, old v1 server refusal,
            #    reload, navigation back to campaign
            # ===============================================================
            ctx, page, errors = new_ctx(browser, width, user="artist-ord")
            artist_q = urlencode({{
                "title": "Ceramic mug studio pin",
                "channel": "pinterest",
                "post": "art-post-3",
                "campaign": "cmp_a1b2c3d4e5f6",
            }})
            if width == 375:
                sent_artist = []
                mode = {{"fault": "offline"}}

                def artist_route(route):
                    if route.request.method != "POST":
                        return route.continue_()
                    body = json.loads(route.request.post_data or "{{}}")
                    sent_artist.append(body)
                    if mode["fault"] == "offline":
                        mode["fault"] = "pass"
                        return route.abort("failed")
                    if mode["fault"] == "conflict_once":
                        mode["fault"] = "pass"
                        return route.fulfill(
                            status=409,
                            content_type="application/json",
                            body=json.dumps({{"detail": "Workspace changed, please retry."}}),
                        )
                    if mode["fault"] == "old_v1":
                        mode["fault"] = "pass"
                        return route.fulfill(
                            status=200,
                            content_type="application/json",
                            body=json.dumps({{
                                "outcome": {{
                                    "id": "old_v1_99",
                                    "title": body["title"],
                                    "channel": body["channel"],
                                    "minutes": 15,
                                    "reach": 0,
                                    "clicks": 0,
                                    "orders": body.get("orders", 0),
                                    "revenue": 0.0,
                                    "created_at": "2026-12-22T12:00:00Z",
                                }},
                                "summary": {{"moves_count": 1, "total_revenue_usd": 0.0, "net_roi_usd": -12.0}},
                            }}),
                        )
                    return route.continue_()

                page.route("**/api/v1/outcomes", artist_route)
                page.goto(BASE + "/progress?" + artist_q, wait_until="networkidle", timeout=20000)
                page.wait_for_function(
                    "() => document.getElementById('pgLogModal')?.open === true && "
                    "document.getElementById('pgFormPrimaryMetric')?.value === 'orders' && "
                    "(document.getElementById('pgModalCampaignNote')?.textContent || '').includes('Kitchen print buyers')",
                    timeout=15000,
                )
                assert page.locator("#pgPrimaryQuestion").inner_text().strip() == "How many orders?"
                no_overflow(page, "artist-modal@375")
                save_shot(page, "artist-modal-375.png")

                # Fill 2 orders, leave revenue blank, add a note.
                page.fill("#pgFormOrders", "2")
                page.fill("#pgFormNotes", "Pinned to stoneware board")

                # Attempt 1: offline abort -> error shown, form stays intact, 0 saved, 0 events.
                page.click("#pgSubmitBtn")
                page.wait_for_selector("#pgFormError:not([hidden])", timeout=5000)
                assert "could not reach" in page.locator("#pgFormError").inner_text().lower()
                assert page.input_value("#pgFormOrders") == "2"
                assert page.input_value("#pgFormNotes") == "Pinned to stoneware board"
                assert tracked(page, "result_logged") == []

                # Attempt 2: identical retry -> MUST reuse the exact same request_id!
                with page.expect_response(
                    lambda r: r.url.endswith("/api/v1/outcomes") and r.request.method == "POST",
                    timeout=10000,
                ) as resp_art:
                    page.click("#pgSubmitBtn")
                assert resp_art.value.status == 200
                saved_art_id = resp_art.value.json()["outcome"]["id"]
                page.wait_for_function("() => !document.getElementById('pgLogModal')?.open", timeout=10000)
                assert len(sent_artist) == 2
                assert sent_artist[0]["request_id"] == sent_artist[1]["request_id"], sent_artist
                assert sent_artist[1]["orders"] == 2 and "revenue" not in sent_artist[1] and "bookings" not in sent_artist[1]

                # Server replay returning the same outcome ID must deduplicate local list (never double-count).
                page.evaluate(
                    "(dupId) => {{ const k = 'muse.outcomes.artist-ord'; const list = JSON.parse(localStorage.getItem(k) || '[]'); list.push({{ ...list[0], id: dupId }}); localStorage.setItem(k, JSON.stringify(list)); }}",
                    saved_art_id,
                )
                page.reload(wait_until="networkidle", timeout=20000)
                page.wait_for_selector("#pgTimelineList li", timeout=10000)
                assert page.locator("#pgTimelineList li").count() == 1
                assert page.locator("#pgMovesCount").inner_text().strip() == "1"

                # Unknown revenue is NEVER turned into a loss.
                assert page.locator("#pgRevenue").inner_text().strip() == "Unknown"
                assert page.locator("#pgNetReturn").inner_text().strip() == "-"
                assert "not treated as a loss" in page.locator("#pgNetReturnSub").inner_text()
                art_card = page.locator("#pgTimelineList li").first.inner_text()
                assert "Orders: 2" in art_card and "Revenue: Unknown" in art_card, art_card
                assert "Pinned to stoneware board" in art_card, art_card
                assert "Repeat the offer with one change" in page.locator("#pgNextActionCard").inner_text()
                no_overflow(page, "artist-saved@375")
                save_shot(page, "artist-saved-375.png")

                # Reload preserves saved record, unknown revenue, and next action.
                page.reload(wait_until="networkidle", timeout=20000)
                page.wait_for_selector("#pgTimelineList li", timeout=10000)
                assert page.locator("#pgMovesCount").inner_text().strip() == "1"
                assert page.locator("#pgRevenue").inner_text().strip() == "Unknown"
                assert page.locator("#pgNetReturn").inner_text().strip() == "-"
                assert "Repeat the offer with one change" in page.locator("#pgNextActionCard").inner_text()

                # Navigate back to the exact campaign from Results.
                page.click("#pgNextActionCampaignLink")
                page.wait_for_url("**/profile?campaign=cmp_a1b2c3d4e5f6#campaigns", timeout=15000)

                # Back to /progress: test edited retry rotates request_id + partial revenue coverage.
                page.goto(BASE + "/progress", wait_until="networkidle", timeout=20000)
                page.click("#pgOpenLogBtn")
                page.wait_for_function("() => document.getElementById('pgLogModal')?.open === true", timeout=5000)
                page.fill("#pgFormTitle", "Second mug post")
                page.fill("#pgFormOrders", "1")
                page.fill("#pgFormRevenue", "65")
                mode["fault"] = "conflict_once"
                page.click("#pgSubmitBtn")
                page.wait_for_selector("#pgFormError:not([hidden])", timeout=5000)
                req_before_edit = sent_artist[-1]["request_id"]
                # Edit the submission -> must generate a new request_id!
                page.fill("#pgFormOrders", "2")
                with page.expect_response(
                    lambda r: r.url.endswith("/api/v1/outcomes") and r.request.method == "POST",
                    timeout=10000,
                ) as resp_art2:
                    page.click("#pgSubmitBtn")
                assert resp_art2.value.status == 200
                page.wait_for_function("() => !document.getElementById('pgLogModal')?.open", timeout=10000)
                req_after_edit = sent_artist[-1]["request_id"]
                assert req_after_edit != req_before_edit, (req_before_edit, req_after_edit)
                # Partial revenue coverage: 1 of 2 reported -> $65 subtotal, net ROI stays "-" (null).
                assert page.locator("#pgRevenue").inner_text().strip() == "$65"
                assert "Reported on 1 of 2 results (1 unknown)" in page.locator("#pgRevenueSub").inner_text()
                assert page.locator("#pgNetReturn").inner_text().strip() == "-"

                # Old v1 server returning lossy revenue: 0.0 without metrics_version 2 is refused!
                page.click("#pgOpenLogBtn")
                page.wait_for_function("() => document.getElementById('pgLogModal')?.open === true", timeout=5000)
                page.fill("#pgFormTitle", "Old server check")
                page.fill("#pgFormOrders", "3")
                mode["fault"] = "old_v1"
                moves_before_v1 = page.locator("#pgMovesCount").inner_text().strip()
                events_before_v1 = len(tracked(page, "result_logged"))
                page.click("#pgSubmitBtn")
                page.wait_for_selector("#pgFormError:not([hidden])", timeout=5000)
                assert "did not confirm goal-specific" in page.locator("#pgFormError").inner_text()
                assert page.locator("#pgLogModal").evaluate("d => d.open")
                assert page.locator("#pgMovesCount").inner_text().strip() == moves_before_v1
                assert len(tracked(page, "result_logged")) == events_before_v1
                page.click("#pgCancelBtn")

                # Stale link 409 keeps form intact and logs nothing.
                stale_q = urlencode({{
                    "title": "Stale pin",
                    "channel": "pinterest",
                    "post": "stale-post-id",
                    "campaign": "cmp_a1b2c3d4e5f6",
                }})
                page.goto(BASE + "/progress?" + stale_q, wait_until="networkidle", timeout=20000)
                page.wait_for_function("() => document.getElementById('pgLogModal')?.open === true", timeout=10000)
                page.fill("#pgFormOrders", "1")
                events_before_stale = len(tracked(page, "result_logged"))
                with page.expect_response(
                    lambda r: r.url.endswith("/api/v1/outcomes") and r.request.method == "POST",
                    timeout=10000,
                ) as resp_stale:
                    page.click("#pgSubmitBtn")
                assert resp_stale.value.status == 409
                page.wait_for_selector("#pgFormError:not([hidden])", timeout=5000)
                assert page.locator("#pgLogModal").evaluate("d => d.open")
                assert page.input_value("#pgFormOrders") == "1"
                assert len(tracked(page, "result_logged")) == events_before_stale
            else:
                page.goto(BASE + "/progress", wait_until="networkidle", timeout=20000)
                page.wait_for_selector("#pgTimelineList li", timeout=10000)
                assert page.locator("#pgMovesCount").inner_text().strip() == "2"
                assert page.locator("#pgRevenue").inner_text().strip() == "$65"
                assert page.locator("#pgNetReturn").inner_text().strip() == "-"
                no_overflow(page, "artist-saved@1440")
                save_shot(page, "artist-saved-1440.png")

            assert errors == [], f"Artist page errors @{{width}}: {{errors}}"
            ctx.close()

            # ===============================================================
            # 3. CONSULTANT (leads): 3 qualified inquiries + 1 booking
            #    separated (never collapsed into clicks or orders), legacy v1
            # ===============================================================
            ctx, page, errors = new_ctx(browser, width, user="consult-lead")
            sent_consult = []
            page.on(
                "request",
                lambda req: sent_consult.append(json.loads(req.post_data or "{{}}"))
                if req.url.endswith("/api/v1/outcomes") and req.method == "POST"
                else None,
            )
            consult_q = urlencode({{
                "title": "Pipeline review checklist",
                "channel": "linkedin",
                "post": "svc-post-1",
                "campaign": "cmp_2222222222bb",
            }})
            page.goto(BASE + "/progress?" + consult_q, wait_until="networkidle", timeout=20000)
            page.wait_for_function(
                "() => document.getElementById('pgLogModal')?.open === true && "
                "document.getElementById('pgFormPrimaryMetric')?.value === 'qualified_inquiries' && "
                "(document.getElementById('pgModalCampaignNote')?.textContent || '').includes('B2B SaaS founders')",
                timeout=15000,
            )
            assert page.locator("#pgPrimaryQuestion").inner_text().strip() == "How many qualified inquiries?"
            # Qualified inquiries and bookings appear together inside the primary box as separate inputs!
            assert page.locator("#pgPrimarySlot #pgFormQualifiedInquiries").is_visible()
            assert page.locator("#pgPrimarySlot #pgFormBookings").is_visible()
            no_overflow(page, f"consultant-modal@{{width}}")
            if width == 375:
                save_shot(page, "consultant-modal-375.png")

                # Legacy non-book record shows combined labels without fabricating signups/bookings.
                leg_svc = page.locator("#pgTimelineList li[data-metrics-version='1']").first.inner_text()
                assert "Earlier format (combined counts)" in leg_svc, leg_svc
                assert "Clicks / inquiries (combined): 7" in leg_svc, leg_svc
                assert "Orders / bookings (combined): 1" in leg_svc, leg_svc
                assert "Qualified inquiries:" not in leg_svc and "Bookings:" not in leg_svc

                page.fill("#pgFormQualifiedInquiries", "3")
                page.fill("#pgFormBookings", "1")
                with page.expect_response(
                    lambda r: r.url.endswith("/api/v1/outcomes") and r.request.method == "POST",
                    timeout=10000,
                ) as resp_svc:
                    page.click("#pgSubmitBtn")
                assert resp_svc.value.status == 200
                page.wait_for_function("() => !document.getElementById('pgLogModal')?.open", timeout=10000)

                c_body = sent_consult[-1]
                assert c_body["metrics_version"] == 2
                assert c_body["primary_metric"] == "qualified_inquiries"
                assert c_body["qualified_inquiries"] == 3 and c_body["bookings"] == 1
                assert "clicks" not in c_body and "orders" not in c_body and "revenue" not in c_body

                svc_card = page.locator("#pgTimelineList li[data-metrics-version='2']").first.inner_text()
                assert "Qualified inquiries: 3" in svc_card and "Bookings: 1" in svc_card, svc_card
                assert "Clicks / inquiries" not in svc_card and "Orders / bookings" not in svc_card, svc_card
                pills_text = page.locator("#pgReportedPills").inner_text()
                assert "Qualified inquiries: 3" in pills_text and "Bookings: 1" in pills_text, pills_text
                assert "Repeat the offer with one change" in page.locator("#pgNextActionCard").inner_text()
                no_overflow(page, "consultant-saved@375")
                save_shot(page, "consultant-saved-375.png")
            else:
                page.click("#pgCancelBtn")
                page.wait_for_function("() => !document.getElementById('pgLogModal')?.open", timeout=5000)
                assert "Qualified inquiries: 3" in page.locator("#pgTimelineList").inner_text()
                assert "Bookings: 1" in page.locator("#pgTimelineList").inner_text()
                no_overflow(page, "consultant-saved@1440")
                save_shot(page, "consultant-saved-1440.png")

            assert errors == [], f"Consultant page errors @{{width}}: {{errors}}"
            ctx.close()

        # ===============================================================
        # 4. MISMATCHED OWNER, CROSS-ACCOUNT SWITCH, SIGNED-OUT MANUAL PATH
        # ===============================================================
        ctx, page, errors = new_ctx(browser, 1440, user="author-sub")
        page.goto(BASE + "/progress", wait_until="networkidle", timeout=20000)
        page.wait_for_selector("#pgTimelineList li", timeout=10000)
        assert "Opening chapter" in page.locator("#pgTimelineList").inner_text()

        # Mismatched owner 409: cookie switches on server while page still thinks it is author-sub.
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": "artist-ord", "url": BASE}}])
        page.click("#pgOpenLogBtn")
        page.wait_for_function("() => document.getElementById('pgLogModal')?.open === true", timeout=5000)
        page.fill("#pgFormTitle", "Wrong owner attempt")
        page.fill("#pgFormSignups", "2")
        with page.expect_response(
            lambda r: r.url.endswith("/api/v1/outcomes") and r.request.method == "POST",
            timeout=10000,
        ) as resp_mismatch:
            page.click("#pgSubmitBtn")
        assert resp_mismatch.value.status == 409
        page.wait_for_selector("#pgFormError:not([hidden])", timeout=5000)
        assert page.locator("#pgLogModal").evaluate("d => d.open")
        assert page.input_value("#pgFormTitle") == "Wrong owner attempt"
        assert tracked(page, "result_logged") == []
        page.click("#pgCancelBtn")

        # Cross-account switch immediately clears Account A DOM and loads Account B only.
        page.evaluate(
            "window.dispatchEvent(new CustomEvent('muse:account-change', {{"
            " detail: {{ user: {{ id: 'artist-ord', email: 'artist-ord@example.test' }} }} }}))"
        )
        page.wait_for_function(
            "() => !(document.getElementById('pgTimelineList')?.textContent || '').includes('Opening chapter')",
            timeout=10000,
        )
        page.goto(BASE + "/progress", wait_until="networkidle", timeout=20000)
        page.wait_for_selector("#pgTimelineList li", timeout=10000)
        switched_text = page.locator("#pgTimelineList").inner_text()
        assert "Ceramic mug studio pin" in switched_text and "Opening chapter" not in switched_text
        assert errors == [], errors
        ctx.close()

        # Signed-out manual unlinked path: query string ?goal=subscribers cannot establish goal,
        # blank form is blocked locally with zero POSTs, and valid device save preserves 0 & next step.
        ctx, page, errors = new_ctx(browser, 375, user=None)
        anon_posts = []
        page.on(
            "request",
            lambda req: anon_posts.append(req.url)
            if req.url.endswith("/api/v1/outcomes") and req.method == "POST"
            else None,
        )
        page.goto(BASE + "/progress?goal=subscribers", wait_until="networkidle", timeout=20000)
        page.click("#pgOpenLogBtn")
        page.wait_for_function("() => document.getElementById('pgLogModal')?.open === true", timeout=5000)
        assert page.input_value("#pgFormPrimaryMetric") == "orders", "Untrusted ?goal= set primary metric"
        page.select_option("#pgFormPrimaryMetric", "signups")
        assert page.locator("#pgPrimaryQuestion").inner_text().strip() == "How many new signups?"
        page.fill("#pgFormTitle", "Device test post")
        # Blank submit while signed out -> blocked client-side with zero POSTs.
        page.click("#pgSubmitBtn")
        page.wait_for_selector("#pgFormError:not([hidden])", timeout=5000)
        assert anon_posts == [] and tracked(page, "result_logged") == []
        # Explicit 0 signups + 5 clicks -> saved to device with next action.
        page.fill("#pgFormSignups", "0")
        page.fill("#pgFormClicks", "5")
        page.click("#pgSubmitBtn")
        page.wait_for_function("() => !document.getElementById('pgLogModal')?.open", timeout=5000)
        assert anon_posts == []
        evs = tracked(page, "result_logged")
        assert len(evs) == 1 and evs[0][1]["saved_to"] == "device" and evs[0][1]["workspace"] == "own"
        assert "Email signups: 0" in page.locator("#pgTimelineList").inner_text()
        assert "Check the signup promise and form on mobile" in page.locator("#pgNextActionCard").inner_text()
        assert errors == [], errors
        ctx.close()

        # Sample mode preserves sample/device distinction and keeps page title "Progress".
        ctx, page, errors = new_ctx(browser, 375, user=None)
        page.goto(BASE + "/progress?workspace=sample", wait_until="networkidle", timeout=20000)
        assert page.locator("#pgPageTitle").inner_text().strip() == "Progress"
        page.click("#pgOpenLogBtn")
        page.wait_for_function("() => document.getElementById('pgLogModal')?.open === true", timeout=5000)
        assert page.locator("#pgSignInNote").is_hidden()
        page.fill("#pgFormTitle", "Sample test move")
        page.fill("#pgFormClicks", "4")
        page.click("#pgSubmitBtn")
        page.wait_for_function("() => !document.getElementById('pgLogModal')?.open", timeout=5000)
        s_evs = tracked(page, "result_logged")
        assert len(s_evs) == 1 and s_evs[0][1]["workspace"] == "sample" and s_evs[0][1]["saved_to"] == "device"
        assert errors == [], errors
        ctx.close()
    finally:
        browser.close()
print("GOAL_RESULTS_E2E_OK", "real_v2=" + str({has_real_v2!r}))
"""

    proc = subprocess.run(
        [python_bin, "-c", script],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "GOAL_RESULTS_E2E_OK" in proc.stdout, proc.stdout
