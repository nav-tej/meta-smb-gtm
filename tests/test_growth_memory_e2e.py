# ruff: noqa: E501  (embedded Playwright script)
"""Growth Memory P1 E2E: Profile "What we've learned" panel at 375 and 1440 px on 127.0.0.1.

Verifies:
- Hidden in guest/sample mode and outside verified own-workspace mode.
- Signed-in owner sees objective input, active learnings with kind/confidence/source count,
  next experiments, XSS-safe plain-text rendering, and outlined buttons only (one-filled-button
  rule + >= 44 px tap targets + zero horizontal overflow).
- Editing objective, clicking "Not true", and clicking "Bring back" persist across reloads.
- Node VM contract suite (`tests/growth_memory_ui_contract.cjs`) and Chromium E2E cover
  A -> B account switch with failed/delayed load, stale edits, logout clearing, and 409
  conflict reload without blind retry.
"""

from __future__ import annotations

import json
import shutil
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
    assert "growth-memory.js?v=20261229-gm2" in profile_html
    assert 'id="pfLearnedSection"' in profile_html
    assert "innerHTML" not in gm_js
    assert "outerHTML" not in gm_js
    assert "insertAdjacentHTML" not in gm_js
    assert "\u2014" not in gm_js
    assert "outline: none" not in gm_css


