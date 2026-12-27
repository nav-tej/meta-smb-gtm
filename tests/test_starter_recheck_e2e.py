"""Offline mobile and desktop regression for revisiting a saved starter result from Home.

Proves Home -> an existing saved starter result marked unknown -> correction to zero ->
reopening the same answer with its original signup question even after setup changed to sales.
"""

from __future__ import annotations

import json
import subprocess
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from src.models.starter_posts import StarterPostRequest
from src.services import starter_posts
from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _load_fixture, _start_campaign_server

FLOW_ID = "flowrecheck01"
TITLE = "Weekly Studio Note"
CHANNEL = "email"
WIDTHS = (375, 1440)


def _stores(now: datetime) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """One account per viewport: starter past review window and fresh sales setup."""
    posted_at = now - timedelta(days=10)
    created_at = now - timedelta(days=9)
    base_onboarding = {**deepcopy(_load_fixture("art")["onboarding"]), "goal": "sales"}
    stores: dict[str, dict[str, Any]] = {}
    cases: dict[str, dict[str, Any]] = {}
    for width in WIDTHS:
        uid = f"starter-recheck-{width}"
        prior_id = f"prior-starter-{width}"
        doc: dict[str, Any] = {
            "onboarding": deepcopy(base_onboarding),
            "preferences": {"memory_entries": []},
        }
        doc, post, _ = starter_posts.with_post(
            doc,
            StarterPostRequest(flow_id=FLOW_ID, title=TITLE, channel=CHANNEL),
            posted_at,
        )
        pid = str(post["id"])
        doc["outcomes"] = [
            {
                "id": prior_id,
                "post_id": pid,
                "title": TITLE,
                "channel": CHANNEL,
                "date": created_at.date().isoformat(),
                "minutes": 15,
                "status": "unknown",
                "measured": [],
                "primary_metric": "signups",
                "created_at": created_at.isoformat(),
            }
        ]
        stores[uid] = {"owner_id": uid, "version": 3, "document": doc}
        cases[str(width)] = {
            "owner": uid,
            "post_id": pid,
            "prior_id": prior_id,
            "created_at": created_at.isoformat(),
            "title": TITLE,
            "channel": CHANNEL,
        }
    return stores, cases


