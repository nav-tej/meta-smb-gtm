"""Offline result edits through the API, including retries from other tabs and accounts."""

from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta

import pytest

from scripts.creator_test_report import goal_result
from src.models.outcome import result_goal_count
from src.models.starter_posts import StarterPostRequest
from src.services import campaigns, starter_posts
from tests import test_result_guarantees as guarantees
from tests.test_result_guarantees import (
    CAMPAIGN,
    OTHER,
    Clock,
    doc,
    first_posts,
    mark_posted,
    post,
    stored,
    typed,
)

server = guarantees.server
client = guarantees.client
START = datetime(2026, 12, 20, tzinfo=UTC)
DAY = timedelta(days=1)
POST = "art-post-1"


@pytest.fixture
def clock(monkeypatch):
    clock = Clock(START)
    monkeypatch.setattr("src.models.outcome.datetime", clock)
    return clock


def save(client, body):
    response = post(client, body)
    assert response.status_code == 200, response.text
    assert not response.json()["already_saved"]
    return response.json()["outcome"]


def revision(row):
    return {
        "previous_result_id": row["id"],
        "previous_updated_at": row["updated_at"] or row["created_at"],
    }


@pytest.mark.parametrize("draft_goal,metric", [("subscribers", "signups"), (None, "inquiries")])
def test_first_measured_zero_and_later_edit_count_once(server, client, clock, draft_goal, metric):
    link = {"post_id": "campaign-pin-1", "campaign_id": CAMPAIGN}
    doc(server)["campaigns"][0]["goal"] = "leads"
    doc(server)["campaign_posts"] = [
        {
            "id": link["post_id"],
            "campaign_id": CAMPAIGN,
            "goal": draft_goal,
            "channel": "pinterest",
            "status": "posted",
            "posted_at": START.isoformat(),
        }
    ]
    original = {
        **link,
        "request_id": "save-unknown",
        "status": "unknown",
        "notes": "Waiting on the shop",
        "minutes": 26,
    }
    unknown = save(client, original)
    assert unknown["primary_metric"] == metric and unknown[metric] is None
    assert unknown["first_goal_counted_at"] is None
    doc(server)["campaigns"][0]["goal"] = "sales"
    clock.at += DAY
    zero = {
        **link,
        **revision(unknown),
        **typed(clicks=13, revenue=0, **{metric: 0}),
        "request_id": "update-zero",
    }
    measured = save(client, zero)
    assert measured["status"] == "reported" and measured[metric] == 0
    assert measured["first_goal_counted_at"] == measured["updated_at"] == clock.at.isoformat()
    clock.at += DAY
    edit = {**link, **revision(measured), **typed(**{metric: 4}), "request_id": "update-four"}
    current = save(client, edit)
    for field in ("id", "created_at", "date", "notes", "minutes", "primary_metric"):
        assert current[field] == unknown[field]
    assert current["first_goal_counted_at"] == measured["first_goal_counted_at"]
    assert current["updated_at"] == clock.at.isoformat()
    assert current["measured"] == ["clicks", "revenue", metric]
    assert (current["clicks"], current["revenue"], current[metric]) == (13, 0, 4)
    assert goal_result(doc(server), START, START + DAY) == "not_counted"
    assert goal_result(doc(server), START + DAY, START + 2 * DAY) == "counted"
    assert goal_result(doc(server), START + 2 * DAY, START + 3 * DAY) == "not_counted"

    # A response lost before either edit must never restore an earlier revision.
    for attempt in (original, zero, edit):
        replay = post(client, attempt).json()
        assert replay["already_saved"] and replay["outcome"] == current
        summary = replay["summary"]
        assert summary["moves_count"] == 1 and summary["unknown_results"] == 0
        assert summary["total_" + metric] == 4 and summary["counted"][metric] == 1
        (history,) = summary["channel_history"]
        assert history["results_logged"] == history["results_reported"] == 1
        assert history["latest"][0]["value"] == 4
    assert server["loads"] == 6 and server["saves"] == 3
    assert post(client, {**original, "notes": "Changed"}).status_code == 409
    assert post(client, {**edit, **revision(current)}).status_code == 409
    erase = {**link, **revision(current), "status": "unknown", "request_id": "try-erase"}
    assert post(client, erase).status_code == 422
    assert server["saves"] == 3 and len(stored(server)) == 1


