# ruff: noqa: E501  (embedded Playwright script)
"""Dec 28 fixes 9 & 10: a starter worth posting + scan accuracy.

Covers MAKE_IT_REAL_DEC28.md fixes 9 and 10 with synthetic fixture sites only (no real
seller text, no external network, no paid calls):

Fix 10 (scan accuracy):
- A founder/owner's own quote (e.g. "Jordan Rivera, Founder" or matching business name/story)
  is excluded from customer testimonials, while real client quotes (including a client who is
  "Founder at BrightLeaf") are kept.
- A sketchbook or Sketchbook Project link (sketchbookproject.com) is never classified as a
  book, and does not trigger `creator_kind = "books"`.
- Service offers listed under headings like "Ways to work together" capture the paragraph
  under each service heading as their description.
- Gallery items linking to a third-party marketplace (e.g. Fine Art America) keep the crawled
  gallery page as `source_url` and the marketplace listing as `url`.
- Home (`demo-run.js`) and Setup (`welcome.js`) agree on "art or handmade work" for `art`.

Fix 9 (starter post worth posting, E2E at 375 and 1440 px on 127.0.0.1):
- Opening uses the service description or About story sentence (never just the bare title).
- The scanned photo survives Open in Create and exports on the downloaded post.
- Instagram starter captions never put a raw URL in `#demoPreviewAction` or copied text;
  they say "(link in bio)." and display the URL separately in `#demoPreviewBioLink`.
- Third-party buyer links (e.g. Fine Art America, Calendly) are labelled with their host
  ("the fineartamerica.com link listed on your site"), never "from your own site", and
  "Read from" names the crawled page on the seller's own site.
"""

from __future__ import annotations

import asyncio
import base64
import importlib
import socket
import subprocess
import sys
import threading
import time
from copy import deepcopy
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from fastapi import HTTPException

from src.api.main import app
from src.config import get_settings
from src.services.accounts import AccountSession
from src.services.seller_profile import (
    _is_self_attributed_quote,
    scan_site_for_profile,
)
from src.utils.sitemap import HostRateLimiter
from tests.test_logged_out_demo_v2_e2e import _find_playwright_python

REPO_ROOT = Path(__file__).resolve().parents[1]

CONSULTING_PAGES: dict[str, str] = {
    "/": """<!doctype html><html><head>
      <title>Harbor Lane Advisory</title>
      <meta name="description" content="Fractional revenue systems for software teams.">
    </head><body>
      <header><a href="/services">Services</a><a href="/about">About</a></header>
      <main>
        <h1>Revenue systems for B2B software teams</h1>
        <a href="https://harborlane.test/book">Book a GTM audit</a>
        <h2>Ways to work together</h2>
        <h3>Fractional RevOps Lead</h3>
        <p>Hands-on revenue architecture aligning demand, CRM stages, and weekly forecast reviews.</p>
        <h3>Pipeline Reset</h3>
        <p>Four-week cleanup of deal stages, handoffs, and attribution dashboards.</p>
        <blockquote>"Building clean pipeline stages before hiring saves months of churn."
          <cite>Jordan Rivera, Founder</cite>
        </blockquote>
        <blockquote>"Harbor Lane rebuilt our handoff so marketing and sales finally agree."
          <cite>Priya Nair, VP Sales at OrbitStack</cite>
        </blockquote>
        <blockquote>"Clear numbers before our Series A raise."
          <cite>Samira Patel, Founder at BrightLeaf</cite>
        </blockquote>
        <blockquote>"Systems scale faster than headcount."
          <cite>Jordan Rivera, Harbor Lane Advisory</cite>
        </blockquote>
      </main>
      <footer><a href="https://www.linkedin.com/company/harborlane">LinkedIn</a></footer>
    </body></html>""",
    "/about": """<!doctype html><html><head><title>About | Harbor Lane Advisory</title></head><body>
      <main>
        <h1>About Jordan Rivera</h1>
        <p>I spent ten years building revenue operations for software teams before starting Harbor Lane Advisory. Today I help small B2B teams turn messy pipelines into clear forecasts.</p>
      </main>
    </body></html>""",
}

