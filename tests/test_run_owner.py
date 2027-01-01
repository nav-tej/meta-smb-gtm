"""Personalized plans and research may read and learn only in the initiating workspace."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api import content_plan, demo, intel, research_targets
from src.models.intel import CompetitorBrief
from src.services import accounts
from src.services.content_plan import starter_plan
from src.services.research_targets import ResearchTarget, ResearchTargets


@pytest.mark.parametrize(
    ("route", "payload"),
    [
        (
            "content-plan",
            {"product": {"title": "Print"}, "business_type": "products", "use_muse": True},
        ),
        ("research-targets", {"website": "https://paper.test"}),
        ("analyze-competitors", {"competitor_url": "https://paper.test"}),
    ],
)
def test_bound_runs(
    monkeypatch: pytest.MonkeyPatch, competitor_brief: CompetitorBrief, route: str, payload: dict
) -> None:
    app = FastAPI()
    for api in (content_plan, intel, research_targets):
        app.include_router(api.router)
    account = accounts.AccountSession("b", "b@example.test", True, "test", None)
    reads, writes, prompts = [], [], []

    async def resolve(*args: Any, require_verified: bool, **kwargs: Any) -> accounts.AccountSession:
        assert require_verified
        return account

    async def load(user: accounts.AccountSession) -> dict:
        reads.append(user.user_id)
        return {
            "owner_id": "b",
            "version": 3,
            "document": {
                "campaign_posts": [{"id": "b-post"}],
                "growth_memory": {"objective": "B private goal"},
            },
        }

    async def save(user: accounts.AccountSession, doc: dict, **kwargs: Any) -> dict:
        assert kwargs == {"expected_owner": "b", "expected_version": 3}
        writes.append((user.user_id, doc["growth_memory"]["learnings"][0]["evidence"]))
        return {"version": 4}

    async def fake_live(*args: Any, **kwargs: Any):
        yield True

    async def run(body: Any, *, memory_context: Any, memory_updates_out: list) -> Any:
        prompts.append(memory_context)
        memory_updates_out.append(
            {
                "learnings_to_add": [
                    {"kind": "voice", "text": "Keep it short.", "evidence": ["b-post"]},
                ]
            }
        )
        if route == "content-plan":
            return starter_plan(body)
        if route == "analyze-competitors":
            return competitor_brief
        return ResearchTargets(
            business_summary="Prints",
            targets=[ResearchTarget(name="Shop", url="https://shop.test", reason="Similar")],
            next_move="Review",
        )

    class FakeService:
        analyze = generate = staticmethod(run)

    monkeypatch.setattr(accounts, "resolve_account", resolve)
    monkeypatch.setattr(accounts, "load_workspace", load)
    monkeypatch.setattr(accounts, "save_workspace", save)
    monkeypatch.setattr(content_plan, "live_mode", fake_live)
    monkeypatch.setattr(research_targets, "discover_targets", run)
    app.dependency_overrides[demo.live_mode] = lambda: True
    app.dependency_overrides[content_plan.get_content_plan_service] = FakeService
    app.dependency_overrides[intel.get_competitor_intel_service] = FakeService
    client = TestClient(app)
    url = f"/{route}?live=true"
    assert client.post(url, json=payload, headers={"X-Muse-Owner": "a"}).status_code == 409
    assert not reads and not prompts and not writes
    headers = {"X-Muse-Owner": "b"}
    assert client.post(url, json=payload).status_code == 200
    assert client.post(url + "&workspace=sample", json=payload, headers=headers).status_code == 200
    assert prompts == [None, None] and not reads and not writes
    reply = client.post(url, json=payload, headers=headers)
    assert reply.status_code == 200, reply.text
    assert reply.headers["cache-control"] == "no-store"
    assert prompts[-1]["objective"] == "B private goal"
    assert set(reads) == {"b"}
    assert writes == [("b", ["b-post"])]


def test_late_research_response_is_never_rendered_or_saved_for_new_owner() -> None:
    subprocess.run(["node", str(Path(__file__).with_name("research_owner.cjs"))], check=True)


def test_home_live_brief_binds_owner_and_ignores_late_response_after_switch() -> None:
    import shutil
    import socket
    import sys
    import textwrap
    import threading
    import time

    import uvicorn

    from src.api.main import app as main_app

    python_bin = next(
        (
            cand
            for cand in (sys.executable, "/usr/bin/python3", shutil.which("python3") or "")
            if cand
            and Path(cand).exists()
            and subprocess.run(
                [cand, "-c", "import playwright.sync_api"],
                capture_output=True,
                check=False,
            ).returncode
            == 0
        ),
        None,
    )
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    server = uvicorn.Server(
        uvicorn.Config(main_app, host="127.0.0.1", port=port, log_level="error")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(50):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                break
        except OSError:
            time.sleep(0.05)

    base = f"http://127.0.0.1:{port}"
    script = textwrap.dedent(
        f"""
        import json
        from playwright.sync_api import sync_playwright

        BASE = {base!r}
        USER_A = {{"id": "user-a", "email": "a@example.test", "email_verified": True}}
        USER_B = {{"id": "user-b", "email": "b@example.test", "email_verified": True}}
        PEER = "https://peer-shared.example"

        def doc_for(name):
            return {{
                "onboarding": {{
                    "business_name": name,
                    "business_type": "products",
                    "website_url": "https://" + name.lower().replace(" ", "") + ".example",
                    "completed_at": "2026-12-20T00:00:00Z",
                    "competitors": [{{"name": "Peer Shop", "url": PEER}}],
                }},
                "preferences": {{
                    "competitor_entries": [
                        {{"name": "Peer Shop", "url": PEER, "selected": True}}
                    ]
                }},
            }}

        state = {{"user": USER_A, "analyze_headers": [], "saved_calls": [], "held": []}}

        def reply(route, payload, status=200):
            route.fulfill(
                status=status,
                content_type="application/json",
                body=json.dumps(payload),
            )

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                ctx = browser.new_context(viewport={{"width": 1440, "height": 900}})
                page = ctx.new_page()
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))

                def handle(route):
                    url = route.request.url
                    if not url.startswith(BASE + "/"):
                        return route.abort()
                    path = url.split("?")[0]
                    if path.endswith("/api/v1/account/me"):
                        u = state["user"]
                        return reply(route, {{
                            "configured": True,
                            "user": u,
                            "live_available": True,
                            "usage": {{"plan": "starter", "used": 0, "limit": 10, "remaining": 10}},
                        }})
                    if path.endswith("/api/v1/account/workspace"):
                        u = state["user"]
                        name = "Alpha Studio" if u["id"] == "user-a" else "Beta Workshop"
                        ws = {{"owner_id": u["id"], "version": 1, "document": doc_for(name)}}
                        return reply(route, ws)
                    if path.endswith("/api/v1/daily-brief"):
                        return reply(route, {{"competitors": [], "recommendations": []}})
                    if path.endswith("/api/v1/seller-memory"):
                        return reply(route, {{"entries": [], "version": 1}})
                    if path.endswith("/api/v1/campaigns"):
                        return reply(route, {{"campaigns": [], "version": 1}})
                    if path.endswith("/api/v1/competitors/ads"):
                        ads = {{"status": "unconfigured", "total_active_ads": 0, "ads": []}}
                        return reply(route, ads)
                    if path.endswith("/api/v1/analyze-competitors"):
                        state["analyze_headers"].append(dict(route.request.headers))
                        state["held"].append(route)
                        return
                    if path.endswith("/api/v1/competitors/saved"):
                        state["saved_calls"].append((
                            route.request.headers.get("x-muse-owner"),
                            json.loads(route.request.post_data or "{{}}"),
                        ))
                        return reply(route, {{"ok": True, "competitor": {{"url": PEER}}}})
                    route.continue_()

                page.route("**/*", handle)
                page.goto(BASE + "/", wait_until="networkidle")
                page.wait_for_selector(
                    "#sellerList .js-live-brief", state="attached", timeout=10000
                )
                page.evaluate("document.querySelector('#sellerList .js-live-brief').click()")
                page.wait_for_function("() => true")
                deadline = 100
                while not state["held"] and deadline > 0:
                    page.wait_for_timeout(50)
                    deadline -= 1
                assert len(state["held"]) == 1, "Expected in-flight analyze-competitors request"
                # Switch to Account B while Account A's live analysis is in flight.
                state["user"] = USER_B
                page.evaluate("window.museAccount.refresh()")
                page.wait_for_function(
                    "() => window.museAccount?.getSnapshot?.()?.user?.id === 'user-b'",
                    timeout=10000,
                )
                page.wait_for_timeout(200)
                # Now resolve Account A's late response.
                reply(state["held"].pop(), {{
                    "competitor_url": PEER,
                    "competitor_domain": "peer-shared.example",
                    "seller_context": "Alpha Studio private context",
                    "summary": "Private brief for Alpha Studio only",
                    "actionable_insights": [
                        {{"title": "Alpha private move", "why": "Alpha reason"}}
                    ],
                }})
                page.wait_for_timeout(400)
                summary_text = page.locator("#compSummaryText").inner_text()
                btn_text = page.locator("#sellerList .js-live-brief").first.inner_text()
                problems = []
                if state["analyze_headers"][0].get("x-muse-owner") != "user-a":
                    problems.append(("missing_owner_header", state["analyze_headers"][0]))
                if state["saved_calls"] != []:
                    problems.append(("saved_under_wrong_owner", state["saved_calls"]))
                if "Private brief for Alpha Studio only" in summary_text:
                    problems.append(("rendered_stale_brief", summary_text))
                if "View analysis" in btn_text:
                    problems.append(("poisoned_brief_cache", btn_text))
                assert problems == [], problems
                assert errors == [], errors
                ctx.close()
            finally:
                browser.close()
        print("HOME_BRIEF_OWNER_OK")
        """
    )
    try:
        res = subprocess.run(
            [python_bin, "-c", script],
            capture_output=True,
            text=True,
            timeout=45,
            check=False,
        )
        assert res.returncode == 0 and "HOME_BRIEF_OWNER_OK" in res.stdout, (
            f"stdout:\n{res.stdout}\nstderr:\n{res.stderr}"
        )
    finally:
        server.should_exit = True
        thread.join(timeout=3)


@pytest.mark.parametrize(
    ("url", "payload"),
    [
        (
            "/content-plan?live=true",
            {"product": {"title": "Print"}, "business_type": "products", "use_muse": True},
        ),
        (
            "/content-plan?live=true",
            {"product": {"title": "Print"}, "use_muse": True},
        ),
        (
            "/content-plan?live=true&workspace=sample",
            {"product": {"title": "Print"}, "business_type": "products", "use_muse": True},
        ),
        ("/research-targets?live=true", {"website": "https://paper.test"}),
        ("/research-targets?live=true&workspace=sample", {"website": "https://paper.test"}),
        ("/analyze-competitors?live=true", {"competitor_url": "https://paper.test"}),
        (
            "/analyze-competitors?live=true&workspace=sample",
            {"competitor_url": "https://paper.test"},
        ),
    ],
)
def test_mismatched_owner_never_reserves_or_bills_live_run(
    monkeypatch: pytest.MonkeyPatch,
    competitor_brief: CompetitorBrief,
    url: str,
    payload: dict[str, Any],
) -> None:
    from src.config import get_settings
    from src.services import usage_meter

    app = FastAPI()
    for api in (content_plan, intel, research_targets):
        app.include_router(api.router)
    account = accounts.AccountSession("b", "b@example.test", True, "test", None)
    authorized: list[str] = []
    finished: list[str] = []
    reads: list[str] = []
    runs: list[str] = []

    async def resolve(*args: Any, require_verified: bool = False, **kwargs: Any) -> Any:
        assert require_verified
        return account

    async def load(user: accounts.AccountSession) -> dict[str, Any]:
        reads.append(user.user_id)
        return {"owner_id": user.user_id, "version": 1, "document": {}}

    async def fake_authorize(user_id: str, *_args: Any, **_kwargs: Any) -> str:
        authorized.append(user_id)
        return "op-b-1"

    async def fake_finish(status: str = "completed", **_kwargs: Any) -> None:
        finished.append(status)

    async def fake_run(body: Any, **_kwargs: Any) -> Any:
        runs.append(url)
        if url.startswith("/content-plan"):
            return starter_plan(body)
        if url.startswith("/analyze-competitors"):
            return competitor_brief
        return ResearchTargets(
            business_summary="Prints",
            targets=[ResearchTarget(name="Shop", url="https://shop.test", reason="Similar")],
            next_move="Review",
        )

    class FakeService:
        analyze = generate = staticmethod(fake_run)

    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("DEMO_MODE", "true")
    get_settings.cache_clear()
    monkeypatch.setattr(accounts, "resolve_account", resolve)
    monkeypatch.setattr(accounts, "load_workspace", load)
    monkeypatch.setattr(usage_meter, "authorize_operation", fake_authorize)
    monkeypatch.setattr(usage_meter, "finish_operation", fake_finish)
    monkeypatch.setattr(research_targets, "discover_targets", fake_run)
    app.dependency_overrides[content_plan.get_content_plan_service] = FakeService
    app.dependency_overrides[intel.get_competitor_intel_service] = FakeService
    try:
        client = TestClient(app)
        reply = client.post(url, json=payload, headers={"X-Muse-Owner": "a"})
    finally:
        get_settings.cache_clear()
    assert reply.status_code == 409, (url, reply.status_code, reply.text)
    assert authorized == []
    assert finished == []
    assert reads == []
    assert runs == []
