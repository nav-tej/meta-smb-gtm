# ruff: noqa: E501  (embedded Playwright scripts)
"""Dec 29 polish & hardening E2E tests on 127.0.0.1.

Verifies:
- Create's "Last result" evidence line says "copy sold" / "copies sold" for an author
  (`creator_kind == "books"`) and "order" / "orders" for non-author sellers.
- On Results (`/progress`), a transient `/api/v1/account/me` error while `#pgLogModal` is open
  preserves the seller's typed values and shows an inline warning instead of wiping and closing
  the dialog, while an actual sign-out still closes and clears the dialog immediately.
"""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from src.models.campaigns import CampaignCreateRequest
from src.services import campaigns
from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _load_fixture, _start_campaign_server


def _run_pw(
    monkeypatch: pytest.MonkeyPatch, stores: dict[str, Any], script: str, *args: str
) -> dict:
    python = _find_playwright_python()
    if python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(monkeypatch, stores, live_calls=live_calls)
    try:
        proc = subprocess.run(
            [python, "-c", script, base, *args],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        assert proc.returncode == 0, proc.stdout[-4000:] + proc.stderr[-4000:]
        assert not live_calls
        return json.loads(proc.stdout.strip().splitlines()[-1])
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def _setup_campaign_with_order_result(fixture_name: str, count: int) -> tuple[dict[str, Any], str]:
    doc = _load_fixture(fixture_name)
    now = datetime.now(UTC)
    aud_id = doc["preferences"]["profile_meta"]["research"]["audiences"][0]["id"]
    doc, cmp, _ = campaigns.create(
        doc,
        CampaignCreateRequest(
            audience_id=aud_id,
            channel="instagram",
            goal="sales",
            request_id=f"req-cmp-{fixture_name}",
        ),
        now=now - timedelta(days=5),
    )
    doc, post, _ = campaigns.create_post(
        doc, cmp.id, f"req-post-{fixture_name}", now=now - timedelta(days=5)
    )
    doc, _, _ = campaigns.update_post(
        doc,
        cmp.id,
        post["id"],
        {"status": "posted"},
        now=now - timedelta(days=4),
    )
    doc["outcomes"] = [
        {
            "id": f"out-{fixture_name}-1",
            "title": "Launch post",
            "date": (now - timedelta(days=2)).date().isoformat(),
            "channel": "instagram_feed",
            "minutes": 15,
            "orders": count,
            "measured": ["orders"],
            "status": "reported",
            "post_id": post["id"],
            "campaign_id": cmp.id,
            "primary_metric": "orders",
            "created_at": (now - timedelta(days=2)).isoformat(),
        }
    ]
    return doc, cmp.id


def test_create_last_result_says_copies_sold_for_author_and_orders_for_art_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    author_doc, author_cmp = _setup_campaign_with_order_result("author", 2)
    art_doc, art_cmp = _setup_campaign_with_order_result("art", 2)
    stores = {
        "author": {"owner_id": "author", "version": 1, "document": author_doc},
        "artist": {"owner_id": "artist", "version": 1, "document": art_doc},
    }
    script = r"""
import json, sys
from playwright.sync_api import sync_playwright

base, author_cmp, art_cmp = sys.argv[1], sys.argv[2], sys.argv[3]
out = {}
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    try:
        for owner, cid in (("author", author_cmp), ("artist", art_cmp)):
            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base + "/") else r.abort())
            ctx.add_cookies([{"name": "muse_e2e_user", "value": owner, "url": base}])
            ctx.add_init_script(
                "try { localStorage.setItem('muse.autoimport.tried.v1:" + owner + "', 'today,create'); } catch (_) {}"
            )
            page = ctx.new_page()
            page.set_default_timeout(15000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{base}/today?from=campaign&campaign={cid}", wait_until="networkidle")
            page.wait_for_selector("[data-evidence-last-result]", state="visible")
            out[owner] = {
                "text": page.locator("[data-evidence-last-result]").inner_text().strip(),
                "errors": errors,
            }
            ctx.close()
    finally:
        browser.close()
print(json.dumps(out))
"""
    res = _run_pw(monkeypatch, stores, script, author_cmp, art_cmp)
    assert res["author"]["errors"] == []
    assert res["artist"]["errors"] == []
    assert "2 copies sold" in res["author"]["text"]
    assert "2 orders" not in res["author"]["text"]
    assert "2 orders" in res["artist"]["text"]


def test_results_modal_survives_transient_me_error_and_closes_on_signout_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doc = _load_fixture("services")
    doc["outcomes"] = []
    stores = {"seller": {"owner_id": "seller", "version": 1, "document": doc}}
    script = r"""
import json, sys
from playwright.sync_api import sync_playwright

base = sys.argv[1]
mode = {"me": "ok"}

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    try:
        ctx = browser.new_context(viewport={"width": 375, "height": 900})
        def route_handler(route):
            url = route.request.url
            if not url.startswith(base + "/"):
                route.abort()
                return
            if url.endswith("/api/v1/account/me"):
                if mode["me"] == "error":
                    route.fulfill(status=503, content_type="application/json", body='{"detail":"Temporary outage"}')
                    return
                if mode["me"] == "signed_out":
                    route.fulfill(status=200, content_type="application/json", body='{"configured":true,"user":null}')
                    return
            route.continue_()

        ctx.route("**/*", route_handler)
        ctx.add_cookies([{"name": "muse_e2e_user", "value": "seller", "url": base}])
        page = ctx.new_page()
        page.set_default_timeout(15000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{base}/progress", wait_until="networkidle")
        page.click("#pgOpenLogBtn")
        page.wait_for_selector('#pgLogForm[data-workspace-loaded="1"]', state="visible")
        page.fill("#pgGoalCount", "4")
        page.fill("#pgFormNotes", "Keep this note safe")

        # 1. Transient /api/v1/account/me 503 failure must keep modal open and preserve inputs.
        mode["me"] = "error"
        page.evaluate("() => window.museAccount.refresh().catch(() => null)")
        page.wait_for_timeout(400)
        after_err = {
            "open": page.evaluate("() => document.getElementById('pgLogModal').open"),
            "count": page.locator("#pgGoalCount").input_value(),
            "notes": page.locator("#pgFormNotes").input_value(),
            "error_text": page.locator("#pgFormError").inner_text().strip(),
        }

        # 2. Actual sign-out must still close the modal and clear inputs immediately.
        mode["me"] = "signed_out"
        page.evaluate("() => window.museAccount.refresh().catch(() => null)")
        page.wait_for_timeout(400)
        after_signout = {
            "open": page.evaluate("() => document.getElementById('pgLogModal').open"),
            "count": page.locator("#pgGoalCount").input_value(),
            "notes": page.locator("#pgFormNotes").input_value(),
        }
        ctx.close()
    finally:
        browser.close()
print(json.dumps({"after_err": after_err, "after_signout": after_signout, "errors": errors}))
"""
    res = _run_pw(monkeypatch, stores, script)
    assert res["errors"] == []
    assert res["after_err"]["open"] is True
    assert res["after_err"]["count"] == "4"
    assert res["after_err"]["notes"] == "Keep this note safe"
    assert "Reload before saving" in res["after_err"]["error_text"]
    assert res["after_signout"]["open"] is False
    assert res["after_signout"]["count"] == ""
    assert res["after_signout"]["notes"] == ""
