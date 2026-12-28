"""Dec 26 (Nav): a link the seller or visitor types is always kept. We skip a place to share only
when we pick a link ourselves.

Sellers whose buyers act on social media (Instagram DM orders, a TikTok or Facebook shop,
WhatsApp orders) were blocked: their own Instagram link was dropped. The rule came from the Dec 23
bug where automatic picks sent buyers to the forum a post was shared in, and that protection
stays: the offer page, a shop link and an earlier post's link we picked still skip venue hosts and
saved places. Only a link the seller set in Create (`destination_source: "seller"`, which Create
sends with the link) is carried to the next draft as is.

Synthetic fixtures only: no network, no model call, no account. The browser side is
tests/test_typed_links_e2e.py.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from src.models.campaigns import CampaignPostUpdateRequest, DestinationCreateRequest
from src.services import campaigns
from tests.test_campaigns import OWNER, SAME_ORIGIN, client, server  # noqa: F401

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "campaigns"
STATIC = ROOT / "src" / "api" / "static"
ART = "cmp_a1b2c3d4e5f6"
OFFER_PAGE = "https://saffronclay.test/shop"  # the art fixture's offer page
SHOP = "https://saffronclay.test"  # its saved shop link
FORUM = "https://forum.test/rules"
SELLER_LINKS = [
    "https://www.instagram.com/saffronclay/",
    "https://m.facebook.com/saffronclay",
    "https://www.tiktok.com/@saffronclay",
    "https://www.whatsapp.com/catalog/saffronclay",
    "https://www.meetup.com/saffron-clay-club/",
]


def fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.json").read_text())


def day(n: int) -> datetime:
    """Posting times after every fixture post, one day apart, so the latest post is clear."""
    return datetime(2099, 1, n, tzinfo=UTC)


def save_place(doc: dict[str, Any], url: str = FORUM) -> dict[str, Any]:
    doc, _, _ = campaigns.add_destination(doc, ART, DestinationCreateRequest(url=url))
    return doc


def posted_with(
    doc: dict[str, Any], changes: dict[str, Any], *, n: int = 1
) -> tuple[dict[str, Any], dict[str, Any]]:
    """The campaign's next draft, changed as `changes` says, then posted."""
    doc, draft, _ = campaigns.create_post(doc, ART, f"request{n:03}")
    doc, post, _ = campaigns.update_post(
        doc, ART, draft["id"], {**changes, "status": "posted"}, now=day(n)
    )
    return doc, post


def next_draft(doc: dict[str, Any], n: int = 9) -> dict[str, Any]:
    _, draft, _ = campaigns.create_post(doc, ART, f"request{n:03}")
    return draft


def link(draft: dict[str, Any]) -> tuple[str, str]:
    return draft["destination_url"], draft["destination_source"]


def typed(url: str) -> dict[str, str]:
    """What Create sends when the seller typed the link or changed it in Edit details."""
    return {"destination_url": url, "destination_source": "seller"}


# ---------- (c) the next draft carries a link the seller typed ----------


@pytest.mark.parametrize("url", SELLER_LINKS)
def test_the_next_draft_carries_a_venue_link_the_seller_typed(url: str) -> None:
    doc, first = posted_with(fixture("art"), typed(url))
    assert link(first) == (url, "seller")
    doc, second = posted_with(doc, {}, n=2)
    assert link(second) == (url, "seller")
    # Posted as it was, it stays the seller's link on the draft after that too.
    assert link(next_draft(doc)) == (url, "seller")


def test_a_saved_place_to_share_the_seller_typed_is_carried_too() -> None:
    doc = save_place(fixture("art"))
    doc, _ = posted_with(doc, typed(FORUM))
    assert link(next_draft(doc)) == (FORUM, "seller")


