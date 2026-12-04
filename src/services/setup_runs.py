"""Phase 1 Setup Research Run service (logged-out 60-second participant demo).

Provides server-side, resumable, idempotent 6-step research runs for
``POST /api/v1/setup/runs`` and ``GET /api/v1/setup/runs/{run_id}`` (see
``docs/launch/EXPLEE_PARITY_DEC03.md`` Phase 1 and
``docs/launch/LOGGED_OUT_DEMO_DEC03.md``).

Zero paid Muse calls are made here:
- A real public shop URL runs the free deterministic ``scan_site_for_profile``
  for Step 1 (``[live]``) with SSRF guards and a tight timeout.
- Competitor benchmarks, price-gap snapshots, and fallback creative drafts use
  explicitly labelled ``[sample]`` (dated Nov 3, 2026) or ``[estimate]`` data
  with full provenance — never presenting saved snapshots as live or current.
"""

from __future__ import annotations

import asyncio
import copy
import re
import secrets
import threading
import time
from collections import OrderedDict
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from urllib.parse import urlparse

from src.api.intel import scan_url
from src.services.seller_profile import scan_site_for_profile

ShopType = Literal["fine_artist", "handmade_maker", "etsy_seller", "sample"]

SAMPLE_SNAPSHOT_DATE = "Nov 3, 2026"
SAMPLE_SHOP_URL = "https://www.artofsarabjitsingh.com/"
SAMPLE_SHOP_HOSTS = frozenset({"artofsarabjitsingh.com", "www.artofsarabjitsingh.com"})

# Default progressive pacing: ~1.5s per step (~9s total for 6 steps, comfortably under 60s
# while still letting the visitor watch every step complete with real logs & ETA).
STEP_DURATION_SECONDS = 1.5
TOTAL_STEPS = 6
RUN_TTL_SECONDS = 2 * 60 * 60
MAX_STORED_RUNS = 256
LIVE_SCAN_TIMEOUT_SECONDS = 8.0

SHOP_TYPE_PRESETS: dict[str, dict[str, str]] = {
    "fine_artist": {
        "label": "Fine artist",
        "creator_kind": "art",
        "business_type": "products",
        "default_url": SAMPLE_SHOP_URL,
        "default_sentence": (
            "Original fine art paintings and archival prints sold direct and via print-on-demand."
        ),
        "default_where_sell": "Direct website + print-on-demand (e.g. Pixels / Fine Art America)",
        "default_where_post": "Instagram, Facebook",
    },
    "handmade_maker": {
        "label": "Handmade maker",
        "creator_kind": "art",
        "business_type": "products",
        "default_url": "",
        "default_sentence": (
            "Small-batch handmade ceramics and functional home goods crafted in a home studio."
        ),
        "default_where_sell": "Own online shop + local craft markets",
        "default_where_post": "Instagram, Facebook, Pinterest",
    },
    "etsy_seller": {
        "label": "Etsy seller",
        "creator_kind": "art",
        "business_type": "products",
        "default_url": "",
        "default_sentence": (
            "Handmade giftable goods and custom pieces listed on Etsy for everyday buyers."
        ),
        "default_where_sell": "Etsy storefront + own links",
        "default_where_post": "Instagram, Pinterest, Facebook",
    },
    "sample": {
        "label": "Sample shop",
        "creator_kind": "art",
        "business_type": "products",
        "default_url": SAMPLE_SHOP_URL,
        "default_sentence": (
            "Sikh heritage paintings, calligraphy, and archival prints by Art of Sarabjit Singh."
        ),
        "default_where_sell": "artofsarabjitsingh.com, Pixels, Fine Art America, Saatchi Art",
        "default_where_post": "Instagram, Facebook",
    },
}

_LOCK = threading.RLock()
_RUNS: OrderedDict[str, dict[str, Any]] = OrderedDict()
_IDEMPOTENCY_INDEX: OrderedDict[str, str] = OrderedDict()


def reset_setup_runs_store() -> None:
    """Clear in-memory runs (for deterministic tests)."""
    with _LOCK:
        _RUNS.clear()
        _IDEMPOTENCY_INDEX.clear()


def _prune_expired(now_mono: float) -> None:
    expired_ids = [
        run_id for run_id, rec in _RUNS.items() if now_mono - rec["created_mono"] > RUN_TTL_SECONDS
    ]
    for run_id in expired_ids:
        _RUNS.pop(run_id, None)
    if expired_ids:
        expired_set = set(expired_ids)
        for key in [k for k, rid in _IDEMPOTENCY_INDEX.items() if rid in expired_set]:
            _IDEMPOTENCY_INDEX.pop(key, None)
    while len(_RUNS) > MAX_STORED_RUNS:
        oldest_id, _ = _RUNS.popitem(last=False)
        for key in [k for k, rid in _IDEMPOTENCY_INDEX.items() if rid == oldest_id]:
            _IDEMPOTENCY_INDEX.pop(key, None)


def _derive_shop_name(website_url: str, description: str, shop_type: str | None) -> str:
    if website_url:
        try:
            host = (urlparse(website_url).hostname or "").lower().removeprefix("www.")
            if host in SAMPLE_SHOP_HOSTS:
                return "Art of Sarabjit Singh"
            base = host.split(".")[0]
            if base:
                return " ".join(w.capitalize() for w in re.split(r"[-_]+", base) if w)
        except ValueError:
            pass
    clean_desc = description.strip()
    if clean_desc:
        words = [w.strip(".,!?;:\"'()") for w in clean_desc.split() if w.strip(".,!?;:\"'()")]
        if words:
            return " ".join(words[:5]).rstrip(".,;:")
    if shop_type and shop_type in SHOP_TYPE_PRESETS:
        return f"Your {SHOP_TYPE_PRESETS[shop_type]['label'].lower()} shop"
    return "Your shop"


