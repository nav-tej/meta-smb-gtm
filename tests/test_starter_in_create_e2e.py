# ruff: noqa: E501  (embedded Playwright and Node scripts)
"""Dec 22: setup's starter post opens in Create (/today?from=starter).

Brief: docs/launch/claude-starter-in-create-dec22.md. Setup keeps an adopted starter under
muse.starter.v1:<owner> (welcome.js). The link opens it in Create for that owner only, once per
device, with the offer title as the item, the visitor's opening and customer action line as the
words, the channel, and the action's link as the destination. Since Dec 26 (Nav: a typed link is
always kept) that includes a social or community page; only an address that isn't a public web
page is left out.

Local 127.0.0.1 server only, at 375 and 1440 px. Covers: the fields for a link from the site, a
booking link and a reply; a second open never overwrites a newer or edited draft; another
account's starter, the guest sign-up note and starters setup would refuse are ignored; a social
or community link opens as the destination, and an unsafe one is left out; signed out, then
signing in on the page. Plus Node checks that Create's starter check matches setup's on the same
inputs, and of the opening line split.

Since Dec 27 Create from the menu (plain /today) opens the post they made too, while it is still
waiting: not posted, no newer result, under 30 days old, and nothing of theirs on this device.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import textwrap
import time
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _start_campaign_server

REPO_ROOT = Path(__file__).resolve().parents[1]
STATIC = REPO_ROOT / "src" / "api" / "static"
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "campaigns"
SHOT_DIR = REPO_ROOT / "outputs" / "starter_in_create_e2e"

LINES = {
    "missing": "We could not find a starter post for this account in this browser.",
    "opened": "We opened your starter post here before, so we kept your latest draft.",
    "kept": "Your draft here has your edits, so we kept it and did not open your starter post.",
    "refused": "The link in your starter post does not look right, so we left it out. Add the link buyers should use in Edit details.",
    "signin": "Sign in to open your starter post.",
}


def _starter(
    flow: str, title: str, opening: str, action: dict[str, Any], **extra: Any
) -> dict[str, Any]:
    now = int(time.time() * 1000)
    starter = {
        "v": 1,
        "saved_at": now,
        "flow_id": flow,
        "kind": "art",
        "research": "off",
        "offer": {"title": title, "source_url": "", "edited": False, "from": "site"},
        "goal": "sale",
        "goal_label": "A sale",
        "channel": "",
        "buyer": {"text": "", "from": ""},
        "action": action,
        "opening": opening,
        "reason": "",
        "restored_at": now,
    }
    starter.update(extra)
    return starter


def _starters() -> dict[str, dict[str, Any]]:
    bowl = "https://saffronclay.test/shop/ash-glaze-serving-bowl"
    return {
        # An artist's offer with the link from their own site, for Instagram.
        "art": _starter(
            "flowart00001",
            "Ash Glaze Serving Bowl",
            "Ash Glaze Serving Bowl. Wheel-thrown stoneware with a soft ash glaze, fired in our studio kiln.",
            {"kind": "link", "label": "See Ash Glaze Serving Bowl", "url": bowl, "from": "site"},
            offer={
                "title": "Ash Glaze Serving Bowl",
                "source_url": bowl,
                "edited": False,
                "from": "site",
            },
            channel="instagram",
            buyer={"text": "People setting a slow, seasonal table", "from": "guess"},
            reason="Ash Glaze Serving Bowl is on your shop, and you want a sale, so the post ends with the link from your own site.",
        ),
        # A consultant's booking link, for LinkedIn.
        "services": _starter(
            "flowsvc00001",
            "Pipeline Review Session",
            "Pipeline Review Session. We look at how leads move from a first reply to signed work, and where they stall.",
            {
                "kind": "link",
                "label": "Book a discovery call",
                "url": "https://calendly.com/northside-advice/intro-call",
                "from": "site",
            },
            kind="services",
            goal="call",
            goal_label="A booked call",
            channel="linkedin",
            reason="Pipeline Review Session is on your services page, and you want a booked call, so the post ends with the link from your own site.",
        ),
        # An author who asks for a reply, for their newsletter, with two lines of their own words.
        "author": _starter(
            "flowbook0001",
            "Lanterns at Low Tide",
            "Lanterns at Low Tide is a novel about a lighthouse keeper who finds letters in the sand.\nReaders who like quiet seaside mysteries may enjoy it.",
            {
                "kind": "reply",
                "label": "Reply to this email if you'd like to hear more about Lanterns at Low Tide.",
            },
            kind="books",
            goal="book_sales",
            goal_label="Book sales",
            channel="email",
            reason="You named Lanterns at Low Tide, and you want book sales, so the post asks for a reply instead of sending people away.",
        ),
        "first": _starter(
            "flowfirst001",
            "Harbor Light Print",
            "Harbor Light Print. A small giclee print of the harbor light at dusk.",
            {
                "kind": "link",
                "label": "See Harbor Light Print",
                "url": "https://artshop.example/products/harbor-light-print",
                "from": "site",
            },
            channel="facebook",
        ),
        "second": _starter(
            "flowsecond01",
            "Tide Pool Study",
            "Tide Pool Study. A study of rock pools in soft greens.",
            {
                "kind": "link",
                "label": "See Tide Pool Study",
                "url": "https://artshop.example/products/tide-pool-study",
                "from": "site",
            },
            channel="facebook",
        ),
        "venue": _starter(
            "flowvenue000",
            "Harbor Walk Sketch",
            "Harbor Walk Sketch. Pencil sketches from the Sunday harbor walk.",
            {
                "kind": "link",
                "label": "See it here",
                "url": "https://www.instagram.com/saffronclay/",
                "from": "you",
            },
            channel="facebook",
        ),
    }


EXPECT = {
    "art": {
        "title": "Ash Glaze Serving Bowl",
        "hook": "Ash Glaze Serving Bowl.",
        "caption": "Wheel-thrown stoneware with a soft ash glaze, fired in our studio kiln.\n\nSee Ash Glaze Serving Bowl: https://saffronclay.test/shop/ash-glaze-serving-bowl",
        "channel": "instagram",
        "format": "image",
        "link": "https://saffronclay.test/shop/ash-glaze-serving-bowl",
        "label": "See Ash Glaze Serving Bowl",
        "destination": "My website",
        "private": ["serving bowl", "serving%20bowl", "serving+bowl", "ash-glaze-serving-bowl"],
    },
    "services": {
        "title": "Pipeline Review Session",
        "hook": "Pipeline Review Session.",
        "caption": "We look at how leads move from a first reply to signed work, and where they stall.\n\nBook a discovery call: https://calendly.com/northside-advice/intro-call",
        "channel": "linkedin",
        "format": "image",
        "link": "https://calendly.com/northside-advice/intro-call",
        "label": "Book a discovery call",
        "destination": "Booking or contact page",
        "private": [
            "pipeline review",
            "pipeline%20review",
            "pipeline+review",
            "signed work",
            "calendly",
            "intro-call",
        ],
    },
    "author": {
        "title": "Lanterns at Low Tide",
        "hook": "Lanterns at Low Tide is a novel about a lighthouse keeper who finds letters in the sand.",
        "caption": "Readers who like quiet seaside mysteries may enjoy it.\n\nReply to this email if you'd like to hear more about Lanterns at Low Tide.",
        "channel": "email",
        "format": "text",
        "link": "",
        "label": "Reply to this email if you'd like to hear more about Lanterns at Low Tide.",
        "destination": "",
        "private": ["lanterns", "lighthouse", "seaside"],
    },
    "first": {
        "hook": "Harbor Light Print.",
        "caption": "A small giclee print of the harbor light at dusk.\n\nSee Harbor Light Print: https://artshop.example/products/harbor-light-print",
    },
    "second": {
        "hook": "Tide Pool Study.",
        "caption": "A study of rock pools in soft greens.\n\nSee Tide Pool Study: https://artshop.example/products/tide-pool-study",
    },
    "venue": {
        "hook": "Harbor Walk Sketch.",
        "caption": "Pencil sketches from the Sunday harbor walk.\n\nSee it here",
    },
}


def _stores() -> dict[str, dict[str, Any]]:
    art = json.loads((FIXTURES_DIR / "art.json").read_text(encoding="utf-8"))
    # A saved profile item: the plain page opens it, the starter link opens the starter instead.
    art["preferences"]["memory_entries"] = [
        {
            "id": "obs-art-mug",
            "key": "offer.item.1",
            "label": "Product",
            "value": "Speckled stoneware mug",
            "title": "Speckled stoneware mug",
            "kind": "observation",
            "source": "shop_scan",
            "source_url": "https://saffronclay.test/shop",
            "status": "accepted",
            "confidence": "observed",
        }
    ]
    services = json.loads((FIXTURES_DIR / "services.json").read_text(encoding="utf-8"))
    # A new account whose setup is not finished yet: the usual way a starter reaches Create.
    fresh = {"onboarding": {}, "preferences": {"memory_entries": []}}
    docs = {"st-art": art, "st-svc": services}
    for uid in ("st-new", "st-edit", "st-other", "st-venue", "st-guest"):
        docs[uid] = fresh
    # Create from the menu: the same finished shop without a post of its own, one that posted its
    # starter, and one that has logged a result since.
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    for uid in ("st-plain", "st-posted", "st-result"):
        docs[uid] = deepcopy(art)
    docs["st-posted"]["starter_posts"] = [
        {
            "id": "sp-1",
            "offer_ref": "harbor light PRINT",
            "channel": "facebook",
            "goal": "sale",
            "posted_at": now,
        }
    ]
    docs["st-result"]["outcomes"] = [
        {"id": "oc-1", "title": "Another post", "date": now[:10], "created_at": now, "orders": 1}
    ]
    return {
        uid: {"document": deepcopy(doc), "version": 3, "owner_id": uid} for uid, doc in docs.items()
    }


COMMON = textwrap.dedent(
    """
    import json, sys
    from urllib.parse import urlsplit
    from playwright.sync_api import sync_playwright

    BASE, SHOTS = sys.argv[1], sys.argv[2]
    STARTERS, EXPECT, LINES = json.loads(sys.argv[3]), json.loads(sys.argv[4]), json.loads(sys.argv[5])
    LINK = BASE + "/today?from=starter"
    TRACK = (
        "window.__ev = []; window.__copied = [];"
        "window.museTrack = (name, props) => { window.__ev.push([name, props || {}]); };"
        "Object.defineProperty(navigator, 'clipboard', { value: { writeText: async (t) => { window.__copied.push(t); } }, configurable: true });"
    )
    DIALOG = "() => [...document.querySelectorAll('dialog')].some(d => d.open && d.classList.contains('ma-dialog'))"

    def new_page(browser, width, user=None):
        ctx = browser.new_context(viewport={"width": width, "height": 900})
        if user:
            ctx.add_cookies([{"name": "muse_e2e_user", "value": user, "url": BASE}])
            # Not the subject here: no first-visit listing scan.
            ctx.add_init_script("try { localStorage.setItem('muse.autoimport.tried.v1:" + user + "', 'today,create'); } catch (_) {}")
        ctx.add_init_script(TRACK)
        page = ctx.new_page()
        log = {"errors": [], "requests": []}
        page.on("pageerror", lambda e: log["errors"].append(f"pageerror: {e}"))
        page.on("console", lambda m: log["errors"].append(f"console: {m.text}") if m.type == "error" and not m.text.startswith("Failed to load resource") else None)
        page.on("request", lambda r: log["requests"].append((r.method, r.url, r.post_data or "")))
        return ctx, page, log

    def neutral(page):
        page.goto(BASE + "/privacy", wait_until="domcontentloaded")  # same origin, not an editor

    def seed(page, owner, starter):
        neutral(page)
        page.evaluate("([o, s]) => localStorage.setItem('muse.starter.v1:' + o, JSON.stringify(s))", [owner, starter])

    def stored(page, key):
        return page.evaluate("(k) => localStorage.getItem(k)", key)

    def go(page, url=None):
        page.goto(url or LINK, wait_until="networkidle")

    def wait_opened(page):
        page.wait_for_function("() => window.museDailySnapshot && window.museDailySnapshot().source === 'From your starter post'", timeout=15000)

    def wait_notice(page, text):
        page.wait_for_function("(t) => { const n = document.getElementById('notice'); return Boolean(n && !n.hidden && n.textContent.includes(t)); }", arg=text, timeout=15000)

    def notice_text(page):
        return page.evaluate("() => { const n = document.getElementById('notice'); return n && !n.hidden ? n.textContent : ''; }")

    def snap(page):
        return page.evaluate("() => window.museDailySnapshot()")

    def words(page):
        return {"hook": page.input_value("#postHook"), "caption": page.input_value("#postCaption")}

    def no_overflow(page):
        return page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 1")

    def api(log, start):
        return [(m, urlsplit(u).path) for m, u, _ in log["requests"][start:] if "/api/v1/" in u]

    def copy_post(page):
        page.check("#reviewed")
        before = len(page.evaluate("() => window.__copied"))
        # A text post has one button for its words, the main one. The others also offer "Copy text".
        copy = page.locator("#copyOnly")
        (copy if copy.is_visible() else page.locator("#getPost")).click()
        page.wait_for_function("(n) => window.__copied.length > n", arg=before, timeout=5000)
        return page.evaluate("() => window.__copied.at(-1)")
    """
)


def _run(pw: str, base: str, body: str, timeout: int = 300) -> str:
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            pw,
            "-c",
            COMMON + textwrap.dedent(body),
            base,
            str(SHOT_DIR),
            json.dumps(_starters()),
            json.dumps(EXPECT),
            json.dumps(LINES),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout[-4000:]}\nSTDERR:\n{proc.stderr[-6000:]}"
    return proc.stdout


def _browser_test(monkeypatch: pytest.MonkeyPatch, body: str, done: str) -> None:
    pw = _find_playwright_python()
    if pw is None:
        pytest.skip("Playwright + Chromium not installed in this environment")
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(monkeypatch, _stores(), live_calls=live_calls)
    try:
        out = _run(pw, base, body)
        print(out)
        assert done in out, out
        assert live_calls == [], f"Crawls or model calls: {live_calls}"
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def test_starter_opens_in_create_with_the_visitors_own_words(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The offer, the words, the channel and the buyer's link, at 375 and 1440 px, with no new calls."""
    _browser_test(
        monkeypatch,
        """
        def check_fields(page, key, log, start):
            exp, starter = EXPECT[key], STARTERS[key]
            s = snap(page)
            assert s["product"]["title"] == exp["title"], s["product"]
            assert s["copy"] == {"hook": exp["hook"], "caption": exp["caption"]}, s["copy"]
            assert words(page) == {"hook": exp["hook"], "caption": exp["caption"]}
            assert page.inner_text("#itemTitle") == exp["title"]
            assert s["channel"] == exp["channel"] and s["format"] == exp["format"], (s["channel"], s["format"])
            chip = page.locator(f'#channelPrimaryRow [data-channel="{exp["channel"]}"]')
            assert chip.is_visible() and chip.get_attribute("aria-pressed") == "true"
            assert s["product"]["destination_url"] == exp["link"], s["product"]
            assert s["cta"] == exp["label"], s["cta"]
            dest = page.locator("#destinationLink")
            if exp["link"]:
                assert dest.is_visible() and dest.get_attribute("href") == exp["link"]
                assert dest.inner_text().startswith(exp["destination"]), dest.inner_text()
            else:
                assert dest.is_hidden()
            assert s["source"] == "From your starter post"
            assert s["why_this"] == starter["reason"] and page.inner_text("#dailyReason") == starter["reason"]
            assert s["setupPostId"] is None and s["campaignId"] is None and s["idea_id"] is None
            assert notice_text(page) == "", notice_text(page)
            # Only from=starter was ever in the address, and Create drops it once handled.
            assert page.evaluate("() => location.search") == ""
            # No new calls: only what a plain own /today load asks for. The starter's words stay
            # in the browser: in no address and no request body.
            assert set(api(log, start)) <= PLAIN_API, sorted(set(api(log, start)) - PLAIN_API)
            assert ("POST", "/api/v1/content-plan") not in set(api(log, start))  # the week's plan is local
            for method, url, body in log["requests"][start:]:
                parts = urlsplit(url)
                where = (parts.path + "?" + parts.query).lower()
                assert "live=true" not in where, url
                for text in exp["private"]:
                    assert text not in where and text not in body.lower(), (text, method, url)
            events = page.evaluate("() => window.__ev")
            for name, props in events:
                blob = json.dumps(props).lower()
                assert all(text not in blob for text in exp["private"]), (name, props)
            assert not log["errors"], log["errors"]
            return s, events

        PLAIN_API = set()
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for width in (375, 1440):
                # Art, setup finished, with a saved profile item: the plain page opens the item; the
                # starter link opens the starter over that untouched draft, with no new calls.
                ctx, page, log = new_page(browser, width, "st-art")
                start = len(log["requests"])
                go(page, BASE + "/today")
                page.wait_for_function("() => window.museDailySnapshot().product.title === 'Speckled stoneware mug' && Boolean(window.museDailySnapshot().plan)", timeout=15000)
                PLAIN_API = set(api(log, start))
                assert ("GET", "/api/v1/account/workspace") in PLAIN_API, PLAIN_API
                plain_events = {name for name, _ in page.evaluate("() => window.__ev")}
                seed(page, "st-art", STARTERS["art"])
                start = len(log["requests"])
                go(page)
                wait_opened(page)
                s, events = check_fields(page, "art", log, start)
                assert {name for name, _ in events} <= plain_events, events
                assert stored(page, "muse.starter.opened.v1:st-art") == "flowart00001"
                assert stored(page, "muse.starter.v1:st-art") is not None  # setup keeps its copy
                if width == 375:
                    assert no_overflow(page)
                page.screenshot(path=f"{SHOTS}/art-{width}.png")
                ctx.close()

                # A consultant's booking link on LinkedIn: copied as written, with the link once.
                ctx, page, log = new_page(browser, width, "st-svc")
                seed(page, "st-svc", STARTERS["services"])
                start = len(log["requests"])
                go(page)
                wait_opened(page)
                check_fields(page, "services", log, start)
                page.select_option("#format", "text")
                copied = copy_post(page)
                exp = EXPECT["services"]
                assert copied == exp["hook"] + "\\n\\n" + exp["caption"], copied
                assert copied.count(exp["link"]) == 1, copied
                copied_events = [props for name, props in page.evaluate("() => window.__ev") if name == "post_copied"]
                assert copied_events == [{"page": "today", "workspace": "own", "platform": "linkedin", "from_move": False}], copied_events
                if width == 375:
                    assert no_overflow(page)
                page.screenshot(path=f"{SHOTS}/services-{width}.png")
                ctx.close()

                # A new account (setup not finished) whose starter asks for a reply in a newsletter.
                ctx, page, log = new_page(browser, width, "st-new")
                seed(page, "st-new", STARTERS["author"])
                start = len(log["requests"])
                go(page)
                wait_opened(page)
                check_fields(page, "author", log, start)
                copied = copy_post(page)
                exp = EXPECT["author"]
                assert copied == exp["hook"] + "\\n\\n" + exp["caption"], copied
                assert "http" not in copied and "link in my profile" not in copied, copied
                if width == 375:
                    assert no_overflow(page)
                page.screenshot(path=f"{SHOTS}/author-{width}.png")
                ctx.close()
            browser.close()
        print("STARTER_FIELDS_OK")
        """,
        "STARTER_FIELDS_OK",
    )


