# ruff: noqa: E501  (embedded Playwright scripts)
"""A starter post from Create to Home's next step (Dec 26), in Chromium at 375 and 1440 px.

A seller marks their starter post posted in Create, logs how it did on Results through the link
that names the post, and Home says what to change next. The post's words never leave the browser.
"""

from __future__ import annotations

import json
from copy import deepcopy
from typing import Any

import pytest

from src.services import starter_posts
from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _start_campaign_server
from tests.test_starter_in_create_e2e import FIXTURES_DIR, _run

HELPERS = """
    PIDS = __PIDS__


    def mark_posted(page, text):
        page.check("#reviewed")
        page.click("#markPosted")
        wait_notice(page, text)
        page.wait_for_function("() => !document.getElementById('markPosted').disabled", timeout=5000)

    def starter_calls(log):
        return [json.loads(b) for m, u, b in log["requests"] if m == "POST" and urlsplit(u).path == "/api/v1/starter-posts"]

    def log_href(page):
        return page.get_attribute("#logResultLink", "href")

    def home(page):
        go(page, BASE + "/")
        page.wait_for_selector("#firstMoveCard li[data-row=result]", state="visible", timeout=15000)
        return page.locator("#firstMoveCard")
""".replace(
    "__PIDS__",
    json.dumps(
        {
            "services": starter_posts.post_id("flowsvc00001"),
            "author": starter_posts.post_id("flowbook0001"),
        }
    ),
)


def _stores() -> dict[str, dict[str, Any]]:
    """Sellers who finished setup and have no campaign or research: production today."""
    stores = {}
    for name in ("services", "author"):
        doc = json.loads((FIXTURES_DIR / f"{name}.json").read_text(encoding="utf-8"))
        doc = {"onboarding": doc["onboarding"], "preferences": {"memory_entries": []}}
        for width in (375, 1440):
            uid = f"sp-{name}-{width}"
            stores[uid] = {"document": deepcopy(doc), "version": 3, "owner_id": uid}
    return stores


def _journey(monkeypatch: pytest.MonkeyPatch, body: str, done: str) -> dict[str, dict[str, Any]]:
    pw = _find_playwright_python()
    if pw is None:
        pytest.skip("Playwright + Chromium not installed in this environment")
    live_calls: list[str] = []
    stores = _stores()
    base, server, thread = _start_campaign_server(monkeypatch, stores, live_calls=live_calls)
    try:
        out = _run(pw, base, HELPERS + body)
        assert done in out, out
        assert live_calls == [], f"Crawls or model calls: {live_calls}"
    finally:
        server.should_exit = True
        thread.join(timeout=5)
    return stores


