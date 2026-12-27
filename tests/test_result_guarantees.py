"""Result guarantees (Dec 23): PR #68's guarantees carried onto PR #64's typed results.

Retry keys, the goal count stamped at logging time, net ROI only with complete revenue, links
that never attach a result to the wrong post or campaign, robustness to failed reads and
malformed history, and each campaign's channel history. Synthetic fixtures in
tests/fixtures/campaigns/; no network. Report: docs/launch/CLAUDE_RESULT_GUARANTEES_DEC23.md.
"""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.api import outcomes as outcomes_api
from src.api.main import app
from src.clients.supabase import SupabaseError
from src.models.outcome import Outcome, primary_count, result_goal_count
from src.services import outcomes as service
from src.services.accounts import AccountSession
from src.services.outcomes import channel_history, summarize_outcomes

URL = "/api/v1/outcomes"
OWNER = "00000000-0000-4000-8000-0000000d23a1"
OTHER = "00000000-0000-4000-8000-0000000d23b2"
CAMPAIGN = "cmp_a1b2c3d4e5f6"
SECOND = "cmp_111111111111"
CAFE = "cmp_222222222222"
TITLE = "Speckled stoneware mug"
FIXTURES = Path(__file__).parent / "fixtures" / "campaigns"


def fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.json").read_text())


def typed(**counts: Any) -> dict[str, Any]:
    return {"measured": list(counts), "status": "reported", **counts}


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Two owners' workspaces behind the outcomes routes, with version-checked saves. The art
    workspace starts with no results and no posted post, so nothing is matched by title until a
    test posts one (`mark_posted`)."""
    doc = fixture("art")
    doc["outcomes"] = []
    for draft in doc["preferences"]["profile_meta"]["research"]["first_posts"]:
        draft.update(posted=False, posted_at=None)
    state: dict[str, Any] = {
        "owner": OWNER,
        "loads": 0,
        "saves": 0,
        OWNER: {"document": doc, "version": 4},
        OTHER: {"document": {}, "version": 0},
    }

    async def resolve(*_args: Any, **_kwargs: Any) -> AccountSession:
        return AccountSession(state["owner"], "seller@artist.test", True, "tok", None)

    async def load(account: AccountSession) -> dict[str, Any]:
        state["loads"] += 1
        return copy.deepcopy(state[account.user_id])

    async def save(
        account: AccountSession,
        document: dict[str, Any],
        expected_version: int | None = None,
        expected_owner: str | None = None,
        **_kw: Any,
    ) -> dict[str, Any]:
        assert expected_owner == account.user_id
        assert expected_version == state[account.user_id]["version"]
        state["saves"] += 1
        version = expected_version + 1
        state[account.user_id] = {"document": copy.deepcopy(document), "version": version}
        return {"version": version, "document": document, "owner_id": account.user_id}

    async def plan_cost(_account: Any) -> float:
        return 12.0

    monkeypatch.setattr("src.api.outcomes.resolve_account", resolve)
    monkeypatch.setattr("src.api.outcomes._get_account_plan_cost", plan_cost)
    monkeypatch.setattr("src.services.outcomes.load_workspace", load)
    monkeypatch.setattr("src.services.outcomes.save_workspace", save)
    return state


@pytest.fixture
def client() -> TestClient:
    return TestClient(app, headers={"X-Muse-Owner": OWNER})


def post(client: TestClient, body: dict[str, Any]) -> Any:
    return client.post(URL, json={"title": TITLE, "channel": "pinterest", **body})


def stored(server: dict[str, Any], owner: str = OWNER) -> list[Any]:
    return server[owner]["document"].get("outcomes")


def doc(server: dict[str, Any]) -> dict[str, Any]:
    return server[OWNER]["document"]


def first_posts(server: dict[str, Any]) -> list[dict[str, Any]]:
    return doc(server)["preferences"]["profile_meta"]["research"]["first_posts"]


def mark_posted(server: dict[str, Any], post_id: str, when: str) -> None:
    post_ = next(p for p in first_posts(server) if p["id"] == post_id)
    post_.update(posted=True, posted_at=when)


def add_campaign(server: dict[str, Any], campaign_id: str, **fields: Any) -> None:
    campaigns = doc(server)["campaigns"]
    campaigns.append(
        {**campaigns[0], "id": campaign_id, "request_id": f"req-{campaign_id}", **fields}
    )


# ---------- 1. the retry key ----------

SIGNUP = {**typed(signups=0, clicks=18), "request_id": "form-signups-0001"}


def test_a_retry_returns_the_saved_result_without_a_second_save(server, client) -> None:
    doc(server)["onboarding"]["goal"] = "subscribers"
    first = post(client, {**SIGNUP, "revenue": None, "id": "client-controlled"})
    assert first.status_code == 200, first.text
    assert (server["loads"], server["saves"], server[OWNER]["version"]) == (1, 1, 5)
    body = first.json()
    assert body["already_saved"] is False and body["link_note"] is None
    report = body["outcome"]
    assert report["id"] != "client-controlled" and report["id"] != SIGNUP["request_id"]
    assert report["request_id"] == SIGNUP["request_id"]
    assert (report["signups"], report["clicks"], report["revenue"]) == (0, 18, None)
    (row,) = stored(server)
    assert row["request_id"] == SIGNUP["request_id"] and len(row["request_hash"]) == 64
    assert "revenue" not in row and "reach" not in row
    assert "request_hash" not in report

    again = post(client, {**SIGNUP, "revenue": None})
    assert again.status_code == 200, again.text
    assert again.json()["already_saved"] is True
    assert again.json()["outcome"] == report
    assert again.json()["summary"] == body["summary"]
    assert body["summary"]["moves_count"] == 1 and body["summary"]["counted"]["signups"] == 1
    assert (server["saves"], server[OWNER]["version"], len(stored(server))) == (1, 5, 1)
    listed = client.get(URL).json()
    assert listed == {"outcomes": [report], "summary": body["summary"]}
    assert client.get(URL + "/summary").json() == body["summary"]


@pytest.mark.parametrize(
    "change",
    [
        {"signups": 1},
        {"measured": ["signups"], "clicks": None},
        {"title": "Opening chapter"},
        {"channel": "instagram_feed"},
        {"notes": "Changed my mind"},
        {"minutes": 30},
        {"post_id": "art-post-1"},
        {"campaign_id": CAMPAIGN},
        {"status": "unknown", "measured": [], "signups": None, "clicks": None},
        {"date": "2026-12-10"},
    ],
)
def test_the_same_key_with_other_content_is_refused(server, client, change) -> None:
    assert post(client, SIGNUP).status_code == 200
    refused = post(client, {**SIGNUP, **change})
    assert refused.status_code == 409
    assert refused.json()["detail"] == service.KEY_REUSED
    assert (server["saves"], len(stored(server))) == (1, 1)


class Clock:
    """Stands in for `datetime` in src/models/outcome.py, where a result's date is defaulted."""

    def __init__(self, at: datetime) -> None:
        self.at = at

    def now(self, tz: Any = None) -> datetime:
        return self.at


