"""Guest sign-up handoff works cleanly across Home and Setup v2 without losing work."""

from __future__ import annotations

import shutil
import socket
import subprocess
import sys
import textwrap
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
import uvicorn

from src.api.main import STATIC_DIR, app


@pytest.fixture(scope="module")
def live_server_url() -> Iterator[str]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(50):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                break
        except OSError:
            time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True


def _find_playwright_python() -> str | None:
    for candidate in (sys.executable, "/usr/bin/python3", shutil.which("python3") or ""):
        if not candidate or not Path(candidate).exists():
            continue
        probe = subprocess.run(
            [candidate, "-c", "import playwright.sync_api"],
            capture_output=True,
            text=True,
            check=False,
        )
        if probe.returncode == 0:
            return candidate
    return None


def test_setup_suggestions_are_real_and_honest_about_cost() -> None:
    wizard = (STATIC_DIR / "welcome.js").read_text(encoding="utf-8")
    start_idx = wizard.index("async function initWelcomePage")
    end_idx = wizard.index("// 2. HOME PAGE")
    init_section = wizard[start_idx:end_idx]
    for gone in ("research-example", "desertceramics", "earthandclay", "artisankiln", "clutch"):
        assert gone not in init_section.lower(), gone
    assert "window.museAccount?.open?.('signup'" in init_section
    assert "saveSignupHandoff" in init_section

    page = (STATIC_DIR / "welcome.html").read_text(encoding="utf-8")
    assert "0 runs" not in page and "completely free" not in page
    assert "—" not in page

    home = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    # A guest no longer gets a silent no-op from "Request analysis".
    assert "!window.museAccount.liveReady()) return;" not in home
    assert "promptForLiveRuns(url, btn); return; }" in home
    assert "if (li?.dataset?.url) return li.dataset.url;" in home


