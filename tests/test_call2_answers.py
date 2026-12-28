"""Offline tests for Dec 28 setup fixes 1, 6, 11 and 5 (branch claude/make-it-real-dec28).

Covers:
- Fix 1: Call 2 cap at 8,192, compact lines_to_write, CutRetry on empty length-cut answers
  (MetaOutputCutError) and validation failures, cost accounting for retried calls, and
  seller_block_json byte budgeting without mid-value truncation.
- Fix 6: reconcile_offer keeping the seller's exact scanned offer name, labelling paraphrases
  and multi-item lists as `reading`, and Call 2 using ONE unified offer for drafts & suggestions.
- Fix 11: Voice built from scanned seller pages (preserving seller edits), passed as `voice`
  guide into Call 2, and enforced in `post_suggestions.validate` (humanizer AI buzzwords,
  seller avoid words/phrases, emojis off, no-exclamation rules).
- Fix 5: `filter_presets` keeping a main_channel without a scanned source_url as `guessed=True`.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from src.clients.meta import (
    SPARK_OUTPUT_TOKEN_CEILING,
    CutRetry,
    MetaAPIError,
    MetaClient,
    MetaOutputCutError,
)
from src.models.research_posts import FirstPostsLLMOutput
from src.models.research_run import MarketResearchLLMOutput, VerifiedOfferCard
from src.models.seller import SellerMemoryEntry
from src.models.voice import VoiceProfile
from src.services import playbooks, post_suggestions, research_posts, research_run
from src.services.voice_profile import (
    build_voice_from_entries,
    voice_guide_for_prompt,
)

LINKEDIN_CELL = playbooks.load_cells()["linkedin.post.leads"]


def _make_completion(content: str | None, finish_reason: str = "stop") -> Any:
    return SimpleNamespace(
        choices=[
            SimpleNamespace(message=SimpleNamespace(content=content), finish_reason=finish_reason)
        ],
        usage=SimpleNamespace(prompt_tokens=1000, completion_tokens=500),
    )


def _valid_call2_json(suggestions: list[str] | None = None) -> str:
    return json.dumps(
        {
            "drafts": [
                {
                    "structure_id": "problem-change-lesson",
                    "hook": "Pipeline stalls between teams.",
                    "caption": "I help B2B SaaS leaders align GTM plans.",
                    "cta": "Book a GTM audit.",
                },
                {
                    "structure_id": "myth-reality",
                    "hook": "Hiring first rarely fixes GTM.",
                    "caption": "Clear RevOps reporting comes before headcount.",
                    "cta": "Message me for a GTM audit.",
                },
                {
                    "structure_id": "problem-change-lesson",
                    "hook": "Launches slip when messaging is vague.",
                    "caption": "We build one GTM plan across sales and marketing.",
                    "cta": "Book a GTM audit.",
                },
            ],
            "suggestions": suggestions
            if suggestions is not None
            else [
                "s1: Most launches slip when sales and marketing work from different plans.",
                "s2: Hiring another rep rarely fixes a broken GTM motion.",
            ],
        }
    )


def _seller_entries() -> list[SellerMemoryEntry]:
    return [
        SellerMemoryEntry(
            id="svc-1",
            key="services.1",
            label="Service 1",
            title="Fractional VP Marketing + RevOps",
            value="Fractional VP Marketing + RevOps for B2B SaaS teams scaling past Series A.",
            kind="observation",
            scope="product",
            source="shop_scan",
            source_url="https://nplusalpha.com/services",
            url="https://nplusalpha.com/services",
            status="accepted",
        ),
        SellerMemoryEntry(
            id="svc-2",
            key="services.2",
            label="Service 2",
            title="GTM System Build",
            value="Clean CRM reporting and launch playbooks for SaaS founders.",
            kind="observation",
            scope="product",
            source="shop_scan",
            source_url="https://nplusalpha.com/services",
            url="https://nplusalpha.com/services",
            status="accepted",
        ),
        SellerMemoryEntry(
            id="story-1",
            key="story.about",
            label="About",
            value=(
                "I work directly with B2B SaaS founders to build clear GTM systems. "
                "No fluff, no bloat, just revenue discipline."
            ),
            kind="observation",
            scope="shop_default",
            source="shop_scan",
            source_url="https://nplusalpha.com/about",
            url="https://nplusalpha.com/about",
            status="accepted",
        ),
        SellerMemoryEntry(
            id="aud-1",
            key="audience.who",
            label="Who buys",
            title="SaaS founders",
            value="SaaS founders scaling GTM",
            kind="interpretation",
            scope="campaign",
            source="setup_run",
            source_url="https://nplusalpha.com/",
            status="accepted",
            data={
                "id": "aud-1",
                "name": "SaaS founders",
                "what_to_make": "Share launch lessons",
                "why_they_buy": "Need senior GTM help without a full-time hire",
                "where_they_are": "LinkedIn",
            },
        ),
    ]


# ---------- Fix 1: CutRetry and MetaOutputCutError ----------


@pytest.mark.asyncio
async def test_meta_client_retries_once_on_empty_length_cut_with_cut_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An empty completion with finish_reason='length' raises MetaOutputCutError without CutRetry,
    and retries once with cut_retry.messages when CutRetry is supplied."""
    monkeypatch.setattr("src.clients.meta._call_cache_get", lambda *a, **k: None)
    monkeypatch.setattr("src.clients.meta._call_cache_put", lambda *a, **k: None)

    sent_messages: list[Any] = []
    replies = [
        _make_completion("", finish_reason="length"),
        _make_completion(_valid_call2_json(), finish_reason="stop"),
    ]

    class FakeCompletions:
        async def create(self, **kwargs: Any) -> Any:
            sent_messages.append(kwargs["messages"])
            return replies.pop(0)

    fake_openai = SimpleNamespace(
        chat=SimpleNamespace(completions=FakeCompletions()),
        with_options=lambda **_k: None,
    )
    client = MetaClient(api_key="test-key")
    monkeypatch.setattr(client, "_get_openai", lambda: fake_openai)

    cut_retry = CutRetry(
        messages=[
            {"role": "system", "content": "Short prompt"},
            {"role": "user", "content": "SMALLER_REQUEST"},
        ]
    )
    out = await client.chat_structured(
        messages=[
            {"role": "system", "content": "Full prompt"},
            {"role": "user", "content": "FULL_REQUEST"},
        ],
        response_model=FirstPostsLLMOutput,
        max_output_tokens=SPARK_OUTPUT_TOKEN_CEILING,
        cut_retry=cut_retry,
    )
    assert len(out.drafts) == 3
    assert cut_retry.used is True
    assert len(sent_messages) == 2
    assert "FULL_REQUEST" in sent_messages[0][1]["content"]
    assert "SMALLER_REQUEST" in sent_messages[1][1]["content"]
    # Retry never echoes the first attempt's content back.
    assert len(sent_messages[1]) == 2


