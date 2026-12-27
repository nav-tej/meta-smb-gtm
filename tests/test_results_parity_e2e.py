# ruff: noqa: E501  (embedded Playwright scripts)
"""Results page parity with PR #63, on PR #64's typed contract and round 10's form (Dec 23).

Every behavior PR #63's `tests/test_goal_results_e2e.py` checked, rebuilt on `measured` and
`status: reported | unknown` (never #63's `metrics_version` or `primary_metric`), plus the retry
key `request_id`. Local 127.0.0.1 server, synthetic fixtures, no model calls:

1. The goal's question comes from the owner's workspace (`?goal=` in the address is ignored),
   leads the form, takes the keyboard focus and stays in view with Save at 375 x 667.
2. 0 is kept apart from a blank on every path: a post link, Create's starter link (title only),
   no link, signed out and the sample shop.
3. Revenue: an unknown amount is never $0 or a loss. Partial coverage is stated ("Counted on 1 of
   2 results") and net return waits for revenue on every result. An older (legacy) 0 may have been a
   blank, so it never counts.
4. Failed saves (offline, a timeout, 409, 422, 5xx, an account change in flight, a server that
   can't confirm typed fields) keep the form, count nothing and say why in plain words.
5. `request_id`: sent with every account save, reused for the same unchanged submission after a
   failed or timed-out save, new for a changed form; a replayed reply never adds a second row.
6. Authors see copies sold (never orders, products, shops or artworks); consultants log inquiries
   and bookings apart; older results stay recognizable ("Older result (combined counts)").
7. After a save tied to a campaign, the campaign's server-worded `next_change` (one read after the
   save, none on load); `check_after` only for `wait`.
8. Labels, contrast and tap targets with the dialog open (the 375 px audit from
   `tests/test_mobile_keyboard_e2e.py`), no horizontal overflow at 375 and 1440 px.

Screenshots go to `$MUSE_RESULTS_PARITY_SHOTS` only when it is set.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _start_campaign_server
from tests.test_mobile_keyboard_e2e import AUDIT_PAGE_JS

REPO_ROOT = Path(__file__).resolve().parents[1]
PROGRESS_HTML = REPO_ROOT / "src/api/static/progress.html"
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "campaigns"

# The page's own sentences (progress.html `MSG`), asserted exactly.
MSG = {
    "offline": "We could not reach the server, so this result is not saved yet. Check your connection and try again.",
    "timeout": "Saving is taking too long, so we stopped waiting. Your numbers are still here. Try again in a moment.",
    "accountChanged": "Your account changed while we were saving, so we didn't add this result here. Reload to check your results before you log it again.",
    "unconfirmed": "We couldn't confirm your numbers were saved the way you typed them. Reload the page and check this result before you log it again.",
    "checkNumbers": "Check the numbers: use whole numbers 0 or higher, and leave a box blank if you didn't count it.",
    "serverDown": "We could not save this result just now. Your numbers are still here, so try again in a moment.",
    "nothing": "Add a number you counted, or choose I don't know.",
    "savedAccount": "Saved to your account.",
    "savedDevice": "Saved on this device.",
    "alreadySaved": "Already saved: this is the result you logged before, so we didn't add it again.",
}

# A result logged with the old form: one box for clicks and inquiries, one for orders and
# bookings, and a blank saved as 0.
LEGACY_BOOK_ROW = {
    "id": "legacy-book-1",
    "title": "Earlier book note",
    "date": "2026-12-12",
    "channel": "facebook_feed",
    "minutes": 15,
    "reach": 0,
    "clicks": 11,
    "orders": 1,
    "revenue": 18.0,
    "notes": None,
    "created_at": "2026-12-12T15:00:00+00:00",
}

PRELUDE = r'''
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from playwright.sync_api import sync_playwright

BASE = __BASE__
SHOTS = __SHOTS__
AUDIT_PAGE_JS = __AUDIT__
MSG = __MSG__
TRACK = "window.museTrack = (name, props) => { (window.__tracked ||= []).push([name, props]); };"
BOOK_WORDS = re.compile(r"\b(products?|shops?|artworks?|orders?)\b", re.I)
REQ_ID = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
COUNTS = ("reach", "clicks", "orders", "revenue", "signups", "inquiries", "bookings")
OPEN = "() => document.getElementById('pgLogModal').open === true"
CLOSED = "() => document.getElementById('pgLogModal').open === false"
LOADED = '#pgLogForm[data-workspace-loaded="1"]'


def shot(page, name):
    # The dialog as the viewport shows it; a saved page whole.
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(SHOTS) / name), full_page="-saved-" in name)


def no_overflow(page, label):
    ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    assert ov <= 1, f"horizontal overflow on {label}: {ov}px"


def audit(page, label):
    # Names and contrast at every width; 44 px tap targets on phones, as the 375 px audit does.
    phone = page.viewport_size["width"] <= 480
    res = page.evaluate(
        AUDIT_PAGE_JS, {"allowUnnamedIds": [], "checkContrast": True, "checkTapTargets": phone}
    )
    assert not res["unnamed"], (label, res["unnamed"])
    assert not res["lowContrast"], (label, res["lowContrast"])
    assert not res["smallPrimary"], (label, res["smallPrimary"])
    assert res["overflow"] <= 1, (label, res["overflow"])


def events(page, name="result_logged"):
    return [e[1] for e in page.evaluate("() => window.__tracked || []") if e[0] == name]


def active_id(page):
    return page.evaluate("() => (document.activeElement && document.activeElement.id) || ''")


def new_ctx(browser, width, height, uid=None):
    ctx = browser.new_context(viewport={"width": width, "height": height})
    ctx.route("**/*posthog.com/**", lambda r: r.abort())
    if uid:
        ctx.add_cookies([{"name": "muse_e2e_user", "value": uid, "url": BASE}])
    ctx.add_init_script(TRACK)
    page = ctx.new_page()
    errors, posts, api = [], [], []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def on_req(req):
        path = urlsplit(req.url).path
        if path.startswith("/api/v1/"):
            api.append((req.method, path))
        if req.method == "POST" and path == "/api/v1/outcomes":
            posts.append(json.loads(req.post_data or "{}"))

    page.on("request", on_req)
    return ctx, page, errors, posts, api


def log_link(**params):
    return BASE + "/progress?" + urlencode(params)


def is_outcome_post(r):
    return urlsplit(r.url).path == "/api/v1/outcomes" and r.request.method == "POST"


def save(page):
    with page.expect_response(is_outcome_post, timeout=10000) as resp:
        page.click("#pgSubmitBtn")
    return resp.value


def wait_error(page, text):
    page.wait_for_function(
        "(t) => { const el = document.getElementById('pgFormError');"
        " return el && !el.hidden && el.textContent.trim() === t; }",
        arg=text,
        timeout=10000,
    )


def local_rows(page, key):
    return json.loads(page.evaluate("(k) => localStorage.getItem(k) || '[]'", key))


def check_next_step(page, bodies, cid):
    """The card shows the server's next_change for this campaign, word for word."""
    page.wait_for_selector("#pgNextStepCard:not([hidden])", timeout=10000)
    view = next(v for v in bodies[-1]["campaigns"] if v["campaign"]["id"] == cid)
    nc = view["next_change"]
    card = page.locator("#pgNextStepCard")
    assert card.get_attribute("data-next-change-kind") == nc["kind"], nc
    assert card.locator("[data-next-change-why]").inner_text().strip() == nc["why"].strip()
    for key, lead in (("keep", "Keep: "), ("change", "Change: ")):
        if (nc.get(key) or "").strip():
            got = card.locator(f"[data-next-change-{key}]").inner_text().strip()
            assert got == lead + nc[key].strip(), (key, got, nc)
    check = card.locator("[data-next-change-check-after]")
    if nc["kind"] == "wait" and nc.get("check_after"):
        assert check.count() == 1 and check.inner_text().startswith("Check again: "), nc
    else:
        assert check.count() == 0, f"check_after shown for {nc['kind']}"
        assert "Check again" not in card.inner_text()
    link = page.locator("#pgNextStepCampaignLink")
    assert link.get_attribute("href") == f"/profile?campaign={cid}#campaigns"
    assert link.bounding_box()["height"] >= 44
    text = card.inner_text()
    assert "Muse" not in text and "—" not in text and "guarantee" not in text.lower(), text
    return nc
