"""Offline Results route checks for a goal changed while the first report was open."""

from __future__ import annotations

import pytest

from src.models.outcome import result_goal_count
from tests import test_result_guarantees as guarantees
from tests.test_result_corrections import revision
from tests.test_result_guarantees import CAMPAIGN, OWNER, SECOND, TITLE, URL, doc, stored, typed

server = guarantees.server
client = guarantees.client
EXPECTED = "X-Muse-Expected-Metric"
CURRENT = "X-Muse-Current-Goal"
POSTED_AT = "2026-12-20T09:00:00+00:00"


def report(client, expected, **body):
    return client.post(
        URL,
        json={"title": TITLE, "channel": "pinterest", "request_id": "first-report", **body},
        headers={EXPECTED: expected},
    )


def assert_changed(response, server, question):
    assert response.status_code == 409, response.text
    assert response.headers[CURRENT] == question
    assert response.json()["detail"] == "Your goal changed. Review the new question before saving."
    assert server["saves"] == 0 and stored(server) == [] and server[OWNER]["version"] == 4


@pytest.mark.parametrize(
    "setup,expected,question",
    [
        ({"goal": "subscribers"}, "orders", "subscribers"),
        ({"goal": "leads"}, "signups", "leads"),
        ({"goal": "sales"}, "inquiries", "sale"),
        ({"goal": "readers", "creator_kind": "books"}, "signups", "book_sales"),
        ({"goal": "unrecognized\r\nvalue"}, "bookings", "sale"),
    ],
)
def test_changed_question_returns_only_a_known_goal_and_writes_nothing(
    server, client, setup, expected, question
):
    doc(server)["onboarding"].update(setup)
    refused = report(client, expected, **typed(**{expected: 3}))
    assert_changed(refused, server, question)


@pytest.mark.parametrize("invalid", ["", "ORDERS", "sale", "clicks", "revenue", "orders,signups"])
def test_invalid_precondition_is_rejected_before_workspace_read(server, client, invalid):
    response = report(client, invalid, status="unknown")
    assert response.status_code == 422 and CURRENT not in response.headers
    assert server["loads"] == server["saves"] == 0


def test_account_switch_refusal_does_not_reveal_the_new_owners_question(server, client):
    server["owner"] = guarantees.OTHER
    response = report(client, "signups", status="unknown")
    assert response.status_code == 409 and CURRENT not in response.headers
    assert server["loads"] == server["saves"] == 0


def test_reviewed_save_can_reuse_refused_key_and_replay_after_another_switch(server, client):
    doc(server)["onboarding"]["goal"] = "subscribers"
    assert_changed(report(client, "orders", **typed(orders=2)), server, "subscribers")
    first = report(client, "signups", **typed(signups=0))
    assert first.status_code == 200 and not first.json()["already_saved"]
    saved = first.json()["outcome"]
    assert saved["primary_metric"] == "signups" and saved["signups"] == 0
    doc(server)["onboarding"]["goal"] = "sales"
    retry = report(client, "signups", **typed(signups=0))
    assert retry.status_code == 200 and retry.json()["already_saved"]
    assert retry.json()["outcome"] == saved and CURRENT not in retry.headers
    assert server["saves"] == len(stored(server)) == 1
    assert "orders" not in stored(server)[0]


def test_correction_keeps_original_question_even_after_setup_changes(server, client):
    link = {"post_id": "art-post-1"}
    first = report(client, "orders", **link, status="unknown").json()["outcome"]
    doc(server)["onboarding"]["goal"] = "leads"
    correction = report(
        client, "orders", **link, **revision(first), **typed(orders=2), request_id="correct-count"
    )
    assert correction.status_code == 200 and CURRENT not in correction.headers
    (saved,) = stored(server)
    assert saved["id"] == first["id"] and saved["primary_metric"] == "orders"
    assert saved["orders"] == 2 and server["saves"] == 2
    # A competing first report must still get the usual stale-result refusal.
    conflict = report(client, "orders", **link, **typed(orders=5), request_id="another-tab")
    assert conflict.status_code == 409 and CURRENT not in conflict.headers
    assert server["saves"] == 2


@pytest.mark.parametrize("question,metric", [("call", "bookings"), ("message", "inquiries")])
def test_saved_starter_question_requires_a_valid_link(server, client, question, metric):
    pid = "starter_0123456789ab"
    doc(server)["starter_posts"] = [
        {
            "id": pid,
            "channel": "pinterest",
            "offer_ref": TITLE,
            "posted": True,
            "posted_at": POSTED_AT,
            "starter_goal": question,
        }
    ]
    refused = report(client, "orders", post_id=pid, status="unknown")
    assert_changed(refused, server, question)
    missing = report(client, metric, post_id="starter_000000000000", status="unknown")
    assert_changed(missing, server, "sale")
    saved = report(client, metric, post_id=pid, **typed(**{metric: 1}))
    assert saved.status_code == 200 and saved.json()["outcome"]["starter_goal"] == question
    assert result_goal_count(stored(server)[0]) == metric


def test_campaign_draft_goal_applies_only_with_its_own_campaign(server, client):
    doc(server)["campaigns"][0]["goal"] = "leads"
    guarantees.add_campaign(server, SECOND, goal="leads")
    link = {"post_id": "campaign-pin-1", "campaign_id": CAMPAIGN}
    doc(server)["campaign_posts"] = [
        {
            "id": link["post_id"],
            "campaign_id": CAMPAIGN,
            "goal": "subscribers",
            "channel": "pinterest",
            "status": "posted",
            "posted_at": POSTED_AT,
        }
    ]
    mismatched = report(
        client, "signups", post_id=link["post_id"], campaign_id=SECOND, status="unknown"
    )
    assert_changed(mismatched, server, "sale")
    campaign_only = report(client, "orders", campaign_id=CAMPAIGN, status="unknown")
    assert_changed(campaign_only, server, "leads")
    assert_changed(report(client, "inquiries", **link, status="unknown"), server, "subscribers")
    saved = report(client, "signups", **link, **typed(signups=4))
    assert saved.status_code == 200 and saved.json()["link_note"] is None
    (row,) = stored(server)
    assert row["primary_metric"] == "signups" and row["campaign_id"] == CAMPAIGN
