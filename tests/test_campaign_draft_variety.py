"""A campaign's next drafts: another structure or cell never repeats the words, and a place to
share is never the buyer's link (Dec 23 release check of the Dec 22 growth review).

The growth review found (a) identical hook, caption and CTA on two drafts despite a structure
change and (b) a saved community page, even one marked not allowed, as the buyer's link. The
Dec 22 fix covered the review's exact cases. These pin the narrower forms still open on release
9382e5a: draft 4 repeating draft 1, one saved fact, another cell, conditional calls to action,
and a place to share arriving through an earlier post, the offer page or the shop.

Synthetic fixtures only: no network, no model call, no account.
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
from itertools import combinations
from pathlib import Path

import pytest

from src.models.campaigns import CampaignPostUpdateRequest
from src.services import campaigns, playbooks

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "campaigns"
STATIC = ROOT / "src" / "api" / "static"
CAMPAIGN = {"art": "cmp_a1b2c3d4e5f6", "services": "cmp_b1c2d3e4f5a6", "author": "cmp_d1e2f3a4b5c6"}
WORDS = ("hook", "caption", "cta")


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text())


def drafts(doc: dict, cid: str, count: int, *, post: bool = True) -> tuple[dict, list[dict]]:
    made = []
    for _ in range(count):
        request_id = f"request{len(doc.get('campaign_posts') or []):03}"
        doc, draft, _ = campaigns.create_post(doc, cid, request_id)
        if post:
            doc, _, _ = campaigns.update_post(doc, cid, draft["id"], {"status": "posted"})
        made.append(draft)
    return doc, made


def words(post: dict) -> tuple[str, str, str]:
    return tuple(post[key] for key in WORDS)


def saved_facts(doc: dict, cid: str) -> list[str]:
    campaign = next(c for c in campaigns.campaigns(doc) if c.id == cid)
    audience = campaigns.audiences(doc)[campaign.audience_id]
    offer = campaigns.research(doc).get("offer") or {}
    facts = [audience.get("what_to_make"), audience.get("why_they_buy")]
    if offer.get("title") == campaign.offer_ref:
        facts += [b["text"] if isinstance(b, dict) else b for b in offer.get("bullets") or []]
    return [f for f in facts if f]


def asks() -> dict[tuple[str, str], str]:
    return {
        (cell.id, s.id): playbooks.opening_ask(s)
        for cell in playbooks.load_cells().values()
        for s in cell.structures
    }


def only_facts(doc: dict, cid: str) -> dict:
    """The fixture with only the audience's content idea saved: no reason, no offer bullets."""
    audience = campaigns.research(doc)["audiences"][0]
    audience.pop("why_they_buy")
    campaigns.research(doc)["offer"]["bullets"] = []
    return doc


# ---------- (a) another structure or cell never repeats the words ----------


@pytest.mark.parametrize("name", ["art", "services", "author"])
def test_the_handoffs_reproduction_gives_the_second_draft_other_words(name: str) -> None:
    """MUSE_GROWTH_HANDOFF.md "Reproduce the proposed post behavior", first half."""
    doc = fixture(name)
    cid = CAMPAIGN[name]
    doc, first, _ = campaigns.create_post(doc, cid, "request001")
    doc, _, _ = campaigns.update_post(doc, cid, first["id"], {"status": "posted"})
    doc.setdefault("outcomes", []).append(
        {
            "campaign_id": cid,
            "post_id": first["id"],
            "title": "Test",
            "orders": 1,
            "created_at": doc["campaign_posts"][-1]["posted_at"],
        }
    )
    _, second, _ = campaigns.create_post(doc, cid, "request002")
    assert first["structure_id"] != second["structure_id"]
    assert first["hook"] != second["hook"]


