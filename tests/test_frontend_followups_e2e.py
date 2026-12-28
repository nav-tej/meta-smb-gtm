# ruff: noqa: E501  (embedded Playwright scripts)
"""Dec 24 front-end follow-ups on Create and Profile, against a local 127.0.0.1 server.

Real routes with fixture accounts from tests/fixtures/campaigns (an art shop on Pinterest, a
consultant on LinkedIn, an author on a newsletter); no network, no model calls, no emails.

- /profile keeps one filled button: "Edit setup" and the context panel's "Save as shop default"
  (or "Set your goal" while the panel is folded) are outlined; the campaign's next step stays
  the filled one.
- Create's context bar shows the seller's own goal in the words setup showed them ("More email
  subscribers", "More client inquiries", "More sales"), never the move's "Show it as a gift"
  unless gifts are the seller's own goal.
- Create's two campaign fallbacks (a setup post's offer page, else the saved offer page, then the
  shop links) never take a place to share as the buyer's link: an address on a venue host
  (VENUE_HOSTS, subdomains and a trailing dot included) or a place saved on a campaign, matched
  as a page (scheme, "www." and a trailing slash don't count).
"""

from __future__ import annotations

import json
import subprocess
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from src.api.seller_memory import router as seller_memory_router
from src.services.accounts import AccountSession
from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _start_campaign_server

REPO_ROOT = Path(__file__).resolve().parents[1]
STATIC = REPO_ROOT / "src" / "api" / "static"
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "campaigns"

# A visible button or button-styled link whose background is not near white counts as filled
# (the whole-loop rehearsal's rule). The campaign card's next step is named "campaign-primary".
FILLED_JS = """(scopeSel) => {
  const root = scopeSel ? document.querySelector(scopeSel) : document;
  if (!root) return [];
  return Array.from(root.querySelectorAll('button, a[class*="btn"], a[class*="primary"]'))
    .filter((b) => !b.closest('header') && !b.closest('dialog:not([open])') && !b.hasAttribute('aria-pressed'))
    .filter((b) => {
      const r = b.getBoundingClientRect();
      const s = getComputedStyle(b);
      return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
    })
    .filter((b) => {
      const m = (getComputedStyle(b).backgroundColor.match(/[0-9.]+/g) || []).map(Number);
      const [r, g, bl, a = 1] = m;
      return a > 0 && !(r > 235 && g > 235 && bl > 235);
    })
    .map((b) => (b.matches('[data-campaign-primary]') ? 'campaign-primary' : b.id || b.textContent.trim().slice(0, 40)));
}"""


def _load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES_DIR / f"{name}.json").read_text(encoding="utf-8"))


def _stores(**docs: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        uid: {"document": deepcopy(doc), "version": 3, "owner_id": uid} for uid, doc in docs.items()
    }


def _run_browser(script: str, marker: str, timeout: int = 180) -> None:
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")
    proc = subprocess.run(
        [pw_python, "-c", script], capture_output=True, text=True, check=False, timeout=timeout
    )
    assert proc.returncode == 0 and marker in proc.stdout, (
        f"STDOUT:\n{proc.stdout[-4000:]}\nSTDERR:\n{proc.stderr[-4000:]}"
    )


PLAYWRIGHT_HELPERS = """
from playwright.sync_api import sync_playwright

def open_page(browser, base, uid, width):
    ctx = browser.new_context(viewport={"width": width, "height": 900})
    ctx.add_cookies([{"name": "muse_e2e_user", "value": uid, "url": base}])
    ctx.add_init_script(
        "try { localStorage.setItem('muse.autoimport.tried.v1:" + uid + "', 'today,create'); } catch (_) {}"
    )
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    return ctx, page, errors

def filled_buttons(page, scope=None):
    page.mouse.move(0, 0)
    page.wait_for_timeout(60)
    return page.evaluate(FILLED_JS, scope)

def is_outlined(page, selector):
    return page.evaluate(
        '''(sel) => {
            const b = document.querySelector(sel);
            if (!b) return null;
            const s = getComputedStyle(b);
            const [r, g, bl, a = 1] = (s.backgroundColor.match(/[0-9.]+/g) || []).map(Number);
            const light = a === 0 || (r > 235 && g > 235 && bl > 235);
            const [br, bg, bb, ba = 1] = (s.borderTopColor.match(/[0-9.]+/g) || []).map(Number);
            const border = parseFloat(s.borderTopWidth) > 0 && ba > 0 && !(br > 245 && bg > 245 && bb > 245);
            return light && border;
        }''',
        selector,
    )
"""


