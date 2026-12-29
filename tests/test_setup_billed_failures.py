"""Offline tests for billed setup failure settlement and Call 1 byte-bounded JSON."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from openai import APIStatusError

from src.api import setup_steps
from src.api.main import app
from src.clients.meta import (
    SPARK_INPUT_MICROS_PER_TOKEN,
    SPARK_OUTPUT_MICROS_PER_TOKEN,
    MetaClient,
)
from src.config import get_settings
from src.services import research_posts, research_run
from tests.test_research_run_review import _setup


def _make_completion(
    content: str | None,
    *,
    finish_reason: str = "stop",
    prompt_tokens: int | None = None,
    completion_tokens: int | None = None,
) -> Any:
    usage = (
        SimpleNamespace(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens)
        if prompt_tokens is not None and completion_tokens is not None
        else None
    )
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content=content),
                finish_reason=finish_reason,
            )
        ],
        usage=usage,
    )


def _fake_openai(handler: Any) -> Any:
    completions = SimpleNamespace(create=handler)
    chat = SimpleNamespace(completions=completions)
    client = SimpleNamespace(chat=chat)
    client.with_options = lambda **_kw: client
    return client


def test_market_block_json_stays_valid_and_within_utf8_byte_budget() -> None:
    huge_payload = {
        "business_name": "🎨" * 200,
        "website_url": "https://studio.test/",
        "allowed_source_urls": [f"https://studio.test/p/{i}" for i in range(40)],
        "profile_entries": [
            {
                "key": f"offer.item.{i}",
                "label": "Product",
                "title": f"Painted Piece {i} <script>" + ("🎨" * 120),
                "value": ("Long description with control \x00 and emojis 🎨 " * 80),
                "price": "$120",
                "source_url": f"https://studio.test/p/{i}",
                "status": "proposed",
            }
            for i in range(30)
        ],
    }
    encoded = research_run.market_block_json(huge_payload)
    assert len(encoded.encode("utf-8")) <= research_run.CALL1_SELLER_BLOCK_MAX_BYTES
    assert "<" not in encoded and ">" not in encoded
    parsed = json.loads(encoded)
    assert parsed["website_url"] == "https://studio.test/"
    assert len(parsed["profile_entries"]) >= 1


def test_two_attempt_worst_case_fits_setup_reservation_for_both_calls() -> None:
    # Call 1: 24,000-byte seller block + system + schema, plus validation retry echoing output.
    call1_sys = len(research_run.MARKET_RESEARCH_SYSTEM_PROMPT.encode("utf-8"))
    call1_in1 = research_run.CALL1_SELLER_BLOCK_MAX_BYTES + call1_sys + 6_000
    call1_in2 = call1_in1 + research_run.CALL1_MAX_OUTPUT_TOKENS * 4
    call1_worst = research_run.estimate_spark_cost_usd(
        call1_in1, research_run.CALL1_MAX_OUTPUT_TOKENS
    ) + research_run.estimate_spark_cost_usd(call1_in2, research_run.CALL1_MAX_OUTPUT_TOKENS)
    assert call1_worst * 1_000_000 <= research_run.SETUP_RESERVED_MICROS

    # Call 2: 16,000-byte seller block + competitor block + system + schema, plus CutRetry.
    call2_sys = len(research_posts.FIRST_POSTS_SYSTEM_PROMPT.encode("utf-8"))
    call2_in = research_posts.CALL2_SELLER_BLOCK_MAX_BYTES + 4_500 + call2_sys + 4_500
    call2_worst = 2 * research_run.estimate_spark_cost_usd(
        call2_in, research_posts.CALL2_MAX_OUTPUT_TOKENS
    )
    assert call2_worst * 1_000_000 <= research_run.SETUP_RESERVED_MICROS
    assert (call1_worst + call2_worst) <= research_run.ONBOARDING_COST_CEILING_USD


def test_setup_posts_cut_failure_settles_billed_micros_from_both_attempts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = _setup(monkeypatch, live=True)
    # Seed Call 1 research so /setup/posts can run Call 2.
    ctx["store"]["document"]["preferences"]["profile_meta"] = {
        "research": {
            "offer": {
                "title": "GTM Strategy Audit",
                "source_url": "https://nplusalpha.com/services",
                "bullets": [],
            },
            "audiences": [
                {
                    "id": "aud-1",
                    "name": "B2B SaaS Founders",
                    "what_to_make": "Share a clear teardown",
                    "why_they_buy": "Need predictable pipeline",
                    "fit_signs": ["Seed to Series B"],
                    "where_they_are": "LinkedIn",
                    "example_types": ["Software founders"],
                    "source_url": "https://nplusalpha.com/services",
                }
            ],
        }
    }

    attempts: list[int] = []

    async def cut_twice(**_kwargs: Any) -> Any:
        attempts.append(1)
        return _make_completion(
            "",
            finish_reason="length",
            prompt_tokens=2000,
            completion_tokens=8192,
        )

    real_client = MetaClient(api_key="test-key", openai_client=_fake_openai(cut_twice))
    monkeypatch.setattr(research_posts, "get_meta_client", lambda: real_client)
    get_settings.cache_clear()

    client = TestClient(app)
    res = client.post("/api/v1/setup/posts", json={})
    assert res.status_code == 502, res.text
    assert len(attempts) == 2  # initial attempt + CutRetry

    settle_calls = [p for name, p in ctx["rpcs"] if name == "muse_settle_setup_call"]
    assert len(settle_calls) == 1
    assert settle_calls[0]["p_success"] is False
    expected_per_attempt = int(
        2000 * SPARK_INPUT_MICROS_PER_TOKEN + 8192 * SPARK_OUTPUT_MICROS_PER_TOKEN
    )
    assert settle_calls[0]["p_cost_micros"] == 2 * expected_per_attempt


def test_setup_market_timeout_mid_provider_call_settles_estimated_cost(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = _setup(monkeypatch, live=True)
    monkeypatch.setattr(setup_steps, "SETUP_EXECUTION_SECONDS", 0.05)

    async def hang_upstream(**_kwargs: Any) -> Any:
        await asyncio.sleep(5)

    real_client = MetaClient(api_key="test-key", openai_client=_fake_openai(hang_upstream))
    monkeypatch.setattr(research_run, "get_meta_client", lambda: real_client)
    get_settings.cache_clear()

    client = TestClient(app)
    res = client.post("/api/v1/setup/market", json={})
    assert res.status_code == 503, res.text

    settle_calls = [p for name, p in ctx["rpcs"] if name == "muse_settle_setup_call"]
    assert len(settle_calls) == 1
    assert settle_calls[0]["p_success"] is False
    assert settle_calls[0]["p_cost_micros"] > 0


def test_setup_market_unbilled_429_refusal_settles_zero_cost(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = _setup(monkeypatch, live=True)

    async def refuse_429(**_kwargs: Any) -> Any:
        req = httpx.Request("POST", "https://api.meta.ai/v1/chat/completions")
        resp = httpx.Response(429, request=req)
        raise APIStatusError("rate limited", response=resp, body=None)

    real_client = MetaClient(api_key="test-key", openai_client=_fake_openai(refuse_429))
    monkeypatch.setattr(research_run, "get_meta_client", lambda: real_client)
    get_settings.cache_clear()

    client = TestClient(app)
    res = client.post("/api/v1/setup/market", json={})
    assert res.status_code == 502, res.text

    settle_calls = [p for name, p in ctx["rpcs"] if name == "muse_settle_setup_call"]
    assert len(settle_calls) == 1
    assert settle_calls[0]["p_success"] is False
    assert settle_calls[0]["p_cost_micros"] == 0