def _sample_audiences() -> list[dict[str, Any]]:
    """Verified sample audiences from LOGGED_OUT_DEMO_DEC03.md (0–5 fit scores)."""
    return [
        {
            "id": "gift_buyers",
            "name": "Gift buyers",
            "fit_score": 4.6,
            "max_score": 5,
            "badge": "Best fit",
            "label": "[sample]",
            "pain": (
                "Want a meaningful cultural or housewarming gift under $50 that feels personal, "
                "not mass-produced."
            ),
            "reason": (
                "SikhiArt's lowest print starts at $59.99 [sample] (Nov 3, 2026); your $14–$22 "
                "Pixels prints [sample] own the accessible gift-ready tier."
            ),
            "channel": "Instagram + Facebook",
            "caption_variants": [
                {
                    "id": "gift_v1",
                    "label": "Gift-ready entry",
                    "hook": "A meaningful Sikh heritage print for their wall — starting at $14.",
                    "caption": (
                        "Looking for a housewarming or family gift that actually carries meaning? "
                        "Ek Onkar by Art of Sarabjit Singh starts at $14–$22 as an archival print "
                        "on Pixels [sample] — painted in the Bay Area and ready to frame. "
                        "Link in bio to see sizes."
                    ),
                    "hashtags": "#SikhArt #EkOnkar #MeaningfulGifts #ArchivalPrints #WallArtGift",
                },
                {
                    "id": "gift_v2",
                    "label": "Story behind the gift",
                    "hook": "One sacred word, painted by hand for a quiet corner of home.",
                    "caption": (
                        "Every Ek Onkar print begins as a hand-painted calligraphy piece by "
                        "Sarabjit Singh. Easy to frame for a new home, wedding, or Gurpurab gift "
                        "without gallery markups. Explore print sizes via our Pixels shop."
                    ),
                    "hashtags": (
                        "#EkOnkar #SikhHeritage #HousewarmingGift #CalligraphyArt #IndieArtist"
                    ),
                },
                {
                    "id": "gift_v3",
                    "label": "Direct invitation",
                    "hook": (
                        "Bring Ek Onkar into your home — prints from $14, "
                        "signed editions available."
                    ),
                    "caption": (
                        "From an accessible $14–$22 open print on Pixels to signed 18k gold-ink "
                        "editions [sample], Ek Onkar is ready for gifting or framing this week. "
                        "Tap the link in profile to compare sizes."
                    ),
                    "hashtags": "#ArtOfSarabjitSingh #SikhCalligraphy #HomeDecor #ArtPrints",
                },
            ],
        },
        {
            "id": "collectors",
            "name": "Collectors",
            "fit_score": 4.1,
            "max_score": 5,
            "badge": "High value",
            "label": "[sample]",
            "pain": (
                "Looking for museum-credible original calligraphy and signed limited editions "
                "with real provenance."
            ),
            "reason": (
                "72 catalogued works across 9 series [sample] plus exhibition provenance support "
                "$75–$900 direct signed editions [sample] alongside open prints."
            ),
            "channel": "Instagram + Direct website",
            "caption_variants": [
                {
                    "id": "coll_v1",
                    "label": "Exhibition provenance",
                    "hook": "Ek Onkar — hand-embellished with 18k gold ink, signed & numbered.",
                    "caption": (
                        "Part of Art of Sarabjit Singh's 72-work catalogue across 9 series "
                        "[sample]. This Ek Onkar edition pairs traditional calligraphy with "
                        "18k gold ink embellishment — available as direct signed editions "
                        "($75–$900 [sample]) or archival prints. Inquire via our website."
                    ),
                    "hashtags": "#FineArtCollector #SikhArt #SignedEdition #CalligraphyPainting",
                },
                {
                    "id": "coll_v2",
                    "label": "Studio craft close-up",
                    "hook": "Why collectors ask for the 18k gold-ink detail on Ek Onkar.",
                    "caption": (
                        "Each signed Ek Onkar edition is hand-embellished in the Bay Area studio "
                        "before numbering. Compare open prints and signed collector editions "
                        "directly at artofsarabjitsingh.com."
                    ),
                    "hashtags": "#ArtCollectors #GoldInk #OriginalArt #BayAreaArtist #SikhHeritage",
                },
                {
                    "id": "coll_v3",
                    "label": "Series spotlight",
                    "hook": "One of 9 series by Sarabjit Singh — built to live with for decades.",
                    "caption": (
                        "Collectors often start with Ek Onkar before exploring our full 72-work "
                        "archive [sample]. See framing views and edition availability through the "
                        "link in bio."
                    ),
                    "hashtags": "#FineArtPrints #CollectorRoom #ArtArchive #SikhCalligraphy",
                },
            ],
        },
        {
            "id": "heritage_community",
            "name": "Heritage & community",
            "fit_score": 3.9,
            "max_score": 5,
            "badge": "White-space gap",
            "label": "[sample]",
            "pain": (
                "Want authentic Sikh stories and empowering representation beyond standard "
                "warrior-only artwork."
            ),
            "reason": (
                "SikhiArt.com groups art by warriors and saints with no Empowering Women group "
                "(Nov 3, 2026 [sample]); your Empowering Women series stands out immediately."
            ),
            "channel": "Facebook + Instagram",
            "caption_variants": [
                {
                    "id": "her_v1",
                    "label": "Community & meaning",
                    "hook": (
                        "Art rooted in Sikh heritage — and stories every generation recognizes."
                    ),
                    "caption": (
                        "From Ek Onkar calligraphy to our Empowering Women series [sample], "
                        "every painting by Sarabjit Singh honors living Sikh history and values. "
                        "Share this with someone building a warm, grounded home."
                    ),
                    "hashtags": "#SikhHeritage #PunjabiArt #EkOnkar #EmpoweringWomen #CommunityArt",
                },
                {
                    "id": "her_v2",
                    "label": "Empowering Women bridge",
                    "hook": "Sikh heritage art isn't only battle scenes — meet our full 9 series.",
                    "caption": (
                        "We hear from families and educators looking for contemplative calligraphy "
                        "like Ek Onkar alongside our Empowering Women series [sample]. Explore all "
                        "9 series on Pixels or our website."
                    ),
                    "hashtags": "#SikhArt #EmpoweringWomen #SikhHistory #CulturalArt #FamilyHome",
                },
                {
                    "id": "her_v3",
                    "label": "Conversation starter",
                    "hook": "Which piece from our heritage collection would you hang first?",
                    "caption": (
                        "Ek Onkar is often the first painting families place in their entryway or "
                        "study. Tell us in the comments whether you gravitate toward calligraphy "
                        "or narrative history pieces — prints start at $14–$22 [sample]."
                    ),
                    "hashtags": "#SikhCommunity #EkOnkar #ArtDiscussion #HeritageHome",
                },
            ],
        },
    ]


