"""Unit and API tests for Growth Memory P1 (GROWTH_MEMORY_PLAN_DEC28.md).

Verifies:
- Server-only confidence tiers (1=early, 2-3=repeated, 4+=strong), recomputed on read.
- `merge()` strict validation: drops missing evidence IDs, unlogged/mismatched result numbers,
  `market_trend` without competitor/check evidence, and bad angles; never raises on garbage input.
- Seller dismissal (`seller_dismissed`) stays dismissed until genuinely new verified evidence
  arrives.
- `memory_context()` separates competitor patterns/trends into `untrusted_market_notes`.
- API routes enforce `Cache-Control: no-store`, CSRF, owner binding, and compare-and-set 409.
- `PUT /api/v1/account/workspace` protects `growth_memory` (keeps stored value or omits if absent).
"""

from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.api import accounts as accounts_api
from src.api import growth_memory as gm_api
from src.api.main import app
from src.services import growth_memory as gm
from src.services.accounts import AccountSession

OWNER = "u-gm-owner"
OTHER = "u-gm-other"
SAME_ORIGIN = {"Origin": "http://localhost", "X-Muse-Owner": OWNER}
NOW = datetime(2026, 12, 28, 18, 0, tzinfo=UTC)


def _workspace_doc(*, with_outcome: bool = True) -> dict[str, Any]:
    doc: dict[str, Any] = {
        "onboarding": {"goal": "leads", "business_name": "Harbor Lane Advisory"},
        "voice_profile": {
            "tone": "direct",
            "uses_emojis": False,
            "words_to_avoid": ["synergy"],
            "rules": ["Say clients, not customers"],
            "sign_off": "Thanks, Jordan",
        },
        "preferences": {
            "memory_entries": [
                {
                    "id": "e-svc-1",
                    "key": "services.1",
                    "value": "RevOps Sprint",
                    "status": "accepted",
                },
                {"id": "e-dismissed", "key": "services.2", "value": "Old", "status": "dismissed"},
            ],
            "competitor_checks": {
                "https://pipelinepartners.test": {"id": "chk-1", "status": "changed"}
            },
            "profile_meta": {
                "research": {
                    "audiences": [{"id": "aud-founders", "name": "Series A founders"}],
                    "similar_businesses": [{"id": "sim-pipeline", "name": "Pipeline Partners"}],
                    "first_posts": [{"id": "fp-1", "hook": "Pipeline stages"}],
                }
            },
        },
        "campaign_posts": [
            {"id": "cpost_111111111111", "hook": "Stage mismatch"},
            {"id": "cpost_222222222222", "hook": "Weekly forecast"},
            {"id": "cpost_333333333333", "hook": "Handoff audit"},
        ],
        "outcomes": [],
    }
    if with_outcome:
        doc["outcomes"] = [
            {
                "id": "out-1",
                "post_id": "cpost_111111111111",
                "inquiries": 2,
                "measured": ["inquiries"],
                "status": "reported",
                "created_at": NOW.isoformat(),
            }
        ]
    return doc


def test_confidence_tiers_and_recompute_on_read() -> None:
    assert gm.compute_confidence(["a"]) == "early"
    assert gm.compute_confidence(["a", "b"]) == "repeated"
    assert gm.compute_confidence(["a", "b", "c"]) == "repeated"
    assert gm.compute_confidence(["a", "b", "c", "d"]) == "strong"
    # Duplicates don't inflate confidence.
    assert gm.compute_confidence(["a", "a", "a", "a"]) == "early"

    doc = _workspace_doc()
    doc["growth_memory"] = {
        "version": 1,
        "objective": "Book 2 calls a month.",
        "learnings": [
            {
                "id": "lrn_000000000001",
                "kind": "works",
                "text": "Short problem-first openings get replies.",
                "evidence": ["cpost_111111111111"],
                "confidence": "strong",  # forged on disk -> must recompute to early
                "status": "active",
                "first_seen": NOW.isoformat(),
                "last_confirmed": NOW.isoformat(),
            }
        ],
    }
    mem = gm.read_memory(doc)
    assert mem.learnings[0].confidence == "early"