def test_profile_buttons_are_outlined_in_the_markup_and_styles() -> None:
    """The Edit setup link is outlined, the panel's primary is outlined on /profile only, and
    profile.css carries a new version."""
    profile_html = (STATIC / "profile.html").read_text(encoding="utf-8")
    assert 'class="pf-btn pf-btn-outline" id="pfEditSetupLink"' in profile_html
    assert "profile.css?v=20261226-sg1" in profile_html
    css = (STATIC / "profile.css").read_text(encoding="utf-8")
    rule = css.split("#smContextMount .sm-btn-primary {", 1)[1].split("}", 1)[0]
    assert "background: var(--gs-color-surface);" in rule, rule
    assert "var(--gs-color-primary)" not in rule, rule


def test_profile_keeps_one_filled_button_for_the_reference_sellers_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Edit setup, Save as shop default and Set your goal are outlined at 375 and 1440 px; the
    campaign's next step is the page's only filled button (one per campaign card)."""
    art = _load_fixture("art")
    # A remembered line opens the full context panel, with "Save as shop default", at once.
    art["preferences"]["memory_entries"] = [
        {
            "id": "mem-audience-1",
            "key": "audience",
            "label": "Who it's for",
            "value": "Gift buyers for coffee lovers",
            "kind": "preference",
            "scope": "shop_default",
            "source": "user_input",
            "status": "accepted",
        }
    ]
    stores = _stores(
        **{"u-art": art, "u-svc": _load_fixture("services"), "u-author": _load_fixture("author")}
    )
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=True
    )
    script = (
        f"FILLED_JS = {FILLED_JS!r}\n"
        + PLAYWRIGHT_HELPERS
        + f"""
BASE = {base!r}
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for width in (375, 1440):
            for uid, cards in (("u-art", 1), ("u-svc", 1), ("u-author", 2)):
                ctx, page, errors = open_page(browser, BASE, uid, width)
                page.goto(BASE + "/profile", wait_until="networkidle", timeout=20000)
                page.wait_for_selector("#smContextMount #smContextPanel", state="visible", timeout=20000)
                page.wait_for_selector("[data-campaign-primary]", state="visible", timeout=20000)
                edit = page.locator("#pfEditSetupLink")
                assert edit.is_visible() and edit.get_attribute("href") == "/welcome?edit=1"
                assert is_outlined(page, "#pfEditSetupLink"), (uid, width, "Edit setup is filled")
                if uid == "u-art":
                    save = page.locator("#smSaveDefaultBtn")
                    assert save.is_visible(), (uid, width)
                    assert save.inner_text().strip() == "Save as shop default"
                    assert is_outlined(page, "#smSaveDefaultBtn"), (uid, width, "Save default is filled")
                else:
                    assert page.locator("#smExpandContextBtn").is_visible(), (uid, width)
                    assert is_outlined(page, "#smExpandContextBtn"), (uid, width, "Set your goal is filled")
                filled = filled_buttons(page)
                assert filled == ["campaign-primary"] * cards, (uid, width, filled)
                if uid == "u-svc":
                    page.click("#smExpandContextBtn")
                    page.wait_for_selector("#smSaveDefaultBtn", state="visible", timeout=5000)
                    assert is_outlined(page, "#smSaveDefaultBtn"), (uid, width, "Save default is filled")
                    filled = filled_buttons(page)
                    assert filled == ["campaign-primary"], (uid, width, filled)
                assert page.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 1
                assert errors == [], (uid, width, errors)
                ctx.close()
    finally:
        browser.close()
