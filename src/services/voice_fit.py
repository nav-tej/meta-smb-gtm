"""Growth Memory Voice P1: deterministic voice-fit scoring, mechanical rules, and edit learning.

Implements the deterministic half of `GROWTH_MEMORY_PLAN_DEC28.md` (Voice P1):
- `apply_mechanical_rules(text, voice_profile)`: applies safe mechanical rules from the seller's
  voice guide ("Say X, not Y", "Use X instead of Y", "No exclamation marks", "No emojis",
  "No hashtags", em-dash cleanup) and re-checks against humanizer banned/inflated lists,
  seller avoid lists, and ban rules ("Never say X", "Avoid X", "Don't use X").
- `score_voice_fit(text, voice_profile)`: deterministic 0..1 score weighing avoid-list/rule
  compliance, recurring vocabulary, sentence length proximity, formality, emoji/hashtag match,
  and caption length preference.
- `rank_suggestions(suggestions, voice_profile, angle_scores=None)`: ranks suggestions by
  combining voice-fit score and growth-memory angle scores.
- `detect_repeated_edit_rules(posts, voice_profile)`: detects single-word swaps the seller made
  across 3+ distinct posted drafts and proposes them as learnable rules, skipping already saved
  or previously declined rules.
- `extract_posted_sample_lines(posts, voice_profile)`: extracts short seller-rewritten opening
  lines from posted drafts as voice example lines.
"""

from __future__ import annotations

import difflib
import re
from collections import defaultdict
from typing import Any

from src.models.voice import VoiceProfile
from src.utils.humanizer import BANNED_AI_WORDS, INFLATED_CLAIMS, _protect_spans, _restore_spans

_EMOJI_RE = re.compile(
    r"[\U00010000-\U0010ffff\u2600-\u27bf\u2300-\u23ff\u2b50\u200d\ufe0f]",
    re.UNICODE,
)
_HASHTAG_RE = re.compile(r"(?:^|\s)#\w+", re.UNICODE)
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'-]*")

# Patterns parsing mechanical seller rules like:
#   "Say clients, not customers"
#   "Use 'collectors' instead of 'customers'"
#   "Call them clients, not customers"
#   "Replace customers with clients"
_SWAP_SAY_NOT_RE = re.compile(
    r'^(?:say|use|write|call(?:\s+them)?)\s+["\']?([^"\',;]{2,48}?)["\']?\s*(?:,?\s*not|instead\s+of|rather\s+than)\s+["\']?([^"\',;.!?]{2,48}?)["\']?[.!?]*$',
    re.IGNORECASE,
)
_SWAP_REPLACE_RE = re.compile(
    r'^replace\s+["\']?([^"\',;]{2,48}?)["\']?\s+with\s+["\']?([^"\',;.!?]{2,48}?)["\']?[.!?]*$',
    re.IGNORECASE,
)
_NO_EXCLAMATION_RE = re.compile(
    r"\bno\s+exclamation\s+(?:marks?|points?)\b|\bavoid\s+exclamation\b",
    re.IGNORECASE,
)
_NO_EMOJI_RULE_RE = re.compile(r"\bno\s+emojis?\b|\bnever\s+use\s+emojis?\b", re.IGNORECASE)
_NO_HASHTAG_RULE_RE = re.compile(r"\bno\s+hashtags?\b|\bnever\s+use\s+hashtags?\b", re.IGNORECASE)
_BAN_RULE_RE = re.compile(
    r'^(?:never\s+(?:say|use)|avoid(?:\s+saying|\s+using)?|don\'?t\s+(?:say|use))\s+["\']?([^"\',;.!?]{2,60}?)["\']?[.!?]*$',
    re.IGNORECASE,
)

_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "your", "our", "you", "are",
        "was", "were", "have", "has", "had", "not", "but", "all", "can", "will", "just",
        "into", "about", "more", "some", "out", "one", "two", "here", "there", "when",
        "what", "how", "why", "who", "they", "them", "their", "its", "it's", "we're",
    }
)  # fmt: skip