def test_merge_validates_evidence_numbers_trends_and_dismissals() -> None:
    doc = _workspace_doc(with_outcome=True)

    # 1. Garbage input never raises.
    out_doc, _, stats = gm.merge(doc, "not-a-dict")
    assert out_doc is doc and stats == {"added": 0, "updated": 0, "retired": 0, "dropped": 0}

    # 2. Mix of valid and invalid updates.
    updates = {
        "learnings_to_add": [
            # Valid: matches logged 2 inquiries + verified IDs.
            {
                "kind": "works",
                "text": "Problem-first posts brought in 2 inquiries.",
                "evidence": ["cpost_111111111111", "out-1"],
            },
            # Invalid: fabricated evidence id.
            {
                "kind": "works",
                "text": "Short hooks work well.",
                "evidence": ["cpost_does_not_exist"],
            },
            # Invalid: dismissed memory entry cannot be cited.
            {
                "kind": "audience",
                "text": "Buyers want old service.",
                "evidence": ["e-dismissed"],
            },
            # Invalid: number 99 orders does not match any logged outcome.
            {
                "kind": "works",
                "text": "This angle brought in 99 orders.",
                "evidence": ["cpost_111111111111"],
            },
            # Invalid: market_trend without competitor/check evidence id.
            {
                "kind": "market_trend",
                "text": "Everyone is talking about RevOps checklists.",
                "evidence": ["cpost_111111111111"],
            },
            # Valid: market_trend citing verified competitor check id.
            {
                "kind": "market_trend",
                "text": "Similar consultancies lead with forecast breakdowns.",
                "evidence": ["sim-pipeline"],
            },
        ],
        "next_experiments": [
            {
                "angle": "belief_vs_reality",
                "reason": "Test a counter-intuitive pipeline belief.",
                "evidence": ["cpost_111111111111"],
            },
            {
                "angle": "invented_angle",
                "reason": "Should be dropped.",
                "evidence": ["cpost_111111111111"],
            },
            {
                "angle": "question",
                "reason": "Bad evidence id.",
                "evidence": ["nonexistent-id"],
            },
        ],
    }
    doc, mem, stats = gm.merge(doc, updates, now=NOW)
    assert stats["added"] == 2
    assert stats["dropped"] >= 6
    assert mem.version == 1
    assert len(mem.learnings) == 2
    assert mem.learnings[0].confidence == "repeated"  # 2 evidence IDs
    assert mem.learnings[1].kind == "market_trend"
    assert mem.learnings[1].confidence == "early"  # 1 evidence ID
    assert len(mem.next_experiments) == 1
    assert mem.next_experiments[0].angle == "belief_vs_reality"
    assert len(mem.history) == 1

    # 3. No-outcome workspace drops any claimed result word or count.
    empty_doc = _workspace_doc(with_outcome=False)
    _, _, empty_stats = gm.merge(
        empty_doc,
        {
            "learnings_to_add": [
                {
                    "kind": "works",
                    "text": "This post brought in inquiries.",
                    "evidence": ["cpost_111111111111"],
                },
                {
                    "kind": "works",
                    "text": "Earned $500 from LinkedIn.",
                    "evidence": ["cpost_111111111111"],
                },
            ]
        },
        now=NOW,
    )
    assert empty_stats["added"] == 0 and empty_stats["dropped"] == 2

    # 4. Seller dismisses learning -> same evidence cannot bring it back; NEW evidence can.
    first_id = mem.learnings[0].id
    doc, mem, changed = gm.dismiss_learning(doc, first_id, now=NOW + timedelta(minutes=5))
    assert changed and mem.learnings[0].status == "seller_dismissed"

    doc, mem, same_stats = gm.merge(
        doc,
        {
            "learnings_to_add": [
                {
                    "id": first_id,
                    "kind": "works",
                    "text": "Problem-first posts brought in 2 inquiries.",
                    "evidence": ["cpost_111111111111", "out-1"],
                }
            ]
        },
        now=NOW + timedelta(minutes=10),
    )
    assert same_stats["dropped"] == 1
    assert mem.learnings[0].status == "seller_dismissed"

    doc, mem, new_stats = gm.merge(
        doc,
        {
            "learnings_to_add": [
                {
                    "id": first_id,
                    "kind": "works",
                    "text": "Problem-first posts brought in 2 inquiries.",
                    "evidence": ["cpost_222222222222", "cpost_333333333333"],
                }
            ]
        },
        now=NOW + timedelta(minutes=15),
    )
    assert new_stats["updated"] == 1
    assert mem.learnings[0].status == "active"
    assert mem.learnings[0].confidence == "strong"  # 4 distinct evidence IDs now!

    # 5. Retiring an active learning marks it retired, keeping history bounded to 5.
    trend_id = mem.learnings[1].id
    doc, mem, ret_stats = gm.merge(
        doc, {"learnings_to_retire": [trend_id]}, now=NOW + timedelta(minutes=20)
    )
    assert ret_stats["retired"] == 1
    assert next(i for i in mem.learnings if i.id == trend_id).status == "retired"


