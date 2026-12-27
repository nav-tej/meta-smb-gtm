# ruff: noqa: E501  (embedded Playwright scripts)
"""Round 10 E2E: Goal-specific typed result form, honest uncounted displays, and next_change.

Verifies every requirement in docs/launch/antigravity-typed-results-ui-dec22.md against a real
local 127.0.0.1 FastAPI server using synthetic fixtures, zero model calls, zero paid calls, and
zero new API endpoints.

Covers:
1. Goal-specific result form on /progress opened from a post's log link (375 and 1440 px):
   - subscribers -> "How many new subscribers?" (signups);
   - sales -> "How many orders?" (orders);
   - leads -> "How many people asked about working with you?" (inquiries);
   - 0 vs "I don't know" (status: unknown, measured: [], no numbers) vs "Check later"
     (saves nothing, keeps log link on /progress and on Home);
   - optional extras (reach, clicks, revenue) sent only when filled and listed in measured;
   - without a post link the same typed form runs (Dec 23; the legacy form saved a blank as 0);
   - result_logged carries counted: yes | no | unknown beside has_orders.
2. Nothing reads a missing number as 0:
   - /progress shows "Not counted yet" for uncounted revenue and null net_roi_usd;
   - Home's Result row and muse-shell.js's daily brief print only counted numbers (never "null"
     or a made-up 0).
3. CampaignView.next_change on /profile#campaigns and Home's "This week's plan" (375 and 1440 px):
   - wait (with check_after formatted as a date), change_opening, check_path,
     repeat_with_one_change, measure_next_time (with safe log link), and none (hidden);
   - check_after is never shown for any kind other than wait;
   - textContent-only safety and safe link validation.
"""

from __future__ import annotations

import json
import subprocess
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _start_campaign_server

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "campaigns"


def _load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES_DIR / f"{name}.json").read_text(encoding="utf-8"))


def test_typed_results_ui_static_versions_and_safety_contracts() -> None:
    """Bumped asset versions on every loader page, safe DOM, plain copy, and event audit doc."""
    shell_pages = (
        "index.html",
        "today.html",
        "creator.html",
        "digest.html",
        "first-ad.html",
        "progress.html",
        "profile.html",
        "welcome.html",
    )
    for page in shell_pages:
        html = (REPO_ROOT / "src/api/static" / page).read_text(encoding="utf-8")
        assert "muse-shell.js?v=20261227-fp1" in html, page

    profile_html = (REPO_ROOT / "src/api/static/profile.html").read_text(encoding="utf-8")
    assert "campaign-workspace.css?v=20261224-ch1" in profile_html
    assert "campaign-workspace.js?v=20261226-recheck1" in profile_html

    for page in ("index.html", "welcome.html"):
        html = (REPO_ROOT / "src/api/static" / page).read_text(encoding="utf-8")
        assert "welcome.js?v=20261227-fp1" in html, page

    for asset in ("progress.html", "campaign-workspace.js"):
        src = (REPO_ROOT / "src/api/static" / asset).read_text(encoding="utf-8")
        assert "innerHTML" not in src, asset
        assert "outerHTML" not in src, asset
        assert "insertAdjacentHTML" not in src, asset
        assert "\u2014" not in src, asset

    welcome_js = (REPO_ROOT / "src/api/static/welcome.js").read_text(encoding="utf-8")
    fn = welcome_js[
        welcome_js.index("function syncFirstMoveCard(") : welcome_js.index(
            "let setupHeroHidLoggedOut"
        )
    ]
    assert "innerHTML" not in fn
    assert "\u2014" not in fn

    audit_doc = (REPO_ROOT / "docs/launch/EVENT_AUDIT_DEC09.md").read_text(encoding="utf-8")
    assert "counted: yes \\| no \\| unknown" in audit_doc


