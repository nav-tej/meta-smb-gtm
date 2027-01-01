# ruff: noqa: E501  (embedded Playwright script)
"""Dec 28 Fix 2 tests: failed Call 2 finishes setup, offers Try again, Home never shows the
sample to a seller with a profile, and never calls a seller's own site a sample."""

from __future__ import annotations

import copy
import socket
import subprocess
import threading
import time
from typing import Any

import pytest
import uvicorn
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.api.main import STATIC_DIR, app
from src.clients.meta import MetaAPIError
from src.services.accounts import AccountSession
from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_research_run_step_b import (
    _FakeCall1AndCall2Client,
    _services_entries_with_dismissed_and_photos,
)

OWNER = "77777777-7777-4000-8000-777777777777"


def _start_local_server() -> tuple[str, uvicorn.Server, threading.Thread]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(50):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                break
        except OSError:
            time.sleep(0.05)
    return f"http://127.0.0.1:{port}", server, thread


def test_setup_posts_failure_finishes_setup_and_allows_free_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When initial Call 2 fails with 502, setup/posts marks onboarding completed on the server,
    returns setup_completed=True and can_retry=True, charges 0 runs, and allows a free retry."""
    account = AccountSession(
        user_id=OWNER,
        email="owner@nplusalpha.test",
        email_verified=True,
        access_token="tok-fix2",
        session_id=None,
    )
    store: dict[str, Any] = {
        "version": 2,
        "owner_id": OWNER,
        "document": {
            "onboarding": {
                "business_name": "n+alpha Ventures",
                "website_url": "https://nplusalpha.com/",
                "shop_urls": ["https://nplusalpha.com/"],
                "creator_kind": "services",
                "business_type": "services",
                "goal": "leads",
            },
            "preferences": {
                "memory_entries": [
                    e.model_dump(mode="json") for e in _services_entries_with_dismissed_and_photos()
                ],
                "profile_meta": {
                    "research": {
                        "onboarding_calls_used": 1,
                        "onboarding_cost_usd": 0.023,
                        "market_completed_at": "2026-12-28T14:00:00Z",
                        "audiences": [
                            {
                                "id": "aud-1",
                                "name": "Software founders",
                                "what_to_make": "Share launch lessons",
                                "why_they_buy": "Need senior GTM help",
                                "where_they_are": "LinkedIn",
                                "source_url": "https://nplusalpha.com/",
                            }
                        ],
                    }
                },
            },
        },
    }

    async def fake_resolve(*_a: Any, **_k: Any) -> AccountSession:
        return account

    async def fake_load(_acc: AccountSession) -> dict[str, Any]:
        return copy.deepcopy(store)

    async def fake_save(
        _acc: AccountSession,
        doc: dict[str, Any],
        expected_version: Any = None,
        expected_owner: Any = None,
    ) -> dict[str, Any]:
        if expected_version is not None and expected_version != store["version"]:
            raise HTTPException(409, "conflict")
        store["document"] = copy.deepcopy(doc)
        store["version"] += 1
        return copy.deepcopy(store)

    monkeypatch.setattr("src.api.setup_steps.resolve_account", fake_resolve)
    monkeypatch.setattr("src.api.setup_steps.save_workspace", fake_save)
    monkeypatch.setattr("src.api.seller_memory.load_workspace", fake_load)
    monkeypatch.setenv("RESEARCH_RUN_LIVE", "true")
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "false")

    class FailingThenWorkingClient(_FakeCall1AndCall2Client):
        def __init__(self) -> None:
            super().__init__()
            self.fail_once = True

        async def chat_structured(self, *args: Any, **kwargs: Any) -> Any:
            if self.fail_once:
                self.fail_once = False
                raise MetaAPIError("empty output cap reached")
            return await super().chat_structured(*args, **kwargs)

    fake_client = FailingThenWorkingClient()
    monkeypatch.setattr("src.services.research_posts.get_meta_client", lambda: fake_client)

    headers = {"X-Muse-Owner": OWNER}
    with TestClient(app) as client:
        failed = client.post(
            "/api/v1/setup/posts",
            json={"expected_version": 2, "expected_owner": OWNER},
            headers=headers,
        )
        assert failed.status_code == 502, failed.text
        body = failed.json()
        assert body["runs_used"] == 0
        assert body["setup_completed"] is True
        assert body["can_retry"] is True
        assert body["version"] == 3
        assert store["document"]["onboarding"]["completed"] is True
        assert store["document"]["onboarding"]["completed_at"]

        # Retry succeeds with the new version, still charging 0 runs.
        retried = client.post(
            "/api/v1/setup/posts",
            json={"expected_version": 3, "expected_owner": OWNER},
            headers=headers,
        )
        assert retried.status_code == 200, retried.text
        assert len(retried.json()["drafts"]) == 3
        assert retried.json()["runs_used"] == 0


def test_fix2_browser_375_and_1440_try_again_home_profile_and_own_site_sample_e2e() -> None:
    """Real browser test at 375 and 1440 px on 127.0.0.1:
    1. Failed Call 2 on /welcome finishes setup, shows 'Try again', and retry succeeds.
    2. Home never shows the sample shop to a seller with a profile (even without completed_at).
    3. Home never calls artofsarabjitsingh.com's own site a sample or 'not yours'."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    welcome_html = (STATIC_DIR / "welcome.html").read_text(encoding="utf-8")
    assert 'id="wkPostsTryAgainBtn"' in welcome_html
    assert "welcome.js?v=20270101-count1" in welcome_html
    assert "workspace-modes.js?v=20261228-mir1" in welcome_html

    base, server, thread = _start_local_server()
    script = f"""
import json
from playwright.sync_api import sync_playwright

BASE = {base!r}

def reply(route, payload, status=200):
    route.fulfill(status=status, content_type="application/json", body=json.dumps(payload))

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for width in (375, 1440):
            # --- Scenario 1: Seller with a profile (no completed_at) opens Home -> OWN workspace, never sample ---
            ctx1 = browser.new_context(viewport={{"width": width, "height": 900}})
            page1 = ctx1.new_page()
            errors1 = []
            page1.on("pageerror", lambda e: errors1.append(str(e)))
            user1 = {{"id": "u-prof-1", "email": "nav@nplusalpha.test", "email_verified": True}}
            doc1 = {{
                "onboarding": {{
                    "business_name": "n+alpha Ventures",
                    "website_url": "https://nplusalpha.com/",
                    "shop_urls": ["https://nplusalpha.com/"],
                    "business_type": "services",
                    "creator_kind": "services",
                    "goal": "leads",
                }},
                "preferences": {{
                    "memory_entries": [
                        {{
                            "id": "svc-1",
                            "key": "services.1",
                            "label": "Service 1",
                            "title": "Fractional VP Marketing + RevOps",
                            "value": "Fractional VP Marketing + RevOps",
                            "status": "accepted",
                        }}
                    ],
                    "profile_meta": {{"research": {{"market_completed_at": "2026-12-28T14:00:00Z"}}}},
                }},
            }}

            def handle1(route):
                url = route.request.url.split("?")[0]
                if url.endswith("/api/v1/account/me"):
                    return reply(route, {{"configured": True, "user": user1, "usage": {{"plan": "trial", "used": 0, "limit": 3, "remaining": 3}}, "live_available": True}})
                if url.endswith("/api/v1/account/workspace"):
                    return reply(route, {{"document": doc1, "version": 2, "owner_id": user1["id"]}})
                if url.endswith("/api/v1/seller-memory"):
                    return reply(route, {{"authenticated": True, "owner_id": user1["id"], "version": 2, "preferences": doc1["preferences"], "voice_profile": {{}}, "memory_entries": doc1["preferences"]["memory_entries"], "competitor_entries": [], "suggested_updates": [], "dismiss_signals": []}})
                if url.endswith("/api/v1/campaigns"):
                    return reply(route, {{"campaigns": []}})
                if url.endswith("/api/v1/outcomes"):
                    return reply(route, {{"outcomes": []}})
                return route.continue_()

            page1.route("**/api/v1/**", handle1)
            page1.goto(BASE + "/", wait_until="networkidle", timeout=20000)
            page1.wait_for_function("() => document.documentElement.dataset.museMode === 'account_own'", timeout=15000)
            assert "workspace=sample" not in page1.url, (width, page1.url)
            banner_hidden = page1.evaluate("() => {{ const b = document.getElementById('museModeBanner'); return !b || b.hidden; }}")
            assert banner_hidden is True, (width, "Sample banner shown to seller with profile")
            assert page1.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 1
            assert errors1 == [], (width, errors1)
            ctx1.close()

            # --- Scenario 2: artofsarabjitsingh.com on /?workspace=sample is NEVER called 'not yours' ---
            ctx2 = browser.new_context(viewport={{"width": width, "height": 900}})
            page2 = ctx2.new_page()
            errors2 = []
            page2.on("pageerror", lambda e: errors2.append(str(e)))
            user2 = {{"id": "u-art-own", "email": "artist@artofsarabjitsingh.test", "email_verified": True}}
            doc2 = {{
                "onboarding": {{
                    "business_name": "Art of Sarabjit Singh",
                    "website_url": "https://www.artofsarabjitsingh.com/",
                    "shop_urls": ["https://www.artofsarabjitsingh.com/"],
                    "business_type": "products",
                    "creator_kind": "art",
                    "completed_at": "2026-12-28T14:00:00Z",
                }},
            }}

            def handle2(route):
                url = route.request.url.split("?")[0]
                if url.endswith("/api/v1/account/me"):
                    return reply(route, {{"configured": True, "user": user2, "usage": {{"plan": "trial", "used": 0, "limit": 3, "remaining": 3}}, "live_available": True}})
                if url.endswith("/api/v1/account/workspace"):
                    return reply(route, {{"document": doc2, "version": 2, "owner_id": user2["id"]}})
                return route.continue_()

            page2.route("**/api/v1/**", handle2)
            page2.goto(BASE + "/?workspace=sample", wait_until="networkidle", timeout=20000)
            page2.wait_for_selector("#museModeBanner:not([hidden])", timeout=15000)
            banner_text = page2.locator("#museModeBanner").inner_text()
            assert "not yours" not in banner_text.lower(), (width, banner_text)
            assert "saved snapshot" in banner_text.lower(), (width, banner_text)
            ws_label = page2.locator("#activeWorkspaceLabel").inner_text()
            assert "Sample shop" not in ws_label, (width, ws_label)
            assert page2.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 1
            assert errors2 == [], (width, errors2)
            ctx2.close()

            # --- Scenario 3: /welcome Step 4 Call 2 fails -> shows 'Try again', finishes setup, retry succeeds ---
            ctx3 = browser.new_context(viewport={{"width": width, "height": 900}})
            page3 = ctx3.new_page()
            errors3 = []
            page3.on("pageerror", lambda e: errors3.append(str(e)))
            user3 = {{"id": "u-retry-3", "email": "retry@nplusalpha.test", "email_verified": True}}
            posts_calls = [0]
            doc3 = {{
                "onboarding": {{
                    "business_name": "n+alpha Ventures",
                    "website_url": "https://nplusalpha.com/",
                    "shop_urls": ["https://nplusalpha.com/"],
                    "business_type": "services",
                    "creator_kind": "services",
                    "goal": "leads",
                }},
                "preferences": {{
                    "memory_entries": [],
                    "profile_meta": {{
                        "research": {{
                            "market_completed_at": "2026-12-28T14:00:00Z",
                            "offer": {{"title": "Fractional VP Marketing + RevOps", "bullets": []}},
                            "audiences": [
                                {{
                                    "id": "aud-1",
                                    "name": "Software founders",
                                    "what_to_make": "Launch guide",
                                    "why_they_buy": "Need senior GTM help",
                                    "fit_signs": ["Scaling"],
                                    "where_they_are": "LinkedIn",
                                    "example_types": ["Founders"],
                                    "source_url": "https://nplusalpha.com/",
                                }}
                            ],
                            "similar_businesses": [],
                            "presets": {{"main_channel": {{"value": "linkedin", "reason": "B2B", "source_url": None, "guessed": True}}}},
                        }}
                    }},
                }},
            }}

            def handle3(route):
                url = route.request.url.split("?")[0]
                if url.endswith("/api/v1/account/me"):
                    return reply(route, {{"configured": True, "user": user3, "usage": {{"plan": "trial", "used": 0, "limit": 3, "remaining": 3}}, "live_available": True}})
                if url.endswith("/api/v1/account/workspace"):
                    return reply(route, {{"document": doc3, "version": 2, "owner_id": user3["id"]}})
                if url.endswith("/api/v1/profile"):
                    return reply(route, {{"owner_id": user3["id"], "version": 2, "business_name": "n+alpha Ventures", "research_run": True, "research": doc3["preferences"]["profile_meta"]["research"], "cards": []}})
                if url.endswith("/api/v1/setup/posts"):
                    posts_calls[0] += 1
                    if posts_calls[0] == 1:
                        return reply(route, {{"detail": "We could not draft your first posts just now. No run was used.", "runs_used": 0, "setup_completed": True, "can_retry": True, "version": 3}}, status=502)
                    return reply(route, {{
                        "drafts": [
                            {{"id": "setup-post-aud-1-abcdef-v1", "variant_index": 1, "structure_id": "problem-change-lesson", "structure_name": "Problem, change, lesson", "channel": "linkedin", "format": "post", "hook": "Pipeline breaks between teams.", "caption": "I help SaaS founders fix GTM systems.", "cta": "Book a GTM audit.", "offer_ref": "Fractional VP Marketing + RevOps", "audience_id": "aud-1", "audience_name": "Software founders", "why_this_post": "Written for founders on LinkedIn."}}
                        ],
                        "cards": [],
                        "log": ["Ready: 1 draft"],
                        "playbook_cell_id": "linkedin.post.leads",
                        "audience_id": "aud-1",
                        "audience_name": "Software founders",
                        "channel": "linkedin",
                        "what_happens_next": "Post it yourself.",
                        "version": 4,
                    }})
                return route.continue_()

            page3.route("**/api/v1/**", handle3)
            page3.goto(BASE + "/welcome", wait_until="networkidle", timeout=20000)
            page3.wait_for_selector("#wkToAudiencesBtn:visible", timeout=15000)
            page3.click("#wkToAudiencesBtn")
            page3.wait_for_selector("#wkStartPostsBtn:visible", timeout=15000)
            page3.click("#wkStartPostsBtn")
            page3.wait_for_selector("#wkPostsRetryBox:not([hidden])", timeout=15000)
            assert page3.locator("#wkPostsTryAgainBtn").is_visible()
            btn_h = page3.locator("#wkPostsTryAgainBtn").bounding_box()["height"]
            assert btn_h >= 43.5, (width, btn_h)
            assert page3.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 1
            # Click Try again -> retry succeeds and hides retry box
            page3.click("#wkPostsTryAgainBtn")
            page3.wait_for_selector(".wk-post-card", timeout=15000)
            assert page3.locator("#wkPostsTitle").inner_text() == "Your first post"
            assert page3.locator(".wk-post-card").count() == 1
            assert posts_calls[0] == 2
            assert page3.locator("#wkPostsRetryBox").is_hidden()
            assert errors3 == [], (width, errors3)
            ctx3.close()
    finally:
        browser.close()
print("FIX2_BROWSER_E2E_OK")
"""
    try:
        proc = subprocess.run(
            [pw_python, "-c", script],
            capture_output=True,
            text=True,
            check=False,
            timeout=180,
        )
        assert proc.returncode == 0 and "FIX2_BROWSER_E2E_OK" in proc.stdout, (
            f"STDOUT:\n{proc.stdout[-4000:]}\nSTDERR:\n{proc.stderr[-4000:]}"
        )
    finally:
        server.should_exit = True
        thread.join(timeout=3)
