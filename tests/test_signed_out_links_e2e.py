"""Links from setup, Home and the week-2 email still make sense when the seller is signed out.

The links are `/today?from=setup&post=…` (one of the seller's first posts) and
`/progress?title=…` (log how it did). They're often opened on a phone with no session. Before
Dec 9, Create showed a blank draft with no hint that the post was in the account, and Results
saved the result on the device only, where neither the account nor the 10-creator test's
readback ever sees it. Now each says so, with a Sign in button. Signed in, neither prompt shows.
Local server only (127.0.0.1), at 375 and 1440.
"""

from __future__ import annotations

import subprocess

import pytest

from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_legal_links_and_shell_e2e import legal_links_server  # noqa: F401 (fixture)


def test_signed_out_links_offer_sign_in_e2e(legal_links_server: str) -> None:  # noqa: F811
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    script = f"""
from playwright.sync_api import sync_playwright

BASE = {legal_links_server!r}
SETTLED_JS = (
    "() => {{ const s = window.museAccount?.getSnapshot?.()?.auth_status;"
    " return Boolean(s) && s !== 'loading'; }}"
)
DIALOG_JS = (
    "() => [...document.querySelectorAll('dialog')]"
    ".some(d => d.open && d.classList.contains('ma-dialog'))"
)

def no_overflow(page, label):
    sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
    assert sw <= iw + 1, f"{{label}} overflow: {{sw}} > {{iw}}"

def settle(page):
    page.wait_for_function(SETTLED_JS, timeout=10000)
    page.wait_for_timeout(300)

with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        for width in (375, 1440):
            # Signed out: Create says the post is in the account.
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            ctx.route("**/*posthog.com/**", lambda route: route.abort())
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(BASE + "/today?from=setup&post=post-1", wait_until="networkidle")
            settle(page)
            note = page.locator("#notice")
            note.wait_for(state="visible", timeout=10000)
            assert "Sign in to open this post from your setup." in note.inner_text()
            note.locator("button", has_text="Sign in").click()
            page.wait_for_function(DIALOG_JS, timeout=5000)
            if width == 375:
                no_overflow(page, "create-signed-out@375")

            # Signed out: Results says the result would stay on this device.
            page.goto(
                BASE + "/progress?title=Speckled%20mug&channel=pinterest", wait_until="networkidle"
            )
            settle(page)
            sign_note = page.locator("#pgSignInNote")
            sign_note.wait_for(state="visible", timeout=10000)
            assert "stays on this device" in sign_note.inner_text()
            page.click("#pgSignInBtn")
            page.wait_for_function(DIALOG_JS, timeout=5000)
            if width == 375:
                no_overflow(page, "results-signed-out@375")
            assert errors == [], errors
            ctx.close()

            # Signed in: neither prompt.
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            ctx.route("**/*posthog.com/**", lambda route: route.abort())
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": "lls-trial", "url": BASE}}])
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(BASE + "/progress?title=Speckled%20mug", wait_until="networkidle")
            settle(page)
            page.wait_for_selector("#pgFormTitle", state="visible", timeout=10000)
            assert page.locator("#pgSignInNote").is_hidden()
            page.goto(BASE + "/today?from=setup&post=post-1", wait_until="networkidle")
            settle(page)
            notice_text = page.evaluate("() => document.getElementById('notice')?.innerText || ''")
            assert "Sign in to open" not in notice_text, notice_text
            assert errors == [], errors
            ctx.close()
    finally:
        browser.close()
print("SIGNED_OUT_LINKS_OK")
"""
    result = subprocess.run(
        [python_bin, "-c", script], capture_output=True, text=True, timeout=240, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "SIGNED_OUT_LINKS_OK" in result.stdout
