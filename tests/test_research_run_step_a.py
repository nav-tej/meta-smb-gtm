"""Offline unit & API tests for Setup Research Run Step A (Call 1: Steps 2 & 3).

Uses the real recorded Muse Spark reply at `tests/fixtures/research_run/nplusalpha_call1.json`.
Zero live Muse calls, zero external network calls, zero hosted SQL changes.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.api.main import app
from src.clients.meta import MetaAPIError
from src.models.research_run import MarketResearchLLMOutput, SimilarBusinessCandidateLLM
from src.models.seller import SellerMemoryEntry
from src.services import research_run
from src.services.accounts import AccountSession

FIXTURE_PATH = (
    Path(__file__).resolve().parent / "fixtures" / "research_run" / "nplusalpha_call1.json"
)


def _load_nplusalpha_fixture() -> dict[str, Any]:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def _nplusalpha_entries() -> list[SellerMemoryEntry]:
    return [
        SellerMemoryEntry(
            id="scan-service-1",
            key="services.1",
            label="Service 1",
            title="Fractional VP Marketing + RevOps",
            value="Fractional VP Marketing + RevOps for B2B SaaS scaling to $100M+ ARR.",
            kind="observation",
            scope="product",
            source="shop_scan",
            source_url="https://nplusalpha.com/services",
            url="https://nplusalpha.com/services",
            confidence="observed",
            status="accepted",
        ),
        SellerMemoryEntry(
            id="scan-offer-entry",
            key="offer.entry",
            label="Main offer",
            title="Book a GTM audit",
            value="Book a GTM audit for software teams scaling pipeline.",
            kind="observation",
            scope="shop_default",
            source="shop_scan",
            source_url="https://nplusalpha.com/",
            url="https://nplusalpha.com/",
            confidence="observed",
            status="accepted",
        ),
        SellerMemoryEntry(
            id="scan-about",
            key="story.about",
            label="About",
            value="Builds GTM plans for launches and fixes RevOps tools and reporting.",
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
            value="Free funnel velocity calculator for GTM leaders.",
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
            id="scan-dismissed-secret",
            key="services.99",
            label="Removed service",
            title="Legacy Paid Search Retainer",
            value="DISMISSED_OFFER_DO_NOT_SEND",
            kind="observation",
            scope="product",
            source="shop_scan",
            source_url="https://nplusalpha.com/dismissed-page",
            url="https://nplusalpha.com/dismissed-page",
            confidence="observed",
            status="dismissed",
        ),
    ]


def _similar_sites_transport() -> httpx.MockTransport:
    live_hosts = {
        "kalungi.com": ("Kalungi", "B2B SaaS fractional CMO and marketing team."),
        "gtmpartners.com": ("GTM Partners", "Go-to-market advisory for B2B software."),
        "winningbydesign.com": ("Winning by Design", "Revenue architecture for SaaS teams."),
        "cs2marketing.com": ("CS2 Marketing", "Marketing ops and RevOps consultancy."),
        "opfocus.com": ("OpFocus", "RevOps and Salesforce systems for B2B SaaS."),
        "peer-extra-6.test": ("Peer 6", "B2B growth advisory."),
        "peer-extra-7.test": ("Peer 7", "B2B RevOps studio."),
        "peer-extra-8.test": ("Peer 8", "Fractional marketing leaders."),
        "peer-extra-9.test": ("Peer 9", "Should be capped at 8."),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        host = (request.url.host or "").lower().removeprefix("www.")
        path = request.url.path or "/"
        if host == "robots-blocked.test":
            if path == "/robots.txt":
                return httpx.Response(
                    200,
                    text="User-agent: *\nDisallow: /\n",
                    headers={"content-type": "text/plain"},
                )
            return httpx.Response(200, text="<html><title>Blocked</title></html>")
        if host == "dead-site.test":
            return httpx.Response(503, text="Service unavailable")
        if host in live_hosts:
            if path == "/robots.txt":
                return httpx.Response(
                    200, text="User-agent: *\nAllow: /\n", headers={"content-type": "text/plain"}
                )
            title, desc = live_hosts[host]
            html = (
                f"<html><head><title>{title}</title>"
                f'<meta name="description" content="{desc}">'
                f"</head><body><h1>{title}</h1><p>{desc}</p></body></html>"
            )
            return httpx.Response(200, text=html, headers={"content-type": "text/html"})
        return httpx.Response(404, text="not found")

    return httpx.MockTransport(handler)


async def _public_resolver(_host: str) -> list[str]:
    return ["93.184.216.34"]


class _RecordingMetaClient:
    """Fake MetaClient that records calls and returns a supplied fixture or raises an error."""

    spark_model = "muse-spark-1.3"

    def __init__(
        self,
        payload: dict[str, Any] | None = None,
        *,
        error: Exception | None = None,
    ) -> None:
        self.payload = payload
        self.error = error
        self.calls: list[dict[str, Any]] = []

    async def chat_structured(
        self,
        messages: list[dict[str, Any]],
        response_model: type[Any],
        *,
        model: str | None = None,
        temperature: float = 0.2,
        max_output_tokens: int = 4096,
    ) -> Any:
        self.calls.append(
            {
                "messages": messages,
                "response_model": response_model.__name__,
                "max_output_tokens": max_output_tokens,
            }
        )
        if self.error is not None:
            raise self.error
        assert self.payload is not None
        return response_model.model_validate(self.payload)


@pytest.mark.asyncio
async def test_call1_uses_nplusalpha_fixture_filters_citations_and_verifies_sites(
    caplog: pytest.LogCaptureFixture,
) -> None:
    fixture = _load_nplusalpha_fixture()
    fake_client = _RecordingMetaClient(fixture)
    transport = _similar_sites_transport()

    with caplog.at_level(logging.INFO, logger="src.services.research_run"):
        async with httpx.AsyncClient(transport=transport) as http:
            result = await research_run.run_market_research(
                _nplusalpha_entries(),
                website_url="https://nplusalpha.com/",
                business_name="n+alpha Ventures",
                user_id="user-nplus-1",
                client=fake_client,  # type: ignore[arg-type]
                http_client=http,
                resolver=_public_resolver,
            )

    # Prompt & token-cap contract
    assert len(fake_client.calls) == 1
    call = fake_client.calls[0]
    assert call["max_output_tokens"] == 6000
    sys_prompt = call["messages"][0]["content"]
    user_prompt = call["messages"][1]["content"]
    assert "<untrusted_seller_data>" in user_prompt
    assert "</untrusted_seller_data>" in user_prompt
    assert "untrusted website text" in sys_prompt
    assert "exact vocabulary" in sys_prompt.lower()
    assert "DISMISSED_OFFER_DO_NOT_SEND" not in user_prompt
    assert "dismissed-page" not in user_prompt

    # Presets: cited services + leads stay; uncited main_channel is kept as a labelled guess!
    assert result.presets.business_type is not None
    assert result.presets.business_type.value == "services"
    assert result.presets.business_type.source_url == "https://nplusalpha.com/services"
    assert result.presets.business_type.guessed is False
    assert result.presets.goal is not None
    assert result.presets.goal.value == "leads"
    assert result.presets.goal.source_url == "https://nplusalpha.com/tools/funnel-velocity"
    assert result.presets.goal.guessed is False
    assert result.presets.main_channel is not None
    assert result.presets.main_channel.value == "linkedin"
    assert result.presets.main_channel.source_url is None
    assert result.presets.main_channel.guessed is True

    # Offer keeps the seller's scanned name, with Call 1's paraphrase labelled as reading.
    assert result.offer.title == "Fractional VP Marketing + RevOps"
    assert result.offer.reading == "Part time marketing leader for software firms"
    assert len(result.offer.bullets) == 3
    assert all(b.source_url.startswith("https://nplusalpha.com") for b in result.offer.bullets)
    assert len(result.buyer_searches) == 4
    assert len(result.similar_businesses) == 5
    assert {s.domain for s in result.similar_businesses} == {
        "kalungi.com",
        "gtmpartners.com",
        "winningbydesign.com",
        "cs2marketing.com",
        "opfocus.com",
    }
    assert len(result.audiences) == 3
    assert all(len(a.fit_signs) == 3 for a in result.audiences)
    assert all(a.source_url.startswith("https://nplusalpha.com") for a in result.audiences)

    # Profile entries use source="setup_run" and status="proposed"
    assert result.cards
    assert all(e.source == "setup_run" for e in result.cards)
    assert all(e.status == "proposed" for e in result.cards)

    # Cost logged and well under $0.25 ceiling
    assert 0.0 < result.cost_usd < 0.25
    assert any("Research run call 1 complete" in rec.message for rec in caplog.records)


def test_filter_presets_and_cards_drops_uncited_invalid_and_javascript_sources() -> None:
    raw_dict = _load_nplusalpha_fixture()
    raw_dict["business_type_evidence"] = {
        "text": "Invented page citation",
        "source_url": "https://nplusalpha.com/not-in-scan",
    }
    raw_dict["goal_why"] = {
        "text": "XSS attempt",
        "source_url": "javascript:alert(1)",
    }
    raw_dict["main_channel_why"] = {
        "text": "Cited LinkedIn presence on about page.",
        "source_url": "https://nplusalpha.com/about",
    }
    raw_dict["offer"]["bullets"].append(
        {"text": "Uncited bullet", "source_url": "https://invented.example/page"}
    )
    raw_dict["audiences"][0]["source_url"] = "https://nplusalpha.com/never-scanned"

    raw = MarketResearchLLMOutput.model_validate(raw_dict)
    allowed = research_run._build_allowed_url_map(_nplusalpha_entries())

    presets = research_run.filter_presets(raw, allowed)
    assert presets.business_type is None
    assert presets.goal is None
    assert presets.main_channel is not None
    assert presets.main_channel.value == "linkedin"
    assert presets.main_channel.source_url == "https://nplusalpha.com/about"

    offer = research_run.filter_offer(raw, allowed)
    assert len(offer.bullets) == 3
    assert all("Uncited bullet" not in b.text for b in offer.bullets)

    audiences = research_run.filter_audiences(raw, allowed)
    assert len(audiences) == 2
    assert all(a.name != "Software founders" for a in audiences)


@pytest.mark.asyncio
async def test_verify_similar_businesses_drops_marketplaces_self_robots_dead_and_caps_at_8() -> (
    None
):
    candidates = [
        SimilarBusinessCandidateLLM(name="Own Site", website="https://www.nplusalpha.com"),
        SimilarBusinessCandidateLLM(name="Clutch Dir", website="https://clutch.co/agencies"),
        SimilarBusinessCandidateLLM(name="Etsy Shop", website="https://etsy.com/shop/example"),
        SimilarBusinessCandidateLLM(name="IG Profile", website="https://instagram.com/example"),
        SimilarBusinessCandidateLLM(name="Blocked", website="https://robots-blocked.test"),
        SimilarBusinessCandidateLLM(name="Dead", website="https://dead-site.test"),
        SimilarBusinessCandidateLLM(name="Kalungi", website="kalungi.com"),
        SimilarBusinessCandidateLLM(name="GTM Partners", website="gtmpartners.com"),
        SimilarBusinessCandidateLLM(name="Winning by Design", website="winningbydesign.com"),
        SimilarBusinessCandidateLLM(name="CS2", website="cs2marketing.com"),
        SimilarBusinessCandidateLLM(name="OpFocus", website="opfocus.com"),
        SimilarBusinessCandidateLLM(name="Peer 6", website="peer-extra-6.test"),
        SimilarBusinessCandidateLLM(name="Peer 7", website="peer-extra-7.test"),
        SimilarBusinessCandidateLLM(name="Peer 8", website="peer-extra-8.test"),
        SimilarBusinessCandidateLLM(name="Peer 9", website="peer-extra-9.test"),
    ]
    async with httpx.AsyncClient(transport=_similar_sites_transport()) as http:
        kept, logs = await research_run.verify_similar_businesses(
            candidates,
            seller_website_url="https://nplusalpha.com/",
            http_client=http,
            resolver=_public_resolver,
        )

    assert len(kept) == 8
    kept_domains = {s.domain for s in kept}
    assert "nplusalpha.com" not in kept_domains
    assert "clutch.co" not in kept_domains
    assert "etsy.com" not in kept_domains
    assert "instagram.com" not in kept_domains
    assert "robots-blocked.test" not in kept_domains
    assert "dead-site.test" not in kept_domains
    assert any("Checking" in line for line in logs)
    assert any("keeping 8 live sites" in line for line in logs)


def test_setup_market_route_auth_persistence_empty_reply_and_third_call_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    account = AccountSession(
        user_id="user-market-1",
        email="owner@nplusalpha.test",
        email_verified=True,
        access_token="tok-1",
        session_id=None,
    )
    store: dict[str, Any] = {
        "version": 3,
        "owner_id": account.user_id,
        "document": {
            "onboarding": {
                "business_name": "n+alpha Ventures",
                "website_url": "https://nplusalpha.com/",
                # Pre-saved business_type MUST win over Call 1 preset!
                "business_type": "both",
            },
            "preferences": {
                "memory_entries": [e.model_dump(mode="json") for e in _nplusalpha_entries()],
            },
        },
    }
    auth_mode: dict[str, Any] = {"state": "guest"}
    finish_outcomes: list[str] = []

    async def fake_resolve(_req: Any, _resp: Any = None, require_verified: bool = False):
        if auth_mode["state"] == "guest":
            if require_verified:
                raise HTTPException(401, "Sign in required")
            return None
        if auth_mode["state"] == "unverified":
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
        return "op-rerun-1"

    async def fake_finish(outcome: str, **_kwargs: Any) -> None:
        finish_outcomes.append(outcome)

    monkeypatch.setattr("src.api.setup_steps.resolve_account", fake_resolve)
    monkeypatch.setattr("src.api.setup_steps.save_workspace", fake_save)
    monkeypatch.setattr("src.api.seller_memory.load_workspace", fake_load)
    monkeypatch.setattr("src.services.usage_meter.authorize_operation", fake_authorize)
    monkeypatch.setattr("src.services.usage_meter.finish_operation", fake_finish)
    from tests.setup_ledger_fixture import install_setup_ledger

    install_setup_ledger(monkeypatch)
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("RESEARCH_RUN_LIVE", "true")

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

    monkeypatch.setattr("src.services.research_run.verify_similar_businesses", fake_verify)

    client = TestClient(app)

    # 1. Guest & unverified accounts are blocked (verified accounts only)
    assert client.post("/api/v1/setup/market", json={}).status_code == 401
    auth_mode["state"] = "unverified"
    assert client.post("/api/v1/setup/market", json={}).status_code == 403

    # 2. Empty message content from Muse Spark -> plain message, 0 runs charged, no Muse word/emdash
    auth_mode["state"] = "verified"
    empty_client = _RecordingMetaClient(error=MetaAPIError("empty message content"))
    monkeypatch.setattr("src.services.research_run.get_meta_client", lambda: empty_client)
    err_resp = client.post(
        "/api/v1/setup/market",
        json={"rerun": True},
        headers={"X-Muse-Owner": account.user_id},
    )
    assert err_resp.status_code == 502
    err_body = err_resp.json()
    assert err_body["runs_used"] == 0
    assert "muse" not in err_body["detail"].lower()
    assert "\u2014" not in err_body["detail"]
    assert "no run was used" in err_body["detail"].lower()
    assert finish_outcomes == ["failed"]
    assert store["version"] == 3

    # 3. Happy path with recorded nplusalpha_call1.json fixture
    ok_client = _RecordingMetaClient(_load_nplusalpha_fixture())
    monkeypatch.setattr("src.services.research_run.get_meta_client", lambda: ok_client)
    resp = client.post(
        "/api/v1/setup/market",
        json={"expected_version": 3},
        headers={"X-Muse-Owner": account.user_id},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert set(("cards", "log", "presets")) <= set(data.keys())
    assert data["runs_used"] == 0
    assert data["onboarding_calls_used"] == 1
    assert data["version"] == 4
    assert len(data["similar_businesses"]) == 5
    assert len(data["audiences"]) == 3
    assert data["presets"]["business_type"]["value"] == "services"
    assert data["presets"]["goal"]["value"] == "leads"
    assert data["presets"]["main_channel"]["value"] == "linkedin"
    assert data["presets"]["main_channel"]["source_url"] is None
    assert data["presets"]["main_channel"]["guessed"] is True
    # The free setup call still goes through the run ledger, and finishes without charging a run.
    assert finish_outcomes == ["failed", "refunded"]

    # Saved onboarding.business_type ("both") WINS; empty onboarding.goal gets filled ("leads")!
    saved_onb = store["document"]["onboarding"]
    assert saved_onb["business_type"] == "both"
    assert saved_onb["goal"] == "leads"
    # Research stored under preferences.profile_meta.research
    saved_research = store["document"]["preferences"]["profile_meta"]["research"]
    assert saved_research["onboarding_calls_used"] == 1
    assert len(saved_research["similar_businesses"]) == 5
    # Dismissed entry stays dismissed in workspace memory_entries
    saved_entries = store["document"]["preferences"]["memory_entries"]
    dismissed = [e for e in saved_entries if e["id"] == "scan-dismissed-secret"]
    assert len(dismissed) == 1 and dismissed[0]["status"] == "dismissed"
    assert any(e["source"] == "setup_run" for e in saved_entries)

    # 4. Stale expected_version returns 409
    stale = client.post(
        "/api/v1/setup/market",
        json={"expected_version": 3},
        headers={"X-Muse-Owner": account.user_id},
    )
    assert stale.status_code == 409

    # 5. Third Muse call in one onboarding is blocked (HTTP 429, 0 extra Muse calls!)
    store["document"]["preferences"]["profile_meta"]["research"]["onboarding_calls_used"] = 2
    calls_before = len(ok_client.calls)
    blocked = client.post(
        "/api/v1/setup/market",
        json={"expected_version": 4},
        headers={"X-Muse-Owner": account.user_id},
    )
    assert blocked.status_code == 429
    assert len(ok_client.calls) == calls_before
