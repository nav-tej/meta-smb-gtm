"""Post suggestions (Dec 27, Nav: a personalized line instead of a blank bracket).

Setup's two Muse calls already run; nothing here makes a call or a fetch:
- Call 1's similar-site check keeps up to 3 example lines per site from the headings it
  already fetched (`example_lines_from_headings`), saved with the research.
- Call 2 gets them in their own `<untrusted_competitor_examples>` block (`competitor_block`)
  and returns one suggested line per fillable playbook step, for the seller's own offer and
  audience, in their voice.
- Every suggestion is checked here, deterministically, before it is saved (`validate`). The
  model is never trusted: a bad suggestion is dropped and never fails the drafts.
- Kept suggestions live in `document.post_suggestions` (replaced on "Run again"; a workspace
  PUT never changes them). Campaign drafts use them only where they would otherwise show a
  bracketed step (`for_draft`), and only for the same audience, offer, channel and cell.

Competitor text is untrusted third-party data everywhere: it never reaches the seller block of
a prompt, and the seller facts that allow a number, a quote or a claim never include it.
"""

from __future__ import annotations

import json
import logging
import re
import secrets
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from src.services.playbooks import PlaybookCell, PlaybookStructure
from src.utils.humanizer import INFLATED_CLAIMS

logger = logging.getLogger(__name__)

# ---------- Call 1: example lines from a similar site's headings ----------

MAX_EXAMPLE_LINES = 3
EXAMPLE_LINE_MIN = 12
EXAMPLE_LINE_MAX = 160
# `extract_page_metadata` keeps 160 characters of a heading, so one that long was cut: it was
# over 160 characters on the page.
HEADING_CUT = 160

_CONTROL = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2066-\u2069\ufeff]"
)


def _word_set(*groups: str) -> frozenset[str]:
    return frozenset(word for group in groups for word in group.split())


# Site chrome: a heading made only of these words is navigation, not an example of how a
# business words its work ("Shop the collection", "Get in touch", "About us").
_NAV_WORDS = _word_set(
    "menu main navigation nav skip content home homepage shop store cart basket bag checkout",
    "account accounts login logout signin signup register search results contact contacts about",
    "faq faqs help support blog news latest recent posts articles privacy policy policies terms",
    "conditions shipping delivery returns refund refunds follow social links quick useful",
    "categories category collections collection products product services service portfolio",
    "gallery testimonials reviews team careers jobs press media events pricing plans featured",
    "newsletter subscribe cookie cookies sitemap wishlist favorites close open toggle back top",
    "next previous more view all see read learn explore browse sale sales new arrivals",
    "bestsellers trending popular deals offers specials upcoming",
)
_FILLER_WORDS = _word_set(
    "us our the all now me my your here page more in up out to and with of for a an get touch",
    "today this site info information on at from by we you is are it its",
)
# A heading that mentions any of these anywhere is a banner or a form, not copy.
_BOILERPLATE = re.compile(
    r"(?i)(?<!\w)(?:cookies?|newsletter|subscribe|unsubscribe|sign[\s-]?(?:up|in)|log[\s-]?(?:in|out)"
    r"|login|logout|my account|your account|shopping (?:cart|bag)|your (?:cart|bag)|checkout"
    r"|wishlist|privacy|terms (?:of|and)|all rights reserved|copyright|skip to|javascript"
    r"|page not found|404)(?!\w)"
)


def _clean(value: Any, limit: int) -> str:
    """One plain line: no control or invisible characters, single spaces, capped."""
    if not isinstance(value, str):
        return ""
    return " ".join(_CONTROL.sub(" ", value).split())[:limit].strip()


