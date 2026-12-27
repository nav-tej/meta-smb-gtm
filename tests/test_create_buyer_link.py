"""Create never uses a place to share as the buyer's link (Dec 22, Dec 25).

The growth review (PR #62 handoff) found that a campaign's first saved place, even one marked
not allowed, or the page an audience was seen on could become the link in a post. The Dec 23
drafts check found the same through another source: an offer page or a shop link on a social
network or community. A place to share is where the seller posts, never where buyers go.

The browser cases run Create on the local 127.0.0.1 server of tests/test_campaign_posts_e2e.py.
"""

from __future__ import annotations

import json
import subprocess
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_posts_e2e import (
    _load_campaign_fixture,
    cp_server,  # noqa: F401
)

TODAY_JS = Path(__file__).resolve().parent.parent / "src" / "api" / "static" / "today.js"
SHOP = "https://saffronclay.test/"
FORUM = "https://forum.test/rules"
SETUP = "/today?from=setup&post=art-post-1"
CAMPAIGN = "/today?from=campaign&campaign=cmp_a1b2c3d4e5f6"
PROFILE = "/today?from=profile&item=obs-mug"


def test_create_never_uses_a_place_to_share_as_the_buyer_link() -> None:
    js = TODAY_JS.read_text(encoding="utf-8")
    assert "destinations?.[0]?.url" not in js
    assert "destinations[0].url" not in js
    assert "audCard?.source_url" not in js
    assert "matchedSetupPost.offer_source_url ||" not in js
    assert "safeURL(offerPage" not in js
    assert (
        "const destUrl = fallbackBuyerLink([matchedSetupPost.offer_source_url, ...shopLinks], "
        "placesToShare);" in js
    )
    assert "const destUrl = fallbackBuyerLink([offerPage, ...shopLinks], placesToShare);" in js


def _workspace(
    *,
    post_link: str | None = None,
    offer_link: str | None = None,
    item: dict[str, str] | None = None,
    shops: list[str] | None = None,
    place: str | None = None,
) -> dict[str, Any]:
    doc = deepcopy(_load_campaign_fixture("art"))
    research = doc["preferences"]["profile_meta"]["research"]
    research["first_posts"][0]["offer_source_url"] = post_link
    if offer_link:
        research["offer"]["source_url"] = offer_link
    if shops is not None:
        doc["onboarding"]["shop_urls"] = shops
    if place:
        doc["campaigns"][0]["destinations"] = [
            {
                "id": "dst_abcdef123456",
                "kind": "community",
                "url": place,
                "eligibility": "not_allowed",
                "added_at": "2026-12-22",
            }
        ]
    if item:
        doc["preferences"]["memory_entries"] = [
            {
                "id": "obs-mug",
                "key": "offer.item.1",
                "label": "Item",
                "value": "Speckled stoneware mug",
                "title": "Speckled stoneware mug",
                "status": "accepted",
                **item,
            }
        ]
    return doc


# name: (page, workspace, the link Create must show)
CASES: dict[str, tuple[str, dict[str, Any], str]] = {
    "setup-own-page": (
        SETUP,
        _workspace(post_link="https://saffronclay.test/mug"),
        "https://saffronclay.test/mug",
    ),
    "setup-facebook": (SETUP, _workspace(post_link="https://www.facebook.com/saffronclay"), SHOP),
    # The same page as the saved place, spelled another way.
    "setup-saved-place": (
        SETUP,
        _workspace(post_link="http://www.forum.test/rules/", place=FORUM),
        SHOP,
    ),
    "setup-next-shop": (
        SETUP,
        _workspace(shops=["https://instagram.com/saffronclay", "https://saffronclay.test"]),
        SHOP,
    ),
    "setup-no-link-left": (SETUP, _workspace(shops=["https://instagram.com/saffronclay"]), ""),
    "campaign-own-page": (CAMPAIGN, _workspace(), "https://saffronclay.test/shop"),
    "campaign-meetup": (
        CAMPAIGN,
        _workspace(offer_link="https://www.meetup.com/saffron-clay-club/"),
        SHOP,
    ),
    "campaign-saved-place": (CAMPAIGN, _workspace(offer_link=FORUM, place=FORUM), SHOP),
    "profile-equivalent-place": (
        PROFILE,
        _workspace(item={"url": "https://forum.test:443/a/../rules"}, place=FORUM),
        SHOP,
    ),
    "profile-instagram": (
        PROFILE,
        _workspace(
            item={
                "url": "https://www.instagram.com/p/abc123/",
                "source_url": "https://saffronclay.test/shop",
            }
        ),
        "https://saffronclay.test/shop",
    ),
}