@pytest.mark.parametrize("name", ["art", "services", "author"])
def test_no_two_structures_share_an_opening_over_a_whole_campaign(name: str) -> None:
    """On 9382e5a the art campaign's fourth draft (room idea) repeated the first (what, style,
    use) word for word: three saved facts rotated against two structures."""
    _, made = drafts(fixture(name), CAMPAIGN[name], 8)
    for a, b in combinations(made, 2):
        if a["structure_id"] != b["structure_id"]:
            assert a["hook"] != b["hook"], (a["structure_id"], b["structure_id"], a["hook"])
            assert words(a) != words(b)


def test_one_saved_fact_makes_the_next_structure_ask_for_its_first_step() -> None:
    """On 9382e5a an audience with one saved fact got the same hook, caption and CTA on its
    second draft as on its first, under another structure."""
    doc = only_facts(fixture("art"), CAMPAIGN["art"])
    _, (first, second) = drafts(doc, CAMPAIGN["art"], 2)
    assert (first["structure_id"], second["structure_id"]) == ("what-style-use", "room-idea")
    assert first["hook"] == "A pin of the mug in morning light"
    assert second["hook"] == "[Title: the idea (e.g. a reading nook print)]"
    assert second["caption"] == "A pin of the mug in morning light"
    assert second["opened_with"] == ""
    assert words(first) != words(second)


def test_with_no_saved_facts_each_structure_asks_its_own_step() -> None:
    doc = only_facts(fixture("art"), CAMPAIGN["art"])
    campaigns.research(doc)["audiences"][0].pop("what_to_make")
    _, made = drafts(doc, CAMPAIGN["art"], 4)
    expected = asks()
    for draft in made:
        assert draft["hook"] == expected[(draft["cell_id"], draft["structure_id"])]
        assert draft["caption"] == ""
    assert made[0]["hook"] != made[1]["hook"]
    assert words(made[0]) == words(made[2])  # a revisit of the same structure may repeat


def test_a_second_cell_for_the_same_audience_opens_with_another_fact() -> None:
    """On 9382e5a the same audience on Pinterest and on Instagram got the same hook and caption."""
    doc = fixture("art")
    second = deepcopy(doc["campaigns"][0])
    second.update(id="cmp_0a0b0c0d0e0f", channel="instagram", request_id="fixture-art-0002")
    doc["campaigns"].append(second)
    doc, pin, _ = campaigns.create_post(doc, CAMPAIGN["art"], "request001")
    doc, gram, _ = campaigns.create_post(doc, "cmp_0a0b0c0d0e0f", "request001")
    assert (pin["cell_id"], gram["cell_id"]) == ("pinterest.pin.sales", "instagram.feed.sales")
    assert pin["hook"] != gram["hook"]
    assert gram["hook"] in saved_facts(doc, CAMPAIGN["art"])


def test_a_channel_change_mid_campaign_never_reuses_the_old_cells_opening() -> None:
    doc = fixture("services")
    cid = CAMPAIGN["services"]
    doc, (linkedin,) = drafts(doc, cid, 1)
    doc["campaigns"][0].update(channel="google_business", goal="local")
    _, (local,) = drafts(doc, cid, 1)
    assert local["cell_id"] == "google_business.post.local"
    assert local["hook"] != linkedin["hook"]


def test_a_sellers_edit_never_frees_a_fact_for_another_structure() -> None:
    doc = fixture("services")
    cid = CAMPAIGN["services"]
    doc, first, _ = campaigns.create_post(doc, cid, "request001")
    fact = first["hook"]
    doc, edited, _ = campaigns.update_post(doc, cid, first["id"], {"hook": "My own opening"})
    assert edited["opened_with"] == fact
    _, second, _ = campaigns.create_post(doc, cid, "request002")
    assert second["structure_id"] != first["structure_id"]
    assert second["hook"] != fact
    # Only the builder writes it: the edit route has no such field.
    assert "opened_with" not in CampaignPostUpdateRequest.model_fields


