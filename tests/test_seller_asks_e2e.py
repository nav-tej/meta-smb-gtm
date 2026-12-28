# ruff: noqa: E501  (embedded Playwright scripts)
"""Dec 27 in Create (Nav picked option A): a campaign draft asks in the seller's words, and the
prompt check offers to go ahead anyway.

- The campaign guide lists the structure's seller-facing asks (`structure_asks`, playbook v2), not
  the reviewers' steps. A draft made before then has only the steps, and its guide lists them.
- Copy text on a draft whose opening line is still a prompt in brackets says "Replace the prompt
  in brackets with your own words first.", focuses the opening line, copies nothing and offers
  "Copy anyway" (a secondary button). Pressing it copies the post as it is, and a second Copy text
  on that post doesn't ask again. Nothing is saved: after a reload Copy text asks again.
- Get post on a draft made before Dec 27 stops on its old prompt and offers "Get post anyway".
- "I posted this" never asks.

Local 127.0.0.1 server only (the campaign workspace server; any other address is refused), the
services fixture without saved facts, no model call, at 375 and 1440 px.
"""

from __future__ import annotations

import json
import re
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
SHOT_DIR = REPO_ROOT / "outputs" / "seller_asks_e2e"
CID = "cmp_b1c2d3e4f5a6"
WIDTHS = (375, 1440)


def _v1_prompt(step: str) -> str:
    """How playbook v1 asked for a step in brackets, as a draft made before Dec 27 holds it."""
    text = re.sub(r"(?i)^hook:\s*", "", step.strip())
    return f"[{text[:1].upper()}{text[1:]}]"


