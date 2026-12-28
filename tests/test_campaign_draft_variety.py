"""A campaign's next drafts: another structure or cell never repeats the words, and a place to
share is never the buyer's link (Dec 23 release check of the Dec 22 growth review).

The growth review found (a) identical hook, caption and CTA on two drafts despite a structure
change and (b) a saved community page, even one marked not allowed, as the buyer's link. The
Dec 22 fix covered the review's exact cases. These pin the narrower forms still open on release
9382e5a: draft 4 repeating draft 1, one saved fact, another cell, conditional calls to action,
and a place to share arriving through an earlier post, the offer page or the shop.

Since Dec 26 a link the seller typed is theirs and is carried over as is, a place to share
included (tests/test_typed_links.py). Every link we pick still skips one.

Since Dec 28 research is the evidence beside a draft and never its words: each step is setup's
suggestion, the seller's own words or the step's ask (tests/test_real_drafts.py). The Dec 23 and 24
guarantees hold for those lines: no two structures open alike and no written line comes back.

Synthetic fixtures only: no network, no model call, no account.
"""

from __future__ import annotations

import html
import json
import re
from copy import deepcopy
from itertools import combinations
from pathlib import Path

import pytest

from src.config import Settings
from src.models.campaigns import CampaignPostUpdateRequest
from src.services import campaigns, digest_email, playbooks
from src.services import weekly_plan_email as plan

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "campaigns"
STATIC = ROOT / "src" / "api" / "static"
CAMPAIGN = {"art": "cmp_a1b2c3d4e5f6", "services": "cmp_b1c2d3e4f5a6", "author": "cmp_d1e2f3a4b5c6"}
WORDS = ("hook", "caption", "cta")
FORUM = "https://forum.test/rules"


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


def next_asks() -> dict[tuple[str, str], list[str]]:
    """Each structure's later steps in brackets, the next step first (Dec 24 captions)."""
    return {
        (cell.id, s.id): playbooks.next_step_asks(s)
        for cell in playbooks.load_cells().values()
        for s in cell.structures
    }


def ask(cell_id: str, structure_id: str, step: int) -> str:
    """A step's seller-facing ask in brackets, as a draft shows it (playbook v2, Dec 27). Read
    from the cell, so Nav can still reword a line; tests/test_playbooks.py pins one example."""
    cell = playbooks.load_cells()[cell_id]
    return f"[{next(s for s in cell.structures if s.id == structure_id).asks[step]}]"


MUG_DESCRIPTION = "Thrown on the wheel and glazed in speckled cream."
MUG_ABOUT = "I throw every mug by hand in my garage studio."


def own_words(doc: dict) -> dict:
    """The art fixture with the seller's own pages read: the mug's entry and an About story."""
    doc["preferences"]["memory_entries"] = [
        {
            "id": "scan-offer-item-1",
            "key": "offer.item.1",
            "label": "Item 1",
            "value": "Speckled stoneware mug ($48)",
            "title": "Speckled stoneware mug",
            "kind": "observation",
            "source": "shop_scan",
            "status": "accepted",
            "url": "https://saffronclay.test/shop",
            "data": {"description": MUG_DESCRIPTION},
        },
        {
            "id": "scan-story-about",
            "key": "story.about",
            "label": "About story",
            "value": MUG_ABOUT + " Each glaze comes out a little different.",
            "kind": "observation",
            "source": "shop_scan",
            "status": "accepted",
            "url": "https://saffronclay.test/about",
        },
    ]
    return doc


def written(post: dict) -> list[str]:
    """A draft's lines that aren't asks."""
    lines = [post["hook"], *post["caption"].split("\n\n")]
    return [line for line in lines if line and not line.startswith("[")]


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


def test_with_only_research_saved_each_step_asks_for_the_sellers_words() -> None:
    """On 9382e5a an audience with one saved fact got the same hook, caption and CTA on its
    second draft as on its first, under another structure. Dec 28: research is never the words,
    so with no suggestion and no own words each step asks, and the structures ask differently."""
    doc = only_facts(fixture("art"), CAMPAIGN["art"])
    _, (first, second) = drafts(doc, CAMPAIGN["art"], 2)
    assert (first["structure_id"], second["structure_id"]) == ("what-style-use", "room-idea")
    assert first["hook"] == ask("pinterest.pin.sales", "what-style-use", 0)
    assert second["hook"] == ask("pinterest.pin.sales", "room-idea", 0)
    assert first["caption"] == ask("pinterest.pin.sales", "what-style-use", 1)
    assert second["caption"] == ask("pinterest.pin.sales", "room-idea", 1)
    assert "A pin of the mug in morning light" not in first["hook"] + first["caption"]
    assert "opened_with" not in second
    assert words(first) != words(second)


