"""Offline E2E checks for Profile Next change re-check links on single-post campaigns.

Uses localhost 127.0.0.1 only, the real `/profile#campaigns` page, and real workspace /
campaigns / outcomes routes via `_start_campaign_server` at 375px and 1440px:

1. Uneditable results (matching `tests/test_review_fixes_dec26.py` cases A — a legacy
   result by post id, or a typed result matched only by title with no `post_id`) leave
   both `log_href` and `recheck_href` null on `GET /api/v1/campaigns`. Profile's Next
   change box must NOT synthesize a fallback `[data-next-change-log-link]`.
2. Positive control: a typed `unknown` result attached via exact `post_id` gets a real
   `recheck_href` after the review window, renders `[data-next-change-log-link]` in
   Profile's Next change box, and clicking it reopens `/progress` in Update mode and
   updates the existing record in place.
"""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _load_fixture, _start_campaign_server

CAMPAIGN_ID = "cmp_a1b2c3d4e5f6"
POST_ID = "art-post-1"
TITLE = "Speckled stoneware mug"


def _make_single_posted_doc(outcome: dict[str, Any], *, now: datetime) -> dict[str, Any]:
    """Art fixture with only `art-post-1` posted (past review window) and one outcome."""
    doc = _load_fixture("art")
    research = doc["preferences"]["profile_meta"]["research"]
    research["posts_completed_at"] = (now - timedelta(days=12)).isoformat()
    posted_at = (now - timedelta(days=9)).isoformat()
    for post in research["first_posts"]:
        if post["id"] == POST_ID:
            post["posted"] = True
            post["posted_at"] = posted_at
        else:
            post["posted"] = False
            post["posted_at"] = None
    doc["campaign_posts"] = []
    doc["outcomes"] = [outcome]
    return doc


def test_uneditable_single_post_result_omits_profile_next_change_log_link(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When both log_href and recheck_href are null, Profile Next change renders no log link."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    now = datetime.now(UTC)
    created_at = now - timedelta(days=8)
    base_outcome = {
        "title": TITLE,
        "date": created_at.date().isoformat(),
        "channel": "pinterest",
        "minutes": 20,
        "notes": None,
        "created_at": created_at.isoformat(),
    }
    legacy_outcome = {
        **base_outcome,
        "id": "out-legacy-1",
        "post_id": POST_ID,
        "reach": 140,
        "clicks": 6,
        "orders": 0,
        "revenue": 0.0,
    }
    typed_by_title_outcome = {
        **base_outcome,
        "id": "out-title-1",
        "measured": ["reach", "clicks"],
        "status": "reported",
        "reach": 140,
        "clicks": 6,
        "primary_metric": "orders",
    }

    stores: dict[str, dict[str, Any]] = {
        "u-legacy": {
            "owner_id": "u-legacy",
            "version": 3,
            "document": _make_single_posted_doc(legacy_outcome, now=now),
        },
        "u-title": {
            "owner_id": "u-title",
            "version": 3,
            "document": _make_single_posted_doc(typed_by_title_outcome, now=now),
        },
    }
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=False
    )
    cases = [
        {"label": "legacy-by-id", "uid": "u-legacy"},
        {"label": "typed-by-title", "uid": "u-title"},
    ]
    try:
        proc = subprocess.run(
            [pw_python, "-c", UNEDITABLE_BROWSER, base, CAMPAIGN_ID, json.dumps(cases)],
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )
        assert not live_calls
        assert proc.returncode == 0, (
            f"STDOUT:\n{proc.stdout[-4000:]}\nSTDERR:\n{proc.stderr[-4000:]}"
        )
        assert "UNEDITABLE_RECHECK_OK" in proc.stdout
    finally:
        server.should_exit = True
        thread.join(timeout=5)


