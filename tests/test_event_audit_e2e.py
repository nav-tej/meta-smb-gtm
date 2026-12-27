"""Analytics events record what really happened (Dec 9 event audit, EVENT_AUDIT_DEC09.md).

Local 127.0.0.1 servers only; PostHog is never reached (its host is aborted, and either
`window.museTrack` or `window.posthog` is a recording stub).

1. Results (`/progress`): signed in, a result is kept and `result_logged` fires only after the
   server saved it; a refusal shows the server's plain reason and keeps the form. Signed out the
   event says `saved_to: device`. A log link's post and campaign are used for one result only and
   leave the address after it is saved.
2. Create (`/today`): `post_started` fires once per load (it fired twice for guests and the
   sample); a second "I posted this" on the same post is not a second `post_marked_posted`, on
   `/today` or Custom post (`/create`).
3. Plans: a checkout request that never answers records `checkout_failed` with status 0.
4. Stripe's return: `checkout_returned` survives account.js removing `?billing=` before
   `/analytics/config` answers.
5. Home demo: `first_post_copied` only when the clipboard took the caption, and the gate click is
   `demo_signup_clicked` (it was `demo_account_created`).
6. Sample preview dialog: `reco_caption_copied` only on a real copy, `reco_preview_downloaded`
   only once the PNG is handed over, `digest_prompt_shown` when the dialog shows the prompt.
7. Setup: no start time means `minutes: unknown` (it was `under_5`), and describing the business
   starts the clock like "Read my pages" does.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_legal_links_and_shell_e2e import legal_links_server  # noqa: F401 (fixture)
from tests.test_setup_loop_e2e import ACCOUNTS, setup_loop_server  # noqa: F401 (fixture)

PHOTO = Path(__file__).resolve().parent / "fixtures" / "product_photo.png"

SHELL_SCRIPT = r"""
import json
import sys
import time
from playwright.sync_api import sync_playwright

BASE, PHOTO = sys.argv[1], sys.argv[2]
TRACK = "window.museTrack = (name, props) => { (window.__tracked ||= []).push([name, props]); };"
CLIPBOARD_OK = (
    "Object.defineProperty(navigator, 'clipboard', "
    "{ value: { writeText: async () => {} }, configurable: true });"
)
CLIPBOARD_FAILS = (
    "Object.defineProperty(navigator, 'clipboard', "
    "{ value: { writeText: async () => { throw new Error('denied'); } }, configurable: true });"
    "document.execCommand = () => false;"
)
POSTHOG_STUB = (
    "window.__ph = [];"
    "window.posthog = { __SV: 1, init() {}, register() {}, identify() {}, reset() {},"
    " opt_in_capturing() {}, opt_out_capturing() {},"
    " capture(name, props) { window.__ph.push([name, props]); } };"
)
LINK = "/progress?title=Spring%20mug%20post&channel=instagram&post=post_1&campaign=cmp_0123456789ab"
KEPT = "() => JSON.parse(localStorage.getItem('muse.outcomes.lls-trial') || '[]').length"
OFFLINE_NOTE = "() => /could not reach/.test(document.getElementById('pgFormError').textContent)"
SIGNUP_CLICK = {"page": "home", "step": "sample_signup", "kind": "auto"}


def new_page(browser, *scripts, user=None, downloads=False):
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=downloads)
    ctx.route("**/*posthog.com/**", lambda route: route.abort())
    if user:
        ctx.add_cookies([{"name": "muse_e2e_user", "value": user, "url": BASE}])
    for script in scripts:
        ctx.add_init_script(script)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    return ctx, page, errors


def tracked(page, name=None):
    events = page.evaluate("() => window.__tracked || []")
    return [e for e in events if name is None or e[0] == name]


def dialog_prompts(page):
    # The home's own loop card is another surface (home_loop); only the dialog's is counted here.
    shown = tracked(page, "digest_prompt_shown")
    return len([e for e in shown if e[1] == {"surface": "preview_dialog"}])