def test_with_no_saved_facts_each_structure_asks_its_own_step() -> None:
    doc = only_facts(fixture("art"), CAMPAIGN["art"])
    campaigns.research(doc)["audiences"][0].pop("what_to_make")
    _, made = drafts(doc, CAMPAIGN["art"], 4)
    expected, later = asks(), next_asks()
    for draft in made:
        angle = (draft["cell_id"], draft["structure_id"])
        assert draft["hook"] == expected[angle]
        # Dec 24: the caption asks for the structure's next step instead of staying empty.
        assert draft["caption"] == later[angle][0]
    assert made[0]["hook"] != made[1]["hook"]
    assert made[0]["caption"] != made[1]["caption"]
    assert words(made[0]) == words(made[2])  # a revisit of the same structure may repeat


def test_a_second_cell_for_the_same_audience_never_repeats_the_first_cells_lines() -> None:
    """On 9382e5a the same audience on Pinterest and on Instagram got the same hook and caption.
    Dec 28: the seller's own description goes to the first draft with a step for it, once."""
    doc = own_words(fixture("art"))
    second = deepcopy(doc["campaigns"][0])
    second.update(id="cmp_0a0b0c0d0e0f", channel="instagram", request_id="fixture-art-0002")
    doc["campaigns"].append(second)
    doc, pin, _ = campaigns.create_post(doc, CAMPAIGN["art"], "request001")
    doc, gram, _ = campaigns.create_post(doc, "cmp_0a0b0c0d0e0f", "request001")
    assert (pin["cell_id"], gram["cell_id"]) == ("pinterest.pin.sales", "instagram.feed.sales")
    assert (pin["hook"], pin["caption"]) == ("Speckled stoneware mug", MUG_DESCRIPTION)
    assert pin["hook"] != gram["hook"]
    assert not set(written(gram)) & set(written(pin))
    assert gram["line_sources"] == ["ask", "ask", "ask"]


def test_a_channel_change_mid_campaign_never_reuses_the_old_cells_opening() -> None:
    doc = fixture("services")
    cid = CAMPAIGN["services"]
    doc, (linkedin,) = drafts(doc, cid, 1)
    doc["campaigns"][0].update(channel="google_business", goal="local")
    _, (local,) = drafts(doc, cid, 1)
    assert local["cell_id"] == "google_business.post.local"
    assert local["hook"] != linkedin["hook"]


def test_a_sellers_edit_never_frees_a_line_for_another_draft() -> None:
    doc = own_words(fixture("art"))
    cid = CAMPAIGN["art"]
    doc, first, _ = campaigns.create_post(doc, cid, "request000")
    assert first["caption"] == MUG_DESCRIPTION
    changes = {"hook": "My own opening", "caption": "My own caption"}
    doc, edited, _ = campaigns.update_post(doc, cid, first["id"], changes)
    assert edited["generated"]["caption"] == MUG_DESCRIPTION
    doc, later = drafts(doc, cid, 3, post=False)
    assert len(doc["campaign_posts"]) == 4
    for post in later:
        assert MUG_DESCRIPTION not in post["caption"] and post["hook"] != first["hook"]
    # Only the builder writes them: the edit route has no such fields.
    for field in ("generated", "own_word_ids", "suggestion_ids", "line_sources", "opened_with"):
        assert field not in CampaignPostUpdateRequest.model_fields


def test_a_post_made_before_dec_28_still_counts_by_its_words() -> None:
    doc = own_words(fixture("art"))
    cid = CAMPAIGN["art"]
    doc, first, _ = campaigns.create_post(doc, cid, "request000")
    for key in ("generated", "own_word_ids", "line_sources"):
        del doc["campaign_posts"][-1][key]
    doc, (_second, revisit) = drafts(doc, cid, 2, post=False)
    assert len(doc["campaign_posts"]) == 3
    assert revisit["structure_id"] == first["structure_id"]
    assert revisit["hook"] != first["hook"] and MUG_DESCRIPTION not in revisit["caption"]