UNEDITABLE_BROWSER = r"""
import json
import sys
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

base, campaign_id, raw_cases = sys.argv[1:4]
cases = json.loads(raw_cases)
spurious_links = []

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)
    try:
        for width in (375, 1440):
            for case in cases:
                ctx = browser.new_context(viewport={"width": width, "height": 900})
                ctx.route(
                    "**/*",
                    lambda r: r.continue_() if r.request.url.startswith(base + "/") else r.abort(),
                )
                ctx.add_cookies([{"name": "muse_e2e_user", "value": case["uid"], "url": base}])
                page = ctx.new_page()
                page.set_default_timeout(10000)
                errors = []
                campaign_payloads = []
                workspace_statuses = []
                page.on("pageerror", lambda e: errors.append(str(e)))

                def on_response(resp, payloads=campaign_payloads, ws=workspace_statuses):
                    path = urlsplit(resp.url).path
                    if resp.request.method == "GET" and path == "/api/v1/campaigns":
                        assert resp.status == 200, (case, width, resp.status)
                        payloads.append(resp.json())
                    elif resp.request.method == "GET" and path == "/api/v1/account/workspace":
                        ws.append(resp.status)

                page.on("response", on_response)
                page.goto(base + "/profile#campaigns", wait_until="networkidle", timeout=20000)

                card = page.locator(f'.cw-campaign-card[data-campaign-id="{campaign_id}"]')
                card.wait_for(state="visible", timeout=15000)
                nc = card.locator(f'[data-campaign-next-change="{campaign_id}"]')
                nc.wait_for(state="visible", timeout=15000)

                assert 200 in workspace_statuses, (case, width, workspace_statuses)
                assert campaign_payloads, (case, width)
                views = campaign_payloads[-1].get("campaigns", [])
                view = next(
                    (v for v in views if v.get("campaign", {}).get("id") == campaign_id),
                    None,
                )
                assert view is not None, (case, width, views)
                assert view["drafts_posted"] == 1, (case, width, view)
                assert view["results_logged"] == 1, (case, width, view)
                assert view["next_change"]["kind"] == "measure_next_time", (case, width, view)
                assert view["log_href"] is None, (case, width, view["log_href"])
                assert view["recheck_href"] is None, (case, width, view["recheck_href"])

                assert nc.get_attribute("data-next-change-kind") == "measure_next_time"
                assert card.locator("[data-evidence-log-link]").count() == 0
                assert card.locator("[data-log-draft-result]").count() == 0
                assert card.locator("[data-channel-followup]").count() == 0
                assert view["result_actions"]["art-post-1"]["kind"] == "recorded"
                ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
                assert ov <= 2, f"Horizontal overflow on {case['label']}@{width}: {ov}px"
                assert not errors, (case, width, errors)

                link = nc.locator("[data-next-change-log-link]")
                if link.count() != 0:
                    spurious_links.append(
                        {
                            "case": case["label"],
                            "width": width,
                            "count": link.count(),
                            "href": link.first.get_attribute("href"),
                        }
                    )
                ctx.close()
    finally:
        browser.close()

assert not spurious_links, (
    "Profile Next change rendered fallback [data-next-change-log-link] when both "
    f"log_href and recheck_href were null: {json.dumps(spurious_links)}"
)
print("UNEDITABLE_RECHECK_OK")
"""


def test_typed_unknown_recheck_link_reopens_update_mode_after_review_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Positive control: typed unknown attached by exact post_id reopens Update mode."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    now = datetime.now(UTC)
    created_at = now - timedelta(days=8)
    created_iso = created_at.isoformat()

    def make_unknown_doc() -> dict[str, Any]:
        return _make_single_posted_doc(
            {
                "id": "out-unknown-1",
                "title": TITLE,
                "date": created_at.date().isoformat(),
                "channel": "pinterest",
                "minutes": 20,
                "post_id": POST_ID,
                "campaign_id": CAMPAIGN_ID,
                "measured": [],
                "status": "unknown",
                "primary_metric": "orders",
                "notes": None,
                "created_at": created_iso,
            },
            now=now,
        )

    stores: dict[str, dict[str, Any]] = {
        "u-unknown-375": {
            "owner_id": "u-unknown-375",
            "version": 3,
            "document": make_unknown_doc(),
        },
        "u-unknown-1440": {
            "owner_id": "u-unknown-1440",
            "version": 3,
            "document": make_unknown_doc(),
        },
    }
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=False
    )
    try:
        proc = subprocess.run(
            [
                pw_python,
                "-c",
                POSITIVE_BROWSER,
                base,
                CAMPAIGN_ID,
                POST_ID,
                TITLE,
                created_iso,
            ],
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )
        assert proc.returncode == 0, (
            f"STDOUT:\n{proc.stdout[-4000:]}\nSTDERR:\n{proc.stderr[-4000:]}"
        )
        assert "POSITIVE_RECHECK_OK" in proc.stdout
        assert not live_calls
        for uid in ("u-unknown-375", "u-unknown-1440"):
            rows = stores[uid]["document"]["outcomes"]
            assert len(rows) == 1, (uid, rows)
            row = rows[0]
            assert row["id"] == "out-unknown-1"
            assert row["status"] == "reported"
            assert row["measured"] == ["orders"]
            assert row["orders"] == 3
            assert row["created_at"] == created_iso
            assert row.get("updated_at")
    finally:
        server.should_exit = True
        thread.join(timeout=5)