def test_a_post_made_before_opened_with_still_counts_by_its_hook() -> None:
    doc = fixture("services")
    cid = CAMPAIGN["services"]
    doc, first, _ = campaigns.create_post(doc, cid, "request001")
    del doc["campaign_posts"][-1]["opened_with"]
    _, second, _ = campaigns.create_post(doc, cid, "request002")
    assert second["hook"] != first["hook"]


def test_a_revisit_comes_back_to_its_own_opening_only() -> None:
    _, made = drafts(fixture("services"), CAMPAIGN["services"], 4)
    assert [d["revisit"] for d in made] == [False, False, True, True]
    assert words(made[2]) == words(made[0]) and words(made[3]) == words(made[1])


def test_without_a_cell_drafts_rotate_through_the_facts_and_never_ask() -> None:
    doc = fixture("art")
    doc["campaigns"][0]["goal"] = "sponsors"
    _, made = drafts(doc, CAMPAIGN["art"], 4)
    facts = saved_facts(doc, CAMPAIGN["art"])
    assert [d["hook"] for d in made] == [facts[0], facts[1], facts[2], facts[0]]
    assert all(d["cell_match"] == "none" and d["cta"] == "" for d in made)
    assert not any("[" in d["hook"] for d in made)


@pytest.mark.parametrize("name", ["art", "services", "author"])
def test_words_are_only_saved_facts_or_the_structures_own_first_step(name: str) -> None:
    for doc in (fixture(name), only_facts(fixture(name), CAMPAIGN[name])):
        doc, made = drafts(doc, CAMPAIGN[name], 6)
        facts = saved_facts(doc, CAMPAIGN[name])
        for draft in made:
            allowed = {f[:180] for f in facts} | {asks()[(draft["cell_id"], draft["structure_id"])]}
            assert draft["hook"] in allowed, draft["hook"]
            for part in filter(None, draft["caption"].split("\n\n")):
                assert part in facts, part


def test_every_reviewed_structure_asks_for_a_different_first_step() -> None:
    """Two structures that ask must ask differently, or a structureless repeat could return."""
    found = asks()
    assert all(re.fullmatch(r"\[[^\[\]]{3,178}\]", ask) for ask in found.values()), found
    assert len(set(found.values())) == len(found)
    assert found[("linkedin.post.leads", "myth-reality")] == "[A belief in the field]"


# ---------- the call to action: the cell's default only ----------


def test_each_reviewed_cell_has_one_default_call_to_action() -> None:
    for cell in playbooks.load_cells().values():
        defaults = [c for c in cell.cta if c.when.casefold().startswith("default")]
        assert len(defaults) == 1, cell.id
        assert playbooks.default_cta(cell) is defaults[0]


@pytest.mark.parametrize(
    "name,channel,goal,expected",
    [
        ("art", "instagram", "sales", "Shop it: link in bio"),
        (
            "services",
            "linkedin",
            "leads",
            "If this sounds like your team, message me or book a call",
        ),
        ("services", "google_business", "local", "Learn more (button)"),
        ("author", "email", "readers", "Read The Cedar Lighthouse Mystery / Get The Cedar"),
    ],
)
def test_no_draft_takes_a_call_to_action_that_needs_a_fact_we_lack(
    name: str, channel: str, goal: str, expected: str
) -> None:
    """On 9382e5a the CTA rotated: the art seller's second Instagram draft said "DM me to order or
    ask about commissions", a consultant's Google post said "Call now (button)" with no saved
    phone number, and a LinkedIn draft ended with advice to the seller."""
    doc = fixture(name)
    doc["campaigns"][0].update(channel=channel, goal=goal)
    _, made = drafts(doc, CAMPAIGN[name], 3)
    for draft in made:
        assert draft["cta"].startswith(expected), draft["cta"]
        assert "commission" not in draft["cta"] and "Call now" not in draft["cta"]
        assert not draft["cta"].startswith(("End with", "If you've read it"))
