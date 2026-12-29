"""Phone (375 px) and keyboard accessibility E2E checks across every page and dialog.

Covers:
1. Bumped 20261129-ag2 asset version pins and reduced-motion/focus CSS guards.
2. Keyboard-only run through sign-up, plans, and the footer analytics switch at 375 and 1440 px.
3. Focus move-in, Tab/Shift+Tab trap (including links), Escape close, and focus return for
   every owned dialog (sign-in, sign-up, paid account with Manage subscription, plans, today
   item setup, progress log, tour) at 1440 px and from the 375 px mobile menu.
4. No unnamed controls or missing img alt on any page (with Claude's index.html #jrSteerInput
   isolated as the only known external exclusion), zero sideways scroll at 375 px, sticky
   footer clearance for focused inputs on /create, >= 44 px primary/main-flow tap targets,
   >= 14 px body prose, >= 4.5:1 computed text contrast, and prefers-reduced-motion compliance.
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
from tests.e2e_helpers import with_cpu_throttle
from tests.test_api_calls_per_page_e2e import _find_playwright_python

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_mobile_keyboard_versions_and_css_guards() -> None:
    """Every changed script/stylesheet is pinned at 20261129-ag2 and guards focus & motion."""
    app_pages = (
        "index.html",
        "welcome.html",
        "today.html",
        "creator.html",
        "digest.html",
        "first-ad.html",
        "progress.html",
        "profile.html",
    )
    for page in app_pages:
        html = (REPO_ROOT / f"src/api/static/{page}").read_text(encoding="utf-8")
        assert "account.css?v=20261129-ag2" in html, page
        assert "account.js?v=20261207-cp2" in html, page
        assert "analytics.js?v=20261209-ea1" in html, page
        assert "muse-shell.css?v=20261210-cw2" in html, page
        assert "muse-shell.js?v=20261225-brief1" in html, page

    assert "today.css?v=20261228-ev1" in (REPO_ROOT / "src/api/static/today.html").read_text(
        encoding="utf-8"
    )
    creator_html = (REPO_ROOT / "src/api/static/creator.html").read_text(encoding="utf-8")
    for sheet in (
        "creator.css?v=20261129-ag2",
        "creator-import.css?v=20261129-ag2",
        "creator-feedback.css?v=20261129-ag2",
        "creator-wizard.css?v=20261130-ag1",
    ):
        assert sheet in creator_html, sheet

    assert "digest.css?v=20261129-ag2" in (REPO_ROOT / "src/api/static/digest.html").read_text(
        encoding="utf-8"
    )
    assert "digest.css?v=20261129-ag2" in (REPO_ROOT / "src/api/static/progress.html").read_text(
        encoding="utf-8"
    )
    assert "first-ad.css?v=20261129-ag2" in (REPO_ROOT / "src/api/static/first-ad.html").read_text(
        encoding="utf-8"
    )

    for legal_page in ("privacy.html", "terms.html", "refunds.html"):
        html = (REPO_ROOT / f"src/api/static/legal/{legal_page}").read_text(encoding="utf-8")
        assert "legal.css?v=20261129-ag2" in html, legal_page
        assert 'src="/static/analytics.js?v=20261209-ea1" data-analytics="switch-only"' in html, (
            legal_page
        )

    for css_rel in (
        "src/api/static/account.css",
        "src/api/static/muse-shell.css",
        "src/api/static/today.css",
        "src/api/static/creator.css",
        "src/api/static/creator-feedback.css",
        "src/api/static/creator-import.css",
        "src/api/static/profile.css",
    ):
        css_text = (REPO_ROOT / css_rel).read_text(encoding="utf-8")
        assert "prefers-reduced-motion" in css_text, f"Missing reduced-motion guard in {css_rel}"
        assert "outline: none" not in css_text, f"Bare outline: none still in {css_rel}"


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
            "experience": "some",
            "access": {
                "minutes_per_week": 45,
                "channels": ["instagram", "facebook"],
                "can_change_prices": True,
                "ads_budget_band": "none",
            },
            "taste": {"tone": "warm_personal", "subjects_to_avoid": ""},
            "research_focus": "Stoneware mugs and weekend wheel classes",
            "competitor_entries": [
                {
                    "name": "Claycraft Studio",
                    "url": "https://claycraftstudio.test",
                    "role": "similar_audience",
                    "rationale": "Stoneware mugs and Saturday beginner wheel classes.",
                    "selected": True,
                }
            ],
            "version": 1,
        },
        "outcomes": [],
    }


def _start_local_server() -> tuple[uvicorn.Server, str]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(60):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                break
        except OSError:
            time.sleep(0.1)
    return server, f"http://127.0.0.1:{port}"


AUDIT_PAGE_JS = """
(opts) => {
  function isVisible(el) {
    if (!el || el.nodeType !== 1) return false;
    if (el.hidden || el.closest('[hidden]')) return false;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') return false;
    if (parseFloat(cs.opacity) === 0) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  }
  function accName(el) {
    const al = (el.getAttribute('aria-label') || '').trim();
    if (al) return al;
    const alb = (el.getAttribute('aria-labelledby') || '').trim();
    if (alb) {
      const txt = alb.split(/\\s+/)
        .map((id) => document.getElementById(id)?.textContent || '')
        .join(' ').trim();
      if (txt) return txt;
    }
    if (['INPUT', 'SELECT', 'TEXTAREA'].includes(el.tagName)) {
      if (el.id) {
        const lbl = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
        if (lbl && lbl.textContent.trim()) return lbl.textContent.trim();
      }
      const pLbl = el.closest('label');
      if (pLbl && pLbl.textContent.trim()) return pLbl.textContent.trim();
      if (el.tagName === 'INPUT' && ['button', 'submit', 'reset'].includes(el.type)) {
        if ((el.value || '').trim()) return el.value.trim();
      }
      return '';
    }
    const txt = (el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim();
    if (txt) return txt;
    const img = el.querySelector('img[alt]');
    if (img && (img.getAttribute('alt') || '').trim()) return img.getAttribute('alt').trim();
    const svgTitle = el.querySelector('svg title');
    if (svgTitle && svgTitle.textContent.trim()) return svgTitle.textContent.trim();
    const svgLabel = el.querySelector('svg[aria-label]');
    if (svgLabel && svgLabel.getAttribute('aria-label').trim()) {
      return svgLabel.getAttribute('aria-label').trim();
    }
    return '';
  }
  function parseRgba(str) {
    if (!str || str === 'transparent') return [0, 0, 0, 0];
    const m = str.match(
      /rgba?\\(\\s*([\\d.]+)[,\\s]+([\\d.]+)[,\\s]+([\\d.]+)(?:[,\\s/]+([\\d.]+))?\\s*\\)/
    );
    if (!m) return null;
    const a = m[4] === undefined ? 1 : parseFloat(m[4]);
    return [parseFloat(m[1]), parseFloat(m[2]), parseFloat(m[3]), a];
  }
  function blend(fg, bg) {
    const a = fg[3];
    return [
      fg[0] * a + bg[0] * (1 - a),
      fg[1] * a + bg[1] * (1 - a),
      fg[2] * a + bg[2] * (1 - a),
      1,
    ];
  }
  function hasGradientBg(el) {
    let cur = el;
    while (cur && cur.nodeType === 1) {
      const bgImg = getComputedStyle(cur).backgroundImage;
      if (bgImg && bgImg !== 'none') return true;
      const c = parseRgba(getComputedStyle(cur).backgroundColor);
      if (c && c[3] >= 0.999) return false;
      cur = cur.parentElement;
    }
    return false;
  }
  function effectiveBg(el) {
    const layers = [];
    let cur = el;
    while (cur && cur.nodeType === 1) {
      const c = parseRgba(getComputedStyle(cur).backgroundColor);
      if (c && c[3] > 0) {
        layers.push(c);
        if (c[3] >= 0.999) break;
      }
      cur = cur.parentElement;
    }
    let bg = [255, 255, 255, 1];
    for (let i = layers.length - 1; i >= 0; i--) bg = blend(layers[i], bg);
    return bg;
  }
  function relLum(rgb) {
    const f = (c) => {
      const s = c / 255;
      return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
    };
    return 0.2126 * f(rgb[0]) + 0.7152 * f(rgb[1]) + 0.0722 * f(rgb[2]);
  }
  function contrastRatio(fg, bg) {
    const effFg = fg[3] < 1 ? blend(fg, bg) : fg;
    const l1 = relLum(effFg);
    const l2 = relLum(bg);
    return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
  }

  const ctrlSel = [
    'button', 'a[href]', 'input:not([type="hidden"])', 'select',
    'textarea', '[role="button"]', '[role="tab"]', '[role="link"]',
  ].join(', ');
  const unnamed = [];
  for (const el of document.querySelectorAll(ctrlSel)) {
    if (!isVisible(el)) continue;
    if (opts.allowUnnamedIds && opts.allowUnnamedIds.includes(el.id)) continue;
    if (!accName(el)) unnamed.push(el.tagName + '#' + el.id + '.' + el.className);
  }

  const missingAlt = [];
  for (const img of document.querySelectorAll('img')) {
    if (!isVisible(img)) continue;
    if (!img.hasAttribute('alt')) missingAlt.push(img.getAttribute('src') || img.id || 'img');
  }

  const overflow = document.documentElement.scrollWidth - window.innerWidth;

  const textSel = [
    'main p', 'main h1', 'main h2', 'main h3', 'main li', 'main span',
    'main small', 'main label', 'main a', 'main button', 'footer',
    'dialog[open] p', 'dialog[open] label', 'dialog[open] button', 'dialog[open] a',
  ].join(', ');
  const lowContrast = [];
  if (opts.checkContrast) {
    for (const el of document.querySelectorAll(textSel)) {
      if (!isVisible(el)) continue;
      if (el.getAttribute('aria-hidden') === 'true' || el.closest('[aria-hidden="true"]')) {
        continue;
      }
      if (hasGradientBg(el)) continue;
      const directText = [...el.childNodes]
        .filter((n) => n.nodeType === 3)
        .map((n) => n.textContent.trim())
        .join('');
      if (!directText) continue;
      const cs = getComputedStyle(el);
      const fg = parseRgba(cs.color);
      if (!fg) continue;
      const bg = effectiveBg(el);
      const ratio = contrastRatio(fg, bg);
      const fs = parseFloat(cs.fontSize);
      const fw = parseInt(cs.fontWeight, 10) || 400;
      const req = (fs >= 24 || (fs >= 18.66 && fw >= 700)) ? 3.0 : 4.5;
      if (ratio < req - 0.05) {
        lowContrast.push({
          el: el.tagName + '#' + el.id + '.' + el.className,
          ratio: Math.round(ratio * 100) / 100,
          req,
          fg: cs.color,
          bg: bg.slice(0, 3).map(Math.round),
          text: directText.slice(0, 40),
        });
      }
    }
  }

  const primarySel = [
    'main .primary', 'main .ms-primary', 'main .fa-btn-primary', 'main .jr-btn-primary',
    'main button[type="submit"]', 'dialog[open] .ma-primary', 'dialog[open] .ma-secondary',
    'dialog[open] .ma-close', 'dialog[open] .ms-close', 'dialog[open] .jr-btn-primary',
    'header.ms-topbar .ms-menu-btn', 'header.ms-topbar .ms-brand',
  ].join(', ');
  const smallPrimary = [];
  if (opts.checkTapTargets) {
    for (const el of document.querySelectorAll(primarySel)) {
      if (!isVisible(el)) continue;
      const r = el.getBoundingClientRect();
      if (r.width < 43.5 || r.height < 43.5) {
        smallPrimary.push({
          el: el.tagName + '#' + el.id + '.' + el.className,
          text: accName(el).slice(0, 35),
          w: Math.round(r.width * 10) / 10,
          h: Math.round(r.height * 10) / 10,
        });
      }
    }
  }

  const bodyFont = parseFloat(getComputedStyle(document.body).fontSize);
  return { unnamed, missingAlt, overflow, lowContrast, smallPrimary, bodyFont };
}
"""


def test_mobile_keyboard_accessibility_e2e() -> None:
    """Verify keyboard flows, dialog focus traps/returns, names, tap targets, contrast, motion."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright Chromium python runtime not available")

    server, base_url = _start_local_server()
    workspace_payload = json.dumps({"document": _own_workspace_doc(), "version": 1})

    script = with_cpu_throttle(
        f"""
        import json
        from playwright.sync_api import sync_playwright

        BASE = {base_url!r}
        WORKSPACE_BODY = {workspace_payload!r}
        AUDIT_PAGE_JS = {AUDIT_PAGE_JS!r}

        SIGNED_OUT_ME = json.dumps({{
            "configured": True,
            "accounts_required": False,
            "user": None,
            "usage": None,
            "live_available": False,
            "google_oauth_enabled": True,
            "billing_configured": True,
        }})

        PAID_OWN_ME = json.dumps({{
            "configured": True,
            "accounts_required": False,
            "user": {{
                "id": "kb-user-1",
                "email": "maker@example.com",
                "email_verified": True,
            }},
            "usage": {{
                "plan": "starter",
                "limit": 20,
                "used": 3,
                "remaining": 17,
                "status": "active",
                "has_billing_portal": True,
            }},
            "live_available": True,
            "google_oauth_enabled": True,
            "billing_configured": True,
        }})

        SIGNUP_OK = json.dumps({{
            "message": "Check your inbox to confirm your email, then sign in."
        }})
        BILLING_OK = json.dumps({{"available": True, "plans": ["starter"]}})
        PREFS_OK = json.dumps({{
            "preferences": {{}},
            "recommendations": [],
            "memory_entries": [],
            "voice_profile": {{}},
        }})
        BRIEF_OK = json.dumps({{"brief": None, "watchlist": [], "moves": []}})

        def ok_json(body):
            return lambda r: r.fulfill(
                status=200, content_type="application/json", body=body
            )

        def wire_common_mocks(page, me_body):
            page.route("**/api/v1/account/me", ok_json(me_body))
            page.route("**/api/v1/account/workspace", ok_json(WORKSPACE_BODY))
            page.route("**/api/v1/account/signup", ok_json(SIGNUP_OK))
            page.route("**/api/v1/billing/status", ok_json(BILLING_OK))
            page.route("**/api/v1/ingest-storefront", ok_json('{{"items":[]}}'))
            page.route("**/api/v1/monitor", ok_json('{{"entries":[]}}'))
            page.route("**/api/v1/outcomes", ok_json('{{"outcomes":[],"summary":null}}'))
            page.route("**/api/v1/preferences**", ok_json(PREFS_OK))
            page.route("**/api/v1/daily-brief**", ok_json(BRIEF_OK))
            page.route("**/api/v1/watchlist**", ok_json('{{"checks":[]}}'))
            page.route("**/api/v1/competitors**", ok_json('{{"saved":[]}}'))

        FOCUS_COUNT_JS = '''() => {{
            const d = document.querySelector('dialog[open]');
            if (!d) return {{open: false}};
            const sel = [
                'a[href]', 'button:not([disabled])',
                'input:not([disabled]):not([type="hidden"])',
                'select:not([disabled])', 'textarea:not([disabled])',
                '[tabindex]:not([tabindex="-1"])',
            ].join(', ');
            const items = [...d.querySelectorAll(sel)].filter(
                (el) => !el.hidden && !el.closest('[hidden]') && el.getClientRects().length > 0
            );
            return {{open: true, inside: d.contains(document.activeElement), count: items.length}};
        }}'''

        TAB_STEP_JS = '''() => {{
            const d = document.querySelector('dialog[open]');
            const ae = document.activeElement;
            return {{inside: !!(d && d.contains(ae)), tag: ae ? ae.tagName : null}};
        }}'''

        AFTER_ESC_JS = '''(sel) => {{
            const d = document.querySelector('dialog[open]');
            const target = document.querySelector(sel);
            const ae = document.activeElement;
            return {{
                stillOpen: !!d,
                returned: !!(target && ae === target),
                active: ae ? (ae.tagName + '#' + ae.id + '.' + ae.className) : null,
            }};
        }}'''

        def verify_dialog_cycle(
            page, label, trigger_sel, expected_return_sel=None, expect_link_in_tab=False
        ):
            trig = page.locator(trigger_sel).first
            trig.wait_for(state="visible", timeout=6000)
            trig.scroll_into_view_if_needed()
            trig.focus()
            page.keyboard.press("Enter")
            page.wait_for_timeout(180)
            info = page.evaluate(FOCUS_COUNT_JS)
            assert info["open"], f"{{label}}: dialog did not open"
            assert info["inside"], f"{{label}}: focus did not move inside dialog"
            assert info["count"] > 0, f"{{label}}: no focusables inside dialog"

            visited_tags = []
            for _ in range(info["count"] + 2):
                page.keyboard.press("Tab")
                step = page.evaluate(TAB_STEP_JS)
                assert step["inside"], f"{{label}}: Tab escaped dialog (active={{step['tag']}})"
                visited_tags.append(step["tag"])

            if expect_link_in_tab:
                assert "A" in visited_tags, f"{{label}}: Tab skipped links ({{visited_tags}})"

            page.keyboard.press("Shift+Tab")
            back = page.evaluate(TAB_STEP_JS)
            assert back["inside"], f"{{label}}: Shift+Tab escaped dialog"

            page.keyboard.press("Escape")
            page.wait_for_timeout(160)
            ret_sel = expected_return_sel or trigger_sel
            after = page.evaluate(AFTER_ESC_JS, ret_sel)
            assert not after["stillOpen"], f"{{label}}: Escape did not close dialog"
            assert after["returned"], (
                f"{{label}}: focus did not return to {{ret_sel}} (active={{after['active']}})"
            )

        with sync_playwright() as p:
            browser = p.chromium.launch()

            # 1. Keyboard-only run: sign-up, plans, and footer analytics switch (1440 px)
            ctx = browser.new_context(viewport={{"width": 1440, "height": 900}})
            page = ctx.new_page()
            wire_common_mocks(page, SIGNED_OUT_ME)
            page.goto(BASE + "/today", wait_until="networkidle")
            page.wait_for_timeout(250)

            page.locator(".ma-signup-button").first.focus()
            page.keyboard.press("Enter")
            page.wait_for_timeout(150)
            assert page.evaluate("() => document.activeElement?.id === 'ma-email'")
            page.keyboard.type("creator@example.com")
            page.keyboard.press("Tab")
            assert page.evaluate("() => document.activeElement?.id === 'ma-password'")
            page.keyboard.type("long-enough-pass-123")
            page.keyboard.press("Enter")
            page.wait_for_timeout(250)
            msg = page.locator(".ma-message").inner_text()
            assert "Check your inbox" in msg, f"Keyboard signup submit failed: {{msg}}"
            page.keyboard.press("Escape")
            page.wait_for_timeout(150)
            assert page.evaluate(
                "() => document.activeElement?.classList.contains('ma-signup-button')"
            ), "Focus did not return to signup button"

            verify_dialog_cycle(page, "signin_1440", ".ma-account-button", expect_link_in_tab=True)
            verify_dialog_cycle(page, "signup_1440", ".ma-signup-button", expect_link_in_tab=True)
            verify_dialog_cycle(page, "plans_1440", "[data-open-pricing]", expect_link_in_tab=True)
            verify_dialog_cycle(page, "today_setup_1440", "#openSetup")

            toggle = page.locator('footer.site-footer button[data-analytics-toggle="1"]').first
            toggle.scroll_into_view_if_needed()
            toggle.focus()
            assert toggle.inner_text().strip() == "Turn off analytics"
            page.keyboard.press("Enter")
            assert toggle.inner_text().strip() == "Turn on analytics"
            page.keyboard.press("Space")
            assert toggle.inner_text().strip() == "Turn off analytics"

            page.goto(BASE + "/static/legal/privacy.html", wait_until="networkidle")
            legal_toggle = page.locator(
                'footer.site-footer button[data-analytics-toggle="1"]'
            ).first
            legal_toggle.focus()
            page.keyboard.press("Space")
            assert legal_toggle.inner_text().strip() == "Turn on analytics"
            ctx.close()

            # 2. Signed-in paid account dialog (Edit setup + Manage subscription + Sign out + links)
            ctx = browser.new_context(viewport={{"width": 1440, "height": 900}})
            page = ctx.new_page()
            wire_common_mocks(page, PAID_OWN_ME)
            page.goto(BASE + "/today", wait_until="networkidle")
            page.wait_for_timeout(300)
            verify_dialog_cycle(
                page, "account_paid_1440", ".ma-account-button", expect_link_in_tab=True
            )
            page.locator(".ma-account-button").first.click()
            page.wait_for_timeout(150)
            manage_rect = page.locator(".ma-manage-sub").bounding_box()
            close_rect = page.locator(".ma-dialog .ma-close").bounding_box()
            assert manage_rect and manage_rect["height"] >= 44, f"Small manage btn: {{manage_rect}}"
            assert close_rect and close_rect["width"] >= 44 and close_rect["height"] >= 44, (
                f"Small close btn: {{close_rect}}"
            )
            page.keyboard.press("Escape")
            ctx.close()

            # 3. 375 px mobile keyboard & dialog focus return via mobile menu
            ctx = browser.new_context(viewport={{"width": 375, "height": 812}})
            page = ctx.new_page()
            wire_common_mocks(page, SIGNED_OUT_ME)
            page.goto(BASE + "/today", wait_until="networkidle")
            page.wait_for_timeout(250)
            menu_btn = page.locator(".ms-menu-btn").first
            menu_btn.focus()
            page.keyboard.press("Enter")
            page.wait_for_timeout(120)
            verify_dialog_cycle(
                page,
                "signup_375_from_menu",
                ".ma-signup-button",
                expected_return_sel=".ms-menu-btn",
                expect_link_in_tab=True,
            )
            menu_btn.focus()
            page.keyboard.press("Enter")
            page.wait_for_timeout(120)
            verify_dialog_cycle(
                page,
                "plans_375_from_menu",
                "[data-open-pricing]",
                expected_return_sel=".ms-menu-btn",
                expect_link_in_tab=True,
            )

            page.goto(BASE + "/progress", wait_until="networkidle")
            page.wait_for_timeout(250)
            verify_dialog_cycle(page, "progress_log_375", "#pgOpenLogBtn")
            page.locator("#pgOpenLogBtn").click()
            page.wait_for_timeout(120)
            pg_submit_rect = page.locator("#pgSubmitBtn").bounding_box()
            assert pg_submit_rect and pg_submit_rect["height"] >= 44, (
                f"Progress submit too small: {{pg_submit_rect}}"
            )
            page.keyboard.press("Escape")

            page.goto(BASE + "/?workspace=sample", wait_until="networkidle")
            page.wait_for_timeout(250)
            page.evaluate(
                "() => {{ const d = document.querySelector('dialog[open]'); if (d) d.close(); }}"
            )
            page.evaluate(
                "() => {{ document.querySelector('.ms-menu-btn')?.focus();"
                " window.museShell.openTour(); }}"
            )
            page.wait_for_timeout(150)
            assert page.evaluate("() => !!document.querySelector('dialog.ms-tour[open]')")
            page.keyboard.press("Escape")
            page.wait_for_timeout(150)
            assert page.evaluate(
                "() => document.activeElement?.classList.contains('ms-menu-btn')"
            ), "Tour dialog did not return focus"
            ctx.close()

            # 4. All 10 pages audit at 375 px (names, alt, overflow, tap targets, contrast, font)
            ctx = browser.new_context(viewport={{"width": 375, "height": 812}})
            page = ctx.new_page()
            wire_common_mocks(page, SIGNED_OUT_ME)

            owned_pages = [
                "/today",
                "/create",
                "/first-ad",
                "/digest",
                "/progress",
                "/static/legal/privacy.html",
                "/static/legal/terms.html",
                "/static/legal/refunds.html",
            ]
            for path in ["/", "/welcome"] + owned_pages:
                page.goto(BASE + path, wait_until="networkidle")
                page.wait_for_timeout(250)
                page.evaluate(
                    "() => {{ const d = document.querySelector('dialog[open]');"
                    " if (d) d.close(); }}"
                )
                is_owned = path in owned_pages
                res = page.evaluate(
                    AUDIT_PAGE_JS,
                    {{
                        "allowUnnamedIds": ["jrSteerInput"] if path == "/" else [],
                        "checkContrast": is_owned,
                        "checkTapTargets": is_owned,
                    }},
                )
                assert not res["unnamed"], f"{{path}} unnamed: {{res['unnamed']}}"
                assert not res["missingAlt"], f"{{path}} missing alt: {{res['missingAlt']}}"
                assert res["overflow"] <= 1, f"{{path}} overflow: {{res['overflow']}}px"
                assert res["bodyFont"] >= 14, f"{{path}} body font: {{res['bodyFont']}}px"
                if is_owned:
                    assert not res["lowContrast"], f"{{path}} contrast: {{res['lowContrast']}}"
                    assert not res["smallPrimary"], f"{{path}} <44px: {{res['smallPrimary']}}"

            # 5. Sticky footer must not cover focused inputs on /create at 375 px
            page.goto(BASE + "/create", wait_until="networkidle")
            page.wait_for_timeout(250)
            sticky_js = '''() => {{
                const details = document.getElementById('moreDetails');
                if (details) details.open = true;
                const footer = document.querySelector('footer.flow-footer');
                if (!footer) return [];
                const sel = [
                    'main input:not([type="hidden"]):not([disabled])',
                    'main textarea:not([disabled])',
                    'main select:not([disabled])',
                ].join(', ');
                const hits = [];
                for (const inp of document.querySelectorAll(sel)) {{
                    const cs = getComputedStyle(inp);
                    if (
                        inp.hidden || inp.closest('[hidden]') ||
                        inp.closest('details:not([open])') || cs.display === 'none'
                    ) continue;
                    const r0 = inp.getBoundingClientRect();
                    if (r0.width === 0 || r0.height === 0) continue;
                    inp.scrollIntoView({{block: 'nearest'}});
                    inp.focus();
                    if (document.activeElement !== inp) continue;
                    const ir = inp.getBoundingClientRect();
                    const fr = footer.getBoundingClientRect();
                    const oy = Math.max(
                        0, Math.min(ir.bottom, fr.bottom) - Math.max(ir.top, fr.top)
                    );
                    if (oy > 2) hits.push({{id: inp.id, overlapY: Math.round(oy)}});
                }}
                return hits;
            }}'''
            sticky_overlap = page.evaluate(sticky_js)
            assert not sticky_overlap, f"/create sticky overlap: {{sticky_overlap}}"

            # 6. prefers-reduced-motion: reduce stops animations on dialogs
            page.emulate_media(reduced_motion="reduce")
            page.goto(BASE + "/today", wait_until="networkidle")
            page.wait_for_timeout(150)
            page.evaluate("() => window.museShell.openPricing()")
            page.wait_for_timeout(100)
            anim_name = page.evaluate(
                "() => getComputedStyle(document.querySelector('dialog.ms-pricing[open]'))"
                ".animationName"
            )
            assert anim_name == "none", f"Expected animationName 'none', got {{anim_name}}"
            ctx.close()

            browser.close()
        """
    )

    try:
        proc = subprocess.run(
            [pw_python, "-c", script], capture_output=True, text=True, timeout=180
        )
    finally:
        server.should_exit = True

    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
