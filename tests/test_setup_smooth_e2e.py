# ruff: noqa: E501
"""Setup from a link, a description or what we know, in real Chromium (Dec 7).

Nav: "it is still not as smooth as the explee experience for onboarding from a url or context or
from known". Local 127.0.0.1 server only, offline fixture sites, no Muse calls.

- From a link: the profile opens with "<business> in one look" and Continue above the cards;
  Continue confirms what was read from the pages in ONE save; guesses stay proposed.
- From a description: "No website? Describe your business instead" turns a sentence or two into
  pre-filled gap answers (kind, channels, who it's for, the story) that the seller can change.
- From what we know: a work email's domain fills the link field (never read until the seller
  presses the button); free mail fills nothing.
"""

from __future__ import annotations

import json
import subprocess
import textwrap
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import HTTPException

from src.services.accounts import AccountSession
from tests.test_setup_v2_e2e import _find_playwright_python, setup_v2_server  # noqa: F401

WORK_EMAIL = "dana@ridgeline-advisory.com"


@pytest.fixture
def smooth_server(
    setup_v2_server: tuple[str, dict[str, dict[str, Any]]],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[str, dict[str, dict[str, Any]]]]:
    """setup_v2's server, with a work email for "work-" users and free mail for everyone else."""
    base, stores = setup_v2_server

    def email_for(uid: str) -> str:
        return WORK_EMAIL if uid.startswith("work-") else f"{uid}@gmail.com"

    async def resolve(
        request: Any, _response: Any = None, require_verified: bool = False
    ) -> AccountSession | None:
        uid = request.cookies.get("muse_e2e_user")
        if uid:
            return AccountSession(
                user_id=uid,
                email=email_for(uid),
                email_verified=True,
                access_token="tok-smooth",
                session_id="sess-smooth",
            )
        if require_verified:
            raise HTTPException(401, "Sign in required")
        return None

    async def snap(acc: AccountSession | None) -> dict[str, Any]:
        if acc is None:
            return {"configured": True, "user": None, "usage": None, "live_available": False}
        return {
            "configured": True,
            "user": {"id": acc.user_id, "email": acc.email, "email_verified": True},
            "usage": {"plan": "trial", "used": 0, "limit": 3, "remaining": 3},
            "runs_remaining": 3,
            "live_available": False,
        }

    import importlib

    for mod_name in (
        "src.api.accounts",
        "src.api.onboarding",
        "src.api.profile",
        "src.api.seller_memory",
        "src.api.content_plan",
        "src.api.daily_brief",
        "src.api.outcomes",
        "src.api.preferences",
        "src.api.intel",
    ):
        mod = importlib.import_module(mod_name)
        if hasattr(mod, "resolve_account"):
            monkeypatch.setattr(mod, "resolve_account", resolve)
        if hasattr(mod, "snapshot"):
            monkeypatch.setattr(mod, "snapshot", snap)
    yield base, stores