POSITIVE_BROWSER = r"""
import sys
from urllib.parse import parse_qs, urlsplit
from playwright.sync_api import sync_playwright

base, campaign_id, post_id, title, created_iso = sys.argv[1:6]
ready = '#pgLogForm[data-workspace-loaded="1"]'

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)
    try:
        for width in (375, 1440):
            uid = f"u-unknown-{width}"
            ctx = browser.new_context(viewport={"width": width, "height": 900})
            ctx.route(
                "**/*",
                lambda r: r.continue_() if r.request.url.startswith(base + "/") else r.abort(),
            )
            ctx.add_cookies([{"name": "muse_e2e_user", "value": uid, "url": base}])
            page = ctx.new_page()
            page.set_default_timeout(10000)
            errors = []
            campaign_payloads = []
            workspace_statuses = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            def on_response(resp, payloads=campaign_payloads, ws=workspace_statuses):
                path = urlsplit(resp.url).path
                if resp.request.method == "GET" and path == "/api/v1/campaigns":
                    assert resp.status == 200, (uid, resp.status)
                    payloads.append(resp.json())
                elif resp.request.method == "GET" and path == "/api/v1/account/workspace":
                    ws.append(resp.status)

            page.on("response", on_response)
            page.goto(base + "/profile#campaigns", wait_until="networkidle", timeout=20000)

            card = page.locator(f'.cw-campaign-card[data-campaign-id="{campaign_id}"]')
            card.wait_for(state="visible", timeout=15000)
            nc = card.locator(f'[data-campaign-next-change="{campaign_id}"]')
            nc.wait_for(state="visible", timeout=15000)

            assert 200 in workspace_statuses, (uid, workspace_statuses)
            assert campaign_payloads, uid
            views = campaign_payloads[-1].get("campaigns", [])
            view = next(
                (v for v in views if v.get("campaign", {}).get("id") == campaign_id),
                None,
            )
            assert view is not None, (uid, views)
            assert view["drafts_posted"] == 1
            assert view["results_logged"] == 1
            assert view["next_change"]["kind"] == "measure_next_time"
            assert view["log_href"] is None
            recheck_href = view["recheck_href"]
            assert isinstance(recheck_href, str) and recheck_href.startswith("/progress?"), (
                recheck_href
            )
            q = parse_qs(urlsplit(recheck_href).query)
            assert q.get("post") == [post_id], q
            assert q.get("campaign") == [campaign_id], q

            link = nc.locator("[data-next-change-log-link]")
            assert link.count() == 1 and link.is_visible(), (uid, link.count())
            assert link.get_attribute("href") == recheck_href
            edit = card.locator(f'[data-log-draft-result="{post_id}"]')
            assert edit.inner_text() == "Update result"
            assert edit.get_attribute("href") == recheck_href
            followup = card.locator('[data-channel-followup="pinterest"]')
            assert followup.get_attribute("href") == recheck_href
            box = link.bounding_box()
            assert box is not None and box["height"] >= 44, (uid, box)
            ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
            assert ov <= 2, f"Horizontal overflow on profile@{width}: {ov}px"

            link.click()
            page.wait_for_selector(ready, timeout=15000)
            assert page.locator("#pgLogModal").evaluate("d => d.open") is True
            assert page.locator("#pgModalTitle").inner_text().strip() == "Update your result"
            assert page.locator("#pgSubmitBtn").inner_text().strip() == "Update result"
            assert not page.is_disabled("#pgSubmitBtn")
            assert page.locator("#pgFormError").is_hidden()
            assert page.input_value("#pgFormTitle") == title
            assert page.locator("#pgFormTitle").evaluate("el => el.readOnly") is True
            assert page.get_attribute("#pgGoalCount", "data-goal-field") == "orders"
            assert page.input_value("#pgGoalCount") == ""
            assert not page.is_disabled("#pgChoiceUnknown")
            ov_modal = page.evaluate(
                "() => document.documentElement.scrollWidth - window.innerWidth"
            )
            assert ov_modal <= 2, f"Horizontal overflow on progress@{width}: {ov_modal}px"

            page.fill("#pgGoalCount", "3")
            with page.expect_response(
                lambda r: r.url == base + "/api/v1/outcomes" and r.request.method == "POST",
                timeout=10000,
            ) as resp_info:
                page.click("#pgSubmitBtn")
            resp = resp_info.value
            assert resp.status == 200, resp.text()
            body = resp.request.post_data_json
            assert body["request_id"]
            assert body["previous_result_id"] == "out-unknown-1"
            assert body["previous_updated_at"] == created_iso
            saved = resp.json()["outcome"]
            assert saved["id"] == "out-unknown-1"
            assert saved["status"] == "reported"
            assert saved["measured"] == ["orders"]
            assert saved["orders"] == 3
            page.wait_for_selector("#pgLogModal", state="hidden", timeout=10000)
            assert page.locator(".pg-timeline-item").count() == 1
            assert not errors, (uid, errors)
            ctx.close()
    finally:
        browser.close()

print("POSITIVE_RECHECK_OK")
"""
