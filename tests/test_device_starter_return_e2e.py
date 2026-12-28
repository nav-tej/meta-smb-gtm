"""Create reopens a unique device starter result without linking it to a second post."""

import pytest

from tests.test_starter_posts_e2e import _journey


def test_create_reopens_the_original_device_result(monkeypatch: pytest.MonkeyPatch) -> None:
    stores = _journey(
        monkeypatch,
        """
    from urllib.parse import parse_qs

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for width in (375, 1440):
            owner = f"sp-services-{width}"
            ctx, page, log = new_page(browser, width, owner)
            ctx.route("**/*", lambda r: r.continue_()
                      if r.request.url.startswith(BASE + "/") else r.abort())
            starter = dict(STARTERS["services"], channel="instagram")
            # An emoji at character 80 must survive the URL and Results' owner check.
            title = ("Discovery call for founders who want to reach new customers "
                     "with a newsletter. 🌱 Evening session")
            if width == 375:
                # A long product identifier must not widen the entire editor grid.
                title = "Discovery call for " + "a" * 60 + "🌱 Evening session"
            assert title[79] == "🌱"
            starter["offer"] = {"title": title}
            seed(page, owner, starter)
            go(page)
            wait_opened(page)
            page.route("**/api/v1/starter-posts", lambda r: r.fulfill(status=503, body="{}"))
            mark_posted(page, "Marked posted on this device.")
            page.unroute("**/api/v1/starter-posts")
            query = parse_qs(urlsplit(log_href(page)).query)
            assert query == {"title": [title[:80]], "from": ["starter"], "channel": ["instagram"]}

            def save():
                with page.expect_response(
                    lambda r: r.url.endswith("/api/v1/outcomes") and r.request.method == "POST"
                ) as response:
                    page.click("#pgSubmitBtn")
                assert response.value.ok, response.value.text()
                page.wait_for_selector("#pgLogModal", state="hidden")
                return response.value.json()["outcome"]

            page.click("#logResultLink")
            ready = '#pgLogForm[data-workspace-loaded="1"]'
            page.wait_for_selector(ready)
            assert page.input_value("#pgFormTitle") == title[:80]
            assert page.input_value("#pgFormChannel") == "instagram_feed"
            assert page.get_attribute("#pgGoalCount", "data-goal-field") == "bookings"
            if width == 375:
                page.check("#pgChoiceUnknown")
            else:
                page.fill("#pgGoalCount", "0")
            saved = save()
            assert saved["starter_goal"] == "call" and not saved.get("post_id")
            expected = "/progress?result=" + saved["id"]
            go(page, BASE + "/today")
            wait_opened(page)
            assert log_href(page) == expected, log_href(page)
            update = page.locator("#logResultLink")
            assert update.is_visible() and update.inner_text() == "Update result"
            assert no_overflow(page)
            for selector in ("#itemTitle", "#logResultLink", "#planCards .plan-card:last-child"):
                assert page.locator(selector).evaluate(
                    "el => el.getBoundingClientRect().right <= innerWidth + 1"
                ), selector
            # Another tap must not retry the server post after its answer was recorded.
            mark_posted(page, "You already saved a result for this post.")
            assert len(starter_calls(log)) == 1
            assert page.get_attribute("#notice a", "href") == expected
            update.click()
            page.wait_for_selector(ready)
            assert page.input_value("#pgGoalCount") == ("" if width == 375 else "0")
            page.fill("#pgGoalCount", "2")
            changed = save()
            assert changed["id"] == saved["id"] and changed["bookings"] == 2
            assert not log["errors"], log["errors"]
            ctx.close()
        browser.close()
    print("DEVICE_STARTER_EDITED")
        """,
        "DEVICE_STARTER_EDITED",
    )
    for width in (375, 1440):
        doc = stores[f"sp-services-{width}"]["document"]
        assert len(doc["outcomes"]) == 1 and not doc.get("starter_posts")


def test_device_starter_rejects_other_or_ambiguous_results(monkeypatch: pytest.MonkeyPatch) -> None:
    _journey(
        monkeypatch,
        """
    from uuid import uuid4

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        owner = "sp-services-375"
        ctx, page, log = new_page(browser, 375, owner)
        ctx.route("**/*", lambda r: r.continue_()
                  if r.request.url.startswith(BASE + "/") else r.abort())
        seed(page, owner, STARTERS["services"])
        match = dict(id=str(uuid4()), title="PIPELINE   REVIEW SESSION", channel="linkedin",
                     created_at="2026-12-01T00:00:00Z", starter_goal="call", status="unknown")
        unrelated = [dict(match, id=str(uuid4()), **different) for different in [
            {"starter_goal": "sale"}, {"channel": "email"}, {"title": "Other session"},
            {"post_id": "posted"}, {"campaign_id": "campaign"}, {"status": "legacy"},
        ]]

        def workspace(route):
            response = route.fetch()
            ws = response.json()
            ws["document"]["outcomes"] = rows
            route.fulfill(response=response, json=ws)

        page.route("**/api/v1/account/workspace", workspace)
        rows = unrelated
        go(page)
        wait_opened(page)
        assert "from=starter" in log_href(page)
        rows = unrelated + [match]
        go(page, BASE + "/today")
        assert log_href(page) == "/progress?result=" + match["id"]
        for duplicate in (dict(match, id=str(uuid4())), dict(match, channel="email")):
            rows = [match, duplicate]
            go(page, BASE + "/today")
            assert "from=starter" in log_href(page), log_href(page)

        # The same local offer adopted by a different account has no answer there.
        page.unroute("**/api/v1/account/workspace")
        other = "sp-author-375"
        ctx.add_cookies([{"name": "muse_e2e_user", "value": other, "url": BASE}])
        seed(page, other, STARTERS["services"])
        go(page)
        wait_opened(page)
        assert "from=starter" in log_href(page) and match["id"] not in log_href(page)
        assert not log["errors"], log["errors"]
        ctx.close()
        browser.close()
    print("DEVICE_STARTER_ISOLATED")
        """,
        "DEVICE_STARTER_ISOLATED",
    )