def _key(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


# A short heading that starts with one of these is a menu item ("About the studio").
_NAV_LEADS = _word_set("menu cart shop contact about home login search")


def _is_boilerplate(line: str) -> bool:
    if _BOILERPLATE.search(line):
        return True
    words = re.findall(r"[^\W\d_]+|\d+", line.casefold())
    if words and words[0] in _NAV_LEADS and len(words) <= 3:
        return True
    return all(w in _NAV_WORDS or w in _FILLER_WORDS for w in words)


def example_lines_from_headings(
    headings: Iterable[Any], *, title: str = "", site_name: str = ""
) -> list[str]:
    """Up to 3 lines from a similar site's h1-h3 headings, h1 and h2 first, in page order.

    Skips the page's own title or site name, repeats, navigation and banner text (menu, cart,
    shop, contact, about, home, login, search, cookie and newsletter lines), and anything under
    12 or over 160 characters. The lines are the site's own words: untrusted data, used only to
    show Call 2 how similar businesses shape a line.
    """
    pairs = [
        (level, text)
        for level, text in (h for h in headings if isinstance(h, (tuple, list)) and len(h) == 2)
        if isinstance(level, int) and isinstance(text, str)
    ]
    ordered = [t for lvl, t in pairs if lvl in (1, 2)] + [t for lvl, t in pairs if lvl == 3]
    seen = {_key(title), _key(site_name)} - {""}
    lines: list[str] = []
    for raw in ordered:
        if len(raw) >= HEADING_CUT:
            continue
        line = _clean(raw, EXAMPLE_LINE_MAX + 1)
        if not EXAMPLE_LINE_MIN <= len(line) <= EXAMPLE_LINE_MAX:
            continue
        key = _key(line)
        if not key or key in seen or _is_boilerplate(line):
            continue
        seen.add(key)
        lines.append(line)
        if len(lines) == MAX_EXAMPLE_LINES:
            break
    return lines


# ---------- Call 2: the competitor block ----------

MAX_EXAMPLE_SITES = 8
MAX_LINES_PER_SITE = 4  # up to 3 heading lines and the page's description
DESCRIPTION_MAX = 300
COMPETITOR_BLOCK_MAX_BYTES = 12_000
_SAFE_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,100}$")


def competitor_examples(similar: Any) -> list[dict[str, Any]]:
    """The similar businesses Call 2 may learn the shape of a line from, bounded: 8 sites, 4
    lines each, 12,000 bytes. Research is page-writable, so every field is type-checked and a
    bad one reads as missing. `domain` stays server-side for the checks; the prompt gets id,
    name and lines only."""
    examples: list[dict[str, Any]] = []
    used = 0
    items = [s for s in similar if isinstance(s, dict)] if isinstance(similar, list) else []
    for item in items:
        if len(examples) == MAX_EXAMPLE_SITES:
            break
        site_id = item.get("id")
        if not isinstance(site_id, str) or not _SAFE_ID.match(site_id):
            continue
        if item.get("verified") is False:
            continue
        raw_lines = item.get("example_lines")
        cleaned = (
            (_clean(x, EXAMPLE_LINE_MAX + 1) for x in raw_lines[:MAX_EXAMPLE_LINES])
            if isinstance(raw_lines, list)
            else ()
        )
        lines = [x for x in cleaned if EXAMPLE_LINE_MIN <= len(x) <= EXAMPLE_LINE_MAX]
        description = _clean(item.get("page_description"), DESCRIPTION_MAX)
        if description and _key(description) not in {_key(x) for x in lines}:
            lines.append(description)
        if not lines:
            continue
        entry = {
            "id": site_id,
            "name": _clean(item.get("name"), 140),
            "lines": lines[:MAX_LINES_PER_SITE],
        }
        size = len(escaped_json(entry).encode("utf-8"))
        if used + size > COMPETITOR_BLOCK_MAX_BYTES:
            break
        used += size
        examples.append({**entry, "domain": _clean(item.get("domain"), 200).casefold()})
    return examples


def escaped_json(value: Any) -> str:
    """JSON with angle brackets escaped, so untrusted text (a site's lines, a seller's pages) can
    never close its prompt block or open another; the model reads the same characters."""
    return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")


def competitor_block(examples: list[dict[str, Any]]) -> str:
    """The `<untrusted_competitor_examples>` block, or "" without examples."""
    if not examples:
        return ""
    body = escaped_json(
        {"similar_businesses": [{k: e[k] for k in ("id", "name", "lines")} for e in examples]}
    )
    return "<untrusted_competitor_examples>\n" + body + "\n</untrusted_competitor_examples>"


# ---------- the steps a suggestion may fill, and their limits ----------

OPENING_MAX = 180  # what a campaign draft's opening line holds
LINE_MAX = 280  # one line of a caption
# Steps that ask for something only the seller can give: their book's words, a buyer's quote,
# proof or a client's result. Call 2's seller data never holds those, so no suggestion is kept.
_SELLER_ONLY_STEP = re.compile(r"(?i)\b(?:quotes?|quoted|excerpts?|proof|results?)\b")


def _number(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, list):
        nums = [v for v in value if isinstance(v, int) and not isinstance(v, bool)]
        return max(nums) if nums else None
    return None