def test_home_recheck_starter_unknown_to_zero_keeps_original_question(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Home recheck updates an unknown signup starter to 0 and reopens with the signup question."""
    python = _find_playwright_python()
    if python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    now = datetime.now(UTC)
    stores, cases = _stores(now)
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(monkeypatch, stores, live_calls=live_calls)
    try:
        proc = subprocess.run(
            [python, "-c", BROWSER, base, json.dumps(cases)],
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert "STARTER_RECHECK_OK" in proc.stdout, proc.stdout + proc.stderr
        assert live_calls == [], f"Crawls or model calls: {live_calls}"
        for width in WIDTHS:
            case = cases[str(width)]
            doc = stores[case["owner"]]["document"]
            assert doc["onboarding"]["goal"] == "sales"
            assert [p["id"] for p in doc["starter_posts"]] == [case["post_id"]]
            assert len(doc["outcomes"]) == 1, doc["outcomes"]
            (row,) = doc["outcomes"]
            assert row["id"] == case["prior_id"]
            assert row["post_id"] == case["post_id"]
            assert row["status"] == "reported"
            assert row["measured"] == ["signups"]
            assert row["signups"] == 0
            assert row["primary_metric"] == "signups"
            assert row.get("orders") is None
            assert row.get("campaign_id") is None
            assert row.get("starter_goal") is None
            assert row["created_at"] == case["created_at"]
            assert row.get("updated_at")
    finally:
        server.should_exit = True
        thread.join(timeout=5)


BROWSER = r"""
import json
import sys
from urllib.parse import parse_qs, urlsplit
from playwright.sync_api import sync_playwright

base = sys.argv[1]
cases = json.loads(sys.argv[2])
ready = '#pgLogForm[data-workspace-loaded="1"]'


def no_overflow(page):
    return page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 1")


with sync_playwright() as pw:
    browser = pw.chromium.launch()
    try:
        for width_str, case in cases.items():
            width = int(width_str)
            owner = case["owner"]
            pid = case["post_id"]
            prior_id = case["prior_id"]
            created_at = case["created_at"]
            title = case["title"]
            channel = case["channel"]

            ctx = browser.new_context(viewport={"width": width, "height": 900})
            ctx.route(
                "**/*",
                lambda r: r.continue_()
                if r.request.url.startswith(base + "/") or r.request.url == base
                else r.abort(),
            )
            ctx.add_cookies([{"name": "muse_e2e_user", "value": owner, "url": base}])
            page = ctx.new_page()
            page.set_default_timeout(15000)
            errors = []
            page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
            page.on(
                "console",
                lambda m: errors.append("console: " + m.text)
                if m.type == "error" and not m.text.startswith("Failed to load resource")
                else None,
            )

            # 1. Home shows the overdue unknown starter result and its recheck link.
            page.goto(base + "/", wait_until="networkidle")
            box = page.locator('#firstMoveCard [data-home-next-change="' + pid + '"]')
            box.wait_for(state="visible")
            assert box.get_attribute("data-next-change-kind") == "measure_next_time"
            assert "new signups for that post" in box.locator("[data-next-change-why]").inner_text()
            assert (
                "Count orders on your next post"
                in box.locator("[data-next-change-change]").inner_text()
            )
            result_row = page.locator("#firstMoveCard li[data-row=result]").inner_text()
            assert "Last logged: " + title + " (numbers not known yet)." in result_row, result_row
            recheck = box.locator("[data-next-change-log-link]")
            recheck_href = recheck.get_attribute("href") or ""
            query = parse_qs(urlsplit(recheck_href).query)
            assert query.get("post") == [pid], recheck_href
            assert "from" not in query and "campaign" not in query, recheck_href
            if width == 375:
                assert no_overflow(page), "Home overflow at 375px"

            # 2. Clicking Home's recheck link opens the existing result with its original question.
            recheck.click()
            page.wait_for_url("**/progress*post=" + pid + "*")
            page.wait_for_selector("#pgLogModal", state="visible")
            page.wait_for_selector(ready)
            assert page.locator("#pgFormError").is_hidden()
            assert page.inner_text("#pgModalTitle") == "Update your result"
            assert page.inner_text("#pgSubmitBtn") == "Update result"
            assert page.inner_text("#pgGoalQuestion") == "How many new subscribers?"
            assert page.get_attribute("#pgGoalCount", "data-goal-field") == "signups"
            assert page.input_value("#pgGoalCount") == ""
            assert page.input_value("#pgFormTitle") == title
            assert page.input_value("#pgFormChannel") == channel
            assert page.is_disabled("#pgFormChannel")
            assert not page.is_disabled("#pgChoiceUnknown")
            if width == 375:
                assert no_overflow(page), "Results modal overflow at 375px"

            # 3. Correct the unknown result to 0 signups in place.
            page.fill("#pgGoalCount", "0")
            with page.expect_response(
                lambda r: r.url == base + "/api/v1/outcomes" and r.request.method == "POST"
            ) as saved:
                page.click("#pgSubmitBtn")
            res = saved.value
            assert res.ok, res.text()
            sent = res.request.post_data_json
            assert sent["request_id"] and "primary_metric" not in sent, sent
            assert sent["post_id"] == pid and sent.get("campaign_id") is None, sent
            assert sent.get("starter_goal") is None, sent
            assert sent["previous_result_id"] == prior_id, sent
            assert sent["previous_updated_at"] == created_at, sent
            assert sent["status"] == "reported" and sent["measured"] == ["signups"], sent
            assert sent["signups"] == 0, sent

            payload = res.json()
            row = payload["outcome"]
            assert payload["link_note"] is None and payload["already_saved"] is False, payload
            assert row["id"] == prior_id and row["post_id"] == pid, row
            assert row["status"] == "reported" and row["measured"] == ["signups"], row
            assert row["signups"] == 0 and row.get("orders") is None, row
            assert row["primary_metric"] == "signups", row
            assert row["created_at"] == created_at and row.get("updated_at"), row
            assert row["first_goal_counted_at"] == row["updated_at"], row
            assert payload["summary"]["moves_count"] == 1, payload["summary"]
            assert payload["summary"]["total_signups"] == 0, payload["summary"]
            assert payload["summary"]["counted"]["signups"] == 1, payload["summary"]

            page.wait_for_selector("#pgLogModal", state="hidden")
            assert urlsplit(page.url).query == "", page.url
            assert page.locator(".pg-timeline-item").count() == 1
            item_text = page.locator(".pg-timeline-item").first.inner_text()
            assert "New subscribers: 0" in item_text, item_text
            assert "Numbers not known yet" not in item_text, item_text
            if width == 375:
                assert no_overflow(page), "Results timeline overflow at 375px"

            # 4. New results follow fresh sales setup; reopening keeps the signup question.
            page.evaluate("() => localStorage.clear()")
            page.goto(base + "/progress", wait_until="networkidle")
            page.locator(".pg-timeline-item").first.wait_for(state="visible")
            assert page.locator(".pg-timeline-item").count() == 1
            page.click("#pgOpenLogBtn")
            page.wait_for_selector("#pgLogModal", state="visible")
            assert page.inner_text("#pgGoalQuestion") == "How many orders?"
            assert page.get_attribute("#pgGoalCount", "data-goal-field") == "orders"
            page.click("#pgCancelBtn")
            page.wait_for_selector("#pgLogModal", state="hidden")

            page.locator('.pg-update-result[href*="post=' + pid + '"]').click()
            page.wait_for_url("**/progress*post=" + pid + "*")
            page.wait_for_selector("#pgLogModal", state="visible")
            page.wait_for_selector(ready)
            assert page.locator("#pgFormError").is_hidden()
            assert page.inner_text("#pgModalTitle") == "Update your result"
            assert page.inner_text("#pgSubmitBtn") == "Update result"
            assert page.inner_text("#pgGoalQuestion") == "How many new subscribers?"
            assert page.get_attribute("#pgGoalCount", "data-goal-field") == "signups"
            assert page.input_value("#pgGoalCount") == "0"
            assert page.is_checked("#pgChoiceNumber")
            assert page.is_disabled("#pgChoiceUnknown")
            assert page.input_value("#pgFormChannel") == channel

            # 5. Home reflects the saved zero on the same account.
            page.goto(base + "/", wait_until="networkidle")
            home_row = page.locator("#firstMoveCard li[data-row=result]")
            home_row.wait_for(state="visible")
            home_row_text = home_row.inner_text()
            assert "Last logged: " + title + " (0 new subscribers)." in home_row_text, home_row_text
            assert "numbers not known yet" not in home_row_text.lower(), home_row_text
            home_box = page.locator('#firstMoveCard [data-home-next-change="' + pid + '"]')
            home_box.wait_for(state="visible")
            assert "Nobody signed up" in home_box.locator("[data-next-change-why]").inner_text()
            assert home_box.locator("[data-next-change-log-link]").count() == 0
            assert "Count orders on your next post" in home_box.inner_text()
            if width == 375:
                assert no_overflow(page), "Home post-correction overflow at 375px"

            assert not errors, errors
            ctx.close()
    finally:
        browser.close()
print("STARTER_RECHECK_OK")
"""