def test_reopening_the_link_never_overwrites_a_newer_draft(monkeypatch: pytest.MonkeyPatch) -> None:
    """Once per device per starter: a later change, or words the seller typed, always win."""
    _browser_test(
        monkeypatch,
        """
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for width in (375, 1440):
                ctx, page, log = new_page(browser, width, "st-new")
                seed(page, "st-new", STARTERS["first"])
                go(page)
                wait_opened(page)
                assert words(page) == EXPECT["first"], words(page)
                assert stored(page, "muse.starter.opened.v1:st-new") == "flowfirst001"

                # A newer starter (another flow) opens over an untouched starter draft.
                seed(page, "st-new", STARTERS["second"])
                go(page)
                wait_opened(page)
                assert words(page) == EXPECT["second"], words(page)
                assert snap(page)["format"] == "image"
                assert stored(page, "muse.starter.opened.v1:st-new") == "flowsecond01"

                # Changed without typing (a text post), then the same link again: nothing replaced.
                page.select_option("#format", "text")
                go(page)
                wait_notice(page, LINES["opened"])
                assert snap(page)["format"] == "text", snap(page)["format"]
                assert words(page) == EXPECT["second"]
                assert page.evaluate("() => location.search") == ""

                # Edited words, then the same link again: the edits win.
                page.fill("#postCaption", "My own words about the tide pools.")
                go(page)
                wait_notice(page, LINES["opened"])
                assert page.input_value("#postCaption") == "My own words about the tide pools."
                assert snap(page)["copy"]["caption"] == "My own words about the tide pools."
                if width == 375:
                    assert no_overflow(page)
                page.screenshot(path=f"{SHOTS}/reopen-{width}.png")

                # With no draft left on this device, there is nothing to overwrite: it opens again.
                neutral(page)
                page.evaluate("() => localStorage.removeItem('muse-editor-v1:daily:account:st-new')")
                go(page)
                wait_opened(page)
                assert words(page) == EXPECT["second"] and snap(page)["format"] == "image"
                assert not log["errors"], log["errors"]
                ctx.close()

                # Words typed in Create before the starter was ever opened here win as well.
                ctx, page, log = new_page(browser, width, "st-edit")
                go(page, BASE + "/today")
                page.wait_for_function("() => Boolean(window.museDailySnapshot().plan)", timeout=15000)
                page.fill("#postHook", "A hook I wrote myself")
                seed(page, "st-edit", STARTERS["first"])
                go(page)
                wait_notice(page, LINES["kept"])
                assert page.input_value("#postHook") == "A hook I wrote myself"
                s = snap(page)
                assert s["source"] != "From your starter post" and s["product"]["title"] != "Harbor Light Print", s
                assert stored(page, "muse.starter.opened.v1:st-edit") is None
                assert page.evaluate("() => location.search") == ""
                if width == 375:
                    assert no_overflow(page)
                assert not log["errors"], log["errors"]
                ctx.close()
            browser.close()
        print("STARTER_ONCE_OK")
        """,
        "STARTER_ONCE_OK",
    )


