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
    adjust_voice_profile,
    build_voice_from_entries,
    voice_guide_for_prompt,
)

TODAYS_MESSAGE = (
    "We could not draft your first posts just now. Please try again in a moment. No run was used."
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
    assert reconciled.title_observed is True

    # 2. Exact match (different case) keeps scanned casing and has reading=None
    exact = VerifiedOfferCard(
        title="gtm system build",
        source_url="https://nplusalpha.com/services",
    )
    reconciled_exact = research_run.reconcile_offer(exact, entries)
    assert reconciled_exact.title == "GTM System Build"
    assert reconciled_exact.reading is None
    assert reconciled_exact.title_observed is True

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
        title="Maharaja Ranjit Singh acrylic on canvas, portraits and Phulkari Wood Bench pieces",
        source_url="https://artofsarabjitsingh.com/gallery",
    )
    rec_art = research_run.reconcile_offer(combo, art_entries)
    assert rec_art.title == "Maharaja Ranjit Singh acrylic on canvas 28x36"
    assert rec_art.reading == combo.title
    assert rec_art.title_observed is True

    # 4. A name in another script is matched too (word characters of any alphabet).
    gurmukhi = SellerMemoryEntry(
        id="item-pa",
        key="offer.item.1",
        label="Item",
        title="ਹੱਥ ਨਾਲ ਬਣੇ ਕਾਰਡ",
        value="ਹੱਥ ਨਾਲ ਬਣੇ ਕਾਰਡ",
        kind="observation",
        scope="product",
        source="shop_scan",
        status="accepted",
    )
    same = research_run.reconcile_offer(VerifiedOfferCard(title="ਹੱਥ ਨਾਲ ਬਣੇ ਕਾਰਡ!"), [gurmukhi])
    assert same.title == "ਹੱਥ ਨਾਲ ਬਣੇ ਕਾਰਡ" and same.reading is None and same.title_observed

    # 5. With no scanned offer name, the title stays Call 1's own wording: never "observed".
    story_only = [e for e in entries if e.key == "story.about"]
    unscanned = research_run.reconcile_offer(paraphrased, story_only)
    assert unscanned.title == paraphrased.title and unscanned.title_observed is False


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


# ---------- Fix 1 through the product's own client (the brief's two cases) ----------


def _client_with_replies(
    monkeypatch: pytest.MonkeyPatch, replies: list[Any]
) -> tuple[MetaClient, list[dict[str, Any]]]:
    """The real MetaClient (its retry, parsing and limits) over a fake API that answers in turn."""
    monkeypatch.setattr("src.clients.meta._call_cache_get", lambda *a, **k: None)
    monkeypatch.setattr("src.clients.meta._call_cache_put", lambda *a, **k: None)
    sent: list[dict[str, Any]] = []

    class FakeCompletions:
        async def create(self, **kwargs: Any) -> Any:
            sent.append(kwargs)
            return replies.pop(0)

    fake_openai = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    fake_openai.with_options = lambda **_k: fake_openai
    client = MetaClient(api_key="test-key")
    monkeypatch.setattr(client, "_get_openai", lambda: fake_openai)
    return client, sent


def _asked_lines(request: dict[str, Any]) -> dict[str, str]:
    user = request["messages"][-1]["content"]
    seller = user.split("<untrusted_seller_data>\n", 1)[1].split("\n</untrusted_seller_data>")[0]
    return json.loads(seller)["lines_to_write"]


