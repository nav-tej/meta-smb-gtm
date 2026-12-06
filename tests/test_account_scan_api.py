"""Real route/admission/auth wiring with offline Supabase and crawler boundaries."""

from __future__ import annotations

from collections.abc import Iterator
from copy import deepcopy
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.config import get_settings
from src.models.intel import SitemapEntry
from src.services import scan_guard
from src.services.accounts import AccountSession
from src.services.seller_profile import ProfileScanResult

A = "00000000-0000-4000-8000-000000000001"
B = "00000000-0000-4000-8000-000000000002"
ACCOUNT_RPC = "muse_reserve_account_scan"
PUBLIC_RPC = "muse_reserve_public_work"


@pytest.fixture
def runtime(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    settings = get_settings().model_copy(
        update={
            "hosted_environment": True,
            "abuse_controls_db_enabled": True,
            "scans_per_visitor_per_10_min": 0,
            "scan_cache_seconds": 0,
            "profile_summary_live": False,
            "watchlist_auto_check_enabled": False,
        }
    )
    monkeypatch.setattr("src.services.scan_guard.get_settings", lambda: settings)
    monkeypatch.setattr("src.services.usage_meter.get_settings", lambda: settings)
    state: dict[str, Any] = {"rpc": [], "fetch": [], "reply": {"allowed": True}}

    async def auth(path: str, *, access_token: str) -> dict[str, Any]:
        assert path == "user"
        return {
            "id": B if access_token == "b" else A,
            "email": "owner@example.test",
            "email_confirmed_at": None if access_token == "unverified" else "2026-12-03",
            "user_metadata": {"email_verified": True},
        }

    async def rpc(name: str, params: dict[str, Any]) -> Any:
        state["rpc"].append((name, params))
        if isinstance(state["reply"], Exception):
            raise state["reply"]
        return state["reply"]

    client = SimpleNamespace(auth=auth, rpc=rpc)
    monkeypatch.setattr("src.services.accounts.get_supabase_client", lambda: client)
    monkeypatch.setattr("src.clients.supabase.get_supabase_client", lambda: client)

    async def load(account: AccountSession) -> dict[str, Any]:
        return {
            "version": 1,
            "owner_id": account.user_id,
            "document": {
                "onboarding": {"business_name": "Owner"},
                "preferences": {
                    "competitor_entries": [
                        {"name": f"Rival {i}", "url": f"https://rival{i}.test", "selected": True}
                        for i in range(6)
                    ]
                },
            },
        }

    async def save(account: AccountSession, doc: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
        return {"version": 2, "owner_id": account.user_id, "document": deepcopy(doc)}

    async def collect(url: str, **kwargs: Any) -> tuple[list[SitemapEntry], list[str]]:
        state["fetch"].append(url)
        assert state["rpc"], "admission must precede I/O"
        return [SitemapEntry(loc=url + "/item", title="Item")], []

    async def profile(url: str, **kwargs: Any) -> ProfileScanResult:
        state["fetch"].append(url)
        assert state["rpc"], "profile extraction must admit before I/O"
        return ProfileScanResult(
            primary_url=url,
            business_name="Owner",
            creator_kind=None,
            business_type=None,
            pages_read=1,
        )

    monkeypatch.setattr("src.api.intel.load_workspace", load)
    monkeypatch.setattr("src.api.intel.save_workspace", save)
    monkeypatch.setattr("src.api.seller_memory.load_workspace", load)
    monkeypatch.setattr("src.api.intel.collect_entries", collect)
    monkeypatch.setattr("src.api.seller_memory.collect_entries", collect)
    monkeypatch.setattr("src.api.profile.scan_site_for_profile", profile)
    scan_guard.reset()
    yield state
    scan_guard.reset()


def post(route: str, token: str | None = "a", **extra: Any) -> Any:
    with TestClient(app) as client:
        if token:
            client.cookies.set("muse_access", token)
        return client.post(
            "/api/v1/" + route,
            json={"website_url": "https://owner.test", "persist": False, **extra},
        )


def test_six_competitor_api_check_never_reserves_public_units(runtime: dict[str, Any]) -> None:
    result = post("competitors/check")
    assert result.status_code == 200, result.text
    assert len(result.json()["competitors"]) == len(runtime["fetch"]) == 6
    assert runtime["rpc"] == [(ACCOUNT_RPC, {"p_user_id": A, "p_count": 6})]
    assert not scan_guard._visits


@pytest.mark.parametrize("route", ["profile/scan", "seller-memory/scan"])
@pytest.mark.parametrize("token", ["a", "unverified", None])
def test_scan_identity_comes_from_auth_server(
    runtime: dict[str, Any], route: str, token: str | None
) -> None:
    result = post(route, token, user_id=B, account_id=B, email_verified=True)
    assert result.status_code == 200, result.text
    name, params = runtime["rpc"][0]
    assert len(runtime["rpc"]) == len(runtime["fetch"]) == 1
    if token == "a":
        assert (name, params) == (ACCOUNT_RPC, {"p_user_id": A, "p_count": 1})
    else:
        assert name == PUBLIC_RPC
        assert params["p_kind"] == "scan" and params["p_count"] == 1
        assert "p_user_id" not in params


@pytest.mark.parametrize("route", ["profile/scan", "seller-memory/scan", "competitors/check"])
@pytest.mark.parametrize(
    "reply,status",
    [
        (RuntimeError("missing RPC"), 503),
        ({}, 503),
        ({"allowed": False, "status_code": 429, "retry_after": 321}, 429),
    ],
)
def test_account_denial_before_any_fetch(
    runtime: dict[str, Any], route: str, reply: Any, status: int
) -> None:
    runtime["reply"] = reply
    result = post(route)
    assert result.status_code == status, result.text
    assert runtime["fetch"] == []
    assert len(runtime["rpc"]) == 1 and runtime["rpc"][0][0] == ACCOUNT_RPC
    assert "Muse" not in result.json()["detail"]
    if status == 429:
        assert result.headers["Retry-After"] == "321"


def test_account_and_guest_requests_do_not_inherit_identity(runtime: dict[str, Any]) -> None:
    for token in ("a", "b", None, "unverified", "a"):
        assert post("seller-memory/scan", token).status_code == 200
    assert [name for name, _ in runtime["rpc"]] == [
        ACCOUNT_RPC,
        ACCOUNT_RPC,
        PUBLIC_RPC,
        PUBLIC_RPC,
        ACCOUNT_RPC,
    ]
    assert [params.get("p_user_id") for _, params in runtime["rpc"]] == [A, B, None, None, A]


def test_profile_does_not_claim_crawl_cache_credit(
    runtime: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(scan_guard, "fresh_count", lambda *_args: 0)
    result = post("profile/scan")
    assert result.status_code == 200
    assert runtime["rpc"] == [(ACCOUNT_RPC, {"p_user_id": A, "p_count": 1})]
    assert "X-Muse-Scan-Cache" not in result.headers
