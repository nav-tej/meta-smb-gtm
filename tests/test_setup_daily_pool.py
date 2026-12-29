"""Offline free-setup accounting routing and exact seller refusal contracts."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from src.clients.meta import _reserve_provider
from src.services import research_run, usage_meter
from tests.test_usage_meter import install_fake_client

USER = "11111111-2222-4333-8444-555555555555"
OPERATION = "5736f30f-bfac-4bd7-aa0d-5f49ce84a783"
LEASE = "6e5178dd-5edb-472b-aa76-e3c752eeed83"


@pytest.fixture(autouse=True)
def clean_context(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    usage_meter.clear_request_context()
    settings = SimpleNamespace(
        accounts_required=True, hosted_environment=False, setup_daily_pool_usd=5.0
    )
    monkeypatch.setattr(research_run, "get_settings", lambda: settings)
    monkeypatch.setattr(usage_meter, "get_settings", lambda: settings)
    yield
    usage_meter.clear_request_context()


def record_rpcs(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict[str, Any]]]:
    calls: list[tuple[str, dict[str, Any]]] = []

    async def rpc(name: str, params: dict[str, Any]) -> dict[str, Any]:
        calls.append((name, params))
        return {
            "allowed": True,
            "reservation_id": LEASE,
            "operation_id": OPERATION,
            "calls_used": 0,
            "cost_micros": 0,
            "settled": True,
        }

    monkeypatch.setattr(usage_meter, "_rpc", rpc)
    return calls


@pytest.mark.asyncio
@pytest.mark.parametrize("pool,expected", [(5.0, 5000000), (0, 0), (0.125, 125000)])
async def test_config_pool_is_sent_before_operation(
    monkeypatch: pytest.MonkeyPatch, pool: float, expected: int
) -> None:
    research_run.get_settings().setup_daily_pool_usd = pool
    calls = record_rpcs(monkeypatch)
    await research_run.reserve_setup_call(USER, "market", {})
    assert calls[0][0] == "muse_reserve_setup_call"
    assert calls[0][1]["p_daily_pool_micros"] == expected


@pytest.mark.asyncio
async def test_free_lease_routes_every_meta_attempt_to_isolated_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = record_rpcs(monkeypatch)
    reservation = await research_run.reserve_setup_call(USER, "market", {})
    await usage_meter.authorize_operation(USER, "a" * 64, str(uuid4()))
    for _ in range(2):
        await _reserve_provider("text", "muse-spark-1.3", 10000)
    await research_run.settle_setup_call(USER, reservation, success=True, cost_usd=0.01)
    await usage_meter.finish_operation("refunded")
    assert [n for n, _ in calls] == [
        "muse_reserve_setup_call",
        "muse_begin_setup_operation",
        "muse_reserve_setup_provider",
        "muse_reserve_setup_provider",
        "muse_settle_setup_call",
        "muse_finish_operation",
    ]
    assert all(calls[i][1]["p_reservation_id"] == LEASE for i in (1, 2, 3))
    assert calls[2][1]["p_operation_id"] == calls[3][1]["p_operation_id"] == OPERATION
    assert calls[2][1]["p_call_id"] != calls[3][1]["p_call_id"]
    assert usage_meter.current_operation_id() is None


@pytest.mark.asyncio
async def test_rerun_clears_pending_free_lease_and_uses_paid_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = record_rpcs(monkeypatch)
    usage_meter.bind_setup_reservation(USER, LEASE)
    assert await research_run.reserve_setup_call(USER, "posts", {}, rerun=True) is None
    await usage_meter.authorize_operation(USER, "a" * 64, str(uuid4()))
    await _reserve_provider("text", "muse-spark-1.3", 10000)
    assert [n for n, _ in calls] == ["muse_begin_operation", "muse_reserve_provider"]
    assert all("p_reservation_id" not in p for _, p in calls)


@pytest.mark.asyncio
async def test_free_lease_cannot_authorize_another_account(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = record_rpcs(monkeypatch)
    usage_meter.bind_setup_reservation(USER, LEASE)
    with pytest.raises(usage_meter.UsageLimitError) as error:
        await usage_meter.authorize_operation(str(uuid4()), "a" * 64, str(uuid4()))
    assert error.value.status_code == 403
    assert calls == []
    assert usage_meter.current_operation_id() is None


@pytest.mark.asyncio
async def test_daily_pool_refusal_has_exact_copy_and_429(monkeypatch: pytest.MonkeyPatch) -> None:
    install_fake_client(
        monkeypatch,
        {"allowed": False, "status_code": 429, "code": "setup_daily_pool"},
    )
    with pytest.raises(research_run.ResearchRunError) as error:
        await research_run.reserve_setup_call(USER, "market", {})
    assert error.value.status_code == 429
    assert error.value.detail == (
        "Free setup research is busy today. Try again tomorrow, or fill in the details yourself."
    )
    assert usage_meter._setup_context.get() is None


@pytest.mark.asyncio
@pytest.mark.parametrize("reply", [RuntimeError("unavailable"), {"allowed": True}, None])
async def test_missing_or_malformed_setup_accounting_fails_closed(
    monkeypatch: pytest.MonkeyPatch, reply: Any
) -> None:
    install_fake_client(monkeypatch, reply)
    with pytest.raises(research_run.ResearchRunError) as error:
        await research_run.reserve_setup_call(USER, "market", {})
    assert error.value.status_code == 503
    assert usage_meter._setup_context.get() is None


@pytest.mark.asyncio
async def test_failed_operation_open_never_falls_back_to_paid_accounting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    usage_meter.bind_setup_reservation(USER, LEASE)
    calls = []

    async def fail(name: str, params: dict[str, Any]) -> dict[str, Any]:
        calls.append(name)
        raise usage_meter.UsageLimitError(503, "missing migration")

    monkeypatch.setattr(usage_meter, "_rpc", fail)
    with pytest.raises(usage_meter.UsageLimitError):
        await usage_meter.authorize_operation(USER, "a" * 64, str(uuid4()))
    with pytest.raises(usage_meter.UsageLimitError):
        await _reserve_provider("text", "muse-spark-1.3", 10000)
    assert calls == ["muse_begin_setup_operation"]
    assert usage_meter.current_operation_id() is None
    assert usage_meter._setup_context.get() is None


@pytest.mark.asyncio
async def test_local_no_accounts_keeps_document_budget_without_pool(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    research_run.get_settings().accounts_required = False
    research_run.get_settings().setup_daily_pool_usd = 0
    calls = record_rpcs(monkeypatch)
    reservation = await research_run.reserve_setup_call(USER, "market", {})
    assert reservation["local"] is True
    totals = await research_run.settle_setup_call(USER, reservation, success=True, cost_usd=0.01)
    assert totals == {"calls_used": 1, "cost_micros": 10000}
    assert calls == []


@pytest.mark.asyncio
async def test_failed_settlement_reports_billed_cost_without_charging_seller(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = record_rpcs(monkeypatch)
    reservation = await research_run.reserve_setup_call(USER, "posts", {})
    await research_run.settle_setup_call(USER, reservation, success=False, cost_usd=0.0)
    assert calls[-1][1]["p_cost_micros"] == 0
    assert calls[-1][1]["p_success"] is False

    reservation2 = await research_run.reserve_setup_call(USER, "posts", {})
    await research_run.settle_setup_call(USER, reservation2, success=False, cost_usd=0.09)
    assert calls[-1][1]["p_cost_micros"] == 90000
    assert calls[-1][1]["p_success"] is False
    assert usage_meter._setup_context.get() is None

    # Local no-accounts mode never penalizes the seller's personal totals on failure.
    local_totals = await research_run.settle_setup_call(
        USER,
        {"local": True, "calls_used": 0, "cost_micros": 0},
        success=False,
        cost_usd=0.09,
    )
    assert local_totals == {"calls_used": 0, "cost_micros": 0}


@pytest.mark.asyncio
async def test_free_and_paid_request_contexts_do_not_cross(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = record_rpcs(monkeypatch)

    async def request(free: bool) -> None:
        if free:
            await research_run.reserve_setup_call(USER, "market", {})
        await asyncio.sleep(0)
        await usage_meter.authorize_operation(USER, "a" * 64, str(uuid4()))
        await asyncio.sleep(0)
        await _reserve_provider("text", "muse-spark-1.3", 10000)
        await usage_meter.finish_operation("refunded" if free else "completed")

    await asyncio.gather(request(True), request(False))
    assert [n for n, _ in calls].count("muse_reserve_setup_provider") == 1
    assert [n for n, _ in calls].count("muse_reserve_provider") == 1
    assert usage_meter.current_operation_id() is None
    assert usage_meter._setup_context.get() is None


@pytest.mark.asyncio
async def test_rerun_read_accepts_sql_allow_envelope(monkeypatch: pytest.MonkeyPatch) -> None:
    install_fake_client(monkeypatch, {"allowed": True, "calls_used": 2, "cost_micros": 20000})
    totals = await research_run.read_setup_budget(USER, {})
    assert totals == {"allowed": True, "calls_used": 2, "cost_micros": 20000}
    assert usage_meter._setup_context.get() is None
