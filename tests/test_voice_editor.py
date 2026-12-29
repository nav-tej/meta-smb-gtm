"""Tests for Profile's 'Your voice' editor API, seller-wins precedence, and workspace protection."""

from __future__ import annotations

import copy
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.api.main import app
from src.models.voice import VoiceProfile
from src.services.accounts import AccountSession
from src.services.voice_profile import (
    apply_seller_voice_edit,
    build_voice_profile,
    merge_read_voice_profile,
)

OWNER = "66666666-6666-4000-8000-666666666666"
SAME_ORIGIN = {
    "Origin": "http://localhost",
    "X-Muse-Owner": OWNER,
}


def _account() -> AccountSession:
    return AccountSession(
        user_id=OWNER,
        email="seller@studio.test",
        email_verified=True,
        access_token="tok-voice-edit",
        session_id=None,
    )


def _patch_store(monkeypatch: pytest.MonkeyPatch, initial_doc: dict[str, Any], version: int = 3):
    store: dict[str, Any] = {"document": copy.deepcopy(initial_doc), "version": version}
    account = _account()

    async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = True):
        if request.headers.get("x-test-anon") == "1":
            if require_verified:
                raise HTTPException(status_code=401, detail="Sign in required")
            return None
        return account

    async def fake_load(_acc: AccountSession) -> dict[str, Any]:
        return {
            "document": copy.deepcopy(store["document"]),
            "version": store["version"],
            "owner_id": account.user_id,
        }

    async def fake_save(
        _acc: AccountSession,
        doc: dict[str, Any],
        expected_version: Any = None,
        expected_owner: Any = None,
    ) -> dict[str, Any]:
        store["document"] = copy.deepcopy(doc)
        store["version"] += 1
        return {
            "document": copy.deepcopy(store["document"]),
            "version": store["version"],
            "owner_id": account.user_id,
        }

    for mod in ("src.api.voice", "src.api.accounts", "src.api.seller_memory"):
        monkeypatch.setattr(f"{mod}.resolve_account", fake_resolve)
        monkeypatch.setattr(f"{mod}.load_workspace", fake_load)
        monkeypatch.setattr(f"{mod}.save_workspace", fake_save)
    return store


