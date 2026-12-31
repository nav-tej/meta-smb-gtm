"""Accessibility E2E checks for Claude's handed-over files (Nov 30).

Covers:
1. Asset version pins (20261130-a11y1) and CSS guards (reduced motion, modal overscroll,
   44 px phone tap targets).
2. Both seller-memory native <dialog> modals (#smMemoryModalBackdrop and
   #smConflictModalBackdrop): showModal() modal state, accessible name (aria-labelledby +
   ARIA dialog role name), focus moves in, Tab / Shift+Tab stay inside, Escape closes,
   and focus returns to the triggering opener button.
3. Phone (375 px) tap targets >= 44 px for .sm-btn and button.jr-chip-btn.
4. Computed WCAG 2.1 contrast ratios (>= 4.5:1, computed live from getComputedStyle, never
   hard-coded) for p.eyebrow, p.jr-eyebrow, p.jr-loop-caption, and loop step badge 4.
5. Small text >= 14 px at 375 px for p.jr-loop-caption, p.sm-sub, .sample-format-meta,
   and .sample-format-disclaimer.
6. prefers-reduced-motion: reduce stops transitions in reco-actions.css.
"""

from __future__ import annotations

import json
import socket
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

import pytest
import uvicorn

from src.api.main import app
from tests.test_api_calls_per_page_e2e import _find_playwright_python

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_claude_files_a11y_versions_and_css_guards() -> None:
    """Bumped 20261130-a11y1 pins and CSS guards are present across all handed-over files."""
    expected_pins = {
        "index.html": (
            "portal-journey.css?v=20261130-a11y1",
            "reco-actions.css?v=20261130-a11y1",
            "seller-memory.css?v=20261130-a11y1",
            "seller-memory.js?v=20261226-sg1",
        ),
        "welcome.html": (
            "seller-memory.css?v=20261130-a11y1",
            "seller-memory.js?v=20261226-sg1",
        ),
        "today.html": (
            "seller-memory.css?v=20261130-a11y1",
            "seller-memory.js?v=20261226-sg1",
        ),
        "creator.html": (
            "seller-memory.css?v=20261130-a11y1",
            "seller-memory.js?v=20261226-sg1",
        ),
        "profile.html": (
            "seller-memory.css?v=20261130-a11y1",
            "seller-memory.js?v=20261226-sg1",
            "profile.js?v=20261231-owner1",
        ),
        "digest.html": ("portal-journey.css?v=20261130-a11y1",),
        "progress.html": ("reco-actions.css?v=20261130-a11y1",),
    }
    for page, pins in expected_pins.items():
        html = (REPO_ROOT / f"src/api/static/{page}").read_text(encoding="utf-8")
        for pin in pins:
            assert pin in html, f"{page} missing {pin}"

    reco_css = (REPO_ROOT / "src/api/static/reco-actions.css").read_text(encoding="utf-8")
    assert "@media (prefers-reduced-motion: reduce)" in reco_css
    assert "transition: none" in reco_css
    assert "button.jr-chip-btn" in reco_css

    sm_css = (REPO_ROOT / "src/api/static/seller-memory.css").read_text(encoding="utf-8")
    assert ".sm-modal-dialog" in sm_css
    assert ".sm-modal-dialog::backdrop" in sm_css
    assert "overscroll-behavior: contain" in sm_css
    assert "@media (max-width: 760px)" in sm_css
    assert "min-height: 44px" in sm_css


def _own_workspace_doc() -> dict[str, Any]:
    return {
        "onboarding": {
            "business_name": "Kiln & Wheel Pottery",
            "business_type": "both",
            "website_url": "https://kilnandwheel.test",
            "shop_urls": ["https://kilnandwheel.test"],
            "completed": True,
            "completed_at": "2026-11-15T10:00:00Z",
            "competitors": [
                {
                    "name": "Claycraft Studio",
                    "url": "https://claycraftstudio.test",
                    "role": "similar_audience",
                    "rationale": "Stoneware mugs and Saturday beginner wheel classes.",
                    "selected": True,
                }
            ],
        },
        "preferences": {
            "goal": "More bookings",
            "audience": "Local pottery gift buyers",
            "experience": "some",
            "access": {
                "minutes_per_week": 45,
                "channels": ["instagram", "facebook"],
                "paid_budget_monthly": 0,
            },
            "taste": {"voice": "Warm and grounded"},
        },
        "memory_entries": [
            {
                "id": "mem-1",
                "key": "studio_note",
                "label": "Studio note",
                "value": "Small-batch stoneware mugs start at $42.",
                "kind": "fact",
                "scope": "shop_default",
                "source": "user_input",
                "confidence": "confirmed",
                "status": "accepted",
            }
        ],
        "competitor_entries": [],
        "voice_profile": {"tone": "Warm and grounded"},
    }


