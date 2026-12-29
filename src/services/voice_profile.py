"""Track J: Seller Voice Profile extraction, similarity checking, and humanizer cleaning."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from src.models.seller import SellerMemoryEntry
from src.models.voice import FormalityLevel, VoiceAdjustment, VoiceProfile
from src.services.brand_tone import tone_prompt_line
from src.utils.humanizer import BANNED_AI_WORDS, clean_text

# Common stopwords to exclude from recurring vocabulary
_STOPWORDS = frozenset(
    {
        "the", "a", "an", "and", "or", "in", "on", "at", "to", "for", "with", "by", "from",
        "of", "is", "are", "was", "were", "it", "this", "that", "my", "your", "our", "their",
        "i", "we", "you", "me", "us", "be", "been", "have", "has", "had", "do", "does", "did",
        "but", "so", "if", "as", "about", "into", "through", "after", "over", "between", "out",
    }
)  # fmt: skip

_EMOJI_RE = re.compile(
    r"[\U00010000-\U0010ffff\u2600-\u27bf\u2300-\u23ff\u2b50\u200d\ufe0f]",
    re.UNICODE,
)
_HASHTAG_RE = re.compile(r"#\w+", re.UNICODE)


def _split_sentences(text: str) -> list[str]:
    """Split text into individual sentences, stripping excess whitespace."""
    raw = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [s.strip() for s in raw if s.strip()]


def _tokenize(text: str) -> list[str]:
    """Extract lowercased word tokens."""
    return re.findall(r"\b[a-z]{3,}\b", text.lower())


def check_inspiration_similarity(
    candidate_text: str,
    inspiration_texts: list[str],
    threshold: float = 0.5,
) -> tuple[bool, str | None]:
    """Check whether candidate copy copies or closely mimics any sentence from inspiration text.

    Returns:
        (is_plagiarized, matching_inspiration_sentence_or_none)
    """
    if not candidate_text or not inspiration_texts:
        return False, None

    candidate_sentences = _split_sentences(candidate_text)
    inspiration_sentences: list[str] = []
    for insp in inspiration_texts:
        inspiration_sentences.extend(_split_sentences(insp))

    for cand_sent in candidate_sentences:
        cand_tokens = set(_tokenize(cand_sent))
        if len(cand_tokens) < 4:
            continue

        for insp_sent in inspiration_sentences:
            insp_tokens = set(_tokenize(insp_sent))
            if len(insp_tokens) < 4:
                continue

            intersection = cand_tokens.intersection(insp_tokens)
            union = cand_tokens.union(insp_tokens)
            jaccard = len(intersection) / len(union) if union else 0.0

            # Flag if Jaccard similarity >= threshold or 5+ matching tokens
            if jaccard >= threshold or len(intersection) >= 5:
                return True, insp_sent

    return False, None


def build_voice_profile(
    seller_texts: list[str],
    inspiration_texts: list[str] | None = None,
    sources: list[str] | None = None,
) -> VoiceProfile:
    """Build a VoiceProfile from the seller's crawled content.

    Inspiration texts inform style parameters only; their sentences are NEVER stored.
    """
    all_seller_text = "\n".join(seller_texts)
    sentences = _split_sentences(all_seller_text)

    # 1. Average sentence length in words
    word_counts = [len(s.split()) for s in sentences if s.split()]
    avg_words = round(sum(word_counts) / len(word_counts), 1) if word_counts else 14.0
    avg_words = max(5.0, min(avg_words, 35.0))

    # 2. Formality detection
    lower_text = all_seller_text.lower()
    contractions = len(re.findall(r"\b[a-z]+'[a-z]+\b", lower_text))
    casual_words = len(
        re.findall(r"\b(?:hey|grab|love|super|awesome|chill|vibes|sneak\s+peek)\b", lower_text)
    )
    formal_words = len(
        re.findall(
            r"\b(?:furthermore|exquisite|esteemed|curated|archival|distinguished)\b", lower_text
        )
    )

    formality: FormalityLevel = "neutral"
    if casual_words + contractions > formal_words + 2:
        formality = "casual"
    elif formal_words > casual_words + contractions + 1:
        formality = "formal"

    # 3. Emoji detection
    all_emojis = _EMOJI_RE.findall(all_seller_text)
    uses_emojis = len(all_emojis) > 0
    emoji_counts = Counter(all_emojis)
    common_emojis = [emoji for emoji, _ in emoji_counts.most_common(5)]

    # 4. Hashtags
    all_hashtags = _HASHTAG_RE.findall(all_seller_text)
    hashtag_counts = Counter(h.lower() for h in all_hashtags)
    avg_hashtags = min(round(len(all_hashtags) / max(1, len(seller_texts))), 15)
    common_hashtags = [h for h, _ in hashtag_counts.most_common(5)]

    # 5. Recurring vocabulary
    tokens = _tokenize(all_seller_text)
    filtered_tokens = [w for w in tokens if w not in _STOPWORDS]
    word_freq = Counter(filtered_tokens)
    recurring_words = [w for w, count in word_freq.most_common(8) if count >= 2]
    if not recurring_words:
        recurring_words = [w for w, _ in word_freq.most_common(8)]

    # 6. Sample lines (5 to 8 short lines, 25 to 100 chars, exclusively from seller's own text)
    sample_lines: list[str] = []
    seen_lines: set[str] = set()
    for s in sentences:
        s_clean = s.strip()
        if (
            20 <= len(s_clean) <= 90
            and s_clean not in seen_lines
            and not any(bw in s_clean.lower() for bw in BANNED_AI_WORDS)
        ):
            sample_lines.append(s_clean)
            seen_lines.add(s_clean)
            if len(sample_lines) >= 8:
                break

    # If inspiration texts provided, adjust style cues without storing inspiration text
    if inspiration_texts:
        insp_text = " ".join(inspiration_texts)
        insp_emojis = _EMOJI_RE.findall(insp_text)
        if len(insp_emojis) >= 3:
            uses_emojis = True

    return VoiceProfile(
        avg_sentence_words=avg_words,
        formality=formality,
        uses_emojis=uses_emojis,
        common_emojis=common_emojis,
        avg_hashtags=avg_hashtags,
        common_hashtags=common_hashtags,
        recurring_words=recurring_words,
        words_to_avoid=sorted(list(BANNED_AI_WORDS))[:15],
        sample_lines=sample_lines[:8],
        sources=list(sources or ["shop bio & catalog"])[:5],
    )


def adjust_voice_profile(profile: VoiceProfile, adjustment: VoiceAdjustment) -> VoiceProfile:
    """Apply seller tuning ('casual', 'formal', 'shorter') to an existing VoiceProfile."""
    updated = profile.model_copy(deep=True)
    if adjustment not in updated.adjustments:
        updated.adjustments.append(adjustment)

    if adjustment == "casual":
        updated.formality = "casual"
        updated.uses_emojis = True
        if updated.avg_sentence_words > 12.0:
            updated.avg_sentence_words = max(8.0, round(updated.avg_sentence_words * 0.85, 1))
    elif adjustment == "formal":
        updated.formality = "formal"
        if updated.avg_sentence_words < 16.0:
            updated.avg_sentence_words = min(25.0, round(updated.avg_sentence_words * 1.2, 1))
    elif adjustment == "shorter":
        updated.avg_sentence_words = max(6.0, round(updated.avg_sentence_words * 0.75, 1))

    return updated


def humanize_generated_caption(
    caption: str,
    voice_profile: VoiceProfile | None = None,
    inspiration_texts: list[str] | None = None,
) -> str:
    """Clean a generated caption with deterministic humanizer rules and inspiration check."""
    cleaned = clean_text(caption)

    # Check for inspiration plagiarism
    if inspiration_texts:
        is_plagiarized, match = check_inspiration_similarity(cleaned, inspiration_texts)
        if is_plagiarized and match:
            # Remove or replace the plagiarized sentence
            sentences = _split_sentences(cleaned)
            sanitized = [s for s in sentences if match.lower() not in s.lower()]
            cleaned = " ".join(sanitized) if sanitized else "Handcrafted original artwork."

    # If voice profile requests shorter copy, limit sentence count
    if voice_profile and "shorter" in voice_profile.adjustments:
        sentences = _split_sentences(cleaned)
        if len(sentences) > 2:
            cleaned = " ".join(sentences[:2])

    return cleaned


_VOICE_ENTRY_PREFIXES = (
    "story.",
    "about.",
    "services.",
    "offer.item.",
    "books.",
    "articles.",
    "content.article.",
    "bio.",
)
_READ_DERIVED_FIELDS: tuple[str, ...] = (
    "avg_sentence_words",
    "formality",
    "uses_emojis",
    "common_emojis",
    "avg_hashtags",
    "common_hashtags",
    "recurring_words",
    "sample_lines",
)
_DEFAULT_BANNED_AVOID = frozenset(sorted(BANNED_AI_WORDS)[:15])


def extract_seller_texts_from_entries(entries: list[SellerMemoryEntry]) -> list[str]:
    """Pull the seller's own scanned text from non-dismissed entries (never quotes or AI cards)."""
    texts: list[str] = []
    seen: set[str] = set()
    for entry in entries:
        if entry.status == "dismissed" or entry.source == "setup_run":
            continue
        if not (
            entry.key.startswith(_VOICE_ENTRY_PREFIXES)
            or entry.key in {"offer.entry", "context_note"}
        ):
            continue
        for raw in (entry.value, entry.title):
            if not isinstance(raw, str):
                continue
            cleaned = " ".join(raw.split()).strip()
            if len(cleaned) < 12 or cleaned.startswith(("http://", "https://")):
                continue
            key = cleaned.casefold()
            if key not in seen:
                seen.add(key)
                texts.append(cleaned)
    return texts[:40]


