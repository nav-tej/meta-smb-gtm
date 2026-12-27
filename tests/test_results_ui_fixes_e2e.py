# ruff: noqa: E501  (embedded Playwright scripts)
"""Dec 26 front-end fixes, through the browser and the real routes on 127.0.0.1.

- Results: a plain form (no post link) asks its question only after the owner's workspace is
  read. A slow read shows one short line; a failed read refuses the save ("Reload before
  saving"); coming back to the tab reads the goal again, and the question follows it while no
  number is typed. The server stamps the count, so the question must be the one it judges by.
  Deferred server follow-up: a seller who types a number before the goal changes in another tab
  keeps the question they typed under.
- Results: clearing the note on "Update result" clears it.
- Profile: the channel-history table uses Results' goal words (an author's sales column is
  "Copies sold"; subscribers are "New subscribers").
- Home: "Last logged" says copies sold for an author, as Results does.

Synthetic fixtures from tests/fixtures/campaigns; no network, no model calls.
"""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from src.services import campaigns
from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _load_fixture, _start_campaign_server

INQUIRIES_Q = "How many people asked about working with you?"
ORDERS_Q = "How many orders?"
LOADING = "Loading your goal…"
UNREAD = "We could not load your goal. Reload before saving this result."


def _run(monkeypatch: pytest.MonkeyPatch, stores: dict[str, Any], script: str, *args: str) -> dict:
    python = _find_playwright_python()
    if python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(monkeypatch, stores, live_calls=live_calls)
    try:
        proc = subprocess.run(
            [python, "-c", HELPERS + script, base, *args],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        assert proc.returncode == 0, proc.stdout[-4000:] + proc.stderr[-4000:]
        assert not live_calls
        return json.loads(proc.stdout.strip().splitlines()[-1])
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def _consultant() -> dict[str, Any]:
    doc = _load_fixture("services")  # goal leads, business_type services
    doc["outcomes"] = []
    return {"seller": {"owner_id": "seller", "version": 1, "document": doc}}


HELPERS = r"""
import json, sys
from playwright.sync_api import sync_playwright

LOADED = '#pgLogForm[data-workspace-loaded="1"]'

def new_page(pw, base, owner, width=375):
    browser = pw.chromium.launch()
    ctx = browser.new_context(viewport={"width": width, "height": 900})
    ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base + "/") else r.abort())
    ctx.add_cookies([{"name": "muse_e2e_user", "value": owner, "url": base}])
    ctx.add_init_script(
        "try { localStorage.setItem('muse.autoimport.tried.v1:" + owner + "', 'today,create'); } catch (_) {}"
    )
    page = ctx.new_page()
    page.set_default_timeout(15000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    return browser, ctx, page, errors

def save(page, base):
    with page.expect_response(lambda r: r.url == base + "/api/v1/outcomes" and r.request.method == "POST") as resp:
        page.click("#pgSubmitBtn")
    assert resp.value.ok, resp.value.text()
    page.wait_for_selector("#pgLogModal", state="hidden")
    return resp.value.request.post_data_json, resp.value.json()["outcome"]

def question(page):
    return page.inner_text("#pgGoalQuestion").strip()
"""


FAILED_READ = r"""
base, cause = sys.argv[1], sys.argv[2]
with sync_playwright() as pw:
    browser, ctx, page, errors = new_page(pw, base, "seller")
    state = {"fail": True}
    posts = []
    page.on("request", lambda r: posts.append(r.url) if r.method == "POST" and r.url.endswith("/api/v1/outcomes") else None)
    if cause == "workspace":
        page.route("**/api/v1/account/workspace", lambda r: r.fulfill(
            status=503, content_type="application/json", body='{"detail": "Try again in a moment."}')
            if state["fail"] and r.request.method == "GET" else r.continue_())
    else:
        page.route("**/api/v1/outcomes", lambda r: r.abort()
            if state["fail"] and r.request.method == "GET" else r.continue_())
    page.goto(base + "/progress")
    page.wait_for_selector(LOADED, state="attached")
    page.click("#pgOpenLogBtn")
    # No question is asked and nothing can be saved: the seller is told to reload.
    assert page.inner_text("#pgFormError").strip() == UNREAD_TEXT, page.inner_text("#pgFormError")
    assert page.locator("#pgTypedGoalBox").is_hidden()
    assert page.is_disabled("#pgSubmitBtn") and page.is_disabled("#pgFormTitle")
    page.evaluate("document.getElementById('pgLogForm').requestSubmit()")
    page.wait_for_timeout(300)
    assert page.inner_text("#pgFormError").strip() == UNREAD_TEXT
    assert posts == [], posts
    # The reads work again: coming back to the tab reads the goal and the form opens up.
    state["fail"] = False
    page.evaluate("window.dispatchEvent(new Event('blur')); window.dispatchEvent(new Event('focus'))")
    page.wait_for_function("(q) => document.getElementById('pgGoalQuestion').textContent.trim() === q", arg=INQUIRIES_Q)
    assert page.locator("#pgFormError").is_hidden()
    page.fill("#pgFormTitle", "LinkedIn post about the audit")
    page.fill("#pgGoalCount", "2")
    sent, row = save(page, base)
    # A later read that fails keeps the goal already read: the question stays the consultant's.
    state["fail"] = True
    watched = "/api/v1/account/workspace" if cause == "workspace" else "/api/v1/outcomes"
    with page.expect_event("response" if cause == "workspace" else "requestfailed", lambda r: watched in r.url):
        page.evaluate("window.dispatchEvent(new Event('blur')); window.dispatchEvent(new Event('focus'))")
    page.wait_for_timeout(400)
    page.click("#pgOpenLogBtn")
    assert question(page) == INQUIRIES_Q, question(page)
    assert page.locator("#pgFormError").is_hidden() and not page.is_disabled("#pgGoalCount")
    print(json.dumps({"sent": sent, "row": row, "errors": errors}))
    browser.close()
""".replace("UNREAD_TEXT", repr(UNREAD)).replace("INQUIRIES_Q", repr(INQUIRIES_Q))


@pytest.mark.parametrize("cause", ["workspace", "results"])
def test_failed_goal_read_refuses_the_plain_form(
    monkeypatch: pytest.MonkeyPatch, cause: str
) -> None:
    stores = _consultant()
    out = _run(monkeypatch, stores, FAILED_READ, cause)
    assert not out["errors"], out["errors"]
    assert out["sent"]["measured"] == ["inquiries"] and out["sent"]["inquiries"] == 2
    assert out["row"]["primary_metric"] == "inquiries"
    assert [o["primary_metric"] for o in stores["seller"]["document"]["outcomes"]] == ["inquiries"]


SLOW_READ = r"""
base = sys.argv[1]
SLOW = '''
(() => {
  const real = window.fetch.bind(window);
  const waits = { '/api/v1/account/me': 2000, '/api/v1/account/workspace': 4500 };
  window.fetch = (input, init) => {
    const url = typeof input === 'string' ? input : (input && input.url) || '';
    const method = String((init && init.method) || 'GET').toUpperCase();
    const path = Object.keys(waits).find((p) => url.includes(p));
    if (path && method === 'GET') {
      return new Promise((resolve) => setTimeout(resolve, waits[path])).then(() => real(input, init));
    }
    return real(input, init);
  };
})();
'''
with sync_playwright() as pw:
    browser, ctx, page, errors = new_page(pw, base, "seller")
    page.add_init_script(SLOW)
    page.goto(base + "/progress", wait_until="domcontentloaded")
    page.wait_for_function("() => window.museAccount && window.museAccount.getSnapshot().auth_status === 'loading'")
    # One short line while the account and then the goal load: no question, no typing, no save.
    early = page.evaluate('''() => {
        document.getElementById('pgOpenLogBtn').click();
        return {
            status: window.museAccount.getSnapshot().auth_status,
            question: document.getElementById('pgGoalQuestion').textContent.trim(),
            disabled: document.getElementById('pgGoalCount').disabled && document.getElementById('pgSubmitBtn').disabled,
        };
    }''')
    assert early == {"status": "loading", "question": LOADING_TEXT, "disabled": True}, early
    page.wait_for_function("() => window.museAccount.getSnapshot().user")
    page.wait_for_timeout(200)
    assert question(page) == LOADING_TEXT, question(page)
    assert page.is_disabled("#pgGoalCount") and page.is_disabled("#pgSubmitBtn")
    assert page.locator("#pgFormError").is_hidden()
    page.wait_for_function("(q) => document.getElementById('pgGoalQuestion').textContent.trim() === q", arg=INQUIRIES_Q)
    assert page.get_attribute("#pgGoalCount", "data-goal-field") == "inquiries"
    page.fill("#pgFormTitle", "LinkedIn post about the audit")
    page.fill("#pgGoalCount", "2")
    sent, row = save(page, base)
    print(json.dumps({"sent": sent, "row": row, "errors": errors}))
    browser.close()
""".replace("LOADING_TEXT", repr(LOADING)).replace("INQUIRIES_Q", repr(INQUIRIES_Q))


def test_slow_goal_read_holds_the_question(monkeypatch: pytest.MonkeyPatch) -> None:
    stores = _consultant()
    out = _run(monkeypatch, stores, SLOW_READ)
    assert not out["errors"], out["errors"]
    assert out["sent"]["measured"] == ["inquiries"]
    assert out["row"]["primary_metric"] == "inquiries"


COME_BACK = r"""
base = sys.argv[1]
with sync_playwright() as pw:
    browser, ctx, page, errors = new_page(pw, base, "seller")
    page.goto(base + "/progress")
    page.wait_for_selector(LOADED, state="attached")
    page.click("#pgOpenLogBtn")
    assert question(page) == INQUIRIES_Q, question(page)
    # Choosing an answer kind is not a number: the question can still change.
    page.check("#pgChoiceUnknown")
    page.check("#pgChoiceNumber")
    # In another tab the seller changes their setup goal to sales.
    other = ctx.new_page()
    other.goto(base + "/progress")
    other.evaluate('''async () => {
        await window.museAccount.ready();
        const {document} = await window.museAccount.loadWorkspace('seller');
        document.onboarding.goal = 'sales';
        await window.museAccount.saveWorkspace(document, 'seller');
    }''')
    other.close()
    # Back on this tab, with no number typed yet: the open form follows the new goal.
    page.evaluate("window.dispatchEvent(new Event('blur')); window.dispatchEvent(new Event('focus'))")
    page.wait_for_function("(q) => document.getElementById('pgGoalQuestion').textContent.trim() === q", arg=ORDERS_Q)
    page.fill("#pgFormTitle", "LinkedIn post about the audit")
    page.fill("#pgGoalCount", "2")
    sent, row = save(page, base)
    print(json.dumps({"sent": sent, "row": row, "errors": errors}))
    browser.close()
""".replace("INQUIRIES_Q", repr(INQUIRIES_Q)).replace("ORDERS_Q", repr(ORDERS_Q))


def test_coming_back_reads_the_goal_again(monkeypatch: pytest.MonkeyPatch) -> None:
    stores = _consultant()
    out = _run(monkeypatch, stores, COME_BACK)
    assert not out["errors"], out["errors"]
    assert out["sent"]["measured"] == ["orders"]
    assert out["row"]["primary_metric"] == "orders"


CLEAR_NOTE = r"""
base = sys.argv[1]
with sync_playwright() as pw:
    browser, ctx, page, errors = new_page(pw, base, "seller")
    page.goto(base + "/progress?title=GTM+audit&post=svc-post-1&channel=linkedin")
    page.wait_for_selector(LOADED, state="attached")
    page.fill("#pgGoalCount", "2")
    page.fill("#pgFormNotes", "Two founders asked after the post")
    save(page, base)
    page.click(".pg-update-result")
    page.wait_for_selector(LOADED, state="attached")
    assert page.input_value("#pgFormNotes") == "Two founders asked after the post"
    page.fill("#pgFormNotes", "")
    page.fill("#pgGoalCount", "3")
    sent, row = save(page, base)
    text = page.locator(".pg-timeline-item").first.inner_text()
    print(json.dumps({"sent": sent, "row": row, "text": text, "errors": errors}))
    browser.close()
"""


def test_clearing_the_note_on_update_clears_it(monkeypatch: pytest.MonkeyPatch) -> None:
    stores = _consultant()
    research = stores["seller"]["document"]["preferences"]["profile_meta"]["research"]
    research["posts_completed_at"] = "2020-01-01T00:00:00Z"
    research["first_posts"][0]["posted_at"] = "2020-01-02T00:00:00Z"
    out = _run(monkeypatch, stores, CLEAR_NOTE)
    assert not out["errors"], out["errors"]
    assert out["sent"]["notes"] == "" and out["sent"]["previous_result_id"]
    rows = stores["seller"]["document"]["outcomes"]
    assert len(rows) == 1 and rows[0]["inquiries"] == 3
    assert not rows[0].get("notes"), rows[0]
    assert "Notes:" not in out["text"], out["text"]


def _history_doc(name: str, goal: str, metric: str) -> dict[str, Any]:
    """A campaign with two counted, posted setup posts in the history window."""
    doc = _load_fixture(name)
    now = datetime.now(UTC)
    doc["campaigns"] = [dict(doc["campaigns"][0], goal=goal)]
    setup = campaigns.research(doc)
    setup["posts_completed_at"] = (now - timedelta(days=10)).isoformat()
    doc["outcomes"] = []
    cid = doc["campaigns"][0]["id"]
    for index, post in enumerate(setup["first_posts"][:2]):
        published = now - timedelta(days=8 - index)
        post.update(posted=True, posted_at=published.isoformat())
        doc["outcomes"].append(
            {
                "id": f"{name}-answer-{index}",
                "post_id": post["id"],
                "campaign_id": cid,
                "title": post["offer_ref"],
                "channel": post["channel"],
                "primary_metric": metric,
                "created_at": (published + timedelta(days=1)).isoformat(),
                "status": "reported",
                "measured": [metric],
                metric: index + 2,
            }
        )
    return doc


HISTORY = r"""
base, owners = sys.argv[1], json.loads(sys.argv[2])
heads = {}
with sync_playwright() as pw:
    for owner in owners:
        browser, ctx, page, errors = new_page(pw, base, owner, width=1440)
        page.goto(base + "/profile#campaigns")
        table = page.locator("[data-channel-history] table")
        table.wait_for()
        heads[owner] = table.locator("thead th").all_text_contents()
        assert not errors, errors
        browser.close()
print(json.dumps(heads))
"""


def test_channel_history_uses_results_goal_words(monkeypatch: pytest.MonkeyPatch) -> None:
    docs = {
        "author-sales": _history_doc("author", "sales", "orders"),
        "author-subscribers": _history_doc("author", "subscribers", "signups"),
        "art-sales": _history_doc("art", "sales", "orders"),
    }
    stores = {uid: {"owner_id": uid, "version": 1, "document": doc} for uid, doc in docs.items()}
    heads = _run(monkeypatch, stores, HISTORY, json.dumps(list(docs)))
    assert heads == {
        "author-sales": ["Channel", "Copies sold", "Posts counted"],
        "author-subscribers": ["Channel", "New subscribers", "Posts counted"],
        "art-sales": ["Channel", "Orders", "Posts counted"],
    }, heads


def _home_doc(name: str, outcome: dict[str, Any]) -> dict[str, Any]:
    """Setup done, no campaign and nothing posted waiting: Home's Result row shows the last
    logged result."""
    doc = _load_fixture(name)
    doc["campaigns"] = []
    for post in campaigns.research(doc).get("first_posts", []):
        post["posted"] = False
        post.pop("posted_at", None)
    doc["outcomes"] = [outcome]
    return doc


LAST_LOGGED = r"""
base, owners = sys.argv[1], json.loads(sys.argv[2])
texts = {}
with sync_playwright() as pw:
    for owner in owners:
        browser, ctx, page, errors = new_page(pw, base, owner, width=1440)
        page.goto(base + "/")
        page.wait_for_selector("#firstMoveCard:not([hidden])")
        page.wait_for_function("() => document.getElementById('firstMoveCard').innerText.includes('Last logged')")
        texts[owner] = page.locator("#firstMoveCard").inner_text()
        assert not errors, errors
        browser.close()
print(json.dumps(texts))
"""


def test_home_last_logged_uses_results_goal_words(monkeypatch: pytest.MonkeyPatch) -> None:
    typed = {
        "id": "typed-1",
        "title": "Launch week newsletter",
        "date": "2026-12-20",
        "channel": "email",
        "created_at": "2026-12-20T10:00:00+00:00",
        "status": "reported",
        "measured": ["orders"],
        "orders": 2,
    }
    legacy = {"title": "Older newsletter", "date": "2026-12-01", "orders": 3, "clicks": 1}
    docs = {
        "author-typed": _home_doc("author", typed),
        "author-legacy": _home_doc("author", legacy),
        "art-typed": _home_doc("art", {**typed, "title": "Mug pin", "channel": "pinterest"}),
    }
    stores = {uid: {"owner_id": uid, "version": 1, "document": doc} for uid, doc in docs.items()}
    texts = _run(monkeypatch, stores, LAST_LOGGED, json.dumps(list(docs)))
    assert "Last logged: Launch week newsletter (2 copies sold)." in texts["author-typed"], texts
    assert "Last logged: Older newsletter (3 copies sold, 1 click)." in texts["author-legacy"], (
        texts
    )
    assert "Last logged: Mug pin (2 orders)." in texts["art-typed"], texts
