"""Unit tests for POST /api/v1/setup/posts/{post_id}/posted (Dec 22).

Verifies:
- posts in `research.past_posts` (kept after "Run again") can be marked posted;
- marking a post when `first_posts` is empty or missing still checks `past_posts`;
- a second tap on an already-posted post (in `first_posts` or `past_posts`) never moves
  `posted` or `posted_at` and performs no redundant workspace write;
- a post that already carries `posted_at` keeps its original `posted_at` when `posted` is set.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.api import setup_steps
from src.api.main import app
from src.services.accounts import AccountSession


def _wire_fake_workspace(
    monkeypatch: pytest.MonkeyPatch,
    research: dict[str, Any],
    *,
    version: int = 3,
) -> tuple[TestClient, dict[str, Any], list[dict[str, Any]], dict[str, str]]:
    account = AccountSession(
        user_id="owner-posted-1",
        email="owner@example.test",
        email_verified=True,
        access_token="tok-posted",
        session_id=None,
    )
    store: dict[str, Any] = {
        "owner_id": account.user_id,
        "version": version,
        "document": {
            "onboarding": {"business_name": "Cedar Ridge Prints"},
            "preferences": {"profile_meta": {"research": deepcopy(research)}},
            "voice_profile": {},
        },
    }
    saves: list[dict[str, Any]] = []

    async def fake_resolve(_req: Any, _resp: Any = None, *, require_verified: bool = False):
        return account

    async def fake_load(_acc: AccountSession) -> dict[str, Any]:
        return deepcopy(store)

    async def fake_save(
        _acc: AccountSession,
        doc: dict[str, Any],
        *,
        expected_version: int | None = None,
        expected_owner: str | None = None,
    ) -> dict[str, Any]:
        assert expected_version == store["version"]
        assert expected_owner == account.user_id
        store["version"] += 1
        store["document"] = deepcopy(doc)
        saves.append(deepcopy(store))
        return deepcopy(store)

    monkeypatch.setattr(setup_steps, "resolve_account", fake_resolve)
    monkeypatch.setattr("src.api.seller_memory.load_workspace", fake_load)
    monkeypatch.setattr(setup_steps, "save_workspace", fake_save)

    return TestClient(app), store, saves, {"X-Muse-Owner": account.user_id}


def test_mark_posted_finds_draft_in_past_posts(monkeypatch: pytest.MonkeyPatch) -> None:
    """After 'Run again', an unposted draft moved to `past_posts` can still be marked posted."""
    research = {
        "first_posts": [
            {"id": "setup-post-art-222222-v1", "hook": "Fresh run 2 draft", "posted": False}
        ],
        "past_posts": [
            {
                "id": "setup-post-art-111111-v1",
                "hook": "Run 1 posted draft",
                "posted": True,
                "posted_at": "2026-12-20T12:00:00+00:00",
            },
            {
                "id": "setup-post-art-111111-v2",
                "hook": "Run 1 older unposted draft",
                "posted": False,
            },
        ],
    }
    client, store, saves, headers = _wire_fake_workspace(monkeypatch, research, version=5)

    resp = client.post(
        "/api/v1/setup/posts/setup-post-art-111111-v2/posted",
        headers=headers,
        json={"expected_owner": "owner-posted-1", "expected_version": 5},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["post_id"] == "setup-post-art-111111-v2"
    assert body["posted"] is True
    assert body["posted_at"]
    assert body["version"] == 6
    assert len(saves) == 1

    saved_res = store["document"]["preferences"]["profile_meta"]["research"]
    # `first_posts` stays untouched; only the target item in `past_posts` was marked posted.
    assert saved_res["first_posts"][0]["posted"] is False
    assert saved_res["past_posts"][0]["posted_at"] == "2026-12-20T12:00:00+00:00"
    assert saved_res["past_posts"][1]["posted"] is True
    assert saved_res["past_posts"][1]["posted_at"] == body["posted_at"]


def test_mark_posted_finds_past_posts_when_first_posts_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing or non-list `first_posts` does not block finding a draft in `past_posts`."""
    research = {
        "past_posts": [
            {"id": "setup-post-art-111111-v3", "hook": "Retained draft", "posted": False}
        ],
    }
    client, store, saves, headers = _wire_fake_workspace(monkeypatch, research, version=2)

    resp = client.post(
        "/api/v1/setup/posts/setup-post-art-111111-v3/posted",
        headers=headers,
        json={"expected_owner": "owner-posted-1", "expected_version": 2},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["posted"] is True
    assert len(saves) == 1
    saved_past = store["document"]["preferences"]["profile_meta"]["research"]["past_posts"]
    assert saved_past[0]["posted"] is True


@pytest.mark.parametrize("bucket", ["first_posts", "past_posts"])
def test_mark_posted_second_tap_never_moves_posted_at(
    monkeypatch: pytest.MonkeyPatch, bucket: str
) -> None:
    """A second tap on an already-posted post keeps original `posted` and `posted_at` unchanged."""
    original_ts = "2026-12-19T08:15:00+00:00"
    research = {
        "first_posts": [],
        "past_posts": [],
    }
    research[bucket] = [
        {
            "id": "setup-post-svc-abcdef-v1",
            "hook": "Already posted draft",
            "posted": True,
            "posted_at": original_ts,
        }
    ]
    client, store, saves, headers = _wire_fake_workspace(monkeypatch, research, version=7)

    resp = client.post(
        "/api/v1/setup/posts/setup-post-svc-abcdef-v1/posted",
        headers=headers,
        json={"expected_owner": "owner-posted-1", "expected_version": 7},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["post_id"] == "setup-post-svc-abcdef-v1"
    assert body["posted"] is True
    assert body["posted_at"] == original_ts
    assert body["version"] == 7
    assert saves == []
    saved_item = store["document"]["preferences"]["profile_meta"]["research"][bucket][0]
    assert saved_item["posted"] is True
    assert saved_item["posted_at"] == original_ts


def test_mark_posted_preserves_existing_posted_at_when_posted_flag_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If `posted_at` was already set without `posted: True`, `posted_at` stays untouched."""
    original_ts = "2026-12-18T14:30:00+00:00"
    research = {
        "past_posts": [
            {
                "id": "setup-post-auth-999999-v1",
                "hook": "Legacy timestamped draft",
                "posted_at": original_ts,
            }
        ],
    }
    client, store, saves, headers = _wire_fake_workspace(monkeypatch, research, version=4)

    resp = client.post(
        "/api/v1/setup/posts/setup-post-auth-999999-v1/posted",
        headers=headers,
        json={"expected_owner": "owner-posted-1", "expected_version": 4},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["posted"] is True
    assert body["posted_at"] == original_ts
    assert body["version"] == 5
    assert len(saves) == 1
    saved_item = store["document"]["preferences"]["profile_meta"]["research"]["past_posts"][0]
    assert saved_item["posted"] is True
    assert saved_item["posted_at"] == original_ts


def test_mark_posted_returns_404_when_absent_from_both_lists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unknown post id still returns 404 when absent from both `first_posts` and `past_posts`."""
    research = {
        "first_posts": [{"id": "setup-post-a-111111-v1", "posted": False}],
        "past_posts": [{"id": "setup-post-a-000000-v1", "posted": True}],
    }
    client, _store, saves, headers = _wire_fake_workspace(monkeypatch, research, version=3)

    resp = client.post(
        "/api/v1/setup/posts/does-not-exist/posted",
        headers=headers,
        json={"expected_owner": "owner-posted-1", "expected_version": 3},
    )
    assert resp.status_code == 404
    assert saves == []
