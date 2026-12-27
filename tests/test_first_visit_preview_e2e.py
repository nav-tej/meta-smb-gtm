# ruff: noqa: E501
"""Dec 22 first visit: the visitor's own post before sign-up, kept through verification.

Brief: docs/launch/claude-muse-first-visit-dec22.md. A real free scan (fixture sites, offline)
feeds one editable post built only from what the scan returned or the visitor typed. "Save my
post" keeps it in muse.signup_handoff.v1; setup (welcome.js) reopens it for the owner it names,
asks first when it names nobody, and never shows it to another account. Once it is theirs, setup
reads the site it came from instead of asking for the link again (Dec 27).

Covers: artist, author and consultant at 375 and 1440 px; research off, on and unknown; a weak
scan, a 429, a blocked link and a typed social link (kept since Dec 26: the visitor chose it);
edit, verify, resume and reload twice; wrong owner, expired note, discard, a newer starter kept,
analytics opt-out and the sample path.
"""

from __future__ import annotations

import importlib
import socket
import subprocess
import sys
import textwrap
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
from tests.test_logged_out_demo_v2_e2e import _find_playwright_python

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "profile_sites"
SHOT_DIR = REPO_ROOT / "outputs" / "first_visit_preview_e2e"
SITES = {
    "artshop.example": "art_shop",
    "author.example": "author",
    "consultant.example": "consultant",
    "sparse.example": "sparse_site",
}
OWNERS = ("fv-owner-a", "fv-owner-b")


@pytest.fixture(scope="module")
def fv_server() -> Any:
    with pytest.MonkeyPatch.context() as mp:
        stores: dict[str, dict[str, Any]] = {
            uid: {
                "owner_id": uid,
                "version": 1,
                "document": {
                    "onboarding": {},
                    "preferences": {"memory_entries": []},
                    "voice_profile": {},
                },
            }
            for uid in OWNERS
        }
        sessions = {
            uid: AccountSession(
                user_id=uid,
                email=f"{uid}@example.test",
                email_verified=True,
                access_token="tok",
                session_id=None,
            )
            for uid in OWNERS
        }
        bag: dict[str, Any] = {"force_429_detail": None, "market_calls": 0, "site": "art_shop"}

        async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = False):
            uid = request.cookies.get("muse_e2e_user")
            if uid in sessions:
                return sessions[uid]
            if require_verified:
                raise HTTPException(401, "Sign in required")
            return None

        async def fake_load(acc: AccountSession) -> dict[str, Any]:
            return deepcopy(stores[acc.user_id])

        async def fake_save(
            acc: AccountSession, doc: dict[str, Any], expected_version=None, expected_owner=None
        ):
            slot = stores[acc.user_id]
            if expected_version is not None and int(expected_version) != int(slot["version"]):
                raise HTTPException(409, "Workspace version conflict")
            slot["document"] = deepcopy(doc)
            slot["version"] = int(slot["version"]) + 1
            return deepcopy(slot)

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

        def fake_reserve(*_args: Any, **_kwargs: Any) -> None:
            if bag["force_429_detail"]:
                raise HTTPException(429, bag["force_429_detail"])

        def transport(request: httpx.Request) -> httpx.Response:
            base = FIXTURES / bag["site"]
            path = (request.url.path or "/").strip("/")
            candidates = (
                [base / "index.html"]
                if not path
                else [base / path, base / f"{path}.html", base / path / "index.html"]
            )
            for candidate in candidates:
                if candidate.is_file():
                    kind = "application/xml" if candidate.suffix == ".xml" else "text/html"
                    return httpx.Response(
                        200,
                        text=candidate.read_text(encoding="utf-8"),
                        headers={"content-type": kind},
                    )
            return httpx.Response(404, text="not found")

        from src.services import seller_profile as _sp
        from src.utils.sitemap import HostRateLimiter

        real_scan = _sp.scan_site_for_profile

        async def resolver(_host: str) -> list[str]:
            return ["93.184.216.34"]

        async def fake_scan(url: str, **kwargs: Any) -> Any:
            bag["site"] = SITES.get(httpx.URL(url).host, "sparse_site")
            async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
                return await real_scan(
                    url,
                    http_client=client,
                    resolver=resolver,
                    rate_limiter=HostRateLimiter(min_interval_seconds=0.0),
                    **kwargs,
                )

        async def fake_market(*_args: Any, **_kwargs: Any) -> Any:
            bag["market_calls"] += 1
            raise HTTPException(503, "No research in this test")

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
        # Create's own brief reads the workspace through the service (the starter's "Open in Create").
        names = {name for name in sys.modules if name.startswith("src.api.")} | {
            "src.services.accounts",
            "src.services.daily_brief",
        }
        for name in sorted(names):
            module = importlib.import_module(name)
            for attr, fn in fakes.items():
                if hasattr(module, attr):
                    mp.setattr(module, attr, fn)
        mp.setattr("src.api.profile.reserve_scan_crawls", fake_reserve)
        mp.setattr("src.api.profile.scan_site_for_profile", fake_scan)
        mp.setattr("src.api.setup_steps.run_market_research", fake_market)

        def set_research(on: bool) -> None:
            mp.setenv("RESEARCH_RUN_LIVE", "true" if on else "false")
            get_settings.cache_clear()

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
        yield {"url": f"http://127.0.0.1:{port}", "bag": bag, "set_research": set_research}
        server.should_exit = True
        thread.join(timeout=5)
    get_settings.cache_clear()