def _match_case(template: str, replacement: str) -> str:
    if template.isupper():
        return replacement.upper()
    if template and template[0].isupper():
        return replacement[0].upper() + replacement[1:]
    return replacement


def _parse_rules(rules: list[str]) -> dict[str, Any]:
    swaps: list[tuple[str, str]] = []
    bans: list[str] = []
    no_exclamation = False
    no_emojis = False
    no_hashtags = False

    for raw in rules:
        rule = " ".join(str(raw or "").split()).strip()
        if not rule:
            continue
        if _NO_EXCLAMATION_RE.search(rule):
            no_exclamation = True
            continue
        if _NO_EMOJI_RULE_RE.search(rule):
            no_emojis = True
            continue
        if _NO_HASHTAG_RULE_RE.search(rule):
            no_hashtags = True
            continue
        m_say = _SWAP_SAY_NOT_RE.match(rule)
        if m_say:
            preferred = m_say.group(1).strip()
            avoided = m_say.group(2).strip()
            if preferred.lower() != avoided.lower():
                swaps.append((avoided, preferred))
            continue
        m_rep = _SWAP_REPLACE_RE.match(rule)
        if m_rep:
            avoided = m_rep.group(1).strip()
            preferred = m_rep.group(2).strip()
            if preferred.lower() != avoided.lower():
                swaps.append((avoided, preferred))
            continue
        m_ban = _BAN_RULE_RE.match(rule)
        if m_ban:
            banned = m_ban.group(1).strip()
            if banned and banned.lower() not in {"emojis", "emoji", "hashtags", "hashtag"}:
                bans.append(banned)
    return {
        "swaps": swaps,
        "bans": bans,
        "no_exclamation": no_exclamation,
        "no_emojis": no_emojis,
        "no_hashtags": no_hashtags,
    }


def _contains_term(lower_text: str, term: str) -> bool:
    cleaned = " ".join(str(term or "").lower().split()).strip()
    if not cleaned:
        return False
    return bool(re.search(rf"(?<!\w){re.escape(cleaned)}(?!\w)", lower_text))


