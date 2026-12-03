"""Competitor suggestions in setup are real, and guests are led to an account without losing work.

Setup step 3 used to "suggest" competitors from a saved example made for nplusalpha.com (Clutch,
Upwork, Toptal), ticked and saved for every seller, with invented pottery shops as a fallback. It
now asks Muse to suggest shops from the seller's own website (1 run), unticked. A guest who asks
for suggestions, or wants a shop analyzed on the home page, is asked to create a free account;
after sign-in the setup wizard keeps their progress and the shops they added.
"""

from __future__ import annotations

import json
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
    rr = (STATIC_DIR / "research-run.js").read_text(encoding="utf-8")
    assert "/api/v1/setup/runs" in rr
    assert "/steps/market" in rr
    assert "window.museAccount?.open" in rr
    for gone in ("research-example", "desertceramics", "earthandclay", "artisankiln", "clutch"):
        assert gone not in rr, gone

    page = (STATIC_DIR / "welcome.html").read_text(encoding="utf-8")
    main_html = page[page.index("<main") : page.index("</main>")]
    assert "—" not in main_html
    assert "no card required" in main_html.lower()

    home = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    # A guest no longer gets a silent no-op from "Request analysis".
    assert "!window.museAccount.liveReady()) return;" not in home
    assert "promptForLiveRuns(url, btn); return; }" in home
    assert "if (li?.dataset?.url) return li.dataset.url;" in home