def test_a_revisit_never_repeats_a_line_and_asks_once_the_sellers_words_are_used() -> None:
    _, made = drafts(own_words(fixture("art")), CAMPAIGN["art"], 4)
    assert [d["revisit"] for d in made] == [False, False, True, True]
    assert made[0]["line_sources"] == ["own_words", "own_words"]
    assert (made[2]["structure_id"], made[2]["line_sources"]) == ("what-style-use", ["ask", "ask"])
    assert made[2]["hook"] == ask("pinterest.pin.sales", "what-style-use", 0)
    # A revisit that only asks may ask again; a written line never comes back.
    assert words(made[3]) == words(made[1])
    lines = [line for draft in made for line in written(draft)]
    assert len(lines) == len(set(lines)) == 2


def test_without_a_cell_drafts_use_the_sellers_own_words_and_never_ask() -> None:
    doc = own_words(fixture("art"))
    doc["campaigns"][0]["goal"] = "sponsors"
    _, made = drafts(doc, CAMPAIGN["art"], 2)
    assert made[0]["hook"] == "Speckled stoneware mug"
    assert made[0]["caption"] == MUG_DESCRIPTION + "\n\n" + MUG_ABOUT
    assert (made[0]["hook_source"], made[0]["caption_source"]) == ("own_words", "own_words")
    # Nothing new is left: an empty draft, never research.
    assert (made[1]["hook"], made[1]["caption"]) == ("", "")
    assert (made[1]["hook_source"], made[1]["caption_source"]) == ("none", "none")
    assert all(d["cell_match"] == "none" and d["cta"] == "" for d in made)
    assert not any("[" in d["hook"] + d["caption"] for d in made)
    for text in saved_facts(doc, CAMPAIGN["art"]):
        assert all(text not in d["hook"] + d["caption"] for d in made)


@pytest.mark.parametrize("name", ["art", "services", "author"])
def test_words_are_only_the_sellers_own_words_or_the_structures_asks(name: str) -> None:
    docs = [fixture(name), only_facts(fixture(name), CAMPAIGN[name])]
    if name == "art":
        docs.append(own_words(fixture(name)))
    for doc in docs:
        campaign = next(c for c in campaigns.campaigns(doc) if c.id == CAMPAIGN[name])
        own = {line.text for line in campaigns.own_lines(doc, campaign.offer_ref)}
        facts = saved_facts(doc, CAMPAIGN[name])
        doc, made = drafts(doc, CAMPAIGN[name], 6)
        for draft in made:
            cell = playbooks.load_cells()[draft["cell_id"]]
            structure = next(s for s in cell.structures if s.id == draft["structure_id"])
            allowed = {f"[{a}]" for a in structure.asks} | own
            for line in [draft["hook"], *draft["caption"].split("\n\n")]:
                assert line in allowed, line
            assert not any(fact in draft["hook"] + draft["caption"] for fact in facts)


def test_every_reviewed_structure_asks_for_a_different_first_step() -> None:
    """Two structures that ask must ask differently, or a structureless repeat could return."""
    found = asks()
    assert all(re.fullmatch(r"\[[^\[\]]{3,178}\]", ask) for ask in found.values()), found
    assert len(set(found.values())) == len(found)
    # Playbook v2 (Dec 27): the seller-facing ask, not the reviewers' step ("[A belief in the
    # field]"). tests/test_playbooks.py pins its wording.
    assert found[("linkedin.post.leads", "myth-reality")] == ask(
        "linkedin.post.leads", "myth-reality", 0
    )
    assert found[("linkedin.post.leads", "myth-reality")] != "[A belief in the field]"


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


# ---------- (b) a place to share is never a buyer's link we pick ----------


def place(doc: dict, url: str = FORUM, eligibility: str = "not_allowed", kind: str = "community"):
    doc["campaigns"][0]["destinations"] = [
        {
            "id": "dst_abcdef123456",
            "kind": kind,
            "url": url,
            "eligibility": eligibility,
            "added_at": "2026-12-22",
        }
    ]


def unposted_setup(doc: dict) -> dict:
    for post in campaigns.research(doc)["first_posts"]:
        post.pop("posted", None)
        post.pop("posted_at", None)
    return doc


