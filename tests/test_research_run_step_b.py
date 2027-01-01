"""Offline unit & API tests for Setup Research Run Step B (Step 4: Your first posts, Call 2).

Zero live Muse calls, zero external network calls, zero hosted SQL changes.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.api.main import app
from src.clients.meta import MetaAPIError
from src.models.seller import SellerMemoryEntry
from src.services import research_posts, research_run
from src.services.accounts import AccountSession
from tests.test_research_run_step_a import (
    _load_nplusalpha_fixture,
    _public_resolver,
    _similar_sites_transport,
)


def _services_entries_with_dismissed_and_photos() -> list[SellerMemoryEntry]:
    return [
        SellerMemoryEntry(
            id="scan-dismissed-top-offer",
            key="services.0",
            label="Removed service",
            title="DISMISSED_TOP_SERVICE",
            value="DISMISSED_TOP_SERVICE should never reach Call 2.",
            image="https://nplusalpha.com/img/dismissed-photo.jpg",
            kind="observation",
            scope="product",
            source="shop_scan",
            source_url="https://nplusalpha.com/removed",
            url="https://nplusalpha.com/removed",
            confidence="observed",
            status="dismissed",
            seller_edited=True,
        ),
        SellerMemoryEntry(
            id="scan-service-1",
            key="services.1",
            label="Service 1",
            title="Fractional VP Marketing + RevOps",
            value="Fractional VP Marketing + RevOps for B2B SaaS scaling to $100M+ ARR.",
            image="https://nplusalpha.com/img/gtm-architecture.png",
            kind="observation",
            scope="product",
            source="shop_scan",
            source_url="https://nplusalpha.com/services",
            url="https://nplusalpha.com/services",
            confidence="observed",
            status="accepted",
        ),
        SellerMemoryEntry(
            id="scan-xss-photo",
            key="services.2",
            label="Service 2",
            title="GTM Audit",
            value="Book a GTM audit.",
            image="javascript:alert(1)",
            kind="observation",
            scope="product",
            source="shop_scan",
            source_url="https://nplusalpha.com/",
            url="https://nplusalpha.com/",
            confidence="observed",
            status="proposed",
        ),
        SellerMemoryEntry(
            id="scan-about",
            key="story.about",
            label="About",
            value="Builds clear plans for new market launches and fixes RevOps reporting.",
            kind="observation",
            scope="shop_default",
            source="shop_scan",
            source_url="https://nplusalpha.com/about",
            url="https://nplusalpha.com/about",
            confidence="observed",
            status="proposed",
        ),
        SellerMemoryEntry(
            id="scan-free-1",
            key="offer.free.1",
            label="Free tool",
            title="Funnel Velocity Calculator",
            value="Free funnel velocity calculator.",
            kind="observation",
            scope="product",
            source="shop_scan",
            source_url="https://nplusalpha.com/tools/funnel-velocity",
            url="https://nplusalpha.com/tools/funnel-velocity",
            confidence="observed",
            status="proposed",
        ),
        SellerMemoryEntry(
            id="scan-free-2",
            key="offer.free.2",
            label="Free playbook",
            title="Agentic Outbound Playbook",
            value="Outbound playbook for teams entering new markets.",
            kind="observation",
            scope="product",
            source="shop_scan",
            source_url="https://nplusalpha.com/resources/agentic-outbound",
            url="https://nplusalpha.com/resources/agentic-outbound",
            confidence="observed",
            status="proposed",
        ),
        SellerMemoryEntry(
            id="voice-confirmed-1",
            key="voice.trait.1",
            label="Voice trait 1",
            value="Direct and metrics-grounded",
            kind="interpretation",
            scope="shop_default",
            source="shop_scan",
            status="accepted",
        ),
        SellerMemoryEntry(
            id="voice-unconfirmed-2",
            key="voice.trait.2",
            label="Voice trait 2",
            value="UNCONFIRMED_TRAIT_DO_NOT_SEND",
            kind="interpretation",
            scope="shop_default",
            source="shop_scan",
            status="proposed",
        ),
    ]


class _FakeCall1AndCall2Client:
    """Offline fake MetaClient handling both Call 1 and Call 2 and recording all prompts."""

    spark_model = "muse-spark-1.3"

    def __init__(self, *, fail_call2: bool = False) -> None:
        self.fail_call2 = fail_call2
        self.calls: list[dict[str, Any]] = []

    async def chat_structured(
        self,
        messages: list[dict[str, Any]],
        response_model: type[Any],
        *,
        model: str | None = None,
        temperature: float = 0.2,
        max_output_tokens: int = 4096,
        cut_retry: Any = None,
    ) -> Any:
        name = response_model.__name__
        self.calls.append(
            {
                "model": name,
                "messages": messages,
                "max_output_tokens": max_output_tokens,
                "cut_retry": cut_retry,
            }
        )
        if name == "MarketResearchLLMOutput":
            return response_model.model_validate(_load_nplusalpha_fixture())
        if name == "FirstPostsLLMOutput":
            if self.fail_call2:
                raise MetaAPIError("empty message content")
            user_text = messages[-1]["content"]
            payload = json.loads(
                user_text.split("<untrusted_seller_data>\n", 1)[1].split(
                    "\n</untrusted_seller_data>", 1
                )[0]
            )
            offer_title = payload["offer"]["title"]
            structs = payload["requested_structures"]
            ctas = payload["playbook_cell"]["ctas"]
            return response_model.model_validate(
                {
                    "drafts": [
                        {
                            "structure_id": structs[0]["structure_id"],
                            "hook": f"{offer_title}: the pipeline bottleneck most teams miss.",
                            "caption": (
                                f"When scaling B2B SaaS teams ask about {offer_title}, "
                                "routing and attribution break first."
                            ),
                            "cta": ctas[0],
                        },
                        {
                            "structure_id": structs[1]["structure_id"],
                            "hook": f"A common myth about {offer_title}.",
                            "caption": (
                                f"More headcount does not fix RevOps before {offer_title} "
                                "cleans up the funnel."
                            ),
                            "cta": ctas[0],
                        },
                        {
                            "structure_id": structs[2]["structure_id"],
                            "hook": f"Quick question on {offer_title}:",
                            "caption": (
                                "Where does your GTM reporting lose visibility between "
                                "marketing and sales?"
                            ),
                            "cta": ctas[-1],
                        },
                    ]
                }
            )
        raise AssertionError(f"Unexpected model {name}")


@pytest.mark.asyncio
async def test_call2_excludes_dismissed_cards_uses_step1_photos_and_lineage_tags(
    caplog: pytest.LogCaptureFixture,
) -> None:
    entries = _services_entries_with_dismissed_and_photos()
    # Mark the first Call 1 audience as dismissed so Call 2 MUST skip it and pick the second!
    entries.append(
        SellerMemoryEntry(
            id="research-audience-1-software-founders",
            key="audience.who",
            label="Who buys: Software founders",
            title="Software founders",
            value="DISMISSED_AUDIENCE",
            source="setup_run",
            status="dismissed",
        )
    )
    research_meta = {
        "onboarding_calls_used": 1,
        "onboarding_cost_usd": 0.026,
        "presets": {
            "goal": {
                "value": "leads",
                "reason": "Free tools",
                "source_url": "https://nplusalpha.com/",
            }
        },
        "audiences": [
            {
                "id": "research-audience-1-software-founders",
                "name": "Software founders",
                "what_to_make": "Launch plan post",
                "why_they_buy": "Fast growth",
                "fit_signs": ["Runs a software firm"],
                "where_they_are": "LinkedIn",
                "example_types": ["founders"],
                "source_url": "https://nplusalpha.com/",
            },
            {
                "id": "research-audience-2-marketing-and-sales-heads",
                "name": "Marketing and sales heads",
                "what_to_make": "Post on fixing messy RevOps tools",
                "why_they_buy": "Clear facts to lead the team",
                "fit_signs": [
                    "Leads sales or marketing",
                    "Uses sales tools daily",
                    "Reports unclear",
                ],
                "where_they_are": "LinkedIn, Slack groups",
                "example_types": ["marketing heads", "sales heads"],
                "source_url": "https://nplusalpha.com/services",
            },
        ],
    }

    fake_client = _FakeCall1AndCall2Client()
    with caplog.at_level(logging.INFO, logger="src.services.research_posts"):
        result = await research_posts.run_first_posts(
            entries,
            research_meta=research_meta,
            business_name="n+alpha Ventures",
            creator_kind="services",
            user_id="user-posts-1",
            client=fake_client,  # type: ignore[arg-type]
        )

    assert len(fake_client.calls) == 1
    user_prompt = fake_client.calls[0]["messages"][1]["content"]
    assert "<untrusted_seller_data>" in user_prompt
    # Dismissed offer/photo/audience and unconfirmed trait MUST NOT reach Call 2.
    assert "DISMISSED_TOP_SERVICE" not in user_prompt
    assert "dismissed-photo.jpg" not in user_prompt
    assert "Software founders" not in user_prompt
    assert "UNCONFIRMED_TRAIT_DO_NOT_SEND" not in user_prompt
    assert "Direct and metrics-grounded" in user_prompt

    assert result.playbook_cell_id == "linkedin.post.leads"
    assert result.audience_id == "research-audience-2-marketing-and-sales-heads"
    assert result.audience_name == "Marketing and sales heads"
    assert len(result.drafts) == 3

    for idx, draft in enumerate(result.drafts, start=1):
        assert draft.variant_index == idx
        assert draft.offer_ref == "Fractional VP Marketing + RevOps"
        assert "DISMISSED_TOP_SERVICE" not in draft.caption
        # Uses seller's own Step 1 photo; javascript: image URL is never used
        assert draft.photo_url == "https://nplusalpha.com/img/gtm-architecture.png"
        # Sellers see plain words; the playbook cell id stays in the lineage tag only.
        assert "linkedin.post.leads" not in draft.why_this_post
        assert "playbook" not in draft.why_this_post.lower()
        assert "on LinkedIn" in draft.why_this_post
        assert "Marketing and sales heads" in draft.why_this_post
        assert set(draft.lineage_tag.keys()) == {
            "playbook_version",
            "prompt_version",
            "cell_id",
            "variant_id",
            "model_id",
        }
        assert draft.lineage_tag["cell_id"] == "linkedin.post.leads"
        assert draft.angle in ("client_problem", "belief_vs_reality", "question")
        assert draft.hook_source == "suggestion"
        assert draft.lineage_tag["model_id"] == "muse-spark-1.3"

    assert [d.angle for d in result.drafts] == [
        "client_problem",
        "belief_vs_reality",
        "question",
    ]

    assert 0.0 < result.cost_usd < 0.25
    assert any("Research run call 2 complete" in rec.message for rec in caplog.records)


def test_setup_posts_route_two_call_cap_empty_reply_and_mark_posted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    account = AccountSession(
        user_id="user-step-b-1",
        email="owner@nplusalpha.test",
        email_verified=True,
        access_token="tok-b",
        session_id=None,
    )
    store: dict[str, Any] = {
        "version": 1,
        "owner_id": account.user_id,
        "document": {
            "onboarding": {
                "business_name": "n+alpha Ventures",
                "website_url": "https://nplusalpha.com/",
                "creator_kind": "services",
            },
            "preferences": {
                "memory_entries": [
                    e.model_dump(mode="json") for e in _services_entries_with_dismissed_and_photos()
                ],
            },
        },
    }
    auth_state = {"mode": "guest"}
    finish_outcomes: list[str] = []

    async def fake_resolve(_req: Any, _resp: Any = None, require_verified: bool = False):
        if auth_state["mode"] == "guest":
            if require_verified:
                raise HTTPException(401, "Sign in required")
            return None
        if auth_state["mode"] == "unverified":
            if require_verified:
                raise HTTPException(403, "Verify your email first")
            return None
        return account

    async def fake_load(_acc: AccountSession) -> dict[str, Any]:
        return json.loads(json.dumps(store))

    async def fake_save(
        _acc: AccountSession,
        doc: dict[str, Any],
        expected_version: Any = None,
        expected_owner: Any = None,
    ) -> dict[str, Any]:
        assert expected_version == store["version"]
        assert expected_owner == account.user_id
        store["document"] = json.loads(json.dumps(doc))
        store["version"] += 1
        return json.loads(json.dumps(store))

    async def fake_authorize(*_args: Any, **_kwargs: Any) -> str:
        return "op-b-rerun"

    async def fake_finish(outcome: str, **_kwargs: Any) -> None:
        finish_outcomes.append(outcome)

    real_verify = research_run.verify_similar_businesses

    async def fake_verify(candidates: Any, **_kwargs: Any):
        async with httpx.AsyncClient(transport=_similar_sites_transport()) as http:
            return await real_verify(
                candidates,
                seller_website_url="https://nplusalpha.com/",
                http_client=http,
                resolver=_public_resolver,
                admit_scan_batch=_kwargs.get("admit_scan_batch"),
            )

    monkeypatch.setattr("src.api.setup_steps.resolve_account", fake_resolve)
    monkeypatch.setattr("src.api.setup_steps.save_workspace", fake_save)
    monkeypatch.setattr("src.api.seller_memory.load_workspace", fake_load)
    monkeypatch.setattr("src.services.usage_meter.authorize_operation", fake_authorize)
    monkeypatch.setattr("src.services.usage_meter.finish_operation", fake_finish)
    monkeypatch.setattr("src.services.research_run.verify_similar_businesses", fake_verify)
    from tests.setup_ledger_fixture import install_setup_ledger

    install_setup_ledger(monkeypatch)
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("RESEARCH_RUN_LIVE", "true")

    fake_client = _FakeCall1AndCall2Client()
    monkeypatch.setattr("src.services.research_run.get_meta_client", lambda: fake_client)
    monkeypatch.setattr("src.services.research_posts.get_meta_client", lambda: fake_client)

    client = TestClient(app)

    # 1. Guest & unverified blocked on /posts and /posts/{id}/posted
    assert client.post("/api/v1/setup/posts", json={}).status_code == 401
    assert client.post("/api/v1/setup/posts/p-1/posted", json={}).status_code == 401
    auth_state["mode"] = "unverified"
    assert client.post("/api/v1/setup/posts", json={}).status_code == 403
    assert client.post("/api/v1/setup/posts/p-1/posted", json={}).status_code == 403

    # 2. Verified seller runs Call 1 (/setup/market) -> onboarding_calls_used = 1
    auth_state["mode"] = "verified"
    headers = {"X-Muse-Owner": account.user_id}
    r1 = client.post("/api/v1/setup/market", json={"expected_version": 1}, headers=headers)
    assert r1.status_code == 200, r1.text
    assert r1.json()["onboarding_calls_used"] == 1
    assert r1.json()["version"] == 2

    # 3. Empty reply on Call 2 -> plain message, 0 runs charged, onboarding_calls_used stays 1
    fake_client.fail_call2 = True
    r_err = client.post(
        "/api/v1/setup/posts",
        json={"expected_version": 2, "rerun": True},
        headers=headers,
    )
    assert r_err.status_code == 502
    assert r_err.json()["runs_used"] == 0
    assert "muse" not in r_err.json()["detail"].lower()
    assert "\u2014" not in r_err.json()["detail"]
    # Call 1 was free (refunded: no run charged); the failed re-run charges nothing either.
    assert finish_outcomes == ["refunded", "failed"]
    assert (
        store["document"]["preferences"]["profile_meta"]["research"]["onboarding_calls_used"] == 1
    )

    # 4. Call 2 (/setup/posts) succeeds -> 3 drafts, onboarding_calls_used = 2
    fake_client.fail_call2 = False
    r2 = client.post("/api/v1/setup/posts", json={"expected_version": 2}, headers=headers)
    assert r2.status_code == 200, r2.text
    body2 = r2.json()
    assert body2["onboarding_calls_used"] == 2
    assert body2["runs_used"] == 0
    assert body2["version"] == 3
    assert body2["playbook_cell_id"] == "linkedin.post.leads"
    assert len(body2["drafts"]) == 3
    assert "post it yourself" in body2["what_happens_next"].lower()
    first_post_id = body2["drafts"][0]["id"]

    # 5. Third onboarding Muse call is blocked on BOTH /setup/posts and /setup/market (HTTP 429)!
    calls_before = len(fake_client.calls)
    r3_posts = client.post("/api/v1/setup/posts", json={"expected_version": 3}, headers=headers)
    assert r3_posts.status_code == 429
    r3_market = client.post("/api/v1/setup/market", json={"expected_version": 3}, headers=headers)
    assert r3_market.status_code == 429
    assert len(fake_client.calls) == calls_before

    # 6. Mark post as posted ("I posted this") with CAS version check
    stale = client.post(
        f"/api/v1/setup/posts/{first_post_id}/posted",
        json={"expected_version": 2},
        headers=headers,
    )
    assert stale.status_code == 409
    missing = client.post(
        "/api/v1/setup/posts/does-not-exist/posted",
        json={"expected_version": 3},
        headers=headers,
    )
    assert missing.status_code == 404
    ok_posted = client.post(
        f"/api/v1/setup/posts/{first_post_id}/posted",
        json={"expected_version": 3},
        headers=headers,
    )
    assert ok_posted.status_code == 200, ok_posted.text
    pbody = ok_posted.json()
    assert pbody["post_id"] == first_post_id
    assert pbody["posted"] is True
    assert pbody["version"] == 4
    saved_posts = store["document"]["preferences"]["profile_meta"]["research"]["first_posts"]
    assert saved_posts[0]["posted"] is True and saved_posts[0]["posted_at"]
    assert saved_posts[1]["posted"] is False