print("PROFILE_ONE_FILLED_OK")
"""
    )
    try:
        _run_browser(script, "PROFILE_ONE_FILLED_OK")
        assert live_calls == []
    finally:
        server.should_exit = True
        thread.join(timeout=3)


def test_seller_memory_read_carries_the_setup_goal(monkeypatch: pytest.MonkeyPatch) -> None:
    """GET /api/v1/seller-memory returns `setup_goal` from onboarding.goal, only a known goal."""
    account = AccountSession(
        user_id="u-goal",
        email="u-goal@example.test",
        email_verified=True,
        access_token="tok",
        session_id=None,
    )
    doc: dict[str, Any] = {"onboarding": {"business_name": "Cedar Lighthouse Books"}}

    async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = False):
        if request.headers.get("x-test-auth") == "1":
            return account
        if require_verified:
            raise HTTPException(401, "Sign in required")
        return None

    async def fake_load(_session: AccountSession) -> dict[str, Any]:
        return {"document": deepcopy(doc), "version": 1, "owner_id": account.user_id}

    monkeypatch.setattr("src.api.seller_memory.resolve_account", fake_resolve)
    monkeypatch.setattr("src.api.seller_memory.load_workspace", fake_load)
    app = FastAPI()
    app.include_router(seller_memory_router, prefix="/api/v1")
    client = TestClient(app)

    assert client.get("/api/v1/seller-memory").json()["setup_goal"] is None
    for goal in ("subscribers", "leads", "sales", "readers"):
        doc["onboarding"]["goal"] = goal
        body = client.get("/api/v1/seller-memory", headers={"x-test-auth": "1"}).json()
        assert body["setup_goal"] == goal
    doc["onboarding"]["goal"] = " Subscribers "
    normalized = client.get("/api/v1/seller-memory", headers={"x-test-auth": "1"}).json()
    assert normalized["setup_goal"] == "subscribers"
    assert normalized["setup_goal_words"] == "more email subscribers"
    for odd in ("gift", "", None, 3):
        doc["onboarding"]["goal"] = odd
        body = client.get("/api/v1/seller-memory", headers={"x-test-auth": "1"}).json()
        assert body["setup_goal"] is None, odd
    doc.pop("onboarding")
    assert (
        client.get("/api/v1/seller-memory", headers={"x-test-auth": "1"}).json()["setup_goal"]
        is None
    )


def test_create_context_bar_shows_the_sellers_own_goal_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The author (subscribers), consultant (leads) and art shop (sales) see their own goal in
    Create's context bar at 375 and 1440 px; a seller whose own goal is gifts sees their words."""
    author = _load_fixture("author")
    author["onboarding"]["goal"] = "subscribers"
    gifts = _load_fixture("art")
    gifts["onboarding"].pop("goal")
    gifts["preferences"]["goal"] = "More gift buyers before the holidays"
    stores = _stores(
        **{
            "u-author": author,
            "u-svc": _load_fixture("services"),
            "u-art": _load_fixture("art"),
            "u-gifts": gifts,
        }
    )
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=True
    )
    script = (
        PLAYWRIGHT_HELPERS
        + f"""
BASE = {base!r}
EXPECTED = {{
    "u-author": ("More email subscribers", 30),
    "u-svc": ("More client inquiries", 60),
    "u-art": ("More sales", 45),
    "u-gifts": ("More gift buyers before the holidays", 45),
}}

def bar_texts(page):
    page.wait_for_function(
        "() => /^Using: ./.test(document.querySelector('#smStudioContextBar .ms-context-summary')?.textContent || '')",
        timeout=20000,
    )
    summary = " ".join(page.locator("#smStudioContextBar .ms-context-summary").text_content().split())
    page.click("#smStudioContextBar .ms-context-toggle")
    goal = page.locator("#smStudioContextBar .sm-badge-goal").inner_text().strip()
    bar = page.locator("#smStudioContextBar").inner_text()
    return summary, goal, bar

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for width in (375, 1440):
            for uid, (words, minutes) in EXPECTED.items():
                ctx, page, errors = open_page(browser, BASE, uid, width)
                page.goto(BASE + "/today", wait_until="networkidle", timeout=20000)
                summary, goal, bar = bar_texts(page)
                assert summary == f"Using: {{words}} · {{minutes}} min a week", (uid, width, summary)
                assert goal == f"Goal: {{words}}", (uid, width, goal)
                if uid != "u-gifts":
                    assert "gift" not in bar.lower(), (uid, width, bar)
                assert errors == [], (uid, width, errors)
                ctx.close()
        # The custom post page shows the same bar.
        ctx, page, errors = open_page(browser, BASE, "u-author", 1440)
        page.goto(BASE + "/create", wait_until="networkidle", timeout=20000)
        summary, goal, bar = bar_texts(page)
        assert summary == "Using: More email subscribers · 30 min a week", summary
        assert "gift" not in bar.lower(), bar
        assert errors == [], errors
        ctx.close()
    finally:
        browser.close()
print("CONTEXT_BAR_GOAL_OK")
"""
    )
    try:
        _run_browser(script, "CONTEXT_BAR_GOAL_OK")
        assert live_calls == []
    finally:
        server.should_exit = True
        thread.join(timeout=3)


