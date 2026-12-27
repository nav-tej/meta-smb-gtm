# ruff: noqa: E501  (embedded Playwright scripts)
"""Dec 26 in Create: the link the seller types is kept for the next draft, and "I posted this" never
stops on a bracketed playbook prompt.

- Create sends `destination_source: "seller"` with the link only when the seller typed it in the
  Destination link field or changed it in Edit details. Saving Edit details without touching the
  link sends nothing for it, not even the same page spelled another way (a trailing slash), so a
  link we picked never passes as the seller's. The server's next draft keeps the seller's link as
  is, an Instagram profile included (tests/test_typed_links.py has the rules).
- "I posted this" works while a prompt such as "[The client's problem in the first 140
  characters]" is still in the draft: the seller has already posted. Copy text and Get post still
  stop and ask for the seller's own words.

Local 127.0.0.1 server only (the campaign workspace server), the services fixture, no model call.
"""

from __future__ import annotations

import json
import subprocess
import textwrap
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from src.services import campaigns
from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _start_campaign_server

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "campaigns"
SHOT_DIR = REPO_ROOT / "outputs" / "typed_links_e2e"
CID = "cmp_b1c2d3e4f5a6"
INSTAGRAM = "https://www.instagram.com/northsideadvice"
FACEBOOK = "https://www.facebook.com/northsideadvice"
PROMPT_WIDTHS = (375, 1440)


def _services() -> dict[str, Any]:
    return json.loads((FIXTURES_DIR / "services.json").read_text(encoding="utf-8"))


def _stores() -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    """Each account with one campaign draft already made, and that draft's id."""
    docs: dict[str, dict[str, Any]] = {}
    # Without the offer page, the draft takes the saved shop link as written: a bare host, which a
    # browser spells with a trailing slash.
    linked = _services()
    campaigns.research(linked)["offer"].pop("source_url")
    docs["tl-link"] = linked
    # Without saved facts, the draft asks for the structure's steps in brackets.
    for width in PROMPT_WIDTHS:
        bare = _services()
        audience = campaigns.research(bare)["audiences"][0]
        audience.pop("what_to_make")
        audience.pop("why_they_buy")
        docs[f"tl-prompt-{width}"] = bare
    stores: dict[str, dict[str, Any]] = {}
    posts: dict[str, str] = {}
    for uid, doc in docs.items():
        doc, post, _ = campaigns.create_post(doc, CID, f"{uid}-0001")
        posts[uid] = post["id"]
        stores[uid] = {"document": deepcopy(doc), "version": 3, "owner_id": uid}
    assert (
        stores["tl-link"]["document"]["campaign_posts"][0]["destination_url"]
        == "https://northside.test"
    )
    assert stores["tl-link"]["document"]["campaign_posts"][0]["destination_source"] == "shop"
    assert stores["tl-prompt-375"]["document"]["campaign_posts"][0]["hook"].startswith("[")
    return stores, posts


COMMON = textwrap.dedent(
    """
    import json, sys
    from playwright.sync_api import sync_playwright

    BASE, SHOTS, CID = sys.argv[1], sys.argv[2], sys.argv[3]
    POSTS = json.loads(sys.argv[4])
    TRACK = (
        "window.__copied = [];"
        "Object.defineProperty(navigator, 'clipboard', { value: { writeText: async (t) => { window.__copied.push(t); } }, configurable: true });"
    )

    def new_page(browser, width, user):
        ctx = browser.new_context(viewport={"width": width, "height": 900})
        ctx.add_cookies([{"name": "muse_e2e_user", "value": user, "url": BASE}])
        # Not the subject here: no first-visit listing scan.
        ctx.add_init_script("try { localStorage.setItem('muse.autoimport.tried.v1:" + user + "', 'today,create'); } catch (_) {}")
        ctx.add_init_script(TRACK)
        page = ctx.new_page()
        log = {"errors": [], "patches": []}
        page.on("pageerror", lambda e: log["errors"].append(f"pageerror: {e}"))
        page.on("console", lambda m: log["errors"].append(f"console: {m.text}") if m.type == "error" and not m.text.startswith("Failed to load resource") else None)
        page.on("request", lambda r: log["patches"].append(r.post_data_json) if r.method == "PATCH" and "/posts/" in r.url else None)
        return ctx, page, log

    def open_post(page, post_id):
        page.goto(BASE + f"/today?from=campaign&campaign={CID}&post={post_id}", wait_until="networkidle")
        page.wait_for_function("(id) => window.museDailySnapshot?.().campaignPostId === id", arg=post_id, timeout=15000)

    def is_patch(post_id):
        return lambda r: r.request.method == "PATCH" and f"/posts/{post_id}" in r.url

    def copy_words(page):
        # A text post has one button for its words, the main one. The others also offer "Copy text".
        copy = page.locator("#copyOnly")
        (copy if copy.is_visible() else page.locator("#getPost")).click()

    def notice_text(page):
        return page.evaluate("() => { const n = document.getElementById('notice'); return n && !n.hidden ? n.textContent : ''; }")

    def wait_notice(page, text):
        page.wait_for_function("(t) => { const n = document.getElementById('notice'); return Boolean(n && !n.hidden && n.textContent.includes(t)); }", arg=text, timeout=10000)

    def server_post(page, owner, post_id):
        data = page.evaluate("async (o) => (await fetch('/api/v1/campaigns', { headers: { 'X-Muse-Owner': o } })).json()", owner)
        found = [p for v in data["campaigns"] for p in v["posts"] if p["id"] == post_id]
        assert len(found) == 1, data
        return found[0], data["version"]
    """
)