# Services site whose service headings have NO paragraphs under them -> starter falls back to About.
CONSULTING_BARE_PAGES: dict[str, str] = {
    "/": """<!doctype html><html><head>
      <title>Signal Pier Consulting</title>
    </head><body>
      <header><a href="/about">About</a></header>
      <main>
        <h1>Go-to-market systems for B2B startups</h1>
        <a href="https://signalpier.test/book">Book a GTM audit</a>
        <h2>Ways to work together</h2>
        <h3>Fractional Growth Lead</h3>
        <h3>Advisory Retainer</h3>
      </main>
      <footer><a href="https://www.linkedin.com/company/signalpier">LinkedIn</a></footer>
    </body></html>""",
    "/about": """<!doctype html><html><head><title>About | Signal Pier Consulting</title></head><body>
      <main>
        <h1>About Signal Pier</h1>
        <p>I help early software founders build repeatable demand before hiring a full sales team. Every engagement starts with real buyer interviews.</p>
      </main>
    </body></html>""",
}

ART_GALLERY_PAGES: dict[str, str] = {
    "/": """<!doctype html><html><head>
      <title>Marigold Canvas Studio</title>
      <meta name="description" content="Original acrylic paintings and functional art.">
    </head><body>
      <header><a href="/gallery">Gallery</a><a href="/about">About</a></header>
      <main>
        <h1>Marigold Canvas Studio</h1>
        <p>Original acrylic paintings and hand-painted furniture from our studio.</p>
      </main>
      <footer><a href="https://instagram.com/marigoldcanvas">Instagram</a></footer>
    </body></html>""",
    "/gallery": """<!doctype html><html><head><title>Gallery | Marigold Canvas Studio</title></head><body>
      <main>
        <h1>Gallery</h1>
        <figure class="artwork-card">
          <a href="https://fineartamerica.com/featured/golden-cypress-marigold.html">
            <img src="https://marigoldcanvas.test/img/golden-cypress.jpg" width="600" height="750" alt="Golden Cypress acrylic on canvas 24x36">
          </a>
          <figcaption>Golden Cypress acrylic on canvas 24x36</figcaption>
        </figure>
        <figure class="artwork-card">
          <a href="https://www.sketchbookproject.com/library/S12345">
            <img src="https://marigoldcanvas.test/img/sketchbook.jpg" width="600" height="750" alt="Brooklyn Art Library Volume 4">
          </a>
          <figcaption>Brooklyn Art Library Volume 4</figcaption>
        </figure>
        <figure class="artwork-card">
          <a href="https://marigoldcanvas.test/gallery/field-sketchbook">
            <img src="https://marigoldcanvas.test/img/field-sketch.jpg" width="600" height="750" alt="Coastal Sketchbook paperback studies">
          </a>
          <figcaption>Coastal Sketchbook paperback studies</figcaption>
        </figure>
      </main>
    </body></html>""",
    "/about": """<!doctype html><html><head><title>About | Marigold Canvas Studio</title></head><body>
      <main>
        <h1>About the Artist</h1>
        <p>I paint bold acrylic scenes inspired by coastal cedar forests and heirloom textiles. Every canvas is painted by hand in small series.</p>
      </main>
    </body></html>""",
}


def _mock_scan(pages: dict[str, str], url: str) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path or "/"
        if path in pages:
            return httpx.Response(200, text=pages[path], headers={"content-type": "text/html"})
        if path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(404, text="not found")

    async def resolver(_host: str) -> list[str]:
        return ["93.184.216.34"]

    async def run() -> Any:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await scan_site_for_profile(
                url,
                http_client=client,
                resolver=resolver,
                rate_limiter=HostRateLimiter(min_interval_seconds=0.0),
            )

    return asyncio.run(run())


# ---------- Fix 10: Scan accuracy unit tests ----------


def test_self_attributed_quote_excludes_founder_and_keeps_clients() -> None:
    assert _is_self_attributed_quote(
        "Jordan Rivera, Founder",
        business_name="Harbor Lane Advisory",
        primary_url="https://harborlane.test",
        story_text="",
        root_title="Harbor Lane Advisory",
    )
    assert _is_self_attributed_quote(
        "Jordan Rivera, Harbor Lane Advisory",
        business_name="Harbor Lane Advisory",
        primary_url="https://harborlane.test",
        story_text="",
        root_title="Harbor Lane Advisory",
    )
    assert _is_self_attributed_quote(
        "Jordan Rivera",
        business_name="Harbor Lane Advisory",
        primary_url="https://harborlane.test",
        story_text="Jordan Rivera is the managing partner of Harbor Lane.",
        root_title="Harbor Lane Advisory",
    )
    # Real client quotes MUST stay, including a client who is a founder at another company.
    assert not _is_self_attributed_quote(
        "Samira Patel, Founder at BrightLeaf",
        business_name="Harbor Lane Advisory",
        primary_url="https://harborlane.test",
        story_text="Jordan Rivera started Harbor Lane.",
        root_title="Harbor Lane Advisory",
    )
    assert not _is_self_attributed_quote(
        "Devon R., Portland",
        business_name="Cedar Ridge Prints",
        primary_url="https://cedarridge.test",
        story_text="",
        root_title="Cedar Ridge Prints",
    )