'''


def _script(body: str, base: str, shots: str = "") -> str:
    return (
        PRELUDE.replace("__BASE__", repr(base))
        .replace("__SHOTS__", repr(shots))
        .replace("__AUDIT__", repr(AUDIT_PAGE_JS))
        .replace("__MSG__", repr(MSG))
        + body
    )


def _run(script: str, marker: str, timeout: int = 300) -> None:
    pw_python = _find_playwright_python()
    assert pw_python
    proc = subprocess.run(
        [pw_python, "-c", script], capture_output=True, text=True, check=False, timeout=timeout
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout[-6000:]}\nSTDERR:\n{proc.stderr[-6000:]}"
    assert marker in proc.stdout, proc.stdout[-2000:]


def _load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES_DIR / f"{name}.json").read_text(encoding="utf-8"))


def _shots() -> str:
    return os.environ.get("MUSE_RESULTS_PARITY_SHOTS", "")


def _require_playwright() -> None:
    if _find_playwright_python() is None:
        pytest.skip("Playwright + Chromium not installed in this environment")


def _typed_rows(stores: dict[str, Any], uid: str) -> list[dict[str, Any]]:
    return [o for o in stores[uid]["document"]["outcomes"] if "measured" in o]


def test_results_parity_static_contract() -> None:
    """Plain copy, text-only DOM, a typed form that validates in words, and a random retry key."""
    html = PROGRESS_HTML.read_text(encoding="utf-8")
    assert "—" not in html, "em dash in progress.html"
    for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML"):
        assert bad not in html, bad
    assert re.search(r'<form id="pgLogForm"[^>]*\bnovalidate\b', html), "form must validate in JS"
    assert "crypto.getRandomValues" in html
    assert "request_id: requestId" in html
    msg_block = html[html.index("const MSG = {") : html.index("};", html.index("const MSG = {"))]
    assert "Muse" not in msg_block
    for text in MSG.values():
        assert text in html, text
    for elem in (
        'id="pgTypedGoalBox"',
        'id="pgFormNotes"',
        'id="pgFormInquiries"',
        'id="pgFormBookings"',
        'id="pgOrdersWrap"',
        'id="pgNextStepCard"',
        'id="pgReportedSummary"',
        'id="pgReportedPills"',
    ):
        assert elem in html, elem
    # The one question comes before the post's details.
    assert html.index('id="pgTypedGoalBox"') < html.index('id="pgFormTitle"')


def test_author_question_keyboard_coverage_and_next_change_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Author (subscribers): workspace goal, keyboard save of 0 vs blank, older rows, revenue
    coverage, the server's next change, I don't know, a plain 409, and copies sold for sales."""
    _require_playwright()
    posted = (datetime.now(UTC) - timedelta(days=5)).isoformat()

    def author(goal: str) -> dict[str, Any]:
        doc = _load_fixture("author")
        doc["onboarding"]["goal"] = goal
        doc["campaigns"][0]["goal"] = goal
        first = doc["preferences"]["profile_meta"]["research"]["first_posts"]
        first[0]["posted"] = True
        first[0]["posted_at"] = posted
        doc["outcomes"] = [deepcopy(LEGACY_BOOK_ROW)]
        return doc

    stores: dict[str, dict[str, Any]] = {
        uid: {"document": author(goal), "version": 3, "owner_id": uid}
        for uid, goal in (
            ("u-auth-375", "subscribers"),
            ("u-auth-1440", "subscribers"),
            ("u-auth-sales", "sales"),
        )
    }
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=True
    )
    body = r"""
with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        for width, height in ((375, 667), (1440, 900)):
            uid = f"u-auth-{width}"
            ctx, page, errors, posts, api = new_ctx(browser, width, height, uid)
            bodies = []

            def campaigns_route(route):
                resp = route.fetch()
                data = resp.json()
                # A review date on a kind other than wait must never show.
                for view in data.get("campaigns", []):
                    nc = view.get("next_change") or {}
                    if nc.get("kind") and nc.get("kind") != "wait":
                        nc["check_after"] = "2026-12-29T12:00:00+00:00"
                bodies.append(data)
                route.fulfill(response=resp, body=json.dumps(data))

            page.route("**/api/v1/campaigns", campaigns_route)
            page.goto(
                log_link(title="The Cedar Lighthouse Mystery", channel="email", post="book-post-1",
                         campaign="cmp_d1e2f3a4b5c6", goal="orders"),
                wait_until="networkidle", timeout=20000,
            )
            page.wait_for_selector(LOADED, state="attached", timeout=15000)
            page.wait_for_function(OPEN, timeout=5000)
            load = list(api)
            assert len(load) <= 5 and len(set(load)) == len(load), load
            assert ("GET", "/api/v1/campaigns") not in load, load

            # The workspace's goal, never the address's ?goal=orders.
            assert page.locator("#pgGoalQuestion").inner_text().strip() == "How many new subscribers?"
            assert page.locator("#pgGoalCount").get_attribute("data-goal-field") == "signups"
            assert active_id(page) == "pgGoalCount"
            # The question leads, and on a phone it and Save are in view without scrolling.
            assert page.locator("#pgTypedGoalBox").bounding_box()["y"] < page.locator("#pgFormTitle").bounding_box()["y"]
            for sel in ("#pgGoalCount", "#pgCheckLaterBtn", "#pgSubmitBtn"):
                box = page.locator(sel).bounding_box()
                assert box and box["y"] >= 0 and box["y"] + box["height"] <= height, (sel, box, height)
            assert page.locator("#pgCancelBtn").is_hidden()
            # An author counts copies sold; inquiries and bookings aren't offered.
            assert page.locator("#pgOrdersWrap").is_visible()
            assert page.locator("#pgFormOrdersLabel").inner_text().strip() == "Copies sold"
            assert page.locator("#pgInquiriesWrap").is_hidden() and page.locator("#pgBookingsWrap").is_hidden()
            found = BOOK_WORDS.search(page.evaluate("() => document.body.innerText"))
            assert not found, found.group(0)
            audit(page, f"author modal {width}")
            shot(page, f"author-modal-{width}.png")

            if width == 375:
                # Check later: nothing sent, saved or counted; the link stays and is offered again.
                page.click("#pgCheckLaterBtn")
                page.wait_for_function(CLOSED, timeout=5000)
                assert posts == [] and events(page) == []
                assert len(local_rows(page, "muse.outcomes." + uid)) == 1
                assert "post=book-post-1" in page.url and "campaign=cmp_d1e2f3a4b5c6" in page.url
                later = page.locator("#pgCheckLaterLink")
                assert later.is_visible() and later.bounding_box()["height"] >= 44
                later.click()
                page.wait_for_function(OPEN, timeout=5000)
                assert active_id(page) == "pgGoalCount"

                # Keyboard only. Enter on an empty form is refused in words, nothing sent.
                page.keyboard.press("Enter")
                wait_error(page, MSG["nothing"])
                assert posts == [] and active_id(page) == "pgGoalCount"
                page.keyboard.type("0")
                page.keyboard.press("Tab")
                assert active_id(page) == "pgFormReach"
                page.keyboard.press("Tab")
                assert active_id(page) == "pgFormClicks"
                page.keyboard.type("18")
                with page.expect_response(is_outcome_post, timeout=10000) as resp:
                    page.keyboard.press("Enter")
                assert resp.value.status == 200, resp.value.text()
                page.wait_for_function(CLOSED, timeout=5000)
                sent = posts[-1]
                assert sent["status"] == "reported" and sent["measured"] == ["clicks", "signups"], sent
                assert sent["signups"] == 0 and sent["clicks"] == 18, sent
                for key in ("reach", "orders", "revenue", "inquiries", "bookings", "notes"):
                    assert key not in sent, (key, sent)
                assert sent["post_id"] == "book-post-1" and sent["campaign_id"] == "cmp_d1e2f3a4b5c6", sent
                assert REQ_ID.match(sent.get("request_id") or ""), sent
                assert events(page) == [{"page": "progress", "workspace": "own", "channel": "email",
                                         "has_orders": False, "counted": "yes", "saved_to": "account"}], events(page)
                assert page.locator("#pgSavedNote").inner_text().strip() == MSG["savedAccount"]

                rows = page.locator("#pgTimelineList li")
                assert rows.count() == 2
                typed = rows.nth(0).inner_text()
                assert "New subscribers: 0" in typed and "Clicks: 18" in typed, typed
                assert "Revenue" not in typed and "Older result" not in typed, typed
                older = page.locator('#pgTimelineList li[data-result-format="older"]').inner_text()
                assert "Older result (combined counts)" in older, older
                assert "Clicks / inquiries: 11" in older and "1 copy sold" in older, older
                assert "New subscribers" not in older and "Reach" not in older, older

                # Revenue counted on 1 of 2 results: a subtotal that says so, and no net return.
                assert page.locator("#pgRevenue").inner_text().strip() == "$18"
                assert "Counted on 1 of 2 results" in page.locator("#pgRevenueSub").inner_text()
                assert page.locator("#pgNetReturn").inner_text().strip() == "Not counted yet"
                assert page.locator("#pgNetReturnSub").inner_text().strip() == "Needs revenue on all 2 results (1 counted)"
                # Each count apart, a 0 included; the older row's combined counts stay out.
                pills = page.locator("#pgReportedPills").inner_text()
                assert "New subscribers: 0" in pills and "Clicks: 18" in pills, pills
                assert "copies sold" not in pills.lower() and "inquiries" not in pills.lower(), pills
                assert page.locator("#pgReportedNote").inner_text().strip() == "Older results (combined counts) are not in these totals."
                assert "-$" not in page.locator(".pg-kpi-grid").inner_text()

                check_next_step(page, bodies, "cmp_d1e2f3a4b5c6")
                assert api.count(("GET", "/api/v1/campaigns")) == 1, api
                found = BOOK_WORDS.search(page.evaluate("() => document.body.innerText"))
                assert not found, found.group(0)
                no_overflow(page, "author saved 375")
                audit(page, "author saved 375")
                shot(page, "author-saved-375.png")

                # Reload: rows and coverage stay; the next change isn't read on load.
                api.clear()
                page.reload(wait_until="networkidle", timeout=20000)
                page.wait_for_selector(LOADED, state="attached", timeout=15000)
                assert page.locator("#pgTimelineList li").count() == 2
                assert page.locator("#pgNextStepCard").is_hidden()
                assert ("GET", "/api/v1/campaigns") not in api, api
                assert page.locator("#pgNetReturn").inner_text().strip() == "Not counted yet"
            else:
                # Escape on a log link is Check later: nothing sent, the reminder shows.
                page.keyboard.press("Escape")
                page.wait_for_function(CLOSED, timeout=5000)
                assert posts == [] and events(page) == []
                assert page.locator("#pgCheckLaterBanner").is_visible()
                page.click("#pgCheckLaterLink")
                page.wait_for_function(OPEN, timeout=5000)
                # I don't know: no numbers at all, even one typed before.
                page.fill("#pgGoalCount", "5")
                page.check("#pgChoiceUnknown")
                assert page.locator("#pgGoalNumberWrap").is_hidden() and page.locator("#pgExtrasWrap").is_hidden()
                assert page.locator("#pgGoalCount").is_disabled()
                assert save(page).status == 200
                page.wait_for_function(CLOSED, timeout=5000)
                sent = posts[-1]
                assert sent["status"] == "unknown" and sent["measured"] == [], sent
                for key in COUNTS:
                    assert key not in sent, (key, sent)
                assert REQ_ID.match(sent.get("request_id") or ""), sent
                assert events(page) == [{"page": "progress", "workspace": "own", "channel": "email",
                                         "has_orders": False, "counted": "unknown", "saved_to": "account"}], events(page)
                assert "Numbers not known yet" in page.locator("#pgTimelineList li").first.inner_text()
                assert page.locator("#pgReportedSummary").is_hidden()
                assert page.locator("#pgNetReturn").inner_text().strip() == "Not counted yet"
                check_next_step(page, bodies, "cmp_d1e2f3a4b5c6")
                no_overflow(page, "author saved 1440")
                audit(page, "author saved 1440")
                shot(page, "author-saved-1440.png")

                # The cookie now names another account (another tab): the server's own sentence,
                # the form kept, nothing counted.
                ctx.add_cookies([{"name": "muse_e2e_user", "value": "u-auth-375", "url": BASE}])
                page.click("#pgOpenLogBtn")
                page.wait_for_function(OPEN, timeout=5000)
                page.fill("#pgFormTitle", "Wrong account attempt")
                page.fill("#pgGoalCount", "2")
                assert save(page).status == 409
                wait_error(page, "The account changed in another tab. Reload your workspace before continuing.")
                assert page.input_value("#pgGoalCount") == "2"
                assert page.input_value("#pgFormTitle") == "Wrong account attempt"
                assert len(events(page)) == 1
            assert errors == [], errors
            ctx.close()

        # An author whose goal is sales is asked for copies sold, never orders.
        ctx, page, errors, posts, api = new_ctx(browser, 375, 667, "u-auth-sales")
        page.goto(log_link(title="Reader Q&A", channel="email", post="book-post-2",
                           campaign="cmp_d1e2f3a4b5c6"), wait_until="networkidle", timeout=20000)
        page.wait_for_selector(LOADED, state="attached", timeout=15000)
        page.wait_for_function(OPEN, timeout=5000)
        assert page.locator("#pgGoalQuestion").inner_text().strip() == "How many copies sold?"
        assert page.locator("#pgGoalCount").get_attribute("data-goal-field") == "orders"
        assert page.locator("#pgOrdersWrap").is_hidden()
        found = BOOK_WORDS.search(page.evaluate("() => document.body.innerText"))
        assert not found, found.group(0)
        assert errors == [], errors
        ctx.close()
    finally:
        browser.close()
print("AUTHOR_PARITY_OK")
"""
    try:
        _run(_script(body, base, _shots()), "AUTHOR_PARITY_OK")
        assert live_calls == []
        for uid in ("u-auth-375", "u-auth-1440"):
            saved = stores[uid]["document"]["outcomes"]
            assert saved[0] == LEGACY_BOOK_ROW, "an older row is never rewritten"
            assert len(saved) == 2, saved
        typed = _typed_rows(stores, "u-auth-375")[0]
        assert typed["measured"] == ["clicks", "signups"] and typed["signups"] == 0
        assert not {"reach", "orders", "revenue"} & typed.keys(), typed
        unknown = _typed_rows(stores, "u-auth-1440")[0]
        assert unknown["status"] == "unknown" and unknown["measured"] == []
    finally:
        server.should_exit = True
        thread.join(timeout=3)


def test_artist_failed_saves_keep_the_form_and_reuse_request_id_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Artist (sales): offline, a hung save, a lost reply replayed, 409, 5xx, 422, an unconfirmed
    save and an account change in flight; one key per unchanged submission, never a second row."""
    _require_playwright()
    now = datetime.now(UTC)
    doc = _load_fixture("art")
    first = doc["preferences"]["profile_meta"]["research"]["first_posts"]
    first[1]["posted"] = True
    first[1]["posted_at"] = (now - timedelta(days=5)).isoformat()
    first[2]["posted"] = True
    first[2]["posted_at"] = (now - timedelta(days=4)).isoformat()
    stores: dict[str, dict[str, Any]] = {
        "u-art": {"document": doc, "version": 3, "owner_id": "u-art"}
    }
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=True
    )
    body = r"""
plan, held = [], []


def outcomes_route(route):
    req = route.request
    if req.method != "POST":
        return route.continue_()
    sent = json.loads(req.post_data or "{}")
    action = plan.pop(0) if plan else "pass"
    if action == "offline":
        return route.abort("failed")
    if action == "hold":
        held.append(route)
        return None
    if action == "lost":
        # The server saves it, then the reply never arrives.
        route.fetch()
        return route.abort("failed")
    if action == "409":
        return route.fulfill(status=409, content_type="application/json",
                             body=json.dumps({"detail": "Your workspace changed. Reload before saving."}))
    if action == "500html":
        return route.fulfill(status=500, content_type="text/html",
                             body="<html><body>Internal Server Error</body></html>")
    if action == "422list":
        return route.fulfill(status=422, content_type="application/json", body=json.dumps(
            {"detail": [{"loc": ["body", "orders"], "msg": "Input should be a valid integer", "type": "int_type"}]}))
    if action == "empty_ok":
        return route.fulfill(status=200, content_type="application/json", body="{}")
    if action == "legacy_ok":
        # A server from before typed results: it keeps the numbers and fills blanks with 0.
        return route.fulfill(status=200, content_type="application/json", body=json.dumps({
            "outcome": {"id": "old-server-1", "title": sent["title"], "channel": sent["channel"],
                        "minutes": 15, "reach": 0, "clicks": 0, "orders": sent.get("orders", 0),
                        "revenue": 0.0, "created_at": "2026-12-23T12:00:00Z"},
            "summary": {"moves_count": 9, "net_roi_usd": -12.0, "plan_cost_usd": 12.0}}))
    return route.continue_()


def wait_for(cond, what):
    for _ in range(200):
        if cond():
            return
        page.wait_for_timeout(50)
    raise AssertionError("timed out waiting for " + what)


with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        ctx, page, errors, posts, api = new_ctx(browser, 375, 667, "u-art")
        page.clock.install()
        page.route("**/api/v1/outcomes", outcomes_route)
        page.goto(log_link(title="Why speckles happen", channel="pinterest", post="art-post-2",
                           campaign="cmp_a1b2c3d4e5f6"), wait_until="networkidle", timeout=20000)
        page.wait_for_selector(LOADED, state="attached", timeout=15000)
        page.wait_for_function(OPEN, timeout=5000)
        assert page.locator("#pgGoalQuestion").inner_text().strip() == "How many orders?"
        for wrap in ("#pgReachWrap", "#pgClicksWrap", "#pgInquiriesWrap", "#pgRevenueWrap"):
            assert page.locator(wrap).is_visible(), wrap
        for wrap in ("#pgOrdersWrap", "#pgBookingsWrap"):
            assert page.locator(wrap).is_hidden(), wrap
        shot(page, "artist-modal-375.png")
        page.fill("#pgGoalCount", "2")
        page.fill("#pgFormNotes", "Pinned to the gift board")

        # 1. Offline: the form, notes included, stays; nothing kept or counted.
        plan[:] = ["offline"]
        page.click("#pgSubmitBtn")
        wait_error(page, MSG["offline"])
        assert page.input_value("#pgGoalCount") == "2"
        assert page.input_value("#pgFormNotes") == "Pinned to the gift board"
        assert events(page) == [] and len(local_rows(page, "muse.outcomes.u-art")) == 1

        # 2. A save that hangs is stopped after 20 seconds; the form stays and Save works again.
        plan[:] = ["hold"]
        page.click("#pgSubmitBtn")
        wait_for(lambda: len(held) == 1, "the held save")
        page.clock.fast_forward(21000)
        wait_error(page, MSG["timeout"])
        assert not page.locator("#pgSubmitBtn").is_disabled()
        assert page.input_value("#pgGoalCount") == "2" and events(page) == []
        try:
            held.pop().abort()
        except Exception:
            pass

        # 3. The same unchanged submission goes through under the same key.
        assert save(page).status == 200
        page.wait_for_function(CLOSED, timeout=5000)
        assert len(posts) == 3, posts
        keys = {b.get("request_id") for b in posts}
        assert len(keys) == 1 and REQ_ID.match(posts[0]["request_id"]), keys
        assert posts[2]["measured"] == ["orders"] and posts[2]["orders"] == 2, posts[2]
        assert posts[2]["notes"] == "Pinned to the gift board" and "revenue" not in posts[2], posts[2]
        assert len(events(page)) == 1
        newest = page.locator("#pgTimelineList li").first.inner_text()
        assert "Orders: 2" in newest and "Notes: Pinned to the gift board" in newest, newest
        assert page.locator("#pgRevenue").inner_text().strip() == "$48"
        assert "Counted on 1 of 2 results" in page.locator("#pgRevenueSub").inner_text()
        assert page.locator("#pgNetReturn").inner_text().strip() == "Not counted yet"

        # 4. The server saved it but the reply was lost. A re-read shows the saved row; the retry
        #    under the same key gets that result back and never adds a second row.
        page.goto(log_link(title="A gift that gets used", channel="pinterest", post="art-post-3",
                           campaign="cmp_a1b2c3d4e5f6"), wait_until="networkidle", timeout=20000)
        page.wait_for_selector(LOADED, state="attached", timeout=15000)
        page.wait_for_function(OPEN, timeout=5000)
        page.fill("#pgGoalCount", "1")
        page.fill("#pgFormRevenue", "65")
        plan[:] = ["lost"]
        page.click("#pgSubmitBtn")
        wait_error(page, MSG["offline"])
        page.evaluate("() => window.dispatchEvent(new CustomEvent('muse:account-change',"
                      " { detail: { user: window.museAccount.getSnapshot().user } }))")
        page.wait_for_function(
            "() => document.getElementById('pgTimelineList').innerText.includes('A gift that gets used')",
            timeout=10000)
        assert page.locator("#pgLogModal").evaluate("d => d.open")
        # The retry reaches the real server (PR #74), which answers with the result it kept.
        reply = save(page)
        assert reply.status == 200 and reply.json().get("already_saved") is True, reply.json()
        page.wait_for_function(CLOSED, timeout=5000)
        assert posts[-1]["request_id"] == posts[-2]["request_id"], posts[-2:]
        assert page.locator("#pgTimelineList li", has_text="A gift that gets used").count() == 1
        titles = [o["title"] for o in local_rows(page, "muse.outcomes.u-art")]
        assert titles.count("A gift that gets used") == 1, titles
        assert page.locator("#pgSavedNote [data-saved-status]").inner_text().strip() == MSG["alreadySaved"]
        # One event since this page loaded: the lost attempt counted nothing, and this page had
        # not counted the result yet.
        assert len(events(page)) == 1

        # 5. A refusal in the server's words keeps the form; an edited form gets a new key.
        page.click("#pgOpenLogBtn")
        page.wait_for_function(OPEN, timeout=5000)
        assert page.locator("#pgCancelBtn").is_visible() and page.locator("#pgCheckLaterBtn").is_hidden()
        page.fill("#pgFormTitle", "Market stall weekend")
        page.fill("#pgGoalCount", "1")
        plan[:] = ["409"]
        page.click("#pgSubmitBtn")
        wait_error(page, "Your workspace changed. Reload before saving.")
        assert page.input_value("#pgGoalCount") == "1"
        key_before = posts[-1]["request_id"]
        page.fill("#pgGoalCount", "3")
        assert save(page).status == 200
        page.wait_for_function(CLOSED, timeout=5000)
        assert posts[-1]["request_id"] != key_before and REQ_ID.match(posts[-1]["request_id"])
        assert posts[-1]["orders"] == 3 and "post_id" not in posts[-1], posts[-1]
        assert len(events(page)) == 2

        # 6. Server failures in plain words, and the same unchanged retry keeps its key. A save
        #    the server can't confirm as typed is not shown or counted as saved.
        page.click("#pgOpenLogBtn")
        page.wait_for_function(OPEN, timeout=5000)
        page.fill("#pgFormTitle", "Craft fair table")
        page.fill("#pgGoalCount", "2")
        plan[:] = ["500html", "422list", "legacy_ok", "empty_ok"]
        for expected in (MSG["serverDown"], MSG["checkNumbers"], MSG["unconfirmed"], MSG["unconfirmed"]):
            page.click("#pgSubmitBtn")
            wait_error(page, expected)
        assert len({b["request_id"] for b in posts[-4:]}) == 1, posts[-4:]
        assert len(events(page)) == 2
        assert page.locator("#pgMovesCount").inner_text().strip() == "4"
        assert "Craft fair table" not in page.locator("#pgTimelineList").inner_text()
        page.click("#pgCancelBtn")
        page.wait_for_function(CLOSED, timeout=5000)

        # 7. The account changes while a save is in flight: it is neither added here nor counted.
        page.click("#pgOpenLogBtn")
        page.wait_for_function(OPEN, timeout=5000)
        page.fill("#pgFormTitle", "Window display")
        page.fill("#pgGoalCount", "4")
        plan[:] = ["hold"]
        page.click("#pgSubmitBtn")
        wait_for(lambda: len(held) == 1, "the held save")
        page.evaluate("() => window.dispatchEvent(new CustomEvent('muse:account-change',"
                      " { detail: { user: { id: 'u-someone-else', email: 'someone@example.test' } } }))")
        page.wait_for_function(
            "() => !document.getElementById('pgTimelineList').innerText.includes('Why speckles happen')",
            timeout=5000)
        held.pop().continue_()
        wait_error(page, MSG["accountChanged"])
        assert len(events(page)) == 2
        assert local_rows(page, "muse.outcomes.u-someone-else") == []

        # 8. Reload: the account's own rows. Revenue counted on 2 of 5 results, no net return,
        #    nothing below zero.
        page.reload(wait_until="networkidle", timeout=20000)
        page.wait_for_selector(LOADED, state="attached", timeout=15000)
        assert page.locator("#pgMovesCount").inner_text().strip() == "5"
        assert "Window display" in page.locator("#pgTimelineList").inner_text()
        assert page.locator("#pgRevenue").inner_text().strip() == "$113"
        assert "Counted on 2 of 5 results" in page.locator("#pgRevenueSub").inner_text()
        assert page.locator("#pgNetReturn").inner_text().strip() == "Not counted yet"
        assert page.locator("#pgNetReturnSub").inner_text().strip() == "Needs revenue on all 5 results (2 counted)"
        assert "-$" not in page.locator(".pg-kpi-grid").inner_text()
        no_overflow(page, "artist saved 375")
        shot(page, "artist-saved-375.png")
        assert errors == [], errors
        ctx.close()

        ctx, page, errors, posts, api = new_ctx(browser, 1440, 900, "u-art")
        page.goto(BASE + "/progress", wait_until="networkidle", timeout=20000)
        page.wait_for_selector(LOADED, state="attached", timeout=15000)
        assert page.locator("#pgMovesCount").inner_text().strip() == "5"
        no_overflow(page, "artist saved 1440")
        shot(page, "artist-saved-1440.png")
        page.click("#pgOpenLogBtn")
        page.wait_for_function(OPEN, timeout=5000)
        audit(page, "artist modal 1440")
        shot(page, "artist-modal-1440.png")
        assert errors == [], errors
        ctx.close()
    finally:
        browser.close()
print("ARTIST_PARITY_OK")
"""
    try:
        _run(_script(body, base, _shots()), "ARTIST_PARITY_OK")
        assert live_calls == []
        saved = stores["u-art"]["document"]["outcomes"]
        titles = [o["title"] for o in saved]
        assert titles == [
            "Speckled stoneware mug",
            "Why speckles happen",
            "A gift that gets used",
            "Market stall weekend",
            "Window display",
        ], titles
        rows = {o["title"]: o for o in saved}
        assert rows["Why speckles happen"]["measured"] == ["orders"]
        assert rows["Why speckles happen"]["notes"] == "Pinned to the gift board"
        assert "revenue" not in rows["Why speckles happen"]
        assert rows["A gift that gets used"]["measured"] == ["orders", "revenue"]
        assert rows["A gift that gets used"]["revenue"] == 65
        assert rows["Market stall weekend"]["orders"] == 3
    finally:
        server.should_exit = True
        thread.join(timeout=3)


def test_consultant_inquiries_apart_from_bookings_e2e(monkeypatch: pytest.MonkeyPatch) -> None:
    """Consultant (leads): inquiries and bookings apart, older rows' combined labels and their
    zeros left out of revenue coverage, and the campaign's next change at 375 and 1440 px."""
    _require_playwright()
    stores: dict[str, dict[str, Any]] = {
        uid: {"document": _load_fixture("services"), "version": 2, "owner_id": uid}
        for uid in ("u-svc-375", "u-svc-1440")
    }
    for slot in stores.values():
        slot["document"]["onboarding"]["goal"] = "leads"
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=True
    )
    body = r"""
with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        for width, height in ((375, 667), (1440, 900)):
            uid = f"u-svc-{width}"
            ctx, page, errors, posts, api = new_ctx(browser, width, height, uid)
            bodies = []

            def campaigns_route(route):
                resp = route.fetch()
                data = resp.json()
                bodies.append(data)
                route.fulfill(response=resp, body=json.dumps(data))

            page.route("**/api/v1/campaigns", campaigns_route)
            page.goto(log_link(title="The CRM field nobody fills in", channel="linkedin",
                               post="svc-post-3", campaign="cmp_b1c2d3e4f5a6"),
                      wait_until="networkidle", timeout=20000)
            page.wait_for_selector(LOADED, state="attached", timeout=15000)
            page.wait_for_function(OPEN, timeout=5000)
            assert page.locator("#pgGoalQuestion").inner_text().strip() == "How many people asked about working with you?"
            assert page.locator("#pgGoalCount").get_attribute("data-goal-field") == "inquiries"
            for wrap in ("#pgReachWrap", "#pgClicksWrap", "#pgBookingsWrap", "#pgRevenueWrap"):
                assert page.locator(wrap).is_visible(), wrap
            for wrap in ("#pgInquiriesWrap", "#pgOrdersWrap"):
                assert page.locator(wrap).is_hidden(), wrap
            audit(page, f"consultant modal {width}")
            shot(page, f"consultant-modal-{width}.png")

            page.fill("#pgGoalCount", "3")
            page.fill("#pgFormBookings", "1")
            assert save(page).status == 200
            page.wait_for_function(CLOSED, timeout=5000)
            sent = posts[-1]
            assert sent["measured"] == ["inquiries", "bookings"], sent
            assert sent["inquiries"] == 3 and sent["bookings"] == 1, sent
            for key in ("reach", "clicks", "orders", "revenue", "signups"):
                assert key not in sent, (key, sent)
            assert REQ_ID.match(sent.get("request_id") or ""), sent
            assert events(page) == [{"page": "progress", "workspace": "own", "channel": "linkedin",
                                     "has_orders": False, "counted": "yes", "saved_to": "account"}], events(page)

            newest = page.locator("#pgTimelineList li").first.inner_text()
            assert "Inquiries: 3" in newest and "Bookings: 1" in newest, newest
            assert "Clicks" not in newest and "Orders" not in newest, newest
            older = page.locator('#pgTimelineList li[data-result-format="older"]')
            assert older.count() == 2
            texts = [older.nth(i).inner_text() for i in range(2)]
            assert all("Older result (combined counts)" in t for t in texts), texts
            assert any("Orders / bookings: 1" in t for t in texts), texts
            zero_row = next(t for t in texts if "Clicks / inquiries: 12" in t)
            assert "Orders / bookings" not in zero_row and "Revenue" not in zero_row, zero_row

            # The older row's revenue 0 may have been a blank: 1 of 3 results counted revenue.
            pills = page.locator("#pgReportedPills").inner_text()
            assert "Inquiries: 3" in pills and "Bookings: 1" in pills, pills
            assert "Clicks" not in pills and "Orders" not in pills and "Reach" not in pills, pills
            assert page.locator("#pgRevenue").inner_text().strip() == "$1200"
            assert "Counted on 1 of 3 results" in page.locator("#pgRevenueSub").inner_text()
            assert page.locator("#pgNetReturn").inner_text().strip() == "Not counted yet"
            check_next_step(page, bodies, "cmp_b1c2d3e4f5a6")
            no_overflow(page, f"consultant saved {width}")
            audit(page, f"consultant saved {width}")
            shot(page, f"consultant-saved-{width}.png")
            assert errors == [], errors
            ctx.close()
    finally:
        browser.close()
print("CONSULTANT_PARITY_OK")
"""
    try:
        _run(_script(body, base, _shots()), "CONSULTANT_PARITY_OK")
        assert live_calls == []
        for uid in ("u-svc-375", "u-svc-1440"):
            row = _typed_rows(stores, uid)[0]
            assert row["measured"] == ["inquiries", "bookings"], row
            assert row["inquiries"] == 3 and row["bookings"] == 1, row
            assert not {"clicks", "orders", "revenue"} & row.keys(), row
    finally:
        server.should_exit = True
        thread.join(timeout=3)


@pytest.mark.parametrize("scenario", ["campaign", "correction"])
def test_consultant_result_question_and_saved_counts(
    monkeypatch: pytest.MonkeyPatch, scenario: str
) -> None:
    """A campaign can have a different goal. A past order remains editable after setup changes."""
    _require_playwright()
    doc = _load_fixture("services")
    doc["onboarding"]["goal"] = "audience"
    doc["campaigns"][0]["goal"] = "subscribers"
    # A pre-fix form asked for orders even when the server recorded an inquiry question.
    previous = doc["outcomes"][0]
    previous.update(primary_metric="inquiries", measured=["orders"], status="reported")
    for key in ("clicks", "revenue", "reach"):
        previous.pop(key)
    doc["outcomes"] = [previous]
    stores = {"seller": {"owner_id": "seller", "version": 1, "document": doc}}
    calls: list[str] = []
    base, server, thread = _start_campaign_server(monkeypatch, stores, live_calls=calls)
    body = r"""
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    ctx, page, errors, posts, api = new_ctx(browser, 375, 812, "seller")
    if scenario == "campaign":
        page.goto(log_link(campaign="cmp_b1c2d3e4f5a6"))
        page.wait_for_selector(LOADED, state="attached")
        page.click("#pgOpenLogBtn")
        assert page.get_attribute("#pgGoalCount", "data-goal-field") == "signups"
        assert page.inner_text("#pgGoalQuestion") == "How many new subscribers?"
        page.fill("#pgFormTitle", "Newsletter launch")
        page.fill("#pgGoalCount", "0")
        response = save(page)
        assert response.ok, response.text()
        saved = response.json()["outcome"]
        assert saved["primary_metric"] == "signups" and saved["signups"] == 0
        assert saved["campaign_id"] == "cmp_b1c2d3e4f5a6" and not saved.get("post_id")
        page.wait_for_selector("#pgLogModal", state="hidden")
        page.click("#pgOpenLogBtn")
        assert page.get_attribute("#pgGoalCount", "data-goal-field") == "inquiries"
        assert page.is_hidden("#pgOrdersWrap")
    else:
        page.goto(log_link(post="svc-post-1"))
        page.wait_for_selector(LOADED)
        assert page.get_attribute("#pgGoalCount", "data-goal-field") == "inquiries"
        assert page.is_visible("#pgFormOrders")
        assert page.input_value("#pgFormOrders") == "0"
        page.fill("#pgFormOrders", "2")
        page.fill("#pgGoalCount", "3")
        response = save(page)
        assert response.ok, response.text()
        saved = response.json()["outcome"]
        assert saved["id"] == "out-svc-1" and saved["primary_metric"] == "inquiries"
        assert saved["orders"] == 2 and saved["inquiries"] == 3
    assert not errors, errors
    browser.close()
print("GOAL_MATCH_OK")
"""
    try:
        _run(_script(f"\nscenario = {scenario!r}\n" + body, base), "GOAL_MATCH_OK", timeout=65)
        assert not calls
        assert len(_typed_rows(stores, "seller")) == (2 if scenario == "campaign" else 1)
    finally:
        server.should_exit = True
        thread.join(timeout=3)


def test_starter_link_signed_out_and_sample_paths_e2e(monkeypatch: pytest.MonkeyPatch) -> None:
    """Create's starter link (title only) runs the typed form from the saved goal; signed out
    and in the sample shop the same form keeps 0 apart from a blank on the device."""
    _require_playwright()
    doc = _load_fixture("art")
    doc["onboarding"]["goal"] = "subscribers"
    doc["campaigns"] = []
    doc["outcomes"] = []
    stores: dict[str, dict[str, Any]] = {
        "u-starter": {"document": doc, "version": 3, "owner_id": "u-starter"}
    }
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=True
    )
    body = r"""
with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        # A. Create's link after "I posted this" on the setup starter: a title and channel, no ids.
        ctx, page, errors, posts, api = new_ctx(browser, 375, 667, "u-starter")
        page.goto(BASE + "/progress?" + urlencode({"title": "My starter post", "channel": "instagram"}),
                  wait_until="networkidle", timeout=20000)
        page.wait_for_selector(LOADED, state="attached", timeout=15000)
        page.wait_for_function(OPEN, timeout=5000)
        assert page.locator("#pgGoalQuestion").inner_text().strip() == "How many new subscribers?"
        assert page.locator("#pgGoalCount").get_attribute("data-goal-field") == "signups"
        assert page.locator("#pgCheckLaterBtn").is_visible() and page.locator("#pgCancelBtn").is_hidden()
        page.click("#pgCheckLaterBtn")
        page.wait_for_function(CLOSED, timeout=5000)
        href = page.locator("#pgCheckLaterLink").get_attribute("href") or ""
        query = parse_qs(urlsplit(href).query)
        assert query.get("title") == ["My starter post"] and query.get("channel") == ["instagram"], href
        assert "post" not in query and "campaign" not in query, href
        assert posts == [] and events(page) == []
        page.click("#pgCheckLaterLink")
        page.wait_for_function(OPEN, timeout=5000)
        page.fill("#pgGoalCount", "0")
        page.fill("#pgFormClicks", "9")
        assert save(page).status == 200
        page.wait_for_function(CLOSED, timeout=5000)
        sent = posts[-1]
        assert sent["status"] == "reported" and sent["measured"] == ["clicks", "signups"], sent
        assert sent["signups"] == 0 and sent["clicks"] == 9 and sent["channel"] == "instagram_feed", sent
        assert "post_id" not in sent and "campaign_id" not in sent, sent
        assert REQ_ID.match(sent.get("request_id") or ""), sent
        assert events(page) == [{"page": "progress", "workspace": "own", "channel": "instagram_feed",
                                 "has_orders": False, "counted": "yes", "saved_to": "account"}], events(page)
        assert "title=" not in page.url, page.url
        assert page.locator("#pgNextStepCard").is_hidden()
        assert ("GET", "/api/v1/campaigns") not in api, api
        assert errors == [], errors
        ctx.close()

        # B. Signed out, no link: ?goal= can't pick the question; a blank is refused; 0 is kept
        #    apart from a blank on this device.
        ctx, page, errors, posts, api = new_ctx(browser, 375, 667)
        page.goto(BASE + "/progress?goal=subscribers", wait_until="networkidle", timeout=20000)
        page.wait_for_function(
            "() => window.museAccount?.getSnapshot?.()?.auth_status === 'signed_out'", timeout=15000
        )
        page.click("#pgOpenLogBtn")
        page.wait_for_function(OPEN, timeout=5000)
        assert page.locator("#pgSignInNote").is_visible()
        assert page.locator("#pgGoalQuestion").inner_text().strip() == "How many orders?"
        assert page.locator("#pgCancelBtn").is_visible() and page.locator("#pgCheckLaterBtn").is_hidden()
        page.fill("#pgGoalCount", "0")
        page.click("#pgSubmitBtn")
        wait_error(page, "Add a short name for this post, like its title, before you save.")
        assert active_id(page) == "pgFormTitle"
        page.fill("#pgFormTitle", "Device test post")
        page.fill("#pgGoalCount", "")
        page.click("#pgSubmitBtn")
        wait_error(page, MSG["nothing"])
        page.fill("#pgGoalCount", "0")
        page.fill("#pgFormClicks", "5")
        page.click("#pgSubmitBtn")
        page.wait_for_function(CLOSED, timeout=5000)
        assert posts == []
        row = local_rows(page, "muse.outcomes.anon")[-1]
        assert row["measured"] == ["clicks", "orders"] and row["orders"] == 0 and row["clicks"] == 5, row
        for key in ("reach", "revenue", "inquiries", "bookings", "signups"):
            assert key not in row, (key, row)
        assert events(page) == [{"page": "progress", "workspace": "own", "channel": "instagram_feed",
                                 "has_orders": False, "counted": "yes", "saved_to": "device"}], events(page)
        timeline = page.locator("#pgTimelineList").inner_text()
        assert "Orders: 0" in timeline and "Clicks: 5" in timeline, timeline
        assert page.locator("#pgSavedNote").inner_text().strip() == MSG["savedDevice"]
        pills = page.locator("#pgReportedPills").inner_text()
        assert "Orders: 0" in pills and "Clicks: 5" in pills and "Reach" not in pills, pills
        assert page.locator("#pgReportedNote").inner_text().strip() == "0 means you counted none. A blank isn't counted."
        assert page.locator("#pgRevenue").inner_text().strip() == "Not counted yet"
        assert page.locator("#pgNetReturn").inner_text().strip() == "Not counted yet"
        # On this device the page decides alone (no server summary): revenue on 1 of 2 results
        # is a subtotal that says so, and no net return, so no $12 plan read as a loss.
        page.click("#pgOpenLogBtn")
        page.wait_for_function(OPEN, timeout=5000)
        page.fill("#pgFormTitle", "Device revenue post")
        page.fill("#pgGoalCount", "1")
        page.fill("#pgFormRevenue", "5")
        page.click("#pgSubmitBtn")
        page.wait_for_function(CLOSED, timeout=5000)
        assert posts == []
        assert page.locator("#pgRevenue").inner_text().strip() == "$5"
        assert page.locator("#pgRevenueSub").inner_text().strip() == "Counted on 1 of 2 results · Logged on this device"
        assert page.locator("#pgNetReturn").inner_text().strip() == "Not counted yet"
        assert page.locator("#pgNetReturnSub").inner_text().strip() == "Needs revenue on all 2 results (1 counted)"
        assert "-$" not in page.locator(".pg-kpi-grid").inner_text()
        assert errors == [], errors
        ctx.close()

        # C. The sample shop: the same typed form, kept on this device as the sample's.
        ctx, page, errors, posts, api = new_ctx(browser, 375, 667)
        page.goto(BASE + "/progress?workspace=sample", wait_until="networkidle", timeout=20000)
        page.wait_for_function("() => Boolean(window.museModes?.isSampleMode?.())", timeout=10000)
        assert page.locator("#pgPageTitle").inner_text().strip() == "Progress"
        page.click("#pgOpenLogBtn")
        page.wait_for_function(OPEN, timeout=5000)
        assert page.locator("#pgSignInNote").is_hidden()
        page.fill("#pgFormTitle", "Sample test move")
        page.fill("#pgFormClicks", "4")
        page.click("#pgSubmitBtn")
        page.wait_for_function(CLOSED, timeout=5000)
        assert posts == []
        row = local_rows(page, "muse.outcomes.sample")[-1]
        assert row["measured"] == ["clicks"] and row["clicks"] == 4 and "orders" not in row, row
        assert events(page) == [{"page": "progress", "workspace": "sample", "channel": "instagram_feed",
                                 "has_orders": False, "counted": "no", "saved_to": "device"}], events(page)
        assert errors == [], errors
        ctx.close()
    finally:
        browser.close()
print("STARTER_DEVICE_PARITY_OK")
"""
    try:
        _run(_script(body, base), "STARTER_DEVICE_PARITY_OK")
        assert live_calls == []
        row = stores["u-starter"]["document"]["outcomes"][0]
        assert row["measured"] == ["clicks", "signups"] and row["signups"] == 0, row
        assert "post_id" not in row and "campaign_id" not in row, row
    finally:
        server.should_exit = True
        thread.join(timeout=3)


def test_pr74_link_note_already_saved_and_refusals_e2e(monkeypatch: pytest.MonkeyPatch) -> None:
    """PR #74's server: `link_note` beside the saved confirmation, `already_saved` never adds a
    row or a second event, and its 409s (a key reused for other numbers, a link that would count
    one result twice) show the server's sentence and keep what was typed."""
    _require_playwright()
    doc = _load_fixture("art")
    first = doc["preferences"]["profile_meta"]["research"]["first_posts"]
    first[1]["posted"] = True
    first[1]["posted_at"] = (datetime.now(UTC) - timedelta(days=5)).isoformat()
    stores: dict[str, dict[str, Any]] = {
        "u-art74": {"document": doc, "version": 3, "owner_id": "u-art74"}
    }
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=True
    )
    body = r"""
plan, replies = [], []


def outcomes_route(route):
    req = route.request
    if req.method != "POST":
        return route.continue_()
    sent = json.loads(req.post_data or "{}")
    action = plan.pop(0) if plan else "pass"
    if action == "lost":
        route.fetch()
        return route.abort("failed")
    if action == "replay_last":
        # The server's answer to an earlier retry of a result this page already counted.
        return route.fulfill(status=200, content_type="application/json", body=replies[-1])
    if action == "reuse_key":
        # The same key as a saved result, with other numbers.
        reused = {**sent, "request_id": replies_keys[-1]}
        return route.continue_(post_data=json.dumps(reused))
    resp = route.fetch()
    if resp.status == 200:
        replies.append(resp.text())
        replies_keys.append(sent.get("request_id"))
    return route.fulfill(response=resp)


replies_keys = []

with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        ctx, page, errors, posts, api = new_ctx(browser, 375, 667, "u-art74")
        page.route("**/api/v1/outcomes", outcomes_route)

        # A. The link names a post we don't know, and its title would credit another post:
        #    nothing is saved, the server says why, the form is kept.
        page.goto(log_link(title="Speckled stoneware mug", channel="pinterest", post="stale-post-id",
                           campaign="cmp_a1b2c3d4e5f6"), wait_until="networkidle", timeout=20000)
        page.wait_for_selector(LOADED, state="attached", timeout=15000)
        page.wait_for_function(OPEN, timeout=5000)
        page.fill("#pgGoalCount", "1")
        refused = save(page)
        assert refused.status == 409, refused.text()
        wait_error(page, refused.json()["detail"])
        assert page.input_value("#pgGoalCount") == "1"
        assert events(page) == [] and page.locator("#pgMovesCount").inner_text().strip() == "1"
        assert page.locator("#pgSavedNote").is_hidden()

        # B. A post we don't know with a title of its own: saved without that link, and the
        #    server's note sits beside the confirmation.
        page.goto(log_link(title="Stale pin", channel="pinterest", post="stale-post-id",
                           campaign="cmp_a1b2c3d4e5f6"), wait_until="networkidle", timeout=20000)
        page.wait_for_selector(LOADED, state="attached", timeout=15000)
        page.wait_for_function(OPEN, timeout=5000)
        page.fill("#pgGoalCount", "2")
        saved = save(page)
        assert saved.status == 200, saved.text()
        note = saved.json().get("link_note")
        assert isinstance(note, str) and note.strip(), saved.json()
        page.wait_for_function(CLOSED, timeout=5000)
        assert page.locator("#pgSavedNote [data-saved-status]").inner_text().strip() == MSG["savedAccount"]
        assert page.locator("#pgSavedNote [data-link-note]").inner_text().strip() == note.strip()
        assert len(events(page)) == 1

        # C. The reply to a saved result is lost; the retry gets it back as already saved:
        #    one row, and one event (this page hadn't counted it).
        page.click("#pgOpenLogBtn")
        page.wait_for_function(OPEN, timeout=5000)
        assert page.locator("#pgSavedNote").is_hidden()
        page.fill("#pgFormTitle", "Holiday market")
        page.fill("#pgGoalCount", "2")
        plan[:] = ["lost"]
        page.click("#pgSubmitBtn")
        wait_error(page, MSG["offline"])
        again = save(page)
        assert again.status == 200 and again.json().get("already_saved") is True, again.json()
        page.wait_for_function(CLOSED, timeout=5000)
        assert posts[-1]["request_id"] == posts[-2]["request_id"], posts[-2:]
        assert page.locator("#pgSavedNote [data-saved-status]").inner_text().strip() == MSG["alreadySaved"]
        assert page.locator("#pgTimelineList li", has_text="Holiday market").count() == 1
        assert len(events(page)) == 2

        # D. Already saved again for a result this page counted: no second event, no second row.
        page.click("#pgOpenLogBtn")
        page.wait_for_function(OPEN, timeout=5000)
        page.fill("#pgFormTitle", "Holiday market encore")
        page.fill("#pgGoalCount", "5")
        plan[:] = ["replay_last"]
        assert save(page).status == 200
        page.wait_for_function(CLOSED, timeout=5000)
        assert len(events(page)) == 2, events(page)
        assert page.locator("#pgTimelineList li", has_text="Holiday market").count() == 1
        assert "Holiday market encore" not in page.locator("#pgTimelineList").inner_text()
        titles = [o["title"] for o in local_rows(page, "muse.outcomes.u-art74")]
        assert titles.count("Holiday market") == 1, titles

        # E. A key already used for a saved result, sent with other numbers: the server's 409
        #    sentence, the form kept, nothing counted.
        page.click("#pgOpenLogBtn")
        page.wait_for_function(OPEN, timeout=5000)
        page.fill("#pgFormTitle", "Gallery night")
        page.fill("#pgGoalCount", "3")
        plan[:] = ["reuse_key"]
        reused = save(page)
        assert reused.status == 409, reused.text()
        wait_error(page, reused.json()["detail"])
        assert page.input_value("#pgFormTitle") == "Gallery night" and page.input_value("#pgGoalCount") == "3"
        assert len(events(page)) == 2

        # E2. The question's count left blank, reach counted: the row says the asked count
        #     (PR #74's stamped primary_metric) is not counted, never 0.
        page.click("#pgCancelBtn")
        page.wait_for_function(CLOSED, timeout=5000)
        page.click("#pgOpenLogBtn")
        page.wait_for_function(OPEN, timeout=5000)
        page.fill("#pgFormTitle", "Window poster")
        page.fill("#pgGoalCount", "")
        page.fill("#pgFormReach", "30")
        poster = save(page)
        assert poster.status == 200 and poster.json()["outcome"].get("primary_metric") == "orders", poster.json()
        page.wait_for_function(CLOSED, timeout=5000)
        row = page.locator("#pgTimelineList li", has_text="Window poster").inner_text()
        assert "Reach: 30" in row and "Orders: not counted" in row, row
        assert "Orders: 0" not in row, row
        assert len(events(page)) == 3

        # F. Reload: the account holds what was really saved, once each.
        page.reload(wait_until="networkidle", timeout=20000)
        page.wait_for_selector(LOADED, state="attached", timeout=15000)
        timeline = page.locator("#pgTimelineList").inner_text()
        assert timeline.count("Holiday market") == 1 and "Stale pin" in timeline, timeline
        assert "Gallery night" not in timeline, timeline
        assert page.locator("#pgSavedNote").is_hidden()
        assert errors == [], errors
        ctx.close()
    finally:
        browser.close()
print("PR74_PARITY_OK")
"""
    try:
        _run(_script(body, base), "PR74_PARITY_OK")
        assert live_calls == []
        rows = stores["u-art74"]["document"]["outcomes"]
        titles = [o["title"] for o in rows]
        assert titles == [
            "Speckled stoneware mug",
            "Stale pin",
            "Holiday market",
            "Window poster",
        ], titles
        stale = rows[1]
        assert "post_id" not in stale and stale["measured"] == ["orders"], stale
    finally:
        server.should_exit = True
        thread.join(timeout=3)
