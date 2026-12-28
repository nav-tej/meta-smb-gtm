"""Real campaign drafts (Dec 28, MAKE_IT_REAL_DEC28.md fixes 3, 4, 5 and 8).

The two-seller eval found drafts that pasted research notes into posts, suggestions no draft
could reach, a LinkedIn consultant proposed Instagram, and history that changed nothing. These
pin the fixes with two invented sellers: Harbor Lane Advisory, a consultant on LinkedIn, and
Marigold Thread Studio, an art shop on Instagram. Synthetic data only: no network, no model
call, no account.
"""

from __future__ import annotations

import copy
from typing import Any

import pytest

from src.models.campaigns import CampaignCreateRequest
from src.services import campaigns, playbooks

STAMP = "2026-12-20T09:00:00+00:00"
SVC_CAMPAIGN = "cmp_0c0a5e1f2a3b"
ART_CAMPAIGN = "cmp_0a7e1f2a3b4c"
SVC_OFFER = "Revenue Operations Sprint"
ART_OFFER = "Indigo Tide quilted wall hanging"
# What research says about each audience: never post text (fix 3).
SVC_IDEA = "Post on how to set up pipeline stages step by step."
SVC_WHY = "They want a pipeline they can trust before they hire more reps."
ART_IDEA = "Show the wall hanging in a sunny reading corner."
ART_WHY = "They want one handmade piece that makes a room feel calm."
# The seller's own words, read from their pages.
SVC_DESCRIPTION = "We rebuild your CRM stages so every report matches the pipeline."
SVC_ABOUT = "I ran sales operations at software companies for years before I started Harbor Lane."
ART_DESCRIPTION = "Hand-stitched cotton, dyed with indigo in small batches."
ART_ABOUT = "I learned to quilt from my grandmother, and I still stitch every piece by hand."
OTHER_ITEM = "Saffron Field table runner"


def entry(key: str, value: str, *, status: str = "accepted", **fields: Any) -> dict[str, Any]:
    return {
        "id": "e-" + key.replace(".", "-"),
        "key": key,
        "label": key,
        "value": value,
        "kind": fields.pop("kind", "observation"),
        "source": fields.pop("source", "shop_scan"),
        "status": status,
        "confidence": "observed",
        **fields,
    }


def consultant() -> dict[str, Any]:
    """Harbor Lane Advisory: one scanned service, a first-person About story, LinkedIn on its
    pages, and no saved channels (setup leaves `access.channels` empty)."""
    site = "https://harborlane.test"
    return {
        "onboarding": {
            "business_name": "Harbor Lane Advisory",
            "business_type": "services",
            "creator_kind": "services",
            "goal": "leads",
            "shop_urls": [site],
            "completed_at": STAMP,
        },
        "preferences": {
            "access": {"minutes_per_week": 60, "channels": []},
            "memory_entries": [
                entry(
                    "services.1",
                    SVC_OFFER,
                    title=SVC_OFFER,
                    url=f"{site}/services",
                    source_url=f"{site}/services",
                    data={"description": SVC_DESCRIPTION},
                ),
                entry(
                    "story.about",
                    SVC_ABOUT + " Today I help small sales teams fix their pipeline.",
                    url=f"{site}/about",
                    source_url=f"{site}/about",
                ),
                entry(
                    "channels.linkedin",
                    "LinkedIn · harborlane",
                    url="https://www.linkedin.com/company/harborlane",
                ),
                entry(
                    "proof.quote.1",
                    "“Our forecast finally matched.”, A client",
                    data={"quote": "Our forecast finally matched.", "author": "A client"},
                ),
            ],
            "profile_meta": {
                "research": {
                    "offer": {
                        "title": SVC_OFFER,
                        "source_url": f"{site}/services",
                        "bullets": [
                            {
                                "text": "Fixes pipeline stages for sales leaders.",
                                "source_url": f"{site}/services",
                            }
                        ],
                    },
                    "buyer_searches": [
                        {"phrase": "fractional revops consultant", "why": "Founders look"},
                        {"phrase": "crm pipeline cleanup", "why": "Reports don't match"},
                    ],
                    "similar_businesses": [
                        {
                            "id": "sim-pipeline",
                            "name": "Pipeline Partners",
                            "domain": "pipelinepartners.test",
                            "url": "https://pipelinepartners.test",
                            "verified": True,
                            "example_lines": ["Your pipeline breaks between teams."],
                        }
                    ],
                    "presets": {
                        "main_channel": {
                            "value": "linkedin",
                            "reason": "Your site links your LinkedIn page",
                            "source_url": f"{site}/",
                        }
                    },
                    "audiences": [
                        {
                            "id": "aud-founders",
                            "name": "Series A founders",
                            "what_to_make": SVC_IDEA,
                            "why_they_buy": SVC_WHY,
                            "where_they_are": "LinkedIn founder circles and RevOps Slack groups",
                            "fit_signs": ["Hiring their first sales reps"],
                            "source_url": f"{site}/services",
                        }
                    ],
                    "market_completed_at": STAMP,
                }
            },
        },
        "campaigns": [
            {
                "id": SVC_CAMPAIGN,
                "audience_id": "aud-founders",
                "audience_name": "Series A founders",
                "offer_ref": SVC_OFFER,
                "channel": "linkedin",
                "goal": "leads",
                "weekly_minutes": 60,
                "draft_ids": [],
                "status": "active",
                "request_id": "harbor-campaign-1",
                "research_rev": STAMP,
                "created_at": STAMP,
                "updated_at": STAMP,
            }
        ],
    }