COMMON = textwrap.dedent(
    """
    import json, sys
    from playwright.sync_api import sync_playwright

    base = sys.argv[1]
    shot_dir = sys.argv[2]
    TRACK = (
        "window.__ev = [];"
        "window.museTrack = (name, props) => { window.__ev.push([name, props || {}]); };"
        "Object.defineProperty(navigator, 'clipboard', { value: { writeText: async () => {} }, configurable: true });"
    )
    CAPTURE_SIGNUP = (
        "() => { window.__signup = []; const a = window.museAccount;"
        " if (a) window.museAccount = Object.assign({}, a, { open: (mode, msg) => window.__signup.push([mode, msg]) }); }"
    )

    def new_page(browser, width=1280, height=900, user=None, track=True):
        ctx = browser.new_context(viewport={"width": width, "height": height})
        if user:
            ctx.add_cookies([{"name": "muse_e2e_user", "value": user, "url": base}])
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        # A refused request also logs "Failed to load resource"; the response itself is checked below.
        page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" and not m.text.startswith("Failed to load resource") else None)
        page.on("response", lambda r: errors.append(f"server error {r.status}: {r.request.method} {r.url}") if r.status >= 500 and "/api/v1/setup/" not in r.url else None)
        if track:
            page.add_init_script(TRACK)
        return ctx, page, errors

    def scan(page, url):
        page.goto(base + "/", wait_until="networkidle")
        page.fill("#demoShopUrlInput", url)
        page.click("#demoRunBtn")
        page.wait_for_selector("#demoPreviewCard", timeout=15000)
        page.evaluate(CAPTURE_SIGNUP)

    def events(page, name):
        return [e for e in page.evaluate("() => window.__ev || []") if e[0] == name]

    def no_overflow(page):
        return not page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
    """
)


def _run(pw_py: str, body: str, base: str, timeout: int = 180) -> None:
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [pw_py, "-c", COMMON + textwrap.dedent(body), base, str(SHOT_DIR)],
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"


