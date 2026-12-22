# ruff: noqa: E501  (embedded Playwright scripts)
"""Round 8 Part 2 E2E: Phone sharing on Create (/today).

Tests against a real local 127.0.0.1 FastAPI server with zero external network traffic:
1. At 375 px with navigator.share & navigator.canShare stubbed by an init script:
   - image post shares exactly 1 File of type image/png with text;
   - clipboard.writeText is written strictly BEFORE navigator.share is called;
   - notice says "Caption copied. If the app doesn't show it, paste it in.";
   - post_shared event carries {platform, format, outcome, caption_copied};
   - cancel path (AbortError) shows no error and records outcome="cancelled";
   - failure path shows a plain error and records outcome="failed";
   - text-only format calls navigator.share({text}) without files;
   - posted state on screen and on server is NEVER changed by sharing.
2. At 375 px when canShare returns false: no Share button is shown.
3. At 1440 px without file sharing (native desktop & canShare=false): no Share button is shown.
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
CAMPAIGN_FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "campaigns"


def _load_fixture(name: str) -> dict[str, Any]:
    return json.loads((CAMPAIGN_FIXTURES_DIR / f"{name}.json").read_text(encoding="utf-8"))


def test_mobile_share_flow_events_and_desktop_guard_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify phone Web Share API flow at 375 px and absence on 1440 px desktop."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    art_doc = _load_fixture("art")
    # Mark all 3 setup posts posted & logged, and add one saved draft campaign post with a local sample photo.
    for p in art_doc["preferences"]["profile_meta"]["research"]["first_posts"]:
        p["posted"] = True
        p["posted_at"] = "2026-12-03T15:00:00+00:00"
    art_doc["outcomes"] = [
        {
            "id": f"out-share-{i}",
            "title": "Speckled stoneware mug",
            "date": "2026-12-04",
            "channel": "pinterest",
            "minutes": 15,
            "reach": 100,
            "clicks": 5,
            "orders": 1,
            "revenue": 48.0,
            "notes": None,
            "post_id": f"art-post-{i}",
            "campaign_id": "cmp_a1b2c3d4e5f6",
            "created_at": "2026-12-04T18:00:00+00:00",
        }
        for i in (1, 2, 3)
    ]
    art_doc["campaign_posts"] = [
        {
            "id": "cpost_112233445566",
            "campaign_id": "cmp_a1b2c3d4e5f6",
            "request_id": "next-cmp_a1b2c3d4e5f6-0",
            "audience_id": "aud-gift-buyers",
            "offer_ref": "Speckled stoneware mug",
            "channel": "pinterest",
            "format": "pin",
            "source": "playbook",
            "cell_match": "exact",
            "cell_id": "pinterest.pin.sales",
            "cell_version": 1,
            "structure_id": "what-style-use",
            "structure_name": "What, style, use",
            "structure_steps": ["Title", "Description", "CTA"],
            "revisit": False,
            "hook": "A pin of the mug in morning light",
            "caption": "Hand-thrown stoneware mugs made in small batches.",
            "cta": "Shop the Speckled stoneware mug",
            "destination_url": "https://saffronclay.test/shop",
            "destination_source": "audience",
            "photo_url": "/samples/ek_onkar_original.jpg",
            "photo_source": "previous_post",
            "status": "draft",
            "created_at": "2026-12-22T10:00:00+00:00",
            "posted_at": None,
        }
    ]

    stores = {
        "u-share": {"document": deepcopy(art_doc), "version": 6, "owner_id": "u-share"},
    }
    live_calls: list[str] = []
    base_url, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=False
    )

    script = f"""
import json
from playwright.sync_api import sync_playwright

BASE = {base_url!r}

PHONE_SHARE_INIT = '''
window.__events = [];
window.__shareLog = [];
window.__shareMode = 'ok';
window.museTrack = (name, props) => {{
    window.__events.push({{ name, props }});
}};
Object.defineProperty(navigator, 'clipboard', {{
    configurable: true,
    value: {{
        writeText: async (text) => {{
            window.__shareLog.push({{ op: 'clipboard', text }});
        }},
    }},
}});
Object.defineProperty(navigator, 'canShare', {{
    configurable: true,
    value: (data) => {{
        if (!data) return false;
        if (Array.isArray(data.files)) {{
            return data.files.length === 1 && (
                data.files[0].type === 'image/png' ||
                data.files[0].type === 'video/mp4' ||
                data.files[0].type === 'video/webm'
            );
        }}
        return typeof data.text === 'string';
    }},
}});
Object.defineProperty(navigator, 'share', {{
    configurable: true,
    value: async (data) => {{
        const files = Array.isArray(data?.files)
            ? data.files.map((f) => ({{ name: f.name, type: f.type, size: f.size }}))
            : null;
        window.__shareLog.push({{ op: 'share', text: data?.text || '', files }});
        if (window.__shareMode === 'cancel') {{
            throw new DOMException('Share cancelled by user', 'AbortError');
        }}
        if (window.__shareMode === 'fail') {{
            throw new Error('Share sheet unavailable');
        }}
    }},
}});
'''

