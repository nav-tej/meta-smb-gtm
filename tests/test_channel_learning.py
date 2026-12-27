"""The campaign card learns from the owner's posted work. Offline, fixed-clock service tests."""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from src.models.campaigns import CampaignView
from src.services import campaigns

NOW = datetime(2026, 12, 24, 12, tzinfo=UTC)
ART = Path(__file__).parent / "fixtures" / "campaigns" / "art.json"


@pytest.fixture
def doc() -> dict[str, Any]:
    workspace = json.loads(ART.read_text())
    workspace["outcomes"] = []
    return workspace


def view(doc: dict) -> CampaignView:
    return campaigns.view(campaigns.campaigns(doc)[0], doc, research_live=False, now=NOW)


def publish(doc: dict, number: int, channel: str = "pinterest") -> dict:
    post = campaigns.first_posts(doc)[number - 1]
    post.update(posted=True, channel=channel, posted_at=f"2026-12-{10 + number}")
    return post


def report(doc: dict, post: dict, **counts: int) -> dict:
    result = {
        "id": f"result-{len(doc['outcomes'])}",
        "title": post["offer_ref"],
        "channel": post["channel"],
        "post_id": post["id"],
        "campaign_id": post.get("campaign_id"),
        "created_at": "2026-12-20",
        "status": "reported" if counts else "unknown",
        "measured": list(counts),
        **counts,
    }
    doc["outcomes"].append(result)
    return result


def test_corrections_count_once_and_an_explicit_zero_completes_coverage(doc: dict) -> None:
    first, middle, latest = [publish(doc, i) for i in (1, 2, 3)]
    corrected = report(doc, first, orders=4)
    report(doc, first, orders=99)["created_at"] = "2026-12-21"
    corrected["updated_at"] = "2026-12-22"
    report(doc, latest, orders=2)
    before = deepcopy(doc)
    card = view(doc)
    assert doc == before
    assert card.channel_history.model_dump() == {
        "metric": "orders",
        "window_days": 28,
        "experiment_channel": None,
        "rows": [
            {"channel": "pinterest", "posted": 3, "measured": 2, "positive_posts": 2, "total": 6}
        ],
    }
    assert card.results_logged == 2
    assert card.next_change.change == campaigns.REPEAT_CHANGE

    report(doc, middle, orders=0)
    card = view(doc)
    (row,) = card.channel_history.rows
    assert (row.posted, row.measured, row.positive_posts, row.total) == (3, 3, 2, 6)
    assert "2 of 3 Pinterest posts" in card.next_change.why
    assert "cover photo" in card.next_change.change


@pytest.mark.parametrize(
    ("goal", "metric", "channel", "reported", "experiment"),
    [
        ("subscribers", "signups", "email", "email", "subject line"),
        ("leads", "inquiries", "linkedin", "linkedin", "customer question"),
        ("sales", "orders", "instagram", "instagram_story", "opening image"),
    ],
)
def test_two_positive_posts_on_the_current_channel_suggest_one_experiment(
    doc: dict, goal: str, metric: str, channel: str, reported: str, experiment: str
) -> None:
    doc["campaigns"][0].update(goal=goal, channel=channel)
    for number in (1, 2):
        result = report(doc, publish(doc, number, channel), **{metric: 3})
        result.update(primary_metric=metric, channel=reported)
    card = view(doc)
    assert card.channel_history.metric == metric
    assert card.channel_history.experiment_channel == channel
    assert card.channel_history.rows[0].total == 6
    assert card.next_change.kind == "repeat_with_one_change"
    assert metric in card.next_change.why
    assert experiment in card.next_change.change


def test_success_on_one_channel_does_not_choose_the_next_step_for_another(doc: dict) -> None:
    for number in (1, 2):
        report(doc, publish(doc, number), orders=1)
    report(doc, publish(doc, 3, "email"), orders=5)
    card = view(doc)
    assert [(r.channel, r.positive_posts) for r in card.channel_history.rows] == [
        ("pinterest", 2),
        ("email", 1),
    ]
    assert card.next_change.change == campaigns.REPEAT_CHANGE
    doc["campaigns"][0]["channel"] = "email"
    assert view(doc).next_change.change == campaigns.REPEAT_CHANGE