def _tailored_audiences_for_custom(
    *,
    shop_name: str,
    focus_phrase: str,
    shop_type: str | None,
    top_item_title: str,
    top_item_price: str,
) -> list[dict[str, Any]]:
    """Deterministic audiences tailored to a custom link or one-sentence description.

    All scores carry ``[estimate]`` because no live buyer/competitor crawl has run yet.
    """
    item_ref = top_item_title or focus_phrase
    price_clause = f" ({top_item_price} [live])" if top_item_price else ""
    kind_label = SHOP_TYPE_PRESETS.get(shop_type or "", {}).get("label", "independent shop")

    return [
        {
            "id": "gift_buyers",
            "name": "Thoughtful gift buyers",
            "fit_score": 4.5,
            "max_score": 5,
            "badge": "Best fit",
            "label": "[estimate]",
            "pain": (
                f"Want a personal, memorable gift from a real {kind_label.lower()} "
                "without gambling on generic mass-market listings."
            ),
            "reason": (
                f"Estimated from your input ({focus_phrase}): clear maker story and an entry "
                "offer convert gift shoppers fastest on Instagram and Facebook."
            ),
            "channel": "Instagram + Facebook",
            "caption_variants": [
                {
                    "id": "c_gift_v1",
                    "label": "Gift-ready spotlight",
                    "hook": f"Made to gift, made to keep — {item_ref}{price_clause}.",
                    "caption": (
                        f"If you are looking for a thoughtful gift made by hand, start with "
                        f"{shop_name}. {focus_phrase} "
                        "Every piece is reviewed and packed by the maker. "
                        "Link in profile to browse."
                    ),
                    "hashtags": "#HandmadeGifts #ShopSmall #IndependentMaker #ThoughtfulGift",
                },
                {
                    "id": "c_gift_v2",
                    "label": "Behind the piece",
                    "hook": f"Why people pick {item_ref} when they want something personal.",
                    "caption": (
                        f"At {shop_name}, {focus_phrase} "
                        "We keep small batches so each order feels like it was chosen just for "
                        "them. Visit the link in bio to see what is ready this week."
                    ),
                    "hashtags": "#SmallBatch #MakerStory #GiftIdeas #SupportSmallBusiness",
                },
                {
                    "id": "c_gift_v3",
                    "label": "Simple invitation",
                    "hook": f"Ready to share this week from {shop_name}.",
                    "caption": (
                        f"Spotlight on {item_ref}{price_clause}: {focus_phrase} "
                        "Tap the link in our profile for details or send a message with any "
                        "questions."
                    ),
                    "hashtags": "#IndependentShop #CreativeBusiness #HandmadeWithCare",
                },
            ],
        },
        {
            "id": "repeat_collectors",
            "name": "Repeat fans & collectors",
            "fit_score": 4.1,
            "max_score": 5,
            "badge": "High loyalty",
            "label": "[estimate]",
            "pain": (
                "Want to see the craft, materials, and story behind each release before "
                "committing to a higher-tier piece."
            ),
            "reason": (
                "Process posts and close-up craft details build trust for higher-value orders "
                "without discounting."
            ),
            "channel": "Instagram + Newsletter / Website",
            "caption_variants": [
                {
                    "id": "c_coll_v1",
                    "label": "Craft & provenance",
                    "hook": f"A closer look at how {item_ref} comes together.",
                    "caption": (
                        f"Inside {shop_name}: {focus_phrase} "
                        "Here is the texture and finish up close before it heads out the door. "
                        "See the full collection via the link in profile."
                    ),
                    "hashtags": "#StudioProcess #MakerCraft #CollectHandmade #ArtisanMade",
                },
                {
                    "id": "c_coll_v2",
                    "label": "Signature work",
                    "hook": f"Built to last — spotlighting {item_ref}{price_clause}.",
                    "caption": (
                        f"Collectors and repeat buyers come to {shop_name} for work that feels "
                        f"unmistakably human. {focus_phrase} "
                        "Explore what is available now through our link in bio."
                    ),
                    "hashtags": "#SignatureWork #SlowMade #IndependentArtist #SmallStudio",
                },
                {
                    "id": "c_coll_v3",
                    "label": "Early preview",
                    "hook": f"Fresh from the studio at {shop_name}.",
                    "caption": (
                        f"Sharing an early look at {item_ref} before the rest of the batch goes "
                        f"up. {focus_phrase} Comment or visit our link to reserve yours."
                    ),
                    "hashtags": "#StudioUpdate #SmallBatchDrop #HandmadeCommunity",
                },
            ],
        },
        {
            "id": "everyday_discoverers",
            "name": "First-time discoverers",
            "fit_score": 3.8,
            "max_score": 5,
            "badge": "Reach growth",
            "label": "[estimate]",
            "pain": (
                "Scroll past polished ads unless a post quickly explains what you make and why "
                "it belongs in their space."
            ),
            "reason": (
                "A clear one-sentence introduction paired with one hero photo turns first-time "
                "viewers into profile clicks."
            ),
            "channel": "Instagram + Facebook + Pinterest",
            "caption_variants": [
                {
                    "id": "c_disc_v1",
                    "label": "Plain introduction",
                    "hook": f"Hi, we're {shop_name} — here is what we make.",
                    "caption": (
                        f"{focus_phrase} "
                        f"If you are new here, {item_ref}{price_clause} is the easiest place to "
                        "start. Browse the rest via the link in bio."
                    ),
                    "hashtags": "#MeetTheMaker #SmallBusinessOwner #CreativeStudio #ShopIndie",
                },
                {
                    "id": "c_disc_v2",
                    "label": "Question hook",
                    "hook": f"Where would you put {item_ref} in your space?",
                    "caption": (
                        f"We make work for people who care about the details: {focus_phrase} "
                        "Tell us what caught your eye — and find full details at the link in bio."
                    ),
                    "hashtags": "#HomeStyle #IndieCreator #CommunityFirst #Handmade",
                },
                {
                    "id": "c_disc_v3",
                    "label": "Entry-point invite",
                    "hook": f"One piece to start with from {shop_name}.",
                    "caption": (
                        f"New to {shop_name}? {focus_phrase} "
                        "Start with one piece, save this post for later, or visit our link in "
                        "profile when you are ready."
                    ),
                    "hashtags": "#StartHere #SmallShopLove #CreatorEconomy #HandmadeGoods",
                },
            ],
        },
    ]


def _sample_ranked_moves() -> list[dict[str, Any]]:
    return [
        {
            "id": "idea-1-empowering-women",
            "impact": "High impact",
            "label": "[sample]",
            "snapshot_date": SAMPLE_SNAPSHOT_DATE,
            "title": "Feature your Empowering Women series",
            "reason": (
                "SikhiArt.com groups its art by warriors and saints but has no group for women "
                "(Nov 3, 2026 [sample]). Post one Empowering Women piece and point people to that "
                "series on Pixels."
            ),
            "action_label": "Make this post",
            "href": "/today?workspace=sample&idea=idea-1-empowering-women",
        },
        {
            "id": "idea-2-entry-prints",
            "impact": "High impact",
            "label": "[sample]",
            "snapshot_date": SAMPLE_SNAPSHOT_DATE,
            "title": "Lead with your $14–$22 Pixels prints",
            "reason": (
                "SikhiArt's cheapest print is $59.99 (Nov 3, 2026 [sample]). Your $14–$22 Pixels "
                "prints undercut that entry price by $38, making the easiest first purchase."
            ),
            "action_label": "Make this post",
            "href": "/today?workspace=sample&idea=idea-2-entry-prints",
        },
        {
            "id": "idea-3-gift-ready",
            "impact": "Medium impact",
            "label": "[sample]",
            "snapshot_date": SAMPLE_SNAPSHOT_DATE,
            "title": "Make a gift-ready post",
            "reason": (
                "SikhiArt uses gift wording but has nothing under $59.99 (Nov 3, 2026 [sample]). "
                "Show one print as a thoughtful, accessible gift."
            ),
            "action_label": "Make this post",
            "href": "/today?workspace=sample&idea=idea-3-gift-ready",
        },
    ]