def test_consulting_scan_drops_founder_quote_and_captures_service_descriptions() -> None:
    scan = _mock_scan(CONSULTING_PAGES, "https://harborlane.test/")
    assert scan.creator_kind == "services"
    authors = [t["author"] for t in scan.testimonials]
    assert "Priya Nair, VP Sales at OrbitStack" in authors
    assert "Samira Patel, Founder at BrightLeaf" in authors
    assert all("Jordan Rivera" not in a for a in authors), authors

    by_title = {item["title"]: item for item in scan.discovered_items}
    assert "Fractional RevOps Lead" in by_title
    assert "demand, CRM stages" in (by_title["Fractional RevOps Lead"]["description"] or "")


def test_art_scan_sketchbook_not_book_and_gallery_keeps_crawled_source_url() -> None:
    scan = _mock_scan(ART_GALLERY_PAGES, "https://marigoldcanvas.test/")
    assert scan.creator_kind == "art", scan.creator_kind
    for item in scan.discovered_items:
        assert str(item.get("schema_type") or "").lower() != "book", item

    entries = scan.proposed_entries
    assert not any(e.key.startswith("books.") for e in entries), [e.key for e in entries]
    cypress = next(e for e in entries if "Golden Cypress" in (e.title or ""))
    # Buyer link points to Fine Art America; source_url points to the crawled gallery page.
    assert cypress.url == "https://fineartamerica.com/featured/golden-cypress-marigold.html"
    assert cypress.source_url == "https://marigoldcanvas.test/gallery"
    assert cypress.image == "https://marigoldcanvas.test/img/golden-cypress.jpg"


def test_home_and_setup_static_assets_and_kind_wording_agree() -> None:
    demo_js = (REPO_ROOT / "src/api/static/demo-run.js").read_text(encoding="utf-8")
    welcome_js = (REPO_ROOT / "src/api/static/welcome.js").read_text(encoding="utf-8")
    index_html = (REPO_ROOT / "src/api/static/index.html").read_text(encoding="utf-8")
    welcome_html = (REPO_ROOT / "src/api/static/welcome.html").read_text(encoding="utf-8")

    assert "art: 'art or handmade work'" in demo_js
    assert "art: 'art or handmade work'" in welcome_js
    assert "/static/demo-run.js?v=20261228-ss1" in index_html
    assert "/static/demo-run.css?v=20261228-ss1" in index_html
    assert "/static/welcome.js?v=20270101-count1" in index_html
    assert "/static/welcome.js?v=20270101-count1" in welcome_html
    assert "\u2014" not in demo_js


# ---------- Fix 9 & 10: Playwright E2E on 127.0.0.1 at 375 and 1440 px ----------


