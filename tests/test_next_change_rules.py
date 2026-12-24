"""The campaign's next change: "nobody saw it", bookings and review windows (Dec 23).

These rules sit on top of the Dec 22 table (tests/test_typed_results.py) in `next_change`
(src/services/campaigns.py). Every rule reads only measured counts (`decided_counts`): an
unmeasured count, "I don't know" or a legacy 0 never triggers one. Synthetic fixtures in
tests/fixtures/campaigns/ for the three reference sellers: an art shop on Pinterest, a
consultant on LinkedIn and an author's newsletter. No network and no model call.
"""

from __future__ import annotations

import copy
import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.models.campaigns import NextChange
from src.services import campaigns as service
from src.services.accounts import AccountSession

FIXTURES = Path(__file__).parent / "fixtures" / "campaigns"
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
# Past every review window at NOW (a newsletter's 7 days included), after the posts were written.
POSTED = "2026-12-01T15:00:00+00:00"
OWNER = "00000000-0000-4000-8000-0000000071ee"

# The reference sellers: fixture, setup goal, and the count that goal is judged by.
ART = ("art", "sales", "orders")
CONSULTANT = ("services", "leads", "inquiries")
AUTHOR = ("author", "subscribers", "signups")
SELLERS = pytest.mark.parametrize(("name", "goal", "count"), [ART, CONSULTANT, AUTHOR])
NOBODY = {
    "orders": "nobody ordered",
    "inquiries": "nobody sent an inquiry",
    "signups": "nobody signed up",
}

NOBODY_SAW = NextChange(
    kind="repeat_with_one_change",
    why="Nobody saw your last post, so the words weren't the problem.",
    keep="Your opening line and offer",
    change="Where or when you post it",
)
KEEP_WORKED = "What worked in this post"
REPEAT_CHANGE = "One thing, like the opening line or the photo"
BOOKING_PAGE = "Check your booking page on a phone"
REPLY = "Check your reply to people who ask"
COUNT_REACH = "Count how many people see your next post"


def seller(
    name: str,
    goal: str | None,
    result: dict[str, Any] | None,
    *,
    posted_at: str = POSTED,
    channel: str | None = None,
) -> dict[str, Any]:
    """The seller's fixture with only its first post posted (at `posted_at`) and `result`
    logged for that post."""
    doc = json.loads((FIXTURES / f"{name}.json").read_text())
    if goal is None:
        doc["onboarding"].pop("goal", None)
    else:
        doc["onboarding"]["goal"] = goal
    first, *rest = service.research(doc)["first_posts"]
    for post in rest:
        post.update(posted=False, posted_at=None)
    first.update(posted=True, posted_at=posted_at)
    if channel:
        first["channel"] = channel
    doc["outcomes"] = []
    if result is not None:
        doc["outcomes"].append(
            {
                "id": "out-rules-1",
                "title": "Synthetic post",
                "date": "2026-12-04",
                "channel": first["channel"],
                "post_id": first["id"],
                "created_at": "2026-12-04T18:00:00+00:00",
                **result,
            }
        )
    return doc


def change(doc: dict[str, Any], now: datetime = NOW) -> NextChange:
    return service.view(service.campaigns(doc)[0], doc, research_live=True, now=now).next_change


def typed(**counts: Any) -> dict[str, Any]:
    return {"measured": list(counts), "status": "reported", **counts}


# ---------- 1. Nobody saw it ----------


@SELLERS
def test_nobody_saw_it_keeps_the_words_and_changes_where_or_when(
    name: str, goal: str, count: str
) -> None:
    """Reach reported as 0 and nothing above 0: the words weren't what failed."""
    for counts in (
        {"reach": 0},
        {"reach": 0, "clicks": 0},
        {"reach": 0, "clicks": 0, count: 0},
        {"reach": 0, "clicks": 0, count: 0, "revenue": 0.0},
    ):
        assert change(seller(name, goal, typed(**counts))) == NOBODY_SAW, counts
    # The consultant's bookings at 0 change nothing: still nobody saw it.
    leads = seller(*CONSULTANT[:2], typed(reach=0, inquiries=0, bookings=0))
    assert change(leads) == NOBODY_SAW