def test_three_creators_see_their_own_post_before_sign_up(fv_server: dict[str, Any]) -> None:
    pw_py = _find_playwright_python()
    if pw_py is None:
        pytest.skip("Playwright Python runtime unavailable")
    fv_server["set_research"](False)
    _run(
        pw_py,
        """
        CASES = [
            ("https://artshop.example/", "art", "Misty Harbor Archival Print", "archival pigment",
             ["A sale", "A message from a buyer"], "See Misty Harbor Archival Print", "artshop.example/products/misty-harbor-print"),
            ("https://author.example/", "books", "Lanterns at Low Tide", "lighthouse keeper",
             ["New subscribers", "Book sales"], "See Lanterns at Low Tide", "author.example/books/lanterns-at-low-tide"),
            ("https://consultant.example/", "services", "Two-Week Operations Audit", "project handoffs",
             ["A qualified reply", "A booked call"], "Book a discovery call", "calendly.com/northstar-ops/intro-call"),
        ]
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for url, kind, title, words, goals, action, link in CASES:
                for width, height in ((375, 812), (1440, 900)):
                    ctx, page, errors = new_page(browser, width, height)
                    scan(page, url)
                    card = page.locator("#demoPreviewCard")
                    assert card.get_attribute("data-research") == "off"
                    assert page.input_value("#demoOfferTitle") == title
                    opening = page.input_value("#demoPreviewOpening")
                    assert opening.startswith(title) and words in opening, opening
                    labels = [t.strip() for t in page.locator("#demoGoalStep .demo-goal-chip").all_inner_texts()]
                    assert labels == goals, labels
                    action_text = page.inner_text("#demoPreviewAction")
                    assert action_text.startswith(action) and link in action_text, action_text
                    assert url.split("/")[2] in page.inner_text("#demoPreviewSource"), page.inner_text("#demoPreviewSource")
                    assert page.inner_text("#demoPreviewWhy").startswith(title), page.inner_text("#demoPreviewWhy")
                    text = card.inner_text()
                    for banned in ("Muse", "\\u2014", "[", "Sample shop", "Art of Sarabjit", "3 posts", "three posts", "Available now"):
                        assert banned not in text, (banned, kind, width)
                    promise = page.inner_text("#demoStarterPromise")
                    assert "setup reopens this post" in promise and "similar businesses" not in promise, promise
                    box = page.locator("#demoSaveStarterBtn").bounding_box()
                    assert box and box["height"] >= 44, box
                    assert no_overflow(page), (kind, width)
                    shown = events(page, "guest_preview_shown")
                    assert shown == [["guest_preview_shown", {"page": "home", "kind": kind, "research": "off", "source": "scan"}]], shown
                    card.scroll_into_view_if_needed()
                    page.screenshot(path=f"{shot_dir}/preview-{kind}-{width}.png", full_page=False)
                    assert not errors, errors
                    ctx.close()

            # The author's other goal uses the site's own newsletter page, and a post for new
            # subscribers is not aimed at the newsletter itself.
            ctx, page, errors = new_page(browser)
            scan(page, "https://author.example/")
            page.check("#demoGoal_subscribers")
            assert page.inner_text("#demoPreviewAction").startswith("Join my newsletter: author.example/newsletter")
            assert page.input_value("#demoChannelSelect") == ""
            assert page.inner_text("#demoChannelNote") == "Pick where you will post this."
            assert not errors, errors
            ctx.close()
            browser.close()
        """,
        fv_server["url"],
    )