SCRIPT = textwrap.dedent(
    """
    import json, sys
    from playwright.sync_api import sync_playwright

    BASE = sys.argv[1]
    out = {}

    def offline(ctx):
        def route(r):
            url = r.request.url
            if url.startswith(BASE) or url.startswith("data:") or url.startswith("blob:"):
                return r.continue_()
            return r.abort()
        ctx.route("**/*", route)

    def one_filled_visible(page, scope):
        return page.evaluate(
            "(s) => [...document.querySelectorAll(s + ' .wk-btn-primary')].filter((b) => b.offsetParent).length",
            scope,
        )

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # 1. What we know: a work email fills the link field; nothing is read yet.
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        offline(ctx)
        ctx.add_cookies([{"name": "muse_e2e_user", "value": "work-1", "url": BASE}])
        page = ctx.new_page()
        scans = []
        page.on("request", lambda req: scans.append(req.url) if "/api/v1/profile/scan" in req.url else None)
        page.goto(BASE + "/welcome", wait_until="networkidle")
        page.wait_for_selector("#wkScreenLink:not([hidden])")
        out["work_value"] = page.input_value("#wkWorkLink")
        out["work_hint"] = page.inner_text("#wkLinkHint")
        out["work_scans"] = len(scans)
        ctx.close()

        # Free mail fills nothing.
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        offline(ctx)
        ctx.add_cookies([{"name": "muse_e2e_user", "value": "u-free", "url": BASE}])
        page = ctx.new_page()
        page.goto(BASE + "/welcome", wait_until="networkidle")
        page.wait_for_selector("#wkScreenLink:not([hidden])")
        out["free_value"] = page.input_value("#wkWorkLink")
        ctx.close()

        # 2. From a link, at both widths: summary first, Continue above the cards, one save.
        for width, height in ((375, 812), (1440, 900)):
            uid = f"u-link-{width}"
            ctx = browser.new_context(viewport={"width": width, "height": height})
            offline(ctx)
            ctx.add_cookies([{"name": "muse_e2e_user", "value": uid, "url": BASE}])
            page = ctx.new_page()
            confirms = []
            page.on("request", lambda req: confirms.append(req.post_data) if req.url.endswith("/api/v1/profile/confirm") else None)
            page.goto(BASE + "/welcome", wait_until="networkidle")
            page.fill("#wkWorkLink", "https://northstar-ops.test/")
            page.click("#wkReadPagesBtn")
            page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
            page.wait_for_selector("#wkProfileSummary:not([hidden])", timeout=5000)
            geo = page.evaluate(
                \"\"\"() => {
                  const r = (id) => document.getElementById(id).getBoundingClientRect();
                  return {
                    rows: document.querySelectorAll('#wkProfileSummary .wk-summary-row').length,
                    title: document.getElementById('wkProfileSummaryTitle')?.innerText || '',
                    continueTop: r('wkToRecsBtn').top + scrollY,
                    continueBottom: r('wkToRecsBtn').bottom + scrollY,
                    cardsTop: r('wkProfileCards').top + scrollY,
                    overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
                    guessBadges: document.querySelectorAll('#wkProfileSummary .wk-guess-badge').length,
                  };
                }\"\"\"
            )
            geo["filled"] = one_filled_visible(page, "#wkScreenProfile .wk-profile-actions")
            page.click("#wkToRecsBtn")
            page.wait_for_selector("#wkScreenRecs:not([hidden])", timeout=15000)
            geo["confirm_calls"] = len(confirms)
            geo["confirm_ids"] = json.loads(confirms[0])["entry_ids"] if confirms else []
            out[f"link_{width}"] = geo
            ctx.close()

        # 3. From a description (guest, phone width): pre-filled, editable answers.
        ctx = browser.new_context(viewport={"width": 375, "height": 812})
        offline(ctx)
        page = ctx.new_page()
        page.goto(BASE + "/welcome", wait_until="networkidle")
        page.click("#wkSkipLinkBtn")
        page.wait_for_selector("#wkDescribeBox:not([hidden])")
        desc = {
            "link_hidden": page.locator("#wkWorkLink").is_hidden(),
            "read_hidden": page.locator("#wkReadPagesBtn").is_hidden(),
            "filled": one_filled_visible(page, "#wkScreenLink"),
            "toggle_text": page.inner_text("#wkSkipLinkBtn"),
        }
        page.click("#wkDescribeBtn")
        desc["empty_error"] = page.inner_text("#wkLinkError")
        page.fill(
            "#wkDescribeText",
            "I'm a fractional CMO helping B2B SaaS founders grow their pipeline. I post on LinkedIn and in my newsletter.",
        )
        page.click("#wkDescribeBtn")
        page.wait_for_selector("#wkScreenGaps:not([hidden])", timeout=5000)
        pressed = lambda key: page.evaluate(
            "(k) => [...document.querySelectorAll(`#wkGapsList [data-gap-key='${k}'] .wk-chip[aria-pressed='true']`)].map((b) => b.dataset.chipValue)",
            key,
        )
        desc["kind_line"] = page.inner_text("#wkGapsKindGuess")
        desc["about"] = page.input_value("[data-gap-other='story.about']")
        desc["audience_other"] = page.input_value("[data-gap-other='audience.who']")
        desc["channels"] = pressed("channels.active")
        desc["focus"] = pressed("offer.focus")
        desc["price"] = pressed("offer.price_range")
        desc["tone"] = pressed("voice.tone")
        page.click("#wkSaveGapsBtn")
        page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=10000)
        desc["summary"] = page.inner_text("#wkProfileSummary")
        desc["overflow"] = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        out["describe"] = desc
        ctx.close()

        # An artist's sentence: product, price and buyer chips come from their own words.
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        offline(ctx)
        page = ctx.new_page()
        page.goto(BASE + "/welcome", wait_until="networkidle")
        page.click("#wkSkipLinkBtn")
        art = {"title": page.inner_text("#wkLinkTitle")}
        page.fill(
            "#wkDescribeText",
            "I paint watercolor landscapes of the Maine coast and sell signed prints for $40 on Etsy and Instagram, mostly for gift buyers.",
        )
        page.click("#wkDescribeBtn")
        page.wait_for_selector("#wkScreenGaps:not([hidden])", timeout=5000)
        pressed = lambda key: page.evaluate(
            "(k) => [...document.querySelectorAll(`#wkGapsList [data-gap-key='${k}'] .wk-chip[aria-pressed='true']`)].map((b) => b.dataset.chipValue)",
            key,
        )
        art["focus"] = pressed("offer.focus")
        art["price"] = pressed("offer.price_range")
        art["audience"] = pressed("audience.who")
        art["channels"] = pressed("channels.active")
        art["price_other"] = page.input_value("[data-gap-other='offer.price_range']")
        out["artist"] = art
        ctx.close()

        browser.close()
    print(json.dumps(out))
    """
)