@SELLERS
def test_zeros_without_a_reach_never_mean_nobody_saw_it(name: str, goal: str, count: str) -> None:
    """Reach not counted: 0 clicks and 0 results could be nobody seeing it or nobody clicking,
    which need opposite changes, so the next change asks for reach instead of guessing."""
    result = change(seller(name, goal, typed(clicks=0, **{count: 0})))
    assert result == NextChange(
        kind="measure_next_time",
        why=f"Nobody clicked and {NOBODY[count]}, but we don't know how many people saw it.",
        keep="Your offer and channel",
        change=COUNT_REACH,
    )
    # A reach listed without a number, or stored without being listed, is not measured.
    unlisted = {"measured": ["clicks"], "status": "reported", "reach": 0, "clicks": 0}
    numberless = {"measured": ["reach", "clicks"], "status": "reported", "reach": None, "clicks": 0}
    for row in (unlisted, numberless):
        assert change(seller(name, goal, row)) == NextChange(
            kind="measure_next_time",
            why="Nobody clicked, but we don't know how many people saw it.",
            keep="Your offer and channel",
            change=COUNT_REACH,
        )


def test_i_dont_know_and_no_result_are_never_nobody_saw_it() -> None:
    unknown = change(seller(*ART[:2], {"measured": [], "status": "unknown", "reach": 0}))
    assert (unknown.kind, unknown.why) == ("measure_next_time", service.UNKNOWN_WHY)
    assert unknown.change == "Count orders on your next post"
    missing = change(seller(*ART[:2], None))
    assert (missing.kind, missing.why) == ("measure_next_time", service.NO_RESULT_WHY)


def test_a_count_above_zero_means_someone_saw_it() -> None:
    """A reach of 0 beside a count above 0 can't be right, so it decides nothing and the why
    leaves it out; the other counts decide as before."""
    sold = change(seller(*ART[:2], typed(reach=0, orders=3)))
    assert sold == NextChange(
        kind="repeat_with_one_change",
        why="It brought in 3 orders.",
        keep=KEEP_WORKED,
        change=REPEAT_CHANGE,
    )
    clicked = change(seller(*ART[:2], typed(reach=0, clicks=5, orders=0)))
    assert (clicked.kind, clicked.why) == ("check_path", "5 people clicked and nobody ordered.")
    booked = change(seller(*CONSULTANT[:2], typed(reach=0, bookings=1)))
    assert (booked.kind, booked.why) == ("repeat_with_one_change", "It brought in 1 booking.")
    # The author's readers goal is asked "How many copies sold?" (Dec 24): the clicks are said,
    # the 0 reach is not, and copies sold is the number we still need.
    readers = change(seller("author", "readers", typed(reach=0, clicks=3)))
    assert readers == NextChange(
        kind="measure_next_time",
        why="3 people clicked, but we don't know how many copies sold.",
        keep="Your offer and channel",
        change="Count copies sold on your next post",
    )
    paid = change(seller(*ART[:2], typed(reach=0, revenue=48.0)))
    assert (paid.kind, paid.why) == ("measure_next_time", service.NO_NUMBERS_WHY)


def test_legacy_results_keep_their_treatment() -> None:
    """Results logged before Dec 22 saved a blank as 0: their zeros decide nothing, and they
    never carry bookings."""
    blanks = change(seller(*ART[:2], {"reach": 0, "clicks": 0, "orders": 0, "revenue": 0.0}))
    assert blanks == NextChange(
        kind="measure_next_time",
        why=service.NO_NUMBERS_WHY,
        keep="Your offer and channel",
        change="Count orders on your next post",
    )
    clicked = change(seller(*ART[:2], {"reach": 0, "clicks": 4, "orders": 0}))
    assert (clicked.kind, clicked.why) == (
        "measure_next_time",
        "4 people clicked, but we don't know how many ordered.",
    )
    # The consultant's fixture result, plus stray newer fields a legacy row never reads.
    stray = {"reach": 900, "clicks": 12, "orders": 0, "inquiries": 3, "bookings": 0}
    legacy = change(seller(*CONSULTANT[:2], stray))
    assert (legacy.kind, legacy.why) == (
        "measure_next_time",
        "900 people saw it and 12 people clicked, but we don't know how many sent an inquiry.",
    )


# ---------- 2. Bookings: the step after an inquiry, for leads ----------


@pytest.mark.parametrize(
    ("counts", "why", "step"),
    [
        ({"clicks": 12, "bookings": 0}, "12 people clicked and nobody booked.", BOOKING_PAGE),
        (
            {"clicks": 12, "inquiries": 0, "bookings": 0},
            "12 people clicked and nobody booked.",
            BOOKING_PAGE,
        ),
        ({"inquiries": 3, "bookings": 0}, "3 inquiries came in and nobody booked.", REPLY),
        (
            {"clicks": 12, "inquiries": 1, "bookings": 0},
            "1 inquiry came in and nobody booked.",
            REPLY,
        ),
        (
            {"reach": 900, "clicks": 12, "inquiries": 2, "bookings": 0},
            "2 inquiries came in and nobody booked.",
            REPLY,
        ),
    ],
)
def test_nobody_booked_checks_the_step_where_people_stopped(
    counts: dict[str, int], why: str, step: str
) -> None:
    """Clicks without a booking stop at the booking page; inquiries without one, at the reply."""
    result = change(seller(*CONSULTANT[:2], typed(**counts)))
    assert result == NextChange(kind="check_path", why=why, keep="Your post", change=step)


