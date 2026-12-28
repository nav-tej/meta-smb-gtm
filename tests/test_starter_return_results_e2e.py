"""Return to a posted starter on Results even when setup is unfinished."""

from datetime import UTC, datetime, timedelta

import pytest

from tests.test_results_ui_fixes_e2e import _run
from tests.test_starter_posts import BODY, PID, saved

RETURN = r"""
base, pid, title, width = sys.argv[1:]
with sync_playwright() as pw:
    browser, ctx, page, errors = new_page(pw, base, "seller", int(width))
    banner = page.locator("#pgStarterReturn")
    action = banner.locator("a")
    page.goto(base + "/progress")
    action.wait_for()
    assert title in banner.inner_text() and action.inner_text() == "Log how it did"
    assert action.get_attribute("href") == "/progress?post=" + pid
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    workspace = "**/api/v1/account/workspace"
    page.route(workspace, lambda route: route.fulfill(status=503, json={}))
    refresh = "window.dispatchEvent(new Event('blur')); window.dispatchEvent(new Event('focus'))"
    page.evaluate(refresh)
    banner.wait_for(state="hidden")
    assert not action.count()
    page.unroute(workspace)
    page.evaluate(refresh)
    action.wait_for()
    action.click()
    page.wait_for_selector(LOADED, state="attached")
    assert not banner.is_visible()
    assert page.input_value("#pgFormTitle") == title
    assert question(page) == "How many new subscribers?"
    page.check("#pgChoiceUnknown")
    payload, first = save(page, base)
    assert first["post_id"] == pid and first["channel"] == "linkedin"
    assert not banner.is_visible()
    page.goto(base + "/progress")
    action.wait_for()
    assert action.inner_text() == "Update result"
    ctx.clear_cookies()
    page.evaluate("() => window.museAccount.refresh()")
    banner.wait_for(state="hidden")
    assert banner.text_content() == "" and not action.count()
    ctx.add_cookies([{"name": "muse_e2e_user", "value": "seller", "url": base}])
    page.goto(base + "/progress?workspace=sample")
    page.wait_for_selector("html[data-muse-mode=account_sample]")
    assert not banner.is_visible() and not action.count()
    page.goto(base + "/progress?workspace=own")
    action.click()
    page.wait_for_selector(LOADED, state="attached")
    page.check("#pgChoiceNumber")
    page.fill("#pgGoalCount", "0")
    payload, updated = save(page, base)
    assert first["id"] == updated["id"] and updated["signups"] == 0
    page.reload()
    page.wait_for_selector(LOADED, state="attached")
    assert not banner.is_visible() and not action.count()
    assert not errors, errors
    browser.close()
    print(json.dumps(updated))
"""


@pytest.mark.parametrize("width,legacy", [(375, False), (1440, False), (375, True)])
def test_results_return_for_posted_starter(monkeypatch, width, legacy):
    posted = datetime.now(UTC) - timedelta(days=10)
    if legacy:
        # A starter posted before goals were recorded still has its own title and channel.
        doc = saved({"goal": "subscribers"}, posted=posted)
        assert "starter_goal" not in doc["starter_posts"][0]
    else:
        doc = saved(posted=posted, starter_goal="subscribers")
        del doc["onboarding"]
    stores = {"seller": {"owner_id": "seller", "version": 1, "document": doc}}
    updated = _run(monkeypatch, stores, RETURN, PID, BODY["title"], str(width))
    assert updated["post_id"] == PID
    assert updated["title"] == BODY["title"] and updated["primary_metric"] == "signups"
    assert len(stores["seller"]["document"]["outcomes"]) == 1
