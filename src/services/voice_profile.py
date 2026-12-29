"""Track J: Seller Voice Profile extraction, similarity checking, and humanizer cleaning."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from src.models.seller import SellerMemoryEntry
from src.models.voice import (
    MAX_RULE_LENGTH,
    MAX_SIGN_OFF_LENGTH,
    MAX_VOICE_RULES,
    FormalityLevel,
    VoiceAdjustment,
    VoiceProfile,
    VoiceSource,
)
from src.services.brand_tone import normalize_tone, tone_prompt_line
from src.utils.humanizer import BANNED_AI_WORDS, clean_text

_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]+")

SELLER_EDITABLE_VOICE_FIELDS: frozenset[str] = frozenset(
    {
        "tone",
        "avg_sentence_words",
        "formality",
        "uses_emojis",
        "common_emojis",
        "avg_hashtags",
        "common_hashtags",
        "recurring_words",
        "words_to_avoid",
        "phrases_to_avoid",
        "preferred_cta_style",
        "caption_length",
        "sample_lines",
        "rules",
        "sign_off",
    }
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


def _clean_line(raw: str, max_len: int) -> str:
    cleaned = _CTRL_RE.sub(" ", str(raw or "")).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned[:max_len].strip()


def _clean_list(items: list[str], *, max_items: int, max_len: int) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        cleaned = _clean_line(item, max_len)
        if not cleaned:
            continue
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(cleaned)
        if len(out) >= max_items:
            break
    return out


def _clean_hashtags(items: list[str], *, max_items: int = 10) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        cleaned = _clean_line(item, 40).replace(" ", "")
        if not cleaned:
            continue
        if not cleaned.startswith("#"):
            cleaned = f"#{cleaned}"
        key = cleaned.lower()
        if len(cleaned) <= 1 or key in seen:
            continue
        seen.add(key)
        out.append(cleaned)
        if len(out) >= max_items:
            break
    return out


def clean_voice_rules(items: list[str]) -> list[str]:
    """Sanitize and deduplicate seller writing rules (preserving up to MAX_VOICE_RULES)."""
    return _clean_list(items, max_items=MAX_VOICE_RULES, max_len=MAX_RULE_LENGTH)


def clean_voice_sign_off(raw: str | None) -> str | None:
    """Sanitize an optional seller sign-off line; blank returns None."""
    if raw is None:
        return None
    cleaned = _clean_line(raw, MAX_SIGN_OFF_LENGTH)
    return cleaned or None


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

    read_sources: dict[str, VoiceSource] = {}
    if all_seller_text.strip():
        for field_name in _READ_DERIVED_FIELDS:
            read_sources[field_name] = "read"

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
        field_sources=read_sources,
        sources=list(sources or ["shop bio & catalog"])[:5],
    )


def apply_seller_voice_edit(
    current: VoiceProfile,
    updates: dict[str, Any],
    *,
    edited_fields: set[str] | None = None,
) -> VoiceProfile:
    """Apply seller edits to a VoiceProfile and mark edited fields as seller-owned.

    Seller edits always win over read or learned values. Only fields whose value changed or that
    were explicitly listed in `edited_fields` are tagged `"seller"`; untouched read/learned
    fields keep their origin.
    """
    updated = current.model_copy(deep=True)
    sources: dict[str, VoiceSource] = dict(updated.field_sources)
    touched = {f for f in (edited_fields or set()) if f in SELLER_EDITABLE_VOICE_FIELDS}
    if "uses_hashtags" in (edited_fields or set()):
        touched.add("avg_hashtags")

    # Apply hashtag on/off convenience toggle before explicit avg_hashtags override.
    if "uses_hashtags" in updates:
        wants_hashtags = bool(updates["uses_hashtags"])
        if not wants_hashtags:
            updated.avg_hashtags = 0
        elif updated.avg_hashtags <= 0 and updates.get("avg_hashtags") is None:
            updated.avg_hashtags = max(len(updated.common_hashtags), 3)

    if "tone" in updates:
        raw_tone = updates["tone"]
        if raw_tone is None or (isinstance(raw_tone, str) and not raw_tone.strip()):
            updated.tone = None
        else:
            norm = normalize_tone(str(raw_tone))
            if norm is None:
                raise ValueError("Choose one of the listed brand tones or leave tone unset.")
            updated.tone = norm

    if "formality" in updates and updates["formality"] is not None:
        updated.formality = updates["formality"]

    if "avg_sentence_words" in updates and updates["avg_sentence_words"] is not None:
        updated.avg_sentence_words = max(3.0, min(50.0, float(updates["avg_sentence_words"])))

    if "uses_emojis" in updates and updates["uses_emojis"] is not None:
        updated.uses_emojis = bool(updates["uses_emojis"])

    if "common_emojis" in updates and updates["common_emojis"] is not None:
        updated.common_emojis = _clean_list(
            list(updates["common_emojis"]), max_items=10, max_len=16
        )

    if "avg_hashtags" in updates and updates["avg_hashtags"] is not None:
        updated.avg_hashtags = max(0, min(30, int(updates["avg_hashtags"])))

    if "common_hashtags" in updates and updates["common_hashtags"] is not None:
        updated.common_hashtags = _clean_hashtags(list(updates["common_hashtags"]), max_items=10)

    if "caption_length" in updates:
        raw_len = updates["caption_length"]
        if raw_len is None or (isinstance(raw_len, str) and not raw_len.strip()):
            updated.caption_length = None
        else:
            updated.caption_length = raw_len

    if "recurring_words" in updates and updates["recurring_words"] is not None:
        updated.recurring_words = _clean_list(
            list(updates["recurring_words"]), max_items=20, max_len=60
        )

    if "words_to_avoid" in updates and updates["words_to_avoid"] is not None:
        updated.words_to_avoid = _clean_list(
            list(updates["words_to_avoid"]), max_items=30, max_len=60
        )

    if "phrases_to_avoid" in updates and updates["phrases_to_avoid"] is not None:
        updated.phrases_to_avoid = _clean_list(
            list(updates["phrases_to_avoid"]), max_items=30, max_len=120
        )

    if "preferred_cta_style" in updates:
        raw_cta = updates["preferred_cta_style"]
        cleaned_cta = _clean_line(raw_cta, 120) if isinstance(raw_cta, str) else ""
        updated.preferred_cta_style = cleaned_cta or None

    if "sample_lines" in updates and updates["sample_lines"] is not None:
        updated.sample_lines = _clean_list(list(updates["sample_lines"]), max_items=8, max_len=240)

    if "rules" in updates and updates["rules"] is not None:
        raw_rules = [
            _clean_line(item, MAX_RULE_LENGTH)
            for item in updates["rules"]
            if _clean_line(item, MAX_RULE_LENGTH)
        ]
        deduped_count = len({r.lower() for r in raw_rules})
        if deduped_count > MAX_VOICE_RULES:
            raise ValueError(f"Keep up to {MAX_VOICE_RULES} writing rules.")
        updated.rules = clean_voice_rules(raw_rules)

    if "sign_off" in updates:
        updated.sign_off = clean_voice_sign_off(updates["sign_off"])

    for field_name in SELLER_EDITABLE_VOICE_FIELDS:
        if field_name in touched or getattr(updated, field_name) != getattr(current, field_name):
            sources[field_name] = "seller"

    updated.field_sources = sources
    return updated


def merge_read_voice_profile(
    existing: VoiceProfile | None,
    scanned: VoiceProfile,
) -> VoiceProfile:
    """Merge a freshly scanned VoiceProfile into an existing one without overwriting seller edits.

    Precedence: seller > learned > read. Seller-only fields (`rules`, `sign_off`, `tone`,
    `phrases_to_avoid`, `preferred_cta_style`, `caption_length`, `adjustments`) are preserved.
    """
    if existing is None:
        return scanned.model_copy(deep=True)

    merged = existing.model_copy(deep=True)
    merged_sources: dict[str, VoiceSource] = dict(existing.field_sources)

    for field_name in _READ_DERIVED_FIELDS:
        origin = existing.field_sources.get(field_name)
        if origin in {"seller", "learned"}:
            continue
        setattr(merged, field_name, getattr(scanned, field_name))
        if scanned.field_sources.get(field_name) == "read":
            merged_sources[field_name] = "read"

    # Keep any seller-added avoid words; if untouched and empty, inherit scanned defaults.
    if (
        existing.field_sources.get("words_to_avoid") not in {"seller", "learned"}
        and not existing.words_to_avoid
        and scanned.words_to_avoid
    ):
        merged.words_to_avoid = list(scanned.words_to_avoid)
        merged_sources["words_to_avoid"] = "read"

    if scanned.sources:
        seen_src = {s.lower() for s in merged.sources}
        for src in scanned.sources:
            if src.lower() not in seen_src and len(merged.sources) < 5:
                merged.sources.append(src)
                seen_src.add(src.lower())

    merged.field_sources = merged_sources
    return merged


def preserve_seller_voice_fields(
    current: VoiceProfile,
    incoming: VoiceProfile,
) -> VoiceProfile:
    """Keep seller-edited voice fields intact across non-voice saves (e.g. seller-memory)."""
    merged = incoming.model_copy(deep=True)
    merged_sources: dict[str, VoiceSource] = dict(incoming.field_sources)
    for field_name, origin in current.field_sources.items():
        if field_name not in SELLER_EDITABLE_VOICE_FIELDS:
            continue
        if origin == "seller" and incoming.field_sources.get(field_name) != "seller":
            setattr(merged, field_name, getattr(current, field_name))
            merged_sources[field_name] = "seller"
    merged.field_sources = merged_sources
    return merged


def adjust_voice_profile(profile: VoiceProfile, adjustment: VoiceAdjustment) -> VoiceProfile:
    """Apply seller tuning ('casual', 'formal', 'shorter') to an existing VoiceProfile."""
    updated = profile.model_copy(deep=True)
    sources = dict(updated.field_sources)
    if adjustment not in updated.adjustments:
        updated.adjustments.append(adjustment)

    if adjustment == "casual":
        updated.formality = "casual"
        updated.uses_emojis = True
        sources["formality"] = "seller"
        sources["uses_emojis"] = "seller"
        if updated.avg_sentence_words > 12.0:
            updated.avg_sentence_words = max(8.0, round(updated.avg_sentence_words * 0.85, 1))
            sources["avg_sentence_words"] = "seller"
    elif adjustment == "formal":
        updated.formality = "formal"
        sources["formality"] = "seller"
        if updated.avg_sentence_words < 16.0:
            updated.avg_sentence_words = min(25.0, round(updated.avg_sentence_words * 1.2, 1))
            sources["avg_sentence_words"] = "seller"
    elif adjustment == "shorter":
        updated.avg_sentence_words = max(6.0, round(updated.avg_sentence_words * 0.75, 1))
        sources["avg_sentence_words"] = "seller"

    updated.field_sources = sources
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