def step_limit(cell: PlaybookCell, structure: PlaybookStructure, step: int) -> int:
    """The longest suggestion a step takes: 180 for an opening line, 280 for a later one, and
    the cell's own limit for the field the step names where it has one (a 125-character hook,
    a 50-character subject, a 100-character Pinterest title or preheader, a 500-character
    description)."""
    label = structure.steps[step].split(":", 1)[0].strip().casefold()
    limits = [OPENING_MAX if step == 0 else LINE_MAX]
    by_label = {
        "hook": [cell.length.get("hook_chars_max")],
        "title": [cell.hard_limits.get("title_chars"), cell.length.get("title_chars")],
        "subject": [cell.length.get("subject_chars")],
        "preheader": [cell.length.get("preheader_chars_max")],
        "description": [
            cell.hard_limits.get("description_chars"),
            cell.length.get("description_chars"),
        ],
    }
    for raw in by_label.get(label, []):
        value = _number(raw)
        if value:
            limits.append(value)
    for key in ("caption_chars", "post_chars"):
        value = _number(cell.hard_limits.get(key))
        if value:
            limits.append(value)
    return min(limits)


def fillable_steps(cell: PlaybookCell) -> list[dict[str, Any]]:
    """Every step a suggestion may fill: each structure's steps but the last (the call to
    action, button or link, which a draft carries on its own), with its limit."""
    steps: list[dict[str, Any]] = []
    for structure in cell.structures:
        for index, text in enumerate(structure.steps[:-1]):
            entry: dict[str, Any] = {
                "structure_id": structure.id,
                "step": index,
                "step_text": text,
                "max_chars": step_limit(cell, structure, index),
            }
            if _SELLER_ONLY_STEP.search(text):
                entry["needs_seller_fact"] = True
            steps.append(entry)
    return steps


# ---------- the checks (never trust the model) ----------

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_QUOTE_PAIRS = (
    re.compile(r'"([^"]*)"'),
    re.compile(r"\u201c([^\u201c\u201d]*)\u201d"),
    re.compile(r"\u00ab([^\u00ab\u00bb]*)\u00bb"),
    re.compile(r"\u201e([^\u201c\u201d\u201e]*)[\u201c\u201d]"),
    # Single quotes only around words, never an apostrophe inside or after a word.
    re.compile(r"(?<!\w)['\u2018]([^'\u2018\u2019\n]+?)['\u2019](?!\w)"),
)
_DASHES = re.compile(r"[\u2013\u2014]")
_BRACKETS = re.compile(r"[\[\]{}<>]")
# The starter-hook bans (tests/test_brand_tone.py: facts the seller never gave), the claims
# the playbook cells' avoid lists name, and the humanizer's inflated claims. Each is allowed
# only when the seller's own data says it.
_BANNED_CLAIMS = tuple(
    re.compile(p, re.I)
    for p in (
        r"\bavailable now\b",
        r"\bnow open\b",
        r"\bsolves?\b",
        r"\bbest\b",
        r"\blimited\b",
        r"\bonly a few left\b",
        r"\bonly\s+(?:\w+\s+){1,3}left\b",
        r"\bguarantee[sd]?\b",
        r"\bdiscounts?\b",
        r"#\s*1(?!\d)",
        r"\bnumber one\b",
        r"\baward[\s-]winning\b",
        r"\blimited[\s-]time\b",
        r"%\s*off\b",
        r"\bpercent off\b",
        r"\bfree shipping\b",
        *(r"\b" + re.escape(claim) + r"\b" for claim in sorted(INFLATED_CLAIMS)),
    )
)
# Never mention an AI tool. "AI" is the seller's own word when their data uses it (an AI
# consultancy); our model's name never is.
_AI_TOOL = re.compile(
    r"(?i)(?<![A-Za-z])(?:A\.I\.|AI)(?![A-Za-z])|\b(?:artificial intelligence|chatgpt|gpt|llms?)\b"
)
_MUSE = re.compile(r"(?i)\bmuse\b")
_WEB = re.compile(
    r"(?i)\bhttps?://\S+|\bwww\.\S+|\b[a-z0-9-]+\.(?:com|net|org|io|co|shop|store|art|studio"
    r"|app|dev|ai|us|uk|ca|au|me|info|biz)\b\S*"
)


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold())


def _grams(text: str, size: int) -> set[tuple[str, ...]]:
    words = _words(text)
    return {tuple(words[i : i + size]) for i in range(len(words) - size + 1)}


OVERLAP_WORDS = 5


