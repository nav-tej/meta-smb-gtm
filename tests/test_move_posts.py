# ruff: noqa: E501
"""A suggested move opens as a post a buyer can read, never as our advice to the seller.

Until Dec 26 "Make this post" put the move's title and action in Create's caption box ("Post your
original photo with 2-3 sentences about your process"), so a seller who pressed it and copied the
text would have published our instructions.
"""

from __future__ import annotations

import re

import pytest

from src.models.seller import SellerMemoryEntry, SellerPreferences
from src.services.move_posts import (
    HOOK_LIMIT,
    TASK_MOVES,
    MoveFacts,
    item_page,
    move_post,
    whole_sentences,
)
from src.services.seller_memory import rank_seller_recommendations

DESCRIPTION = (
    "A 12 x 16 inch archival print of the harbor at first light, on cotton rag paper. "
    "Ships flat with a certificate signed by the artist."
)
STORY = (
    "Elena Marsh paints the northern coast from a small studio above the harbor. "
    "She has worked in oil and gouache for twenty years."
)
SHOP_MOVES = (
    "move-price-positioning",
    "move-similar-audience",
    "move-commission-invite",
    "move-inspiration-story",
)
SERVICE_MOVES = (
    "move-services-offer",
    "move-services-result",
    "move-services-process",
    "move-services-invite",
)
CASES = [
    *((move, kind) for kind in ("products", "both", "books") for move in SHOP_MOVES),
    *((move, "services") for move in SERVICE_MOVES),
]
CHANNELS = ("instagram", "facebook", "x", "linkedin", "tiktok", "pinterest", "email")

# Our voice talking to the seller, not the seller talking to buyers.
ADVICE = re.compile(
    r"\b(post (your|a|an|one)|share (your|a|an|one|how) |tell (them|people|readers|buyers)|"
    r"invite (readers|buyers|people)|write|2[-–]3 sentences|your (photo|process|shop|website|page|"
    r"clients?|buyers?|readers?|business))\b",
    re.IGNORECASE,
)
# Claims nobody made. "price"/"prices start at" are the seller's own numbers.
INVENTED = re.compile(
    r"\b(new|now open|available now|in stock|limited|last chance|popular|best[- ]sell\w*|"
    r"on sale|discount|hurry|loved by|award|guarantee\w*|free shipping|sold out)\b",
    re.IGNORECASE,
)


def _entry(entry_id: str, key: str, value: str, **extra: object) -> SellerMemoryEntry:
    return SellerMemoryEntry(
        id=entry_id,
        key=key,
        label="Item",
        value=value,
        status=extra.pop("status", "accepted"),  # type: ignore[arg-type]
        source=extra.pop("source", "shop_scan"),  # type: ignore[arg-type]
        **extra,  # type: ignore[arg-type]
    )


def _item(number: int, title: str, price: str | None = None, **extra: object) -> SellerMemoryEntry:
    key = extra.pop("key", "offer.item")
    description = extra.pop("description", "")
    return _entry(
        f"i{number}",
        f"{key}.{number}",
        title,
        title=title,
        price=price,
        data={"description": description} if description else {},
        **extra,
    )


def _moves(entries: list[SellerMemoryEntry], **kwargs: object) -> dict[str, dict]:
    result = rank_seller_recommendations(
        preferences=SellerPreferences(memory_entries=entries, competitor_entries=[]),
        **kwargs,  # type: ignore[arg-type]
    )
    return {move["id"]: move for move in result["recommendations"]}


