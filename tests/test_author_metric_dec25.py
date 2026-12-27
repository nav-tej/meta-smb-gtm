"""Focused Dec 25 check of the author `readers` workflow (ANTIGRAVITY_WHOLE_LOOP_DEC23 item 5).

Verifies the real offline API flow for an independent author keeping setup's inferred
`goal="readers"` (where `goal_count("readers")` is `None`, so `primary_count(onboarding)`
supplies `"orders"` and `_goal_words("orders", onboarding)` renders copies sold):
1. Setup (`profile/scan` -> `setup/market` -> `setup/posts` -> `onboarding/build` ->
   `campaigns` create -> `setup/posts/{id}/posted`) through results (`unknown` ->
   `clicks=12, orders=0` -> `orders=3`), verifying `primary_metric`, `first_goal_counted_at`,
   `next_change` inside/after the 7-day newsletter review window, `recheck_href`,
   `summary.channel_history`, and `scripts/creator_test_report.goal_result`.
2. Generated campaign post (`cpost_` with `goal="readers"`): `post_metric` returns `None`,
   `primary_count` supplies `"orders"` on save and on read for both stamped and unstamped rows.
3. `primary_count` fallback edge cases: omitted `onboarding.goal` with `creator_kind="books"`,
   `creator_kind="books"` precedence over `business_type="services"`, switching `onboarding.goal`
   to `subscribers` before vs after logging, and the documented `CampaignView.channel_history`
   vs `summary.channel_history` boundary for `readers`.

100% offline, fixed clock, zero live Muse calls, zero edits to `progress.html`.
"""

from __future__ import annotations

import copy
import importlib
import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from scripts import creator_test_report
from src.api.main import app
from src.config import get_settings
from src.models.outcome import goal_count, primary_count
from src.models.research_run import VerifiedSimilarBusiness
from src.services import campaigns, research_posts, research_run, seller_profile
from src.services.accounts import AccountSession
from src.utils.sitemap import HostRateLimiter
from tests.setup_ledger_fixture import install_setup_ledger
from tests.test_research_to_result_e2e import (
    RESEARCH_DIR,
    SITES_DIR,
    _FakeCall1Client,
    _FakeCall2Client,
    _public_resolver,
    _site_dir_transport,
)

OWNER = "00000000-0000-4000-8000-0000000d25a1"
ORIGIN = "http://localhost"
HEADERS = {"Origin": ORIGIN, "X-Muse-Owner": OWNER}
READ_HEADERS = {"X-Muse-Owner": OWNER}
AUTHOR_URL = "https://claire-bennett-books.test/"
START = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
DAY = timedelta(days=1)


class _Clock:
    """Deterministic UTC clock drop-in for `datetime` across setup, outcomes, and campaigns."""

    min = datetime.min
    fromisoformat = staticmethod(datetime.fromisoformat)

    def __init__(self, at: datetime) -> None:
        self.at = at

    def now(self, tz: Any = None) -> datetime:
        return self.at