NO_FILE_SHARE_INIT = '''
Object.defineProperty(navigator, 'canShare', {{
    configurable: true,
    value: () => false,
}});
Object.defineProperty(navigator, 'share', {{
    configurable: true,
    value: async () => {{}},
}});
'''


def block_external(route):
    url = route.request.url
    if url.startswith(BASE) or url.startswith("data:") or url.startswith("blob:"):
        route.continue_()
    else:
        route.abort()


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        # --- 1. 375 px phone with Web Share API file sharing ---
        ctx = browser.new_context(viewport={{"width": 375, "height": 900}})
        ctx.route("**/*", block_external)
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-share", "url": BASE}}])
        ctx.add_init_script(PHONE_SHARE_INIT)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        page.goto(
            BASE + "/today?from=campaign&campaign=cmp_a1b2c3d4e5f6&post=cpost_112233445566",
            wait_until="networkidle",
            timeout=20000,
        )
        page.wait_for_function(
            "() => window.museDailySnapshot?.().campaignPostId === 'cpost_112233445566'",
            timeout=15000,
        )

        # Share button is visible and causes zero horizontal overflow at 375 px
        share_btn = page.locator("#sharePost")
        assert share_btn.is_visible(), "Expected #sharePost to be visible when canShare({{files}}) is true"
        assert share_btn.inner_text().strip() == "Share"
        ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        assert ov <= 2, f"Horizontal overflow on 375 px with Share button: {{ov}}px"

        # Edit hook, check reviewed, click Share -> PATCHes words (NOT posted), writes clipboard BEFORE share, shares 1 image/png file
        page.fill("#postHook", "Morning light stoneware mug")
        page.check("#reviewed")
        with page.expect_response(
            lambda r: "/api/v1/campaigns/cmp_a1b2c3d4e5f6/posts/cpost_112233445566" in r.url and r.request.method == "PATCH",
            timeout=10000,
        ) as share_patch:
            share_btn.click()
        assert share_patch.value.status == 200
        patched = share_patch.value.json()["post"]
        assert patched["hook"] == "Morning light stoneware mug"
        assert patched["status"] == "draft", f"Sharing must NEVER mark post posted: {{patched}}"
        assert patched["posted_at"] is None

        page.wait_for_function(
            "() => (window.__events || []).some(e => e.name === 'post_shared' && e.props.outcome === 'shared')",
            timeout=10000,
        )
        log = page.evaluate("() => window.__shareLog")
        assert len(log) == 2, f"Expected [clipboard, share], got: {{log}}"
        assert log[0]["op"] == "clipboard", f"Clipboard must be written FIRST: {{log}}"
        assert log[1]["op"] == "share", f"navigator.share must be called SECOND: {{log}}"
        assert "Morning light stoneware mug" in log[0]["text"], log[0]
        assert log[1]["text"] == log[0]["text"], log
        assert isinstance(log[1]["files"], list) and len(log[1]["files"]) == 1, log[1]
        shared_file = log[1]["files"][0]
        assert shared_file["type"] == "image/png", shared_file
        assert shared_file["name"].endswith(".png"), shared_file
        assert shared_file["size"] > 0, shared_file

        notice_text = page.locator("#notice").inner_text()
        assert "Caption copied. If the app doesn't show it, paste it in." in notice_text, notice_text

        ev_shared = page.evaluate(
            "() => window.__events.find(e => e.name === 'post_shared' && e.props.outcome === 'shared')"
        )
        assert ev_shared["props"]["platform"] == "pinterest", ev_shared
        assert ev_shared["props"]["format"] == "image", ev_shared
        assert ev_shared["props"]["outcome"] == "shared", ev_shared
        assert ev_shared["props"]["caption_copied"] is True, ev_shared

        # Posted state on screen AND server is still NOT posted!
        assert page.locator("#postedStatus").get_attribute("data-post-state") != "posted"
        assert page.evaluate("() => window.museDailySnapshot().campaignPostStatus") == "draft"

        # --- 2. Cancel path (AbortError): no error shown, outcome="cancelled", posted state unchanged ---
        page.evaluate("() => {{ window.__shareMode = 'cancel'; window.__shareLog = []; }}")
        page.check("#reviewed")
        share_btn.click()
        page.wait_for_function(
            "() => (window.__events || []).some(e => e.name === 'post_shared' && e.props.outcome === 'cancelled')",
            timeout=10000,
        )
        assert page.locator("#notice").is_hidden(), f"Cancel must show no error, saw: {{page.locator('#notice').inner_text()}}"
        ev_cancel = page.evaluate(
            "() => window.__events.find(e => e.name === 'post_shared' && e.props.outcome === 'cancelled')"
        )
        assert ev_cancel["props"]["platform"] == "pinterest", ev_cancel
        assert ev_cancel["props"]["format"] == "image", ev_cancel
        assert ev_cancel["props"]["caption_copied"] is True, ev_cancel
        assert page.locator("#postedStatus").get_attribute("data-post-state") != "posted"

        # --- 3. Failure path: plain error shown, outcome="failed", posted state unchanged ---
        page.evaluate("() => {{ window.__shareMode = 'fail'; window.__shareLog = []; }}")
        share_btn.click()
        page.wait_for_function(
            "() => (window.__events || []).some(e => e.name === 'post_shared' && e.props.outcome === 'failed')",
            timeout=10000,
        )
        assert page.locator("#notice").is_visible()
        assert "error" in (page.locator("#notice").get_attribute("class") or "")
        assert page.locator("#postedStatus").get_attribute("data-post-state") != "posted"

        # --- 4. Text-only format: calls navigator.share({{text}}) with NO files ---
        page.evaluate("() => {{ window.__shareMode = 'ok'; window.__shareLog = []; }}")
        page.select_option("#format", "text")
        page.check("#reviewed")
        assert share_btn.is_visible()
        share_btn.click()
        page.wait_for_function(
            "() => (window.__events || []).some(e => e.name === 'post_shared' && e.props.format === 'text' && e.props.outcome === 'shared')",
            timeout=10000,
        )
        text_log = page.evaluate("() => window.__shareLog")
        assert len(text_log) == 2 and text_log[0]["op"] == "clipboard" and text_log[1]["op"] == "share", text_log
        assert text_log[1]["files"] is None, f"Text format must call navigator.share({{text}}) without files: {{text_log[1]}}"
        assert "Morning light stoneware mug" in text_log[1]["text"], text_log[1]
        assert page.locator("#postedStatus").get_attribute("data-post-state") != "posted"
        assert errors == [], errors
        ctx.close()

        # --- 5. 375 px when canShare is false -> Share button is hidden ---
        ctx_no_share = browser.new_context(viewport={{"width": 375, "height": 900}})
        ctx_no_share.route("**/*", block_external)
        ctx_no_share.add_cookies([{{"name": "muse_e2e_user", "value": "u-share", "url": BASE}}])
        ctx_no_share.add_init_script(NO_FILE_SHARE_INIT)
        p_no = ctx_no_share.new_page()
        p_no.goto(
            BASE + "/today?from=campaign&campaign=cmp_a1b2c3d4e5f6&post=cpost_112233445566",
            wait_until="networkidle",
            timeout=20000,
        )
        p_no.wait_for_function(
            "() => window.museDailySnapshot?.().campaignPostId === 'cpost_112233445566'",
            timeout=15000,
        )
        assert p_no.locator("#sharePost").is_hidden(), "Share must NOT show when canShare returns false!"
        p_no.select_option("#format", "text")
        assert p_no.locator("#sharePost").is_hidden(), "Share must NOT show for text when canShare returns false!"
        ctx_no_share.close()

        # --- 6. 1440 px desktop without file sharing -> no Share button ---
        ctx_desk = browser.new_context(viewport={{"width": 1440, "height": 900}})
        ctx_desk.route("**/*", block_external)
        ctx_desk.add_cookies([{{"name": "muse_e2e_user", "value": "u-share", "url": BASE}}])
        p_desk = ctx_desk.new_page()
        p_desk.goto(
            BASE + "/today?from=campaign&campaign=cmp_a1b2c3d4e5f6&post=cpost_112233445566",
            wait_until="networkidle",
            timeout=20000,
        )
        p_desk.wait_for_function(
            "() => window.museDailySnapshot?.().campaignPostId === 'cpost_112233445566'",
            timeout=15000,
        )
        assert p_desk.locator("#sharePost").is_hidden(), "Share must NOT appear at 1440 px without file sharing!"
        assert p_desk.locator("#getPost").is_visible()
        assert p_desk.locator("#copyOnly").is_visible()
        ctx_desk.close()

        print("MOBILE_SHARE_E2E_OK")
    finally:
        browser.close()
"""
    try:
        res = subprocess.run([pw_python, "-c", script], capture_output=True, text=True, timeout=120)
    finally:
        server.should_exit = True
        thread.join(timeout=5)
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert "MOBILE_SHARE_E2E_OK" in res.stdout
    assert live_calls == []
    # Server-side verification: sharing never marked the campaign post posted
    saved_post = stores["u-share"]["document"]["campaign_posts"][0]
    assert saved_post["status"] == "draft" and saved_post["posted_at"] is None