@dataclass(frozen=True)
class Checks:
    """What a suggestion is checked against: the seller's own data as Call 2 saw it (never
    the playbook or the competitor text) and the competitor examples."""

    seller_text: str
    competitor_grams: frozenset[tuple[str, ...]]
    competitor_names: tuple[str, ...]
    competitor_domains: tuple[str, ...]
    competitor_ids: frozenset[str]

    @classmethod
    def build(cls, seller_facts: Iterable[Any], examples: list[dict[str, Any]]) -> Checks:
        seller_text = "\n".join(_clean(x, 2000) for x in seller_facts if _clean(x, 2000))
        grams: set[tuple[str, ...]] = set()
        for example in examples:
            for line in example.get("lines") or []:
                grams |= _grams(line, OVERLAP_WORDS)
        names = tuple(
            " ".join(_words(e.get("name") or ""))
            for e in examples
            if len(" ".join(_words(e.get("name") or ""))) >= 3
        )
        domains = tuple(
            d for d in (str(e.get("domain") or "").removeprefix("www.") for e in examples) if d
        )
        ids = frozenset(e["id"] for e in examples if isinstance(e.get("id"), str))
        return cls(seller_text, frozenset(grams), names, domains, ids)


def invented_numbers(text: str, seller_text: str) -> list[str]:
    """Numbers in `text` that the seller's data doesn't hold, written the same way."""
    allowed = set(_NUMBER.findall(seller_text))
    return [n for n in _NUMBER.findall(text) if n not in allowed]


def unmatched_quote(text: str, seller_text: str) -> bool:
    """A quotation (straight or curly quotes) whose words aren't verbatim in the seller's data,
    or a quotation mark left open."""
    if text.count('"') % 2 or text.count("\u201c") != text.count("\u201d"):
        return True
    if text.count("\u00ab") != text.count("\u00bb"):
        return True
    seller = " ".join(seller_text.split())
    for pattern in _QUOTE_PAIRS:
        for match in pattern.finditer(text):
            inner = " ".join(match.group(1).split())
            if inner and inner not in seller:
                return True
    return False


def competitor_overlap(text: str, checks: Checks) -> bool:
    """A run of 5 words in a row (case and punctuation aside) from any competitor line, or a
    competitor's name or domain."""
    if _grams(text, OVERLAP_WORDS) & checks.competitor_grams:
        return True
    padded = " " + " ".join(_words(text)) + " "
    if any(f" {name} " in padded for name in checks.competitor_names):
        return True
    low = text.casefold()
    return any(domain in low for domain in checks.competitor_domains)


def _claimed(patterns: Iterable[re.Pattern[str]], text: str, seller_text: str) -> bool:
    return any(p.search(text) and not p.search(seller_text) for p in patterns)


def drop_reason(
    text: str, *, cell: PlaybookCell, structure: PlaybookStructure, step: int, checks: Checks
) -> str | None:
    """Why a suggestion can't be kept, or None. `text` is already one clean line."""
    if not text:
        return "empty"
    if len(text) > step_limit(cell, structure, step):
        return "too long"
    if _SELLER_ONLY_STEP.search(structure.steps[step]):
        return "a step only the seller can fill"
    if _DASHES.search(text):
        return "a dash"
    if _BRACKETS.search(text):
        return "brackets"
    if invented_numbers(text, checks.seller_text):
        return "a number the seller didn't give"
    if unmatched_quote(text, checks.seller_text):
        return "a quote the seller didn't give"
    if competitor_overlap(text, checks):
        return "a similar business's words or name"
    if _claimed(_BANNED_CLAIMS, text, checks.seller_text):
        return "a claim the seller didn't make"
    if _MUSE.search(text) or _claimed((_AI_TOOL,), text, checks.seller_text):
        return "an AI tool"
    seller_low = checks.seller_text.casefold()
    if any(m.group().casefold().rstrip(".,;:!?)") not in seller_low for m in _WEB.finditer(text)):
        return "a web address the seller didn't give"
    return None


@dataclass(frozen=True)
class Suggestion:
    structure_id: str
    step: int
    text: str
    inspired_by: tuple[str, ...]


MAX_INSPIRED_BY = 3


def _field(item: Any, name: str) -> Any:
    return item.get(name) if isinstance(item, dict) else getattr(item, name, None)


