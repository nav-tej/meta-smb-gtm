"""Typed results and the campaign's next change (Dec 22, server only).

A result says which counts the seller reported (`measured`), or that they didn't know
(`status: unknown`). A result without `measured` is legacy: its four classic numbers keep their
old meaning, where the form saved a blank as 0. Nothing reads an unmeasured count as 0, and each
campaign gets one next change derived on read from saved data with no model call. Synthetic
fixtures in tests/fixtures/campaigns/; no network.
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

from src.api import outcomes as outcomes_api
from src.api.main import app
from src.models.campaigns import NextChange
from src.models.outcome import Outcome, read_result
from src.services import campaigns as service
from src.services.accounts import AccountSession
from src.services.outcomes import summarize_outcomes

FIXTURES = Path(__file__).parent / "fixtures" / "campaigns"
OWNER = "00000000-0000-4000-8000-0000000071ed"
HEADERS = {"Origin": "http://localhost", "X-Muse-Owner": OWNER}
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
ART = "cmp_a1b2c3d4e5f6"


def fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.json").read_text())


# ---------- the route and the stored record ----------


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    """The owner's workspace behind POST/GET /api/v1/outcomes and GET /api/v1/campaigns."""
    state: dict[str, Any] = {"doc": fixture("art"), "version": 3, "saves": []}

    async def resolve(*_args: Any, **_kwargs: Any) -> AccountSession:
        return AccountSession(OWNER, "owner@example.test", True, "tok", None)

    async def load(_account: AccountSession) -> dict[str, Any]:
        return {"document": copy.deepcopy(state["doc"]), "version": state["version"]}

    async def save(_account, document, expected_version=None, expected_owner=None, **_kw):
        assert expected_version == state["version"] and expected_owner == OWNER
        state["saves"].append(copy.deepcopy(document))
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


def post_result(body: dict[str, Any]) -> Any:
    with TestClient(app) as client:
        return client.post(
            "/api/v1/outcomes", json={"title": "Speckled stoneware mug", **body}, headers=HEADERS
        )


def test_a_typed_result_stores_only_what_was_measured(store: dict[str, Any]) -> None:
    store["doc"]["outcomes"] = []
    response = post_result(
        {"measured": ["orders", "reach"], "orders": 0, "reach": 40, "clicks": None}
    )
    assert response.status_code == 200, response.text
    saved = store["doc"]["outcomes"][-1]
    assert saved["measured"] == ["reach", "orders"] and saved["status"] == "reported"
    assert (saved["reach"], saved["orders"]) == (40, 0)
    for key in ("clicks", "revenue", "signups", "inquiries", "bookings", "legacy"):
        assert key not in saved, key
    outcome = response.json()["outcome"]
    assert outcome["orders"] == 0 and outcome["clicks"] is None and outcome["revenue"] is None
    assert outcome["legacy"] is False
    summary = response.json()["summary"]
    assert summary["counted"]["orders"] == 1 and summary["counted"]["clicks"] == 0


def test_i_dont_know_keeps_every_count_null(store: dict[str, Any]) -> None:
    response = post_result({"status": "unknown", "channel": "pinterest"})
    assert response.status_code == 200, response.text
    saved = store["doc"]["outcomes"][-1]
    assert saved["status"] == "unknown" and saved["measured"] == []
    assert not {"reach", "clicks", "orders", "revenue"} & saved.keys()
    outcome = response.json()["outcome"]
    assert all(outcome[k] is None for k in ("reach", "clicks", "orders", "revenue", "signups"))
    assert response.json()["summary"]["unknown_results"] == 1


@pytest.mark.parametrize(
    ("body", "detail"),
    [
        ({"measured": ["orders"]}, outcomes_api.MEASURED_NEEDS_NUMBERS),
        ({"measured": ["orders"], "orders": None}, outcomes_api.MEASURED_NEEDS_NUMBERS),
        ({"measured": ["orders"], "orders": 0, "clicks": 0}, outcomes_api.ONLY_MEASURED),
        ({"measured": [], "orders": 2}, outcomes_api.NOTHING_COUNTED),
        ({"status": "reported", "orders": 2}, outcomes_api.NOTHING_COUNTED),
        ({"status": "unknown", "orders": 0}, outcomes_api.UNKNOWN_HAS_NO_NUMBERS),
        ({"status": "unknown", "measured": ["orders"]}, outcomes_api.UNKNOWN_HAS_NO_NUMBERS),
        ({"signups": 3}, outcomes_api.NEW_COUNTS_NEED_MEASURED),
    ],
)
def test_a_typed_request_must_name_exactly_its_numbers(
    store: dict[str, Any], body: dict[str, Any], detail: str
) -> None:
    response = post_result(body)
    assert response.status_code == 422
    assert response.json()["detail"] == detail
    assert "Muse" not in detail and chr(0x2014) not in detail
    assert store["saves"] == []


