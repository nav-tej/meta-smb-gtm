# ruff: noqa: E501  (embedded Playwright script)
"""Playwright E2E tests for Create 'Sounds like you?' voice feedback & learned rules (375 & 1440 px)."""

from __future__ import annotations

import subprocess
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from src.api import voice as voice_api
from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _start_campaign_server

REPO_ROOT = Path(__file__).resolve().parents[1]
STATIC = REPO_ROOT / "src" / "api" / "static"


def test_voice_feedback_static_assets_and_copy_rules() -> None:
    html = (STATIC / "today.html").read_text(encoding="utf-8")
    js = (STATIC / "voice-feedback.js").read_text(encoding="utf-8")
    css = (STATIC / "voice-feedback.css").read_text(encoding="utf-8")
    assert "voice-feedback.js?v=20261229-vf2" in html
    assert "voice-feedback.css?v=20261229-vf1" in html
    assert 'id="voiceFeedbackBar"' in html
    assert "\u2014" not in js, "No em dashes in voice-feedback.js"
    assert "min-height: 44px" in css
    assert "innerHTML" not in js


def test_create_voice_feedback_and_learned_rules_e2e(monkeypatch: pytest.MonkeyPatch) -> None:
    pw = _find_playwright_python()
    if pw is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    posts = [
        {
            "id": f"cp-{i}",
            "posted": True,
            "generated": {"hook": "How customers pick a print."},
            "hook": "How collectors pick a print.",
        }
        for i in range(1, 4)
    ]
    setup_post = {
        "id": "setup-cedar",
        "hook": "We made this print from a cedar offcut.",
        "caption": "Each block leaves a different grain.",
        "channel": "instagram",
    }
    stores: dict[str, dict[str, Any]] = {
        "vf-u1": {
            "owner_id": "vf-u1",
            "version": 3,
            "document": {
                "onboarding": {
                    "business_name": "Cedar Press",
                    "website_url": "https://cedarpress.test",
                    "completed_at": "2026-12-20T00:00:00Z",
                },
                "preferences": {
                    "memory_entries": [],
                    "profile_meta": {"research": {"first_posts": [setup_post]}},
                },
                "voice_profile": {"formality": "neutral", "avg_sentence_words": 14.0},
                "campaign_posts": deepcopy(posts),
            },
        }
    }
    base, server, thread = _start_campaign_server(monkeypatch, stores, live_calls=[])
    # _start_campaign_server patches src.api.accounts; mirror onto src.api.voice too.
    from src.api import accounts as acc_api

    monkeypatch.setattr(voice_api, "resolve_account", acc_api.resolve_account)
    monkeypatch.setattr(voice_api, "load_workspace", acc_api.load_workspace)
    monkeypatch.setattr(voice_api, "save_workspace", acc_api.save_workspace)
    monkeypatch.setattr(voice_api, "trusted_mutation", lambda _req: None)

    script = f"""
import json
from playwright.sync_api import sync_playwright

BASE = {base!r}

def local_context(browser, width):
    ctx = browser.new_context(viewport={{"width": width, "height": 900}})
    ctx.route("**/*", lambda route: route.continue_() if route.request.url.startswith(BASE + "/") else route.abort())
    return ctx

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for width in (375, 1440):
            # 1. Signed out -> hidden, zero voice API calls on load
            ctx = local_context(browser, width)
            page = ctx.new_page()
            voice_reqs = []
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda r: voice_reqs.append((r.method, r.url)) if "/api/v1/voice/" in r.url else None)
            page.goto(BASE + "/today", wait_until="networkidle")
            assert page.is_hidden("#voiceFeedbackBar"), f"Expected hidden signed out @{{width}}"
            assert voice_reqs == [], voice_reqs
            assert errors == [], errors
            ctx.close()

            # 2. Sample mode -> hidden, zero voice API calls on load
            ctx = local_context(browser, width)
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": "vf-u1", "url": BASE}}])
            ctx.add_init_script("localStorage.setItem('muse.autoimport.tried.v1:vf-u1', 'today,create');")
            page = ctx.new_page()
            voice_reqs = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda r: voice_reqs.append((r.method, r.url)) if "/api/v1/voice/" in r.url else None)
            page.goto(BASE + "/today?workspace=sample", wait_until="networkidle")
            assert page.is_hidden("#voiceFeedbackBar"), f"Expected hidden in sample @{{width}}"
            assert voice_reqs == [], voice_reqs
            assert errors == [], errors
            ctx.close()

            # 3. Own workspace -> visible, zero voice API calls on load, interactive feedback + rule confirm
            ctx = local_context(browser, width)
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": "vf-u1", "url": BASE}}])
            ctx.add_init_script("localStorage.setItem('muse.autoimport.tried.v1:vf-u1', 'today,create');")
            page = ctx.new_page()
            voice_reqs = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda r: voice_reqs.append((r.method, r.url)) if "/api/v1/voice/" in r.url else None)
            url = "/today?from=setup&post=setup-cedar" if width == 375 else "/today"
            page.goto(BASE + url, wait_until="networkidle")
            page.wait_for_selector("#voiceFeedbackBar:not([hidden])", timeout=10000)
            if width == 375:
                page.wait_for_function("() => window.museDailySnapshot?.().setupPostId === 'setup-cedar'", timeout=10000)
            assert voice_reqs == [], f"Zero voice requests expected on load, got {{voice_reqs}}"
            ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
            assert ov <= 2, f"Horizontal overflow @{{width}}: {{ov}}"

            shorter_btn = page.locator('#voiceFeedbackBar button[data-vf-choice="shorter"]')
            assert shorter_btn.is_visible()
            if width == 375:
                box = shorter_btn.bounding_box()
                assert box and box["height"] >= 44, box
                shorter_btn.click()
                page.wait_for_function("() => document.getElementById('voiceFeedbackStatus')?.textContent?.includes('shorter')", timeout=10000)
                assert shorter_btn.get_attribute("aria-pressed") == "true"
                # Learned rule prompt appears from the 3 repeated edits in campaign_posts!
                page.wait_for_selector("#voiceRulePrompt:not([hidden])", timeout=10000)
                prompt_text = page.inner_text("#vfRulePromptText")
                assert "collectors" in prompt_text and "customers" in prompt_text, prompt_text
                page.click("#vfRuleAcceptBtn")
                page.wait_for_function("() => document.getElementById('voiceFeedbackStatus')?.textContent?.includes('Added rule')", timeout=10000)
                assert page.is_hidden("#voiceRulePrompt")
            else:
                # At 1440 px: test "Sounds like me" captures edited hook line
                page.fill("#postHook", "We pull every cedar block print by hand in small batches.")
                like_btn = page.locator('#voiceFeedbackBar button[data-vf-choice="sounds_like_me"]')
                like_btn.click()
                page.wait_for_function("() => document.getElementById('voiceFeedbackStatus')?.textContent?.includes('Saved.')", timeout=10000)
                assert like_btn.get_attribute("aria-pressed") == "true"

            assert errors == [], errors
            ctx.close()
    finally:
        browser.close()
print("VOICE_FEEDBACK_E2E_OK")
"""
    try:
        proc = subprocess.run(
            [pw, "-c", script], capture_output=True, text=True, check=False, timeout=180
        )
        assert proc.returncode == 0, (
            f"STDOUT:\n{proc.stdout[-3000:]}\nSTDERR:\n{proc.stderr[-3000:]}"
        )
        assert "VOICE_FEEDBACK_E2E_OK" in proc.stdout
    finally:
        server.should_exit = True
        thread.join(timeout=3)

    saved_voice = stores["vf-u1"]["document"]["voice_profile"]
    assert "shorter" in saved_voice["adjustments"]
    assert "Say collectors, not customers" in saved_voice["rules"]
    assert (
        "We pull every cedar block print by hand in small batches." in saved_voice["sample_lines"]
    )
    assert [entry["choice"] for entry in saved_voice["feedback_log"]] == [
        "shorter",
        "sounds_like_me",
    ]
    # Both interactions adjust the profile. Only the one opened from setup has post evidence.
    memory = stores["vf-u1"]["document"]["growth_memory"]
    assert memory["version"] == 1
    (learning,) = memory["learnings"]
    assert learning["kind"] == "voice"
    assert "shorter" in learning["text"]
    assert learning["evidence"] == ["setup-cedar"]
