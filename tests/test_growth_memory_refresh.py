"""Tests for Growth Memory P2 paid weekly/biweekly refresh and weekly email section.

All tests are offline (zero paid Muse calls, zero real emails, zero hosted SQL).
Verifies:
- Strictly gated off by default (`GROWTH_MEMORY_LIVE=false`).
- Free/trial accounts never trigger a refresh or usage-meter reservation.
- Weekly (7d default) and biweekly (14d) cadence gating.
- Skips with zero Muse calls and zero usage-meter reservations when no new evidence arrived.
- Passes only new evidence (outcomes, posted/skipped posts, changed watched sites) since last
  refresh, with output capped at 2,000 tokens and reserved/settled through `usage_meter`.
- Validates `memory_updates` via `growth_memory.merge` (drops fabricated claims/IDs) and
  validates proposed hook concepts via `post_suggestions.validate` (drops avoid words,
  invented numbers, em dashes), storing valid ones marked `experiment: True`.
- Weekly email renders HTML-escaped "What we learned" + "Next test" when active memory exists,
  and omits the section cleanly when empty or in sample mode.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

from src.clients import meta, supabase
from src.config import Settings, get_settings
from src.models.voice import VoiceProfile
from src.services import (
    campaigns,
    digest_email,
    growth_memory,
    growth_memory_refresh,
    usage_meter,
    weekly_plan_email,
)

NOW = datetime(2026, 12, 29, 15, 0, tzinfo=UTC)


class _ScriptedClient:
    spark_model = "meta-muse-spark-test"

    def __init__(self, payload: dict[str, Any], *, cached: bool = False) -> None:
        self.payload = payload
        self.cached = cached
        self.calls: list[dict[str, Any]] = []

    async def chat_structured(
        self,
        *,
        messages: list[dict[str, str]],
        response_model: type[Any],
        max_output_tokens: int = 2000,
        **_kwargs: Any,
    ) -> Any:
        if self.cached:
            meta.note_cache_hit("chat")
        else:
            await usage_meter.reserve_provider("chat", "muse-spark-1.3", 1000)
            meta._note_provider_call("chat")
        self.calls.append(
            {
                "messages": messages,
                "response_model": response_model.__name__,
                "max_output_tokens": max_output_tokens,
            }
        )
        return response_model.model_validate(self.payload)


class _RefreshStore:
    """Stand in for Supabase at the RPC boundary, leaving real usage metering in place."""

    def __init__(self) -> None:
        self.plan: str | None = "starter"
        self.operation_id = str(uuid4())
        self.events: list[str] = []
        self.identities: list[tuple[str, str]] = []
        self.save_error: BaseException | None = None
        self.saved: dict[str, Any] = {"allowed": True, "version": 6}

    async def rpc(self, name: str, params: dict[str, Any]) -> dict[str, Any]:
        if name == "muse_begin_operation":
            self.events.append("authorize")
            assert re.fullmatch(r"[a-f0-9]{64}", params["p_ip_hash"])
            assert params["p_session_id"] is None
            assert UUID(params["p_request_id"]).version == 4
            self.identities.append((params["p_user_id"], params["p_ip_hash"]))
            return {"allowed": True, "operation_id": self.operation_id, "plan": self.plan}
        if name == "muse_save_workspace":
            self.events.append("save")
            assert params["p_user_id"] == self.identities[-1][0] == usage_meter.current_user_id()
            assert params["p_expected_version"] == 5
            assert params["p_document"]["growth_memory"]["last_refreshed_at"]
            if self.save_error:
                raise self.save_error
            return self.saved
        assert params["p_operation_id"] == self.operation_id
        if name == "muse_reserve_provider":
            self.events.append("reserve")
            assert usage_meter.current_user_id() == self.identities[-1][0]
            return {"allowed": True}
        assert name == "muse_finish_operation"
        self.events.append("finish:" + params["p_status"])
        return {"allowed": True, "status": params["p_status"]}


@pytest.fixture
def refresh_store(monkeypatch: pytest.MonkeyPatch) -> Iterator[_RefreshStore]:
    store = _RefreshStore()
    monkeypatch.setattr(supabase, "get_supabase_client", lambda: store)
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("GROWTH_MEMORY_LIVE", "true")
    get_settings.cache_clear()
    try:
        yield store
    finally:
        get_settings.cache_clear()


def _paid_workspace_doc(*, last_refreshed_at: str | None = None) -> dict[str, Any]:
    return {
        "onboarding": {
            "business_name": "Harbor Advisory",
            "business_type": "services",
            "creator_kind": "services",
            "goal": "leads",
        },
        "voice_profile": VoiceProfile(
            formality="neutral",
            uses_emojis=False,
            words_to_avoid=["synergy"],
            recurring_words=["pipeline", "handoffs"],
        ).model_dump(mode="json"),
        "preferences": {
            "memory_entries": [
                {
                    "id": "e1",
                    "key": "services.1",
                    "title": "Fractional RevOps Sprint",
                    "value": "Six-week pipeline cleanup for B2B SaaS teams.",
                    "status": "accepted",
                    "source_url": "https://harbor.example/services",
                }
            ],
            "profile_meta": {
                "research": {
                    "offer": {
                        "title": "Fractional RevOps Sprint",
                        "source_url": "https://harbor.example/services",
                    },
                    "audiences": [
                        {
                            "id": "aud-founders",
                            "name": "Seed SaaS founders",
                            "what_to_make": "Share stage teardown",
                            "why_they_buy": "Clean pipeline handoffs",
                            "where_they_are": "LinkedIn",
                        }
                    ],
                }
            },
        },
        "campaigns": [
            {
                "id": "cmp_111111111111",
                "audience_id": "aud-founders",
                "audience_name": "Seed SaaS founders",
                "offer_ref": "Fractional RevOps Sprint",
                "channel": "linkedin",
                "goal": "leads",
                "weekly_minutes": 30,
                "status": "active",
                "request_id": "req-cmp-1",
                "created_at": (NOW - timedelta(days=14)).isoformat(),
                "updated_at": (NOW - timedelta(days=14)).isoformat(),
            }
        ],
        "campaign_posts": [
            {
                "id": "cpost_aaaaaaaaaaaa",
                "campaign_id": "cmp_111111111111",
                "audience_id": "aud-founders",
                "offer_ref": "Fractional RevOps Sprint",
                "channel": "linkedin",
                "goal": "leads",
                "cell_id": "linkedin.post.leads",
                "structure_id": "problem-change-lesson",
                "angle": "client_problem",
                "status": "posted",
                "hook": "Sales and marketing disagree on qualified stages.",
                "edited_share": 0.15,
                "created_at": (NOW - timedelta(days=4)).isoformat(),
                "posted_at": (NOW - timedelta(days=3)).isoformat(),
            }
        ],
        "outcomes": [
            {
                "id": "out-new-1",
                "post_id": "cpost_aaaaaaaaaaaa",
                "campaign_id": "cmp_111111111111",
                "channel": "linkedin",
                "inquiries": 2,
                "measured": ["inquiries"],
                "status": "reported",
                "created_at": (NOW - timedelta(days=1)).isoformat(),
            }
        ],
        "growth_memory": {
            "version": 1,
            "objective": "Book 3 founder audits a month.",
            "objective_source": "seller",
            "updated_at": (NOW - timedelta(days=10)).isoformat(),
            "last_refreshed_at": last_refreshed_at,
        },
    }


@pytest.mark.asyncio
async def test_refresh_gates_flag_plan_cadence_and_no_new_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _ScriptedClient({"memory_updates": {}, "hook_concepts": []})
    doc = _paid_workspace_doc()
    meter_calls: list[str] = []

    async def _fake_auth(**_kwargs: Any) -> str:
        meter_calls.append("auth")
        return "op-1"

    monkeypatch.setattr(growth_memory_refresh.usage_meter, "authorize_operation", _fake_auth)

    # 1. Default flag off -> skipped with 0 calls.
    get_settings.cache_clear()
    res_off = await growth_memory_refresh.run_paid_refresh(
        "u-paid-1",
        doc,
        plan="starter",
        expected_version=5,
        client=client,
        now=NOW,  # type: ignore[arg-type]
    )
    assert res_off.status == "skipped" and res_off.reason == "flag_off"
    assert client.calls == [] and meter_calls == []

    # Turn flag on for remaining gate tests.
    monkeypatch.setenv("GROWTH_MEMORY_LIVE", "true")
    get_settings.cache_clear()
    try:
        # 2. Free/trial plan -> skipped with 0 calls.
        res_free = await growth_memory_refresh.run_paid_refresh(
            "u-free-1",
            doc,
            plan="trial",
            expected_version=5,
            client=client,
            now=NOW,  # type: ignore[arg-type]
        )
        assert res_free.status == "skipped" and res_free.reason == "free_plan"
        assert client.calls == [] and meter_calls == []

        # 3. Biweekly cadence not yet due (only 10 days since last refresh) -> skipped.
        biweekly_doc = _paid_workspace_doc(last_refreshed_at=(NOW - timedelta(days=10)).isoformat())
        biweekly_doc["preferences"]["growth_memory_cadence"] = "biweekly"
        res_wait = await growth_memory_refresh.run_paid_refresh(
            "u-paid-1",
            biweekly_doc,
            plan="growth",
            expected_version=5,
            client=client,
            now=NOW,  # type: ignore[arg-type]
        )
        assert res_wait.status == "skipped" and res_wait.reason == "not_due"
        assert client.calls == [] and meter_calls == []

        # 4. Due, paid, enabled, but NO new evidence since last refresh -> skipped with 0 calls.
        stale_doc = _paid_workspace_doc(last_refreshed_at=(NOW - timedelta(days=8)).isoformat())
        stale_doc["campaign_posts"][0]["posted_at"] = (NOW - timedelta(days=12)).isoformat()
        stale_doc["outcomes"][0]["created_at"] = (NOW - timedelta(days=11)).isoformat()
        res_empty = await growth_memory_refresh.run_paid_refresh(
            "u-paid-1",
            stale_doc,
            plan="unlimited",
            expected_version=5,
            client=client,
            now=NOW,  # type: ignore[arg-type]
        )
        assert res_empty.status == "skipped" and res_empty.reason == "no_new_evidence"
        assert client.calls == [] and meter_calls == []
    finally:
        get_settings.cache_clear()


def _valid_update() -> dict[str, Any]:
    return {
        "memory_updates": {
            "learnings_to_add": [
                {
                    "kind": "works",
                    "text": "Problem-first posts brought in 2 inquiries.",
                    "evidence": ["cpost_aaaaaaaaaaaa", "out-new-1"],
                }
            ]
        }
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("plan", ["trial", "free", None, "unknown"])
async def test_billing_downgrade_after_preflight_refunds_before_model(
    refresh_store: _RefreshStore, plan: str | None
) -> None:
    refresh_store.plan = plan
    client = _ScriptedClient(_valid_update())
    res = await growth_memory_refresh.run_paid_refresh(
        "paid-at-preflight",
        _paid_workspace_doc(),
        plan="starter",
        expected_version=5,
        client=client,
        now=NOW,
    )
    assert res.status == "error"
    assert not client.calls
    assert refresh_store.events == ["authorize", "finish:refunded"]
    assert usage_meter.current_operation_id() is None


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["disabled", "invalid_id", "empty_id", "unbound_id", "no_version"])
async def test_refresh_requires_a_real_meter_and_version(
    refresh_store: _RefreshStore, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    if case == "disabled":
        monkeypatch.setenv("ACCOUNTS_REQUIRED", "false")
        get_settings.cache_clear()
    elif case == "invalid_id":
        refresh_store.operation_id = "bad"
    elif case in {"empty_id", "unbound_id"}:

        async def no_meter(**kwargs: Any) -> str:
            return "" if case == "empty_id" else refresh_store.operation_id

        monkeypatch.setattr(usage_meter, "authorize_operation", no_meter)

    client = _ScriptedClient(_valid_update())
    res = await growth_memory_refresh.run_paid_refresh(
        "paid",
        _paid_workspace_doc(),
        plan="starter",
        expected_version=0 if case == "no_version" else 5,
        client=client,
        now=NOW,
    )
    assert res.status != "refreshed"
    assert not client.calls
    assert refresh_store.events == (["authorize"] if case == "invalid_id" else [])
    assert usage_meter.current_operation_id() is None


@pytest.mark.asyncio
async def test_refresh_uses_stable_distinct_account_throttles(refresh_store: _RefreshStore) -> None:
    client = _ScriptedClient(_valid_update())
    for owner in ("account-a", "account-b", "account-a"):
        refresh_store.operation_id = str(uuid4())
        result = await growth_memory_refresh.run_paid_refresh(
            owner,
            _paid_workspace_doc(),
            plan="starter",
            expected_version=5,
            client=client,
            now=NOW,
        )
        assert result.status == "refreshed"
        assert usage_meter.current_user_id() is None
    a, b, again = refresh_store.identities
    assert a == again and a[1] != b[1]
    assert refresh_store.events == ["authorize", "reserve", "save", "finish:completed"] * 3


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["oversize", "unavailable", "bad_version", "no_updates", "cached"])
async def test_refund_unusable_or_cached_refresh(refresh_store: _RefreshStore, case: str) -> None:
    doc = _paid_workspace_doc()
    if case == "oversize":
        doc["padding"] = "x" * (3 * 1024 * 1024)
    elif case == "unavailable":
        refresh_store.save_error = supabase.SupabaseError(503, "offline")
    elif case == "bad_version":
        refresh_store.saved = {"allowed": True, "version": 5}

    client = _ScriptedClient(
        {} if case == "no_updates" else _valid_update(), cached=case == "cached"
    )
    result = await growth_memory_refresh.run_paid_refresh(
        "paid",
        doc,
        plan="starter",
        expected_version=5,
        client=client,
        now=NOW,
    )
    assert result.status == ("refreshed" if case == "cached" else "error")
    assert ("reserve" in refresh_store.events) == (case != "cached")
    assert ("save" in refresh_store.events) == (case not in {"oversize", "no_updates"})
    assert refresh_store.events[-1] == "finish:refunded"
    assert usage_meter.current_user_id() is None


@pytest.mark.asyncio
async def test_save_cancelled_refunds_before_propagating(refresh_store: _RefreshStore) -> None:
    refresh_store.save_error = asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError):
        await growth_memory_refresh.run_paid_refresh(
            "paid",
            _paid_workspace_doc(),
            plan="starter",
            expected_version=5,
            client=_ScriptedClient(_valid_update()),
            now=NOW,
        )
    assert refresh_store.events == ["authorize", "reserve", "save", "finish:refunded"]
    assert usage_meter.current_operation_id() is None


@pytest.mark.asyncio
async def test_paid_refresh_meters_validates_learnings_and_stores_experiment_hooks(
    refresh_store: _RefreshStore,
) -> None:
    doc = _paid_workspace_doc(last_refreshed_at=(NOW - timedelta(days=8)).isoformat())
    check_results = [
        {
            "id": "chk-peer-1",
            "url": "https://peerrevops.example",
            "name": "Peer RevOps",
            "status": "changed",
            "checked_at": (NOW - timedelta(hours=2)).isoformat(),
            "new_pages": [
                {
                    "loc": "https://peerrevops.example/pipeline-diagnostic",
                    "title": "Fixed-Scope Pipeline Diagnostic",
                }
            ],
        }
    ]
    client = _ScriptedClient(
        {
            "memory_updates": {
                "learnings_to_add": [
                    {
                        "kind": "works",
                        "text": "Problem-first posts brought in 2 inquiries.",
                        "evidence": ["cpost_aaaaaaaaaaaa", "out-new-1"],
                    },
                    {
                        "kind": "market_trend",
                        "text": "Peer RevOps launched a fixed-scope diagnostic page.",
                        "evidence": ["https://peerrevops.example"],
                    },
                    {
                        "kind": "works",
                        "text": "Fake claim of 500 sales must be dropped.",
                        "evidence": ["cpost_aaaaaaaaaaaa", "out-new-1"],
                    },
                ],
                "next_experiments": [
                    {
                        "angle": "belief_vs_reality",
                        "reason": "Test a myth-vs-reality hook after 2 inquiries on problem posts.",
                        "evidence": ["cpost_aaaaaaaaaaaa", "out-new-1"],
                    }
                ],
            },
            "hook_concepts": [
                {
                    "campaign_id": "cmp_111111111111",
                    "structure_id": "myth-reality",
                    "angle": "belief_vs_reality",
                    "text": "Most teams think more leads fix broken pipeline handoffs.",
                    "reason": "Contrast against peer diagnostic positioning.",
                    "evidence": ["chk-peer-1"],
                },
                {
                    "campaign_id": "cmp_111111111111",
                    "structure_id": "problem-change-lesson",
                    "angle": "client_problem",
                    "text": "When sales and marketing score stages differently, deals stall.",
                    "reason": "Follow up on the winning problem-first angle.",
                    "evidence": ["cpost_aaaaaaaaaaaa"],
                },
                # Invalid: contains seller avoid word "synergy" -> MUST BE DROPPED.
                {
                    "campaign_id": "cmp_111111111111",
                    "structure_id": "myth-reality",
                    "angle": "belief_vs_reality",
                    "text": "Build synergy across your B2B sales pipeline.",
                    "reason": "Bad word test",
                    "evidence": [],
                },
                # Invalid: invented number 99% -> MUST BE DROPPED.
                {
                    "campaign_id": "cmp_111111111111",
                    "structure_id": "myth-reality",
                    "angle": "belief_vs_reality",
                    "text": "99% of SaaS teams miss this pipeline step.",
                    "reason": "Invented number test",
                    "evidence": [],
                },
            ],
        }
    )

    res = await growth_memory_refresh.run_paid_refresh(
        "u-paid-1",
        doc,
        plan="starter",
        expected_version=5,
        check_results=check_results,
        client=client,  # type: ignore[arg-type]
        now=NOW,
    )

    assert res.status == "refreshed"
    assert res.document is not None
    assert refresh_store.events == ["authorize", "reserve", "save", "finish:completed"]
    assert usage_meter.current_user_id() is None
    assert client.calls[0]["max_output_tokens"] == 2000
    assert "<untrusted_competitor_changes>" in client.calls[0]["messages"][1]["content"]

    # Verified learnings kept; fabricated "500 sales" dropped.
    assert res.learnings_stats["added"] == 2
    assert res.learnings_stats["dropped"] == 1
    mem = growth_memory.read_memory(res.document)
    assert mem.last_refreshed_at == NOW.isoformat()
    assert len(mem.learnings) == 2
    assert all("500 sales" not in item.text for item in mem.learnings)
    assert mem.next_experiments[0].angle == "belief_vs_reality"

    # Exactly 2 valid experiment hook concepts stored; avoid-word and invented-number dropped.
    assert res.experiments_added == 2
    sugs = res.document["post_suggestions"]
    assert len(sugs) == 2
    assert all(s.get("experiment") is True for s in sugs)
    assert all(s.get("source") == "growth_memory_refresh" for s in sugs)
    assert all("synergy" not in s["text"].lower() and "99%" not in s["text"] for s in sugs)

    # Next campaign draft picks up one of the new experiment hooks!
    _, next_post, created = campaigns.create_post(
        res.document, "cmp_111111111111", "req-exp-post-1", now=NOW
    )
    assert created is True
    assert next_post["structure_id"] == "myth-reality"
    assert next_post["hook"] == "Most teams think more leads fix broken pipeline handoffs."


def test_weekly_plan_email_shows_escaped_growth_memory_section_when_present(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = Settings(
        app_url="https://app.invalid",
        email_postal_address="123 Example Street",
        email_reply_to="hello@example.invalid",
    )
    monkeypatch.setattr(weekly_plan_email, "get_settings", lambda: cfg)
    monkeypatch.setattr(digest_email, "get_settings", lambda: cfg)

    doc = _paid_workspace_doc()
    doc, _, _ = growth_memory.merge(
        doc,
        {
            "learnings_to_add": [
                {
                    "kind": "works",
                    "text": "<b>Direct</b> stage checks brought in 2 inquiries.",
                    "evidence": ["cpost_aaaaaaaaaaaa", "out-new-1"],
                }
            ],
            "next_experiments": [
                {
                    "angle": "belief_vs_reality",
                    "reason": "Test a myth-vs-reality hook next.",
                    "evidence": ["cpost_aaaaaaaaaaaa"],
                }
            ],
        },
        now=NOW,
    )
    # plan_rows stays strictly 4 rows for backward compatibility.
    assert [r[0] for r in weekly_plan_email.plan_rows(doc)] == ["Changed", "Move", "Post", "Result"]

    _, html_body, text_body = weekly_plan_email.render_weekly_plan(
        doc, "https://app.invalid/unsubscribe"
    )
    assert "<h2>What we learned</h2>" in html_body
    assert "&lt;b&gt;Direct&lt;/b&gt; stage checks brought in 2 inquiries." in html_body
    assert "<b>Direct</b>" not in html_body
    assert "Next test: Test a myth-vs-reality hook next." in text_body
    assert "https://app.invalid/profile#learned" in text_body

    # Sample mode omits the section cleanly.
    _, sample_html, _ = weekly_plan_email.render_weekly_plan(
        {**doc, "mode": "sample"}, "https://app.invalid/unsubscribe"
    )
    assert "What we learned" not in sample_html


def test_collect_new_evidence_preserves_competitor_price_changes_and_hints() -> None:
    """old_price, new_price, and price_hint from competitor_checks survive into refresh input."""
    doc = _paid_workspace_doc()
    checks = [
        {
            "url": "https://peerrevops.example",
            "name": "Peer RevOps",
            "status": "changed",
            "checked_at": "2026-12-29T10:00:00+00:00",
            "new_pages": [
                {
                    "loc": "https://peerrevops.example/audit",
                    "title": "Pipeline Audit",
                    "price_hint": "$2,500",
                }
            ],
            "price_changes": [
                {
                    "loc": "https://peerrevops.example/sprint",
                    "title": "RevOps Sprint",
                    "old_price": "$4,000",
                    "new_price": "$4,500",
                }
            ],
        }
    ]
    ev = growth_memory_refresh.collect_new_evidence(doc, check_results=checks)
    assert len(ev.site_changes) == 1
    assert ev.site_changes[0]["new_pages"][0]["price_hint"] == "$2,500"
    assert ev.site_changes[0]["price_changes"][0]["old_price"] == "$4,000"
    assert ev.site_changes[0]["price_changes"][0]["new_price"] == "$4,500"


@pytest.mark.asyncio
async def test_invalid_early_hook_concepts_do_not_starve_valid_experiments(
    refresh_store: _RefreshStore,
) -> None:
    """Invalid hooks dropped by validate() still allow up to 4 valid ones to survive."""
    doc = _paid_workspace_doc()
    client = _ScriptedClient(
        {
            "memory_updates": {},
            "hook_concepts": [
                # Invalid #1 (avoid word "synergy") and Invalid #2 (fabricated number 99%)
                {
                    "campaign_id": "cmp_111111111111",
                    "evidence": ["cpost_aaaaaaaaaaaa"],
                    "structure_id": "myth-reality",
                    "angle": "belief_vs_reality",
                    "text": "Our synergy model fixes everything.",
                },
                {
                    "campaign_id": "cmp_111111111111",
                    "evidence": ["cpost_aaaaaaaaaaaa"],
                    "structure_id": "myth-reality",
                    "angle": "belief_vs_reality",
                    "text": "99% of SaaS teams miss this stage bug.",
                },
                # 4 valid hooks after the 2 invalid ones
                {
                    "campaign_id": "cmp_111111111111",
                    "evidence": ["cpost_aaaaaaaaaaaa"],
                    "structure_id": "myth-reality",
                    "angle": "belief_vs_reality",
                    "text": "Most teams think more leads fix broken pipeline handoffs.",
                },
                {
                    "campaign_id": "cmp_111111111111",
                    "evidence": ["cpost_aaaaaaaaaaaa"],
                    "structure_id": "problem-change-lesson",
                    "angle": "client_problem",
                    "text": (
                        "Pipeline reviews stall when marketing and sales use different "
                        "stage labels."
                    ),
                },
                {
                    "campaign_id": "cmp_111111111111",
                    "evidence": ["cpost_aaaaaaaaaaaa"],
                    "structure_id": "myth-reality",
                    "angle": "belief_vs_reality",
                    "text": "Adding another dashboard rarely fixes messy handoff notes.",
                },
                {
                    "campaign_id": "cmp_111111111111",
                    "evidence": ["cpost_aaaaaaaaaaaa"],
                    "structure_id": "problem-change-lesson",
                    "angle": "client_problem",
                    "text": "We map the handoff stages before touching CRM automation.",
                },
            ],
        }
    )
    res = await growth_memory_refresh.run_paid_refresh(
        "user-paid-1", doc, plan="starter", expected_version=5, client=client, now=NOW
    )
    assert refresh_store.events[-1] == "finish:completed"
    assert res.status == "refreshed"
    assert res.experiments_added == 4


def test_refresh_uses_only_current_linked_counts_and_accepted_seller_facts() -> None:
    doc = _paid_workspace_doc()
    first = doc["outcomes"][0]
    corrected = {**first, "id": "corrected", "inquiries": 0, "orders": 700}
    doc["outcomes"].extend([corrected, {**first, "post_id": "missing", "id": "unlinked"}])
    evidence = growth_memory_refresh.collect_new_evidence(doc)
    (kept,) = evidence.new_outcomes
    assert kept["id"] == "corrected" and kept["inquiries"] == 0
    assert "orders" not in kept
    doc["preferences"]["memory_entries"].extend(
        [
            {"status": "proposed", "value": "900 sales"},
            {"status": "accepted", "kind": "interpretation", "value": "500 customers"},
        ]
    )
    offer = doc["preferences"]["profile_meta"]["research"]["offer"]
    offer.update(title="200 signups", bullets=["300 clicks"])
    doc["onboarding"]["goal_text"] = "400 signups"
    facts = growth_memory_refresh._seller_facts_for_validation(doc)
    assert "Fractional RevOps Sprint" in facts
    assert not {"900 sales", "500 customers", "200 signups", "300 clicks", "400 signups"} & set(
        facts
    )


def _concept(**updates: Any) -> dict[str, Any]:
    return {
        "campaign_id": "cmp_111111111111",
        "structure_id": "myth-reality",
        "angle": "belief_vs_reality",
        "text": "Most teams think more leads fix broken pipeline handoffs.",
        "reason": "This already generated 600 sales.",
        "evidence": ["out-new-1"],
        **updates,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "override",
    [
        {"angle": "client_problem"},
        {"evidence": []},
        {"evidence": ["out-new-1", "unknown"]},
        {"evidence": ["different-campaign-post"]},
        {"evidence": ["e1"]},
    ],
)
async def test_reject_unrelated_hook_without_charging(
    refresh_store: _RefreshStore, override: dict[str, Any]
) -> None:
    doc = _paid_workspace_doc()
    doc["campaign_posts"].append(
        {
            **doc["campaign_posts"][0],
            "campaign_id": "cmp_222222222222",
            "id": "different-campaign-post",
        }
    )
    client = _ScriptedClient({"hook_concepts": [_concept(**override)]})
    result = await growth_memory_refresh.run_paid_refresh(
        "paid", doc, plan="starter", expected_version=5, client=client, now=NOW
    )
    assert result.reason == "no_valid_updates"
    assert refresh_store.events == ["authorize", "reserve", "finish:refunded"]


@pytest.mark.asyncio
@pytest.mark.parametrize("same_offer", [False, True])
async def test_refresh_requires_the_specific_offer_to_support_a_process_claim(
    refresh_store: _RefreshStore, same_offer: bool
) -> None:
    doc = _paid_workspace_doc()
    line = "I start every engagement with a pipeline audit."
    entry = doc["preferences"]["memory_entries"][0]
    entry.update(source="user_input", confidence="confirmed", value=line)
    if not same_offer:
        entry["title"] = "Individual coaching"
    client = _ScriptedClient({"hook_concepts": [_concept(text=line)]})
    result = await growth_memory_refresh.run_paid_refresh(
        "paid", doc, plan="starter", expected_version=5, client=client, now=NOW
    )
    if same_offer:
        assert result.document and result.document["post_suggestions"][0]["text"] == line
        assert refresh_store.events[-1] == "finish:completed"
    else:
        assert result.reason == "no_valid_updates"
        assert refresh_store.events[-1] == "finish:refunded"


@pytest.mark.asyncio
async def test_same_line_cannot_borrow_another_concepts_evidence_or_reason(
    refresh_store: _RefreshStore,
) -> None:
    client = _ScriptedClient(
        {
            "hook_concepts": [
                _concept(),
                _concept(
                    structure_id="problem-change-lesson",
                    angle="client_problem",
                    evidence=["cpost_aaaaaaaaaaaa"],
                ),
            ]
        }
    )
    result = await growth_memory_refresh.run_paid_refresh(
        "paid", _paid_workspace_doc(), plan="starter", expected_version=5, client=client, now=NOW
    )
    assert result.document
    (hook,) = result.document["post_suggestions"]
    assert hook["angle"] == "belief_vs_reality" and hook["evidence"] == ["out-new-1"]
    assert "result you logged" in hook["reason"] and "600" not in hook["reason"]
    assert refresh_store.events[-2:] == ["save", "finish:completed"]


def test_weekly_plan_email_prioritizes_works_learning_over_open_question(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = Settings(
        app_url="https://app.invalid",
        email_postal_address="123 Example Street",
        email_reply_to="hello@example.invalid",
    )
    monkeypatch.setattr(weekly_plan_email, "get_settings", lambda: cfg)
    monkeypatch.setattr(digest_email, "get_settings", lambda: cfg)

    doc = _paid_workspace_doc()
    doc, _, _ = growth_memory.merge(
        doc,
        {
            "learnings_to_add": [
                {
                    "kind": "open_question",
                    "text": "Should we try shorter captions on Tuesdays?",
                    "evidence": ["cpost_aaaaaaaaaaaa"],
                },
                {
                    "kind": "works",
                    "text": "Stage teardown posts brought in 2 inquiries.",
                    "evidence": ["cpost_aaaaaaaaaaaa", "out-new-1"],
                },
            ]
        },
        now=NOW,
    )
    _, html_body, text_body = weekly_plan_email.render_weekly_plan(
        doc, "https://app.invalid/unsubscribe"
    )
    assert "Stage teardown posts brought in 2 inquiries." in html_body
    assert "Should we try shorter captions on Tuesdays?" not in text_body


def test_watchlist_cron_hook_respects_live_available_and_409_save_conflict(
    monkeypatch: pytest.MonkeyPatch,
    refresh_store: _RefreshStore,
) -> None:
    """Cron refresh skips when live_available=False and does not count 409 conflict saves."""
    from fastapi.testclient import TestClient

    from src.api.main import app

    monkeypatch.setenv("CRON_SECRET", "cron-secret-test-32-chars-minimum-ok")
    monkeypatch.setenv("WATCHLIST_AUTO_CHECK_ENABLED", "true")
    monkeypatch.setenv("GROWTH_MEMORY_LIVE", "true")
    get_settings.cache_clear()

    model = _ScriptedClient(_valid_update())
    refresh_store.saved = {"allowed": False, "status_code": 409}
    loaded: list[str] = []

    async def fake_claim_due(limit: int, lease_seconds: int):
        return [
            {"user_id": "user-exhausted-1"},
            {"user_id": "user-unavailable"},
            {"user_id": "user-trial"},
            {"user_id": "user-conflict-2"},
        ]

    async def fake_confirmed(user_id: str) -> bool:
        return True

    async def fake_load_doc(user_id: str):
        return {
            "onboarding": {
                "business_name": "Harbor",
                "competitors": [{"name": "Peer", "url": "https://peerrevops.example"}],
            },
            "preferences": {
                "competitor_entries": [
                    {"name": "Peer", "url": "https://peerrevops.example", "selected": True}
                ]
            },
        }

    async def fake_get_checks(user_id: str, **kwargs):
        return {"enabled": True, "schedule": {"paused": False}, "checks": {}}

    async def fake_run_checks(*args, **kwargs):
        return (
            [
                {
                    "url": "https://peerrevops.example",
                    "status": "changed",
                    "checked_at": NOW.isoformat(),
                    "new_pages": [{"loc": "https://peerrevops.example/new", "title": "New"}],
                }
            ],
            {},
            {},
        )

    async def fake_save_checks(*args, **kwargs):
        return {"saved": len(kwargs["checks"]), "paused": False}

    class _FakeSupabase:
        async def rpc(self, name: str, params: dict[str, Any]):
            uid = params.get("p_user_id")
            if name == "muse_usage_status":
                if uid == "user-exhausted-1":
                    return {"allowed": True, "plan": "starter", "live_available": False}
                if uid == "user-unavailable":
                    return {"allowed": True, "plan": "starter"}
                if uid == "user-trial":
                    return {"allowed": True, "plan": "trial", "live_available": True}
                return {"allowed": True, "plan": "starter", "live_available": True}
            return await refresh_store.rpc(name, params)

        async def workspace(self, user_id: str):
            loaded.append(user_id)
            fresh = _paid_workspace_doc()
            fresh["preferences"]["competitor_entries"] = ["https://peerrevops.example"]
            return [{"document": fresh, "version": 5}]

    monkeypatch.setattr("src.services.watchlist_store.claim_due", fake_claim_due)
    monkeypatch.setattr("src.services.watchlist_store.is_email_confirmed", fake_confirmed)
    monkeypatch.setattr("src.services.watchlist_store.load_workspace_document", fake_load_doc)
    monkeypatch.setattr("src.services.watchlist_store.get_checks", fake_get_checks)
    monkeypatch.setattr("src.services.watchlist_store.save_checks", fake_save_checks)
    monkeypatch.setattr("src.api.intel.run_watchlist_checks", fake_run_checks)
    monkeypatch.setattr("src.clients.supabase.get_supabase_client", lambda: _FakeSupabase())
    monkeypatch.setattr(growth_memory_refresh, "get_meta_client", lambda: model)

    try:
        client = TestClient(app)
        resp = client.get(
            "/api/v1/watchlist/run",
            headers={"Authorization": "Bearer cron-secret-test-32-chars-minimum-ok"},
        )
    finally:
        get_settings.cache_clear()

    assert resp.status_code == 200, resp.text
    assert resp.json()["sellers_checked"] == 4
    assert resp.json()["errors"] == 0
    assert loaded == ["user-conflict-2"]
    assert len(model.calls) == 1
    assert refresh_store.events == ["authorize", "reserve", "save", "finish:refunded"]


def test_cron_refresh_timeout_does_not_cancel_settlement_after_save(
    monkeypatch: pytest.MonkeyPatch,
    refresh_store: _RefreshStore,
) -> None:
    """A 30s work timeout must not cancel finish_operation after muse_save_workspace commits."""
    from fastapi.testclient import TestClient

    from src.api import intel
    from src.api.main import app

    monkeypatch.setenv("CRON_SECRET", "cron-secret-test-32-chars-minimum-ok")
    monkeypatch.setenv("WATCHLIST_AUTO_CHECK_ENABLED", "true")
    monkeypatch.setenv("GROWTH_MEMORY_LIVE", "true")
    get_settings.cache_clear()

    real_timeout = asyncio.timeout

    def short_timeout(_delay: float | None):
        return real_timeout(0.08)

    class _SlowFinishStore:
        async def rpc(self, name: str, params: dict[str, Any]):
            if name == "muse_usage_status":
                return {"allowed": True, "plan": "starter", "live_available": True}
            if name == "muse_save_workspace":
                await asyncio.sleep(0.03)
            elif name == "muse_finish_operation":
                await asyncio.sleep(0.12)
            return await refresh_store.rpc(name, params)

        async def workspace(self, _user_id: str):
            fresh = _paid_workspace_doc()
            fresh["preferences"]["competitor_entries"] = ["https://peerrevops.example"]
            return [{"document": fresh, "version": 5}]

    async def fake_claim_due(limit: int, lease_seconds: int):
        return [{"user_id": "user-settle-1"}]

    async def fake_confirmed(_user_id: str) -> bool:
        return True

    async def fake_load_doc(_user_id: str) -> dict[str, Any]:
        return {
            "onboarding": {"competitors": [{"url": "https://peerrevops.example"}]},
            "preferences": {"competitor_entries": ["https://peerrevops.example"]},
        }

    async def fake_get_checks(_user_id: str, **kwargs: Any):
        return {"enabled": True, "schedule": {"paused": False}, "checks": {}}

    async def fake_run_checks(*args: Any, **kwargs: Any):
        return (
            [
                {
                    "url": "https://peerrevops.example",
                    "status": "changed",
                    "checked_at": NOW.isoformat(),
                    "new_pages": [{"loc": "https://peerrevops.example/new", "title": "New"}],
                }
            ],
            {},
            {},
        )

    async def fake_save_checks(*args: Any, **kwargs: Any):
        return {"saved": len(kwargs["checks"]), "paused": False}

    monkeypatch.setattr(intel.asyncio, "timeout", short_timeout)
    monkeypatch.setattr("src.services.watchlist_store.claim_due", fake_claim_due)
    monkeypatch.setattr("src.services.watchlist_store.is_email_confirmed", fake_confirmed)
    monkeypatch.setattr("src.services.watchlist_store.load_workspace_document", fake_load_doc)
    monkeypatch.setattr("src.services.watchlist_store.get_checks", fake_get_checks)
    monkeypatch.setattr("src.services.watchlist_store.save_checks", fake_save_checks)
    monkeypatch.setattr("src.api.intel.run_watchlist_checks", fake_run_checks)
    monkeypatch.setattr("src.clients.supabase.get_supabase_client", lambda: _SlowFinishStore())
    monkeypatch.setattr(
        growth_memory_refresh, "get_meta_client", lambda: _ScriptedClient(_valid_update())
    )

    try:
        client = TestClient(app)
        resp = client.get(
            "/api/v1/watchlist/run",
            headers={"Authorization": "Bearer cron-secret-test-32-chars-minimum-ok"},
        )
    finally:
        get_settings.cache_clear()

    assert resp.status_code == 200, resp.text
    assert refresh_store.events == ["authorize", "reserve", "save", "finish:completed"]
    assert usage_meter.current_operation_id() is None


@pytest.mark.asyncio
async def test_watched_site_refresh_hook_marks_draft_as_inspired_by_competitor(
    refresh_store: _RefreshStore,
) -> None:
    """Watched-site URLs stored in inspired_by must count as competitor-inspired on next draft."""
    doc = _paid_workspace_doc()
    doc["campaign_posts"] = []
    doc["outcomes"] = []
    check_results = [
        {
            "url": "https://peerrevops.example",
            "name": "Peer RevOps",
            "status": "changed",
            "checked_at": (NOW - timedelta(hours=2)).isoformat(),
            "new_pages": [
                {
                    "loc": "https://peerrevops.example/pipeline-audit",
                    "title": "Pipeline audit checklist",
                }
            ],
        }
    ]
    hook_text = "Most teams add dashboards before checking where handoffs actually break."
    client = _ScriptedClient(
        {
            "hook_concepts": [
                {
                    "campaign_id": "cmp_111111111111",
                    "structure_id": "problem-change-lesson",
                    "angle": "client_problem",
                    "text": hook_text,
                    "evidence": ["https://peerrevops.example"],
                }
            ]
        }
    )
    res = await growth_memory_refresh.run_paid_refresh(
        "u-paid-1",
        doc,
        plan="starter",
        expected_version=5,
        check_results=check_results,
        client=client,  # type: ignore[arg-type]
        now=NOW,
    )
    assert res.status == "refreshed" and res.document is not None
    (sug,) = res.document["post_suggestions"]
    assert sug["inspired_by"] == ["https://peerrevops.example"]

    _, post, created = campaigns.create_post(
        res.document,
        "cmp_111111111111",
        "req_watched_site_1",
        now=NOW,
    )
    assert created is True
    assert post["hook"] == hook_text
    assert post["hook_source"] == "suggestion"
    assert post["inspired_by_competitor"] is True
