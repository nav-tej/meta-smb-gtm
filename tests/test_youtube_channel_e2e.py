"""Local browser source-panel flow at 375/1440; Google API mocked through respx only."""

from __future__ import annotations

import socket
import subprocess
import threading
import time
from typing import Any

import pytest
import uvicorn

from src.api import accounts as accounts_api
from src.api import daily_brief as brief_api
from src.api import seller_memory as memory_api
from src.api.main import app
from src.services import accounts, daily_brief, youtube_channels
from tests.test_youtube_channel import OWNER, Workspace
from tests.test_youtube_channel import google as google
from tests.test_youtube_channel import key as key
from tests.test_youtube_videos_e2e import _find_playwright_python


@pytest.fixture
def channel_server(monkeypatch: pytest.MonkeyPatch, google: Any) -> Any:
    ws = Workspace()
    account = accounts.AccountSession(OWNER, "fixture@example.invalid", True, "fixture", None)

    async def resolve(*args: Any, **kwargs: Any) -> Any:
        return account

    async def snapshot(user: Any) -> dict[str, Any]:
        return {
            "configured": True,
            "user": {"id": OWNER, "email": "fixture@example.invalid", "email_verified": True},
            "usage": {"plan": "trial", "remaining": 3},
            "runs_remaining": 3,
            "live_available": False,
        }

    monkeypatch.setattr(accounts, "get_supabase_client", lambda: ws)
    for module in (accounts_api, memory_api, brief_api, accounts):
        monkeypatch.setattr(module, "resolve_account", resolve)
    monkeypatch.setattr(accounts_api, "snapshot", snapshot)
    monkeypatch.setattr(daily_brief, "load_workspace", accounts.load_workspace)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}", ws
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def test_channel_panel_add_refresh_remove_375_and_1440(channel_server: Any) -> None:
    interpreter = _find_playwright_python()
    assert interpreter, "Local Playwright runtime required"
    base, ws = channel_server
    # This server-only clock makes the next explicit refresh eligible; no settings change.
    script = f"""
from playwright.sync_api import sync_playwright
from urllib.parse import urlsplit
BASE={base!r}
with sync_playwright() as p:
 browser=p.chromium.launch()
 try:
  for width in (375,1440):
   ctx=browser.new_context(viewport={{"width":width,"height":900}})
   page=ctx.new_page()
   def local_only(route):
    if urlsplit(route.request.url).hostname=='127.0.0.1': route.continue_()
    else: route.abort()
   page.route('**/*',local_only)
   page.goto(BASE+'/?workspace=own',wait_until='domcontentloaded')
   page.wait_for_selector('#smOpenMemoryBtn',state='attached')
   page.evaluate(
    "() => {{ const s=document.createElement('style');"
    " s.textContent='html[data-muse-mode=account_own] #smContextPanel"
    " {{ display: block !important; }}'; document.head.appendChild(s); }}"
   )
   page.wait_for_selector('#smOpenMemoryBtn')
   page.click('#smOpenMemoryBtn')
   page.wait_for_selector('#smYouTubeChannelInput')
   page.fill('#smYouTubeChannelInput','@northstar')
   page.check('#smYouTubeChannelConsent')
   page.click('#smYouTubeChannelAddBtn')
   page.wait_for_selector('#smYouTubeChannelName')
   assert page.locator('#smYouTubeChannelSummary').inner_text().startswith('2 videos')
   assert 'Last updated' in page.locator('#smYouTubeChannelSummary').inner_text()
   # Parent advances only the fake workspace time, without a helper route.
   print('IMPORTED',flush=True)
   input()
   page.check('#smYouTubeChannelConsent')
   page.click('#smYouTubeChannelRefreshBtn')
   page.wait_for_function("() => !document.querySelector('#smYouTubeChannelRefreshBtn').disabled")
   assert page.locator('#smYouTubeChannelSummary').inner_text().startswith('2 videos')
   page.click('#smYouTubeChannelRemoveBtn')
   page.wait_for_function("() => !document.querySelector('#smYouTubeChannelRemoveBtn')")
   assert page.locator('#smYouTubeLinksInput').count()==1
   overflow=page.evaluate("() => document.documentElement.scrollWidth > innerWidth + 1")
   assert not overflow,width
   print('REMOVED',flush=True)
   ctx.close()
 finally:browser.close()
"""
    from datetime import UTC, datetime, timedelta

    process = subprocess.Popen(
        [interpreter, "-c", script],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        for _ in (375, 1440):
            assert process.stdout.readline().strip() == "IMPORTED", (
                process.stderr.read() if process.poll() is not None else "Browser did not import"
            )
            ws.doc["preferences"]["content_sources"][youtube_channels.REFRESH_KEY][
                "attempted_at"
            ] = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
            process.stdin.write("continue\n")
            process.stdin.flush()
            assert process.stdout.readline().strip() == "REMOVED"
            # Remove retains the hourly limit; next viewport represents an hour later.
            ws.doc["preferences"]["content_sources"][youtube_channels.REFRESH_KEY][
                "attempted_at"
            ] = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
        process.wait(timeout=20)
        assert process.returncode == 0, process.stderr.read()
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
