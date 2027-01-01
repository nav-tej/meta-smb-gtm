# ruff: noqa: E501  (embedded Playwright script)
"""Dec 29: Analytics labels on post_copied/post_marked_posted/post_skipped + Home Next test row."""

from __future__ import annotations

import subprocess
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _start_campaign_server

REPO_ROOT = Path(__file__).resolve().parents[1]
STATIC = REPO_ROOT / "src" / "api" / "static"


def test_analytics_and_home_experiment_static_contracts() -> None:
    today_js = (STATIC / "today.js").read_text(encoding="utf-8")
    welcome_js = (STATIC / "welcome.js").read_text(encoding="utf-8")
    assert "draftAnalyticsLabels()" in today_js
    assert "trackActivation('post_skipped')" in today_js
    assert "thisWeekExperimentRow" in welcome_js
    assert "this_week_experiment_opened" in welcome_js
    assert "today.js?v=20261231-evidence1" in (STATIC / "today.html").read_text(encoding="utf-8")
    assert "welcome.js?v=20270101-count1" in (STATIC / "index.html").read_text(encoding="utf-8")


def test_campaign_analytics_labels_and_home_next_experiment_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pw = _find_playwright_python()
    if pw is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    secret_hook = "UNIQUE_PRIVATE_HOOK_9876"
    secret_caption = "UNIQUE_PRIVATE_CAPTION_5432"
    campaign_id = "cmp_111111111111"
    post_id = "cpost_222222222222"

    doc_with_exp: dict[str, Any] = {
        "onboarding": {
            "business_name": "North Harbor Advisory",
            "business_type": "services",
            "creator_kind": "services",
            "website_url": "https://northharbor.test",
            "completed_at": "2026-12-20T00:00:00Z",
            "competitors": [{"name": "Ridge Ops", "url": "https://ridgeops.test"}],
        },
        "preferences": {"memory_entries": [], "goal": "leads"},
        "campaigns": [
            {
                "id": campaign_id,
                "status": "active",
                "audience_id": "aud-1",
                "audience_name": "B2B SaaS Founders",
                "channel": "linkedin",
                "goal": "leads",
                "offer_ref": "Pipeline Audit",
                "cell_id": "linkedin.post.leads",
                "request_id": "req_analytics123",
                "created_at": "2026-12-21T00:00:00Z",
                "updated_at": "2026-12-21T00:00:00Z",
                "draft_ids": [post_id],
            }
        ],
        "campaign_posts": [
            {
                "id": post_id,
                "campaign_id": campaign_id,
                "status": "draft",
                "channel": "linkedin",
                "format": "text",
                "cell_id": "linkedin.post.leads",
                "structure_id": "myth-reality",
                "structure_name": "Belief vs reality",
                "playbook_version": "1.0",
                "model_id": "deterministic",
                "angle": "belief_vs_reality",
                "hook_source": "suggestion",
                "caption_source": "suggestion",
                "hook": secret_hook,
                "caption": secret_caption,
                "cta": "Send a message for the checklist.",
                "destination_url": "https://northharbor.test/audit",
                "request_id": "req_cpost12345",
                "created_at": "2026-12-21T00:00:00Z",
                "updated_at": "2026-12-21T00:00:00Z",
            }
        ],
        "growth_memory": {
            "objective": "Book 3 qualified GTM audits per month.",
            "learnings": [],
            "next_experiments": [
                {
                    "angle": "belief_vs_reality",
                    "reason": "Your last teardown brought 2 inquiries from seed founders.",
                    "evidence": [post_id],
                }
            ],
            "history": [],
        },
    }

    doc_no_exp = deepcopy(doc_with_exp)
    doc_no_exp["growth_memory"] = {
        "objective": "",
        "learnings": [],
        "next_experiments": [],
        "history": [],
    }

    stores: dict[str, dict[str, Any]] = {
        "an-u1": {"owner_id": "an-u1", "version": 2, "document": deepcopy(doc_with_exp)},
        "an-u2": {"owner_id": "an-u2", "version": 2, "document": deepcopy(doc_no_exp)},
    }

    base, server, thread = _start_campaign_server(monkeypatch, stores, live_calls=[])

    script = f"""
import json
from playwright.sync_api import sync_playwright

BASE = {base!r}
CMP_ID = {campaign_id!r}
POST_ID = {post_id!r}
SECRET_HOOK = {secret_hook!r}
SECRET_CAPTION = {secret_caption!r}

TRACK = '''
window.__ev = [];
window.museTrack = (name, props) => window.__ev.push([name, props || {{}}]);
Object.defineProperty(navigator, 'clipboard', {{
  value: {{ writeText: async () => {{}} }},
  configurable: true,
}});
'''

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for width in (375, 1440):
            # 1. Home "This week's plan" shows Next test when growth_memory.next_experiments is set
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": "an-u1", "url": BASE}}])
            ctx.add_init_script(TRACK)
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(BASE + "/", wait_until="networkidle")
            page.wait_for_selector("#thisWeekExperimentRow", timeout=15000)
            row_text = page.inner_text("#thisWeekExperimentRow")
            assert "Next test" in row_text, row_text
            assert "Try: Belief vs reality" in row_text, row_text
            assert "2 inquiries from seed founders" in row_text, row_text
            link = page.locator("#thisWeekExperimentRow a")
            assert "/profile#learned" in (link.get_attribute("href") or "")
            assert "primary" not in (link.get_attribute("class") or "")
            # At most one filled primary button in #firstMoveCard
            primary_count = page.locator("#firstMoveCard .first-move-btn.primary").count()
            assert primary_count == 1, primary_count
            ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
            assert ov <= 2, f"Home overflow @{{width}}: {{ov}}"
            assert errors == [], errors
            ctx.close()

            # 2. Home omits Next test row when next_experiments is empty
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": "an-u2", "url": BASE}}])
            page = ctx.new_page()
            page.goto(BASE + "/", wait_until="networkidle")
            page.wait_for_selector("#firstMoveCard:not([hidden])", timeout=15000)
            assert page.locator("#thisWeekExperimentRow").count() == 0
            ctx.close()

            # 3. Create emits angle/hook_source/cell_id/structure_id labels (no words) on copy, skip, and mark posted
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": "an-u1", "url": BASE}}])
            ctx.add_init_script(TRACK + "localStorage.setItem('muse.autoimport.tried.v1:an-u1', 'today,create');")
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{{BASE}}/today?campaign={{CMP_ID}}&post={{POST_ID}}", wait_until="networkidle")
            page.wait_for_function("() => window.museDailySnapshot?.().campaignPostId === " + repr(POST_ID), timeout=15000)
            page.check("#reviewed")
            page.click("#copyOnly")
            page.wait_for_function("() => window.__ev.some(([n]) => n === 'post_copied')", timeout=5000)
            page.click("#skipCampaignPost")
            page.wait_for_function("() => window.__ev.some(([n]) => n === 'post_skipped')", timeout=10000)
            page.click("#bringBackCampaignPost")
            page.wait_for_selector("#markPosted:not([hidden])", timeout=10000)
            if width == 1440:
                page.click("#markPosted")
                page.wait_for_function("() => window.__ev.some(([n]) => n === 'post_marked_posted')", timeout=10000)

            events = page.evaluate("() => window.__ev")
            blob = json.dumps(events)
            assert SECRET_HOOK not in blob and SECRET_CAPTION not in blob, blob
            expected_names = ["post_copied", "post_skipped"] + (["post_marked_posted"] if width == 1440 else [])
            for name in expected_names:
                matches = [props for ev, props in events if ev == name]
                assert matches, (name, events)
                props = matches[-1]
                assert props["angle"] == "belief_vs_reality", props
                assert props["hook_source"] == "suggestion", props
                assert props["cell_id"] == "linkedin.post.leads", props
                assert props["structure_id"] == "myth-reality", props
            assert errors == [], errors
            ctx.close()
    finally:
        browser.close()
print("ANALYTICS_AND_HOME_EXP_OK")
"""
    try:
        proc = subprocess.run(
            [pw, "-c", script], capture_output=True, text=True, check=False, timeout=180
        )
        assert proc.returncode == 0, (
            f"STDOUT:\n{proc.stdout[-3000:]}\nSTDERR:\n{proc.stderr[-3000:]}"
        )
        assert "ANALYTICS_AND_HOME_EXP_OK" in proc.stdout
    finally:
        server.should_exit = True
        thread.join(timeout=3)


def test_only_reviewed_playbook_labels_reach_draft_analytics():
    import json
    import re

    from src.models.post_angles import ANGLES
    from src.services.playbooks import load_cells

    cells = load_cells()
    source = (STATIC / "today.js").read_text()
    categories = source.split("const DRAFT_LABELS = {", 1)[1].split("};", 1)[0]
    for key, allowed in {
        "cell_id": set(cells),
        "structure_id": {s.id for cell in cells.values() for s in cell.structures},
        "angle": ANGLES,
        "hook_source": {"ask", "fact", "none", "own_words", "suggestion"},
    }.items():
        match = re.search(rf"{key}: new Set\((\[.*?\])\)", categories)
        assert match and set(json.loads(match.group(1))) == allowed
