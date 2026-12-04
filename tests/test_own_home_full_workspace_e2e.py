# ruff: noqa: E501  (embedded Playwright script)
"""The own-workspace home, full workspace included, has no sample data, dead ends or dev copy.

Nav, Dec 4, on the own home's Bid Advisor tab: "still stale content and dead sections here".
`tests/test_own_pages_no_sample_e2e.py` covered every page but `/`. This walks `/` for the same
four own accounts at 375 and 1440 px, opens "Open full workspace", clicks every visible step
tab, and collects every problem before failing:
- sample-shop terms in visible text;
- developer or model wording ("src/", ".py", "ResearchBrief", "Muse Spark", "Deterministic"...);
- visible "No data yet" filler cards;
- visible buttons that would jump to a hidden tab;
- visible empty panels (a card with a heading and nothing else).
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
  const out = {{ text: document.body.innerText || '', filler: [], deadButtons: [], emptyCards: [] }};
  document.querySelectorAll('.finding-item').forEach((el) => {{
    if (visible(el) && /No data yet/i.test(el.textContent || '')) {{
      out.filler.push((el.closest('.card')?.querySelector('.card-title')?.textContent || '?').trim());
    }}
  }});
  document.querySelectorAll('.finding-item[data-empty] .ms-do').forEach((btn) => {{
    if (visible(btn)) out.deadButtons.push('on an empty state: ' + (btn.textContent || '').trim());
  }});
  document.querySelectorAll('button.ms-do').forEach((btn) => {{
    if (!visible(btn)) return;
    const label = (btn.textContent || '').trim();
    if (/campaign pack|Ads Manager/i.test(label)) {{
      const tab = document.getElementById('tab-export');
      if (!tab || !visible(document.querySelector('.step-tab[data-tab="tab-export"]'))) {{
        out.deadButtons.push(label);
      }}
    }}
  }});
  document.querySelectorAll('#workspaceDetail .card').forEach((card) => {{
    if (!visible(card)) return;
    const title = (card.querySelector('.card-title')?.textContent || '').trim();
    const clone = card.cloneNode(true);
    clone.querySelectorAll('.card-header, script, style, [hidden]').forEach((n) => n.remove());
    const rest = (clone.innerText || clone.textContent || '').replace(/\\s+/g, ' ').trim();
    const controls = card.querySelectorAll('button, a, input, select, textarea, label[for]');
    if (!rest && controls.length === 0) out.emptyCards.push(title || '(untitled card)');
  }});
  document.querySelectorAll('#workspaceDetail table').forEach((t) => {{
    if (!visible(t)) return;
    const rows = t.querySelectorAll('tbody tr').length;
    if (rows === 0) out.emptyCards.push('table: ' + (t.querySelector('caption')?.textContent || '').trim());
  }});
  document.querySelectorAll('#workspaceDetail p, #workspaceDetail div').forEach((el) => {{
    if (el.children.length === 0 && visible(el) && !(el.textContent || '').trim()
        && el.getBoundingClientRect().height > 20 && el.id) {{
      out.emptyCards.push('empty box #' + el.id);
    }}
  }});
  return out;
}}'''

problems = []

def scan(tag, page):
    data = page.evaluate(AUDIT_JS)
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
                errors = []
                page.on("pageerror", lambda e, errs=errors: errs.append(str(e)))
                page.goto(BASE + "/", wait_until="networkidle", timeout=20000)
                page.wait_for_function(
                    "document.documentElement.dataset.museMode === 'account_own'", timeout=10000
                )
                page.wait_for_timeout(500)
                tag = f"{{uid}}@{{width}} /"
                scan(tag + " home", page)
                toggle = page.locator("#toggleWorkspace")
                if toggle.is_visible():
                    toggle.click()
                    page.wait_for_timeout(300)
                    tabs = page.locator(".step-tab")
                    for i in range(tabs.count()):
                        tab = tabs.nth(i)
                        if not tab.is_visible():
                            continue
                        name = (tab.get_attribute("data-tab") or "?")
                        tab.click()
                        page.wait_for_timeout(250)
                        scan(f"{{tag}} full workspace {{name}}", page)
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
        [python_bin, "-c", script], capture_output=True, text=True, timeout=300, check=False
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
            page.goto(BASE + "/", wait_until="networkidle", timeout=20000)
            page.wait_for_function(
                "document.documentElement.dataset.museMode === 'account_own'", timeout=10000
            )
            page.click("#toggleWorkspace")
            page.click(".step-tab[data-tab='tab-bids']")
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
