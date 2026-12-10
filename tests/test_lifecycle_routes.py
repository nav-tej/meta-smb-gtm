"""Offline scanner-safe lifecycle landing and cron boundary contracts."""

from __future__ import annotations

from copy import deepcopy
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.api.main import app
from src.config import get_settings
from src.services import accounts, lifecycle_email

OWNER = "00000000-0000-4000-8000-000000000001"
OTHER = "00000000-0000-4000-8000-000000000009"
FIRST_POST = {"id": "setup-post-gift-buyers-v1", "hook": "A mug for slow mornings"}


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


@pytest.fixture
def workspaces(monkeypatch: pytest.MonkeyPatch) -> dict[str, dict[str, Any]]:
    """Two owners whose first post is the same draft; saves follow the version rule."""

    def document() -> dict[str, Any]:
        post = {**FIRST_POST, "posted": False, "posted_at": None}
        return {"preferences": {"profile_meta": {"research": {"first_posts": [post]}}}}

    rows = {
        OWNER: {"document": document(), "version": 1},
        OTHER: {"document": document(), "version": 1},
    }

    async def load_workspace(account: Any) -> dict[str, Any]:
        row = rows[account.user_id]
        return {"document": deepcopy(row["document"]), "version": row["version"]}

    async def save_workspace(
        account: Any, document: dict[str, Any], expected_version: int | None, **kwargs: Any
    ) -> dict[str, Any]:
        row = rows[account.user_id]
        if expected_version != row["version"] or kwargs.get("expected_owner") != account.user_id:
            raise HTTPException(409, "Your workspace changed. Reload before saving.")
        row["document"], row["version"] = deepcopy(document), row["version"] + 1
        return {"version": row["version"]}

    monkeypatch.setattr(lifecycle_email.accounts, "load_workspace", load_workspace)
    monkeypatch.setattr(lifecycle_email.accounts, "save_workspace", save_workspace)
    monkeypatch.setattr(lifecycle_email, "_rpc", AsyncMock(return_value={"allowed": True}))
    return rows


def posted(row: dict[str, Any]) -> bool:
    return row["document"]["preferences"]["profile_meta"]["research"]["first_posts"][0]["posted"]


def owner_link(answer: str) -> str:
    post = lifecycle_email.link_post(FIRST_POST)
    return lifecycle_email.sign_token(OWNER, "day3_checkin", answer, post=post)


def test_get_never_marks_the_post_and_post_does(
    client: TestClient, workspaces: dict[str, dict[str, Any]]
) -> None:
    token = owner_link("posted")
    for _ in range(3):
        reply = client.get("/api/v1/checkin", params={"t": token})
        assert reply.status_code == 200 and 'method="post"' in reply.text
    assert not posted(workspaces[OWNER]) and workspaces[OWNER]["version"] == 1
    reply = client.post("/api/v1/checkin", data={"t": token, "why": ""})
    assert reply.status_code == 200
    assert "Thanks. Your answer is saved. We marked your post as posted." in reply.text
    assert posted(workspaces[OWNER]) and workspaces[OWNER]["version"] == 2
    assert not posted(workspaces[OTHER]) and workspaces[OTHER]["version"] == 1


def test_skipped_answer_saves_without_marking(
    client: TestClient, workspaces: dict[str, dict[str, Any]]
) -> None:
    reply = client.post("/api/v1/checkin", data={"t": owner_link("skipped"), "why": "No time"})
    assert reply.status_code == 200 and "Thanks. Your answer is saved.</p>" in reply.text
    assert not posted(workspaces[OWNER]) and workspaces[OWNER]["version"] == 1


def test_link_marks_its_owner_even_in_another_accounts_browser(
    client: TestClient, workspaces: dict[str, dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    # The browser is signed in as someone else; only the signed link says whose post it is.
    other = accounts.AccountSession(OTHER, "other@example.invalid", True, "other-access", None)
    monkeypatch.setattr(accounts, "verify_token", AsyncMock(return_value=other))
    client.cookies.set("muse_access", "other-access")
    reply = client.post("/api/v1/checkin", data={"t": owner_link("posted"), "why": ""})
    assert reply.status_code == 200 and "We marked your post as posted." in reply.text
    assert posted(workspaces[OWNER]) and not posted(workspaces[OTHER])
    assert workspaces[OTHER]["version"] == 1