def _custom_ranked_moves(
    *, shop_name: str, top_item_title: str, has_live_items: bool
) -> list[dict[str, Any]]:
    item_label = top_item_title or f"your signature piece at {shop_name}"
    source_tag = "[live]" if has_live_items else "[estimate]"
    return [
        {
            "id": "custom-1-signature-post",
            "impact": "High impact",
            "label": source_tag,
            "snapshot_date": None,
            "title": f"Publish one story-led post featuring {item_label}",
            "reason": (
                "Lead with your clearest photo and one concrete sentence about how it is made — "
                "a live run will pair this with real competitor gaps from your own niche."
            ),
            "action_label": "Make this post",
            "href": "/today",
        },
        {
            "id": "custom-2-entry-offer",
            "impact": "High impact",
            "label": "[estimate]",
            "snapshot_date": SAMPLE_SNAPSHOT_DATE,
            "title": "Highlight your easiest first-time buy",
            "reason": (
                "In our Nov 3, 2026 sample benchmark ($14–$22 prints vs $60–$2,500 SikhiArt "
                "[sample]), leading with an approachable entry price unlocked gift buyers."
            ),
            "action_label": "Make this post",
            "href": "/today",
        },
        {
            "id": "custom-3-live-competitors",
            "impact": "Medium impact",
            "label": "[estimate]",
            "snapshot_date": None,
            "title": "Watch 3–4 similar sellers on your live account",
            "reason": (
                "A free account gives you 3 live Muse runs to check real competitors' listings, "
                "entry prices, and collection gaps in your exact market."
            ),
            "action_label": "Make this post",
            "href": "/welcome",
        },
    ]


def _price_gap_block() -> dict[str, Any]:
    """Exact Nov 3, 2026 sample price gap from index.html & LOGGED_OUT_DEMO_DEC03.md."""
    return {
        "label": "[sample]",
        "snapshot_date": SAMPLE_SNAPSHOT_DATE,
        "headline": "Your $14–$22 prints [sample] vs SikhiArt $60–$2,500 [sample]",
        "undercut_summary": "Entry price undercut by $38 [sample] (vs SikhiArt's $59.99 entry)",
        "bars": [
            {
                "name": "You · Pixels prints",
                "range_text": "$14–$22",
                "label": "[sample]",
                "left_pct": 5.9,
                "width_pct": 7.9,
                "is_you": True,
            },
            {
                "name": "Manjot S. Sachdeva",
                "range_text": "$14–$24",
                "label": "[sample]",
                "left_pct": 6.0,
                "width_pct": 9.7,
                "is_you": False,
            },
            {
                "name": "Gurinderpreet Kaur",
                "range_text": "$14–$50",
                "label": "[sample]",
                "left_pct": 5.7,
                "width_pct": 22.4,
                "is_you": False,
            },
            {
                "name": "SikhiArt.com (competitor range)",
                "range_text": "$60–$2,500",
                "label": "[sample]",
                "left_pct": 31.4,
                "width_pct": 65.4,
                "is_you": False,
            },
        ],
        "source_line": (
            "Public listing snapshots (Nov 3, 2026 [sample]): "
            "40 Manjot, 35 Gurinderpreet, and 39 SikhiArt prices. "
            "Gurdish Pannu sells originals with no USD prices listed. No invented precision."
        ),
    }


def _time_saved_estimate() -> dict[str, Any]:
    return {
        "value": "~12 hours saved",
        "label": "[estimate]",
        "working": (
            "Estimate, not measured: ~1.5 min per competitor page by hand "
            "(300 pages [sample] ≈ 7.5 h [estimate]), ~2.5 h [estimate] to write a brief, "
            "~2 h [estimate] to draft and design one post."
        ),
    }


def _formats_catalog() -> list[dict[str, Any]]:
    return [
        {
            "id": "feed_4x5",
            "label": "Feed 4:5",
            "dimensions": "1080×1350",
            "aspect_class": "is-feed-4x5",
            "sample_image": "/samples/ek_onkar_collector_room_live.webp",
            "sample_alt": "Ek Onkar 4:5 Instagram Feed sample creative in a collector room",
            "note": (
                "Instagram & Facebook Feed 4:5 (1080×1350) · Illustrative saved AI scene [sample]"
            ),
        },
        {
            "id": "story_9x16",
            "label": "Story 9:16",
            "dimensions": "1080×1920",
            "aspect_class": "is-story-9x16",
            "sample_image": "/samples/ek_onkar_collector_room_live.webp",
            "sample_alt": "Ek Onkar 9:16 Story vertical framing preview",
            "note": (
                "Instagram & Facebook Story 9:16 (1080×1920) · "
                "Leave space at top and bottom for link sticker"
            ),
        },
        {
            "id": "square_1x1",
            "label": "Square 1:1",
            "dimensions": "1080×1080",
            "aspect_class": "is-square-1x1",
            "sample_image": "/samples/ek_onkar_collector_room_live.webp",
            "sample_alt": "Ek Onkar 1:1 Square catalog framing preview",
            "note": "Square 1:1 (1080×1080) · Clean catalog preview for Facebook & cross-posting",
        },
    ]


