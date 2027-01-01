"""Tests for immediate deletion of stored watchlist checks when a site leaves the watchlist."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from copy import deepcopy
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import HTTPException, Request, Response
from fastapi.testclient import TestClient

from src.api import accounts as accounts_api
from src.api import intel as intel_api
from src.api import onboarding as onboarding_api
from src.api import preferences as preferences_api
from src.api import seller_memory as seller_memory_api
from src.api.main import app
from src.clients.supabase import SupabaseError, SupabaseRPCMissingError
from src.config import get_settings
from src.models.intel import SitemapEntry
from src.services import scan_guard, watchlist_store
from src.services.accounts import AccountSession

USER_ID = "11111111-1111-4111-8111-111111111111"
ALPHA = "https://alpha.example"
BETA = "https://beta.example"
GAMMA = "https://gamma.example"


def test_watchlist_forget_sql_on_local_postgres() -> None:
    pglite = os.environ.get("BILLING_PGLITE_DIR", "")
    node = shutil.which("node")
    if not node or not pglite or not Path(pglite, "dist/index.js").is_file():
        pytest.skip("Set BILLING_PGLITE_DIR to a local @electric-sql/pglite install to run")
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [node, str(root / "tests/watchlist_forget_sql.mjs")],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr[-3000:]
    assert "watchlist forget SQL checks passed" in result.stdout


class _FakeSupabaseRPC:
    def __init__(
        self,
        *,
        events: list[tuple[str, Any]] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.events = events if events is not None else []
        self.error = error
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def rpc(self, name: str, params: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((name, deepcopy(params)))
        self.events.append((name, deepcopy(params)))
        if self.error is not None:
            raise self.error
        if name == "muse_watchlist_forget":
            urls = params.get("p_site_urls") or []
            return {"deleted": len(urls)}
        return {}


@pytest.fixture(autouse=True)
def _block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    scan_guard.reset()

    def no_network(*args: Any, **kwargs: Any) -> None:
        pytest.fail("Watchlist forget test attempted real outbound HTTP")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", no_network)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", no_network)


def _account() -> AccountSession:
    return AccountSession(
        user_id=USER_ID,
        email="owner@northstar.test",
        email_verified=True,
        access_token="offline-token",
        session_id=None,
    )


def _base_doc() -> dict[str, Any]:
    return {
        "onboarding": {
            "business_name": "Northstar Studio",
            "business_type": "services",
            "completed_at": "2026-12-01T10:00:00Z",
            "competitors": [
                {"name": "Alpha Co", "url": f"{ALPHA}/", "selected": True},
                {"name": "Beta Co", "url": BETA, "selected": True},
            ],
        },
        "preferences": {
            "goal": "More leads",
            "competitor_entries": [
                {
                    "name": "Alpha Co",
                    "url": f"{ALPHA}/",
                    "role": "similar_audience",
                    "rationale": "Same buyers",
                    "selected": True,
                },
                {
                    "name": "Beta Co",
                    "url": BETA,
                    "role": "price_reference",
                    "rationale": "Similar pricing",
                    "selected": True,
                },
            ],
        },
    }


@pytest.mark.asyncio
async def test_forget_sites_normalizes_truncates_dedupes_batches_and_skips_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_sb = _FakeSupabaseRPC()
    monkeypatch.setattr(watchlist_store, "get_supabase_client", lambda: fake_sb)

    # Empty list, whitespace, too-short URLs, or empty user_id make no RPC call.
    assert await watchlist_store.forget_sites(USER_ID, []) == {"deleted": 0}
    assert await watchlist_store.forget_sites(USER_ID, ["", "   ", "http://"]) == {"deleted": 0}
    assert await watchlist_store.forget_sites("", [ALPHA]) == {"deleted": 0}
    assert fake_sb.calls == []

    # Normalizes with normalize_competitor_url and [:300] cut, drops empties and duplicates.
    long_url = "https://Long.Example/" + ("a" * 350)
    expected_long = watchlist_store.normalize_site_url(long_url)
    assert len(expected_long) == 300
    res = await watchlist_store.forget_sites(
        USER_ID,
        [
            "",
            "HTTPS://Alpha.Example/",
            "https://alpha.example",
            "beta.example/",
            long_url,
            long_url + "/extra-after-300",
        ],
    )
    assert res == {"deleted": 3}
    assert fake_sb.calls == [
        (
            "muse_watchlist_forget",
            {"p_user_id": USER_ID, "p_site_urls": [ALPHA, BETA, expected_long]},
        )
    ]

    # Over 50 distinct URLs batches into <= 50-item RPC calls.
    fake_sb.calls.clear()
    many = [f"https://site-{i}.example" for i in range(55)]
    batched = await watchlist_store.forget_sites(USER_ID, many)
    assert batched == {"deleted": 55}
    assert [len(call[1]["p_site_urls"]) for call in fake_sb.calls] == [50, 5]


def test_dropped_watchlist_urls_checks_both_lists_and_selection() -> None:
    before = _base_doc()

    # Removed from both lists -> dropped.
    after_both = deepcopy(before)
    after_both["onboarding"]["competitors"] = [after_both["onboarding"]["competitors"][1]]
    after_both["preferences"]["competitor_entries"] = [
        after_both["preferences"]["competitor_entries"][1]
    ]
    assert watchlist_store.dropped_watchlist_urls(before, after_both) == [ALPHA]

    # Removed from preferences only, still listed in onboarding -> kept.
    after_pref_only = deepcopy(before)
    after_pref_only["preferences"]["competitor_entries"] = [
        after_pref_only["preferences"]["competitor_entries"][1]
    ]
    assert watchlist_store.dropped_watchlist_urls(before, after_pref_only) == []

    # Removed from onboarding only, still listed in preferences -> kept.
    after_onb_only = deepcopy(before)
    after_onb_only["onboarding"]["competitors"] = [after_onb_only["onboarding"]["competitors"][1]]
    assert watchlist_store.dropped_watchlist_urls(before, after_onb_only) == []

    # Unselected in both lists -> dropped.
    after_unselected = deepcopy(before)
    after_unselected["onboarding"]["competitors"][0]["selected"] = False
    after_unselected["preferences"]["competitor_entries"][0]["selected"] = False
    assert watchlist_store.dropped_watchlist_urls(before, after_unselected) == [ALPHA]

    # Unrelated save with an already-unselected site makes no drop.
    assert watchlist_store.dropped_watchlist_urls(after_unselected, after_unselected) == []


def _patch_workspace_route(
    monkeypatch: pytest.MonkeyPatch,
    module: Any,
    doc: dict[str, Any],
    *,
    events: list[tuple[str, Any]],
    conflicts: int = 0,
    save_error: HTTPException | None = None,
) -> dict[str, Any]:
    state: dict[str, Any] = {
        "doc": deepcopy(doc),
        "version": 3,
        "conflicts": conflicts,
        "save_error": save_error,
        "saves": [],
    }
    acct = _account()

    async def fake_resolve(
        request: Request, response: Response | None = None, require_verified: bool = False
    ) -> AccountSession:
        return acct

    async def fake_load(_account_arg: AccountSession) -> dict[str, Any]:
        return {
            "document": deepcopy(state["doc"]),
            "version": state["version"],
            "owner_id": acct.user_id,
        }

    async def fake_save(
        _account_arg: AccountSession,
        next_doc: dict[str, Any],
        expected_version: int | None = None,
        expected_owner: str | None = None,
    ) -> dict[str, Any]:
        state["saves"].append(expected_version)
        events.append(("save_workspace", expected_version))
        if state["save_error"] is not None:
            raise state["save_error"]
        if state["conflicts"] > 0:
            state["conflicts"] -= 1
            state["version"] += 1
            raise HTTPException(409, "Your workspace changed. Reload before saving.")
        state["doc"] = deepcopy(next_doc)
        state["version"] += 1
        return {
            "document": deepcopy(state["doc"]),
            "version": state["version"],
            "owner_id": acct.user_id,
        }

    monkeypatch.setattr(module, "resolve_account", fake_resolve)
    monkeypatch.setattr(module, "load_workspace", fake_load)
    monkeypatch.setattr(module, "save_workspace", fake_save)
    return state


def test_remove_route_calls_forget_once_after_save_and_after_conflict_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[tuple[str, Any]] = []
    fake_sb = _FakeSupabaseRPC(events=events)
    monkeypatch.setattr(watchlist_store, "get_supabase_client", lambda: fake_sb)
    state = _patch_workspace_route(monkeypatch, intel_api, _base_doc(), events=events, conflicts=1)

    client = TestClient(app)
    resp = client.post(
        "/api/v1/competitors/saved/remove",
        json={"urls": ["HTTPS://Alpha.Example/"]},
        headers={"X-Muse-Owner": USER_ID},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body.keys()) == {"removed", "version", "onboarding"}
    assert body["removed"] == ["Alpha Co"]
    assert body["version"] == 5
    # First save hit 409, second save succeeded, then forget ran ONCE after the save.
    assert [e[0] for e in events] == ["save_workspace", "save_workspace", "muse_watchlist_forget"]
    assert fake_sb.calls == [
        ("muse_watchlist_forget", {"p_user_id": USER_ID, "p_site_urls": [ALPHA]})
    ]
    assert state["saves"] == [3, 4]


def test_remove_route_no_rpc_when_nothing_removed_save_fails_or_site_still_in_other_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = TestClient(app)

    # 1. Nothing removed -> no save, no RPC.
    events: list[tuple[str, Any]] = []
    fake_sb = _FakeSupabaseRPC(events=events)
    monkeypatch.setattr(watchlist_store, "get_supabase_client", lambda: fake_sb)
    _patch_workspace_route(monkeypatch, intel_api, _base_doc(), events=events)
    nothing = client.post(
        "/api/v1/competitors/saved/remove",
        json={"urls": [GAMMA]},
        headers={"X-Muse-Owner": USER_ID},
    )
    assert nothing.status_code == 200 and nothing.json()["removed"] == []
    assert events == [] and fake_sb.calls == []

    # 2. Save fails 409 twice -> 409, no RPC.
    events.clear()
    fake_sb.calls.clear()
    _patch_workspace_route(monkeypatch, intel_api, _base_doc(), events=events, conflicts=2)
    conflict2 = client.post(
        "/api/v1/competitors/saved/remove",
        json={"urls": [ALPHA]},
        headers={"X-Muse-Owner": USER_ID},
    )
    assert conflict2.status_code == 409
    assert fake_sb.calls == []

    # 3. Save fails 503 -> 503, no RPC.
    events.clear()
    fake_sb.calls.clear()
    _patch_workspace_route(
        monkeypatch,
        intel_api,
        _base_doc(),
        events=events,
        save_error=HTTPException(503, "Workspace saving is unavailable."),
    )
    err503 = client.post(
        "/api/v1/competitors/saved/remove",
        json={"urls": [ALPHA]},
        headers={"X-Muse-Owner": USER_ID},
    )
    assert err503.status_code == 503
    assert fake_sb.calls == []

    # 4. Removed from preferences.competitor_entries, but still listed in onboarding.competitors
    # (legacy bare-string entry left intact by remove_saved_competitors) -> no RPC.
    events.clear()
    fake_sb.calls.clear()
    mixed_doc = _base_doc()
    mixed_doc["onboarding"]["competitors"] = [ALPHA, {"name": "Beta Co", "url": BETA}]
    _patch_workspace_route(monkeypatch, intel_api, mixed_doc, events=events)
    still_listed = client.post(
        "/api/v1/competitors/saved/remove",
        json={"urls": [ALPHA]},
        headers={"X-Muse-Owner": USER_ID},
    )
    assert still_listed.status_code == 200
    assert still_listed.json()["removed"] == ["Alpha Co"]
    assert fake_sb.calls == []


@pytest.mark.parametrize(
    "rpc_error",
    [SupabaseRPCMissingError(), SupabaseError(503, "Database unavailable")],
)
def test_remove_route_succeeds_when_rpc_fails_or_missing_and_logs_without_secrets(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    rpc_error: Exception,
) -> None:
    events: list[tuple[str, Any]] = []
    fake_sb = _FakeSupabaseRPC(events=events, error=rpc_error)
    monkeypatch.setattr(watchlist_store, "get_supabase_client", lambda: fake_sb)
    _patch_workspace_route(monkeypatch, intel_api, _base_doc(), events=events)

    client = TestClient(app)
    with caplog.at_level(logging.WARNING, logger="src.services.watchlist_store"):
        resp = client.post(
            "/api/v1/competitors/saved/remove",
            json={"urls": [ALPHA]},
            headers={"X-Muse-Owner": USER_ID},
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["removed"] == ["Alpha Co"]
    assert body["version"] == 4
    assert [c["url"] for c in body["onboarding"]["competitors"]] == [BETA]

    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    msg = warnings[0].getMessage()
    assert ALPHA not in msg and "alpha.example" not in msg and USER_ID not in msg


def test_put_competitors_saved_skips_rpc_on_normal_add_and_forgets_dropped_legacy_string(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = TestClient(app)

    # Normal add keeps all existing dict entries -> no forget RPC call.
    events: list[tuple[str, Any]] = []
    fake_sb = _FakeSupabaseRPC(events=events)
    monkeypatch.setattr(watchlist_store, "get_supabase_client", lambda: fake_sb)
    _patch_workspace_route(monkeypatch, intel_api, _base_doc(), events=events)
    added = client.put(
        "/api/v1/competitors/saved",
        json={"competitor_url": GAMMA, "name": "Gamma Co"},
        headers={"X-Muse-Owner": USER_ID},
    )
    assert added.status_code == 200, added.text
    assert fake_sb.calls == []

    # Legacy string entry in onboarding.competitors dropped by merge_saved_competitor -> forgotten.
    events.clear()
    fake_sb.calls.clear()
    legacy_doc = {
        "onboarding": {"business_name": "Northstar", "competitors": [ALPHA]},
        "preferences": {},
    }
    _patch_workspace_route(monkeypatch, intel_api, legacy_doc, events=events)
    dropped = client.put(
        "/api/v1/competitors/saved",
        json={"competitor_url": GAMMA, "name": "Gamma Co"},
        headers={"X-Muse-Owner": USER_ID},
    )
    assert dropped.status_code == 200, dropped.text
    assert [e[0] for e in events] == ["save_workspace", "muse_watchlist_forget"]
    assert fake_sb.calls == [
        ("muse_watchlist_forget", {"p_user_id": USER_ID, "p_site_urls": [ALPHA]})
    ]


def test_put_workspace_forgets_dropped_sites_and_respects_other_list_and_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = TestClient(app)
    headers = {"Origin": "http://localhost:8000", "X-Muse-Owner": USER_ID}

    # 1. Dropped from both lists -> forget after save.
    events: list[tuple[str, Any]] = []
    fake_sb = _FakeSupabaseRPC(events=events)
    monkeypatch.setattr(watchlist_store, "get_supabase_client", lambda: fake_sb)
    _patch_workspace_route(monkeypatch, accounts_api, _base_doc(), events=events)

    next_doc = _base_doc()
    next_doc["onboarding"]["competitors"] = [next_doc["onboarding"]["competitors"][1]]
    next_doc["preferences"]["competitor_entries"] = [
        next_doc["preferences"]["competitor_entries"][1]
    ]
    res = client.put(
        "/api/v1/account/workspace",
        json={"document": next_doc, "expected_version": 3, "expected_owner": USER_ID},
        headers=headers,
    )
    assert res.status_code == 200, res.text
    assert [e[0] for e in events] == ["save_workspace", "muse_watchlist_forget"]
    assert fake_sb.calls == [
        ("muse_watchlist_forget", {"p_user_id": USER_ID, "p_site_urls": [ALPHA]})
    ]

    # 2. Dropped from preferences only while still in onboarding -> no forget call.
    events.clear()
    fake_sb.calls.clear()
    _patch_workspace_route(monkeypatch, accounts_api, _base_doc(), events=events)
    pref_only = _base_doc()
    pref_only["preferences"]["competitor_entries"] = [
        pref_only["preferences"]["competitor_entries"][1]
    ]
    res_pref = client.put(
        "/api/v1/account/workspace",
        json={"document": pref_only, "expected_version": 3, "expected_owner": USER_ID},
        headers=headers,
    )
    assert res_pref.status_code == 200
    assert fake_sb.calls == []

    # 3. Dropped from onboarding only while still in preferences -> no forget call.
    events.clear()
    fake_sb.calls.clear()
    _patch_workspace_route(monkeypatch, accounts_api, _base_doc(), events=events)
    onb_only = _base_doc()
    onb_only["onboarding"]["competitors"] = [onb_only["onboarding"]["competitors"][1]]
    res_onb = client.put(
        "/api/v1/account/workspace",
        json={"document": onb_only, "expected_version": 3, "expected_owner": USER_ID},
        headers=headers,
    )
    assert res_onb.status_code == 200
    assert fake_sb.calls == []

    # 4. Save fails (409) -> no forget call.
    events.clear()
    fake_sb.calls.clear()
    _patch_workspace_route(monkeypatch, accounts_api, _base_doc(), events=events, conflicts=1)
    res_fail = client.put(
        "/api/v1/account/workspace",
        json={"document": next_doc, "expected_version": 3, "expected_owner": USER_ID},
        headers=headers,
    )
    assert res_fail.status_code == 409
    assert fake_sb.calls == []


def test_put_seller_memory_forgets_dropped_and_unselected_sites(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = TestClient(app)
    events: list[tuple[str, Any]] = []
    fake_sb = _FakeSupabaseRPC(events=events)
    monkeypatch.setattr(watchlist_store, "get_supabase_client", lambda: fake_sb)
    _patch_workspace_route(monkeypatch, seller_memory_api, _base_doc(), events=events)

    # 1. Editing only a note keeps both sites -> no forget call.
    note_only = client.put(
        "/api/v1/seller-memory",
        json={
            "expected_version": 3,
            "expected_owner": USER_ID,
            "competitor_entries": [
                {"name": "Alpha Co", "url": ALPHA, "rationale": "Updated note", "selected": True},
                {"name": "Beta Co", "url": BETA, "rationale": "Same", "selected": True},
            ],
        },
        headers={"X-Muse-Owner": USER_ID},
    )
    assert note_only.status_code == 200
    assert fake_sb.calls == []

    # 2. Dropping Alpha forgets Alpha after save.
    events.clear()
    dropped = client.put(
        "/api/v1/seller-memory",
        json={
            "expected_version": 4,
            "expected_owner": USER_ID,
            "competitor_entries": [{"name": "Beta Co", "url": BETA, "selected": True}],
        },
        headers={"X-Muse-Owner": USER_ID},
    )
    assert dropped.status_code == 200, dropped.text
    assert [e[0] for e in events] == ["save_workspace", "muse_watchlist_forget"]
    assert fake_sb.calls == [
        ("muse_watchlist_forget", {"p_user_id": USER_ID, "p_site_urls": [ALPHA]})
    ]

    # 3. Unselecting Beta forgets Beta after save.
    events.clear()
    fake_sb.calls.clear()
    unselected = client.put(
        "/api/v1/seller-memory",
        json={
            "expected_version": 5,
            "expected_owner": USER_ID,
            "competitor_entries": [{"name": "Beta Co", "url": BETA, "selected": False}],
        },
        headers={"X-Muse-Owner": USER_ID},
    )
    assert unselected.status_code == 200, unselected.text
    assert [e[0] for e in events] == ["save_workspace", "muse_watchlist_forget"]
    assert fake_sb.calls == [
        ("muse_watchlist_forget", {"p_user_id": USER_ID, "p_site_urls": [BETA]})
    ]


def test_post_onboarding_build_edit_forgets_dropped_sites_and_keeps_still_listed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = TestClient(app)

    async def fake_snapshot(_acct: AccountSession) -> dict[str, Any]:
        return {"usage": {"remaining": 3}}

    monkeypatch.setattr(onboarding_api, "snapshot", fake_snapshot)

    # 1. Edit setup dropping Alpha from both lists -> forgets Alpha after save.
    events: list[tuple[str, Any]] = []
    fake_sb = _FakeSupabaseRPC(events=events)
    monkeypatch.setattr(watchlist_store, "get_supabase_client", lambda: fake_sb)
    _patch_workspace_route(monkeypatch, onboarding_api, _base_doc(), events=events)

    edited = client.post(
        "/api/v1/onboarding/build",
        json={
            "business_name": "Northstar Studio",
            "competitors": [{"name": "Beta Co", "url": BETA, "selected": True}],
            "edit": True,
        },
        headers={"X-Muse-Owner": USER_ID},
    )
    assert edited.status_code == 200, edited.text
    assert [e[0] for e in events] == ["save_workspace", "muse_watchlist_forget"]
    assert fake_sb.calls == [
        ("muse_watchlist_forget", {"p_user_id": USER_ID, "p_site_urls": [ALPHA]})
    ]

    # 2. Edit setup with empty competitors leaves preferences.competitor_entries intact -> kept.
    events.clear()
    fake_sb.calls.clear()
    _patch_workspace_route(monkeypatch, onboarding_api, _base_doc(), events=events)
    empty_edit = client.post(
        "/api/v1/onboarding/build",
        json={"business_name": "Northstar Studio", "competitors": [], "edit": True},
        headers={"X-Muse-Owner": USER_ID},
    )
    assert empty_edit.status_code == 200
    assert fake_sb.calls == []


def test_put_preferences_forgets_site_only_when_not_still_in_onboarding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = TestClient(app)

    # 1. Site still in onboarding.competitors -> no forget call.
    events: list[tuple[str, Any]] = []
    fake_sb = _FakeSupabaseRPC(events=events)
    monkeypatch.setattr(watchlist_store, "get_supabase_client", lambda: fake_sb)
    _patch_workspace_route(monkeypatch, preferences_api, _base_doc(), events=events)
    still_in_onb = client.put(
        "/api/v1/preferences",
        json={"goal": "More leads", "competitor_entries": []},
        headers={"X-Muse-Owner": USER_ID},
    )
    assert still_in_onb.status_code == 200
    assert fake_sb.calls == []

    # 2. Site only in preferences.competitor_entries -> forgets Alpha after save.
    events.clear()
    fake_sb.calls.clear()
    pref_only_doc = {
        "onboarding": {"business_name": "Northstar", "competitors": []},
        "preferences": {
            "competitor_entries": [{"name": "Alpha Co", "url": ALPHA, "selected": True}]
        },
    }
    _patch_workspace_route(monkeypatch, preferences_api, pref_only_doc, events=events)
    dropped = client.put(
        "/api/v1/preferences",
        json={"goal": "More leads", "competitor_entries": []},
        headers={"X-Muse-Owner": USER_ID},
    )
    assert dropped.status_code == 200
    assert [e[0] for e in events] == ["save_workspace", "muse_watchlist_forget"]
    assert fake_sb.calls == [
        ("muse_watchlist_forget", {"p_user_id": USER_ID, "p_site_urls": [ALPHA]})
    ]


def test_late_manual_check_does_not_bring_back_removed_site(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WATCHLIST_AUTO_CHECK_ENABLED", "true")
    monkeypatch.setenv("SCANS_PER_VISITOR_PER_10_MIN", "0")
    get_settings.cache_clear()

    acct = _account()
    state: dict[str, Any] = {
        "doc": _base_doc(),
        "version": 4,
        "load_calls": 0,
        "saved_checks": [],
        "table_checks": {
            ALPHA: {"url": ALPHA, "status": "first_check", "checked_at": "2026-12-20T10:00:00Z"},
            BETA: {"url": BETA, "status": "first_check", "checked_at": "2026-12-20T10:00:00Z"},
        },
    }

    async def fake_resolve(
        request: Request, response: Response | None = None, require_verified: bool = False
    ) -> AccountSession:
        return acct

    async def fake_load(_account_arg: AccountSession) -> dict[str, Any]:
        state["load_calls"] += 1
        return {
            "document": deepcopy(state["doc"]),
            "version": state["version"],
            "owner_id": acct.user_id,
        }

    async def fake_get_checks(
        user_id: str, *, with_snapshots: bool = False, raise_on_error: bool = False
    ) -> dict[str, Any]:
        return {
            "enabled": True,
            "checks": deepcopy(state["table_checks"]),
            "schedule": {
                "paused": False,
                "next_check_at": "2027-01-08T13:00:00Z",
                "last_auto_check_at": None,
            },
        }

    async def fake_collect(url: str, max_urls: int = 30) -> tuple[list[SitemapEntry], list[str]]:
        # Mid-crawl: seller removes Beta in another tab and its DB row is forgotten.
        if "beta.example" in url:
            state["doc"]["onboarding"]["competitors"] = [
                {"name": "Alpha Co", "url": ALPHA, "selected": True}
            ]
            state["doc"]["preferences"]["competitor_entries"] = [
                {"name": "Alpha Co", "url": ALPHA, "selected": True}
            ]
            state["version"] = 5
            state["table_checks"].pop(BETA, None)
        return ([SitemapEntry(loc=f"{url}/page", title="Home")], [f"{url}/sitemap.xml"])

    async def fake_save_checks(
        user_id: str,
        *,
        source: str,
        checks: list[dict[str, Any]],
        keep_urls: list[str],
    ) -> dict[str, Any]:
        state["saved_checks"].append({"checks": deepcopy(checks), "keep_urls": list(keep_urls)})
        keep_set = set(keep_urls)
        for row in checks:
            state["table_checks"][row["site_url"]] = row
        state["table_checks"] = {k: v for k, v in state["table_checks"].items() if k in keep_set}
        return {
            "paused": False,
            "next_check_at": "2027-01-08T13:00:00Z",
            "last_auto_check_at": None,
        }

    monkeypatch.setattr(intel_api, "resolve_account", fake_resolve)
    monkeypatch.setattr(intel_api, "load_workspace", fake_load)
    monkeypatch.setattr(intel_api, "collect_entries", fake_collect)
    monkeypatch.setattr(watchlist_store, "get_checks", fake_get_checks)
    monkeypatch.setattr(watchlist_store, "save_checks", fake_save_checks)

    client = TestClient(app)
    resp = client.post("/api/v1/competitors/check", json={"expected_version": 4})
    assert resp.status_code == 200, resp.text
    body = resp.json()

    # Re-read workspace once before save (2 total reads); Beta did not come back.
    assert state["load_calls"] == 2
    assert len(state["saved_checks"]) == 1
    assert [r["site_url"] for r in state["saved_checks"][0]["checks"]] == [ALPHA]
    assert state["saved_checks"][0]["keep_urls"] == [ALPHA]
    assert list(state["table_checks"].keys()) == [ALPHA]
    assert [c["url"] for c in body["competitors"]] == [ALPHA]
    assert list(body["competitor_checks"].keys()) == [ALPHA]

    # If the post-crawl re-read fails, return 503 and save nothing.
    fail_calls = 0

    async def failing_second_load(_account_arg: AccountSession) -> dict[str, Any]:
        nonlocal fail_calls
        fail_calls += 1
        if fail_calls == 2:
            raise SupabaseError(503, "Transient read failure")
        return {
            "document": _base_doc(),
            "version": 5,
            "owner_id": acct.user_id,
        }

    state["saved_checks"].clear()
    monkeypatch.setattr(intel_api, "load_workspace", failing_second_load)
    resp_err = client.post("/api/v1/competitors/check", json={"expected_version": 5})
    assert resp_err.status_code == 503
    assert state["saved_checks"] == []
    get_settings.cache_clear()


def test_late_weekly_run_does_not_bring_back_removed_site(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WATCHLIST_AUTO_CHECK_ENABLED", "true")
    monkeypatch.setenv("CRON_SECRET", "weekly-late-check-secret")
    monkeypatch.setenv("GROWTH_MEMORY_LIVE", "false")
    get_settings.cache_clear()

    state: dict[str, Any] = {
        "doc": _base_doc(),
        "load_calls": 0,
        "saved_checks": [],
        "table_checks": {
            ALPHA: {"url": ALPHA, "status": "first_check", "checked_at": "2026-12-20T10:00:00Z"},
            BETA: {"url": BETA, "status": "first_check", "checked_at": "2026-12-20T10:00:00Z"},
        },
    }

    async def fake_load_doc(uid: str) -> dict[str, Any] | None:
        state["load_calls"] += 1
        return deepcopy(state["doc"])

    async def fake_collect(url: str, max_urls: int = 30) -> tuple[list[SitemapEntry], list[str]]:
        if "beta.example" in url:
            state["doc"]["onboarding"]["competitors"] = [
                {"name": "Alpha Co", "url": ALPHA, "selected": True}
            ]
            state["doc"]["preferences"]["competitor_entries"] = [
                {"name": "Alpha Co", "url": ALPHA, "selected": True}
            ]
            state["table_checks"].pop(BETA, None)
        return ([SitemapEntry(loc=f"{url}/page", title="Home")], [f"{url}/sitemap.xml"])

    async def fake_get_checks(
        user_id: str, *, with_snapshots: bool = False, raise_on_error: bool = False
    ) -> dict[str, Any]:
        return {"enabled": True, "checks": deepcopy(state["table_checks"]), "schedule": {}}

    async def fake_save_checks(
        user_id: str,
        *,
        source: str,
        checks: list[dict[str, Any]],
        keep_urls: list[str],
    ) -> dict[str, Any]:
        state["saved_checks"].append({"checks": deepcopy(checks), "keep_urls": list(keep_urls)})
        keep_set = set(keep_urls)
        for row in checks:
            state["table_checks"][row["site_url"]] = row
        state["table_checks"] = {k: v for k, v in state["table_checks"].items() if k in keep_set}
        return {}

    monkeypatch.setattr(
        watchlist_store,
        "claim_due",
        AsyncMock(return_value=[{"user_id": USER_ID, "onboarding": {}, "preferences": {}}]),
    )
    monkeypatch.setattr(watchlist_store, "is_email_confirmed", AsyncMock(return_value=True))
    monkeypatch.setattr(watchlist_store, "load_workspace_document", fake_load_doc)
    monkeypatch.setattr(watchlist_store, "get_checks", fake_get_checks)
    monkeypatch.setattr(watchlist_store, "save_checks", fake_save_checks)
    monkeypatch.setattr(intel_api, "collect_entries", fake_collect)

    client = TestClient(app)
    resp = client.get(
        "/api/v1/watchlist/run",
        headers={"Authorization": "Bearer weekly-late-check-secret"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["sellers_checked"] == 1
    assert resp.json()["sites_checked"] == 1
    assert resp.json()["errors"] == 0

    # At most one extra read per account (1 before crawl + 1 before save_checks).
    assert state["load_calls"] == 2
    assert len(state["saved_checks"]) == 1
    assert [r["site_url"] for r in state["saved_checks"][0]["checks"]] == [ALPHA]
    assert state["saved_checks"][0]["keep_urls"] == [ALPHA]
    assert list(state["table_checks"].keys()) == [ALPHA]

    # If the post-crawl re-read returns None after a real initial doc, count error and save nothing.
    reread_calls = 0

    async def fail_second_doc(uid: str) -> dict[str, Any] | None:
        nonlocal reread_calls
        reread_calls += 1
        return _base_doc() if reread_calls == 1 else None

    state["saved_checks"].clear()
    monkeypatch.setattr(watchlist_store, "load_workspace_document", fail_second_doc)
    resp_err = client.get(
        "/api/v1/watchlist/run",
        headers={"Authorization": "Bearer weekly-late-check-secret"},
    )
    assert resp_err.status_code == 200
    assert resp_err.json()["errors"] == 1
    assert resp_err.json()["sellers_checked"] == 0
    assert state["saved_checks"] == []
    get_settings.cache_clear()