@pytest.fixture
def author_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    """Offline FastAPI TestClient wired to an empty verified author workspace and faked Muse."""
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("RESEARCH_RUN_LIVE", "true")
    monkeypatch.setenv("META_MODEL_API_KEY", "")
    monkeypatch.setenv("DEMO_KEY", "")
    monkeypatch.setenv("YOUTUBE_API_KEY", "")
    monkeypatch.setenv("ABUSE_CONTROLS_DB_ENABLED", "false")
    monkeypatch.setenv("LIFECYCLE_EMAIL_ENABLED", "false")
    get_settings.cache_clear()

    clock = _Clock(START)
    for mod in (
        "src.api.setup_steps",
        "src.api.onboarding",
        "src.models.outcome",
        "src.services.campaigns",
    ):
        monkeypatch.setattr(f"{mod}.datetime", clock)

    slot: dict[str, Any] = {"owner_id": OWNER, "version": 1, "document": {}}
    ops: dict[str, str] = {}
    live_leaks: list[str] = []
    call1_payload = json.loads((RESEARCH_DIR / "author_call1.json").read_text(encoding="utf-8"))
    call2_payload = json.loads((RESEARCH_DIR / "author_call2.json").read_text(encoding="utf-8"))
    call1_client = _FakeCall1Client(call1_payload)
    call2_client = _FakeCall2Client(call2_payload)

    async def fake_resolve(
        request: Any, _response: Any = None, *, require_verified: bool = False
    ) -> AccountSession:
        return AccountSession(
            user_id=OWNER,
            email="claire@claire-bennett-books.test",
            email_verified=True,
            access_token="tok-author-dec25",
            session_id="sess-author-dec25",
        )

    async def fake_load(_account: AccountSession) -> dict[str, Any]:
        return copy.deepcopy(slot)

    async def fake_save(
        account: AccountSession,
        document: dict[str, Any],
        *,
        expected_version: int | None = None,
        expected_owner: str | None = None,
    ) -> dict[str, Any]:
        if expected_owner and expected_owner != account.user_id:
            raise HTTPException(403, "Workspace owner mismatch")
        if expected_version is not None and int(expected_version) != int(slot["version"]):
            raise HTTPException(409, "Version conflict")
        slot["document"] = copy.deepcopy(document)
        slot["version"] = int(slot["version"]) + 1
        return copy.deepcopy(slot)

    async def fake_snapshot(_account: AccountSession | None) -> dict[str, Any]:
        return {
            "configured": True,
            "user": {
                "id": OWNER,
                "email": "claire@claire-bennett-books.test",
                "email_verified": True,
            },
            "usage": {"plan": "trial", "used": 0, "limit": 3, "remaining": 3},
            "runs_remaining": 3,
            "live_available": False,
        }

    async def fake_authorize(
        user_id: str, ip_hash: str, req_id: str, session_id: str | None = None
    ) -> str:
        op_id = f"op-{len(ops) + 1}"
        ops[op_id] = "open"
        return op_id

    async def fake_finish(status: str, *, operation_id: str | None = None, **_kw: Any) -> None:
        if operation_id and operation_id in ops:
            ops[operation_id] = status

    async def fake_scan(primary_url: str, **kwargs: Any) -> Any:
        transport = _site_dir_transport(
            SITES_DIR / "author", "https://claire-bennett-books.test/cover.png"
        )
        async with httpx.AsyncClient(transport=transport) as http_client:
            return await seller_profile.scan_site_for_profile(
                primary_url,
                http_client=http_client,
                resolver=_public_resolver,
                rate_limiter=HostRateLimiter(min_interval_seconds=0.0),
                **kwargs,
            )

    async def fake_verify_similar(
        candidates: list[Any], **_kwargs: Any
    ) -> tuple[list[VerifiedSimilarBusiness], list[str]]:
        verified: list[VerifiedSimilarBusiness] = []
        for idx, cand in enumerate(candidates[:3], 1):
            name = str(
                (cand.get("name") if isinstance(cand, dict) else getattr(cand, "name", ""))
                or f"Similar {idx}"
            )
            website = str(
                (cand.get("website") if isinstance(cand, dict) else getattr(cand, "website", ""))
                or f"similar-{idx}.test"
            )
            domain = website.replace("https://", "").replace("http://", "").strip("/")
            why = str(
                (
                    cand.get("why_similar")
                    if isinstance(cand, dict)
                    else getattr(cand, "why_similar", "")
                )
                or "Similar indie author."
            )
            verified.append(
                VerifiedSimilarBusiness(
                    id=f"similar-{idx}",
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

    async def wrapped_market(*args: Any, **kwargs: Any) -> Any:
        return await real_run_market(*args, **kwargs, client=call1_client)

    async def wrapped_posts(*args: Any, **kwargs: Any) -> Any:
        return await real_run_posts(*args, **kwargs, client=call2_client)

    async def noop_admit() -> None:
        return None

    async def guard_live(*args: Any, **kwargs: Any) -> None:
        live_leaks.append(f"{args!r} {kwargs!r}")
        raise AssertionError("Unexpected live Muse call")

    fakes = {
        "resolve_account": fake_resolve,
        "load_workspace": fake_load,
        "save_workspace": fake_save,
        "snapshot": fake_snapshot,
    }
    for mod_name in (
        "src.api.profile",
        "src.api.setup_steps",
        "src.api.onboarding",
        "src.api.campaigns",
        "src.api.outcomes",
        "src.api.seller_memory",
        "src.services.accounts",
        "src.services.outcomes",
        "src.services.campaigns",
    ):
        module = importlib.import_module(mod_name)
        for attr, fake in fakes.items():
            if hasattr(module, attr):
                monkeypatch.setattr(module, attr, fake)

    install_setup_ledger(monkeypatch)
    monkeypatch.setattr("src.services.usage_meter.authorize_operation", fake_authorize)
    monkeypatch.setattr("src.services.usage_meter.finish_operation", fake_finish)
    monkeypatch.setattr("src.api.profile.reserve_scan_crawls", lambda *_a, **_kw: None)
    monkeypatch.setattr("src.api.profile.scan_site_for_profile", fake_scan)
    monkeypatch.setattr("src.api.setup_steps.reserve_scan_crawls", lambda *_a, **_kw: None)
    monkeypatch.setattr("src.services.scan_guard.admit_scan_batch", noop_admit)
    monkeypatch.setattr("src.services.research_run.verify_similar_businesses", fake_verify_similar)
    monkeypatch.setattr("src.api.setup_steps.run_market_research", wrapped_market)
    monkeypatch.setattr("src.api.setup_steps.run_first_posts", wrapped_posts)
    monkeypatch.setattr("src.clients.meta.MetaClient.chat_structured", guard_live)
    monkeypatch.setattr("src.clients.meta.MetaClient._create_chat_completion", guard_live)
    monkeypatch.setattr("src.clients.meta.MetaClient.generate_image", guard_live)
    monkeypatch.setattr("src.clients.meta.MetaClient.generate_image_workflow", guard_live)

    try:
        with TestClient(app) as client:
            yield {"client": client, "slot": slot, "clock": clock, "live_leaks": live_leaks}
    finally:
        get_settings.cache_clear()


def _complete_author_readers_setup(env: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    """Run Steps 1-4 setup, complete onboarding keeping `goal='readers'`, and create a campaign."""
    client: TestClient = env["client"]
    slot: dict[str, Any] = env["slot"]

    scan = client.post(
        "/api/v1/profile/scan",
        json={
            "website_url": AUTHOR_URL,
            "expected_owner": OWNER,
            "expected_version": slot["version"],
        },
        headers=HEADERS,
    )
    assert scan.status_code == 200, scan.text
    scan_data = scan.json()
    assert scan_data["creator_kind"] == "books"
    assert scan_data["business_type"] == "products"
    inferred_goals = [g["goal"] for g in scan_data["goal_inference"]["goals"]]
    assert inferred_goals and inferred_goals[0] == "readers"
    inferred_goal = inferred_goals[0]

    market = client.post(
        "/api/v1/setup/market",
        json={
            "website_url": AUTHOR_URL,
            "business_name": scan_data["business_name"],
            "expected_owner": OWNER,
            "expected_version": slot["version"],
        },
        headers=HEADERS,
    )
    assert market.status_code == 200, market.text
    market_data = market.json()
    assert market_data["presets"]["goal"]["value"] == "readers"
    assert market_data["presets"]["main_channel"]["value"] == "email"
    assert slot["document"]["onboarding"]["goal"] == "readers"

    first_audience_id = market_data["audiences"][0]["id"]
    posts_resp = client.post(
        "/api/v1/setup/posts",
        json={
            "audience_id": first_audience_id,
            "channel": "email",
            "goal": inferred_goal,
            "expected_owner": OWNER,
            "expected_version": slot["version"],
        },
        headers=HEADERS,
    )
    assert posts_resp.status_code == 200, posts_resp.text
    posts_data = posts_resp.json()
    assert posts_data["playbook_cell_id"] == "email.newsletter.readers"
    assert posts_data["channel"] == "email"
    drafts = posts_data["drafts"]
    assert len(drafts) == 3

    built = client.post(
        "/api/v1/onboarding/build",
        json={
            "business_name": scan_data["business_name"],
            "shop_urls": [AUTHOR_URL],
            "business_type": scan_data["business_type"],
            "creator_kind": scan_data["creator_kind"],
            "goal": inferred_goal,
            "edit": False,
            "step": 5,
        },
        headers=HEADERS,
    )
    assert built.status_code == 200, built.text
    onb = slot["document"]["onboarding"]
    assert (onb["creator_kind"], onb["business_type"], onb["goal"]) == (
        "books",
        "products",
        "readers",
    )
    assert goal_count(onb["goal"]) is None
    assert primary_count(onb) == "orders"

    created = client.post(
        "/api/v1/campaigns",
        json={
            "audience_id": first_audience_id,
            "channel": "email",
            "request_id": "author-readers-cmp-1",
            "expected_owner": OWNER,
            "expected_version": slot["version"],
        },
        headers=HEADERS,
    )
    assert created.status_code in (200, 201), created.text
    cmp_view = created.json()["campaign"]
    cmp_id = cmp_view["campaign"]["id"]
    assert cmp_view["campaign"]["goal"] == "readers"
    assert cmp_view["campaign"]["channel"] == "email"
    assert cmp_view["next_change"]["kind"] == "finish_post"
    return cmp_id, drafts


def _campaign_view(client: TestClient, cmp_id: str) -> dict[str, Any]:
    listed = client.get("/api/v1/campaigns", headers=READ_HEADERS)
    assert listed.status_code == 200, listed.text
    return next(c for c in listed.json()["campaigns"] if c["campaign"]["id"] == cmp_id)


def test_author_readers_setup_to_result_correction_and_next_change_api(
    author_env: dict[str, Any],
) -> None:
    """Real setup -> campaign -> posted -> unknown -> 0 copies -> 3 copies with `readers` goal."""
    client: TestClient = author_env["client"]
    slot: dict[str, Any] = author_env["slot"]
    clock: _Clock = author_env["clock"]

    cmp_id, drafts = _complete_author_readers_setup(author_env)
    post1 = drafts[0]
    post1_id = post1["id"]

    # Mark setup post 1 posted on Day 0.
    marked = client.post(
        f"/api/v1/setup/posts/{post1_id}/posted",
        json={"expected_owner": OWNER, "expected_version": slot["version"]},
        headers=HEADERS,
    )
    assert marked.status_code == 200, marked.text

    # Day 2 (inside 7-day newsletter review window): `wait` with check_after = Day 0 + 7d.
    clock.at = START + 2 * DAY
    waiting = _campaign_view(client, cmp_id)
    assert waiting["next_change"] == {
        "kind": "wait",
        "why": campaigns.WAIT_WHY,
        "keep": "Your post as it is",
        "change": "Nothing yet",
        "check_after": (START + 7 * DAY).isoformat(),
    }
    log_q = parse_qs(urlsplit(waiting["log_href"]).query)
    assert log_q["post"] == [post1_id] and log_q["campaign"] == [cmp_id]

    # Day 8 (past 7-day email window, no result yet): asks to count copies sold.
    clock.at = START + 8 * DAY
    unlogged = _campaign_view(client, cmp_id)
    assert unlogged["next_change"] == {
        "kind": "measure_next_time",
        "why": campaigns.NO_RESULT_WHY,
        "keep": campaigns.KEEP_OFFER,
        "change": "Count copies sold on your next post",
        "check_after": None,
    }

    # Day 8: log `status="unknown"` first; `post_metric` is None so `primary_count` stamps "orders".
    assert campaigns.post_metric(slot["document"], cmp_id, post1) is None
    unknown_resp = client.post(
        "/api/v1/outcomes",
        json={
            "title": post1["offer_ref"],
            "channel": "email",
            "status": "unknown",
            "post_id": post1_id,
            "campaign_id": cmp_id,
            "request_id": "author-readers-unk-1",
        },
        headers=HEADERS,
    )
    assert unknown_resp.status_code == 200, unknown_resp.text
    unknown_out = unknown_resp.json()["outcome"]
    assert unknown_out["primary_metric"] == "orders"
    assert unknown_out["orders"] is None
    assert unknown_out["first_goal_counted_at"] is None
    (unk_hist,) = unknown_resp.json()["summary"]["channel_history"]
    assert unk_hist == {
        "campaign_id": cmp_id,
        "channel": "email",
        "primary_metric": "orders",
        "results_logged": 1,
        "results_reported": 0,
        "latest": [],
    }
    after_unknown = _campaign_view(client, cmp_id)
    assert after_unknown["next_change"] == {
        "kind": "measure_next_time",
        "why": campaigns.UNKNOWN_WHY,
        "keep": campaigns.KEEP_OFFER,
        "change": "Count copies sold on your next post",
        "check_after": None,
    }
    recheck_q = parse_qs(urlsplit(after_unknown["recheck_href"]).query)
    assert recheck_q["post"] == [post1_id] and recheck_q["campaign"] == [cmp_id]
    assert (
        creator_test_report.goal_result(slot["document"], START, START + 9 * DAY) == "not_counted"
    )

    # Day 9: correct `unknown` -> clicks=12, orders=0 (measured zero counts as goal_result).
    clock.at = START + 9 * DAY
    zero_resp = client.post(
        "/api/v1/outcomes",
        json={
            "title": post1["offer_ref"],
            "channel": "email",
            "status": "reported",
            "measured": ["clicks", "orders"],
            "clicks": 12,
            "orders": 0,
            "post_id": post1_id,
            "campaign_id": cmp_id,
            "request_id": "author-readers-zero-1",
            "previous_result_id": unknown_out["id"],
            "previous_updated_at": unknown_out["created_at"],
        },
        headers=HEADERS,
    )
    assert zero_resp.status_code == 200, zero_resp.text
    zero_out = zero_resp.json()["outcome"]
    assert zero_out["primary_metric"] == "orders"
    assert zero_out["first_goal_counted_at"] == clock.at.isoformat()
    assert zero_out["orders"] == 0 and zero_out["clicks"] == 12
    (zero_hist,) = zero_resp.json()["summary"]["channel_history"]
    assert zero_hist["results_logged"] == 1 and zero_hist["results_reported"] == 1
    assert zero_hist["latest"][0]["value"] == 0

    after_zero = _campaign_view(client, cmp_id)
    assert after_zero["next_change"] == {
        "kind": "check_path",
        "why": "12 people clicked and nobody bought a copy.",
        "keep": "Your post",
        "change": "Check the link, form or checkout on a phone",
        "check_after": None,
    }
    assert after_zero["recheck_href"] is None
    assert (
        creator_test_report.goal_result(slot["document"], START + 8 * DAY, START + 10 * DAY)
        == "counted"
    )

    # Day 10: correct `orders` to 3; omitted `clicks` and original `first_goal_counted_at` stay.
    clock.at = START + 10 * DAY
    sold_resp = client.post(
        "/api/v1/outcomes",
        json={
            "title": post1["offer_ref"],
            "channel": "email",
            "status": "reported",
            "measured": ["orders"],
            "orders": 3,
            "post_id": post1_id,
            "campaign_id": cmp_id,
            "request_id": "author-readers-sold-1",
            "previous_result_id": zero_out["id"],
            "previous_updated_at": zero_out["updated_at"],
        },
        headers=HEADERS,
    )
    assert sold_resp.status_code == 200, sold_resp.text
    sold_out = sold_resp.json()["outcome"]
    assert sold_out["primary_metric"] == "orders"
    assert sold_out["first_goal_counted_at"] == zero_out["first_goal_counted_at"]
    assert sold_out["orders"] == 3 and sold_out["clicks"] == 12
    assert sold_resp.json()["summary"]["channel_history"][0]["latest"][0]["value"] == 3

    after_sold = _campaign_view(client, cmp_id)
    assert after_sold["next_change"] == {
        "kind": "repeat_with_one_change",
        "why": "3 copies sold.",
        "keep": campaigns.KEEP_WORKED,
        "change": campaigns.REPEAT_CHANGE,
        "check_after": None,
    }
    assert after_sold["last_result"]["orders"] == 3
    assert after_sold["last_result"]["clicks"] == 12
    assert after_sold["last_result"]["signups"] is None
    assert author_env["live_leaks"] == []


def test_author_readers_campaign_post_uses_primary_count_fallback_stamped_and_unstamped(
    author_env: dict[str, Any],
) -> None:
    """Generated `cpost_` with `goal='readers'` falls back to `primary_count` on save & read."""
    client: TestClient = author_env["client"]
    slot: dict[str, Any] = author_env["slot"]
    clock: _Clock = author_env["clock"]

    cmp_id, _ = _complete_author_readers_setup(author_env)

    # Generate a campaign post (`cpost_`) on the active `readers` campaign.
    made = client.post(
        f"/api/v1/campaigns/{cmp_id}/posts",
        json={
            "request_id": f"next-{cmp_id}-0",
            "expected_owner": OWNER,
            "expected_version": slot["version"],
        },
        headers=HEADERS,
    )
    assert made.status_code in (200, 201), made.text
    cpost = made.json()["post"]
    cpost_id = cpost["id"]
    assert cpost_id.startswith("cpost_")
    assert cpost["goal"] == "readers"
    assert cpost["cell_id"] == "email.newsletter.readers"
    assert cpost["cell_match"] == "exact"

    # Mark the campaign post posted, then log 2 copies sold.
    patched = client.patch(
        f"/api/v1/campaigns/{cmp_id}/posts/{cpost_id}",
        json={
            "status": "posted",
            "expected_owner": OWNER,
            "expected_version": slot["version"],
        },
        headers=HEADERS,
    )
    assert patched.status_code == 200, patched.text

    # `post_metric` returns None for `goal="readers"`, so `primary_count` supplies `"orders"`.
    assert campaigns.post_metric(slot["document"], cmp_id, patched.json()["post"]) is None
    clock.at = START + 2 * DAY
    saved = client.post(
        "/api/v1/outcomes",
        json={
            "title": cpost["offer_ref"],
            "channel": "email",
            "status": "reported",
            "measured": ["orders"],
            "orders": 2,
            "post_id": cpost_id,
            "campaign_id": cmp_id,
            "request_id": "author-cpost-sold-2",
        },
        headers=HEADERS,
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["outcome"]["primary_metric"] == "orders"
    assert saved.json()["outcome"]["first_goal_counted_at"] == clock.at.isoformat()

    stamped_view = _campaign_view(client, cmp_id)
    assert stamped_view["next_change"] == {
        "kind": "repeat_with_one_change",
        "why": "2 copies sold.",
        "keep": campaigns.KEEP_WORKED,
        "change": campaigns.REPEAT_CHANGE,
        "check_after": None,
    }

    # Remove `primary_metric` (pre-Dec 23 unstamped row): read path still falls back via
    # `primary_count(onboarding)` for both `next_change` and `summary.channel_history`.
    slot["document"]["outcomes"][-1].pop("primary_metric", None)
    unstamped_view = _campaign_view(client, cmp_id)
    assert unstamped_view["next_change"]["kind"] == "repeat_with_one_change"
    assert unstamped_view["next_change"]["why"] == "2 copies sold."
    assert creator_test_report.goal_result(slot["document"], START, START + 3 * DAY) == "counted"

    summary = client.get("/api/v1/outcomes/summary", headers=READ_HEADERS)
    assert summary.status_code == 200, summary.text
    (hist,) = summary.json()["channel_history"]
    assert hist["campaign_id"] == cmp_id
    assert hist["primary_metric"] == "orders"
    assert hist["latest"][0] == {"post_id": cpost_id, "date": "2026-12-03", "value": 2}


def test_author_readers_primary_count_fallback_edge_cases_and_channel_history_boundary(
    author_env: dict[str, Any],
) -> None:
    """Verify omitted goal, books-over-services precedence, goal switches, and history contract."""
    client: TestClient = author_env["client"]
    slot: dict[str, Any] = author_env["slot"]
    clock: _Clock = author_env["clock"]

    cmp_id, drafts = _complete_author_readers_setup(author_env)
    p1, p2 = drafts[0]["id"], drafts[1]["id"]

    # Mark setup posts 1 and 2 posted on Day 0.
    for pid in (p1, p2):
        resp = client.post(
            f"/api/v1/setup/posts/{pid}/posted",
            json={"expected_owner": OWNER, "expected_version": slot["version"]},
            headers=HEADERS,
        )
        assert resp.status_code == 200, resp.text

    # 1. Omitted `onboarding.goal` with `creator_kind="books"` still resolves to copies sold.
    slot["document"]["onboarding"].pop("goal", None)
    assert primary_count(slot["document"]["onboarding"]) == "orders"
    clock.at = START + DAY
    first_save = client.post(
        "/api/v1/outcomes",
        json={
            "title": drafts[0]["offer_ref"],
            "channel": "email",
            "status": "reported",
            "measured": ["orders"],
            "orders": 1,
            "post_id": p1,
            "campaign_id": cmp_id,
            "request_id": "author-no-goal-1",
        },
        headers=HEADERS,
    )
    assert first_save.status_code == 200, first_save.text
    assert first_save.json()["outcome"]["primary_metric"] == "orders"

    # 2. `creator_kind="books"` beats `business_type="services"` when `goal="readers"`.
    slot["document"]["onboarding"]["goal"] = "readers"
    slot["document"]["onboarding"]["business_type"] = "services"
    assert primary_count(slot["document"]["onboarding"]) == "orders"
    clock.at = START + 2 * DAY
    second_save = client.post(
        "/api/v1/outcomes",
        json={
            "title": drafts[1]["offer_ref"],
            "channel": "email",
            "status": "reported",
            "measured": ["orders"],
            "orders": 3,
            "post_id": p2,
            "campaign_id": cmp_id,
            "request_id": "author-books-precedence-2",
        },
        headers=HEADERS,
    )
    assert second_save.status_code == 200, second_save.text
    assert second_save.json()["outcome"]["primary_metric"] == "orders"

    # Two positive `readers` newsletter posts:
    # - `summary.channel_history` uses `primary_count` / stamped `primary_metric` -> populated.
    # - `CampaignView.channel_history` (`channel_learning.py`) gates on `goal_count(campaign.goal)`,
    #   which is None for `"readers"`, so the card has no 28-day table or channel experiment.
    summary = client.get("/api/v1/outcomes/summary", headers=READ_HEADERS).json()
    (sum_hist,) = summary["channel_history"]
    got_hist = (
        sum_hist["primary_metric"],
        sum_hist["results_logged"],
        sum_hist["results_reported"],
    )
    assert got_hist == ("orders", 2, 2)
    view_two = _campaign_view(client, cmp_id)
    assert view_two["channel_history"] is None
    assert view_two["next_change"] == {
        "kind": "repeat_with_one_change",
        "why": "3 copies sold.",
        "keep": campaigns.KEEP_WORKED,
        "change": campaigns.REPEAT_CHANGE,
        "check_after": None,
    }

    # 3. Switching `onboarding.goal` from `readers` to `subscribers` AFTER logging a `readers`
    # result keeps the old result judged by copies sold while updating next-post advice to signups.
    slot["document"]["onboarding"]["business_type"] = "products"
    slot["document"]["onboarding"]["goal"] = "subscribers"
    # Replace post 2's stored outcome with a clicks-only result stamped `primary_metric="orders"`.
    slot["document"]["outcomes"][-1] = {
        "id": "out-clicks-only-readers",
        "title": drafts[1]["offer_ref"],
        "date": "2026-12-03",
        "channel": "email",
        "post_id": p2,
        "campaign_id": cmp_id,
        "status": "reported",
        "measured": ["clicks"],
        "clicks": 10,
        "primary_metric": "orders",
        "created_at": (START + 2 * DAY).isoformat(),
    }
    switched = _campaign_view(client, cmp_id)
    assert switched["next_change"] == {
        "kind": "measure_next_time",
        "why": "10 people clicked, but we don't know how many copies sold.",
        "keep": campaigns.KEEP_OFFER,
        "change": "Count new signups on your next post",
        "check_after": None,
    }

    # 4. Creating and logging a `cpost_` whose own `goal="readers"` AFTER switching onboarding to
    # `subscribers`: `post_metric` returns None for `readers`, so `primary_count(onboarding)`
    # supplies `"signups"`.
    made = client.post(
        f"/api/v1/campaigns/{cmp_id}/posts",
        json={
            "request_id": f"next-{cmp_id}-sub",
            "expected_owner": OWNER,
            "expected_version": slot["version"],
        },
        headers=HEADERS,
    )
    assert made.status_code in (200, 201), made.text
    cpost = made.json()["post"]
    assert cpost["goal"] == "readers"
    clock.at = START + 3 * DAY
    patched = client.patch(
        f"/api/v1/campaigns/{cmp_id}/posts/{cpost['id']}",
        json={"status": "posted", "expected_owner": OWNER, "expected_version": slot["version"]},
        headers=HEADERS,
    )
    assert patched.status_code == 200, patched.text
    logged = client.post(
        "/api/v1/outcomes",
        json={
            "title": cpost["offer_ref"],
            "channel": "email",
            "status": "reported",
            "measured": ["signups"],
            "signups": 4,
            "post_id": cpost["id"],
            "campaign_id": cmp_id,
            "request_id": "author-cpost-sub-4",
        },
        headers=HEADERS,
    )
    assert logged.status_code == 200, logged.text
    assert logged.json()["outcome"]["primary_metric"] == "signups"
    final_view = _campaign_view(client, cmp_id)
    assert final_view["next_change"]["kind"] == "repeat_with_one_change"
    assert final_view["next_change"]["why"] == "4 people signed up."
    assert author_env["live_leaks"] == []