def test_signup_loop_and_real_suggestions_e2e(live_server_url: str) -> None:
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    shop_url = "https://mountainpottery.example/"
    site_card = {
        "business_name": "Mountain Pottery Studio",
        "domain": "mountainpottery.example",
        "website_url": shop_url,
        "offers": [],
        "channels": [],
        "photos": [],
        "pages_read": 4,
    }

    def _steps(s1: str, s2: str, s3: str, s4: str, mlog: list[str] | None = None) -> list[dict]:
        return [
            {
                "key": "site",
                "number": 1,
                "label": "Read your site",
                "status": s1,
                "progress_pct": 100 if s1 == "completed" else 0,
                "eta_seconds": 0,
                "logs": ["Reading mountainpottery.example"],
            },
            {
                "key": "market",
                "number": 2,
                "label": "Your offer & similar businesses",
                "status": s2,
                "progress_pct": 100 if s2 == "completed" else 0,
                "eta_seconds": 0 if s2 == "completed" else 12,
                "logs": mlog or [],
            },
            {
                "key": "audiences",
                "number": 3,
                "label": "Who buys from you",
                "status": s3,
                "progress_pct": 100 if s3 == "completed" else 0,
                "eta_seconds": 0 if s3 == "completed" else 5,
                "logs": [],
            },
            {
                "key": "posts",
                "number": 4,
                "label": "Your first posts",
                "status": s4,
                "progress_pct": 0,
                "eta_seconds": 8,
                "logs": [],
            },
        ]

    mock_runs = {
        "create": {
            "run_id": "run-loop-1",
            "owner_id": None,
            "status": "needs_account",
            "current_step": 1,
            "progress_pct": 25,
            "eta_seconds": 20,
            "steps": _steps("completed", "needs_account", "pending", "pending"),
            "cards": {"site": site_card},
            "similar_businesses": [],
            "audiences": [],
            "first_posts": [],
            "log": ["Reading mountainpottery.example"],
            "logs": [],
        },
        "claim": {
            "claimed": True,
            "run_id": "run-loop-1",
            "owner_id": "u-loop-1",
            "status": "site_ready",
            "current_step": 2,
            "progress_pct": 25,
            "eta_seconds": 20,
            "steps": _steps("completed", "pending", "pending", "pending"),
            "cards": {"site": site_card},
            "similar_businesses": [],
            "audiences": [],
            "first_posts": [],
            "log": [],
            "logs": [],
        },
        "market": {
            "run_id": "run-loop-1",
            "owner_id": "u-loop-1",
            "status": "market_ready",
            "current_step": 2,
            "progress_pct": 75,
            "eta_seconds": 8,
            "steps": _steps(
                "completed",
                "completed",
                "completed",
                "pending",
                ["Checked 2, keeping 2 closest"],
            ),
            "cards": {
                "site": site_card,
                "offer": {
                    "title": "Handmade stoneware mugs",
                    "bullets": [
                        {"text": "Stoneware mugs", "source_url": shop_url, "is_guess": False}
                    ],
                    "search_phrases": ["handmade stoneware mugs"],
                },
            },
            "similar_businesses": [
                {
                    "id": "sim-1",
                    "name": "Kiln Row Ceramics",
                    "domain": "kilnrow.example",
                    "url": "https://kilnrow.example",
                    "verified": True,
                    "overall_fit_score": 4.3,
                    "fit_scores": [
                        {
                            "criterion": "offer_match",
                            "label": "Offer match",
                            "score": 5,
                            "reason": "Shared mugs",
                        },
                        {
                            "criterion": "audience_overlap",
                            "label": "Buyer overlap",
                            "score": 4,
                            "reason": "Gift buyers",
                        },
                        {
                            "criterion": "channel_and_price_fit",
                            "label": "Channel & price fit",
                            "score": 4,
                            "reason": "Same channels",
                        },
                    ],
                    "selected": True,
                    "status": "proposed",
                }
            ],
            "audiences": [],
            "first_posts": [],
            "log": [],
            "logs": [],
        },
    }

    runner_script = textwrap.dedent(
        f"""
        import json
        from playwright.sync_api import sync_playwright

        BASE = "{live_server_url}"
        USER = {{"id": "u-loop-1", "email": "maker@mountainpottery.example",
                "email_verified": True}}
        SHOP = "{shop_url}"
        MOCK = json.loads({json.dumps(mock_runs)!r})

        def open_page(browser, width=1440):
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            page = ctx.new_page()
            s = {{"signed_in": False, "claimed": 0, "market_calls": 0, "example": 0}}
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
                if url.endswith("/api/v1/setup/runs") and route.request.method == "POST":
                    return reply(route, MOCK["create"])
                if url.endswith("/api/v1/setup/runs/run-loop-1/claim"):
                    s["claimed"] += 1
                    return reply(route, MOCK["claim"])
                if url.endswith("/api/v1/setup/runs/run-loop-1/steps/market"):
                    s["market_calls"] += 1
                    return reply(route, MOCK["market"])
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

            # 1. Guest runs Step 1 on /welcome -> sign-in gate -> signs in -> claimed & Step 2 runs
            ctx, page, s, errors = open_page(browser, width=375)
            page.goto(BASE + "/welcome", wait_until="domcontentloaded")
            page.wait_for_selector("#rrWebsiteInput:visible", timeout=10000)
            page.fill("#rrWebsiteInput", SHOP)
            page.click("#rrStartBtn")
            page.wait_for_selector("#rrSignInGate:visible", timeout=10000)
            page.click("#rrSignInContinueBtn")
            assert "see who buys from you" in dialog_text(page).lower()
            assert s["market_calls"] == 0 and s["example"] == 0
            page.keyboard.press("Escape")

            s["signed_in"] = True
            page.evaluate("window.museAccount.refresh()")
            page.wait_for_selector("#rrSimilarSection:visible", timeout=10000)
            assert s["claimed"] == 1 and s["market_calls"] == 1
            assert "Kiln Row Ceramics" in page.locator("#rrSimilarSection").inner_text()
            assert not page.evaluate(
                "document.documentElement.scrollWidth > document.documentElement.clientWidth")
            assert not errors, errors
            ctx.close()

            # 2. Guest on home adds a shop: free-account prompt, then /welcome after sign-in.
            ctx, page, s, errors = open_page(browser)
            page.goto(BASE + "/", wait_until="networkidle")
            page.fill("#addCompetitorInput", "https://rival-shop.example")
            page.locator("#addCompetitorInput").press("Enter")
            assert "analyze rival-shop.example" in dialog_text(page)
            row = page.locator("#sellerList li.added").last
            assert "Sign in to analyze" in row.inner_text(), row.inner_text()
            assert handoff(page)["competitors"] == ["https://rival-shop.example/"], handoff(page)
            page.keyboard.press("Escape")

            s["signed_in"] = True
            page.evaluate("window.museAccount.refresh()")
            page.wait_for_url("**/welcome", timeout=15000)
            page.wait_for_selector("#rrStartPanel:not([hidden])", timeout=10000)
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
