# ruff: noqa: E501  (embedded Playwright script)
"""Offline regression for a plain Results entry racing with a setup goal switch.

A consultant opens a plain first entry on `/progress` under LEADS, types 2 inquiries plus title
and notes, and another tab switches setup to SALES before Save. The first submit must get HTTP
409 with no automatic save, keep title and notes, switch to the orders question with a blank
`#pgGoalCount`, and preserve the original 2 in `#pgFormInquiries`. Entering 0 orders and saving
again persists one result with both counts measured and `primary_metric == "orders"`.
"""

from __future__ import annotations

import pytest

from tests.test_results_ui_fixes_e2e import INQUIRIES_Q, ORDERS_Q, _consultant, _run

TITLE = "LinkedIn post about the audit"
NOTES = "Two founders asked after the post"

GOAL_SWITCH = (
    r"""
base, width = sys.argv[1], int(sys.argv[2])
with sync_playwright() as pw:
    browser, ctx, page, errors = new_page(pw, base, "seller", width=width)
    posts = []
    page.on(
        "request",
        lambda r: posts.append(r.url)
        if r.method == "POST" and r.url.endswith("/api/v1/outcomes")
        else None,
    )
    page.goto(base + "/progress")
    page.wait_for_selector(LOADED, state="attached")
    page.click("#pgOpenLogBtn")
    assert question(page) == INQUIRIES_Q, question(page)
    assert page.get_attribute("#pgGoalCount", "data-goal-field") == "inquiries"
    assert page.locator("#pgFormInquiries").is_hidden()

    # Fill inquiries, notes and title before another tab switches setup to sales.
    page.fill("#pgGoalCount", "2")
    page.fill("#pgFormNotes", NOTES_TEXT)
    page.fill("#pgFormTitle", TITLE_TEXT)

    other = ctx.new_page()
    other.goto(base + "/progress")
    other.evaluate('''async () => {
        await window.museAccount.ready();
        const {document} = await window.museAccount.loadWorkspace('seller');
        document.onboarding.goal = 'sales';
        await window.museAccount.saveWorkspace(document, 'seller');
    }''')
    other.close()

    # First submit gets HTTP 409, keeps title/notes, updates question, and never auto-saves.
    with page.expect_response(
        lambda r: r.url == base + "/api/v1/outcomes" and r.request.method == "POST"
    ) as resp:
        page.click("#pgSubmitBtn")
    first = resp.value
    first_sent = first.request.post_data_json
    assert first_sent["measured"] == ["inquiries"] and first_sent["inquiries"] == 2, first_sent
    assert first.status == 409, f"expected 409, got {first.status}: {first.text()}"
    page.wait_for_function(
        "(q) => document.getElementById('pgGoalQuestion').textContent.trim() === q"
        " && !document.getElementById('pgGoalCount').disabled"
        " && !document.getElementById('pgSubmitBtn').disabled",
        arg=ORDERS_Q,
    )
    page.wait_for_timeout(400)
    assert len(posts) == 1, posts
    assert page.locator("#pgLogModal").is_visible()
    assert page.locator("#pgFormError").is_visible() and page.inner_text("#pgFormError").strip()
    assert page.is_checked("#pgChoiceNumber")
    assert page.input_value("#pgFormTitle") == TITLE_TEXT
    assert page.input_value("#pgFormNotes") == NOTES_TEXT
    assert question(page) == ORDERS_Q, question(page)
    assert page.get_attribute("#pgGoalCount", "data-goal-field") == "orders"
    assert page.input_value("#pgGoalCount") == ""
    assert page.locator("#pgFormInquiries").is_visible() and not page.is_disabled("#pgFormInquiries")
    assert page.input_value("#pgFormInquiries") == "2"
    after_409 = page.evaluate(
        "async () => (await (await fetch('/api/v1/outcomes', {headers: {'x-muse-owner': 'seller'}})).json()).outcomes"
    )
    assert after_409 == [], after_409

    # Enter 0 orders and confirm again: saves one result with both counts measured.
    page.fill("#pgGoalCount", "0")
    sent, row = save(page, base)
    assert len(posts) == 2, posts
    assert page.locator(".pg-timeline-item").count() == 1
    print(json.dumps({"first_status": first.status, "sent": sent, "row": row, "errors": errors}))
    browser.close()
""".replace("INQUIRIES_Q", repr(INQUIRIES_Q))
    .replace("ORDERS_Q", repr(ORDERS_Q))
    .replace("TITLE_TEXT", repr(TITLE))
    .replace("NOTES_TEXT", repr(NOTES))
)


