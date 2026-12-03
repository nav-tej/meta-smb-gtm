"""Track H — Signed-in 4-step shop onboarding (/welcome) and honest workspace tests."""

from __future__ import annotations

import json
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
    assert 'id="rrMain"' in resp.text
    assert 'id="rrStartPanel"' in resp.text
    assert 'id="rrRail"' in resp.text
    assert "tokens.css" in resp.text
    assert "research-run.js" in resp.text


@pytest.mark.parametrize("viewport_width", [375, 1440])
def test_welcome_onboarding_full_flow_and_honest_workspace(
    live_server_url: str, viewport_width: int
) -> None:
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright Python runtime unavailable")

    def _mock_steps(s1: str, s2: str, s3: str, s4: str) -> list[dict]:
        return [
            {
                "key": "site",
                "number": 1,
                "label": "Read your site",
                "status": s1,
                "progress_pct": 100 if s1 == "completed" else 0,
                "eta_seconds": 0,
                "logs": ["Reading mountainpottery.com", "Found 12 pages"],
            },
            {
                "key": "market",
                "number": 2,
                "label": "Your offer & similar businesses",
                "status": s2,
                "progress_pct": 100 if s2 == "completed" else 0,
                "eta_seconds": 0 if s2 == "completed" else 12,
                "logs": ["Checked 1, keeping 1 closest"] if s2 == "completed" else [],
            },
            {
                "key": "audiences",
                "number": 3,
                "label": "Who buys from you",
                "status": s3,
                "progress_pct": 100 if s3 == "completed" else 0,
                "eta_seconds": 0 if s3 == "completed" else 5,
                "logs": ["Mapped 1 audience"] if s3 == "completed" else [],
            },
            {
                "key": "posts",
                "number": 4,
                "label": "Your first posts",
                "status": s4,
                "progress_pct": 100 if s4 == "completed" else 0,
                "eta_seconds": 0 if s4 == "completed" else 8,
                "logs": [],
            },
        ]

    def _variant(idx: int, sid: str, sname: str, hook: str, caption: str) -> dict:
        return {
            "id": f"p-{idx}",
            "variant_index": idx,
            "structure_id": sid,
            "structure_name": sname,
            "channel": "instagram",
            "format": "feed",
            "hook": hook,
            "caption": caption,
            "cta": "Shop link in bio",
            "offer_ref": "Stoneware Mug",
            "why_this_post": "Built using instagram.feed.sales.",
            "lineage_tag": {
                "playbook_version": "v1",
                "cell_id": "instagram.feed.sales",
                "variant_id": sid,
            },
        }

    base_site = {
        "business_name": "Mountain Pottery Studio",
        "domain": "mountainpottery.com",
        "website_url": "https://mountainpottery.com/",
        "one_line_description": "Handmade stoneware mugs ($24 to $180).",
        "one_line_source_url": "https://mountainpottery.com/",
        "creator_kind": "art",
        "business_type": "products",
        "offers": [
            {
                "id": "o-1",
                "title": "Stoneware Mug",
                "price": "$42",
                "source_url": "https://mountainpottery.com/mug",
                "status": "proposed",
            }
        ],
        "channels": [{"id": "instagram", "label": "Instagram", "value": "@mountainpottery"}],
        "photos": [],
        "blocked": False,
        "pages_read": 12,
    }
    three_variants = [
        _variant(
            1,
            "scene-detail-cta",
            "Scene, detail, call to action",
            "Stoneware Mug ($42)",
            "Handmade mug.",
        ),
        _variant(
            2,
            "story-proof-cta",
            "Story, proof, call to action",
            "Made by hand",
            "Kiln fired.",
        ),
        _variant(3, "gift-idea-cta", "Gift idea", "Thoughtful gift", "Ready to wrap."),
    ]
    mock_runs = {
        "create": {
            "run_id": "run-welcome-e2e-1",
            "owner_id": "u-new-1",
            "status": "site_ready",
            "current_step": 2,
            "progress_pct": 25,
            "eta_seconds": 20,
            "steps": _mock_steps("completed", "pending", "pending", "pending"),
            "cards": {"site": base_site},
            "similar_businesses": [],
            "audiences": [],
            "first_posts": [],
            "log": ["Reading mountainpottery.com", "Found 12 pages"],
            "logs": [],
        },
        "market": {
            "run_id": "run-welcome-e2e-1",
            "owner_id": "u-new-1",
            "status": "market_ready",
            "current_step": 3,
            "progress_pct": 75,
            "eta_seconds": 8,
            "steps": _mock_steps("completed", "completed", "completed", "pending"),
            "cards": {
                "site": base_site,
                "offer": {
                    "title": "Mountain Pottery Studio: Stoneware Mug",
                    "bullets": [
                        {
                            "text": "Stoneware Mug ($42)",
                            "source_url": "https://mountainpottery.com/mug",
                            "is_guess": False,
                        }
                    ],
                    "search_phrases": ["handmade stoneware mug"],
                },
            },
            "similar_businesses": [
                {
                    "id": "sim-1",
                    "name": "Desert Ceramics",
                    "domain": "desertceramics.com",
                    "url": "https://desertceramics.com",
                    "verified": True,
                    "overall_fit_score": 4.3,
                    "fit_scores": [
                        {
                            "criterion": "offer_match",
                            "label": "Offer match",
                            "score": 5,
                            "reason": "Shared offer terms: stoneware, mug.",
                        },
                        {
                            "criterion": "audience_overlap",
                            "label": "Buyer overlap",
                            "score": 4,
                            "reason": "Targets handmade gift buyers.",
                        },
                        {
                            "criterion": "channel_and_price_fit",
                            "label": "Channel & price fit",
                            "score": 4,
                            "reason": "Shares instagram; comparable pricing.",
                        },
                    ],
                    "selected": True,
                    "status": "proposed",
                }
            ],
            "audiences": [
                {
                    "id": "aud-1",
                    "name": "Gift buyers",
                    "brief": "Styled mugs with price.",
                    "what_to_make": "Room photo",
                    "why_they_buy": "Meaningful gifts",
                    "fit_signs": ["Shops for gifts"],
                    "example_types": ["Housewarming buyers"],
                    "channel": "instagram",
                    "cadence": "2 posts a week",
                    "due_day": "Thursday",
                    "playbook_cell": {"id": "instagram.feed.sales"},
                    "selected": True,
                    "week_approved": False,
                    "is_guess": True,
                    "whats_next": {
                        "state": "needs_approval",
                        "label": "Approve this week",
                        "next_action": "Approve plan",
                        "allowed_actions": ["approve_week"],
                    },
                }
            ],
            "first_posts": [],
            "log": [],
            "logs": [],
        },
        "posts": {
            "run_id": "run-welcome-e2e-1",
            "owner_id": "u-new-1",
            "status": "posts_ready",
            "current_step": 4,
            "progress_pct": 100,
            "eta_seconds": 0,
            "steps": _mock_steps("completed", "completed", "completed", "completed"),
            "cards": {"site": base_site},
            "similar_businesses": [],
            "audiences": [
                {
                    "id": "aud-1",
                    "name": "Gift buyers",
                    "brief": "Styled mugs.",
                    "channel": "instagram",
                    "cadence": "2 posts a week",
                    "due_day": "Thursday",
                    "playbook_cell": {"id": "instagram.feed.sales"},
                    "selected": True,
                    "week_approved": False,
                    "is_guess": False,
                    "whats_next": {
                        "state": "needs_approval",
                        "label": "Approve this week",
                        "next_action": "Approve plan",
                        "allowed_actions": ["approve_week"],
                    },
                    "variants": three_variants,
                }
            ],
            "first_posts": [],
            "log": [],
            "logs": [],
        },
        "approve": {
            "approved": True,
            "run_id": "run-welcome-e2e-1",
            "owner_id": "u-new-1",
            "status": "approved",
            "current_step": 4,
            "progress_pct": 100,
            "eta_seconds": 0,
            "steps": _mock_steps("completed", "completed", "completed", "completed"),
            "cards": {"site": base_site},
            "similar_businesses": [],
            "audiences": [
                {
                    "id": "aud-1",
                    "name": "Gift buyers",
                    "brief": "Styled mugs.",
                    "channel": "instagram",
                    "cadence": "2 posts a week",
                    "due_day": "Thursday",
                    "playbook_cell": {"id": "instagram.feed.sales"},
                    "selected": True,
                    "week_approved": True,
                    "is_guess": False,
                    "whats_next": {
                        "state": "post_due",
                        "label": "Post due Thursday",
                        "next_action": "Copy and post",
                        "allowed_actions": ["copy_post"],
                    },
                    "variants": three_variants[:1],
                }
            ],
            "first_posts": [],
            "log": [],
            "logs": [],
        },
        "saved_doc": {
            "onboarding": {
                "business_name": "Mountain Pottery Studio",
                "business_type": "products",
                "creator_kind": "art",
                "website_url": "https://mountainpottery.com/",
                "shop_urls": ["https://mountainpottery.com/"],
                "competitors": [
                    {
                        "name": "Desert Ceramics",
                        "url": "https://desertceramics.com",
                        "selected": True,
                    }
                ],
                "crawl_summary": {"price_range": "$24 to $180"},
                "completed": True,
                "completed_at": "2026-12-03T12:00:00Z",
            },
            "preferences": {
                "competitor_entries": [
                    {
                        "name": "Desert Ceramics",
                        "url": "https://desertceramics.com",
                        "selected": True,
                    }
                ]
            },
        },
    }

    runner_code = textwrap.dedent(
        f"""
        import json
        from playwright.sync_api import sync_playwright

        live_server_url = {live_server_url!r}
        viewport_width = {viewport_width}
        MOCK_RUNS = json.loads({json.dumps(mock_runs)!r})
        workspace_store = {{"document": {{}}, "version": 1, "owner_id": "u-new-1"}}
        model_api_called = False
        remaining_runs = 2

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={{"width": viewport_width, "height": 900}})
            page = context.new_page()
            page.on("console", lambda msg: print(f"CONSOLE: {{msg.text}}", flush=True))
            page.on("pageerror", lambda err: print(f"PAGEERROR: {{err}}", flush=True))
            def handle_model(route):
                global model_api_called
                model_api_called = True
                route.abort()

            page.route("*api.meta.ai*", handle_model)
            page.route("*llama.com*", handle_model)

            def handle_route(route):
                global model_api_called, remaining_runs
                try:
                    url = route.request.url
                    method = route.request.method
                    print(f"ROUTE: {{method}} {{url}}", flush=True)

                    is_spend = url.endswith("/api/v1/credits/spend")
                    is_build = url.endswith("/api/v1/onboarding/build")
                    if is_spend and method == "POST":
                        remaining_runs = max(0, remaining_runs - 1)
                        route.fulfill(
                            status=200,
                            content_type="application/json",
                            body=json.dumps({{
                                "balance": remaining_runs,
                                "starting_balance": 3,
                                "enforced": True,
                                "persistent": True,
                                "note": "",
                            }}),
                        )
                        return
                    if is_build and method == "POST":
                        post_data = route.request.post_data_json or {{}}
                        workspace_store["document"]["onboarding"] = {{
                            **post_data,
                            "completed_at": "2026-11-10T12:00:00Z",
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
                                "completed_at": "2026-11-10T12:00:00Z",
                                "workspace": workspace_store,
                            }}),
                        )
                        return

                    if url.endswith("/api/v1/account/me"):
                        route.fulfill(
                            status=200,
                            content_type="application/json",
                            body=json.dumps(
                                {{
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
                                }}
                            ),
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

                    if url.endswith("/api/v1/ingest-storefront") and method == "POST":
                        body = json.loads(route.request.post_data or "{{}}")
                        route.fulfill(
                            status=200,
                            content_type="application/json",
                            body=json.dumps(
                                {{
                                    "business_name": body.get("business_name")
                                    or "Mountain Pottery",
                                    "total_channels": 1,
                                    "total_pages_crawled": 18,
                                    "channels": [
                                        {{
                                            "kind": "own_website",
                                            "url": "https://mountainpottery.com/",
                                            "host": "mountainpottery.com",
                                            "status": "fetched",
                                            "pages_found": 18,
                                        }}
                                    ],
                                    "discovered_catalog_items": [
                                        {{
                                            "url": "https://mountainpottery.com/products/mug",
                                            "title": "Speckled Stoneware Mug",
                                            "bucket": "products",
                                            "price_hint": "$24",
                                        }},
                                        {{
                                            "url": "https://mountainpottery.com/products/vase",
                                            "title": "Kiln-Fired Vase Set",
                                            "bucket": "products",
                                            "price_hint": "$180",
                                        }},
                                        {{
                                            "url": "https://instagram.com/mountainpottery",
                                            "title": "Instagram link",
                                            "bucket": "social",
                                            "price_hint": None,
                                        }},
                                    ],
                                    "detected_price_hints": ["$24", "$180"],
                                    "seller_context": "Mountain Pottery Studio",
                                }}
                            ),
                        )
                        return

                    route.continue_()
                except Exception as route_err:
                    print(f"ROUTE EXCEPTION: {{route_err}}", flush=True)

            page.route("**/api/v1/**", handle_route)

            # 1. Visiting /account as a brand-new signed-in user redirects to /welcome
            def handle_setup_runs(route):
                url = route.request.url
                method = route.request.method
                if url.endswith("/api/v1/setup/runs") and method == "POST":
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(MOCK_RUNS["create"]),
                    )
                    return
                if "/steps/market" in url and method == "POST":
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(MOCK_RUNS["market"]),
                    )
                    return
                if "/steps/posts" in url and method == "POST":
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(MOCK_RUNS["posts"]),
                    )
                    return
                if "/approve-week" in url and method == "POST":
                    workspace_store["document"] = MOCK_RUNS["saved_doc"]
                    workspace_store["version"] += 1
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(MOCK_RUNS["approve"]),
                    )
                    return
                route.fallback()

            page.route("**/api/v1/setup/runs**", handle_setup_runs)

            page.goto(f"{{live_server_url}}/account")
            page.wait_for_selector("#rrStartPanel:not([hidden])", timeout=10000)
            assert "/welcome" in page.url, f"Expected /welcome in url but got {{page.url}}"

            overflow = page.evaluate(
                "document.documentElement.scrollWidth > document.documentElement.clientWidth"
            )
            assert overflow is False, f"Horizontal overflow at {{viewport_width}}px"

            # 2. Step 1: Enter domain and start free site check
            page.fill("#rrWebsiteInput", "mountainpottery.com")
            page.click("#rrStartBtn")
            page.wait_for_selector("#rrSiteCard:visible", timeout=10000)
            site_text = page.locator("#rrSiteCard").inner_text()
            assert "Mountain Pottery Studio" in site_text
            assert "Sarabjit" not in site_text

            # 3. Steps 2 -> 3 -> 4 -> Approve week
            page.click("#rrRunMarketBtn")
            page.wait_for_selector("#rrSimilarSection:visible", timeout=10000)
            assert "desertceramics.com" in page.locator("#rrSimilarSection").inner_text()
            page.click("#rrGoAudiencesBtn")
            page.wait_for_selector("#rrAudiencesGrid:visible", timeout=10000)
            page.click("#rrRunPostsBtn")
            page.wait_for_selector("#rrApproveWeekBtn:visible", timeout=10000)
            page.click("#rrApproveWeekBtn")
            page.wait_for_selector("#rrOpenWorkspaceBtn:visible", timeout=10000)

            # 4. Navigate to home loop (/) and verify user's own data and NO Sarabjit data
            page.click("#rrOpenWorkspaceBtn")
            page.wait_for_url(f"{{live_server_url}}/")
            page.wait_for_timeout(300)

            active_label = page.text_content("#activeWorkspaceLabel") or ""
            assert active_label == "Mountain Pottery Studio", f"Got {{active_label!r}}"
            journey_text = page.text_content("#journey") or ""
            assert "Mountain Pottery Studio" in journey_text
            assert "desertceramics.com" in journey_text
            assert "SikhiArt" not in journey_text
            assert "Ek Onkar" not in journey_text

            # 5. Opening Sample shop (?workspace=sample) shows the Sarabjit sample shop
            page.goto(f"{{live_server_url}}/?workspace=sample", wait_until="domcontentloaded")
            page.wait_for_timeout(200)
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
