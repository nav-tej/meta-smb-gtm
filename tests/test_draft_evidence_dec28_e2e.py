# ruff: noqa: E501  (embedded Playwright script)
"""Dec 28 Antigravity item 2 E2E: per-line evidence, angle_reason, one-tap skip reasons,
and honest labels across Create (/today), Campaign cards (/profile#campaigns), and Market
(/profile#competitors).

Verified against a real local 127.0.0.1 FastAPI server with synthetic data only, zero
external traffic, zero paid calls, at 375 and 1440 px.
"""

from __future__ import annotations

import json
import subprocess
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _start_campaign_server

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "campaigns"


def _load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES_DIR / f"{name}.json").read_text(encoding="utf-8"))


def test_draft_evidence_dec28_static_contracts() -> None:
    """Bumped pins, safe DOM-only rendering, skip reason mount, no em dashes or outline:none."""
    today_html = (REPO_ROOT / "src/api/static/today.html").read_text(encoding="utf-8")
    profile_html = (REPO_ROOT / "src/api/static/profile.html").read_text(encoding="utf-8")
    today_js = (REPO_ROOT / "src/api/static/today.js").read_text(encoding="utf-8")
    today_css = (REPO_ROOT / "src/api/static/today.css").read_text(encoding="utf-8")
    cw_js = (REPO_ROOT / "src/api/static/campaign-workspace.js").read_text(encoding="utf-8")
    cw_css = (REPO_ROOT / "src/api/static/campaign-workspace.css").read_text(encoding="utf-8")

    assert "today.css?v=20261228-ev1" in today_html
    assert "today.js?v=20261231-evidence1" in today_html
    assert 'id="skipReasonBar"' in today_html
    assert "campaign-workspace.css?v=20261228-ev1" in profile_html
    assert "campaign-workspace.js?v=20261229-evidence2" in profile_html

    for src in (today_js, cw_js):
        assert "innerHTML" not in src
        assert "outerHTML" not in src
        assert "insertAdjacentHTML" not in src
        assert "\u2014" not in src
    for css in (today_css, cw_css):
        assert "outline: none" not in css


