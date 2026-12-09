"""Dec 8: Create starts a new draft on the seller's own channel.

A consultant who told setup "LinkedIn" opened Create from the nav on Instagram. A new draft now
starts on the first saved channel Create offers; a recovered draft and a move handoff keep theirs.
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


def run(browser, kind, channels, entries=(), before=None):
    ctx = browser.new_context(viewport={"width": WIDTH, "height": 900})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    doc = {
        "onboarding": {
            "business_name": "Seller Example",
            "business_type": kind,
            "shop_urls": ["https://seller.example/"],
            "completed_at": "2026-12-01T12:00:00Z",
        },
        "preferences": {
            "access": {"minutes_per_week": 30, "channels": list(channels)},
            "memory_entries": list(entries),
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

    # A new services draft starts on LinkedIn (neutral draft, then a draft from a profile item).
    for entries in ((), (SERVICE,)):
        ctx, page, errors = run(browser, "services", ["linkedin", "website"], entries)
        open_today(page)
        assert pressed(page) == ["linkedin"], (entries, pressed(page))
        assert page.evaluate("window.museDailySnapshot().channel") == "linkedin"
        assert page.locator("#channelTip").inner_text() == (
            "Add your link to the post. Lead with the point, and reply to the comments you get."
        )
        if entries:
            assert "Homepage Positioning Audit" in page.locator("#itemTitle").inner_text()
        # The seller's own choice is kept on this device: X survives a reload.
        page.click("[data-channel=x]")
        page.wait_for_timeout(200)
        page.goto(BASE + "/api/v1/health", wait_until="load")
        open_today(page)
        assert pressed(page) == ["x"], pressed(page)
        if entries:
            # "Make a post" from Profile on a recovered draft keeps the seller's channel too.
            page.goto(BASE + "/api/v1/health", wait_until="load")
            open_today(page, "/today?workspace=own&from=profile&item=svc-audit")
            assert "Homepage Positioning Audit" in page.locator("#itemTitle").inner_text()
            assert pressed(page) == ["x"], pressed(page)
        assert not errors, errors
        ctx.close()

    # The first channel Create offers wins ("website" is not a Create channel).
    ctx, page, errors = run(browser, "products", ["website", "facebook", "instagram"])
    open_today(page)
    assert pressed(page) == ["facebook"], pressed(page)
    assert not errors, errors
    ctx.close()

    # Nothing saved: Instagram, as before.
    ctx, page, errors = run(browser, "services", [])
    open_today(page)
    assert pressed(page) == ["instagram"], pressed(page)
    assert not errors, errors
    ctx.close()

    # A move handoff's channel wins over the saved one.
    handoff = {
        "owner_id": USER["id"],
        "workspace_mode": "own",
        "title": "Share one recent project",
        "action": "Post about one project",
        "channel": "instagram",
        "recommendation_id": "move-ig",
    }

    def seed_handoff(page):
        page.evaluate(
            "([k, v]) => localStorage.setItem(k, JSON.stringify(v))",
            ["muse.sm.handoff.saved-channel-owner.move-ig", handoff],
        )

    ctx, page, errors = run(browser, "services", ["linkedin"], before=seed_handoff)
    open_today(page, "/today?workspace=own&sm_handoff=move-ig")
    assert pressed(page) == ["instagram"], pressed(page)
    assert not errors, errors
    ctx.close()
    browser.close()
"""


@pytest.mark.parametrize("width", [375, 1440])
def test_create_starts_on_the_saved_channel(create_server: str, width: int) -> None:
    result = subprocess.run(
        ["/usr/bin/python3", "-c", SCRIPT, create_server, str(width)],
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert result.returncode == 0, f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
