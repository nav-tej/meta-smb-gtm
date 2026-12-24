# ruff: noqa: E501  (embedded Playwright scripts)
"""Dec 24 front-end follow-ups on Create and Profile, against a local 127.0.0.1 server.

Real routes with fixture accounts from tests/fixtures/campaigns (an art shop on Pinterest, a
consultant on LinkedIn, an author on a newsletter); no network, no model calls, no emails.

- /profile keeps one filled button: "Edit setup" and the context panel's "Save as shop default"
  (or "Set your goal" while the panel is folded) are outlined; the campaign's next step stays
  the filled one.
"""

from __future__ import annotations

import json
import subprocess
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _start_campaign_server

REPO_ROOT = Path(__file__).resolve().parents[1]
STATIC = REPO_ROOT / "src" / "api" / "static"
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "campaigns"

# A visible button or button-styled link whose background is not near white counts as filled
# (the whole-loop rehearsal's rule). The campaign card's next step is named "campaign-primary".
FILLED_JS = """(scopeSel) => {
  const root = scopeSel ? document.querySelector(scopeSel) : document;
  if (!root) return [];
  return Array.from(root.querySelectorAll('button, a[class*="btn"], a[class*="primary"]'))
    .filter((b) => !b.closest('header') && !b.closest('dialog:not([open])') && !b.hasAttribute('aria-pressed'))
    .filter((b) => {
      const r = b.getBoundingClientRect();
      const s = getComputedStyle(b);
      return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
    })
    .filter((b) => {
      const m = (getComputedStyle(b).backgroundColor.match(/[0-9.]+/g) || []).map(Number);
      const [r, g, bl, a = 1] = m;
      return a > 0 && !(r > 235 && g > 235 && bl > 235);
    })
    .map((b) => (b.matches('[data-campaign-primary]') ? 'campaign-primary' : b.id || b.textContent.trim().slice(0, 40)));
}"""


def _load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES_DIR / f"{name}.json").read_text(encoding="utf-8"))


def _stores(**docs: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        uid: {"document": deepcopy(doc), "version": 3, "owner_id": uid} for uid, doc in docs.items()
    }


def _run_browser(script: str, marker: str, timeout: int = 180) -> None:
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")
    proc = subprocess.run(
        [pw_python, "-c", script], capture_output=True, text=True, check=False, timeout=timeout
    )
    assert proc.returncode == 0 and marker in proc.stdout, (
        f"STDOUT:\n{proc.stdout[-4000:]}\nSTDERR:\n{proc.stderr[-4000:]}"
    )


PLAYWRIGHT_HELPERS = """
from playwright.sync_api import sync_playwright

def open_page(browser, base, uid, width):
    ctx = browser.new_context(viewport={"width": width, "height": 900})
    ctx.add_cookies([{"name": "muse_e2e_user", "value": uid, "url": base}])
    ctx.add_init_script(
        "try { localStorage.setItem('muse.autoimport.tried.v1:" + uid + "', 'today,create'); } catch (_) {}"
    )
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    return ctx, page, errors

def filled_buttons(page, scope=None):
    page.mouse.move(0, 0)
    page.wait_for_timeout(60)
    return page.evaluate(FILLED_JS, scope)

def is_outlined(page, selector):
    return page.evaluate(
        '''(sel) => {
            const b = document.querySelector(sel);
            if (!b) return null;
            const s = getComputedStyle(b);
            const [r, g, bl, a = 1] = (s.backgroundColor.match(/[0-9.]+/g) || []).map(Number);
            const light = a === 0 || (r > 235 && g > 235 && bl > 235);
            const [br, bg, bb, ba = 1] = (s.borderTopColor.match(/[0-9.]+/g) || []).map(Number);
            const border = parseFloat(s.borderTopWidth) > 0 && ba > 0 && !(br > 245 && bg > 245 && bb > 245);
            return light && border;
        }''',
        selector,
    )
"""


def test_profile_buttons_are_outlined_in_the_markup_and_styles() -> None:
    """The Edit setup link is outlined, the panel's primary is outlined on /profile only, and
    profile.css carries a new version."""
    profile_html = (STATIC / "profile.html").read_text(encoding="utf-8")
    assert 'class="pf-btn pf-btn-outline" id="pfEditSetupLink"' in profile_html
    assert "profile.css?v=20261224-fu1" in profile_html
    css = (STATIC / "profile.css").read_text(encoding="utf-8")
    rule = css.split("#smContextMount .sm-btn-primary {", 1)[1].split("}", 1)[0]
    assert "background: var(--gs-color-surface);" in rule, rule
    assert "var(--gs-color-primary)" not in rule, rule


def test_profile_keeps_one_filled_button_for_the_reference_sellers_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Edit setup, Save as shop default and Set your goal are outlined at 375 and 1440 px; the
    campaign's next step is the page's only filled button (one per campaign card)."""
    art = _load_fixture("art")
    # A remembered line opens the full context panel, with "Save as shop default", at once.
    art["preferences"]["memory_entries"] = [
        {
            "id": "mem-audience-1",
            "key": "audience",
            "label": "Who it's for",
            "value": "Gift buyers for coffee lovers",
            "kind": "preference",
            "scope": "shop_default",
            "source": "user_input",
            "status": "accepted",
        }
    ]
    stores = _stores(
        **{"u-art": art, "u-svc": _load_fixture("services"), "u-author": _load_fixture("author")}
    )
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=True
    )
    script = (
        f"FILLED_JS = {FILLED_JS!r}\n"
        + PLAYWRIGHT_HELPERS
        + f"""
BASE = {base!r}
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for width in (375, 1440):
            for uid, cards in (("u-art", 1), ("u-svc", 1), ("u-author", 2)):
                ctx, page, errors = open_page(browser, BASE, uid, width)
                page.goto(BASE + "/profile", wait_until="networkidle", timeout=20000)
                page.wait_for_selector("#smContextMount #smContextPanel", state="visible", timeout=20000)
                page.wait_for_selector("[data-campaign-primary]", state="visible", timeout=20000)
                edit = page.locator("#pfEditSetupLink")
                assert edit.is_visible() and edit.get_attribute("href") == "/welcome?edit=1"
                assert is_outlined(page, "#pfEditSetupLink"), (uid, width, "Edit setup is filled")
                if uid == "u-art":
                    save = page.locator("#smSaveDefaultBtn")
                    assert save.is_visible(), (uid, width)
                    assert save.inner_text().strip() == "Save as shop default"
                    assert is_outlined(page, "#smSaveDefaultBtn"), (uid, width, "Save default is filled")
                else:
                    assert page.locator("#smExpandContextBtn").is_visible(), (uid, width)
                    assert is_outlined(page, "#smExpandContextBtn"), (uid, width, "Set your goal is filled")
                filled = filled_buttons(page)
                assert filled == ["campaign-primary"] * cards, (uid, width, filled)
                if uid == "u-svc":
                    page.click("#smExpandContextBtn")
                    page.wait_for_selector("#smSaveDefaultBtn", state="visible", timeout=5000)
                    assert is_outlined(page, "#smSaveDefaultBtn"), (uid, width, "Save default is filled")
                    filled = filled_buttons(page)
                    assert filled == ["campaign-primary"], (uid, width, filled)
                assert page.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 1
                assert errors == [], (uid, width, errors)
                ctx.close()
    finally:
        browser.close()
print("PROFILE_ONE_FILLED_OK")
"""
    )
    try:
        _run_browser(script, "PROFILE_ONE_FILLED_OK")
        assert live_calls == []
    finally:
        server.should_exit = True
        thread.join(timeout=3)