def test_starter_post_worth_posting_and_home_setup_kind_agree_e2e() -> None:
    pw_py = _find_playwright_python()
    if pw_py is None:
        pytest.skip("Playwright Python runtime unavailable")

    site_map = {
        "marigoldcanvas.test": ART_GALLERY_PAGES,
        "harborlane.test": CONSULTING_PAGES,
        "signalpier.test": CONSULTING_BARE_PAGES,
    }
    # Two opaque red pixels per row. The canvas check below catches lost or blocked photos.
    tiny_png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAEElEQVR4nGP4z8AARAwQCgAf7gP9i18U1AAAAABJRU5ErkJggg=="
    )

    with pytest.MonkeyPatch.context() as mp:
        store = {
            "owner_id": "u-fix9",
            "version": 1,
            "document": {
                "onboarding": {},
                "preferences": {"memory_entries": []},
                "voice_profile": {},
            },
        }
        session = AccountSession(
            user_id="u-fix9",
            email="u-fix9@example.test",
            email_verified=True,
            access_token="tok",
            session_id=None,
        )

        async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = False):
            if request.cookies.get("muse_e2e_user") == "u-fix9":
                return session
            if require_verified:
                raise HTTPException(401, "Sign in required")
            return None

        async def fake_load(_acc: AccountSession) -> dict[str, Any]:
            return deepcopy(store)

        async def fake_save(
            _acc: AccountSession, doc: dict[str, Any], **_kw: Any
        ) -> dict[str, Any]:
            store["document"] = deepcopy(doc)
            store["version"] += 1
            return deepcopy(store)

        async def fake_snapshot(acc: AccountSession | None) -> dict[str, Any]:
            if acc is None:
                return {"configured": True, "user": None, "usage": None, "live_available": False}
            return {
                "configured": True,
                "user": {"id": acc.user_id, "email": acc.email, "email_verified": True},
                "usage": {"plan": "trial", "used": 0, "limit": 3, "remaining": 3},
                "runs_remaining": 3,
                "live_available": True,
            }

        async def fake_scan(url: str, **kwargs: Any) -> Any:
            host = (httpx.URL(url).host or "").removeprefix("www.")
            pages = site_map[host]

            def handler(request: httpx.Request) -> httpx.Response:
                p = request.url.path or "/"
                if p in pages:
                    return httpx.Response(200, text=pages[p], headers={"content-type": "text/html"})
                if p == "/robots.txt":
                    return httpx.Response(200, text="User-agent: *\nAllow: /\n")
                return httpx.Response(404, text="not found")

            async def resolver(_h: str) -> list[str]:
                return ["93.184.216.34"]

            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
                return await scan_site_for_profile(
                    url,
                    http_client=c,
                    resolver=resolver,
                    rate_limiter=HostRateLimiter(min_interval_seconds=0.0),
                    **kwargs,
                )

        from tests.setup_ledger_fixture import install_setup_ledger

        install_setup_ledger(mp)
        mp.setenv("DEMO_MODE", "true")
        mp.setenv("ACCOUNTS_REQUIRED", "true")
        mp.setenv("RESEARCH_RUN_LIVE", "false")
        mp.setenv("META_MODEL_API_KEY", "")
        mp.setenv("DEMO_KEY", "")
        get_settings.cache_clear()

        fakes = {
            "resolve_account": fake_resolve,
            "load_workspace": fake_load,
            "save_workspace": fake_save,
            "snapshot": fake_snapshot,
        }
        names = {n for n in sys.modules if n.startswith("src.api.")} | {
            "src.services.accounts",
            "src.services.daily_brief",
        }
        for name in sorted(names):
            mod = importlib.import_module(name)
            for attr, fn in fakes.items():
                if hasattr(mod, attr):
                    mp.setattr(mod, attr, fn)
        mp.setattr("src.api.profile.reserve_scan_crawls", lambda *_a, **_k: None)
        mp.setattr("src.api.profile.scan_site_for_profile", fake_scan)

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        for _ in range(100):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                    break
            except OSError:
                time.sleep(0.05)

        base = f"http://127.0.0.1:{port}"
        script = f"""
import base64, json
from playwright.sync_api import sync_playwright

BASE = {base!r}
PNG_BYTES = base64.b64decode({base64.b64encode(tiny_png).decode("ascii")!r})

def no_overflow(page, label, w):
    ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
    assert ov <= 2, f"Overflow on {{label}}@{{w}}: {{ov}}px"

def save_and_review(ctx, page):
    page.evaluate("() => {{ const a = window.museAccount; if (a) window.museAccount = Object.assign({{}}, a, {{ open: () => {{}} }}); }}")
    page.click("#demoSaveStarterBtn")
    handoff = page.evaluate("() => JSON.parse(localStorage.getItem('muse.signup_handoff.v1'))")

    ctx.add_cookies([{{"name": "muse_e2e_user", "value": "u-fix9", "url": BASE}}])
    page.goto(BASE + "/welcome", wait_until="networkidle")
    page.wait_for_selector("#wkStarterYes", timeout=15000)
    page.click("#wkStarterYes")
    page.wait_for_selector("#wkStarterPanel[data-state=review]", timeout=10000)
    return handoff

def open_in_create(page):
    page.add_init_script('''
        window.__copied = [];
        Object.defineProperty(navigator, 'clipboard', {{value: {{writeText: async text => window.__copied.push(text)}}}});
        localStorage.setItem('muse.autoimport.tried.v1:u-fix9', 'today,create');
    ''')
    requests = []
    page.on("request", lambda req: requests.append(req))
    assert page.get_attribute("#wkStarterOpenCreate", "href") == "/today?from=starter"
    page.click("#wkStarterOpenCreate")
    page.wait_for_function("() => window.museDailySnapshot?.().source === 'From your starter post'")
    assert page.url == BASE + "/today", page.url
    return requests

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for width in (375, 1440):
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            # Serve the synthetic scanned photo inline so the <img> loads cleanly offline.
            page.route(
                "https://marigoldcanvas.test/img/*",
                lambda r: r.fulfill(status=200, body=PNG_BYTES, content_type="image/png", headers={{"Access-Control-Allow-Origin": "*"}}),
            )
            page.route(
                lambda u: u.startswith("http") and not u.startswith(BASE) and not u.startswith("https://marigoldcanvas.test/img/"),
                lambda r: r.abort(),
            )

            # 1. ART GALLERY WITH THIRD-PARTY FINE ART AMERICA LINK + PHOTO + INSTAGRAM
            page.goto(BASE + "/", wait_until="networkidle")
            page.fill("#demoShopUrlInput", "https://marigoldcanvas.test/")
            page.click("#demoRunBtn")
            page.wait_for_selector("#demoPreviewCard", timeout=15000)

            assert "art or handmade work" in page.inner_text("#demoKindGuess")
            # Opening includes About text, not just the bare title.
            opening = page.input_value("#demoPreviewOpening")
            assert opening.startswith("Golden Cypress acrylic on canvas 24x36."), opening
            assert "coastal cedar forests" in opening, opening
            assert page.is_hidden("#demoOpeningHint")

            # Scanned photo is shown.
            assert page.is_visible("#demoPreviewPhotoWrap")
            assert page.get_attribute("#demoPreviewPhotoImg", "src") == "https://marigoldcanvas.test/img/golden-cypress.jpg"

            # Instagram caption has NO raw URL; link goes in bio note.
            action_text = page.inner_text("#demoPreviewAction").strip()
            assert action_text == "See Golden Cypress acrylic on canvas 24x36 (link in bio).", action_text
            assert "fineartamerica.com" not in action_text
            bio_text = page.inner_text("#demoPreviewBioLink").strip()
            assert "Link for your bio:" in bio_text and "fineartamerica.com" in bio_text, bio_text

            # Honest source labels: Fine Art America is NOT "your own site", and Read from is marigoldcanvas.test/gallery.
            why = page.inner_text("#demoPreviewWhy")
            assert "your own site" not in why, why
            assert "fineartamerica.com link listed on your site" in why, why
            source_text = page.inner_text("#demoPreviewSource")
            assert "marigoldcanvas.test/gallery" in source_text, source_text
            assert "fineartamerica.com" not in source_text, source_text
            no_overflow(page, "art starter", width)

            # The visitor adds words the scanned profile and its recommendations never saw.
            private_edit = "I painted this for a winter studio afternoon."
            page.fill("#demoPreviewOpening", opening + " " + private_edit)
            # Save starter and verify photo_url + Instagram caption in /welcome.
            handoff = save_and_review(ctx, page)
            assert handoff["starter"]["photo_url"] == "https://marigoldcanvas.test/img/golden-cypress.jpg"
            wk_post = page.inner_text("#wkStarterPost")
            assert private_edit in wk_post
            assert "(link in bio)." in wk_post and "fineartamerica.com" not in wk_post, wk_post
            assert "Link for your bio" in page.inner_text("#wkStarterPanel")
            page.fill("#wkWorkLink", "https://marigoldcanvas.test/")
            page.click("#wkReadPagesBtn")
            page.wait_for_selector("#wkScreenGaps:not([hidden]), #wkScreenProfile:not([hidden])", timeout=15000)
            if page.locator("#wkScreenGaps").is_visible():
                assert "art or handmade work" in page.inner_text("#wkGapsKindGuess")
                page.click("#wkGapsSkipBtn")
                page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=10000)
            assert "art or handmade work" in page.inner_text("#wkKindGuess")
            no_overflow(page, "welcome art", width)

            # Take the actual owner-scoped link. Keep the customer destination separate on IG.
            requests = open_in_create(page)
            assert page.get_attribute("#destinationLink", "href") == handoff["starter"]["action"]["url"]
            hook, caption = page.input_value("#postHook"), page.input_value("#postCaption")
            assert caption.endswith(action_text) and "http" not in caption, caption
            assert " ".join((hook + " " + caption).split()) == " ".join(wk_post.split())
            assert page.is_hidden("#noPhoto")
            page.wait_for_function("() => document.querySelector('#postCanvas').getContext('2d').getImageData(540, 540, 1, 1).data.join(',') === '255,0,0,255'")
            page.check("#reviewed")
            with page.expect_download(timeout=10000) as download:
                page.click("#getPost")
            assert download.value.suggested_filename.endswith(".png") and not download.value.failure()
            page.wait_for_function("() => window.__copied.length === 1")
            assert page.evaluate("() => window.__copied[0]") == hook + "\\n\\n" + caption
            photos = [r for r in requests if r.url == handoff["starter"]["photo_url"]]
            assert photos and all(r.headers.get("origin") == BASE and "referer" not in r.headers for r in photos)
            for r in requests:
                assert private_edit not in (r.post_data or "") and "afternoon" not in r.url
                assert handoff["starter"]["flow_id"] not in r.url + (r.post_data or "")
            no_overflow(page, "create art", width)
            page.fill("#postCaption", "My edited caption (link in bio).")
            page.goto(BASE + "/today?from=starter", wait_until="networkidle")
            assert page.input_value("#postCaption") == "My edited caption (link in bio)."
            assert page.is_hidden("#noPhoto")
            assert not errors, errors
            ctx.close()

            # 2. CONSULTING SITE (with service description AND bare-headings About fallback)
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.route(lambda u: u.startswith("http") and not u.startswith(BASE), lambda r: r.abort())

            page.goto(BASE + "/", wait_until="networkidle")
            page.fill("#demoShopUrlInput", "https://harborlane.test/")
            page.click("#demoRunBtn")
            page.wait_for_selector("#demoPreviewCard", timeout=15000)
            svc_opening = page.input_value("#demoPreviewOpening")
            assert "Fractional RevOps Lead" in svc_opening and "demand, CRM stages" in svc_opening, svc_opening
            assert page.is_hidden("#demoPreviewPhotoWrap")
            assert "harborlane.test/book" in page.inner_text("#demoPreviewAction")
            assert "from your own site" in page.inner_text("#demoPreviewWhy")
            no_overflow(page, "consulting starter", width)

            # Same path with a booking link. Keep it in the LinkedIn caption exactly once.
            service = save_and_review(ctx, page)["starter"]
            assert service["channel"] == "linkedin"
            booking = service["action"]["url"]
            assert "harborlane.test/book" in booking
            open_in_create(page)
            assert page.get_attribute("#destinationLink", "href") == booking
            assert page.input_value("#postCaption").count(booking) == 1
            page.check("#reviewed")
            page.click("#copyOnly")
            page.wait_for_function("() => window.__copied.length === 1")
            copied = page.evaluate("() => window.__copied[0]")
            assert copied.count(booking) == 1 and "link in bio" not in copied
            ctx.clear_cookies()

            page.goto(BASE + "/", wait_until="networkidle")
            page.fill("#demoShopUrlInput", "https://signalpier.test/")
            page.click("#demoRunBtn")
            page.wait_for_selector("#demoPreviewCard", timeout=15000)
            bare_opening = page.input_value("#demoPreviewOpening")
            assert "Fractional Growth Lead." in bare_opening and "repeatable demand" in bare_opening, bare_opening
            assert page.is_hidden("#demoOpeningHint")
            no_overflow(page, "consulting about fallback", width)
            assert errors == [], errors
            ctx.close()
    finally:
        browser.close()
print("FIX9_10_E2E_OK")
"""
        try:
            proc = subprocess.run(
                [pw_py, "-c", script],
                capture_output=True,
                text=True,
                check=False,
                timeout=240,
            )
            assert proc.returncode == 0, (
                f"STDOUT:\n{proc.stdout[-4000:]}\nSTDERR:\n{proc.stderr[-4000:]}"
            )
            assert "FIX9_10_E2E_OK" in proc.stdout
        finally:
            server.should_exit = True
            thread.join(timeout=3)
    get_settings.cache_clear()