def test_create_from_the_menu_opens_the_post_they_already_made(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Plain /today: their own waiting post, with no extra calls. What they ask for, what they
    wrote and what is already done all win."""
    _browser_test(
        monkeypatch,
        """
        import time

        MENU = BASE + "/today"
        FIRST = STARTERS["first"]
        HOUR = 60 * 60 * 1000

        def settled(page):
            page.wait_for_function("() => window.museDailySnapshot && Boolean(window.museDailySnapshot().plan) && Boolean(window.museDailySnapshot().product.title)", timeout=15000)

        def their_item(page, url=MENU):
            # Without a post of theirs, Create opens the saved item. It never mentions the starter.
            go(page, url)
            settled(page)
            s = snap(page)
            assert s["source"] != "From your starter post", s
            assert "Harbor Light" not in json.dumps(s) and "Harbor Light" not in page.inner_text("main"), s
            assert notice_text(page) not in LINES.values(), notice_text(page)
            return s

        with sync_playwright() as p:
            browser = p.chromium.launch()
            for width in (375, 1440):
                ctx, page, log = new_page(browser, width, "st-plain")
                start = len(log["requests"])
                assert their_item(page)["product"]["title"] == "Speckled stoneware mug"
                before = api(log, start)
                neutral(page)
                page.evaluate("() => localStorage.removeItem('muse-editor-v1:daily:account:st-plain')")

                # Their post waits: the menu opens it, asks for nothing new and says nothing.
                seed(page, "st-plain", FIRST)
                start = len(log["requests"])
                go(page, MENU)
                wait_opened(page)
                assert words(page) == EXPECT["first"], words(page)
                assert snap(page)["product"]["title"] == "Harbor Light Print"
                asked = api(log, start)
                assert set(asked) <= set(before) and len(asked) <= len(before), (asked, before)
                assert notice_text(page) == "", notice_text(page)
                assert stored(page, "muse.starter.opened.v1:st-plain") == "flowfirst001"
                if width == 375:
                    assert no_overflow(page)
                page.screenshot(path=f"{SHOTS}/menu-{width}.png")

                # Opened once: later visits keep whatever they did with it, typed or not.
                page.select_option("#format", "text")
                go(page, MENU)
                settled(page)
                assert snap(page)["format"] == "text" and words(page) == EXPECT["first"]
                page.fill("#postCaption", "My own words about the harbor.")
                go(page, MENU)
                settled(page)
                assert page.input_value("#postCaption") == "My own words about the harbor."
                assert not log["errors"], log["errors"]
                ctx.close()

                # What they asked for wins: an item from their profile, a sample idea, a move.
                ctx, page, log = new_page(browser, width, "st-plain")
                seed(page, "st-plain", FIRST)
                assert their_item(page, MENU + "?from=profile&item=obs-art-mug")["product"]["title"] == "Speckled stoneware mug"
                assert stored(page, "muse.starter.opened.v1:st-plain") is None
                ctx.close()

                # So do words they typed here before the post reached this account.
                ctx, page, log = new_page(browser, width, "st-plain")
                go(page, MENU)
                settled(page)
                page.fill("#postHook", "A hook I wrote myself")
                seed(page, "st-plain", FIRST)
                go(page, MENU)
                settled(page)
                assert page.input_value("#postHook") == "A hook I wrote myself"
                assert snap(page)["source"] != "From your starter post"
                assert stored(page, "muse.starter.opened.v1:st-plain") is None
                ctx.close()

                # Done is done: posted, a result logged since, or a month old. The link from setup
                # still opens a posted one, because they asked for it.
                now = int(time.time() * 1000)
                for user, starter in (
                    ("st-posted", FIRST),
                    ("st-result", dict(FIRST, saved_at=now - 48 * HOUR)),
                    ("st-plain", dict(FIRST, saved_at=now - 31 * 24 * HOUR)),
                ):
                    ctx, page, log = new_page(browser, width, user)
                    seed(page, user, starter)
                    assert their_item(page)["product"]["title"] == "Speckled stoneware mug", user
                    assert stored(page, "muse.starter.opened.v1:" + user) is None, user
                    assert not log["errors"], log["errors"]
                    ctx.close()
                ctx, page, log = new_page(browser, width, "st-posted")
                seed(page, "st-posted", FIRST)
                go(page)
                wait_opened(page)
                assert words(page) == EXPECT["first"]
                ctx.close()
            browser.close()
        print("STARTER_MENU_OK")
        """,
        "STARTER_MENU_OK",
    )


def test_other_owner_guest_note_and_refused_starters_are_ignored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Only this owner's own, valid starter opens; Create opens as usual with one plain line."""
    _browser_test(
        monkeypatch,
        """
        import time

        def bad_starters():
            good = STARTERS["first"]
            out = []
            for change in (
                {"v": 2},
                {"saved_at": 0},
                {"opening": "   "},
                {"offer": {"title": "", "source_url": "", "edited": False, "from": "site"}},
                {"action": {"kind": "link", "label": "See it", "url": "javascript:alert(1)", "from": "you"}},
                {"action": {"kind": "link", "label": "", "url": "https://artshop.example/products/harbor-light-print", "from": "site"}},
                {"action": {"kind": "post", "label": "See it"}},
            ):
                out.append({**good, **change})
            return out

        with sync_playwright() as p:
            browser = p.chromium.launch()
            for width in (375, 1440):
                ctx, page, log = new_page(browser, width, "st-new")
                # Another account's starter, and a guest's sign-up note that setup has not asked about.
                seed(page, "st-other", STARTERS["art"])
                note = {"from": "home_starter", "owner_id": None, "website_url": "https://northside.test/", "creator_kind": "services",
                        "goal": "leads", "want_research": False, "at": int(time.time() * 1000), "competitors": [], "starter": STARTERS["services"]}
                page.evaluate("(n) => localStorage.setItem('muse.signup_handoff.v1', JSON.stringify(n))", note)
                other_before = stored(page, "muse.starter.v1:st-other")
                note_before = stored(page, "muse.signup_handoff.v1")
                go(page)
                wait_notice(page, LINES["missing"])
                s = snap(page)
                assert s["product"].get("placeholder") is True, s["product"]
                assert s["source"] != "From your starter post"
                body = page.inner_text("body")
                for title in ("Ash Glaze Serving Bowl", "Pipeline Review Session"):
                    assert title not in json.dumps(s) and title not in body, title
                assert stored(page, "muse.starter.v1:st-other") == other_before
                assert stored(page, "muse.signup_handoff.v1") == note_before
                assert stored(page, "muse.starter.opened.v1:st-new") is None
                assert page.evaluate("() => location.search") == ""
                if width == 375:
                    assert no_overflow(page)
                page.screenshot(path=f"{SHOTS}/missing-{width}.png")

                # A starter that setup would refuse is refused here too.
                for bad in bad_starters():
                    seed(page, "st-new", bad)
                    go(page)
                    wait_notice(page, LINES["missing"])
                    s = snap(page)
                    assert s["source"] != "From your starter post" and "Harbor Light Print" not in json.dumps(s), (bad, s)
                    assert stored(page, "muse.starter.opened.v1:st-new") is None
                assert not log["errors"], log["errors"]
                ctx.close()
            browser.close()
        print("STARTER_OWNER_OK")
        """,
        "STARTER_OWNER_OK",
    )


def test_a_social_or_community_link_the_visitor_typed_opens_as_the_destination(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Dec 26 (Nav): the visitor's own link is kept, even an Instagram profile, an event page or a
    community. Only an address that isn't a public web page is left out, with one plain line."""
    _browser_test(
        monkeypatch,
        """
        VENUES = (
            "https://www.instagram.com/saffronclay/",
            "https://m.facebook.com/events/12345/",
            "https://www.meetup.com/harbor-art-walk/",
        )
        # Setup and Create both accept these starters (http(s), no credentials), but buyers can't
        # open them: localhost, an IP address, a name without a dot.
        UNSAFE = (
            "https://localhost/shop",
            "http://127.0.0.1:8000/shop",
            "https://harborshop/sketches",
        )

        def starter_for(i, url):
            return dict(STARTERS["venue"], flow_id=f"flowvenue{i:03d}", action={"kind": "link", "label": "See it here", "url": url, "from": "you"})

        with sync_playwright() as p:
            browser = p.chromium.launch()
            for width in (375, 1440):
                ctx, page, log = new_page(browser, width, "st-venue")
                for i, url in enumerate(VENUES):
                    seed(page, "st-venue", starter_for(i, url))
                    go(page)
                    wait_opened(page)
                    s = snap(page)
                    expected = {"hook": EXPECT["venue"]["hook"], "caption": EXPECT["venue"]["caption"] + ": " + url}
                    assert s["product"]["destination_url"] == url, s["product"]
                    assert words(page) == expected, words(page)
                    assert page.locator("#destinationLink").is_visible()
                    assert page.get_attribute("#destinationLink", "href") == url
                    assert s["why_this"] == "From your starter post. Edit the words, then copy them when they are ready.", s["why_this"]
                    assert notice_text(page) == "", notice_text(page)
                    assert stored(page, "muse.starter.opened.v1:st-venue") == f"flowvenue{i:03d}"
                if width == 375:
                    assert no_overflow(page)
                page.screenshot(path=f"{SHOTS}/venue-{width}.png")
                # Edit details offers the visitor's link, and the copied post carries it once.
                page.click("#openSetup")
                assert page.input_value("#productLink") == VENUES[-1]
                page.click("#closeSetup")
                page.select_option("#format", "text")
                copied = copy_post(page)
                assert copied == EXPECT["venue"]["hook"] + "\\n\\n" + EXPECT["venue"]["caption"] + ": " + VENUES[-1], copied
                assert copied.count(VENUES[-1]) == 1, copied

                # An address buyers can't open is left out, with one plain line.
                for j, url in enumerate(UNSAFE, len(VENUES)):
                    seed(page, "st-venue", starter_for(j, url))
                    go(page)
                    wait_opened(page)
                    s = snap(page)
                    assert s["product"]["destination_url"] == "", s["product"]
                    assert url not in json.dumps(s), (url, s)
                    wait_notice(page, LINES["refused"])
                    assert words(page) == EXPECT["venue"], words(page)
                    assert page.locator("#destinationLink").is_hidden()
                    assert s["why_this"] == "From your starter post. Add the link buyers should use before you post."
                    assert stored(page, "muse.starter.opened.v1:st-venue") == f"flowvenue{j:03d}"
                page.click("#openSetup")
                assert page.input_value("#productLink") == ""
                page.click("#closeSetup")
                assert not log["errors"], log["errors"]
                ctx.close()
            browser.close()
        print("STARTER_VENUE_OK")
        """,
        "STARTER_VENUE_OK",
    )


def test_signed_out_link_asks_to_sign_in_then_opens_like_an_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Signed out: the existing 'Sign in to open' pattern. Signing in on the page opens the starter."""
    _browser_test(
        monkeypatch,
        """
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for width in (375, 1440):
                ctx, page, log = new_page(browser, width)
                go(page)
                wait_notice(page, LINES["signin"])
                button = page.locator("#notice button", has_text="Sign in")
                assert button.is_visible()
                if width == 375:
                    box = button.bounding_box()
                    assert box and box["height"] >= 44, box  # the phone rule for .secondary
                    assert no_overflow(page)
                page.screenshot(path=f"{SHOTS}/signed-out-{width}.png")
                button.click()
                page.wait_for_function(DIALOG, timeout=5000)
                page.keyboard.press("Escape")
                assert page.evaluate("() => location.search") == "?from=starter"
                assert snap(page)["source"] != "From your starter post"

                # The same visitor signs in on this page: it reloads and opens their starter.
                page.evaluate("([o, s]) => localStorage.setItem('muse.starter.v1:' + o, JSON.stringify(s))", ["st-guest", STARTERS["author"]])
                page.evaluate("() => localStorage.setItem('muse.autoimport.tried.v1:st-guest', 'today,create')")
                ctx.add_cookies([{"name": "muse_e2e_user", "value": "st-guest", "url": BASE}])
                with page.expect_navigation(wait_until="networkidle", timeout=15000):
                    page.evaluate("() => { window.museAccount.refresh(); }")
                wait_opened(page)
                exp = EXPECT["author"]
                assert words(page) == {"hook": exp["hook"], "caption": exp["caption"]}, words(page)
                assert snap(page)["product"]["title"] == exp["title"]
                assert LINES["signin"] not in notice_text(page)
                assert page.evaluate("() => location.search") == ""
                assert stored(page, "muse.starter.opened.v1:st-guest") == "flowbook0001"
                assert not log["errors"], log["errors"]
                ctx.close()
            browser.close()
        print("STARTER_SIGNED_OUT_OK")
        """,
        "STARTER_SIGNED_OUT_OK",
    )


# ---------------------------------------------------------------------------------------------
# Node checks: Create decides like setup does, and the opening line split keeps every word.
# ---------------------------------------------------------------------------------------------
def _js_function(src: str, name: str) -> str:
    start = src.index(f"  function {name}(")
    end = src.index("\n  }\n", start) + len("\n  }\n")
    return src[start:end]


def _js_const(src: str, name: str) -> str:
    match = re.search(rf"^  const {name} = .*;$", src, re.M)
    assert match, name
    return match.group(0)


def _node(script: str) -> Any:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    proc = subprocess.run(
        [node, "-e", script], capture_output=True, text=True, check=False, timeout=30
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def test_create_checks_a_starter_the_way_setup_does() -> None:
    welcome = (STATIC / "welcome.js").read_text(encoding="utf-8")
    today = (STATIC / "today.js").read_text(encoding="utf-8")
    setup_check = "\n".join(
        [
            _js_const(welcome, "SIGNUP_HANDOFF_MAX_AGE_MS"),
            _js_const(welcome, "STARTER_CHANNELS"),
            _js_const(welcome, "KIND_TO_TYPE"),
            _js_function(welcome, "starterText"),
            _js_function(welcome, "starterLink"),
            _js_function(welcome, "validStarter"),
        ]
    )
    create_check = "\n".join(
        [
            _js_const(today, "STARTER_CHANNELS"),
            _js_function(today, "starterText"),
            _js_function(today, "starterLink"),
            _js_function(today, "validStarter"),
        ]
    )
    good = _starters()["first"]
    cases: list[Any] = [
        good,
        _starters()["author"],
        None,
        "starter",
        [good],
        {**good, "v": 2},
        {**good, "v": "1"},
        {**good, "saved_at": 0},
        {**good, "saved_at": "1766400000000"},
        {**good, "saved_at": 1},  # years old: the owner's own key has no age limit in either
        {**good, "opening": " \u0007 "},
        {**good, "opening": "x" * 700},
        {**good, "opening": "First line\tstays.\nSecond line\u0000 too."},
        {**good, "offer": {"title": ""}},
        {**good, "offer": {"title": "  A\u0001title   with  gaps " + "y" * 200}},
        {**good, "channel": "tiktok"},
        {**good, "channel": "pinterest"},
        {**good, "flow_id": "f" * 80},
        {**good, "reason": "r" * 400},
        {**good, "action": {"kind": "link", "label": "See", "url": "javascript:alert(1)"}},
        {
            **good,
            "action": {"kind": "link", "label": "See", "url": "https://user:pw@artshop.example/x"},
        },
        {**good, "action": {"kind": "link", "label": "See", "url": "ftp://artshop.example/x"}},
        {**good, "action": {"kind": "link", "label": "", "url": "https://artshop.example/x"}},
        {
            **good,
            "action": {"kind": "link", "label": "L" * 300, "url": "https://ARTSHOP.example/a b"},
        },
        {**good, "action": {"kind": "reply", "label": "R" * 300}},
        {**good, "action": {"kind": "reply", "label": "  "}},
        {**good, "action": {"kind": "post", "label": "See"}},
        {**good, "action": None},
    ]
    script = f"""
    const setupCheck = (() => {{ {setup_check}
      return validStarter; }})();
    const createCheck = (() => {{ {create_check}
      return validStarter; }})();
    const cases = {json.dumps(cases)};
    const shared = (s, title) => s && {{ saved_at: s.saved_at, flow_id: s.flow_id, title, opening: s.opening, goal: s.goal,
      channel: s.channel, reason: s.reason, action: {{ kind: s.action.kind, label: s.action.label, url: s.action.url || '' }} }};
    console.log(JSON.stringify(cases.map((c) => {{
      const s = setupCheck(c, {{ ignoreAge: true }});
      const t = createCheck(c);
      return [shared(s, s && s.offer.title), shared(t, t && t.title)];
    }})));
    """
    results = _node(script)
    assert len(results) == len(cases)
    for case, (setup_says, create_says) in zip(cases, results, strict=True):
        assert setup_says == create_says, (case, setup_says, create_says)
    accepted = [setup_says is not None for setup_says, _ in results]
    assert (
        accepted[:2] == [True, True] and accepted.count(True) >= 10 and accepted.count(False) >= 12
    ), accepted


def test_setup_home_and_create_agree_on_which_post_is_still_waiting() -> None:
    """Dec 27: welcome.js (setup, Home) and today.js (Create) each decide it. Same words, same answer."""
    welcome = (STATIC / "welcome.js").read_text(encoding="utf-8")
    today = (STATIC / "today.js").read_text(encoding="utf-8")
    hour, day = 3600, 24 * 3600
    # (title, seconds since it was saved, posted [title, seconds ago], results [seconds ago], waiting)
    cases: list[tuple[str, int, list[tuple[Any, int]], list[int], bool]] = [
        ("Harbor Light Print", hour, [], [], True),
        ("Harbor Light Print", 29 * day, [], [], True),
        ("Harbor Light Print", 31 * day, [], [], False),
        ("Harbor Light Print", hour, [("  harbor light, PRINT!", 60)], [], False),
        ("Harbor Light Print", hour, [("Tide Pool Study", 60)], [], True),
        # An older post of the same thing is last month's, not this one.
        ("Harbor Light Print", hour, [("Harbor Light Print", 5 * day)], [], True),
        # Marked posted on a clock a few hours behind still counts.
        ("Harbor Light Print", hour, [("Harbor Light Print", 5 * hour)], [], False),
        ("Harbor Light Print", 2 * day, [], [hour], False),
        ("Harbor Light Print", 2 * day, [], [3 * day], True),
        ("Écharpe d'été", hour, [("echarpe d ete", 60)], [], True),
        ("春の版画", hour, [("春の版画。", 60)], [], False),
    ]
    script = f"""
    const setup = (() => {{ {_js_function(welcome, "starterWaiting")}
      return starterWaiting; }})();
    const create = (() => {{ {_js_function(today, "starterWaiting")}
      return starterWaiting; }})();
    const now = Date.now();
    const at = (ago) => new Date(now - ago * 1000).toISOString();
    const out = {json.dumps(cases)}.map(([title, age, posted, results]) => {{
      const doc = {{
        starter_posts: posted.map(([offer_ref, ago]) => ({{ offer_ref, posted_at: at(ago) }})),
        outcomes: results.map((ago, i) => i % 2 ? {{ date: at(ago) }} : {{ created_at: at(ago) }}),
      }};
      return [setup(title, now - age * 1000, doc), create(title, now - age * 1000, doc)];
    }});
    // A document that is missing, or holds something unexpected, never hides their post.
    for (const doc of [null, undefined, {{}}, {{ starter_posts: 'x', outcomes: null }}, {{ starter_posts: [null, 3], outcomes: [null] }}]) {{
      out.push([setup('Harbor Light Print', now - 1000, doc), create('Harbor Light Print', now - 1000, doc)]);
    }}
    console.log(JSON.stringify(out));
    """
    results = _node(script)
    expected = [case[-1] for case in cases] + [True] * 5
    assert results == [[want, want] for want in expected], list(zip(cases, results, strict=False))


def test_opening_line_split_keeps_every_word_in_order() -> None:
    today = (STATIC / "today.js").read_text(encoding="utf-8")
    long_line = " ".join(["harbor"] * 40)  # 279 characters, no sentence end
    cases = [
        (
            "Ash Glaze Serving Bowl. Wheel-thrown stoneware.",
            "Ash Glaze Serving Bowl",
            "Ash Glaze Serving Bowl.",
            "Wheel-thrown stoneware.",
        ),
        (
            "St. Ives Harbor Print. A morning view.",
            "St. Ives Harbor Print",
            "St. Ives Harbor Print.",
            "A morning view.",
        ),
        (
            "Sale today! Everything ships Monday.",
            "Sale today!",
            "Sale today!",
            "Everything ships Monday.",
        ),
        (
            "Lanterns at Low Tide is a novel. It is quiet.",
            "Lanterns at Low Tide",
            "Lanterns at Low Tide is a novel.",
            "It is quiet.",
        ),
        ("Only the title", "Only the title", "Only the title", ""),
        (
            "A line without an end\nand a second line.",
            "Title elsewhere",
            "A line without an end",
            "and a second line.",
        ),
        ("First line.\r\nSecond line.\r\nThird.", "Other", "First line.", "Second line.\nThird."),
        (long_line + ". Next.", "Other", None, None),
        (
            "Version 2.0 of the guide is out. Read it.",
            "Other",
            "Version 2.0 of the guide is out.",
            "Read it.",
        ),
    ]
    script = f"""
    {_js_function(today, "splitStarterOpening")}
    const cases = {json.dumps([[opening, title] for opening, title, _, _ in cases])};
    console.log(JSON.stringify(cases.map(([o, t]) => splitStarterOpening(o, t))));
    """
    results = _node(script)
    norm = lambda text: " ".join(text.split())  # noqa: E731
    for (opening, _title, hook, rest), got in zip(cases, results, strict=True):
        assert got["hook"] and len(got["hook"]) <= 180 and "\n" not in got["hook"], got
        assert norm(got["hook"] + " " + got["rest"]) == norm(opening), (opening, got)
        if hook is not None:
            assert got == {"hook": hook, "rest": rest}, (opening, got)
    assert results[7]["hook"] == " ".join(["harbor"] * 25), results[
        7
    ]  # cut at a word, not mid-word


def test_starter_contracts_match_setup_and_the_home_page() -> None:
    today = (STATIC / "today.js").read_text(encoding="utf-8")
    welcome = (STATIC / "welcome.js").read_text(encoding="utf-8")
    demo = (STATIC / "demo-run.js").read_text(encoding="utf-8")
    page = (STATIC / "today.html").read_text(encoding="utf-8")
    assert "today.js?v=20261227-fp1" in page

    # The same key setup writes, and the same places to share the home page never picks.
    assert "const STARTER_KEY_PREFIX = 'muse.starter.v1:';" in today
    assert "const STARTER_KEY_PREFIX = 'muse.starter.v1:';" in welcome

    def hosts(src: str) -> set[str]:
        match = re.search(r"const VENUE_HOSTS = \[(.*?)\];", src, re.S)
        assert match
        return set(re.findall(r"'([^']+)'", match.group(1)))

    assert hosts(today) == hosts(demo) and len(hosts(today)) >= 20

    # Every starter channel is one Create offers.
    names = re.search(r"const names = \{(.*?)\};", today, re.S)
    assert names
    create_channels = set(re.findall(r"(\w+): '", names.group(1)))
    starter_channels = set(re.findall(r"(\w+): '", _js_const(today, "STARTER_CHANNELS")))
    assert starter_channels and starter_channels <= create_channels

    # Seller-facing lines say "we", with no em dashes and no product name.
    lines = re.search(r"const STARTER_LINES = \{(.*?)\};", today, re.S)
    assert lines
    copy = set(re.findall(r"'([^']+)'", lines.group(1))) | {LINES["signin"]}
    assert set(LINES.values()) <= copy | {LINES["signin"]}
    for text in copy:
        assert "—" not in text and "Muse" not in text, text
    assert "notice('Sign in to open your starter post.'" in today

    # The guest sign-up note is setup's to ask about; Create never reads it.
    assert "signup_handoff" not in today
