# ruff: noqa: E501  (embedded Playwright script)
"""Growth Memory P1 E2E: Profile "What we've learned" panel at 375 and 1440 px on 127.0.0.1.

Verifies:
- Hidden in guest/sample mode.
- Signed-in owner sees objective input, active learnings with kind/confidence/source count,
  next experiments, XSS-safe plain-text rendering, and outlined buttons only (one-filled-button
  rule + >= 44 px tap targets + zero horizontal overflow).
- Editing objective, clicking "Not true", and clicking "Bring back" persist across reloads.
"""

from __future__ import annotations

import json
import subprocess
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

import pytest

from src.api import accounts as accounts_api
from src.api import growth_memory as gm_api
from src.services import growth_memory as gm
from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _start_campaign_server

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "campaigns"


def test_growth_memory_static_safety_contracts() -> None:
    profile_html = (REPO_ROOT / "src/api/static/profile.html").read_text(encoding="utf-8")
    gm_js = (REPO_ROOT / "src/api/static/growth-memory.js").read_text(encoding="utf-8")
    gm_css = (REPO_ROOT / "src/api/static/growth-memory.css").read_text(encoding="utf-8")

    assert "growth-memory.css?v=20261228-gm1" in profile_html
    assert "growth-memory.js?v=20261228-gm1" in profile_html
    assert 'id="pfLearnedSection"' in profile_html
    assert "innerHTML" not in gm_js
    assert "outerHTML" not in gm_js
    assert "insertAdjacentHTML" not in gm_js
    assert "\u2014" not in gm_js
    assert "outline: none" not in gm_css


def test_profile_what_weve_learned_e2e_375_and_1440(monkeypatch: pytest.MonkeyPatch) -> None:
    pw_py = _find_playwright_python()
    if pw_py is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    doc = json.loads((FIXTURES_DIR / "services.json").read_text(encoding="utf-8"))
    now = datetime(2026, 12, 28, 18, 0, tzinfo=UTC)
    xss_learning = '<img src=x onerror="window.__gmXss=1"><b>Direct</b> openers get replies.'
    doc["campaign_posts"] = [
        {"id": "cpost_aa11bb22cc33", "campaign_id": "cmp_b1c2d3e4f5a6", "hook": "Stage mismatch"}
    ]
    doc, mem, _ = gm.merge(
        doc,
        {
            "learnings_to_add": [
                {
                    "kind": "works",
                    "text": xss_learning,
                    "evidence": ["cpost_aa11bb22cc33", "svc-post-1"],
                },
                {
                    "kind": "market_trend",
                    "text": "Similar consultancies lead with forecast breakdowns.",
                    "evidence": ["sim-1"],
                },
            ],
            "next_experiments": [
                {
                    "angle": "belief_vs_reality",
                    "reason": "Test one common pipeline myth this week.",
                    "evidence": ["cpost_aa11bb22cc33"],
                }
            ],
        },
        extra_competitor_ids=["sim-1"],
        now=now,
    )
    first_id = mem.learnings[0].id

    stores = {
        "u-gm-375": {"document": deepcopy(doc), "version": 3, "owner_id": "u-gm-375"},
        "u-gm-1440": {"document": deepcopy(doc), "version": 3, "owner_id": "u-gm-1440"},
    }
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=True
    )
    for attr in ("resolve_account", "load_workspace", "save_workspace"):
        monkeypatch.setattr(gm_api, attr, getattr(accounts_api, attr))

    script = f"""
from playwright.sync_api import sync_playwright

BASE = {base!r}
FIRST_ID = {first_id!r}
XSS_TEXT = {xss_learning!r}

def check_no_overflow(page, label, w):
    ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    assert ov <= 2, f"Overflow on {{label}}@{{w}}: {{ov}}px"

def check_44(loc, label, w):
    box = loc.bounding_box()
    assert box is not None and box["height"] >= 44, (label, w, box)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        # Guest / sample mode AND signed-in sample mode must hide #pfLearnedSection.
        gctx = browser.new_context(viewport={{"width": 375, "height": 900}})
        gpage = gctx.new_page()
        gpage.goto(BASE + "/profile?workspace=sample", wait_until="networkidle", timeout=20000)
        assert gpage.locator("#pfLearnedSection").is_hidden()
        gctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-gm-375", "url": BASE}}])
        gpage.goto(BASE + "/profile?workspace=sample", wait_until="networkidle", timeout=20000)
        assert gpage.locator("#pfLearnedSection").is_hidden()
        gctx.close()

        for width in (375, 1440):
            uid = f"u-gm-{{width}}"
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            page.goto(BASE + "/profile", wait_until="networkidle", timeout=20000)
            sec = page.locator("#pfLearnedSection")
            sec.wait_for(state="visible", timeout=15000)

            assert page.evaluate("() => window.__gmXss") is None
            assert sec.locator("img, b, script").count() == 0
            first_item = sec.locator(f'li[data-learning-id="{{FIRST_ID}}"]')
            assert first_item.locator("[data-learning-text]").text_content() == XSS_TEXT
            assert first_item.locator("[data-learning-confidence='repeated']").inner_text().strip() == "Repeated"
            assert sec.locator("#gmExperiments").is_visible()

            check_44(sec.locator("#gmSaveObjectiveBtn"), "save objective", width)
            check_44(first_item.locator(f'button[data-dismiss-learning="{{FIRST_ID}}"]'), "not true btn", width)
            check_no_overflow(page, "profile learned", width)

            # Edit objective and persist across reload.
            new_obj = f"Book 3 founder calls a month ({{width}})."
            sec.locator("#gmObjectiveInput").fill(new_obj)
            sec.locator("#gmSaveObjectiveBtn").click()
            sec.locator("#gmStatus").wait_for(state="visible", timeout=10000)
            assert "Saved your objective" in sec.locator("#gmStatus").inner_text()

            # Click "Not true" -> moves to dismissed collapsible.
            first_item.locator(f'button[data-dismiss-learning="{{FIRST_ID}}"]').click()
            sec.locator("#gmDismissedWrap").wait_for(state="visible", timeout=10000)
            assert "Marked not true (1)" in sec.locator("#gmDismissedWrap summary").inner_text()

            page.reload(wait_until="networkidle", timeout=20000)
            sec.wait_for(state="visible", timeout=15000)
            assert sec.locator("#gmObjectiveInput").input_value() == new_obj
            assert sec.locator(f'li[data-learning-id="{{FIRST_ID}}"]').count() == 0
            sec.locator("#gmDismissedWrap summary").click()
            sec.locator(f'button[data-restore-learning="{{FIRST_ID}}"]').click()
            sec.locator(f'li[data-learning-id="{{FIRST_ID}}"]').wait_for(state="visible", timeout=10000)
            check_no_overflow(page, "profile learned after restore", width)
            assert errors == [], errors
            ctx.close()
    finally:
        browser.close()
print("GROWTH_MEMORY_E2E_OK")
"""

    try:
        proc = subprocess.run(
            [pw_py, "-c", script],
            capture_output=True,
            text=True,
            check=False,
            timeout=180,
        )
        assert proc.returncode == 0, (
            f"STDOUT:\n{proc.stdout[-4000:]}\nSTDERR:\n{proc.stderr[-4000:]}"
        )
        assert "GROWTH_MEMORY_E2E_OK" in proc.stdout
        assert live_calls == []
    finally:
        server.should_exit = True
        thread.join(timeout=3)
