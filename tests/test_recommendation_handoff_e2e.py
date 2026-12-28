"""A new recommendation cannot report against a recovered post or sell the previous item."""

import pytest

from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _start_campaign_server
from tests.test_starter_in_create_e2e import _run, _stores


def test_new_move_detaches_old_result_and_checkout(monkeypatch: pytest.MonkeyPatch) -> None:
    pw = _find_playwright_python()
    if pw is None:
        pytest.skip("Playwright + Chromium not installed in this environment")
    stores = _stores()
    # Blank slots still count toward the server's ten links. The last shop is outside it.
    stores["st-art"]["document"]["onboarding"]["shop_urls"] = [""] * 9 + [
        "https://instagram.com/saffronclay",
        "https://saffronclay.test/eleventh",
    ]
    stores["st-art"]["document"]["outcomes"] = [
        {
            "id": "b6c01575-a1b1-4a67-8042-407a96672005",
            "title": "Ash Glaze Serving Bowl",
            "channel": "instagram_feed",
            "starter_goal": "sale",
            "status": "reported",
            "measured": ["orders"],
            "orders": 2,
            "created_at": "2026-12-25T12:00:00Z",
        }
    ]
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(monkeypatch, stores, live_calls=live_calls)
    try:
        _run(
            pw,
            base,
            """
            from urllib.parse import parse_qs

            def result_target(page):
                return parse_qs(urlsplit(page.get_attribute("#logResultLink", "href")).query)

            def move(page, key, item, url=""):
                payload = {
                    "id": key, "owner_id": "st-art", "workspace_mode": "own",
                    "title": "A new angle", "action": "Try the new angle.",
                    "post": {"hook": "A new angle", "caption": "The story behind this piece."},
                    "channel": "instagram", "product_name": item, "destination_url": url,
                }
                page.evaluate(
                    "p => localStorage.setItem('muse.sm.handoff.st-art.'+p.id, JSON.stringify(p))",
                    payload,
                )
                go(page, BASE + "/today?sm_handoff=" + key)
                assert snap(page)["source"] == "Selected recommendation", snap(page)
                assert snap(page)["product"]["title"] == item

            with sync_playwright() as p:
                browser = p.chromium.launch()
                ctx, page, log = new_page(browser, 375, "st-art")
                starter = STARTERS["art"]
                old_url = starter["action"]["url"]
                seed(page, "st-art", starter)
                go(page)
                wait_opened(page)
                assert result_target(page)["result"] == ["b6c01575-a1b1-4a67-8042-407a96672005"]

                # A different post for the very same offer and channel.
                move(page, "same", starter["offer"]["title"])
                same = result_target(page)
                assert snap(page)["product"]["destination_url"] == old_url
                # A different item with no product page of its own.
                move(page, "new", "Small serving tray")
                new_url = snap(page)["product"]["destination_url"]
                # A previously opened setup post also has an immutable result target.
                go(page, BASE + "/today?from=setup&post=art-post-2")
                assert snap(page)["setupPostId"] == "art-post-2"
                checkout = "https://shop.example/#/checkout?item=teapot"
                move(page, "teapot", "Teapot", checkout)
                final = result_target(page)
                assert snap(page)["product"]["destination_url"] == checkout
                assert not log["errors"], log["errors"]
                stale = {"from", "post", "campaign", "result"}
                assert not (stale & (same.keys() | final.keys())), (same, new_url, final)
                assert new_url == "", new_url
                assert not snap(page)["campaignId"] and not snap(page)["setupPostId"]
                ctx.close()
                browser.close()
            """,
        )
        assert not live_calls
    finally:
        server.should_exit = True
        thread.join(timeout=5)
