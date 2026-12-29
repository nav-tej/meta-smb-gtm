"""Personal curation uses a seller's own campaign, confirmed counts and draft signals."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest

from src.models.post_angles import ANGLE_BY_STRUCTURE
from src.services import campaigns, playbooks
from src.services.draft_angles import choose_structure
from tests.test_campaign_posts import fixture

NOW = datetime(2026, 12, 28, 12, tzinfo=UTC)
CELL = playbooks.load_cells()["instagram.feed.sales"]
FIRST, SECOND, THIRD = CELL.structures


def make_posts(n=3):
    doc = fixture("art")
    doc["campaigns"][0].update(channel="instagram", goal="sales")
    doc["outcomes"] = []
    campaign = campaigns.campaigns(doc)[0]
    for i in range(n):
        start = NOW - timedelta(days=9 - i)
        doc, post, _ = campaigns.create_post(doc, campaign.id, f"request{i:03}", now=start)
        doc, _, _ = campaigns.update_post(
            doc, campaign.id, post["id"], {"status": "posted"}, now=start + timedelta(hours=1)
        )
    return doc, campaign


def report(doc, index=1, **extra):
    post = doc["campaign_posts"][index]
    result = {
        "created_at": (NOW - timedelta(hours=6)).isoformat(),
        "post_id": post["id"],
        "campaign_id": post["campaign_id"],
        "channel": "instagram_feed",
        "primary_metric": "orders",
        "status": "reported",
        "measured": ["orders"],
        "orders": 2,
        **extra,
    }
    doc["outcomes"].append(result)
    return result


def test_every_cell_has_known_angle_labels():
    ids = [s.id for cell in playbooks.load_cells().values() for s in cell.structures]
    assert len(ids) == len(set(ids))
    assert set(ids) == ANGLE_BY_STRUCTURE.keys()
    assert set(ANGLE_BY_STRUCTURE.values()) <= {
        "question",
        "belief_vs_reality",
        "client_problem",
        "behind_the_making",
        "scene_or_use",
        "gift_idea",
        "detail_or_spec",
        "story_or_why",
        "seasonal_or_new",
        "proof_or_result",
        "excerpt",
        "offer_or_cta",
    }


def test_try_each_then_use_linked_positive_and_never_repeat_immediately():
    doc, campaign = make_posts(2)
    report(doc, channel="instagram_story")
    before = deepcopy(doc)
    assert choose_structure(doc, campaign, CELL, now=NOW) == (
        THIRD,
        False,
        "A new angle to try.",
        "gift_idea",
    )
    assert doc == before
    doc, third, _ = campaigns.create_post(doc, campaign.id, "after002", now=NOW)
    assert third["angle"] == "gift_idea"
    doc, fourth, _ = campaigns.create_post(doc, campaign.id, "after003", now=NOW)
    assert fourth["structure_id"] == SECOND.id and fourth["revisit"]
    assert fourth["angle"] == "behind_the_making"
    assert "2 orders" in fourth["angle_reason"] and "early" in fourth["angle_reason"]
    assert choose_structure(doc, campaign, CELL)[0] != SECOND


@pytest.mark.parametrize(
    "invalid",
    [
        {"post_id": None, "title": "Speckled stoneware mug"},
        {"campaign_id": None},
        {"campaign_id": "cmp_999999999999"},
        {"channel": "pinterest"},
        {"channel": "instagram_video"},
        {"starter_goal": "sale"},
        {"primary_metric": "inquiries"},
        {"orders": 0},
        {"orders": True},
        {"orders": 0.5},
        {"measured": None},
        {"measured": ["clicks"], "clicks": 50},
        {"status": "unknown"},
        {"status": "invalid"},
        {"created_at": None},
        {"created_at": "2026-01-01"},
        {"created_at": "2027-01-01"},
    ],
)
def test_no_signal_from_a_mismatched_or_unmeasured_result(invalid):
    doc, campaign = make_posts()
    report(doc, **invalid)
    pick, revisit, why, _ = choose_structure(doc, campaign, CELL, now=NOW)
    assert pick == FIRST and revisit and "reported" not in why


@pytest.mark.parametrize(
    "changes",
    [
        {"audience_id": "other"},
        {"offer_ref": "Another offer"},
        {"campaign_id": "cmp_123456780000"},
        {"goal": "readers"},
        {"channel": "pinterest"},
        {"cell_id": "instagram.feed.readers"},
        {"structure_id": ["invalid"]},
    ],
)
def test_history_does_not_transfer_from_other_contexts(changes):
    doc, campaign = make_posts()
    report(doc)
    doc["campaign_posts"][1].update(changes)
    pick, revisit, why, _ = choose_structure(doc, campaign, CELL, now=NOW)
    # The second structure is now unseen in this campaign.
    assert pick == SECOND and not revisit and "reported" not in why


def test_correction_can_remove_and_restore_preference_and_never_double_count():
    doc, campaign = make_posts()
    report(doc)
    changed = report(doc, orders=0, updated_at=NOW.isoformat())
    assert choose_structure(doc, campaign, CELL, now=NOW)[0] == FIRST
    changed["orders"] = 1
    pick, _, why, _ = choose_structure(doc, campaign, CELL, now=NOW)
    assert pick == SECOND and "1 order " in why and "early" in why
    changed.update(status="unknown")
    assert choose_structure(doc, campaign, CELL, now=NOW)[0] == FIRST


def test_latest_mismatched_result_invalidates_old_credit():
    doc, campaign = make_posts()
    report(doc)
    report(doc, campaign_id="cmp_999999999999", updated_at=NOW.isoformat())
    assert choose_structure(doc, campaign, CELL, now=NOW)[0] == FIRST


def test_ambiguous_id_cannot_credit_either_post():
    doc, campaign = make_posts()
    report(doc)
    doc["campaign_posts"].append(dict(doc["campaign_posts"][1]))
    pick, revisit, why, _ = choose_structure(doc, campaign, CELL, now=NOW)
    assert pick == SECOND and not revisit and "reported" not in why


@pytest.mark.parametrize("date", [None, "unreadable", "2026-12-01", "2026-12-30"])
def test_result_needs_a_valid_publication_date(date):
    doc, campaign = make_posts()
    report(doc)
    doc["campaign_posts"][1]["posted_at"] = date
    assert choose_structure(doc, campaign, CELL, now=NOW)[0] == FIRST


def test_a_two_structure_cell_alternates_and_explains_the_return():
    doc = fixture("services")
    doc["outcomes"] = []
    campaign = campaigns.campaigns(doc)[0]
    first, second = playbooks.load_cells()["linkedin.post.leads"].structures
    for i in range(2):
        doc, post, _ = campaigns.create_post(
            doc, campaign.id, f"service{i:03}", now=NOW - timedelta(days=2)
        )
        doc, _, _ = campaigns.update_post(
            doc, campaign.id, post["id"], {"status": "posted"}, now=NOW - timedelta(days=1)
        )
    report(
        doc, 0, channel="linkedin", primary_metric="inquiries", inquiries=2, measured=["inquiries"]
    )
    doc, next_post, _ = campaigns.create_post(doc, campaign.id, "service003", now=NOW)
    assert next_post["structure_id"] == first.id
    assert "2 inquiries" in next_post["angle_reason"]
    _, following, _ = campaigns.create_post(doc, campaign.id, "service004", now=NOW)
    assert following["structure_id"] == second.id


@pytest.mark.parametrize(
    "reason", ["not_my_voice", "not_true", "wrong_audience", "no_time", "other"]
)
def test_skip_reason_only_matters_for_voice_or_accuracy(reason):
    doc, campaign = make_posts()
    doc["campaign_posts"][0].update(status="skipped", skip_reason=reason)
    pick, _, why, _ = choose_structure(doc, campaign, CELL, now=NOW)
    if reason in ("not_my_voice", "not_true"):
        assert pick == SECOND and "skipped" in why
    else:
        assert pick == FIRST
    doc["campaign_posts"][1].update(status="skipped", skip_reason="not_true")
    pick, _, why, _ = choose_structure(doc, campaign, CELL, now=NOW)
    assert pick != THIRD
    if reason in ("not_my_voice", "not_true"):
        assert "check" in why and "skipped" in why


def test_two_heavy_rewrites_outweigh_a_positive_result():
    doc, campaign = make_posts(6)
    report(doc, 0)
    earlier, later = (doc["campaign_posts"][i] for i in (0, 3))
    earlier["line_sources"] = later["line_sources"] = ["suggestion", "own_words"]
    earlier["edited_share"] = 0.8
    for share in (0.6, None, -1, True, 1.2, "0.9"):
        later["edited_share"] = share
        assert choose_structure(doc, campaign, CELL, now=NOW)[0] == FIRST
    later["edited_share"] = 0.61
    pick, _, why, _ = choose_structure(doc, campaign, CELL, now=NOW)
    assert pick == SECOND and "rewrote" in why
    later["line_sources"] = ["suggestion", "ask"]
    assert choose_structure(doc, campaign, CELL, now=NOW)[0] == FIRST


def test_distinct_positive_posts_count_more_than_one_large_count():
    doc, campaign = make_posts(6)
    report(doc, 0, orders=10)
    report(doc, 1, orders=1)
    report(doc, 4, orders=1)
    pick, _, why, _ = choose_structure(doc, campaign, CELL, now=NOW)
    assert pick == SECOND and "2 posts" in why and "10" not in why


def test_no_goal_borrowed_when_a_cell_is_missing_or_different():
    doc, campaign = make_posts(0)
    for cell in (None, playbooks.load_cells()["instagram.feed.readers"]):
        assert choose_structure(doc, campaign, cell, now=NOW) == (None, False, "", None)


@pytest.mark.parametrize("metric", ["orders", None, "clicks", []])
def test_readers_reuses_only_the_actual_saved_question(metric):
    doc = fixture("author")
    doc["campaigns"][0].update(channel="email", goal="readers")
    doc["outcomes"] = []
    campaign = campaigns.campaigns(doc)[0]
    for i in range(2):
        doc, post, _ = campaigns.create_post(
            doc, campaign.id, f"author00{i}", now=NOW - timedelta(days=2)
        )
        doc, _, _ = campaigns.update_post(
            doc, campaign.id, post["id"], {"status": "posted"}, now=NOW - timedelta(days=1)
        )
    report(doc, 0, primary_metric=metric, channel="email")
    _, draft, _ = campaigns.create_post(doc, campaign.id, "author003", now=NOW)
    assert ("2 copies sold" in draft["angle_reason"]) == (metric == "orders")