def art_shop() -> dict[str, Any]:
    """Marigold Thread Studio: two scanned items, a first-person About story, Instagram from
    research's main channel, and no saved channels."""
    site = "https://marigoldthread.test"
    return {
        "onboarding": {
            "business_name": "Marigold Thread Studio",
            "business_type": "products",
            "creator_kind": "art",
            "goal": "sales",
            "shop_urls": [site],
            "completed_at": STAMP,
        },
        "preferences": {
            "access": {"minutes_per_week": 45, "channels": []},
            "memory_entries": [
                entry(
                    "offer.item.1",
                    f"{ART_OFFER} ($240)",
                    title=ART_OFFER,
                    price="$240",
                    image=f"{site}/img/indigo-tide.jpg",
                    url=f"{site}/shop/indigo-tide",
                    source_url=f"{site}/shop/indigo-tide",
                    data={"description": ART_DESCRIPTION},
                ),
                entry(
                    "offer.item.2",
                    OTHER_ITEM,
                    title=OTHER_ITEM,
                    url=f"{site}/shop/saffron-field",
                    data={"description": "Linen runner with one saffron stripe."},
                ),
                entry(
                    "story.about",
                    ART_ABOUT + " Every quilt starts as a sketch of the coast.",
                    url=f"{site}/about",
                    source_url=f"{site}/about",
                ),
                entry("channels.etsy", "Etsy · marigoldthread", url="https://etsy.com/shop/m"),
                entry("channels.instagram", "Instagram · marigoldthread"),
            ],
            "profile_meta": {
                "research": {
                    "offer": {
                        "title": ART_OFFER,
                        "source_url": f"{site}/shop/indigo-tide",
                        "bullets": [
                            {
                                "text": "Indigo-dyed cotton quilt made for walls.",
                                "source_url": f"{site}/shop/indigo-tide",
                            }
                        ],
                    },
                    "buyer_searches": [
                        {"phrase": "indigo quilt wall hanging", "why": "Decorators search"},
                        {"phrase": "handmade textile art", "why": "Gift buyers search"},
                    ],
                    "similar_businesses": [],
                    "presets": {
                        "main_channel": {
                            "value": "instagram",
                            "reason": "Your shop links your Instagram",
                            "source_url": f"{site}/",
                        }
                    },
                    "audiences": [
                        {
                            "id": "aud-decor",
                            "name": "Coastal home decorators",
                            "what_to_make": ART_IDEA,
                            "why_they_buy": ART_WHY,
                            "where_they_are": "Instagram home tours and Pinterest boards",
                            "fit_signs": ["Saves calm interiors"],
                            "source_url": f"{site}/shop/indigo-tide",
                        }
                    ],
                    "market_completed_at": STAMP,
                }
            },
        },
        "campaigns": [
            {
                "id": ART_CAMPAIGN,
                "audience_id": "aud-decor",
                "audience_name": "Coastal home decorators",
                "offer_ref": ART_OFFER,
                "channel": "instagram",
                "goal": "sales",
                "weekly_minutes": 45,
                "draft_ids": [],
                "status": "active",
                "request_id": "marigold-campaign-1",
                "research_rev": STAMP,
                "created_at": STAMP,
                "updated_at": STAMP,
            }
        ],
    }


def research(doc: dict[str, Any]) -> dict[str, Any]:
    return doc["preferences"]["profile_meta"]["research"]


# ---------- fix 5: the seller's real channel ----------


def _ladder(doc: dict[str, Any]) -> list[tuple[str, str, bool]]:
    """The channel choice as each source is removed in turn, most trusted first."""
    seen = []

    def choice() -> None:
        found = campaigns.channel_choice(doc, "aud-founders")
        seen.append((found.channel, found.source, found.guess))

    research(doc)["first_posts"] = [
        {"id": "svc-first-1", "audience_id": "aud-founders", "channel": "email", "hook": "x"}
    ]
    doc["preferences"]["access"]["channels"] = ["pinterest", "linkedin"]
    research(doc)["presets"]["main_channel"]["value"] = "google_business"
    choice()
    research(doc)["first_posts"] = []
    choice()
    doc["preferences"]["access"]["channels"] = ["website", "not a channel"]
    choice()
    research(doc)["presets"]["main_channel"].pop("source_url")
    choice()
    research(doc)["presets"] = {"main_channel": None}
    choice()
    research(doc)["audiences"][0]["where_they_are"] = "Slack groups and meetups"
    choice()
    doc["preferences"]["memory_entries"] = []
    choice()
    return seen


