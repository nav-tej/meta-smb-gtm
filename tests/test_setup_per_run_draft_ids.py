"""Offline rerun contracts, starting with the three campaign workspaces."""

from __future__ import annotations

import copy
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import Response
from starlette.requests import Request

from scripts import creator_test_report as report
from src.api import setup_steps
from src.models.research_posts import SetupPostsRequest
from src.models.seller import SellerPreferences
from src.models.voice import VoiceProfile
from src.services import campaigns, research_posts
from src.services.accounts import AccountSession
from tests.test_research_run_step_b import _FakeCall1AndCall2Client

FIXTURES = Path(__file__).parent / "fixtures" / "campaigns"


@pytest.fixture(params=["art", "author", "services"])
def document(request: pytest.FixtureRequest) -> dict[str, Any]:
    doc = json.loads((FIXTURES / f"{request.param}.json").read_text())
    # Give every seller an explicit publication and linked result before the rerun.
    post = meta(doc)["first_posts"][0]
    post.update(posted=True, posted_at="2026-12-03T15:00:00+00:00")
    doc["outcomes"] = [{"post_id": post["id"], "created_at": "2026-12-04T18:00:00+00:00"}]
    return doc


def meta(doc: dict[str, Any]) -> dict[str, Any]:
    return doc["preferences"]["profile_meta"]["research"]


async def generate(doc: dict[str, Any], **kwargs: Any) -> research_posts.FirstPostsResult:
    return await research_posts.run_first_posts(
        [],
        research_meta=meta(doc),
        business_name=doc["onboarding"]["business_name"],
        creator_kind=doc["onboarding"]["creator_kind"],
        client=_FakeCall1AndCall2Client(),
        **kwargs,
    )


