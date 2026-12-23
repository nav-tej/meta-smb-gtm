"""Seller reports must preserve goal, attribution, unknowns and zero across saves and retries."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.clients.supabase import SupabaseError
from src.services.accounts import AccountSession

URL = "/api/v1/outcomes"
OWNER = "00000000-0000-4000-8000-00000000c0de"
OTHER = "00000000-0000-4000-8000-00000000beef"
SIGNUPS = {
    "title": "Opening chapter",
    "channel": "instagram",
    "metrics_version": 2,
    "primary_metric": "signups",
    "signups": 0,
    "clicks": 18,
    "request_id": "demo-signups-001",
}


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    doc = json.loads((Path(__file__).parent / "fixtures/campaigns/art.json").read_text())
    doc["outcomes"] = []
    state = {
        "owner": OWNER,
        "loads": 0,
        OWNER: {"document": doc, "version": 4},
        OTHER: {"document": {}, "version": 0},
    }

    async def resolve(*args: Any, require_verified: bool) -> AccountSession:
        return AccountSession(
            user_id=state["owner"],
            email="seller@artist.test",
            email_verified=True,
            access_token="test",
            session_id=None,
        )

    async def load(account: AccountSession) -> dict[str, Any]:
        state["loads"] += 1
        return deepcopy(state[account.user_id])

    async def save(
        account: AccountSession,
        document: dict[str, Any],
        *,
        expected_version: int,
        expected_owner: str,
    ) -> dict[str, Any]:
        assert expected_owner == account.user_id == state["owner"]
        assert expected_version == state[expected_owner]["version"]
        state[expected_owner] = {"document": document, "version": expected_version + 1}
        return state[expected_owner]

    async def cost(account: AccountSession) -> float:
        return 12.0

    monkeypatch.setattr("src.api.outcomes.resolve_account", resolve)
    monkeypatch.setattr("src.api.outcomes._get_account_plan_cost", cost)
    monkeypatch.setattr("src.services.outcomes.load_workspace", load)
    monkeypatch.setattr("src.services.outcomes.save_workspace", save)
    return state


@pytest.fixture
def client() -> TestClient:
    return TestClient(app, headers={"X-Muse-Owner": OWNER})


def test_zero_signups_survives_reload_without_inventing_revenue(server, client):
    saved = client.post(URL, json={**SIGNUPS, "revenue": None, "id": "client-controlled"})
    assert saved.status_code == 200, saved.text
    assert server["loads"] == 1
    report = saved.json()["outcome"]
    assert report["id"] != "client-controlled"
    assert report["metrics_version"] == 2 and report["primary_metric"] == "signups"
    assert report["signups"] == 0 and report["clicks"] == 18 and report["revenue"] is None
    (stored,) = server[OWNER]["document"]["outcomes"]
    assert stored["signups"] == 0 and "revenue" not in stored and "reach" not in stored
    summary = saved.json()["summary"]
    assert summary["total_signups"] == 0 and summary["total_orders"] is None
    assert summary["total_revenue_usd"] is None and summary["net_roi_usd"] is None
    assert summary["reported_counts"] == {
        "signups": 1,
        "qualified_inquiries": 0,
        "bookings": 0,
        "orders": 0,
        "clicks": 1,
        "reach": 0,
        "revenue": 0,
    }
    assert client.get(URL).json() == {"outcomes": [report], "summary": summary}
    assert client.get(URL + "/summary").json() == summary


def test_linked_orders_and_bookings_stay_separate_with_partial_revenue(server, client):
    art = {
        "title": "Mug",
        "channel": "pinterest",
        "primary_metric": "orders",
        "orders": 2,
        "metrics_version": 2,
        "post_id": "art-post-3",
        "campaign_id": "cmp_a1b2c3d4e5f6",
    }
    assert client.post(URL, json=art).status_code == 200
    consult = {
        "title": "Intro call",
        "channel": "linkedin",
        "metrics_version": 2,
        "primary_metric": "qualified_inquiries",
        "qualified_inquiries": 3,
        "bookings": 1,
        "revenue": 80,
    }
    saved = client.post(URL, json=consult)
    assert saved.status_code == 200
    artist, consultant = client.get(URL).json()["outcomes"]
    assert all(artist[key] == value for key, value in art.items())
    assert artist["revenue"] is None and artist["bookings"] is None
    assert consultant["clicks"] is None and consultant["orders"] is None
    summary = saved.json()["summary"]
    assert summary["total_orders"] == 2 and summary["total_bookings"] == 1
    assert summary["total_qualified_inquiries"] == 3 and summary["total_clicks"] is None
    assert summary["total_revenue_usd"] == 80 and summary["reported_counts"]["revenue"] == 1
    assert summary["net_roi_usd"] is None


def test_unreported_goal_and_legacy_values_are_not_inferred(server, client):
    legacy = {"title": "Old form", "clicks": 3, "orders": 2}
    server[OWNER]["document"]["outcomes"].append(legacy)
    assert client.post(URL, json={**SIGNUPS, "signups": None}).status_code == 200
    previous, new = client.get(URL).json()["outcomes"]
    assert previous["metrics_version"] == 1 and previous["primary_metric"] is None
    assert previous["qualified_inquiries"] is None and previous["bookings"] is None
    assert previous["revenue"] is None and previous["clicks"] == 3 and previous["orders"] == 2
    assert new["primary_metric"] == "signups" and new["signups"] is None
    assert server[OWNER]["document"]["outcomes"][0] == legacy
    summary = client.get(URL + "/summary").json()
    assert summary["reported_counts"]["signups"] == 0 and summary["total_signups"] is None


def test_zero_alone_is_an_observation(server, client):
    body = {"title": "Offer", "metrics_version": 2, "primary_metric": "revenue", "revenue": 0}
    saved = client.post(URL, json=body)
    assert saved.status_code == 200
    assert saved.json()["summary"]["net_roi_usd"] == -12
    assert saved.json()["summary"]["reported_counts"]["revenue"] == 1


@pytest.mark.parametrize(
    "change",
    [
        {"signups": None, "clicks": None, "minutes": 15},
        {"primary_metric": None},
        {"primary_metric": "likes"},
        {"metrics_version": 3},
        {"metrics_version": 1},
        {"signups": -1},
        {"reach": 1.5},
        {"bookings": True},
        {"qualified_inquiries": ""},
        {"revenue": -1},
        {"revenue": "Infinity"},
        {"request_id": "short"},
    ],
)
def test_invalid_or_empty_report_cannot_count_as_progress(server, client, change):
    assert client.post(URL, json={**SIGNUPS, **change}).status_code == 422
    assert server[OWNER]["version"] == 4


def test_retry_is_bound_to_the_same_content_and_account(server, client):
    original = client.post(URL, json=SIGNUPS).json()
    assert client.post(URL, json={**SIGNUPS, "orders": None}).json() == original
    assert client.post(URL, json={**SIGNUPS, "signups": 1}).status_code == 409
    assert server[OWNER]["version"] == 5
    server["owner"] = OTHER
    assert client.get(URL).status_code == 409
    assert client.post(URL, json=SIGNUPS).status_code == 409
    assert server[OTHER]["version"] == 0
    client.headers["X-Muse-Owner"] = OTHER
    assert client.get(URL).json()["outcomes"] == []
    other = client.post(URL, json=SIGNUPS).json()
    assert other["outcome"]["id"] != original["outcome"]["id"]
    assert server[OTHER]["version"] == 1


def test_channel_history_compares_distinct_posts_for_one_campaign_and_goal(server, client):
    campaign = "cmp_a1b2c3d4e5f6"
    other_campaign = "cmp_111111111111"
    doc = server[OWNER]["document"]
    doc["campaigns"].append({**doc["campaigns"][0], "id": other_campaign})
    report = {
        "title": "Mug",
        "channel": "pinterest",
        "campaign_id": campaign,
        "primary_metric": "orders",
        "orders": 2,
        "metrics_version": 2,
        "date": "2026-12-20",
        "post_id": "art-post-1",
    }
    for patch in (
        {},
        {"post_id": "art-post-2", "orders": 0},
        {"post_id": "art-post-3", "orders": 4},
        {"post_id": "art-post-3", "orders": None, "clicks": 18},
        {"channel": "instagram"},
        {"primary_metric": "signups", "signups": 3},
        {"campaign_id": other_campaign},
        {"campaign_id": None},
        {"post_id": None},
        {"metrics_version": 1, "primary_metric": None},
    ):
        saved = client.post(URL, json={**report, **patch})
        assert saved.status_code == 200, saved.text
    history = client.get(URL + "/summary").json()["channel_history"]
    assert history == saved.json()["summary"]["channel_history"]
    groups = {(h["campaign_id"], h["channel"], h["primary_metric"]): h for h in history}
    assert set(groups) == {
        (campaign, "pinterest", "orders"),
        (campaign, "instagram", "orders"),
        (campaign, "pinterest", "signups"),
        (other_campaign, "pinterest", "orders"),
    }
    pins = groups[campaign, "pinterest", "orders"]
    assert pins["posts_with_results"] == 3 and pins["measured_posts"] == 2
    assert pins["recent"] == [
        {"post_id": "art-post-3", "date": "2026-12-20", "value": None},
        {"post_id": "art-post-2", "date": "2026-12-20", "value": 0},
    ]
    assert groups[campaign, "pinterest", "signups"]["recent"][0]["value"] == 3
    server["owner"] = OTHER
    client.headers["X-Muse-Owner"] = OTHER
    assert client.get(URL).json()["summary"]["channel_history"] == []


def test_failed_load_cannot_clear_history_or_confirm_a_save(server, client, monkeypatch):
    async def unavailable(account: AccountSession) -> None:
        raise SupabaseError(503, "Try again.")

    monkeypatch.setattr("src.services.outcomes.load_workspace", unavailable)
    assert client.get(URL).status_code == 503
    assert client.get(URL + "/summary").status_code == 503
    assert client.post(URL, json=SIGNUPS).status_code == 503
    assert server[OWNER]["version"] == 4


def test_unreadable_history_is_preserved_on_write(server, client):
    server[OWNER]["document"]["outcomes"] = {"old": "malformed"}
    assert client.post(URL, json=SIGNUPS).status_code == 409
    assert server[OWNER]["version"] == 4


def test_retries_respect_an_explicit_observation_date(server, client):
    body = {**SIGNUPS, "date": "2026-12-10"}
    saved = client.post(URL, json=body).json()
    assert client.post(URL, json=body).json() == saved
    assert client.post(URL, json={**body, "date": "2026-12-11"}).status_code == 409
    assert server[OWNER]["version"] == 5


def test_stale_or_mismatched_links_do_not_silently_create_unlinked_results(server, client):
    doc = server[OWNER]["document"]
    doc["campaigns"].append(
        {
            **doc["campaigns"][0],
            "id": "cmp_111111111111",
            "audience_id": "aud-cafe-owners",
            "draft_ids": [],
        }
    )
    for link in [
        {"post_id": "stale"},
        {"campaign_id": "cmp_222222222222"},
        {"post_id": "art-post-3", "campaign_id": "cmp_111111111111"},
    ]:
        assert client.post(URL, json={**SIGNUPS, **link}).status_code == 409
    assert server[OWNER]["version"] == 4
