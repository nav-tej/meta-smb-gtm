"""Review fixes on the Dec 26 release candidate (`1d0e74e`), server side.

A. A campaign's re-check link opens only a post Results can correct: a legacy or title-matched
   result has no correction, and opening its post again saved a second record.
B. A device starter's result gets a post's guarantee: a second keyed save for the same starter
   answers 409 and the seller updates the saved one. Two different starters never collide.
C. "Count ... on your next post" names the question of the campaign's next post.
D. Channel coverage counts every posted setup draft and names an author's count as copies sold.

Offline: the outcomes routes run against in-memory workspaces (tests/test_result_guarantees.py).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from src.services import campaigns, outcomes
from tests import test_result_guarantees as guarantees
from tests.test_result_guarantees import CAMPAIGN, Clock, doc, post, stored, typed

server = guarantees.server
client = guarantees.client

NOW = datetime(2026, 12, 26, 12, tzinfo=UTC)
TITLE = "Speckled stoneware mug"
CPOST = "cpost_aaaaaaaaaaaa"


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock(NOW - timedelta(days=4))
    monkeypatch.setattr("src.models.outcome.datetime", clock)
    return clock


def setup_posts(server: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        p["id"]: p for p in doc(server)["preferences"]["profile_meta"]["research"]["first_posts"]
    }


def posted(post_: dict[str, Any], days_ago: float) -> None:
    post_.update(posted=True, posted_at=(NOW - timedelta(days=days_ago)).isoformat())


def campaign_post(goal: str, *, status: str = "posted", **fields: Any) -> dict[str, Any]:
    return {
        "id": CPOST,
        "campaign_id": CAMPAIGN,
        "request_id": "next-cmp-0001",
        "audience_id": "aud-gift-buyers",
        "offer_ref": TITLE,
        "channel": "pinterest",
        "goal": goal,
        "status": status,
        "hook": "A pin of the mug in morning light",
        "caption": "",
        "cta": f"Shop the {TITLE}",
        "created_at": (NOW - timedelta(days=9)).isoformat(),
        "posted_at": (NOW - timedelta(days=8)).isoformat() if status == "posted" else None,
        **fields,
    }


def card(server: dict[str, Any]) -> Any:
    d = doc(server)
    return campaigns.view(campaigns.campaigns(d)[0], d, research_live=False, now=NOW)


def save(client: Any, body: dict[str, Any]) -> dict[str, Any]:
    response = post(client, body)
    assert response.status_code == 200, response.text
    return response.json()


# ---------- A. the re-check link ----------

OLD = {
    "id": "out-old-1",
    "title": TITLE,
    "date": "2026-12-18",
    "channel": "pinterest",
    "minutes": 20,
    "notes": None,
    "created_at": (NOW - timedelta(days=8)).isoformat(),
}


@pytest.mark.parametrize(
    "existing",
    [
        # Logged with the pre-Dec 22 form from the post's link: its 0 orders may be a blank.
        pytest.param(
            {**OLD, "post_id": "art-post-1", "reach": 140, "clicks": 6, "orders": 0,
             "revenue": 0.0},
            id="legacy-by-id",
        ),
        # Typed, logged from a plain Results form, and matched to the post by its title.
        pytest.param(
            {**OLD, "measured": ["reach", "clicks"], "status": "reported", "reach": 140,
             "clicks": 6, "primary_metric": "orders"},
            id="typed-by-title",
        ),
    ],
)  # fmt: skip
def test_a_result_results_cannot_correct_gets_no_recheck_link(server, client, clock, existing):
    posted(setup_posts(server)["art-post-1"], 9)
    doc(server)["outcomes"] = [existing]
    view = card(server)
    assert view.next_change.kind == "measure_next_time"
    assert view.results_logged == 1
    # Before the fix this named art-post-1, and Results saved a second record for it:
    # 2 results, reach 280 and clicks 12 for one post.
    assert view.recheck_href is None
    assert view.log_href is None


def test_a_typed_result_on_the_post_is_rechecked_as_a_correction(server, client, clock):
    posted(setup_posts(server)["art-post-1"], 9)
    first = save(
        client,
        {"post_id": "art-post-1", "campaign_id": CAMPAIGN, **typed(reach=140, clicks=6),
         "request_id": "first-save-0001"},
    )["outcome"]  # fmt: skip
    query = parse_qs(urlsplit(card(server).recheck_href).query)
    assert (query["post"], query["campaign"]) == (["art-post-1"], [CAMPAIGN])
    clock.at += timedelta(days=1)
    fixed = save(
        client,
        {"post_id": query["post"][0], "campaign_id": query["campaign"][0],
         **typed(reach=140, clicks=6, orders=1), "request_id": "recheck-fix-0001",
         "previous_result_id": first["id"], "previous_updated_at": first["created_at"]},
    )  # fmt: skip
    assert fixed["outcome"]["id"] == first["id"] and len(stored(server)) == 1
    assert (fixed["summary"]["moves_count"], fixed["summary"]["total_reach"]) == (1, 140)


def test_a_later_post_without_a_result_still_gets_its_own_link(server, client, clock):
    posts = setup_posts(server)
    posted(posts["art-post-1"], 9)
    posted(posts["art-post-2"], 5)
    view = card(server)
    assert view.next_change.kind == "measure_next_time"
    assert parse_qs(urlsplit(view.log_href).query)["post"] == ["art-post-1"]
    assert parse_qs(urlsplit(view.recheck_href).query)["post"] == ["art-post-2"]


# ---------- B. a starter's result ----------

DEVICE = {"title": TITLE, "channel": "instagram_feed", "starter_goal": "sale"}


def test_a_second_keyed_save_for_the_same_device_starter_is_refused(server, client, clock):
    first = save(client, {**DEVICE, **typed(orders=2), "request_id": "starter-first-01"})
    # A retry of the same save is still answered with the saved result.
    again = save(client, {**DEVICE, **typed(orders=2), "request_id": "starter-first-01"})
    assert again["already_saved"] and again["outcome"] == first["outcome"]
    # Create's starter link opens a fresh form: its save must not add a second record.
    refused = post(client, {**DEVICE, **typed(orders=3), "request_id": "starter-again-02"})
    assert refused.status_code == 409
    assert refused.json()["detail"] == outcomes.STARTER_ANSWERED
    for key, same in (
        ("starter-same-03", {"channel": "instagram_story"}),  # the same platform
        ("starter-same-04", {"title": f"  {TITLE.upper()} "}),  # spacing and case aside
    ):
        again = post(client, {**DEVICE, **same, **typed(orders=3), "request_id": key})
        assert again.status_code == 409, same
    assert len(stored(server)) == 1 and stored(server)[0]["orders"] == 2
    # Results lists it with Update result, which sends the saved id (`?result=<id>`).
    clock.at += timedelta(days=1)
    saved = first["outcome"]
    fixed = save(
        client,
        {**DEVICE, **typed(orders=3), "request_id": "starter-fix-0004",
         "previous_result_id": saved["id"], "previous_updated_at": saved["created_at"]},
    )  # fmt: skip
    assert fixed["outcome"]["id"] == saved["id"] and fixed["outcome"]["orders"] == 3
    assert fixed["summary"]["moves_count"] == 1 and fixed["summary"]["total_orders"] == 3


@pytest.mark.parametrize(
    "other",
    [
        {"starter_goal": "subscribers", **typed(signups=4)},
        {"title": "Glazed serving bowl", **typed(orders=1)},
        {"channel": "pinterest", **typed(orders=1)},
    ],
)
def test_two_different_device_starters_never_collide(server, client, clock, other):
    save(client, {**DEVICE, **typed(orders=2), "request_id": "starter-first-01"})
    save(client, {**DEVICE, **other, "request_id": "starter-other-02"})
    assert len(stored(server)) == 2


def test_a_saved_starter_and_a_device_starter_keep_their_own_results(server, client, clock):
    """A saved starter's result is matched by the post's id only, so a device starter with the
    same words never collides with it, and the saved one gets the post rule (409 STALE)."""
    pid = "starter_0123456789ab"
    doc(server)["starter_posts"] = [
        {"id": pid, "offer_ref": TITLE, "channel": "instagram", "starter_goal": "sale",
         "posted": True, "posted_at": (NOW - timedelta(days=6)).isoformat()},
    ]  # fmt: skip
    linked = {"title": TITLE, "channel": "instagram_feed", "post_id": pid}
    first = save(client, {**linked, **typed(orders=2), "request_id": "saved-first-001"})
    assert first["outcome"]["starter_goal"] == "sale"
    save(client, {**DEVICE, **typed(orders=5), "request_id": "device-first-01"})
    assert len(stored(server)) == 2
    second = post(client, {**linked, **typed(orders=3), "request_id": "saved-again-002"})
    assert second.status_code == 409 and second.json()["detail"] == outcomes.STALE_RESULT
    again = post(client, {**DEVICE, **typed(orders=6), "request_id": "device-again-02"})
    assert again.status_code == 409 and again.json()["detail"] == outcomes.STARTER_ANSWERED
    assert len(stored(server)) == 2


def test_an_older_client_without_a_key_still_appends_its_observation(server, client, clock):
    save(client, {**DEVICE, **typed(orders=2), "request_id": "starter-first-01"})
    save(client, {**DEVICE, **typed(orders=1)})
    assert len(stored(server)) == 2


# ---------- C. what to count next ----------


SALES = {"goal": "sales"}
AUTHOR = {"goal": "readers", "creator_kind": "books"}


@pytest.mark.parametrize(
    ("onboarding", "waiting", "advice"),
    [
        # The next post is a new campaign post, asked for the campaign's goal.
        (SALES, None, "Count new signups on your next post"),
        (AUTHOR, None, "Count new signups on your next post"),
        # A setup draft still waits to go out: Results asks it the setup question.
        (SALES, "setup", "Count orders on your next post"),
        (AUTHOR, "setup", "Count copies sold on your next post"),
        # A campaign draft not posted yet carries the campaign's goal.
        (SALES, "campaign", "Count new signups on your next post"),
    ],
)
@pytest.mark.parametrize("result", [typed(clicks=12), {"status": "unknown"}])
def test_the_next_count_is_the_question_of_the_campaigns_next_post(
    server, client, clock, onboarding, waiting, advice, result
):
    d = doc(server)
    d["onboarding"].update(onboarding)
    d["campaigns"][0]["goal"] = "subscribers"  # changed in the campaign's Settings
    for number, pid in enumerate(("art-post-1", "art-post-2", "art-post-3")):
        if not (waiting == "setup" and pid == "art-post-3"):
            posted(setup_posts(server)[pid], 12 - number)
    d["campaign_posts"] = [campaign_post("subscribers")]
    if waiting == "campaign":
        d["campaign_posts"].append(
            campaign_post("subscribers", status="draft", id="cpost_bbbbbbbbbbbb",
                          request_id="next-cmp-0002")
        )  # fmt: skip
    body = {"post_id": CPOST, "campaign_id": CAMPAIGN, **result, "request_id": "log-sub-00001"}
    assert save(client, body)["outcome"]["primary_metric"] == "signups"
    change = card(server).next_change
    assert change.kind == "measure_next_time"
    assert change.change == advice
    if "clicks" in result:
        assert change.why == "12 people clicked, but we don't know how many signed up."


# ---------- D. channel coverage ----------


def log_orders(server: dict[str, Any], client: Any, counts: dict[str, int]) -> None:
    for pid, orders in counts.items():
        body = {"post_id": pid, "campaign_id": CAMPAIGN, **typed(orders=orders),
                "request_id": f"log-{pid}-0001"}  # fmt: skip
        assert save(client, body)["outcome"]["primary_metric"] == "orders"


@pytest.mark.parametrize("setup_goal", ["sales", "audience", None])
def test_a_setup_draft_without_a_result_still_counts_as_posted(server, client, clock, setup_goal):
    d = doc(server)
    if setup_goal is None:
        d["onboarding"].pop("goal")
    else:
        d["onboarding"]["goal"] = setup_goal
    posts = setup_posts(server)
    posted(posts["art-post-3"], 10)
    posted(posts["art-post-1"], 8)
    posted(posts["art-post-2"], 6)
    log_orders(server, client, {"art-post-1": 2, "art-post-2": 1})
    view = card(server)
    assert view.next_action.kind == "log_result" and view.next_action.post_id == "art-post-3"
    (row,) = view.channel_history.rows
    assert (row.posted, row.measured, row.positive_posts) == (3, 2, 2)
    # Not every post was counted, so no experiment ("2 of 2 Pinterest posts" before the fix).
    assert view.next_change.why == "It brought in 1 order."
    assert view.channel_history.experiment_channel is None


def test_another_campaign_goal_never_hides_a_setup_draft(server, client, clock):
    d = doc(server)
    other = {**d["campaigns"][0], "id": "cmp_bbbbbbbbbbbb", "request_id": "req-cmp-b-0001",
             "channel": "instagram", "goal": "subscribers"}  # fmt: skip
    d["campaigns"].append(other)
    posted(setup_posts(server)["art-post-3"], 10)
    d["campaign_posts"] = [
        campaign_post("sales", id=f"cpost_00000000000{i}", request_id=f"next-cmp-000{i}",
                      posted_at=(NOW - timedelta(days=days)).isoformat())
        for i, days in ((1, 8), (2, 6))
    ]  # fmt: skip
    log_orders(server, client, {"cpost_000000000001": 2, "cpost_000000000002": 1})
    view = card(server)
    row = next(r for r in view.channel_history.rows if r.channel == "pinterest")
    assert (row.posted, row.measured) == (3, 2)
    assert view.channel_history.experiment_channel is None


@pytest.mark.parametrize(("creator_kind", "counted"), [("books", "copies sold"), ("art", "orders")])
def test_the_experiment_names_the_count_as_results_asks_it(
    server, client, clock, creator_kind, counted
):
    doc(server)["onboarding"]["creator_kind"] = creator_kind
    posts = setup_posts(server)
    posted(posts["art-post-1"], 8)
    posted(posts["art-post-2"], 6)
    log_orders(server, client, {"art-post-1": 2, "art-post-2": 1})
    view = card(server)
    assert view.channel_history.experiment_channel == "pinterest"
    assert view.next_change.why == (
        f"You reported {counted} on 2 of 2 Pinterest posts in the last 28 days."
    )