def test_goal_specific_result_form_and_answers_375_and_1440_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Goals (subscribers, sales, leads), 0 vs I don't know vs Check later, real route storage."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    now = datetime.now(UTC)
    posted_iso = (now - timedelta(days=5)).isoformat()

    def make_stores(suffix: str) -> dict[str, dict[str, Any]]:
        sub_doc = _load_fixture("author")
        sub_doc["onboarding"]["goal"] = "subscribers"
        sub_doc["campaigns"][0]["goal"] = "subscribers"
        sub_doc["preferences"]["profile_meta"]["research"]["first_posts"][0]["posted"] = True
        sub_doc["preferences"]["profile_meta"]["research"]["first_posts"][0]["posted_at"] = (
            posted_iso
        )
        sub_doc["outcomes"] = []

        sales_doc = _load_fixture("art")
        sales_doc["onboarding"]["goal"] = "sales"
        sales_doc["preferences"]["profile_meta"]["research"]["first_posts"][1]["posted"] = True
        sales_doc["preferences"]["profile_meta"]["research"]["first_posts"][1]["posted_at"] = (
            posted_iso
        )
        sales_doc["preferences"]["profile_meta"]["research"]["first_posts"][2]["posted"] = True
        sales_doc["preferences"]["profile_meta"]["research"]["first_posts"][2]["posted_at"] = (
            posted_iso
        )
        sales_doc["outcomes"] = []

        leads_doc = _load_fixture("services")
        leads_doc["onboarding"]["goal"] = "leads"
        leads_doc["outcomes"] = []

        return {
            f"u-sub-{suffix}": {"document": sub_doc, "version": 3, "owner_id": f"u-sub-{suffix}"},
            f"u-sales-{suffix}": {
                "document": sales_doc,
                "version": 3,
                "owner_id": f"u-sales-{suffix}",
            },
            f"u-leads-{suffix}": {
                "document": leads_doc,
                "version": 3,
                "owner_id": f"u-leads-{suffix}",
            },
        }

    stores: dict[str, dict[str, Any]] = {**make_stores("375"), **make_stores("1440")}
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=True
    )

    script = f"""
import json
from urllib.parse import urlencode
from playwright.sync_api import sync_playwright

BASE = {base!r}
TRACK = "window.museTrack = (name, props) => {{ (window.__tracked ||= []).push([name, props]); }};"

def no_overflow(page, label, width):
    ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    assert ov <= 2, f"Horizontal overflow on {{label}}@{{width}}: {{ov}}px"

def min_target_44(locator, label, width):
    box = locator.bounding_box()
    assert box is not None and box["height"] >= 44, (label, width, box)

def new_ctx(browser, uid, width):
    ctx = browser.new_context(viewport={{"width": width, "height": 900}})
    ctx.route("**/*posthog.com/**", lambda r: r.abort())
    ctx.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
    ctx.add_init_script(TRACK)
    page = ctx.new_page()
    errors = []
    posts = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    def on_req(req):
        if req.method == "POST" and req.url.split("?")[0].endswith("/api/v1/outcomes"):
            posts.append(json.loads(req.post_data or "{{}}"))
    page.on("request", on_req)
    return ctx, page, errors, posts

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for width in (375, 1440):
            # --- 1. SUBSCRIBERS: Check later saves nothing, keeps log link on page and Home; then 0 saved ---
            uid_sub = f"u-sub-{{width}}"
            ctx, page, errors, posts = new_ctx(browser, uid_sub, width)
            sub_qs = urlencode({{
                "title": "The Cedar Lighthouse Mystery",
                "channel": "email",
                "post": "book-post-1",
                "campaign": "cmp_d1e2f3a4b5c6",
            }})
            page.goto(BASE + "/progress?" + sub_qs, wait_until="networkidle", timeout=20000)
            page.wait_for_selector('#pgLogForm[data-workspace-loaded="1"]', timeout=15000)
            assert page.locator("#pgLogModal").evaluate("d => d.open") is True
            assert page.locator("#pgGoalQuestion").inner_text().strip() == "How many new subscribers?"
            assert page.locator("#pgGoalCount").get_attribute("data-goal-field") == "signups"
            # Dec 23: copies sold stay countable beside the subscribers question, split apart
            # from bookings (the old combined "Orders / bookings" box is gone).
            assert page.locator("#pgOrdersWrap").is_visible()
            assert page.locator("#pgFormOrdersLabel").inner_text().strip() == "Copies sold"
            assert page.locator("#pgBookingsWrap").is_hidden()
            assert page.locator("#pgCheckLaterBtn").is_visible()
            min_target_44(page.locator("#pgCheckLaterBtn"), "check later btn", width)
            no_overflow(page, "sub modal", width)

            # Answer: Check later -> saves nothing, keeps log link on /progress and on Home.
            page.fill("#pgGoalCount", "4")
            page.click("#pgCheckLaterBtn")
            page.wait_for_function("() => !document.getElementById('pgLogModal').open", timeout=5000)
            assert len(posts) == 0, f"Check later sent POST: {{posts}}"
            assert page.evaluate("() => (window.__tracked || []).filter(e => e[0] === 'result_logged')") == []
            assert page.evaluate("() => localStorage.getItem('muse.outcomes.' + " + repr(uid_sub) + ")") is None
            assert "post=book-post-1" in page.url and "campaign=cmp_d1e2f3a4b5c6" in page.url, page.url
            later_link = page.locator("#pgCheckLaterLink")
            assert later_link.is_visible()
            assert "post=book-post-1" in (later_link.get_attribute("href") or "")
            min_target_44(later_link, "check later link", width)
            assert page.locator("#pgMovesCount").inner_text().strip() == "0"

            # Home still keeps the log link because nothing was saved!
            page.goto(BASE + "/", wait_until="networkidle", timeout=20000)
            page.wait_for_selector("#firstMoveCard:not([hidden]) [data-row=result] a", timeout=15000)
            home_log = page.locator("#firstMoveCard [data-row=result] a")
            home_href = home_log.get_attribute("href") or ""
            assert "post=book-post-1" in home_href and "campaign=cmp_d1e2f3a4b5c6" in home_href, home_href
            assert "Log how it did" in home_log.inner_text()

            # Follow Home's log link back and save 0 as a real answer (no extras filled).
            home_log.click()
            page.wait_for_selector('#pgLogForm[data-workspace-loaded="1"]', timeout=15000)
            assert page.locator("#pgGoalQuestion").inner_text().strip() == "How many new subscribers?"
            page.fill("#pgGoalCount", "0")
            with page.expect_response(
                lambda r: r.url.split("?")[0].endswith("/api/v1/outcomes") and r.request.method == "POST",
                timeout=10000,
            ) as resp:
                page.click("#pgSubmitBtn")
            assert resp.value.status == 200, resp.value.text()
            page.wait_for_function("() => !document.getElementById('pgLogModal').open", timeout=5000)
            assert len(posts) == 1
            assert posts[0]["status"] == "reported"
            assert posts[0]["measured"] == ["signups"]
            assert posts[0]["signups"] == 0
            for omitted in ("reach", "clicks", "orders", "revenue", "inquiries", "bookings"):
                assert omitted not in posts[0], (omitted, posts[0])
            ev = [e[1] for e in page.evaluate("() => window.__tracked || []") if e[0] == "result_logged"]
            assert ev == [{{
                "page": "progress",
                "workspace": "own",
                "channel": "email",
                "has_orders": False,
                "counted": "yes",
                "saved_to": "account",
            }}], ev
            assert errors == [], errors
            ctx.close()

            # --- 2. SALES: 0 orders + optional clicks; blank goal + reach only; legacy form without post ---
            uid_sales = f"u-sales-{{width}}"
            ctx, page, errors, posts = new_ctx(browser, uid_sales, width)
            sales_qs = urlencode({{
                "title": "Why speckles happen",
                "channel": "pinterest",
                "post": "art-post-2",
                "campaign": "cmp_a1b2c3d4e5f6",
            }})
            page.goto(BASE + "/progress?" + sales_qs, wait_until="networkidle", timeout=20000)
            page.wait_for_selector('#pgLogForm[data-workspace-loaded="1"]', timeout=15000)
            assert page.locator("#pgGoalQuestion").inner_text().strip() == "How many orders?"
            assert page.locator("#pgGoalCount").get_attribute("data-goal-field") == "orders"

            # Empty submit refuses cleanly without posting fake zeros.
            page.click("#pgSubmitBtn")
            page.wait_for_selector("#pgFormError:not([hidden])", timeout=5000)
            assert "choose I don't know" in page.locator("#pgFormError").inner_text()
            assert len(posts) == 0

            # Enter 0 orders + 18 clicks, leave reach and revenue blank.
            page.fill("#pgGoalCount", "0")
            page.fill("#pgFormClicks", "18")
            with page.expect_response(
                lambda r: r.url.split("?")[0].endswith("/api/v1/outcomes") and r.request.method == "POST",
                timeout=10000,
            ) as resp:
                page.click("#pgSubmitBtn")
            assert resp.value.status == 200, resp.value.text()
            page.wait_for_function("() => !document.getElementById('pgLogModal').open", timeout=5000)
            assert posts[-1]["measured"] == ["clicks", "orders"], posts[-1]
            assert posts[-1]["orders"] == 0 and posts[-1]["clicks"] == 18
            assert "reach" not in posts[-1] and "revenue" not in posts[-1], posts[-1]
            ev = [e[1] for e in page.evaluate("() => window.__tracked || []") if e[0] == "result_logged"]
            assert ev[-1]["has_orders"] is False and ev[-1]["counted"] == "yes", ev[-1]

            # Post 3: leave goal count blank and fill only reach=45 -> counted: "no".
            sales_qs2 = urlencode({{
                "title": "A gift that gets used",
                "channel": "pinterest",
                "post": "art-post-3",
                "campaign": "cmp_a1b2c3d4e5f6",
            }})
            page.goto(BASE + "/progress?" + sales_qs2, wait_until="networkidle", timeout=20000)
            page.wait_for_selector('#pgLogForm[data-workspace-loaded="1"]', timeout=15000)
            page.fill("#pgFormReach", "45")
            with page.expect_response(
                lambda r: r.url.split("?")[0].endswith("/api/v1/outcomes") and r.request.method == "POST",
                timeout=10000,
            ) as resp:
                page.click("#pgSubmitBtn")
            assert resp.value.status == 200, resp.value.text()
            page.wait_for_function("() => !document.getElementById('pgLogModal').open", timeout=5000)
            assert posts[-1]["measured"] == ["reach"] and posts[-1]["reach"] == 45
            assert "orders" not in posts[-1], posts[-1]
            ev = [e[1] for e in page.evaluate("() => window.__tracked || []") if e[0] == "result_logged"]
            assert ev[-1]["has_orders"] is False and ev[-1]["counted"] == "no", ev[-1]

            # Without a post link (Dec 23): the same typed form, with Cancel instead of Check later,
            # so a blank is never saved as 0 here either.
            page.click("#pgOpenLogBtn")
            page.wait_for_function("() => document.getElementById('pgLogModal').open", timeout=5000)
            assert page.locator("#pgTypedGoalBox").is_visible()
            assert page.locator("#pgGoalQuestion").inner_text().strip() == "How many orders?"
            assert page.locator("#pgOrdersWrap").is_hidden()
            assert page.locator("#pgCheckLaterBtn").is_hidden()
            assert page.locator("#pgCancelBtn").is_visible()
            page.fill("#pgFormTitle", "Offline market stall")
            page.fill("#pgGoalCount", "2")
            page.fill("#pgFormRevenue", "96")
            with page.expect_response(
                lambda r: r.url.split("?")[0].endswith("/api/v1/outcomes") and r.request.method == "POST",
                timeout=10000,
            ) as resp:
                page.click("#pgSubmitBtn")
            assert resp.value.status == 200, resp.value.text()
            assert posts[-1]["status"] == "reported", posts[-1]
            assert posts[-1]["measured"] == ["orders", "revenue"], posts[-1]
            assert posts[-1]["orders"] == 2 and posts[-1]["revenue"] == 96
            for omitted in ("reach", "clicks", "inquiries", "bookings", "signups"):
                assert omitted not in posts[-1], (omitted, posts[-1])
            no_overflow(page, "sales results", width)
            assert errors == [], errors
            ctx.close()

            # --- 3. LEADS: "I don't know" sends status: unknown with zero numbers; then inquiries count ---
            uid_leads = f"u-leads-{{width}}"
            ctx, page, errors, posts = new_ctx(browser, uid_leads, width)
            leads_qs = urlencode({{
                "title": "The CRM field nobody fills in",
                "channel": "linkedin",
                "post": "svc-post-3",
                "campaign": "cmp_b1c2d3e4f5a6",
            }})
            page.goto(BASE + "/progress?" + leads_qs, wait_until="networkidle", timeout=20000)
            page.wait_for_selector('#pgLogForm[data-workspace-loaded="1"]', timeout=15000)
            assert (
                page.locator("#pgGoalQuestion").inner_text().strip()
                == "How many people asked about working with you?"
            )
            assert page.locator("#pgGoalCount").get_attribute("data-goal-field") == "inquiries"
            no_overflow(page, "leads modal", width)

            # Even if user typed something first, switching to "I don't know" drops all numbers!
            page.fill("#pgGoalCount", "7")
            page.fill("#pgFormReach", "500")
            page.check("#pgChoiceUnknown")
            assert page.locator("#pgGoalNumberWrap").is_hidden()
            assert page.locator("#pgExtrasWrap").is_hidden()
            assert page.locator("#pgUnknownNote").is_visible()
            with page.expect_response(
                lambda r: r.url.split("?")[0].endswith("/api/v1/outcomes") and r.request.method == "POST",
                timeout=10000,
            ) as resp:
                page.click("#pgSubmitBtn")
            assert resp.value.status == 200, resp.value.text()
            page.wait_for_function("() => !document.getElementById('pgLogModal').open", timeout=5000)
            assert posts[-1]["status"] == "unknown" and posts[-1]["measured"] == [], posts[-1]
            for key in ("reach", "clicks", "orders", "revenue", "signups", "inquiries", "bookings"):
                assert key not in posts[-1], (key, posts[-1])
            ev = [e[1] for e in page.evaluate("() => window.__tracked || []") if e[0] == "result_logged"]
            assert ev[-1] == {{
                "page": "progress",
                "workspace": "own",
                "channel": "linkedin",
                "has_orders": False,
                "counted": "unknown",
                "saved_to": "account",
            }}, ev[-1]

            # Now log a numeric leads answer (inquiries=2, never orders).
            leads_qs2 = urlencode({{
                "title": "What a GTM audit finds",
                "channel": "linkedin",
                "post": "svc-post-2",
                "campaign": "cmp_b1c2d3e4f5a6",
            }})
            page.goto(BASE + "/progress?" + leads_qs2, wait_until="networkidle", timeout=20000)
            page.wait_for_selector('#pgLogForm[data-workspace-loaded="1"]', timeout=15000)
            page.fill("#pgGoalCount", "2")
            with page.expect_response(
                lambda r: r.url.split("?")[0].endswith("/api/v1/outcomes") and r.request.method == "POST",
                timeout=10000,
            ) as resp:
                page.click("#pgSubmitBtn")
            assert resp.value.status == 200, resp.value.text()
            assert posts[-1]["status"] == "reported" and posts[-1]["measured"] == ["inquiries"]
            assert posts[-1]["inquiries"] == 2 and "orders" not in posts[-1], posts[-1]
            ev = [e[1] for e in page.evaluate("() => window.__tracked || []") if e[0] == "result_logged"]
            assert ev[-1]["has_orders"] is False and ev[-1]["counted"] == "yes", ev[-1]
            assert errors == [], errors
            ctx.close()
    finally:
        browser.close()
print("GOALS_AND_ANSWERS_OK")
"""

    try:
        proc = subprocess.run(
            [pw_python, "-c", script], capture_output=True, text=True, check=False, timeout=240
        )
        assert proc.returncode == 0, (
            f"STDOUT:\n{proc.stdout[-4000:]}\nSTDERR:\n{proc.stderr[-4000:]}"
        )
        assert "GOALS_AND_ANSWERS_OK" in proc.stdout
        assert live_calls == []

        # Verify exact stored workspace documents for both 375 and 1440 runs.
        for suffix in ("375", "1440"):
            sub_saved = stores[f"u-sub-{suffix}"]["document"]["outcomes"]
            assert len(sub_saved) == 1, sub_saved
            assert sub_saved[0]["status"] == "reported"
            assert sub_saved[0]["measured"] == ["signups"]
            assert sub_saved[0]["signups"] == 0
            for omitted in ("reach", "clicks", "orders", "revenue", "inquiries", "bookings"):
                assert omitted not in sub_saved[0], (omitted, sub_saved[0])

            sales_saved = stores[f"u-sales-{suffix}"]["document"]["outcomes"]
            assert len(sales_saved) == 3, sales_saved
            assert sales_saved[0]["measured"] == ["clicks", "orders"]
            assert sales_saved[0]["orders"] == 0 and sales_saved[0]["clicks"] == 18
            assert "reach" not in sales_saved[0] and "revenue" not in sales_saved[0]
            assert sales_saved[1]["measured"] == ["reach"] and sales_saved[1]["reach"] == 45
            assert "orders" not in sales_saved[1]
            assert sales_saved[2]["measured"] == ["orders", "revenue"], sales_saved[2]
            assert sales_saved[2]["orders"] == 2 and sales_saved[2]["revenue"] == 96

            leads_saved = stores[f"u-leads-{suffix}"]["document"]["outcomes"]
            assert len(leads_saved) == 2, leads_saved
            assert leads_saved[0]["status"] == "unknown" and leads_saved[0]["measured"] == []
            for key in ("reach", "clicks", "orders", "revenue", "signups", "inquiries", "bookings"):
                assert key not in leads_saved[0], (key, leads_saved[0])
            assert leads_saved[1]["measured"] == ["inquiries"] and leads_saved[1]["inquiries"] == 2
            assert "orders" not in leads_saved[1]
    finally:
        server.should_exit = True
        thread.join(timeout=3)