def test_the_channel_follows_the_order_most_trusted_first() -> None:
    assert _ladder(consultant()) == [
        ("email", "first_post", False),
        ("pinterest", "access", False),
        ("google_business", "preset", False),
        # The setup subagent keeps a main channel without a page as a labelled guess.
        ("google_business", "preset", True),
        ("linkedin", "audience", False),
        ("linkedin", "scan", False),
        ("instagram", "fallback", True),
    ]


def test_the_evals_consultant_is_proposed_linkedin_with_its_playbook() -> None:
    """Setup saved no channel and research's preset had no page (dropped before Dec 28): Market
    proposed Instagram, and Instagram with leads has no playbook, so no structure and no call to
    action."""
    doc = consultant()
    research(doc)["presets"] = {}
    (opportunity,) = campaigns.market(doc).opportunities
    assert (opportunity.proposed.channel, opportunity.proposed.channel_source) == (
        "linkedin",
        "audience",
    )
    assert opportunity.proposed.channel_guess is False
    doc["campaigns"] = []
    body = CampaignCreateRequest(audience_id="aud-founders", request_id="from-market-1")
    doc, campaign, created = campaigns.create(doc, body)
    assert created and campaign.channel == "linkedin"
    _, post, _ = campaigns.create_post(doc, campaign.id, "request-001")
    assert post["cell_id"] == "linkedin.post.leads"
    assert post["cta"].startswith("If this sounds like your team")


def test_where_the_audience_is_names_the_first_channel_mentioned() -> None:
    doc = art_shop()
    assert campaigns.channel_choice(doc, "aud-decor").source == "preset"
    research(doc)["presets"] = {}
    assert campaigns.channel_choice(doc, "aud-decor").channel == "instagram"
    research(doc)["audiences"][0]["where_they_are"] = "Pinterest boards, then Instagram tours"
    assert campaigns.channel_choice(doc, "aud-decor") == ("pinterest", "audience", False)


@pytest.mark.parametrize(
    "where,expected",
    [
        ("Founders on LinkedIn", "linkedin"),
        ("linkedin groups", "linkedin"),
        ("Linked In circles", "linkedin"),
        ("Newsletter swaps with other authors", "email"),
        ("Their e-mail inbox", "email"),
        ("Substack readers", "email"),
        ("Neighbors reading Google reviews", "google_business"),
        ("Google Maps searches nearby", "google_business"),
        # Search isn't a Business Profile, and a channel with no playbook isn't mapped.
        ("They search on Google", ""),
        ("Facebook groups", ""),
        ("Local cafe groups", ""),
        ("", ""),
    ],
)
def test_where_they_are_maps_only_to_a_channel_the_playbook_knows(where: str, expected: str):
    assert campaigns._where_channel(where) == expected


def test_every_mapped_channel_has_a_playbook_cell() -> None:
    cells = {cell.channel for cell in playbooks.load_cells().values()}
    assert {channel for _, channel in campaigns._WHERE_CHANNELS} <= cells


def test_scanned_channels_skip_removed_ones_and_prefer_a_playbook_channel() -> None:
    doc = art_shop()
    research(doc)["presets"] = {}
    research(doc)["audiences"][0]["where_they_are"] = "Craft fairs"
    # Etsy isn't a channel; Instagram is, and comes after it on the page.
    assert campaigns.channel_choice(doc, "aud-decor") == ("instagram", "scan", False)
    entries = doc["preferences"]["memory_entries"]
    entries.append(entry("channels.facebook", "Facebook · marigold"))
    entries.insert(0, entry("channels.twitter", "X · marigold"))
    assert campaigns.channel_choice(doc, "aud-decor").channel == "instagram"
    for item in entries:
        if item["key"] == "channels.instagram":
            item["status"] = "dismissed"
    # No playbook channel left: the first channel on the page, under Create's id.
    assert campaigns.channel_choice(doc, "aud-decor") == ("x", "scan", False)
    doc["preferences"]["memory_entries"] = [entry("channels.main", "linkedin: a guess")]
    assert campaigns.channel_choice(doc, "aud-decor") == ("instagram", "fallback", True)


def test_markets_proposal_says_when_the_channel_is_a_guess() -> None:
    doc = consultant()
    research(doc)["presets"] = {}
    research(doc)["audiences"][0]["where_they_are"] = "Slack groups"
    doc["preferences"]["memory_entries"] = []
    (opportunity,) = campaigns.market(doc).opportunities
    assert opportunity.proposed.model_dump() == {
        "channel": "instagram",
        "offer_ref": SVC_OFFER,
        "channel_source": "fallback",
        "channel_guess": True,
    }
    unchanged = copy.deepcopy(doc)
    campaigns.market(doc)
    assert doc == unchanged