def test_unseen_latest_post_keeps_distribution_advice_even_after_two_wins(doc: dict) -> None:
    for number in (1, 2):
        report(doc, publish(doc, number), orders=1)
    report(doc, publish(doc, 3), orders=0, reach=0)
    card = view(doc)
    assert card.channel_history.rows[0].measured == 3
    assert card.next_change.change == campaigns.UNSEEN_CHANGE


def test_a_campaign_draft_keeps_its_goal_when_settings_change(doc: dict) -> None:
    campaigns.research(doc)["first_posts"] = []
    campaign_id = doc["campaigns"][0]["id"]
    when = NOW - timedelta(days=8)
    doc, draft, _ = campaigns.create_post(doc, campaign_id, "snapshot-test", now=when)
    assert draft["goal"] == "sales"
    doc, post, _ = campaigns.update_post(
        doc, campaign_id, draft["id"], {"status": "posted"}, now=when
    )
    report(doc, post, orders=2, signups=90)
    doc["onboarding"]["goal"] = "subscribers"
    assert view(doc).channel_history.rows[0].total == 2
    doc["campaigns"][0]["goal"] = "subscribers"
    card = view(doc)
    assert "2 orders" in card.next_change.why
    assert card.channel_history is None


def test_a_setup_result_uses_its_saved_question_then_the_onboarding_goal(doc: dict) -> None:
    result = report(doc, publish(doc, 1), orders=9, signups=2)
    result["campaign_id"] = doc["campaigns"][0]["id"]
    doc["onboarding"]["goal"] = "subscribers"
    assert view(doc).channel_history is None
    result["primary_metric"] = "orders"
    assert view(doc).channel_history.rows[0].total == 9
    doc["onboarding"]["goal"] = "sales"
    result["primary_metric"] = "signups"
    assert view(doc).channel_history is None
    assert "signed up" in view(doc).next_change.why


@pytest.mark.parametrize("standalone", [True, False])
def test_unknown_replaces_a_count_and_reopens_that_post_in_its_original_context(
    doc: dict, standalone: bool
) -> None:
    first, latest = publish(doc, 1), publish(doc, 2)
    old = report(doc, latest, orders=3)
    answer = report(doc, latest)
    answer["created_at"] = "2026-12-22"
    campaign_id = doc["campaigns"][0]["id"]
    if not standalone:
        old["campaign_id"] = answer["campaign_id"] = campaign_id
    card = view(doc)
    (row,) = card.channel_history.rows
    assert (row.posted, row.measured, row.total) == (2, 0, None)
    assert card.next_change.kind == "measure_next_time"
    assert parse_qs(urlsplit(card.log_href).query)["post"] == [first["id"]]
    recheck = urlsplit(card.recheck_href)
    assert recheck.path == "/progress"
    query = parse_qs(recheck.query)
    assert query["post"] == [latest["id"]]
    assert query.get("campaign") == (None if standalone else [campaign_id])


@pytest.mark.parametrize(
    "invalid",
    [
        {"post_id": None},  # A title match alone cannot support channel advice.
        {"campaign_id": "cmp_000000000000"},
        {"channel": "facebook_feed"},
        {"starter_goal": "sale"},
        {"measured": None},
        {"measured": ["clicks"], "clicks": 2},
        {"orders": True},
        {"created_at": "2026-12-10"},  # Before publication.
        {"created_at": "2026-11-30", "updated_at": "2026-12-21"},  # Before draft generation.
        {"updated_at": "2026-12-25"},
    ],
)
def test_unreliable_reports_leave_a_gap_instead_of_counting_zero(doc: dict, invalid: dict) -> None:
    report(doc, publish(doc, 1), orders=2).update(invalid)
    (row,) = view(doc).channel_history.rows
    assert (row.posted, row.measured, row.positive_posts, row.total) == (1, 0, 0, None)


def test_only_recent_posts_for_the_same_offer_and_audience_are_shown(doc: dict) -> None:
    first, second, third = [publish(doc, i) for i in (1, 2, 3)]
    first["written_at"] = "2026-11-01"
    first["posted_at"] = (NOW - timedelta(days=28)).isoformat()
    second["offer_ref"] = "A different mug"
    third["audience_id"] = "aud-cafe-owners"
    assert view(doc).channel_history.rows[0].posted == 1
    first["posted_at"] = (NOW - timedelta(days=28, seconds=1)).isoformat()
    assert view(doc).channel_history is None
    first["posted_at"] = NOW.isoformat()
    campaigns.research(doc)["audiences"][0]["name"] = "A different audience"
    assert view(doc).channel_history is None
