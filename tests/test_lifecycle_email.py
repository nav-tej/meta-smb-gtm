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
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException

from src.clients.supabase import SupabaseError
from src.config import Settings
from src.services import campaigns, digest_email, weekly_plan_email
from src.services import lifecycle_email as service

OWNER = "00000000-0000-4000-8000-000000000001"
DELIVERY = "00000000-0000-4000-8000-000000000002"
OTHER = "00000000-0000-4000-8000-000000000009"
NOW = datetime(2026, 12, 7, 12, tzinfo=UTC)
POST_ID = "setup-post-gift-buyers-v1"
HOOK = "A mug for slow mornings"
ANSWERED = datetime(2026, 12, 8, 9, 30, tzinfo=UTC)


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


# ---------- Dec 9: a Day-3 answer marks the post that email named ----------


def setup_document(hook: str = HOOK, **first: Any) -> dict[str, Any]:
    """An owner's workspace with two setup drafts, neither posted."""
    return {
        "onboarding": {
            "business_type": "products",
            "business_name": "Own shop",
            "creator_kind": "art",
        },
        "preferences": {
            "profile_meta": {
                "research": {
                    "posts_completed_at": (NOW - timedelta(days=3)).isoformat(),
                    "first_posts": [
                        {
                            "id": POST_ID,
                            "hook": hook,
                            "caption": "Thrown by hand in small batches.",
                            "posted": False,
                            "posted_at": None,
                            **first,
                        },
                        {
                            "id": "setup-post-gift-buyers-v2",
                            "hook": "Why speckles happen",
                            "posted": False,
                            "posted_at": None,
                        },
                    ],
                }
            }
        },
        "outcomes": [],
    }