def test_missing_numbers_never_shown_as_null_or_zero_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Typed results with missing counts never render 'null' or fake 0 on /progress, Home or shell."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    # Account A: subscribers goal with a measured 0 signups only (no reach/clicks/orders/revenue).
    zero_doc = _load_fixture("author")
    zero_doc["onboarding"]["goal"] = "subscribers"
    zero_doc["campaigns"][0]["goal"] = "subscribers"
    zero_doc["preferences"]["profile_meta"]["research"]["first_posts"][0]["posted"] = True
    zero_doc["preferences"]["profile_meta"]["research"]["first_posts"][0]["posted_at"] = (
        "2026-12-03T12:00:00+00:00"
    )
    zero_doc["outcomes"] = [
        {
            "id": "out-sub-zero",
            "title": "Chapter one email note",
            "date": "2026-12-05",
            "channel": "email",
            "minutes": 20,
            "signups": 0,
            "measured": ["signups"],
            "status": "reported",
            "post_id": "book-post-1",
            "campaign_id": "cmp_d1e2f3a4b5c6",
            "created_at": "2026-12-05T14:00:00+00:00",
        }
    ]

    # Account B: "I don't know" typed result (all counts null) on a paid $12 plan so net_roi_usd would
    # have wrongly shown -$12 under the old fallback.
    unk_doc = _load_fixture("art")
    unk_doc["outcomes"] = [
        {
            "id": "out-art-unknown",
            "title": "Speckled stoneware mug",
            "date": "2026-12-05",
            "channel": "pinterest",
            "minutes": 15,
            "measured": [],
            "status": "unknown",
            "post_id": "art-post-1",
            "campaign_id": "cmp_a1b2c3d4e5f6",
            "created_at": "2026-12-05T14:00:00+00:00",
        }
    ]

    stores: dict[str, dict[str, Any]] = {
        "u-zero-only": {"document": zero_doc, "version": 4, "owner_id": "u-zero-only"},
        "u-unknown-only": {"document": unk_doc, "version": 4, "owner_id": "u-unknown-only"},
    }
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=True
    )

    # Wire daily_brief's workspace loader (not patched by _start_campaign_server) and give
    # u-unknown-only a paid Starter ($12/mo) plan so net_roi_usd fallback bug would stand out.
    import src.api.outcomes as outcomes_api
    import src.services.daily_brief as daily_brief_svc

    async def fake_brief_load(session: Any) -> dict[str, Any]:
        return deepcopy(stores[session.user_id])

    async def starter_plan(account: Any) -> float:
        return 12.0 if account and account.user_id == "u-unknown-only" else 0.0

    monkeypatch.setattr(daily_brief_svc, "load_workspace", fake_brief_load)
    monkeypatch.setattr(outcomes_api, "_get_account_plan_cost", starter_plan)

    script = f"""
from playwright.sync_api import sync_playwright

BASE = {base!r}

def check_no_null(text, where):
    assert "null" not in text.lower(), f"Leaked 'null' on {{where}}: {{text!r}}"
    assert "nan" not in text.lower(), f"Leaked 'NaN' on {{where}}: {{text!r}}"
    assert "undefined" not in text.lower(), f"Leaked 'undefined' on {{where}}: {{text!r}}"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for width in (375, 1440):
            # --- Account A: signups=0 only (all other counts unmeasured) ---
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-zero-only", "url": BASE}}])
            ctx.add_init_script(
                "try {{ localStorage.setItem('muse.autoimport.tried.v1:u-zero-only', 'today,create'); }} catch (_) {{}}"
            )
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            # 1. /progress
            page.goto(BASE + "/progress", wait_until="networkidle", timeout=20000)
            page.wait_for_function(
                "() => document.getElementById('pgMovesCount')?.textContent === '1'",
                timeout=15000,
            )
            assert page.locator("#pgRevenue").inner_text().strip() == "Not counted yet"
            assert page.locator("#pgNetReturn").inner_text().strip() == "Not counted yet"
            timeline = page.locator("#pgTimelineList").inner_text()
            check_no_null(timeline, f"progress zero@{{width}}")
            assert "New subscribers: 0" in timeline, timeline
            for bad in ("Reach:", "Clicks:", "Orders:", "Revenue:", "$0"):
                assert bad not in timeline, (bad, timeline)

            # 2. Home
            page.goto(BASE + "/", wait_until="networkidle", timeout=20000)
            page.wait_for_selector("#firstMoveCard:not([hidden]) [data-row=result]", timeout=15000)
            home_res = page.locator("#firstMoveCard [data-row=result]").inner_text()
            check_no_null(home_res, f"home zero@{{width}}")
            assert "0 new subscribers" in home_res, home_res
            for bad in ("0 orders", "0 clicks", "0 reached", "$0"):
                assert bad not in home_res.lower(), (bad, home_res)

            # 3. Shell daily brief on /today
            page.goto(BASE + "/today", wait_until="networkidle", timeout=20000)
            page.click("#msBrief.is-folded .ms-brief-toggle")  # one tap opens the brief
            page.wait_for_function(
                "() => (document.getElementById('msBrief')?.innerText || '').includes('Chapter one email note')",
                timeout=15000,
            )
            brief_text = page.locator("#msBrief").inner_text()
            check_no_null(brief_text, f"shell brief zero@{{width}}")
            assert "0 new subscribers" in brief_text, brief_text
            for bad in ("reached", "0 clicks", "0 orders", "$0 revenue", "$null"):
                assert bad not in brief_text.lower(), (bad, brief_text)
            assert errors == [], errors
            ctx.close()

            # --- Account B: status="unknown" on a $12/mo plan ---
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-unknown-only", "url": BASE}}])
            ctx.add_init_script(
                "try {{ localStorage.setItem('muse.autoimport.tried.v1:u-unknown-only', 'today,create'); }} catch (_) {{}}"
            )
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            # 1. /progress: revenue and net return BOTH say "Not counted yet" (never -$12 or $0!)
            page.goto(BASE + "/progress", wait_until="networkidle", timeout=20000)
            page.wait_for_function(
                "() => document.getElementById('pgMovesCount')?.textContent === '1'",
                timeout=15000,
            )
            assert page.locator("#pgPlanCost").inner_text().strip() == "$12/mo"
            assert page.locator("#pgRevenue").inner_text().strip() == "Not counted yet"
            assert page.locator("#pgNetReturn").inner_text().strip() == "Not counted yet"
            timeline = page.locator("#pgTimelineList").inner_text()
            check_no_null(timeline, f"progress unknown@{{width}}")
            assert "Numbers not known yet" in timeline, timeline
            for bad in ("Orders: 0", "Clicks: 0", "Reach: 0", "$0", "-$12", "$-12"):
                assert bad not in timeline, (bad, timeline)

            # 2. Home
            page.goto(BASE + "/", wait_until="networkidle", timeout=20000)
            page.wait_for_selector("#firstMoveCard:not([hidden]) [data-row=result]", timeout=15000)
            home_res = page.locator("#firstMoveCard [data-row=result]").inner_text()
            check_no_null(home_res, f"home unknown@{{width}}")
            assert "numbers not known yet" in home_res.lower(), home_res
            for bad in ("0 orders", "0 clicks", "0 reached", "$0"):
                assert bad not in home_res.lower(), (bad, home_res)

            # 3. Shell daily brief on /today
            page.goto(BASE + "/today", wait_until="networkidle", timeout=20000)
            page.click("#msBrief.is-folded .ms-brief-toggle")  # one tap opens the brief
            page.wait_for_function(
                "() => (document.getElementById('msBrief')?.innerText || '').includes('Speckled stoneware mug')",
                timeout=15000,
            )
            brief_text = page.locator("#msBrief").inner_text()
            check_no_null(brief_text, f"shell brief unknown@{{width}}")
            assert "Numbers not known yet" in brief_text, brief_text
            for bad in ("0 orders", "0 clicks", "0 reached", "$0 revenue", "null"):
                assert bad not in brief_text.lower(), (bad, brief_text)

            # 4. Campaign card evidence on /profile#campaigns
            page.goto(BASE + "/profile#campaigns", wait_until="networkidle", timeout=20000)
            ev = page.locator('[data-campaign-evidence="cmp_a1b2c3d4e5f6"]')
            ev.wait_for(state="visible", timeout=15000)
            ev_text = ev.inner_text()
            check_no_null(ev_text, f"card evidence unknown@{{width}}")
            assert "numbers not known yet" in ev_text.lower(), ev_text
            for bad in ("0 orders", "0 clicks", "0 reached", "$0"):
                assert bad not in ev_text.lower(), (bad, ev_text)
            assert errors == [], errors
            ctx.close()
    finally:
        browser.close()
print("NO_FAKE_ZERO_OR_NULL_OK")
"""

    try:
        proc = subprocess.run(
            [pw_python, "-c", script], capture_output=True, text=True, check=False, timeout=240
        )
        assert proc.returncode == 0, (
            f"STDOUT:\n{proc.stdout[-4000:]}\nSTDERR:\n{proc.stderr[-4000:]}"
        )
        assert "NO_FAKE_ZERO_OR_NULL_OK" in proc.stdout
        assert live_calls == []
    finally:
        server.should_exit = True
        thread.join(timeout=3)