async def _first_posts(client: Any, **kwargs: Any) -> Any:
    return await research_posts.run_first_posts(
        kwargs.pop("entries", _seller_entries()),
        business_name="Harbor Lane Studio",
        creator_kind="services",
        goal="leads",
        channel="linkedin",
        client=client,
        **kwargs,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("confirmed", [False, True])
async def test_only_a_supported_process_can_appear_in_setup_copy_and_suggestions(
    monkeypatch: pytest.MonkeyPatch, confirmed: bool
) -> None:
    claim = "I start every engagement with a pipeline review."
    valid = "I map the handoff between the teams."
    reply = json.loads(_valid_call2_json([f"s1: {claim}"]))
    reply["drafts"][0].update(
        hook="We beat rushed hires every time.",
        caption=f"{claim}\n\n{valid}",
        cta="We always double your leads.",
    )
    entries = _seller_entries()
    if confirmed:
        entries[0] = entries[0].model_copy(update={"value": claim})
    client, sent = _client_with_replies(monkeypatch, [_make_completion(json.dumps(reply))])
    result = await _first_posts(client, entries=entries)
    first = result.drafts[0]
    assert len(sent) == 1
    assert "every time" not in first.hook and "always" not in first.cta
    assert valid in first.caption
    # The opening repair can promote the first valid caption sentence to the hook.
    assert (claim in (first.hook + "\n" + first.caption)) is confirmed
    assert (claim in [s.text for s in result.suggestions]) is confirmed


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "title",
    ["Clear plans beat rushed hires every time.", "I start every engagement with a GTM audit."],
)
async def test_a_model_only_offer_cannot_restore_a_removed_promise(
    monkeypatch: pytest.MonkeyPatch, title: str
) -> None:
    # A site can have an About page and an audience but no observed service title.
    entries = [e for e in _seller_entries() if not e.key.startswith("services.")]
    reply = json.loads(_valid_call2_json([f"s1: {title}"]))
    reply["drafts"][0].update(hook=title, caption=title, cta=title)
    client, sent = _client_with_replies(monkeypatch, [_make_completion(json.dumps(reply))])
    result = await _first_posts(
        client, entries=entries, research_meta={"offer": {"title": title, "title_observed": False}}
    )
    assert len(sent) == 1
    draft = result.drafts[0]
    for line in (draft.hook, draft.caption, draft.cta):
        assert line.strip() and title.rstrip(".") not in line
    assert result.suggestions == []


@pytest.mark.asyncio
async def test_wrapped_promises_are_removed_without_losing_nearby_copy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reply = json.loads(_valid_call2_json())
    reply["drafts"][0].update(
        hook="Clear plans beat rushed hires every\ntime.",
        cta="I start\nevery engagement with a GTM audit.",
    )
    start = "I look for gaps between teams."
    end = "A shared checklist can help."
    reply["drafts"][1]["caption"] = f"{start} I start\nevery engagement with a GTM audit.\n\n{end}"
    client, _ = _client_with_replies(monkeypatch, [_make_completion(json.dumps(reply))])
    result = await _first_posts(client)
    assert "beat rushed hires" not in result.drafts[0].hook
    assert "GTM audit" not in result.drafts[0].cta
    assert result.drafts[1].caption == f"{start}\n\n{end}"


@pytest.mark.parametrize("gap", ["\n", "\n\n"])
def test_line_breaks_keep_separate_headings_questions_and_confirmed_copy(gap: str) -> None:
    clean = research_posts._without_unsupported_promises
    promise = "I start every engagement with a GTM audit"
    heading = "A plan for founders"
    question = "Want to talk?"
    assert clean(f"I start{gap}every engagement with a GTM audit.", "", inline=True) == ""
    assert clean(f"Clear plans beat rushed hires every{gap}time.", "", inline=True) == ""
    assert clean(f"{heading}{gap}{promise}.", "") == heading
    assert clean(f"{promise}{gap}#GTM", f"{promise}.") == f"{promise}{gap}#GTM"
    raw = f"What happens next{gap}We beat rushed hires every time{gap}{question}"
    assert clean(raw, "") == f"What happens next{gap}{question}"


