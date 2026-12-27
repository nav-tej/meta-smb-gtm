"""Starter posts (Dec 26): "I posted this" saves the visitor's first post to the account, so its
result has a post to belong to and Home can say what to change next. No network, no model calls.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.api.main import app
from src.models.starter_posts import StarterPostRequest
from src.services import campaigns, starter_posts, weekly_plan_email
from src.services.accounts import AccountSession
from src.services.outcomes import check_links

FIXTURES = Path(__file__).parent / "fixtures" / "campaigns"
OWNER = "00000000-0000-4000-8000-00000000c0de"
HEADERS = {"Origin": "http://localhost", "X-Muse-Owner": OWNER}
BODY = {"flow_id": "flowsvc00001", "title": "Pipeline Review Session", "channel": "linkedin"}
POSTED = datetime(2026, 12, 20, 18, 0, tzinfo=UTC)
PID = starter_posts.post_id("flowsvc00001")


def saved(
    onboarding: dict[str, Any] | None = None, *, posted: datetime = POSTED, **body: Any
) -> dict[str, Any]:
    """A workspace whose seller marked one starter post posted."""
    doc: dict[str, Any] = {"onboarding": onboarding or {"goal": "leads"}}
    return starter_posts.with_post(doc, StarterPostRequest(**{**BODY, **body}), posted)[0]


def result(at: datetime, post_id: str | None = PID, **counts: Any) -> dict[str, Any]:
    row = {
        "title": "Pipeline Review Session",
        "channel": "linkedin",
        "created_at": at.isoformat(),
        "status": "reported",
        "measured": list(counts),
        **counts,
    }
    return {**row, "post_id": post_id} if post_id else row


def later(days: float) -> datetime:
    return POSTED + timedelta(days=days)


# ---------- the record ----------


def test_the_record_holds_title_channel_and_date_and_a_second_tap_changes_nothing() -> None:
    doc = saved()
    assert doc["starter_posts"] == [
        {
            "id": PID,
            "offer_ref": "Pipeline Review Session",
            "channel": "linkedin",
            "posted": True,
            "posted_at": POSTED.isoformat(),
        }
    ]
    again, post, created = starter_posts.with_post(
        doc, StarterPostRequest(**{**BODY, "title": "Other words"}), later(2)
    )
    assert again is doc and created is False
    assert post["posted_at"] == POSTED.isoformat()


def test_the_newest_twelve_are_kept() -> None:
    doc: dict[str, Any] = {}
    for n in range(14):
        body = StarterPostRequest(**{**BODY, "flow_id": f"flow-number-{n:02d}"})
        doc = starter_posts.with_post(doc, body, later(n))[0]
    ids = [p["id"] for p in doc["starter_posts"]]
    assert ids == [starter_posts.post_id(f"flow-number-{n:02d}") for n in range(2, 14)]


def test_a_result_can_name_the_starter_post_but_no_campaign_claims_it() -> None:
    doc = saved()
    assert campaigns.known_post_id(doc, PID) == PID
    link = check_links(doc, PID, None)
    assert (link.post_id, link.campaign_id, link.note) == (PID, None, None)
    assert campaigns.known_post_id({}, PID) is None
    art = json.loads((FIXTURES / "art.json").read_text())
    before = campaigns.view(campaigns.campaigns(art)[0], art, research_live=True)
    # Not even with the campaign draft's own title and channel on the starter's result.
    draft = campaigns.first_posts(art)[1]
    art["starter_posts"] = doc["starter_posts"]
    art["outcomes"] = [
        *art["outcomes"],
        {
            **result(datetime.now(UTC), orders=5),
            "title": draft["offer_ref"],
            "channel": "pinterest",
        },
    ]
    after = campaigns.view(campaigns.campaigns(art)[0], art, research_live=True)
    assert after == before


# ---------- the next change ----------


def test_a_new_post_waits_then_asks_for_its_result() -> None:
    fresh = starter_posts.view(saved(), now=later(1))
    assert fresh is not None and fresh.next_change.kind == "wait"
    assert fresh.next_change.check_after == later(3).isoformat()
    assert fresh.log_href == (
        f"/progress?title=Pipeline+Review+Session&channel=linkedin&post={PID}"
    )
    due = starter_posts.view(saved(), now=later(3))
    assert due is not None and due.next_change.kind == "measure_next_time"
    assert due.next_change.why == campaigns.NO_RESULT_WHY
    # A newsletter gets seven days, as in a campaign.
    letter = starter_posts.view(saved(channel="email"), now=later(6))
    assert letter is not None and letter.next_change.kind == "wait"


@pytest.mark.parametrize(
    ("onboarding", "counts", "kind", "why"),
    [
        ({"goal": "leads"}, {"inquiries": 2}, "repeat_with_one_change", "2 inquiries"),
        ({"goal": "leads"}, {"reach": 40, "clicks": 0}, "change_opening", "nobody clicked"),
        ({"goal": "sales"}, {"clicks": 9, "orders": 0}, "check_path", "nobody ordered"),
        (
            {"goal": "readers", "creator_kind": "books"},
            {"orders": 3},
            "repeat_with_one_change",
            "3 copies sold",
        ),
    ],
)
def test_a_logged_result_gives_the_campaign_rules_answer(
    onboarding: dict[str, Any], counts: dict[str, int], kind: str, why: str
) -> None:
    doc = saved(onboarding)
    doc["outcomes"] = [result(later(4), **counts)]
    seen = starter_posts.view(doc, now=later(5))
    assert seen is not None and seen.next_change.kind == kind
    assert why in seen.next_change.why
    assert seen.log_href is None  # it has its result; Home stops asking


def test_the_newest_result_for_the_post_decides() -> None:
    doc = saved()
    doc["outcomes"] = [result(later(6), inquiries=2), result(later(4), clicks=3, inquiries=0)]
    seen = starter_posts.view(doc, now=later(7))
    assert seen is not None and "2 inquiries" in seen.next_change.why


def test_the_latest_starter_post_is_the_one_shown() -> None:
    doc = saved()
    body = StarterPostRequest(**{**BODY, "flow_id": "flowsecond01", "title": "Second offer"})
    doc = starter_posts.with_post(doc, body, later(2))[0]
    seen = starter_posts.view(doc, now=later(3))
    assert seen is not None and seen.title == "Second offer"


def test_later_work_retires_the_starters_advice() -> None:
    base = saved()
    base["outcomes"] = [result(later(4), inquiries=2)]
    now = later(9)
    assert starter_posts.view(base, now=now) is not None

    logged_since = copy.deepcopy(base)
    logged_since["outcomes"].append(result(later(5), None, orders=1))
    assert starter_posts.view(logged_since, now=now) is None
    logged_before = copy.deepcopy(base)
    logged_before["outcomes"].append(result(later(-1), None, orders=1))
    assert starter_posts.view(logged_before, now=now) is not None

    for place in ("first_posts", "campaign_posts"):
        for when, shown in ((later(1), False), (later(-1), True)):
            doc = copy.deepcopy(base)
            post = {"id": "p-1", "posted": True, "posted_at": when.isoformat()}
            if place == "first_posts":
                doc["preferences"] = {"profile_meta": {"research": {"first_posts": [post]}}}
            else:
                doc["campaign_posts"] = [post]
            assert (starter_posts.view(doc, now=now) is not None) is shown, (place, when)

    art = json.loads((FIXTURES / "art.json").read_text())
    with_campaign = {**base, "campaigns": art["campaigns"]}
    assert starter_posts.view(with_campaign, now=now) is None
    paused = copy.deepcopy(with_campaign)
    for campaign in paused["campaigns"]:
        campaign["status"] = "paused"
    assert starter_posts.view(paused, now=now) is not None


@pytest.mark.parametrize(
    "stored",
    [None, "text", [1, None], [{"id": 5}], [{"id": PID}], [{"id": PID, "posted_at": "soon"}]],
)
def test_an_unreadable_record_shows_nothing_and_breaks_nothing(stored: Any) -> None:
    assert starter_posts.safe_view({"starter_posts": stored}) is None
    assert starter_posts.safe_view(stored) is None


def test_the_monday_email_links_the_starter_post_like_home() -> None:
    doc = saved({"goal": "leads", "business_type": "services", "business_name": "Northside"})
    link = {row[0]: row[3] for row in weekly_plan_email.plan_rows(doc)}["Result"]
    assert link.endswith(f"/progress?title=Pipeline+Review+Session&channel=linkedin&post={PID}")
    earlier = {"id": "setup-1", "posted": True, "posted_at": later(-1).isoformat()}
    doc["preferences"] = {"profile_meta": {"research": {"first_posts": [earlier]}}}
    assert {row[0]: row[3] for row in weekly_plan_email.plan_rows(doc)}["Result"] == link
    doc["outcomes"] = [result(later(4), inquiries=2)]
    link = {row[0]: row[3] for row in weekly_plan_email.plan_rows(doc)}["Result"]
    assert link.endswith("/progress")


# ---------- the route ----------


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    state: dict[str, Any] = {
        "doc": {"onboarding": {"goal": "leads"}},
        "version": 7,
        "saves": 0,
        "signed_in": True,
        "races": [],
    }

    async def fake_resolve(_request: Any, _response: Any = None, require_verified: bool = False):
        if not state["signed_in"]:
            raise HTTPException(401, "Create an account and sign in to continue.")
        assert require_verified
        return AccountSession(OWNER, "owner@example.test", True, "tok", None)

    async def fake_resolve_any(request: Any, response: Any = None, **_kw: Any):
        return await fake_resolve(request, response, require_verified=True)

    async def fake_load(_account: AccountSession) -> dict[str, Any]:
        return {"document": copy.deepcopy(state["doc"]), "version": state["version"]}

    async def fake_save(_account, document, expected_version=None, expected_owner=None):
        assert expected_owner == OWNER
        if state["races"]:
            # Another tab saved first.
            state["doc"] = {**state["doc"], **state["races"].pop(0)}
            state["version"] += 1
        if expected_version != state["version"]:
            raise HTTPException(409, "Workspace conflict")
        state["doc"] = copy.deepcopy(document)
        state["version"] += 1
        state["saves"] += 1
        return {"version": state["version"], "document": document, "owner_id": OWNER}

    monkeypatch.setattr("src.api.starter_posts.resolve_account", fake_resolve)
    monkeypatch.setattr("src.api.accounts.resolve_account", fake_resolve)
    monkeypatch.setattr("src.api.onboarding.resolve_account", fake_resolve_any)
    for module in ("src.services.starter_posts", "src.api.accounts", "src.api.onboarding"):
        monkeypatch.setattr(f"{module}.load_workspace", fake_load)
        monkeypatch.setattr(f"{module}.save_workspace", fake_save)
    yield state


def post(headers: dict[str, str] | None = None, **body: Any) -> Any:
    with TestClient(app) as client:
        return client.post(
            "/api/v1/starter-posts",
            json={**BODY, "expected_owner": OWNER, **body},
            headers=HEADERS if headers is None else headers,
        )


def test_marking_posted_saves_once_and_a_retry_returns_the_same_post(
    server: dict[str, Any],
) -> None:
    first = post()
    assert first.status_code == 200, first.text
    assert first.headers["cache-control"] == "no-store"
    body = first.json()
    assert (body["post_id"], body["created"], body["version"]) == (PID, True, 8)
    again = post().json()
    assert (again["post_id"], again["created"], again["version"]) == (PID, False, 8)
    assert again["posted_at"] == body["posted_at"]
    assert server["saves"] == 1
    assert server["doc"]["onboarding"] == {"goal": "leads"}  # the rest is untouched


def test_the_words_of_the_post_are_never_stored(server: dict[str, Any]) -> None:
    assert post(opening="My private words", caption="More words").status_code == 200
    assert "words" not in json.dumps(server["doc"])


def test_a_lost_race_keeps_the_other_save(server: dict[str, Any]) -> None:
    server["races"] = [{"outcomes": [{"title": "From another tab"}]}]
    assert post().status_code == 200
    assert server["doc"]["outcomes"] == [{"title": "From another tab"}]
    assert [p["id"] for p in server["doc"]["starter_posts"]] == [PID]
    server["races"] = [{"onboarding": {}}, {"onboarding": {}}]
    assert post(flow_id="flowsecond01").status_code == 409


def test_the_guards_refuse_before_anything_is_saved(server: dict[str, Any]) -> None:
    assert post({**HEADERS, "Origin": "https://elsewhere.example"}).status_code == 403
    assert post({"X-Muse-Owner": OWNER}).status_code == 403
    other = "00000000-0000-4000-8000-00000000beef"
    assert post({**HEADERS, "X-Muse-Owner": other}).status_code in {403, 409}
    assert post({"Origin": "http://localhost"}, expected_owner=None).status_code in {403, 409}
    server["signed_in"] = False
    assert post().status_code == 401
    assert server["saves"] == 0


@pytest.mark.parametrize(
    "bad",
    [
        {"flow_id": "short"},
        {"flow_id": "has spaces in it"},
        {"flow_id": "x" * 65},
        {"title": ""},
        {"title": " \u0000\n "},
        {"title": "x" * 121},
        {"channel": "myspace"},
    ],
)
def test_a_malformed_post_is_refused(server: dict[str, Any], bad: dict[str, str]) -> None:
    assert post(**bad).status_code == 422
    assert server["saves"] == 0


def test_a_title_is_kept_on_one_plain_line(server: dict[str, Any]) -> None:
    assert post(title="  Pipeline\u0000\n Review\t<b>  ").status_code == 200
    assert server["doc"]["starter_posts"][0]["offer_ref"] == "Pipeline Review <b>"


def test_a_new_account_can_post_before_finishing_setup(server: dict[str, Any]) -> None:
    """The starter is often posted first: its save makes the account's first saved workspace,
    which still counts as setup not finished, and finishing or editing setup keeps the post."""
    server.update(doc=None, version=0)
    saved_post = post()
    assert saved_post.status_code == 200 and saved_post.json()["version"] == 1
    assert list(server["doc"]) == ["starter_posts"]
    with TestClient(app) as client:
        for edit in (False, True):
            built = client.post(
                "/api/v1/onboarding/build",
                json={"business_name": "Northside", "business_type": "services", "edit": edit},
                headers=HEADERS,
            )
            assert built.status_code == 200, built.text
            assert server["doc"]["onboarding"]["completed_at"]
            assert [p["id"] for p in server["doc"]["starter_posts"]] == [PID]
        body = client.get("/api/v1/account/workspace", headers=HEADERS).json()
    assert body["starter_next"]["post_id"] == PID


def test_the_workspace_carries_the_next_step_and_an_old_tab_cannot_erase_the_post(
    server: dict[str, Any],
) -> None:
    with TestClient(app) as client:
        before = client.get("/api/v1/account/workspace", headers=HEADERS).json()
        assert before["starter_next"] is None
        assert post().status_code == 200
        body = client.get("/api/v1/account/workspace", headers=HEADERS).json()
        assert body["starter_next"]["post_id"] == PID
        assert body["starter_next"]["next_change"]["kind"] == "wait"
        assert "starter_next" not in body["document"]
        # A page still holding the document from before the post saves its own change.
        for stale in ({"onboarding": {}}, {"onboarding": {}, "starter_posts": []}):
            kept = client.put(
                "/api/v1/account/workspace",
                json={
                    "document": stale,
                    "expected_version": server["version"],
                    "expected_owner": OWNER,
                },
                headers=HEADERS,
            )
            assert kept.status_code == 200, kept.text
            assert [p["id"] for p in server["doc"]["starter_posts"]] == [PID]