def test_a_retry_across_midnight_without_a_date_is_the_same_request(
    server, client, monkeypatch
) -> None:
    clock = Clock(datetime(2026, 12, 22, 23, 59, 30, tzinfo=UTC))
    monkeypatch.setattr("src.models.outcome.datetime", clock)
    saved = post(client, SIGNUP).json()["outcome"]
    assert saved["date"] == "2026-12-22"
    clock.at = datetime(2026, 12, 23, 0, 0, 30, tzinfo=UTC)  # the retry arrives after midnight
    again = post(client, SIGNUP)
    assert again.status_code == 200 and again.json()["already_saved"] is True
    assert again.json()["outcome"] == saved and server["saves"] == 1


def test_an_explicit_date_is_part_of_the_request(server, client) -> None:
    body = {**SIGNUP, "date": "2026-12-10"}
    saved = post(client, body).json()
    assert post(client, body).json()["outcome"] == saved["outcome"]
    assert post(client, {**body, "date": "2026-12-11"}).status_code == 409
    assert server[OWNER]["version"] == 5


def test_retry_keys_belong_to_one_workspace(server, client) -> None:
    original = post(client, SIGNUP).json()["outcome"]
    # Signed in as another account with this owner's header: refused before any read.
    server["owner"] = OTHER
    loads = server["loads"]
    assert client.get(URL).status_code == 409
    assert post(client, SIGNUP).status_code == 409
    assert server["loads"] == loads and server[OTHER]["version"] == 0
    # The other account's own page: its own history and its own result for the same key.
    client.headers["X-Muse-Owner"] = OTHER
    assert client.get(URL).json()["outcomes"] == []
    theirs = post(client, SIGNUP)
    assert theirs.status_code == 200 and theirs.json()["already_saved"] is False
    assert theirs.json()["outcome"]["id"] != original["id"]
    assert server[OTHER]["version"] == 1 and len(stored(server, OTHER)) == 1
    assert len(stored(server)) == 1


@pytest.mark.parametrize(
    "key",
    ["short", "x" * 65, "has space1", "slash/key1", "dot.key.01", "line\nbreak1", "ключ-ключ-1"],
)
def test_a_malformed_retry_key_is_refused(server, client, key: str) -> None:
    refused = post(client, {**SIGNUP, "request_id": key})
    assert refused.status_code == 422 and refused.json()["fields"] == ["request_id"]
    assert server["loads"] == 0 and server["saves"] == 0


@pytest.mark.parametrize("key", ["a" * 8, "Z9_-" * 16])
def test_retry_keys_of_8_to_64_characters_work(server, client, key: str) -> None:
    saved = post(client, {**SIGNUP, "request_id": key})
    assert saved.status_code == 200 and saved.json()["outcome"]["request_id"] == key