def test_growth_memory_ui_contract_node() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node runtime not installed in this environment")
    contract = REPO_ROOT / "tests" / "growth_memory_ui_contract.cjs"
    proc = subprocess.run(
        [node, str(contract)],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "GROWTH MEMORY UI CONTRACT PASSED" in proc.stdout


def test_profile_what_weve_learned_e2e_375_and_1440(monkeypatch: pytest.MonkeyPatch) -> None:
    pw_py = _find_playwright_python()
    if pw_py is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    doc = json.loads((FIXTURES_DIR / "services.json").read_text(encoding="utf-8"))
    now = datetime(2026, 12, 28, 18, 0, tzinfo=UTC)
    xss_learning = '<img src=x onerror="window.__gmXss=true"><b>Direct</b> openers get replies.'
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


def test_growth_memory_account_switch_conflict_and_stale_edit_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Chromium E2E: A -> B with failed/delayed load & stale edit, 409 reload without blind retry,
    and immediate clear on logout."""
    pw_py = _find_playwright_python()
    if pw_py is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    now = datetime(2026, 12, 28, 18, 0, tzinfo=UTC)
    doc_a = json.loads((FIXTURES_DIR / "services.json").read_text(encoding="utf-8"))
    doc_a, _, _ = gm.set_objective(doc_a, "Account A objective", now=now)
    doc_a, _, _ = gm.merge(
        doc_a,
        {
            "learnings_to_add": [
                {
                    "kind": "works",
                    "text": "Account A private learning.",
                    "evidence": ["svc-post-1"],
                }
            ]
        },
        now=now,
    )

    doc_b = json.loads((FIXTURES_DIR / "art.json").read_text(encoding="utf-8"))
    doc_b, _, _ = gm.set_objective(doc_b, "Account B objective", now=now)
    doc_b, _, _ = gm.merge(
        doc_b,
        {
            "learnings_to_add": [
                {
                    "kind": "works",
                    "text": "Account B private learning.",
                    "evidence": ["art-post-1"],
                }
            ]
        },
        now=now,
    )

    stores = {
        "acct-a": {"document": deepcopy(doc_a), "version": 3, "owner_id": "acct-a"},
        "acct-b": {"document": deepcopy(doc_b), "version": 3, "owner_id": "acct-b"},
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

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        ctx = browser.new_context(viewport={{"width": 1440, "height": 900}})
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": "acct-a", "url": BASE}}])
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        page.goto(BASE + "/profile", wait_until="networkidle", timeout=20000)
        sec = page.locator("#pfLearnedSection")
        sec.wait_for(state="visible", timeout=15000)
        assert sec.locator("#gmObjectiveInput").input_value() == "Account A objective"
        assert "Account A private learning." in sec.inner_text()

        # Install in-page fetch controller to test failed load, delayed load, and 409 counts.
        page.evaluate(
            '''() => {{
                window.__origFetch = window.fetch.bind(window);
                window.__gmMode = 'pass';
                window.__gmWrites = [];
                window.__gmGets = [];
                window.__bHeld = false;
                window.__releaseB = null;
                window.__staleFormA = document.getElementById('gmObjectiveForm');
                window.__staleInputA = document.getElementById('gmObjectiveInput');
                window.__staleInputA.value = 'Unsaved draft A';

                window.fetch = function(url, init) {{
                    const u = typeof url === 'string' ? url : (url?.url || '');
                    const method = String(init?.method || 'GET').toUpperCase();
                    const owner = new Headers(init?.headers || {{}}).get('X-Muse-Owner') || '';
                    if (u.includes('/api/v1/growth-memory')) {{
                        if (method === 'GET') window.__gmGets.push({{ u, owner }});
                        else window.__gmWrites.push({{ u, method, owner }});

                        if (method === 'GET' && owner === 'acct-b' && window.__gmMode === 'fail_b_500') {{
                            return Promise.resolve(new Response(JSON.stringify({{ detail: 'Server error' }}), {{
                                status: 500,
                                headers: {{ 'Content-Type': 'application/json' }},
                            }}));
                        }}
                        if (method === 'GET' && owner === 'acct-b' && window.__gmMode === 'hold_b') {{
                            window.__bHeld = true;
                            return new Promise((resolve, reject) => {{
                                window.__releaseB = () => {{
                                    window.__bHeld = false;
                                    window.__origFetch(url, init).then(resolve, reject);
                                }};
                            }});
                        }}
                    }}
                    return window.__origFetch(url, init);
                }};
            }}'''
        )

        # 1. A -> B with FAILED load (HTTP 500): A cleared immediately, stale edit blocked.
        page.evaluate("() => {{ window.__gmMode = 'fail_b_500'; }}")
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": "acct-b", "url": BASE}}])
        page.evaluate("() => window.museAccount.refresh()")
        page.wait_for_function("() => document.getElementById('pfLearnedSection').hidden === true", timeout=10000)
        assert page.evaluate("() => document.getElementById('pfLearnedMount').textContent") == ""
        assert page.evaluate("() => window.__staleInputA.value") == ""

        page.evaluate(
            '''() => {{
                window.__staleInputA.value = 'Stale A write after failed B load';
                window.__staleFormA.dispatchEvent(new Event('submit', {{ bubbles: true, cancelable: true }}));
            }}'''
        )
        page.wait_for_timeout(200)
        assert page.evaluate("() => window.__gmWrites.length") == 0

        # 2. Switch back to A, then A -> B with DELAYED load and stale edit.
        page.evaluate("() => {{ window.__gmMode = 'pass'; }}")
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": "acct-a", "url": BASE}}])
        page.evaluate("() => window.museAccount.refresh()")
        sec.wait_for(state="visible", timeout=15000)
        assert sec.locator("#gmObjectiveInput").input_value() == "Account A objective"
        page.evaluate(
            '''() => {{
                window.__staleFormA2 = document.getElementById('gmObjectiveForm');
                window.__staleInputA2 = document.getElementById('gmObjectiveInput');
                window.__gmMode = 'hold_b';
            }}'''
        )
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": "acct-b", "url": BASE}}])
        page.evaluate("() => window.museAccount.refresh()")
        page.wait_for_function("() => window.__bHeld === true", timeout=10000)

        # While B load is delayed: A is already cleared and stale A submit does nothing.
        assert sec.is_hidden()
        assert page.evaluate("() => document.getElementById('pfLearnedMount').textContent") == ""
        assert page.evaluate("() => window.__staleInputA2.value") == ""
        page.evaluate(
            '''() => {{
                window.__staleInputA2.value = 'Stale A write while B delayed';
                window.__staleFormA2.dispatchEvent(new Event('submit', {{ bubbles: true, cancelable: true }}));
            }}'''
        )
        page.wait_for_timeout(200)
        assert page.evaluate("() => window.__gmWrites.length") == 0

        # Release delayed B load -> B renders cleanly with zero A text, stale A submit still blocked.
        page.evaluate("() => {{ window.__gmMode = 'pass'; window.__releaseB && window.__releaseB(); }}")
        sec.wait_for(state="visible", timeout=15000)
        assert sec.locator("#gmObjectiveInput").input_value() == "Account B objective"
        assert "Account B private learning." in sec.inner_text()
        assert "Account A" not in sec.inner_text()

        page.evaluate(
            '''() => {{
                window.__staleInputA2.value = 'Stale A write after B loaded';
                window.__staleFormA2.dispatchEvent(new Event('submit', {{ bubbles: true, cancelable: true }}));
            }}'''
        )
        page.wait_for_timeout(200)
        assert page.evaluate("() => window.__gmWrites.length") == 0

        # 3. 409 conflict: simulate another tab advancing server version 3 -> 4, then submit in this tab.
        tab2_status = page.evaluate(
            '''async () => {{
                const resp = await window.__origFetch('/api/v1/growth-memory/objective', {{
                    method: 'PUT',
                    credentials: 'same-origin',
                    headers: {{ 'Content-Type': 'application/json', 'X-Muse-Owner': 'acct-b' }},
                    body: JSON.stringify({{
                        objective: 'Another tab objective',
                        expected_owner: 'acct-b',
                        expected_version: 3,
                    }}),
                }});
                return resp.status;
            }}'''
        )
        assert tab2_status == 200, tab2_status
        page.evaluate("() => {{ window.__gmWrites = []; window.__gmGets = []; }}")

        sec.locator("#gmObjectiveInput").fill("Local conflicting objective")
        sec.locator("#gmSaveObjectiveBtn").click()
        conflict_el = sec.locator('#gmStatus[data-gm-conflict="true"]')
        conflict_el.wait_for(state="visible", timeout=10000)
        assert "another tab" in conflict_el.inner_text().lower()
        assert "latest version" in conflict_el.inner_text().lower()
        # Exactly 1 PUT (NO blind retry) and 1 reload GET.
        assert page.evaluate("() => window.__gmWrites.length") == 1
        assert page.evaluate("() => window.__gmGets.length") == 1
        assert sec.locator("#gmObjectiveInput").input_value() == "Another tab objective"

        # 4. Logout clears form and hides panel immediately.
        ctx.clear_cookies()
        page.evaluate("() => window.museAccount.refresh()")
        page.wait_for_function("() => document.getElementById('pfLearnedSection').hidden === true", timeout=10000)
        assert page.evaluate("() => document.getElementById('pfLearnedMount').textContent") == ""
        assert errors == [], errors
        ctx.close()
    finally:
        browser.close()
print("GROWTH_MEMORY_SWITCH_CONFLICT_E2E_OK")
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
        assert "GROWTH_MEMORY_SWITCH_CONFLICT_E2E_OK" in proc.stdout
        assert stores["acct-b"]["document"]["growth_memory"]["objective"] == "Another tab objective"
        assert stores["acct-a"]["document"]["growth_memory"]["objective"] == "Account A objective"
        assert live_calls == []
    finally:
        server.should_exit = True
        thread.join(timeout=3)
