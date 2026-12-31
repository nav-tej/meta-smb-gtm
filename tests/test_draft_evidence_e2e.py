# ruff: noqa: E501  (embedded Playwright scripts)
"""Round 9 E2E: Draft evidence ("What this is based on") on Create and campaign cards.

Verifies every requirement in docs/launch/antigravity-draft-evidence-ui-dec22.md against a
real local 127.0.0.1 FastAPI server using the synthetic art, services and author fixtures,
with zero external network traffic, zero paid calls, and zero new API endpoints.

Covers:
1. Art, services and author fixtures at 375 px and 1440 px on both /profile#campaigns and
   /today (campaign post view):
   - "Research checked <Mon D>" shown from research_checked_at, and hidden when null;
   - "Last result: <title> on <Channel>, <Mon D>: ..." shows only non-null metrics with
     correct singular/plural ("1 order", "0 clicks") and unrounded revenue ("$48.75 revenue");
   - a null metric is NEVER rendered as 0;
   - all-null metrics say "Last result: <title>..., numbers not reported";
   - long titles stay on a single line with an ellipsis and zero horizontal overflow;
   - no last_result shows "No result logged yet" plus log_href when present (and omits the
     link when log_href is null);
   - >= 44 px touch targets on interactive links and zero horizontal overflow;
   - zero extra /api/v1/campaigns calls (at most 1 per page load).
2. XSS and edge-case guards:
   - a title containing HTML/JS markup renders strictly as text (zero HTML tags injected,
     zero script execution) on both Create and campaign cards;
   - explicit 0 values stay visible while nulls are omitted;
   - unsafe log_href values (e.g. javascript:) are rejected and never rendered as links.
"""

from __future__ import annotations

import json
import os
import subprocess
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_campaign_workspace_e2e import _start_campaign_server

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "campaigns"
SHOTS_DIR = REPO_ROOT / "docs" / "launch" / "screenshots" / "draft-evidence-ui-dec22"


def _load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES_DIR / f"{name}.json").read_text(encoding="utf-8"))


def _make_campaign_post(
    post_id: str,
    campaign_id: str,
    audience_id: str,
    offer_ref: str,
    channel: str,
    hook: str,
    *,
    photo_url: str | None = None,
) -> dict[str, Any]:
    return {
        "id": post_id,
        "campaign_id": campaign_id,
        "request_id": f"req-{post_id}",
        "audience_id": audience_id,
        "offer_ref": offer_ref,
        "channel": channel,
        "format": "pin" if channel == "pinterest" else "text",
        "source": "playbook",
        "cell_match": "exact",
        "cell_id": f"{channel}_fixture",
        "cell_version": 1,
        "structure_id": "story",
        "structure_name": "Short story",
        "structure_steps": ["Open with the buyer need.", "Share one concrete detail."],
        "revisit": False,
        "hook": hook,
        "caption": "Built from your saved research.",
        "cta": "Take a look.",
        "destination_url": "https://example.test/offer",
        "destination_source": "offer",
        "photo_url": photo_url,
        "photo_source": "previous_post" if photo_url else "none",
        "status": "draft",
        "created_at": "2026-12-08T10:00:00+00:00",
        "posted_at": None,
    }


def test_draft_evidence_static_asset_versions_and_safety_contracts() -> None:
    """Bumped asset versions, no innerHTML, no em dashes, and plain seller wording."""
    today_html = (REPO_ROOT / "src/api/static/today.html").read_text(encoding="utf-8")
    profile_html = (REPO_ROOT / "src/api/static/profile.html").read_text(encoding="utf-8")
    cw_js = (REPO_ROOT / "src/api/static/campaign-workspace.js").read_text(encoding="utf-8")
    today_js = (REPO_ROOT / "src/api/static/today.js").read_text(encoding="utf-8")
    cw_css = (REPO_ROOT / "src/api/static/campaign-workspace.css").read_text(encoding="utf-8")
    today_css = (REPO_ROOT / "src/api/static/today.css").read_text(encoding="utf-8")

    assert "today.css?v=20261228-ev1" in today_html
    assert "today.js?v=20261231-evidence1" in today_html
    assert 'id="campaignPostEvidence"' in today_html
    assert "campaign-workspace.css?v=20261228-ev1" in profile_html
    assert "campaign-workspace.js?v=20261229-evidence2" in profile_html

    assert "innerHTML" not in cw_js
    assert "outerHTML" not in cw_js
    assert "insertAdjacentHTML" not in cw_js
    assert "innerHTML" not in today_js
    assert "outerHTML" not in today_js
    assert "insertAdjacentHTML" not in today_js
    assert "\u2014" not in cw_js
    assert "outline: none" not in cw_css
    assert "outline: none" not in today_css