@pytest.mark.parametrize(
    ("counts", "why"),
    [
        ({"bookings": 2}, "It brought in 2 bookings."),
        ({"inquiries": 3, "bookings": 1}, "It brought in 3 inquiries and 1 booking."),
        # Someone booked, so the opening and the path worked.
        ({"reach": 40, "clicks": 0, "inquiries": 0, "bookings": 1}, "It brought in 1 booking."),
        ({"clicks": 9, "inquiries": 0, "bookings": 1}, "It brought in 1 booking."),
    ],
)
def test_a_booking_repeats_what_worked(counts: dict[str, int], why: str) -> None:
    result = change(seller(*CONSULTANT[:2], typed(**counts)))
    assert result == NextChange(
        kind="repeat_with_one_change", why=why, keep=KEEP_WORKED, change=REPEAT_CHANGE
    )


def test_unmeasured_bookings_change_nothing() -> None:
    """Without a measured bookings count, leads read inquiries exactly as on Dec 22."""
    asked = change(seller(*CONSULTANT[:2], typed(inquiries=2)))
    assert (asked.kind, asked.why) == ("repeat_with_one_change", "It brought in 2 inquiries.")
    path = change(seller(*CONSULTANT[:2], typed(clicks=9, inquiries=0)))
    assert path == NextChange(
        kind="check_path",
        why="9 people clicked and nobody sent an inquiry.",
        keep="Your post",
        change="Check the link, form or checkout on a phone",
    )
    clicks = "9 people clicked, but we don't know how many sent an inquiry."
    assert change(seller(*CONSULTANT[:2], typed(clicks=9))).why == clicks
    # Listed without a number, or stored without being listed: not measured.
    numberless = {"measured": ["clicks", "bookings"], "status": "reported", "clicks": 9}
    assert change(seller(*CONSULTANT[:2], {**numberless, "bookings": None})).why == clicks
    unlisted = {"measured": ["inquiries"], "status": "reported", "inquiries": 2, "bookings": 0}
    assert change(seller(*CONSULTANT[:2], unlisted)).why == "It brought in 2 inquiries."


def test_bookings_decide_only_for_leads() -> None:
    """Setup has no bookings goal: a booked call is saved as leads, so bookings decide only where
    inquiries are the count. Other goals keep their own count. Since Dec 24 a goal without one
    takes the count the Results page asks for: copies sold for an author (bookings decide
    nothing), the leads question for a services business (bookings decide, as for leads)."""
    sales = change(seller(*ART[:2], typed(clicks=5, orders=0, bookings=0)))
    assert (sales.kind, sales.why, sales.change) == (
        "check_path",
        "5 people clicked and nobody ordered.",
        "Check the link, form or checkout on a phone",
    )
    only_bookings = change(seller(*ART[:2], typed(bookings=2)))
    assert (only_bookings.kind, only_bookings.why) == ("measure_next_time", service.NO_NUMBERS_WHY)
    author = change(seller(*AUTHOR[:2], typed(clicks=4, bookings=0)))
    assert (author.kind, author.why) == (
        "measure_next_time",
        "4 people clicked, but we don't know how many signed up.",
    )
    readers = change(seller("author", "readers", typed(bookings=1)))
    assert (readers.kind, readers.why) == ("measure_next_time", service.NO_NUMBERS_WHY)
    for goal in (None, "audience"):
        consultant = change(seller("services", goal, typed(clicks=4, bookings=0)))
        assert consultant == NextChange(
            kind="check_path",
            why="4 people clicked and nobody booked.",
            keep="Your post",
            change=BOOKING_PAGE,
        ), goal