SCRIPT = """
import json, sys
from playwright.sync_api import sync_playwright

BASE, cases = json.loads(sys.stdin.read())
out = {}


def route_all(route):
    req = route.request
    if not req.url.startswith((BASE, "data:", "blob:")):
        route.abort()
    elif req.method == "POST" and req.url.endswith("/posts"):
        # The server can't make a campaign post, so Create falls back to the plain handoff.
        route.fulfill(status=409, json={"detail": "This campaign has all the posts it can hold."})
    else:
        route.continue_()


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    for name, path in cases:
        ctx = browser.new_context(viewport={"width": 375, "height": 900})
        ctx.route("**/*", route_all)
        ctx.add_cookies([{"name": "muse_e2e_user", "value": "u-link-" + name, "url": BASE}])
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(BASE + path, wait_until="networkidle", timeout=20000)
        page.wait_for_function(
            "() => window.museDailySnapshot?.().product.title === 'Speckled stoneware mug'",
            timeout=15000,
        )
        snap = page.evaluate("() => window.museDailySnapshot()")
        out[name] = {
            "link": snap["product"]["destination_url"],
            "source": snap["source"],
            "campaignPostId": snap["campaignPostId"],
            "errors": errors,
        }
        ctx.close()
    browser.close()
print("RESULT " + json.dumps(out))
"""


@pytest.fixture(scope="module")
def links(cp_server: dict[str, Any]) -> dict[str, Any]:  # noqa: F811
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")
    for name, (_, doc, _) in CASES.items():
        uid = f"u-link-{name}"
        # The fallback needs a campaign with nothing left to finish or log.
        if name.startswith("campaign"):
            research = doc["preferences"]["profile_meta"]["research"]
            doc["outcomes"] = []
            for i, post in enumerate(research["first_posts"], 1):
                post.update(posted=True, posted_at="2026-12-03T15:00:00+00:00")
                doc["outcomes"].append(
                    {
                        "id": f"out-link-{i}",
                        "title": "Speckled stoneware mug",
                        "date": "2026-12-04",
                        "channel": "pinterest",
                        "minutes": 15,
                        "reach": 100,
                        "clicks": 5,
                        "orders": 1,
                        "revenue": 48.0,
                        "notes": None,
                        "post_id": post["id"],
                        "campaign_id": "cmp_a1b2c3d4e5f6",
                        "created_at": "2026-12-04T18:00:00+00:00",
                    }
                )
        cp_server["stores"][uid] = {"document": doc, "version": 1, "owner_id": uid}
    done = subprocess.run(
        [pw_python, "-c", SCRIPT],
        input=json.dumps([cp_server["base_url"], [(n, c[0]) for n, c in CASES.items()]]),
        capture_output=True,
        text=True,
        timeout=240,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return json.loads(done.stdout.split("RESULT ", 1)[1])


@pytest.mark.parametrize("name", CASES)
def test_create_opens_with_a_link_buyers_can_use(links: dict[str, Any], name: str) -> None:
    seen = links[name]
    source = {"setup": "From your campaign", "campaign": "From your campaign"}.get(
        name.split("-")[0], "From your profile"
    )
    assert seen["errors"] == []
    assert seen["source"] == source, "Create opened another path than the one this case is for"
    assert seen["campaignPostId"] is None
    assert seen["link"] == CASES[name][2]
