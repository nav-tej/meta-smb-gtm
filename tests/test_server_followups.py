"""Server follow-ups (Dec 24) to PRs #71, #73 and #74.

1. The campaign's next change judges the latest result by the count its seller was asked for
   (`result_goal_count(result, primary_count(onboarding))`), and names that count in the Results
   page's words: an author whose goal is readers answers "How many copies sold?" and is judged
   by it, instead of being told we have no numbers.
2. A title credits a post with a result only when the post went out before the result was
   logged. A post marked posted without a readable `posted_at` is credited by its own link only.
3. A new draft's caption never repeats the previous draft's words. When the saved facts can't
   make a different caption, it asks for the structure's next step in brackets.

Synthetic fixtures in tests/fixtures/campaigns/ (an art shop on Pinterest, a consultant on
LinkedIn, an author's newsletter). No network, no model call. Report:
docs/launch/CLAUDE_SERVER_FOLLOWUPS_DEC24.md.
"""

from __future__ import annotations

import copy
import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime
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
OWNER = "00000000-0000-4000-8000-0000000d24a1"
HEADERS = {"Origin": "http://localhost", "X-Muse-Owner": OWNER}
CAMPAIGN = {"art": "cmp_a1b2c3d4e5f6", "services": "cmp_b1c2d3e4f5a6", "author": "cmp_d1e2f3a4b5c6"}
KEEP_WORKED = "What worked in this post"
REPEAT_CHANGE = "One thing, like the opening line or the photo"


def fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.json").read_text())


def typed(**counts: Any) -> dict[str, Any]:
    return {"measured": list(counts), "status": "reported", **counts}


# ---------- 1. the count a result is judged by ----------


def seller(name: str, goal: str | None, result: dict[str, Any] | None) -> dict[str, Any]:
    """The fixture with only its first post posted (at POSTED) and `result` logged for it."""
    doc = fixture(name)
    if goal is None:
        doc["onboarding"].pop("goal", None)
    else:
        doc["onboarding"]["goal"] = goal
    first, *rest = service.research(doc)["first_posts"]
    for post in rest:
        post.update(posted=False, posted_at=None)
    first.update(posted=True, posted_at=POSTED)
    doc["outcomes"] = []
    if result is not None:
        doc["outcomes"].append(
            {
                "id": "out-followups-1",
                "title": "Synthetic post",
                "date": "2026-12-04",
                "channel": first["channel"],
                "post_id": first["id"],
                "created_at": "2026-12-04T18:00:00+00:00",
                **result,
            }
        )
    return doc


def change(doc: dict[str, Any]) -> NextChange:
    campaign = next(c for c in service.campaigns(doc) if c.status == "active")
    return service.view(campaign, doc, research_live=True, now=NOW).next_change


@pytest.mark.parametrize(
    ("result", "kind", "why", "to_change"),
    [
        (typed(orders=3), "repeat_with_one_change", "It sold 3 copies.", REPEAT_CHANGE),
        (typed(orders=1, clicks=7), "repeat_with_one_change", "It sold 1 copy.", REPEAT_CHANGE),
        (
            typed(clicks=12, orders=0),
            "check_path",
            "12 people clicked and no copies sold.",
            "Check the link, form or checkout on a phone",
        ),
        (
            typed(orders=0),
            "measure_next_time",
            "No copies sold, but we don't know how many clicked.",
            "Count copies sold on your next post",
        ),
        (
            typed(clicks=0, orders=0),
            "measure_next_time",
            "Nobody clicked and no copies sold, but we don't know how many people saw it.",
            service.COUNT_REACH,
        ),
        (
            typed(reach=300, clicks=9),
            "measure_next_time",
            "300 people saw it and 9 people clicked, but we don't know how many copies sold.",
            "Count copies sold on your next post",
        ),
        # A legacy result's numbers above 0 decide, as for every seller.
        ({"orders": 2, "reach": 0}, "repeat_with_one_change", "It sold 2 copies.", REPEAT_CHANGE),
    ],
)
def test_the_author_is_judged_by_the_copies_sold_they_were_asked_for(
    result: dict[str, Any], kind: str, why: str, to_change: str
) -> None:
    """The author's goal is readers, which has no single count: the Results page asks "How many
    copies sold?" and saves the answer as orders. Before Dec 24 the next change read the goal
    alone and answered every one of these with "We don't have the numbers to judge"."""
    got = change(seller("author", "readers", result))
    assert (got.kind, got.why, got.change) == (kind, why, to_change)


def test_the_stored_count_wins_over_todays_goal() -> None:
    """A result keeps the question it answered (`primary_metric`): changing the goal later never
    re-judges it. Advice about the next post names the count the page asks for now."""
    art = seller("art", "sales", {**typed(signups=3), "primary_metric": "signups"})
    assert change(art) == NextChange(
        kind="repeat_with_one_change",
        why="3 people signed up.",
        keep=KEEP_WORKED,
        change=REPEAT_CHANGE,
    )
    author = seller("author", "subscribers", {**typed(orders=2), "primary_metric": "orders"})
    assert change(author).why == "It sold 2 copies."
    # Logged when the goal was subscribers; the goal is sales now. The why is about the last
    # post (signups), the change about the next one (orders).
    moved = change(seller("art", "sales", {**typed(clicks=12), "primary_metric": "signups"}))
    assert (moved.why, moved.change) == (
        "12 people clicked, but we don't know how many signed up.",
        "Count orders on your next post",
    )
    # Bookings follow the stored count too: they decide for a result logged as inquiries...
    asked = seller(
        "services", "sales", {**typed(clicks=4, bookings=0), "primary_metric": "inquiries"}
    )
    assert (change(asked).kind, change(asked).why) == (
        "check_path",
        "4 people clicked and nobody booked.",
    )
    # ...and for none logged as orders, even though the consultant's goal is leads today.
    ordered = seller(
        "services", "leads", {**typed(clicks=4, bookings=0), "primary_metric": "orders"}
    )
    assert (change(ordered).why, change(ordered).change) == (
        "4 people clicked, but we don't know how many ordered.",
        "Count inquiries on your next post",
    )
    # A stored value that isn't a count reads as none: today's question decides.
    for bad in ("bookings", "qualified_inquiries", ["orders"], 3):
        row = {**typed(inquiries=2), "primary_metric": bad}
        assert change(seller("services", "leads", row)).why == "It brought in 2 inquiries.", bad


