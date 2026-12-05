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

import subprocess

import pytest

from tests.test_api_calls_per_page_e2e import _find_playwright_python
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
      '.jr-loop', '#loop-research', '#loop-create', '#loop-improve', '#loop-iterate',
      '.ms-workspace-bar', '#toggleWorkspace', '#workspaceDetail'
    ]) {{
      const el = document.querySelector(sel);
      if (visible(el)) out.hiddenViolations.push(sel + ' visible on own /');
    }}
    // The seller's context (goal, time, audience, videos) must stay reachable somewhere.
    if (!visible(document.getElementById('smContextPanel'))) {{
      out.hiddenViolations.push('#smContextPanel hidden on own / with no other home');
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
