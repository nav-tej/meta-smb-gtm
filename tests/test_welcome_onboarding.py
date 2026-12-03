"""Track H — Setup v2 onboarding (/welcome) and honest workspace tests."""

from __future__ import annotations

import shutil
import socket
import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient

from src.api.main import app


@pytest.fixture(scope="module")
def live_server_url() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                break
        except OSError:
            time.sleep(0.05)
    yield base_url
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


def test_welcome_route_serves_onboarding_page() -> None:
    client = TestClient(app)
    resp = client.get("/welcome")
    assert resp.status_code == 200
    assert "Set Up Your Business" in resp.text
    assert 'id="wkScreenLink"' in resp.text
    assert 'id="wkScreenReading"' in resp.text
    assert 'id="wkScreenGaps"' in resp.text
    assert 'id="wkScreenProfile"' in resp.text
    assert 'id="wkScreenRecs"' in resp.text
    assert 'id="wkStep1"' not in resp.text
    assert "Sample shop" in resp.text


@pytest.mark.parametrize("viewport_width", [375, 1440])
def test_welcome_onboarding_full_flow_and_honest_workspace(
    live_server_url: str, viewport_width: int
) -> None:
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright Python runtime unavailable")

    runner_code = textwrap.dedent(
        f"""
        import json
        from playwright.sync_api import sync_playwright

        live_server_url = {live_server_url!r}
        viewport_width = {viewport_width}
        workspace_store = {{"document": {{}}, "version": 1, "owner_id": "u-new-1"}}
        model_api_called = False
        remaining_runs = 2

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={{"width": viewport_width, "height": 900}})
            page = context.new_page()

            def handle_model(route):
                global model_api_called
                model_api_called = True
                route.abort()

            page.route("*api.meta.ai*", handle_model)
            page.route("*llama.com*", handle_model)

            def handle_route(route):
                url = route.request.url.split("?")[0]
                method = route.request.method

                if url.endswith("/api/v1/onboarding/build") and method == "POST":
                    post_data = route.request.post_data_json or {{}}
                    workspace_store["document"]["onboarding"] = {{
                        **post_data,
                        "completed": True,
                        "completed_at": "2026-12-01T12:00:00Z",
                        "used_run": False,
                    }}
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps({{
                            "success": True,
                            "charged": False,
                            "used_run": False,
                            "runs_remaining": remaining_runs,
                            "completed_at": "2026-12-01T12:00:00Z",
                            "workspace": workspace_store,
                        }}),
                    )
                    return

                if url.endswith("/api/v1/profile/scan") and method == "POST":
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps({{
                            "owner_id": "u-new-1",
                            "version": 2,
                            "business_name": "Mountain Pottery Studio",
                            "business_type": "products",
                            "creator_kind": "art",
                            "website_url": "https://mountainpottery.com/",
                            "goal": None,
                            "blocked": False,
                            "blocked_reason": "",
                            "status_lines": [
                                "Found 3 items (3 with prices)",
                                "Found your About page",
                                "Found Instagram @mountainpottery",
                            ],
                            "pages_read": 5,
                            "cards": [
                                {{
                                    "id": "what_you_sell",
                                    "title": "What you sell",
                                    "hidden": False,
                                    "is_guess": False,
                                    "entries": [
                                        {{
                                            "id": "scan-offer-1",
                                            "key": "offer.item.1",
                                            "label": "Item 1",
                                            "value": "Speckled Stoneware Mug ($24)",
                                            "title": "Speckled Stoneware Mug",
                                            "price": "$24",
                                            "url": "https://mountainpottery.com/products/mug",
                                            "source": "shop_scan",
                                            "source_url": "https://mountainpottery.com/products/mug",
                                            "status": "proposed",
                                            "confidence": "observed",
                                        }},
                                    ],
                                }},
                                {{
                                    "id": "where_you_sell",
                                    "title": "Where you sell and post",
                                    "hidden": False,
                                    "is_guess": False,
                                    "entries": [
                                        {{
                                            "id": "scan-channel-instagram",
                                            "key": "channels.instagram",
                                            "label": "Instagram",
                                            "value": "@mountainpottery",
                                            "url": "https://instagram.com/mountainpottery",
                                            "source": "shop_scan",
                                            "source_url": "https://mountainpottery.com/",
                                            "status": "proposed",
                                            "confidence": "observed",
                                        }},
                                    ],
                                }},
                            ],
                            "recommendations": [
                                {{
                                    "kind": "first_post",
                                    "title": "Feature Speckled Stoneware Mug in your first post",
                                    "detail": "Ready from your pages.",
                                    "action": {{
                                        "label": "Make this post",
                                        "href": "/today?from=profile&item=scan-offer-1",
                                    }},
                                }},
                                {{
                                    "kind": "fix",
                                    "title": "No email sign-up link found on your website",
                                    "detail": "Give visitors a simple way to hear from you.",
                                    "action": {{
                                        "label": "Add a link",
                                        "href": "/welcome?edit=1#where_you_sell",
                                    }},
                                }},
                                {{
                                    "kind": "source",
                                    "title": "Watch 2 similar sellers",
                                    "detail": "Stay grounded in real peers.",
                                    "action": {{"label": "Add peers", "href": "/digest"}},
                                }},
                            ],
                            "summary": None,
                            "completeness": {{"sparse": False, "reasons": [], "gaps": []}},
                            "goal_inference": {{
                                "goals": [{{
                                    "goal": "sales",
                                    "confidence": "high",
                                    "evidence": [{{"label": "Listed price $24", "source_url": "https://mountainpottery.com/products/mug"}}],
                                }}]
                            }},
                        }}),
                    )
                    return

                if url.endswith("/api/v1/account/me"):
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps({{
                            "configured": True,
                            "user": {{
                                "id": "u-new-1",
                                "email": "maker@mountainpottery.com",
                                "email_verified": True,
                            }},
                            "usage": {{
                                "plan": "trial",
                                "used": 0,
                                "limit": 3,
                                "remaining": remaining_runs,
                                "resets_at": None,
                            }},
                            "live_available": remaining_runs > 0,
                        }}),
                    )
                    return

                if "/api/v1/account/workspace" in url:
                    if method == "GET":
                        route.fulfill(
                            status=200,
                            content_type="application/json",
                            body=json.dumps(workspace_store),
                        )
                    else:
                        payload = json.loads(route.request.post_data or "{{}}")
                        workspace_store["document"] = payload.get("document", {{}})
                        workspace_store["version"] += 1
                        route.fulfill(
                            status=200,
                            content_type="application/json",
                            body=json.dumps(workspace_store),
                        )
                    return

                route.continue_()

            page.route("**/api/v1/**", handle_route)

            # 1. Visiting /account as a brand-new signed-in user redirects to /welcome
            page.goto(f"{{live_server_url}}/account")
            page.wait_for_selector("#wkScreenLink:not([hidden])", timeout=10000)
            assert "/welcome" in page.url, f"Expected /welcome in url but got {{page.url}}"

            overflow = page.evaluate(
                "document.documentElement.scrollWidth > document.documentElement.clientWidth"
            )
            assert overflow is False, f"Horizontal overflow at {{viewport_width}}px"

            # 2. Screen 1: Paste one link -> Read my pages (free) -> lands on Screen 3 profile
            page.fill("#wkWorkLink", "mountainpottery.com")
            page.click("#wkReadPagesBtn")
            page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=10000)

            cards_text = page.text_content("#wkProfileCards") or ""
            assert "Speckled Stoneware Mug" in cards_text
            assert "@mountainpottery" in cards_text
            assert "Sarabjit" not in cards_text

            # 3. Continue to Screen 4 ("Three things to start with") and finish setup (free)
            page.click("#wkToRecsBtn")
            page.wait_for_selector("#wkScreenRecs:not([hidden])", timeout=10000)
            recs_text = page.text_content("#wkScreenRecs") or ""
            assert "Three things to start with" in recs_text
            assert "Make this post" in recs_text

            # 4. Navigate to home (/) and verify own workspace with NO Sarabjit sample data
            page.click("#wkOpenWorkspaceBtn")
            page.wait_for_url(f"{{live_server_url}}/")
            page.wait_for_timeout(300)

            active_label = page.text_content("#activeWorkspaceLabel") or ""
            assert active_label == "Mountain Pottery Studio", f"Got {{active_label!r}}"
            journey_text = page.text_content("#journey") or ""
            assert "Mountain Pottery Studio" in journey_text
            assert "SikhiArt" not in journey_text
            assert "Ek Onkar" not in journey_text

            # 5. Opening Sample shop (?workspace=sample) shows the Sarabjit sample shop
            page.goto(f"{{live_server_url}}/?workspace=sample", wait_until="domcontentloaded")
            page.wait_for_timeout(300)
            sample_label = page.text_content("#activeWorkspaceLabel") or ""
            assert "Art of Sarabjit Singh" in sample_label

            assert model_api_called is False
            browser.close()
            print("PLAYWRIGHT ONBOARDING FLOW PASSED")
        """
    )
    res = subprocess.run(
        [pw_python, "-c", runner_code],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert "PLAYWRIGHT ONBOARDING FLOW PASSED" in res.stdout