def _place(url: str) -> dict[str, Any]:
    return {
        "id": "dst_abcdef123456",
        "kind": "community",
        "url": url,
        "eligibility": "not_allowed",
        "added_at": "2026-12-22",
    }


def test_create_campaign_fallbacks_never_take_a_place_to_share_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Both fallbacks skip venue hosts and saved places, try the next shop link, and leave the
    link blank when nothing is left; a buyer page still wins when it is one."""
    # 1. The setup post fallback through the campaign's link (its next action is setup post 2).
    art = _load_fixture("art")
    art["campaigns"][0]["destinations"] = [_place("https://saffronclay.test/market")]
    art["preferences"]["profile_meta"]["research"]["first_posts"][1]["offer_source_url"] = (
        "https://www.facebook.com/saffronclay"
    )
    art["onboarding"]["shop_urls"] = [
        "https://instagram.com/saffronclay",
        "https://shop.internal/saffronclay",
        "https://www.saffronclay.test./market",
        "http://www.saffronclay.test/market/",
        "https://saffronclay.test/shop",
    ]
    # 2. The setup post fallback with nothing left: a saved place, a venue subdomain and a
    # trailing-dot spelling of a venue host.
    bare = _load_fixture("art")
    bare["campaigns"][0]["destinations"] = [_place("https://saffronclay.test/market")]
    bare["preferences"]["profile_meta"]["research"]["first_posts"][1]["offer_source_url"] = (
        "https://saffronclay.test/market"
    )
    bare["onboarding"]["shop_urls"] = [
        "https://m.facebook.com/saffronclay",
        "https://instagram.com./saffronclay",
    ]
    # 3. The plain campaign fallback (the second campaign asks for a review, so Create opens the
    # campaign itself): the saved offer page is on meetup.com and the shop links follow.
    author = _load_fixture("author")
    author["campaigns"][0]["destinations"] = [_place("https://riverbooks.test/events")]
    research = author["preferences"]["profile_meta"]["research"]
    research["offer"]["source_url"] = "https://www.meetup.com/cedar-readers/"
    author["onboarding"]["shop_urls"] = [
        "https://goodreads.com/author/cedar",
        "http://www.riverbooks.test/events/",
        "https://riverbooks.test/books",
    ]
    # 4. The plain campaign fallback when the offer page is a buyer page: it stays the link.
    stores = _stores(
        **{
            "u-art": art,
            "u-bare": bare,
            "u-author": author,
            "u-svc": _load_fixture("services"),
        }
    )
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=True
    )
    script = (
        PLAYWRIGHT_HELPERS
        + f"""
BASE = {base!r}
CASES = [
    ("u-art", "/today?from=campaign&campaign=cmp_a1b2c3d4e5f6", "setupPostId", "art-post-2", "https://saffronclay.test/shop"),
    ("u-bare", "/today?from=setup&post=art-post-2", "setupPostId", "art-post-2", ""),
    ("u-author", "/today?from=campaign&campaign=cmp_e1f2a3b4c5d6", "campaignId", "cmp_e1f2a3b4c5d6", "https://riverbooks.test/books"),
    ("u-svc", "/today?from=campaign&campaign=cmp_c1d2e3f4a5b6", "campaignId", "cmp_c1d2e3f4a5b6", "https://northside.test/services"),
]
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for width in (375, 1440):
            for uid, path, key, value, expected in CASES:
                ctx, page, errors = open_page(browser, BASE, uid, width)
                page.goto(BASE + path, wait_until="networkidle", timeout=20000)
                page.wait_for_function(
                    "([k, v]) => window.museDailySnapshot && window.museDailySnapshot()[k] === v",
                    arg=[key, value],
                    timeout=20000,
                )
                snap = page.evaluate("() => window.museDailySnapshot()")
                assert snap["product"]["destination_url"] == expected, (uid, width, snap["product"])
                assert snap["source"] == "From your campaign", (uid, width, snap["source"])
                link = page.locator("#destinationLink")
                if expected:
                    assert link.get_attribute("href") == expected, (uid, width)
                else:
                    assert link.is_hidden() and link.get_attribute("href") is None, (uid, width)
                assert errors == [], (uid, width, errors)
                ctx.close()
    finally:
        browser.close()
print("FALLBACK_BUYER_LINK_OK")
"""
    )
    try:
        _run_browser(script, "FALLBACK_BUYER_LINK_OK")
        assert live_calls == []
    finally:
        server.should_exit = True
        thread.join(timeout=3)