def test_a_starter_post_reaches_its_result_and_next_step(monkeypatch: pytest.MonkeyPatch) -> None:
    stores = _journey(
        monkeypatch,
        """
    CASES = {
        "services": {"question": "How many calls did people book?", "metric": "bookings", "count": "2", "why": "It brought in 2 bookings.", "where": "Your starter post on LinkedIn", "row": "2 bookings"},
        "author": {"question": "How many copies sold?", "metric": "orders", "count": "0", "clicks": "7", "why": "7 people clicked and nobody bought a copy.", "where": "Your starter post on your newsletter", "row": "0 copies sold, 7 clicks"},
    }
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width in (375, 1440):
            for key, case in CASES.items():
                owner, pid, title = f"sp-{key}-{width}", PIDS[key], EXPECT[key]["title"]
                ctx, page, log = new_page(browser, width, owner)
                seed(page, owner, STARTERS[key])
                go(page)
                wait_opened(page)
                assert "post=" not in log_href(page), log_href(page)

                mark_posted(page, "Marked posted. Log how it did when results come in.")
                sent = starter_calls(log)
                assert sent == [{"flow_id": STARTERS[key]["flow_id"], "title": title, "channel": EXPECT[key]["channel"], "starter_goal": STARTERS[key]["goal"], "expected_owner": owner}], sent
                assert f"post={pid}" in log_href(page), log_href(page)
                assert "from=starter" not in log_href(page)
                assert f"post={pid}" in page.get_attribute("#notice a", "href")
                # A second tap is the same post, counted once.
                mark_posted(page, "Marked posted. Log how it did when results come in.")
                posted = [props for name, props in page.evaluate("() => window.__ev") if name == "post_marked_posted"]
                assert len(posted) == 1, posted
                # The link still names the post after a reload.
                go(page, BASE + "/today")
                wait_opened(page)
                assert f"post={pid}" in log_href(page), log_href(page)

                # Home, before there are numbers: the link, and when to look again.
                card = home(page)
                row = card.locator("li[data-row=result]")
                assert f'You posted "{title}". Log how it did' in row.inner_text(), row.inner_text()
                assert "Check again" in row.inner_text(), row.inner_text()
                box = card.locator(f'[data-home-next-change="{pid}"]')
                assert box.get_attribute("data-next-change-kind") == "wait"
                assert case["where"].lower() in box.inner_text().lower(), box.inner_text()
                if width == 375:
                    assert no_overflow(page)
                page.screenshot(path=f"{SHOTS}/starter-home-wait-{key}-{width}.png")

                # Results asks this seller's own question, and saves the answer to the post.
                row.locator("a", has_text="Log how it did").click()
                page.wait_for_url("**/progress**", timeout=15000)
                page.wait_for_selector("#pgTypedGoalBox", state="visible", timeout=15000)
                page.wait_for_function("(q) => document.getElementById('pgGoalQuestion').textContent.trim() === q", arg=case["question"], timeout=15000)
                assert page.get_attribute("#pgGoalCount", "data-goal-field") == case["metric"]
                if key == "services":
                    assert page.input_value("#pgFormInquiries") == ""
                page.fill("#pgGoalCount", case["count"])
                if case.get("clicks"):
                    page.fill("#pgFormClicks", case["clicks"])
                with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/api/v1/outcomes")) as saved:
                    page.click("#pgSubmitBtn")
                body = saved.value.json()
                assert saved.value.status == 200 and body["outcome"]["post_id"] == pid and body["link_note"] is None, body
                assert "starter_goal" not in saved.value.request.post_data_json
                assert body["outcome"]["starter_goal"] == STARTERS[key]["goal"]
                assert body["outcome"][case["metric"]] == int(case["count"])
                if key == "services":
                    assert body["outcome"]["measured"] == ["bookings"]
                    assert body["outcome"]["inquiries"] is None

                # Home: what to change next, and it stops asking for the result.
                card = home(page)
                box = card.locator(f'[data-home-next-change="{pid}"]')
                assert case["why"] in box.inner_text(), box.inner_text()
                row = card.locator("li[data-row=result]").inner_text()
                assert "You posted" not in row and "Last logged: " + title in row and case["row"] in row, row
                assert card.locator(".first-move-btn.primary:visible").count() == 1
                if width == 375:
                    assert no_overflow(page)
                page.screenshot(path=f"{SHOTS}/starter-home-next-{key}-{width}.png")

                # The account alone can reopen the result after the device starter is gone.
                page.evaluate("() => localStorage.clear()")
                go(page, BASE + "/progress")
                page.locator(f'.pg-update-result[href*="post={pid}"]').click()
                page.wait_for_selector('#pgLogForm[data-workspace-loaded="1"]')
                assert page.locator("#pgGoalQuestion").inner_text().strip() == case["question"]
                assert page.get_attribute("#pgGoalCount", "data-goal-field") == case["metric"]
                assert page.input_value("#pgGoalCount") == case["count"]
                page.fill("#pgGoalCount", "4")
                with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/api/v1/outcomes")) as changed:
                    page.click("#pgSubmitBtn")
                corrected = changed.value.json()["outcome"]
                assert corrected["id"] == body["outcome"]["id"] and corrected["post_id"] == pid
                assert corrected[case["metric"]] == 4 and corrected.get("campaign_id") is None
                assert corrected["starter_goal"] == STARTERS[key]["goal"]
                if key == "services":
                    assert corrected["inquiries"] is None
                expected_total = "4 copies sold" if key == "author" else "4 bookings"
                assert expected_total in home(page).inner_text()
                # The words of the post were never sent anywhere.
                for method, url, body in log["requests"]:
                    for text in (EXPECT[key]["hook"][-24:], EXPECT[key]["caption"][:24]):
                        assert text not in body and text not in url, (text, method, url)
                assert not log["errors"], log["errors"]
                ctx.close()
        browser.close()
    print("STARTER_LOOP_OK")
        """,
        "STARTER_LOOP_OK",
    )
    for uid, slot in stores.items():
        (post,) = slot["document"]["starter_posts"]
        assert len(slot["document"]["outcomes"]) == 1
        assert set(post) == {"id", "offer_ref", "channel", "posted", "posted_at", "starter_goal"}, (
            uid,
            post,
        )
        assert post["starter_goal"] == ("call" if "services" in uid else "book_sales")


def test_starter_order_wording_survives_setup_changes(monkeypatch: pytest.MonkeyPatch) -> None:
    """A saved sale or book sale keeps its own wording even if setup now says otherwise."""
    _journey(
        monkeypatch,
        """
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for owner, key, goal, question, expected, excluded in (
            ("sp-author-375", "art", "sale", "How many orders?", "Orders: 3", "copies sold"),
            ("sp-services-375", "author", "book_sales", "How many copies sold?", "3 copies sold", "Orders:"),
        ):
            ctx, page, log = new_page(browser, 375, owner)
            ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE + "/") else r.abort())
            seed(page, owner, STARTERS[key])
            go(page)
            wait_opened(page)
            mark_posted(page, "Marked posted. Log how it did when results come in.")
            go(page, BASE + log_href(page))
            page.wait_for_selector('#pgLogForm[data-workspace-loaded="1"]')
            page.fill("#pgGoalCount", "3")
            with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/api/v1/outcomes")) as saved:
                page.click("#pgSubmitBtn")
            result = saved.value.json()["outcome"]
            assert result["starter_goal"] == goal and result["orders"] == 3
            page.evaluate("() => localStorage.clear()")
            go(page, BASE + "/progress")
            row = page.locator(f'.pg-timeline-item[data-outcome-id="{result["id"]}"]')
            metrics = row.locator(".pg-item-metrics").inner_text()
            assert expected in metrics and excluded not in metrics, metrics
            row.locator(".pg-update-result").click()
            page.wait_for_selector('#pgLogForm[data-workspace-loaded="1"]')
            assert page.inner_text("#pgGoalQuestion").strip() == question
            assert page.input_value("#pgGoalCount") == "3"
            assert not log["errors"], log["errors"]
            ctx.close()
        browser.close()
    print("STARTER_WORDING_OK")
        """,
        "STARTER_WORDING_OK",
    )


def test_only_the_starters_own_post_is_saved(monkeypatch: pytest.MonkeyPatch) -> None:
    """Another channel's draft, another post of the week's plan and a new item aren't the starter,
    and a save that fails says so."""
    stores = _journey(
        monkeypatch,
        """
    ON_DEVICE = "Marked posted on this device."
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx, page, log = new_page(browser, 1440, "sp-services-1440")
        seed(page, "sp-services-1440", STARTERS["services"])

        def reopen():
            neutral(page)
            page.evaluate("() => localStorage.removeItem('muse-editor-v1:daily:account:sp-services-1440')")
            go(page)
            wait_opened(page)

        # Another channel's draft.
        reopen()
        page.click('#channelPrimaryRow [data-channel="instagram"]')
        page.wait_for_function("() => window.museDailySnapshot().channel === 'instagram' && Boolean(window.museDailySnapshot().plan)")
        mark_posted(page, ON_DEVICE)
        assert starter_calls(log) == [] and "post=" not in log_href(page)

        # Another post of the week's plan.
        reopen()
        page.locator("#planCards .plan-card").nth(1).click()
        mark_posted(page, ON_DEVICE)
        assert starter_calls(log) == [] and "post=" not in log_href(page)

        # A new item.
        reopen()
        page.click("#openSetup")
        page.fill("#productName", "Quarterly Forecast Workshop")
        page.click("#setup button.primary")
        page.wait_for_function("() => window.museDailySnapshot().product.title === 'Quarterly Forecast Workshop' && Boolean(window.museDailySnapshot().plan)")
        mark_posted(page, ON_DEVICE)
        assert starter_calls(log) == [] and "post=" not in log_href(page)

        # The save fails: Create says it is on this device, and the link names no unsaved post.
        reopen()
        page.route("**/api/v1/starter-posts", lambda r: r.fulfill(status=503, body="{}"))
        mark_posted(page, ON_DEVICE)
        assert len(starter_calls(log)) == 1 and "post=" not in log_href(page)
        assert "from=starter" in log_href(page)
        # Tapping again once it works saves it.
        page.unroute("**/api/v1/starter-posts")
        mark_posted(page, "Marked posted. Log how it did when results come in.")
        assert f"post={PIDS['services']}" in log_href(page)
        assert not log["errors"], log["errors"]
        ctx.close()
        browser.close()
    print("STARTER_ONLY_OK")
        """,
        "STARTER_ONLY_OK",
    )
    assert len(stores["sp-services-1440"]["document"]["starter_posts"]) == 1