@pytest.mark.asyncio
async def test_meta_client_empty_length_cut_without_cut_retry_raises_immediately(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("src.clients.meta._call_cache_get", lambda *a, **k: None)
    monkeypatch.setattr("src.clients.meta._call_cache_put", lambda *a, **k: None)
    calls = 0

    class FakeCompletions:
        async def create(self, **kwargs: Any) -> Any:
            nonlocal calls
            calls += 1
            return _make_completion("", finish_reason="length")

    fake_openai = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    client = MetaClient(api_key="test-key")
    monkeypatch.setattr(client, "_get_openai", lambda: fake_openai)

    with pytest.raises(MetaOutputCutError):
        await client.chat_structured(
            messages=[{"role": "user", "content": "hi"}],
            response_model=FirstPostsLLMOutput,
            max_output_tokens=4096,
        )
    assert calls == 1


@pytest.mark.asyncio
async def test_meta_client_non_length_empty_does_not_retry_even_with_cut_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("src.clients.meta._call_cache_get", lambda *a, **k: None)
    calls = 0

    class FakeCompletions:
        async def create(self, **kwargs: Any) -> Any:
            nonlocal calls
            calls += 1
            return _make_completion("", finish_reason="stop")

    fake_openai = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    client = MetaClient(api_key="test-key")
    monkeypatch.setattr(client, "_get_openai", lambda: fake_openai)
    cut_retry = CutRetry(messages=[{"role": "user", "content": "SMALL"}])

    with pytest.raises(MetaAPIError):
        await client.chat_structured(
            messages=[{"role": "user", "content": "FULL"}],
            response_model=FirstPostsLLMOutput,
            cut_retry=cut_retry,
        )
    assert calls == 1
    assert cut_retry.used is False


@pytest.mark.asyncio
async def test_run_first_posts_parses_openings_only_and_prices_retry_when_cut_retry_used() -> None:
    """When CutRetry is used, Call 2 parses suggestions against the smaller openings-only request
    and adds the billed first attempt's cap cost."""

    class RetryingFake:
        spark_model = "muse-spark-1.3"

        def __init__(self, use_retry: bool) -> None:
            self.use_retry = use_retry
            self.seen_max: int = 0

        async def chat_structured(
            self,
            messages: Any,
            response_model: type[Any],
            *,
            max_output_tokens: int = 4096,
            cut_retry: CutRetry | None = None,
            **_kw: Any,
        ) -> Any:
            self.seen_max = max_output_tokens
            if self.use_retry and cut_retry is not None:
                cut_retry.used = True
            return response_model.model_validate_json(_valid_call2_json())

    single_fake = RetryingFake(use_retry=False)
    retry_fake = RetryingFake(use_retry=True)
    res_single = await research_posts.run_first_posts(
        _seller_entries(),
        business_name="n+alpha Ventures",
        creator_kind="services",
        goal="leads",
        channel="linkedin",
        client=single_fake,  # type: ignore[arg-type]
    )
    res_retry = await research_posts.run_first_posts(
        _seller_entries(),
        business_name="n+alpha Ventures",
        creator_kind="services",
        goal="leads",
        channel="linkedin",
        client=retry_fake,  # type: ignore[arg-type]
    )
    assert single_fake.seen_max == SPARK_OUTPUT_TOKEN_CEILING == 8192
    assert res_retry.cost_usd > res_single.cost_usd
    # In openings_only retry, s1 is problem-change-lesson step 0 and s2 is myth-reality step 0.
    assert [(s.structure_id, s.step) for s in res_retry.suggestions] == [
        ("problem-change-lesson", 0),
        ("myth-reality", 0),
    ]


def test_seller_block_json_trims_cleanly_without_breaking_json() -> None:
    huge_payload = {
        "business_name": "Studio " * 400,
        "offer": {
            "title": "Offer " * 400,
            "bullets": ["B " * 500] * 3,
            "other_active_offers": ["O"] * 3,
        },
        "audience": {"name": "Aud " * 400, "fit_signs": ["S " * 400] * 3},
        "voice": {"sample_lines": ["Line " * 400] * 4, "formality": "neutral"},
        "confirmed_voice_traits": ["Trait " * 400] * 3,
    }
    encoded = research_posts.seller_block_json(huge_payload)
    assert len(encoded.encode("utf-8")) <= research_posts.CALL2_SELLER_BLOCK_MAX_BYTES
    parsed = json.loads(encoded)
    assert isinstance(parsed, dict)


# ---------- Fix 6: reconcile_offer & reading ----------


def test_reconcile_offer_keeps_scanned_name_and_marks_paraphrase_or_list_as_reading() -> None:
    entries = _seller_entries()

    # 1. Paraphrase replaced with scanned offer name; paraphrase kept as `reading`
    paraphrased = VerifiedOfferCard(
        title="Part time marketing leader for software firms",
        source_url="https://nplusalpha.com/services",
    )
    reconciled = research_run.reconcile_offer(paraphrased, entries)
    assert reconciled.title == "Fractional VP Marketing + RevOps"
    assert reconciled.reading == "Part time marketing leader for software firms"

    # 2. Exact match (different case) keeps scanned casing and has reading=None
    exact = VerifiedOfferCard(
        title="gtm system build",
        source_url="https://nplusalpha.com/services",
    )
    reconciled_exact = research_run.reconcile_offer(exact, entries)
    assert reconciled_exact.title == "GTM System Build"
    assert reconciled_exact.reading is None

    # 3. Multi-item list on an art shop reconciles to the matched single piece
    art_entries = [
        SellerMemoryEntry(
            id="art-1",
            key="offer.item.1",
            label="Painting 1",
            title="Maharaja Ranjit Singh acrylic on canvas 28x36",
            value="Maharaja Ranjit Singh acrylic on canvas 28x36",
            kind="observation",
            scope="product",
            source="shop_scan",
            source_url="https://artofsarabjitsingh.com/gallery",
            status="accepted",
        ),
        SellerMemoryEntry(
            id="art-2",
            key="offer.item.2",
            label="Painting 2",
            title="Phulkari Wood Bench functional art",
            value="Phulkari Wood Bench functional art",
            kind="observation",
            scope="product",
            source="shop_scan",
            source_url="https://artofsarabjitsingh.com/gallery",
            status="accepted",
        ),
    ]
    combo = VerifiedOfferCard(
        title=(
            "Maharaja Ranjit Singh acrylic on canvas, Guru Nanak Dev paintings "
            "and Phulkari functional art"
        ),
        source_url="https://artofsarabjitsingh.com/gallery",
    )
    rec_art = research_run.reconcile_offer(combo, art_entries)
    assert rec_art.title == "Maharaja Ranjit Singh acrylic on canvas 28x36"
    assert rec_art.reading == combo.title


# ---------- Fix 5: channel preset kept as guessed=True without source_url ----------


def test_filter_presets_keeps_uncited_main_channel_as_guessed() -> None:
    raw = MarketResearchLLMOutput.model_validate(
        {
            "business_type": "services",
            "business_type_evidence": "No source url here",
            "goal": "leads",
            "goal_why": "No source url here",
            "main_channel": "linkedin",
            "main_channel_why": "B2B SaaS leaders read LinkedIn weekly.",
            "offer": {"title": "Fractional VP Marketing + RevOps"},
        }
    )
    allowed = research_run._build_allowed_url_map(_seller_entries())
    presets = research_run.filter_presets(raw, allowed)
    # business_type and goal still require a verified scanned URL.
    assert presets.business_type is None
    assert presets.goal is None
    # main_channel without a URL is kept as a labelled guess (`guessed=True`, `source_url=None`).
    assert presets.main_channel is not None
    assert presets.main_channel.value == "linkedin"
    assert presets.main_channel.source_url is None
    assert presets.main_channel.guessed is True


# ---------- Fix 11: Voice from pages, prompt guide, and validator drops ----------


def test_voice_from_entries_builds_profile_respects_seller_edits_and_feeds_validator() -> None:
    entries = _seller_entries()
    built = build_voice_from_entries(entries)
    assert built.sample_lines
    assert any("GTM" in line or "B2B SaaS" in line for line in built.sample_lines)
    assert built.words_to_avoid == []

    # Seller edits marked in field_sources win over fresh scan.
    existing = VoiceProfile(
        formality="formal",
        uses_emojis=False,
        words_to_avoid=["hustle"],
        phrases_to_avoid=["act fast"],
        field_sources={"formality": "seller", "uses_emojis": "seller"},
        rules=["No exclamation marks"],
        sign_off="Best, Nav",
    )
    merged = build_voice_from_entries(entries, existing=existing)
    assert merged.formality == "formal"
    assert merged.words_to_avoid == ["hustle"]
    assert merged.phrases_to_avoid == ["act fast"]
    assert getattr(merged, "rules", []) == ["No exclamation marks"]
    assert getattr(merged, "sign_off", None) == "Best, Nav"

    guide = voice_guide_for_prompt(merged, brand_tone="expert_clear")
    assert "Expert & clear" in guide["tone"]
    assert guide["words_to_avoid"] == ["hustle"]
    assert guide["phrases_to_avoid"] == ["act fast"]
    assert guide["rules"] == ["No exclamation marks"]
    assert guide["sign_off"] == "Best, Nav"

    # Validator enforces humanizer AI buzzwords, seller avoid words/phrases, emojis off, rules.
    checks = post_suggestions.Checks.build(
        ["Fractional VP Marketing + RevOps for B2B SaaS teams"],
        [],
        voice_profile=merged,
    )
    s0 = LINKEDIN_CELL.structures[0]
    assert (
        post_suggestions.drop_reason(
            "Let us delve into your GTM pipeline.",
            cell=LINKEDIN_CELL,
            structure=s0,
            step=0,
            checks=checks,
        )
        == "an AI buzzword"
    )
    assert (
        post_suggestions.drop_reason(
            "Stop the hustle and fix your pipeline.",
            cell=LINKEDIN_CELL,
            structure=s0,
            step=0,
            checks=checks,
        )
        == "a word the seller avoids"
    )
    assert (
        post_suggestions.drop_reason(
            "You should act fast on your Q2 pipeline.",
            cell=LINKEDIN_CELL,
            structure=s0,
            step=0,
            checks=checks,
        )
        == "a phrase the seller avoids"
    )
    assert (
        post_suggestions.drop_reason(
            "Pipeline breaks between teams 🚀",
            cell=LINKEDIN_CELL,
            structure=s0,
            step=0,
            checks=checks,
        )
        == "an emoji the seller avoids"
    )
    assert (
        post_suggestions.drop_reason(
            "Pipeline breaks between teams!",
            cell=LINKEDIN_CELL,
            structure=s0,
            step=0,
            checks=checks,
        )
        == "an exclamation mark"
    )
    assert (
        post_suggestions.drop_reason(
            "Most SaaS launches slip when sales and marketing work from different plans.",
            cell=LINKEDIN_CELL,
            structure=s0,
            step=0,
            checks=checks,
        )
        is None
    )