async def create_setup_run(
    *,
    website_url: str = "",
    description: str = "",
    shop_type: ShopType | None = None,
    use_sample: bool = False,
    idempotency_key: str | None = None,
) -> tuple[dict[str, Any], bool]:
    """Create (or replay via idempotency key) a 6-step logged-out demo run.

    Returns ``(run_view, is_replay)``.
    """
    clean_url = website_url.strip()
    clean_desc = description.strip()
    clean_idem = (idempotency_key or "").strip()[:120]

    now_mono = time.monotonic()
    with _LOCK:
        _prune_expired(now_mono)
        if clean_idem and clean_idem in _IDEMPOTENCY_INDEX:
            existing_id = _IDEMPOTENCY_INDEX[clean_idem]
            existing = _RUNS.get(existing_id)
            if existing is not None:
                return _materialize_view(existing, instant=False, replay=True), True

    # Determine run mode: explicit sample, sample URL, real URL, or one-sentence no-website path.
    normalized_url = ""
    url_host = ""
    url_blocked = False
    if clean_url:
        try:
            normalized_url, url_host, url_blocked = scan_url(clean_url)
        except Exception:
            # Keep clean_url for display/carry-over even if non-resolvable/invalid host
            normalized_url = (
                clean_url
                if clean_url.startswith(("http://", "https://"))
                else f"https://{clean_url}"
            )
            url_host = (urlparse(normalized_url).hostname or "").lower()
            url_blocked = True

    is_sample_mode = bool(
        use_sample
        or shop_type == "sample"
        or (url_host and url_host in SAMPLE_SHOP_HOSTS)
        or (not clean_url and not clean_desc)
    )

    # Attempt free deterministic live scan ONLY for non-sample real public URLs.
    live_scan: dict[str, Any] = {
        "attempted": False,
        "succeeded": False,
        "blocked": url_blocked,
        "blocked_reason": "",
        "pages_read": 0,
        "items": [],
        "business_name": "",
        "about": "",
        "socials": [],
        "status_lines": [],
    }
    if not is_sample_mode and normalized_url and not url_blocked:
        live_scan["attempted"] = True
        creator_kind = SHOP_TYPE_PRESETS.get(shop_type or "", {}).get("creator_kind", "art")
        try:
            scan_res = await asyncio.wait_for(
                scan_site_for_profile(
                    normalized_url,
                    creator_kind=creator_kind,
                    business_type="products",
                ),
                timeout=LIVE_SCAN_TIMEOUT_SECONDS,
            )
            live_scan["blocked"] = bool(scan_res.blocked)
            live_scan["blocked_reason"] = str(scan_res.blocked_reason or "")
            live_scan["pages_read"] = int(scan_res.pages_read or 0)
            live_scan["items"] = list(scan_res.discovered_items or [])[:6]
            live_scan["business_name"] = str(scan_res.business_name or "").strip()
            live_scan["about"] = str((scan_res.story_about or {}).get("text") or "").strip()
            live_scan["socials"] = list(scan_res.social_links or [])
            live_scan["status_lines"] = list(scan_res.status_lines or [])
            live_scan["succeeded"] = bool(
                not scan_res.blocked and (scan_res.pages_read > 0 or scan_res.discovered_items)
            )
        except Exception:
            live_scan["blocked"] = True
            live_scan["blocked_reason"] = (
                "Could not read public pages in time; showing saved sample benchmarks instead."
            )

    run_id = secrets.token_urlsafe(18)
    created_dt = datetime.now(UTC)
    expires_dt = created_dt + timedelta(seconds=RUN_TTL_SECONDS)

    if is_sample_mode:
        record = _build_sample_run_record(
            run_id=run_id,
            created_dt=created_dt,
            expires_dt=expires_dt,
            created_mono=now_mono,
            website_url=normalized_url or SAMPLE_SHOP_URL,
            description=clean_desc,
            shop_type=shop_type or "sample",
        )
    else:
        record = _build_custom_run_record(
            run_id=run_id,
            created_dt=created_dt,
            expires_dt=expires_dt,
            created_mono=now_mono,
            website_url=normalized_url,
            description=clean_desc,
            shop_type=shop_type,
            live_scan=live_scan,
        )

    with _LOCK:
        _prune_expired(now_mono)
        _RUNS[run_id] = record
        if clean_idem:
            _IDEMPOTENCY_INDEX[clean_idem] = run_id

    return _materialize_view(record, instant=False, replay=False), False


def get_setup_run(run_id: str, *, instant: bool = False) -> dict[str, Any] | None:
    """Return current progress, ETA, steps, cards, dossier, and logs for a run."""
    now_mono = time.monotonic()
    with _LOCK:
        _prune_expired(now_mono)
        rec = _RUNS.get(run_id)
        if rec is None:
            return None
        return _materialize_view(rec, instant=instant, replay=False)


def update_setup_run_selection(
    run_id: str,
    *,
    audience_id: str | None = None,
    format_id: str | None = None,
    variant_index: int | None = None,
) -> dict[str, Any] | None:
    """Persist the visitor's chosen audience / format / variant on the server run."""
    with _LOCK:
        rec = _RUNS.get(run_id)
        if rec is None:
            return None
        sel = rec["selection"]
        if audience_id and any(a["id"] == audience_id for a in rec["dossier"]["audiences"]):
            sel["audience_id"] = audience_id
        if format_id and any(f["id"] == format_id for f in rec["dossier"]["first_post"]["formats"]):
            sel["format_id"] = format_id
        if variant_index is not None and 0 <= variant_index <= 2:
            sel["variant_index"] = variant_index
        return _materialize_view(rec, instant=True, replay=False)