def test_draft_evidence_all_three_businesses_375_and_1440_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Art, services and author evidence on campaign cards and Create at 375 and 1440 px."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    capture = os.environ.get("CAPTURE_EVIDENCE_SHOTS") == "1"
    if capture:
        SHOTS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Art: research date Dec 8, partial metrics (orders=1, clicks=0, reach=null, revenue=48.75).
    art_doc = _load_fixture("art")
    art_doc["preferences"]["profile_meta"]["research"]["market_completed_at"] = (
        "2026-12-08T17:00:00-08:00"
    )
    art_doc["outcomes"][0].update(
        {
            "title": "Speckled stoneware mug",
            "channel": "pinterest",
            "date": "2026-12-04",
            "orders": 1,
            "clicks": 0,
            "revenue": 48.75,
        }
    )
    art_doc["outcomes"][0].pop("reach", None)
    art_doc["campaign_posts"] = [
        _make_campaign_post(
            "cpost_aa11bb22cc33",
            "cmp_a1b2c3d4e5f6",
            "aud-gift-buyers",
            "Speckled stoneware mug",
            "pinterest",
            "Morning light on a handmade mug",
            photo_url="/samples/fixture-mug.webp",
        )
    ]

    # 2. Services: research date Dec 1, all four metrics null + long 150-char title for ellipsis.
    long_title = (
        "Quarterly go-to-market audit walkthrough for seed-stage B2B founders deciding their "
        "first revenue hire and reviewing pipeline handoff checklists today"
    )
    assert len(long_title) >= 140
    svc_doc = _load_fixture("services")
    svc_doc["outcomes"].append(
        {
            "id": "out-svc-nulls",
            "campaign_id": "cmp_b1c2d3e4f5a6",
            "title": long_title,
            "channel": "linkedin",
            "date": "2026-12-04",
            "created_at": "2026-12-05T12:00:00+00:00",
        }
    )
    svc_doc["campaign_posts"] = [
        _make_campaign_post(
            "cpost_bb11cc22dd33",
            "cmp_b1c2d3e4f5a6",
            "aud-seed-founders",
            "GTM audit",
            "linkedin",
            "What we check before a first GTM hire",
        )
    ]

    # 3. Author: no research date (null), no logged result (null), one posted draft -> log_href set.
    author_doc = _load_fixture("author")
    author_doc["preferences"]["profile_meta"]["research"].pop("market_completed_at", None)
    author_doc["preferences"]["profile_meta"]["research"]["first_posts"][0]["posted"] = True
    author_doc["preferences"]["profile_meta"]["research"]["first_posts"][0]["posted_at"] = (
        "2026-12-03T14:00:00+00:00"
    )
    author_doc["outcomes"] = []
    author_doc["campaign_posts"] = [
        _make_campaign_post(
            "cpost_cc11dd22ee33",
            "cmp_d1e2f3a4b5c6",
            "aud-cozy-readers",
            "The Cedar Lighthouse Mystery",
            "email",
            "Inside chapter one of the lighthouse mystery",
        )
    ]

    stores: dict[str, dict[str, Any]] = {
        "u-art": {"document": deepcopy(art_doc), "version": 3, "owner_id": "u-art"},
        "u-svc": {"document": deepcopy(svc_doc), "version": 3, "owner_id": "u-svc"},
        "u-author": {"document": deepcopy(author_doc), "version": 3, "owner_id": "u-author"},
    }
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=True
    )

    script = f"""
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from playwright.sync_api import sync_playwright

BASE = {base!r}
CAPTURE = {capture!r}
SHOTS_DIR = Path({str(SHOTS_DIR)!r})
LONG_TITLE = {long_title!r}

def check_no_overflow(page, label, width):
    ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    assert ov <= 2, f"Horizontal overflow on {{label}}@{{width}}: {{ov}}px"

def check_min_target_44(locator, label, width):
    box = locator.bounding_box()
    assert box is not None, f"Missing bounding box for {{label}}@{{width}}"
    assert box["height"] >= 44, f"Target {{label}}@{{width}} height {{box['height']}} < 44px"

def new_account_page(browser, uid, width):
    ctx = browser.new_context(viewport={{"width": width, "height": 900}})
    ctx.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
    ctx.add_init_script(
        "try {{ localStorage.setItem('muse.autoimport.tried.v1:" + uid + "', 'today,create'); }} catch (_) {{}}"
    )
    page = ctx.new_page()
    errors = []
    cmp_calls = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    def on_req(req):
        if urlsplit(req.url).path == "/api/v1/campaigns" and req.method == "GET":
            cmp_calls.append(req.url)
    page.on("request", on_req)
    return ctx, page, errors, cmp_calls

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for width in (375, 1440):
            # --- 1. ART: research date Dec 8, orders=1, clicks=0, reach=null, revenue=48.75 ---
            ctx, page, errors, cmp_calls = new_account_page(browser, "u-art", width)
            page.goto(BASE + "/profile#campaigns", wait_until="networkidle", timeout=20000)
            card = page.locator('.cw-campaign-card[data-campaign-id="cmp_a1b2c3d4e5f6"]')
            card.wait_for(state="visible", timeout=15000)
            card_ev = card.locator('[data-campaign-evidence="cmp_a1b2c3d4e5f6"]')
            assert card_ev.is_visible(), f"Missing evidence block on art card@{{width}}"
            # Evidence block sits directly under the card's next-action row.
            follows_primary = card.evaluate(
                \"\"\"(el) => {{
                    const p = el.querySelector('.cw-campaign-primary-row');
                    const ev = el.querySelector('[data-campaign-evidence="cmp_a1b2c3d4e5f6"]');
                    return Boolean(p && ev && p.nextElementSibling === ev);
                }}\"\"\"
            )
            assert follows_primary, f"Evidence block not placed under next action@{{width}}"
            card_ev_text = card_ev.inner_text().strip()
            assert card_ev_text == "Last result: Speckled stoneware mug on Pinterest, Dec 4: 1 order, 0 clicks, $48.75 revenue", (
                f"Unexpected art card evidence@{{width}}: {{card_ev_text!r}}"
            )
            assert "reached" not in card_ev_text.lower(), f"Null reach rendered on card: {{card_ev_text!r}}"
            assert "$49" not in card_ev_text, f"Revenue rounded on card: {{card_ev_text!r}}"
            assert len(cmp_calls) == 1, f"Expected 1 /api/v1/campaigns call on /profile, got {{len(cmp_calls)}}"
            check_no_overflow(page, "art profile", width)
            if CAPTURE:
                card.scroll_into_view_if_needed()
                page.screenshot(path=str(SHOTS_DIR / f"art-card-{{width}}.png"), full_page=False)

            cmp_calls.clear()
            page.goto(
                BASE + "/today?from=campaign&campaign=cmp_a1b2c3d4e5f6&post=cpost_aa11bb22cc33",
                wait_until="networkidle",
                timeout=20000,
            )
            ev = page.locator("#campaignPostEvidence")
            ev.wait_for(state="visible", timeout=15000)
            ev_text = ev.inner_text()
            assert "WHAT THIS IS BASED ON" in ev_text.upper(), ev_text
            res_line = ev.locator("[data-evidence-research]")
            assert res_line.count() == 1 and res_line.inner_text().strip() == "Research checked Dec 8", (
                res_line.inner_text() if res_line.count() else "missing"
            )
            last_line = ev.locator("[data-evidence-last-result]")
            assert last_line.count() == 1
            last_text = last_line.inner_text().strip()
            assert last_text == "Last result: Speckled stoneware mug on Pinterest, Dec 4: 1 order, 0 clicks, $48.75 revenue", (
                f"Unexpected art create evidence@{{width}}: {{last_text!r}}"
            )
            assert "reached" not in ev_text.lower(), f"Null reach leaked into Create: {{ev_text!r}}"
            assert len(cmp_calls) == 1, f"Expected 1 /api/v1/campaigns call on /today, got {{len(cmp_calls)}}"
            check_no_overflow(page, "art create", width)
            if CAPTURE:
                ev.scroll_into_view_if_needed()
                page.screenshot(path=str(SHOTS_DIR / f"art-create-{{width}}.png"), full_page=False)
            assert errors == [], f"Art errors@{{width}}: {{errors}}"
            ctx.close()

            # --- 2. SERVICES: all-null metrics ("numbers not reported") + 1-line ellipsis on long title ---
            ctx, page, errors, cmp_calls = new_account_page(browser, "u-svc", width)
            page.goto(BASE + "/profile#campaigns", wait_until="networkidle", timeout=20000)
            svc_card = page.locator('.cw-campaign-card[data-campaign-id="cmp_b1c2d3e4f5a6"]')
            svc_card.wait_for(state="visible", timeout=15000)
            svc_ev = svc_card.locator('[data-campaign-evidence="cmp_b1c2d3e4f5a6"]')
            assert svc_ev.is_visible()
            svc_ev_text = svc_ev.locator("[data-evidence-last-result]").inner_text().strip()
            assert svc_ev_text == f"Last result: {{LONG_TITLE}} on LinkedIn, Dec 4, numbers not reported", (
                f"Unexpected services card evidence@{{width}}: {{svc_ev_text!r}}"
            )
            for forbidden in ("0 order", "0 click", "0 reach", "$0"):
                assert forbidden not in svc_ev_text.lower(), f"Null metric shown as 0 on services card: {{svc_ev_text!r}}"

            card_title_metrics = svc_ev.locator("[data-evidence-result-title]").evaluate(
                \"\"\"(el) => {{
                    const st = getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return {{
                        whiteSpace: st.whiteSpace,
                        overflow: st.overflow,
                        textOverflow: st.textOverflow,
                        height: rect.height,
                        scrollWidth: el.scrollWidth,
                        clientWidth: el.clientWidth,
                    }};
                }}\"\"\"
            )
            assert card_title_metrics["whiteSpace"] == "nowrap", card_title_metrics
            assert card_title_metrics["overflow"] == "hidden", card_title_metrics
            assert card_title_metrics["textOverflow"] == "ellipsis", card_title_metrics
            assert card_title_metrics["height"] <= 34, f"Title wrapped to multiple lines@{{width}}: {{card_title_metrics}}"
            if width == 375:
                assert card_title_metrics["scrollWidth"] > card_title_metrics["clientWidth"], (
                    f"Long title should ellipsize at 375px: {{card_title_metrics}}"
                )

            # Paused services campaign has no result and no log link.
            paused_card = page.locator('.cw-campaign-card[data-campaign-id="cmp_c1d2e3f4a5b6"]')
            paused_ev = paused_card.locator('[data-campaign-evidence="cmp_c1d2e3f4a5b6"]')
            assert paused_ev.is_visible()
            assert "No result logged yet" in paused_ev.inner_text()
            assert paused_ev.locator("[data-evidence-log-link]").count() == 0
            check_no_overflow(page, "services profile", width)

            cmp_calls.clear()
            page.goto(
                BASE + "/today?from=campaign&campaign=cmp_b1c2d3e4f5a6&post=cpost_bb11cc22dd33",
                wait_until="networkidle",
                timeout=20000,
            )
            ev = page.locator("#campaignPostEvidence")
            ev.wait_for(state="visible", timeout=15000)
            assert ev.locator("[data-evidence-research]").inner_text().strip() == "Research checked Dec 1"
            svc_create_text = ev.locator("[data-evidence-last-result]").inner_text().strip()
            assert svc_create_text == f"Last result: {{LONG_TITLE}} on LinkedIn, Dec 4, numbers not reported", (
                f"Unexpected services create evidence@{{width}}: {{svc_create_text!r}}"
            )
            for forbidden in ("0 order", "0 click", "0 reach", "$0"):
                assert forbidden not in svc_create_text.lower(), f"Null metric shown as 0 on Create: {{svc_create_text!r}}"
            create_title_metrics = ev.locator("[data-evidence-result-title]").evaluate(
                \"\"\"(el) => {{
                    const st = getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return {{
                        whiteSpace: st.whiteSpace,
                        overflow: st.overflow,
                        textOverflow: st.textOverflow,
                        height: rect.height,
                        scrollWidth: el.scrollWidth,
                        clientWidth: el.clientWidth,
                    }};
                }}\"\"\"
            )
            assert create_title_metrics["whiteSpace"] == "nowrap", create_title_metrics
            assert create_title_metrics["overflow"] == "hidden", create_title_metrics
            assert create_title_metrics["textOverflow"] == "ellipsis", create_title_metrics
            assert create_title_metrics["height"] <= 34, create_title_metrics
            assert create_title_metrics["scrollWidth"] > create_title_metrics["clientWidth"], (
                f"Long title should ellipsize inside Create editor@{{width}}: {{create_title_metrics}}"
            )
            assert len(cmp_calls) == 1
            check_no_overflow(page, "services create", width)
            if CAPTURE:
                ev.scroll_into_view_if_needed()
                page.screenshot(path=str(SHOTS_DIR / f"services-create-{{width}}.png"), full_page=False)
            assert errors == [], f"Services errors@{{width}}: {{errors}}"
            ctx.close()

            # --- 3. AUTHOR: no research date (hidden), no result + log_href link (>=44px) ---
            ctx, page, errors, cmp_calls = new_account_page(browser, "u-author", width)
            page.goto(BASE + "/profile#campaigns", wait_until="networkidle", timeout=20000)
            auth_card = page.locator('.cw-campaign-card[data-campaign-id="cmp_d1e2f3a4b5c6"]')
            auth_card.wait_for(state="visible", timeout=15000)
            auth_ev = auth_card.locator('[data-campaign-evidence="cmp_d1e2f3a4b5c6"]')
            assert auth_ev.is_visible()
            assert "No result logged yet" in auth_ev.inner_text()
            card_log_link = auth_ev.locator("[data-evidence-log-link]")
            assert card_log_link.count() == 1 and card_log_link.is_visible()
            card_log_href = card_log_link.get_attribute("href") or ""
            assert card_log_href.startswith("/progress?"), card_log_href
            card_q = parse_qs(urlsplit(card_log_href).query)
            assert card_q.get("post") == ["book-post-1"], card_log_href
            assert card_q.get("campaign") == ["cmp_d1e2f3a4b5c6"], card_log_href
            check_min_target_44(card_log_link, "author card log link", width)

            # Second author campaign has no posted drafts -> no log_href link.
            gone_card = page.locator('.cw-campaign-card[data-campaign-id="cmp_e1f2a3b4c5d6"]')
            gone_ev = gone_card.locator('[data-campaign-evidence="cmp_e1f2a3b4c5d6"]')
            assert gone_ev.is_visible()
            assert "No result logged yet" in gone_ev.inner_text()
            assert gone_ev.locator("[data-evidence-log-link]").count() == 0
            check_no_overflow(page, "author profile", width)

            cmp_calls.clear()
            page.goto(
                BASE + "/today?from=campaign&campaign=cmp_d1e2f3a4b5c6&post=cpost_cc11dd22ee33",
                wait_until="networkidle",
                timeout=20000,
            )
            ev = page.locator("#campaignPostEvidence")
            ev.wait_for(state="visible", timeout=15000)
            assert ev.locator("[data-evidence-research]").count() == 0, (
                f"Research line must be hidden when research_checked_at is null: {{ev.inner_text()!r}}"
            )
            assert "Research checked" not in ev.inner_text(), ev.inner_text()
            assert "No result logged yet" in ev.inner_text()
            create_log_link = ev.locator("[data-evidence-log-link]")
            assert create_log_link.count() == 1 and create_log_link.is_visible()
            create_log_href = create_log_link.get_attribute("href") or ""
            assert create_log_href == card_log_href, (create_log_href, card_log_href)
            check_min_target_44(create_log_link, "author create log link", width)
            assert len(cmp_calls) == 1
            check_no_overflow(page, "author create", width)
            if CAPTURE:
                ev.scroll_into_view_if_needed()
                page.screenshot(path=str(SHOTS_DIR / f"author-create-{{width}}.png"), full_page=False)
            assert errors == [], f"Author errors@{{width}}: {{errors}}"
            ctx.close()
    finally:
        browser.close()
print("ALL_THREE_FIXTURES_PASSED")
"""

    try:
        proc = subprocess.run(
            [pw_python, "-c", script],
            capture_output=True,
            text=True,
            check=False,
            timeout=180,
        )
        assert proc.returncode == 0, (
            f"STDOUT:\n{proc.stdout[-4000:]}\nSTDERR:\n{proc.stderr[-4000:]}"
        )
        assert "ALL_THREE_FIXTURES_PASSED" in proc.stdout
        assert live_calls == [], f"Unexpected external calls: {live_calls}"
    finally:
        server.should_exit = True
        thread.join(timeout=3)


