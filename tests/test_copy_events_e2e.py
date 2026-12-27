"""Create's copy buttons record what really happened (Dec 9, from Codex's efficacy review).

`copyText()` downloads caption.txt when the clipboard fails, but Create recorded `post_copied`
either way, so a funnel could not tell a copy from a download. Now a working clipboard records
`post_copied` and the fallback records `post_downloaded`; the properties stay the fixed, text-free
set. Local server only (127.0.0.1).
"""

from __future__ import annotations

import subprocess

import pytest

from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_legal_links_and_shell_e2e import legal_links_server  # noqa: F401 (fixture)


def test_copy_buttons_record_copy_or_download_e2e(legal_links_server: str) -> None:  # noqa: F811
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    script = f"""
from playwright.sync_api import sync_playwright

BASE = {legal_links_server!r}
TRACK = "window.museTrack = (name, props) => {{ (window.__tracked ||= []).push([name, props]); }};"
CLIPBOARD_OK = (
    "Object.defineProperty(navigator, 'clipboard', "
    "{{ value: {{ writeText: async () => {{}} }}, configurable: true }});"
)
CLIPBOARD_FAILS = (
    "Object.defineProperty(navigator, 'clipboard', "
    "{{ value: {{ writeText: async () => {{ throw new Error('denied'); }} }}, "
    "configurable: true }});"
)

def events(page):
    return page.evaluate("() => (window.__tracked || []).map(e => e[0])")

with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        for clipboard, want, unwanted in (
            (CLIPBOARD_OK, "post_copied", "post_downloaded"),
            (CLIPBOARD_FAILS, "post_downloaded", "post_copied"),
        ):
            ctx = browser.new_context(
                viewport={{"width": 1440, "height": 900}}, accept_downloads=True
            )
            ctx.route("**/*posthog.com/**", lambda route: route.abort())
            ctx.add_init_script(TRACK)
            ctx.add_init_script(clipboard)
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(BASE + "/today", wait_until="networkidle", timeout=20000)
            page.wait_for_selector("#postCaption", state="visible", timeout=10000)
            page.fill("#postHook", "A slow morning mug")
            page.fill("#postCaption", "Thrown by hand in small batches.")
            # "Copy text" sits beside the photo export. A text post has one button: the main one.
            for post_format, button in (("image", "#copyOnly"), ("text", "#getPost")):
                page.select_option("#format", post_format)
                assert page.locator("#copyOnly").is_visible() == (post_format != "text")
                page.check("#reviewed")
                before = len(events(page))
                if want == "post_downloaded":
                    with page.expect_download() as dl:
                        page.click(button)
                    name = dl.value.suggested_filename
                    assert name.endswith("-caption.txt"), name
                else:
                    page.click(button)
                page.wait_for_timeout(300)
                fired = events(page)[before:]
                assert want in fired and unwanted not in fired, (button, fired)
            notice = page.locator("#notice").inner_text()
            if want == "post_downloaded":
                assert "saved your text as a .txt file" in notice, notice
            else:
                assert "Text ready" in notice, notice
            assert errors == [], errors
            ctx.close()
    finally:
        browser.close()
print("COPY_EVENTS_OK")
"""
    result = subprocess.run(
        [python_bin, "-c", script], capture_output=True, text=True, timeout=180, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "COPY_EVENTS_OK" in result.stdout