def test_a_request_without_measured_is_stored_as_before(store: dict[str, Any]) -> None:
    """Today's progress page sends all four numbers, a blank as 0. Older callers send fewer."""
    page = {"channel": "pinterest", "minutes": 20, "reach": 140, "clicks": 0, "orders": 1}
    assert post_result({**page, "revenue": 48.0}).status_code == 200
    assert post_result({"revenue": 10.0}).status_code == 200
    page_row, short_row = store["doc"]["outcomes"][-2:]
    for row in (page_row, short_row):
        # Dec 23: only the goal's count joins the old keys (the art fixture's goal is sales).
        assert set(row) == {
            "id",
            "title",
            "date",
            "channel",
            "minutes",
            "reach",
            "clicks",
            "orders",
            "revenue",
            "notes",
            "created_at",
            "primary_metric",
        }
        assert row["primary_metric"] == "orders"
    assert (short_row["reach"], short_row["clicks"], short_row["orders"]) == (0, 0, 0)
    with TestClient(app) as client:
        listed = client.get("/api/v1/outcomes", headers=HEADERS).json()
    assert [o["legacy"] for o in listed["outcomes"][-2:]] == [True, True]
    assert listed["outcomes"][-1]["signups"] is None  # never backfilled with 0
    # A legacy request never accepted a null number, and still doesn't.
    refused = post_result({"reach": None})
    assert refused.status_code == 422 and refused.json()["fields"] == ["reach"]


def test_typed_results_keep_the_link_guards(store: dict[str, Any]) -> None:
    typed = {"measured": ["clicks"], "clicks": 4}
    own = post_result({**typed, "post_id": "art-post-1", "campaign_id": ART})
    other = post_result({**typed, "post_id": "someone-elses", "campaign_id": "cmp_000000000000"})
    assert own.status_code == other.status_code == 200
    kept, dropped = store["doc"]["outcomes"][-2:]
    assert (kept["post_id"], kept["campaign_id"]) == ("art-post-1", ART)
    assert "post_id" not in dropped and "campaign_id" not in dropped


def test_a_stored_typed_result_never_reads_an_unmeasured_count_as_zero() -> None:
    typed = Outcome.model_validate(
        {"title": "Mug", "measured": ["orders"], "orders": 0, "status": "reported"}
    )
    assert typed.orders == 0 and typed.legacy is False
    assert (typed.reach, typed.clicks, typed.revenue, typed.signups) == (None, None, None, None)
    # A listed count without a number is not measured; a count outside the list is not read.
    gap = Outcome.model_validate({"title": "Mug", "measured": ["orders", "clicks"], "clicks": 3})
    assert gap.orders is None and gap.measured == ["clicks"]
    stray = Outcome.model_validate(
        {"title": "Mug", "measured": ["clicks"], "clicks": 3, "orders": 0}
    )
    assert stray.orders is None
    # A name a newer writer added is skipped, not fatal.
    newer = Outcome.model_validate({"title": "Mug", "measured": ["visits", "orders"], "orders": 2})
    assert newer.measured == ["orders"] and newer.orders == 2
    # A legacy row keeps its old meaning: a missing classic number is 0, as before.
    legacy = Outcome.model_validate({"title": "Mug", "clicks": 3})
    assert legacy.legacy is True and (legacy.reach, legacy.clicks) == (0, 3)
    assert legacy.signups is None