def test_research_promise_matches_the_flag_on_off_and_unknown(fv_server: dict[str, Any]) -> None:
    pw_py = _find_playwright_python()
    if pw_py is None:
        pytest.skip("Playwright Python runtime unavailable")
    bag = fv_server["bag"]
    calls_before = bag["market_calls"]
    for state in ("on", "off", "unknown"):
        fv_server["set_research"](state == "on")
        _run(
            pw_py,
            f"""
            STATE = {state!r}
            with sync_playwright() as p:
                browser = p.chromium.launch()
                ctx, page, errors = new_page(browser)
                if STATE == "unknown":
                    def drop_flag(route):
                        response = route.fetch()
                        body = response.json()
                        body.pop("research_run", None)
                        route.fulfill(response=response, json=body)
                    page.route("**/api/v1/profile/scan", drop_flag)
                scan(page, "https://consultant.example/")
                assert page.get_attribute("#demoPreviewCard", "data-research") == STATE
                promise = page.inner_text("#demoStarterPromise")
                if STATE == "on":
                    assert "similar businesses" in promise and "we ask before running it" in promise, promise
                else:
                    assert "similar businesses" not in promise and "research" not in promise.lower(), promise
                page.click("#demoSaveStarterBtn")
                signup = page.evaluate("() => window.__signup")
                assert len(signup) == 1 and signup[0][0] == "signup", signup
                message = signup[0][1]
                assert "starter post" in message, message
                assert ("research" in message) == (STATE == "on"), message
                assert "3 posts" not in message and "similar businesses, who buys" not in message
                handoff = page.evaluate("() => JSON.parse(localStorage.getItem('muse.signup_handoff.v1'))")
                assert handoff["from"] == "home_starter" and handoff["want_research"] is False
                assert handoff["starter"]["research"] == STATE
                assert not errors, errors
                browser.close()
            """,
            fv_server["url"],
        )
    fv_server["set_research"](False)
    assert bag["market_calls"] == calls_before, "No research may run before the seller says so"


def test_weak_scan_429_blocked_link_and_typed_social_links_recover_honestly(
    fv_server: dict[str, Any],
) -> None:
    pw_py = _find_playwright_python()
    if pw_py is None:
        pytest.skip("Playwright Python runtime unavailable")
    fv_server["set_research"](False)
    bag = fv_server["bag"]
    _run(
        pw_py,
        """
        with sync_playwright() as p:
            browser = p.chromium.launch()

            # A weak scan asks for the offer, then for the buyer's link, and never fills either in.
            ctx, page, errors = new_page(browser, 375, 812)
            scan(page, "https://sparse.example/")
            assert page.is_visible("#demoNoOfferNote")
            assert page.is_visible("#demoPostEmpty") and not page.is_visible("#demoPostBody")
            page.fill("#demoOfferTitle", "Hand-thrown mugs")
            assert page.is_visible("#demoPostBody")
            assert page.input_value("#demoPreviewOpening") == "Hand-thrown mugs."
            assert page.inner_text("#demoOfferSource") == "Your words."
            assert page.is_visible("#demoOpeningHint")
            page.click("#demoSaveStarterBtn")
            assert "Add the link buyers should use" in page.inner_text("#demoSaveError")
            assert page.is_visible("#demoLinkBox")
            assert page.evaluate("() => window.__signup.length") == 0
            # An address buyers can't open is still refused.
            for bad in ("http://localhost:3000/shop", "https://192.168.1.20/shop", "pinecone"):
                page.fill("#demoPreviewLinkInput", bad)
                page.click("#demoUseLinkBtn")
                assert "does not look right" in page.inner_text("#demoLinkError"), bad
                assert page.inner_text("#demoPreviewAction").startswith("Add the link buyers should use"), bad
            # Dec 26: the visitor's own social page is kept, and the post ends with it.
            page.fill("#demoPreviewLinkInput", "instagram.com/someartist")
            page.click("#demoUseLinkBtn")
            assert page.is_hidden("#demoLinkError")
            assert page.inner_text("#demoPreviewAction") == "See it here: instagram.com/someartist"
            assert page.get_attribute("#demoPreviewAction a", "href") == "https://instagram.com/someartist"
            assert "the link you added" in page.inner_text("#demoPreviewWhy")
            assert no_overflow(page)
            page.screenshot(path=f"{shot_dir}/weak-scan-375.png")
            page.click("#demoSaveStarterBtn")
            assert page.evaluate("() => window.__signup.length") == 1
            saved = page.evaluate("() => JSON.parse(localStorage.getItem('muse.signup_handoff.v1'))")
            assert saved["starter"]["action"] == {"kind": "link", "label": "See it here", "url": "https://instagram.com/someartist", "from": "you"}, saved["starter"]
            assert not errors, errors
            ctx.close()

            # A typed event page is kept over the site's own link; a bad address is refused; a
            # reply works.
            ctx, page, errors = new_page(browser)
            scan(page, "https://consultant.example/")
            page.click("#demoChangeLinkBtn")
            page.fill("#demoPreviewLinkInput", "not a link")
            page.press("#demoPreviewLinkInput", "Enter")
            assert "does not look right" in page.inner_text("#demoLinkError")
            assert page.inner_text("#demoPreviewAction").startswith("Book a discovery call")
            page.fill("#demoPreviewLinkInput", "https://www.meetup.com/ops-leaders")
            page.press("#demoPreviewLinkInput", "Enter")
            assert page.is_hidden("#demoLinkError")
            assert page.inner_text("#demoPreviewAction") == "Book a call: meetup.com/ops-leaders"
            page.click("#demoChangeLinkBtn")
            page.click("#demoUseReplyBtn")
            assert page.inner_text("#demoPreviewAction").startswith("Reply or send me a message")
            assert "asks for a reply" in page.inner_text("#demoPreviewWhy")
            assert not errors, errors
            ctx.close()

            # A blocked link reads nothing and asks for the offer in the visitor's words.
            ctx, page, errors = new_page(browser)
            scan(page, "https://www.etsy.com/shop/pineconeceramics")
            assert page.is_visible("#demoBlockedNote")
            assert page.is_visible("#demoNoOfferNote")
            assert page.inner_text("#demoPreviewCard .demo-truth") == "Your words"
            assert not errors, errors
            ctx.close()
            browser.close()
        """,
        fv_server["url"],
    )
    message = "Too many site checks from this browser right now. Wait a few minutes and try again."
    bag["force_429_detail"] = message
    try:
        _run(
            pw_py,
            f"""
            with sync_playwright() as p:
                browser = p.chromium.launch()
                ctx, page, errors = new_page(browser)
                page.goto(base + "/", wait_until="networkidle")
                page.fill("#demoShopUrlInput", "https://artshop.example/")
                page.click("#demoRunBtn")
                page.wait_for_selector("#demoEntryError:not([hidden])", timeout=10000)
                assert page.inner_text("#demoEntryError").strip() == {message!r}
                assert page.locator("#demoPreviewCard").count() == 0
                page.click("#demoDescribeOfferBtn")
                page.wait_for_selector("#demoPreviewCard")
                assert page.is_visible("#demoNoOfferNote") and page.input_value("#demoOfferTitle") == ""
                assert page.locator("#demoPreviewCard .demo-type-chip").count() == 4
                assert page.get_attribute("#demoPreviewCard", "data-research") == "unknown"
                assert not errors, errors
                browser.close()
            """,
            fv_server["url"],
        )
    finally:
        bag["force_429_detail"] = None


