# ruff: noqa: E501  (embedded Playwright script)
"""Real-browser E2E test for per-site Remove on Profile's 'Sites you watch' at 375 and 1440 px."""

from __future__ import annotations

import asyncio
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
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "campaigns"


def _services_doc_with_watchlist() -> dict[str, Any]:
    doc = json.loads((FIXTURES_DIR / "services.json").read_text(encoding="utf-8"))
    doc["onboarding"]["competitors"] = [
        {
            "name": "Brightpath Consulting",
            "url": "https://brightpath.test/",
            "reason": "Fractional B2B peers",
            "selected": True,
        },
        {
            "name": "Demand Curve",
            "url": "https://demandcurve.test",
            "reason": "Growth advisory",
            "selected": True,
        },
    ]
    doc["preferences"]["competitor_entries"] = [
        {
            "name": "Brightpath Consulting",
            "url": "https://brightpath.test/",
            "role": "similar_audience",
            "rationale": "Strong case studies",
            "selected": True,
        },
        {
            "name": "Demand Curve",
            "url": "https://demandcurve.test",
            "role": "price_reference",
            "rationale": "Growth playbooks",
            "selected": True,
        },
    ]
    doc["preferences"]["competitor_checks"] = {
        "https://brightpath.test": {
            "url": "https://brightpath.test/",
            "status": "changed",
            "checked_at": "2026-12-30T10:00:00Z",
        },
        "https://demandcurve.test": {
            "url": "https://demandcurve.test",
            "status": "unchanged",
            "checked_at": "2026-12-30T10:00:00Z",
        },
    }
    doc["briefs"] = {
        "https://brightpath.test/": {
            "summary": "Brightpath publishes detailed B2B pipeline teardowns.",
            "key_findings": ["Weekly LinkedIn teardowns"],
            "recommended_moves": ["Share one concrete pipeline fix"],
        }
    }
    return doc


