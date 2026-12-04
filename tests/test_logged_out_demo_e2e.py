"""Playwright E2E tests for the 60-second logged-out participant demo redesign.

Verifies all 6 acceptance criteria from docs/launch/LOGGED_OUT_DEMO_DEC03.md:
1. Logged-out visitor goes from homepage to first post draft in < 60s without an account.
2. Every button in the demo does something, or is not shown (zero dead/disabled tooltips).
3. Shop link, one-sentence description, and audience pick survive into account creation & /welcome.
4. Every number in the demo carries a [sample] / [estimate] / [live] label.
5. Works on a phone (375px), one screen at a time, no sideways swipe to reach first post.
6. No Nov 3 snapshot is presented as current without a date (Nov 3, 2026).
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
import uvicorn

from src.api.main import app

REPO_ROOT = Path(__file__).resolve().parents[1]


def _find_playwright_python() -> str | None:
    candidates = [sys.executable, "/usr/bin/python3", shutil.which("python3") or ""]
    seen: set[str] = set()
    for py in candidates:
        if not py or py in seen:
            continue
        seen.add(py)
        probe = subprocess.run(
            [py, "-c", "import playwright.sync_api"],
            capture_output=True,
            text=True,
            check=False,
        )
        if probe.returncode == 0:
            return py
    return None


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def demo_server() -> str:
    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 15.0
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                break
        except OSError:
            time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture(scope="module")
def fixture_shop_server() -> str:
    """Tiny local HTTP server pretending to be a ceramicist shop."""

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            html = (
                "<!doctype html><html><head>"
                "<title>Cedar & Clay Ceramics</title>"
                "<meta name='description' "
                "content='Handmade ceramic bowls and mugs thrown in Seattle.'>"
                "</head><body><h1>Cedar & Clay Ceramics</h1>"
                "<p>Speckled Stoneware Mug - $36</p></body></html>"
            )
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))

        def log_message(self, format, *args):  # noqa: A002
            return

    port = _free_port()
    httpd = HTTPServer(("127.0.0.1", port), _Handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{port}/"
    httpd.shutdown()


def test_logged_out_demo_all_six_acceptance_criteria_375_and_1440(demo_server: str) -> None:
    """Walks the 60-second demo at 375px & 1440px and checks all 6 acceptance criteria."""
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    script = f"""
import json
import time
from playwright.sync_api import sync_playwright

BASE = {demo_server!r}

