"""The emails' plans link (/?plans=1) opens the plans.

The week-2 pack and the Monday plan email end with "3 free runs used? Starter is $12 a month",
linking to /?plans=1. Before Dec 9 nothing read the parameter, so the click landed on Home with no
plans in sight: the 10-creator test's "clicked checkout" bar starts from that link.

Local server only (127.0.0.1), at 375 and 1440: the dialog opens once, after the account check,
with checkout buttons for a signed-in trial account; the parameter is dropped so a reload doesn't
reopen it; other parameters survive; `plans_viewed` carries `from: "link"`.
"""

from __future__ import annotations

import subprocess

import pytest

from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_legal_links_and_shell_e2e import legal_links_server  # noqa: F401 (fixture)


def test_plans_link_opens_the_plans_e2e(legal_links_server: str) -> None:  # noqa: F811
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    script = f"""
from playwright.sync_api import sync_playwright

BASE = {legal_links_server!r}
TRACK = "window.museTrack = (name, props) => {{ (window.__tracked ||= []).push([name, props || {{}}]); }};"

def no_overflow(page, label):
    sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
    assert sw <= iw + 1, f"{{label}} overflow: {{sw}} > {{iw}}"

def plans_views(page):
    return page.evaluate("() => (window.__tracked || []).filter(e => e[0] === 'plans_viewed').map(e => e[1])")

def dialog_open(page):
    return page.evaluate("() => Boolean(document.querySelector('dialog.ms-pricing')?.open)")

with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        for width in (375, 1440):
            # A signed-in trial account follows the email's link.
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            ctx.add_init_script(TRACK)
            ctx.route("**/*posthog.com/**", lambda route: route.abort())
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": "lls-trial", "url": BASE}}])
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(BASE + "/?utm_source=email&plans=1#plans-top", wait_until="networkidle", timeout=20000)
            page.wait_for_function("() => Boolean(document.querySelector('dialog.ms-pricing')?.open)", timeout=10000)
            page.wait_for_function(
                "() => [...document.querySelectorAll('.ms-pricing .ms-plan button')]"
                ".every(b => b.textContent.startsWith('Choose ') && !b.disabled)",
                timeout=10000,
            )
            labels = page.locator(".ms-pricing .ms-plan button").all_inner_texts()
            assert labels == ["Choose Starter · Monthly", "Choose Starter · Annual"], labels
            # Real checkout, not the static demo's: opened before the account check answers,
            # the buttons would take the demo path.
            tracks = page.locator(".ms-pricing .ms-plan button").evaluate_all(
                "bs => bs.map(b => b.getAttribute('data-track'))"
            )
            assert tracks == ["plan_month", "plan_year"], tracks
            note = page.locator(".ms-pricing .ms-pricing-note-text").inner_text()
            assert note.startswith("Secure checkout via Stripe"), note
            assert page.evaluate("() => location.search") == "?utm_source=email"
            assert page.evaluate("() => location.hash") == "#plans-top"
            views = plans_views(page)
            assert len(views) == 1, views
            assert views[0].get("from") == "link" and views[0].get("signed_in") is True, views
            if width == 375:
                no_overflow(page, "plans-link@375")
            page.click(".ms-pricing .ms-close")
            assert not dialog_open(page)

            # A reload (the parameter is gone) doesn't reopen the plans.
            page.reload(wait_until="networkidle", timeout=20000)
            page.wait_for_function("() => Boolean(window.museAccount?.getSnapshot?.()?.user)", timeout=10000)
            page.wait_for_timeout(300)
            assert not dialog_open(page), "plans reopened on reload"
            assert plans_views(page) == []

            # Home without the parameter never opens them.
            page.goto(BASE + "/", wait_until="networkidle", timeout=20000)
            page.wait_for_function("() => Boolean(window.museAccount?.getSnapshot?.()?.user)", timeout=10000)
            page.wait_for_timeout(300)
            assert not dialog_open(page)
            assert errors == [], errors
            ctx.close()

            # Signed out on this device (the email opened on a phone): the plans still open.
            gctx = browser.new_context(viewport={{"width": width, "height": 900}})
            gctx.add_init_script(TRACK)
            gctx.route("**/*posthog.com/**", lambda route: route.abort())
            gpage = gctx.new_page()
            gerrors = []
            gpage.on("pageerror", lambda e: gerrors.append(str(e)))
            gpage.goto(BASE + "/?plans=1", wait_until="networkidle", timeout=20000)
            gpage.wait_for_function("() => Boolean(document.querySelector('dialog.ms-pricing')?.open)", timeout=10000)
            assert gpage.evaluate("() => location.search") == ""
            gviews = plans_views(gpage)
            assert len(gviews) == 1 and gviews[0].get("from") == "link", gviews
            assert gviews[0].get("signed_in") is False, gviews
            assert gerrors == [], gerrors
            gctx.close()
    finally:
        browser.close()
print("PLANS_LINK_OK")
"""
    result = subprocess.run(
        [python_bin, "-c", script], capture_output=True, text=True, timeout=180, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PLANS_LINK_OK" in result.stdout