def test_draft_evidence_angle_reason_skip_reasons_and_honest_labels_375_and_1440(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Full end-to-end check at 375 and 1440 px across Create, Campaign cards, and Market."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    doc = _load_fixture("services")
    research = doc["preferences"]["profile_meta"]["research"]
    research["offer"]["title"] = "Fractional RevOps Sprint"
    research["offer"]["reading"] = "Part-time revenue systems leader for software teams"
    research["first_posts"] = []
    doc["preferences"].pop("access", None)
    research["presets"] = {
        "main_channel": {
            "value": "linkedin",
            "reason": "Founders gather on LinkedIn",
            "guessed": True,
            "source_url": None,
        }
    }
    doc["campaigns"][0]["offer_ref"] = "Fractional RevOps Sprint"
    cid = doc["campaigns"][0]["id"]  # cmp_b1c2d3e4f5a6

    xss_text = '<img src=x onerror="window.__evXss=1"><b>note</b>'
    honest_post = {
        "id": "cpost_111122223333",
        "campaign_id": cid,
        "request_id": "req-honest-001",
        "audience_id": "aud-seed-founders",
        "offer_ref": "Fractional RevOps Sprint",
        "channel": "linkedin",
        "goal": "leads",
        "format": "text",
        "source": "playbook",
        "cell_match": "exact",
        "cell_id": "linkedin.post.leads",
        "cell_version": 2,
        "structure_id": "problem-change-lesson",
        "structure_name": "Problem, change, lesson",
        "structure_steps": [
            "hook: the client's problem",
            "what changed",
            "one lesson others can use",
            "call to action",
        ],
        "structure_asks": [
            "Name the problem your buyers run into",
            "Share what changed for one client",
            "Give one lesson they can use today",
            "Invite them to reach out",
        ],
        "revisit": True,
        "hook": "Your pipeline breaks right between marketing and sales.",
        "caption": "We rebuild CRM stages so every forecast matches.\n\n[Give one lesson they can use today]",
        "cta": "If this sounds like your team, send me a note.",
        "hook_source": "suggestion",
        "caption_source": "own_words",
        "line_sources": ["suggestion", "own_words", "ask"],
        "angle_reason": "Your last post on this angle brought in 2 inquiries.",
        "evidence": [
            {
                "kind": "fact",
                "text": "We rebuild CRM stages so every forecast matches.",
                "source_url": "https://harborlane.test/services",
            },
            {
                "kind": "buyer_search",
                "text": "fractional revops consultant",
            },
            {
                "kind": "competitor",
                "text": "Pipeline Partners",
                "source_url": "https://pipelinepartners.test/playbook",
            },
            {
                "kind": "audience",
                "text": "Founders want a forecast they trust before hiring.",
                "source_url": "https://harborlane.test/services",
            },
            {
                "kind": "fact",
                "text": xss_text,
                "source_url": "javascript:alert(1)",
            },
        ],
        "destination_url": "https://harborlane.test/services",
        "destination_source": "offer",
        "photo_url": None,
        "photo_source": "none",
        "status": "draft",
        "created_at": "2026-12-28T10:00:00+00:00",
        "posted_at": None,
    }
    fact_pasted_post = {
        "id": "cpost_444455556666",
        "campaign_id": cid,
        "request_id": "req-fact-002",
        "audience_id": "aud-seed-founders",
        "offer_ref": "Fractional RevOps Sprint",
        "channel": "linkedin",
        "goal": "leads",
        "format": "text",
        "source": "playbook",
        "cell_match": "exact",
        "cell_id": "linkedin.post.leads",
        "cell_version": 1,
        "structure_id": "myth-reality",
        "structure_name": "Common belief, what actually works",
        "structure_steps": ["hook", "reality", "step", "cta"],
        "revisit": False,
        "hook": "Post on how to fix pipeline stages.",
        "caption": "They want cleaner reports.",
        "cta": "Send me a note.",
        "hook_source": "fact",
        "caption_source": "fact",
        "destination_url": "https://harborlane.test/services",
        "destination_source": "offer",
        "photo_url": None,
        "photo_source": "none",
        "status": "draft",
        "created_at": "2026-12-20T10:00:00+00:00",
        "posted_at": None,
    }
    no_cell_post = {
        "id": "cpost_777788889999",
        "campaign_id": cid,
        "request_id": "req-none-003",
        "audience_id": "aud-seed-founders",
        "offer_ref": "Fractional RevOps Sprint",
        "channel": "linkedin",
        "goal": "leads",
        "format": "text",
        "source": "playbook",
        "cell_match": "none",
        "cell_id": None,
        "structure_id": None,
        "structure_name": "Should Never Show",
        "structure_steps": [],
        "revisit": False,
        "hook": "Own line without a playbook.",
        "caption": "Detail line.",
        "cta": "",
        "hook_source": "own_words",
        "caption_source": "own_words",
        "line_sources": ["own_words", "own_words"],
        "destination_url": "https://harborlane.test/services",
        "destination_source": "offer",
        "photo_url": None,
        "photo_source": "none",
        "status": "skipped",
        "skip_reason": "not_true",
        "skipped_at": "2026-12-28T11:00:00+00:00",
        "created_at": "2026-12-28T10:30:00+00:00",
        "posted_at": None,
    }
    doc["campaign_posts"] = [honest_post, fact_pasted_post, no_cell_post]

    stores = {
        "u-ev-375": {"document": deepcopy(doc), "version": 5, "owner_id": "u-ev-375"},
        "u-ev-1440": {"document": deepcopy(doc), "version": 5, "owner_id": "u-ev-1440"},
    }
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=True
    )

    script = f"""
import json
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

BASE = {base!r}
CID = {cid!r}
HONEST_ID = {honest_post["id"]!r}
FACT_ID = {fact_pasted_post["id"]!r}
NONE_ID = {no_cell_post["id"]!r}
XSS_TEXT = {xss_text!r}

def check_no_overflow(page, label, width):
    ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    assert ov <= 2, f"Horizontal overflow on {{label}}@{{width}}: {{ov}}px"

def check_min_target_44(locator, label, width):
    box = locator.bounding_box()
    assert box is not None, f"Missing box for {{label}}@{{width}}"
    assert box["height"] >= 44, f"{{label}}@{{width}} height {{box['height']}} < 44px"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for width in (375, 1440):
            uid = f"u-ev-{{width}}"
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
            ctx.add_init_script(
                "try {{ localStorage.setItem('muse.autoimport.tried.v1:" + uid + "', 'today,create'); }} catch (_) {{}}"
            )
            page = ctx.new_page()
            errors, outside, patch_bodies = [], [], []
            page.on("pageerror", lambda e: errors.append(str(e)))
            def on_req(req):
                host = urlsplit(req.url).hostname or ""
                if req.url.startswith("http") and host != "127.0.0.1":
                    outside.append(req.url)
            page.on("request", on_req)
            page.route(lambda u: u.startswith("http") and not u.startswith(BASE), lambda r: r.abort())

            # Simulate real-drafts server persistence of skip_reason on PATCH when running on base branch
            saved_reasons = {{NONE_ID: "not_true"}}
            def handle_campaigns(route):
                req = route.request
                if req.method == "PATCH" and "/posts/" in req.url:
                    body = req.post_data_json or {{}}
                    patch_bodies.append(body)
                    pid = req.url.rsplit("/posts/", 1)[1].split("?")[0]
                    if "skip_reason" in body:
                        saved_reasons[pid] = body["skip_reason"]
                    if body.get("status") == "draft":
                        saved_reasons.pop(pid, None)
                    resp = route.fetch()
                    data = resp.json()
                    if isinstance(data.get("post"), dict) and pid in saved_reasons and data["post"].get("status") == "skipped":
                        data["post"]["skip_reason"] = saved_reasons[pid]
                    route.fulfill(response=resp, body=json.dumps(data))
                    return
                if req.method == "GET" and urlsplit(req.url).path == "/api/v1/campaigns":
                    resp = route.fetch()
                    data = resp.json()
                    for v in data.get("campaigns", []):
                        for post in v.get("posts", []):
                            pid = post.get("id")
                            if pid in saved_reasons and post.get("status") == "skipped":
                                post["skip_reason"] = saved_reasons[pid]
                    route.fulfill(response=resp, body=json.dumps(data))
                    return
                route.continue_()
            page.route("**/api/v1/campaigns**", handle_campaigns)

            # 1. CREATE: honest real-drafts post -> evidence, angle_reason, line sources, follows label
            page.goto(f"{{BASE}}/today?from=campaign&campaign={{CID}}&post={{HONEST_ID}}", wait_until="networkidle", timeout=20000)
            guide = page.locator("#campaignPostGuide")
            ev = page.locator("#campaignPostEvidence")
            guide.wait_for(state="visible", timeout=15000)
            ev.wait_for(state="visible", timeout=15000)

            assert guide.locator("[data-cpost-angle-reason='true']").inner_text().strip() == (
                "Why this angle: Your last post on this angle brought in 2 inquiries."
            )
            struct_el = guide.locator("[data-cpost-structure-label='follows']")
            assert struct_el.count() == 1 and struct_el.inner_text().strip() == "Structure: Problem, change, lesson"
            assert guide.locator(".today-cpost-origin + [data-cpost-suggested='true']").count() == 1

            src_chips = ev.locator("[data-draft-line-sources] .today-cpost-source-chip").all_inner_texts()
            assert src_chips == ["Opening: Suggested", "Line 2: Your words", "Line 3: Your turn"], src_chips

            ev_items = ev.locator("[data-draft-evidence-list] .today-cpost-evidence-item")
            assert ev_items.count() == 5
            ev_text = ev.locator("[data-draft-evidence-list]").inner_text()
            assert "From your page" in ev_text
            assert "Buyer search" in ev_text
            assert "Similar business" in ev_text
            assert "Our reading" in ev_text
            assert "harborlane.test/services" in ev_text
            assert "pipelinepartners.test/playbook" in ev_text
            # XSS stays text; javascript: URL never becomes a link
            assert page.evaluate("() => window.__evXss") is None
            assert ev.locator("img, b, script").count() == 0
            assert ev.locator('a[href^="javascript:"]').count() == 0
            assert XSS_TEXT in ev.locator("[data-draft-evidence-list]").text_content()
            assert page.locator("#skipReasonBar").is_hidden()
            check_no_overflow(page, "create honest", width)

            # 2. CREATE: one-tap skip reasons (skip -> bar appears -> tap chip -> PATCH skip_reason -> bring back hides)
            page.click("#skipCampaignPost")
            skip_bar = page.locator("#skipReasonBar")
            skip_bar.wait_for(state="visible", timeout=10000)
            chips = skip_bar.locator("button[data-skip-reason]")
            assert chips.count() == 5
            for i in range(5):
                check_min_target_44(chips.nth(i), f"create skip chip {{i}}", width)
                assert chips.nth(i).get_attribute("aria-pressed") == "false"

            patch_bodies.clear()
            skip_bar.locator("button[data-skip-reason='not_my_voice']").click()
            skip_bar.locator("[data-skip-reason-status='not_my_voice']").wait_for(state="visible", timeout=10000)
            assert any(b.get("skip_reason") == "not_my_voice" for b in patch_bodies), patch_bodies
            assert skip_bar.locator("button[data-skip-reason='not_my_voice']").get_attribute("aria-pressed") == "true"
            assert "different angle next time" in skip_bar.locator("[data-skip-reason-status]").inner_text()

            patch_bodies.clear()
            skip_bar.locator("button[data-skip-reason='no_time']").click()
            skip_bar.locator("[data-skip-reason-status='no_time']").wait_for(state="visible", timeout=10000)
            assert any(b.get("skip_reason") == "no_time" for b in patch_bodies), patch_bodies
            assert skip_bar.locator("button[data-skip-reason='no_time']").get_attribute("aria-pressed") == "true"
            assert skip_bar.locator("button[data-skip-reason='not_my_voice']").get_attribute("aria-pressed") == "false"
            check_no_overflow(page, "create skipped", width)

            page.click("#bringBackCampaignPost")
            page.wait_for_function("() => document.getElementById('skipReasonBar')?.hidden === true", timeout=10000)

            # 3. CREATE: fact-pasted post -> honest guide-only label, never "Structure:"
            page.goto(f"{{BASE}}/today?from=campaign&campaign={{CID}}&post={{FACT_ID}}", wait_until="networkidle", timeout=20000)
            guide.wait_for(state="visible", timeout=15000)
            assert guide.locator("[data-cpost-structure-label='follows']").count() == 0
            guide_only = guide.locator("[data-cpost-structure-label='guide-only']")
            assert guide_only.count() == 1
            assert "don't follow every step yet" in guide_only.inner_text()
            assert "Structure:" not in guide.inner_text()

            # 4. CREATE: cell_match === "none" -> no structure label at all, skipped post shows saved skip reason
            page.goto(f"{{BASE}}/today?from=campaign&campaign={{CID}}&post={{NONE_ID}}", wait_until="networkidle", timeout=20000)
            guide.wait_for(state="visible", timeout=15000)
            assert guide.locator("[data-cpost-structure-label]").count() == 0
            assert "Should Never Show" not in guide.inner_text()
            assert skip_bar.is_visible()
            assert skip_bar.locator("button[data-skip-reason='not_true']").get_attribute("aria-pressed") == "true"

            # 5. PROFILE: Market honest "Our reading" labels + Campaign cards evidence, angle_reason, honest labels, skip chips
            page.goto(f"{{BASE}}/profile#competitors", wait_until="networkidle", timeout=20000)
            offer_card = page.locator("#cwMarketOfferCard")
            offer_card.wait_for(state="visible", timeout=15000)
            assert offer_card.locator(".cw-panel-title").inner_text().strip() == "Fractional RevOps Sprint"
            assert "Our reading" in offer_card.locator(".cw-panel-label").inner_text()
            assert "Observed on" not in offer_card.inner_text()
            reading_el = offer_card.locator("[data-offer-reading]")
            assert reading_el.count() == 1
            assert reading_el.inner_text().strip() == "Our reading: Part-time revenue systems leader for software teams"

            opp_card = page.locator(".cw-opp-card").first
            guess_pill = opp_card.locator("[data-channel-guess='true']")
            assert guess_pill.count() == 1 and guess_pill.inner_text().strip() == "Our reading"
            check_no_overflow(page, "profile market", width)

            card = page.locator(f'.cw-campaign-card[data-campaign-id="{{CID}}"]')
            card.wait_for(state="visible", timeout=15000)

            honest_row = card.locator(f'li[data-campaign-post-id="{{HONEST_ID}}"]')
            assert "Problem, change, lesson" in honest_row.locator(".cw-meta-line").inner_text()
            assert honest_row.locator("[data-campaign-post-angle-reason]").inner_text().strip() == (
                "Why this angle: Your last post on this angle brought in 2 inquiries."
            )
            card_ev_wrap = honest_row.locator("[data-campaign-post-evidence]")
            assert card_ev_wrap.is_visible()
            assert card_ev_wrap.locator(".cw-post-evidence-item").count() == 5
            assert card_ev_wrap.locator(".cw-post-evidence-more").count() == 1
            assert page.evaluate("() => window.__evXss") is None
            assert card_ev_wrap.locator("img, b, script").count() == 0
            assert card_ev_wrap.locator('a[href^="javascript:"]').count() == 0

            fact_row = card.locator(f'li[data-campaign-post-id="{{FACT_ID}}"]')
            assert "Common belief, what actually works" not in fact_row.locator(".cw-meta-line").inner_text()

            skipped_row = card.locator(f'li[data-campaign-post-id="{{NONE_ID}}"]')
            assert skipped_row.locator('[data-campaign-post-status-pill="skipped"]').inner_text().strip() == "Skipped"
            assert "Should Never Show" not in skipped_row.locator(".cw-meta-line").inner_text()
            assert skipped_row.locator("[data-campaign-post-skip-reason='not_true']").inner_text().strip() == "Skip reason: Not true for me"
            card_chips = skipped_row.locator("[data-campaign-post-skip-chips] button[data-skip-reason-chip]")
            assert card_chips.count() == 5
            for i in range(5):
                check_min_target_44(card_chips.nth(i), f"card skip chip {{i}}", width)
            assert skipped_row.locator("button[data-skip-reason-chip='not_true']").get_attribute("aria-pressed") == "true"

            patch_bodies.clear()
            skipped_row.locator("button[data-skip-reason-chip='wrong_audience']").click()
            skipped_row.locator("[data-campaign-post-skip-reason='wrong_audience']").wait_for(state="visible", timeout=10000)
            assert any(b.get("skip_reason") == "wrong_audience" for b in patch_bodies), patch_bodies
            assert skipped_row.locator("button[data-skip-reason-chip='wrong_audience']").get_attribute("aria-pressed") == "true"
            check_no_overflow(page, "profile campaigns", width)

            assert errors == [], f"Errors@{{width}}: {{errors}}"
            assert outside == [], f"Outside calls@{{width}}: {{outside}}"
            ctx.close()
    finally:
        browser.close()
print("DEC28_EVIDENCE_UI_OK")
"""

    try:
        proc = subprocess.run(
            [pw_python, "-c", script],
            capture_output=True,
            text=True,
            check=False,
            timeout=240,
        )
        assert proc.returncode == 0, (
            f"STDOUT:\n{proc.stdout[-4000:]}\nSTDERR:\n{proc.stderr[-4000:]}"
        )
        assert "DEC28_EVIDENCE_UI_OK" in proc.stdout
        assert live_calls == []
    finally:
        server.should_exit = True
        thread.join(timeout=3)
