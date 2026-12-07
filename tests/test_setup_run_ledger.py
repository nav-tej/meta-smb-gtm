"""Offline durable setup ledger and admission regression tests."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.api import setup_steps
from src.api.main import app
from src.config import get_settings
from src.services import research_run, usage_meter
from tests.test_research_run_review import OWNER, _setup


def _client(monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, dict[str, Any]]:
    ctx = _setup(monkeypatch, live=True)
    get_settings.cache_clear()
    return TestClient(app), ctx


@pytest.mark.parametrize("path", ["market", "posts"])
def test_missing_rpc_fails_closed(monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    client, ctx = _client(monkeypatch)

    async def unavailable(*args: Any, **kwargs: Any) -> Any:
        raise usage_meter.UsageLimitError(503, "missing RPC")

    monkeypatch.setattr(usage_meter, "_rpc", unavailable)
    response = client.post(f"/api/v1/setup/{path}", json={})
    assert response.status_code == 503
    assert ctx["client"].calls == []


@pytest.mark.parametrize("path", ["market", "posts"])
def test_open_failure_releases_reservation(monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    client, ctx = _client(monkeypatch)

    async def fail_open(*args: Any) -> Any:
        raise HTTPException(503, "busy")

    monkeypatch.setattr(setup_steps, "_open_operation", fail_open)
    assert client.post(f"/api/v1/setup/{path}", json={}).status_code == 503
    names = [name for name, _ in ctx["rpcs"]]
    assert names == ["muse_reserve_setup_call", "muse_settle_setup_call"]
    assert ctx["rpcs"][-1][1]["p_success"] is False
    assert ctx["rpcs"][-1][1]["p_cost_micros"] == 0
    assert ctx["client"].calls == []


def test_stale_save_keeps_paid_count_and_resists_document_reset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, ctx = _client(monkeypatch)
    save = setup_steps.save_workspace

    async def conflict(*args: Any, **kwargs: Any) -> Any:
        raise HTTPException(409, "changed in another tab")

    monkeypatch.setattr(setup_steps, "save_workspace", conflict)
    assert client.post("/api/v1/setup/market", json={}).status_code == 409
    assert len(ctx["client"].calls) == 1
    # The workspace never saved the first call. The next response must report both.
    monkeypatch.setattr(setup_steps, "save_workspace", save)
    response = client.post("/api/v1/setup/market", json={})
    assert response.status_code == 200, response.text
    assert response.json()["onboarding_calls_used"] == 2
    ctx["store"]["document"]["preferences"]["profile_meta"]["research"] = {}
    assert client.post("/api/v1/setup/market", json={}).status_code == 429
    assert len(ctx["client"].calls) == 2


def test_finish_failure_does_not_skip_settlement(monkeypatch: pytest.MonkeyPatch) -> None:
    client, ctx = _client(monkeypatch)

    async def failed_finish(*args: Any, **kwargs: Any) -> None:
        raise HTTPException(503, "finish failed")

    monkeypatch.setattr(usage_meter, "finish_operation", failed_finish)
    assert client.post("/api/v1/setup/market", json={}).status_code == 503
    assert ctx["rpcs"][-1][0] == "muse_settle_setup_call"
    assert ctx["rpcs"][-1][1]["p_success"] is True


@pytest.mark.parametrize("path", ["market", "posts"])
def test_timeout_releases_before_lease(monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    client, ctx = _client(monkeypatch)
    assert setup_steps.SETUP_EXECUTION_SECONDS <= 90
    monkeypatch.setattr(setup_steps, "SETUP_EXECUTION_SECONDS", 0.01)

    async def slow_open(*args: Any) -> Any:
        await asyncio.sleep(1)

    monkeypatch.setattr(setup_steps, "_open_operation", slow_open)
    assert client.post(f"/api/v1/setup/{path}", json={}).status_code == 503
    assert ctx["rpcs"][-1][0] == "muse_settle_setup_call"
    assert ctx["rpcs"][-1][1]["p_success"] is False
    assert ctx["client"].calls == []


def test_similar_denial_preserves_paid_market_and_precedes_fetch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, ctx = _client(monkeypatch)
    reservations = []

    def reserve(request: Any, response: Any, urls: list[str], max_urls: int, **kwargs: Any) -> None:
        reservations.append((urls, kwargs))

    async def deny() -> None:
        raise HTTPException(429, "busy")

    async def no_fetch(*args: Any, **kwargs: Any) -> Any:
        pytest.fail("Admission refusal must precede robots and page I/O")

    monkeypatch.setattr(setup_steps, "reserve_scan_crawls", reserve)
    monkeypatch.setattr(setup_steps.scan_guard, "admit_scan_batch", deny)
    monkeypatch.setattr(research_run, "fetch_robots_policy", no_fetch)
    monkeypatch.setattr(research_run, "fetch_page_metadata", no_fetch)
    response = client.post("/api/v1/setup/market", json={})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["similar_businesses"] == []
    assert "We couldn't check similar websites right now." in body["log"]
    assert body["offer"]["title"]
    assert body["onboarding_calls_used"] == 1
    urls, kwargs = reservations[0]
    assert kwargs["account"].user_id == OWNER
    assert kwargs["use_cache"] is False
    assert urls and all("nplusalpha.com" not in u and "clutch.co" not in u for u in urls)


@pytest.mark.asyncio
async def test_legacy_seed_and_fenced_settlement(monkeypatch: pytest.MonkeyPatch) -> None:
    _client(monkeypatch)
    seen = []

    async def rpc(name: str, params: dict[str, Any]) -> dict[str, Any]:
        seen.append((name, params))
        return {
            "allowed": True,
            "calls_used": 1,
            "cost_micros": 50000,
            "reservation_id": "current",
            "settled": False,
        }

    monkeypatch.setattr(usage_meter, "_rpc", rpc)
    reservation = await research_run.reserve_setup_call(
        OWNER,
        "market",
        {
            "onboarding_calls_used": 1,
            "onboarding_cost_usd": 0.05,
        },
    )
    assert seen[0][1]["p_legacy_calls"] == 1
    assert seen[0][1]["p_legacy_cost_micros"] == 50000
    assert seen[0][1]["p_reserved_micros"] == 125000
    with pytest.raises(research_run.ResearchRunError) as error:
        await research_run.settle_setup_call(OWNER, reservation, success=True, cost_usd=0.02)
    assert error.value.status_code == 503
    assert seen[-1][1]["p_reservation_id"] == "current"


@pytest.mark.asyncio
async def test_estimated_cost_bound_fits_reservation() -> None:
    # Payload limits are characters, up to four UTF-8 bytes each. Both services cap output.
    from src.services.research_posts import CALL2_MAX_OUTPUT_TOKENS, FIRST_POSTS_SYSTEM_PROMPT

    for chars, prompt, tokens in [
        (24000, research_run.MARKET_RESEARCH_SYSTEM_PROMPT, research_run.CALL1_MAX_OUTPUT_TOKENS),
        (18000, FIRST_POSTS_SYSTEM_PROMPT, CALL2_MAX_OUTPUT_TOKENS),
    ]:
        bound = research_run.estimate_spark_cost_usd(chars * 4 + len(prompt.encode()), tokens)
        assert bound * 1_000_000 <= research_run.SETUP_RESERVED_MICROS


@pytest.mark.parametrize("path", ["market", "posts"])
def test_rerun_reads_durable_totals_without_free_ledger_writes(
    monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    client, ctx = _client(monkeypatch)
    assert client.post("/api/v1/setup/market", json={}).status_code == 200
    ctx["store"]["document"]["preferences"]["profile_meta"]["research"]["onboarding_calls_used"] = 0
    ctx["rpcs"].clear()
    result = client.post(f"/api/v1/setup/{path}", json={"rerun": True})
    assert result.status_code == 200, result.text
    assert result.json()["onboarding_calls_used"] == 1
    assert result.json()["runs_used"] == 1
    names = [name for name, _ in ctx["rpcs"]]
    assert "muse_read_setup_budget" in names
    assert "muse_reserve_setup_call" not in names
    assert "muse_settle_setup_call" not in names


def test_settlement_failure_still_finishes_operation(monkeypatch: pytest.MonkeyPatch) -> None:
    client, ctx = _client(monkeypatch)
    rpc = usage_meter._rpc

    async def fail_settlement(name: str, params: dict[str, Any]) -> dict[str, Any]:
        if name == "muse_settle_setup_call":
            raise usage_meter.UsageLimitError(503, "unavailable")
        return await rpc(name, params)

    monkeypatch.setattr(usage_meter, "_rpc", fail_settlement)
    result = client.post("/api/v1/setup/market", json={})
    assert result.status_code == 503
    assert ctx["rpcs"][-1][0] == "muse_finish_operation"
    assert len(ctx["client"].calls) == 1


@pytest.mark.asyncio
async def test_budget_refusal_through_real_rpc_adapter(monkeypatch: pytest.MonkeyPatch) -> None:
    from src.clients import supabase

    original_rpc = usage_meter._rpc
    _client(monkeypatch)

    class RefusingClient:
        async def rpc(self, name: str, params: dict[str, Any]) -> dict[str, Any]:
            return {
                "allowed": False,
                "status_code": 429,
                "code": "setup_call_limit",
                "calls_used": 2,
                "cost_micros": 50000,
                "reservation_id": None,
            }

    monkeypatch.setattr(supabase, "get_supabase_client", RefusingClient)
    monkeypatch.setattr(usage_meter, "_rpc", original_rpc)
    with pytest.raises(research_run.ResearchRunError) as error:
        await research_run.reserve_setup_call(OWNER, "market", {})
    assert error.value.status_code == 429


@pytest.mark.asyncio
async def test_rerun_preserves_pre_migration_legacy_totals(monkeypatch: pytest.MonkeyPatch) -> None:
    _client(monkeypatch)
    totals = await research_run.read_setup_budget(
        OWNER, {"onboarding_calls_used": 2, "onboarding_cost_usd": 0.04}
    )
    assert totals["calls_used"] == 2
    assert totals["cost_micros"] == 40000
