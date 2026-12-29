"""Unit and API tests for Growth Memory Voice P1 (voice_fit.py + /api/v1/voice/feedback + rules)."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.api import voice as voice_api
from src.api.main import app
from src.models.voice import VoiceProfile
from src.services.accounts import AccountSession
from src.services.voice_fit import (
    apply_mechanical_rules,
    detect_repeated_edit_rules,
    extract_posted_sample_lines,
    rank_suggestions,
    score_voice_fit,
)


def _client_with_store(
    monkeypatch: pytest.MonkeyPatch,
    doc: dict[str, Any] | None = None,
) -> tuple[TestClient, dict[str, Any]]:
    store: dict[str, Any] = {
        "owner_id": "voice-u1",
        "version": 4,
        "document": deepcopy(doc or {"voice_profile": {}, "preferences": {}, "campaign_posts": []}),
    }
    session = AccountSession(
        user_id="voice-u1",
        email="owner@studio.test",
        email_verified=True,
        access_token="tok",
        session_id=None,
    )

    async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = False):
        if request.headers.get("x-test-anon") == "1":
            if require_verified:
                raise HTTPException(401, "Sign in required")
            return None
        return session

    async def fake_load(_acc: AccountSession) -> dict[str, Any]:
        return deepcopy(store)

    async def fake_save(
        _acc: AccountSession, next_doc: dict[str, Any], **_kw: Any
    ) -> dict[str, Any]:
        store["document"] = deepcopy(next_doc)
        store["version"] += 1
        return deepcopy(store)

    monkeypatch.setattr(voice_api, "resolve_account", fake_resolve)
    monkeypatch.setattr(voice_api, "load_workspace", fake_load)
    monkeypatch.setattr(voice_api, "save_workspace", fake_save)
    monkeypatch.setattr(voice_api, "trusted_mutation", lambda _req: None)
    return TestClient(app), store


# ---------- voice_fit.py deterministic unit tests ----------


def test_apply_mechanical_rules_swaps_words_and_cleans_punctuation_and_em_dash() -> None:
    profile = VoiceProfile(
        uses_emojis=False,
        avg_hashtags=0,
        rules=[
            "Say clients, not customers",
            "No exclamation marks",
            "Never say hustle",
        ],
        words_to_avoid=["cheap"],
        phrases_to_avoid=["limited time only"],
    )
    cleaned, violations = apply_mechanical_rules(
        "Customers love our new audit — book today! 🎨 #growth",
        profile,
    )
    assert violations == []
    assert cleaned.startswith("Clients love our new audit, book today.")
    assert "customers" not in cleaned.lower()
    assert "!" not in cleaned
    assert "—" not in cleaned
    assert "🎨" not in cleaned
    assert "#growth" not in cleaned


def test_apply_mechanical_rules_flags_avoid_words_phrases_humanizer_and_ban_rules() -> None:
    profile = VoiceProfile(
        rules=["Never say hustle"],
        words_to_avoid=["cheap"],
        phrases_to_avoid=["limited time only"],
    )
    _, v_humanizer = apply_mechanical_rules("We delve into your workflow.", profile)
    assert any("humanizer_banned:delve" in v for v in v_humanizer)

    _, v_avoid = apply_mechanical_rules("A cheap option for limited time only.", profile)
    assert "avoid_word:cheap" in v_avoid
    assert "avoid_phrase:limited time only" in v_avoid

    _, v_ban = apply_mechanical_rules("No more daily hustle for founders.", profile)
    assert "rule_ban:hustle" in v_ban


def test_score_voice_fit_rewards_matching_vocab_length_and_penalizes_violations() -> None:
    profile = VoiceProfile(
        formality="casual",
        avg_sentence_words=10.0,
        uses_emojis=False,
        avg_hashtags=0,
        caption_length="short",
        recurring_words=["stoneware", "kiln", "glaze"],
        words_to_avoid=["luxury"],
    )
    on_voice = "We're pulling fresh stoneware from the kiln with soft ash glaze."
    generic = (
        "Furthermore, this distinguished archival release demonstrates formal refinement "
        "across every surface."
    )
    off_voice = "This luxury stoneware will elevate your space."

    s_on = score_voice_fit(on_voice, profile)
    s_gen = score_voice_fit(generic, profile)
    s_off = score_voice_fit(off_voice, profile)

    assert s_on > s_gen > s_off
    assert s_off <= 0.15


def test_rank_suggestions_combines_voice_fit_and_angle_scores() -> None:
    profile = VoiceProfile(
        formality="neutral",
        avg_sentence_words=10.0,
        recurring_words=["pipeline", "revops", "forecast"],
        words_to_avoid=["bespoke"],
    )
    items = [
        {"id": "s1", "angle": "story_or_why", "text": "Our bespoke tool elevates growth."},
        {
            "id": "s2",
            "angle": "belief_vs_reality",
            "text": "Most pipeline leaks start before your forecast call.",
        },
        {
            "id": "s3",
            "angle": "client_problem",
            "text": "Clean revops pipeline stages keep every forecast clear.",
        },
    ]
    ranked_voice_only = rank_suggestions(items, profile)
    assert ranked_voice_only[0]["id"] in {"s2", "s3"}
    assert ranked_voice_only[-1]["id"] == "s1"

    ranked_with_angles = rank_suggestions(
        items,
        profile,
        angle_scores={"belief_vs_reality": 3.0, "client_problem": -1.0, "story_or_why": 0.0},
    )
    assert ranked_with_angles[0]["id"] == "s2"


def test_detect_repeated_edit_rules_requires_three_distinct_posts_and_respects_declined() -> None:
    posts = [
        {
            "id": f"cp-{i}",
            "posted": True,
            "generated": {
                "hook": "How customers find your work.",
                "caption": "Share with customers.",
            },
            "hook": "How clients find your work.",
            "caption": "Share with clients.",
        }
        for i in range(1, 4)
    ]
    # Only 2 posts should not trigger a rule proposal.
    assert detect_repeated_edit_rules(posts[:2], VoiceProfile()) == []

    # 3 distinct posts propose the rule once.
    proposals = detect_repeated_edit_rules(posts, VoiceProfile())
    assert len(proposals) == 1
    assert proposals[0]["rule"] == "Say clients, not customers"
    assert proposals[0]["count"] == 3
    assert len(proposals[0]["evidence_ids"]) == 3

    # Already saved or previously declined rules are never suggested again.
    assert (
        detect_repeated_edit_rules(posts, VoiceProfile(rules=["Say clients, not customers"])) == []
    )
    assert (
        detect_repeated_edit_rules(
            posts, VoiceProfile(declined_rules=["Say clients, not customers"])
        )
        == []
    )


def test_extract_posted_sample_lines_keeps_rewritten_seller_hooks() -> None:
    posts = [
        {
            "id": "p1",
            "posted": True,
            "generated": {"hook": "Generated opening line here."},
            "hook": "I threw twelve bowls before this glaze sat right.",
        },
        {
            "id": "p2",
            "posted": True,
            "generated": {"hook": "Same opening line."},
            "hook": "Same opening line.",
        },
    ]
    lines = extract_posted_sample_lines(posts, VoiceProfile())
    assert "I threw twelve bowls before this glaze sat right." in lines
    assert "Same opening line." not in lines


# ---------- /api/v1/voice/feedback and /api/v1/voice/rules/decide API tests ----------


def test_voice_feedback_saves_adjustment_sample_line_and_growth_memory_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, store = _client_with_store(monkeypatch)
    headers = {"X-Muse-Owner": "voice-u1"}

    # 1. Shorter adjustment with draft evidence
    r1 = client.post(
        "/api/v1/voice/feedback",
        headers=headers,
        json={
            "choice": "shorter",
            "draft_id": "cpost-101",
            "draft_kind": "campaign_post",
            "expected_owner": "voice-u1",
            "expected_version": 4,
        },
    )
    assert r1.status_code == 200, r1.text
    body1 = r1.json()
    assert body1["version"] == 5
    assert "shorter" in body1["profile"]["adjustments"]
    assert body1["profile"]["feedback_log"][-1]["draft_id"] == "cpost-101"

    learnings = store["document"]["growth_memory"]["learnings"]
    shorter_learning = next(item for item in learnings if item["id"] == "voice-feedback-shorter")
    assert shorter_learning["kind"] == "voice"
    assert shorter_learning["evidence"] == ["cpost-101"]
    assert shorter_learning["confidence"] == "early"

    # 2. Second shorter feedback on another draft upgrades confidence to "repeated"
    r2 = client.post(
        "/api/v1/voice/feedback",
        headers=headers,
        json={
            "choice": "shorter",
            "draft_id": "cpost-102",
            "draft_kind": "campaign_post",
            "expected_owner": "voice-u1",
            "expected_version": 5,
        },
    )
    assert r2.status_code == 200, r2.text
    learnings2 = store["document"]["growth_memory"]["learnings"]
    shorter2 = next(item for item in learnings2 if item["id"] == "voice-feedback-shorter")
    assert shorter2["evidence"] == ["cpost-101", "cpost-102"]
    assert shorter2["confidence"] == "repeated"

    # 3. "sounds_like_me" stores the seller's opening line as a learned sample line
    r3 = client.post(
        "/api/v1/voice/feedback",
        headers=headers,
        json={
            "choice": "sounds_like_me",
            "draft_id": "cpost-103",
            "draft_kind": "campaign_post",
            "sample_line": "Most GTM audits fail when sales and marketing use different stages.",
            "expected_owner": "voice-u1",
            "expected_version": 6,
        },
    )
    assert r3.status_code == 200, r3.text
    assert (
        "Most GTM audits fail when sales and marketing use different stages."
        in r3.json()["profile"]["sample_lines"]
    )
    assert r3.json()["profile"]["field_sources"]["sample_lines"] == "learned"

    # 4. Stale version returns 409
    r_stale = client.post(
        "/api/v1/voice/feedback",
        headers=headers,
        json={"choice": "more_casual", "expected_owner": "voice-u1", "expected_version": 4},
    )
    assert r_stale.status_code == 409


def test_voice_rule_decision_accept_and_decline_persist(monkeypatch: pytest.MonkeyPatch) -> None:
    posts = [
        {
            "id": f"cp-{i}",
            "posted": True,
            "generated": {"hook": "How customers choose a print."},
            "hook": "How collectors choose a print.",
        }
        for i in range(1, 4)
    ]
    client, _store = _client_with_store(
        monkeypatch,
        doc={"voice_profile": {}, "preferences": {}, "campaign_posts": posts},
    )
    headers = {"X-Muse-Owner": "voice-u1"}

    # GET /api/v1/voice/profile surfaces the repeated-edit rule proposal
    g = client.get("/api/v1/voice/profile", headers=headers)
    assert g.status_code == 200
    assert len(g.json()["pending_rules"]) == 1
    proposed_rule = g.json()["pending_rules"][0]["rule"]
    assert proposed_rule == "Say collectors, not customers"

    # Declining remembers it and hides it from pending_rules
    d = client.post(
        "/api/v1/voice/rules/decide",
        headers=headers,
        json={
            "rule": proposed_rule,
            "decision": "decline",
            "expected_owner": "voice-u1",
            "expected_version": 4,
        },
    )
    assert d.status_code == 200, d.text
    assert proposed_rule in d.json()["profile"]["declined_rules"]
    assert d.json()["pending_rules"] == []

    # Accepting adds the rule with source "learned" and removes from declined_rules
    a = client.post(
        "/api/v1/voice/rules/decide",
        headers=headers,
        json={
            "rule": proposed_rule,
            "decision": "accept",
            "expected_owner": "voice-u1",
            "expected_version": 5,
        },
    )
    assert a.status_code == 200, a.text
    assert proposed_rule in a.json()["profile"]["rules"]
    assert proposed_rule not in a.json()["profile"]["declined_rules"]
    assert a.json()["profile"]["field_sources"]["rules"] == "learned"


def test_voice_feedback_strips_competitor_only_id_and_handles_save_409_race(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi import HTTPException

    doc = {
        "voice_profile": {"tone": "expert_clear"},
        "preferences": {
            "profile_meta": {
                "research": {
                    "similar_businesses": [{"id": "sim-only", "name": "Peer", "verified": True}]
                }
            }
        },
    }
    client, store = _client_with_store(monkeypatch, doc=doc)
    headers = {"X-Muse-Owner": "voice-u1"}

    # Competitor-only ID must not be stored as seller voice evidence in growth_memory.
    r = client.post(
        "/api/v1/voice/feedback",
        headers=headers,
        json={
            "choice": "shorter",
            "draft_id": "sim-only",
            "draft_kind": "draft",
            "expected_owner": "voice-u1",
            "expected_version": 4,
        },
    )
    assert r.status_code == 200, r.text
    learnings = store["document"]["growth_memory"]["learnings"]
    shorter = next(item for item in learnings if item["id"] == "voice-feedback-shorter")
    assert shorter["evidence"] == []

    # Concurrent DB save race raising HTTPException(409) returns structured 409 with server_version.
    async def _race_save(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        store["version"] = 9
        raise HTTPException(status_code=409, detail="Workspace conflict")

    monkeypatch.setattr(voice_api, "save_workspace", _race_save)
    r_race = client.post(
        "/api/v1/voice/feedback",
        headers=headers,
        json={
            "choice": "more_casual",
            "expected_owner": "voice-u1",
            "expected_version": 5,
        },
    )
    assert r_race.status_code == 409
    assert r_race.json()["server_version"] == 9
    assert "server_profile" in r_race.json()
