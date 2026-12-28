"""A campaign's next drafts: another structure or cell never repeats the words, and a place to
share is never the buyer's link (Dec 23 release check of the Dec 22 growth review).

The growth review found (a) identical hook, caption and CTA on two drafts despite a structure
change and (b) a saved community page, even one marked not allowed, as the buyer's link. The
Dec 22 fix covered the review's exact cases. These pin the narrower forms still open on release
9382e5a: draft 4 repeating draft 1, one saved fact, another cell, conditional calls to action,
and a place to share arriving through an earlier post, the offer page or the shop.

Since Dec 26 a link the seller typed is theirs and is carried over as is, a place to share
included (tests/test_typed_links.py). Every link we pick still skips one.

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
    assert second["hook"] == ask("pinterest.pin.sales", "room-idea", 0)
    # Dec 24: one fact can't fill a caption as well, so each caption asks for its structure's
    # next step; the second draft no longer repeats the first one's sentence as its caption.
    assert first["caption"] == ask("pinterest.pin.sales", "what-style-use", 1)
    assert second["caption"] == ask("pinterest.pin.sales", "room-idea", 1)
    assert second["opened_with"] == ""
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
    assert (made[2]["hook"], made[3]["hook"]) == (made[0]["hook"], made[1]["hook"])
    # Dec 24: a caption never repeats the draft just before it. Post 2 opened with the fact
    # post 1's caption held, so post 3 asks for its structure's next step instead.
    assert made[0]["caption"] == made[1]["hook"]
    assert made[2]["caption"] == ask("linkedin.post.leads", "problem-change-lesson", 1)
    assert words(made[3]) == words(made[1])


def test_without_a_cell_drafts_rotate_through_the_facts_and_never_ask() -> None:
    doc = fixture("art")
    doc["campaigns"][0]["goal"] = "sponsors"
    _, made = drafts(doc, CAMPAIGN["art"], 4)
    facts = saved_facts(doc, CAMPAIGN["art"])
    assert [d["hook"] for d in made] == [facts[0], facts[1], facts[2], facts[0]]
    assert all(d["cell_match"] == "none" and d["cta"] == "" for d in made)
    assert not any("[" in d["hook"] for d in made)


@pytest.mark.parametrize("name", ["art", "services", "author"])
def test_words_are_only_saved_facts_or_the_structures_own_steps(name: str) -> None:
    for doc in (fixture(name), only_facts(fixture(name), CAMPAIGN[name])):
        doc, made = drafts(doc, CAMPAIGN[name], 6)
        facts = saved_facts(doc, CAMPAIGN[name])
        for draft in made:
            angle = (draft["cell_id"], draft["structure_id"])
            allowed = {f[:180] for f in facts} | {asks()[angle]}
            assert draft["hook"] in allowed, draft["hook"]
            # Dec 24: or, when no fact is left that the draft before didn't say, one of the
            # structure's own later steps in brackets.
            if draft["caption"] in next_asks()[angle]:
                continue
            for part in filter(None, draft["caption"].split("\n\n")):
                assert part in facts, part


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