def _stores() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Per width, an account with a new draft and one with a draft made before Dec 27. Without
    saved facts, each opens with a prompt in brackets."""
    stores: dict[str, dict[str, Any]] = {}
    posts: dict[str, dict[str, Any]] = {}
    for width in WIDTHS:
        for kind in ("new", "old"):
            uid = f"sa-{kind}-{width}"
            doc = json.loads((FIXTURES_DIR / "services.json").read_text(encoding="utf-8"))
            audience = campaigns.research(doc)["audiences"][0]
            audience.pop("what_to_make")
            audience.pop("why_they_buy")
            doc, post, _ = campaigns.create_post(doc, CID, f"{uid}-0001")
            assert post["hook"] == f"[{post['structure_asks'][0]}]", post
            if kind == "old":
                post = doc["campaign_posts"][-1]
                del post["structure_asks"]
                post["hook"] = _v1_prompt(post["structure_steps"][0])
                post["caption"] = _v1_prompt(post["structure_steps"][1])
            posts[uid] = {
                "id": post["id"],
                "hook": post["hook"],
                "asks": post.get("structure_asks"),
                "steps": post["structure_steps"],
            }
            stores[uid] = {"document": deepcopy(doc), "version": 3, "owner_id": uid}
    return stores, posts


SCRIPT = textwrap.dedent(
    """
    import json, re, sys
    from playwright.sync_api import sync_playwright

    BASE, SHOTS, CID = sys.argv[1], sys.argv[2], sys.argv[3]
    POSTS, WIDTHS = json.loads(sys.argv[4]), json.loads(sys.argv[5])
    PROMPT = "Replace the prompt in brackets with your own words first."
    TRACK = (
        "window.__copied = [];"
        "Object.defineProperty(navigator, 'clipboard', { value: { writeText: async (t) => { window.__copied.push(t); } }, configurable: true });"
    )

    def local_only(route):
        url = route.request.url
        if url.startswith(BASE) or url.startswith(("data:", "blob:")):
            route.continue_()
        else:
            route.abort()

    def new_page(browser, width, user):
        ctx = browser.new_context(viewport={"width": width, "height": 900})
        ctx.route("**/*", local_only)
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

    def notice_text(page):
        return page.evaluate("() => { const n = document.getElementById('notice'); return n && !n.hidden ? n.textContent : ''; }")

    def wait_notice(page, text):
        page.wait_for_function("(t) => { const n = document.getElementById('notice'); return Boolean(n && !n.hidden && n.textContent.includes(t)); }", arg=text, timeout=10000)

    def copies(page):
        return page.evaluate("() => window.__copied")

    def no_overflow(page, width):
        over = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        assert over <= 2, (width, over)

    def asks_with(page, text, focus):
        wait_notice(page, PROMPT)
        button = page.locator("#notice button")
        assert button.count() == 1, button.count()
        assert button.inner_text().strip() == text, button.inner_text()
        classes = (button.get_attribute("class") or "").split()
        assert "secondary" in classes and "primary" not in classes, classes
        assert page.evaluate("() => document.activeElement.id") == focus
        return button

    heights = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width in WIDTHS:
            # 1. A new draft: the guide lists the seller's asks, every one, in order.
            post = POSTS[f"sa-new-{width}"]
            ctx, page, log = new_page(browser, width, f"sa-new-{width}")
            open_post(page, post["id"])
            guide = page.locator("#campaignPostGuide")
            assert guide.is_visible()
            listed = guide.locator("ol.today-cpost-steps li").all_inner_texts()
            assert listed == post["asks"], listed
            assert not re.search(r"(?i)hook:|call to action|the seller", guide.inner_text()), guide.inner_text()
            assert page.input_value("#postHook") == post["hook"]

            # 2. Copy text stops on the opening prompt, copies nothing and offers Copy anyway.
            page.check("#reviewed")
            page.click("#copyOnly")
            button = asks_with(page, "Copy anyway", "postHook")
            assert copies(page) == []
            no_overflow(page, width)
            button.scroll_into_view_if_needed()
            heights[width] = round(button.bounding_box()["height"])
            page.screenshot(path=f"{SHOTS}/copy-anyway-{width}.png")

            # 3. Pressing it copies the post as it is; a second Copy text doesn't ask again.
            button.click()
            page.wait_for_function("() => window.__copied.length === 1", timeout=10000)
            wait_notice(page, "Post copied.")
            assert post["hook"] in copies(page)[0]
            page.check("#reviewed")
            page.click("#copyOnly")
            page.wait_for_function("() => window.__copied.length === 2", timeout=10000)
            wait_notice(page, "Post copied.")
            assert PROMPT not in notice_text(page)
            assert log["patches"] == [], log["patches"]

            # 4. Nothing was saved: after a reload Copy text asks again.
            open_post(page, post["id"])
            page.check("#reviewed")
            page.click("#copyOnly")
            asks_with(page, "Copy anyway", "postHook")
            assert copies(page) == []

            # 5. "I posted this" never asks.
            page.evaluate("() => { document.getElementById('notice').hidden = true; }")
            with page.expect_response(lambda r: r.request.method == "PATCH" and f"/posts/{post['id']}" in r.url, timeout=10000) as posted:
                page.click("#markPosted")
            assert posted.value.status == 200
            sent = posted.value.request.post_data_json
            assert sent["status"] == "posted" and "hook" not in sent, sent
            wait_notice(page, "Log how it did when results come in.")
            assert PROMPT not in notice_text(page)
            assert not log["errors"], log["errors"]
            ctx.close()

            # 6. A draft made before Dec 27: its guide lists the steps, and Get post stops on its
            #    old prompt and offers Get post anyway, which copies the text.
            post = POSTS[f"sa-old-{width}"]
            ctx, page, log = new_page(browser, width, f"sa-old-{width}")
            open_post(page, post["id"])
            listed = page.locator("#campaignPostGuide ol.today-cpost-steps li").all_inner_texts()
            assert listed == post["steps"], listed
            assert page.input_value("#postHook") == post["hook"]
            page.check("#reviewed")
            page.click("#getPost")
            button = asks_with(page, "Get post anyway", "postHook")
            assert copies(page) == []
            button.click()
            page.wait_for_function("() => window.__copied.length === 1", timeout=10000)
            wait_notice(page, "Text ready.")
            assert log["patches"] == [], log["patches"]
            assert not log["errors"], log["errors"]
            ctx.close()
        browser.close()
    print("NOTICE_BUTTON_HEIGHTS", json.dumps(heights))
    print("SELLER_ASKS_OK")
    """
)


def test_create_lists_the_seller_asks_and_copy_anyway_asks_once_per_post(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pw = _find_playwright_python()
    if pw is None:
        pytest.skip("Playwright + Chromium not installed in this environment")
    stores, posts = _stores()
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(monkeypatch, stores, live_calls=live_calls)
    assert base.startswith("http://127.0.0.1:"), base
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run(
            [pw, "-c", SCRIPT, base, str(SHOT_DIR), CID, json.dumps(posts), json.dumps(WIDTHS)],
            capture_output=True,
            text=True,
            check=False,
            timeout=300,
        )
    finally:
        server.should_exit = True
        thread.join(timeout=5)
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout[-4000:]}\nSTDERR:\n{proc.stderr[-6000:]}"
    assert "SELLER_ASKS_OK" in proc.stdout, proc.stdout
    # The notice's action button keeps the notice style ("Add photo" uses it too); shown with -s.
    print(next(line for line in proc.stdout.splitlines() if "NOTICE_BUTTON_HEIGHTS" in line))
    assert live_calls == [], f"Crawls or model calls: {live_calls}"
    for width in WIDTHS:
        stored = stores[f"sa-new-{width}"]["document"]["campaign_posts"][0]
        assert stored["status"] == "posted" and stored["hook"] == posts[f"sa-new-{width}"]["hook"]
        old = stores[f"sa-old-{width}"]["document"]["campaign_posts"][0]
        assert old["status"] == "draft" and "structure_asks" not in old
