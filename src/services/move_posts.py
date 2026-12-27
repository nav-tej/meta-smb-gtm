"""The post a suggested move opens with, written from the seller's saved facts only.

A move's title and `action` are advice to the seller ("Post your original photo with 2-3 sentences
about your process"). Until Dec 26 Create put them in the caption box, so a seller who pressed
"Make this post" and copied it would have published our instructions. Every move that ends in a
post now carries `post`: words a buyer can read, with no model call. The advice stays beside the
draft as what to add.

Rules for these words:
- Only what the seller saved: the item's title, description and own price, their About story and
  a result from their pages. Nothing here says the item is new, in stock, popular or on sale.
- A post stands on its own. A move that needs something only the seller knows (a client story, an
  excerpt) opens on what we do have, and the advice says what to add.
- A title can be plural ("Stained glass panels"), so our words after it never say "it".
"""

from __future__ import annotations

import re
from typing import Literal, NamedTuple
from urllib.parse import urlsplit

SellerKind = Literal["products", "both", "books", "services"]

# Work on the seller's own pages, not something to post: no draft and no "Make this post".
TASK_MOVES = frozenset({"move-catalog-refresh", "move-services-page"})

HOOK_LIMIT = 180  # Create's opening line field
_BODY_LIMIT = 300
_TITLE_LIMIT = 80  # with our words after it, still inside the custom post's 120 character headline
_SENTENCE_END = re.compile(r"[.!?][\"'”’)]*(?=\s|$)")
_TITLE_BREAKS = (" | ", " – ", " — ", " - ", ", ", ": ")

_DEFAULT_BODY: dict[SellerKind, str] = {
    "products": "Ask me anything, in a comment or a message.",
    "both": "Ask me anything, in a comment or a message.",
    "books": "A book I wrote, shared with readers.",
    "services": "Message me and tell me what you need. I'll tell you how it works.",
}


class MoveFacts(NamedTuple):
    """What the seller saved about the item a move is about. Empty means we don't know."""

    title: str = ""
    description: str = ""
    price: str = ""
    prices_start_at: str = ""
    story: str = ""
    result: str = ""
    video_title: str = ""
    link: str = ""


def item_page(url: str | None) -> str:
    """An item's page when it is a plain web address, else ""."""
    clean = (url or "").strip()
    try:
        parts = urlsplit(clean)
    except ValueError:
        return ""
    plain = parts.scheme.lower() in {"http", "https"} and parts.hostname and "@" not in parts.netloc
    return clean if plain and not re.search(r"\s", clean) else ""


def _sentences(text: str, limit: int, *, shortest: int = 40) -> str:
    """Whole sentences of `text` in fewer than `limit` characters, or "" when none fits.

    A first "sentence" under `shortest` characters is more often an abbreviation ("St.", "No.").
    """
    clean = " ".join(text.split())
    if len(clean) < limit:
        return clean
    ends = [m.end() for m in _SENTENCE_END.finditer(clean[: max(limit, 0)]) if m.end() >= shortest]
    return clean[: ends[-1]] if ends else ""


def whole_sentences(text: str, limit: int) -> str:
    """`text` in fewer than `limit` characters, ending at a sentence, else at a word.

    A saved description is cut at 300 characters, often in the middle of a word, so a text that
    exactly fills the limit is treated as cut.
    """
    head = " ".join(text.split())[:limit]
    if not head:
        return ""
    return _sentences(text, limit) or head.rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def _short_title(title: str) -> str:
    """A listing title a person would say: marketplace titles run to 140 characters of keywords."""
    clean = " ".join(title.split())
    if len(clean) > _TITLE_LIMIT:
        cuts = [clean.find(mark) for mark in _TITLE_BREAKS]
        first = min((cut for cut in cuts if 8 <= cut <= _TITLE_LIMIT), default=0)
        clean = clean[:first] if first else whole_sentences(clean, _TITLE_LIMIT)
    return clean.rstrip(" .")


def _line(text: str) -> str:
    """One opening line. A title that ends in "?" or "!" keeps its own mark."""
    return re.sub(r"([?!…])\.$", r"\1", text)[:HOOK_LIMIT]


def _lead(title: str, words: str) -> str:
    """The title first, so any title reads well: "Wheel throwing class: want to know more?"."""
    if ":" in title or title[-1] in "?!…":
        return f"{title}{'' if title[-1] in '?!…' else '.'} {words[0].upper()}{words[1:]}"
    return f"{title}: {words}"


