"""Deterministic draft variety checks for setup's first three posts.

Enforces two post-generation quality rules without any extra model call:
1. Full-sentence openings: drop a fragment opening (no verb, under four words, or no closing
   punctuation before the next line) when the next line is a complete sentence and leaves a
   non-empty caption; otherwise keep the draft and record `fragment_opening=True`.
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

_WORD_RE = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")
_TOKEN_RE = re.compile(r"[^\W_]+(?:[-'\u2019][^\W_]+)*")
_HASHTAG_LINE_RE = re.compile(r"^(?:#[^\s#]+(?:\s+|$))+$")
_CLOSING_PUNCT_RE = re.compile(r"[.!?][\"'\u201d\u2019)\u00bb]*$")
_SENTENCE_BOUNDARY_RE = re.compile(
    r"(?P<punct>[.!?]+)(?P<close>[\"'\u201d\u2019)\u00bb]*)(?=\s+|$)"
)
_ABBREVIATIONS: frozenset[str] = frozenset(
    {
        "mr",
        "mrs",
        "ms",
        "dr",
        "st",
        "jr",
        "sr",
        "vs",
        "etc",
        "oz",
        "ft",
        "lb",
        "lbs",
        "inc",
        "ltd",
        "corp",
        "dept",
        "vol",
        "no",
        "e.g",
        "i.e",
        "a.m",
        "p.m",
        "u.s",
        "u.k",
    }
)

# Always-finite auxiliaries, copulas and modals. ("have" and "do" skip infinitive "to have/do".)
_ALWAYS_FINITE_AUX: frozenset[str] = frozenset(
    {
        "am",
        "is",
        "are",
        "was",
        "were",
        "has",
        "had",
        "does",
        "did",
        "can",
        "could",
        "will",
        "would",
        "shall",
        "should",
        "may",
        "might",
        "must",
    }
)
_BASE_AUX: frozenset[str] = frozenset({"have", "do"})
_PRONOUN_S_CONTRACTIONS: frozenset[str] = frozenset(
    {
        "it's",
        "that's",
        "there's",
        "here's",
        "what's",
        "who's",
        "where's",
        "when's",
        "how's",
        "why's",
        "he's",
        "she's",
        "let's",
    }
)
_VERB_CONTRACTION_SUFFIXES: tuple[str, ...] = ("n't", "'m", "'re", "'ve", "'ll", "'d")

# Verbs that are rarely nouns or adjectives in seller copy (still skipped right after "to").
_STRICT_VERBS: frozenset[str] = frozenset(
    {
        "make",
        "makes",
        "made",
        "build",
        "builds",
        "built",
        "create",
        "creates",
        "write",
        "writes",
        "wrote",
        "become",
        "becomes",
        "became",
        "bring",
        "brings",
        "brought",
        "take",
        "takes",
        "took",
        "give",
        "gives",
        "gave",
        "get",
        "gets",
        "got",
        "keep",
        "keeps",
        "kept",
        "find",
        "finds",
        "found",
        "know",
        "knows",
        "knew",
        "think",
        "thinks",
        "thought",
        "believe",
        "believes",
        "see",
        "sees",
        "saw",
        "tell",
        "tells",
        "told",
        "say",
        "says",
        "said",
        "ask",
        "asks",
        "speak",
        "speaks",
        "spoke",
        "explain",
        "explains",
        "learn",
        "learns",
        "teach",
        "teaches",
        "taught",
        "grow",
        "grows",
        "grew",
        "hire",
        "hires",
        "sell",
        "sells",
        "sold",
        "buy",
        "buys",
        "bought",
        "spend",
        "spends",
        "spent",
        "earn",
        "earns",
        "lose",
        "loses",
        "lost",
        "won",
        "fix",
        "fixes",
        "solve",
        "solves",
        "stall",
        "stalls",
        "slip",
        "slips",
        "fail",
        "fails",
        "begin",
        "begins",
        "began",
        "choose",
        "chooses",
        "chose",
        "went",
        "go",
        "goes",
        "come",
        "comes",
        "came",
        "arrive",
        "arrives",
        "send",
        "sends",
        "sent",
        "receive",
        "receives",
        "provide",
        "provides",
        "deliver",
        "delivers",
        "serve",
        "serves",
        "manage",
        "manages",
        "align",
        "aligns",
        "connect",
        "connects",
        "seem",
        "seems",
        "remain",
        "remains",
        "happen",
        "happens",
        "exist",
        "exists",
        "occur",
        "occurs",
        "appear",
        "appears",
        "disappear",
        "disappears",
        "depend",
        "depends",
        "rely",
        "relies",
        "avoid",
        "avoids",
        "decide",
        "decides",
        "compare",
        "compares",
        "wonder",
        "wonders",
        "forget",
        "forgets",
        "forgot",
        "remember",
        "remembers",
        "notice",
        "notices",
        "realize",
        "realizes",
        "recognize",
        "recognizes",
        "understand",
        "understands",
        "understood",
        "discover",
        "discovers",
        "explore",
        "explores",
        "respond",
        "responds",
        "listen",
        "listens",
        "include",
        "includes",
        "contain",
        "contains",
        "require",
        "requires",
        "allow",
        "allows",
        "prevent",
        "prevents",
        "produce",
        "produces",
        "attract",
        "attracts",
        "convert",
        "converts",
        "retain",
        "retains",
        "refer",
        "refers",
        "recommend",
        "recommends",
        "expect",
        "expects",
        "assume",
        "assumes",
        "prefer",
        "prefers",
        "enjoy",
        "enjoys",
        "appreciate",
        "appreciates",
        "imagine",
        "imagines",
        "deserve",
        "deserves",
        "belong",
        "belongs",
        "reflect",
        "reflects",
        "remind",
        "reminds",
        "brighten",
        "brightens",
        "transform",
        "transforms",
        "define",
        "defines",
        "describe",
        "describes",
        "mention",
        "mentions",
        "agree",
        "agrees",
        "disagree",
        "disagrees",
        "continue",
        "continues",
        "prove",
        "proves",
        "reveal",
        "reveals",
        "hide",
        "hides",
        "hid",
        "steal",
        "steals",
        "stole",
        "drive",
        "drives",
        "drove",
        "pull",
        "pulls",
        "push",
        "pushes",
        "raise",
        "raises",
        "reduce",
        "reduces",
        "increase",
        "increases",
        "improve",
        "improves",
        "develop",
        "develops",
        "involve",
        "involves",
        "represent",
        "represents",
        "consider",
        "considers",
        "suggest",
        "suggests",
        "carry",
        "carries",
        "wear",
        "wears",
        "wore",
        "hang",
        "hangs",
        "hung",
        "sit",
        "sits",
        "sat",
        "live",
        "lives",
        "throw",
        "throws",
        "threw",
        "catch",
        "catches",
        "caught",
        "drew",
        "sew",
        "sews",
        "knit",
        "knits",
        "weave",
        "weaves",
        "wove",
        "carve",
        "carves",
        "sculpt",
        "sculpts",
        "bake",
        "bakes",
        "pour",
        "pours",
        "sip",
        "sips",
        "brew",
        "brews",
        "cook",
        "cooks",
        "decorate",
        "decorates",
        "collect",
        "collects",
        "inspire",
        "inspires",
        "capture",
        "captures",
        "struggle",
        "struggles",
        "join",
        "joins",
        "follow",
        "follows",
        "meet",
        "meets",
        "met",
        "hear",
        "hears",
        "heard",
        "feel",
        "feels",
        "felt",
        "eat",
        "eats",
        "ate",
        "paid",
        "put",
        "puts",
        "let",
        "lets",
        "held",
        "miss",
        "misses",
        "broke",
        "fell",
        "add",
        "adds",
        "die",
        "dies",
        "ran",
        "flew",
        "rose",
        "shrank",
        "bound",
        "revise",
        "revises",
        "publish",
        "publishes",
        "replace",
        "replaces",
        "remove",
        "removes",
        "simplify",
        "simplifies",
        "clarify",
        "clarifies",
        "organize",
        "organizes",
        "prepare",
        "prepares",
        "protect",
        "protects",
        "tend",
        "tends",
        "stick",
        "sticks",
        "stuck",
        "meant",
        "stood",
        "left",
        "lent",
        "bent",
        "rang",
        "sang",
        "swung",
    }
)

# Noun/verb or adjective/verb words that only act as finite verbs in verbal positions.
# Split into verb-leaning words (safe after a plural noun or singular subject) and noun-leaning
# words ("prints", "reports", "gifts", "plans") that require a clear subject cue.
_VERB_LEANING_BASE: frozenset[str] = frozenset(
    {
        "work",
        "fit",
        "suit",
        "cost",
        "help",
        "show",
        "share",
        "start",
        "stop",
        "finish",
        "run",
        "walk",
        "talk",
        "turn",
        "move",
        "try",
        "use",
        "need",
        "want",
        "like",
        "love",
        "care",
        "trust",
        "focus",
        "matter",
        "mean",
        "handle",
        "ship",
        "last",
        "break",
        "fall",
        "pick",
        "read",
        "hold",
        "draw",
        "mix",
        "track",
        "measure",
        "change",
        "shift",
        "stand",
        "look",
        "sound",
        "reach",
        "open",
        "close",
        "end",
        "count",
        "spark",
        "pair",
        "match",
        "visit",
        "reply",
        "guess",
        "hope",
        "wish",
        "fear",
        "doubt",
        "worry",
        "offer",
        "launch",
        "check",
        "watch",
        "guide",
        "lead",
        "support",
        "scale",
        "land",
        "save",
        "win",
        "pay",
        "wait",
        "skip",
        "stay",
        "leave",
        "play",
        "pass",
        "waste",
        "hurry",
        "rush",
        "fly",
        "rise",
        "shrink",
        "bind",
    }
)
_NOUN_LEANING_BASE: frozenset[str] = frozenset(
    {
        "cut",
        "set",
        "drop",
        "step",
        "point",
        "place",
        "plan",
        "print",
        "paint",
        "glaze",
        "frame",
        "gift",
        "book",
        "call",
        "post",
        "draft",
        "edit",
        "design",
        "craft",
        "style",
        "shape",
        "stitch",
        "dye",
        "fold",
        "press",
        "wrap",
        "sand",
        "stain",
        "polish",
        "sign",
        "display",
        "pack",
        "audit",
        "review",
        "map",
        "test",
        "clear",
        "clean",
        "warm",
        "calm",
        "dry",
        "fire",
        "note",
        "report",
        "answer",
        "question",
        "click",
    }
)
_CONTEXT_VERBS_BASE = _VERB_LEANING_BASE | _NOUN_LEANING_BASE

_VERB_LEANING_3S: frozenset[str] = frozenset(
    {
        "fits",
        "suits",
        "helps",
        "starts",
        "stops",
        "finishes",
        "runs",
        "walks",
        "talks",
        "turns",
        "moves",
        "tries",
        "uses",
        "likes",
        "loves",
        "trusts",
        "focuses",
        "matters",
        "means",
        "handles",
        "ships",
        "lasts",
        "breaks",
        "falls",
        "picks",
        "reads",
        "holds",
        "draws",
        "mixes",
        "sparks",
        "pairs",
        "matches",
        "guesses",
        "clears",
        "cleans",
        "warms",
        "calms",
        "dries",
        "lands",
        "saves",
        "wins",
        "pays",
        "waits",
        "skips",
        "stays",
        "leaves",
        "plays",
        "passes",
        "wastes",
        "hurries",
        "rushes",
        "flies",
        "rises",
        "shrinks",
        "binds",
        "reaches",
        "opens",
        "closes",
        "ends",
        "counts",
        "watches",
    }
)
_NOUN_LEANING_3S: frozenset[str] = frozenset(
    {
        "works",
        "costs",
        "shows",
        "shares",
        "needs",
        "wants",
        "cares",
        "cuts",
        "sets",
        "drops",
        "steps",
        "points",
        "places",
        "plans",
        "prints",
        "paints",
        "glazes",
        "frames",
        "gifts",
        "books",
        "calls",
        "posts",
        "drafts",
        "edits",
        "designs",
        "crafts",
        "styles",
        "shapes",
        "stitches",
        "dyes",
        "folds",
        "presses",
        "wraps",
        "sands",
        "stains",
        "polishes",
        "signs",
        "displays",
        "packs",
        "tracks",
        "measures",
        "changes",
        "shifts",
        "stands",
        "looks",
        "sounds",
        "visits",
        "replies",
        "hopes",
        "wishes",
        "fears",
        "doubts",
        "worries",
        "offers",
        "launches",
        "audits",
        "reviews",
        "maps",
        "checks",
        "tests",
        "guides",
        "leads",
        "supports",
        "fires",
        "scales",
        "notes",
        "reports",
        "answers",
        "questions",
        "clicks",
    }
)
_CONTEXT_VERBS_ALL = _CONTEXT_VERBS_BASE | _VERB_LEANING_3S | _NOUN_LEANING_3S

_SINGULAR_SUBJECT_DETS: frozenset[str] = frozenset(
    {"this", "that", "each", "every", "one", "a", "an", "the", "my", "your", "our"}
)
_PLURAL_SUBJECT_IRREGULAR: frozenset[str] = frozenset({"people", "men", "women", "children"})
_PLURAL_SUBJECT_EXCLUDED: frozenset[str] = frozenset(
    {
        "canvas",
        "lotus",
        "revops",
        "ops",
        "saas",
        "series",
        "species",
        "news",
        "lens",
        "iris",
        "citrus",
        "cactus",
        "christmas",
        "always",
        "sometimes",
        "perhaps",
        "towards",
        "across",
        "besides",
        "plus",
        "minus",
        "versus",
    }
)

_SUBJECT_PRONOUNS_AND_ADVERBS: frozenset[str] = frozenset(
    {
        "i",
        "we",
        "you",
        "they",
        "he",
        "she",
        "it",
        "who",
        "that",
        "which",
        "everyone",
        "nobody",
        "someone",
        "everything",
        "nothing",
        "never",
        "always",
        "often",
        "rarely",
        "usually",
        "still",
        "already",
        "also",
        "just",
        "really",
        "actually",
        "naturally",
        "easily",
        "quickly",
        "slowly",
        "quietly",
        "neatly",
        "directly",
        "plainly",
        "simply",
        "only",
        "even",
    }
)
_IMPERATIVE_NEXT: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "the",
        "this",
        "that",
        "these",
        "those",
        "your",
        "my",
        "our",
        "their",
        "it",
        "them",
        "me",
        "us",
        "one",
        "out",
        "up",
        "down",
        "in",
        "back",
        "away",
        "before",
        "when",
        "how",
        "why",
        "what",
        "where",
        "who",
        "if",
        "every",
        "each",
        "all",
        "more",
        "less",
        "first",
        "now",
        "here",
        "there",
        "two",
        "three",
    }
)
_PREPOSITIONS: frozenset[str] = frozenset(
    {
        "in",
        "on",
        "at",
        "of",
        "for",
        "with",
        "without",
        "about",
        "from",
        "by",
        "to",
        "into",
        "onto",
        "through",
        "across",
        "between",
        "among",
        "under",
        "over",
        "behind",
        "beside",
        "near",
        "toward",
        "towards",
        "within",
        "during",
        "around",
        "against",
        "beyond",
        "above",
        "below",
    }
)
_CLAUSE_STARTERS: frozenset[str] = frozenset(
    {
        "who",
        "whom",
        "whose",
        "that",
        "which",
        "when",
        "where",
        "while",
        "if",
        "because",
        "before",
        "after",
        "until",
        "since",
        "though",
        "although",
        "unless",
        "whether",
        "why",
        "how",
        "what",
        "but",
        "so",
        "yet",
    }
)
_DETERMINERS_AND_MODIFIERS: frozenset[str] = (
    frozenset(
        {
            "a",
            "an",
            "the",
            "this",
            "that",
            "these",
            "those",
            "my",
            "your",
            "our",
            "their",
            "his",
            "her",
            "its",
            "every",
            "each",
            "some",
            "any",
            "no",
            "all",
            "both",
            "few",
            "many",
            "more",
            "most",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "and",
            "or",
            "very",
            "new",
            "old",
            "good",
            "great",
            "best",
            "small",
            "large",
            "big",
            "clear",
            "real",
            "fresh",
            "bold",
            "warm",
            "soft",
            "bright",
            "clean",
            "quiet",
            "simple",
            "plain",
            "quick",
            "daily",
            "weekly",
            "monthly",
            "quarterly",
            "local",
            "nearby",
            "b2b",
            "saas",
            "raw",
            "solid",
            "heavy",
            "light",
            "dark",
            "deep",
            "matte",
            "glossy",
            "natural",
            "organic",
            "modern",
            "vintage",
            "classic",
            "original",
            "unique",
            "limited",
            "special",
            "archival",
            "fine",
            "pure",
            "true",
            "full",
            "half",
            "wide",
            "tall",
            "short",
            "long",
            "round",
            "square",
            "flat",
            "thick",
            "thin",
            "smooth",
            "rough",
            "crisp",
            "rich",
            "pale",
            "vivid",
            "muted",
            "subtle",
            "custom",
            "hand",
            "wheel",
            "kiln",
            "newly",
            "freshly",
            "gently",
            "lightly",
            "finely",
            "deeply",
            "softly",
            "warmly",
            "brightly",
            "boldly",
            "richly",
            "cleanly",
            "carefully",
            "locally",
            "traditionally",
            "individually",
            "personally",
        }
    )
    | _PREPOSITIONS
)
_NON_VERB_ED: frozenset[str] = frozenset(
    {
        "red",
        "bed",
        "fed",
        "led",
        "wed",
        "shed",
        "sled",
        "seed",
        "need",
        "feed",
        "weed",
        "speed",
        "breed",
        "deed",
        "creed",
        "bleed",
        "steed",
        "bread",
        "head",
        "dead",
        "thread",
        "spread",
        "stead",
        "dread",
        "hundred",
        "sacred",
        "wicked",
        "naked",
        "rugged",
        "crooked",
        "jagged",
        "ragged",
        "beloved",
    }
)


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
    """Count words, keeping contractions as single words and ignoring standalone punctuation."""
    return len(_WORD_RE.findall(unicodedata.normalize("NFKC", text)))


def has_closing_punctuation(text: str) -> bool:
    """Return True when text ends with sentence-closing punctuation (., ! or ?), not an ellipsis."""
    stripped = text.strip()
    if not stripped or stripped.endswith(".."):
        return False
    return bool(_CLOSING_PUNCT_RE.search(stripped))


def _is_verb_contraction(token: str) -> bool:
    if token in _PRONOUN_S_CONTRACTIONS:
        return True
    return any(
        token.endswith(suffix) and len(token) > len(suffix) for suffix in _VERB_CONTRACTION_SUFFIXES
    )


def _is_plural_subject(token: str) -> bool:
    if token in _PLURAL_SUBJECT_IRREGULAR:
        return True
    return (
        len(token) >= 3
        and token.endswith("s")
        and not token.endswith(("ss", "us", "is", "ous"))
        and token not in _DETERMINERS_AND_MODIFIERS
        and token not in _PLURAL_SUBJECT_EXCLUDED
    )


def has_verb(text: str) -> bool:
    """Return True when text contains a finite English verb."""
    normalized = unicodedata.normalize("NFKC", text).replace("\u2019", "'")
    tokens = [tok.casefold() for tok in _TOKEN_RE.findall(normalized)]
    in_prep = False
    for idx, tok in enumerate(tokens):
        prev = tokens[idx - 1] if idx > 0 else ""
        prev2 = tokens[idx - 2] if idx > 1 else ""
        nxt = tokens[idx + 1] if idx + 1 < len(tokens) else ""

        if tok in _CLAUSE_STARTERS:
            in_prep = False

        if tok in _ALWAYS_FINITE_AUX or _is_verb_contraction(tok):
            return True
        if tok in _BASE_AUX and prev != "to":
            return True

        # Skip hyphenated modifiers ("hand-painted", "wheel-thrown") and infinitives ("to fix").
        if "-" not in tok and prev != "to":
            if tok in _STRICT_VERBS:
                return True
            if tok in _CONTEXT_VERBS_ALL:
                if prev in _SUBJECT_PRONOUNS_AND_ADVERBS:
                    return True
                if (
                    idx == 0
                    and tok in _CONTEXT_VERBS_BASE
                    and (nxt in _IMPERATIVE_NEXT or (len(nxt) > 4 and nxt.endswith("ing")))
                ):
                    return True
                if tok in _VERB_LEANING_BASE and not in_prep and _is_plural_subject(prev):
                    return True
                if (
                    tok in _VERB_LEANING_3S
                    and not in_prep
                    and prev not in _DETERMINERS_AND_MODIFIERS
                ):
                    return True
                if (
                    tok in _NOUN_LEANING_3S
                    and not in_prep
                    and prev2 in _SINGULAR_SUBJECT_DETS
                    and prev not in _DETERMINERS_AND_MODIFIERS
                    and not prev.endswith("s")
                    and nxt
                    and nxt not in _PREPOSITIONS
                ):
                    return True
            if (
                idx > 0
                and len(tok) >= 4
                and tok.endswith("ed")
                and tok not in _NON_VERB_ED
                and (
                    prev in _SUBJECT_PRONOUNS_AND_ADVERBS
                    or (not in_prep and prev not in _DETERMINERS_AND_MODIFIERS)
                )
            ):
                return True

        if tok in _PREPOSITIONS:
            in_prep = True

    return False


def is_full_sentence(text: str) -> bool:
    """Return True when text is a complete sentence (4+ words, closing punctuation, and a verb)."""
    cleaned = " ".join((text or "").split()).strip()
    if not cleaned or is_hashtag_line(cleaned):
        return False
    return (
        word_count(cleaned) >= MIN_OPENING_WORDS
        and has_closing_punctuation(cleaned)
        and has_verb(cleaned)
    )


def _clean_hook_lines(raw_hook: str) -> list[str]:
    raw = (raw_hook or "").replace("\u2014", ", ").replace("\u2013", "-").replace("\r\n", "\n")
    return [" ".join(line.split()) for line in raw.split("\n") if line.strip()]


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

    # Case 1: raw hook itself had multiple lines and line 1 is a fragment.
    if len(hook_lines) >= 2 and not is_full_sentence(hook_lines[0]):
        rest_lines = hook_lines[1:]
        first_rest = split_line_sentences(rest_lines[0])
        candidate = " ".join(rest_lines).strip()
        if first_rest and is_full_sentence(first_rest[0]) and len(candidate) <= max_hook_len:
            return candidate, caption, False
        return flat_hook, caption, True

    # Case 2: single-line hook with two or more sentences where sentence 1 is a fragment.
    hook_sents = split_line_sentences(flat_hook)
    if len(hook_sents) >= 2 and not is_full_sentence(hook_sents[0]):
        candidate = " ".join(hook_sents[1:]).strip()
        if is_full_sentence(hook_sents[1]) and len(candidate) <= max_hook_len:
            return candidate, caption, False
        return flat_hook, caption, True

    # Case 3: opening is already a complete sentence.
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


def _draft_prose_norms(hook: str, caption: str) -> list[str]:
    norms: list[str] = []
    for sent in split_line_sentences(hook):
        if not is_hashtag_line(sent):
            key = normalize_sentence(sent)
            if key:
                norms.append(key)
    for para in split_text_blocks(caption):
        for line in para:
            for sent in line:
                if not is_hashtag_line(sent):
                    key = normalize_sentence(sent)
                    if key:
                        norms.append(key)
    return norms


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
    for sent in split_line_sentences(hook):
        if not is_hashtag_line(sent) and normalize_sentence(sent) in earlier:
            return sent
    for para in split_text_blocks(caption):
        for line in para:
            for sent in line:
                if not is_hashtag_line(sent) and normalize_sentence(sent) in earlier:
                    return sent
    return ""