with sync_playwright() as p:
    browser = p.chromium.launch()
    # --- 1. Mobile 375px: sample shop run -> dossier -> interactive post -> carry-over ---
    ctx = browser.new_context(viewport={{"width": 375, "height": 812}})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

    page.goto(BASE + "/", wait_until="domcontentloaded")
    page.wait_for_selector("#loggedOutHeroTitle", state="visible", timeout=15000)

    # Check Hero copy & controls match spec
    hero_h1 = page.locator("#loggedOutHeroTitle").inner_text().strip()
    assert hero_h1 == "See your week's marketing, in 60 seconds."
    hero_sub = page.locator("[data-hero-subtitle]").inner_text().strip()
    assert hero_sub.startswith("Paste your shop link.")
    assert page.locator("#demoRunBtn").inner_text().strip() == "Run the 60-second demo"
    assert page.locator(".demo-type-chip").count() == 3
    assert [c.inner_text().strip() for c in page.locator(".demo-type-chip").all()] == [
        "Fine artist", "Handmade maker", "Etsy seller"
    ]
    sentence_lbl = page.locator("#demoOneSentenceToggle").inner_text().strip()
    assert sentence_lbl == "No website yet? Describe it in one sentence"
    assert page.locator("#demoExploreSampleBtn").inner_text().strip() == "Explore the sample shop"

    # AC2: Zero dead/disabled "Live analysis is off in this demo" buttons anywhere in DOM
    dead_count = page.evaluate('''() => {{
      const btns = Array.from(document.querySelectorAll('button'));
      return btns.filter(b =>
        /Live analysis is off in this demo|Re-checking needs a live server/i.test(b.title || '')
        || (b.disabled && /Needs live server/i.test(b.textContent || ''))
      ).length;
    }}''')
    assert dead_count == 0, f"Found dead demo buttons: {{dead_count}}"

    # AC5: Initial 375px viewport has zero horizontal overflow
    assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")

    # Click "Explore the sample shop" and time to first post draft (< 60s)
    t0 = time.monotonic()
    page.locator("#demoExploreSampleBtn").click()
    page.wait_for_selector("#loggedOutDemoStage:not([hidden])", state="visible", timeout=10000)
    page.wait_for_selector("#demoDossierFirstPost", state="visible", timeout=25000)
    elapsed = time.monotonic() - t0
    assert elapsed < 60.0, f"Demo took {{elapsed:.1f}}s (> 60s)"
    # Wait for Step 6 & conversion card to finish progressive reveal
    page.wait_for_selector("#demoConversionCard", state="visible", timeout=15000)

    # All 6 run steps visible and completed
    assert page.locator("#demoStepsList li.demo-step-item").count() == 6
    assert page.locator("#demoStepsList li.demo-step-item.is-completed").count() == 6

    # Sticky progress bar visible
    assert page.locator(".demo-progress-bar-wrap").is_visible()

    # AC2: Every visible button in hero + demo stage is enabled
    disabled_demo_btns = page.evaluate('''() => {{
      const root = [
        document.getElementById('loggedOutHero'),
        document.getElementById('loggedOutDemoStage'),
      ];
      const bad = [];
      for (const r of root) {{
        if (!r) continue;
        for (const b of r.querySelectorAll('button')) {{
          const rect = b.getBoundingClientRect();
          if (rect.width > 0 && rect.height > 0 && b.disabled) bad.push(b.id || b.textContent);
        }}
      }}
      return bad;
    }}''')
    assert not disabled_demo_btns, f"Disabled demo buttons found: {{disabled_demo_btns}}"

    # AC4: Every number card carries [sample] / [estimate] / [live] label
    stat_truths = page.locator("#demoDossierShop .demo-stat-tile .demo-truth").all_inner_texts()
    assert len(stat_truths) == 4, stat_truths
    assert all(t in ("[sample]", "[estimate]", "[live]") for t in stat_truths), stat_truths
    assert page.locator("#demoTimeSaved .demo-truth").inner_text().strip() == "[estimate]"
    aud_truths = page.locator("#demoDossierAudiences .demo-aud-score .demo-truth").all_inner_texts()
    assert len(aud_truths) == 3, aud_truths
    assert all(t in ("[sample]", "[estimate]", "[live]") for t in aud_truths), aud_truths
    bar_truths = page.locator("#demoDossierPriceGap .demo-price-val .demo-truth").all_inner_texts()
    assert len(bar_truths) >= 2, bar_truths
    assert all(t in ("[sample]", "[estimate]", "[live]") for t in bar_truths), bar_truths

    # AC6: Nov 3 snapshot carries full date Nov 3, 2026
    pg_text = page.locator("#demoDossierPriceGap").inner_text()
    assert "Nov 3, 2026" in pg_text, pg_text
    assert "$14–$22" in pg_text and "$60–$2,500" in pg_text, pg_text
    assert "Nov 3, 2026" in page.locator("#demoDossierFirstPost").inner_text()
    assert "Nov 3, 2026" in page.locator("#demoDossierLiveNext").inner_text()

    # Interactive audience click changes post caption
    cap_before = page.locator("#demoPostCaption").inner_text()
    page.locator("#demoDossierAudiences .demo-audience-btn[data-audience-id='collectors']").click()
    page.wait_for_timeout(150)
    cap_after = page.locator("#demoPostCaption").inner_text()
    assert cap_after != cap_before, "Clicking Collectors audience did not update post caption"
    assert "Collectors" in page.locator("#demoPostAudienceBadge").inner_text()

    # Format picker changes preview frame class & dimensions
    page.locator("#demoDossierFirstPost .demo-format-btn[data-format-id='story_9x16']").click()
    page.wait_for_timeout(120)
    assert "is-story-9x16" in (page.locator("#demoPostPreviewFrame").get_attribute("class") or "")
    assert "1080×1920" in page.locator("#demoPostFormatMeta").inner_text()

    page.locator("#demoDossierFirstPost .demo-format-btn[data-format-id='square_1x1']").click()
    page.wait_for_timeout(120)
    assert "is-square-1x1" in (page.locator("#demoPostPreviewFrame").get_attribute("class") or "")
    assert "1080×1080" in page.locator("#demoPostFormatMeta").inner_text()

    # Try another variant changes caption
    cap_v1 = page.locator("#demoPostCaption").inner_text()
    page.locator("#demoNextVariantBtn").click()
    page.wait_for_timeout(120)
    cap_v2 = page.locator("#demoPostCaption").inner_text()
    assert cap_v2 != cap_v1, "Try another variant did not change caption"
    assert "Variant 2 of 3" in page.locator("#demoVariantCounter").inner_text()

    # Copy caption & Save this draft both act and show plain status
    page.locator("#demoCopyCaptionBtn").click()
    page.wait_for_selector("#demoPostActionStatus:not([hidden])", state="visible", timeout=5000)
    assert "Caption copied" in page.locator("#demoPostActionStatus").inner_text()
    page.locator("#demoSaveDraftBtn").click()
    assert "Saved in this demo only" in page.locator("#demoPostActionStatus").inner_text()

    # AC5: Zero overflow at 375px after dossier renders; no sideways swipe to reach post
    assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
    post_box = page.locator("#demoDossierFirstPost").bounding_box()
    assert post_box is not None and post_box["x"] >= 0
    assert post_box["x"] + post_box["width"] <= 376, post_box

    # Conversion card present with exact copy
    conv_text = page.locator("#demoConversionCard").inner_text()
    assert "Run this on your shop." in conv_text
    assert "3 live Muse runs" in conv_text
    assert "you do not retype them" in conv_text

    # AC3: Carry-over into /welcome as guest (shop URL + chosen audience Collectors)
    page.locator("#demoContinueWelcomeBtn").click()
    page.wait_for_url("**/welcome?from=demo", timeout=15000)
    page.wait_for_selector("#wkDemoCarryBanner", state="visible", timeout=15000)
    banner_txt = page.locator("#wkDemoCarryBanner").inner_text()
    assert "artofsarabjitsingh.com" in banner_txt, banner_txt
    assert "Collectors" in banner_txt, banner_txt
    assert "artofsarabjitsingh.com" in page.locator("#wkWorkLink").input_value()

    # Click "No link yet? Fill in a few quick details" and verify Collectors chip is pre-selected
    page.locator("#wkSkipLinkBtn").click()
    page.wait_for_selector("#wkScreenGaps:not([hidden])", state="visible", timeout=10000)
    collectors_pressed = page.locator(
        "#wkGapsList [data-gap-key='audience.who'] .wk-chip[data-chip-value='Collectors']"
    ).get_attribute("aria-pressed")
    assert collectors_pressed == "true", f"Expected Collectors selected, got {{collectors_pressed}}"

    assert not errors, f"Console/page errors: {{errors}}"
    ctx.close()

    # --- 2. Desktop 1440px: one-sentence path (NO website) + carry-over ---
    ctx2 = browser.new_context(viewport={{"width": 1440, "height": 900}})
    page2 = ctx2.new_page()
    errors2 = []
    page2.on("pageerror", lambda e: errors2.append(str(e)))

    page2.goto(BASE + "/", wait_until="domcontentloaded")
    page2.wait_for_selector("#demoOneSentenceToggle", state="visible", timeout=15000)
    page2.locator("#demoOneSentenceToggle").click()
    page2.wait_for_selector("#demoOneSentenceInput", state="visible", timeout=5000)
    sentence = "Handmade cedar wood cutting boards and serving trays made in Oregon."
    page2.locator("#demoOneSentenceInput").fill(sentence)
    page2.locator("#demoSentenceRunBtn").click()
    page2.wait_for_selector("#demoDossierFirstPost", state="visible", timeout=25000)

    # Verify one-sentence input appears in shop card & post caption, and carries over
    assert sentence in page2.locator("#demoDossierShop").inner_text()
    assert "cedar wood cutting boards" in page2.locator("#demoPostCaption").inner_text().lower()
    # Pick First-time discoverers custom audience
    aud_sel = "#demoDossierAudiences .demo-audience-btn[data-audience-id='everyday_discoverers']"
    page2.locator(aud_sel).click()
    page2.wait_for_timeout(120)

    # Verify localStorage handoff has sentence + chosen audience
    handoff = page2.evaluate("JSON.parse(localStorage.getItem('muse.signup_handoff.v1') || 'null')")
    assert handoff and handoff["from"] == "demo", handoff
    assert handoff["description"] == sentence, handoff
    assert handoff["audience"] == "First-time discoverers", handoff

    # Navigate to /welcome and verify sentence + custom audience pre-fill Gaps screen
    page2.goto(BASE + "/welcome?from=demo", wait_until="domcontentloaded")
    page2.wait_for_selector("#wkDemoCarryBanner", state="visible", timeout=15000)
    b2 = page2.locator("#wkDemoCarryBanner").inner_text()
    assert sentence in b2, b2
    assert "First-time discoverers" in b2, b2
    page2.locator("#wkSkipLinkBtn").click()
    page2.wait_for_selector("#wkScreenGaps:not([hidden])", state="visible", timeout=10000)
    assert page2.locator("[data-gap-other='story.about']").input_value() == sentence
    aud_other = page2.locator("[data-gap-other='audience.who']").input_value()
    assert aud_other == "First-time discoverers"

    # Also verify shop-type chip pre-fill on /
    page2.goto(BASE + "/", wait_until="domcontentloaded")
    page2.locator(".demo-type-chip[data-shop-type='handmade_maker']").click()
    assert "ceramics" in page2.locator("#demoShopUrlInput").input_value().lower()
    assert not page2.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")

    assert not errors2, f"Console/page errors (1440): {{errors2}}"
    ctx2.close()
    browser.close()

