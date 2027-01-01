"""What two sellers can post, and what they see beside it (Dec 28, fixes 3 and 4)."""

from __future__ import annotations

import pytest

from src.services import campaigns
from tests.test_real_drafts import (
    ART_ABOUT,
    ART_CAMPAIGN,
    ART_DESCRIPTION,
    ART_OFFER,
    OTHER_ITEM,
    SVC_CAMPAIGN,
    SVC_DESCRIPTION,
    art_shop,
    consultant,
    entry,
    research,
)


def _ask(post: dict, step: int) -> str:
    return f"[{post['structure_asks'][step]}]"


@pytest.mark.parametrize("seller", [art_shop, consultant])
def test_research_stays_beside_the_draft_even_when_a_step_is_empty(seller) -> None:
    doc = seller()
    saved = research(doc)
    audience = saved["audiences"][0]
    bullet = saved["offer"]["bullets"][0]
    expected = {
        ("audience", audience["what_to_make"], audience["source_url"]),
        ("audience", audience["why_they_buy"], audience["source_url"]),
        ("reading", bullet["text"], bullet["source_url"]),
        *(("buyer_search", s["phrase"], None) for s in saved["buyer_searches"]),
    }
    for i in range(3):
        doc, post, _ = campaigns.create_post(doc, doc["campaigns"][0]["id"], f"request-{i:03}")
        evidence = {(e["kind"], e["text"], e.get("source_url")) for e in post["evidence"]}
        assert expected <= evidence
        words = "\n".join(post["generated"].values())
        assert all(text not in words for _, text, _ in expected)


def test_the_makers_detail_and_about_opening_fit_different_steps_once_each() -> None:
    doc = art_shop()
    doc, scene, _ = campaigns.create_post(doc, ART_CAMPAIGN, "request-001")
    assert scene["line_sources"] == ["ask", "own_words", "ask"]
    assert scene["hook"] == _ask(scene, 0)
    assert scene["caption"] == ART_DESCRIPTION + "\n\n" + _ask(scene, 2)
    assert scene["own_word_ids"] == ["e-offer-item-1:detail"]
    assert {
        "kind": "fact",
        "text": ART_DESCRIPTION,
        "source_url": research(doc)["offer"]["source_url"],
    } in scene["evidence"]

    doc, story, _ = campaigns.create_post(doc, ART_CAMPAIGN, "request-002")
    assert story["hook"] == ART_ABOUT
    assert story["line_sources"] == ["own_words", "ask", "ask"]
    assert story["own_word_ids"] == ["e-story-about:story"]
    assert story["caption"] == _ask(story, 1) + "\n\n" + _ask(story, 2)
    assert {
        "kind": "fact",
        "text": ART_ABOUT,
        "source_url": "https://marigoldthread.test/about",
    } in story["evidence"]

    _, gift, _ = campaigns.create_post(doc, ART_CAMPAIGN, "request-003")
    assert gift["line_sources"] == ["ask", "ask", "ask"]
    assert gift["caption"] == _ask(gift, 1) + "\n\n" + _ask(gift, 2)


def test_service_description_fills_a_service_step_but_never_a_client_result() -> None:
    doc, linkedin, _ = campaigns.create_post(consultant(), SVC_CAMPAIGN, "request-001")
    assert linkedin["line_sources"] == ["ask", "ask", "ask"]
    assert linkedin["caption"] == _ask(linkedin, 1) + "\n\n" + _ask(linkedin, 2)
    doc["campaigns"][0].update(channel="google_business", goal="local")
    _, local, _ = campaigns.create_post(doc, SVC_CAMPAIGN, "request-002")
    assert local["hook"] == SVC_DESCRIPTION
    assert local["caption"] == _ask(local, 1)
    assert local["line_sources"] == ["own_words", "ask"]
    assert local["own_word_ids"] == ["e-services-1:detail"]


def test_a_different_product_in_the_same_shop_uses_only_its_own_title_and_detail() -> None:
    doc = art_shop()
    doc["campaigns"][0].update(channel="pinterest", offer_ref=OTHER_ITEM)
    _, pin, _ = campaigns.create_post(doc, ART_CAMPAIGN, "request-001")
    assert pin["hook"] == OTHER_ITEM
    assert pin["caption"] == "Linen runner with one saffron stripe."
    assert pin["own_word_ids"] == ["e-offer-item-2:title", "e-offer-item-2:detail"]
    facts = {e["text"] for e in pin["evidence"] if e["kind"] == "fact"}
    assert facts == {pin["hook"], pin["caption"]}