@pytest.mark.parametrize(
    "url",
    [
        "https://checkout.test/#/shop/buy",
        "https://checkout.test/?ref=a%2Fb#/shop/buy?item=red%20mug&qty=2",
        "https://checkout.test/#".ljust(campaigns.MAX_DESTINATION_URL, "a"),
    ],
)
def test_seller_checkout_route_survives_save_resave_and_next_draft(url: str) -> None:
    doc, draft, _ = campaigns.create_post(fixture("art"), ART, "request001")
    doc, saved, _ = campaigns.update_post(doc, ART, draft["id"], typed(url))
    assert link(saved) == (url, "seller")
    # A later save may send the same address without repeating who typed it.
    doc, same, changed = campaigns.update_post(doc, ART, draft["id"], {"destination_url": url})
    assert not changed and link(same) == (url, "seller")
    doc, _, _ = campaigns.update_post(doc, ART, draft["id"], {"status": "posted"}, now=day(1))
    assert link(next_draft(doc)) == (url, "seller")


@pytest.mark.parametrize(
    ("url", "detail"),
    [
        ("https://checkout.test/#/buy\nnow", campaigns.BAD_DESTINATION),
        ("https://localhost/#/buy", campaigns.BAD_DESTINATION),
        ("https://checkout.test:bad/#/buy", campaigns.BAD_DESTINATION),
        ("https://checkout.test/#" + "a" * 500, campaigns.TOO_LONG),
        ("https://checkout.test/#" + "買" * 60, campaigns.TOO_LONG),
    ],
)
def test_invalid_seller_checkout_is_refused_and_never_carried(url: str, detail: str) -> None:
    doc, draft, _ = campaigns.create_post(fixture("art"), ART, "request001")
    with pytest.raises(campaigns.CampaignError) as err:
        campaigns.update_post(doc, ART, draft["id"], typed(url))
    assert err.value.status_code == 422 and err.value.detail == detail
    doc, _ = posted_with(fixture("art"), typed(SELLER_LINKS[0]))
    doc["campaign_posts"][-1]["destination_url"] = url
    assert link(next_draft(doc)) == (OFFER_PAGE, "offer")


def test_seller_fragment_with_invalid_unicode_is_refused_before_storage() -> None:
    with pytest.raises(campaigns.CampaignError) as err:
        campaigns.clean_seller_url("https://checkout.test/#/buy\ud800")
    assert err.value.status_code == 422 and err.value.detail == campaigns.BAD_DESTINATION


def test_automatic_candidates_and_saved_places_still_ignore_fragments() -> None:
    doc, _ = posted_with(fixture("art"), {})
    page = "https://checkout.test/?ref=shop"
    doc["campaign_posts"][-1].update(destination_url=page + "#/buy", destination_source="offer")
    assert link(next_draft(doc)) == (page, "previous_post")
    assert link(next_draft(save_place(doc, page + "#/share"))) == (OFFER_PAGE, "offer")


def test_the_seller_link_of_the_post_that_went_out_last_wins() -> None:
    doc, _ = posted_with(fixture("art"), typed(SELLER_LINKS[0]))
    # The next post carries it, and the seller types another link there.
    doc, _ = posted_with(doc, typed(SELLER_LINKS[1]), n=2)
    assert link(next_draft(doc)) == (SELLER_LINKS[1], "seller")


def test_a_seller_link_on_an_earlier_post_never_outranks_the_last_post() -> None:
    doc, _ = posted_with(fixture("art"), typed(SELLER_LINKS[0]))
    # A setup post that went out after it, with no link of its own: our pick comes next.
    campaigns.research(doc)["first_posts"][1].update(posted=True, posted_at=day(3).isoformat())
    assert link(next_draft(doc)) == (OFFER_PAGE, "offer")


@pytest.mark.parametrize(
    "planted",
    ["javascript:alert(1)", "http://127.0.0.1/shop", "https://localhost/shop", "ftp://x.test/a"],
)
def test_a_seller_link_is_still_only_a_clean_public_address(planted: str) -> None:
    doc, _ = posted_with(fixture("art"), typed(SELLER_LINKS[0]))
    doc["campaign_posts"][-1]["destination_url"] = planted  # stored data is never trusted blindly
    assert link(next_draft(doc)) == (OFFER_PAGE, "offer")


