"""Round 11 item 1: no daily-brief 409 before setup finishes; established sellers still load."""

from __future__ import annotations

import json
import subprocess
from typing import Any

import pytest

from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_today_own_brief_e2e import own_brief_server  # noqa: F401  (fixture)

SCRIPT = r"""
import json, sys
from playwright.sync_api import sync_playwright, expect
BASE, WIDTH, USER = json.loads(sys.argv[1])
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    ctx = browser.new_context(viewport={"width": WIDTH, "height": 900})
    ctx.add_cookies([{"name": "muse_e2e_user", "value": USER, "url": BASE}])
    page = ctx.new_page()
    replies, errors = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    def on_response(response):
        if "/api/v1/daily-brief" in response.url:
            replies.append((response.status, response.url))
    page.on("response", on_response)
    ctx.route(lambda u: not u.startswith((BASE + "/", "data:", "blob:")), lambda r: r.abort())
    page.goto(BASE + "/today?from=starter", wait_until="networkidle")
    title = expect(page.locator("#msBriefTitle"))
    own = [r for r in replies if "workspace=own" in r[1]]
    if USER == "setup":
        title.to_have_text("Your brief is not built yet", timeout=15000)
        assert not own, own
        assert not [r for r in replies if r[0] == 409], replies
        completed = ctx.request.post(BASE + "/api/v1/onboarding/complete",
            headers={"X-Muse-Owner": USER}, data={"business_name": "Finished Shop"})
        assert completed.ok, completed.text()
        page.evaluate("window.dispatchEvent(new Event('focus'))")
        title.to_have_text("Finished Shop · today’s brief", timeout=15000)
        assert [s for s, u in replies if "workspace=own" in u] == [200], replies
        expect(page.locator("#museSetupNotice")).not_to_be_visible()
    else:
        title.to_have_text("Services Meadow Business · today’s brief", timeout=15000)
        assert len(own) >= 1 and all(s == 200 for s, _ in own), own
    assert not errors, errors
    ctx.close(); browser.close()
print("SETUP_PENDING_BRIEF_OK")
"""


@pytest.mark.parametrize("width", [375, 1440])
@pytest.mark.parametrize("user", ["setup", "services"])
def test_setup_pending_brief(
    own_brief_server: tuple[str, dict[str, Any]],  # noqa: F811
    width: int,
    user: str,
) -> None:
    python_bin = _find_playwright_python()
    if python_bin is None:
        pytest.skip("Playwright Python runtime unavailable")
    base_url, _calls = own_brief_server
    proc = subprocess.run(
        [python_bin, "-c", SCRIPT, json.dumps([base_url, width, user])],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "SETUP_PENDING_BRIEF_OK" in proc.stdout