def test_put_voice_profile_edits_all_fields_and_preserves_extras(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PUT /api/v1/voice/profile persists every VoiceProfile field, additive rules + sign_off,
    origin markers, tone mirror, and unknown extra keys."""
    scanned = build_voice_profile(
        [
            "Just finished fresh stoneware mugs from the kiln! Grab yours today.",
            "Every piece is glazed by hand in sage green. #pottery #ceramics",
        ]
    )
    raw_voice = scanned.model_dump(mode="json")
    raw_voice["future_voice_marker"] = "keep-me"
    store = _patch_store(
        monkeypatch,
        {"preferences": {"taste": {"tone": "warm_story"}}, "voice_profile": raw_voice},
        version=4,
    )

    with TestClient(app) as client:
        get_resp = client.get("/api/v1/voice/profile", headers={"X-Muse-Owner": OWNER})
        assert get_resp.status_code == 200
        assert get_resp.headers["cache-control"] == "no-store"
        get_body = get_resp.json()
        assert get_body["profile"]["tone"] == "warm_story"
        assert get_body["profile"]["field_sources"]["formality"] == "read"
        assert get_body["version"] == 4

        put_resp = client.put(
            "/api/v1/voice/profile",
            headers=SAME_ORIGIN,
            json={
                "tone": "expert_clear",
                "formality": "formal",
                "uses_emojis": False,
                "uses_hashtags": True,
                "caption_length": "short",
                "recurring_words": ["stoneware", "kiln", "Stoneware"],
                "words_to_avoid": ["cheap", "hustle"],
                "phrases_to_avoid": ["game-changer\x07", "don't miss out"],
                "rules": [
                    "Say collectors, not customers",
                    "No exclamation marks\n",
                    "say collectors, not customers",
                ],
                "sign_off": "Warmly, Maya\x00",
                "sample_lines": ["Hand-thrown stoneware fired at cone 10."],
                "edited_fields": ["tone", "formality", "uses_emojis", "rules", "sign_off"],
                "expected_owner": OWNER,
                "expected_version": 4,
            },
        )
        assert put_resp.status_code == 200, put_resp.text
        assert put_resp.headers["cache-control"] == "no-store"
        body = put_resp.json()
        prof = body["profile"]
        assert body["status"] == "saved"
        assert body["version"] == 5
        assert prof["tone"] == "expert_clear"
        assert prof["formality"] == "formal"
        assert prof["uses_emojis"] is False
        assert prof["avg_hashtags"] >= 1
        assert prof["caption_length"] == "short"
        assert prof["recurring_words"] == ["stoneware", "kiln"]
        assert prof["words_to_avoid"] == ["cheap", "hustle"]
        assert prof["phrases_to_avoid"] == ["game-changer", "don't miss out"]
        assert prof["rules"] == ["Say collectors, not customers", "No exclamation marks"]
        assert prof["sign_off"] == "Warmly, Maya"
        assert prof["sample_lines"] == ["Hand-thrown stoneware fired at cone 10."]
        assert prof["field_sources"]["tone"] == "seller"
        assert prof["field_sources"]["formality"] == "seller"
        assert prof["field_sources"]["rules"] == "seller"
        assert prof["field_sources"]["sign_off"] == "seller"

    saved_doc = store["document"]
    assert saved_doc["voice_profile"]["future_voice_marker"] == "keep-me"
    assert saved_doc["preferences"]["taste"]["tone"] == "expert_clear"


def test_put_voice_profile_enforces_limits_auth_csrf_and_version_conflict(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Validation caps rules at 10, rejects unknown tones, blocks cross-site/wrong owner,
    and returns 409 on stale version."""
    _patch_store(monkeypatch, {"voice_profile": {"formality": "casual"}}, version=7)

    with TestClient(app) as client:
        # 1. > 10 rules rejected
        too_many = client.put(
            "/api/v1/voice/profile",
            headers=SAME_ORIGIN,
            json={
                "rules": [f"Rule number {i}" for i in range(11)],
                "expected_owner": OWNER,
                "expected_version": 7,
            },
        )
        assert too_many.status_code == 422

        # 2. Unknown tone rejected
        bad_tone = client.put(
            "/api/v1/voice/profile",
            headers=SAME_ORIGIN,
            json={"tone": "pirate_slang", "expected_owner": OWNER, "expected_version": 7},
        )
        assert bad_tone.status_code == 422

        # 3. Cross-site origin rejected (CSRF)
        cross = client.put(
            "/api/v1/voice/profile",
            headers={"Origin": "https://evil.example", "X-Muse-Owner": OWNER},
            json={"formality": "formal", "expected_owner": OWNER, "expected_version": 7},
        )
        assert cross.status_code == 403

        # 4. Wrong owner rejected (owner mismatch returns 409)
        wrong_owner = client.put(
            "/api/v1/voice/profile",
            headers={"Origin": "http://localhost", "X-Muse-Owner": "other-user"},
            json={"formality": "formal", "expected_owner": "other-user", "expected_version": 7},
        )
        assert wrong_owner.status_code == 409

        # 5. Unauthenticated rejected
        anon = client.put(
            "/api/v1/voice/profile",
            headers={**SAME_ORIGIN, "x-test-anon": "1"},
            json={"formality": "formal", "expected_owner": OWNER, "expected_version": 7},
        )
        assert anon.status_code == 401

        # 6. Stale version returns 409 with server snapshot
        stale = client.put(
            "/api/v1/voice/profile",
            headers=SAME_ORIGIN,
            json={"formality": "formal", "expected_owner": OWNER, "expected_version": 2},
        )
        assert stale.status_code == 409
        assert stale.json()["server_version"] == 7
        assert stale.json()["server_profile"]["formality"] == "casual"


def test_seller_voice_edits_win_over_scans_and_seller_memory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Seller edits always win over fresh page scans (`merge_read_voice_profile`) and cannot
    be overwritten by a stale seller-memory save."""
    initial = build_voice_profile(["Grab our cozy mugs today! ☕ #pottery"])
    edited = apply_seller_voice_edit(
        initial,
        {
            "tone": "direct_offer",
            "formality": "formal",
            "uses_emojis": False,
            "rules": ["No exclamation marks"],
            "sign_off": "Best, Studio Team",
        },
        edited_fields={"tone", "formality", "uses_emojis", "rules", "sign_off"},
    )
    assert edited.field_sources["formality"] == "seller"
    assert edited.field_sources["uses_emojis"] == "seller"

    # A new page scan with casual text and emojis must not clobber seller edits, while
    # untouched read fields (such as sample_lines and recurring_words) still refresh.
    fresh_scan = build_voice_profile(
        [
            "Hey friends! Grab our super chill ceramics and ceramics mugs today! ✨ #ceramics",
            "Wheel-thrown ceramics glazed in speckled oatmeal ready for Friday.",
        ]
    )
    merged = merge_read_voice_profile(edited, fresh_scan)
    assert merged.formality == "formal"
    assert merged.uses_emojis is False
    assert merged.tone == "direct_offer"
    assert merged.rules == ["No exclamation marks"]
    assert merged.sign_off == "Best, Studio Team"
    assert merged.field_sources["formality"] == "seller"
    assert "ceramics" in merged.recurring_words
    assert merged.field_sources["recurring_words"] == "read"

    # A stale PUT /api/v1/seller-memory save also preserves seller-edited voice fields.
    store = _patch_store(
        monkeypatch,
        {
            "preferences": {"goal": "More inquiries"},
            "voice_profile": edited.model_dump(mode="json"),
        },
        version=5,
    )
    with TestClient(app) as client:
        resp = client.put(
            "/api/v1/seller-memory",
            headers={"X-Muse-Owner": OWNER},
            json={
                "expected_version": 5,
                "expected_owner": OWNER,
                "preferences": {"goal": "More bookings"},
                "voice_profile": {"formality": "casual", "uses_emojis": True, "rules": []},
            },
        )
        assert resp.status_code == 200, resp.text
        saved_voice = store["document"]["voice_profile"]
        assert saved_voice["formality"] == "formal"
        assert saved_voice["uses_emojis"] is False
        assert saved_voice["rules"] == ["No exclamation marks"]
        assert saved_voice["sign_off"] == "Best, Studio Team"


def test_workspace_put_preserves_voice_profile_and_cannot_forge_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PUT /api/v1/account/workspace leaves voice_profile as stored (or absent), never letting
    stale client documents overwrite or inject it."""
    stored_voice = {
        "tone": "expert_clear",
        "formality": "formal",
        "rules": ["Say clients, not customers"],
        "sign_off": "Best, Nav",
        "field_sources": {"tone": "seller", "rules": "seller"},
    }
    store = _patch_store(
        monkeypatch,
        {"onboarding": {"business_name": "Studio"}, "voice_profile": stored_voice},
        version=4,
    )
    with TestClient(app) as client:
        # 1. Stale PUT trying to overwrite or omit voice_profile keeps the stored value
        resp = client.put(
            "/api/v1/account/workspace",
            headers=SAME_ORIGIN,
            json={
                "document": {
                    "onboarding": {"business_name": "Studio"},
                    "voice_profile": {"formality": "casual", "rules": ["Forged"]},
                },
                "expected_version": 4,
                "expected_owner": OWNER,
            },
        )
        assert resp.status_code == 200, resp.text
        assert store["document"]["voice_profile"] == stored_voice

        # 2. When voice_profile is absent in stored doc, workspace PUT cannot forge one
        del store["document"]["voice_profile"]
        resp2 = client.put(
            "/api/v1/account/workspace",
            headers=SAME_ORIGIN,
            json={
                "document": {
                    "onboarding": {"business_name": "Studio"},
                    "voice_profile": {"rules": ["Injected"]},
                },
                "expected_version": 5,
                "expected_owner": OWNER,
            },
        )
        assert resp2.status_code == 200, resp2.text
        assert "voice_profile" not in store["document"]


def test_voice_profile_keeps_legacy_freeform_tone_compatible() -> None:
    """Existing stored docs with legacy freeform tones still validate without error."""
    legacy = VoiceProfile.model_validate({"tone": "Warm and grounded", "formality": "casual"})
    assert legacy.tone == "Warm and grounded"
    assert legacy.rules == []
    assert legacy.sign_off is None