@pytest.mark.parametrize("width", [375, 1440])
def test_plain_entry_goal_switch_409_preserves_inquiries_and_saves_once(
    monkeypatch: pytest.MonkeyPatch, width: int
) -> None:
    stores = _consultant()
    assert stores["seller"]["document"]["onboarding"]["goal"] == "leads"
    out = _run(monkeypatch, stores, GOAL_SWITCH, str(width))
    assert not out["errors"], out["errors"]
    assert out["first_status"] == 409
    assert out["sent"]["measured"] == ["orders", "inquiries"]
    assert out["sent"]["orders"] == 0 and out["sent"]["inquiries"] == 2
    assert out["sent"]["title"] == TITLE and out["sent"]["notes"] == NOTES
    assert out["row"]["primary_metric"] == "orders"
    assert out["row"]["measured"] == ["orders", "inquiries"]
    assert out["row"]["orders"] == 0 and out["row"]["inquiries"] == 2
    assert stores["seller"]["document"]["onboarding"]["goal"] == "sales"
    rows = stores["seller"]["document"]["outcomes"]
    assert len(rows) == 1, rows
    saved = rows[0]
    assert saved["status"] == "reported" and saved["primary_metric"] == "orders"
    assert saved["measured"] == ["orders", "inquiries"]
    assert saved["orders"] == 0 and saved["inquiries"] == 2
    assert saved["title"] == TITLE and saved["notes"] == NOTES


UNKNOWN_SWITCH = r"""
base, choice = sys.argv[1:]
with sync_playwright() as pw:
    browser, ctx, page, errors = new_page(pw, base, "seller")
    page.goto(base + "/progress")
    page.wait_for_selector(LOADED, state="attached")
    page.click("#pgOpenLogBtn")
    page.fill("#pgFormTitle", "Newsletter post")
    assert page.get_attribute("#pgGoalCount", "data-goal-field") == "signups"
    page.fill("#pgGoalCount", "0")
    page.fill("#pgFormClicks", "9")
    page.fill("#pgFormInquiries", "2")
    page.check("#pgChoiceUnknown")

    other = ctx.new_page()
    other.goto(base + "/progress")
    other.evaluate('''async () => {
        await window.museAccount.ready();
        const {document} = await window.museAccount.loadWorkspace('seller');
        document.onboarding.goal = 'leads';
        await window.museAccount.saveWorkspace(document, 'seller');
    }''')
    other.close()
    with page.expect_response(
        lambda r: r.url == base + "/api/v1/outcomes" and r.request.method == "POST"
    ) as resp:
        page.click("#pgSubmitBtn")
    assert resp.value.status == 409
    attempted = resp.value.request.post_data_json
    assert attempted["status"] == "unknown" and attempted["measured"] == []
    page.wait_for_selector("#pgFormError")
    assert page.get_attribute("#pgGoalCount", "data-goal-field") == "inquiries"
    assert page.is_checked("#pgChoiceUnknown")
    assert page.locator("#pgExtrasWrap").is_hidden() and page.is_disabled("#pgGoalCount")
    if choice == "number":
        page.check("#pgChoiceNumber")
        assert page.input_value("#pgGoalCount") == "2" and page.locator("#pgFormInquiries").is_hidden()
        assert page.locator("#pgFormSignups").is_visible() and page.input_value("#pgFormSignups") == "0"
        assert page.input_value("#pgFormClicks") == "9"
    sent, row = save(page, base)
    assert not errors, errors
    print(json.dumps(sent))
    browser.close()
"""


@pytest.mark.parametrize("choice", ["unknown", "number"])
def test_switch_from_signups_keeps_hidden_numbers_until_explicitly_chosen(monkeypatch, choice):
    stores = _consultant()
    stores["seller"]["document"]["onboarding"]["goal"] = "subscribers"
    sent = _run(monkeypatch, stores, UNKNOWN_SWITCH, choice)
    (saved,) = stores["seller"]["document"]["outcomes"]
    assert saved["primary_metric"] == "inquiries"
    for entry in (sent, saved):
        if choice == "unknown":
            assert entry["status"] == "unknown" and entry["measured"] == []
            assert not {"clicks", "signups", "inquiries"}.intersection(entry)
        else:
            assert entry["status"] == "reported"
            assert entry["measured"] == ["clicks", "signups", "inquiries"]
            assert (entry["clicks"], entry["signups"], entry["inquiries"]) == (9, 0, 2)