# ---------------------------------------------------------------------------
# The words themselves
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("channel", CHANNELS)
@pytest.mark.parametrize(("move", "kind"), CASES)
@pytest.mark.parametrize(
    "facts",
    [
        MoveFacts(title="Misty Harbor Archival Print"),
        MoveFacts(
            title="Stained glass panels",
            description=DESCRIPTION,
            price="$48",
            story=STORY,
            result="Cut time to first value from 9 days to 2",
            link="https://shop.example/panels",
        ),
    ],
    ids=["title-only", "everything"],
)
def test_every_move_reads_as_the_sellers_own_post(
    move: str, kind: str, channel: str, facts: MoveFacts
) -> None:
    post = move_post(move, facts, kind=kind, channel=channel)  # type: ignore[arg-type]
    assert post is not None
    words = " ".join((post["hook"], post["caption"], post["cta"]))
    assert post["hook"].strip() and post["caption"].strip()
    assert len(post["hook"]) <= HOOK_LIMIT
    for bad in ("—", "Muse", "[", "]", "  "):
        assert bad not in words, (bad, words)
    assert not ADVICE.search(words), words
    assert not INVENTED.search(words), words
    if kind in {"products", "both"}:
        # An item's title can be plural ("Stained glass panels"), so our words never say "it".
        ours = words.replace("talk it through", "")
        for known in (facts.title, facts.description, facts.story):
            ours = ours.replace(known, "") if known else ours
        assert not re.search(r"\b(it|its|it's)\b", ours, re.IGNORECASE), words


def test_a_task_or_an_unchosen_item_has_no_post() -> None:
    for move in TASK_MOVES:
        assert move_post(move, MoveFacts(title="Mug"), kind="products", channel="instagram") is None
    assert (
        move_post("move-price-positioning", MoveFacts(), kind="products", channel="instagram")
        is None
    )


@pytest.mark.parametrize(("move", "kind"), CASES)
def test_a_post_for_x_fits_in_280_characters(move: str, kind: str) -> None:
    facts = MoveFacts(
        title="Misty Harbor Archival Print",
        description=DESCRIPTION * 3,
        price="$48",
        story=STORY * 4,
        result="Cut time to first value from 9 days to 2",
        link="https://shop.example/products/misty-harbor-archival-print",
    )
    post = move_post(move, facts, kind=kind, channel="x")  # type: ignore[arg-type]
    assert post is not None
    # Create adds a closing line of up to 58 characters and the link on their own lines.
    assert len(post["hook"]) + len(post["caption"]) + 58 + len(facts.link) <= 280, post


def test_a_post_uses_only_what_the_seller_saved() -> None:
    bare = move_post(
        "move-inspiration-story", MoveFacts(title="Mug"), kind="products", channel="instagram"
    )
    assert bare == {
        "hook": "Mug: a closer look.",
        "caption": "Ask me anything, in a comment or a message.",
        "cta": "",
    }
    told = move_post(
        "move-inspiration-story",
        MoveFacts(title="Mug", story=STORY),
        kind="products",
        channel="instagram",
    )
    # An About page tells who they are, not how this item came about.
    assert told is not None
    assert told["hook"] == "Mug: who's behind the work."
    assert told["caption"] == STORY
    video = move_post(
        "move-share-video",
        MoveFacts(title="Mug", video_title="Throwing a mug in 60 seconds"),
        kind="products",
        channel="instagram",
    )
    assert video is not None
    assert video["hook"] == "Throwing a mug in 60 seconds"
    assert video["cta"] == "Watch it through my profile link."


def test_long_or_cut_descriptions_end_at_a_sentence() -> None:
    assert whole_sentences("One line.", 300) == "One line."
    assert whole_sentences("", 300) == ""
    cut = whole_sentences(DESCRIPTION * 4, 300)
    assert len(cut) <= 300 and cut.endswith(".")
    no_end = whole_sentences("word " * 100, 60)
    assert len(no_end) <= 61 and no_end.endswith("word…")
    # "St." and "No." end no sentence.
    assert whole_sentences("St. Ives harbor at dusk " + "with small boats " * 20, 80).endswith("…")


def test_a_marketplace_title_is_shortened_where_a_person_would_stop() -> None:
    title = "Handmade Stoneware Mug - Speckled Glaze Pottery Coffee Cup, 12 oz, Dishwasher Safe, Gift for Her, Rustic Kitchen Decor"
    post = move_post(
        "move-price-positioning",
        MoveFacts(title=title, price="$32"),
        kind="products",
        channel="instagram",
    )
    assert post is not None
    assert post["hook"] == "Handmade Stoneware Mug, $32"