def _build_sample_run_record(
    *,
    run_id: str,
    created_dt: datetime,
    expires_dt: datetime,
    created_mono: float,
    website_url: str,
    description: str,
    shop_type: str,
) -> dict[str, Any]:
    audiences = _sample_audiences()
    moves = _sample_ranked_moves()
    price_gap = _price_gap_block()
    time_saved = _time_saved_estimate()

    steps = [
        {
            "step_number": 1,
            "key": "reading_shop",
            "title": "Reading your shop",
            "data_source": "saved_sample",
            "source_label": "[sample]",
            "snapshot_date": SAMPLE_SNAPSHOT_DATE,
            "summary": (
                "Art of Sarabjit Singh: 72 works [sample], 9 series [sample] "
                f"(saved snapshot, {SAMPLE_SNAPSHOT_DATE})."
            ),
            "logs": [
                (
                    f"Loaded saved sample catalog ({SAMPLE_SNAPSHOT_DATE} [sample]): "
                    "artofsarabjitsingh.com"
                ),
                "Found 72 works [sample] across 9 series [sample]",
                (
                    "Detected Pixels print range $14–$22 [sample] and "
                    "signed editions $75–$900 [sample]"
                ),
            ],
        },
        {
            "step_number": 2,
            "key": "finding_competitors",
            "title": "Finding similar sellers",
            "data_source": "saved_sample",
            "source_label": "[sample]",
            "snapshot_date": SAMPLE_SNAPSHOT_DATE,
            "summary": (
                "4 competitors [sample], 300 pages read [sample] "
                f"({SAMPLE_SNAPSHOT_DATE}): SikhiArt.com, Fine Art America, Pixels, Saatchi Art."
            ),
            "logs": [
                f"Loaded 4 tracked competitors ({SAMPLE_SNAPSHOT_DATE} [sample])",
                "Reviewed 300 public pages [sample] across SikhiArt.com, FAA, Pixels, Saatchi Art",
                "Spotted 2 new listings at SikhiArt in the 30 days before Nov 3, 2026 [sample]",
            ],
        },
        {
            "step_number": 3,
            "key": "spotting_price_gap",
            "title": "Spotting the price gap",
            "data_source": "saved_sample",
            "source_label": "[sample]",
            "snapshot_date": SAMPLE_SNAPSHOT_DATE,
            "summary": (
                "Your $14–$22 prints [sample] vs SikhiArt $60–$2,500 [sample]. "
                "Entry price undercut by $38 [sample]."
            ),
            "logs": [
                (
                    "Compared 40 Manjot, 35 Gurinderpreet, and 39 SikhiArt prices "
                    "(Nov 3, 2026 [sample])"
                ),
                "Your $14–$22 Pixels prints undercut SikhiArt's $59.99 entry by $38 [sample]",
            ],
        },
        {
            "step_number": 4,
            "key": "picking_audience",
            "title": "Picking your audience",
            "data_source": "saved_sample",
            "source_label": "[sample]",
            "snapshot_date": SAMPLE_SNAPSHOT_DATE,
            "summary": (
                "3 audiences scored 0–5 [sample]: Gift buyers 4.6/5 (best fit), "
                "Collectors 4.1/5, Heritage & community 3.9/5."
            ),
            "logs": [
                "Scored Gift buyers 4.6/5 [sample] — strong sub-$50 entry fit",
                "Scored Collectors 4.1/5 [sample] — 9 series & signed editions",
                "Scored Heritage & community 3.9/5 [sample] — Empowering Women gap",
            ],
        },
        {
            "step_number": 5,
            "key": "drafting_first_post",
            "title": "Drafting your first post",
            "data_source": "saved_sample",
            "source_label": "[sample]",
            "snapshot_date": SAMPLE_SNAPSHOT_DATE,
            "summary": (
                "Ek Onkar staged in a collector room [sample]. "
                "3 caption variants × 3 formats (Feed 4:5, Story 9:16, Square 1:1)."
            ),
            "logs": [
                "Paired original Ek Onkar artwork with illustrative collector room scene [sample]",
                (
                    "Prepared 3 caption variants per audience — "
                    "ready for human review (nothing posted)"
                ),
            ],
        },
        {
            "step_number": 6,
            "key": "ranking_next_move",
            "title": "Ranking your next move",
            "data_source": "saved_sample",
            "source_label": "[sample]",
            "snapshot_date": SAMPLE_SNAPSHOT_DATE,
            "summary": (
                "Top move: Feature Empowering Women series [sample], "
                "then lead with your $14–$22 starter print [sample]."
            ),
            "logs": [
                "Ranked Empowering Women series #1 (High impact [sample]) — absent at SikhiArt",
                "Ranked $14–$22 Pixels print #2 (High impact [sample]) — $38 entry undercut",
            ],
        },
    ]

    dossier = {
        "is_sample": True,
        "snapshot_date": SAMPLE_SNAPSHOT_DATE,
        "shop_card": {
            "name": "Art of Sarabjit Singh",
            "label": "[sample]",
            "snapshot_date": SAMPLE_SNAPSHOT_DATE,
            "website_url": SAMPLE_SHOP_URL,
            "what_you_sell": (
                "Sikh heritage paintings, calligraphy, signed 18k gold-ink editions, "
                "and archival prints."
            ),
            "where_you_sell": "artofsarabjitsingh.com, Pixels, Fine Art America, Saatchi Art",
            "where_you_post": "Instagram, Facebook",
            "stats": [
                {
                    "value": "72 works",
                    "label": "[sample]",
                    "detail": f"Catalog ({SAMPLE_SNAPSHOT_DATE})",
                },
                {"value": "9 series", "label": "[sample]", "detail": "Named collections"},
                {
                    "value": "4 competitors",
                    "label": "[sample]",
                    "detail": "300 pages read (Nov 3, 2026)",
                },
                {
                    "value": "$14–$22 vs $60–$2,500",
                    "label": "[sample]",
                    "detail": "Pixels prints vs SikhiArt",
                },
            ],
            "time_saved": time_saved,
        },
        "audiences": audiences,
        "price_gap": price_gap,
        "first_post": {
            "item_title": "Ek Onkar",
            "label": "[sample]",
            "snapshot_date": SAMPLE_SNAPSHOT_DATE,
            "image_url": "/samples/ek_onkar_collector_room_live.webp",
            "original_image_url": "/samples/ek_onkar_original.jpg",
            "image_caption": (
                "Ek Onkar — Illustrative saved AI collector room scene "
                "paired with original artwork [sample]"
            ),
            "formats": _formats_catalog(),
            "default_audience_id": "gift_buyers",
            "default_format_id": "feed_4x5",
            "approval_note": (
                "Nothing is posted for you. Copy the caption, download the image, "
                "and post from your own account."
            ),
        },
        "ranked_moves": moves,
        "live_next": {
            "snapshot_date": SAMPLE_SNAPSHOT_DATE,
            "paragraph": (
                f"This demo used saved sample outputs from {SAMPLE_SNAPSHOT_DATE} for Art of "
                "Sarabjit Singh. A live run on your free account re-checks your own competitors' "
                "public pages, spots their latest listings and prices, and drafts this week's "
                "posts from your own products."
            ),
            "stays_sample": [
                f"Saved Art of Sarabjit Singh catalog (72 works, 9 series, {SAMPLE_SNAPSHOT_DATE})",
                f"Saved competitor snapshots (4 sellers, 300 pages, {SAMPLE_SNAPSHOT_DATE})",
                "Illustrative Ek Onkar collector-room scene & sample copy variants",
                "~12 hours saved time estimate (arithmetic estimate, not measured)",
            ],
            "goes_live": [
                "Reading your own shop URL and product photos (free deterministic scan)",
                "Checking your chosen competitors' current public pages & prices",
                "Drafting this week's posts & scenes from your own products (3 free live runs)",
                "Saving drafts, audiences, and logged results to your private account",
            ],
        },
        "conversion": {
            "headline": "Run this on your shop.",
            "copy": (
                "Free account. 3 live Muse runs on your own products. No card. "
                "Your shop link and audience pick carry over — you do not retype them."
            ),
            "primary_label": "Create a free account",
            "secondary_label": "Keep exploring the sample",
        },
    }

    return {
        "run_id": run_id,
        "mode": "sample",
        "created_at": created_dt.isoformat(),
        "expires_at": expires_dt.isoformat(),
        "created_mono": created_mono,
        "input": {
            "website_url": website_url,
            "description": description,
            "shop_type": shop_type,
            "use_sample": True,
        },
        "selection": {
            "audience_id": "gift_buyers",
            "format_id": "feed_4x5",
            "variant_index": 0,
        },
        "steps": steps,
        "dossier": dossier,
    }