def validate(raw: Any, *, cell: PlaybookCell, checks: Checks) -> list[Suggestion]:
    """Keep the suggestions that pass every check, at most one per structure and step, in the
    model's order. One bad item is dropped; nothing here raises on model output."""
    structures = {s.id: s for s in cell.structures}
    kept: list[Suggestion] = []
    filled: set[tuple[str, int]] = set()
    dropped: dict[str, int] = {}
    for item in raw if isinstance(raw, list) else []:
        structure_id = _field(item, "structure_id")
        structure = structures.get(structure_id) if isinstance(structure_id, str) else None
        step = _field(item, "step")
        text = _field(item, "text")
        if structure is None or isinstance(step, bool) or not isinstance(step, int):
            dropped["unknown step"] = dropped.get("unknown step", 0) + 1
            continue
        if not 0 <= step < len(structure.steps) - 1:
            dropped["unknown step"] = dropped.get("unknown step", 0) + 1
            continue
        if text is None or (structure.id, step) in filled:
            continue
        line = _clean(text, 4000) if isinstance(text, str) else ""
        reason = drop_reason(line, cell=cell, structure=structure, step=step, checks=checks)
        if reason:
            dropped[reason] = dropped.get(reason, 0) + 1
            continue
        raw_ids = _field(item, "inspired_by")
        ids = [i for i in raw_ids if isinstance(i, str)] if isinstance(raw_ids, list) else []
        inspired = tuple(dict.fromkeys(i for i in ids if i in checks.competitor_ids))
        filled.add((structure.id, step))
        kept.append(Suggestion(structure.id, step, line, inspired[:MAX_INSPIRED_BY]))
    if dropped:
        logger.info("Post suggestions dropped: %s", dropped)
    return kept


# ---------- storage: document.post_suggestions ----------

SUGGESTION_ID = re.compile(r"^sug_[0-9a-f]{12}$")
MAX_STORED = 40
OFFER_REF_MAX = 200


def offer_key(value: Any) -> str:
    """An offer the way a campaign stores it (`campaigns.create`: trimmed, 200 characters), so a
    suggestion and a campaign started from Market name the same offer the same way."""
    return value.strip()[:OFFER_REF_MAX] if isinstance(value, str) else ""


def records(
    suggestions: list[Suggestion],
    *,
    run_tag: str,
    audience_id: str,
    offer_ref: str,
    channel: str,
    cell_id: str,
    written_at: str,
    model_id: str,
) -> list[dict[str, Any]]:
    """What `document.post_suggestions` holds after Call 2: the whole list, replaced per run."""
    return [
        {
            "id": "sug_" + secrets.token_hex(6),
            "run_tag": run_tag,
            "audience_id": audience_id,
            "offer_ref": offer_key(offer_ref),
            "channel": channel,
            "cell_id": cell_id,
            "structure_id": s.structure_id,
            "step": s.step,
            "text": s.text,
            "inspired_by": list(s.inspired_by),
            "written_at": written_at,
            "model_id": model_id,
        }
        for s in suggestions[:MAX_STORED]
    ]


def stored(document: dict[str, Any]) -> list[dict[str, Any]]:
    """The saved suggestions that read cleanly; a malformed one reads as missing."""
    raw = document.get("post_suggestions") if isinstance(document, dict) else None
    found: list[dict[str, Any]] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        step = item.get("step")
        text = item.get("text")
        if (
            isinstance(item.get("id"), str)
            and SUGGESTION_ID.match(item["id"])
            and all(
                isinstance(item.get(k), str) and item[k]
                for k in ("audience_id", "offer_ref", "channel", "cell_id", "structure_id")
            )
            and isinstance(step, int)
            and not isinstance(step, bool)
            and step >= 0
            and isinstance(text, str)
            and 0 < len(text.strip()) <= LINE_MAX
        ):
            found.append(item)
    return found


def for_draft(
    document: dict[str, Any],
    *,
    audience_id: str,
    offer_ref: str,
    channel: str,
    cell_id: str | None,
    structure_id: str | None,
) -> dict[int, dict[str, Any]]:
    """The saved suggestion for each step of one structure, keyed by step, only when it was
    written for this audience, offer (compared the way campaigns store it), channel and cell.
    Never another one's."""
    offer = offer_key(offer_ref)
    if not cell_id or not structure_id or not offer:
        return {}
    found: dict[int, dict[str, Any]] = {}
    for item in stored(document):
        if (
            item["audience_id"] == audience_id
            and offer_key(item["offer_ref"]) == offer
            and item["channel"] == channel
            and item["cell_id"] == cell_id
            and item["structure_id"] == structure_id
        ):
            found.setdefault(item["step"], item)
    return found
