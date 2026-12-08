"""Offline scanner-safe lifecycle landing and cron boundary contracts."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.config import get_settings
from src.services import lifecycle_email


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("LIFECYCLE_EMAIL_ENABLED", "true")
    monkeypatch.setenv("EMAIL_LINK_SECRET", "local-lifecycle-test-signing-secret")
    monkeypatch.setenv("CRON_SECRET", "local-lifecycle-cron-secret")
    get_settings.cache_clear()
    yield TestClient(app)
    get_settings.cache_clear()


def test_get_never_answers(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    save = AsyncMock()
    monkeypatch.setattr(lifecycle_email, "save_checkin", save)
    monkeypatch.setattr(lifecycle_email, "render_checkin", lambda token: "<p>Posted</p>")
    for _ in range(3):
        reply = client.get("/api/v1/checkin?t=fixture")
        assert reply.status_code == 200
        assert reply.headers["referrer-policy"] == "no-referrer"
        assert reply.headers["cache-control"] == "no-store"
    save.assert_not_awaited()
    assert (
        client.post("/api/v1/checkin", data={"t": "fixture", "why": "It fit my plan"}).status_code
        == 200
    )
    save.assert_awaited_once_with("fixture", "It fit my plan")


def test_bad_token_and_missing_secret_are_plain(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    reply = client.get("/api/v1/checkin?t=bad-token")
    assert reply.status_code == 400
    assert "This link is no longer valid" in reply.text
    assert "bad-token" not in reply.text
    monkeypatch.setenv("EMAIL_LINK_SECRET", "")
    get_settings.cache_clear()
    assert client.get("/api/v1/checkin?t=bad-token").status_code == 503


def test_off_and_cron_auth(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    job = AsyncMock()
    monkeypatch.setattr(lifecycle_email, "run_lifecycle", job)
    monkeypatch.setenv("LIFECYCLE_EMAIL_ENABLED", "false")
    get_settings.cache_clear()
    assert client.get("/api/v1/checkin?t=x").status_code == 404
    assert client.post("/api/v1/checkin", data={"t": "x"}).status_code == 404
    assert client.get("/api/v1/lifecycle/run").status_code == 401
    reply = client.get(
        "/api/v1/lifecycle/run", headers={"Authorization": "Bearer local-lifecycle-cron-secret"}
    )
    assert reply.status_code == 200 and reply.json() == {"skipped": "disabled"}
    job.assert_not_awaited()
    monkeypatch.setenv("CRON_SECRET", "")
    get_settings.cache_clear()
    assert client.get("/api/v1/lifecycle/run").status_code == 404


@pytest.mark.parametrize("body", [{"t": "x", "why": "x" * 301}, {"t": "x", "answer": "posted"}])
def test_bad_form_does_not_write(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, body: dict[str, Any]
) -> None:
    save = AsyncMock()
    monkeypatch.setattr(lifecycle_email, "save_checkin", save)
    assert client.post("/api/v1/checkin", data=body).status_code == 400
    save.assert_not_awaited()


def test_unsubscribe_get_is_read_only(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    unsubscribe = AsyncMock()
    monkeypatch.setattr(lifecycle_email, "unsubscribe", unsubscribe)
    monkeypatch.setattr(lifecycle_email, "render_unsubscribe", lambda token: "<p>Confirm</p>")
    assert client.get("/api/v1/lifecycle/unsubscribe?t=fixture").status_code == 200
    unsubscribe.assert_not_awaited()
    assert client.post("/api/v1/lifecycle/unsubscribe?t=fixture").status_code == 200
    unsubscribe.assert_awaited_once_with("fixture")