def apply_mechanical_rules(
    text: str,
    profile: VoiceProfile | None = None,
) -> tuple[str, list[str]]:
    """Apply safe mechanical fixes from the seller's voice guide and check remaining violations.

    Mechanical fixes applied outside quoted spans:
    - Em dashes replaced with commas.
    - Word/phrase swap rules ("Say clients, not customers", "Replace X with Y").
    - "No exclamation marks" replaces `!` with `.`.
    - "No emojis" / `uses_emojis=False` strips emojis; "No hashtags" strips `#tags`.

    Re-checks the cleaned text against humanizer banned words/inflated claims, seller avoid
    words/phrases, and non-mechanical ban rules. Returns `(cleaned_text, violations)`.
    """
    raw = str(text or "")
    if not raw.strip():
        return "", ["Text is empty."]

    parsed = _parse_rules(list(profile.rules) if profile else [])
    masked, protected = _protect_spans(raw)

    # 1. Remove em dashes cleanly.
    cleaned = re.sub(r"[ \t]*\u2014[ \t]*", ", ", masked)

    # 2. Apply mechanical word/phrase swaps while preserving case.
    for avoided, preferred in parsed["swaps"]:
        pattern = re.compile(rf"(?<!\w){re.escape(avoided)}(?!\w)", re.IGNORECASE)

        def _repl(match: re.Match[str], target: str = preferred) -> str:
            return _match_case(match.group(0), target)

        cleaned = pattern.sub(_repl, cleaned)

    # 3. Apply mechanical punctuation / emoji / hashtag rules.
    if parsed["no_exclamation"]:
        cleaned = re.sub(r"!+", ".", cleaned)

    if parsed["no_emojis"] or (profile is not None and not profile.uses_emojis):
        cleaned = _EMOJI_RE.sub("", cleaned)

    if parsed["no_hashtags"] or (profile is not None and profile.avg_hashtags == 0):
        cleaned = _HASHTAG_RE.sub("", cleaned)

    # Normalize per-line horizontal whitespace without collapsing paragraphs.
    cleaned_lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in cleaned.split("\n")]
    cleaned = "\n".join(cleaned_lines).strip()
    cleaned = _restore_spans(cleaned, protected)

    # 4. Re-check against humanizer, avoid lists, and non-mechanical ban rules.
    violations: list[str] = []
    recheck_masked, _ = _protect_spans(cleaned)
    lower = recheck_masked.lower()

    for word in sorted(BANNED_AI_WORDS):
        if _contains_term(lower, word):
            violations.append(f"humanizer_banned:{word}")

    for claim in sorted(INFLATED_CLAIMS):
        if _contains_term(lower, claim):
            violations.append(f"humanizer_inflated:{claim}")

    if profile is not None:
        for word in profile.words_to_avoid:
            if _contains_term(lower, word):
                violations.append(f"avoid_word:{word.lower()}")
        for phrase in profile.phrases_to_avoid:
            if _contains_term(lower, phrase):
                violations.append(f"avoid_phrase:{phrase.lower()}")
        if not profile.uses_emojis and _EMOJI_RE.search(cleaned):
            violations.append("no_emojis")
        if profile.avg_hashtags == 0 and _HASHTAG_RE.search(cleaned):
            violations.append("no_hashtags")

    for banned in parsed["bans"]:
        if _contains_term(lower, banned):
            violations.append(f"rule_ban:{banned.lower()}")

    if parsed["no_exclamation"] and "!" in recheck_masked:
        violations.append("no_exclamation")

    return cleaned, violations


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def score_voice_fit(text: str, profile: VoiceProfile | None = None) -> float:
    """Compute a deterministic 0.0..1.0 voice-fit score for a draft or suggestion line."""
    raw = str(text or "").strip()
    if not raw:
        return 0.0
    if profile is None:
        _, violations = apply_mechanical_rules(raw, None)
        return 0.1 if violations else 0.7

    _, violations = apply_mechanical_rules(raw, profile)
    if violations:
        return round(max(0.0, 0.15 - 0.05 * (len(violations) - 1)), 4)

    lower = raw.lower()
    score = 0.0

    # 1. Cleanliness / rule adherence base (0.25)
    score += 0.25

    # 2. Recurring vocabulary match (0.25)
    vocab = [w.strip().lower() for w in profile.recurring_words if w and w.strip()]
    if vocab:
        hits = sum(1 for w in vocab if _contains_term(lower, w))
        vocab_ratio = min(1.0, hits / min(3, len(vocab)))
        score += 0.25 * vocab_ratio
    else:
        score += 0.125

    # 3. Sentence length proximity to seller's average (0.20)
    sents = _sentences(raw)
    word_counts = [len(s.split()) for s in sents if s.split()]
    avg_len = sum(word_counts) / len(word_counts) if word_counts else float(len(raw.split()))
    diff = abs(avg_len - float(profile.avg_sentence_words))
    if diff <= 4.0:
        len_score = 1.0
    elif diff >= 18.0:
        len_score = 0.0
    else:
        len_score = max(0.0, 1.0 - (diff - 4.0) / 14.0)
    score += 0.20 * len_score

    # 4. Formality alignment (0.15)
    contractions = len(re.findall(r"\b[a-z]+'[a-z]+\b", lower))
    casual_cues = len(re.findall(r"\b(?:hey|grab|love|super|awesome|sneak\s+peek)\b", lower))
    formal_cues = len(
        re.findall(r"\b(?:furthermore|archival|curated|distinguished|executive)\b", lower)
    )
    if profile.formality == "casual":
        formality_score = 1.0 if (contractions + casual_cues) > 0 and formal_cues == 0 else 0.5
    elif profile.formality == "formal":
        formality_score = 0.25 if (casual_cues > 0 or "!" in raw) else 1.0
    else:
        formality_score = 0.85 if casual_cues == 0 else 0.65
    score += 0.15 * formality_score

    # 5. Emoji, hashtag, and caption-length alignment (0.15)
    has_emoji = bool(_EMOJI_RE.search(raw))
    has_tag = bool(_HASHTAG_RE.search(raw))
    style_pts = 0.0
    style_pts += 0.05 if (has_emoji == profile.uses_emojis or not has_emoji) else 0.0
    style_pts += (
        0.05 if ((profile.avg_hashtags == 0 and not has_tag) or profile.avg_hashtags > 0) else 0.0
    )
    char_len = len(raw)
    if profile.caption_length == "short":
        style_pts += 0.05 if char_len <= 240 else 0.01
    elif profile.caption_length == "detailed":
        style_pts += 0.05 if char_len >= 180 else 0.02
    else:
        style_pts += 0.05
    score += style_pts

    return round(min(1.0, max(0.0, score)), 4)