print("LOGGED_OUT_DEMO_E2E_OK")
"""
    env = dict(os.environ)
    env["NO_PROXY"] = "127.0.0.1,localhost"
    env["no_proxy"] = "127.0.0.1,localhost"
    proc = subprocess.run(
        [python_bin, "-c", script],
        capture_output=True,
        text=True,
        timeout=180,
        env=env,
        check=False,
    )
    assert proc.returncode == 0 and "LOGGED_OUT_DEMO_E2E_OK" in proc.stdout, (
        f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )


def test_demo_carry_over_survives_account_creation_into_welcome_e2e(demo_server: str) -> None:
    """AC3: shop URL, one-sentence description, and chosen audience survive account creation
    and are adopted into the new signed-in user's /welcome setup without retyping."""
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    script = f"""
import json
from playwright.sync_api import sync_playwright

BASE = {demo_server!r}
SIGNED_IN_ME = {{
    "configured": True,
    "live_available": True,
    "user": {{
        "id": "demo-acct-user-1",
        "email": "maker@example.test",
        "email_verified": True,
        "plan": "free",
    }},
    "usage": {{"used": 0, "limit": 3, "remaining": 3}},
}}

with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = browser.new_context(viewport={{"width": 1280, "height": 860}})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    # 1. Guest runs the 60-second demo with a shop link + picks Collectors audience
    page.goto(BASE + "/", wait_until="domcontentloaded")
    page.wait_for_selector("#demoExploreSampleBtn", state="visible", timeout=15000)
    page.locator("#demoExploreSampleBtn").click()
    page.wait_for_selector("#demoConversionCard", state="visible", timeout=25000)
    page.locator("#demoDossierAudiences .demo-audience-btn[data-audience-id='collectors']").click()
    page.wait_for_timeout(120)

    # Also verify a one-sentence description persisted alongside URL & audience survives adoption
    page.evaluate('''() => {{
      const cur = JSON.parse(localStorage.getItem('muse.signup_handoff.v1') || '{{}}');
      cur.description = 'Hand-painted Sikh calligraphy prints from my Bay Area studio.';
      localStorage.setItem('muse.signup_handoff.v1', JSON.stringify(cur));
    }}''')

    # 2. Simulate completing account creation (signed-in session on /welcome, fresh empty workspace)
    page.route("**/api/v1/account/me*", lambda r: r.fulfill(
        status=200, content_type="application/json", body=json.dumps(SIGNED_IN_ME)
    ))
    page.route("**/api/v1/account/workspace*", lambda r: r.fulfill(
        status=200,
        content_type="application/json",
        body=json.dumps({{"version": 1, "document": {{}}}}),
    ))

    page.goto(BASE + "/welcome?from=demo", wait_until="domcontentloaded")
    page.wait_for_selector("#wkDemoCarryBanner", state="visible", timeout=15000)
    banner = page.locator("#wkDemoCarryBanner").inner_text()
    assert "artofsarabjitsingh.com" in banner, banner
    assert "Hand-painted Sikh calligraphy prints" in banner, banner
    assert "Collectors" in banner, banner
    assert "artofsarabjitsingh.com" in page.locator("#wkWorkLink").input_value()

    # Handoff was adopted & cleared for the signed-in user
    remaining_handoff = page.evaluate("localStorage.getItem('muse.signup_handoff.v1')")
    assert remaining_handoff is None, remaining_handoff

    # Pre-filled Gaps screen carries both the one-sentence description AND chosen Collectors chip
    page.locator("#wkSkipLinkBtn").click()
    page.wait_for_selector("#wkScreenGaps:not([hidden])", state="visible", timeout=10000)
    assert page.locator("[data-gap-other='story.about']").input_value() == (
        "Hand-painted Sikh calligraphy prints from my Bay Area studio."
    )
    assert page.locator(
        "#wkGapsList [data-gap-key='audience.who'] .wk-chip[data-chip-value='Collectors']"
    ).get_attribute("aria-pressed") == "true"

    assert not errors, errors
    browser.close()

print("CARRY_OVER_SIGNED_IN_OK")
"""
    env = dict(os.environ)
    env["NO_PROXY"] = "127.0.0.1,localhost"
    env["no_proxy"] = "127.0.0.1,localhost"
    proc = subprocess.run(
        [python_bin, "-c", script],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
        check=False,
    )
    assert proc.returncode == 0 and "CARRY_OVER_SIGNED_IN_OK" in proc.stdout, (
        f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )
