"""Offline Results corrections through the browser and real outcome routes."""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime, timedelta

import pytest

from src.services import campaigns
from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _load_fixture, _start_campaign_server


@pytest.mark.parametrize("setup_goal", ["leads", "audience", None])
def test_reopen_post_and_starter_results(
    monkeypatch: pytest.MonkeyPatch, setup_goal: str | None
) -> None:
    """A consultant's original question and measured zeroes survive a change in setup."""
    python = _find_playwright_python()
    if python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    doc = _load_fixture("services")
    if setup_goal is None:
        doc["onboarding"].pop("goal", None)
    else:
        doc["onboarding"]["goal"] = setup_goal
    doc["outcomes"] = []
    research = doc["preferences"]["profile_meta"]["research"]
    research["posts_completed_at"] = "2020-01-01T00:00:00Z"
    research["first_posts"][0]["posted_at"] = "2020-01-02T00:00:00Z"
    stores = {
        "seller": {"owner_id": "seller", "version": 1, "document": doc},
        "other": {"owner_id": "other", "version": 1, "document": {"outcomes": []}},
    }
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(monkeypatch, stores, live_calls=live_calls)
    try:
        proc = subprocess.run(
            [python, "-c", BROWSER, base], capture_output=True, text=True, timeout=90, check=False
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert not live_calls
        assert stores["seller"]["document"]["onboarding"]["goal"] == "sales"
        post, starter = stores["seller"]["document"]["outcomes"]
        assert post["inquiries"] == 2 and post["bookings"] == 0
        assert starter["starter_goal"] == "call" and starter["bookings"] == 3
        assert stores["other"]["document"]["outcomes"] == []
    finally:
        server.should_exit = True
        thread.join(timeout=5)


BROWSER = r"""
import sys
from playwright.sync_api import sync_playwright

base = sys.argv[1]
ready = '#pgLogForm[data-workspace-loaded="1"]'

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    ctx = browser.new_context(viewport={"width": 375, "height": 900})
    ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base+"/") else r.abort())
    page = ctx.new_page()
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def sign_in(owner: str) -> None:
        ctx.add_cookies([{"name": "muse_e2e_user", "value": owner, "url": base}])

    def save(previous: dict = None) -> dict:
        with page.expect_response(
            lambda r: r.url == base + "/api/v1/outcomes" and r.request.method == "POST"
        ) as response:
            page.click("#pgSubmitBtn")
        res = response.value
        assert res.ok, res.text()
        body = res.request.post_data_json
        row = res.json()["outcome"]
        assert body["request_id"] and "primary_metric" not in body
        if previous:
            assert row["id"] == body["previous_result_id"] == previous["id"]
            revision = previous.get("updated_at") or previous["created_at"]
            assert body["previous_updated_at"] == revision
            assert row["created_at"] == previous["created_at"] and row["updated_at"]
        page.wait_for_selector("#pgLogModal", state="hidden")
        return row

    sign_in("seller")
    page.goto(base + "/progress?title=GTM+audit&post=svc-post-1"
              "&campaign=cmp_b1c2d3e4f5a6&channel=email")
    page.wait_for_selector(ready)
    assert page.input_value("#pgFormChannel") == "linkedin"
    assert page.get_attribute("#pgGoalCount", "data-goal-field") == "inquiries"
    assert page.inner_text("#pgGoalQuestion") == "How many people asked about working with you?"
    page.check("#pgChoiceUnknown")
    unknown = save()
    assert unknown["status"] == "unknown" and unknown["measured"] == []
    assert unknown["primary_metric"] == "inquiries"

    page.click(".pg-update-result")
    page.wait_for_selector(ready)
    assert page.input_value("#pgGoalCount") == ""
    page.fill("#pgGoalCount", "0")
    page.fill("#pgFormBookings", "0")
    zero = save(unknown)
    assert zero["measured"] == ["inquiries", "bookings"]
    assert zero["inquiries"] == zero["bookings"] == 0
    assert page.locator(".pg-timeline-item").count() == 1

    # Change setup from another tab, then reopen the old post from a fresh workspace.
    other_tab = ctx.new_page()
    other_tab.goto(base + "/progress")
    other_tab.evaluate('''async () => {
        await window.museAccount.ready();
        const {document} = await window.museAccount.loadWorkspace('seller');
        document.onboarding.goal = 'sales';
        await window.museAccount.saveWorkspace(document, 'seller');
    }''')
    other_tab.close()
    page.goto(base + "/progress")
    page.click(".pg-update-result")
    page.wait_for_selector(ready)
    assert page.get_attribute("#pgGoalCount", "data-goal-field") == "inquiries"
    assert page.is_disabled("#pgChoiceUnknown")
    assert page.input_value("#pgGoalCount") == page.input_value("#pgFormBookings") == "0"
    page.fill("#pgGoalCount", "2")
    page.fill("#pgFormBookings", "")  # Blank keeps the previously measured zero.
    updated = save(zero)
    assert updated["primary_metric"] == "inquiries" and updated["bookings"] == 0

    page.evaluate('''() => localStorage.setItem('muse.starter.v1:seller', JSON.stringify({
        v: 1, goal: 'call', offer: {title: 'Discovery   call'}, channel: 'email'
    }))''')
    page.goto(base + "/progress?from=starter&title=Discovery+call&channel=email")
    page.wait_for_selector(ready)
    assert page.get_attribute("#pgGoalCount", "data-goal-field") == "bookings"
    page.fill("#pgGoalCount", "1")
    page.fill("#pgFormInquiries", "4")
    page.fill("#pgFormNotes", "Calls from the newsletter")
    starter = save()
    page.evaluate("() => localStorage.removeItem('muse.starter.v1:seller')")
    page.click('.pg-update-result[href*="result="]')
    page.wait_for_selector(ready)
    edit_url = page.url
    assert page.input_value("#pgGoalCount") == "1"
    assert page.input_value("#pgFormInquiries") == "4"
    assert page.input_value("#pgFormNotes") == "Calls from the newsletter"
    page.fill("#pgGoalCount", "3")
    page.fill("#pgFormInquiries", "")
    corrected = save(starter)
    assert corrected["inquiries"] == 4 and corrected["notes"] == "Calls from the newsletter"
    assert page.locator(".pg-timeline-item").count() == 2

    sign_in("other")
    page.goto(edit_url)
    page.wait_for_selector("#pgFormError:not([hidden])")
    assert page.is_disabled("#pgSubmitBtn") and page.input_value("#pgFormTitle") == ""
    assert not errors, errors
    browser.close()
"""


def test_channel_experiment_follows_counts_into_create(monkeypatch: pytest.MonkeyPatch) -> None:
    """Recheck the exact unknown post, then carry the experiment into the next draft."""
    python = _find_playwright_python()
    if python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")
    doc = _load_fixture("art")
    now = datetime.now(UTC)
    setup = campaigns.research(doc)
    setup["posts_completed_at"] = (now - timedelta(days=10)).isoformat()
    doc["outcomes"] = []
    cid = doc["campaigns"][0]["id"]
    for index, post in enumerate(setup["first_posts"]):
        published = now - timedelta(days=8 - index)
        post.update(posted=index < 2, posted_at=published.isoformat() if index < 2 else None)
        if index >= 2:
            continue
        doc["outcomes"].append(
            {
                "id": f"answer-{index}",
                "post_id": post["id"],
                "campaign_id": cid,
                "title": post["offer_ref"],
                "channel": "pinterest",
                "primary_metric": "orders",
                "created_at": (published + timedelta(days=1)).isoformat(),
                "status": "unknown" if index else "reported",
                "measured": [] if index else ["orders"],
                "orders": None if index else 2,
            }
        )
    doc, draft, _ = campaigns.create_post(doc, cid, "next-draft", now=now)
    stores = {"shop": {"owner_id": "shop", "version": 1, "document": doc}}
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(monkeypatch, stores, live_calls=live_calls)
    try:
        proc = subprocess.run(
            [python, "-c", CHANNEL, base, cid, draft["id"]],
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert not live_calls
        first, second = stores["shop"]["document"]["outcomes"]
        assert (first["orders"], second["orders"]) == (2, 4)
    finally:
        server.should_exit = True
        thread.join(timeout=5)


CHANNEL = r"""
import sys
from playwright.sync_api import sync_playwright

base, campaign, draft = sys.argv[1:]
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    ctx = browser.new_context(viewport={"width": 375, "height": 900})
    ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base+"/") else r.abort())
    ctx.add_cookies([{"name": "muse_e2e_user", "value": "shop", "url": base}])
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(10000)
    page.goto(base + "/")
    recheck = page.locator("[data-next-change-log-link]")
    assert "post=art-post-2" in recheck.get_attribute("href")
    recheck.click()
    page.wait_for_selector('#pgLogForm[data-workspace-loaded="1"]')
    assert page.locator("#pgSubmitBtn").inner_text() == "Update result"
    page.goto(base + "/profile#campaigns")
    followup = page.locator('[data-channel-followup="pinterest"]')
    assert "post=art-post-2" in followup.get_attribute("href")
    assert followup.inner_text() == "Record orders for Pinterest"
    assert "1 of 2" in page.locator("[data-channel-history]").inner_text()
    assert followup.evaluate("(el) => el.getBoundingClientRect().right <= innerWidth")
    followup.click()
    page.wait_for_selector('#pgLogForm[data-workspace-loaded="1"]')
    assert page.locator("#pgSubmitBtn").inner_text() == "Update result"
    page.fill("#pgGoalCount", "0")
    page.click("#pgSubmitBtn")
    page.wait_for_selector("#pgLogModal", state="hidden")
    page.goto(base + "/profile#campaigns")
    page.locator("[data-channel-history] table").wait_for()
    assert followup.count() == 0
    assert page.locator("[data-next-change-log-link]").count() == 0
    edit = page.locator('[data-log-draft-result="art-post-2"]')
    assert edit.inner_text() == "Update result"
    edit.click()
    page.wait_for_selector('#pgLogForm[data-workspace-loaded="1"]')
    assert page.input_value("#pgGoalCount") == "0"
    page.fill("#pgGoalCount", "4")
    page.click("#pgSubmitBtn")
    page.wait_for_selector("#pgLogModal", state="hidden")
    page.goto(base + "/profile#campaigns")
    table = page.locator("[data-channel-history] table")
    table.wait_for()
    assert table.locator("tbody tr").first.locator("th,td").all_text_contents() == [
        "Pinterest", "6", "2 of 2"
    ]
    assert table.evaluate("(el) => el.getBoundingClientRect().right <= innerWidth")
    page.goto(base + "/today?from=campaign&campaign=" + campaign + "&post=" + draft)
    line = page.locator("[data-evidence-experiment]").inner_text()
    assert "2 of 2 Pinterest posts" in line and "cover photo" in line
    assert not errors, errors
    browser.close()
"""
