"""Shared helpers for deterministic Playwright E2E tests under CPU load."""

from __future__ import annotations

import textwrap
from typing import Any

import pytest
from fastapi import HTTPException, Request, Response

from src.services import accounts

# Embeddable snippet for Playwright subprocess scripts: when MUSE_E2E_CPU_THROTTLE > 1
# is set in the environment, applies Chromium CDP Emulation.setCPUThrottlingRate to
# every page created from any BrowserContext or Browser.
CDP_THROTTLE_SNIPPET = """
import os as _e2e_os
_E2E_THROTTLE_RATE = float(_e2e_os.environ.get("MUSE_E2E_CPU_THROTTLE", "1") or "1")

def _apply_cdp_cpu_throttle(page):
    if _E2E_THROTTLE_RATE > 1:
        try:
            cdp = page.context.new_cdp_session(page)
            cdp.send("Emulation.setCPUThrottlingRate", {"rate": _E2E_THROTTLE_RATE})
        except Exception:
            pass
    return page

if _E2E_THROTTLE_RATE > 1:
    from playwright.sync_api import Browser as _E2EBrowser, BrowserContext as _E2EContext
    _orig_ctx_np = _E2EContext.new_page
    _orig_br_np = _E2EBrowser.new_page

    def _ctx_new_page(self, *a, **kw):
        return _apply_cdp_cpu_throttle(_orig_ctx_np(self, *a, **kw))

    def _br_new_page(self, *a, **kw):
        return _apply_cdp_cpu_throttle(_orig_br_np(self, *a, **kw))

    _E2EContext.new_page = _ctx_new_page
    _E2EBrowser.new_page = _br_new_page
"""


def with_cpu_throttle(script: str) -> str:
    """Dedent a Playwright subprocess script and prepend optional CDP CPU throttling."""
    return CDP_THROTTLE_SNIPPET + "\n" + textwrap.dedent(script)


def install_run_sessions(monkeypatch: pytest.MonkeyPatch, *user_ids: str) -> None:
    """Mirror browser-mocked sign-ins for real local run routes, with no saved voice or memory.

    The test cookie identifies the active session independently of the tab's X-Muse-Owner.
    Production owner validation still runs, including when the browser switches accounts.
    """

    async def resolve(
        request: Request, response: Response, *, require_verified: bool = False
    ) -> accounts.AccountSession | None:
        uid = request.cookies.get("muse_e2e_user")
        if not uid or uid not in user_ids:
            if require_verified:
                raise HTTPException(401, "Sign in required")
            return None
        return accounts.AccountSession(
            user_id=uid,
            email=f"{uid}@example.test",
            email_verified=True,
            access_token=f"tok-{uid}",
            session_id=f"sess-{uid}",
        )

    async def load(account: accounts.AccountSession) -> dict[str, Any]:
        return {"owner_id": account.user_id, "version": 1, "document": {}}

    monkeypatch.setattr(accounts, "resolve_account", resolve)
    monkeypatch.setattr(accounts, "load_workspace", load)