def test_without_a_key_every_post_saves_as_before(server, client) -> None:
    body = typed(orders=1)
    first, second = post(client, body).json(), post(client, body).json()
    assert first["outcome"]["id"] != second["outcome"]["id"]
    assert second["summary"]["moves_count"] == 2 and server["saves"] == 2
    assert all("request_id" not in row and "request_hash" not in row for row in stored(server))
    assert first["outcome"]["request_id"] is None


def test_a_legacy_request_with_a_key_keeps_its_old_shape(server, client) -> None:
    body = {"reach": 140, "clicks": 0, "orders": 1, "revenue": 48.0, "request_id": "legacy-0001"}
    saved = post(client, body).json()
    assert post(client, {**body, "orders": 0, "revenue": 48}).status_code == 409
    again = post(client, {**body, "revenue": 48})  # 48 and 48.0 are the same number
    assert again.status_code == 200 and again.json()["outcome"] == saved["outcome"]
    (row,) = stored(server)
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
        "request_id",
        "request_hash",
    }
    assert saved["outcome"]["legacy"] is True and "status" not in row


@pytest.mark.parametrize(
    ("body", "field"),
    [
        (typed(bookings=True), "bookings"),
        (typed(reach=1.5), "reach"),
        (typed(reach=2.0), "reach"),
        (typed(inquiries=""), "inquiries"),
        (typed(inquiries="3"), "inquiries"),
        (typed(signups=-1), "signups"),
        (typed(revenue=-1), "revenue"),
        (typed(revenue="Infinity"), "revenue"),
        (typed(revenue=True), "revenue"),
        (typed(revenue="48"), "revenue"),
        # A legacy request (no `measured`) gets the same number rules.
        ({"clicks": True}, "clicks"),
        ({"orders": "2"}, "orders"),
        ({"revenue": "Infinity"}, "revenue"),
    ],
)
def test_an_invalid_number_never_counts(server, client, body: dict[str, Any], field: str) -> None:
    """A count is a whole JSON number and revenue a finite one. Each body is otherwise valid, so
    the refusal names exactly that field, before the workspace is read."""
    refused = post(client, body)
    assert refused.status_code == 422, refused.text
    assert refused.json()["fields"] == [field]
    assert (server["loads"], server["saves"], server[OWNER]["version"]) == (0, 0, 4)


@pytest.mark.parametrize("body", [{"measured": []}, {"status": "reported"}, typed()])
def test_an_empty_report_never_counts(server, client, body: dict[str, Any]) -> None:
    """Minutes alone, or a typed report without a number, is not a result."""
    refused = post(client, {**body, "minutes": 20})
    assert refused.status_code == 422
    assert refused.json()["detail"] == outcomes_api.NOTHING_COUNTED
    assert (server["loads"], server["saves"]) == (0, 0)


@pytest.mark.parametrize("literal", ["Infinity", "-Infinity", "NaN", "1e999"])
def test_a_non_finite_revenue_is_refused(server, client, literal: str) -> None:
    """Python's JSON parser reads these literals as floats; before Dec 23 an infinite revenue
    reached the save, which can't store it."""
    raw = f'{{"title": "Mug", "measured": ["revenue"], "status": "reported", "revenue": {literal}}}'
    refused = client.post(URL, content=raw, headers={"Content-Type": "application/json"})
    assert refused.status_code == 422 and refused.json()["fields"] == ["revenue"]
    assert (server["loads"], server["saves"]) == (0, 0)


def test_whole_and_decimal_revenue_still_save(server, client) -> None:
    for revenue in (48, 48.5, 0):
        saved = post(client, typed(revenue=revenue))
        assert saved.status_code == 200 and saved.json()["outcome"]["revenue"] == revenue


def test_a_stored_result_for_the_key_that_does_not_read_is_refused(server, client) -> None:
    assert post(client, SIGNUP).status_code == 200
    stored(server)[0]["title"] = ""  # damaged after it was saved; its key and hash remain
    refused = post(client, SIGNUP)
    assert refused.status_code == 409 and refused.json()["detail"] == service.PRIOR_UNREADABLE
    assert server["saves"] == 1


# ---------- 2. the goal count at logging time ----------


@pytest.mark.parametrize(
    ("goal", "metric"),
    [("sales", "orders"), ("subscribers", "signups"), ("leads", "inquiries")],
)
@pytest.mark.parametrize(
    "body",
    [typed(clicks=4), {"status": "unknown"}, {"reach": 10, "clicks": 1, "orders": 0}],
    ids=["typed", "unknown", "legacy"],
)
def test_the_goal_count_is_stamped_when_a_result_is_logged(
    server, client, goal: str, metric: str, body: dict[str, Any]
) -> None:
    doc(server)["onboarding"]["goal"] = goal
    saved = post(client, body)
    assert saved.status_code == 200, saved.text
    assert saved.json()["outcome"]["primary_metric"] == metric
    assert stored(server)[-1]["primary_metric"] == metric