def _run(body: str, monkeypatch: pytest.MonkeyPatch, done: str) -> dict[str, dict[str, Any]]:
    pw = _find_playwright_python()
    if pw is None:
        pytest.skip("Playwright + Chromium not installed in this environment")
    stores, posts = _stores()
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(monkeypatch, stores, live_calls=live_calls)
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run(
            [pw, "-c", COMMON + textwrap.dedent(body), base, str(SHOT_DIR), CID, json.dumps(posts)],
            capture_output=True,
            text=True,
            check=False,
            timeout=300,
        )
    finally:
        server.should_exit = True
        thread.join(timeout=5)
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout[-4000:]}\nSTDERR:\n{proc.stderr[-6000:]}"
    assert done in proc.stdout, proc.stdout
    assert live_calls == [], f"Crawls or model calls: {live_calls}"
    return stores


def test_create_marks_the_link_the_seller_typed_and_the_next_draft_keeps_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    body = f"""
    INSTAGRAM, FACEBOOK = {INSTAGRAM!r}, {FACEBOOK!r}
    OWNER = "tl-link"
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx, page, log = new_page(browser, 375, OWNER)
        first = POSTS[OWNER]
        open_post(page, first)
        assert page.input_value("#campaignPostDestUrl") == "https://northside.test"

        # 1. Edit details saved without touching the link: nothing is sent for the link, so the
        #    shop link we picked stays ours (checked like any pick on the next draft).
        page.click("#openSetup")
        assert page.input_value("#productLink") == "https://northside.test/"
        page.fill("#productDescription", "A two-week audit for seed-stage founders.")
        page.click("#itemForm .dialog-actions button.primary")
        assert page.input_value("#campaignPostDestUrl") == "https://northside.test"
        page.fill("#postHook", "My own opening")
        page.check("#reviewed")
        with page.expect_response(is_patch(first), timeout=10000) as saved:
            copy_words(page)
        sent = saved.value.request.post_data_json
        assert sent["hook"] == "My own opening", sent
        assert "destination_url" not in sent and "destination_source" not in sent, sent
        assert saved.value.json()["post"]["destination_source"] == "shop"

        # 2. The seller types their Instagram profile: Create says the seller set it.
        page.fill("#campaignPostDestUrl", INSTAGRAM)
        page.check("#reviewed")
        with page.expect_response(is_patch(first), timeout=10000) as saved:
            copy_words(page)
        sent = saved.value.request.post_data_json
        assert sent["destination_url"] == INSTAGRAM and sent["destination_source"] == "seller", sent
        assert saved.value.json()["post"]["destination_source"] == "seller"
        assert INSTAGRAM in page.evaluate("() => window.__copied.at(-1)")

        # 3. "I posted this", then the server's next draft keeps the seller's own link.
        page.check("#reviewed")
        with page.expect_response(is_patch(first), timeout=10000) as posted:
            page.click("#markPosted")
        assert posted.value.request.post_data_json["status"] == "posted"
        assert posted.value.json()["post"]["status"] == "posted"
        _, version = server_post(page, OWNER, first)
        made = page.evaluate(
            '''async ([cid, owner, version]) => {{
                const r = await fetch(`/api/v1/campaigns/${{cid}}/posts`, {{
                    method: 'POST',
                    headers: {{ 'Content-Type': 'application/json', 'X-Muse-Owner': owner }},
                    body: JSON.stringify({{ request_id: 'tl-link-0002', expected_owner: owner, expected_version: version }}),
                }});
                return {{ status: r.status, body: await r.json() }};
            }}''',
            [CID, OWNER, version],
        )
        assert made["status"] == 200, made
        second = made["body"]["post"]
        assert (second["destination_url"], second["destination_source"]) == (INSTAGRAM, "seller"), second

        # 4. On that draft the seller changes the link in Edit details: theirs again.
        open_post(page, second["id"])
        assert page.input_value("#campaignPostDestUrl") == INSTAGRAM
        assert page.get_attribute("#destinationLink", "href") == INSTAGRAM
        page.click("#openSetup")
        page.fill("#productLink", FACEBOOK)
        page.click("#itemForm .dialog-actions button.primary")
        assert page.input_value("#campaignPostDestUrl") == FACEBOOK
        with page.expect_response(is_patch(second["id"]), timeout=10000) as saved:
            page.click("#saveAccountDraft")
        sent = saved.value.request.post_data_json
        assert sent["destination_url"] == FACEBOOK and sent["destination_source"] == "seller", sent
        stored, _ = server_post(page, OWNER, second["id"])
        assert (stored["destination_url"], stored["destination_source"]) == (FACEBOOK, "seller"), stored
        page.screenshot(path=f"{{SHOTS}}/typed-link-375.png")
        # Every link change Create sent named the seller; nothing else carried the marker.
        for patch in log["patches"]:
            assert ("destination_url" in patch) == ("destination_source" in patch), log["patches"]
        assert not log["errors"], log["errors"]
        ctx.close()
        browser.close()
    print("TYPED_LINK_OK")
    """
    stores = _run(body, monkeypatch, "TYPED_LINK_OK")
    saved = stores["tl-link"]["document"]["campaign_posts"]
    assert [(p["destination_url"], p["destination_source"]) for p in saved] == [
        (INSTAGRAM, "seller"),
        (FACEBOOK, "seller"),
    ]