def build_voice_from_entries(
    entries: list[SellerMemoryEntry],
    existing: VoiceProfile | None = None,
) -> VoiceProfile:
    """Build or refresh a seller's VoiceProfile from their scanned pages while keeping seller edits.

    Coordinates with Profile's 'Your voice' editor: any field tagged `seller` or `learned` in
    `field_sources`, plus seller-only fields (`rules`, `sign_off`, `tone`, `phrases_to_avoid`,
    `caption_length`, `preferred_cta_style`, `adjustments`), always win over scanned traits.
    """
    texts = extract_seller_texts_from_entries(entries)
    if not texts:
        return existing.model_copy(deep=True) if existing is not None else VoiceProfile()

    scanned = build_voice_profile(texts, sources=["scanned website pages"])
    # Humanizer's banned AI words are checked separately in the validator, so avoid pre-filling
    # them into a freshly scanned seller's personal avoid list.
    scanned.words_to_avoid = []

    if existing is None:
        return scanned

    merged = existing.model_copy(deep=True)
    raw_sources = getattr(existing, "field_sources", None)
    field_sources: dict[str, str] = dict(raw_sources) if isinstance(raw_sources, dict) else {}

    # Apply the seller's tuning to the fresh read once. An explicit edit to one field
    # still wins without canceling an independent adjustment to another field.
    for adjustment in existing.adjustments:
        scanned = adjust_voice_profile(scanned, adjustment)

    for field_name in _READ_DERIVED_FIELDS:
        if field_sources.get(field_name) in {"seller", "learned"}:
            continue
        setattr(merged, field_name, getattr(scanned, field_name))
        if isinstance(raw_sources, dict):
            field_sources[field_name] = "read"

    if scanned.sources:
        seen_src = {s.lower() for s in merged.sources}
        for src in scanned.sources:
            if src.lower() not in seen_src and len(merged.sources) < 5:
                merged.sources.append(src)
                seen_src.add(src.lower())

    if isinstance(raw_sources, dict):
        merged.field_sources = field_sources
    return merged