def _build_custom_run_record(
    *,
    run_id: str,
    created_dt: datetime,
    expires_dt: datetime,
    created_mono: float,
    website_url: str,
    description: str,
    shop_type: ShopType | None,
    live_scan: dict[str, Any],
) -> dict[str, Any]:
    preset = SHOP_TYPE_PRESETS.get(shop_type or "", SHOP_TYPE_PRESETS["handmade_maker"])
    shop_name = live_scan["business_name"] or _derive_shop_name(website_url, description, shop_type)
    items = live_scan["items"]
    has_live = bool(live_scan["succeeded"])
    top_item = items[0] if items else {}
    top_item_title = str(top_item.get("title") or "").strip()
    top_item_price = str(top_item.get("price") or "").strip()
    top_item_img = str(top_item.get("image") or "").strip()

    focus_phrase = (
        description
        or live_scan["about"][:220]
        or (
            f"Featuring {top_item_title} and original studio work."
            if top_item_title
            else preset["default_sentence"]
        )
    )
    where_sell = website_url or preset["default_where_sell"]
    socials = [s.get("platform", "").title() for s in live_scan["socials"] if s.get("platform")]
    where_post = ", ".join(dict.fromkeys(socials)) if socials else preset["default_where_post"]

    audiences = _tailored_audiences_for_custom(
        shop_name=shop_name,
        focus_phrase=focus_phrase,
        shop_type=shop_type,
        top_item_title=top_item_title,
        top_item_price=top_item_price,
    )
    moves = _custom_ranked_moves(
        shop_name=shop_name, top_item_title=top_item_title, has_live_items=has_live
    )
    price_gap = _price_gap_block()
    time_saved = _time_saved_estimate()

    if has_live:
        step1_source = "live"
        step1_label = "[live]"
        step1_summary = (
            f"Read {live_scan['pages_read']} public page(s) [live] on {shop_name}; "
            f"found {len(items)} item(s) [live]"
            + (f" starting with {top_item_title}." if top_item_title else ".")
        )
        step1_logs = live_scan["status_lines"] or [
            f"Read {live_scan['pages_read']} public page(s) [live] at {website_url}",
            f"Detected {len(items)} item(s) [live] for {shop_name}",
        ]
    elif website_url:
        step1_source = "estimate"
        step1_label = "[estimate]"
        step1_summary = (
            f"Saved your link ({website_url}). Automated reading was blocked or unavailable — "
            "using your link & shop type [estimate] for this preview."
        )
        step1_logs = [
            (
                f"Checked {website_url}: "
                f"{live_scan['blocked_reason'] or 'site blocks automated reading'}"
            ),
            f"Prepared preview for {shop_name} using your shop type [estimate]",
        ]
    else:
        step1_source = "estimate"
        step1_label = "[estimate]"
        step1_summary = (
            f"Parsed your one-sentence description [estimate] for {shop_name} — no website needed."
        )
        step1_logs = [
            "No website provided — parsed your one-sentence description [estimate]",
            f"Identified focus: {focus_phrase[:120]}",
        ]

    steps = [
        {
            "step_number": 1,
            "key": "reading_shop",
            "title": "Reading your shop",
            "data_source": step1_source,
            "source_label": step1_label,
            "snapshot_date": None,
            "summary": step1_summary,
            "logs": step1_logs,
        },
        {
            "step_number": 2,
            "key": "finding_competitors",
            "title": "Finding similar sellers",
            "data_source": "saved_sample",
            "source_label": "[sample]",
            "snapshot_date": SAMPLE_SNAPSHOT_DATE,
            "summary": (
                f"Showing saved sample benchmark ({SAMPLE_SNAPSHOT_DATE} [sample]): "
                "4 competitors [sample], 300 pages read [sample]. "
                "Live competitor lookup runs after free signup."
            ),
            "logs": [
                (
                    f"Demo uses saved {SAMPLE_SNAPSHOT_DATE} competitor benchmark [sample] "
                    "(0 live runs used)"
                ),
                "Sample reference: 4 competitors [sample], 300 pages read [sample]",
            ],
        },
        {
            "step_number": 3,
            "key": "spotting_price_gap",
            "title": "Spotting the price gap",
            "data_source": "saved_sample",
            "source_label": "[sample]",
            "snapshot_date": SAMPLE_SNAPSHOT_DATE,
            "summary": (
                f"Sample price-gap illustration ({SAMPLE_SNAPSHOT_DATE} [sample]): "
                "$14–$22 entry prints [sample] vs SikhiArt $60–$2,500 [sample] "
                "($38 undercut [sample])."
            ),
            "logs": [
                f"Loaded sample price-gap benchmark ({SAMPLE_SNAPSHOT_DATE} [sample])",
                (
                    "Your own price gap computes once live competitor pages "
                    "are checked on a free account"
                ),
            ],
        },
        {
            "step_number": 4,
            "key": "picking_audience",
            "title": "Picking your audience",
            "data_source": "estimate",
            "source_label": "[estimate]",
            "snapshot_date": None,
            "summary": (
                "3 tailored audiences scored 0–5 [estimate]: "
                "Thoughtful gift buyers 4.5/5 (best fit), "
                "Repeat fans & collectors 4.1/5, First-time discoverers 3.8/5."
            ),
            "logs": [
                f"Drafted 3 audience fits [estimate] from your input for {shop_name}",
                "Click any audience card below to switch your post caption immediately",
            ],
        },
        {
            "step_number": 5,
            "key": "drafting_first_post",
            "title": "Drafting your first post",
            "data_source": "estimate",
            "source_label": "[estimate]",
            "snapshot_date": None,
            "summary": (
                f"Drafted 3 caption variants [estimate] for {top_item_title or shop_name} "
                "across Feed 4:5, Story 9:16, and Square 1:1."
            ),
            "logs": [
                f"Prepared 3 caption variants per audience [estimate] for {shop_name}",
                (
                    "Preview image uses illustrative sample staging [sample] "
                    "until you upload your photo"
                ),
            ],
        },
        {
            "step_number": 6,
            "key": "ranking_next_move",
            "title": "Ranking your next move",
            "data_source": "estimate",
            "source_label": "[estimate]",
            "snapshot_date": None,
            "summary": (
                f"Top move: Publish one story-led post for {top_item_title or shop_name} "
                f"{'[live]' if has_live else '[estimate]'}, then watch 3–4 similar sellers."
            ),
            "logs": [
                "Ranked 3 next moves ready for your review (nothing is posted automatically)",
            ],
        },
    ]

    stats = [
        {
            "value": f"{len(items)} items" if has_live else "1-sentence brief",
            "label": "[live]" if has_live else "[estimate]",
            "detail": f"{live_scan['pages_read']} pages read"
            if has_live
            else "No website required",
        },
        {
            "value": top_item_price or "Your pricing",
            "label": "[live]" if top_item_price else "[estimate]",
            "detail": "Detected on site" if top_item_price else "Confirm in free setup",
        },
        {
            "value": "4 competitors",
            "label": "[sample]",
            "detail": f"300 pages benchmark ({SAMPLE_SNAPSHOT_DATE})",
        },
        {
            "value": "$14–$22 vs $60–$2,500",
            "label": "[sample]",
            "detail": f"Sample price-gap format ({SAMPLE_SNAPSHOT_DATE})",
        },
    ]

    formats = _formats_catalog()
    post_image = (
        top_item_img
        if top_item_img.startswith("https://")
        else "/samples/ek_onkar_collector_room_live.webp"
    )
    post_image_caption = (
        f"Photo read from {shop_name} [live]"
        if top_item_img.startswith("https://")
        else "Illustrative saved sample scene [sample] — upload your own photo in Create"
    )
    if top_item_img.startswith("https://"):
        for fmt in formats:
            fmt["sample_image"] = top_item_img
            fmt["sample_alt"] = f"{top_item_title or shop_name} {fmt['label']} preview"

    dossier = {
        "is_sample": False,
        "snapshot_date": SAMPLE_SNAPSHOT_DATE,
        "shop_card": {
            "name": shop_name,
            "label": "[live]" if has_live else "[estimate]",
            "snapshot_date": None,
            "website_url": website_url,
            "what_you_sell": focus_phrase,
            "where_you_sell": where_sell,
            "where_you_post": where_post,
            "stats": stats,
            "time_saved": time_saved,
        },
        "audiences": audiences,
        "price_gap": price_gap,
        "first_post": {
            "item_title": top_item_title or shop_name,
            "label": "[live]" if has_live else "[estimate]",
            "snapshot_date": None,
            "image_url": post_image,
            "original_image_url": top_item_img
            if top_item_img.startswith("https://")
            else "/samples/ek_onkar_original.jpg",
            "image_caption": post_image_caption,
            "formats": formats,
            "default_audience_id": "gift_buyers",
            "default_format_id": "feed_4x5",
            "approval_note": (
                "Nothing is posted for you. Copy the caption, download the image, "
                "and post from your own account."
            ),
        },
        "ranked_moves": moves,
        "live_next": {
            "snapshot_date": SAMPLE_SNAPSHOT_DATE,
            "paragraph": (
                "This preview used "
                + ("a live public-page read of your shop plus " if has_live else "")
                + f"saved competitor benchmarks from {SAMPLE_SNAPSHOT_DATE} [sample] "
                + "and deterministic estimates [estimate] (0 live Muse runs used). "
                + "A live run on your free account checks your own competitors' current "
                + "listings and prices, scores audiences from your real market, and drafts "
                + "this week's posts from your own products."
            ),
            "stays_sample": [
                (
                    "Competitor watchlist & price-gap benchmark "
                    f"(4 sellers, 300 pages, {SAMPLE_SNAPSHOT_DATE} [sample])"
                ),
                (
                    "Illustrative staging photo [sample] unless your site returned "
                    "a public product image"
                ),
                "~12 hours saved time estimate [estimate] (arithmetic estimate, not measured)",
            ],
            "goes_live": [
                (
                    f"Your shop link ({website_url or 'or one-sentence brief'}) "
                    "carried straight into /welcome"
                ),
                "Live checks of 3–4 competitors in your exact niche",
                "3 free live Muse runs on your own products (no card required)",
                "Saved drafts, audience choices, and logged post outcomes in your private account",
            ],
        },
        "conversion": {
            "headline": "Run this on your shop.",
            "copy": (
                "Free account. 3 live Muse runs on your own products. No card. "
                "Your shop link and audience pick carry over — you do not retype them."
            ),
            "primary_label": "Create a free account",
            "secondary_label": "Keep exploring the sample",
        },
    }

    return {
        "run_id": run_id,
        "mode": "live_step1"
        if has_live
        else ("description" if not website_url else "fallback_url"),
        "created_at": created_dt.isoformat(),
        "expires_at": expires_dt.isoformat(),
        "created_mono": created_mono,
        "input": {
            "website_url": website_url,
            "description": description,
            "shop_type": shop_type or "",
            "use_sample": False,
        },
        "selection": {
            "audience_id": "gift_buyers",
            "format_id": "feed_4x5",
            "variant_index": 0,
        },
        "steps": steps,
        "dossier": dossier,
    }


