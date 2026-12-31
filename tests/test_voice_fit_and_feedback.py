"""Unit and API tests for Growth Memory Voice P1 (voice_fit.py + /api/v1/voice/feedback + rules)."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.api import growth_memory as memory_api
from src.api import voice as voice_api
from src.api.main import app
from src.models.growth_memory import GrowthMemory
from src.models.voice import VoiceProfile
from src.services import growth_memory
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

    for api in (voice_api, memory_api):
        monkeypatch.setattr(api, "resolve_account", fake_resolve)
        monkeypatch.setattr(api, "load_workspace", fake_load)
        monkeypatch.setattr(api, "save_workspace", fake_save)
        monkeypatch.setattr(api, "trusted_mutation", lambda _req: None)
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
    client, store = _client_with_store(
        monkeypatch,
        doc={"campaign_posts": [{"id": f"cpost-{i}"} for i in (101, 102, 103)]},
    )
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
    (shorter_learning,) = learnings
    assert shorter_learning["id"] == "voice-feedback-shorter"
    assert "shorter" in shorter_learning["text"]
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
    (shorter2,) = learnings2
    assert shorter2["id"] == shorter_learning["id"]
    assert shorter2["evidence"] == ["cpost-102", "cpost-101"]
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

    memory = GrowthMemory.model_validate(store["document"]["growth_memory"])
    assert memory.version == 3
    assert [entry.version for entry in memory.history] == [1, 2, 3]
    assert [entry.active_count for entry in memory.history] == [1, 1, 2]
    assert memory.learnings[1].evidence == ["cpost-103"]
    assert memory.learnings[1].kind == "voice"
    assert memory.updated_at == r3.json()["profile"]["feedback_log"][-1]["at"]

    # 4. Stale version returns 409
    r_stale = client.post(
        "/api/v1/voice/feedback",
        headers=headers,
        json={"choice": "more_casual", "expected_owner": "voice-u1", "expected_version": 4},
    )
    assert r_stale.status_code == 409
    assert store["document"]["growth_memory"]["version"] == 3


def _post_shorter(client: TestClient, kind: str, draft_id: str | None) -> None:
    response = client.post(
        "/api/v1/voice/feedback",
        headers={"X-Muse-Owner": "voice-u1"},
        json={"choice": "shorter", "draft_kind": kind, "draft_id": draft_id},
    )
    assert response.status_code == 200, response.text
    profile = response.json()["profile"]
    assert "shorter" in profile["adjustments"]
    assert profile["feedback_log"][-1]["choice"] == "shorter"


@pytest.mark.parametrize(
    ("kind", "draft_id"),
    [
        ("draft", None),
        ("draft", ""),
        ("draft", "   "),
        ("campaign_post", "another-owner"),
        ("campaign_post", "duplicate"),
        ("campaign_post", "peer"),
        ("draft", "sample-post"),
        ("campaign_post", "own-post\n"),
        ("campaign_post", "own-setup"),
        ("setup_post", "own-post"),
        ("suggestion", "own-post"),
        ("draft", "own-suggestion"),
        ("draft", "own-audience"),
        ("draft", "own-result"),
    ],
)
def test_unverified_draft_saves_voice_without_learning(
    monkeypatch: pytest.MonkeyPatch, kind: str, draft_id: str | None
) -> None:
    client, store = _client_with_store(
        monkeypatch,
        doc={
            "campaign_posts": [{"id": "own-post"}, {"id": "duplicate"}, {"id": "peer"}],
            "preferences": {
                "profile_meta": {
                    "research": {
                        "first_posts": [{"id": "own-setup"}, {"id": "duplicate"}],
                        "similar_businesses": [{"id": "peer", "verified": True}],
                        "audiences": [{"id": "own-audience"}],
                    }
                }
            },
            # Even an ID that qualifies as other seller evidence must uniquely identify a draft.
            "post_suggestions": [{"id": "own-suggestion"}, {"id": "duplicate"}],
            "outcomes": [{"id": "own-result", "post_id": "own-post", "sales": 1}],
        },
    )
    _post_shorter(client, kind, draft_id)
    doc = store["document"]
    assert "growth_memory" not in doc
    assert doc["voice_profile"]["feedback_log"][0]["draft_kind"] == kind
    assert "shorter" in doc["voice_profile"]["adjustments"]


@pytest.mark.parametrize("legacy_id", [False, True])
def test_voice_dismissal_requires_a_different_owner_post(
    monkeypatch: pytest.MonkeyPatch, legacy_id: bool
) -> None:
    research = {"first_posts": [{"id": "new-post"}], "past_posts": [{"id": "prior-post"}]}
    client, store = _client_with_store(
        monkeypatch,
        doc={
            "preferences": {
                "profile_meta": {"research": research},
                "memory_entries": [{"id": "card", "status": "accepted"}],
            }
        },
    )
    _post_shorter(client, "setup_post", "prior-post")
    learning = store["document"]["growth_memory"]["learnings"][0]
    # A dismissal of an existing pre-integration learning must also be honored.
    if legacy_id:
        learning["id"] = "lrn_early_writer"
    response = client.post(
        f"/api/v1/growth-memory/learnings/{learning['id']}/dismiss",
        headers={"X-Muse-Owner": "voice-u1"},
        json={"expected_version": store["version"]},
    )
    assert response.status_code == 200, response.text
    dismissed = GrowthMemory.model_validate(response.json()["memory"])
    assert dismissed.learnings[0].status == "seller_dismissed"
    # Model updates cannot submit a vote, even with a valid seller card or another real draft.
    doc = store["document"]
    for evidence in ("card", "new-post"):
        forged = {"kind": "voice", "text": learning["text"], "evidence": [evidence]}
        merged, _, stats = growth_memory.merge(doc, {"learnings_to_add": [forged]})
        assert merged is doc and stats["dropped"] == 1
    _post_shorter(client, "setup_post", "prior-post")
    _post_shorter(client, "setup_post", "unknown-post")
    assert store["document"]["growth_memory"] == dismissed.model_dump(mode="json")
    assert len(store["document"]["voice_profile"]["feedback_log"]) == 3

    _post_shorter(client, "setup_post", "new-post")
    memory = GrowthMemory.model_validate(store["document"]["growth_memory"])
    assert memory.version == dismissed.version + 1
    assert [entry.active_count for entry in memory.history] == [1, 0, 1]
    (restored,) = memory.learnings
    assert restored.id == learning["id"]
    assert restored.status == "active"
    assert restored.dismissed_at is None
    assert restored.evidence == ["new-post", "prior-post"]
    assert restored.confidence == "repeated"


@pytest.mark.parametrize("legacy_id", [False, True])
def test_feedback_recovers_when_original_draft_ages_out(
    monkeypatch: pytest.MonkeyPatch, legacy_id: bool
) -> None:
    client, store = _client_with_store(
        monkeypatch, doc={"campaign_posts": [{"id": "old-post"}, {"id": "new-post"}]}
    )
    _post_shorter(client, "campaign_post", "old-post")
    doc = store["document"]
    (old,) = doc["growth_memory"]["learnings"]
    if legacy_id:
        old["id"] = "lrn_early_writer"
    doc["campaign_posts"].pop(0)
    assert growth_memory.memory_context(doc)["learnings"] == []
    _post_shorter(client, "campaign_post", "new-post")
    (updated,) = growth_memory.read_memory(store["document"]).learnings
    assert updated.id == old["id"]
    assert updated.first_seen == old["first_seen"]
    assert updated.status == "active"
    assert updated.evidence == ["new-post"]
    assert updated.confidence == "early"


def test_generated_updates_cannot_create_replace_or_retire_a_vote(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, store = _client_with_store(monkeypatch, doc={"campaign_posts": [{"id": "p1"}]})
    _post_shorter(client, "campaign_post", "p1")
    doc = store["document"]
    (vote,) = doc["growth_memory"]["learnings"]
    forged = {"kind": "voice", "text": vote["text"], "evidence": ["p1"]}
    blank = {"campaign_posts": doc["campaign_posts"]}
    assert growth_memory.merge(blank, {"learnings_to_add": [forged]})[0] is blank
    vote["id"] = "lrn_early_writer"
    update = {
        "learnings_to_retire": [vote["id"]],
        "learnings_to_add": [{**forged, "id": vote["id"], "text": "A different preference."}],
    }
    merged, _, stats = growth_memory.merge(doc, update)
    assert merged is doc and stats["dropped"] == 2


def test_voice_feedback_at_memory_limit_preserves_active_and_dismissed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stamp = "2026-12-20T00:00:00+00:00"
    phrases = [
        f"{adj} {noun}"
        for adj in ("natural", "warm", "bright", "soft", "muted")
        for noun in ("print", "shade", "color", "texture", "ink", "glaze")
    ]
    learnings = [
        {
            "id": f"rule-{i}",
            "kind": "voice",
            "text": f"Use the phrase {phrase}.",
            "evidence": ["own-post"],
            "first_seen": stamp,
            "last_confirmed": stamp,
            "status": "seller_dismissed" if i == 0 else "active",
        }
        for i, phrase in enumerate(phrases)
    ]
    memory = {"version": 12, "objective": "Find more collectors.", "learnings": learnings}
    client, store = _client_with_store(
        monkeypatch,
        doc={"campaign_posts": [{"id": "own-post"}], "growth_memory": memory},
    )
    _post_shorter(client, "campaign_post", "own-post")
    assert store["document"]["growth_memory"] == memory
    store["document"]["growth_memory"]["learnings"][1]["status"] = "retired"
    _post_shorter(client, "campaign_post", "own-post")
    updated = GrowthMemory.model_validate(store["document"]["growth_memory"])
    assert len(updated.learnings) == 30
    assert updated.version == 13
    assert updated.objective == memory["objective"]
    assert updated.learnings[0].status == "seller_dismissed"
    assert "rule-1" not in {item.id for item in updated.learnings}
    assert updated.learnings[-1].evidence == ["own-post"]
    assert updated.history[-1].active_count == 29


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
    assert "growth_memory" not in store["document"]
    assert "shorter" in store["document"]["voice_profile"]["adjustments"]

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