def test_a_link_the_seller_cleared_gives_way_to_a_link_we_pick() -> None:
    doc, first = posted_with(fixture("art"), typed(""))
    assert link(first) == ("", "seller")
    assert link(next_draft(doc)) == (OFFER_PAGE, "offer")


def test_the_marker_is_recorded_only_with_a_link_and_only_as_seller() -> None:
    doc, draft, _ = campaigns.create_post(fixture("art"), ART, "request001")
    assert link(draft) == (OFFER_PAGE, "offer")
    # On its own the marker changes nothing.
    same_doc, same, changed = campaigns.update_post(
        doc, ART, draft["id"], {"destination_source": "seller"}
    )
    assert not changed and same == draft and same_doc is doc
    # Another value is not the marker (the route refuses it outright: see below).
    _, post, _ = campaigns.update_post(
        doc, ART, draft["id"], {"destination_url": FORUM, "destination_source": "offer"}
    )
    assert link(post) == (FORUM, "edited")
    # The same link without the marker keeps who set it.
    _, post, changed = campaigns.update_post(doc, ART, draft["id"], {"destination_url": OFFER_PAGE})
    assert not changed and link(post) == (OFFER_PAGE, "offer")
    # The same link with the marker becomes the seller's.
    _, post, _ = campaigns.update_post(
        doc, ART, draft["id"], {"destination_url": OFFER_PAGE, "destination_source": "seller"}
    )
    assert link(post) == (OFFER_PAGE, "seller")
    assert "destination_source" in CampaignPostUpdateRequest.model_fields


@pytest.mark.parametrize("url", [SELLER_LINKS[0], "https://checkout.test/#/shop/buy?qty=2"])
def test_the_route_stores_the_marker_and_refuses_any_other_value(
    server: dict[str, Any],  # noqa: F811
    url: str,
) -> None:
    doc, draft, _ = campaigns.create_post(server["doc"], ART, "request001")
    server["doc"] = doc
    path = f"/api/v1/campaigns/{ART}/posts/{draft['id']}"
    body = {"expected_owner": OWNER}
    with client() as c:
        for bad in ("offer", "previous_post", "SELLER", "", 1):
            refused = c.patch(
                path,
                json={
                    **body,
                    "expected_version": 7,
                    "destination_url": FORUM,
                    "destination_source": bad,
                },
                headers=SAME_ORIGIN,
            )
            assert refused.status_code == 422, (bad, refused.text)
        assert server["saves"] == []
        marked = c.patch(
            path,
            json={**body, "expected_version": 7, **typed(url)},
            headers=SAME_ORIGIN,
        )
        assert marked.status_code == 200, marked.text
        assert link(marked.json()["post"]) == (url, "seller")
        unmarked = c.patch(
            path,
            json={
                **body,
                "expected_version": 8,
                "destination_url": "https://saffronclay.test/mugs",
            },
            headers=SAME_ORIGIN,
        )
        assert unmarked.status_code == 200, unmarked.text
        assert link(unmarked.json()["post"]) == ("https://saffronclay.test/mugs", "edited")
    assert len(server["saves"]) == 2
    assert server["doc"]["campaign_posts"][-1]["destination_source"] == "edited"


# ---------- (d) a link we pick still skips a place to share ----------


@pytest.mark.parametrize("source", ["previous_post", "offer", "shop", "edited"])
def test_a_venue_link_we_picked_on_the_last_post_is_skipped(source: str) -> None:
    doc, _ = posted_with(fixture("art"), {})
    doc["campaign_posts"][-1].update(destination_url=SELLER_LINKS[0], destination_source=source)
    assert link(next_draft(doc)) == (OFFER_PAGE, "offer")


def test_an_unmarked_venue_link_on_the_last_post_is_skipped() -> None:
    """A link changed without the marker (an older page) is checked like a link we picked."""
    doc, first = posted_with(fixture("art"), {"destination_url": SELLER_LINKS[0]})
    assert link(first) == (SELLER_LINKS[0], "edited")
    assert link(next_draft(doc)) == (OFFER_PAGE, "offer")