def test_edits_survive_verification_once_and_stay_private(fv_server: dict[str, Any]) -> None:
    pw_py = _find_playwright_python()
    if pw_py is None:
        pytest.skip("Playwright Python runtime unavailable")
    fv_server["set_research"](False)
    bag = fv_server["bag"]
    calls_before = bag["market_calls"]
    owner_a, owner_b = OWNERS
    _run(
        pw_py,
        f"""
        OWNER_A, OWNER_B = {owner_a!r}, {owner_b!r}
        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx, page, errors = new_page(browser, 375, 812)
            setup_calls, scans = [], []
            page.on("request", lambda r: setup_calls.append(r.url) if "/api/v1/setup/" in r.url else None)
            page.on("request", lambda r: scans.append(r.post_data_json) if r.url.endswith("/api/v1/profile/scan") else None)
            scan(page, "https://consultant.example/")
            page.fill("#demoOfferTitle", "Two-Week Ops Audit, remote")
            page.check("#demoGoal_reply")
            page.select_option("#demoChannelSelect", "facebook")
            page.fill("#demoBuyerInput", "Studio owners with 5 to 20 staff")
            page.fill("#demoPreviewOpening", "Two-Week Ops Audit, remote. Ask me anything about handoffs.")
            page.click("#demoSaveStarterBtn")
            handoff = page.evaluate("() => JSON.parse(localStorage.getItem('muse.signup_handoff.v1'))")
            assert handoff["owner_id"] is None and handoff["goal"] == "leads"
            assert handoff["starter"]["offer"] == {{"title": "Two-Week Ops Audit, remote", "source_url": "https://consultant.example/services/operations-audit", "edited": True, "from": "site"}}

            # Same browser, after confirming the email: setup asks before showing anything.
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": OWNER_A, "url": base}}])
            page.goto(base + "/welcome", wait_until="networkidle")
            page.wait_for_selector("#wkStarterPanel[data-state=confirm]", timeout=10000)
            panel = page.inner_text("#wkStarterPanel")
            assert "consultant.example" in panel and "Ask me anything" not in panel and "Two-Week" not in panel, panel
            assert events(page, "guest_preview_restored") == []
            # One question at a time: the link form waits, and nothing is read before the answer.
            assert page.is_hidden("#wkWorkLink") and page.is_hidden("#wkReadPagesBtn")
            scans.clear()
            page.wait_for_timeout(300)
            assert scans == []
            page.click("#wkStarterYes")
            # Yes reads the site the post came from, once and for free: nothing is asked again.
            page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
            assert [s["website_url"] for s in scans] == ["https://consultant.example/"], scans
            assert page.is_hidden("#wkWorkLink")
            page.wait_for_selector("#wkStarterPanel[data-state=review]")
            short = page.inner_text("#wkStarterPanel")
            assert "Ask me anything about handoffs." in short and "Studio owners" not in short, short
            page.click("#wkStarterMore > summary")  # what it is based on
            review = page.inner_text("#wkStarterPanel")
            for expected in ("Two-Week Ops Audit, remote", "A qualified reply", "Facebook", "Studio owners with 5 to 20 staff",
                             "Ask me anything about handoffs.", "Reply or send me a message"):
                assert expected in review, (expected, review)
            assert events(page, "guest_preview_restored") == [["guest_preview_restored", {{"page": "welcome", "kind": "services", "bound": "confirmed"}}]]
            assert page.evaluate("() => localStorage.getItem('muse.signup_handoff.v1')") is None
            assert no_overflow(page)
            page.screenshot(path=f"{{shot_dir}}/resume-review-375.png")

            # "Read another link" brings the link form back with their site in it, and the whole panel.
            page.click("#wkReadAnotherBtn")
            page.wait_for_selector("#wkWorkLink", state="visible")
            assert page.input_value("#wkWorkLink").startswith("https://consultant.example")
            page.click("#wkStarterCopy")
            assert page.inner_text("#wkStarterCopyStatus").startswith("Copied.")
            assert no_overflow(page)

            # Reload twice: the same starter, restored once, no research and no setup calls. What
            # we read is saved, so the profile opens without reading the site again.
            scans.clear()
            for _ in range(2):
                page.reload(wait_until="networkidle")
                page.wait_for_selector("#wkStarterPanel[data-state=review]")
                page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
                assert scans == [], scans
                assert "Ask me anything about handoffs." in page.inner_text("#wkStarterPost")
                assert events(page, "guest_preview_restored") == []
            assert not setup_calls, setup_calls

            # "Open in Create" opens this owner's starter in the editor, and Create drops the link.
            link = page.locator("#wkStarterOpenCreate")
            assert link.get_attribute("href") == "/today?from=starter"
            link.click()
            page.wait_for_url("**/today**", timeout=15000)
            page.wait_for_function("() => window.museDailySnapshot && window.museDailySnapshot().source === 'From your starter post'", timeout=15000)
            words = page.input_value("#postHook") + " " + page.input_value("#postCaption")
            for expected in ("Two-Week Ops Audit, remote.", "Ask me anything about handoffs.", "Reply or send me a message"):
                assert expected in words, (expected, words)
            assert page.evaluate("() => location.search") == ""
            assert no_overflow(page)

            # Another account in this browser sees nothing of it.
            ctx.clear_cookies()
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": OWNER_B, "url": base}}])
            page.goto(base + "/welcome", wait_until="networkidle")
            page.wait_for_selector("#wkScreenLink:not([hidden])", timeout=10000)
            assert page.locator("#wkStarterPanel").count() == 0
            assert not errors, errors
            ctx.close()
            browser.close()
        """,
        fv_server["url"],
    )
    assert bag["market_calls"] == calls_before