def _materialize_view(record: dict[str, Any], *, instant: bool, replay: bool) -> dict[str, Any]:
    elapsed = max(0.0, time.monotonic() - record["created_mono"])
    if instant:
        completed_count = TOTAL_STEPS
    else:
        # Step 1 completes immediately; remaining steps tick every STEP_DURATION_SECONDS.
        completed_count = min(TOTAL_STEPS, 1 + int(elapsed // STEP_DURATION_SECONDS))

    steps_out: list[dict[str, Any]] = []
    logs_out: list[str] = []
    for idx, step in enumerate(record["steps"], start=1):
        if idx <= completed_count:
            status = "completed"
            logs_out.extend(step["logs"])
        elif idx == completed_count + 1:
            status = "running"
        else:
            status = "pending"
        steps_out.append({**copy.deepcopy(step), "status": status})

    done = completed_count >= TOTAL_STEPS
    remaining_steps = max(0, TOTAL_STEPS - completed_count)
    eta_seconds = 0 if done else max(1, int(round(remaining_steps * STEP_DURATION_SECONDS)))
    progress_pct = int(round((completed_count / TOTAL_STEPS) * 100))

    cards = [
        {"id": "shop_card", "ready": completed_count >= 1},
        {"id": "competitors", "ready": completed_count >= 2},
        {"id": "price_gap", "ready": completed_count >= 3},
        {"id": "audiences", "ready": completed_count >= 4},
        {"id": "first_post", "ready": completed_count >= 5},
        {"id": "ranked_moves", "ready": completed_count >= 6},
    ]

    return {
        "run_id": record["run_id"],
        "status": "completed" if done else "running",
        "mode": record["mode"],
        "idempotent_replay": replay,
        "progress_pct": progress_pct,
        "eta_seconds": eta_seconds,
        "current_step": min(TOTAL_STEPS, completed_count + (0 if done else 1)),
        "completed_steps": completed_count,
        "total_steps": TOTAL_STEPS,
        "created_at": record["created_at"],
        "expires_at": record["expires_at"],
        "input": copy.deepcopy(record["input"]),
        "selection": copy.deepcopy(record["selection"]),
        "steps": steps_out,
        "cards": cards,
        "logs": logs_out,
        "dossier": copy.deepcopy(record["dossier"]),
    }
