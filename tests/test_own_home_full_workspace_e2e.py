# ruff: noqa: E501  (embedded Playwright script)
"""Nav's D3 own workspace (/, /progress, /profile) has no sample data, dead ends or dev copy.

Walks /, /progress and /profile for all four own accounts (svc, prod, rich, empty) at 375 and
1440 px and checks zero problems:
- exact four-item own top nav: Home, Create, Results, Profile (no fifth item, no overflow);
- on own /, #journey stages and "Open full workspace" are gone, leaving This week's plan and
  What changed at sites you watch;
- no sample-shop terms in visible text;
- no developer or model wording ("src/", ".py", "ResearchBrief", "Muse Spark", "Deterministic"...);
- no visible "No data yet" filler cards;
- no visible buttons that jump to hidden places;
- no visible empty cards, empty tables or empty boxes;
- on /progress, own CSV upload sends competitor_brief=null and deterministic_only=true under
  the seller's name, hides the table before upload, and shows only the seller's own numbers.

Real local FastAPI server, fake accounts, no live crawls, no Muse calls.
"""

from __future__ import annotations

import importlib
import socket
import subprocess
import threading
import time
from copy import deepcopy
from typing import Any

import pytest
import uvicorn
from fastapi import HTTPException

from src.api.main import app
from src.services import youtube_videos as yv
from src.services.accounts import AccountSession
from tests.test_api_calls_per_page_e2e import _find_playwright_python
from tests.test_own_pages_no_sample_e2e import USERS as OWN_USERS
from tests.test_own_pages_no_sample_e2e import own_pages_server  # noqa: F401  (fixture)