def test_wrong_owner_expired_discard_and_newer_starter(fv_server: dict[str, Any]) -> None:
    pw_py = _find_playwright_python()
    if pw_py is None:
        pytest.skip("Playwright Python runtime unavailable")
    owner_a, owner_b = OWNERS
    _run(
        pw_py,
        f"""
        import time
        OWNER_A, OWNER_B = {owner_a!r}, {owner_b!r}
        now = int(time.time() * 1000)

        def starter(saved_at, opening, flow):
            return {{"v": 1, "saved_at": saved_at, "flow_id": flow, "kind": "art", "research": "off",
                     "offer": {{"title": "Misty Harbor Archival Print", "source_url": "https://artshop.example/products/misty-harbor-print", "edited": False, "from": "site"}},
                     "goal": "sale", "goal_label": "A sale", "channel": "instagram", "buyer": {{"text": "", "from": ""}},
                     "action": {{"kind": "link", "label": "See Misty Harbor Archival Print", "url": "https://artshop.example/products/misty-harbor-print", "from": "site"}},
                     "opening": opening, "reason": "Misty Harbor Archival Print is on your shop."}}

        def seed(page, owner, saved_at, opening, flow="f1"):
            note = {{"from": "home_starter", "website_url": "https://artshop.example/", "creator_kind": "art", "goal": "sales",
                     "want_research": False, "owner_id": owner, "at": now, "competitors": [], "starter": starter(saved_at, opening, flow)}}
            page.goto(base + "/privacy", wait_until="domcontentloaded")  # same origin, no account calls
            page.evaluate("(n) => localStorage.setItem('muse.signup_handoff.v1', JSON.stringify(n))", note)

        def handoff(page):
            return page.evaluate("() => localStorage.getItem('muse.signup_handoff.v1')")

        def own(page, owner):
            return page.evaluate("(o) => localStorage.getItem('muse.starter.v1:' + o)", owner)

        with sync_playwright() as p:
            browser = p.chromium.launch()

            # A note bound to owner A: owner B sees nothing and leaves it; owner A adopts it at once.
            ctx, page, errors = new_page(browser, user=OWNER_B)
            seed(page, OWNER_A, now, "Bound to A.")
            page.goto(base + "/welcome", wait_until="networkidle")
            page.wait_for_selector("#wkScreenLink:not([hidden])", timeout=10000)
            assert page.locator("#wkStarterPanel").count() == 0
            assert handoff(page) is not None and own(page, OWNER_B) is None
            ctx.clear_cookies()
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": OWNER_A, "url": base}}])
            page.goto(base + "/welcome", wait_until="networkidle")
            page.wait_for_selector("#wkStarterPanel[data-state=review]", timeout=10000)
            assert "Bound to A." in page.inner_text("#wkStarterPost")
            assert events(page, "guest_preview_restored") == [["guest_preview_restored", {{"page": "welcome", "kind": "art", "bound": "owner"}}]]
            assert handoff(page) is None

            # A newer starter already restored is kept; an older note is dropped.
            seed(page, None, now - 60 * 60 * 1000, "Older note.", flow="f0")
            page.goto(base + "/welcome", wait_until="networkidle")
            page.click("#wkStarterYes")
            page.wait_for_selector("#wkStarterPanel[data-state=review]")
            assert "Bound to A." in page.inner_text("#wkStarterPost")
            assert handoff(page) is None
            page.click("#wkStarterMore > summary")
            page.click("#wkStarterRemove")
            assert page.locator("#wkStarterPanel").count() == 0 and own(page, OWNER_A) is None
            assert not errors, errors
            ctx.close()

            # Expired: nothing is kept, and the seller is told how to start again.
            ctx, page, errors = new_page(browser, user=OWNER_B)
            seed(page, None, now - 3 * 60 * 60 * 1000, "Too old.")
            page.goto(base + "/welcome", wait_until="networkidle")
            page.wait_for_selector("#wkStarterPanel[data-state=notice]", timeout=10000)
            assert "more than 2 hours old" in page.inner_text("#wkStarterPanel")
            assert handoff(page) is None and own(page, OWNER_B) is None

            # Discard: "No" removes the note and keeps nothing.
            seed(page, None, now, "Not mine.")
            page.goto(base + "/welcome", wait_until="networkidle")
            page.click("#wkStarterNo")
            assert page.locator("#wkStarterPanel").count() == 0
            assert handoff(page) is None and own(page, OWNER_B) is None
            assert not errors, errors
            ctx.close()
            browser.close()
        """,
        fv_server["url"],
    )


