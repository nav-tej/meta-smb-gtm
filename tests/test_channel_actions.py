"""Campaign results can revisit a missing count without duplicating the original post."""

from datetime import timedelta
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import pytest

from tests import test_channel_learning as learning
from tests.test_channel_learning import NOW, publish, report, view
from tests.test_review_fixes_dec26 import campaign_post

doc = learning.doc


def saved(doc: dict, post: dict, **counts: int) -> dict:
    row = report(doc, post, **counts)
    row.update(
        id=str(UUID(int=len(doc["outcomes"]), version=4)),
        created_at=(NOW - timedelta(days=1)).isoformat(),
        primary_metric="orders",
    )
    return row


def test_latest_missing_count_per_channel_and_zero_moves_on(doc: dict) -> None:
    older, newer = publish(doc, 1), publish(doc, 2)
    email = publish(doc, 3, "email")
    unknown = saved(doc, newer)
    saved(doc, email, clicks=4)
    card = view(doc)
    assert card.channel_followups == {"pinterest": newer["id"], "email": email["id"]}

    # The setup answer was logged outside a campaign. Its edit keeps that attribution.
    update = card.result_actions[newer["id"]]
    assert update.kind == "update" and update.href
    url = urlsplit(update.href)
    assert url.path == "/progress" and parse_qs(url.query)["post"] == [newer["id"]]
    assert "campaign" not in parse_qs(url.query)
    first = card.result_actions[older["id"]]
    assert first.kind == "log" and first.href
    query = parse_qs(urlsplit(first.href).query)
    assert query["post"] == [older["id"]] and query["campaign"] == [card.campaign.id]

    unknown.update(status="reported", measured=["orders"], orders=0, updated_at=NOW.isoformat())
    card = view(doc)
    assert card.channel_followups == {"pinterest": older["id"], "email": email["id"]}
    assert card.result_actions[newer["id"]].kind == "update"
    saved(doc, older, orders=2)
    assert view(doc).channel_followups == {"email": email["id"]}


@pytest.mark.parametrize(("channel", "days"), [("pinterest", 3), ("email", 7)])
def test_wait_for_the_publication_channel_then_expire(doc: dict, channel: str, days: int) -> None:
    post = publish(doc, 1, channel)
    post["written_at"] = (NOW - timedelta(days=30)).isoformat()
    for age, expected in [
        (timedelta(days=days, seconds=-1), {}),
        (timedelta(days=days), {channel: post["id"]}),
        (timedelta(days=28), {channel: post["id"]}),
        (timedelta(days=28, seconds=1), {}),
    ]:
        post["posted_at"] = (NOW - age).isoformat()
        assert view(doc).channel_followups == expected


@pytest.mark.parametrize("match", ["legacy", "title", "missing-id", "missing-creation"])
def test_uneditable_answers_are_recorded_only(doc: dict, match: str) -> None:
    post = publish(doc, 1)
    row = saved(doc, post, clicks=6, reach=140)
    if match == "legacy":
        del row["measured"], row["status"]
    elif match == "title":
        del row["post_id"]
    elif match == "missing-id":
        del row["id"]
    else:
        # The edit date establishes recency but cannot replace the required creation date.
        row["updated_at"] = row.pop("created_at")
    card = view(doc)
    action = card.result_actions[post["id"]]
    assert action.kind == "recorded" and action.href is None
    assert card.channel_followups == {}
    assert card.log_href is None and card.recheck_href is None


@pytest.mark.parametrize("status", ["paused", "archived"])
def test_inactive_campaigns_never_prompt(doc: dict, status: str) -> None:
    publish(doc, 1)
    doc["campaigns"][0]["status"] = status
    assert view(doc).channel_followups == {}


def test_matching_history_does_not_borrow_another_campaigns_action(doc: dict) -> None:
    local = publish(doc, 1)
    other = {**doc["campaigns"][0], "id": "cmp_222222222222", "draft_ids": []}
    doc["campaigns"].append(other)
    post = campaign_post("sales", campaign_id=other["id"])
    doc["campaign_posts"] = [post]
    card = view(doc)
    assert card.channel_history.rows[0].posted == 2
    assert post["id"] not in card.result_actions
    assert card.channel_followups == {"pinterest": local["id"]}

    post["campaign_id"] = card.campaign.id
    saved(doc, post)
    card = view(doc)
    assert card.channel_followups == {"pinterest": post["id"]}
    action = card.result_actions[post["id"]]
    assert action.kind == "update" and action.href
    assert parse_qs(urlsplit(action.href).query)["campaign"] == [card.campaign.id]