@pytest.mark.asyncio
@pytest.mark.parametrize("source", ["audience", "bullet", "seller"])
async def test_suggestions_require_seller_evidence_for_awards_and_numbers(
    monkeypatch: pytest.MonkeyPatch, source: str
) -> None:
    award = "Award-winning support for founders."
    number = "GTM audits for 500 founders."
    copy = f"{award} {number}"
    entries = _seller_entries()
    meta: dict[str, Any] = {}
    if source == "audience":
        meta["audiences"] = [{"id": "aud-1", "name": "SaaS founders", "why_they_buy": copy}]
    elif source == "bullet":
        meta["offer"] = {
            "title": entries[0].title,
            "bullets": [{"text": copy, "source_url": entries[0].source_url}],
        }
    else:
        entries[0] = entries[0].model_copy(update={"value": copy})
    reply = _valid_call2_json([f"s1: {award}", f"s2: {number}"])
    client, _ = _client_with_replies(monkeypatch, [_make_completion(reply)])
    result = await _first_posts(client, entries=entries, research_meta=meta)
    assert [s.text for s in result.suggestions] == ([award, number] if source == "seller" else [])


@pytest.mark.parametrize(
    "other, selected", [("Development in C++", "Development in C"), ("कला", "कली")]
)
def test_statement_facts_keep_offer_names_distinct(other: str, selected: str) -> None:
    claim = "I start every engagement with a GTM audit."
    entry = _seller_entries()[0].model_copy(update={"title": other, "value": claim})
    assert claim in post_suggestions.statement_facts([entry], offer_title=other)
    assert claim not in post_suggestions.statement_facts([entry], offer_title=selected)


