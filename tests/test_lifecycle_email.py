"""Offline lifecycle token, scanner and fenced delivery contracts."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import httpx
import pytest

from src.config import Settings
from src.services import digest_email, weekly_plan_email
from src.services import lifecycle_email as service

OWNER = "00000000-0000-4000-8000-000000000001"
DELIVERY = "00000000-0000-4000-8000-000000000002"
NOW = datetime(2026, 12, 7, 12, tzinfo=UTC)


@pytest.fixture
def harness(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    cfg = Settings(
        lifecycle_email_enabled=True,
        email_link_secret="public-test-signing-material",
        app_url="https://app.invalid",
        email_postal_address="123 Example Street",
        resend_api_key="fixture",
        email_from="sender@example.invalid",
    )
    for module in (service, digest_email, weekly_plan_email, service.email):
        monkeypatch.setattr(module, "get_settings", lambda: cfg)
    monkeypatch.setattr(service, "configured", lambda: True)
    for transport, method in (
        (httpx.HTTPTransport, "handle_request"),
        (httpx.AsyncHTTPTransport, "handle_async_request"),
    ):
        monkeypatch.setattr(transport, method, Mock(side_effect=AssertionError("No external HTTP")))
    doc = {
        "onboarding": {
            "business_type": "products",
            "business_name": "Own shop",
            "creator_kind": "art",
        },
        "preferences": {
            "profile_meta": {
                "research": {
                    "posts_completed_at": (NOW - timedelta(days=7)).isoformat(),
                    "first_posts": [
                        {
                            "id": "first",
                            "hook": "My post",
                            "caption": "Full post",
                            "cta": "Read more",
                        }
                    ],
                }
            }
        },
    }
    prepared = {
        "allowed": True,
        "delivery_id": DELIVERY,
        "delivery_created_at": NOW.isoformat(),
        "email": "verified@example.invalid",
        "document": doc,
        "verified": True,
        "free_account": True,
        "sent_at": None,
        "unsubscribed_at": None,
    }
    state: dict[str, Any] = {
        "cfg": cfg,
        "prepared": prepared,
        "leases": {},
        "sent": set(),
        "calls": [],
        "kinds": {"day3_checkin"},
    }

    async def rpc(name: str, params: dict[str, Any]) -> dict[str, Any]:
        state["calls"].append((name, deepcopy(params)))
        await asyncio.sleep(0)
        if name == "muse_lifecycle_candidates":
            return {
                "candidates": [{"user_id": OWNER, "email": "untrusted@example.invalid"}]
                if params["p_kind"] in state["kinds"]
                else []
            }
        if name == "muse_lifecycle_prepare":
            if params["p_kind"] in state["sent"]:
                return {"allowed": False}
            return deepcopy(state["prepared"])
        if name == "muse_lifecycle_mark_sent":
            state["sent"].add(params["p_kind"])
        return {"allowed": True}

    async def jobs(name: str, params: dict[str, Any]) -> dict[str, Any]:
        state["calls"].append((name, deepcopy(params)))
        lease = params["p_name"]
        owner = params["p_run_id"]
        if name == "muse_claim_job":
            held = state["leases"].get(lease)
            if held is not None and held != owner:
                return {"allowed": True, "claimed": False}
            state["leases"][lease] = owner
            return {"allowed": True, "claimed": True}
        if state["leases"].get(lease) == owner:
            state["leases"].pop(lease)
        return {"allowed": True}

    state["rpc"] = AsyncMock(side_effect=rpc)
    state["jobs"] = AsyncMock(side_effect=jobs)
    state["send"] = AsyncMock(return_value=True)
    monkeypatch.setattr(service, "_rpc", state["rpc"])
    monkeypatch.setattr(service.job_leases, "rpc", state["jobs"])
    monkeypatch.setattr(service.email, "send", state["send"])
    monkeypatch.setattr(
        service, "get_supabase_client", Mock(side_effect=AssertionError("Unexpected client"))
    )
    return state


def token(answer: str = "posted") -> str:
    return service.sign_token(OWNER, "day3_checkin", answer)


def test_token_roundtrip_and_expiry(harness: dict[str, Any]) -> None:
    signed = service.sign_token(OWNER, "day3_checkin", "posted", now=NOW)
    payload = service.verify_token(signed, now=NOW)
    assert payload == {
        "user_id": OWNER,
        "kind": "day3_checkin",
        "answer": "posted",
        "expires": int((NOW + timedelta(days=14)).timestamp()),
    }
    with pytest.raises(service.LifecycleError, match="invalid or has expired") as err:
        service.verify_token(signed, now=NOW + timedelta(days=14))
    assert err.value.status_code == 400


@pytest.mark.parametrize(
    "field,value",
    [
        ("answer", "skipped"),
        ("user_id", str(uuid4())),
        ("kind", "week2_pack"),
        ("expires", 9999999999),
    ],
)
def test_token_changed_fields_rejected(harness: dict[str, Any], field: str, value: Any) -> None:
    signed = token()
    packed, sig = signed.split(".")
    raw = json.loads(base64.urlsafe_b64decode(packed + "=" * (-len(packed) % 4)))
    raw[field] = value
    changed = (
        base64.urlsafe_b64encode(json.dumps(raw, sort_keys=True, separators=(",", ":")).encode())
        .decode()
        .rstrip("=")
        + "."
        + sig
    )
    with pytest.raises(service.LifecycleError) as error:
        service.verify_token(changed)
    assert error.value.status_code == 400


@pytest.mark.parametrize("bad", ["", ".", "x.y.z", "@@.x", "é.é", "a" * 3000])
def test_bad_tokens_plain_400(harness: dict[str, Any], bad: str) -> None:
    with pytest.raises(service.LifecycleError) as error:
        service.verify_token(bad)
    assert error.value.status_code == 400 and error.value.detail == service.BAD_LINK


@pytest.mark.parametrize(
    "override",
    [
        {"expires": True},
        {"extra": "no"},
        {"user_id": "not-a-uuid"},
        {"kind": "week2_pack"},
        {"answer": "yes"},
    ],
)
def test_even_signed_malformed_payload_rejected(
    harness: dict[str, Any], override: dict[str, Any]
) -> None:
    payload = {
        "user_id": OWNER,
        "kind": "day3_checkin",
        "answer": "posted",
        "expires": 9999999999,
        **override,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    signed = (
        base64.urlsafe_b64encode(raw).decode().rstrip("=")
        + "."
        + hmac.new(harness["cfg"].email_link_secret.encode(), raw, hashlib.sha256).hexdigest()
    )
    with pytest.raises(service.LifecycleError):
        service.verify_token(signed)


def test_missing_secret_503(harness: dict[str, Any]) -> None:
    harness["cfg"].email_link_secret = ""
    with pytest.raises(service.LifecycleError) as error:
        service.verify_token("bad")
    assert error.value.status_code == 503


def test_landing_is_readonly_and_explicit_post(harness: dict[str, Any]) -> None:
    page = service.render_checkin(token("edited_and_posted"))
    assert 'method="post"' in page and 'action="/api/v1/checkin"' in page
    assert 'name="t"' in page and 'name="why"' in page and "Edited and posted" in page
    page = service.render_unsubscribe(token("unsubscribe"))
    assert 'method="post"' in page and "/api/v1/lifecycle/unsubscribe?t=" in page
    harness["rpc"].assert_not_called()
    harness["send"].assert_not_called()
    harness["jobs"].assert_not_called()


async def test_answer_overwrites_and_unsubscribe_scoped(harness: dict[str, Any]) -> None:
    await service.save_checkin(token(), "first")
    await service.save_checkin(token("skipped"), " changed ")
    assert harness["rpc"].call_args.args == (
        "muse_lifecycle_answer",
        {"p_user_id": OWNER, "p_kind": "day3_checkin", "p_answer": "skipped", "p_why": "changed"},
    )
    await service.unsubscribe(token("unsubscribe"))
    assert harness["rpc"].call_args.args == ("muse_lifecycle_unsubscribe", {"p_user_id": OWNER})
    with pytest.raises(service.LifecycleError):
        await service.save_checkin(token("unsubscribe"))
    with pytest.raises(service.LifecycleError):
        await service.unsubscribe(token("posted"))
    with pytest.raises(service.LifecycleError):
        await service.save_checkin(token(), "x" * 301)


async def test_flag_off_has_zero_side_effects(harness: dict[str, Any]) -> None:
    harness["cfg"].lifecycle_email_enabled = False
    assert (await service.run_lifecycle(now=NOW))["skipped"] == "disabled"
    for operation in (service.save_checkin("bad"), service.unsubscribe("bad")):
        with pytest.raises(service.LifecycleError) as error:
            await operation
        assert error.value.status_code == 404
    with pytest.raises(service.LifecycleError):
        service.render_checkin("bad")
    harness["rpc"].assert_not_called()
    harness["jobs"].assert_not_called()
    harness["send"].assert_not_called()


@pytest.mark.parametrize(
    "field", ["email_link_secret", "resend_api_key", "email_postal_address", "email_from"]
)
async def test_missing_configuration_never_claims_or_sends(
    harness: dict[str, Any], field: str
) -> None:
    setattr(harness["cfg"], field, "")
    assert (await service.run_lifecycle(now=NOW))["skipped"] == "unavailable"
    harness["rpc"].assert_not_called()
    harness["jobs"].assert_not_called()
    harness["send"].assert_not_called()


async def test_send_uses_auth_email_headers_and_stable_identity(harness: dict[str, Any]) -> None:
    assert (await service.run_lifecycle(now=NOW))["sent"] == 1
    args, kwargs = harness["send"].call_args
    assert args[0] == "verified@example.invalid"
    assert "My post" in args[2]
    assert kwargs["idempotency_key"] == f"lifecycle-{DELIVERY}"
    assert kwargs["headers"]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert "/api/v1/lifecycle/unsubscribe?t=" in kwargs["headers"]["List-Unsubscribe"]
    names = [name for name, _ in harness["calls"]]
    assert names.count("muse_claim_job") == 2
    assert names.index("muse_claim_job") < names.index("muse_lifecycle_prepare")
    assert names.count("muse_lifecycle_prepare") == 2
    assert not harness["leases"]


async def test_two_concurrent_jobs_send_once(harness: dict[str, Any]) -> None:
    await asyncio.gather(service.run_lifecycle(now=NOW), service.run_lifecycle(now=NOW))
    harness["send"].assert_awaited_once()


async def test_failed_send_retries_same_body_and_key_within_window(harness: dict[str, Any]) -> None:
    harness["send"].side_effect = [False, True]
    assert (await service.run_lifecycle(now=NOW))["failed"] == 1
    assert (await service.run_lifecycle(now=NOW + timedelta(hours=1)))["sent"] == 1
    assert harness["send"].call_args_list[0] == harness["send"].call_args_list[1]


@pytest.mark.parametrize(
    "field,value",
    [
        ("verified", False),
        ("sent_at", "2026-12-07"),
        ("unsubscribed_at", "2026-12-07"),
        ("allowed", False),
        ("email", "bad"),
        ("delivery_created_at", "2026-12-06T12:00:00Z"),
    ],
)
async def test_ineligible_prepare_never_sends(
    harness: dict[str, Any], field: str, value: Any
) -> None:
    harness["prepared"][field] = value
    await service.run_lifecycle(now=NOW)
    harness["send"].assert_not_called()


@pytest.mark.parametrize(
    "kind,age,expected",
    [("day3_checkin", 2, 0), ("day3_checkin", 3, 1), ("week2_pack", 6, 0), ("week2_pack", 7, 1)],
)
async def test_due_age_and_week2_full_post(
    harness: dict[str, Any], kind: str, age: int, expected: int
) -> None:
    harness["kinds"] = {kind}
    harness["prepared"]["document"]["preferences"]["profile_meta"]["research"][
        "posts_completed_at"
    ] = (NOW - timedelta(days=age)).isoformat()
    assert (await service.run_lifecycle(now=NOW))["sent"] == expected
    if expected and kind == "week2_pack":
        assert "Full post" in harness["send"].call_args.args[3]
        assert "/?plans=1" in harness["send"].call_args.args[3]


async def test_missing_rpc_and_lost_lease_fail_closed(harness: dict[str, Any]) -> None:
    harness["rpc"].side_effect = service.LifecycleError(503, "Unavailable")
    assert (await service.run_lifecycle(now=NOW))["skipped"] == "storage_unavailable"
    harness["send"].assert_not_called()


async def test_renewal_refused_never_sends(harness: dict[str, Any]) -> None:
    harness["jobs"].side_effect = [
        {"allowed": True, "claimed": True},
        {"allowed": True, "claimed": False},
        {"allowed": True},
    ]
    await service.run_lifecycle(now=NOW)
    harness["send"].assert_not_called()


async def test_unsubscribe_between_prepare_and_send(harness: dict[str, Any]) -> None:
    original = harness["rpc"].side_effect
    prepares = 0

    async def rpc(name: str, params: dict[str, Any]) -> dict[str, Any]:
        nonlocal prepares
        if name == "muse_lifecycle_prepare":
            prepares += 1
            if prepares == 2:
                return {"allowed": False}
        return await original(name, params)

    harness["rpc"].side_effect = rpc
    await service.run_lifecycle(now=NOW)
    harness["send"].assert_not_called()