def is_buyer_link(url: str, doc: dict) -> bool:
    host = (re.match(r"https?://([^/:]+)", url) or [None, ""])[1]
    places = {d["url"] for c in doc["campaigns"] for d in c.get("destinations") or []}
    return bool(url) and not campaigns.is_venue_host(host) and url not in places


@pytest.mark.parametrize("eligibility", ["not_allowed", "unknown", "allowed"])
def test_the_handoffs_blocked_venue_is_never_the_buyer_link(eligibility: str) -> None:
    """MUSE_GROWTH_HANDOFF.md "Reproduce the proposed post behavior", second half."""
    for name, cid in CAMPAIGN.items():
        doc = fixture(name)
        target = next(c for c in doc["campaigns"] if c["id"] == cid)
        target["destinations"] = [
            {
                "id": "dst_abcdef123456",
                "kind": "community",
                "url": FORUM,
                "eligibility": eligibility,
                "added_at": "2026-12-22",
            }
        ]
        _, draft, _ = campaigns.create_post(doc, cid, "request003")
        assert draft["destination_url"] != FORUM


def _unmarked_link_on_last_post(link: str):
    """An earlier post's link changed without Create's seller marker (an older page): checked
    like a link we picked (Dec 26)."""

    def setup(doc: dict) -> dict:
        doc, (first,) = drafts(doc, CAMPAIGN["art"], 1, post=False)
        doc, _, _ = campaigns.update_post(
            doc, CAMPAIGN["art"], first["id"], {"destination_url": link, "status": "posted"}
        )
        assert doc["campaign_posts"][-1]["destination_source"] == "edited"
        return doc

    return setup


def _setup_post_offer_page(link: str):
    def setup(doc: dict) -> dict:
        for post in campaigns.research(doc)["first_posts"]:
            post.update(offer_source_url=link, posted=True, posted_at="2026-12-05T10:00:00+00:00")
        return doc

    return setup


def _offer_page(link: str):
    def setup(doc: dict) -> dict:
        campaigns.research(unposted_setup(doc))["offer"]["source_url"] = link
        return doc

    return setup


@pytest.mark.parametrize(
    "how,expected_source",
    [
        # An earlier post's link, changed without the seller marker, is the place they share in.
        (_unmarked_link_on_last_post(FORUM), "offer"),
        (_unmarked_link_on_last_post("http://www.forum.test/rules/"), "offer"),
        (_unmarked_link_on_last_post("https://forum.test:443/rules"), "offer"),
        (_unmarked_link_on_last_post("http://forum.test:80/rules"), "offer"),
        (_unmarked_link_on_last_post("https://forum.test/a/../rules"), "offer"),
        (_unmarked_link_on_last_post("https://forum.test/a/%2e././rules"), "offer"),
        (_unmarked_link_on_last_post("https://www.instagram.com/p/abc123/"), "offer"),
        # A setup post's offer page (page-written research) is a venue or the place.
        (_setup_post_offer_page("https://m.facebook.com/saffronclay"), "offer"),
        (_setup_post_offer_page(FORUM), "offer"),
        # The saved offer page itself is a venue or one of the places.
        (_offer_page("https://www.meetup.com/saffron-clay-club/"), "shop"),
        (_offer_page("https://forum.test/rules"), "shop"),
    ],
)
def test_a_place_to_share_never_arrives_through_another_source(how, expected_source: str) -> None:
    """On 9382e5a each of these became the next draft's buyer link."""
    doc = fixture("art")
    place(doc, eligibility="unknown")
    doc = how(doc)
    _, draft, _ = campaigns.create_post(doc, CAMPAIGN["art"], "request-next")
    assert is_buyer_link(draft["destination_url"], doc), draft["destination_url"]
    assert draft["destination_source"] == expected_source
    assert "forum.test" not in draft["destination_url"]


def test_place_matching_preserves_other_ports_paths_and_queries() -> None:
    doc = fixture("art")
    place(doc, "https://forum.test:443/a/../rules")
    places = campaigns._places_to_share(doc)
    assert campaigns._buyer_url(FORUM, places) is None
    for url in ("https://forum.test:8443/rules", FORUM + "?id=2", FORUM + "/guide"):
        assert campaigns._buyer_url(url, places) == url


