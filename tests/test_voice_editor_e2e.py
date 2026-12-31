# ruff: noqa: E501  (embedded Playwright script)
"""Real-browser E2E test for Profile's 'Your voice' editor at 375 and 1440 px on 127.0.0.1."""

from __future__ import annotations

import copy
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from src.services.voice_profile import build_voice_profile
from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _start_campaign_server

REPO_ROOT = Path(__file__).resolve().parents[1]
STATIC = REPO_ROOT / "src" / "api" / "static"
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "campaigns"


def _load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES_DIR / f"{name}.json").read_text(encoding="utf-8"))


def test_voice_editor_static_safety_and_copy_contracts() -> None:
    """Zero innerHTML, zero em dashes, zero 'Muse' in seller copy, reduced-motion guard, pins."""
    js = (STATIC / "voice-editor.js").read_text(encoding="utf-8")
    css = (STATIC / "profile.css").read_text(encoding="utf-8")
    html = (STATIC / "profile.html").read_text(encoding="utf-8")

    assert "innerHTML" not in js
    assert "outerHTML" not in js
    assert "insertAdjacentHTML" not in js
    assert "\u2014" not in js, "No em dashes in voice-editor.js"
    assert "\u2014" not in html, "No em dashes in profile.html"
    # Seller-facing strings in voice-editor.js must say "we", never "Muse" (ignore header/event names).
    cleaned_js = js.replace("X-Muse-Owner", "").replace("museVoiceEditor", "").replace("muse:", "")
    assert "Muse" not in cleaned_js
    assert "voice-editor.js?v=20261229-ve2" in html
    assert "profile.js?v=20261231-owner2" in html
    assert "profile.css?v=20261228-ve1" in html
    assert "prefers-reduced-motion" in css
    assert "outline: none" not in css


