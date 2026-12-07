"""Remaining scan entry points use verified server identity before any fetch."""

from __future__ import annotations

import json
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from tests.test_account_scan_api import ACCOUNT_RPC, PUBLIC_RPC, A
from tests.test_account_scan_api import runtime as base_runtime


@pytest.fixture
def runtime(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    yield from base_runtime.__wrapped__(monkeypatch)


@pytest.mark.parametrize("token", ["a", "unverified", None])
@pytest.mark.parametrize("denied", [False, True])
def test_ingest_budget(runtime: dict[str, Any], token: str | None, denied: bool) -> None:
    if denied:
        runtime["reply"] = {"allowed": False, "status_code": 429}
    with TestClient(app) as client:
        if token:
            client.cookies.set("muse_access", token)
        result = client.post(
            "/api/v1/ingest-storefront",
            json={
                "business_name": "Owner",
                "website_url": "https://owner.test",
                "account_id": "forged",
                "email_verified": True,
            },
        )
    assert result.status_code == (429 if denied else 200), result.text
    name, params = runtime["rpc"][0]
    assert name == (ACCOUNT_RPC if token == "a" else PUBLIC_RPC)
    assert params.get("p_user_id") == (A if token == "a" else None)
    assert len(runtime["fetch"]) == (0 if denied else 1)


@pytest.mark.parametrize("denied", [False, True])
def test_youtube_budget(
    runtime: dict[str, Any], monkeypatch: pytest.MonkeyPatch, denied: bool
) -> None:
    from src.services import youtube_videos

    if denied:
        runtime["reply"] = {"allowed": False, "status_code": 429}
    fetch = AsyncMock(
        return_value=(
            200,
            json.dumps({"title": "Saved video", "author_name": "Owner"}).encode(),
            "https://www.youtube.com/oembed",
        )
    )
    robots = AsyncMock(return_value=SimpleNamespace(is_allowed=lambda url: True))
    monkeypatch.setattr(youtube_videos, "fetch_robots_policy", robots)
    monkeypatch.setattr(youtube_videos, "_fetch_bytes_guarded", fetch)
    monkeypatch.setattr(
        "src.api.seller_memory.save_workspace", AsyncMock(return_value={"version": 2})
    )
    with TestClient(app) as client:
        client.cookies.set("muse_access", "a")
        result = client.post(
            "/api/v1/seller-memory/sources/youtube",
            json={
                "urls": ["https://www.youtube.com/watch?v=AbCdEfGh123"],
                "expected_version": 1,
            },
        )
    assert result.status_code == (429 if denied else 200), result.text
    assert runtime["rpc"] == [(ACCOUNT_RPC, {"p_user_id": A, "p_count": 1})]
    assert fetch.await_count == robots.await_count == (0 if denied else 1)