def test_claude_files_a11y_e2e() -> None:
    """Verify dialogs, tap targets, computed contrast, text size, and reduced motion."""
    pw_python = _find_playwright_python()
    if not pw_python:
        pytest.skip("Playwright not installed in available Python")

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(50):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                break
        except OSError:
            time.sleep(0.1)

    workspace_doc = _own_workspace_doc()
    signed_in_me = {
        "configured": True,
        "live_available": True,
        "user": {
            "id": "a11y-user-1",
            "email": "kiln@wheel.test",
            "email_verified": True,
        },
        "usage": {
            "plan": "starter",
            "used": 1,
            "limit": 10,
            "remaining": 9,
            "resets_at": None,
        },
    }
    seller_memory_payload = {
        "authenticated": True,
        "owner_id": "a11y-user-1",
        "version": 1,
        "preferences": workspace_doc["preferences"],
        "voice_profile": workspace_doc["voice_profile"],
        "memory_entries": workspace_doc["memory_entries"],
        "competitor_entries": workspace_doc["competitor_entries"],
        "onboarding": workspace_doc["onboarding"],
    }
    conflict_payload = {
        "detail": "Workspace version conflict",
        "server_version": 2,
        "server_preferences": {
            "goal": "Server concurrent holiday focus",
            "audience": "Local pottery gift buyers",
            "access": {"minutes_per_week": 45, "channels": ["instagram", "facebook"]},
        },
        "server_voice_profile": {"tone": "Warm and grounded"},
        "server_memory_entries": workspace_doc["memory_entries"],
        "server_competitor_entries": [],
    }
    reco_payload = {
        "summary": "Post a short wheel-throwing clip before Friday evening.",
        "recommendations": [
            {
                "id": "rec-1",
                "rank": 1,
                "title": "Show a stoneware mug coming off the wheel",
                "why": "Short studio process clips drive Saturday bookings.",
                "channel": "instagram",
                "format": "reel",
                "effort": "15 min",
                "cta_label": "Make this post",
                "artwork": "Stoneware Mug",
                "idea": "Wheel throwing reel",
            }
        ],
    }

    script = f"""
import json
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:{port}"
WORKSPACE_DOC = json.loads({json.dumps(json.dumps(workspace_doc))})
SIGNED_IN_ME = json.loads({json.dumps(json.dumps(signed_in_me))})
SELLER_MEMORY = json.loads({json.dumps(json.dumps(seller_memory_payload))})
CONFLICT_409 = json.loads({json.dumps(json.dumps(conflict_payload))})
RECO = json.loads({json.dumps(json.dumps(reco_payload))})

CONTRAST_JS = '''(selectors) => {{
    function parseRgba(str) {{
        const m = (str || '').match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)(?:,\\s*([\\d.]+))?\\)/);
        if (!m) return null;
        return [Number(m[1]), Number(m[2]), Number(m[3]), m[4] === undefined ? 1 : Number(m[4])];
    }}
    function blend(fg, bg) {{
        const a = fg[3];
        return [
            fg[0] * a + bg[0] * (1 - a),
            fg[1] * a + bg[1] * (1 - a),
            fg[2] * a + bg[2] * (1 - a),
            1,
        ];
    }}
    function effectiveBg(el) {{
        const chain = [];
        let cur = el;
        while (cur && cur.nodeType === 1) {{
            const bg = parseRgba(getComputedStyle(cur).backgroundColor);
            if (bg && bg[3] > 0) chain.push(bg);
            cur = cur.parentElement;
        }}
        let acc = [255, 255, 255, 1];
        for (let i = chain.length - 1; i >= 0; i--) {{
            acc = blend(chain[i], acc);
        }}
        return acc;
    }}
    function luminance(rgb) {{
        const lin = rgb.slice(0, 3).map((c) => {{
            const v = c / 255;
            return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
        }});
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2];
    }}
    function ratio(fg, bg) {{
        const l1 = luminance(fg);
        const l2 = luminance(bg);
        const hi = Math.max(l1, l2);
        const lo = Math.min(l1, l2);
        return (hi + 0.05) / (lo + 0.05);
    }}
    const out = {{}};
    for (const [key, sel] of Object.entries(selectors)) {{
        const el = document.querySelector(sel);
        if (!el) {{
            out[key] = {{ found: false }};
            continue;
        }}
        const cs = getComputedStyle(el);
        const bg = effectiveBg(el);
        const rawFg = parseRgba(cs.color);
        const fg = rawFg ? blend(rawFg, bg) : [0, 0, 0, 1];
        out[key] = {{
            found: true,
            color: cs.color,
            bg: `rgb(${{Math.round(bg[0])}}, ${{Math.round(bg[1])}}, ${{Math.round(bg[2])}})`,
            ratio: Number(ratio(fg, bg).toFixed(2)),
            fontSize: parseFloat(cs.fontSize),
        }};
    }}
    return out;
}}'''

def wire_mocks(page, signed_in=True):
    def handle_route(route):
        req = route.request
        url = req.url
        method = req.method
        if "/api/v1/account/me" in url:
            if signed_in:
                return route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps(SIGNED_IN_ME),
                )
            return route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({{
                    "configured": True,
                    "live_available": False,
                    "user": None,
                    "usage": None,
                }}),
            )
        if "/api/v1/account/workspace" in url:
            return route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({{
                    "owner_id": "a11y-user-1",
                    "version": 1,
                    "document": WORKSPACE_DOC,
                }}),
            )
        if "/api/v1/profile" in url and method == "GET":
            return route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({{
                    "owner_id": "a11y-user-1",
                    "version": 1,
                    "business_name": "Kiln & Wheel Pottery",
                    "cards": [],
                }}),
            )
        if "/api/v1/seller-memory/recommend" in url:
            return route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(RECO),
            )
        if "/api/v1/seller-memory/youtube-sources" in url:
            return route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({{"sources": [], "total_videos": 0}}),
            )
        if "/api/v1/seller-memory" in url:
            if method == "PUT":
                return route.fulfill(
                    status=409,
                    content_type="application/json",
                    body=json.dumps(CONFLICT_409),
                )
            return route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(SELLER_MEMORY),
            )
        if "/api/v1/daily-brief" in url:
            return route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({{"items": [], "summary": ""}}),
            )
        if "/api/v1/billing/status" in url:
            return route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({{"configured": False, "plan": "starter"}}),
            )
        if "/api/v1/events" in url:
            return route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({{"ok": True}}),
            )
        return route.continue_()

    page.route("**/api/v1/**", handle_route)


def check_dialog_a11y(page, dialog_id, opener_id, expected_name, label):
    info = page.evaluate(
        '''(id) => {{
            const d = document.getElementById(id);
            if (!d) return null;
            const labelledBy = d.getAttribute('aria-labelledby') || '';
            const heading = labelledBy ? document.getElementById(labelledBy) : null;
            return {{
                tagName: d.tagName,
                open: Boolean(d.open),
                isModal: d.matches(':modal'),
                hidden: Boolean(d.hidden),
                labelledBy,
                headingText: heading ? (heading.textContent || '').trim() : '',
                focusInside: d.contains(document.activeElement),
                activeTag: document.activeElement?.tagName || '',
                activeId: document.activeElement?.id || '',
            }};
        }}''',
        dialog_id,
    )
    assert info is not None, f"{{label}}: missing #{{dialog_id}}"
    assert info["tagName"] == "DIALOG", f"{{label}}: expected DIALOG, got {{info}}"
    assert info["open"] is True, f"{{label}}: dialog not open: {{info}}"
    assert info["isModal"] is True, f"{{label}}: dialog not opened with showModal(): {{info}}"
    assert info["hidden"] is False, f"{{label}}: dialog still hidden: {{info}}"
    assert info["labelledBy"], f"{{label}}: missing aria-labelledby: {{info}}"
    assert info["headingText"] == expected_name, (
        f"{{label}}: expected heading '{{expected_name}}', got {{info}}"
    )
    # Verify accessible role + name through Playwright's accessibility tree.
    assert page.get_by_role("dialog", name=expected_name).count() == 1, (
        f"{{label}}: get_by_role('dialog', name='{{expected_name}}') did not match"
    )
    assert info["focusInside"] is True, f"{{label}}: focus did not move inside dialog: {{info}}"

    # Verify Tab and Shift+Tab stay inside the dialog on every press.
    for step in range(14):
        page.keyboard.press("Tab")
        inside = page.evaluate(
            "(id) => document.getElementById(id)?.contains(document.activeElement) || false",
            dialog_id,
        )
        assert inside, f"{{label}}: Tab escaped dialog at step {{step}}"

    for step in range(6):
        page.keyboard.press("Shift+Tab")
        inside = page.evaluate(
            "(id) => document.getElementById(id)?.contains(document.activeElement) || false",
            dialog_id,
        )
        assert inside, f"{{label}}: Shift+Tab escaped dialog at step {{step}}"

    # Escape must close the modal dialog and return focus to opener_id.
    page.keyboard.press("Escape")
    page.wait_for_timeout(120)
    after = page.evaluate(
        '''(args) => {{
            const d = document.getElementById(args.dialogId);
            return {{
                open: Boolean(d?.open),
                hidden: Boolean(d?.hidden),
                activeId: document.activeElement?.id || '',
                activeTag: document.activeElement?.tagName || '',
            }};
        }}''',
        {{"dialogId": dialog_id}},
    )
    assert after["open"] is False, f"{{label}}: Escape did not close dialog: {{after}}"
    assert after["hidden"] is True, f"{{label}}: Escape did not set hidden=true: {{after}}"
    assert after["activeId"] == opener_id, (
        f"{{label}}: Escape did not return focus to #{{opener_id}} (got {{after}})"
    )


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page_errors = []

    # 1. Dialog keyboard focus, Tab trap, Escape close, focus return + tap targets at 375 & 1440 px
    viewports = [
        ("desktop_1440", {{"width": 1440, "height": 900}}),
        ("phone_375", {{"width": 375, "height": 812}}),
    ]
    for vp_name, vp in viewports:
        ctx = browser.new_context(viewport=vp)
        page = ctx.new_page()
        page.on("pageerror", lambda err, n=vp_name: page_errors.append(f"{{n}}: {{err}}"))
        wire_mocks(page, signed_in=True)
        page.goto(BASE + "/profile", wait_until="networkidle")
        page.wait_for_selector("#smOpenMemoryBtn", state="visible", timeout=10000)

        overflow = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        assert overflow <= 1, f"{{vp_name}} own profile overflow: {{overflow}}px"

        # Expand context panel so .sm-btn controls and #smSaveDefaultBtn are visible.
        if page.locator("#smExpandContextBtn").count() > 0:
            expand_btn = page.locator("#smExpandContextBtn")
            if expand_btn.is_visible() and expand_btn.get_attribute("aria-expanded") != "true":
                expand_btn.click()
                page.wait_for_selector("#smSaveDefaultBtn", state="visible", timeout=5000)

        # Open memory modal via keyboard Enter from #smOpenMemoryBtn
        open_mem_btn = page.locator("#smOpenMemoryBtn")
        open_mem_btn.scroll_into_view_if_needed()
        open_mem_btn.focus()
        page.keyboard.press("Enter")
        page.wait_for_selector("#smMemoryModalBackdrop[open]", timeout=5000)
        page.wait_for_timeout(80)
        check_dialog_a11y(
            page,
            "smMemoryModalBackdrop",
            "smOpenMemoryBtn",
            "What we remember",
            f"{{vp_name}}_memory_dialog",
        )

        # Trigger 409 conflict modal via keyboard Enter on #smSaveDefaultBtn
        page.fill("#smCtxGoal", "Launch autumn mug collection")
        save_btn = page.locator("#smSaveDefaultBtn")
        save_btn.scroll_into_view_if_needed()
        save_btn.focus()
        page.keyboard.press("Enter")
        page.wait_for_selector("#smConflictModalBackdrop[open]", timeout=5000)
        page.wait_for_timeout(80)

        # Confirm all three conflict choices keep their wording
        conflict_buttons = page.evaluate(
            '''() => [
                document.getElementById('smConflictKeepMineBtn')?.textContent?.trim(),
                document.getElementById('smConflictUseSavedBtn')?.textContent?.trim(),
                document.getElementById('smConflictMergeBtn')?.textContent?.trim(),
            ]'''
        )
        assert conflict_buttons == [
            "Keep my changes",
            "Use saved elsewhere",
            "Merge both edits",
        ], f"{{vp_name}} conflict buttons changed: {{conflict_buttons}}"

        check_dialog_a11y(
            page,
            "smConflictModalBackdrop",
            "smSaveDefaultBtn",
            "Your profile changed in another browser or tab",
            f"{{vp_name}}_conflict_dialog",
        )

        # At 375 px, check .sm-btn tap targets >= 44 px and p.sm-sub >= 14 px
        if vp_name == "phone_375":
            sm_metrics = page.evaluate(
                '''() => {{
                    const btns = [...document.querySelectorAll('.sm-btn')]
                        .filter((b) => {{
                            const r = b.getBoundingClientRect();
                            return r.width > 0 && r.height > 0 && !b.closest('[hidden]');
                        }})
                        .map((b) => ({{
                            id: b.id || b.textContent.trim().slice(0, 24),
                            height: Number(b.getBoundingClientRect().height.toFixed(1)),
                        }}));
                    const subs = [...document.querySelectorAll('p.sm-sub')]
                        .filter((p) => {{
                            return p.getBoundingClientRect().height > 0 && !p.closest('[hidden]');
                        }})
                        .map((p) => Number(parseFloat(getComputedStyle(p).fontSize).toFixed(2)));
                    return {{ btns, subs }};
                }}'''
            )
            assert sm_metrics["btns"], "No visible .sm-btn found at 375 px"
            small_sm_btns = [b for b in sm_metrics["btns"] if b["height"] < 44]
            assert not small_sm_btns, f"375 px .sm-btn < 44 px: {{small_sm_btns}}"
            assert sm_metrics["subs"], "No visible p.sm-sub found at 375 px"
            assert all(sz >= 14 for sz in sm_metrics["subs"]), (
                f"375 px p.sm-sub < 14 px: {{sm_metrics['subs']}}"
            )
            print("SM_PHONE_METRICS:", json.dumps(sm_metrics))

        ctx.close()

    # 2. Sample Home at 375 px: button.jr-chip-btn >= 44 px, 4 computed contrasts >= 4.5:1,
    #    small text >= 14 px, and prefers-reduced-motion: reduce check
    ctx = browser.new_context(viewport={{"width": 375, "height": 812}})
    page = ctx.new_page()
    page.on("pageerror", lambda err: page_errors.append(f"sample_375: {{err}}"))
    wire_mocks(page, signed_in=False)
    page.goto(BASE + "/?workspace=sample", wait_until="networkidle")
    page.wait_for_selector("button.jr-chip-btn", state="visible", timeout=10000)

    overflow = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    assert overflow <= 1, f"sample_375 overflow: {{overflow}}px"

    chip_heights = page.evaluate(
        '''() => [...document.querySelectorAll('button.jr-chip-btn')]
            .filter((b) => b.getBoundingClientRect().height > 0)
            .map((b) => ({{
                text: b.textContent.trim(),
                height: Number(b.getBoundingClientRect().height.toFixed(1)),
            }}))'''
    )
    assert chip_heights, "No visible button.jr-chip-btn found at 375 px"
    small_chips = [c for c in chip_heights if c["height"] < 44]
    assert not small_chips, f"375 px button.jr-chip-btn < 44 px: {{small_chips}}"
    print("CHIP_HEIGHTS_375:", json.dumps(chip_heights))

    contrast_res = page.evaluate(
        CONTRAST_JS,
        {{
            "p_eyebrow": "p.eyebrow",
            "p_jr_eyebrow": "p.jr-eyebrow",
            "p_jr_loop_caption": "p.jr-loop-caption",
            "loop_badge_4": ".jr-loop li.c3 span",
            "loop_badge_2": ".jr-loop li.c4 span",
            "sample_format_meta": ".sample-format-meta",
            "sample_format_disclaimer": ".sample-format-disclaimer",
        }},
    )
    print("CONTRAST_AND_TEXT_375:", json.dumps(contrast_res))
    for key in ("p_eyebrow", "p_jr_eyebrow", "p_jr_loop_caption", "loop_badge_4", "loop_badge_2"):
        item = contrast_res[key]
        assert item["found"], f"Missing element for {{key}}"
        assert item["ratio"] >= 4.5, f"Contrast fail for {{key}}: {{item}}"

    for key in ("p_jr_loop_caption", "sample_format_meta", "sample_format_disclaimer"):
        item = contrast_res[key]
        assert item["found"], f"Missing element for {{key}}"
        assert item["fontSize"] >= 14.0, f"Font size < 14 px for {{key}}: {{item}}"

    # Verify prefers-reduced-motion: reduce stops reco-actions.css transitions
    page.emulate_media(reduced_motion="reduce")
    page.wait_for_timeout(80)
    chip_transition = page.evaluate(
        "() => getComputedStyle(document.querySelector('button.jr-chip-btn')).transitionDuration"
    )
    assert chip_transition == "0s", (
        f"Expected 0s transition under reduced motion, got {{chip_transition}}"
    )

    ctx.close()
    browser.close()
    assert not page_errors, f"Uncaught page errors: {{page_errors}}"
"""

    try:
        proc = subprocess.run(
            [pw_python, "-c", script], capture_output=True, text=True, timeout=180
        )
    finally:
        server.should_exit = True

    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