@pytest.fixture
def store(harness: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Two owners' workspaces behind the compare-and-set rule of `muse_save_workspace`."""
    state: dict[str, Any] = {
        "rows": {
            OWNER: {"document": setup_document(), "version": 3},
            OTHER: {"document": setup_document(), "version": 7},
        },
        "loads": [],
        "saves": [],
    }

    async def load_workspace(account: Any) -> dict[str, Any]:
        state["loads"].append(account.user_id)
        row = state["rows"].get(account.user_id)
        if row is None:
            return {"document": None, "version": 0, "owner_id": account.user_id}
        return {
            "document": deepcopy(row["document"]),
            "version": row["version"],
            "owner_id": account.user_id,
        }

    async def save_workspace(
        account: Any,
        document: dict[str, Any],
        expected_version: int | None,
        expected_owner: str | None = None,
        **_: Any,
    ) -> dict[str, Any]:
        state["saves"].append((account.user_id, expected_version, expected_owner))
        if expected_owner is not None and expected_owner != account.user_id:
            raise HTTPException(409, "The account changed while saving.")
        row = state["rows"][account.user_id]
        if expected_version != row["version"]:
            raise HTTPException(409, "Your workspace changed. Reload before saving.")
        row["document"], row["version"] = deepcopy(document), row["version"] + 1
        return {"version": row["version"], "document": document, "owner_id": account.user_id}

    monkeypatch.setattr(service.accounts, "load_workspace", load_workspace)
    monkeypatch.setattr(service.accounts, "save_workspace", save_workspace)
    return state


def email_links(user_id: str, document: dict[str, Any]) -> dict[str, str]:
    """The Day-3 email's answer tokens by label, read from the email itself."""
    _, _, text = service.render_day3(user_id, document)
    links = {}
    for line in text.split("\n\n"):
        label, _, url = line.partition(": ")
        if label in service.ANSWERS.values():
            links[label] = parse_qs(urlsplit(url).query)["t"][0]
    return links


def drafts(store: dict[str, Any], owner: str = OWNER) -> list[dict[str, Any]]:
    return store["rows"][owner]["document"]["preferences"]["profile_meta"]["research"][
        "first_posts"
    ]


def test_day3_links_name_the_post_the_email_shows(harness: dict[str, Any]) -> None:
    _, body, text = service.render_day3(OWNER, setup_document())
    assert HOOK in body and HOOK in text
    for token in email_links(OWNER, setup_document()).values():
        payload = service.verify_token(token)
        assert payload["post_id"] == POST_ID
        assert payload["title_hash"] == service.title_hash(HOOK)
    leave = parse_qs(urlsplit(service.unsubscribe_url(OWNER, "day3_checkin")).query)["t"][0]
    assert "post_id" not in service.verify_token(leave)
    # A first post with no usable id, or no words to show, gives links that mark nothing.
    for first in (
        {"hook": HOOK},
        {"id": "", "hook": HOOK},
        {"id": "next & one", "hook": HOOK},
        {"id": POST_ID},
        {"id": "a\nb"},
    ):
        doc = setup_document()
        doc["preferences"]["profile_meta"]["research"]["first_posts"] = [first]
        for token in email_links(OWNER, doc).values():
            assert "post_id" not in service.verify_token(token)


def test_day3_names_first_active_campaign_draft_from_past_posts(harness: dict[str, Any]) -> None:
    import json
    from pathlib import Path

    doc = json.loads((Path(__file__).parent / "fixtures/campaigns/services.json").read_text())
    research = doc["preferences"]["profile_meta"]["research"]
    research["past_posts"] = research["first_posts"]
    research["first_posts"] = [{"id": "new-post", "hook": "A newer setup post"}]
    _, _, text = service.render_day3(OWNER, doc)
    assert "Your first GTM hire" in text
    assert "A newer setup post" not in text
    payload = service.verify_token(email_links(OWNER, doc)["Posted"])
    assert payload["post_id"] == "svc-post-1"
    assert payload["title_hash"] == service.title_hash("Your first GTM hire")


def test_posted_document_marks_only_named_past_post_and_keeps_its_time() -> None:
    doc = setup_document()
    research = doc["preferences"]["profile_meta"]["research"]
    research["past_posts"] = [research["first_posts"].pop(0), {"id": "other", "posted": False}]
    original = deepcopy(doc)
    updated = service.posted_document(doc, POST_ID, service.title_hash(HOOK), "2026-12-08")
    assert updated is not None and doc == original
    saved = updated["preferences"]["profile_meta"]["research"]
    assert saved["past_posts"][0]["posted_at"] == "2026-12-08"
    assert saved["past_posts"][1] == research["past_posts"][1]
    assert saved["first_posts"] == research["first_posts"]
    assert service.posted_document(updated, POST_ID, service.title_hash(HOOK), "2026-12-09") is None
    assert saved["past_posts"][0]["posted_at"] == "2026-12-08"


@pytest.mark.parametrize("label", ["Posted", "Edited and posted"])
async def test_posted_answer_marks_the_named_post_once(
    harness: dict[str, Any], store: dict[str, Any], label: str
) -> None:
    links = email_links(OWNER, setup_document())
    reply = await service.save_checkin(links[label], "It fit my week", now=ANSWERED)
    assert reply == {"saved": True, "marked_posted": True}
    assert harness["rpc"].call_args.args[0] == "muse_lifecycle_answer"
    first, second = drafts(store)
    assert first["posted"] is True and first["posted_at"] == ANSWERED.isoformat()
    assert second["posted"] is False and second["posted_at"] is None
    assert store["saves"] == [(OWNER, 3, OWNER)] and store["rows"][OWNER]["version"] == 4
    # Answering again, with either posted answer, never moves posted_at or saves again.
    for again in links["Posted"], links["Edited and posted"]:
        later = await service.save_checkin(again, now=ANSWERED + timedelta(days=2))
        assert later == {"saved": True, "marked_posted": False}
    assert drafts(store)[0]["posted_at"] == ANSWERED.isoformat()
    assert len(store["saves"]) == 1 and store["rows"][OWNER]["version"] == 4
    assert store["rows"][OTHER] == {"document": setup_document(), "version": 7}
    assert OTHER not in store["loads"]


async def test_post_marked_elsewhere_keeps_its_time(store: dict[str, Any]) -> None:
    links = email_links(OWNER, setup_document())
    earlier = "2026-12-05T10:00:00+00:00"
    store["rows"][OWNER]["document"] = setup_document(posted=True, posted_at=earlier)
    reply = await service.save_checkin(links["Posted"], now=ANSWERED)
    assert reply["marked_posted"] is False
    assert drafts(store)[0]["posted_at"] == earlier and store["saves"] == []


async def test_skipped_and_the_landing_page_never_touch_the_workspace(
    harness: dict[str, Any], store: dict[str, Any]
) -> None:
    links = email_links(OWNER, setup_document())
    for label, token in links.items():
        page = service.render_checkin(token)
        assert f"Your answer: {label}" in page and 'method="post"' in page
    harness["rpc"].assert_not_called()
    reply = await service.save_checkin(links["Skipped"], "No time this week", now=ANSWERED)
    assert reply == {"saved": True, "marked_posted": False}
    assert harness["rpc"].call_args.args[1]["p_answer"] == "skipped"
    assert store["loads"] == [] and store["saves"] == []
    assert drafts(store)[0]["posted"] is False


async def test_rerun_that_reuses_the_id_marks_nothing(store: dict[str, Any]) -> None:
    links = email_links(OWNER, setup_document())
    # "Run again" in setup saved a different post under the same draft id.
    store["rows"][OWNER]["document"] = setup_document(hook="Three ways to use a mug")
    reply = await service.save_checkin(links["Posted"], now=ANSWERED)
    assert reply == {"saved": True, "marked_posted": False}
    assert store["saves"] == [] and drafts(store)[0]["posted"] is False


async def test_link_without_a_post_marks_nothing(store: dict[str, Any]) -> None:
    # Links sent before Dec 9 carry no post, and still save the answer.
    old = service.sign_token(OWNER, "day3_checkin", "posted")
    assert set(service.verify_token(old)) == {"user_id", "kind", "answer", "expires"}
    assert await service.save_checkin(old, now=ANSWERED) == {"saved": True, "marked_posted": False}
    assert store["loads"] == [] and store["saves"] == []


async def test_token_for_one_owner_never_marks_another_owners_post(
    harness: dict[str, Any], store: dict[str, Any]
) -> None:
    link = email_links(OWNER, setup_document())["Posted"]
    # Relabelled for another owner with the same signature: refused before any write.
    packed, signature = link.split(".")
    raw = json.loads(base64.urlsafe_b64decode(packed + "=" * (-len(packed) % 4)))
    raw["user_id"] = OTHER
    relabelled = (
        base64.urlsafe_b64encode(json.dumps(raw, sort_keys=True, separators=(",", ":")).encode())
        .decode()
        .rstrip("=")
        + "."
        + signature
    )
    with pytest.raises(service.LifecycleError) as error:
        await service.save_checkin(relabelled, now=ANSWERED)
    assert error.value.status_code == 400
    harness["rpc"].assert_not_called()
    # A post only the other owner has: the owner's link looks in the owner's workspace only.
    store["rows"][OTHER]["document"] = setup_document(hook="Only in the other shop")
    drafts(store, OTHER)[0]["id"] = "setup-post-elsewhere-v1"
    elsewhere = service.sign_token(
        OWNER,
        "day3_checkin",
        "posted",
        post=("setup-post-elsewhere-v1", service.title_hash("Only in the other shop")),
    )
    assert (await service.save_checkin(elsewhere, now=ANSWERED))["marked_posted"] is False
    # The owner's own link saves the owner's workspace and nobody else's.
    assert (await service.save_checkin(link, now=ANSWERED))["marked_posted"] is True
    assert store["loads"] == [OWNER, OWNER]
    assert [owner for owner, _, _ in store["saves"]] == [OWNER]
    assert drafts(store, OTHER)[0]["posted"] is False and store["rows"][OTHER]["version"] == 7


async def test_a_save_that_wins_the_race_is_kept(
    store: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    link = email_links(OWNER, setup_document())["Posted"]
    load = service.accounts.load_workspace
    raced = False

    async def racing_load(account: Any) -> dict[str, Any]:
        nonlocal raced
        workspace = await load(account)
        if not raced:  # another tab saves between this read and the write
            raced = True
            row = store["rows"][OWNER]
            row["document"] = {**row["document"], "outcomes": [{"id": "from-another-tab"}]}
            row["version"] += 1
        return workspace

    monkeypatch.setattr(service.accounts, "load_workspace", racing_load)
    assert (await service.save_checkin(link, now=ANSWERED))["marked_posted"] is True
    row = store["rows"][OWNER]
    assert [version for _, version, _ in store["saves"]] == [3, 4] and row["version"] == 5
    assert row["document"]["outcomes"] == [{"id": "from-another-tab"}]
    assert drafts(store)[0]["posted_at"] == ANSWERED.isoformat()


async def test_storage_trouble_is_a_plain_503_and_never_a_blind_write(
    store: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    link = email_links(OWNER, setup_document())["Posted"]
    always_409 = AsyncMock(side_effect=HTTPException(409, "Your workspace changed."))
    monkeypatch.setattr(service.accounts, "save_workspace", always_409)
    with pytest.raises(service.LifecycleError) as error:
        await service.save_checkin(link, now=ANSWERED)
    assert error.value.status_code == 503 and always_409.await_count == 2
    for failure in (SupabaseError(503, "Unavailable"), TimeoutError()):
        monkeypatch.setattr(service.accounts, "load_workspace", AsyncMock(side_effect=failure))
        with pytest.raises(service.LifecycleError) as error:
            await service.save_checkin(link, now=ANSWERED)
        assert error.value.status_code == 503
    assert drafts(store)[0]["posted"] is False


async def test_sample_or_missing_workspace_is_never_marked(store: dict[str, Any]) -> None:
    link = email_links(OWNER, setup_document())["Posted"]
    store["rows"][OWNER]["document"] = {**setup_document(), "mode": "sample"}
    assert (await service.save_checkin(link, now=ANSWERED))["marked_posted"] is False
    del store["rows"][OWNER]  # deleted since the email went out: never created again
    assert (await service.save_checkin(link, now=ANSWERED))["marked_posted"] is False
    assert store["saves"] == []


def test_link_post_ids_have_the_shape_every_link_accepts() -> None:
    # The ids campaigns and Results can name (campaigns.SAFE_ID); change both together.
    assert campaigns.SAFE_ID.pattern == service.POST_ID_PATTERN


def test_posted_document_changes_only_that_post() -> None:
    doc = setup_document()
    original = deepcopy(doc)
    updated = service.posted_document(doc, POST_ID, service.title_hash(HOOK), "2026-12-08")
    assert doc == original  # the input is never changed
    assert updated is not None and updated["outcomes"] is doc["outcomes"]
    first, second = updated["preferences"]["profile_meta"]["research"]["first_posts"]
    assert (first["posted"], first["posted_at"]) == (True, "2026-12-08")
    assert second == original["preferences"]["profile_meta"]["research"]["first_posts"][1]
    assert service.posted_document(doc, "missing", service.title_hash(HOOK), "x") is None
    assert service.posted_document(doc, POST_ID, service.title_hash("Other"), "x") is None
    assert service.posted_document({}, POST_ID, service.title_hash(HOOK), "x") is None


@pytest.mark.parametrize(
    "override",
    [
        {"post_id": POST_ID},
        {"title_hash": "0123456789abcdef"},
        {"post_id": POST_ID, "title_hash": "0123456789ABCDEF"},
        {"post_id": POST_ID, "title_hash": "0123"},
        {"post_id": "", "title_hash": "0123456789abcdef"},
        {"post_id": "a\nb", "title_hash": "0123456789abcdef"},
        {"post_id": "next & one", "title_hash": "0123456789abcdef"},
        {"post_id": "x" * 121, "title_hash": "0123456789abcdef"},
        {"post_id": 7, "title_hash": "0123456789abcdef"},
        {"post_id": None, "title_hash": None},
        {"answer": "unsubscribe", "post_id": POST_ID, "title_hash": "0123456789abcdef"},
        {
            "kind": "week2_pack",
            "answer": "unsubscribe",
            "post_id": POST_ID,
            "title_hash": "0123456789abcdef",
        },
    ],
)
def test_signed_post_fields_are_strict(harness: dict[str, Any], override: dict[str, Any]) -> None:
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
    with pytest.raises(service.LifecycleError) as error:
        service.verify_token(signed)
    assert error.value.status_code == 400


def test_day3_subject_and_checkin_page_say_share_once(harness: dict[str, Any]) -> None:
    """Dec 31 copy fix: the subject no longer repeats "post" ("Did you post your first post?")."""
    subject, body, text = service.render_day3(OWNER, setup_document())
    assert subject == service.DAY3_SUBJECT == "Did you share your first post?"
    assert text.startswith(service.DAY3_SUBJECT) and service.DAY3_SUBJECT in body
    page = service.render_checkin(token("posted"))
    assert service.DAY3_SUBJECT in page
    for rendered in (body, text, page):
        assert "post your first post" not in rendered