def test_voice_ui_contract_node() -> None:
    """Node VM contract for voice-editor.js and voice-feedback.js owner/409 safety."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node runtime not installed in this environment")
    contract = REPO_ROOT / "tests" / "voice_ui_contract.cjs"
    proc = subprocess.run(
        [node, str(contract)],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "VOICE UI CONTRACT PASSED" in proc.stdout


def test_profile_your_voice_editor_e2e_375_and_1440(monkeypatch: pytest.MonkeyPatch) -> None:
    """Signed-in seller edits all VoiceProfile fields at 375 and 1440 px via /api/v1/voice/profile,
    sees origin pills update, survives reload, escapes HTML, and stays hidden in sample mode."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    scanned = build_voice_profile(
        [
            "Just finished fresh stoneware mugs from the kiln! Grab yours today.",
            "Every piece is glazed by hand in earthy sage tones. #pottery",
        ]
    )
    art_doc = _load_fixture("art")
    art_doc["voice_profile"] = scanned.model_dump(mode="json")
    svc_doc = _load_fixture("services")
    svc_doc["voice_profile"] = scanned.model_dump(mode="json")

    stores: dict[str, dict[str, Any]] = {
        "u-voice-375": {
            "document": copy.deepcopy(art_doc),
            "version": 3,
            "owner_id": "u-voice-375",
        },
        "u-voice-1440": {
            "document": copy.deepcopy(svc_doc),
            "version": 3,
            "owner_id": "u-voice-1440",
        },
    }

    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=True
    )

    # Also patch src.api.voice against the same in-memory workspace store.
    from fastapi import HTTPException

    from src.services.accounts import AccountSession

    async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = True):
        uid = request.cookies.get("muse_e2e_user")
        if not uid or uid not in stores:
            if require_verified:
                raise HTTPException(status_code=401, detail="Sign in required")
            return None
        return AccountSession(
            user_id=uid,
            email=f"{uid}@example.test",
            email_verified=True,
            access_token=f"tok-{uid}",
            session_id=None,
        )

    async def fake_load(account: AccountSession) -> dict[str, Any]:
        return copy.deepcopy(stores[account.user_id])

    async def fake_save(
        account: AccountSession,
        doc: dict[str, Any],
        expected_version: Any = None,
        expected_owner: Any = None,
    ) -> dict[str, Any]:
        cur = stores[account.user_id]
        cur["document"] = copy.deepcopy(doc)
        cur["version"] = int(cur.get("version") or 0) + 1
        return copy.deepcopy(cur)

    monkeypatch.setattr("src.api.voice.resolve_account", fake_resolve)
    monkeypatch.setattr("src.api.voice.load_workspace", fake_load)
    monkeypatch.setattr("src.api.voice.save_workspace", fake_save)

    script = f"""
from playwright.sync_api import sync_playwright

BASE = {base!r}
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for width, uid in ((375, "u-voice-375"), (1440, "u-voice-1440")):
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
            page = ctx.new_page()
            errors = []
            voice_puts = []
            workspace_puts = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            def on_req(req):
                if req.method == "PUT" and "/api/v1/voice/profile" in req.url:
                    voice_puts.append(req.url)
                if req.method == "PUT" and "/api/v1/account/workspace" in req.url:
                    workspace_puts.append(req.url)
            page.on("request", on_req)

            page.goto(BASE + "/profile", wait_until="networkidle", timeout=20000)
            page.wait_for_selector("#pfVoiceForm", state="visible", timeout=15000)

            # Check initial read origin pill and layout bounds
            read_pills = page.locator("[data-voice-origin='read']").count()
            assert read_pills >= 2, (width, read_pills)
            overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            assert overflow <= 1, (width, overflow)

            # Touch targets >= 44px on voice controls
            min_h = page.evaluate('''() => {{
                const nodes = Array.from(document.querySelectorAll("#pfVoiceForm button, #pfVoiceForm input"));
                return Math.min(...nodes.map((n) => n.getBoundingClientRect().height));
            }}''')
            assert min_h >= 43.5, (width, min_h)

            # Edit every field including XSS-shaped rule and sign-off
            page.click("[data-voice-choice='tone:expert_clear']")
            page.click("[data-voice-choice='formality:formal']")
            page.click("[data-voice-choice='uses_emojis:off']")
            page.click("[data-voice-choice='avg_hashtags:on']")
            page.click("[data-voice-choice='caption_length:short']")
            page.fill("#pfVoiceRecurringInput", "stoneware, kiln, handmade")
            page.fill("#pfVoiceAvoidWordsInput", "cheap, hustle")
            page.fill("#pfVoiceAvoidPhrasesInput", "game-changer\\nact fast today")
            page.fill("#pfVoiceSignOffInput", "<b>Warmly</b>, Maya")
            page.fill("#pfVoiceSampleLinesInput", "Each mug is wheel-thrown in small batches.\\nFired at cone 10.")

            # Add two rules and test removing one
            page.fill("#pfVoiceRuleInput", "Say collectors, not customers")
            page.click("#pfVoiceAddRuleBtn")
            page.fill("#pfVoiceRuleInput", "<img src=x onerror=window.__xss=1> No exclamation marks")
            page.click("#pfVoiceAddRuleBtn")
            page.fill("#pfVoiceRuleInput", "Temporary rule to remove")
            page.click("#pfVoiceAddRuleBtn")
            assert page.locator("#pfVoiceRuleList li").count() == 3
            page.click("[data-remove-rule='2']")
            assert page.locator("#pfVoiceRuleList li").count() == 2
            assert "2 of 10 rules" in page.locator("#pfVoiceRuleCount").inner_text()

            page.click("#pfVoiceSaveBtn")
            page.wait_for_selector("#pfVoiceStatus:not([hidden])", timeout=10000)
            assert "Saved your voice" in page.locator("#pfVoiceStatus").inner_text()
            assert len(voice_puts) == 1, voice_puts
            assert workspace_puts == [], workspace_puts
            assert page.evaluate("Boolean(window.__xss)") is False

            # Reload and verify persistence + seller origin pills
            page.reload(wait_until="networkidle", timeout=20000)
            page.wait_for_selector("#pfVoiceForm", state="visible", timeout=15000)
            assert page.get_attribute("[data-voice-choice='tone:expert_clear']", "aria-pressed") == "true"
            assert page.get_attribute("[data-voice-choice='formality:formal']", "aria-pressed") == "true"
            assert page.get_attribute("[data-voice-choice='uses_emojis:off']", "aria-pressed") == "true"
            assert page.get_attribute("[data-voice-choice='avg_hashtags:on']", "aria-pressed") == "true"
            assert page.get_attribute("[data-voice-choice='caption_length:short']", "aria-pressed") == "true"
            assert page.input_value("#pfVoiceRecurringInput") == "stoneware, kiln, handmade"
            assert page.input_value("#pfVoiceAvoidWordsInput") == "cheap, hustle"
            assert page.input_value("#pfVoiceSignOffInput") == "<b>Warmly</b>, Maya"
            assert page.locator("#pfVoiceRuleList li").count() == 2
            assert page.locator("[data-voice-origin='seller']").count() >= 5
            assert page.evaluate("Boolean(window.__xss)") is False
            overflow2 = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            assert overflow2 <= 1, (width, overflow2)
            assert errors == [], (width, errors)

            # Sample mode hides the voice editor
            page.goto(BASE + "/profile?workspace=sample", wait_until="networkidle", timeout=20000)
            assert page.locator("#voice").is_hidden()
            ctx.close()
    finally:
        browser.close()
print("VOICE_EDITOR_E2E_OK")
"""
    try:
        proc = subprocess.run(
            [pw_python, "-c", script],
            capture_output=True,
            text=True,
            check=False,
            timeout=180,
        )
        assert proc.returncode == 0 and "VOICE_EDITOR_E2E_OK" in proc.stdout, (
            f"STDOUT:\n{proc.stdout[-4000:]}\nSTDERR:\n{proc.stderr[-4000:]}"
        )
    finally:
        server.should_exit = True
        thread.join(timeout=3)

    for uid in ("u-voice-375", "u-voice-1440"):
        saved = stores[uid]["document"]["voice_profile"]
        assert saved["tone"] == "expert_clear"
        assert saved["formality"] == "formal"
        assert saved["uses_emojis"] is False
        assert saved["avg_hashtags"] >= 1
        assert saved["caption_length"] == "short"
        assert saved["rules"] == [
            "Say collectors, not customers",
            "<img src=x onerror=window.__xss=1> No exclamation marks",
        ]
        assert saved["sign_off"] == "<b>Warmly</b>, Maya"
        assert stores[uid]["document"]["preferences"]["taste"]["tone"] == "expert_clear"
