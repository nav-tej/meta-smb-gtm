"""A seller can change their setup later, and Muse knows whether they sell products or services.

Nav set up nplusalpha.com, a consulting business, and found three gaps:
- Setup assumed a product shop. Step 1 now asks "What do you make?" (art and handmade, books and
  writing, services and expertise, or a mix; Nov 30, creators first) and guesses from the scan.
- Once setup was finished it could not be changed: the server ignored a second submit, and step 4
  reopened with default answers. "Edit setup" in the account dialog opens setup with the saved
  answers, and "Save changes" stores them (free).
- "How can I get more leads from Clutch or Toptal traffic" was read as a pricing question.
"""

from __future__ import annotations

import shutil
import socket
import subprocess
import sys
import textwrap
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from fastapi.testclient import TestClient

from src.api.main import app
from src.models.directive import parse_research_directive
from src.services.accounts import AccountSession


def test_leads_questions_get_a_leads_focus() -> None:
    for text in (
        "How can i get more leads from clutch or toptal traffic",
        "Get more clients for my consulting work",
        "More inquiries and bookings this month",
    ):
        directive, explanation = parse_research_directive(text)
        assert directive is not None and directive.focus == "leads", (text, explanation)
        assert "Focus: Leads" in explanation
    # Questions that already had a focus keep it.
    assert parse_research_directive("What should I post on Instagram this week?")[0].focus == (
        "posting"
    )
    assert parse_research_directive("How do my prices compare with competitors?")[0].focus == (
        "pricing"
    )


def _account_fixtures(monkeypatch: pytest.MonkeyPatch, store: dict[str, Any]) -> AccountSession:
    user = AccountSession(
        user_id="22222222-2222-4000-8000-222222222222",
        email="nav@consulting.example",
        email_verified=True,
        access_token="token-2",
        session_id=None,
    )

    async def fake_resolve(*_args: Any, **_kwargs: Any) -> AccountSession:
        return user

    async def fake_load(_account: AccountSession) -> dict[str, Any]:
        return {
            "document": store["document"],
            "version": store["version"],
            "owner_id": user.user_id,
        }

    async def fake_save(
        _account: AccountSession, doc: dict[str, Any], expected_version: Any = None, **_: Any
    ) -> dict[str, Any]:
        assert expected_version == store["version"]
        store["document"] = doc
        store["version"] += 1
        return {"document": doc, "version": store["version"], "owner_id": user.user_id}

    async def fake_snapshot(_account: AccountSession) -> dict[str, Any]:
        return {"usage": {"remaining": 3}}

    monkeypatch.setattr("src.api.onboarding.resolve_account", fake_resolve)
    monkeypatch.setattr("src.api.onboarding.load_workspace", fake_load)
    monkeypatch.setattr("src.api.onboarding.save_workspace", fake_save)
    monkeypatch.setattr("src.api.onboarding.snapshot", fake_snapshot)
    return user


