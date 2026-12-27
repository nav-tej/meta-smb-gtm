# ruff: noqa: E501  (embedded Playwright script)
"""Dec 23: "I posted this" never leaves Create locked when the server does not answer.

Round 11 made Create wait for POST /api/v1/setup/posts/{id}/posted, with the page locked, so its
notice can say whether the account saved the post. A request that never answers must not keep
every button disabled: after the timeout (MARK_POSTED_TIMEOUT_MS in today.js) Create falls back to
the device notice and the page works again. Local 127.0.0.1 server only, the services fixture.
"""

from __future__ import annotations

import json
import subprocess
import textwrap
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _start_campaign_server

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "campaigns"
OWNER = "hang-svc"

BODY = textwrap.dedent(
    """
    import sys
    from playwright.sync_api import sync_playwright

    BASE, OWNER = sys.argv[1], sys.argv[2]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 375, "height": 812})
        ctx.add_cookies([{"name": "muse_e2e_user", "value": OWNER, "url": BASE}])
        # Not the subject here: no first-visit listing scan.
        ctx.add_init_script("try { localStorage.setItem('muse.autoimport.tried.v1:" + OWNER + "', 'today,create'); } catch (_) {}")
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        hung = []
        # Never answered: the request stays open until the page gives up on it.
        page.route("**/api/v1/setup/posts/*/posted", lambda route: hung.append(route.request.url))
        page.goto(BASE + "/today?from=setup&post=svc-post-1", wait_until="networkidle")
        page.wait_for_function("() => window.museDailySnapshot && window.museDailySnapshot().setupPostId === 'svc-post-1'", timeout=15000)
        page.check("#reviewed")
        page.click("#markPosted")
        page.wait_for_function("() => document.body.classList.contains('exporting')", timeout=5000)
        page.wait_for_function(
            "() => { const n = document.getElementById('notice'); return Boolean(n && !n.hidden && n.textContent.includes('Marked posted on this device')); }",
            timeout=20000,
        )
        assert hung, "the posted request never left the page"
        assert not page.evaluate("() => document.body.classList.contains('exporting')"), "Create stayed locked"
        assert page.is_enabled("#copyOnly") and page.is_enabled("#postCaption"), "buttons and fields stayed disabled"
        assert page.evaluate("() => document.getElementById('postedStatus')?.dataset?.postState") == "posted"
        assert not errors, errors
        browser.close()
    print("HANG-OK")
    """
)


def _stores() -> dict[str, dict[str, Any]]:
    services = json.loads((FIXTURES_DIR / "services.json").read_text(encoding="utf-8"))
    return {OWNER: {"document": deepcopy(services), "version": 3, "owner_id": OWNER}}


def test_i_posted_this_never_locks_create_when_the_server_hangs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pw = _find_playwright_python()
    if pw is None:
        pytest.skip("Playwright Python runtime unavailable")
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(monkeypatch, _stores(), live_calls=live_calls)
    try:
        proc = subprocess.run(
            [pw, "-c", BODY, base, OWNER],
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        assert proc.returncode == 0 and "HANG-OK" in proc.stdout, (
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
        assert live_calls == [], f"Crawls or model calls: {live_calls}"
    finally:
        server.should_exit = True
        thread.join(timeout=5)
