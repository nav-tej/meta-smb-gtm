# ruff: noqa: E501  (embedded Playwright script)
"""Real-browser E2E tests for removing saved watched sites from Setup's Market screen (/welcome)."""

from __future__ import annotations

import copy
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi import HTTPException

from src.api import intel
from src.services import watchlist_store
from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _start_campaign_server

REPO_ROOT = Path(__file__).resolve().parents[1]
STATIC = REPO_ROOT / "src" / "api" / "static"
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "campaigns"


def _market_workspace_doc() -> dict[str, Any]:
    doc = json.loads((FIXTURES_DIR / "services.json").read_text(encoding="utf-8"))
    # Start fresh before Continue has saved any similar businesses.
    doc["onboarding"]["competitors"] = []
    doc["onboarding"]["completed_at"] = None
    doc["preferences"]["competitor_entries"] = []
    doc["preferences"]["competitor_checks"] = {}
    doc["preferences"]["profile_meta"]["research"] = {
        "market_completed_at": "2027-01-01T10:00:00Z",
        "offer": {
            "title": "Fractional GTM advisory",
            "bullets": [
                {
                    "text": "Messaging and pipeline sprints for B2B founders",
                    "source_url": "https://northstar.test/services",
                }
            ],
        },
        "buyer_searches": [
            {
                "phrase": "fractional head of marketing B2B",
                "why": "Seed-stage founders looking for part-time GTM leadership.",
            }
        ],
        "similar_businesses": [
            {
                "id": "sim-alpha",
                "name": "Peer Alpha",
                "domain": "peeralpha.test",
                "url": "https://peeralpha.test",
                "why_similar": "Fractional B2B marketing peers.",
                "verified": True,
            },
            {
                "id": "sim-beta",
                "name": "Peer Beta",
                "domain": "peerbeta.test",
                "url": "https://peerbeta.test",
                "why_similar": "B2B demand consultancy.",
                "verified": True,
            },
            {
                "id": "sim-gamma",
                "name": "Peer Gamma",
                "domain": "peergamma.test",
                "url": "https://peergamma.test",
                "why_similar": "Growth sprint agency.",
                "verified": True,
            },
        ],
        "audiences": [
            {
                "id": "aud-1",
                "name": "Seed-stage B2B founders",
                "who_they_are": "Founders selling their first annual contracts.",
                "where_they_spend_time": ["LinkedIn"],
            }
        ],
        "presets": {},
    }
    return doc


def test_setup_market_remove_static_pins() -> None:
    index_html = (STATIC / "index.html").read_text(encoding="utf-8")
    welcome_html = (STATIC / "welcome.html").read_text(encoding="utf-8")
    welcome_js = (STATIC / "welcome.js").read_text(encoding="utf-8")
    assert "welcome.js?v=20270101-mr1" in index_html
    assert "welcome.js?v=20270101-mr1" in welcome_html
    assert "\u2014" not in welcome_html
    assert "removeMarketCompetitors" in welcome_js
    assert "hydrateSimilarWatchFlags" in welcome_js


