"""Offline retention, stale-save and cron authorization regressions."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.config import get_settings
from src.services import job_leases, youtube_channels, youtube_purge
from tests.test_youtube_channel import record


@pytest.fixture(autouse=True)
def clean_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("CRON_SECRET", "")
    monkeypatch.setattr(youtube_purge, "_warned", False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_retention_boundary_and_stale_save() -> None:
    fresh, expired = record(28), record(29)
    assert youtube_channels.current_channel(fresh) is not None
    assert youtube_channels.current_channel(expired) is None
    stale = {
        "preferences": {"content_sources": {"youtube_channel": expired, "youtube": ["link"]}},
        "draft": "keep",
    }
    existing = {"preferences": {"content_sources": {"youtube_channel_refresh": "marker"}}}
    saved = youtube_channels.preserve_channel(stale, existing)
    assert saved["draft"] == "keep"
    assert saved["preferences"]["content_sources"] == {
        "youtube": ["link"],
        "youtube_channel_refresh": "marker",
    }
    assert (
        "youtube_channel"
        not in youtube_channels.prune_workspace(stale)["preferences"]["content_sources"]
    )


def test_cron_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    run = AsyncMock(return_value={"deleted": 0})
    monkeypatch.setattr("src.api.youtube_purge.purge_expired", run)
    client = TestClient(app)
    assert client.get("/api/v1/youtube/purge").status_code == 404
    monkeypatch.setenv("CRON_SECRET", "fixture")
    get_settings.cache_clear()
    for headers in ({}, {"Authorization": "Bearer wrong"}, {"User-Agent": "vercel-cron/1.0"}):
        assert client.get("/api/v1/youtube/purge", headers=headers).status_code == 401
    run.assert_not_awaited()
    assert client.get(
        "/api/v1/youtube/purge", headers={"Authorization": "Bearer fixture"}
    ).json() == {"deleted": 0}
    run.assert_awaited_once()


@pytest.mark.asyncio
async def test_missing_rpc_logs_once_and_does_no_work(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(job_leases, "configured", lambda: True)
    caplog.set_level("INFO", logger="src.services.youtube_purge")
    rpc = AsyncMock(side_effect=job_leases.ClaimsMissing())
    monkeypatch.setattr(job_leases, "rpc", rpc)
    for _ in range(2):
        assert await youtube_purge.purge_expired() == {"deleted": 0}
    assert [call.args[0] for call in rpc.await_args_list] == ["muse_claim_job"] * 2
    assert len([r for r in caplog.records if r.name == "src.services.youtube_purge"]) == 1


@pytest.mark.asyncio
async def test_purge_cutoff_bounds_and_release(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(job_leases, "configured", lambda: True)
    rpc = AsyncMock(
        side_effect=[
            {"allowed": True, "claimed": True},
            {"allowed": True, "deleted": 500},
            {"allowed": True, "deleted": 2},
            {"allowed": True},
        ]
    )
    monkeypatch.setattr(job_leases, "rpc", rpc)
    assert await youtube_purge.purge_expired() == {"deleted": 502}
    calls = rpc.await_args_list
    assert [c.args[0] for c in calls] == [
        "muse_claim_job",
        "muse_purge_youtube_channels",
        "muse_purge_youtube_channels",
        "muse_release_job",
    ]
    cutoff = datetime.fromisoformat(calls[1].args[1]["p_cutoff"])
    assert abs((datetime.now(UTC) - cutoff - timedelta(days=29)).total_seconds()) < 5
    assert calls[1].args[1]["p_limit"] == 500
    assert calls[0].args[1]["p_run_id"] == calls[-1].args[1]["p_run_id"]


@pytest.mark.asyncio
async def test_existing_lease_prevents_purge(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(job_leases, "configured", lambda: True)
    rpc = AsyncMock(return_value={"allowed": True, "claimed": False})
    monkeypatch.setattr(job_leases, "rpc", rpc)
    assert await youtube_purge.purge_expired() == {"deleted": 0}
    rpc.assert_awaited_once()