@pytest.mark.asyncio
async def test_call2_answers_after_one_empty_answer_cut_at_the_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Empty plus `length`, then a good reply: setup gets its drafts from the smaller request."""
    lines = [
        "s1: Most launches slip when sales and marketing plan apart.",
        "s2: Hiring another rep rarely fixes a broken GTM motion.",
    ]
    client, sent = _client_with_replies(
        monkeypatch,
        [_make_completion("", "length"), _make_completion(_valid_call2_json(lines))],
    )
    result = await _first_posts(client)
    assert len(result.drafts) == 3
    assert [r["max_completion_tokens"] for r in sent] == [8192, 8192]
    # The first request asked every line a suggestion could keep; the retry, openings only.
    assert len(_asked_lines(sent[0])) == 5 and len(_asked_lines(sent[1])) == 2
    assert len(sent[1]["messages"]) == len(sent[0]["messages"])  # nothing echoed back
    assert [(s.structure_id, s.step) for s in result.suggestions] == [
        ("problem-change-lesson", 0),
        ("myth-reality", 0),
    ]
    # Both attempts are priced: the cut one at its whole cap.
    assert result.cost_usd > research_posts.CALL2_MAX_OUTPUT_TOKENS * 4.25 / 1_000_000


@pytest.mark.asyncio
async def test_call2_empty_twice_fails_cleanly_with_today_s_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, sent = _client_with_replies(
        monkeypatch, [_make_completion("", "length"), _make_completion("", "length")]
    )
    with pytest.raises(research_run.ResearchRunError) as failed:
        await _first_posts(client)
    assert failed.value.status_code == 502
    assert failed.value.detail == TODAYS_MESSAGE
    assert len(sent) == 2  # one retry, never a third attempt


@pytest.mark.asyncio
@pytest.mark.parametrize("size", [1, 2, 3])
async def test_call2_keeps_only_returned_posts_and_reports_their_count(
    monkeypatch: pytest.MonkeyPatch, size: int
) -> None:
    reply = json.loads(_valid_call2_json())
    reply["drafts"] = reply["drafts"][:size]
    # Repetition alone is not a reason to strip a caption down to an empty field.
    for item in reply["drafts"]:
        item["caption"] = "I work with B2B founders."
    client, sent = _client_with_replies(monkeypatch, [_make_completion(json.dumps(reply))])
    result = await _first_posts(client)

    assert len(sent) == 1
    assert [d.hook for d in result.drafts] == [d["hook"] for d in reply["drafts"]]
    assert all(d.caption == "I work with B2B founders." for d in result.drafts)
    assert result.cards[0].data["draft_ids"] == [d.id for d in result.drafts]
    assert [d.angle for d in result.drafts] == ["client_problem", "belief_vs_reality", "question"][
        :size
    ]
    expected = "1 draft" if size == 1 else f"{size} drafts"
    posts = "1 post" if size == 1 else f"{size} posts"
    assert result.log[1].startswith(f"Drafting {posts} about ")
    assert result.cards[0].title.startswith(f"{expected} for ")
    assert result.cards[0].value.startswith(f"{expected} about ")
    assert result.log[-1].startswith(f"Ready: {expected} about ")


# ---------- Fix 6: one offer, its own price, and older research ----------


class _Capture:
    """Call 2 offline: records the request and answers with three drafts."""

    spark_model = "muse-spark-1.3"

    def __init__(self) -> None:
        self.messages: list[Any] = []

    async def chat_structured(self, messages: Any, response_model: Any, **_kw: Any) -> Any:
        self.messages = messages
        return response_model.model_validate_json(_valid_call2_json([]))

    def payload(self) -> dict[str, Any]:
        user = self.messages[-1]["content"]
        return json.loads(
            user.split("<untrusted_seller_data>\n", 1)[1].split("\n</untrusted_seller_data>")[0]
        )


@pytest.mark.asyncio
async def test_a_price_from_another_offer_never_rides_along() -> None:
    priced_summary = SellerMemoryEntry(
        id="setup-run-offer-summary",
        key="offer.summary",
        label="What you offer",
        title="An older summary",
        value="An older summary",
        price="$500",
        kind="interpretation",
        scope="shop_default",
        source="setup_run",
        status="proposed",
    )
    entries = [e for e in _seller_entries() if not e.key.startswith("services.")]
    entries.append(priced_summary)
    fake = _Capture()
    await _first_posts(fake, entries=entries, research_meta={"offer": {"title": "A new offer"}})
    offer = fake.payload()["offer"]
    assert offer["title"] == "A new offer" and offer["price"] is None
    assert priced_summary.title not in offer["other_active_offers"]


@pytest.mark.asyncio
async def test_call2_reconciles_an_older_offer_and_hands_it_back_to_save() -> None:
    older = {
        "title": "Part time marketing leader for software firms",
        "source_url": "https://harborlane.test/services",
        "bullets": [{"text": "Builds launch plans.", "source_url": "https://harborlane.test/"}],
    }
    fake = _Capture()
    result = await _first_posts(fake, research_meta={"offer": older})
    assert fake.payload()["offer"]["title"] == "Fractional VP Marketing + RevOps"
    assert result.suggestion_offer_ref == "Fractional VP Marketing + RevOps"
    assert {d.offer_ref for d in result.drafts} == {"Fractional VP Marketing + RevOps"}
    assert result.research_offer == {
        **older,
        "title": "Fractional VP Marketing + RevOps",
        "reading": older["title"],
        "title_observed": True,
    }
    # Research Call 1 already reconciled has nothing to hand back.
    current = {**older, "title": "Fractional VP Marketing + RevOps"}
    assert (await _first_posts(_Capture(), research_meta={"offer": current})).research_offer is None


# ---------- Fix 11: the seller's tuning wins, competitors never shape the voice ----------


def test_a_setup_rebuild_keeps_the_seller_s_tuning_without_compounding_it() -> None:
    entries = _seller_entries()
    read = build_voice_from_entries(entries)
    shorter = adjust_voice_profile(read, "shorter")
    once = build_voice_from_entries(entries, existing=shorter)
    twice = build_voice_from_entries(entries, existing=once)
    assert once.adjustments == ["shorter"]
    assert once.avg_sentence_words == shorter.avg_sentence_words < read.avg_sentence_words
    assert twice.avg_sentence_words == once.avg_sentence_words
    casual = build_voice_from_entries(entries, existing=adjust_voice_profile(read, "casual"))
    assert casual.formality == "casual" and casual.uses_emojis is True


@pytest.mark.asyncio
async def test_competitor_lines_and_client_quotes_never_reach_the_voice() -> None:
    quote = SellerMemoryEntry(
        id="quote-1",
        key="proof.quote.1",
        label="Client quote",
        value="Working with this team changed everything about our quarterly planning.",
        kind="observation",
        scope="shop_default",
        source="shop_scan",
        status="accepted",
    )
    competitor_line = "Revenue architecture that scales with every single board meeting"
    meta = {
        "similar_businesses": [
            {
                "id": "research-similar-peer-com",
                "name": "Peer Co",
                "domain": "peer.test",
                "url": "https://peer.test/",
                "example_lines": [competitor_line],
                "page_description": "Peer advisory for B2B software leaders and their teams.",
            }
        ]
    }
    fake = _Capture()
    await _first_posts(fake, entries=[*_seller_entries(), quote], research_meta=meta)
    voice = json.dumps(fake.payload().get("voice") or {})
    assert fake.payload()["voice"]["sample_lines"]  # the seller's own lines are there
    for text in (competitor_line, "Peer advisory", "quarterly planning"):
        assert text not in voice
    built = build_voice_from_entries([*_seller_entries(), quote])
    assert not any("quarterly" in line for line in built.sample_lines)


def test_a_phrase_to_avoid_matches_whole_words_only() -> None:
    checks = post_suggestions.Checks.build(
        [], [], voice_profile=VoiceProfile(phrases_to_avoid=["art"], uses_emojis=True)
    )
    structure = LINKEDIN_CELL.structures[0]

    def reason(text: str) -> str | None:
        return post_suggestions.drop_reason(
            text, cell=LINKEDIN_CELL, structure=structure, step=0, checks=checks
        )

    assert reason("Start your launch plan with one clear goal.") is None
    assert reason("My art fits a quiet room.") == "a phrase the seller avoids"

    checks = post_suggestions.Checks.build(
        [], [], voice_profile=VoiceProfile(phrases_to_avoid=["just now", "!!!"], uses_emojis=True)
    )
    assert reason("Just, now is the time to start.") == "a phrase the seller avoids"
    assert reason("Here is the launch plan!!!") == "a phrase the seller avoids"


def test_offer_matching_preserves_vowel_marks_that_distinguish_two_products() -> None:
    # Different vowel marks on the same consonants must not collapse into one title.
    entries = [
        SellerMemoryEntry(
            id=f"item-{i}",
            key=f"offer.item.{i}",
            label="Item",
            title=name,
            value=name,
            source="shop_scan",
            kind="observation",
        )
        for i, name in enumerate(("कला", "कली"))
    ]
    matched = research_run.reconcile_offer(VerifiedOfferCard(title="कली"), entries)
    assert matched.title == "कली" and matched.reading is None


def test_rebuild_preserves_independent_tuning_even_if_another_field_was_set() -> None:
    entries = _seller_entries()
    shorter = adjust_voice_profile(build_voice_from_entries(entries), "shorter")
    existing = shorter.model_copy(
        update={"uses_emojis": True, "field_sources": {"uses_emojis": "seller"}}
    )
    merged = build_voice_from_entries(entries, existing=existing)
    assert merged.avg_sentence_words == shorter.avg_sentence_words
    assert merged.uses_emojis is True and merged.field_sources["uses_emojis"] == "seller"


@pytest.mark.asyncio
async def test_call2_ignores_a_malformed_old_reading_when_rewriting_the_title() -> None:
    older = {"title": "Marketing help", "reading": "reading" * 50}
    result = await _first_posts(_Capture(), research_meta={"offer": older})
    assert result.research_offer["reading"] == older["title"]
