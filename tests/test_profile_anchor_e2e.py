"""Links into Profile's watched sites (/profile#competitors) land on them.

Home's "Manage sites you watch", the digest and the weekly email link to /profile#competitors.
The section is hidden until the workspace loads, which is after the browser's own jump to the
fragment, so before Dec 9 every such link landed at the top of Profile. Local server only
(127.0.0.1), at 375 and 1440.
"""

from __future__ import annotations

import subprocess

import pytest

from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_legal_links_and_shell_e2e import legal_links_server  # noqa: F401 (fixture)


def test_profile_competitors_link_lands_on_the_sites_e2e(legal_links_server: str) -> None:  # noqa: F811
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    script = f"""
from playwright.sync_api import sync_playwright

BASE = {legal_links_server!r}
SHOWN_JS = (
    "() => {{ const s = document.getElementById('competitors');"
    " return Boolean(s && !s.hidden); }}"
)
TOP_JS = "() => Math.round(document.getElementById('competitors').getBoundingClientRect().top)"

with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        for width, height in ((375, 640), (1440, 600)):
            ctx = browser.new_context(viewport={{"width": width, "height": height}})
            ctx.route("**/*posthog.com/**", lambda route: route.abort())
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": "lls-trial", "url": BASE}}])
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            # Without the fragment, Profile opens at the top and the sites sit below the fold.
            page.goto(BASE + "/profile", wait_until="networkidle", timeout=20000)
            page.wait_for_function(SHOWN_JS, timeout=10000)
            page.wait_for_timeout(200)
            assert page.evaluate("() => window.scrollY") == 0
            below = page.evaluate(TOP_JS)
            assert below > height, f"{{width}}: sites already in view at {{below}}px"

            # With it, a fresh load (as from the email or Home) lands on the sites. A new page,
            # because a hash change on the loaded page would scroll natively.
            page.close()
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(BASE + "/profile#competitors", wait_until="networkidle", timeout=20000)
            page.wait_for_function(SHOWN_JS, timeout=10000)
            page.wait_for_function("() => window.scrollY > 0", timeout=5000)
            # The heading is in view. Content that loads below it after the jump can leave it
            # lower than the very top (the page was shorter when it jumped), never out of view.
            heading = page.evaluate(
                "() => Math.round(document.getElementById('pfCompetitorsHeading')"
                ".getBoundingClientRect().bottom)"
            )
            top = page.evaluate(TOP_JS)
            in_view = 0 <= top and heading <= height - 40
            assert in_view, f"{{width}}: sites at {{top}}px, heading ends {{heading}}px"
            assert errors == [], errors
            ctx.close()
    finally:
        browser.close()
print("PROFILE_ANCHOR_OK")
"""
    result = subprocess.run(
        [python_bin, "-c", script], capture_output=True, text=True, timeout=180, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PROFILE_ANCHOR_OK" in result.stdout