def test_the_summary_sums_measured_values_only() -> None:
    zero_orders = Outcome(title="A", measured=["orders"], orders=0)
    clicks_only = Outcome(title="B", measured=["clicks"], clicks=5)
    measured = summarize_outcomes([zero_orders], plan_cost_usd=12.0)
    unmeasured = summarize_outcomes([clicks_only], plan_cost_usd=12.0)
    assert measured.total_orders == unmeasured.total_orders == 0
    assert measured.counted["orders"] == 1 and unmeasured.counted["orders"] == 0
    # Revenue nobody counted is not a $12 loss.
    assert measured.net_roi_usd is None and unmeasured.net_roi_usd is None
    no_sales = summarize_outcomes([Outcome(title="C", measured=["revenue"], revenue=0.0)])
    assert no_sales.net_roi_usd == -12.0
    mixed = summarize_outcomes(
        [zero_orders, clicks_only, Outcome(title="D", status="unknown", measured=[])]
        + [Outcome(title="E", revenue=30.0, orders=1)],
        plan_cost_usd=12.0,
    )
    assert (mixed.moves_count, mixed.unknown_results, mixed.legacy_results) == (4, 1, 1)
    assert (mixed.total_orders, mixed.counted["orders"]) == (1, 2)
    assert (mixed.total_clicks, mixed.counted["clicks"]) == (5, 2)
    # Dec 23: only one of four results reported revenue, so there is no net from part of it.
    assert mixed.net_roi_usd is None
    assert (mixed.total_revenue_usd, mixed.counted["revenue"]) == (30.0, 1)


# ---------- the campaign's last result ----------


def last_result(result: dict[str, Any]) -> dict[str, Any] | None:
    doc = fixture("art")
    doc["outcomes"] = [{"post_id": "art-post-1", "created_at": "2026-12-05T10:00:00Z", **result}]
    campaign = service.campaigns(doc)[0]
    return service.view(campaign, doc, research_live=True, now=NOW).last_result


def test_last_result_keeps_a_measured_zero_apart_from_an_unmeasured_count() -> None:
    zero = last_result({"measured": ["orders"], "orders": 0, "status": "reported"})
    assert zero["orders"] == 0 and zero["measured"] == ["orders"] and zero["legacy"] is False
    unmeasured = last_result({"measured": ["clicks"], "clicks": 4, "orders": 0})
    assert unmeasured["orders"] is None and unmeasured["clicks"] == 4
    unknown = last_result({"status": "unknown", "measured": []})
    assert unknown["status"] == "unknown" and unknown["clicks"] is None
    legacy = last_result({"orders": 0, "clicks": 2})
    assert legacy["legacy"] is True and legacy["measured"] is None and legacy["orders"] == 0
    assert legacy["signups"] is None


# ---------- the next change ----------


def art(
    result: dict[str, Any] | None = None,
    *,
    goal: str = "sales",
    posted_at: str = "2026-12-03T15:00:00+00:00",
    channel: str = "pinterest",
) -> dict[str, Any]:
    """The art fixture with post 1 posted at `posted_at` and `result` logged for it."""
    doc = fixture("art")
    doc["onboarding"]["goal"] = goal
    post = service.research(doc)["first_posts"][0]
    post.update(posted_at=posted_at, channel=channel)
    doc["outcomes"] = []
    if result is not None:
        doc["outcomes"].append(
            {
                "id": "out-typed-1",
                "title": "Speckled stoneware mug",
                "date": "2026-12-04",
                "channel": channel,
                "post_id": "art-post-1",
                "created_at": "2026-12-04T18:00:00+00:00",
                **result,
            }
        )
    return doc


def change(doc: dict[str, Any], now: datetime = NOW) -> NextChange:
    return service.view(service.campaigns(doc)[0], doc, research_live=True, now=now).next_change


def typed(**counts: Any) -> dict[str, Any]:
    return {"measured": list(counts), "status": "reported", **counts}


def test_nothing_posted_means_finish_the_post() -> None:
    result = change(fixture("author"))
    assert result.kind == "finish_post" and result.check_after is None
    assert result.why == service.FINISH_WHY


def test_a_new_post_waits_for_its_review_window() -> None:
    fresh = art(posted_at="2026-12-08T12:00:00+00:00")
    waiting = change(fresh)
    assert waiting.kind == "wait" and waiting.check_after == "2026-12-11T12:00:00+00:00"
    assert waiting.change == "Nothing yet"
    # "I don't know" waits the same way, and the window ends on time.
    unknown = art({"measured": [], "status": "unknown"}, posted_at="2026-12-08T12:00:00+00:00")
    assert change(unknown).kind == "wait"
    last_second = datetime(2026, 12, 11, 11, 59, 59, tzinfo=UTC)
    assert change(fresh, last_second).kind == "wait"
    assert change(fresh, datetime(2026, 12, 11, 12, 0, tzinfo=UTC)).kind == "measure_next_time"


def test_a_newsletter_gets_seven_days() -> None:
    doc = art(posted_at="2026-12-08T12:00:00+00:00", channel="email")
    assert change(doc).check_after == "2026-12-15T12:00:00+00:00"
    assert change(doc, datetime(2026, 12, 14, 12, 0, tzinfo=UTC)).kind == "wait"
    assert change(doc, datetime(2026, 12, 15, 12, 0, tzinfo=UTC)).kind == "measure_next_time"