# The Results page's question (currentGoalSpec in progress.html, as rewritten on
# claude/results-ui-parity-dec23) and the count it fills, one row per branch.
PAGE_RULES: list[tuple[dict[str, Any], str, str]] = [
    ({"goal": "sales", "creator_kind": "art"}, "orders", "How many orders?"),
    ({"goal": "sales", "creator_kind": "books"}, "orders", "How many copies sold?"),
    ({"goal": "subscribers", "creator_kind": "books"}, "signups", "How many new subscribers?"),
    ({"goal": "leads", "business_type": "products"}, "inquiries", "How many people asked..."),
    # A goal without one count: an author is asked for copies sold...
    ({"goal": "readers", "creator_kind": "books"}, "orders", "How many copies sold?"),
    ({"goal": "audience", "creator_kind": "books", "business_type": "services"}, "orders", "books"),
    # ...a services business for inquiries...
    ({"goal": "audience", "business_type": "services"}, "inquiries", "How many people asked..."),
    ({"goal": "sponsors", "creator_kind": "services"}, "inquiries", "no type: services kind"),
    ({"goal": "local", "business_type": "  Services "}, "inquiries", "read trimmed, lowercased"),
    # ...and everyone else for orders.
    ({"goal": "local", "business_type": "products"}, "orders", "How many orders?"),
    ({"goal": "audience", "business_type": "both", "creator_kind": "services"}, "orders", "both"),
    ({"business_type": "products"}, "orders", "no goal"),
    ({}, "orders", "nothing saved"),
    # The page reads the goal trimmed and lowercased; the books check is exact.
    ({"goal": " Leads ", "creator_kind": "art"}, "inquiries", "trimmed goal"),
    ({"goal": "SUBSCRIBERS"}, "signups", "lowercased goal"),
    (
        {"goal": "readers", "creator_kind": " books", "business_type": "services"},
        "inquiries",
        "the books check is exact",
    ),
    # Values that aren't text count as unset.
    ({"goal": 7, "business_type": "services"}, "inquiries", "number goal"),
    ({"goal": ["sales"], "business_type": ["services"]}, "orders", "list values"),
]


@pytest.mark.parametrize(("onboarding", "count", "question"), PAGE_RULES)
def test_primary_count_follows_the_results_page_question(
    onboarding: dict[str, Any], count: str, question: str
) -> None:
    assert primary_count(onboarding) == count, question


def test_primary_count_reads_any_saved_onboarding() -> None:
    for broken in (None, "sales", ["goal"], 7):
        assert primary_count(broken) == "orders"


@pytest.mark.parametrize(
    ("name", "count"), [("art", "orders"), ("services", "inquiries"), ("author", "orders")]
)
def test_each_reference_seller_is_judged_by_the_question_they_answer(
    server, client, name: str, count: str
) -> None:
    """The author's goal is readers: the page asks "How many copies sold?", so a result is judged
    by orders, not left with no number to judge."""
    doc(server)["onboarding"] = fixture(name)["onboarding"]
    saved = post(client, {"status": "unknown"})
    assert saved.status_code == 200 and saved.json()["outcome"]["primary_metric"] == count
    assert stored(server)[-1]["primary_metric"] == count


@pytest.mark.parametrize(
    "sent",
    ["bookings", "signups", "qualified_inquiries", "likes", "", None, ["orders"], {"a": 1}, 3],
)
def test_a_client_primary_metric_is_ignored(server, client, sent: Any) -> None:
    """Decision: the server stamps the setup goal's count; a client's value, a count name or not,
    is ignored like any field the request doesn't define. Nothing is refused for it."""
    saved = post(client, {**typed(orders=2), "primary_metric": sent})
    assert saved.status_code == 200, saved.text
    assert saved.json()["outcome"]["primary_metric"] == "orders"
    assert stored(server)[-1]["primary_metric"] == "orders"


def test_changing_the_goal_never_rejudges_a_logged_result(server, client) -> None:
    link = {"post_id": "art-post-1", "campaign_id": CAMPAIGN}
    assert post(client, {**typed(orders=3), **link}).status_code == 200
    doc(server)["onboarding"]["goal"] = "subscribers"
    assert post(client, {**typed(signups=5), **link}).status_code == 200
    old, new = client.get(URL).json()["outcomes"]
    assert (old["primary_metric"], new["primary_metric"]) == ("orders", "signups")
    history = client.get(URL + "/summary").json()["channel_history"]
    assert {(h["primary_metric"], h["latest"][0]["value"]) for h in history} == {
        ("orders", 3),
        ("signups", 5),
    }