def test_a_link_we_picked_is_skipped_once_it_is_a_saved_place() -> None:
    doc, first = posted_with(fixture("art"), {})
    assert link(first) == (OFFER_PAGE, "offer")
    # The seller then saves that page as a place to share, spelled another way.
    doc = save_place(doc, OFFER_PAGE.replace("https://", "http://www.") + "/")
    assert link(next_draft(doc)) == (SHOP, "shop")


def test_a_saved_place_never_arrives_through_the_offer_page_or_a_shop_link() -> None:
    doc = save_place(fixture("art"), OFFER_PAGE)
    doc["onboarding"]["shop_urls"] = ["https://www.instagram.com/saffronclay", SHOP]
    draft = next_draft(doc)
    assert link(draft) == (SHOP, "shop")


# ---------- the pages: typed links kept, picked links checked ----------


def _js_function(src: str, name: str) -> str:
    start = src.index(f"  function {name}(")
    end = src.index("\n  }\n", start) + len("\n  }\n")
    return src[start:end]


def _venue_hosts(src: str) -> str:
    match = re.search(r"  const VENUE_HOSTS = \[.*?\];", src, re.S)
    assert match
    return match.group(0)


def test_create_keeps_every_link_the_home_page_lets_a_visitor_type() -> None:
    """The home page's typed check and Create's starter check agree, and both pick alike."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    demo = (STATIC / "demo-run.js").read_text(encoding="utf-8")
    today = (STATIC / "today.js").read_text(encoding="utf-8")
    home = "\n".join(
        [_venue_hosts(demo)]
        + [
            _js_function(demo, name)
            for name in (
                "safeHttpHref",
                "isVenueHost",
                "unsafeLink",
                "buyerLink",
                "checkPastedLink",
            )
        ]
    )
    safe_url = re.search(r"^  const safeURL = .*;$", today, re.M)
    assert safe_url
    create = "\n".join(
        [safe_url.group(0), _venue_hosts(today)]
        + [_js_function(today, name) for name in ("isVenueHost", "publicLink", "pickedBuyerLink")]
    )
    links = [
        *SELLER_LINKS,
        "https://instagram.com/someartist",
        "https://saffronclay.test/shop",
        "https://shop.example.com/a?b=c",
        "http://localhost:3000/shop",
        "https://127.0.0.1/x",
        "https://[::1]/x",
        "https://pinecone/shop",
        "https://studio.local/x",
        "ftp://saffronclay.test/x",
        "javascript:alert(1)",
        # Credentials in the address, built so no credential scan flags the test itself.
        "https://" + "ann:x" + chr(64) + "saffronclay.test/",
    ]
    script = f"""
    const home = (() => {{ {home}
      return {{ typed: (raw) => checkPastedLink(raw).url || '', picked: buyerLink }}; }})();
    const create = (() => {{ {create}
      return {{ typed: publicLink, picked: pickedBuyerLink }}; }})();
    const links = {json.dumps(links)};
    console.log(JSON.stringify(links.map((l) => [
      home.typed(l), create.typed(l), home.picked(l), create.picked(l),
    ])));
    """
    proc = subprocess.run(
        [node, "-e", script], capture_output=True, text=True, check=False, timeout=30
    )
    assert proc.returncode == 0, proc.stderr
    results = dict(zip(links, json.loads(proc.stdout), strict=True))
    for url, (home_typed, create_typed, home_picked, create_picked) in results.items():
        assert home_typed == create_typed, (url, home_typed, create_typed)
        assert home_picked == create_picked, (url, home_picked, create_picked)
    for url in [*SELLER_LINKS, "https://instagram.com/someartist"]:
        assert results[url][0] == url and results[url][2] == "", (url, results[url])
    for url in ("https://saffronclay.test/shop", "https://shop.example.com/a?b=c"):
        assert results[url] == [url] * 4, (url, results[url])
    assert [url for url, got in results.items() if got == [""] * 4] == links[-8:]