def test_a_venue_shop_link_gives_way_to_the_next_shop_link_or_none() -> None:
    doc = unposted_setup(fixture("art"))
    campaigns.research(doc)["offer"].pop("source_url")
    doc["onboarding"]["shop_urls"] = ["https://instagram.com/saffronclay"]
    _, draft, _ = campaigns.create_post(deepcopy(doc), CAMPAIGN["art"], "request001")
    assert (draft["destination_url"], draft["destination_source"]) == ("", "none")
    doc["onboarding"]["shop_urls"].append("https://saffronclay.test/shop")
    _, draft, _ = campaigns.create_post(doc, CAMPAIGN["art"], "request001")
    assert (draft["destination_url"], draft["destination_source"]) == (
        "https://saffronclay.test/shop",
        "shop",
    )


def test_a_place_saved_on_another_campaign_is_never_a_buyer_link_either() -> None:
    doc = unposted_setup(fixture("services"))
    campaigns.research(doc)["offer"]["source_url"] = "https://events.test/gtm-night"
    paused = next(c for c in doc["campaigns"] if c["status"] == "paused")
    paused["destinations"] = [
        {
            "id": "dst_0123456789ab",
            "kind": "event",
            "url": "https://events.test/gtm-night/",
            "eligibility": "allowed",
            "added_at": "2026-12-22",
        }
    ]
    _, draft, _ = campaigns.create_post(doc, CAMPAIGN["services"], "request001")
    assert draft["destination_url"] == "https://northside.test"
    assert draft["destination_source"] == "shop"


@pytest.mark.parametrize(
    "host,venue",
    [
        ("instagram.com", True),
        ("www.instagram.com", True),
        ("m.facebook.com", True),
        ("WWW.Meetup.com.", True),
        ("old.reddit.com", True),
        ("t.me", True),
        ("saffronclay.test", False),
        ("notinstagram.com", False),
        ("instagram.com.shop.test", False),
        ("etsy.com", False),
    ],
)
def test_venue_hosts_match_whole_names_and_subdomains(host: str, venue: bool) -> None:
    assert campaigns.is_venue_host(host) is venue


def test_a_lookalike_spelling_of_a_venue_is_still_a_venue() -> None:
    doc = unposted_setup(fixture("art"))
    campaigns.research(doc)["offer"]["source_url"] = "https://ｉｎｓｔａｇｒａｍ.com/saffronclay"
    _, draft, _ = campaigns.create_post(doc, CAMPAIGN["art"], "request001")
    assert draft["destination_source"] == "shop"


@pytest.mark.parametrize("page", ["demo-run.js", "today.js"])
def test_venue_hosts_match_the_pages_list(page: str) -> None:
    js = (STATIC / page).read_text(encoding="utf-8")
    block = re.search(r"const VENUE_HOSTS = \[(.*?)\];", js, re.S)
    assert block, page
    assert set(re.findall(r"'([^']+)'", block.group(1))) == campaigns.VENUE_HOSTS


def test_homes_data_and_the_weekly_email_carry_no_place_to_share(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = Settings(app_url="https://app.invalid", email_postal_address="123 Example Street")
    monkeypatch.setattr(plan, "get_settings", lambda: cfg)
    monkeypatch.setattr(digest_email, "get_settings", lambda: cfg)
    doc = fixture("art")
    place(doc, eligibility="not_allowed")
    doc["onboarding"]["shop_urls"] = ["https://www.instagram.com/saffronclay"]
    doc = _unmarked_link_on_last_post("https://www.facebook.com/saffronclay")(doc)
    doc, draft, _ = campaigns.create_post(doc, CAMPAIGN["art"], "request-next")
    view = campaigns.view(campaigns.campaigns(doc)[0], doc, research_live=False)
    links = [p["destination_url"] for p in view.posts]
    assert links[-1] == "https://saffronclay.test/shop"
    _, body, text = plan.render_weekly_plan(doc, "https://app.invalid/leave")
    for venue in (FORUM, "instagram.com", "facebook.com"):
        assert venue not in text and html.escape(venue) not in body
    web = [html.unescape(h) for h in re.findall(r'href="(https?://[^"]+)"', body)]
    assert web and all(href.startswith("https://app.invalid/") for href in web), web