def test_draft_evidence_xss_markup_explicit_zeros_and_unsafe_log_href_e2e(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Markup in title stays plain text, explicit zeros display, and unsafe log_href is ignored."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    xss_title = '<img src=x onerror="window.__xssEvidence=1"><b>Promo</b> <script>window.__xssEvidence=2</script>mug'

    # Account A: markup title with null channel/date and all null metrics.
    xss_doc = _load_fixture("art")
    xss_doc["outcomes"] = [
        {
            "id": "out-xss-1",
            "campaign_id": "cmp_a1b2c3d4e5f6",
            "title": xss_title,
            "created_at": "2026-12-06T12:00:00+00:00",
        }
    ]
    xss_doc["campaign_posts"] = [
        _make_campaign_post(
            "cpost_dd11ee22ff33",
            "cmp_a1b2c3d4e5f6",
            "aud-gift-buyers",
            "Speckled stoneware mug",
            "pinterest",
            "Handmade mug in morning light",
            photo_url="/samples/fixture-mug.webp",
        )
    ]

    # Account B: explicit zeros and plural/singular (orders=2, clicks=1, reach=0, revenue=0).
    zeros_doc = _load_fixture("art")
    zeros_doc["outcomes"] = [
        {
            "id": "out-zero-1",
            "campaign_id": "cmp_a1b2c3d4e5f6",
            "title": "Holiday mug",
            "channel": "pinterest",
            "date": "2026-12-04",
            "orders": 2,
            "clicks": 1,
            "reach": 0,
            "revenue": 0,
            "created_at": "2026-12-06T12:00:00+00:00",
        }
    ]
    zeros_doc["campaign_posts"] = [
        _make_campaign_post(
            "cpost_ee11ff22aa33",
            "cmp_a1b2c3d4e5f6",
            "aud-gift-buyers",
            "Speckled stoneware mug",
            "pinterest",
            "Holiday gift mug",
            photo_url="/samples/fixture-mug.webp",
        )
    ]

    stores: dict[str, dict[str, Any]] = {
        "u-xss": {"document": deepcopy(xss_doc), "version": 3, "owner_id": "u-xss"},
        "u-zeros": {"document": deepcopy(zeros_doc), "version": 3, "owner_id": "u-zeros"},
    }
    live_calls: list[str] = []
    base, server, thread = _start_campaign_server(
        monkeypatch, stores, live_calls=live_calls, research_live=True
    )

    script = f"""
import json
from playwright.sync_api import sync_playwright

BASE = {base!r}
XSS_TITLE = {xss_title!r}

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        # 1. XSS title rendered strictly via textContent on BOTH /profile and /today.
        ctx = browser.new_context(viewport={{"width": 1440, "height": 900}})
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-xss", "url": BASE}}])
        ctx.add_init_script("try {{ localStorage.setItem('muse.autoimport.tried.v1:u-xss', 'today,create'); }} catch (_) {{}}")
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        page.goto(BASE + "/profile#campaigns", wait_until="networkidle", timeout=20000)
        card_ev = page.locator('.cw-campaign-card[data-campaign-id="cmp_a1b2c3d4e5f6"] [data-campaign-evidence="cmp_a1b2c3d4e5f6"]')
        card_ev.wait_for(state="visible", timeout=15000)
        assert page.evaluate("() => window.__xssEvidence") is None, "XSS executed on /profile!"
        assert card_ev.locator("img, b, script").count() == 0, "HTML markup rendered on card!"
        assert card_ev.locator("[data-evidence-result-title]").text_content() == XSS_TITLE
        assert card_ev.locator("[data-evidence-last-result]").text_content() == f"Last result: {{XSS_TITLE}}, numbers not reported"

        page.goto(
            BASE + "/today?from=campaign&campaign=cmp_a1b2c3d4e5f6&post=cpost_dd11ee22ff33",
            wait_until="networkidle",
            timeout=20000,
        )
        ev = page.locator("#campaignPostEvidence")
        ev.wait_for(state="visible", timeout=15000)
        assert page.evaluate("() => window.__xssEvidence") is None, "XSS executed on /today!"
        assert ev.locator("img, b, script").count() == 0, "HTML markup rendered on Create!"
        assert ev.locator("[data-evidence-result-title]").text_content() == XSS_TITLE
        assert ev.locator("[data-evidence-last-result]").text_content() == f"Last result: {{XSS_TITLE}}, numbers not reported"
        assert errors == [], errors
        ctx.close()

        # 2. Explicit 0 metrics ARE shown (while nulls are omitted in the first test).
        ctx = browser.new_context(viewport={{"width": 375, "height": 900}})
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-zeros", "url": BASE}}])
        ctx.add_init_script("try {{ localStorage.setItem('muse.autoimport.tried.v1:u-zeros', 'today,create'); }} catch (_) {{}}")
        page = ctx.new_page()
        page.goto(
            BASE + "/today?from=campaign&campaign=cmp_a1b2c3d4e5f6&post=cpost_ee11ff22aa33",
            wait_until="networkidle",
            timeout=20000,
        )
        ev = page.locator("#campaignPostEvidence")
        ev.wait_for(state="visible", timeout=15000)
        expected_zeros = "Last result: Holiday mug on Pinterest, Dec 4: 2 orders, 1 click, 0 reached, $0 revenue"
        assert ev.locator("[data-evidence-last-result]").inner_text().strip() == expected_zeros
        ctx.close()

        # 3. Unsafe log_href (javascript:) is rejected by safeURL/safeLogHref on both pages.
        ctx = browser.new_context(viewport={{"width": 1440, "height": 900}})
        ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-xss", "url": BASE}}])
        ctx.add_init_script("try {{ localStorage.setItem('muse.autoimport.tried.v1:u-xss', 'today,create'); }} catch (_) {{}}")
        page = ctx.new_page()
        def tamper_campaigns(route):
            resp = route.fetch()
            body = resp.json()
            for v in body.get("campaigns", []):
                v["last_result"] = None
                v["log_href"] = "javascript:alert(1)"
            route.fulfill(response=resp, body=json.dumps(body))
        page.route("**/api/v1/campaigns", tamper_campaigns)

        page.goto(BASE + "/profile#campaigns", wait_until="networkidle", timeout=20000)
        card_ev = page.locator('.cw-campaign-card[data-campaign-id="cmp_a1b2c3d4e5f6"] [data-campaign-evidence="cmp_a1b2c3d4e5f6"]')
        card_ev.wait_for(state="visible", timeout=15000)
        assert "No result logged yet" in card_ev.inner_text()
        assert card_ev.locator("[data-evidence-log-link]").count() == 0, "Unsafe javascript: link rendered on card!"

        page.goto(
            BASE + "/today?from=campaign&campaign=cmp_a1b2c3d4e5f6&post=cpost_dd11ee22ff33",
            wait_until="networkidle",
            timeout=20000,
        )
        ev = page.locator("#campaignPostEvidence")
        ev.wait_for(state="visible", timeout=15000)
        assert "No result logged yet" in ev.inner_text()
        assert ev.locator("[data-evidence-log-link]").count() == 0, "Unsafe javascript: link rendered on Create!"
        ctx.close()
    finally:
        browser.close()
print("XSS_AND_EDGES_PASSED")
"""

    try:
        proc = subprocess.run(
            [pw_python, "-c", script],
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        assert proc.returncode == 0, (
            f"STDOUT:\n{proc.stdout[-4000:]}\nSTDERR:\n{proc.stderr[-4000:]}"
        )
        assert "XSS_AND_EDGES_PASSED" in proc.stdout
        assert live_calls == []
    finally:
        server.should_exit = True
        thread.join(timeout=3)