def test_after_the_window_a_missing_or_unknown_result_asks_to_measure() -> None:
    missing = change(art())
    assert (missing.kind, missing.why) == ("measure_next_time", service.NO_RESULT_WHY)
    assert missing.change == "Count orders on your next post" and missing.check_after is None
    unknown = change(art({"measured": [], "status": "unknown"}))
    assert (unknown.kind, unknown.why) == ("measure_next_time", service.UNKNOWN_WHY)


def test_people_saw_it_and_nobody_clicked_changes_the_opening() -> None:
    result = change(art(typed(reach=40, clicks=0)))
    assert result.kind == "change_opening"
    assert result.why == "40 people saw it and nobody clicked."
    assert (result.keep, result.change) == (
        "Your offer and where you posted it",
        "The opening line",
    )
    assert change(art(typed(reach=40, clicks=0, orders=0))).kind == "change_opening"
    # Someone ordered without clicking: the opening worked.
    assert change(art(typed(reach=40, clicks=0, orders=1))).kind == "repeat_with_one_change"


@pytest.mark.parametrize(
    ("goal", "count", "nobody"),
    [
        ("sales", "orders", "nobody ordered"),
        ("subscribers", "signups", "nobody signed up"),
        ("leads", "inquiries", "nobody sent an inquiry"),
    ],
)
def test_clicks_without_the_goal_check_the_path(goal: str, count: str, nobody: str) -> None:
    result = change(art(typed(clicks=12, **{count: 0}), goal=goal))
    assert result.kind == "check_path" and result.why == f"12 people clicked and {nobody}."
    assert result.keep == "Your post"
    assert result.change == "Check the link, form or checkout on a phone"


@pytest.mark.parametrize(
    ("goal", "counts", "kind", "why"),
    [
        ("sales", {"orders": 3}, "repeat_with_one_change", "It brought in 3 orders."),
        ("subscribers", {"signups": 1}, "repeat_with_one_change", "1 person signed up."),
        ("leads", {"inquiries": 2}, "repeat_with_one_change", "It brought in 2 inquiries."),
        # Bookings are leads' separate next step (Dec 23, tests/test_next_change_rules.py), and
        # another goal's count is not this one's.
        ("leads", {"bookings": 2}, "repeat_with_one_change", "It brought in 2 bookings."),
        ("leads", {"orders": 2}, "measure_next_time", service.NO_NUMBERS_WHY),
        ("subscribers", {"orders": 2}, "measure_next_time", service.NO_NUMBERS_WHY),
        # Dec 24: a goal without one count takes the Results page's question, "How many
        # orders?" for this art shop, so its orders decide and another count still doesn't.
        ("readers", {"orders": 2}, "repeat_with_one_change", "It brought in 2 orders."),
        ("readers", {"signups": 2}, "measure_next_time", service.NO_NUMBERS_WHY),
    ],
)
def test_the_goal_decides_which_count_is_read(
    goal: str, counts: dict[str, int], kind: str, why: str
) -> None:
    result = change(art(typed(**counts), goal=goal))
    assert (result.kind, result.why) == (kind, why)


def test_the_goal_comes_from_onboarding_not_the_campaign() -> None:
    doc = art(typed(signups=2), goal="subscribers")
    assert doc["campaigns"][0]["goal"] == "sales"
    assert change(doc).why == "2 people signed up."
    doc["onboarding"].pop("goal")
    # Dec 24: without a goal the Results page asks this art shop "How many orders?", so a result
    # logged without the count it answered is judged by orders...
    unstamped = change(doc)
    assert (unstamped.why, unstamped.change) == (
        service.NO_NUMBERS_WHY,
        "Count orders on your next post",
    )
    # ...and one that kept it (`primary_metric`, stamped when it was logged) still by signups.
    doc["outcomes"][0]["primary_metric"] = "signups"
    assert change(doc).why == "2 people signed up."