def test_own_home_and_full_workspace_have_no_sample_dead_or_dev_copy_e2e(
    own_pages_server: str,  # noqa: F811
) -> None:
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    script = f"""
import json
from playwright.sync_api import sync_playwright

BASE = {own_pages_server!r}
ACCOUNTS = ["svc", "prod", "rich", "empty"]
OWN_PAGES = [("/", "Home"), ("/progress", "Results"), ("/profile", "Profile")]
EXPECTED_OWN_NAV = ["Home", "Create", "Results", "Profile"]
SAMPLE_TERMS = [
    "sarabjit", "sikhiart", "ek onkar", "pixels", "fine art america", "saatchi",
    "gurinderpreet", "empowering women", "$749", "3.80x", "$59.99",
]
DEV_TERMS = [
    "src/", ".py", "researchbrief", "`f1`", "f1`", "deterministic", "muse spark",
    "muse image", "sam 3.1", "muse action", "anomaly detection", "zero-net-spend",
]

AUDIT_JS = '''() => {{
  const visible = (el) => {{
    if (!el) return false;
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) return false;
    const s = getComputedStyle(el);
    return s.visibility !== 'hidden' && s.display !== 'none';
  }};
  const out = {{
    text: document.body.innerText || '',
    filler: [],
    deadButtons: [],
    emptyCards: [],
    navLabels: [],
    navCurrent: [],
    hiddenViolations: [],
  }};
  out.navLabels = Array.from(document.querySelectorAll('header.ms-topbar .topbar-nav a.ms-nav-link'))
    .map((a) => (a.textContent || '').trim());
  out.navCurrent = Array.from(document.querySelectorAll('header.ms-topbar .topbar-nav a[aria-current="page"]'))
    .map((a) => (a.textContent || '').trim());

  if (location.pathname === '/') {{
    for (const sel of [
      '.jr-loop', '#smContextPanel', '#loop-research', '#loop-create', '#loop-improve',
      '#loop-iterate', '.ms-workspace-bar', '#toggleWorkspace', '#workspaceDetail'
    ]) {{
      const el = document.querySelector(sel);
      if (visible(el)) out.hiddenViolations.push(sel + ' visible on own /');
    }}
  }}
  if (location.pathname === '/profile') {{
    const ctxPanel = document.querySelector('#smContextMount #smContextPanel');
    if (!visible(ctxPanel)) {{
      out.hiddenViolations.push('#smContextPanel missing or hidden on /profile');
    }} else if (/(^|[^a-z])muse([^a-z]|$)/i.test(ctxPanel.innerText || '')) {{
      out.hiddenViolations.push('Muse wording inside #smContextPanel on /profile');
    }}
    // The section heading names it once; the card must not repeat "Your context".
    const ctxHeadings = [...document.querySelectorAll('#pfContextSection h2, #pfContextSection h3')]
      .filter((h) => visible(h) && /your context/i.test(h.textContent || ''));
    if (ctxHeadings.length !== 1) {{
      out.hiddenViolations.push('"Your context" heading shown ' + ctxHeadings.length + ' times on /profile');
    }}
    for (const sel of ['#loop-improve', 'ol.jr-recos', '#smTopMovePreview']) {{
      if (document.querySelector(sel)) {{
        out.hiddenViolations.push(sel + ' rendered on /profile');
      }}
    }}
  }}

  document.querySelectorAll('.finding-item, .pg-finding-item, .pf-card, .pg-card').forEach((el) => {{
    if (visible(el) && /No data yet/i.test(el.textContent || '')) {{
      out.filler.push((el.querySelector('h2, h3, .card-title')?.textContent || '?').trim());
    }}
  }});
  document.querySelectorAll('.finding-item[data-empty] .ms-do').forEach((btn) => {{
    if (visible(btn)) out.deadButtons.push('on an empty state: ' + (btn.textContent || '').trim());
  }});
  document.querySelectorAll('button.ms-do, #firstMoveCard button, #firstMoveCard a').forEach((btn) => {{
    if (!visible(btn)) return;
    const label = (btn.textContent || '').trim();
    const href = btn.getAttribute('href') || '';
    if (/^#loop-|^\\/#loop-/.test(href)) {{
      out.deadButtons.push(label + ' -> ' + href);
    }}
    if (/See all moves/i.test(label) && !visible(document.getElementById('loop-improve'))) {{
      out.deadButtons.push(label);
    }}
    if (/campaign pack|Ads Manager/i.test(label)) {{
      const tab = document.getElementById('tab-export');
      if (!tab || !visible(document.querySelector('.step-tab[data-tab="tab-export"]'))) {{
        out.deadButtons.push(label);
      }}
    }}
  }});
  document.querySelectorAll('main .card, main .pg-card, main .pf-card, main .own-changes-card').forEach((card) => {{
    if (!visible(card)) return;
    const title = (card.querySelector('h2, h3, .card-title')?.textContent || '').trim();
    const clone = card.cloneNode(true);
    clone.querySelectorAll('.card-header, .pg-card-head, .pf-card-head, .own-changes-head, script, style, [hidden]').forEach((n) => n.remove());
    const rest = (clone.innerText || clone.textContent || '').replace(/\\s+/g, ' ').trim();
    const controls = card.querySelectorAll('button, a, input, select, textarea, label[for]');
    if (!rest && controls.length === 0) out.emptyCards.push(title || '(untitled card)');
  }});
  document.querySelectorAll('main table').forEach((t) => {{
    if (!visible(t)) return;
    const rows = t.querySelectorAll('tbody tr').length;
    if (rows === 0) out.emptyCards.push('table: ' + (t.querySelector('caption')?.textContent || '').trim());
  }});
  document.querySelectorAll('main p, main div').forEach((el) => {{
    if (el.children.length === 0 && visible(el) && !(el.textContent || '').trim()
        && el.getBoundingClientRect().height > 20 && el.id) {{
      out.emptyCards.push('empty box #' + el.id);
    }}
  }});
  return out;
}}'''

problems = []

def scan(tag, page, expected_current):
    data = page.evaluate(AUDIT_JS)
    if data["navLabels"] != EXPECTED_OWN_NAV:
        problems.append(f"{{tag}} nav mismatch: {{data['navLabels']}} != {{EXPECTED_OWN_NAV}}")
    if data["navCurrent"] != [expected_current]:
        problems.append(f"{{tag}} aria-current mismatch: {{data['navCurrent']}} != [{{expected_current}}]")
    for hv in data["hiddenViolations"]:
        problems.append(f"{{tag}} {{hv}}")
    low = data["text"].lower()
    for term in SAMPLE_TERMS:
        if term in low:
            i = low.index(term)
            problems.append(f"{{tag}} sample term {{term!r}}: ...{{data['text'][max(0,i-60):i+60]!r}}")
    for term in DEV_TERMS:
        if term in low:
            i = low.index(term)
            problems.append(f"{{tag}} dev copy {{term!r}}: ...{{data['text'][max(0,i-60):i+60]!r}}")
    for t in data["filler"]:
        problems.append(f"{{tag}} 'No data yet' filler in {{t!r}}")
    for b in data["deadButtons"]:
        problems.append(f"{{tag}} dead button {{b!r}}")
    for c in data["emptyCards"]:
        problems.append(f"{{tag}} empty {{c!r}}")

with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        for uid in ACCOUNTS:
            for width in (375, 1440):
                ctx = browser.new_context(viewport={{"width": width, "height": 900}})
                ctx.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
                page = ctx.new_page()
                page.add_init_script(
                    "try {{ localStorage.setItem('muse.autoimport.tried.v1:" + uid + "', '1'); }} catch (_) {{}}"
                )
                for path, expected_nav in OWN_PAGES:
                    errors = []
                    page.on("pageerror", lambda e, errs=errors: errs.append(str(e)))
                    page.goto(BASE + path, wait_until="networkidle", timeout=20000)
                    page.wait_for_function(
                        "document.documentElement.dataset.museMode === 'account_own'", timeout=10000
                    )
                    page.wait_for_timeout(450)
                    tag = f"{{uid}}@{{width}} {{path}}"
                    scan(tag, page, expected_nav)

                    if path == "/":
                        if not page.locator("#firstMoveCard").is_visible():
                            problems.append(f"{{tag}} #firstMoveCard not visible")
                        if not page.locator("#ownHomeChangesCard").is_visible():
                            problems.append(f"{{tag}} #ownHomeChangesCard not visible")
                    elif path == "/progress":
                        if page.locator("#runBidsBtn").is_visible():
                            problems.append(f"{{tag}} sample #runBidsBtn visible in own mode")
                        if page.locator("#campaign-table-caption").is_visible():
                            problems.append(f"{{tag}} empty ad table visible before CSV upload")
                        if page.locator("#bidsFirstAdLink").get_attribute("href") != "/first-ad":
                            problems.append(f"{{tag}} #bidsFirstAdLink wrong href")
                    elif path == "/profile":
                        if page.locator("#pfEditSetupLink").get_attribute("href") != "/welcome?edit=1":
                            problems.append(f"{{tag}} #pfEditSetupLink wrong href")

                    if width == 375:
                        sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
                        if sw > iw + 1:
                            problems.append(f"{{tag}} overflow {{sw}} > {{iw}}")
                    for e in errors:
                        problems.append(f"{{tag}} page error {{e}}")
                ctx.close()
    finally:
        browser.close()

seen = []
for line in problems:
    if line not in seen:
        seen.append(line)
print(json.dumps(seen, indent=1))
print("PROBLEMS", len(seen))
"""
    proc = subprocess.run(
        [python_bin, "-c", script], capture_output=True, text=True, timeout=360, check=False
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "PROBLEMS 0" in proc.stdout, proc.stdout


OWN_CSV = (
    "day,campaign_name,ad_set_name,impressions,clicks,conversions,spend,conversion_value,"
    "frequency,daily_budget\n"
    "2026-11-20,Audit Offer,Founders - Lookalike,12000,240,3,60.00,900.00,1.3,10.00\n"
    "2026-11-27,Audit Offer,Founders - Lookalike,14000,250,2,70.00,600.00,1.6,10.00\n"
    "2026-11-20,Audit Offer,Site Visitors,4000,120,2,30.00,600.00,2.0,5.00\n"
    "2026-11-27,Audit Offer,Site Visitors,4200,130,3,32.00,900.00,2.2,5.00\n"
)


def test_own_csv_is_read_alone_and_shows_only_the_sellers_numbers_e2e(
    own_pages_server: str,  # noqa: F811
    tmp_path,
) -> None:
    """Nav D3: Ad results live on /progress (not /) and keep Claude's own-CSV path."""
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")
    csv_path = tmp_path / "own_ads.csv"
    csv_path.write_text(OWN_CSV)

    script = f"""
import json
from playwright.sync_api import sync_playwright

BASE = {own_pages_server!r}
CSV = {str(csv_path)!r}
with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        for width in (375, 1440):
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": "svc", "url": BASE}}])
            page = ctx.new_page()
            page.add_init_script(
                "try {{ localStorage.setItem('muse.autoimport.tried.v1:svc', '1'); }} catch (_) {{}}"
            )
            page.goto(BASE + "/progress", wait_until="networkidle", timeout=20000)
            page.wait_for_function(
                "document.documentElement.dataset.museMode === 'account_own'", timeout=10000
            )
            assert not page.locator("#runBidsBtn").is_visible(), "sample advice button in own"
            assert not page.locator("#campaign-table-caption").is_visible(), "empty table shown"
            with page.expect_request(lambda r: "/api/v1/bid-advice/csv" in r.url) as req:
                page.set_input_files("#csvFileInput", CSV)
            body = json.loads(req.value.post_data or "{{}}")
            assert body["competitor_brief"] is None, body.keys()
            assert body["deterministic_only"] is True
            assert body["account_name"] == "North Star Advisory", body["account_name"]
            page.wait_for_selector("#campaignTableBody tr", timeout=10000)
            rows = page.locator("#campaignTableBody tr").all_inner_texts()
            assert len(rows) == 2 and any("Founders - Lookalike" in r for r in rows), rows
            text = page.locator("#tab-bids").inner_text()
            low = text.lower()
            for term in ("sarabjit", "sikh", "golden temple", "$749", "3.80x", "f1", "cited"):
                assert term not in low, (term, text[:500])
            assert "From your file: 2 ad sets" in text, text[:400]
            assert "North Star Advisory" in page.locator("#campaign-table-caption").inner_text()
            assert not page.locator("#reallocationsCard").is_visible()
            assert not page.locator("#audiencesCard").is_visible()
            if width == 375:
                sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
                assert sw <= iw + 1, (sw, iw)
            ctx.close()
    finally:
        browser.close()
print("OWN_CSV_OK")
"""
    proc = subprocess.run(
        [python_bin, "-c", script], capture_output=True, text=True, timeout=180, check=False
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "OWN_CSV_OK" in proc.stdout


@pytest.fixture
def profile_context_server(monkeypatch: pytest.MonkeyPatch):
    """4 own accounts with scanned profile cards, strict version checks, and offline YouTube."""
    stores: dict[str, dict[str, Any]] = {}
    for uid, base_doc in OWN_USERS.items():
        doc = deepcopy(base_doc)
        prefs = doc.setdefault("preferences", {})
        prefs["memory_entries"] = [
            {
                "id": f"obs-item-{uid}",
                "key": "offer.item.1",
                "label": "Main item",
                "value": f"Signature Offer for {uid}",
                "title": f"Signature Offer for {uid}",
                "kind": "observation",
                "source": "shop_scan",
                "source_url": f"https://{uid}.test/offer",
                "status": "proposed",
                "confidence": "observed",
            },
            {
                "id": f"obs-who-{uid}",
                "key": "audience.who",
                "label": "Who it's for",
                "value": f"Core buyers for {uid}",
                "kind": "interpretation",
                "source": "shop_scan",
                "source_url": f"https://{uid}.test/",
                "status": "proposed",
                "confidence": "inferred",
            },
        ]
        stores[uid] = {"document": doc, "version": 1, "owner_id": uid}

    sessions = {
        uid: AccountSession(
            user_id=uid,
            email=f"{uid}@ctx.test",
            email_verified=True,
            access_token="tok",
            session_id=None,
        )
        for uid in stores
    }

    async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = False):
        uid = request.cookies.get("muse_e2e_user")
        if uid in sessions:
            return sessions[uid]
        if require_verified:
            raise HTTPException(401, "Sign in required")
        return None

    async def fake_load(session: AccountSession) -> dict[str, Any]:
        return deepcopy(stores[session.user_id])

    async def fake_save(session, doc, expected_version=None, expected_owner=None):
        slot = stores[session.user_id]
        if expected_owner and expected_owner != session.user_id:
            raise HTTPException(409, "Workspace owner mismatch")
        if expected_version is not None and int(expected_version) != int(slot["version"]):
            raise HTTPException(409, "Workspace version conflict")
        slot["document"] = deepcopy(doc)
        slot["version"] = int(slot["version"]) + 1
        return deepcopy(slot)

    async def fake_snapshot(session: AccountSession | None) -> dict[str, Any]:
        if session is None:
            return {"configured": True, "user": None, "usage": None, "live_available": False}
        return {
            "configured": True,
            "user": {"id": session.user_id, "email": session.email, "email_verified": True},
            "usage": {"plan": "starter", "used": 0, "limit": 3, "remaining": 3},
            "runs_remaining": 3,
            "live_available": False,
        }

    async def fake_fetch_video_info(video_id: str) -> dict[str, str]:
        url, thumb = yv.build_video_urls(video_id)
        return {
            "video_id": video_id,
            "title": f"Studio Walkthrough {video_id}",
            "author_name": "Seller Channel",
            "url": url,
            "thumbnail_url": thumb,
        }

    async def no_crawl(*_args: Any, **_kwargs: Any) -> tuple[list[Any], list[str]]:
        return [], []

    def no_muse(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("no live Muse calls in this test")

    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("ACCOUNTS_REQUIRED", "true")
    monkeypatch.setenv("META_MODEL_API_KEY", "")
    monkeypatch.setenv("DEMO_KEY", "")
    fakes = {
        "resolve_account": fake_resolve,
        "load_workspace": fake_load,
        "save_workspace": fake_save,
        "snapshot": fake_snapshot,
    }
    for name in (
        "src.api.accounts",
        "src.api.onboarding",
        "src.api.preferences",
        "src.api.seller_memory",
        "src.api.daily_brief",
        "src.api.outcomes",
        "src.api.intel",
        "src.api.media",
        "src.api.profile",
        "src.api.campaigns",
        "src.services.accounts",
        "src.services.outcomes",
    ):
        module = importlib.import_module(name)
        for attr, fake in fakes.items():
            if hasattr(module, attr):
                monkeypatch.setattr(module, attr, fake)
    monkeypatch.setattr("src.api.seller_memory.fetch_video_info", fake_fetch_video_info)
    monkeypatch.setattr("src.api.intel.collect_entries", no_crawl)
    monkeypatch.setattr("src.api.seller_memory.collect_entries", no_crawl)
    monkeypatch.setattr("src.clients.meta.get_meta_client", no_muse)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(80):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                break
        except OSError:
            time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


def test_profile_context_panel_persists_edits_youtube_and_shares_version_e2e(
    profile_context_server: str,
) -> None:
    """D3 follow-up: on /profile across 4 own accounts at 375 and 1440 px, editing goal, minutes,
    and YouTube links persists after reload, panel copy uses 'we' (never 'Muse'), and confirming
    a profile card + editing goal in either order shares workspace version with zero 409s."""
    python_bin = _find_playwright_python()
    if not python_bin:
        pytest.skip("Playwright runtime not installed")

    script = f"""
import re
from playwright.sync_api import sync_playwright

BASE = {profile_context_server!r}
ACCOUNTS = ["svc", "prod", "rich", "empty"]
VID = "AbCdEfGhIjK"

def open_context_form(page):
    expand = page.locator("#smExpandContextBtn")
    if expand.count() and expand.is_visible():
        expand.click()
    page.wait_for_selector("#smCtxGoal", state="visible", timeout=15000)

with sync_playwright() as p:
    browser = p.chromium.launch()
    try:
        for uid in ACCOUNTS:
            for width in (375, 1440):
                ctx = browser.new_context(viewport={{"width": width, "height": 900}})
                ctx.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
                page = ctx.new_page()
                errors = []
                statuses_409 = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("response", lambda r: statuses_409.append((r.request.method, r.url)) if r.status == 409 else None)

                page.goto(BASE + "/profile", wait_until="networkidle", timeout=20000)
                page.wait_for_selector("#smContextMount #smContextPanel", state="visible", timeout=15000)
                page.wait_for_selector("#pfCardsGrid .pf-card", state="visible", timeout=15000)

                # Copy check: zero "Muse" inside the context panel.
                ctx_text = page.locator("#smContextPanel").inner_text()
                assert not re.search(r"\\bmuse\\b", ctx_text, re.I), (uid, width, ctx_text)

                # 1. Edit goal & minutes -> save -> reload -> verify persisted.
                open_context_form(page)
                goal1 = f"Goal {{uid}} at {{width}}"
                mins1 = "45" if width == 375 else "60"
                page.fill("#smCtxGoal", goal1)
                page.fill("#smCtxMinutes", mins1)
                with page.expect_response(
                    lambda r: r.url.endswith("/api/v1/seller-memory") and r.request.method == "PUT",
                    timeout=15000,
                ) as save_resp:
                    page.click("#smSaveDefaultBtn")
                assert save_resp.value.status == 200, (uid, width, save_resp.value.status)

                page.reload(wait_until="networkidle", timeout=20000)
                open_context_form(page)
                assert page.input_value("#smCtxGoal") == goal1, (uid, width)
                assert page.input_value("#smCtxMinutes") == mins1, (uid, width)

                # 2. Paste YouTube link in "What we remember" -> save -> reload -> verify persisted.
                page.click("#smOpenMemoryBtn")
                page.wait_for_selector("#smMemoryModalBackdrop[open]", timeout=10000)
                modal_text = page.locator("#smMemoryModalBackdrop").inner_text()
                assert "What we remember" in modal_text, (uid, width, modal_text[:200])
                assert "We read the title of each video you paste." in modal_text, (uid, width)
                assert not re.search(r"\\bmuse\\b", modal_text, re.I), (uid, width, modal_text)
                page.fill("#smYouTubeLinksInput", f"https://www.youtube.com/watch?v={{VID}}")
                with page.expect_response(
                    lambda r: "/api/v1/seller-memory/sources/youtube" in r.url and r.request.method == "POST",
                    timeout=15000,
                ) as yt_resp:
                    page.click("#smYouTubeSaveBtn")
                assert yt_resp.value.status == 200, (uid, width, yt_resp.value.status)
                page.wait_for_selector("#smYouTubeVideoList a", timeout=10000)
                page.click("#smCloseMemoryModalBtn")

                page.reload(wait_until="networkidle", timeout=20000)
                page.click("#smOpenMemoryBtn")
                page.wait_for_selector("#smYouTubeVideoList a", timeout=10000)
                yt_hrefs = page.locator("#smYouTubeVideoList a").evaluate_all(
                    "els => els.map(e => e.getAttribute('href'))"
                )
                assert f"https://www.youtube.com/watch?v={{VID}}" in yt_hrefs, (uid, width, yt_hrefs)
                page.click("#smCloseMemoryModalBtn")

                # 3. Order A: confirm profile card -> immediately edit goal -> ZERO 409!
                item_li = page.locator(f'#pfCardsGrid .pf-entry[data-entry-id="obs-item-{{uid}}"]')
                with page.expect_response(
                    lambda r: f"/api/v1/profile/entries/obs-item-{{uid}}" in r.url,
                    timeout=15000,
                ) as card_resp_a:
                    item_li.locator('[data-entry-action="accept"]').click()
                assert card_resp_a.value.status == 200, (uid, width, card_resp_a.value.status)

                open_context_form(page)
                goal2 = f"After card {{uid}} {{width}}"
                page.fill("#smCtxGoal", goal2)
                with page.expect_response(
                    lambda r: r.url.endswith("/api/v1/seller-memory") and r.request.method == "PUT",
                    timeout=15000,
                ) as goal_resp_a:
                    page.click("#smSaveDefaultBtn")
                assert goal_resp_a.value.status == 200, (uid, width, goal_resp_a.value.status)
                assert page.locator("#smConflictModalBackdrop[open]").count() == 0, (uid, width)

                page.reload(wait_until="networkidle", timeout=20000)
                open_context_form(page)
                assert page.input_value("#smCtxGoal") == goal2, (uid, width)
                assert "Confirmed" in page.locator(
                    f'#pfCardsGrid .pf-entry[data-entry-id="obs-item-{{uid}}"]'
                ).inner_text(), (uid, width)

                # 4. Order B: edit goal -> immediately confirm/edit profile card -> ZERO 409!
                goal3 = f"Before card {{uid}} {{width}}"
                page.fill("#smCtxGoal", goal3)
                with page.expect_response(
                    lambda r: r.url.endswith("/api/v1/seller-memory") and r.request.method == "PUT",
                    timeout=15000,
                ) as goal_resp_b:
                    page.click("#smSaveDefaultBtn")
                assert goal_resp_b.value.status == 200, (uid, width, goal_resp_b.value.status)

                who_li = page.locator(f'#pfCardsGrid .pf-entry[data-entry-id="obs-who-{{uid}}"]')
                with page.expect_response(
                    lambda r: f"/api/v1/profile/entries/obs-who-{{uid}}" in r.url,
                    timeout=15000,
                ) as card_resp_b:
                    who_li.locator('[data-entry-action="accept"]').click()
                assert card_resp_b.value.status == 200, (uid, width, card_resp_b.value.status)
                assert not page.locator("#pfProfileStatus.is-error").is_visible(), (uid, width)

                page.reload(wait_until="networkidle", timeout=20000)
                open_context_form(page)
                assert page.input_value("#smCtxGoal") == goal3, (uid, width)
                assert "Confirmed" in page.locator(
                    f'#pfCardsGrid .pf-entry[data-entry-id="obs-who-{{uid}}"]'
                ).inner_text(), (uid, width)

                if width == 375:
                    sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
                    assert sw <= iw + 1, (uid, width, sw, iw)
                assert not statuses_409, (uid, width, statuses_409)
                assert not errors, (uid, width, errors)
                ctx.close()
    finally:
        browser.close()
print("PROFILE_CONTEXT_SYNC_OK")
"""
    proc = subprocess.run(
        [python_bin, "-c", script], capture_output=True, text=True, timeout=360, check=False
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "PROFILE_CONTEXT_SYNC_OK" in proc.stdout
