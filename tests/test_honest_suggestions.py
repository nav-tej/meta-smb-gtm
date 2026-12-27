# ruff: noqa: E501
"""Suggestions say only what the seller's pages or answers show (Dec 27).

Walking the whole flow as four creators turned up advice that was not true: a consultant whose
site links LinkedIn was told to post on Instagram, a typed product was ignored, "Your business"
was used as a shop's name in public words, "against watched shops" with none watched, and a
YouTube suggestion for something we can't do.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from src.models.seller import CompetitorEntry, SellerMemoryEntry, SellerPreferences
from src.services.seller_memory import (
    _NAME_STAND_INS,
    _own_channels,
    rank_seller_recommendations,
)
from src.services.seller_profile import build_profile_recommendations, make_user_answer_entry

STATIC = Path(__file__).parents[1] / "src/api/static"


def _entry(entry_id: str, key: str, value: str, **extra: Any) -> SellerMemoryEntry:
    extra.setdefault("status", "accepted")
    extra.setdefault("source", "shop_scan")
    return SellerMemoryEntry(id=entry_id, key=key, label="Item", value=value, **extra)


def _item(title: str, price: str | None = None, key: str = "offer.item", **extra: Any) -> Any:
    return _entry(f"i-{title}", f"{key}.1", title, title=title, price=price, **extra)


def _channel(name: str, value: str = "", **extra: Any) -> SellerMemoryEntry:
    return _entry(f"c-{name}", f"channels.{name}", value or name.title(), **extra)


def _moves(entries: list[Any], channels: list[str] | None = None, **kwargs: Any) -> list[dict]:
    prefs = SellerPreferences(memory_entries=entries, competitor_entries=[])
    if channels is not None:
        prefs.access.channels = channels
    return rank_seller_recommendations(preferences=prefs, **kwargs)["recommendations"]


def _said(moves: list[dict]) -> str:
    return "\n".join(
        str(part)
        for move in moves
        for part in (
            move["title"],
            move["action"],
            move["why_this_fits"],
            *(move["post"] or {}).values(),
        )
    )


NORTHLINE = {"business_name": "Northline", "business_type": "services"}
KILN_ROW = {"business_name": "Kiln Row", "business_type": "products"}
ADA = {"business_name": "Ada Quill", "business_type": "products", "creator_kind": "books"}
AUDIT = _item("GTM audit", "$1,500", key="services")


# ---------------------------------------------------------------------------
# Where the seller posts
# ---------------------------------------------------------------------------


def test_a_channel_found_on_their_site_is_where_we_suggest_posting() -> None:
    moves = _moves([AUDIT, _channel("linkedin", "LinkedIn · northline")], **NORTHLINE)
    posts = [move for move in moves if move["makes_post"]]
    assert posts and {move["channel"] for move in posts} == {"linkedin"}
    assert "Instagram" not in _said(moves)
    assert "Uses Northline's LinkedIn channel." in _said(posts)


@pytest.mark.parametrize("status", ["proposed", "dismissed"])
def test_a_channel_they_did_not_confirm_is_never_named(status: str) -> None:
    said = _said(_moves([AUDIT, _channel("linkedin", status=status)], **NORTHLINE))
    assert "LinkedIn" not in said
    # We don't know where they post, so no channel is named at all.
    assert "Instagram" not in said
    assert "Based on Northline's saved setup, not new research." in said


def test_a_saved_channel_wins_over_one_we_found() -> None:
    entries = [_item("Mug", "$30"), _channel("instagram")]
    assert _own_channels(["pinterest"], entries) == ["pinterest"]
    # Etsy takes no post, so the one we found is used, and Etsy stays theirs.
    assert _own_channels(["etsy"], entries)[:2] == ["etsy", "instagram"]
    posts = [m for m in _moves(entries, ["etsy"], **KILN_ROW) if m["makes_post"]]
    assert {move["channel"] for move in posts} == {"instagram"}


@pytest.mark.parametrize("channels", [["etsy"], ["website"]])
def test_a_seller_with_nowhere_to_post_yet_is_not_given_a_channel(channels: list[str]) -> None:
    said = _said(_moves([_item("Mug", "$30")], channels, **KILN_ROW))
    for name in ("Instagram", "Facebook", "LinkedIn"):
        assert name not in said
    # "One Etsy post" makes no sense: a listing is not a post.
    assert not re.search(r"\b(Etsy|Website) (post|note)\b", said)


def test_a_newsletter_is_spoken_of_as_one() -> None:
    moves = _moves([_item("The Salt Road", key="books")], ["newsletter", "website"], **ADA)
    said = _said(moves)
    assert "in your newsletter" in said
    assert "on Newsletter" not in said and "on Email" not in said
    # The sample shop's own words are not touched.
    sample = rank_seller_recommendations(
        preferences=SellerPreferences(), business_name="Art of Sarabjit Singh", business_type=None
    )["recommendations"]
    assert "Clarify your entry price tier against watched shops" in {m["title"] for m in sample}


# ---------------------------------------------------------------------------
# What they sell and what they are called
# ---------------------------------------------------------------------------


def _focus(value: str, typed: str) -> SellerMemoryEntry:
    return make_user_answer_entry(key="offer.focus", value=value, typed=typed)


def test_the_product_they_typed_is_the_one_we_suggest() -> None:
    typed = "hand-thrown stoneware mugs, bowls"
    moves = _moves([_focus(f"Prints, {typed}", typed)], **KILN_ROW)
    posts = [move for move in moves if move["makes_post"]]
    assert all(move["post"]["hook"].startswith("Hand-thrown stoneware mugs") for move in posts)
    assert "Kiln Row's best seller" not in _said(moves)


@pytest.mark.parametrize(
    ("value", "typed"),
    [
        ("Prints, Originals", ""),  # chips name a kind of thing
        ("Prints, I paint pet portraits", "I paint pet portraits"),  # a sentence, not a name
        ("Prints", "stoneware mugs"),  # they edited the card since
        ("Prints, ab", "ab"),
    ],
)
def test_only_a_name_they_typed_becomes_the_product(value: str, typed: str) -> None:
    moves = _moves([_focus(value, typed)], **KILN_ROW)
    # No item yet: Create opens its own starter words, never a post about a chip.
    assert all(move["post"] is None for move in moves)


@pytest.mark.parametrize("name", ["Your business", "your shop", "My shop", ""])
def test_a_name_we_filled_in_is_never_said_in_public(name: str) -> None:
    moves = _moves([_item("Mug", "$30")], business_name=name, business_type="products")
    posts = " ".join(" ".join(move["post"].values()) for move in moves if move["makes_post"])
    said = _said(moves)
    assert "your business's" not in said.lower() and "your shop's" not in said.lower()
    assert "My shop" not in said
    assert "Your business" not in posts and "your shop" not in posts.lower()


def test_nothing_is_compared_with_shops_they_do_not_watch() -> None:
    for kwargs in (KILN_ROW, NORTHLINE, ADA):
        assert "watched" not in _said(_moves([_item("Mug", "$30")], **kwargs))


def _page_function(path: str, name: str) -> str:
    source = (STATIC / path).read_text(encoding="utf-8")
    start = re.search(rf"^  const {name} = ", source, re.M)
    assert start, (path, name)
    end = source.index("\n  };\n", start.start()) + len("\n  };\n")
    return source[start.start() : end]


def _node(script: str) -> Any:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    proc = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@pytest.mark.parametrize("page", ["today.js", "creator.js", "first-ad.js"])
def test_the_pages_know_the_same_stand_in_names(page: str) -> None:
    names = [*sorted(_NAME_STAND_INS), "Your Business", " my shop ", "Kiln Row", "Your Shop Co"]
    got = _node(
        _page_function(page, "realName")
        + f"process.stdout.write(JSON.stringify({json.dumps(names)}.map(realName)));"
    )
    want = ["" if n.strip().lower() in _NAME_STAND_INS else n.strip() for n in names]
    assert got == want


def test_create_starts_on_the_channel_the_suggestions_name() -> None:
    source = (STATIC / "today.js").read_text(encoding="utf-8")
    names = re.search(r"^  const names = \{.*?\n?.*?\};$", source, re.M | re.S)
    channels = re.search(r"^  const postChannels = .*?;$", source, re.M | re.S)
    block = re.search(
        r"ownSavedChannels = postChannels\(Array\.isArray.*?\n        \}\n", source, re.S
    )
    assert names and channels and block
    cases = [
        ([], [("linkedin", "accepted")]),
        ([], [("linkedin", "proposed"), ("facebook", "accepted")]),
        (["etsy"], [("instagram", "accepted")]),
        (["pinterest"], [("instagram", "accepted")]),
        (["newsletter"], []),
        ([], [("substack", "accepted")]),
        (["website"], []),
    ]
    got = _node(
        f"{names.group(0)}\n{channels.group(0)}\n"
        "const run = (savedAccess, activeEntries) => { let ownSavedChannels = [];\n"
        f"{block.group(0)}\nreturn ownSavedChannels[0] || ''; }};\n"
        f"const cases = {json.dumps(cases)};\n"
        "process.stdout.write(JSON.stringify(cases.map(([saved, found]) => run(saved, "
        "found.map(([name, status]) => ({ key: `channels.${name}`, status }))))));"
    )
    want = []
    for saved, found in cases:
        entries = [_item("Mug", "$30"), *(_channel(name, status=status) for name, status in found)]
        posts = [m for m in _moves(entries, saved, **KILN_ROW) if m["makes_post"]]
        named = "Kiln Row's" in posts[0]["why_this_fits"] and posts[0]["channel"] not in {
            "etsy",
            "website",
        }
        want.append(posts[0]["channel"] if named else "")
    assert got == want == ["linkedin", "facebook", "instagram", "pinterest", "email", "email", ""]


# ---------------------------------------------------------------------------
# Setup's "things to start with"
# ---------------------------------------------------------------------------

PRICED = _item("Mug", "$30", image="https://shop.example/mug.jpg", url="https://shop.example/mug")
ABOUT = _entry("s", "story.about", "I throw every mug by hand in a small studio.")
WATCHED = CompetitorEntry(id="w", name="Other Kiln", url="https://other.example", selected=True)


def _cards(*entries: Any, **kwargs: Any) -> list[dict]:
    kwargs.setdefault("creator_kind", "art")
    return build_profile_recommendations(list(entries), **kwargs)


def test_the_first_post_card_promises_only_what_we_found() -> None:
    first = _cards(PRICED)[0]
    assert first["detail"] == (
        "We found a photo, a price ($30) and a link for it on your pages. You pick the photo in Create."
    )
    typed = _cards(_item("Mug", "$30", source="user_input"))[0]
    assert typed["detail"] == "We found a price ($30) for it in your profile."
    bare = _cards(_item("Mug"))[0]
    assert "found" not in bare["detail"]


def test_instagram_is_asked_for_once() -> None:
    cards = _cards(PRICED, ABOUT)
    assert cards[1]["title"] == "No Instagram link found on your website"
    assert cards[2]["title"] == "Watch 2 similar sellers"
    assert sum("Instagram" in card["title"] for card in cards) == 1
    # With something else to fix, it is still the thing to add.
    assert [card["title"] for card in _cards(PRICED)][1:] == [
        "No About story found on your pages",
        "Add your Instagram",
    ]


def test_a_page_we_could_not_read_is_never_called_empty() -> None:
    for signals in ({"site_blocked": True}, {"no_link": True}):
        titles = [card["title"] for card in _cards(PRICED, signals=signals)]
        assert "Add your story" in titles
        assert not any("found on your" in title for title in titles)


def test_youtube_asks_for_video_links_the_only_thing_we_read() -> None:
    cards = _cards(PRICED, ABOUT, _channel("instagram"), _channel("youtube"))
    assert cards[-1]["title"] == "Share one of your YouTube videos"
    assert (
        cards[-1]["detail"] == "Paste links to your videos and we suggest a post that shares one."
    )
    assert cards[-1]["action"]["href"] == "/profile#pfContextSection"
    said = json.dumps(
        [
            _cards(PRICED, ABOUT, _channel("youtube"), competitors=watched, videos_saved=saved)
            for watched in ([], [WATCHED])
            for saved in (False, True)
        ]
    )
    assert "recent videos" not in said and "YouTube channel" not in said


def test_the_last_card_is_something_they_have_not_done() -> None:
    base = (PRICED, ABOUT, _channel("instagram"))
    assert _cards(*base)[-1]["title"] == "Watch 2 similar sellers"
    assert _cards(*base, _channel("youtube"), videos_saved=True)[-1]["title"] == (
        "Watch 2 similar sellers"
    )
    assert _cards(*base, competitors=[WATCHED])[-1]["title"] == "Have a YouTube video to share?"
    # Watching, and videos saved: nothing left to add.
    done = _cards(*base, competitors=[WATCHED], videos_saved=True)
    assert all(card["kind"] != "source" for card in done)