@pytest.mark.parametrize("via_campaign", [True, False])
def test_setup_post_opened_directly_and_via_campaign_guards_both_tabs(
    server, client, clock, via_campaign
):
    doc(server)["onboarding"]["goal"] = "subscribers"
    link = {"post_id": POST, "campaign_id": CAMPAIGN if via_campaign else None}
    other = {"post_id": POST, "campaign_id": None if via_campaign else CAMPAIGN}
    saved = save(client, {**link, **typed(signups=5), "request_id": "setup-first"})
    assert saved["primary_metric"] == "signups"
    stale = {**other, **typed(signups=2), "request_id": "setup-second"}
    assert post(client, stale).status_code == 409
    assert post(client, {**stale, **revision(saved)}).status_code == 409
    clock.at += DAY
    edit = {**link, **revision(saved), **typed(signups=0), "request_id": "setup-edit"}
    assert save(client, edit)["signups"] == 0
    assert post(client, {**edit, "request_id": "setup-stale", "signups": 7}).status_code == 409
    assert server["saves"] == 2 and len(stored(server)) == 1
    assert stored(server)[0]["signups"] == 0


@pytest.mark.parametrize(
    "goal,metric",
    [
        ("subscribers", "signups"),
        ("sale", "orders"),
        ("book_sales", "orders"),
        ("call", "bookings"),
        ("reply", "inquiries"),
        ("message", "inquiries"),
    ],
)
def test_posted_starter_keeps_its_own_question(server, client, clock, goal, metric):
    body = StarterPostRequest(
        flow_id="starter-click-01", channel="pinterest", title="Offer", starter_goal=goal
    )
    initial = doc(server)
    initial.update(campaigns=[], outcomes=[], onboarding={"goal": "leads"})
    saved_doc, starter, created = starter_posts.with_post(initial, body, clock.at - 5 * DAY)
    assert created and starter["starter_goal"] == goal
    initial.update(saved_doc)
    # Reposting the same browser flow after changing setup cannot replace its goal.
    _, again, created = starter_posts.with_post(
        initial, body.model_copy(update={"starter_goal": "sale"}), clock.at
    )
    assert not created and again["starter_goal"] == goal
    initial["onboarding"]["goal"] = "sales" if metric != "orders" else "subscribers"
    link = {"post_id": starter["id"], "request_id": "unknown-first"}
    assert post(client, {**link, "status": "unknown", "starter_goal": "sale"}).status_code == 422
    unknown = save(client, {**link, "status": "unknown"})
    assert result_goal_count(unknown) == metric and unknown["starter_goal"] == goal
    clock.at += DAY
    updated = save(
        client, {**link, **typed(**{metric: 2}), **revision(unknown), "request_id": "count-later"}
    )
    assert updated["id"] == unknown["id"] and len(stored(server)) == 1
    assert result_goal_count(updated) == metric
    assert updated["first_goal_counted_at"] == clock.at.isoformat()
    assert goal_result(doc(server), clock.at, clock.at + DAY) == "counted"
    if goal == "call":
        assert updated["inquiries"] is None and updated["bookings"] == 2
        assert updated["primary_metric"] is None


def test_saved_starter_is_independent_of_later_setup_research(server, client, clock):
    pid = "starter_0123456789ab"
    document = doc(server)
    document["onboarding"]["goal"] = "leads"
    document["starter_posts"] = [
        {
            "id": pid,
            "offer_ref": "Spring collection",
            "channel": "pinterest",
            "posted": True,
            "posted_at": (clock.at - DAY).isoformat(),
        }
    ]
    original = save(client, {"post_id": pid, "request_id": "starter-first", "status": "unknown"})
    assert original["primary_metric"] == "inquiries" and original["post_id"] == pid
    clock.at += DAY
    document = doc(server)
    document["preferences"]["profile_meta"]["research"]["posts_completed_at"] = clock.at.isoformat()
    document["onboarding"]["goal"] = "sales"
    correction = {
        **revision(original),
        **typed(inquiries=0),
        "post_id": pid,
        "request_id": "starter-zero",
    }
    saved = post(client, correction)
    assert saved.status_code == 200, saved.text
    row = saved.json()["outcome"]
    assert row["id"] == original["id"] and row["primary_metric"] == "inquiries"
    assert row["inquiries"] == 0 and not row["campaign_id"] and not row["starter_goal"]
    assert saved.json()["summary"]["channel_history"] == []
    assert post(client, {**correction, "request_id": "starter-stale"}).status_code == 409
    assert len(stored(server)) == 1