@pytest.mark.parametrize(
    ("counts", "why"),
    [
        ({"reach": 40}, "40 people saw it, but we don't know how many clicked."),
        ({"clicks": 12}, "12 people clicked, but we don't know how many ordered."),
        (
            {"reach": 1200, "clicks": 1},
            "1,200 people saw it and 1 person clicked, but we don't know how many ordered.",
        ),
        ({"orders": 0}, "Nobody ordered, but we don't know how many clicked."),
        ({"clicks": 0}, "Nobody clicked, but we don't know how many people saw it."),
        # Reach measured 0 is "nobody saw it" since Dec 23 (tests/test_next_change_rules.py).
        ({"revenue": 48.0}, service.NO_NUMBERS_WHY),
    ],
)
def test_why_states_only_measured_numbers(counts: dict[str, Any], why: str) -> None:
    result = change(art(typed(**counts)))
    assert result.kind == "measure_next_time"
    assert result.why == why
    # Clicks counted as 0 leave reach as the missing number (Dec 23).
    missing_reach = counts.get("clicks") == 0
    assert result.change == (
        service.COUNT_REACH if missing_reach else "Count orders on your next post"
    )
    numbers = {int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", result.why)}
    assert numbers <= {int(v) for v in counts.values()}


def test_legacy_zeros_decide_nothing() -> None:
    """The old form saved a blank as 0, so a legacy 0 is unknown; its numbers above 0 count."""
    blanks = change(art({"reach": 900, "clicks": 0, "orders": 0, "revenue": 0.0}))
    assert blanks.kind == "measure_next_time"
    assert blanks.why == "900 people saw it, but we don't know how many clicked."
    sold = change(art({"reach": 140, "clicks": 6, "orders": 1, "revenue": 48.0}))
    assert (sold.kind, sold.why) == ("repeat_with_one_change", "It brought in 1 order.")
    assert read_result({"orders": 0})["legacy"] is True


def test_the_latest_posted_post_decides() -> None:
    doc = fixture("services")
    # svc-post-3 went out last (Dec 4) and has no result; Dec 9 is past its window.
    assert change(doc).why == service.NO_RESULT_WHY
    doc["outcomes"].append(
        {
            "post_id": "svc-post-3",
            "title": "GTM audit",
            "created_at": "2026-12-05T10:00:00+00:00",
            **typed(clicks=9, inquiries=0),
        }
    )
    assert change(doc).why == "9 people clicked and nobody sent an inquiry."


def test_paused_archived_and_review_campaigns_propose_no_change() -> None:
    services = fixture("services")
    paused = next(c for c in service.campaigns(services) if c.status == "paused")
    assert service.view(paused, services, research_live=True, now=NOW).next_change.kind == "none"
    author = fixture("author")
    stale = next(c for c in service.campaigns(author) if c.audience_id == "aud-gone")
    assert service.view(stale, author, research_live=True, now=NOW).next_change == NextChange()
    archived = art(typed(orders=3))
    archived["campaigns"][0]["status"] = "archived"
    assert change(archived).kind == "none"


def test_every_next_change_follows_the_copy_rules() -> None:
    samples = [
        change(fixture("author")),
        change(art(posted_at="2026-12-08T12:00:00+00:00")),
        change(art()),
        change(art(typed(reach=40, clicks=0))),
        change(art(typed(clicks=12, orders=0))),
        change(art(typed(orders=3))),
        change(art(typed(reach=40))),
    ]
    assert len({s.kind for s in samples}) == 6
    for sample in samples:
        for text in (sample.why, sample.keep, sample.change):
            assert text and "Muse" not in text and chr(0x2014) not in text


def test_get_campaigns_derives_the_next_change_on_every_read(store: dict[str, Any]) -> None:
    store["doc"] = art(typed(reach=40, clicks=0))
    with TestClient(app) as client:
        first = client.get("/api/v1/campaigns", headers={"X-Muse-Owner": OWNER}).json()
        assert first["campaigns"][0]["next_change"]["kind"] == "change_opening"
        store["doc"]["outcomes"][0].update(typed(clicks=5, orders=2))
        again = client.get("/api/v1/campaigns", headers={"X-Muse-Owner": OWNER}).json()
    view = again["campaigns"][0]
    assert view["next_change"] == {
        "kind": "repeat_with_one_change",
        "why": "It brought in 2 orders.",
        "keep": "What worked in this post",
        "change": "One thing, like the opening line or the photo",
        "check_after": None,
    }
    assert view["last_result"]["orders"] == 2 and view["last_result"]["reach"] is None
    assert store["saves"] == []
    assert "next_change" not in json.dumps(store["doc"])


def test_the_check_date_is_utc_and_three_days_after_posting() -> None:
    posted = "2026-12-08T20:00:00-08:00"
    result = change(art(posted_at=posted))
    assert result.check_after == "2026-12-12T04:00:00+00:00"
    gap = datetime.fromisoformat(result.check_after) - datetime.fromisoformat(posted)
    assert gap == timedelta(days=3)
