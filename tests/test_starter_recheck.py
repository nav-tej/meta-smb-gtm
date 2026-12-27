"""Home can revisit a saved starter without confusing a correction with another post."""

from urllib.parse import parse_qs, urlsplit

import pytest

from src.services import starter_posts, weekly_plan_email
from tests.test_starter_posts import PID, later, result, saved


def test_after_the_review_window_reopen_the_original_question() -> None:
    doc = saved({"goal": "sales"})
    doc["outcomes"] = [
        {**result(later(1)), "id": "first", "status": "unknown", "primary_metric": "inquiries"}
    ]
    fresh = starter_posts.view(doc, now=later(2))
    assert fresh and fresh.next_change.kind == "wait" and fresh.recheck_href is None
    due = starter_posts.view(doc, now=later(3))
    assert due and due.log_href is None and due.recheck_href
    link = urlsplit(due.recheck_href)
    assert link.path == "/progress" and parse_qs(link.query)["post"] == [PID]
    assert "inquiries for that post" in due.next_change.why
    assert "orders on your next post" in due.next_change.change


def test_correction_supersedes_an_older_observation_without_asking_again() -> None:
    doc = saved()
    doc["outcomes"] = [
        {**result(later(1), inquiries=2), "id": "first", "updated_at": later(5).isoformat()},
        {**result(later(2)), "id": "second", "status": "unknown"},
    ]
    current = starter_posts.view(doc, now=later(6))
    assert current and "2 inquiries" in current.next_change.why
    assert current.log_href is None and current.recheck_href is None


def test_an_older_uneditable_entry_does_not_offer_a_correction() -> None:
    doc = saved()
    doc["outcomes"] = [{"post_id": PID, "created_at": later(1).isoformat(), "orders": 0}]
    current = starter_posts.view(doc, now=later(4))
    assert current and current.recheck_href is None


def test_monday_and_home_only_reopen_a_missing_count_once_due(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doc = saved({"goal": "sales"}, starter_goal="subscribers")
    original = {
        **result(later(1)),
        "id": "first",
        "status": "unknown",
        "starter_goal": "subscribers",
        "primary_metric": "signups",
    }
    doc["outcomes"] = [original]
    now = later(2)
    monkeypatch.setattr(starter_posts, "safe_view", lambda d: starter_posts.view(d, now=now))
    assert weekly_plan_email.plan_rows(doc)[-1][3].endswith("/progress")
    now = later(4)
    due = starter_posts.view(doc, now=now)
    assert due and due.recheck_href and "new signups for that post" in due.next_change.why
    assert due.next_change.change == "Count orders on your next post"
    assert weekly_plan_email.plan_rows(doc)[-1][3].endswith(due.recheck_href)

    # A correction is the latest observation, even with another result logged in between.
    original.update(status="reported", measured=["signups"], signups=0, updated_at=now.isoformat())
    doc["outcomes"].append({**result(later(3), None, orders=1), "title": "Another offer"})
    answered = starter_posts.view(doc, now=now)
    assert answered and answered.recheck_href is None and answered.log_href is None
    assert "Nobody signed up" in answered.next_change.why
    assert "still add" not in answered.next_change.why
    assert answered.next_change.change == "Count orders on your next post"
    _, text, _, link = weekly_plan_email.plan_rows(doc)[-1]
    assert "0 signups" in text and "Another offer" not in text
    assert link.endswith("/progress")


@pytest.mark.parametrize(
    "goal,kind,reported,future",
    [("sale", "books", "1 order", "copies sold"), ("book_sales", "art", "1 copy sold", "orders")],
)
def test_orders_and_copies_keep_their_original_meaning(
    goal: str, kind: str, reported: str, future: str
) -> None:
    doc = saved({"goal": "sales", "creator_kind": kind}, starter_goal=goal)
    row = {**result(later(1)), "id": "first", "starter_goal": goal, "status": "unknown"}
    doc["outcomes"] = [row]
    due = starter_posts.view(doc, now=later(4))
    assert due and due.next_change.change == f"Count {future} on your next post"
    row.update(status="reported", measured=["orders"], orders=1)
    current = starter_posts.view(doc, now=later(5))
    assert current and reported in current.next_change.why
    assert reported in weekly_plan_email.plan_rows(doc)[-1][1]


def test_a_booked_call_starter_uses_bookings_even_after_setup_changes() -> None:
    doc = saved({"goal": "sales"}, starter_goal="call")
    due = starter_posts.view(doc, now=later(3))
    assert due and "Count bookings" in due.next_change.change
    doc["outcomes"] = [
        {**result(later(4), inquiries=2, bookings=0), "id": "first", "starter_goal": "call"}
    ]
    no_bookings = starter_posts.view(doc, now=later(5))
    assert no_bookings and no_bookings.next_change.kind == "check_path"
    assert "2 inquiries came in and nobody booked" in no_bookings.next_change.why
    doc["outcomes"][0]["bookings"] = 1
    booked = starter_posts.view(doc, now=later(6))
    assert booked and "1 booking" in booked.next_change.why
    assert booked.next_change.kind == "repeat_with_one_change"