@pytest.mark.parametrize(
    "exclude",
    [
        {"status": "pending"},
        {"status": "rejected"},
        {"kind": "interpretation"},
        {"source": "setup_run"},
        {"source": "sample_snapshot"},
        {"source": "feedback_suggestion"},
    ],
)
def test_only_accepted_seller_entries_supply_a_detail_or_about_story(exclude: dict) -> None:
    doc = art_shop()
    for e in doc["preferences"]["memory_entries"]:
        if e["key"] in ("offer.item.1", "story.about"):
            e.update(exclude)
    for i in range(2):
        doc, post, _ = campaigns.create_post(doc, ART_CAMPAIGN, f"request-{i:03}")
        assert post["line_sources"] == ["ask", "ask", "ask"]
        assert not post["own_word_ids"]
        assert not {ART_ABOUT, ART_DESCRIPTION} & {e["text"] for e in post["evidence"]}


@pytest.mark.parametrize(
    "line",
    [
        "She stitches every piece by hand.",
        "I love the way they hang.",
        "Our shop sells his handmade quilts.",
        "See my process at https://marigoldthread.test",
        "I use [insert material] for every quilt.",
    ],
)
def test_unsafe_lines_never_supply_a_detail_or_story(line: str) -> None:
    doc = art_shop()
    doc["preferences"]["memory_entries"] = [
        entry("offer.item.1", ART_OFFER, title=ART_OFFER, data={"description": line}),
        entry("story.about", line),
    ]
    for i in range(2):
        doc, post, _ = campaigns.create_post(doc, ART_CAMPAIGN, f"request-{i:03}")
        assert post["line_sources"] == ["ask", "ask", "ask"]


def _suggestion(step: int, text: str, **overrides) -> dict:
    return {
        "id": f"sug_{step:012x}",
        "audience_id": "aud-decor",
        "offer_ref": ART_OFFER,
        "channel": "instagram",
        "cell_id": "instagram.feed.sales",
        "structure_id": "scene-detail-cta",
        "step": step,
        "text": text,
        **overrides,
    }


def test_a_stale_promise_does_not_steer_the_next_draft_or_keep_credit() -> None:
    doc = art_shop()
    old = "My quilts always last a lifetime."
    safe = "Indigo cotton for a quiet corner."
    doc["post_suggestions"] = [
        _suggestion(0, old, inspired_by=["sim-unused"]),
        _suggestion(0, safe, id="sug_000000000004"),
    ]
    updated, post, _ = campaigns.create_post(doc, ART_CAMPAIGN, "request-001")
    assert post["hook"] == safe and post["suggestion_ids"] == ["sug_000000000004"]
    assert not post["inspired_by_competitor"]
    assert updated["post_suggestions"][0]["text"] == old


def test_inferred_claim_cannot_reenter_the_draft_as_a_seller_detail() -> None:
    doc = art_shop()
    promise = "I ship every order the same day."
    doc["post_suggestions"] = [_suggestion(1, promise)]
    doc["preferences"]["memory_entries"] = [
        entry(
            "offer.item.1",
            ART_OFFER,
            title=ART_OFFER,
            confidence="inferred",
            data={"description": promise},
        )
    ]
    _, post, _ = campaigns.create_post(doc, ART_CAMPAIGN, "request-001")
    assert not post["suggestion_ids"]
    assert promise not in post["caption"] and post["line_sources"][1] == "ask"


def test_a_suggestion_beats_a_matching_detail_and_only_its_inspiration_is_shown() -> None:
    doc = art_shop()
    peer = {"id": "sim-loom", "name": "Loom Studio", "url": "https://loom.test", "verified": True}
    research(doc)["similar_businesses"] = [
        peer,
        {**peer, "id": "sim-rejected", "name": "Unknown", "verified": False},
    ]
    text = "I dye the cotton in small batches before stitching it."
    doc["post_suggestions"] = [
        _suggestion(1, text, inspired_by=["sim-loom", "sim-rejected", "sim-missing"]),
    ]
    doc, post, _ = campaigns.create_post(doc, ART_CAMPAIGN, "request-001")
    assert post["caption"] == text + "\n\n" + _ask(post, 2)
    assert post["line_sources"] == ["ask", "suggestion", "ask"]
    assert (post["hook_source"], post["caption_source"]) == ("ask", "suggestion")
    assert post["suggestion_ids"] == ["sug_000000000001"]
    assert post["inspired_by_competitor"] is True
    assert post["creator_kind"] == "art"
    assert not post["own_word_ids"]
    assert [e for e in post["evidence"] if e["kind"] == "competitor"] == [
        {"kind": "competitor", "text": peer["name"], "source_url": peer["url"]}
    ]
    _, next_post, _ = campaigns.create_post(doc, ART_CAMPAIGN, "request-002")
    assert next_post["inspired_by_competitor"] is False
    assert not any(e["kind"] == "competitor" for e in next_post["evidence"])