def test_results_without_a_stored_goal_count_use_the_current_goal() -> None:
    assert result_goal_count({"primary_metric": "orders"}, "signups") == "orders"
    assert result_goal_count({}, "signups") == "signups"
    assert result_goal_count({"primary_metric": "bookings"}, "inquiries") == "inquiries"
    assert result_goal_count({"primary_metric": ["orders"]}, None) is None
    assert result_goal_count(None, "orders") == "orders"
    assert result_goal_count(Outcome(title="A", primary_metric="signups"), "orders") == "signups"
    assert result_goal_count(Outcome(title="A"), "orders") == "orders"
    # A stored value that isn't a goal's count reads as none, never as a failed result.
    for bad in ("bookings", "qualified_inquiries", ["orders"], {"a": 1}, 3):
        assert Outcome.model_validate({"title": "A", "primary_metric": bad}).primary_metric is None


def test_the_summary_judges_older_results_by_the_question_asked_now(server, client) -> None:
    """A linked result stored before Dec 23 has no primary_metric: the channel history reads it
    by the count the page asks for now (an author with the readers goal: copies sold)."""
    doc(server)["onboarding"] = fixture("author")["onboarding"]
    doc(server)["outcomes"] = [
        {
            "title": TITLE,
            "channel": "pinterest",
            "orders": 2,
            "post_id": "art-post-1",
            "campaign_id": CAMPAIGN,
            "date": "2026-12-04",
        }
    ]
    (group,) = client.get(URL + "/summary").json()["channel_history"]
    assert (group["primary_metric"], group["latest"][0]["value"]) == ("orders", 2)
    assert "primary_metric" not in doc(server)["outcomes"][0]  # read, never rewritten


# ---------- 3. revenue ----------


def test_net_roi_needs_revenue_from_every_result() -> None:
    paid = Outcome(title="A", **typed(revenue=50.0))
    unpaid = Outcome(title="B", **typed(orders=1))
    unknown = Outcome(title="C", status="unknown", measured=[])
    legacy = Outcome(title="D", revenue=0.0, orders=0)
    assert summarize_outcomes([paid], plan_cost_usd=12.0).net_roi_usd == 38.0
    for partial in ([paid, unpaid], [paid, unknown], [unknown]):
        summary = summarize_outcomes(partial, plan_cost_usd=12.0)
        assert summary.net_roi_usd is None
    partial = summarize_outcomes([paid, unpaid, unknown], plan_cost_usd=12.0)
    # The coverage stays visible: revenue from 1 of 3 results, $50 reported.
    assert (partial.counted["revenue"], partial.moves_count, partial.total_revenue_usd) == (
        1,
        3,
        50.0,
    )
    # A legacy row reports its four numbers, as before, so revenue is complete here.
    assert summarize_outcomes([paid, legacy], plan_cost_usd=12.0).net_roi_usd == 38.0
    assert summarize_outcomes([], plan_cost_usd=12.0).net_roi_usd is None


def test_zero_revenue_alone_is_an_observation(server, client) -> None:
    saved = post(client, typed(revenue=0))
    assert saved.status_code == 200
    summary = saved.json()["summary"]
    assert summary["net_roi_usd"] == -12.0 and summary["counted"]["revenue"] == 1


def test_orders_inquiries_and_bookings_stay_separate_with_partial_revenue(server, client) -> None:
    art = {**typed(orders=2), "post_id": "art-post-1", "campaign_id": CAMPAIGN}
    assert post(client, art).status_code == 200
    consult = {"title": "Intro call", "channel": "linkedin", **typed(inquiries=3, bookings=1)}
    saved = post(client, {**consult, **typed(inquiries=3, bookings=1, revenue=80.0)})
    assert saved.status_code == 200, saved.text
    artist, consultant = client.get(URL).json()["outcomes"]
    assert (artist["orders"], artist["revenue"], artist["bookings"]) == (2, None, None)
    assert (consultant["clicks"], consultant["orders"], consultant["inquiries"]) == (None, None, 3)
    summary = saved.json()["summary"]
    assert (summary["total_orders"], summary["total_bookings"], summary["total_inquiries"]) == (
        2,
        1,
        3,
    )
    assert summary["counted"]["clicks"] == 0
    assert summary["total_revenue_usd"] == 80.0 and summary["counted"]["revenue"] == 1
    assert summary["net_roi_usd"] is None


# ---------- 4. links ----------


def link_case(server: dict[str, Any], client: TestClient, link: dict[str, Any], **extra: Any):
    response = post(client, {**typed(orders=1), **link, **extra})
    assert response.status_code == 200, response.text
    return response.json(), stored(server)[-1]


def test_a_good_link_is_kept_without_a_note(server, client) -> None:
    body, row = link_case(server, client, {"post_id": "art-post-2", "campaign_id": CAMPAIGN})
    assert body["link_note"] is None
    assert (row["post_id"], row["campaign_id"]) == ("art-post-2", CAMPAIGN)