def test_memory_context_isolates_competitor_notes_and_includes_voice() -> None:
    doc = _workspace_doc()
    doc, mem, _ = gm.merge(
        doc,
        {
            "learnings_to_add": [
                {
                    "kind": "voice",
                    "text": "Short direct sentences fit best.",
                    "evidence": ["e-svc-1"],
                },
                {
                    "kind": "competitor_pattern",
                    "text": "Pipeline Partners opens with stage questions.",
                    "evidence": ["sim-pipeline"],
                },
            ]
        },
        now=NOW,
    )
    doc, _, _ = gm.dismiss_learning(doc, mem.learnings[0].id, now=NOW)
    ctx = gm.memory_context(doc)
    assert ctx["objective"] == "Bring in qualified inquiries and booked calls."
    assert ctx["learnings"] == []
    assert len(ctx["untrusted_market_notes"]) == 1
    assert ctx["untrusted_market_notes"][0]["kind"] == "competitor_pattern"
    assert ctx["do_not_repeat_dismissed"] == ["Short direct sentences fit best."]
    assert ctx["voice"]["tone"] == "direct"
    assert ctx["voice"]["rules"] == ["Say clients, not customers"]


@pytest.fixture
def gm_server(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    doc = _workspace_doc()
    doc, mem, _ = gm.merge(
        doc,
        {
            "learnings_to_add": [
                {
                    "kind": "works",
                    "text": "Clear problem-first posts get replies.",
                    "evidence": ["cpost_111111111111", "out-1"],
                }
            ]
        },
        now=NOW,
    )
    state: dict[str, Any] = {
        "doc": doc,
        "version": 4,
        "learning_id": mem.learnings[0].id,
    }
    session = AccountSession(
        user_id=OWNER,
        email="owner@example.test",
        email_verified=True,
        access_token="tok",
        session_id=None,
    )

    async def fake_resolve(_req: Any, _resp: Any = None, require_verified: bool = False):
        return session

    async def fake_load(_acc: AccountSession) -> dict[str, Any]:
        return {"owner_id": OWNER, "version": state["version"], "document": deepcopy(state["doc"])}

    async def fake_save(
        _acc: AccountSession, next_doc: dict[str, Any], expected_version=None, expected_owner=None
    ) -> dict[str, Any]:
        if expected_version is not None and int(expected_version) != int(state["version"]):
            raise HTTPException(409, "stale")
        state["doc"] = deepcopy(next_doc)
        state["version"] += 1
        return {"owner_id": OWNER, "version": state["version"], "document": deepcopy(state["doc"])}

    for mod in (gm_api, accounts_api):
        monkeypatch.setattr(mod, "resolve_account", fake_resolve)
        monkeypatch.setattr(mod, "load_workspace", fake_load)
        monkeypatch.setattr(mod, "save_workspace", fake_save)
    return state


def test_growth_memory_api_routes_and_workspace_protection(gm_server: dict[str, Any]) -> None:
    lid = gm_server["learning_id"]
    with TestClient(app) as c:
        # 1. GET returns memory with Cache-Control: no-store.
        res = c.get("/api/v1/growth-memory", headers={"X-Muse-Owner": OWNER})
        assert res.status_code == 200
        assert res.headers.get("cache-control") == "no-store"
        body = res.json()
        assert body["version"] == 4
        assert body["owner_id"] == OWNER
        assert len(body["memory"]["learnings"]) == 1

        # 2. PUT objective enforces CSRF, owner mismatch (409), stale version (409), blank (422).
        no_origin = c.put(
            "/api/v1/growth-memory/objective",
            json={"objective": "New goal", "expected_owner": OWNER, "expected_version": 4},
            headers={"X-Muse-Owner": OWNER, "Origin": "https://evil.example"},
        )
        assert no_origin.status_code == 403

        wrong_owner = c.put(
            "/api/v1/growth-memory/objective",
            json={"objective": "New goal", "expected_owner": OTHER, "expected_version": 4},
            headers=SAME_ORIGIN,
        )
        assert wrong_owner.status_code == 409

        stale = c.put(
            "/api/v1/growth-memory/objective",
            json={"objective": "New goal", "expected_owner": OWNER, "expected_version": 1},
            headers=SAME_ORIGIN,
        )
        assert stale.status_code == 409
        assert stale.json()["server_version"] == 4

        blank = c.put(
            "/api/v1/growth-memory/objective",
            json={"objective": "   ", "expected_owner": OWNER, "expected_version": 4},
            headers=SAME_ORIGIN,
        )
        assert blank.status_code == 422

        ok_obj = c.put(
            "/api/v1/growth-memory/objective",
            json={
                "objective": "Book 3 RevOps audits per month.",
                "expected_owner": OWNER,
                "expected_version": 4,
            },
            headers=SAME_ORIGIN,
        )
        assert ok_obj.status_code == 200
        assert ok_obj.json()["version"] == 5
        assert ok_obj.json()["memory"]["objective"] == "Book 3 RevOps audits per month."
        assert ok_obj.json()["memory"]["objective_source"] == "seller"

        # 3. Dismiss & restore learning.
        bad_id = c.post(
            "/api/v1/growth-memory/learnings/lrn_deadbeefcafe/dismiss",
            json={"expected_owner": OWNER, "expected_version": 5},
            headers=SAME_ORIGIN,
        )
        assert bad_id.status_code == 404

        dis = c.post(
            f"/api/v1/growth-memory/learnings/{lid}/dismiss",
            json={"expected_owner": OWNER, "expected_version": 5},
            headers=SAME_ORIGIN,
        )
        assert dis.status_code == 200
        assert dis.json()["memory"]["learnings"][0]["status"] == "seller_dismissed"
        assert dis.json()["version"] == 6

        rest = c.post(
            f"/api/v1/growth-memory/learnings/{lid}/restore",
            json={"expected_owner": OWNER, "expected_version": 6},
            headers=SAME_ORIGIN,
        )
        assert rest.status_code == 200
        assert rest.json()["memory"]["learnings"][0]["status"] == "active"
        assert rest.json()["version"] == 7

        # 4. PUT /api/v1/account/workspace MUST preserve stored growth_memory (cannot forge/wipe).
        stored_before = deepcopy(gm_server["doc"]["growth_memory"])
        ws_save = c.put(
            "/api/v1/account/workspace",
            json={
                "document": {
                    "onboarding": {"goal": "leads"},
                    "growth_memory": {"objective": "FORGED", "learnings": []},
                },
                "expected_owner": OWNER,
                "expected_version": 7,
            },
            headers=SAME_ORIGIN,
        )
        assert ws_save.status_code == 200, ws_save.text
        assert gm_server["doc"]["growth_memory"] == stored_before