def _item_text(item: Any) -> str:
    if isinstance(item, dict):
        for key in ("text", "line", "hook", "caption"):
            val = item.get(key)
            if isinstance(val, str) and val.strip():
                return val
        return ""
    for attr in ("text", "line", "hook", "caption"):
        val = getattr(item, attr, None)
        if isinstance(val, str) and val.strip():
            return val
    return str(item)


def _item_angle(item: Any) -> str:
    if isinstance(item, dict):
        return str(item.get("angle") or "").strip().lower()
    return str(getattr(item, "angle", "") or "").strip().lower()


def rank_suggestions(
    suggestions: list[Any],
    profile: VoiceProfile | None = None,
    *,
    angle_scores: dict[str, float] | None = None,
) -> list[Any]:
    """Rank suggestions by voice-fit score combined with growth-memory angle scores.

    Preserves deterministic ordering on ties. When `angle_scores` is provided, weighs
    `0.55 * voice_fit + 0.45 * angle_weight` where `angle_weight` normalizes the angle's
    score into `[0.0, 1.0]` (`0.5` neutral when an angle has no score yet).
    """
    if len(suggestions) <= 1:
        return list(suggestions)

    scores_map = {str(k).strip().lower(): float(v) for k, v in (angle_scores or {}).items()}
    has_angles = bool(scores_map)

    if has_angles:
        min_a = min(scores_map.values())
        max_a = max(scores_map.values())
        span = max_a - min_a
    else:
        min_a = 0.0
        span = 0.0

    def _angle_weight(angle: str) -> float:
        if not has_angles or angle not in scores_map:
            return 0.5
        val = scores_map[angle]
        if span <= 1e-9:
            return 1.0 if val > 0 else (0.0 if val < 0 else 0.5)
        return max(0.0, min(1.0, (val - min_a) / span))

    scored: list[tuple[float, float, int, Any]] = []
    for idx, item in enumerate(suggestions):
        v_score = score_voice_fit(_item_text(item), profile)
        if has_angles:
            a_score = _angle_weight(_item_angle(item))
            combined = round(0.55 * v_score + 0.45 * a_score, 6)
        else:
            combined = v_score
        scored.append((combined, v_score, -idx, item))

    scored.sort(key=lambda row: (row[0], row[1], row[2]), reverse=True)
    return [row[3] for row in scored]


def _post_text_pair(post: dict[str, Any]) -> tuple[str, str]:
    gen = post.get("generated")
    if not isinstance(gen, dict):
        return "", ""
    gen_parts = [
        str(gen.get(k) or "").strip()
        for k in ("hook", "caption", "cta")
        if str(gen.get(k) or "").strip()
    ]
    posted_parts = [
        str(post.get(k) or "").strip()
        for k in ("hook", "caption", "cta")
        if str(post.get(k) or "").strip()
    ]
    return " ".join(gen_parts), " ".join(posted_parts)


