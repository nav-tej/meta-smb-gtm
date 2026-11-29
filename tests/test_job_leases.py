"""Actual Python digest/monitor jobs backed by local PostgreSQL WASM; mail/crawls are fakes."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest
import respx
from fastapi.testclient import TestClient
from httpx import Response

from src.api import monitor as monitor_api
from src.api.main import app
from src.clients import email
from src.clients.supabase import SupabaseClient, SupabaseError, SupabaseRPCMissingError
from src.config import get_settings
from src.services import alerts, digest_email, job_leases

ROOT = Path(__file__).resolve().parents[1]


class LocalPG:
    def __init__(self, *, missing: bool = False) -> None:
        command = ["node", str(ROOT / "tests/job_leases_sql.mjs"), "--bridge"]
        if missing:
            command.append("--without-migration")
        self.process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.lock = threading.Lock()

    def call(self, action: str, **fields: Any) -> Any:
        assert self.process.stdin and self.process.stdout
        with self.lock:
            self.process.stdin.write(json.dumps({"action": action, **fields}) + "\n")
            self.process.stdin.flush()
            line = self.process.stdout.readline()
        assert line, "Local PGlite bridge exited unexpectedly"
        result = json.loads(line)
        if not result["ok"]:
            if result.get("code") == "42883":
                raise SupabaseRPCMissingError()
            raise AssertionError(result)
        return result["result"]

    async def rpc(self, name: str, params: dict[str, Any]) -> dict[str, Any]:
        return await asyncio.to_thread(self.call, "rpc", name=name, params=params)

    def close(self) -> None:
        assert self.process.stdin
        self.process.stdin.close()
        self.process.wait(timeout=15)
        assert self.process.returncode == 0


class MemoryStore(digest_email.SnapshotStore):
    def __init__(self) -> None:
        self.data: dict[str, Any] = {}

    async def get(self, key: str) -> dict[str, Any] | None:
        return self.data.get(key)

    async def put(self, key: str, value: dict[str, Any]) -> None:
        self.data[key] = value


def require_pglite() -> None:
    base = os.environ.get("BILLING_PGLITE_DIR", "")
    if not shutil.which("node") or not Path(base, "dist/index.js").is_file():
        pytest.skip("Set BILLING_PGLITE_DIR to local PGlite")


@pytest.fixture
def pg(monkeypatch: pytest.MonkeyPatch) -> Any:
    require_pglite()
    bridge = LocalPG()
    monkeypatch.setattr(job_leases, "get_supabase_client", lambda: bridge)
    yield bridge
    bridge.close()


@pytest.fixture
def ready(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CRON_SECRET", "fixture")
    monkeypatch.setenv("RESEND_API_KEY", "fixture")
    monkeypatch.setenv("EMAIL_TOKEN_SECRET", "fixture")
    monkeypatch.setenv("EMAIL_POSTAL_ADDRESS", "123 Fixture Lane, Example City, CA 00000")
    get_settings.cache_clear()
    monkeypatch.setattr(digest_email, "configured", lambda: True)
    monkeypatch.setattr(job_leases, "configured", lambda: True)
    monkeypatch.setattr(digest_email, "get_subscriber_runs", AsyncMock(return_value=3))
    monkeypatch.setattr(digest_email.monitor, "crawl_entries", AsyncMock(return_value=[]))
    monkeypatch.setattr(digest_email, "SnapshotStore", MemoryStore)


async def run(runs: int = 3) -> dict[str, int | str]:
    return await digest_email.run_weekly(
        store=MemoryStore(), runs_lookup=AsyncMock(return_value=runs)
    )


@pytest.mark.asyncio
async def test_concurrent_due_runs_send_each_subscriber_once(
    pg: LocalPG,
    ready: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # PGlite has one SQL session: verify the real planner's row-lock node as well as
    # overlapping Python send jobs, rather than claiming multi-session stress coverage.
    await asyncio.to_thread(pg.call, "lock_plan")
    await asyncio.to_thread(pg.call, "seed", email="first@example.invalid")
    await asyncio.to_thread(pg.call, "seed", email="second@example.invalid")
    recipients = []

    async def send(to: str, *args: Any, **kwargs: Any) -> bool:
        recipients.append(to)
        await asyncio.sleep(0.05)
        return True

    monkeypatch.setattr(email, "send", send)
    results = await asyncio.gather(run(), run())
    assert sorted(recipients) == ["first@example.invalid", "second@example.invalid"]
    assert sum(result["sent"] for result in results) == 2
    assert (await run())["sent"] == 0


@pytest.mark.asyncio
async def test_failed_send_retries_later_then_no_success_repeat_inside_six_days(
    pg: LocalPG,
    ready: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await asyncio.to_thread(pg.call, "seed")
    send = AsyncMock(side_effect=[False, True])
    monkeypatch.setattr(email, "send", send)
    assert (await run())["failed"] == 1
    assert (await run())["sent"] == 1
    assert send.await_count == 2
    first_key = send.await_args_list[0].kwargs["idempotency_key"]
    assert send.await_args_list[1].kwargs["idempotency_key"] == first_key
    assert (await run())["sent"] == 0
    await asyncio.to_thread(pg.call, "age_sent", age="5 days 23 hours")
    assert (await run())["sent"] == 0
    assert send.await_count == 2


@pytest.mark.asyncio
async def test_expired_claim_is_recovered_and_stale_owner_cannot_settle(
    pg: LocalPG,
    ready: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await asyncio.to_thread(pg.call, "seed")
    old = (await job_leases.claim_digest("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"))[0]
    await asyncio.to_thread(pg.call, "expire")
    send = AsyncMock(return_value=True)
    monkeypatch.setattr(email, "send", send)
    assert (await run())["sent"] == 1
    assert str(old.delivery_id) in send.await_args.kwargs["idempotency_key"]
    assert await job_leases.settle_digest(old, "sent") is False


@pytest.mark.asyncio
async def test_sent_but_unrecorded_retry_keeps_provider_delivery_key(
    pg: LocalPG,
    ready: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await asyncio.to_thread(pg.call, "seed")
    keys = []
    monkeypatch.setattr(
        email,
        "send",
        AsyncMock(side_effect=lambda *a, **kw: keys.append(kw["idempotency_key"]) or True),
    )
    settle = job_leases.settle_digest
    with monkeypatch.context() as patch:
        patch.setattr(
            job_leases, "settle_digest", AsyncMock(side_effect=job_leases.ClaimsUnavailable())
        )
        assert (await run())["sent"] == 1
    await asyncio.to_thread(pg.call, "expire")
    assert (await run())["sent"] == 1
    assert keys[0] == keys[1]
    assert job_leases.settle_digest is settle


@pytest.mark.parametrize(
    "setting", ["RESEND_API_KEY", "EMAIL_TOKEN_SECRET", "EMAIL_POSTAL_ADDRESS"]
)
def test_mail_off_never_calls_claim_rpc_and_returns_200(
    ready: None,
    monkeypatch: pytest.MonkeyPatch,
    setting: str,
) -> None:
    monkeypatch.setenv(setting, "")
    get_settings.cache_clear()
    forbidden = AsyncMock(side_effect=AssertionError("Mail off called new RPC"))
    monkeypatch.setattr(job_leases, "claim_digest", forbidden)
    monkeypatch.setattr(email, "send", forbidden)
    response = TestClient(app).get(
        "/api/v1/digest/send", headers={"Authorization": "Bearer fixture"}
    )
    assert response.status_code == 200 and response.json()["sent"] == 0
    forbidden.assert_not_awaited()


def test_missing_claim_rpc_returns_200_skipped_and_one_constant_alert(
    ready: None,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def missing(*args: Any, **kwargs: Any) -> Any:
        raise SupabaseRPCMissingError()

    monkeypatch.setattr(
        job_leases,
        "get_supabase_client",
        lambda: type("Client", (), {"rpc": staticmethod(missing)})(),
    )
    send = AsyncMock(side_effect=AssertionError("Missing claim must not send subscriber email"))
    alert = AsyncMock(return_value=True)
    monkeypatch.setattr(email, "send", send)
    monkeypatch.setattr(alerts, "alert", alert)
    response = TestClient(app, raise_server_exceptions=False).get(
        "/api/v1/digest/send",
        headers={"Authorization": "Bearer fixture"},
    )
    assert response.status_code == 200
    assert response.json()["sent"] == 0
    assert response.json()["skipped"] == "send_claims_unavailable"
    send.assert_not_awaited()
    alert.assert_awaited_once_with(
        "Weekly digest claims unavailable", "DIGEST_SEND_CLAIMS_UNAVAILABLE"
    )
    assert sum(record.message == "DIGEST_SEND_CLAIMS_UNAVAILABLE" for record in caplog.records) == 1


@pytest.mark.asyncio
async def test_monitor_overlap_uses_one_database_lease(
    pg: LocalPG,
    ready: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import httpx

    entered, release = asyncio.Event(), asyncio.Event()
    calls = 0

    async def crawl(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        entered.set()
        await release.wait()
        return {"run_id": "fixture", "checked_at": "2026-11-28", "trigger": "cron"}

    monkeypatch.setattr(monitor_api, "_run_or_cooldown", crawl)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        first = asyncio.create_task(
            client.get("/api/v1/monitor/run", headers={"Authorization": "Bearer fixture"})
        )
        await asyncio.wait_for(entered.wait(), timeout=10)
        second = await client.get(
            "/api/v1/monitor/run", headers={"Authorization": "Bearer fixture"}
        )
        assert second.status_code == 200 and second.json()["skipped"] == "already_running"
        release.set()
        assert (await first).status_code == 200
    assert calls == 1


@pytest.mark.parametrize("missing", [True, False])
def test_monitor_missing_rpc_falls_back_but_store_outage_does_not_crawl(
    ready: None,
    monkeypatch: pytest.MonkeyPatch,
    missing: bool,
) -> None:
    exception = job_leases.ClaimsMissing() if missing else job_leases.ClaimsUnavailable()
    monkeypatch.setattr(job_leases, "claim_monitor", AsyncMock(side_effect=exception))
    crawl = AsyncMock(
        return_value={"run_id": "fixture", "checked_at": "2026-11-28", "trigger": "cron"}
    )
    monkeypatch.setattr(monitor_api, "_run_or_cooldown", crawl)
    response = TestClient(app).get(
        "/api/v1/monitor/run", headers={"Authorization": "Bearer fixture"}
    )
    assert response.status_code == 200
    assert crawl.await_count == int(missing)


@respx.mock
@pytest.mark.asyncio
async def test_missing_rpc_signal_is_typed_and_does_not_leak_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SUPABASE_URL", "https://database.invalid")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "fixture")
    get_settings.cache_clear()
    respx.post("https://database.invalid/rest/v1/rpc/muse_digest_claim").mock(
        return_value=Response(
            404, json={"code": "PGRST202", "message": "fixture private provider text"}
        ),
    )
    with pytest.raises(SupabaseRPCMissingError) as error:
        await SupabaseClient().rpc("muse_digest_claim", {})
    assert "private provider" not in str(error.value)
    respx.post("https://database.invalid/rest/v1/rpc/muse_claim_job").mock(
        return_value=Response(503)
    )
    with pytest.raises(SupabaseError) as outage:
        await SupabaseClient().rpc("muse_claim_job", {})
    assert not isinstance(outage.value, SupabaseRPCMissingError)


def test_job_lease_sql_roles_lifecycle_and_rollback() -> None:
    require_pglite()
    result = subprocess.run(
        ["node", str(ROOT / "tests/job_leases_sql.mjs")],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr[-3000:]
    assert "7 job lease SQL checks passed" in result.stdout


@pytest.mark.asyncio
async def test_pause_notices_share_claims_and_six_day_delivery_spacing(
    pg: LocalPG,
    ready: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await asyncio.to_thread(pg.call, "seed")
    send = AsyncMock(return_value=True)
    monkeypatch.setattr(email, "send", send)
    summaries = await asyncio.gather(run(0), run(0))
    assert sum(result["paused"] for result in summaries) == 1
    assert send.await_count == 1
    assert (await run(3))["sent"] == 0
    await asyncio.to_thread(pg.call, "age_sent", age="7 days")
    assert (await run(0))["paused"] == 0
    assert send.await_count == 1
    assert (await run(3))["sent"] == 1
    assert send.await_count == 2


def test_monitor_without_database_configuration_retains_local_behavior(
    ready: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(job_leases, "configured", lambda: False)
    forbidden = AsyncMock(side_effect=AssertionError("Unconfigured DB must not be called"))
    monkeypatch.setattr(job_leases, "rpc", forbidden)
    crawl = AsyncMock(
        return_value={"run_id": "fixture", "checked_at": "2026-11-28", "trigger": "cron"}
    )
    monkeypatch.setattr(monitor_api, "_run_or_cooldown", crawl)
    response = TestClient(app).get(
        "/api/v1/monitor/run", headers={"Authorization": "Bearer fixture"}
    )
    assert response.status_code == 200
    crawl.assert_awaited_once()
    forbidden.assert_not_awaited()


@pytest.mark.asyncio
async def test_stale_pause_snapshot_cannot_override_new_sql_delivery_state(
    pg: LocalPG,
    ready: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class StalePauseStore(MemoryStore):
        async def get(self, key: str) -> dict[str, Any] | None:
            return {"paused": True} if key.startswith("pause_") else await super().get(key)

        async def put(self, key: str, value: dict[str, Any]) -> None:
            if key.startswith("pause_"):
                raise SupabaseError(503, "fixture snapshot unavailable")
            await super().put(key, value)

    await asyncio.to_thread(pg.call, "seed")
    send = AsyncMock(return_value=True)
    monkeypatch.setattr(email, "send", send)
    store = StalePauseStore()
    first = await digest_email.run_weekly(store=store, runs_lookup=AsyncMock(return_value=3))
    assert first["sent"] == 1
    await asyncio.to_thread(pg.call, "age_sent", age="7 days")
    second = await digest_email.run_weekly(store=store, runs_lookup=AsyncMock(return_value=0))
    assert second["paused"] == 1
    assert send.await_count == 2