@pytest.mark.parametrize(
    ("url", "want"),
    [
        ("https://shop.example/p/1", "https://shop.example/p/1"),
        (" http://shop.example/p ", "http://shop.example/p"),
        ("javascript:alert(1)", ""),
        ("https://user:pass@shop.example/p", ""),
        ("https://shop.example/a b", ""),
        ("shop.example/p", ""),
        ("", ""),
        (None, ""),
    ],
)
def test_only_a_plain_web_page_becomes_the_link(url: str | None, want: str) -> None:
    assert item_page(url) == want


# ---------------------------------------------------------------------------
# What each kind of seller is suggested
# ---------------------------------------------------------------------------

ART = [
    _item(
        1,
        "Misty Harbor Archival Print",
        "$48",
        description=DESCRIPTION,
        url="https://shop.example/p/1",
    ),
    _item(2, "Tide Pool Card Set", "$24"),
]
SELLERS = {
    "art": (ART, {"business_name": "Cedar Ridge Prints", "business_type": "products"}),
    "both": (
        [_item(1, "Wheel throwing class", "$65")],
        {"business_name": "Kiln Row", "business_type": "both"},
    ),
    "services": (
        [_item(1, "GTM audit", "$1,500", key="services")],
        {"business_name": "Northline", "business_type": "services"},
    ),
    "author": (
        [_item(1, "The Salt Road", key="books")],
        {"business_name": "Ada Quill", "business_type": "products", "creator_kind": "books"},
    ),
}


@pytest.mark.parametrize("who", SELLERS)
def test_the_advice_stays_beside_the_post(who: str) -> None:
    entries, kwargs = SELLERS[who]
    moves = _moves(entries, **kwargs)
    posts = [move for move in moves.values() if move["makes_post"]]
    assert posts
    for move in posts:
        words = f"{move['post']['hook']} {move['post']['caption']}"
        assert move["title"] not in words
        assert move["action"] not in words
        assert not ADVICE.search(words), words
    tasks = [move for move in moves.values() if not move["makes_post"]]
    assert {move["id"] for move in tasks} <= TASK_MOVES
    assert all(move["post"] is None for move in tasks)


def test_the_sample_shop_keeps_its_own_moves() -> None:
    moves = _moves([], business_name="Art of Sarabjit Singh", business_type=None)
    assert moves
    assert all("post" not in move and "makes_post" not in move for move in moves.values())


def test_a_price_is_called_the_lowest_only_when_it_is() -> None:
    kwargs = SELLERS["art"][1]
    price_range = _entry("r", "price_range", "Listed prices start at $24 (range $24–$480)")

    def price_move(*entries: SellerMemoryEntry) -> dict:
        return _moves(list(entries), **kwargs)["move-price-positioning"]

    # The $48 print is not the cheapest: name it with its own price.
    priced = price_move(*ART, price_range)
    assert priced["title"] == "Lead with Misty Harbor Archival Print at $48"
    assert priced["post"]["hook"] == "Misty Harbor Archival Print, $48"
    # The range starts at $24, so $24 is the lowest.
    ranged = price_move(_item(1, "Misty Harbor Archival Print"), price_range)
    assert ranged["title"] == "Lead with your lowest price ($24)"
    assert "Prices in my shop start at $24." in ranged["post"]["caption"]
    # One price they typed says nothing about the others.
    typed = price_move(_entry("r", "price_range", "Around $40"))
    assert typed["title"] == "Lead with a clear price ($40)"
    # No price at all: the move asks for one and names none.
    unknown = price_move(_item(1, "Mug"))
    assert "$" not in unknown["title"]


def test_the_item_page_is_the_link_not_the_home_page() -> None:
    move = _moves(ART, **SELLERS["art"][1])["move-price-positioning"]
    assert move["editor_defaults"]["destination_url"] == "https://shop.example/p/1"
