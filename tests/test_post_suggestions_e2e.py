# ruff: noqa: E501  (embedded Playwright script)
"""Create says when we suggested a draft's words (Dec 27, post suggestions).

A real local 127.0.0.1 server holds one services workspace with a prompt draft, a draft
using setup's suggestions and a saved legacy draft. At 375 and 1440 px Create shows one
plain note only on the suggested draft, with no em dash, no "Muse" and no sideways scroll.
No network beyond 127.0.0.1, no model call.
"""

from __future__ import annotations

import json
import os
import subprocess
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from src.services import campaigns
from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _start_campaign_server

REPO_ROOT = Path(__file__).resolve().parents[1]
CAMPAIGN = "cmp_b1c2d3e4f5a6"
NOTE = (
    "We suggested some of these words for GTM audit, from your profile and how similar "
    "businesses describe their work. Make sure they're true for you before you post."
)
SUGGESTED = {
    1: "What I see instead is a pipeline nobody has defined yet.",
    2: "Define each pipeline stage in one sentence before your next hire.",
}


def _workspace() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    doc = json.loads((REPO_ROOT / "tests/fixtures/campaigns/services.json").read_text())
    doc["post_suggestions"] = [
        {
            "id": f"sug_00000000000{step}",
            "run_tag": "abc123",
            "audience_id": "aud-seed-founders",
            "offer_ref": "GTM audit",
            "channel": "linkedin",
            "cell_id": "linkedin.post.leads",
            "structure_id": "myth-reality",
            "step": step,
            "text": text,
            "inspired_by": [],
            "written_at": "2026-12-27T00:00:00+00:00",
            "model_id": "muse-spark-1.3",
        }
        for step, text in SUGGESTED.items()
    ]
    doc, prompt, _ = campaigns.create_post(doc, CAMPAIGN, "request000")
    doc, suggested, _ = campaigns.create_post(doc, CAMPAIGN, "request001")
    assert (prompt["hook_source"], prompt["caption_source"]) == ("ask", "ask")
    assert prompt["hook"] == f"[{prompt['structure_asks'][0]}]"
    assert suggested["caption_source"] == "suggestion"
    assert suggested["caption"] == SUGGESTED[1] + "\n\n" + SUGGESTED[2]
    # Older saved posts keep their original text and attribution on read.
    legacy = deepcopy(prompt)
    legacy.update(
        id="cpost_0123456789ab",
        request_id="request002",
        hook="A post on the first GTM hire",
        caption="They are deciding who to hire first",
        hook_source="fact",
        caption_source="fact",
    )
    for field in ("generated", "line_sources", "own_word_ids", "evidence", "angle_reason"):
        legacy.pop(field, None)
    doc["campaign_posts"].append(legacy)
    return doc, prompt, suggested, legacy


def test_create_notes_suggested_words_and_not_fact_built_ones_375_and_1440(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    doc, prompt, suggested, legacy = _workspace()
    stores = {"u-svc": {"document": deepcopy(doc), "version": 3, "owner_id": "u-svc"}}
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=True
    )
    assert base.startswith("http://127.0.0.1:")

    script = f"""
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

BASE = {base!r}
CAMPAIGN = {CAMPAIGN!r}
NOTE = {NOTE!r}
OTHER_POSTS = {[(p["id"], p["hook"], p["caption"]) for p in (prompt, legacy)]!r}
SUGGESTED_POST = {suggested["id"]!r}
SUGGESTED_CAPTION = {suggested["caption"]!r}

def open_post(browser, width, post_id):
    ctx = browser.new_context(viewport={{"width": width, "height": 900}})
    ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-svc", "url": BASE}}])
    ctx.add_init_script(
        "try {{ localStorage.setItem('muse.autoimport.tried.v1:u-svc', 'today,create'); }} catch (_) {{}}"
    )
    page = ctx.new_page()
    errors, outside = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    def on_request(req):
        host = urlsplit(req.url).hostname or ""
        if req.url.startswith("http") and host != "127.0.0.1":
            outside.append(req.url)
    page.on("request", on_request)
    page.route(lambda url: not url.startswith(BASE) and url.startswith("http"), lambda route: route.abort())
    page.goto(f"{{BASE}}/today?from=campaign&campaign={{CAMPAIGN}}&post={{post_id}}", wait_until="networkidle", timeout=20000)
    guide = page.locator("#campaignPostGuide")
    guide.wait_for(state="visible", timeout=15000)
    return ctx, page, guide, errors, outside

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for width in (375, 1440):
            ctx, page, guide, errors, outside = open_post(browser, width, SUGGESTED_POST)
            note = guide.locator("[data-cpost-suggested]")
            assert note.count() == 1, f"No suggestion note@{{width}}: {{guide.inner_text()!r}}"
            assert note.is_visible()
            assert note.inner_text().strip() == NOTE, note.inner_text()
            # The note follows the origin line, as its own paragraph, and leaves the list of
            # the structure's asks as it was.
            assert guide.locator(".today-cpost-origin").count() == 1
            assert guide.evaluate(
                "(g) => g.querySelector('.today-cpost-origin').nextElementSibling"
                " === g.querySelector('[data-cpost-suggested]')"
            )
            assert guide.locator("ol.today-cpost-steps li").count() == 4
            caption = page.locator("#postCaption").input_value()
            assert caption == SUGGESTED_CAPTION, caption
            text = guide.inner_text()
            assert "\\u2014" not in text and "Muse" not in text, text
            overflow = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
            assert overflow <= 2, f"Sideways scroll {{overflow}}px@{{width}}"
            assert errors == [] and outside == [], (errors, outside)
            ctx.close()

            for other_id, hook, caption in OTHER_POSTS:
                ctx, page, guide, errors, outside = open_post(browser, width, other_id)
                assert page.input_value("#postHook") == hook
                assert page.input_value("#postCaption") == caption
                assert guide.locator("[data-cpost-suggested]").count() == 0, guide.inner_text()
                assert "We suggested" not in page.locator("body").inner_text()
                assert guide.locator(".today-cpost-origin").count() == 1
                assert errors == [] and outside == [], (errors, outside)
                ctx.close()
    finally:
        browser.close()
print("ok")
"""
    try:
        proc = subprocess.run(
            [pw_python, "-c", script],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=180,
            env={**os.environ, "NO_PROXY": "127.0.0.1,localhost"},
        )
    finally:
        server.should_exit = True
        thread.join(timeout=5)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.strip().endswith("ok")
    assert live_calls == []
    # Opening the drafts saved nothing: the words and their sources are as made.
    saved = {p["id"]: p for p in stores["u-svc"]["document"]["campaign_posts"]}
    for post in (prompt, suggested, legacy):
        assert saved[post["id"]] == post
    assert saved[suggested["id"]]["suggestion_ids"] == ["sug_000000000001", "sug_000000000002"]