def test_owner_bound_correction_and_retry_keys(server, client, clock):
    server[OTHER]["document"] = copy.deepcopy(doc(server))
    first = {"post_id": POST, "request_id": "owner-first", "status": "unknown"}
    original = save(client, first)
    clock.at += DAY
    edit = {"post_id": POST, "request_id": "owner-edit", **revision(original), **typed(orders=8)}
    save(client, edit)
    server["owner"] = OTHER
    assert post(client, edit).status_code == 409
    assert server["loads"] == 2
    client.headers["X-Muse-Owner"] = OTHER
    second = save(client, first)
    assert second["id"] != original["id"]
    assert post(client, edit).status_code == 409
    clock.at += DAY
    save(client, {**edit, **revision(second), "orders": 1})
    assert stored(server)[0]["orders"] == 8 and stored(server, OTHER)[0]["orders"] == 1


def test_call_starter_isolated_from_matching_setup_title(server, client, clock):
    mark_posted(server, POST, START.isoformat())
    first = {"starter_goal": "call", "status": "unknown", "request_id": "call-initial"}
    assert post(client, {**first, "post_id": POST}).status_code == 422
    original = save(client, first)
    clock.at += DAY
    edit = {**revision(original), **typed(bookings=0), "request_id": "call-correction"}
    assert post(client, {**edit, "starter_goal": "message"}).status_code == 409
    saved = save(client, {**edit, "starter_goal": "call"})
    assert saved["primary_metric"] is None and result_goal_count(saved, "orders") == "bookings"
    assert saved["first_goal_counted_at"] == clock.at.isoformat()
    assert goal_result(doc(server), clock.at, clock.at + DAY) == "counted"
    assert campaigns.logged_for(doc(server)) == {} and len(stored(server)) == 1


@pytest.mark.parametrize("boundary", ["written_at", "created_at", "posts_completed_at"])
def test_regenerated_setup_post_can_reuse_id_without_editing_old_result(
    server, client, clock, boundary
):
    original = save(client, {"post_id": POST, **typed(orders=3), "request_id": "old-post"})
    clock.at += DAY
    target = (
        campaigns.research(doc(server))
        if boundary == "posts_completed_at"
        else first_posts(server)[0]
    )
    target[boundary] = clock.at.isoformat()
    mark_posted(server, POST, clock.at.isoformat())
    assert POST not in campaigns.logged_for(doc(server))
    fresh = {"post_id": POST, **typed(orders=0), "request_id": "fresh-post"}
    assert post(client, {**fresh, **revision(original)}).status_code == 409
    saved = save(client, fresh)
    assert saved["id"] != original["id"]
    assert [row["orders"] for row in stored(server)] == [3, 0]
    assert campaigns.logged_for(doc(server))[POST]["id"] == saved["id"]


def test_retry_warning_belongs_to_the_attempt_not_every_revision(server, client, clock):
    original = {
        "request_id": "missing-campaign",
        "post_id": POST,
        "campaign_id": "cmp_000000000000",
        **typed(orders=1),
    }
    first = post(client, original).json()
    assert first["link_note"] and first["outcome"]["post_id"] == POST
    assert first["outcome"]["campaign_id"] is None
    clock.at += DAY
    edit = {
        "post_id": POST,
        "request_id": "corrected-number",
        **revision(first["outcome"]),
        **typed(orders=2),
    }
    updated = save(client, edit)
    for attempt, warning in ((original, first["link_note"]), (edit, None)):
        retry = post(client, attempt).json()
        assert retry["already_saved"] and retry["outcome"] == updated
        assert retry["link_note"] == warning
    assert server["saves"] == 2 and len(stored(server)) == 1