def test_a_stale_post_is_saved_without_it_and_says_so(server, client) -> None:
    body, row = link_case(server, client, {"post_id": "art-post-gone"})
    assert body["link_note"] == service.POST_NOT_FOUND
    assert "post_id" not in row and "campaign_id" not in row
    # A known campaign stays: a campaign-level result, as the Dec 9 contract says.
    body, row = link_case(server, client, {"post_id": "art-post-gone", "campaign_id": CAMPAIGN})
    assert body["link_note"] == service.POST_NOT_FOUND
    assert "post_id" not in row and row["campaign_id"] == CAMPAIGN
    assert body["outcome"]["campaign_id"] == CAMPAIGN and body["outcome"]["post_id"] is None


def test_an_unknown_campaign_is_saved_without_it_and_says_so(server, client) -> None:
    body, row = link_case(server, client, {"post_id": "art-post-2", "campaign_id": CAFE})
    assert body["link_note"] == service.CAMPAIGN_NOT_FOUND
    assert row["post_id"] == "art-post-2" and "campaign_id" not in row
    body, row = link_case(server, client, {"campaign_id": CAFE})
    assert body["link_note"] == service.CAMPAIGN_NOT_FOUND and "campaign_id" not in row


def test_neither_found_is_saved_without_both_and_says_so(server, client) -> None:
    body, row = link_case(server, client, {"post_id": "elsewhere-1", "campaign_id": CAFE})
    assert body["link_note"] == service.NEITHER_FOUND
    assert "post_id" not in row and "campaign_id" not in row


def test_a_mismatched_pair_is_saved_without_both_and_says_so(server, client) -> None:
    add_campaign(server, CAFE, audience_id="aud-cafe-owners", draft_ids=[], channel="instagram")
    body, row = link_case(server, client, {"post_id": "art-post-2", "campaign_id": CAFE})
    assert body["link_note"] == service.NOT_IN_CAMPAIGN
    assert "post_id" not in row and "campaign_id" not in row


def test_a_campaign_post_needs_its_own_campaign(server, client) -> None:
    add_campaign(server, CAFE, audience_id="aud-cafe-owners", draft_ids=[], channel="instagram")
    doc(server)["campaign_posts"] = [
        {"id": "cpost_0123456789ab", "campaign_id": CAMPAIGN, "status": "draft"}
    ]
    for campaign_id in (CAFE, None, "cmp_999999999999"):
        link = {"post_id": "cpost_0123456789ab", "campaign_id": campaign_id}
        body, row = link_case(server, client, link)
        assert body["link_note"] == service.OTHER_CAMPAIGN
        assert "post_id" not in row and "campaign_id" not in row
    body, row = link_case(
        server, client, {"post_id": "cpost_0123456789ab", "campaign_id": CAMPAIGN}
    )
    assert body["link_note"] is None and row["post_id"] == "cpost_0123456789ab"


@pytest.mark.parametrize(
    "link",
    [
        {"post_id": "art-post-gone"},
        {"post_id": "art-post-gone", "campaign_id": CAMPAIGN},
        {"post_id": "art-post-2", "campaign_id": CAFE},
        {"post_id": "cpost_0123456789ab", "campaign_id": CAFE},
    ],
    ids=["stale", "stale-with-campaign", "mismatched", "campaign-post"],
)
def test_a_dropped_post_that_its_title_would_credit_elsewhere_is_refused(
    server, client, link: dict[str, Any]
) -> None:
    """Saved without its post, the result would be matched by title to art-post-2 (posted, no
    result yet, same title and platform): a post its link didn't name, and that post's own result
    would count it again. Nothing is saved; the page keeps the numbers in the form."""
    add_campaign(server, CAFE, audience_id="aud-cafe-owners", draft_ids=[], channel="instagram")
    doc(server)["campaign_posts"] = [
        {"id": "cpost_0123456789ab", "campaign_id": CAMPAIGN, "status": "posted"}
    ]
    mark_posted(server, "art-post-2", "2026-12-05T10:00:00+00:00")
    refused = post(client, {**typed(orders=1), **link})
    assert refused.status_code == 409 and refused.json()["detail"] == service.LINK_REFUSED
    assert (server["saves"], server[OWNER]["version"], stored(server)) == (0, 4, [])
    # The same numbers on another platform can't be credited by title, so they are kept.
    kept = post(client, {**typed(orders=1), **link, "channel": "instagram_feed"})
    assert kept.status_code == 200 and kept.json()["link_note"]
    # A manual log without a link is title-matched as before: nothing was dropped.
    assert post(client, typed(orders=1)).status_code == 200


def test_a_replay_keeps_its_note_and_is_never_refused_later(server, client) -> None:
    body = {**typed(orders=1), "post_id": "art-post-gone", "request_id": "form-stale-0001"}
    first = post(client, body).json()
    assert first["link_note"] == service.POST_NOT_FOUND
    # A post with the same title goes out afterwards: a new save would now be refused,
    # but the retry of the saved one still answers with it.
    mark_posted(server, "art-post-2", "2026-12-05T10:00:00+00:00")
    again = post(client, body)
    assert again.status_code == 200 and again.json()["already_saved"] is True
    assert again.json()["outcome"] == first["outcome"]
    assert again.json()["link_note"] == service.POST_NOT_FOUND
    assert server["saves"] == 1


