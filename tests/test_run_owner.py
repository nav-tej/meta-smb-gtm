"""Personalized plans and research may read and learn only in the initiating workspace."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api import content_plan, demo, intel, research_targets
from src.models.intel import CompetitorBrief
from src.services import accounts
from src.services.content_plan import starter_plan
from src.services.research_targets import ResearchTarget, ResearchTargets


@pytest.mark.parametrize(
    ("route", "payload"),
    [
        (
            "content-plan",
            {"product": {"title": "Print"}, "business_type": "products", "use_muse": True},
        ),
        ("research-targets", {"website": "https://paper.test"}),
        ("analyze-competitors", {"competitor_url": "https://paper.test"}),
    ],
)
def test_bound_runs(
    monkeypatch: pytest.MonkeyPatch, competitor_brief: CompetitorBrief, route: str, payload: dict
) -> None:
    app = FastAPI()
    for api in (content_plan, intel, research_targets):
        app.include_router(api.router)
    account = accounts.AccountSession("b", "b@example.test", True, "test", None)
    reads, writes, prompts = [], [], []

    async def resolve(*args: Any, require_verified: bool, **kwargs: Any) -> accounts.AccountSession:
        assert require_verified
        return account

    async def load(user: accounts.AccountSession) -> dict:
        reads.append(user.user_id)
        return {
            "owner_id": "b",
            "version": 3,
            "document": {
                "campaign_posts": [{"id": "b-post"}],
                "growth_memory": {"objective": "B private goal"},
            },
        }

    async def save(user: accounts.AccountSession, doc: dict, **kwargs: Any) -> dict:
        assert kwargs == {"expected_owner": "b", "expected_version": 3}
        writes.append((user.user_id, doc["growth_memory"]["learnings"][0]["evidence"]))
        return {"version": 4}

    async def fake_live(*args: Any, **kwargs: Any):
        yield True

    async def run(body: Any, *, memory_context: Any, memory_updates_out: list) -> Any:
        prompts.append(memory_context)
        memory_updates_out.append(
            {
                "learnings_to_add": [
                    {"kind": "voice", "text": "Keep it short.", "evidence": ["b-post"]},
                ]
            }
        )
        if route == "content-plan":
            return starter_plan(body)
        if route == "analyze-competitors":
            return competitor_brief
        return ResearchTargets(
            business_summary="Prints",
            targets=[ResearchTarget(name="Shop", url="https://shop.test", reason="Similar")],
            next_move="Review",
        )

    class FakeService:
        analyze = generate = staticmethod(run)

    monkeypatch.setattr(accounts, "resolve_account", resolve)
    monkeypatch.setattr(accounts, "load_workspace", load)
    monkeypatch.setattr(accounts, "save_workspace", save)
    monkeypatch.setattr(content_plan, "live_mode", fake_live)
    monkeypatch.setattr(research_targets, "discover_targets", run)
    app.dependency_overrides[demo.live_mode] = lambda: True
    app.dependency_overrides[content_plan.get_content_plan_service] = FakeService
    app.dependency_overrides[intel.get_competitor_intel_service] = FakeService
    client = TestClient(app)
    url = f"/{route}?live=true"
    assert client.post(url, json=payload, headers={"X-Muse-Owner": "a"}).status_code == 409
    assert not reads and not prompts and not writes
    headers = {"X-Muse-Owner": "b"}
    assert client.post(url, json=payload).status_code == 200
    assert client.post(url + "&workspace=sample", json=payload, headers=headers).status_code == 200
    assert prompts == [None, None] and not reads and not writes
    reply = client.post(url, json=payload, headers=headers)
    assert reply.status_code == 200, reply.text
    assert reply.headers["cache-control"] == "no-store"
    assert prompts[-1]["objective"] == "B private goal"
    assert set(reads) == {"b"}
    assert writes == [("b", ["b-post"])]


def test_late_research_response_is_never_rendered_or_saved_for_new_owner() -> None:
    subprocess.run(["node", str(Path(__file__).with_name("research_owner.cjs"))], check=True)


@pytest.mark.parametrize(
    ("url", "payload"),
    [
        (
            "/content-plan?live=true",
            {"product": {"title": "Print"}, "business_type": "products", "use_muse": True},
        ),
        (
            "/content-plan?live=true",
            {"product": {"title": "Print"}, "use_muse": True},
        ),
        (
            "/content-plan?live=true&workspace=sample",
            {"product": {"title": "Print"}, "business_type": "products", "use_muse": True},
        ),
        ("/research-targets?live=true", {"website": "https://paper.test"}),
        ("/research-targets?live=true&workspace=sample", {"website": "https://paper.test"}),
        ("/analyze-competitors?live=true", {"competitor_url": "https://paper.test"}),
        (
            "/analyze-competitors?live=true&workspace=sample",
            {"competitor_url": "https://paper.test"},
        ),
    ],
)
def test_mismatched_owner_never_reserves_or_bills_live_run(
    monkeypatch: pytest.MonkeyPatch,
    competitor_brief: CompetitorBrief,
    url: str,
    payload: dict[str, Any],
) -> None:
    from src.config import get_settings
    from src.services import usage_meter

    app = FastAPI()
    for api in (content_plan, intel, research_targets):
        app.include_router(api.router)
    account = accounts.AccountSession("b", "b@example.test", True, "test", None)
    authorized: list[str] = []
    finished: list[str] = []
    reads: list[str] = []
    runs: list[str] = []

    async def resolve(*args: Any, require_verified: bool = False, **kwargs: Any) -> Any:
        assert require_verified
        return account

    async def load(user: accounts.AccountSession) -> dict[str, Any]:
        reads.append(user.user_id)
        return {"owner_id": user.user_id, "version": 1, "document": {}}

    async def fake_authorize(user_id: str, *_args: Any, **_kwargs: Any) -> str:
        authorized.append(user_id)
        return "op-b-1"

    async def fake_finish(status: str = "completed", **_kwargs: Any) -> None:
        finished.append(status)

    async def fake_run(body: Any, **_kwargs: Any) -> Any:
        runs.append(url)
        if url.startswith("/content-plan"):
            return starter_plan(body)
        if url.startswith("/analyze-competitors"):
            return competitor_brief
        return ResearchTargets(
            business_summary="Prints",
            targets=[ResearchTarget(name="Shop", url="https://shop.test", reason="Similar")],
            next_move="Review",
        )

    class FakeService:
        analyze = generate = staticmethod(fake_run)

    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("DEMO_MODE", "true")
    get_settings.cache_clear()
    monkeypatch.setattr(accounts, "resolve_account", resolve)
    monkeypatch.setattr(accounts, "load_workspace", load)
    monkeypatch.setattr(usage_meter, "authorize_operation", fake_authorize)
    monkeypatch.setattr(usage_meter, "finish_operation", fake_finish)
    monkeypatch.setattr(research_targets, "discover_targets", fake_run)
    app.dependency_overrides[content_plan.get_content_plan_service] = FakeService
    app.dependency_overrides[intel.get_competitor_intel_service] = FakeService
    try:
        client = TestClient(app)
        reply = client.post(url, json=payload, headers={"X-Muse-Owner": "a"})
    finally:
        get_settings.cache_clear()
    assert reply.status_code == 409, (url, reply.status_code, reply.text)
    assert authorized == []
    assert finished == []
    assert reads == []
    assert runs == []