def test_setup_market_not_similar_and_uncheck_remove_saved_sites_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Setup's Market screen:
    1. 'Not similar' before Continue dismisses locally with zero remove requests.
    2. Continue saves checked sites; going Back and clicking 'Not similar' removes the saved site
       on the server and triggers watchlist_store.forget_sites.
    3. Reloading /welcome recognizes already-saved sites; unchecking 'Watch for changes (free)'
       and clicking Continue removes them on the server and triggers forget_sites.
    4. Server 503 during 'Not similar' or uncheck+Continue surfaces #wkMarketError and never
       silently dismisses the card or advances past Market.
    """
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    doc_main = _market_workspace_doc()
    doc_err = _market_workspace_doc()
    doc_err["onboarding"]["competitors"] = [
        {
            "name": "Peer Alpha",
            "url": "https://peeralpha.test",
            "selected": True,
        },
        {
            "name": "Peer Beta",
            "url": "https://peerbeta.test",
            "selected": True,
        },
    ]
    doc_err["preferences"]["competitor_entries"] = copy.deepcopy(
        doc_err["onboarding"]["competitors"]
    )

    stores: dict[str, dict[str, Any]] = {
        "u-mkt-1": {"document": copy.deepcopy(doc_main), "version": 4, "owner_id": "u-mkt-1"},
        "u-mkt-err": {"document": copy.deepcopy(doc_err), "version": 4, "owner_id": "u-mkt-err"},
    }

    forgotten: list[tuple[str, list[str]]] = []

    async def fake_forget(user_id: str, site_urls: list[str]) -> bool:
        forgotten.append((user_id, list(site_urls)))
        return True

    monkeypatch.setattr(watchlist_store, "forget_sites", fake_forget)

    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=[], research_live=True
    )

    orig_intel_save = intel.save_workspace
    fail_user = {"uid": ""}

    async def wrapped_intel_save(
        session: Any, doc: dict[str, Any], expected_version: Any = None, expected_owner: Any = None
    ) -> dict[str, Any]:
        if fail_user["uid"] and session.user_id == fail_user["uid"]:
            raise HTTPException(status_code=503, detail="Watchlist storage busy. Try again.")
        return await orig_intel_save(
            session,
            doc,
            expected_version=expected_version,
            expected_owner=expected_owner,
        )

    monkeypatch.setattr(intel, "save_workspace", wrapped_intel_save)

    from tests.e2e_helpers import with_cpu_throttle

    script = with_cpu_throttle(
        f"""
        from playwright.sync_api import sync_playwright

        BASE = {base!r}

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            ctx = browser.new_context(viewport={{"width": 1280, "height": 900}})
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-mkt-1", "url": BASE}}])
            page = ctx.new_page()
            remove_requests = []
            page.on(
                "request",
                lambda r: remove_requests.append(r.url)
                if "/api/v1/competitors/saved/remove" in r.url
                else None,
            )

            page.goto(f"{{BASE}}/welcome", wait_until="networkidle")
            # Navigate from Profile to saved Market screen (0 Muse calls).
            page.wait_for_selector("#wkRailSteps button[data-rail-target='market']:not([disabled])", timeout=20000)
            page.locator("#wkRailSteps button[data-rail-target='market']").click()
            page.wait_for_selector("#wkSimilarGrid .wk-similar-card", timeout=15000)
            assert page.locator("#wkSimilarGrid .wk-similar-card").count() == 3

            # 1. Click 'Not similar' on Peer Gamma BEFORE Continue -> local dismiss, 0 remove calls.
            gamma = page.locator("#wkSimilarGrid .wk-similar-card[data-similar-id='sim-gamma']")
            gamma.locator("button[data-card-action='not_me']").click()
            assert page.locator("#wkSimilarGrid .wk-similar-card").count() == 2
            assert remove_requests == []

            # 2. Press Continue -> saves Peer Alpha and Peer Beta, moves to Audiences.
            page.locator("#wkToAudiencesBtn").click()
            page.wait_for_selector("#wkScreenAudiences:not([hidden])", timeout=15000)

            # Go Back to Market, click 'Not similar' on saved Peer Alpha -> removes on server.
            page.locator("#wkAudiencesBackBtn").click()
            page.wait_for_selector("#wkScreenMarket:not([hidden])", timeout=15000)
            alpha = page.locator("#wkSimilarGrid .wk-similar-card[data-similar-id='sim-alpha']")
            alpha.locator("button[data-card-action='not_me']").click()
            page.wait_for_function(
                "() => !document.querySelector(\\\"#wkSimilarGrid .wk-similar-card[data-similar-id='sim-alpha']\\\")",
                timeout=15000,
            )
            assert len(remove_requests) == 1

            # 3. Reload /welcome -> jump to Market -> Peer Beta is hydrated as saved & checked.
            # Uncheck 'Watch for changes (free)' on Peer Beta and press Continue -> removes on server.
            page.reload(wait_until="networkidle")
            page.wait_for_selector("#wkRailSteps button[data-rail-target='market']:not([disabled])", timeout=20000)
            page.locator("#wkRailSteps button[data-rail-target='market']").click()
            page.wait_for_selector("#wkSimilarGrid .wk-similar-card[data-similar-id='sim-beta']", timeout=15000)
            beta_box = page.locator("input[data-watch-similar='sim-beta']")
            assert beta_box.is_checked()
            beta_box.uncheck()
            page.locator("#wkToAudiencesBtn").click()
            page.wait_for_selector("#wkScreenAudiences:not([hidden])", timeout=15000)
            assert len(remove_requests) == 2

            browser.close()
        print("SETUP_MARKET_REMOVE_FLOW_OK")
        """
    )

    err_script = with_cpu_throttle(
        f"""
        from playwright.sync_api import sync_playwright

        BASE = {base!r}

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            ctx = browser.new_context(viewport={{"width": 1280, "height": 900}})
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-mkt-err", "url": BASE}}])
            page = ctx.new_page()

            page.goto(f"{{BASE}}/welcome", wait_until="networkidle")
            page.wait_for_selector("#wkRailSteps button[data-rail-target='market']:not([disabled])", timeout=20000)
            page.locator("#wkRailSteps button[data-rail-target='market']").click()
            page.wait_for_selector("#wkSimilarGrid .wk-similar-card[data-similar-id='sim-alpha']", timeout=15000)

            # 4. Failing remove on 'Not similar' keeps card, re-enables button, shows error.
            alpha = page.locator("#wkSimilarGrid .wk-similar-card[data-similar-id='sim-alpha']")
            alpha_btn = alpha.locator("button[data-card-action='not_me']")
            alpha_btn.click()
            page.wait_for_selector("#wkMarketError:not([hidden])", timeout=15000)
            assert "Watchlist storage busy" in page.locator("#wkMarketError").inner_text()
            assert alpha.is_visible()
            assert not alpha_btn.is_disabled()
            assert alpha_btn.inner_text().strip() == "Not similar"

            # 5. Failing remove on uncheck + Continue stays on Market and shows error.
            page.locator("input[data-watch-similar='sim-beta']").uncheck()
            page.locator("#wkToAudiencesBtn").click()
            page.wait_for_selector("#wkMarketError:not([hidden])", timeout=15000)
            assert "Watchlist storage busy" in page.locator("#wkMarketError").inner_text()
            assert page.locator("#wkScreenMarket").is_visible()
            assert page.locator("#wkScreenAudiences").is_hidden()

            browser.close()
        print("SETUP_MARKET_REMOVE_ERR_OK")
        """
    )

    try:
        proc = subprocess.run(
            [pw_python, "-c", script],
            capture_output=True,
            text=True,
            check=False,
            timeout=90,
        )
        assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        assert "SETUP_MARKET_REMOVE_FLOW_OK" in proc.stdout

        # Both Peer Alpha (via 'Not similar') and Peer Beta (via uncheck + Continue) removed on server.
        assert stores["u-mkt-1"]["document"]["onboarding"]["competitors"] == []
        assert stores["u-mkt-1"]["document"]["preferences"]["competitor_entries"] == []
        assert ("u-mkt-1", ["https://peeralpha.test"]) in forgotten
        assert ("u-mkt-1", ["https://peerbeta.test"]) in forgotten

        # Error recovery run
        fail_user["uid"] = "u-mkt-err"
        proc2 = subprocess.run(
            [pw_python, "-c", err_script],
            capture_output=True,
            text=True,
            check=False,
            timeout=90,
        )
        assert proc2.returncode == 0, f"STDOUT:\n{proc2.stdout}\nSTDERR:\n{proc2.stderr}"
        assert "SETUP_MARKET_REMOVE_ERR_OK" in proc2.stdout
        assert len(stores["u-mkt-err"]["document"]["onboarding"]["competitors"]) == 2
    finally:
        server.should_exit = True
        thread.join(timeout=2)