def _extract_word_swaps(before: str, after: str) -> set[tuple[str, str]]:
    old_tokens = [m.group(0).lower() for m in _WORD_RE.finditer(before)]
    new_tokens = [m.group(0).lower() for m in _WORD_RE.finditer(after)]
    if not old_tokens or not new_tokens:
        return set()
    swaps: set[tuple[str, str]] = set()
    matcher = difflib.SequenceMatcher(a=old_tokens, b=new_tokens, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "replace" and (i2 - i1) == 1 and (j2 - j1) == 1:
            old_w = old_tokens[i1]
            new_w = new_tokens[j1]
            if (
                old_w != new_w
                and len(old_w) >= 3
                and len(new_w) >= 3
                and old_w not in _STOPWORDS
                and new_w not in _STOPWORDS
            ):
                swaps.add((old_w, new_w))
    return swaps


def detect_repeated_edit_rules(
    posts: list[dict[str, Any]],
    profile: VoiceProfile | None = None,
    *,
    min_count: int = 3,
) -> list[dict[str, Any]]:
    """Propose a learned voice rule when the seller makes the same word swap 3+ times.

    Counts at most one occurrence per distinct posted draft. Skips rules already present in
    `profile.rules` or previously declined in `profile.declined_rules`.
    """
    existing_rules = {r.strip().lower() for r in (profile.rules if profile else []) if r.strip()}
    declined_rules = {
        r.strip().lower() for r in (profile.declined_rules if profile else []) if r.strip()
    }
    existing_swaps = set(
        (old.lower(), new.lower())
        for old, new in _parse_rules(list(profile.rules) if profile else [])["swaps"]
    )
    declined_swaps = set(
        (old.lower(), new.lower())
        for old, new in _parse_rules(list(profile.declined_rules) if profile else [])["swaps"]
    )

    swap_posts: dict[tuple[str, str], list[str]] = defaultdict(list)
    seen_post_ids: set[str] = set()

    for idx, post in enumerate(posts):
        if not isinstance(post, dict):
            continue
        if not (post.get("posted") or post.get("posted_at") or post.get("status") == "posted"):
            continue
        pid = str(post.get("id") or f"post-{idx}")
        if pid in seen_post_ids:
            continue
        seen_post_ids.add(pid)
        before, after = _post_text_pair(post)
        if not before or not after or before.strip().lower() == after.strip().lower():
            continue
        for old_w, new_w in _extract_word_swaps(before, after):
            swap_posts[(old_w, new_w)].append(pid)

    proposals: list[dict[str, Any]] = []
    for (old_w, new_w), evidence_ids in sorted(
        swap_posts.items(), key=lambda kv: (-len(kv[1]), kv[0][0], kv[0][1])
    ):
        if len(evidence_ids) < min_count:
            continue
        rule = f"Say {new_w}, not {old_w}"
        if (
            rule.lower() in existing_rules
            or rule.lower() in declined_rules
            or (old_w, new_w) in existing_swaps
            or (old_w, new_w) in declined_swaps
        ):
            continue
        proposals.append(
            {
                "rule": rule,
                "prompt": f"Use '{new_w}' instead of '{old_w}' from now on?",
                "from_word": old_w,
                "to_word": new_w,
                "count": len(evidence_ids),
                "evidence_ids": evidence_ids[:5],
            }
        )
        if len(proposals) >= 3:
            break
    return proposals


def extract_posted_sample_lines(
    posts: list[dict[str, Any]],
    profile: VoiceProfile | None = None,
    *,
    max_lines: int = 8,
) -> list[str]:
    """Collect seller-rewritten opening lines from posted posts as voice sample lines."""
    existing = list(profile.sample_lines) if profile else []
    seen = {line.strip().lower() for line in existing if line.strip()}
    out = list(existing)

    for post in posts:
        if not isinstance(post, dict):
            continue
        if not (post.get("posted") or post.get("posted_at") or post.get("status") == "posted"):
            continue
        gen = post.get("generated")
        if not isinstance(gen, dict):
            continue
        gen_hook = " ".join(str(gen.get("hook") or "").split()).strip()
        posted_hook = " ".join(str(post.get("hook") or "").split()).strip()
        if not posted_hook or not gen_hook:
            continue
        if posted_hook.lower() == gen_hook.lower():
            continue
        if not (15 <= len(posted_hook) <= 200):
            continue
        if posted_hook.lower() in seen:
            continue
        _, violations = apply_mechanical_rules(posted_hook, profile)
        if violations:
            continue
        out.append(posted_hook)
        seen.add(posted_hook.lower())
        if len(out) >= max_lines:
            break
    return out[:max_lines]
