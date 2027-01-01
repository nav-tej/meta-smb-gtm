"""Deterministic draft variety checks for setup's first three posts.

Enforces two post-generation quality rules without any extra model call:
1. Full-sentence openings: drop a fragment opening (fewer than four words, or no closing
   punctuation `.`, `!`, `?`, optionally followed by a closing quote or bracket, before the
   next line) when the next line is a complete sentence and leaves a non-empty caption;
   otherwise keep the draft and record `fragment_opening=True`.
2. No sentence twice across the three drafts: normalize sentences by case, spacing, and
   punctuation; keep a repeated sentence in the first draft and remove it from later drafts
   only when the later draft still has at least two prose sentences remaining (and non-empty
   hook and caption). Otherwise keep the draft and record `repeated_line=True`.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from src.models.research_posts import VerifiedPostDraft

HOOK_MAX_CHARS = 240
MIN_OPENING_WORDS = 4
MIN_DRAFT_SENTENCES = 2

_WORD_RE = re.compile(r"[^\W_]+(?:[-'\u2019][^\W_]+)*")
_HASHTAG_LINE_RE = re.compile(r"^(?:#[^\s#]+(?:\s+|$))+$")
_CLOSING_PUNCT_RE = re.compile(r"(?:(?<!\.)\.|[!?])[\"'\u201d\u2019)\]\}\u00bb]*$")
_SENTENCE_BOUNDARY_RE = re.compile(
    r"(?P<punct>[.!?]+)(?P<close>[\"'\u201d\u2019)\]\}\u00bb]*)(?=\s+|$)"
)
_ABBREVIATIONS: frozenset[str] = frozenset(
    {"mr", "mrs", "ms", "dr", "st", "jr", "sr", "vs", "etc", "oz", "ft", "lb", "lbs"}
) | frozenset({"inc", "ltd", "corp", "dept", "vol", "no", "e.g", "i.e", "a.m", "p.m", "u.s", "u.k"})


def normalize_sentence(text: str) -> str:
    """Normalize a sentence by case, spacing, and punctuation for duplicate checks."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    folded = re.sub(r"(?<=\w)['\u2019](?=\w)", "", folded)
    return " ".join(re.findall(r"[^\W_]+", folded))


def is_hashtag_line(text: str) -> bool:
    """Return True when a line holds only hashtags (not prose sentences)."""
    stripped = text.strip()
    return bool(stripped) and bool(_HASHTAG_LINE_RE.match(stripped))


def _is_abbreviation(prefix: str) -> bool:
    match = re.search(r"([A-Za-z](?:\.[A-Za-z])*|[A-Za-z]{1,5})$", prefix)
    if not match:
        return False
    token = match.group(1).casefold()
    return token in _ABBREVIATIONS or (len(token) == 1 and token.isalpha())


def split_line_sentences(line: str) -> list[str]:
    """Split one line of prose into sentences without breaking decimals, URLs or abbreviations."""
    stripped = line.strip()
    if not stripped:
        return []
    if is_hashtag_line(stripped):
        return [stripped]
    sentences: list[str] = []
    start = 0
    for match in _SENTENCE_BOUNDARY_RE.finditer(stripped):
        punct = match.group("punct")
        end_pos = match.end()
        if (
            punct == "."
            and end_pos < len(stripped)
            and _is_abbreviation(stripped[start : match.start()])
        ):
            continue
        piece = stripped[start:end_pos].strip()
        if piece:
            sentences.append(piece)
        start = end_pos
    tail = stripped[start:].strip()
    if tail:
        sentences.append(tail)
    return sentences


def split_text_blocks(text: str) -> list[list[list[str]]]:
    """Split text into paragraphs -> lines -> sentences so formatting survives edits."""
    cleaned = (text or "").replace("\r\n", "\n").strip()
    if not cleaned:
        return []
    blocks: list[list[list[str]]] = []
    for para in re.split(r"\n{2,}", cleaned):
        para_lines: list[list[str]] = []
        for raw_line in para.split("\n"):
            sents = split_line_sentences(raw_line)
            if sents:
                para_lines.append(sents)
        if para_lines:
            blocks.append(para_lines)
    return blocks


def join_text_blocks(blocks: list[list[list[str]]]) -> str:
    """Reassemble paragraphs -> lines -> sentences, dropping empty lines and paragraphs."""
    paragraphs: list[str] = []
    for para_lines in blocks:
        lines = [" ".join(sents).strip() for sents in para_lines if sents]
        lines = [line for line in lines if line]
        if lines:
            paragraphs.append("\n".join(lines))
    return "\n\n".join(paragraphs)


def word_count(text: str) -> int:
    """Count words, keeping contractions and hyphenated compounds as single words."""
    return len(_WORD_RE.findall(unicodedata.normalize("NFKC", text)))


def has_closing_punctuation(text: str) -> bool:
    """Return True when text ends with `.`, `!`, or `?` (optional closing quote/bracket)."""
    return bool(_CLOSING_PUNCT_RE.search(text.strip()))


def is_full_sentence(text: str) -> bool:
    """Return True when the opening line has 4+ words and closing punctuation before any break."""
    lines = [" ".join(line.split()) for line in (text or "").splitlines() if line.strip()]
    if not lines or is_hashtag_line(lines[0]):
        return False
    first = lines[0]
    return word_count(first) >= MIN_OPENING_WORDS and has_closing_punctuation(first)


def _clean_hook_lines(raw_hook: str) -> list[str]:
    raw = (raw_hook or "").replace("\u2014", ", ").replace("\u2013", "-")
    return [" ".join(line.split()) for line in raw.splitlines() if line.strip()]


def _count_prose_sentences(blocks: list[list[list[str]]]) -> int:
    return sum(
        1
        for para in blocks
        for line in para
        for sent in line
        if sent.strip() and not is_hashtag_line(sent)
    )


def _pop_first_prose_sentence(
    blocks: list[list[list[str]]],
) -> tuple[str | None, list[list[list[str]]]]:
    """Pop the very first prose sentence from blocks, returning (sentence, remaining_blocks)."""
    copied = [[list(line) for line in para] for para in blocks]
    for para in copied:
        for line in para:
            for idx, sent in enumerate(line):
                if sent.strip() and not is_hashtag_line(sent):
                    popped = line.pop(idx)
                    return popped, copied
    return None, copied


def fix_fragment_opening(
    raw_hook: str,
    caption: str,
    *,
    fallback_hook: str,
    max_hook_len: int = HOOK_MAX_CHARS,
) -> tuple[str, str, bool]:
    """Drop a fragment opening when the next line is a complete sentence and leaves caption prose.

    Returns `(hook, caption, fragment_opening)` where `fragment_opening` is True only when a
    fragment opening had to be kept.
    """
    hook_lines = _clean_hook_lines(raw_hook)
    if not hook_lines:
        flat_hook = " ".join((fallback_hook or "").split())[:max_hook_len].strip()
        hook_lines = [flat_hook] if flat_hook else []
    else:
        flat_hook = " ".join(hook_lines)[:max_hook_len].strip()

    if not hook_lines:
        return flat_hook, caption, True

    # Case 1: raw hook had multiple lines; check line 1 before the line break.
    if len(hook_lines) >= 2:
        line1_sents = split_line_sentences(hook_lines[0])
        if line1_sents and is_full_sentence(line1_sents[0]):
            return flat_hook, caption, False
        rest_lines = hook_lines[1:]
        first_rest = split_line_sentences(rest_lines[0])
        candidate = " ".join(rest_lines).strip()
        if first_rest and is_full_sentence(first_rest[0]) and len(candidate) <= max_hook_len:
            return candidate, caption, False
        return flat_hook, caption, True

    # Case 2: single-line hook with two or more sentences.
    hook_sents = split_line_sentences(flat_hook)
    if len(hook_sents) >= 2:
        if is_full_sentence(hook_sents[0]):
            return flat_hook, caption, False
        candidate = " ".join(hook_sents[1:]).strip()
        if is_full_sentence(hook_sents[1]) and len(candidate) <= max_hook_len:
            return candidate, caption, False
        return flat_hook, caption, True

    # Case 3: single-sentence opening is already complete.
    if is_full_sentence(flat_hook):
        return flat_hook, caption, False

    # Case 4: fragment hook; drop it only when caption's next line is a full sentence and
    # promoting it still leaves at least one prose sentence in caption.
    cap_blocks = split_text_blocks(caption)
    next_sent, remaining_blocks = _pop_first_prose_sentence(cap_blocks)
    if (
        next_sent is not None
        and is_full_sentence(next_sent)
        and len(next_sent) <= max_hook_len
        and _count_prose_sentences(remaining_blocks) >= 1
    ):
        return next_sent, join_text_blocks(remaining_blocks), False

    return flat_hook, caption, True


def _iter_prose_sentences(hook: str, caption: str) -> list[str]:
    out = [s for s in split_line_sentences(hook) if not is_hashtag_line(s)]
    for para in split_text_blocks(caption):
        for line in para:
            out.extend(s for s in line if not is_hashtag_line(s))
    return out


def _draft_prose_norms(hook: str, caption: str) -> list[str]:
    return [
        key for sent in _iter_prose_sentences(hook, caption) if (key := normalize_sentence(sent))
    ]


def dedupe_draft_sentences(drafts: list[VerifiedPostDraft]) -> list[VerifiedPostDraft]:
    """Keep a repeated sentence in the first draft and remove it from later drafts when safe.

    A repeated sentence is removed from a later draft only when at least two prose sentences
    remain (with non-empty hook and caption). Otherwise the draft is kept as-is with
    `repeated_line=True`.
    """
    seen: set[str] = set()
    output: list[VerifiedPostDraft] = []

    for draft in drafts:
        hook_sents = split_line_sentences(draft.hook)
        cap_blocks = split_text_blocks(draft.caption)
        draft_norms = _draft_prose_norms(draft.hook, draft.caption)

        if not any(norm in seen for norm in draft_norms):
            seen.update(draft_norms)
            output.append(draft)
            continue

        kept_hook = [
            sent
            for sent in hook_sents
            if is_hashtag_line(sent) or normalize_sentence(sent) not in seen
        ]
        kept_blocks = [
            [
                [
                    sent
                    for sent in line
                    if is_hashtag_line(sent) or normalize_sentence(sent) not in seen
                ]
                for line in para
            ]
            for para in cap_blocks
        ]
        hook_prose = sum(1 for s in kept_hook if s.strip() and not is_hashtag_line(s))
        cap_prose = _count_prose_sentences(kept_blocks)
        remaining_prose = hook_prose + cap_prose

        if remaining_prose < MIN_DRAFT_SENTENCES:
            seen.update(draft_norms)
            output.append(draft.model_copy(update={"repeated_line": True}))
            continue

        new_hook: str | None = None
        new_caption: str | None = None
        if hook_prose >= 1 and cap_prose >= 1:
            new_hook = " ".join(kept_hook).strip()
            new_caption = join_text_blocks(kept_blocks)
        elif hook_prose == 0:
            promoted, rest_blocks = _pop_first_prose_sentence(kept_blocks)
            if (
                promoted is not None
                and len(promoted) <= HOOK_MAX_CHARS
                and _count_prose_sentences(rest_blocks) >= 1
            ):
                new_hook = promoted
                new_caption = join_text_blocks(rest_blocks)
        else:
            new_hook = kept_hook[0].strip()
            rest_blocks = [[[s for s in kept_hook[1:] if s.strip()]], *kept_blocks]
            new_caption = join_text_blocks(rest_blocks)

        if not new_hook or not new_caption or len(new_hook) > HOOK_MAX_CHARS:
            seen.update(draft_norms)
            output.append(draft.model_copy(update={"repeated_line": True}))
            continue

        frag_flag = draft.fragment_opening
        if new_hook != draft.hook:
            new_hook, new_caption, frag_flag = fix_fragment_opening(
                new_hook, new_caption, fallback_hook=new_hook
            )

        updated = draft.model_copy(
            update={
                "hook": new_hook,
                "caption": new_caption,
                "repeated_line": False,
                "fragment_opening": frag_flag,
            }
        )
        seen.update(_draft_prose_norms(updated.hook, updated.caption))
        output.append(updated)

    return output


def find_repeated_sentence(post: dict[str, Any], earlier_posts: list[dict[str, Any]]) -> str:
    """Return the first sentence in `post` that matches a sentence in `earlier_posts`, or ''."""
    earlier: set[str] = set()
    for prev in earlier_posts:
        prev_hook = prev.get("hook") if isinstance(prev.get("hook"), str) else ""
        prev_cap = prev.get("caption") if isinstance(prev.get("caption"), str) else ""
        earlier.update(_draft_prose_norms(prev_hook, prev_cap))

    hook = post.get("hook") if isinstance(post.get("hook"), str) else ""
    caption = post.get("caption") if isinstance(post.get("caption"), str) else ""
    for sent in _iter_prose_sentences(hook, caption):
        if normalize_sentence(sent) in earlier:
            return sent
    return ""