def log_result(page, title):
    if not page.locator("#pgLogModal").evaluate("d => d.open"):
        page.click("#pgOpenLogBtn")
    page.fill("#pgFormTitle", title)
    if page.locator("#pgGoalCount").is_visible():
        page.fill("#pgGoalCount", "1")
    else:
        page.fill("#pgFormOrders", "1")
    page.click("#pgSubmitBtn")


with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        # 1a. Signed out: the result stays on this device, and the event says so. The log link's
        #     post goes with the first result only.
        ctx, page, errors = new_page(browser, TRACK)
        page.goto(BASE + LINK, wait_until="networkidle", timeout=20000)
        page.wait_for_function("() => document.getElementById('pgLogModal').open", timeout=10000)
        assert page.locator("#pgSignInNote").is_visible()
        assert page.input_value("#pgFormTitle") == "Spring mug post"
        log_result(page, "Spring mug post")
        page.wait_for_function("() => !document.getElementById('pgLogModal').open", timeout=5000)
        assert "post=" not in page.url and "campaign=" not in page.url, page.url
        log_result(page, "Second result")
        page.wait_for_function(
            "() => (window.__tracked || []).filter(e => e[0] === 'result_logged').length === 2",
            timeout=5000)
        saved = page.evaluate("() => JSON.parse(localStorage.getItem('muse.outcomes.anon'))")
        assert [o["title"] for o in saved] == ["Spring mug post", "Second result"], saved
        assert saved[0]["post_id"] == "post_1" and saved[0]["campaign_id"] == "cmp_0123456789ab"
        assert "post_id" not in saved[1] and "campaign_id" not in saved[1], saved[1]
        for _, props in tracked(page, "result_logged"):
            assert props == {"page": "progress", "workspace": "own", "channel": "instagram_feed",
                             "has_orders": True, "counted": "yes", "saved_to": "device"}, props
        assert errors == [], errors
        ctx.close()

        # 1b. Signed in: a refused save shows the server's reason, keeps the form and the link,
        #     and is not counted. The saved one is counted as the account's, carries the link's
        #     post, and the next result does not.
        ctx, page, errors = new_page(browser, TRACK, user="lls-trial")
        posts = []
        replies = ["refuse", "offline", "empty", "ok", "ok"]

        def outcomes(route):
            if route.request.method != "POST":
                return route.continue_()
            posts.append(json.loads(route.request.post_data or "{}"))
            reply = replies.pop(0)
            if reply == "refuse":
                return route.fulfill(status=409, content_type="application/json", body=json.dumps(
                    {"detail": "Your workspace changed in another tab. Reload and try again."}))
            if reply == "offline":
                return route.abort("failed")
            result = {} if reply == "empty" else {
                **posts[-1], "id": f"saved-{len(posts)}", "created_at": "2026-12-25T01:00:00Z"
            }
            return route.fulfill(status=200, content_type="application/json",
                                 body=json.dumps({"outcome": result, "summary": {}}))

        page.route("**/api/v1/outcomes", outcomes)
        page.goto(BASE + LINK, wait_until="networkidle", timeout=20000)
        page.wait_for_function("() => document.getElementById('pgLogModal').open", timeout=10000)
        assert not page.locator("#pgSignInNote").is_visible()
        before = page.evaluate(KEPT)
        log_result(page, "Spring mug post")
        page.wait_for_selector("#pgFormError:not([hidden])", timeout=5000)
        assert page.inner_text("#pgFormError") == (
            "Your workspace changed in another tab. Reload and try again.")
        log_result(page, "Spring mug post")
        page.wait_for_function(OFFLINE_NOTE, timeout=5000)
        assert page.locator("#pgLogModal").evaluate("d => d.open")
        assert page.input_value("#pgFormTitle") == "Spring mug post"
        assert "post=post_1" in page.url, page.url
        assert tracked(page, "result_logged") == []
        assert page.evaluate(KEPT) == before
        # An HTTP success without a saved result is not evidence for an event.
        log_result(page, "Spring mug post")
        page.wait_for_function(
            "() => document.getElementById('pgFormError').innerText.includes('confirm your')",
            timeout=5000)
        assert tracked(page, "result_logged") == [] and page.evaluate(KEPT) == before
        log_result(page, "Spring mug post")
        page.wait_for_function("() => !document.getElementById('pgLogModal').open", timeout=5000)
        assert page.locator("#pgFormError").is_hidden()
        assert "post=" not in page.url and "campaign=" not in page.url, page.url
        log_result(page, "Second result")
        page.wait_for_function(
            "() => (window.__tracked || []).filter(e => e[0] === 'result_logged').length === 2",
            timeout=5000)
        assert [b["title"] for b in posts] == ["Spring mug post"] * 4 + ["Second result"], posts
        assert posts[3]["post_id"] == "post_1" and posts[3]["campaign_id"] == "cmp_0123456789ab"
        assert "post_id" not in posts[4] and "campaign_id" not in posts[4], posts[4]
        assert [e[1]["saved_to"] for e in tracked(page, "result_logged")] == ["account", "account"]
        assert errors == [], errors

        # 3. Plans: a checkout request with no answer is a failed checkout, not an abandoned one.
        page.evaluate("window.__tracked = []")
        page.route("**/api/v1/billing/checkout", lambda route: route.abort("failed"))
        page.evaluate("window.museShell.openPricing()")
        plan = page.get_by_role("button", name="Choose Starter · Monthly")
        plan.wait_for(timeout=10000)
        plan.click()
        page.wait_for_function(
            "() => (window.__tracked || []).some(e => e[0] === 'checkout_failed')", timeout=5000)
        names = [e[0] for e in tracked(page) if e[0].startswith("checkout")]
        assert names == ["checkout_started", "checkout_failed"], tracked(page)
        assert tracked(page, "checkout_failed")[0][1] == {
            "plan": "starter", "interval": "month", "status": 0}
        assert errors == [], errors
        ctx.close()

        # 2. Create: one post_started per load, whoever is looking.
        for user, path in ((None, "/today"), (None, "/today?workspace=sample"),
                           ("lls-trial", "/today")):
            ctx, page, errors = new_page(browser, TRACK, user=user)
            page.goto(BASE + path, wait_until="networkidle", timeout=20000)
            page.wait_for_timeout(1200)
            started = tracked(page, "post_started")
            assert len(started) == 1, (user, path, started)
            assert errors == [], errors
            ctx.close()

        # 2b. "I posted this" twice on the same post counts once; changed words are a new post.
        ctx, page, errors = new_page(browser, TRACK, CLIPBOARD_OK)
        page.goto(BASE + "/today", wait_until="networkidle", timeout=20000)
        page.wait_for_selector("#postCaption", state="visible", timeout=10000)
        page.select_option("#format", "text")
        page.fill("#postHook", "A slow morning mug")
        page.fill("#postCaption", "Thrown by hand in small batches.")
        page.check("#reviewed")
        page.click("#markPosted")
        page.click("#markPosted")
        page.wait_for_timeout(300)
        assert len(tracked(page, "post_marked_posted")) == 1, tracked(page)
        page.fill("#postCaption", "Thrown by hand in small batches, glazed in speckled oat.")
        page.check("#reviewed")
        page.click("#markPosted")
        page.wait_for_timeout(300)
        assert len(tracked(page, "post_marked_posted")) == 2, tracked(page)
        assert errors == [], errors
        ctx.close()

        # 2c. The same on Custom post (/create).
        ctx, page, errors = new_page(browser, TRACK, CLIPBOARD_OK)
        page.goto(BASE + "/create", wait_until="networkidle", timeout=20000)
        page.fill("#productName", "Kiln Mug")
        page.set_input_files("#productPhoto", PHOTO)
        page.wait_for_function(
            "() => (document.getElementById('productImage')?.getAttribute('src') || '').length > 0")
        page.click('[data-step="2"]')
        page.fill("#headline", "A slow morning mug")
        page.fill("#caption", "Thrown by hand in small batches.")
        page.check("#reviewed")
        page.click('[data-step="3"]')
        page.click("#markPostedCreate")
        page.click("#markPostedCreate")
        page.wait_for_timeout(300)
        assert len(tracked(page, "post_marked_posted")) == 1, tracked(page)
        page.click('[data-step="2"]')
        page.fill("#caption", "Thrown by hand in small batches, glazed in speckled oat.")
        page.check("#reviewed")
        page.click('[data-step="3"]')
        page.click("#markPostedCreate")
        page.wait_for_timeout(300)
        assert len(tracked(page, "post_marked_posted")) == 2, tracked(page)
        assert errors == [], errors
        ctx.close()

        # 4. Back from Stripe: the account check strips ?billing= before the slow analytics
        #    config answers; the return is still recorded, once.
        ctx, page, errors = new_page(browser, POSTHOG_STUB)

        def slow_config(route):
            time.sleep(2)
            route.fulfill(status=200, content_type="application/json", body=json.dumps(
                {"enabled": True, "key": "phc_local_test_key", "host": "https://us.i.posthog.com"}))

        page.route("**/api/v1/analytics/config", slow_config)
        page.goto(BASE + "/account?billing=cancelled", wait_until="networkidle", timeout=20000)
        page.wait_for_function("() => window.__ph.length > 0 || false", timeout=10000)
        assert "billing=" not in page.url, page.url
        returned = page.evaluate("() => window.__ph.filter(e => e[0] === 'checkout_returned')")
        assert returned == [["checkout_returned", {"result": "cancelled"}]], returned
        assert errors == [], errors
        ctx.close()

        # 5. Home demo: a failed copy is neither counted nor called copied; the gate click is a
        #    click, not an account.
        for clipboard, works in ((CLIPBOARD_FAILS, False), (CLIPBOARD_OK, True)):
            ctx, page, errors = new_page(browser, TRACK, clipboard)
            page.goto(BASE + "/", wait_until="networkidle", timeout=20000)
            page.click("#demoExploreSampleBtn")
            page.wait_for_selector("#demoCopySampleCaptionBtn", timeout=10000)
            page.click("#demoCopySampleCaptionBtn")
            page.wait_for_selector("#demoSampleCopyStatus:not([hidden])", timeout=5000)
            status = page.inner_text("#demoSampleCopyStatus")
            copies = tracked(page, "first_post_copied")
            if works:
                assert status.startswith("Sample caption copied."), status
                assert len(copies) == 1, copies
                page.click("#demoSampleSignupBtn")
                clicks = tracked(page, "demo_signup_clicked")
                assert clicks == [["demo_signup_clicked", SIGNUP_CLICK]], clicks
                assert tracked(page, "demo_account_created") == []
                assert tracked(page, "signup_submitted") == []
            else:
                assert "could not copy" in status and "copied." not in status, status
                assert copies == [], copies
            assert errors == [], errors
            ctx.close()

        # 6. Sample preview dialog.
        for clipboard, works in ((CLIPBOARD_FAILS, False), (CLIPBOARD_OK, True)):
            ctx, page, errors = new_page(browser, TRACK, clipboard, downloads=True)
            if not works:
                page.route("**/samples/**", lambda route: route.fulfill(status=404, body=""))
            page.goto(BASE + "/#loop-improve", wait_until="domcontentloaded", timeout=20000)
            page.wait_for_selector("#loop-improve .jr-recos li .jr-reco-thumb", timeout=15000)
            page.click("#loop-improve .jr-recos li:nth-child(1) .jr-reco-thumb")
            page.wait_for_selector("#jrPreviewModal[open]", timeout=10000)
            assert dialog_prompts(page) == 1, tracked(page)
            page.click("#jrCopyCaptionBtn")
            page.wait_for_timeout(300)
            copies = tracked(page, "reco_caption_copied")
            if works:
                assert len(copies) == 1, copies
                with page.expect_download(timeout=10000) as dl:
                    page.click("#jrDownloadPngBtn")
                assert dl.value.suggested_filename.endswith(".png"), dl.value.suggested_filename
                page.wait_for_timeout(200)
                pngs = tracked(page, "reco_preview_downloaded")
                assert len(pngs) == 1 and pngs[0][1]["format"] == "png", pngs
            else:
                assert copies == [], copies
                assert "did not work" in page.inner_text("#jrCopyCaptionBtn")
                page.click("#jrDownloadPngBtn")
                page.wait_for_timeout(1500)
                assert tracked(page, "reco_preview_downloaded") == [], tracked(page)
            # The digest link is a named click; it no longer counts as a second view.
            page.evaluate("document.addEventListener('click', (e) => e.preventDefault(), true)")
            page.click(".jr-preview-digest-bar a")
            assert dialog_prompts(page) == 1, tracked(page)
            ctx.close()

        # 7b. Describing the business starts setup's clock, as "Read my pages" does.
        ctx, page, errors = new_page(browser, TRACK)
        page.goto(BASE + "/welcome", wait_until="networkidle", timeout=20000)
        assert page.evaluate("() => localStorage.getItem('muse.setup_started_at.v1')") is None
        page.click("#wkSkipLinkBtn")
        page.fill("#wkDescribeText", "I make speckled stoneware mugs for slow coffee mornings.")
        page.click("#wkDescribeBtn")
        page.wait_for_selector("#wkScreenGaps:not([hidden])", timeout=10000)
        started = page.evaluate("() => localStorage.getItem('muse.setup_started_at.v1')")
        assert started and page.evaluate("(s) => Number.isFinite(Date.parse(s))", started), started
        assert errors == [], errors
        ctx.close()
    finally:
        browser.close()