def test_editing_a_finished_setup_saves_and_keeps_the_completion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store: dict[str, Any] = {
        "document": {
            "onboarding": {
                "business_name": "n Plus Alpha",
                "shop_urls": ["https://nplusalpha.example/"],
                "competitors": [{"name": "Old Co", "url": "https://old.example"}],
                "completed": True,
                "completed_at": "2026-11-17T18:00:00+00:00",
                "used_run": False,
            },
            "preferences": {"memory_entries": [{"id": "m1"}], "research_focus": "old focus"},
        },
        "version": 4,
    }
    user = _account_fixtures(monkeypatch, store)
    client = TestClient(app)
    headers = {"Content-Type": "application/json", "X-Muse-Owner": user.user_id}
    body = {
        "business_name": "n Plus Alpha Ventures",
        "business_type": "services",
        "shop_urls": ["https://nplusalpha.example/"],
        "competitors": [{"name": "Growth Partners", "url": "https://growth.example"}],
        "preferences": {"research_focus": "Leads from marketplaces"},
    }

    # A repeated first build (no edit flag) still changes nothing.
    stale = client.post("/api/v1/onboarding/build", json=body, headers=headers)
    assert stale.status_code == 200 and "updated" not in stale.json()
    assert store["document"]["onboarding"]["business_name"] == "n Plus Alpha"

    edited = client.post("/api/v1/onboarding/build", json={**body, "edit": True}, headers=headers)
    assert edited.status_code == 200, edited.text
    data = edited.json()
    assert data["updated"] is True and data["charged"] is False
    assert data["completed_at"] == "2026-11-17T18:00:00+00:00"
    onboarding = store["document"]["onboarding"]
    assert onboarding["business_name"] == "n Plus Alpha Ventures"
    assert onboarding["business_type"] == "services"
    assert onboarding["completed_at"] == "2026-11-17T18:00:00+00:00"
    assert [c["url"] for c in onboarding["competitors"]] == ["https://growth.example"]
    prefs = store["document"]["preferences"]
    assert prefs["research_focus"] == "Leads from marketplaces"
    assert prefs["memory_entries"] == [{"id": "m1"}], "an edit must keep what Muse remembers"
    assert [c["url"] for c in prefs["competitor_entries"]] == ["https://growth.example"]

    bad = client.post(
        "/api/v1/onboarding/build", json={**body, "business_type": "shop"}, headers=headers
    )
    assert bad.status_code == 422

    # "What do you make?": the kind is saved and decides the business type, so the two can
    # never disagree (an author is a products business with book wording to come).
    for kind, expected in (
        ("books", "products"),
        ("art", "products"),
        ("mix", "both"),
        ("creator", "both"),
    ):
        made = client.post(
            "/api/v1/onboarding/build",
            json={**body, "creator_kind": kind, "business_type": "services", "edit": True},
            headers=headers,
        )
        assert made.status_code == 200, made.text
        onboarding = store["document"]["onboarding"]
        assert onboarding["creator_kind"] == kind
        assert onboarding["business_type"] == expected
    unknown = client.post(
        "/api/v1/onboarding/build", json={**body, "creator_kind": "restaurant"}, headers=headers
    )
    assert unknown.status_code == 422


@pytest.fixture(scope="module")
def live_server_url() -> Iterator[str]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(50):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                break
        except OSError:
            time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True


def _find_playwright_python() -> str | None:
    for candidate in (sys.executable, "/usr/bin/python3", shutil.which("python3") or ""):
        if not candidate or not Path(candidate).exists():
            continue
        probe = subprocess.run(
            [candidate, "-c", "import playwright.sync_api"],
            capture_output=True,
            text=True,
            check=False,
        )
        if probe.returncode == 0:
            return candidate
    return None