async def test_run_tags_shared_unique_and_injectable(
    document: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tags = iter(["000001", "000002"])

    def token_hex(size: int) -> str:
        assert size == 3
        return next(tags)

    monkeypatch.setattr(research_posts.secrets, "token_hex", token_hex)
    first, second = await generate(document), await generate(document)
    ids = [{p.id for p in result.drafts} for result in (first, second)]
    assert ids[0].isdisjoint(ids[1])
    for result in (first, second):
        tags = set()
        for post in result.drafts:
            match = re.fullmatch(r"setup-post-[a-z0-9-]+-([0-9a-f]{6})-v[123]", post.id)
            assert match and campaigns.SAFE_ID.fullmatch(post.id)
            assert re.fullmatch(r"[A-Za-z0-9_.:-]{1,120}", post.id)
            tags.add(match[1])
        assert len(tags) == 1
    fixed = await generate(document, run_tag="ab123f")
    assert all(f"-ab123f-v{i}" in p.id for i, p in enumerate(fixed.drafts, 1))


async def test_rerun_saves_history_and_stamps_new_drafts(
    document: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    old = copy.deepcopy(meta(document))
    result = await generate(document, run_tag="abcdef")
    account = AccountSession(
        user_id="fixture-owner",
        email="owner@example.test",
        email_verified=True,
        access_token="fixture",
        session_id=None,
    )
    saved = []

    async def resolve(*args: Any, **kwargs: Any):
        return account

    async def load(*args: Any):
        return {"version": 1, "document": document}, SellerPreferences(), VoiceProfile(), [], []

    async def reserve(*args: Any, **kwargs: Any):
        return None

    async def run(*args: Any, **kwargs: Any):
        return result

    async def save(account: Any, doc: Any, **kwargs: Any):
        saved.append(copy.deepcopy(doc))
        return {"version": 2}

    monkeypatch.setattr(setup_steps, "_require_research_live", lambda: None)
    monkeypatch.setattr(setup_steps, "resolve_account", resolve)
    monkeypatch.setattr(setup_steps, "_load_account_state", load)
    monkeypatch.setattr(setup_steps, "reserve_setup_call", reserve)
    monkeypatch.setattr(setup_steps, "read_setup_budget", reserve)
    monkeypatch.setattr(setup_steps, "_open_operation", reserve)
    monkeypatch.setattr(setup_steps, "run_first_posts", run)
    monkeypatch.setattr(setup_steps, "save_workspace", save)
    response = await setup_steps.setup_posts_step(
        SetupPostsRequest(rerun=True, expected_version=1, expected_owner=account.user_id),
        Request({"type": "http", "headers": []}),
        Response(),
        None,
    )
    current = meta(saved[0])
    assert current["first_posts"] == [p.model_dump(mode="json") for p in response.drafts]
    assert all(p["written_at"] == current["posts_completed_at"] for p in current["first_posts"])
    assert {p["id"] for p in old["first_posts"] if p.get("posted")} <= {
        p["id"] for p in current["past_posts"]
    }
    assert all(p["written_at"] == old["posts_completed_at"] for p in current["past_posts"])
    assert campaigns.logged_for(saved[0]) == campaigns.logged_for(document)


def test_history_reference_reasons_order_limit_and_no_mutation(document: dict[str, Any]) -> None:
    research = meta(document)
    template = research["first_posts"][0]
    research["first_posts"] = [
        {**template, "id": f"p-{i}", "posted": i == 0, "posted_at": "old" if i == 1 else None}
        for i in range(6)
    ]
    research["first_posts"][0]["written_at"] = "original"
    document["campaigns"] = [{"draft_ids": ["p-2"]}]
    document["outcomes"] = [{"post_id": "p-3"}]
    research["past_posts"] = [
        {**template, "id": "p-0"},
        *[{**template, "id": f"older-{i}", "written_at": "earlier"} for i in range(40)],
    ]
    before = copy.deepcopy(document)
    history = setup_steps._past_posts(document, research)
    assert len(history) == 36
    assert [p["id"] for p in history[:5]] == ["p-0", "p-1", "p-2", "p-3", "older-0"]
    assert history[0]["written_at"] == "original"
    assert history[1]["written_at"] == research["posts_completed_at"]
    assert history[-1]["id"] == "older-31"
    assert document == before


def test_campaign_history_deduplicates_filters_and_preserves_results(
    document: dict[str, Any],
) -> None:
    before = campaigns.logged_for(document)
    assert before
    research = meta(document)
    old = research["first_posts"]
    for post in old:
        post["written_at"] = research["posts_completed_at"]
    research["past_posts"] = old + [{"id": "bad/id"}, {**old[0], "hook": "duplicate"}]
    research["first_posts"] = [{**old[0], "id": "new-post", "written_at": "2026-12-10T00:00:00Z"}]
    research["posts_completed_at"] = "2026-12-10T00:00:00Z"
    assert campaigns.first_posts(document) == research["first_posts"] + old
    assert campaigns.logged_for(document) == before
    assert campaigns.known_post_id(document, old[0]["id"]) == old[0]["id"]
    # Title-only results obey the same per-post boundary; pre-writing results stay excluded.
    post = old[0]
    title = post["offer_ref"]
    results = [
        {"title": title, "channel": post["channel"], "created_at": "2026-11-01T00:00:00Z"},
        {"title": title, "channel": post["channel"], "created_at": "2026-12-06T00:00:00Z"},
    ]
    matched = campaigns.logged_posts([post], results, written_at=datetime(2026, 12, 10, tzinfo=UTC))
    assert matched == {post["id"]: results[1]}
    post.pop("written_at")
    assert not campaigns.logged_posts(
        [post], results, written_at=datetime(2026, 12, 10, tzinfo=UTC)
    )


def test_scorecard_keeps_publication_and_results_after_rerun(document: dict[str, Any]) -> None:
    research = meta(document)
    start = datetime(2026, 12, 1, tzinfo=UTC)
    completed = research["posts_completed_at"]
    research["past_posts"] = [{**p, "written_at": completed} for p in research["first_posts"]]
    research["first_posts"] = []
    research["posts_completed_at"] = "2026-12-10T00:00:00Z"
    document["outcomes"] = [{"created_at": "2026-12-09T12:00:00Z"}]
    row = report.score_creator(
        "C1", report.Evidence(document=document), start, start + timedelta(days=20)
    )
    assert row.published_week1 is True
    assert row.engaged_week2 is True