print("EVENT_AUDIT_OK")
"""

SETUP_SCRIPT = r"""
import sys
from playwright.sync_api import sync_playwright

BASE, UID, SITE = sys.argv[1], sys.argv[2], sys.argv[3]
TRACK = "window.museTrack = (n, p) => { (window.__ev ||= []).push([n, p || {}]); };"

with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        ctx.add_cookies([{"name": "muse_e2e_user", "value": UID, "url": BASE}])
        ctx.add_init_script(TRACK)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(BASE + "/welcome", wait_until="networkidle", timeout=20000)
        page.fill("#wkWorkLink", SITE)
        page.click("#wkReadPagesBtn")
        page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
        assert page.evaluate("() => localStorage.getItem('muse.setup_started_at.v1')")
        page.click("#wkStartMarketBtn")
        page.wait_for_selector("#wkScreenMarket:not([hidden])", timeout=15000)
        page.wait_for_selector("[data-watch-similar]", timeout=15000)

        # Setup continues where its start time is unknown (another device, or blocked storage):
        # the step-2 time is later than the start, so it must not stand in for it.
        page.evaluate("() => localStorage.removeItem('muse.setup_started_at.v1')")
        page.reload(wait_until="networkidle")
        page.wait_for_selector("#wkScreenMarket:not([hidden])", timeout=15000)
        page.click("#wkToAudiencesBtn")
        page.wait_for_selector("#wkScreenAudiences:not([hidden])", timeout=15000)
        page.click("#wkStartPostsBtn")
        page.wait_for_selector("#wkPostsList .wk-post-card", timeout=15000)
        done = [e[1] for e in page.evaluate("() => window.__ev || []") if e[0] == "setup_completed"]
        assert done == [{"minutes": "unknown"}], done
        assert errors == [], errors
        ctx.close()
    finally:
        browser.close()
print("SETUP_TIMING_OK")
"""


def _run(script: str, *args: str) -> str:
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")
    result = subprocess.run(
        [python_bin, "-c", script, *args],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def test_events_match_what_happened_e2e(legal_links_server: str) -> None:  # noqa: F811
    assert "EVENT_AUDIT_OK" in _run(SHELL_SCRIPT, legal_links_server, str(PHOTO))


def test_setup_time_is_unknown_without_a_start_e2e(setup_loop_server: Any) -> None:  # noqa: F811
    base_url, _stores = setup_loop_server
    cfg = ACCOUNTS["products"]
    assert "SETUP_TIMING_OK" in _run(SETUP_SCRIPT, base_url, cfg["uid"], cfg["site_url"])