ASKED_NOW = [
    ("art", "sales", "Count orders on your next post"),
    ("art", "readers", "Count orders on your next post"),
    ("art", None, "Count orders on your next post"),
    ("services", "leads", "Count inquiries on your next post"),
    ("services", "audience", "Count inquiries on your next post"),
    ("services", None, "Count inquiries on your next post"),
    ("author", "readers", "Count copies sold on your next post"),
    ("author", "sales", "Count copies sold on your next post"),
    ("author", None, "Count copies sold on your next post"),
    ("author", "subscribers", "Count new signups on your next post"),
]


@pytest.mark.parametrize(("name", "goal", "advice"), ASKED_NOW)
def test_without_numbers_we_ask_for_the_count_the_page_asks_for(
    name: str, goal: str | None, advice: str
) -> None:
    """No result, or "I don't know", leaves nothing to judge: the change names the question the
    Results page will ask (`primary_count`), never "choose one number". A stamp on the "I don't
    know" result doesn't matter: the advice is about the next post."""
    missing = change(seller(name, goal, None))
    assert (missing.kind, missing.why, missing.change) == (
        "measure_next_time",
        service.NO_RESULT_WHY,
        advice,
    )
    for stamp in (None, "signups", "inquiries"):
        unknown = {"measured": [], "status": "unknown", "primary_metric": stamp}
        got = change(seller(name, goal, unknown))
        assert (got.kind, got.why, got.change) == ("measure_next_time", service.UNKNOWN_WHY, advice)


@pytest.fixture
def author_store(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    """The author's workspace behind POST /api/v1/outcomes and GET /api/v1/campaigns, its first
    newsletter posted and nothing logged yet."""
    state: dict[str, Any] = {"doc": seller("author", "readers", None), "version": 7}

    async def resolve(*_args: Any, **_kwargs: Any) -> AccountSession:
        return AccountSession(OWNER, "author@example.test", True, "tok", None)

    async def load(_account: AccountSession) -> dict[str, Any]:
        return {"document": copy.deepcopy(state["doc"]), "version": state["version"]}

    async def save(_account, document, expected_version=None, expected_owner=None, **_kw):
        assert expected_version == state["version"] and expected_owner == OWNER
        state["doc"] = copy.deepcopy(document)
        state["version"] += 1
        return {"version": state["version"], "document": document, "owner_id": OWNER}

    async def free_plan(_account: Any) -> float:
        return 0.0

    for target in ("src.api.outcomes", "src.api.campaigns"):
        monkeypatch.setattr(f"{target}.resolve_account", resolve)
    monkeypatch.setattr("src.api.campaigns.load_workspace", load)
    monkeypatch.setattr("src.services.outcomes.load_workspace", load)
    monkeypatch.setattr("src.services.outcomes.save_workspace", save)
    monkeypatch.setattr("src.api.outcomes._get_account_plan_cost", free_plan)
    yield state


def test_an_author_who_logs_copies_sold_gets_a_next_change_about_them(author_store) -> None:
    """The brief's case end to end: the page asks "How many copies sold?", sends orders, the
    server stamps `primary_metric: orders`, and the campaign's next change reads it."""
    link = {"post_id": "book-post-1", "campaign_id": CAMPAIGN["author"]}
    with TestClient(app) as client:
        saved = client.post(
            "/api/v1/outcomes",
            json={
                "title": "The Cedar Lighthouse Mystery",
                "channel": "email",
                **typed(orders=4),
                **link,
            },
            headers=HEADERS,
        )
        assert saved.status_code == 200, saved.text
        assert saved.json()["outcome"]["primary_metric"] == "orders"
        listed = client.get("/api/v1/campaigns", headers={"X-Muse-Owner": OWNER}).json()
    view = next(c for c in listed["campaigns"] if c["campaign"]["id"] == CAMPAIGN["author"])
    assert view["next_change"] == {
        "kind": "repeat_with_one_change",
        "why": "It sold 4 copies.",
        "keep": KEEP_WORKED,
        "change": REPEAT_CHANGE,
        "check_after": None,
    }


def test_every_new_sentence_follows_the_copy_rules() -> None:
    cases = [
        ("author", "readers", typed(orders=0)),
        ("author", "readers", typed(clicks=12, orders=0)),
        ("author", "readers", typed(orders=3)),
        ("author", "readers", typed(clicks=0, orders=0)),
        ("author", None, None),
        ("services", None, typed(clicks=4, bookings=0)),
        ("services", "audience", typed(inquiries=2)),
        ("art", "sales", {**typed(clicks=12), "primary_metric": "signups"}),
    ]
    for name, goal, result in cases:
        got = change(seller(name, goal, result))
        for text in (got.why, got.keep, got.change):
            assert text and "Muse" not in text and chr(0x2014) not in text, (name, text)
            assert "goal yet" not in text and "Choose one number" not in text, (name, text)
        counts = {int(v) for v in (result or {}).values() if isinstance(v, int)}
        said = {int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", got.why)}
        assert said <= counts, (name, got.why)
