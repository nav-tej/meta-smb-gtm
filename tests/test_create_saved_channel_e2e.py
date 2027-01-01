"""Dec 8: Create starts a new draft on the seller's own channel and speaks all eight channels.

Setup drafts first posts for Instagram, Facebook, LinkedIn, Newsletter (email), Pinterest, and
Google Business Profile. Create orders the seller's own channels first, puts the rest under
"More channels", keeps 44 px targets and arrow-key navigation with zero 375 px overflow, and
opens saved channels, setup posts, and move handoffs on their matching channel.
"""

from __future__ import annotations

import socket
import subprocess
import threading
import time
from collections.abc import Iterator

import pytest
import uvicorn

from src.api.main import app
from tests.e2e_helpers import install_run_sessions


@pytest.fixture(scope="module")
def create_server() -> Iterator[str]:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    assert server.started
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=5)


SCRIPT = r"""
import json
import sys
from playwright.sync_api import sync_playwright

BASE, WIDTH = sys.argv[1], int(sys.argv[2])
USER = {"id": "saved-channel-owner", "email": "owner@seller.example", "email_verified": True}
LINK = "https://seller.example/work"
SERVICE = {
    "id": "svc-audit",
    "key": "services.1",
    "label": "Service",
    "title": "Homepage Positioning Audit",
    "value": "Homepage Positioning Audit",
    "kind": "observation",
    "source": "shop_scan",
    "status": "accepted",
    "confidence": "observed",
}


def pressed(page):
    return page.locator('[data-channel][aria-pressed="true"]').evaluate_all(
        "(els) => els.map(e => e.dataset.channel)"
    )


def assert_channel_layout(page, label):
    metrics = page.evaluate('''() => {
      const docOverflow = document.documentElement.scrollWidth > window.innerWidth;
      const row = document.getElementById('channelPrimaryRow');
      const rowRect = row ? row.getBoundingClientRect() : null;
      const rowOverflow = row
        ? (row.scrollWidth > row.clientWidth + 1 || rowRect.right > window.innerWidth + 1)
        : false;
      const buttons = [...document.querySelectorAll('#channelPicker button')]
        .filter(b => !b.hidden && b.offsetParent !== null);
      const badButtons = buttons.map(b => {
        const r = b.getBoundingClientRect();
        const rowClip = row && row.contains(b) && r.right > rowRect.right + 1;
        return {
          id: b.id || b.dataset.channel,
          w: Math.round(r.width),
          h: Math.round(r.height),
          right: Math.round(r.right),
          clipped: r.right > window.innerWidth + 1 || rowClip,
        };
      }).filter(b => b.w < 44 || b.h < 44 || b.clipped);
      const pressedCount = document.querySelectorAll('[data-channel][aria-pressed="true"]').length;
      return {
        docOverflow,
        rowOverflow,
        badButtons,
        pressedCount,
        scrollW: document.documentElement.scrollWidth,
        innerW: window.innerWidth,
      };
    }''')
    assert not metrics["docOverflow"], (label, metrics)
    assert not metrics["rowOverflow"], (label, metrics)
    assert not metrics["badButtons"], (label, metrics)
    assert metrics["pressedCount"] == 1, (label, metrics)


def pick_channel(page, channel):
    btn = page.locator(f'[data-channel="{channel}"]')
    if not btn.is_visible():
        page.click("#moreChannelsBtn")
        btn.wait_for(state="visible", timeout=5000)
    btn.click()
    page.wait_for_timeout(200)


def copy_current_text(page):
    page.select_option("#format", "text")
    page.check("#reviewed")
    page.evaluate("window.copiedCaption = null")
    page.click("#copyOnly")
    page.wait_for_function("window.copiedCaption !== null", timeout=5000)
    return page.evaluate("window.copiedCaption")


def run(browser, kind, channels, entries=(), first_posts=(), before=None, creator_kind=None):
    ctx = browser.new_context(viewport={"width": WIDTH, "height": 900})
    ctx.add_cookies([{"name": "muse_e2e_user", "value": USER["id"], "url": BASE}])
    ctx.add_init_script('''Object.defineProperty(navigator, 'clipboard', {
        value: {writeText: async text => {window.copiedCaption = text;}}
    });''')
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    doc = {
        "onboarding": {
            "business_name": "Seller Example",
            "business_type": kind,
            "creator_kind": creator_kind,
            "shop_urls": [LINK],
            "completed_at": "2026-12-01T12:00:00Z",
        },
        "preferences": {
            "access": {"minutes_per_week": 30, "channels": list(channels)},
            "memory_entries": list(entries),
            "profile_meta": {
                "research": {
                    "first_posts": list(first_posts),
                }
            },
        },
    }

    def route_api(route):
        url = route.request.url.split("?")[0]
        data = None
        if "live=true" in route.request.url:
            return route.abort()
        if url.endswith("/account/me"):
            data = {
                "configured": True,
                "user": USER,
                "live_available": False,
                "usage": {"plan": "trial", "used": 0, "limit": 3, "remaining": 3},
            }
        elif url.endswith("/account/workspace"):
            if route.request.method == "PUT":
                doc.clear()
                doc.update(json.loads(route.request.post_data)["document"])
            data = {"document": doc, "version": 1, "owner_id": USER["id"]}
        elif url.endswith("/seller-memory"):
            data = {
                "authenticated": True,
                "owner_id": USER["id"],
                "version": 1,
                "business_name": "Seller Example",
                "business_type": kind,
                "preferences": doc.get("preferences", {}),
                "voice_profile": {},
                "memory_entries": [],
                "competitor_entries": [],
                "suggested_updates": [],
                "dismiss_signals": [],
            }
        elif url.endswith("/readiness"):
            data = {
                "default_mode": "demo",
                "accounts_required": True,
                "provider_key_configured": False,
            }
        elif url.endswith("/ingest-storefront"):
            raise AssertionError("No listing scan is authorized by this fixture")
        elif url.endswith("/daily-brief"):
            data = {
                "business_name": "Seller Example",
                "items": [],
                "action_items": [],
                "overnight_changes": [],
                "overnight_note": "",
                "trends": [],
                "source": "Saved context. 0 runs spent.",
            }
        if data is None:
            return route.continue_()
        route.fulfill(status=200, content_type="application/json", body=json.dumps(data))

    page.route("**/api/v1/**", route_api)
    page.route(lambda u: not u.startswith(BASE) and not u.startswith("data:"), lambda r: r.abort())
    if before:
        page.goto(BASE + "/api/v1/health", wait_until="load")
        before(page)
    return ctx, page, errors


def open_today(page, path="/today?workspace=own"):
    page.goto(BASE + path, wait_until="networkidle")
    page.wait_for_selector("#postCaption", state="visible", timeout=10000)
    page.wait_for_timeout(200)


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)

    # 1. A new services draft starts on LinkedIn (neutral draft, then a draft from a profile item).
    for entries in ((), (SERVICE,)):
        ctx, page, errors = run(browser, "services", ["linkedin", "website"], entries)
        open_today(page)
        assert pressed(page) == ["linkedin"], (entries, pressed(page))
        assert page.evaluate("window.museDailySnapshot().channel") == "linkedin"
        assert page.locator("#channelTip").inner_text() == (
            "Add your link to the post. Lead with the point, and reply to the comments you get."
        )
        assert_channel_layout(page, f"linkedin-collapsed-{WIDTH}")
        if entries:
            assert "Homepage Positioning Audit" in page.locator("#itemTitle").inner_text()
        # More channels opens with 44 px targets and zero overflow; arrow keys move cleanly.
        page.click("#moreChannelsBtn")
        page.wait_for_selector("#channelMoreTray", state="visible", timeout=5000)
        assert_channel_layout(page, f"linkedin-expanded-{WIDTH}")
        page.locator('[data-channel="linkedin"]').focus()
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(150)
        assert pressed(page) != ["linkedin"] and len(pressed(page)) == 1, pressed(page)
        # The seller's own choice is kept on this device: X survives a reload.
        pick_channel(page, "x")
        page.goto(BASE + "/api/v1/health", wait_until="load")
        open_today(page)
        assert pressed(page) == ["x"], pressed(page)
        assert page.locator('[data-channel="x"]').is_visible()
        if entries:
            # "Make a post" from Profile on a recovered draft keeps the seller's channel too.
            page.goto(BASE + "/api/v1/health", wait_until="load")
            open_today(page, "/today?workspace=own&from=profile&item=svc-audit")
            assert "Homepage Positioning Audit" in page.locator("#itemTitle").inner_text()
            assert pressed(page) == ["x"], pressed(page)
        assert not errors, errors
        ctx.close()

    # 2. Saved new channels (email, pinterest, google_business) start there with format & help.
    saved_cases = [
        ("products", "books", ["website", "email"], "email", "text", "email text"),
        (
            "products",
            "art",
            ["pinterest", "instagram"],
            "pinterest",
            "image",
            "destination link field",
        ),
        ("services", "services", ["google_business"], "google_business", "image", "post's button"),
    ]
    for biz_type, c_kind, saved_chs, expected_ch, expected_fmt, tip_phrase in saved_cases:
        ctx, page, errors = run(browser, biz_type, saved_chs, creator_kind=c_kind)
        open_today(page)
        assert pressed(page) == [expected_ch], (expected_ch, pressed(page))
        assert page.locator(f'[data-channel="{expected_ch}"]').is_visible()
        fmt = page.input_value("#format")
        assert fmt == expected_fmt, (expected_ch, fmt)
        tip_text = page.locator("#channelTip").inner_text()
        assert tip_phrase in tip_text.lower(), (expected_ch, tip_text)
        assert "—" not in tip_text and "muse" not in tip_text.lower(), tip_text
        assert_channel_layout(page, f"saved-{expected_ch}-{WIDTH}")
        if expected_ch == "pinterest":
            dims = page.evaluate(
                "[document.getElementById('postCanvas').width,"
                " document.getElementById('postCanvas').height]"
            )
            assert dims[1] > dims[0] and dims == [1080, 1620], dims
        assert not errors, errors
        ctx.close()

    # 3. Setup posts on email, pinterest, and google_business open there (Mutations #1 & #2).
    setup_posts = [
        {
            "id": "setup-email-1",
            "channel": "email",
            "format": "newsletter",
            "offer_ref": "The Cedar Lighthouse Mystery",
            "hook": "Chapter one opens in a 1924 storm",
            "caption": "A short personal note to readers about how this mystery began.",
            "cta": "Read the first chapter on my website.",
            "why_this_post": "A direct note for your readers.",
        },
        {
            "id": "setup-pin-1",
            "channel": "pinterest",
            "format": "pin",
            "offer_ref": "Speckled Stoneware Mug",
            "hook": "Wheel-thrown speckled stoneware mug for slow mornings",
            "caption": "Glazed in warm oat and river clay, fired at cone 10.",
            "cta": "Shop the speckled mug.",
            "why_this_post": "Vertical photo pin for gift searchers.",
        },
        {
            "id": "setup-gbp-1",
            "channel": "google_business",
            "format": "post",
            "offer_ref": "Homepage Positioning Audit",
            "hook": "Spring slots open for homepage positioning audits",
            "caption": "A two-week review of your homepage copy and booking flow.",
            "cta": "Book a review.",
            "why_this_post": "Local update for nearby founders.",
        },
    ]
    setup_checks = [
        ("setup-email-1", "email", "text", True),
        ("setup-pin-1", "pinterest", "image", False),
        ("setup-gbp-1", "google_business", "image", False),
    ]
    for post_id, expected_ch, expected_fmt, expect_url_in_copy in setup_checks:
        c_kind = "books" if expected_ch == "email" else "art"
        ctx, page, errors = run(
            browser, "products", [], first_posts=setup_posts, creator_kind=c_kind
        )
        open_today(page, f"/today?workspace=own&from=setup&post={post_id}")
        assert pressed(page) == [expected_ch], (post_id, pressed(page))
        assert page.locator(f'[data-channel="{expected_ch}"]').is_visible()
        assert page.input_value("#format") == expected_fmt, (post_id, page.input_value("#format"))
        assert_channel_layout(page, f"setup-{expected_ch}-{WIDTH}")
        copied = copy_current_text(page)
        low = copied.lower()
        assert "profile link" not in low and "link in my profile" not in low, (post_id, copied)
        if expect_url_in_copy:
            assert LINK in copied, (post_id, copied)
        else:
            assert LINK not in copied, (post_id, copied)
        # "I posted this" offers a log link that names the post and its channel (Dec 9).
        page.click("#markPosted")
        log_link = page.locator("#notice a.notice-action")
        log_link.wait_for(state="visible", timeout=5000)
        log_href = log_link.get_attribute("href") or ""
        assert log_href.startswith("/progress?"), (post_id, log_href)
        assert f"channel={expected_ch}" in log_href, (post_id, log_href)
        assert "title=" in log_href, (post_id, log_href)
        assert f"post={post_id}" in log_href, (post_id, log_href)
        assert not errors, errors
        ctx.close()

    # 4. The first channel Create offers wins ("website" is not a Create channel).
    ctx, page, errors = run(browser, "products", ["website", "facebook", "instagram"])
    open_today(page)
    assert pressed(page) == ["facebook"], pressed(page)
    assert not errors, errors
    ctx.close()

    # 5. Nothing saved: Instagram, as before.
    ctx, page, errors = run(browser, "services", [])
    open_today(page)
    assert pressed(page) == ["instagram"], pressed(page)
    assert_channel_layout(page, f"default-ig-{WIDTH}")
    assert not errors, errors
    ctx.close()

    # 6. A move handoff's channel wins over the saved one (including new channels).
    for handoff_ch in ("instagram", "email", "pinterest", "google_business"):
        handoff = {
            "owner_id": USER["id"],
            "workspace_mode": "own",
            "title": "Share one recent project",
            "action": "Post about one project",
            "channel": handoff_ch,
            "recommendation_id": f"move-{handoff_ch}",
        }

        def seed_handoff(page, h=handoff):
            page.evaluate(
                "([k, v]) => localStorage.setItem(k, JSON.stringify(v))",
                [f"muse.sm.handoff.saved-channel-owner.{h['recommendation_id']}", h],
            )

        ctx, page, errors = run(browser, "services", ["linkedin"], before=seed_handoff)
        open_today(page, f"/today?workspace=own&sm_handoff=move-{handoff_ch}")
        assert pressed(page) == [handoff_ch], (handoff_ch, pressed(page))
        assert page.locator(f'[data-channel="{handoff_ch}"]').is_visible()
        assert_channel_layout(page, f"handoff-{handoff_ch}-{WIDTH}")
        assert not errors, errors
        ctx.close()

    browser.close()
"""


@pytest.mark.parametrize("width", [375, 1440])
def test_create_starts_on_the_saved_channel(
    create_server: str, width: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_run_sessions(monkeypatch, "saved-channel-owner")
    result = subprocess.run(
        ["/usr/bin/python3", "-c", SCRIPT, create_server, str(width)],
        capture_output=True,
        text=True,
        timeout=240,
    )
    assert result.returncode == 0, f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
