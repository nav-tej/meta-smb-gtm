"""Saved starter evidence in the weekly cohorts and creator scorecard."""

from datetime import timedelta

import pytest

from scripts import cohort_report, creator_test_report
from tests.test_cohort_report import IDS, MONDAY, FakeBackend, at, cells, document

NOW = MONDAY + timedelta(days=22)
PID = "starter_0123456789ab"


def starter(day: int, pid: str = PID) -> dict:
    return {"id": pid, "posted": True, "posted_at": at(day)}


def score(doc: dict) -> creator_test_report.CreatorRow:
    return creator_test_report.score_creator(
        "C1", creator_test_report.Evidence(document=doc), MONDAY, NOW
    )


@pytest.mark.parametrize(("day", "returned"), [(7, False), (8, True), (14, True), (15, False)])
def test_starter_publications_use_the_original_setup_delivery(day: int, returned: bool) -> None:
    doc = document()  # Setup first delivered at day 1.
    doc["starter_posts"] = [starter(2), starter(day, "starter_9876543210fe")]
    row = score(doc)
    assert row.published_week1 is True
    assert row.engaged_week2 is (True if returned else None)
    assert (row.campaign_posts_week1, row.campaign_posts_week2) == (0, 0)
    assert row.published_low_edit is None and row.edited_share == "unknown"
    assert cohort_report.useful_week2(doc, NOW) is returned


def test_starter_retry_and_copy_cannot_create_a_second_publication() -> None:
    doc = document()
    doc["starter_posts"] = [
        starter(2),
        starter(9),
        {**starter(9, "starter_000000000001"), "posted": False, "copied": True},
    ]
    assert score(doc).engaged_week2 is None
    assert not cohort_report.useful_week2(doc, NOW)


def test_a_starter_with_a_linked_week_two_correction_counts_at_save_time() -> None:
    doc = document()
    doc["starter_posts"] = [starter(2)]
    answer = {"post_id": PID, "created_at": at(3), "updated_at": at(8)}
    doc["outcomes"] = [answer]
    assert cohort_report.useful_week2(doc, NOW)
    assert score(doc).engaged_week2 is True
    answer["updated_at"] = at(15)
    assert not cohort_report.useful_week2(doc, NOW)
    assert score(doc).engaged_week2 is None


def test_starter_correction_counts_once_and_never_backdates_the_first_zero() -> None:
    doc = document()
    doc["starter_posts"] = [starter(2)]
    answer = {
        "post_id": PID,
        "created_at": at(3),
        "updated_at": at(16),
        "first_goal_counted_at": at(9),
        "primary_metric": "signups",
        "measured": ["signups"],
        "signups": 0,
    }
    doc["outcomes"] = [answer]
    cutoff = MONDAY + timedelta(days=9)
    assert not cohort_report.useful_week2(doc, cutoff)
    assert cohort_report.useful_week2(doc, NOW)
    assert score(doc).engaged_week2 is True
    assert creator_test_report.goal_result(doc, MONDAY, cutoff) == "not_counted"
    assert creator_test_report.goal_result(doc, cutoff, NOW) == "counted"
    answer["campaign_id"] = "cmp_a1b2c3d4e5f6"
    assert not cohort_report.useful_week2(doc, NOW)
    del answer["campaign_id"]
    answer["created_at"] = at(1)
    assert not cohort_report.useful_week2(doc, NOW)


@pytest.mark.asyncio
async def test_before_setup_a_starter_is_a_publication_but_never_a_delivery_date() -> None:
    backend = FakeBackend()
    backend.docs = {owner: {} for owner in IDS}
    doc = {"starter_posts": [starter(2), starter(9, "starter_000000000002")]}
    backend.docs[IDS[0]] = doc
    backend.docs[IDS[1]] = {"starter_posts": [{**starter(2), "posted": False, "copied": True}]}
    backend.docs[IDS[2]] = {"starter_posts": [starter(22)]}  # Outside the observation period.
    csv_text, _ = await cohort_report.build_report(
        backend, MONDAY, MONDAY + timedelta(days=7), NOW, set()
    )
    header, row = cells(csv_text)
    values = dict(zip(header, row, strict=True))
    assert (values["first_post_published"], values["useful_week2_return"]) == ("1", "0")
    creator = score(doc)
    assert creator.published_week1 is None and creator.engaged_week2 is None