def test_profile_per_site_remove_e2e_375_and_1440(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify per-site Remove on /profile#competitors at 375px and 1440px, server check deletion,
    empty state, error recovery, and account-switch race safety."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    doc_375 = _services_doc_with_watchlist()
    doc_1440 = _services_doc_with_watchlist()
    doc_b = _services_doc_with_watchlist()
    doc_b["onboarding"]["business_name"] = "Cedar Studio"
    doc_b["onboarding"]["competitors"] = [
        {
            "name": "Oak Workshop",
            "url": "https://oakworkshop.test",
            "reason": "Handmade ceramics",
            "selected": True,
        }
    ]
    doc_b["preferences"]["competitor_entries"] = [
        {
            "name": "Oak Workshop",
            "url": "https://oakworkshop.test",
            "role": "similar_audience",
            "rationale": "Local ceramic studio",
            "selected": True,
        }
    ]
    doc_b["preferences"]["competitor_checks"] = {}

    stores: dict[str, dict[str, Any]] = {
        "u-rm-375": {"document": copy.deepcopy(doc_375), "version": 5, "owner_id": "u-rm-375"},
        "u-rm-1440": {"document": copy.deepcopy(doc_1440), "version": 5, "owner_id": "u-rm-1440"},
        "u-rm-race-a": {
            "document": copy.deepcopy(doc_375),
            "version": 5,
            "owner_id": "u-rm-race-a",
        },
        "u-rm-race-b": {"document": copy.deepcopy(doc_b), "version": 5, "owner_id": "u-rm-race-b"},
    }

    forgotten_calls: list[tuple[str, list[str]]] = []

    async def fake_forget(user_id: str, site_urls: list[str]) -> bool:
        forgotten_calls.append((user_id, list(site_urls)))
        return True

    monkeypatch.setattr(watchlist_store, "forget_sites", fake_forget)

    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=[], research_live=True
    )

    # Wrap intel.save_workspace to inject a controllable failure or delay for error/race tests.
    orig_intel_save = intel.save_workspace
    fail_once = {"enabled": False}
    delay_user = {"uid": ""}

    async def wrapped_intel_save(
        session: Any, doc: dict[str, Any], expected_version: Any = None, expected_owner: Any = None
    ) -> dict[str, Any]:
        if fail_once["enabled"]:
            fail_once["enabled"] = False
            raise HTTPException(status_code=503, detail="Temporary storage hiccup. Try again.")
        if delay_user["uid"] and session.user_id == delay_user["uid"]:
            await asyncio.sleep(0.45)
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

        def run_viewport(pw, uid, width, height, test_empty=False):
            browser = pw.chromium.launch()
            ctx = browser.new_context(viewport={{"width": width, "height": height}})
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

            page.goto(f"{{BASE}}/profile#competitors", wait_until="networkidle")
            page.wait_for_selector("#pfCompList .pf-comp-card", timeout=20000)

            assert page.locator("#pfCompList .pf-comp-card").count() == 2
            overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            assert overflow <= 1, f"Horizontal overflow at {{width}}px: {{overflow}}"

            bright_card = page.locator("#pfCompList .pf-comp-card", has_text="Brightpath Consulting")
            rm_btn = bright_card.locator(".pf-comp-remove-btn")
            assert rm_btn.is_visible()
            assert rm_btn.get_attribute("aria-label") == "Remove Brightpath Consulting from watchlist"
            box = rm_btn.bounding_box()
            assert box and box["height"] >= 43.5, f"Touch target too small at {{width}}px: {{box}}"

            # Open the brief first so we confirm removing closes/clears openBriefKey cleanly.
            bright_card.locator("button", has_text="View analysis").click()
            assert bright_card.locator(".pf-brief-panel").is_visible()

            rm_btn.click()
            page.wait_for_function(
                "() => document.querySelectorAll('#pfCompList .pf-comp-card').length === 1",
                timeout=15000,
            )
            status_text = page.locator("#pfCompStatus").inner_text()
            assert "Removed Brightpath Consulting from your watchlist." in status_text
            assert "Demand Curve" in page.locator("#pfCompList").inner_text()
            assert "Brightpath Consulting" not in page.locator("#pfCompList").inner_text()

            # Survives reload
            page.reload(wait_until="networkidle")
            page.wait_for_selector("#pfCompList .pf-comp-card", timeout=20000)
            assert page.locator("#pfCompList .pf-comp-card").count() == 1
            assert "Demand Curve" in page.locator("#pfCompList").inner_text()

            if test_empty:
                # Remove the last site -> empty state renders
                last_rm = page.locator("#pfCompList .pf-comp-card .pf-comp-remove-btn").first
                last_rm.click()
                page.wait_for_selector("#pfCompEmpty", state="visible", timeout=15000)
                assert page.locator("#pfCompList").is_hidden()

            assert errors == [], f"Console/page errors at {{width}}px: {{errors}}"
            browser.close()

        with sync_playwright() as pw:
            run_viewport(pw, "u-rm-375", 375, 812, test_empty=True)
            run_viewport(pw, "u-rm-1440", 1440, 900, test_empty=False)

        print("PROFILE_REMOVE_VIEWPORTS_OK")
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
        assert "PROFILE_REMOVE_VIEWPORTS_OK" in proc.stdout

        # Server state checks for both viewports
        assert stores["u-rm-375"]["document"]["onboarding"]["competitors"] == []
        assert stores["u-rm-375"]["document"]["preferences"]["competitor_checks"] == {}
        assert "https://brightpath.test/" in stores["u-rm-375"]["document"]["briefs"]
        assert list(stores["u-rm-1440"]["document"]["preferences"]["competitor_checks"].keys()) == [
            "https://demandcurve.test"
        ]
        assert ("u-rm-375", ["https://brightpath.test"]) in forgotten_calls
        assert ("u-rm-375", ["https://demandcurve.test"]) in forgotten_calls
        assert ("u-rm-1440", ["https://brightpath.test"]) in forgotten_calls

        # Error recovery + account-switch race test
        fail_once["enabled"] = True
        delay_user["uid"] = "u-rm-race-a"

        race_script = with_cpu_throttle(
            f"""
            from playwright.sync_api import sync_playwright

            BASE = {base!r}

            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                ctx = browser.new_context(viewport={{"width": 1280, "height": 860}})
                ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-rm-race-a", "url": BASE}}])
                page = ctx.new_page()
                page.goto(f"{{BASE}}/profile#competitors", wait_until="networkidle")
                page.wait_for_selector("#pfCompList .pf-comp-card", timeout=20000)

                # 1. Server 503 failure keeps card, re-enables Remove button, shows error banner.
                first_rm = page.locator("#pfCompList .pf-comp-card", has_text="Brightpath Consulting").locator(".pf-comp-remove-btn")
                first_rm.click()
                page.wait_for_selector("#pfCompStatus.is-error", state="visible", timeout=15000)
                assert "Temporary storage hiccup" in page.locator("#pfCompStatus").inner_text()
                assert page.locator("#pfCompList .pf-comp-card").count() == 2
                assert not first_rm.is_disabled()
                assert first_rm.inner_text().strip() == "Remove"

                # 2. Account switch while remove is in flight (delayed 450ms on server for u-rm-race-a).
                with page.expect_request("**/api/v1/competitors/saved/remove"):
                    first_rm.click()
                # Let Account A's request enter the server handler before switching cookies.
                page.wait_for_timeout(120)
                ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-rm-race-b", "url": BASE}}])
                page.evaluate("window.museAccount && window.museAccount.refresh()")
                page.wait_for_function(
                    "() => (document.querySelector('#pfCompList')?.innerText || '').includes('Oak Workshop')",
                    timeout=15000,
                )
                # Wait past the 450ms delayed response from Account A's remove request.
                page.wait_for_timeout(750)
                # Trigger an add-site save on Account B (which merges into in-memory workspaceDoc
                # and re-renders) to prove Account A's late response never poisoned Account B.
                page.locator("#pfAddCompInput").fill("https://maplecraft.test")
                page.locator("#pfAddCompBtn").click()
                page.wait_for_function(
                    "() => (document.querySelector('#pfCompList')?.innerText || '').includes('maplecraft.test')",
                    timeout=15000,
                )
                list_text = page.locator("#pfCompList").inner_text()
                assert "Oak Workshop" in list_text
                assert "maplecraft.test" in list_text
                assert "Demand Curve" not in list_text
                assert "Brightpath Consulting" not in list_text
                status_el = page.locator("#pfCompStatus")
                if status_el.is_visible():
                    assert "Brightpath Consulting" not in status_el.inner_text()
                browser.close()

            print("PROFILE_REMOVE_RACE_OK")
            """
        )

        proc2 = subprocess.run(
            [pw_python, "-c", race_script],
            capture_output=True,
            text=True,
            check=False,
            timeout=90,
        )
        assert proc2.returncode == 0, f"STDOUT:\n{proc2.stdout}\nSTDERR:\n{proc2.stderr}"
        assert "PROFILE_REMOVE_RACE_OK" in proc2.stdout
        # Prove Account A's remove genuinely completed with 200 on the server while Account B stayed isolated.
        assert [
            c["name"] for c in stores["u-rm-race-a"]["document"]["onboarding"]["competitors"]
        ] == ["Demand Curve"]
        # Account B's watchlist contains only Account B's own sites (never Account A's Demand Curve).
        assert [
            c["name"] for c in stores["u-rm-race-b"]["document"]["onboarding"]["competitors"]
        ] == ["Oak Workshop", "maplecraft.test"]
    finally:
        server.should_exit = True
        thread.join(timeout=2)