def test_link_notes_and_refusals_follow_the_copy_rules() -> None:
    texts = [
        service.POST_NOT_FOUND,
        service.CAMPAIGN_NOT_FOUND,
        service.NEITHER_FOUND,
        service.NOT_IN_CAMPAIGN,
        service.OTHER_CAMPAIGN,
        service.LINK_REFUSED,
        service.KEY_REUSED,
        service.PRIOR_UNREADABLE,
        service.UNREADABLE,
    ]
    for text in texts:
        assert "Muse" not in text and chr(0x2014) not in text and chr(0x2013) not in text
        # progress.html shows a server sentence only up to 300 characters.
        assert 0 < len(text) <= 300 and text.endswith(".")
    notes = texts[:5]
    # A saved result's note never asks the seller to log it again (that would count it twice).
    assert all(text.startswith("Saved") and "log" not in text.lower() for text in notes)


# ---------- 5. failed reads and malformed history ----------


def test_a_failed_read_never_reads_as_an_empty_history(server, client, monkeypatch) -> None:
    async def unavailable(_account: AccountSession) -> None:
        raise SupabaseError(503, "Account service is unavailable. Try again shortly.")

    monkeypatch.setattr("src.services.outcomes.load_workspace", unavailable)
    for response in (client.get(URL), client.get(URL + "/summary"), post(client, SIGNUP)):
        assert response.status_code == 503
        assert response.json()["detail"] == "Account service is unavailable. Try again shortly."
    assert (server["saves"], server[OWNER]["version"]) == (0, 4)


def test_one_workspace_read_per_save(server, client) -> None:
    assert post(client, typed(orders=1)).status_code == 200
    assert (server["loads"], server["saves"]) == (1, 1)


@pytest.mark.parametrize("history", [{"old": "malformed"}, "not a list", 42])
def test_an_unreadable_history_is_never_replaced(server, client, history: Any) -> None:
    doc(server)["outcomes"] = history
    refused = post(client, typed(orders=1))
    assert refused.status_code == 409 and refused.json()["detail"] == service.UNREADABLE
    assert server["saves"] == 0 and doc(server)["outcomes"] == history
    listed = client.get(URL)
    assert listed.status_code == 200 and listed.json()["outcomes"] == []


def test_an_unreadable_document_is_never_replaced(server, client) -> None:
    server[OWNER]["document"] = ["not", "a", "document"]
    refused = post(client, typed(orders=1))
    assert refused.status_code == 409 and refused.json()["detail"] == service.UNREADABLE
    assert server["saves"] == 0 and server[OWNER]["document"] == ["not", "a", "document"]


MALFORMED: list[Any] = [
    42,
    "a string",
    None,
    {"title": ""},
    {"title": "Bad status", "status": ["unknown"]},
    {"title": "Bad status map", "status": {"x": 1}, "orders": 2},
    {"title": "Bad goal", "primary_metric": ["orders"], "orders": 1},
    {"title": "Bad key", "request_id": {"a": 1}, "clicks": 2},
    {"title": "Negative", "orders": -1},
    {"title": "Odd measured", "measured": "orders", "orders": 2},
    {"title": "Numeric post", "post_id": 7},
]


def test_one_malformed_result_never_breaks_the_list_summary_or_a_save(server, client) -> None:
    good = {"title": "Kept", "measured": ["orders"], "status": "reported", "orders": 3}
    doc(server)["outcomes"] = [*copy.deepcopy(MALFORMED), good]
    listed = client.get(URL)
    assert listed.status_code == 200, listed.text
    titles = [o["title"] for o in listed.json()["outcomes"]]
    # Unreadable rows are skipped; rows whose new fields are malformed still read.
    assert "Kept" in titles and "Bad goal" in titles and "Bad key" in titles
    assert "Bad status" in titles and "Negative" not in titles and "" not in titles
    assert client.get(URL + "/summary").status_code == 200
    saved = post(client, typed(orders=1))
    assert saved.status_code == 200, saved.text
    assert stored(server)[: len(MALFORMED)] == MALFORMED  # kept as they were
    assert saved.json()["summary"]["moves_count"] == len(titles) + 1


def test_a_malformed_stored_status_reads_without_a_type_error() -> None:
    """Readers that catch only ValidationError (the daily brief) must never see a TypeError."""
    for status in (["unknown"], {"x": 1}, 7):
        outcome = Outcome.model_validate({"title": "A", "status": status, "orders": 2})
        assert outcome.status == "reported" and outcome.legacy is True
    stored_key = Outcome.model_validate({"title": "A", "request_id": "bad key!"})
    assert stored_key.request_id is None


# ---------- 6. channel history ----------