@pytest.mark.parametrize(
    ("counts", "kind", "why", "to_change"),
    [
        (
            {"bookings": 0},
            "measure_next_time",
            "Nobody booked, but we don't know how many clicked.",
            "Count inquiries on your next post",
        ),
        (
            {"reach": 50, "bookings": 0},
            "measure_next_time",
            "50 people saw it and nobody booked, but we don't know how many clicked.",
            "Count inquiries on your next post",
        ),
        (
            {"clicks": 0, "inquiries": 0, "bookings": 0},
            "measure_next_time",
            "Nobody clicked, nobody sent an inquiry and nobody booked, but we don't know how"
            " many people saw it.",
            COUNT_REACH,
        ),
        # People saw it and nobody clicked: the opening, as on Dec 22.
        (
            {"reach": 50, "clicks": 0, "bookings": 0},
            "change_opening",
            "50 people saw it and nobody clicked.",
            "The opening line",
        ),
    ],
)
def test_nobody_booked_alone_decides_nothing(
    counts: dict[str, int], kind: str, why: str, to_change: str
) -> None:
    result = change(seller(*CONSULTANT[:2], typed(**counts)))
    assert (result.kind, result.why, result.change) == (kind, why, to_change)


# ---------- 3. Review windows: one rule, no per-channel window ----------


@pytest.mark.parametrize("channel", sorted(service.CHANNELS))
def test_every_channel_keeps_the_one_review_window(channel: str) -> None:
    """3 days, 7 for a newsletter (the contract's Next change table). The repo has no sourced
    window for any other channel, so no channel gets its own."""
    posted = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
    due = posted + timedelta(days=7 if channel == "email" else 3)
    doc = seller(*ART[:2], None, posted_at=posted.isoformat(), channel=channel)
    waiting = change(doc, due - timedelta(seconds=1))
    assert (waiting.kind, waiting.check_after) == ("wait", due.isoformat())
    assert change(doc, due).kind == "measure_next_time"


# ---------- 4. Words and the route ----------


def test_the_new_rules_state_only_measured_numbers_and_follow_the_copy_rules() -> None:
    cases = [
        (ART, {"reach": 0}),
        (ART, {"clicks": 0, "orders": 0}),
        (ART, {"reach": 0, "orders": 3}),
        (CONSULTANT, {"clicks": 12, "bookings": 0}),
        (CONSULTANT, {"inquiries": 3, "bookings": 0}),
        (CONSULTANT, {"inquiries": 3, "bookings": 1}),
        (CONSULTANT, {"reach": 1200, "bookings": 0}),
        (CONSULTANT, {"clicks": 0, "inquiries": 0, "bookings": 0}),
        (AUTHOR, {"reach": 0, "clicks": 0, "signups": 0}),
        (("author", "readers", None), {"reach": 0, "clicks": 3}),
    ]
    for (name, goal, _count), counts in cases:
        result = change(seller(name, goal, typed(**counts)))
        for text in (result.why, result.keep, result.change):
            assert text and "Muse" not in text and chr(0x2014) not in text, (counts, text)
        assert not re.search(r"(?<![\d,])0 people", result.why), counts
        said = {int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", result.why)}
        assert said <= {int(value) for value in counts.values()}, (counts, result.why)
        assert result.check_after is None


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    """The consultant's workspace behind GET /api/v1/campaigns (signed in, read only)."""
    state: dict[str, Any] = {
        "doc": seller(*CONSULTANT[:2], typed(clicks=12, bookings=0)),
        "saves": [],
    }

    async def resolve(*_args: Any, **_kwargs: Any) -> AccountSession:
        return AccountSession(OWNER, "owner@example.test", True, "tok", None)

    async def load(_account: AccountSession) -> dict[str, Any]:
        return {"document": copy.deepcopy(state["doc"]), "version": 4}

    async def save(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        state["saves"].append(True)
        raise AssertionError("GET /api/v1/campaigns must not save")

    monkeypatch.setattr("src.api.campaigns.resolve_account", resolve)
    monkeypatch.setattr("src.api.campaigns.load_workspace", load)
    monkeypatch.setattr("src.api.campaigns.save_workspace", save, raising=False)
    yield state


def test_get_campaigns_returns_the_new_rules_on_every_read(store: dict[str, Any]) -> None:
    with TestClient(app) as client:
        first = client.get("/api/v1/campaigns", headers={"X-Muse-Owner": OWNER})
        store["doc"]["outcomes"][0].update(typed(reach=0))
        again = client.get("/api/v1/campaigns", headers={"X-Muse-Owner": OWNER})
    assert first.status_code == 200 and again.status_code == 200
    assert first.json()["campaigns"][0]["next_change"] == {
        "kind": "check_path",
        "why": "12 people clicked and nobody booked.",
        "keep": "Your post",
        "change": BOOKING_PAGE,
        "check_after": None,
    }
    assert again.json()["campaigns"][0]["next_change"] == {
        **NOBODY_SAW.model_dump(),
        "check_after": None,
    }
    assert store["saves"] == []
    assert "next_change" not in json.dumps(store["doc"])