def test_next_change_on_campaign_card_and_home_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """next_change on /profile#campaigns and Home for wait, change_opening, check_path, repeat_with_one_change, measure_next_time, none, and check_after guard."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    now = datetime.now(UTC)
    recent_posted = (now - timedelta(hours=12)).isoformat()
    old_posted = (now - timedelta(days=10)).isoformat()
    expected_wait_dt = now - timedelta(hours=12) + timedelta(days=3)
    expected_wait_month = expected_wait_dt.strftime("%b")

    # 1. wait: posted 12 hours ago, no result yet (3-day review window active)
    wait_doc = _load_fixture("art")
    wait_doc["preferences"]["profile_meta"]["research"]["first_posts"][0]["posted"] = True
    wait_doc["preferences"]["profile_meta"]["research"]["first_posts"][0]["posted_at"] = (
        recent_posted
    )
    wait_doc["outcomes"] = []

    # 2. change_opening: 40 people saw it and nobody clicked
    opening_doc = _load_fixture("art")
    opening_doc["preferences"]["profile_meta"]["research"]["first_posts"][0]["posted_at"] = (
        old_posted
    )
    opening_doc["outcomes"] = [
        {
            "id": "out-open-1",
            "title": "Speckled stoneware mug",
            "date": "2026-12-10",
            "channel": "pinterest",
            "minutes": 15,
            "reach": 40,
            "clicks": 0,
            "measured": ["reach", "clicks"],
            "status": "reported",
            "post_id": "art-post-1",
            "campaign_id": "cmp_a1b2c3d4e5f6",
            "created_at": (now - timedelta(days=2)).isoformat(),
        }
    ]

    # 3. check_path: subscribers goal, 12 clicked and 0 signups
    path_doc = _load_fixture("author")
    path_doc["onboarding"]["goal"] = "subscribers"
    path_doc["campaigns"][0]["goal"] = "subscribers"
    path_doc["preferences"]["profile_meta"]["research"]["first_posts"][0]["posted"] = True
    path_doc["preferences"]["profile_meta"]["research"]["first_posts"][0]["posted_at"] = old_posted
    path_doc["outcomes"] = [
        {
            "id": "out-path-1",
            "title": "The Cedar Lighthouse Mystery",
            "date": "2026-12-10",
            "channel": "email",
            "minutes": 20,
            "clicks": 12,
            "signups": 0,
            "measured": ["clicks", "signups"],
            "status": "reported",
            "post_id": "book-post-1",
            "campaign_id": "cmp_d1e2f3a4b5c6",
            "created_at": (now - timedelta(days=2)).isoformat(),
        }
    ]

    # 4. repeat_with_one_change: leads goal, 2 inquiries (also has paused campaign -> none!)
    repeat_doc = _load_fixture("services")
    repeat_doc["onboarding"]["goal"] = "leads"
    repeat_doc["outcomes"] = [
        {
            "id": "out-rep-1",
            "title": "GTM audit",
            "date": "2026-12-10",
            "channel": "linkedin",
            "minutes": 25,
            "inquiries": 2,
            "measured": ["inquiries"],
            "status": "reported",
            "post_id": "svc-post-3",
            "campaign_id": "cmp_b1c2d3e4f5a6",
            "created_at": (now - timedelta(days=1)).isoformat(),
        }
    ]

    # 5. measure_next_time: posted 10 days ago, no result logged -> offers log link
    measure_doc = _load_fixture("art")
    measure_doc["preferences"]["profile_meta"]["research"]["first_posts"][0]["posted_at"] = (
        old_posted
    )
    measure_doc["outcomes"] = []

    stores: dict[str, dict[str, Any]] = {
        "u-nc-wait": {"document": deepcopy(wait_doc), "version": 3, "owner_id": "u-nc-wait"},
        "u-nc-open": {"document": deepcopy(opening_doc), "version": 3, "owner_id": "u-nc-open"},
        "u-nc-path": {"document": deepcopy(path_doc), "version": 3, "owner_id": "u-nc-path"},
        "u-nc-repeat": {"document": deepcopy(repeat_doc), "version": 3, "owner_id": "u-nc-repeat"},
        "u-nc-measure": {
            "document": deepcopy(measure_doc),
            "version": 3,
            "owner_id": "u-nc-measure",
        },
    }
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=True
    )

    cases = [
        {
            "uid": "u-nc-wait",
            "cid": "cmp_a1b2c3d4e5f6",
            "kind": "wait",
            "why": "Your post is still new, so it's too early to judge it.",
            "keep": "Your post as it is",
            "change": "Nothing yet",
            "has_check_after": True,
            "has_log_link": False,
        },
        {
            "uid": "u-nc-open",
            "cid": "cmp_a1b2c3d4e5f6",
            "kind": "change_opening",
            "why": "40 people saw it and nobody clicked.",
            "keep": "Your offer and where you posted it",
            "change": "The opening line",
            "has_check_after": False,
            "has_log_link": False,
        },
        {
            "uid": "u-nc-path",
            "cid": "cmp_d1e2f3a4b5c6",
            "kind": "check_path",
            "why": "12 people clicked and nobody signed up.",
            "keep": "Your post",
            "change": "Check the link, form or checkout on a phone",
            "has_check_after": False,
            "has_log_link": False,
        },
        {
            "uid": "u-nc-repeat",
            "cid": "cmp_b1c2d3e4f5a6",
            "kind": "repeat_with_one_change",
            "why": "It brought in 2 inquiries.",
            "keep": "What worked in this post",
            "change": "One thing, like the opening line or the photo",
            "has_check_after": False,
            "has_log_link": False,
        },
        {
            "uid": "u-nc-measure",
            "cid": "cmp_a1b2c3d4e5f6",
            "kind": "measure_next_time",
            "why": "We don't have a result for your last post.",
            "keep": "Your offer and channel",
            "change": "Count orders on your next post",
            "has_check_after": False,
            "has_log_link": True,
        },
    ]

    script = f"""