def test_channel_history_keeps_the_latest_two_posts_per_campaign_channel_and_goal(
    server, client
) -> None:
    add_campaign(server, SECOND)  # same audience, so the art posts belong to both
    base = {"campaign_id": CAMPAIGN, "date": "2026-12-20"}
    steps: list[dict[str, Any]] = [
        {**typed(orders=2), "post_id": "art-post-1"},
        {**typed(orders=0), "post_id": "art-post-2"},
        {**typed(orders=4), "post_id": "art-post-3"},
        # A later report of post 3 that didn't count orders keeps post 3's reported value.
        {**typed(clicks=18), "post_id": "art-post-3"},
        {"status": "unknown", "post_id": "art-post-2"},
        {**typed(orders=1), "post_id": "art-post-1", "channel": "instagram_feed"},
        {**typed(orders=7), "post_id": "art-post-1", "campaign_id": SECOND},
        {**typed(orders=9), "post_id": "art-post-1", "campaign_id": None},  # no campaign
        {**typed(orders=9), "post_id": None},  # no post
        # Post 2 reports again: its later value replaces its earlier one.
        {**typed(orders=5), "post_id": "art-post-2", "date": "2026-12-22"},
    ]
    for step in steps:
        saved = post(client, {**base, **step})
        assert saved.status_code == 200, saved.text
    history = client.get(URL + "/summary").json()["channel_history"]
    assert history == saved.json()["summary"]["channel_history"]
    groups = {(h["campaign_id"], h["channel"], h["primary_metric"]): h for h in history}
    assert set(groups) == {
        (CAMPAIGN, "pinterest", "orders"),
        (CAMPAIGN, "instagram_feed", "orders"),
        (SECOND, "pinterest", "orders"),
    }
    pins = groups[CAMPAIGN, "pinterest", "orders"]
    assert (pins["results_logged"], pins["results_reported"]) == (6, 4)
    assert pins["latest"] == [
        {"post_id": "art-post-2", "date": "2026-12-22", "value": 5},
        {"post_id": "art-post-3", "date": "2026-12-20", "value": 4},
    ]
    assert groups[SECOND, "pinterest", "orders"]["latest"] == [
        {"post_id": "art-post-1", "date": "2026-12-20", "value": 7}
    ]
    # Another owner never sees this history.
    server["owner"] = OTHER
    client.headers["X-Muse-Owner"] = OTHER
    assert client.get(URL).json()["summary"]["channel_history"] == []


def test_channel_history_never_compares_across_campaigns() -> None:
    rows = [
        Outcome(
            title="A", post_id="p1", campaign_id=CAMPAIGN, channel="pinterest", **typed(orders=1)
        ),
        Outcome(
            title="B", post_id="p2", campaign_id=SECOND, channel="pinterest", **typed(orders=6)
        ),
    ]
    history = channel_history(rows, "orders")
    assert [(h.campaign_id, len(h.latest)) for h in history] == [(CAMPAIGN, 1), (SECOND, 1)]


def test_channel_history_reads_only_reported_counts() -> None:
    link = {"post_id": "p1", "campaign_id": CAMPAIGN, "channel": "Pinterest "}
    rows = [
        Outcome(title="Legacy blank", orders=0, clicks=4, **link),  # a legacy 0 may be a blank
        Outcome(title="Unknown", status="unknown", measured=[], **link),
        Outcome(title="Clicks only", **typed(clicks=3), **link),
        Outcome(title="Measured zero", **{**link, "post_id": "p2"}, **typed(orders=0)),
        Outcome(title="Legacy sale", orders=2, **{**link, "post_id": "p3"}),
    ]
    (group,) = channel_history(rows, "orders")
    assert (group.channel, group.results_logged, group.results_reported) == ("pinterest", 5, 2)
    assert [(p.post_id, p.value) for p in group.latest] == [("p3", 2), ("p2", 0)]
    # Without a stored goal count and without a current one, nothing is grouped.
    assert channel_history(rows, None) == []
    stamped = [r.model_copy(update={"primary_metric": "orders"}) for r in rows]
    assert len(channel_history(stamped, None)) == 1


@pytest.mark.parametrize("initially_present", [True, False])
def test_retry_preserves_original_link_decision_after_setup_changes(
    server, client, initially_present
) -> None:
    research = doc(server)["preferences"]["profile_meta"]["research"]
    posts = research["first_posts"]
    if not initially_present:
        research["first_posts"] = []
    body = {**typed(orders=2), "post_id": "art-post-2", "request_id": "form-link-0001"}
    first = post(client, body).json()
    assert first["link_note"] == (None if initially_present else service.POST_NOT_FOUND)
    doc(server)["preferences"]["profile_meta"]["research"]["first_posts"] = (
        [] if initially_present else posts
    )
    retry = post(client, body).json()
    assert retry["already_saved"] is True and server["saves"] == 1
    assert retry["outcome"] == first["outcome"]
    assert retry["link_note"] == first["link_note"]