def _shop_post(move_id: str, title: str, facts: MoveFacts, about: str, *, both: bool) -> list[str]:
    price = f"Price: {facts.price}." if facts.price else ""
    default = _DEFAULT_BODY["both" if both else "products"]
    if move_id == "move-price-positioning":
        if facts.price:
            return [f"{title}, {facts.price}", about or default]
        start = (
            f"Prices in my shop start at {facts.prices_start_at}." if facts.prices_start_at else ""
        )
        return [_lead(title, "a closer look."), about or default, start]
    if move_id == "move-similar-audience":
        ask = "If someone came to mind, send this their way."
        return [_lead(title, "know someone who would love this?"), about, price, ask]
    if move_id == "move-commission-invite":
        if both:
            ask = "Message me about a booking or a custom order, and tell me what you have in mind."
            return [_lead(title, "want to know more?"), about, ask]
        ask = "Message me with what you have in mind and we can talk it through."
        return [_lead(title, "want something like this, made for you?"), about, ask]
    if facts.story:
        # An About page tells who they are, not how this item came about.
        return [_lead(title, "who's behind the work."), whole_sentences(facts.story, _BODY_LIMIT)]
    return [_lead(title, "a closer look."), about or default]


def _book_post(move_id: str, title: str, facts: MoveFacts, about: str) -> list[str]:
    if move_id == "move-price-positioning":
        return [f"A look inside {title}.", about or _DEFAULT_BODY["books"]]
    if move_id == "move-similar-audience":
        return [
            f"Have you read {title}?",
            "If you finished it, would you leave an honest review?",
            "A line or two in your own words helps other readers decide.",
        ]
    if move_id == "move-commission-invite":
        return [
            f"A question for readers of {title}.",
            "What stayed with you after the last page? Reply and tell me.",
        ]
    if facts.story:
        return [f"Meet the author of {title}.", whole_sentences(facts.story, _BODY_LIMIT)]
    return [f"Meet {title}.", about or _DEFAULT_BODY["books"]]


def _service_post(move_id: str, title: str, facts: MoveFacts, about: str) -> list[str]:
    default = _DEFAULT_BODY["services"]
    if move_id == "move-services-offer":
        price = f"Price: {facts.price}." if facts.price else ""
        return [
            _lead(title, "what you get." if about else "is this for you?"),
            about or default,
            price,
        ]
    if move_id == "move-services-result":
        ask = "If you're working on something similar, send me a message."
        if facts.result:
            return [facts.result, "That's one result from my work.", ask]
        return [_lead(title, "a closer look."), about or default, ask if about else ""]
    if move_id == "move-services-process":
        ask = "Tell me what you're working on and I'll explain the first step."
        return [_lead(title, "how it works."), about, ask]
    return [
        _lead(title, "any questions?"),
        "Ask me here or send me a message. Tell me what you're working on and I'll answer.",
    ]


def _x_line(hook: str, body: list[str], link: str) -> str:
    """The last line that fits whole: X counts 280 characters, closing line and link included."""
    room = 280 - len(hook) - max(len(link), 40) - 58
    fits = (_sentences(line, room, shortest=25) for line in reversed(body))
    return next((line for line in fits if line), "Ask me anything.")


def move_post(
    move_id: str, facts: MoveFacts, *, kind: SellerKind, channel: str
) -> dict[str, str] | None:
    """{hook, caption, cta} for a move, or None for a task and while no item is chosen.

    `cta` is empty when Create's own closing line for the channel fits ("See it through my
    profile link"). With no item, Create opens its starter words for the business instead.
    """
    if move_id in TASK_MOVES:
        return None
    in_profile = channel in {"instagram", "tiktok"}
    if facts.video_title:
        return {
            "hook": _line(" ".join(facts.video_title.split())),
            "caption": "I made a video about this. Have a look and tell me what you think.",
            "cta": "Watch it through my profile link." if in_profile else "Watch the video",
        }
    title = _short_title(facts.title)
    if not title:
        return None
    about = whole_sentences(facts.description, _BODY_LIMIT)
    if about.lower().rstrip(" .") in {facts.title.lower().rstrip(" ."), title.lower()}:
        about = ""  # a page whose description only repeats its title says nothing more
    if kind == "books":
        lines = _book_post(move_id, title, facts, about)
    elif kind == "services":
        lines = _service_post(move_id, title, facts, about)
    else:
        lines = _shop_post(move_id, title, facts, about, both=kind == "both")
    hook = _line(lines[0])
    body = [line for line in lines[1:] if line]
    caption = _x_line(hook, body, facts.link) if channel == "x" else " ".join(body)
    return {"hook": hook, "caption": caption, "cta": ""}