def test_setup_from_link_description_and_known(
    smooth_server: tuple[str, dict[str, dict[str, Any]]],
) -> None:
    pw_py = _find_playwright_python()
    if not pw_py:
        pytest.skip("Playwright is not installed")
    base, stores = smooth_server
    proc = subprocess.run(
        [pw_py, "-c", SCRIPT, base], capture_output=True, text=True, timeout=180, check=False
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    out = json.loads(proc.stdout.strip().splitlines()[-1])

    # From what we know.
    assert out["work_value"] == "ridgeline-advisory.com"
    assert "From your email address" in out["work_hint"]
    assert out["work_scans"] == 0, "a prefilled link is never read until the seller asks"
    assert out["free_value"] == ""

    # From a link.
    for width, height in ((375, 812), (1440, 900)):
        geo = out[f"link_{width}"]
        assert geo["rows"] >= 3, geo
        assert geo["title"].endswith("in one look"), geo
        assert geo["continueBottom"] < geo["cardsTop"], "Continue sits above the detail cards"
        assert geo["overflow"] <= 0, geo
        assert geo["filled"] == 1, "one filled button in the profile actions"
        assert geo["confirm_calls"] == 1, "Continue confirms in one save"
        if width == 1440:
            assert geo["continueBottom"] <= height, f"Continue is above the fold at 1440: {geo}"
        entries = stores[f"u-link-{width}"]["document"]["preferences"]["memory_entries"]
        by_id = {e["id"]: e for e in entries}
        assert set(geo["confirm_ids"]) <= set(by_id)
        for entry in entries:
            if entry["id"] in geo["confirm_ids"]:
                assert entry["status"] == "accepted", entry
            if entry.get("confidence") == "inferred" or entry.get("kind") == "interpretation":
                assert entry["status"] == "proposed", f"a guess must stay proposed: {entry}"

    # From a description.
    desc = out["describe"]
    assert desc["link_hidden"] and desc["read_hidden"], desc
    assert desc["filled"] == 1, desc
    assert desc["toggle_text"] == "I have a website or shop link"
    assert "sentence or two" in desc["empty_error"]
    assert desc["kind_line"].startswith("We think you offer services. From what you wrote."), desc
    assert "fractional CMO" in desc["about"]
    assert desc["audience_other"] == "B2B SaaS founders", desc
    assert set(desc["channels"]) == {"LinkedIn", "Newsletter"}, desc
    assert desc["focus"] == [] and desc["price"] == [], "nothing invented"
    assert desc["tone"] == ["Warm & story-led"]
    assert "B2B SaaS founders" in desc["summary"], desc["summary"]
    assert desc["overflow"] <= 0

    art = out["artist"]
    assert art["title"] == "Tell us about your business"
    assert art["focus"] == ["Prints"], art
    assert art["price"] == ["$35 to $150"] and art["price_other"] == "", art
    assert art["audience"] == ["Gift buyers"], "'for $40' is a price, not who buys"
    assert set(art["channels"]) == {"Etsy", "Instagram"}, art