def test_i_posted_this_works_with_a_bracketed_prompt_and_copy_still_stops(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    body = f"""
    PROMPT = "Replace the prompt in brackets with your own words first."
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width in {PROMPT_WIDTHS!r}:
            owner = f"tl-prompt-{{width}}"
            post_id = POSTS[owner]
            ctx, page, log = new_page(browser, width, owner)
            open_post(page, post_id)
            hook = page.input_value("#postHook")
            assert hook == "[The client's problem in the first 140 characters]", hook
            page.check("#reviewed")

            # Copy text and Get post still stop on the prompt, and send nothing. "Copy text"
            # only shows beside the photo export; a text post has the one button.
            for button in ("#copyOnly", "#getPost"):
                page.select_option("#format", "image" if button == "#copyOnly" else "text")
                page.check("#reviewed")  # another format asks for the check again
                page.click(button)
                wait_notice(page, PROMPT)
                assert page.evaluate("() => document.activeElement.id") == "postHook"
                assert page.evaluate("() => window.__copied") == [], button
                assert log["patches"] == [], (button, log["patches"])
                assert page.evaluate("() => window.museDailySnapshot().campaignPostStatus") == "draft"
                page.evaluate("() => {{ document.getElementById('notice').hidden = true; }}")

            # "I posted this" goes through: the seller has already posted it.
            with page.expect_response(lambda r: r.request.method == "PATCH" and f"/posts/{{post_id}}" in r.url, timeout=10000) as posted:
                page.click("#markPosted")
            assert posted.value.status == 200
            sent = posted.value.request.post_data_json
            assert sent["status"] == "posted" and "hook" not in sent, sent
            page.wait_for_function("() => window.museDailySnapshot().campaignPostStatus === 'posted'", timeout=10000)
            wait_notice(page, "Log how it did when results come in.")
            assert PROMPT not in notice_text(page)
            stored, _ = server_post(page, owner, post_id)
            assert stored["status"] == "posted" and stored["hook"] == hook, stored
            assert page.locator("#logResultLink").is_visible()
            page.screenshot(path=f"{{SHOTS}}/posted-with-prompt-{{width}}.png")
            assert not log["errors"], log["errors"]
            ctx.close()
        browser.close()
    print("PROMPT_POSTED_OK")
    """
    stores = _run(body, monkeypatch, "PROMPT_POSTED_OK")
    for width in PROMPT_WIDTHS:
        post = stores[f"tl-prompt-{width}"]["document"]["campaign_posts"][0]
        assert post["status"] == "posted" and post["posted_at"], post