def test_opt_out_and_sample_path_keep_the_starter_honest(fv_server: dict[str, Any]) -> None:
    pw_py = _find_playwright_python()
    if pw_py is None:
        pytest.skip("Playwright Python runtime unavailable")
    fv_server["set_research"](False)
    _run(
        pw_py,
        """
        with sync_playwright() as p:
            browser = p.chromium.launch()

            # Analytics off on this device: the preview and the save still work; events are not sent
            # (counts from PostHog are a lower bound, see the report).
            ctx, page, errors = new_page(browser, track=False)
            page.add_init_script("try { localStorage.setItem('muse.analytics.optout.v1', '1'); } catch (_) {}")
            posthog = []
            page.on("request", lambda r: posthog.append(r.url) if "posthog" in r.url else None)
            scan(page, "https://artshop.example/")
            page.click("#demoSaveStarterBtn")
            assert page.evaluate("() => JSON.parse(localStorage.getItem('muse.signup_handoff.v1')).from") == "home_starter"
            assert not posthog, posthog
            assert not errors, errors
            ctx.close()

            # The sample stays separate: no starter from it, and a saved starter survives its sign-up button.
            ctx, page, errors = new_page(browser)
            page.goto(base + "/", wait_until="networkidle")
            page.click("#demoExploreSampleBtn")
            page.wait_for_selector("#demoSampleDossier")
            page.evaluate(CAPTURE_SIGNUP)
            page.click("#demoSampleSignupBtn")
            note = page.evaluate("() => JSON.parse(localStorage.getItem('muse.signup_handoff.v1') || 'null')")
            assert note is None or "starter" not in note, note
            assert [c[1] for c in events(page, "demo_signup_clicked")] == [{"page": "home", "step": "sample_signup", "kind": "auto"}]
            scan(page, "https://artshop.example/")
            page.click("#demoSaveStarterBtn")
            page.click("#demoExploreSampleBtn")
            page.wait_for_selector("#demoSampleSignupBtn")
            page.evaluate(CAPTURE_SIGNUP)
            page.click("#demoSampleSignupBtn")
            note = page.evaluate("() => JSON.parse(localStorage.getItem('muse.signup_handoff.v1'))")
            assert note["from"] == "home_starter" and note["starter"]["offer"]["title"] == "Misty Harbor Archival Print"
            clicks = events(page, "demo_signup_clicked")
            assert [c[1]["step"] for c in clicks] == ["preview_save", "sample_signup"], clicks
            for _, props in clicks + events(page, "guest_preview_shown"):
                blob = json.dumps(props)
                assert "http" not in blob and "Misty" not in blob, props
            assert not errors, errors
            ctx.close()
            browser.close()
        """,
        fv_server["url"],
    )