def voice_guide_for_prompt(
    voice: VoiceProfile | None,
    *,
    brand_tone: str | None = None,
) -> dict[str, Any]:
    """Compact voice guide for Call 2's `<untrusted_seller_data>` block (`voice` key)."""
    if voice is None and not brand_tone:
        return {}
    v = voice or VoiceProfile()
    guide: dict[str, Any] = {
        "formality": v.formality,
        "avg_sentence_words": v.avg_sentence_words,
        "uses_emojis": v.uses_emojis,
        "uses_hashtags": v.avg_hashtags > 0,
    }
    raw_tone = getattr(v, "tone", None) or brand_tone
    tone_line = tone_prompt_line(raw_tone)
    if tone_line:
        guide["tone"] = tone_line
    if v.caption_length:
        guide["caption_length"] = v.caption_length
    if v.recurring_words:
        guide["words_to_use"] = list(v.recurring_words[:8])
    seller_avoid = [
        w for w in v.words_to_avoid if w and w.strip().lower() not in _DEFAULT_BANNED_AVOID
    ]
    if seller_avoid:
        guide["words_to_avoid"] = seller_avoid[:12]
    if v.phrases_to_avoid:
        guide["phrases_to_avoid"] = list(v.phrases_to_avoid[:10])
    raw_rules = getattr(v, "rules", None)
    if isinstance(raw_rules, list) and raw_rules:
        guide["rules"] = [str(r).strip()[:140] for r in raw_rules if str(r).strip()][:10]
    raw_sign_off = getattr(v, "sign_off", None)
    if isinstance(raw_sign_off, str) and raw_sign_off.strip():
        guide["sign_off"] = raw_sign_off.strip()[:120]
    if v.sample_lines:
        guide["sample_lines"] = list(v.sample_lines[:4])
    return guide