def test_new_suggestions_cannot_repeat_the_original_or_the_sellers_rewrite() -> None:
    doc, first, _ = campaigns.create_post(art_shop(), ART_CAMPAIGN, "request-001")
    rewrite = "I grew up stitching by the sea."
    doc, _, _ = campaigns.update_post(doc, ART_CAMPAIGN, first["id"], {"caption": rewrite})
    doc["post_suggestions"] = [
        _suggestion(0, ART_DESCRIPTION.swapcase(), structure_id="story-proof-cta"),
        _suggestion(
            1, rewrite.replace(" ", "  ").rstrip(".") + "!", structure_id="story-proof-cta"
        ),
    ]
    _, story, _ = campaigns.create_post(doc, ART_CAMPAIGN, "request-002")
    assert story["hook"] == ART_ABOUT
    assert story["line_sources"] == ["own_words", "ask", "ask"]
    assert story["suggestion_ids"] == []


def test_the_same_offer_under_its_setup_reading_cannot_repeat_a_line_across_channels() -> None:
    doc = art_shop()
    reading = "Quilt for walls"
    research(doc)["offer"]["reading"] = reading
    second = {
        **doc["campaigns"][0],
        "id": "cmp_bbbbbbbbbbbb",
        "request_id": "new-campaign",
        "channel": "pinterest",
        "offer_ref": reading,
    }
    doc["campaigns"].append(second)
    doc, first, _ = campaigns.create_post(doc, ART_CAMPAIGN, "request-001")
    assert ART_DESCRIPTION in first["caption"]
    _, pin, _ = campaigns.create_post(doc, second["id"], "request-002")
    assert pin["hook"] == ART_OFFER
    assert pin["caption"] == _ask(pin, 1)
    assert pin["line_sources"] == ["own_words", "ask"]


def test_only_a_first_person_about_sentence_can_open_the_story() -> None:
    doc = art_shop()
    doc["preferences"]["memory_entries"] = [
        entry("story.about", "Marigold makes every piece by hand. I use cotton and linen."),
    ]
    doc, _, _ = campaigns.create_post(doc, ART_CAMPAIGN, "request-001")
    _, story, _ = campaigns.create_post(doc, ART_CAMPAIGN, "request-002")
    assert story["hook"] == _ask(story, 0)
    assert story["line_sources"] == ["ask", "ask", "ask"]


def test_a_book_description_and_about_are_never_used_as_a_quoted_excerpt() -> None:
    doc = art_shop()
    doc["onboarding"].update(creator_kind="books", goal="readers")
    doc["campaigns"][0].update(channel="email", goal="readers", offer_ref="Tides")
    preview = "A journey in the far north."
    note = "I wrote this book on the ferry."
    doc["preferences"]["memory_entries"] = [
        entry("books.1", "Tides", title="Tides", data={"description": preview}),
        entry("story.about", note + " My mother taught me to fish."),
    ]
    _, post, _ = campaigns.create_post(doc, ART_CAMPAIGN, "request-001")
    assert post["hook"] == "Tides"
    assert post["caption"] == "\n\n".join((preview, note, _ask(post, 3)))
    assert post["line_sources"] == ["own_words", "own_words", "own_words", "ask"]


def test_a_suggestion_repeated_in_the_same_draft_falls_back_to_the_sellers_detail() -> None:
    doc = art_shop()
    opening = "Indigo cotton for a quiet corner."
    doc["post_suggestions"] = [
        _suggestion(0, opening),
        _suggestion(1, opening, inspired_by=["sim-unused"]),
    ]
    _, post, _ = campaigns.create_post(doc, ART_CAMPAIGN, "request-001")
    assert post["hook"] == opening
    assert post["caption"] == ART_DESCRIPTION + "\n\n" + _ask(post, 2)
    assert post["line_sources"] == ["suggestion", "own_words", "ask"]
    assert post["suggestion_ids"] == ["sug_000000000000"]
    assert post["inspired_by_competitor"] is False
    assert post["own_word_ids"] == ["e-offer-item-1:detail"]


@pytest.mark.parametrize("field", ["what_to_make", "why_they_buy", "bullet", "third_person", "url"])
def test_saved_suggestion_cannot_turn_an_internal_note_into_post_text(field):
    doc = art_shop()
    saved = research(doc)
    text = {
        **saved["audiences"][0],
        "bullet": saved["offer"]["bullets"][0]["text"],
        "third_person": "She keeps a colorful quilt in the studio.",
        "url": "Find a quilt here https://shop.example",
    }[field]
    doc["post_suggestions"] = [_suggestion(0, text)]
    _, draft, _ = campaigns.create_post(doc, ART_CAMPAIGN, "request-001")
    assert draft["hook_source"] == "ask"
    assert not draft["suggestion_ids"]


def test_a_seller_can_talk_about_their_customers_in_the_first_person():
    doc = art_shop()
    text = "I ask buyers where they want to hang their quilt."
    doc["post_suggestions"] = [_suggestion(0, text)]
    _, draft, _ = campaigns.create_post(doc, ART_CAMPAIGN, "request-001")
    assert draft["hook"] == text