import json
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

BASE = {base!r}
CASES = json.loads({json.dumps(cases)!r})
WAIT_MONTH = {expected_wait_month!r}

def no_overflow(page, label, width):
    ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    assert ov <= 2, f"Horizontal overflow on {{label}}@{{width}}: {{ov}}px"

def assert_nc(box, case, where, width):
    assert box.is_visible(), f"Missing next_change on {{where}}@{{width}}"
    assert box.get_attribute("data-next-change-kind") == case["kind"]
    assert box.locator("[data-next-change-why]").inner_text().strip() == case["why"]
    assert case["keep"] in box.locator("[data-next-change-keep]").inner_text()
    assert case["change"] in box.locator("[data-next-change-change]").inner_text()
    text = box.inner_text()
    assert "Muse" not in text and "\\u2014" not in text, text
    check_el = box.locator("[data-next-change-check-after]")
    if case["has_check_after"]:
        assert check_el.count() == 1 and check_el.is_visible()
        check_text = check_el.inner_text()
        assert "Check again:" in check_text and WAIT_MONTH in check_text, check_text
    else:
        assert check_el.count() == 0, f"Unexpected check_after on {{case['kind']}} ({{where}})"
        assert "Check again:" not in text, text
    log_el = box.locator("[data-next-change-log-link]")
    if case["has_log_link"]:
        assert log_el.count() == 1 and log_el.is_visible()
        href = log_el.get_attribute("href") or ""
        assert href.startswith("/progress?"), href
        assert log_el.bounding_box()["height"] >= 44, (where, width)
    else:
        assert log_el.count() == 0, f"Unexpected log link on {{case['kind']}} ({{where}})"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for width in (375, 1440):
            for case in CASES:
                ctx = browser.new_context(viewport={{"width": width, "height": 900}})
                ctx.add_cookies([{{"name": "muse_e2e_user", "value": case["uid"], "url": BASE}}])
                page = ctx.new_page()
                errors = []
                cmp_calls = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on(
                    "request",
                    lambda r: cmp_calls.append(r.url)
                    if r.method == "GET" and urlsplit(r.url).path == "/api/v1/campaigns"
                    else None,
                )

                # 1. Campaign card on /profile#campaigns
                page.goto(BASE + "/profile#campaigns", wait_until="networkidle", timeout=20000)
                card = page.locator(f'.cw-campaign-card[data-campaign-id="{{case["cid"]}}"]')
                card.wait_for(state="visible", timeout=15000)
                card_nc = card.locator(f'[data-campaign-next-change="{{case["cid"]}}"]')
                assert_nc(card_nc, case, f"card:{{case['kind']}}", width)
                assert len(cmp_calls) == 1, cmp_calls
                if case["uid"] == "u-nc-repeat":
                    # Paused campaign gets kind="none" -> no next_change block rendered.
                    paused = page.locator('.cw-campaign-card[data-campaign-id="cmp_c1d2e3f4a5b6"]')
                    assert paused.locator("[data-campaign-next-change]").count() == 0
                no_overflow(page, f"profile:{{case['kind']}}", width)

                # 2. Home's "This week's plan"
                cmp_calls.clear()
                page.goto(BASE + "/", wait_until="networkidle", timeout=20000)
                page.wait_for_selector("#firstMoveCard:not([hidden])", timeout=15000)
                home_nc = page.locator(f'#firstMoveCard [data-home-next-change="{{case["cid"]}}"]')
                assert_nc(home_nc, case, f"home:{{case['kind']}}", width)
                assert page.locator("#firstMoveCard .first-move-btn.primary").count() == 1
                assert len(cmp_calls) == 1, cmp_calls
                no_overflow(page, f"home:{{case['kind']}}", width)
                assert errors == [], (case["kind"], width, errors)
                ctx.close()

        # 3. Guard: even if a non-wait kind carries check_after, NEVER display it (card & Home).
        #    Also check hostile markup in why stays text-only and javascript: log_href is refused.
        ctx = browser.new_context(viewport={{"width": 1440, "height": 900}})
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-nc-open", "url": BASE}}])
        page = ctx.new_page()
        hostile_why = '<img src=x onerror="window.__xssNC=1">40 people saw it and nobody clicked.'

        def tamper_non_wait(route):
            resp = route.fetch()
            body = resp.json()
            for v in body.get("campaigns", []):
                if v.get("next_change", {{}}).get("kind") == "change_opening":
                    v["next_change"]["check_after"] = "2026-12-29T12:00:00+00:00"
                    v["next_change"]["why"] = hostile_why
            route.fulfill(response=resp, body=json.dumps(body))

        page.route("**/api/v1/campaigns", tamper_non_wait)

        for path, selector in (
            ("/profile#campaigns", '[data-campaign-next-change="cmp_a1b2c3d4e5f6"]'),
            ("/", '#firstMoveCard [data-home-next-change="cmp_a1b2c3d4e5f6"]'),
        ):
            page.goto(BASE + path, wait_until="networkidle", timeout=20000)
            nc = page.locator(selector)
            nc.wait_for(state="visible", timeout=15000)
            assert nc.locator("[data-next-change-check-after]").count() == 0, (
                f"check_after leaked on change_opening at {{path}}!"
            )
            assert "Check again:" not in nc.inner_text(), nc.inner_text()
            assert "Dec 29" not in nc.inner_text(), nc.inner_text()
            assert page.evaluate("() => window.__xssNC") is None
            assert nc.locator("img").count() == 0
            assert nc.locator("[data-next-change-why]").text_content() == hostile_why
        ctx.close()

        # 4. Unsafe javascript: log_href on measure_next_time is refused on both card and Home.
        ctx = browser.new_context(viewport={{"width": 1440, "height": 900}})
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-nc-measure", "url": BASE}}])
        page = ctx.new_page()

        def tamper_href(route):
            resp = route.fetch()
            body = resp.json()
            for v in body.get("campaigns", []):
                v["log_href"] = "javascript:alert(1)"
            route.fulfill(response=resp, body=json.dumps(body))

        page.route("**/api/v1/campaigns", tamper_href)
        for path, selector in (
            ("/profile#campaigns", '[data-campaign-next-change="cmp_a1b2c3d4e5f6"]'),
            ("/", '#firstMoveCard [data-home-next-change="cmp_a1b2c3d4e5f6"]'),
        ):
            page.goto(BASE + path, wait_until="networkidle", timeout=20000)
            nc = page.locator(selector)
            nc.wait_for(state="visible", timeout=15000)
            assert nc.locator("[data-next-change-log-link]").count() == 0, (
                f"Unsafe javascript: log_href rendered at {{path}}!"
            )
        ctx.close()
    finally:
        browser.close()
print("NEXT_CHANGE_UI_OK")
"""

    try:
        proc = subprocess.run(
            [pw_python, "-c", script], capture_output=True, text=True, check=False, timeout=240
        )
        assert proc.returncode == 0, (
            f"STDOUT:\n{proc.stdout[-4000:]}\nSTDERR:\n{proc.stderr[-4000:]}"
        )
        assert "NEXT_CHANGE_UI_OK" in proc.stdout
        assert live_calls == []
    finally:
        server.should_exit = True
        thread.join(timeout=3)