def test_signup_loop_and_real_suggestions_e2e(live_server_url: str) -> None:
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    runner_script = textwrap.dedent(
        f"""
        import json
        from playwright.sync_api import sync_playwright

        BASE = "{live_server_url}"
        USER = {{"id": "u-loop-1", "email": "maker@mountainpottery.example",
                "email_verified": True}}
        SHOP = "https://mountainpottery.example/"

        def open_page(browser, width=1440):
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            page = ctx.new_page()
            s = {{"signed_in": False, "example": 0}}
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            def reply(route, payload, status=200):
                route.fulfill(status=status, content_type="application/json",
                              body=json.dumps(payload))

            def handle(route):
                url = route.request.url.split("?")[0]
                if url.endswith("/api/v1/account/me"):
                    if not s["signed_in"]:
                        return reply(route, {{"configured": True, "user": None, "usage": None,
                                             "live_available": False}})
                    return reply(route, {{"configured": True, "user": USER, "live_available": True,
                                         "usage": {{"plan": "trial", "used": 0, "limit": 3,
                                                   "remaining": 3, "resets_at": None}}}})
                if "/api/v1/account/workspace" in url and s["signed_in"]:
                    return reply(route, {{"document": {{}}, "version": 1, "owner_id": USER["id"]}})
                if url.endswith("/api/v1/profile/scan"):
                    return reply(route, {{
                        "owner_id": None,
                        "version": 0,
                        "business_name": "Mountain Pottery Studio",
                        "business_type": "products",
                        "creator_kind": "art",
                        "website_url": SHOP,
                        "blocked": False,
                        "status_lines": ["Found 3 items (3 with prices)"],
                        "cards": [{{
                            "id": "what_you_sell",
                            "title": "What you sell",
                            "hidden": False,
                            "is_guess": False,
                            "entries": [{{
                                "id": "scan-1",
                                "key": "offer.item.1",
                                "label": "Item 1",
                                "value": "Stoneware Mug ($28)",
                                "source": "shop_scan",
                                "source_url": SHOP,
                                "status": "proposed",
                                "confidence": "observed",
                            }}],
                        }}],
                        "recommendations": [{{
                            "kind": "first_post",
                            "title": "Feature Stoneware Mug",
                            "detail": "Ready from your pages.",
                            "action": {{"label": "Make this post", "href": "/today"}},
                        }}],
                        "summary": None,
                        "completeness": {{"sparse": False, "reasons": [], "gaps": []}},
                        "goal_inference": {{"goals": []}},
                    }})
                if url.endswith("/api/v1/research-example"):
                    s["example"] += 1
                return route.continue_()

            page.route("**/api/v1/**", handle)
            page.route(lambda u: not u.startswith(BASE) and not u.startswith("data:"),
                       lambda r: r.abort())
            return ctx, page, s, errors

        def dialog_text(page):
            page.wait_for_selector("dialog.ma-dialog[open]", timeout=8000)
            return page.locator("dialog.ma-dialog[open]").inner_text()

        def handoff(page):
            return page.evaluate("JSON.parse(localStorage.getItem('muse.signup_handoff.v1'))")

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            # 1. A guest completes Setup v2 scan -> recs -> clicks "Create free account" ->
            #    saves muse.signup_handoff.v1; after sign-in /welcome adopts it cleanly.
            ctx, page, s, errors = open_page(browser, width=375)
            page.goto(BASE + "/welcome", wait_until="domcontentloaded")
            page.wait_for_selector("#wkScreenLink:not([hidden])", timeout=10000)
            page.fill("#wkWorkLink", SHOP)
            page.click("#wkReadPagesBtn")
            page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=10000)
            page.click("#wkToRecsBtn")
            page.wait_for_selector("#wkScreenRecs:not([hidden])", timeout=10000)
            page.click("#wkGuestSignupBtn")
            assert "Create a free account" in dialog_text(page)
            assert handoff(page)["from"] == "wizard"
            assert handoff(page)["website_url"] == SHOP

            s["signed_in"] = True
            with page.expect_navigation(timeout=15000):
                page.evaluate("window.museAccount.refresh()")
            page.wait_for_selector("#wkScreenLink:not([hidden])", timeout=10000)
            page.wait_for_function(
                "localStorage.getItem('muse_onboarding_u-loop-1') !== null", timeout=15000
            )
            assert page.evaluate("localStorage.getItem('muse_onboarding_anon')") is None
            assert handoff(page) is None
            saved = page.evaluate("JSON.parse(localStorage.getItem('muse_onboarding_u-loop-1'))")
            assert saved["shop_urls"] == [SHOP], saved
            assert not errors, errors
            ctx.close()

            # 2. A guest on home adds a shop: a free-account prompt instead of "needs a live
            #    server", and the shop is waiting in setup after sign-in.
            ctx, page, s, errors = open_page(browser)
            page.goto(BASE + "/", wait_until="domcontentloaded")
            page.wait_for_selector("#addCompetitorInput", timeout=10000)
            page.fill("#addCompetitorInput", "https://rival-shop.example")
            page.locator("#addCompetitorInput").press("Enter")
            assert "analyze rival-shop.example" in dialog_text(page)
            row = page.locator("#sellerList li.added").last
            assert "Sign in to analyze" in row.inner_text(), row.inner_text()
            assert handoff(page)["competitors"] == ["https://rival-shop.example/"], handoff(page)
            page.keyboard.press("Escape")

            #    A sample shop's "Request analysis" prompts too, without carrying it into setup.
            page.locator("#sellerList li:not(.added) .js-live-brief",
                         has_text="Request analysis").first.click()
            assert "analyze shops you choose" in dialog_text(page)
            assert handoff(page)["competitors"] == ["https://rival-shop.example/"]
            page.keyboard.press("Escape")

            s["signed_in"] = True
            page.evaluate("window.museAccount.refresh()")
            page.wait_for_url("**/welcome", timeout=15000)
            page.wait_for_selector("#wkScreenLink:not([hidden])", timeout=10000)
            page.wait_for_function(
                "localStorage.getItem('muse_onboarding_u-loop-1') !== null", timeout=15000
            )
            saved = page.evaluate("JSON.parse(localStorage.getItem('muse_onboarding_u-loop-1'))")
            urls = [c["url"] for c in saved["competitors"]]
            assert urls == ["https://rival-shop.example/"], saved["competitors"]
            assert not errors, errors
            ctx.close()
            browser.close()
        print("SIGNUP_LOOP_OK")
        """
    )
    proc = subprocess.run(
        [python_bin, "-c", runner_script], capture_output=True, text=True, timeout=240, check=False
    )
    assert proc.returncode == 0, f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
    assert "SIGNUP_LOOP_OK" in proc.stdout