def test_setup_edit_and_offer_e2e(live_server_url: str) -> None:
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    runner_script = textwrap.dedent(
        f"""
        import json
        from playwright.sync_api import sync_playwright

        BASE = "{live_server_url}"
        USER = {{"id": "u-edit-1", "email": "nav@consulting.example", "email_verified": True}}
        DONE = {{"business_name": "n Plus Alpha Ventures",
                 "business_type": "services",
                 "shop_urls": ["https://nplusalpha.example/"],
                 "socials": [], "competitors": [], "skipped": [],
                 "crawl_summary": {{"business_name": "n Plus Alpha Ventures", "pages_crawled": 9,
                                   "products_count": 9, "price_range": "",
                                   "sample_titles": ["Services", "Case studies"]}},
                 "preferences": {{"experience": "runs_ads",
                                 "access": {{"channels": ["website"], "can_change_prices": True,
                                            "minutes_per_week": 60, "ads_budget_band": "none"}},
                                 "taste": {{"tone": "warm_story", "subjects_to_avoid": ""}},
                                 "research_focus": "Leads from Clutch and Toptal"}},
                 "completed": True, "completed_at": "2026-11-17T18:00:00Z", "used_run": False}}

        def open_page(browser, width, doc):
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            page = ctx.new_page()
            s = {{"doc": json.loads(json.dumps(doc)), "version": 1, "builds": []}}
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            def reply(route, payload, status=200):
                route.fulfill(status=status, content_type="application/json",
                              body=json.dumps(payload))

            def handle(route):
                req = route.request
                url = req.url.split("?")[0]
                if url.endswith("/api/v1/account/me"):
                    return reply(route, {{"configured": True, "user": USER, "live_available": True,
                                         "usage": {{"plan": "trial", "used": 0, "limit": 3,
                                                   "remaining": 3, "resets_at": None}}}})
                if "/api/v1/account/workspace" in url:
                    if req.method in ("PUT", "POST"):
                        body = json.loads(req.post_data or "{{}}")
                        s["doc"] = body.get("document") or {{}}
                        s["version"] += 1
                    return reply(route, {{"document": s["doc"], "version": s["version"],
                                         "owner_id": USER["id"]}})
                if url.endswith("/api/v1/onboarding/build"):
                    body = json.loads(req.post_data or "{{}}")
                    s["builds"].append(body)
                    return reply(route, {{"success": True, "charged": False, "used_run": False,
                                         "updated": True, "runs_remaining": 3,
                                         "completed_at": "2026-11-17T18:00:00Z"}})
                if url.endswith("/api/v1/profile") and req.method == "GET":
                    return reply(route, {{
                        "owner_id": USER["id"],
                        "version": s["version"],
                        "business_name": "n Plus Alpha Ventures",
                        "business_type": "services",
                        "creator_kind": "services",
                        "website_url": "https://nplusalpha.example/",
                        "goal": "leads",
                        "cards": [{{
                            "id": "what_you_sell",
                            "title": "Your services",
                            "hidden": False,
                            "is_guess": False,
                            "entries": [{{
                                "id": "svc-1",
                                "key": "services.1",
                                "label": "Service 1",
                                "value": "Operations Advisory",
                                "source": "shop_scan",
                                "source_url": "https://nplusalpha.example/services",
                                "status": "accepted",
                                "confidence": "observed",
                            }}],
                        }}],
                        "recommendations": [{{
                            "kind": "first_post",
                            "title": "Introduce Operations Advisory in your first post",
                            "detail": "Ready from your pages.",
                            "action": {{"label": "Make this post", "href": "/today"}},
                        }}],
                        "summary": None,
                        "completeness": {{"sparse": False, "reasons": [], "gaps": []}},
                        "goal_inference": {{"goals": []}},
                    }})
                if url.endswith("/api/v1/profile/scan") and req.method == "POST":
                    post_d = json.loads(req.post_data or "{{}}")
                    wurl = post_d.get("website_url", "")
                    is_author = "author.example" in wurl
                    kind = "books" if is_author else "services"
                    btype = "products" if is_author else "services"
                    return reply(route, {{
                        "owner_id": USER["id"],
                        "version": s["version"] + 1,
                        "business_name": "Ink and Ember" if is_author else "Quiet Advisory",
                        "business_type": btype,
                        "creator_kind": kind,
                        "website_url": wurl,
                        "blocked": False,
                        "status_lines": ["Found 3 pages"],
                        "cards": [{{
                            "id": "what_you_sell",
                            "title": "Your books" if is_author else "Your services",
                            "hidden": False,
                            "is_guess": False,
                            "entries": [{{
                                "id": "item-1",
                                "key": "books.1" if is_author else "services.1",
                                "label": "Book 1" if is_author else "Service 1",
                                "value": "The River, a novel ($18)" if is_author else "Advisory",
                                "source": "shop_scan",
                                "source_url": wurl,
                                "status": "proposed",
                                "confidence": "observed",
                            }}],
                        }}],
                        "recommendations": [{{
                            "kind": "first_post",
                            "title": "Start with a post",
                            "detail": "Ready.",
                            "action": {{"label": "Make this post", "href": "/today"}},
                        }}],
                        "summary": None,
                        "completeness": {{"sparse": False, "reasons": [], "gaps": []}},
                        "goal_inference": {{"goals": []}},
                    }})
                if url.endswith("/api/v1/onboarding/status"):
                    return reply(route, {{"authenticated": True, "completed": False}})
                return route.continue_()

            page.route("**/api/v1/**", handle)
            page.route(lambda u: not u.startswith(BASE) and not u.startswith("data:"),
                       lambda r: r.abort())
            return ctx, page, s, errors

        def no_overflow(page, label):
            assert not page.evaluate(
                "document.documentElement.scrollWidth > document.documentElement.clientWidth"
            ), label

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            # 1. Editing setup (/welcome?edit=1) opens profile directly and saves free.
            for width in (375, 1440):
                ctx, page, s, errors = open_page(browser, width, {{"onboarding": DONE}})
                page.goto(BASE + "/welcome?edit=1", wait_until="domcontentloaded")
                page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
                banner = page.locator("#wkEditBanner").inner_text()
                assert "Editing profile for n Plus Alpha Ventures." in banner, banner
                assert "—" not in banner
                no_overflow(page, "edit profile " + str(width))
                if width == 1440:
                    page.click("#wkToRecsBtn")
                    page.wait_for_selector("#wkScreenRecs:not([hidden])", timeout=10000)
                    build = s["builds"][-1]
                    assert build["edit"] is True, build
                    assert build["business_type"] == "services", build
                    assert build["creator_kind"] == "services", build
                assert not errors, errors
                ctx.close()

            # 2. New seller: pasting a consulting or author link guesses kind; targets >= 44px.
            for width in (375, 1440):
                ctx, page, s, errors = open_page(browser, width, {{}})
                page.goto(BASE + "/welcome", wait_until="domcontentloaded")
                page.wait_for_selector("#wkScreenLink:not([hidden])", timeout=15000)
                assert page.locator("#wkEditBanner").is_hidden()
                # Dec 3: nothing is preselected; the link or the scan decides unless the seller picks.
                assert page.locator('input[name="wkKind"]:checked').count() == 0
                page.fill("#wkWorkLink", "https://quiet.example/services")
                assert page.locator('input[name="wkKind"][value="services"]').is_checked()
                page.fill("#wkWorkLink", "https://author.example/books/the-river")
                assert page.locator('input[name="wkKind"][value="books"]').is_checked()
                no_overflow(page, "author screen 1 " + str(width))
                for kind in ("art", "books", "services", "creator", "mix"):
                    box = page.locator(f'label:has(input[name="wkKind"][value="{{kind}}"])')
                    assert box.bounding_box()["height"] >= 44, (kind, width)
                if width == 1440:
                    page.click("#wkReadPagesBtn")
                    page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=10000)
                    page.click("#wkToRecsBtn")
                    page.wait_for_selector("#wkScreenRecs:not([hidden])", timeout=10000)
                    build = s["builds"][-1]
                    assert build["creator_kind"] == "books", build
                    assert build["business_type"] == "products", build
                assert not errors, errors
                ctx.close()

            # 3. Settings: the account dialog links to setup for a signed-in seller.
            for width in (1440, 375):
                ctx, page, s, errors = open_page(browser, width, {{"onboarding": DONE}})
                page.goto(BASE + "/", wait_until="domcontentloaded")
                if width == 1440:
                    page.locator(".ma-account-button").click()
                else:
                    page.evaluate("window.museAccount.open('account')")
                link = page.locator(".ma-dialog a.ma-setup-link")
                link.wait_for(state="visible", timeout=10000)
                assert link.inner_text() == "Edit setup"
                assert link.get_attribute("href") == "/welcome?edit=1"
                no_overflow(page, "account dialog " + str(width))
                assert not errors, errors
                ctx.close()
            browser.close()
        print("SETUP_EDIT_OK")
        """
    )
    proc = subprocess.run(
        [python_bin, "-c", runner_script], capture_output=True, text=True, timeout=240, check=False
    )
    assert proc.returncode == 0, f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
    assert "SETUP_EDIT_OK" in proc.stdout
