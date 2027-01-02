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
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from src.models.voice import VoiceProfile
from src.services import draft_variety
from src.services.playbooks import PlaybookCell, PlaybookStructure
from src.utils.humanizer import BANNED_AI_WORDS, INFLATED_CLAIMS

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


def competitor_ref(index: int) -> str:
    """The short id Call 2 knows a similar business by ("c1"), by its place in the examples."""
    return f"c{index + 1}"


def competitor_block(examples: list[dict[str, Any]]) -> str:
    """The `<untrusted_competitor_examples>` block, or "" without examples. Each site goes by
    its short ref ("c1"), so a line names the sites that shaped it in a few characters."""
    if not examples:
        return ""
    body = escaped_json(
        {
            "similar_businesses": [
                {"id": competitor_ref(i), "name": e["name"], "lines": e["lines"]}
                for i, e in enumerate(examples)
            ]
        }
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


# ---------- Call 2: the lines it writes, as plain lines with ids (Dec 28) ----------

# A step that names a price can't be filled without the seller's price.
_PRICE_STEP = re.compile(r"(?i)\bprices?\b")


@dataclass(frozen=True)
class LineRequest:
    """The steps one Call 2 asks a line for, by short id ("s1"), and the similar businesses'
    short refs ("c1"), so each answer is one plain string like "s2 c1: the line".

    Steps a suggestion could never keep aren't asked for at all (Dec 28, the eval's Call 2 ran
    out of output tokens): a step only the seller can fill (a quote, proof or result), and one
    that needs a price when the seller data has none."""

    steps: dict[str, tuple[str, int]]
    prompts: dict[str, str]
    refs: dict[str, str]


def line_request(
    cell: PlaybookCell,
    examples: list[dict[str, Any]],
    *,
    has_price: bool,
    openings_only: bool = False,
) -> LineRequest:
    """The lines to ask Call 2 for. `openings_only` (the smaller retry) keeps each structure's
    first step, the line a campaign draft opens with."""
    steps: dict[str, tuple[str, int]] = {}
    prompts: dict[str, str] = {}
    for structure in cell.structures:
        for index, text in enumerate(structure.steps[:-1]):
            if openings_only and index:
                continue
            if _SELLER_ONLY_STEP.search(text) or (not has_price and _PRICE_STEP.search(text)):
                continue
            step_id = f"s{len(steps) + 1}"
            steps[step_id] = (structure.id, index)
            limit = step_limit(cell, structure, index)
            prompts[step_id] = f"{structure.name}. {text}. At most {limit} characters."
    refs = {competitor_ref(i): e["id"] for i, e in enumerate(examples)}
    return LineRequest(steps, prompts, refs)


_LINE = re.compile(
    r"^\s*(s\d{1,2})((?:[\s,]+c\d{1,2})*)\s*:\s*(.*?)\s*$", re.IGNORECASE | re.DOTALL
)
_REF = re.compile(r"c\d{1,2}", re.IGNORECASE)
_WRAPPERS = (('"', '"'), ("“", "”"), ("'", "'"), ("‘", "’"))


def _unwrapped(text: str) -> str:
    """A line the model put in quotes as a whole, without them (a quote inside it stays)."""
    inner = text[1:-1]
    for left, right in _WRAPPERS:
        wrapped = len(text) > 2 and text[0] == left and text[-1] == right
        if wrapped and left not in inner and right not in inner:
            return inner.strip()
    return text


def parse_lines(raw: Any, request: LineRequest) -> list[dict[str, Any]]:
    """Call 2's plain lines ("s2 c1: text") as the items `validate` checks. A line that isn't in
    that shape, or names a step it wasn't asked for, reads as an unknown step (dropped and
    counted there); nothing here raises on model output."""
    items: list[dict[str, Any]] = []
    for line in raw if isinstance(raw, list) else []:
        if not isinstance(line, str):
            continue
        match = _LINE.match(line)
        found = request.steps.get(match.group(1).lower()) if match else None
        if match is None or found is None:
            items.append({"structure_id": None, "step": None, "text": line})
            continue
        refs = [ref.lower() for ref in _REF.findall(match.group(2))]
        items.append(
            {
                "structure_id": found[0],
                "step": found[1],
                "text": _unwrapped(match.group(3)),
                "inspired_by": [request.refs[ref] for ref in refs if ref in request.refs],
            }
        )
    return items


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
_BANNED_AI_PATTERNS = tuple(
    re.compile(r"\b" + re.escape(word) + r"\b", re.I) for word in sorted(BANNED_AI_WORDS)
)
_EMOJI_RE = re.compile(
    r"[\U00010000-\U0010ffff\u2600-\u27bf\u2300-\u23ff\u2b50\u200d\ufe0f]",
    re.UNICODE,
)
_NO_EXCLAMATION_RULE = re.compile(r"(?i)\bno\s+exclamation")
_DEFAULT_BANNED_SET = frozenset(w.casefold() for w in BANNED_AI_WORDS)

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


def normalized_offer_name(text: str) -> str:
    """An offer name's words (any script) and its + or &, case and punctuation aside."""
    # Python's word-character class discards vowel marks in scripts such as Devanagari.
    normalized = unicodedata.normalize("NFC", (text or "").casefold())
    chars = []
    for char in normalized:
        if char.isalnum() or unicodedata.category(char).startswith("M"):
            chars.append(char)
        else:
            chars.append(f" {char} " if char in "+&" else " ")
    return " ".join("".join(chars).split())


def statement_facts(entries: Iterable[Any], *, offer_title: str | None = None) -> list[str]:
    """Accepted seller statements for this offer, from typed or saved profile entries.

    A competitor quote, a goal and the model's reading of an offer are never
    seller statements, even when they appear elsewhere in the same profile.
    """
    offer = normalized_offer_name(offer_title or "")
    facts: list[str] = []
    for entry in entries:
        if (
            _field(entry, "status") != "accepted"
            # Legacy accepted entries predate source and confidence. The profile
            # model defaults those fields to user input and confirmed.
            or _field(entry, "source")
            not in (None, "shop_scan", "user_input", "voice_transcript", "onboarding_questions")
            or _field(entry, "kind") in ("interpretation", "goal")
            or _field(entry, "confidence") not in (None, "confirmed", "observed")
        ):
            continue
        key = _clean(_field(entry, "key"), 80)
        if key in ("story.about", "context_note"):
            facts.append(_clean(_field(entry, "value"), 800))
        elif offer and (
            key == "offer.entry" or key.startswith(("offer.item.", "services.", "books."))
        ):
            title = _clean(_field(entry, "title") or _field(entry, "value"), 200)
            if normalized_offer_name(title) == offer:
                facts.extend(
                    (
                        title,
                        _clean(_field(entry, "value"), 800),
                        _clean(_field(entry, "price"), 60),
                        _clean(_field(_field(entry, "data"), "description"), 2000),
                    )
                )
    return [fact for fact in facts if fact]


@dataclass(frozen=True)
class Checks:
    """What a suggestion is checked against: the seller's own data as Call 2 saw it (never
    the playbook or the competitor text), the competitor examples, and the seller's voice guide."""

    seller_text: str
    competitor_grams: frozenset[tuple[str, ...]]
    competitor_names: tuple[str, ...]
    competitor_domains: tuple[str, ...]
    competitor_ids: frozenset[str]
    words_to_avoid: tuple[str, ...] = ()
    phrases_to_avoid: tuple[str, ...] = ()
    forbid_emojis: bool = False
    forbid_exclamations: bool = False
    statement_text: str = ""

    @classmethod
    def build(
        cls,
        seller_facts: Iterable[Any],
        examples: list[dict[str, Any]],
        *,
        voice_profile: VoiceProfile | None = None,
        statement_facts: Iterable[Any] | None = None,
    ) -> Checks:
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

        avoid_words: tuple[str, ...] = ()
        avoid_phrases: tuple[str, ...] = ()
        forbid_emojis = False
        forbid_exclamations = False
        if voice_profile is not None:
            avoid_words = tuple(
                dict.fromkeys(
                    _clean(w, 60).casefold()
                    for w in (voice_profile.words_to_avoid or [])
                    if _clean(w, 60)
                )
            )
            avoid_phrases = tuple(
                dict.fromkeys(
                    _clean(p, 120).casefold()
                    for p in (voice_profile.phrases_to_avoid or [])
                    if _clean(p, 120)
                )
            )
            forbid_emojis = not voice_profile.uses_emojis
            raw_rules = getattr(voice_profile, "rules", None)
            if isinstance(raw_rules, list):
                forbid_exclamations = any(
                    isinstance(r, str) and _NO_EXCLAMATION_RULE.search(r) for r in raw_rules
                )

        return cls(
            seller_text,
            frozenset(grams),
            names,
            domains,
            ids,
            words_to_avoid=avoid_words,
            phrases_to_avoid=avoid_phrases,
            forbid_emojis=forbid_emojis,
            forbid_exclamations=forbid_exclamations,
            statement_text=(
                seller_text
                if statement_facts is None
                else "\n".join(_clean(fact, 2000) for fact in statement_facts)
            ),
        )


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


# Frequency alone ("every week") is a schedule. A universal process
# ("I begin every project with...") or outcome needs the actual statement.
_OUTCOME = re.compile(
    r"\b(?:(?:each|every)(?: single)? time|without (?:exception|fail)|guarantee[sd]?)\b"
    r"|\b(?:always|never)\b"
    r"|\b(?:each|every|all) (?:\w+ ){1,4}"
    r"(?:gets?|receives?|starts?|begins?|includes?|ships?|comes?|wins?|works?|succeeds?)\b"
)
_SCOPE = re.compile(
    r"\b(?:every|each|all)\b(?! (?:other )?(?:days?|weeks?|months?|years?|quarters?|"
    r"mornings?|evenings?|weekends?|(?:mon|tues|wednes|thurs|fri|satur|sun)days?)\b)"
)
_SPEAKER = re.compile(r"\b(?:i|we|my|our)\b")
_QUESTION = re.compile(r"^(?:what|why|where|when|how|do|does|can|is|are|should|will|would)\b")


def _sentences(text: str) -> Iterable[str]:
    for line in text.splitlines():
        yield from draft_variety.split_line_sentences(line)


def unsupported_absolute(text: str, statement_text: str) -> bool:
    """Match the complete claim to a seller statement, never scattered words or a question."""
    # A line wrap in generated text is not a sentence boundary. Seller facts,
    # however, are stored one per line and must not combine to prove a claim.
    for sentence in draft_variety.split_line_sentences(text):
        key = _key(sentence)
        if sentence.endswith("?") and _QUESTION.match(key):
            continue
        # "Not every hire..." and "I don't always..." make no universal promise.
        claim = re.sub(r"\b(?:not|\w+n t) (?:every|all|always)\b", "", key)
        claim = re.sub(r"\b(?:we all|all of us)\b", "", claim)
        if not (_OUTCOME.search(claim) or (_SPEAKER.search(claim) and _SCOPE.search(claim))):
            continue
        if not any(
            _key(fact) == key for fact in _sentences(statement_text) if not fact.endswith("?")
        ):
            return True
    return False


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
    if unsupported_absolute(text, checks.statement_text) or _claimed(
        _BANNED_CLAIMS, text, checks.seller_text
    ):
        return "a claim the seller didn't make"
    if _claimed(_BANNED_AI_PATTERNS, text, checks.seller_text):
        return "an AI buzzword"
    if checks.words_to_avoid:
        for word in checks.words_to_avoid:
            if word in _DEFAULT_BANNED_SET and re.search(
                r"\b" + re.escape(word) + r"\b", checks.seller_text, re.I
            ):
                continue
            if re.search(r"\b" + re.escape(word) + r"\b", text, re.I):
                return "a word the seller avoids"
    if checks.phrases_to_avoid:
        # Whole words in a row, case and punctuation aside ("art" never matches "start").
        padded = " " + " ".join(_words(text)) + " "
        for phrase in checks.phrases_to_avoid:
            words = " ".join(_words(phrase))
            # Keep literal punctuation-only rules such as "!!!".
            if (words and f" {words} " in padded) or (not words and phrase and phrase in text):
                return "a phrase the seller avoids"
    if checks.forbid_emojis and _EMOJI_RE.search(text):
        return "an emoji the seller avoids"
    if checks.forbid_exclamations and "!" in text:
        return "an exclamation mark"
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


def for_draft_candidates(
    document: dict[str, Any],
    *,
    audience_id: str,
    offer_ref: str,
    channel: str,
    cell_id: str | None,
    structure_id: str | None,
) -> dict[int, list[dict[str, Any]]]:
    """Ranked saved suggestions per step for one structure, audience, offer, channel, and cell.

    Never returns another audience/offer/channel/cell's suggestions. When multiple candidates
    exist for a step (such as paid-refresh experiments alongside setup suggestions), ranks them
    by voice fit and growth-memory angle scores so callers can fall through to the next candidate
    if the top one is already used or blocked by updated voice avoid rules.
    """
    offer = offer_key(offer_ref)
    if not cell_id or not structure_id or not offer:
        return {}
    # Recheck old rows at selection time. Leave saved posts and edits intact.
    entries = _field(_field(document, "preferences"), "memory_entries")
    statements = "\n".join(
        statement_facts(entries if isinstance(entries, list) else [], offer_title=offer)
    )
    by_step: dict[int, list[dict[str, Any]]] = {}
    for item in stored(document):
        if (
            item["audience_id"] == audience_id
            and offer_key(item["offer_ref"]) == offer
            and item["channel"] == channel
            and item["cell_id"] == cell_id
            and item["structure_id"] == structure_id
            and not unsupported_absolute(_clean(item["text"], LINE_MAX), statements)
        ):
            by_step.setdefault(item["step"], []).append(item)

    ranked_by_step: dict[int, list[dict[str, Any]]] = {}
    voice_profile: VoiceProfile | None = None
    angle_scores: dict[str, float] | None = None
    for step, cands in by_step.items():
        if len(cands) == 1:
            ranked_by_step[step] = list(cands)
            continue
        if voice_profile is None:
            raw_voice = document.get("voice_profile")
            try:
                voice_profile = (
                    VoiceProfile.model_validate(raw_voice)
                    if isinstance(raw_voice, dict)
                    else VoiceProfile()
                )
            except Exception:
                voice_profile = VoiceProfile()
        if angle_scores is None:
            from src.services import growth_memory

            angle_scores = growth_memory.angle_scores_from_memory(document)
        from src.services import voice_fit

        ranked = voice_fit.rank_suggestions(cands, voice_profile, angle_scores=angle_scores)
        ranked_by_step[step] = ranked if ranked else list(cands)
    return ranked_by_step


def for_draft(
    document: dict[str, Any],
    *,
    audience_id: str,
    offer_ref: str,
    channel: str,
    cell_id: str | None,
    structure_id: str | None,
) -> dict[int, dict[str, Any]]:
    """The best saved suggestion for each step of one structure, keyed by step, only when it was
    written for this audience, offer (compared the way campaigns store it), channel and cell.
    Never another one's."""
    candidates = for_draft_candidates(
        document,
        audience_id=audience_id,
        offer_ref=offer_ref,
        channel=channel,
        cell_id=cell_id,
        structure_id=structure_id,
    )
    return {step: items[0] for step, items in candidates.items() if items}
