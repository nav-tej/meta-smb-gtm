# ruff: noqa: E501  (embedded Playwright script)
"""Round 7 E2E: Research on, from a new verified account through Market, campaign, Create,
Results, reload, second browser, and "Run again (uses 1 run)", plus Research off empty states.

Covers all three businesses (`services`, `art`, `author` on a newsletter) at 375 px and 1440 px
against a single local 127.0.0.1 FastAPI server per module, with zero external network traffic,
zero live Muse calls, and zero hand-built workspaces.
"""

from __future__ import annotations

import base64
import importlib
import json
import os
import re
import socket
import subprocess
import threading
import time
from collections.abc import Iterator
from copy import deepcopy
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
import pytest
import uvicorn
from fastapi import HTTPException
from fastapi.responses import Response as FastAPIResponse

from src.api.main import app
from src.config import get_settings
from src.models.research_run import VerifiedSimilarBusiness
from src.services import research_posts, research_run, seller_profile
from src.services.accounts import AccountSession
from src.utils.sitemap import HostRateLimiter
from tests.setup_ledger_fixture import install_setup_ledger
from tests.test_api_calls_per_page_e2e import _find_playwright_python

REPO_ROOT = Path(__file__).resolve().parents[1]
SITES_DIR = REPO_ROOT / "tests" / "fixtures" / "profile_sites"
RESEARCH_DIR = REPO_ROOT / "tests" / "fixtures" / "research_run"

# Valid 1x1 forest-green PNG served from the local 127.0.0.1 test server so Step 1 photos
# render in Step 4 and Create without any external network call.
SAMPLE_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGMQZfIHAAEKAF3S3H2GAAAAAElFTkSuQmCC"
)

BUSINESSES: dict[str, dict[str, Any]] = {
    "services": {
        "site_dir": "fractional_services",
        "site_url": "https://nplusalpha.com/",
        "call1_fixture": "nplusalpha_call1.json",
        "call2_fixture": "services_call2.json",
        "expected_channel": "linkedin",
        "expected_offer_snippet": "Part time marketing leader",
        "expected_search_snippet": "part time marketing leader for startup",
        "expected_audiences": [
            "Software founders",
            "Marketing and sales heads",
            "Teams entering new markets",
        ],
        "log_orders": "2",
        "log_revenue": "3000",
    },
    "art": {
        "site_dir": "art_shop",
        "site_url": "https://cedar-ridge-prints.test/",
        "call1_fixture": "art_shop_call1.json",
        "call2_fixture": "art_shop_call2.json",
        "expected_channel": "instagram",
        "expected_offer_snippet": "Small-batch coastal watercolor prints",
        "expected_search_snippet": "coastal watercolor print cotton rag",
        "expected_audiences": [
            "Quiet living room decorators",
            "Housewarming and anniversary gift buyers",
            "Original watercolor collectors",
        ],
        "log_orders": "1",
        "log_revenue": "48",
    },
    "author": {
        "site_dir": "author",
        "site_url": "https://claire-bennett-books.test/",
        "call1_fixture": "author_call1.json",
        "call2_fixture": "author_call2.json",
        "expected_channel": "email",
        "expected_offer_snippet": "Coastal literary fiction novels",
        "expected_search_snippet": "quiet coastal literary fiction novels",
        "expected_audiences": [
            "Atmospheric literary fiction readers",
            "Small-group book club hosts",
            "Short-story commuters and seasonal readers",
        ],
        "log_orders": "3",
        "log_revenue": "54",
    },
}


async def _public_resolver(_hostname: str) -> list[str]:
    return ["93.184.216.34"]


def _services_transport(photo_url: str) -> httpx.MockTransport:
    """Serve fractional_services fixture pages under nplusalpha.com + local Step 1 photo."""
    folder = SITES_DIR / "fractional_services"
    index_html = (folder / "index.html").read_text(encoding="utf-8")
    index_html = index_html.replace(
        "</head>",
        f'<meta property="og:image" content="{photo_url}" /></head>',
    )
    index_html = index_html.replace(
        "</main>",
        (
            '<a href="/tools/funnel-velocity">Funnel Velocity Tool</a>'
            f'<img src="{photo_url}" alt="Founder working with GTM dashboard" /></main>'
        ),
    )
    services_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": "Fractional CMO Advisory",
            "url": "https://nplusalpha.com/services",
            "image": photo_url,
            "offers": {"@type": "Offer", "price": "4500", "priceCurrency": "USD"},
        }
    )
    tool_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": "Funnel Velocity Calculator",
            "url": "https://nplusalpha.com/tools/funnel-velocity",
            "image": photo_url,
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        }
    )
    services_html = (folder / "services.html").read_text(encoding="utf-8")
    services_html = services_html.replace(
        "</head>",
        (
            f'<meta property="og:image" content="{photo_url}" />'
            f'<script type="application/ld+json">{services_ld}</script></head>'
        ),
    )
    about_html = (folder / "about.html").read_text(encoding="utf-8")
    tool_html = (
        "<!doctype html><html><head>"
        "<title>Funnel Velocity Tool | N+Alpha</title>"
        f'<meta property="og:image" content="{photo_url}" />'
        f'<script type="application/ld+json">{tool_ld}</script>'
        "</head><body><main>"
        "<h1>Funnel Velocity Calculator</h1>"
        "<h3>Funnel Velocity Audit</h3>"
        "<p>Free tool to start talks with software founders and marketing heads.</p>"
        f'<img src="{photo_url}" alt="Funnel Velocity dashboard" />'
        "</main></body></html>"
    )
    outbound_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": "Agentic Outbound Playbook",
            "url": "https://nplusalpha.com/resources/agentic-outbound",
            "image": photo_url,
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        }
    )
    outbound_html = (
        "<!doctype html><html><head>"
        "<title>Agentic Outbound Playbook | N+Alpha</title>"
        f'<script type="application/ld+json">{outbound_ld}</script>'
        "</head><body><main>"
        "<h1>Agentic Outbound Playbook</h1>"
        "<p>Launch outreach guide for teams entering new markets.</p>"
        "</main></body></html>"
    )
    sitemap_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<url><loc>https://nplusalpha.com/</loc></url>"
        "<url><loc>https://nplusalpha.com/services</loc></url>"
        "<url><loc>https://nplusalpha.com/about</loc></url>"
        "<url><loc>https://nplusalpha.com/tools/funnel-velocity</loc></url>"
        "<url><loc>https://nplusalpha.com/resources/agentic-outbound</loc></url>"
        "</urlset>"
    )
    pages = {
        "/": index_html,
        "/services": services_html,
        "/about": about_html,
        "/tools/funnel-velocity": tool_html,
        "/resources/agentic-outbound": outbound_html,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        path = urlparse(str(request.url)).path.rstrip("/") or "/"
        if path == "/robots.txt":
            return httpx.Response(404, text="Not found")
        if path == "/sitemap.xml":
            return httpx.Response(
                200,
                content=sitemap_xml.encode("utf-8"),
                headers={"Content-Type": "application/xml"},
            )
        if path in pages:
            return httpx.Response(
                200,
                content=pages[path].encode("utf-8"),
                headers={"Content-Type": "text/html; charset=utf-8"},
            )
        return httpx.Response(404, text="Not found")

    return httpx.MockTransport(handler)


def _site_dir_transport(folder: Path, photo_url: str) -> httpx.MockTransport:
    """Serve a local fixture site directory while rewriting image URLs to the local PNG route."""

    def handler(request: httpx.Request) -> httpx.Response:
        path = urlparse(str(request.url)).path.rstrip("/") or "/"
        if path == "/robots.txt":
            return httpx.Response(404, text="Not found")
        if path == "/sitemap.xml":
            return httpx.Response(
                200,
                content=(folder / "sitemap.xml").read_bytes(),
                headers={"Content-Type": "application/xml"},
            )
        candidates = (
            [folder / "index.html"]
            if path == "/"
            else [folder / f"{path.lstrip('/')}.html", folder / path.lstrip("/") / "index.html"]
        )
        for cand in candidates:
            if cand.exists() and cand.is_file():
                html = cand.read_text(encoding="utf-8")
                html = re.sub(
                    r"https://[^\"'\s]+\.(?:jpg|jpeg|png|webp)",
                    photo_url,
                    html,
                )
                return httpx.Response(
                    200,
                    content=html.encode("utf-8"),
                    headers={"Content-Type": "text/html; charset=utf-8"},
                )
        return httpx.Response(404, text="Not found")

    return httpx.MockTransport(handler)


class _FakeCall1Client:
    spark_model = "Llama-4-Maverick-17B-128E-Instruct-FP8"

    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload
        self.calls = 0

    async def chat_structured(self, *, messages: Any, response_model: Any, **kwargs: Any) -> Any:
        self.calls += 1
        return response_model.model_validate(self._payload)


class _FakeCall2Client:
    spark_model = "Llama-4-Maverick-17B-128E-Instruct-FP8"

    def __init__(self, replies: dict[str, Any]) -> None:
        self._replies = replies
        self.calls = 0

    async def chat_structured(self, *, messages: Any, response_model: Any, **kwargs: Any) -> Any:
        self.calls += 1
        key = "run1" if self.calls == 1 else "run2"
        return response_model.model_validate(self._replies[key])


def _business_key_for_url(url: str) -> str:
    low = (url or "").lower()
    if "cedar-ridge-prints.test" in low:
        return "art"
    if "claire-bennett-books.test" in low:
        return "author"
    return "services"


def _business_key_for_user(uid: str) -> str:
    for key in BUSINESSES:
        if f"-{key}-" in uid:
            return key
    return "services"


@pytest.fixture(scope="module")
def r2r_server() -> Iterator[dict[str, Any]]:
    """Run ONE local 127.0.0.1 FastAPI server for the whole module with fake accounts & Muse."""
    mp = pytest.MonkeyPatch()

    stores: dict[str, dict[str, Any]] = {}
    ops: dict[str, dict[str, Any]] = {}  # op_id -> {user_id, status}
    user_runs_completed: dict[str, int] = {}
    user_runs_refunded: dict[str, int] = {}
    call1_clients: dict[str, _FakeCall1Client] = {}
    call2_clients: dict[str, _FakeCall2Client] = {}
    live_leaks: list[str] = []

    call1_payloads = {
        key: json.loads((RESEARCH_DIR / cfg["call1_fixture"]).read_text(encoding="utf-8"))
        for key, cfg in BUSINESSES.items()
    }
    call2_payloads = {
        key: json.loads((RESEARCH_DIR / cfg["call2_fixture"]).read_text(encoding="utf-8"))
        for key, cfg in BUSINESSES.items()
    }

    def _get_store(uid: str) -> dict[str, Any]:
        if uid not in stores:
            stores[uid] = {"version": 1, "owner_id": uid, "document": {}}
        return stores[uid]

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    base_url = f"http://127.0.0.1:{port}"
    photo_url = f"{base_url}/_test_r2r_photo.png"

    async def _serve_test_photo() -> FastAPIResponse:
        return FastAPIResponse(content=SAMPLE_PNG_BYTES, media_type="image/png")

    app.add_api_route("/_test_r2r_photo.png", _serve_test_photo, methods=["GET"])

    async def _fake_resolve(
        request: Any, response: Any = None, *, require_verified: bool = False
    ) -> Any:
        uid = request.cookies.get("muse_e2e_user")
        if not uid:
            if require_verified:
                raise HTTPException(status_code=401, detail="Please sign in.")
            return None
        return AccountSession(
            user_id=uid,
            email=f"{uid}@example.test",
            email_verified=True,
            access_token=f"tok-{uid}",
            session_id=f"sess-{uid}",
        )

    async def _fake_snapshot(acc: AccountSession | None) -> dict[str, Any]:
        if acc is None:
            return {"configured": True, "user": None, "usage": None, "live_available": False}
        used = user_runs_completed.get(acc.user_id, 0)
        remaining = max(0, 3 - used)
        return {
            "configured": True,
            "user": {"id": acc.user_id, "email": acc.email, "email_verified": True},
            "usage": {"plan": "trial", "used": used, "limit": 3, "remaining": remaining},
            "runs_remaining": remaining,
            "live_available": False,
        }

    async def _fake_load(account: AccountSession) -> dict[str, Any]:
        return deepcopy(_get_store(account.user_id))

    async def _fake_save(
        account: AccountSession,
        document: dict[str, Any],
        *,
        expected_version: int | None = None,
        expected_owner: str | None = None,
    ) -> dict[str, Any]:
        slot = _get_store(account.user_id)
        if expected_version is not None and int(expected_version) != int(slot["version"]):
            raise HTTPException(409, "Workspace conflict")
        slot["version"] = int(slot["version"]) + 1
        slot["document"] = deepcopy(document)
        return deepcopy(slot)

    async def _fake_authorize(
        user_id: str, ip_hash: str, req_id: str, session_id: str | None = None
    ) -> str:
        op_id = f"op-{user_id}-{len(ops) + 1}"
        ops[op_id] = {"user_id": user_id, "status": "open"}
        return op_id

    async def _fake_finish(status: str, *, operation_id: str | None = None, **_kw: Any) -> None:
        if not operation_id or operation_id not in ops:
            return
        entry = ops[operation_id]
        entry["status"] = status
        uid = entry["user_id"]
        if status == "completed":
            user_runs_completed[uid] = user_runs_completed.get(uid, 0) + 1
        elif status == "refunded":
            user_runs_refunded[uid] = user_runs_refunded.get(uid, 0) + 1

    async def _fake_scan(primary_url: str, **kwargs: Any) -> Any:
        biz = _business_key_for_url(primary_url)
        if biz == "services":
            transport = _services_transport(photo_url)
        else:
            transport = _site_dir_transport(SITES_DIR / BUSINESSES[biz]["site_dir"], photo_url)
        async with httpx.AsyncClient(transport=transport) as client:
            return await seller_profile.scan_site_for_profile(
                primary_url,
                http_client=client,
                resolver=_public_resolver,
                rate_limiter=HostRateLimiter(min_interval_seconds=0.0),
                **kwargs,
            )

    async def _fake_verify_similar(
        candidates: list[Any], **kwargs: Any
    ) -> tuple[list[VerifiedSimilarBusiness], list[str]]:
        verified: list[VerifiedSimilarBusiness] = []
        for idx, cand in enumerate(candidates[:3], 1):
            get = cand.get if isinstance(cand, dict) else lambda k, d="", _c=cand: getattr(_c, k, d)
            name = str(get("name") or f"Similar {idx}")
            domain = (
                str(get("website") or f"similar-{idx}.test")
                .replace("https://", "")
                .replace("http://", "")
                .strip("/")
            )
            why = str(get("why_similar") or "Similar independent business.")
            verified.append(
                VerifiedSimilarBusiness(
                    id=f"similar-{idx}-{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')[:24]}",
                    name=name,
                    domain=domain,
                    url=f"https://{domain}/",
                    why_similar=why,
                    page_title=name,
                    page_description=why,
                )
            )
        return verified, [f"Checked {len(verified)} similar websites"]

    real_run_market = research_run.run_market_research
    real_run_posts = research_posts.run_first_posts

    async def _wrapped_run_market(*args: Any, **kwargs: Any) -> Any:
        uid = str(kwargs.get("user_id") or "")
        biz = (
            _business_key_for_user(uid)
            if uid
            else _business_key_for_url(str(kwargs.get("website_url") or ""))
        )
        client = call1_clients.setdefault(uid, _FakeCall1Client(call1_payloads[biz]))
        return await real_run_market(*args, **kwargs, client=client)

    async def _wrapped_run_posts(*args: Any, **kwargs: Any) -> Any:
        uid = str(kwargs.get("user_id") or "")
        biz = _business_key_for_user(uid)
        replies = deepcopy(call2_payloads[biz])
        if biz == "services":
            # The unmodified fixture is the copy we expect to keep, including paragraph breaks.
            # Challenge the actual setup route and the older draft reopened after a rerun.
            replies["run1"]["drafts"][1]["caption"] += (
                "\n\nClear plans beat rushed hires every time. I start every engagement with a GTM audit."
            )
        client = call2_clients.setdefault(uid, _FakeCall2Client(replies))
        return await real_run_posts(*args, **kwargs, client=client)

    async def _no_crawl(*_args: Any, **_kwargs: Any) -> tuple[list[Any], list[str]]:
        live_leaks.append("crawl")
        return [], []

    def _no_real_muse(*_args: Any, **_kwargs: Any) -> Any:
        live_leaks.append("muse")
        raise AssertionError("No live Muse calls allowed in offline research-to-result test")

    def _set_research_live(enabled: bool) -> None:
        mp.setenv("RESEARCH_RUN_LIVE", "true" if enabled else "false")
        get_settings.cache_clear()

    mp.setenv("DEMO_MODE", "true")
    mp.setenv("ACCOUNTS_REQUIRED", "true")
    mp.setenv("META_MODEL_API_KEY", "")
    mp.setenv("DEMO_KEY", "")
    mp.setenv("YOUTUBE_API_KEY", "")
    _set_research_live(True)
    install_setup_ledger(mp)

    fakes = {
        "resolve_account": _fake_resolve,
        "load_workspace": _fake_load,
        "save_workspace": _fake_save,
        "snapshot": _fake_snapshot,
    }
    for mod_path in (
        "src.api.accounts",
        "src.api.billing",
        "src.api.campaigns",
        "src.api.daily_brief",
        "src.api.digest_email",
        "src.api.intel",
        "src.api.media",
        "src.api.onboarding",
        "src.api.outcomes",
        "src.api.preferences",
        "src.api.profile",
        "src.api.seller_memory",
        "src.api.setup_steps",
        "src.services.accounts",
        "src.services.daily_brief",
        "src.services.digest_preview",
        "src.services.outcomes",
    ):
        mod = importlib.import_module(mod_path)
        for attr, fake in fakes.items():
            if hasattr(mod, attr):
                mp.setattr(mod, attr, fake)

    mp.setattr("src.services.usage_meter.authorize_operation", _fake_authorize)
    mp.setattr("src.services.usage_meter.finish_operation", _fake_finish)
    mp.setattr("src.api.profile.scan_site_for_profile", _fake_scan)
    mp.setattr("src.services.research_run.verify_similar_businesses", _fake_verify_similar)
    mp.setattr("src.api.setup_steps.run_market_research", _wrapped_run_market)
    mp.setattr("src.api.setup_steps.run_first_posts", _wrapped_run_posts)
    mp.setattr("src.api.intel.collect_entries", _no_crawl)
    mp.setattr("src.api.seller_memory.collect_entries", _no_crawl)
    mp.setattr("src.clients.meta.get_meta_client", _no_real_muse)

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(80):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                break
        except OSError:
            time.sleep(0.05)

    try:
        yield {
            "base_url": base_url,
            "photo_url": photo_url,
            "stores": stores,
            "ops": ops,
            "user_runs_completed": user_runs_completed,
            "user_runs_refunded": user_runs_refunded,
            "call1_clients": call1_clients,
            "call2_clients": call2_clients,
            "live_leaks": live_leaks,
            "set_research_live": _set_research_live,
            "call2_payloads": call2_payloads,
        }
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        app.router.routes[:] = [
            r for r in app.router.routes if getattr(r, "path", None) != "/_test_r2r_photo.png"
        ]
        mp.undo()
        get_settings.cache_clear()


def test_research_on_full_journey_all_three_businesses_375_and_1440_e2e(
    r2r_server: dict[str, Any],
) -> None:
    """Steps 1-7 through the UI only for services, art and author at 375 px and 1440 px."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    r2r_server["set_research_live"](True)
    base_url = r2r_server["base_url"]
    photo_url = r2r_server["photo_url"]

    specs = [
        {
            "key": key,
            "site_url": cfg["site_url"],
            "expected_channel": cfg["expected_channel"],
            "expected_results_channel": (
                "instagram_feed"
                if cfg["expected_channel"] == "instagram"
                else cfg["expected_channel"]
            ),
            "expected_offer_snippet": cfg["expected_offer_snippet"],
            "expected_search_snippet": cfg["expected_search_snippet"],
            "expected_audiences": cfg["expected_audiences"],
            "log_orders": cfg["log_orders"],
            "log_revenue": cfg["log_revenue"],
            "run1_draft1_hook": r2r_server["call2_payloads"][key]["run1"]["drafts"][0]["hook"],
            "run1_draft2_hook": r2r_server["call2_payloads"][key]["run1"]["drafts"][1]["hook"],
            "run1_draft2_caption": r2r_server["call2_payloads"][key]["run1"]["drafts"][1][
                "caption"
            ],
            "run2_draft1_hook": r2r_server["call2_payloads"][key]["run2"]["drafts"][0]["hook"],
        }
        for key, cfg in BUSINESSES.items()
    ]

    script = f"""
import json
import time
from urllib.parse import parse_qs, urlparse, urlsplit
from playwright.sync_api import sync_playwright

BASE = {base_url!r}
PHOTO_URL = {photo_url!r}
SPECS = {json.dumps(specs)}

CLIPBOARD_OK = (
    "Object.defineProperty(navigator, 'clipboard', "
    "{{ value: {{ writeText: async () => {{}} }}, configurable: true }});"
)


def check_no_overflow(page, label, width):
    if width <= 480:
        ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        assert ov <= 2, f"Horizontal overflow on {{label}}@{{width}}: {{ov}}px"


def block_external(route):
    url = route.request.url
    if url.startswith(BASE) or url.startswith("data:") or url.startswith("blob:"):
        route.continue_()
    else:
        route.abort()


records = []

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for spec in SPECS:
            for width in (375, 1440):
                uid = f"u-r2r-{{spec['key']}}-{{width}}"
                ctx = browser.new_context(viewport={{"width": width, "height": 900}})
                ctx.route("**/*", block_external)
                ctx.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
                ctx.add_init_script(CLIPBOARD_OK)
                page = ctx.new_page()

                errors = []
                bad_resps = []
                api_calls = []
                record_calls = [True]
                page.on("pageerror", lambda e: errors.append(f"pageerror: {{e}}"))
                page.on("console", lambda m: errors.append(f"console.error: {{m.text}}") if m.type == "error" else None)
                page.on(
                    "response",
                    lambda r: bad_resps.append((r.status, r.request.method, urlparse(r.url).path))
                    if r.status >= 400
                    else None,
                )
                page.on(
                    "request",
                    lambda r: api_calls.append((r.method, urlparse(r.url).path))
                    if record_calls[0] and urlparse(r.url).path.startswith("/api/v1/")
                    else None,
                )

                def probe_json(path, with_owner=False):
                    record_calls[0] = False
                    try:
                        hdrs = {{'X-Muse-Owner': uid}} if with_owner else {{}}
                        return page.evaluate(
                            "async ([u, h]) => (await fetch(u, {{ headers: h }})).json()",
                            [path, hdrs],
                        )
                    finally:
                        record_calls[0] = True

                actions = []
                t0 = time.monotonic()

                # --- STEP 1: New verified account finishes /welcome steps 1 to 4 ---
                page.goto(BASE + "/welcome", wait_until="networkidle", timeout=20000)
                check_no_overflow(page, f"{{spec['key']}} welcome-link", width)
                page.fill("#wkWorkLink", spec["site_url"])
                page.click("#wkReadPagesBtn")
                actions.append("Read my pages")
                page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
                check_no_overflow(page, f"{{spec['key']}} welcome-profile", width)

                page.click("#wkStartMarketBtn")
                actions.append("Find who buys & similar businesses")
                page.wait_for_selector("#wkScreenMarket:not([hidden])", timeout=15000)
                page.wait_for_selector("#wkOfferCard .wk-offer-card", timeout=10000)
                check_no_overflow(page, f"{{spec['key']}} welcome-market", width)

                page.click("#wkToAudiencesBtn")
                actions.append("See who buys from you")
                page.wait_for_selector("#wkScreenAudiences:not([hidden])", timeout=15000)
                page.wait_for_selector("#wkAudiencesGrid .wk-audience-card", timeout=10000)
                check_no_overflow(page, f"{{spec['key']}} welcome-audiences", width)

                # Follow the reviewed, saved words across screens. The raw reply may have
                # a fragment promoted from the caption or an unsupported promise removed.
                with page.expect_response(
                    lambda r: r.url.endswith("/api/v1/setup/posts") and r.request.method == "POST",
                    timeout=15000,
                ) as first_response:
                    page.click("#wkStartPostsBtn")
                assert first_response.value.status == 200
                reviewed = first_response.value.json()["drafts"]
                assert len(reviewed) == 3
                if spec["key"] == "services":
                    assert reviewed[1]["caption"] == spec["run1_draft2_caption"]
                    for phrase in ("beat rushed hires", "every engagement"):
                        assert phrase not in json.dumps(reviewed)
                actions.append("Write my first 3 posts")
                page.wait_for_selector("#wkScreenPosts:not([hidden])", timeout=15000)
                page.wait_for_selector("#wkPostsList .wk-post-card", timeout=10000)
                assert page.locator("#wkPostsList .wk-post-card").count() == 3
                run1_ids = page.locator("#wkPostsList .wk-post-card").evaluate_all(
                    "els => els.map(e => e.dataset.postId)"
                )
                assert len(run1_ids) == 3 and all(run1_ids), run1_ids
                assert run1_ids == [d["id"] for d in reviewed]
                check_no_overflow(page, f"{{spec['key']}} welcome-posts", width)

                # Open Home so we use the shared header stage bar to open Market
                page.click("#wkPostsOpenHomeBtn")
                actions.append("Open Home")
                page.wait_for_selector("#msStageBar:not([hidden])", timeout=15000)
                check_no_overflow(page, f"{{spec['key']}} home", width)

                # --- STEP 2: Open Market from the stage bar ---
                page.locator('#msStageBar .ms-stage-step[data-stage="market"]').click()
                actions.append("Open Market from stage bar")
                page.wait_for_selector("#cwMarketOpportunities .cw-opp-card", state="visible", timeout=15000)
                check_no_overflow(page, f"{{spec['key']}} market", width)

                market_text = page.locator("#pfMarketMount").inner_text()
                assert spec["expected_offer_snippet"] in market_text, (spec["key"], market_text)
                assert spec["expected_search_snippet"] in market_text, (spec["key"], market_text)
                opp_cards = page.locator("#cwMarketOpportunities .cw-opp-card")
                assert opp_cards.count() == len(spec["expected_audiences"]), (spec["key"], opp_cards.count())
                for aud_name in spec["expected_audiences"]:
                    assert aud_name in market_text, (spec["key"], aud_name, market_text)

                # --- STEP 3: "Use this idea" saves one campaign; next action names first draft ---
                first_opp = opp_cards.first
                first_aud_id = first_opp.get_attribute("data-audience-id")
                assert first_aud_id, "Opportunity card missing data-audience-id"
                first_opp.locator(f'button[data-use-idea="{{first_aud_id}}"]').click()
                actions.append("Use this idea")
                page.wait_for_selector(".cw-campaign-card", state="visible", timeout=15000)
                assert page.locator(".cw-campaign-card").count() == 1
                cmp_card = page.locator(".cw-campaign-card").first
                cmp_id = cmp_card.get_attribute("data-campaign-id")
                assert cmp_id and cmp_id.startswith("cmp_"), cmp_id

                primary = cmp_card.locator('a[data-campaign-primary]')
                assert primary.is_visible()
                primary_text = primary.inner_text()
                primary_href = primary.get_attribute("href") or ""
                pq = parse_qs(urlsplit(primary_href).query)
                assert pq.get("post") == [run1_ids[0]], (spec["key"], primary_href, run1_ids)
                assert pq.get("campaign") == [cmp_id], (spec["key"], primary_href, cmp_id)
                assert "post 1" in primary_text.lower(), (spec["key"], primary_text)
                check_no_overflow(page, f"{{spec['key']}} campaign-created", width)

                # --- STEP 4: Open first draft in Create -> words, channel, photo, Copy, Posted ---
                primary.click()
                actions.append("Open first draft in Create")
                page.wait_for_function(
                    f"() => window.museDailySnapshot?.().setupPostId === {{json.dumps(run1_ids[0])}}",
                    timeout=15000,
                )
                snap = page.evaluate("() => window.museDailySnapshot()")
                assert snap["channel"] == spec["expected_channel"], (spec["key"], snap)
                assert snap["campaignId"] == cmp_id, (spec["key"], snap)
                assert page.input_value("#postHook") == spec["run1_draft1_hook"], (
                    spec["key"],
                    page.input_value("#postHook"),
                    spec["run1_draft1_hook"],
                )
                assert page.locator(f'[data-channel="{{spec["expected_channel"]}}"]').get_attribute("aria-pressed") == "true"
                # Photo from Step 1 is attached to the draft in Create
                assert page.locator("#noPhoto").is_hidden(), f"Photo missing in Create for {{spec['key']}}"
                assert page.locator("#visualFooter").is_visible(), f"Visual footer hidden for {{spec['key']}}"
                assert "Change photo" in page.locator("#uploadPhotoText").inner_text()
                stored_draft = page.evaluate(
                    f"() => JSON.parse(localStorage.getItem('muse-editor-v1:daily:account:' + encodeURIComponent({{json.dumps(uid)}})) || '{{{{}}}}')"
                )
                assert stored_draft.get("original") == PHOTO_URL, (spec["key"], stored_draft.get("original"))
                assert stored_draft.get("image") == PHOTO_URL, (spec["key"], stored_draft.get("image"))
                check_no_overflow(page, f"{{spec['key']}} create-draft1", width)

                # Copying shows "Copied (not posted yet)" and NEVER marks posted on server
                posted_reqs_before_mark = [
                    p for m, p in api_calls if m == "POST" and p.endswith("/posted")
                ]
                page.check("#reviewed")
                page.click("#copyOnly")
                actions.append("Copy first draft")
                page.wait_for_function(
                    "() => document.getElementById('postedStatus')?.dataset?.postState === 'copied'",
                    timeout=10000,
                )
                assert "Copied (not posted yet)" in page.locator("#postedStatus").inner_text()
                assert [
                    p for m, p in api_calls if m == "POST" and p.endswith("/posted")
                ] == posted_reqs_before_mark, "Copying must never call /posted"

                # "I posted this" shows "You marked posted" and succeeds on server
                with page.expect_response(
                    lambda r: f"/api/v1/setup/posts/{{run1_ids[0]}}/posted" in r.url and r.request.method == "POST",
                    timeout=10000,
                ) as posted1_resp:
                    page.click("#markPosted")
                actions.append("I posted this (draft 1)")
                assert posted1_resp.value.status == 200, posted1_resp.value.status
                page.wait_for_function(
                    "() => document.getElementById('postedStatus')?.dataset?.postState === 'posted'",
                    timeout=10000,
                )
                assert "You marked posted" in page.locator("#postedStatus").inner_text()
                ws_after_post1 = probe_json('/api/v1/account/workspace', with_owner=True)
                draft1_posted_at = next(
                    p.get("posted_at")
                    for p in ws_after_post1["document"]["preferences"]["profile_meta"]["research"]["first_posts"]
                    if p.get("id") == run1_ids[0]
                )
                assert draft1_posted_at

                # --- STEP 5: "Log how it did" from campaign -> Results names campaign -> card moves on ---
                page.click("#backToCampaignLink")
                actions.append("Back to campaign")
                cmp_card = page.locator(f'.cw-campaign-card[data-campaign-id="{{cmp_id}}"]')
                cmp_card.wait_for(state="visible", timeout=15000)
                log_link = cmp_card.locator(f'a[data-log-draft-result="{{run1_ids[0]}}"]')
                assert log_link.is_visible()
                assert "Log how it did" in log_link.inner_text()
                log_link.click()
                actions.append("Log how it did")

                page.wait_for_function("() => document.getElementById('pgLogModal')?.open === true", timeout=15000)
                page.wait_for_selector("#pgModalCampaignNote:not([hidden])", timeout=10000)
                assert spec["expected_audiences"][0] in page.locator("#pgModalCampaignNote").inner_text()
                assert page.input_value("#pgFormChannel") == spec["expected_results_channel"], (
                    spec["key"],
                    page.input_value("#pgFormChannel"),
                    spec["expected_results_channel"],
                )
                if spec["key"] == "author":
                    assert "copies sold" in page.locator("#pgGoalQuestion").inner_text().lower()
                page.fill("#pgGoalCount", spec["log_orders"])
                page.fill("#pgFormRevenue", spec["log_revenue"])
                with page.expect_response(
                    lambda r: r.url.endswith("/api/v1/outcomes") and r.request.method == "POST",
                    timeout=10000,
                ) as out_resp:
                    page.click("#pgSubmitBtn")
                actions.append("Save result")
                assert out_resp.value.status == 200
                saved_out = out_resp.value.json().get("outcome") or {{}}
                assert saved_out.get("post_id") == run1_ids[0], saved_out
                assert saved_out.get("campaign_id") == cmp_id, saved_out

                res_cmp_link = page.locator(f'#pgTimelineList a[data-result-campaign-id="{{cmp_id}}"]')
                res_cmp_link.wait_for(state="visible", timeout=10000)
                assert spec["expected_audiences"][0] in res_cmp_link.inner_text()
                check_no_overflow(page, f"{{spec['key']}} results", width)

                res_cmp_link.click()
                actions.append("Return to campaign from Results")
                cmp_card = page.locator(f'.cw-campaign-card[data-campaign-id="{{cmp_id}}"]')
                cmp_card.wait_for(state="visible", timeout=15000)
                assert "1 of 3 marked posted · 1 logged" in cmp_card.inner_text()
                next_primary = cmp_card.locator('a[data-campaign-primary]')
                assert "Finish post 2 of 3" in next_primary.inner_text(), next_primary.inner_text()
                assert run1_ids[1] in (next_primary.get_attribute("href") or "")

                # --- STEP 6: Reload and second browser show same campaign, states and next action ---
                page.reload(wait_until="networkidle", timeout=20000)
                actions.append("Reload campaign")
                cmp_card = page.locator(f'.cw-campaign-card[data-campaign-id="{{cmp_id}}"]')
                cmp_card.wait_for(state="visible", timeout=15000)
                assert "1 of 3 marked posted · 1 logged" in cmp_card.inner_text()
                assert "Finish post 2 of 3" in cmp_card.locator('a[data-campaign-primary]').inner_text()
                assert cmp_card.locator(f'li[data-draft-id="{{run1_ids[0]}}"][data-draft-state="posted"]').is_visible()
                assert cmp_card.locator(f'li[data-draft-id="{{run1_ids[1]}}"][data-draft-state="ready"]').is_visible()

                ctx2 = browser.new_context(viewport={{"width": width, "height": 900}})
                ctx2.route("**/*", block_external)
                ctx2.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
                page2 = ctx2.new_page()
                errors2 = []
                page2.on("pageerror", lambda e: errors2.append(str(e)))
                page2.on("console", lambda m: errors2.append(m.text) if m.type == "error" else None)
                page2.goto(BASE + f"/profile?campaign={{cmp_id}}#campaigns", wait_until="networkidle", timeout=20000)
                actions.append("Second browser campaign check")
                c2 = page2.locator(f'.cw-campaign-card[data-campaign-id="{{cmp_id}}"]')
                c2.wait_for(state="visible", timeout=15000)
                assert "1 of 3 marked posted · 1 logged" in c2.inner_text()
                assert "Finish post 2 of 3" in c2.locator('a[data-campaign-primary]').inner_text()
                assert c2.locator(f'li[data-draft-id="{{run1_ids[0]}}"][data-draft-state="posted"]').is_visible()
                assert c2.locator(f'li[data-draft-id="{{run1_ids[1]}}"][data-draft-state="ready"]').is_visible()
                check_no_overflow(page2, f"{{spec['key']}} second-browser", width)
                assert errors2 == [], f"Second browser errors for {{spec['key']}}@{{width}}: {{errors2}}"
                ctx2.close()

                # Opening Market, campaigns, Create, Results and reloading used 0 runs so far
                me_before_rerun = probe_json('/api/v1/account/me')
                assert me_before_rerun["usage"]["used"] == 0, me_before_rerun
                assert me_before_rerun["runs_remaining"] == 3, me_before_rerun

                # --- STEP 7: "Run again (uses 1 run)" -> past_posts retained, Create opens & marks posted ---
                page.click("#pfEditSetupLink")
                actions.append("Edit setup")
                page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
                page.click("#wkStartMarketBtn")
                actions.append("Continue to Step 2")
                page.wait_for_selector("#wkScreenMarket:not([hidden])", timeout=15000)
                page.click("#wkToAudiencesBtn")
                actions.append("Continue to Step 3")
                page.wait_for_selector("#wkScreenAudiences:not([hidden])", timeout=15000)
                rerun_btn = page.locator("#wkRerunPostsBtn")
                assert rerun_btn.is_visible()
                assert "Run again (uses 1 run)" in rerun_btn.inner_text()

                with page.expect_response(
                    lambda r: r.url.endswith("/api/v1/setup/posts") and r.request.method == "POST",
                    timeout=15000,
                ) as rerun_resp:
                    rerun_btn.click()
                actions.append("Run again (uses 1 run)")
                assert rerun_resp.value.status == 200, rerun_resp.value.status
                rerun_body = rerun_resp.value.json()
                assert rerun_body.get("runs_used") == 1, rerun_body

                page.wait_for_selector("#wkScreenPosts:not([hidden])", timeout=15000)
                page.wait_for_function(
                    f"() => (document.getElementById('wkPostsList')?.innerText || '').includes({{json.dumps(spec['run2_draft1_hook'])}})",
                    timeout=10000,
                )
                run2_ids = page.locator("#wkPostsList .wk-post-card").evaluate_all(
                    "els => els.map(e => e.dataset.postId)"
                )
                assert len(run2_ids) == 3 and set(run1_ids).isdisjoint(set(run2_ids)), (run1_ids, run2_ids)

                # Back to campaign via Open Home -> stage bar Campaign
                page.click("#wkPostsOpenHomeBtn")
                page.wait_for_selector("#msStageBar:not([hidden])", timeout=15000)
                page.locator('#msStageBar .ms-stage-step[data-stage="campaign"]').click()
                actions.append("Return to campaign after Run again")
                cmp_card = page.locator(f'.cw-campaign-card[data-campaign-id="{{cmp_id}}"]')
                cmp_card.wait_for(state="visible", timeout=15000)
                assert page.locator(".cw-campaign-card").count() == 1, "Expected still exactly 1 campaign"

                # All 3 older drafts (run1) are still listed as "From earlier run", plus run2 drafts
                for old_id in run1_ids:
                    row = cmp_card.locator(f'li[data-draft-id="{{old_id}}"]')
                    assert row.is_visible(), f"Missing older draft {{old_id}} after Run again"
                    assert "From earlier run" in row.inner_text(), row.inner_text()
                assert cmp_card.locator(f'li[data-draft-id="{{run1_ids[0]}}"][data-draft-state="posted"]').is_visible()
                assert cmp_card.locator(f'li[data-draft-id="{{run2_ids[0]}}"]').is_visible()

                # Open older unposted draft (run1_ids[1], now in past_posts) in Create
                cmp_card.locator(f'a[data-open-draft="{{run1_ids[1]}}"]').click()
                actions.append("Open older draft in Create")
                page.wait_for_function(
                    f"() => window.museDailySnapshot?.().setupPostId === {{json.dumps(run1_ids[1])}}",
                    timeout=15000,
                )
                old_snap = page.evaluate("() => window.museDailySnapshot()")
                assert old_snap["channel"] == spec["expected_channel"], old_snap
                assert old_snap["campaignId"] == cmp_id, old_snap
                assert page.input_value("#postHook") == spec["run1_draft2_hook"], (
                    page.input_value("#postHook"),
                    spec["run1_draft2_hook"],
                )
                if spec["key"] == "services":
                    assert "beat rushed hires" not in page.input_value("#postCaption")
                    assert "every engagement" not in page.input_value("#postCaption")
                assert spec["run1_draft2_caption"] in page.input_value("#postCaption"), (
                    page.input_value("#postCaption"),
                    spec["run1_draft2_caption"],
                )
                check_no_overflow(page, f"{{spec['key']}} create-older-draft", width)

                # "I posted this" works on the older draft (HTTP 200, persisted in past_posts)
                page.check("#reviewed")
                with page.expect_response(
                    lambda r: f"/api/v1/setup/posts/{{run1_ids[1]}}/posted" in r.url and r.request.method == "POST",
                    timeout=10000,
                ) as posted2_resp:
                    page.click("#markPosted")
                actions.append("I posted this (older draft)")
                assert posted2_resp.value.status == 200, (spec["key"], posted2_resp.value.status)
                page.wait_for_function(
                    "() => document.getElementById('postedStatus')?.dataset?.postState === 'posted'",
                    timeout=10000,
                )
                ws_after_post2 = probe_json('/api/v1/account/workspace', with_owner=True)
                draft2_posted_at = next(
                    p.get("posted_at")
                    for p in ws_after_post2["document"]["preferences"]["profile_meta"]["research"]["past_posts"]
                    if p.get("id") == run1_ids[1]
                )
                assert draft2_posted_at

                # A second tap on an already-posted older draft never moves its posted_at
                with page.expect_response(
                    lambda r: f"/api/v1/setup/posts/{{run1_ids[1]}}/posted" in r.url and r.request.method == "POST",
                    timeout=10000,
                ) as posted2_repeat_resp:
                    page.click("#markPosted")
                assert posted2_repeat_resp.value.status == 200
                ws_after_repeat = probe_json('/api/v1/account/workspace', with_owner=True)
                draft2_posted_at_repeat = next(
                    p.get("posted_at")
                    for p in ws_after_repeat["document"]["preferences"]["profile_meta"]["research"]["past_posts"]
                    if p.get("id") == run1_ids[1]
                )
                assert draft2_posted_at_repeat == draft2_posted_at

                # Confirm persistence on reload of the campaign card
                page.click("#backToCampaignLink")
                cmp_card = page.locator(f'.cw-campaign-card[data-campaign-id="{{cmp_id}}"]')
                cmp_card.wait_for(state="visible", timeout=15000)
                page.reload(wait_until="networkidle", timeout=20000)
                cmp_card = page.locator(f'.cw-campaign-card[data-campaign-id="{{cmp_id}}"]')
                cmp_card.wait_for(state="visible", timeout=15000)
                assert cmp_card.locator(f'li[data-draft-id="{{run1_ids[1]}}"][data-draft-state="posted"]').is_visible()
                assert "2 of 6 marked posted · 1 logged" in cmp_card.inner_text(), cmp_card.inner_text()
                assert page.locator(".cw-campaign-card").count() == 1
                check_no_overflow(page, f"{{spec['key']}} final-campaign", width)

                me_after_rerun = probe_json('/api/v1/account/me')
                assert me_after_rerun["usage"]["used"] == 1, me_after_rerun
                assert me_after_rerun["runs_remaining"] == 2, me_after_rerun

                elapsed_ms = round((time.monotonic() - t0) * 1000)
                assert errors == [], f"Errors for {{spec['key']}}@{{width}}: {{errors}} (bad_resps={{bad_resps}})"
                records.append({{
                    "business": spec["key"],
                    "width": width,
                    "uid": uid,
                    "actions_count": len(actions),
                    "actions": actions,
                    "elapsed_ms": elapsed_ms,
                    "api_calls_total": len(api_calls),
                    "runs_used": me_after_rerun["usage"]["used"],
                    "run1_ids": run1_ids,
                    "run2_ids": run2_ids,
                    "draft1_posted_at": draft1_posted_at,
                    "draft2_posted_at": draft2_posted_at,
                    "campaign_id": cmp_id,
                }})
                ctx.close()

        print("R2R_RECORDS_JSON:" + json.dumps(records))
        print("RESEARCH_TO_RESULT_E2E_OK")
    finally:
        browser.close()
"""

    res = subprocess.run([pw_python, "-c", script], capture_output=True, text=True, timeout=180)
    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert "RESEARCH_TO_RESULT_E2E_OK" in res.stdout
    assert r2r_server["live_leaks"] == [], f"Unexpected live calls: {r2r_server['live_leaks']}"

    records_line = next(
        line for line in res.stdout.splitlines() if line.startswith("R2R_RECORDS_JSON:")
    )
    records = json.loads(records_line.removeprefix("R2R_RECORDS_JSON:"))
    assert len(records) == 6
    if os.environ.get("PRINT_R2R_METRICS") == "1":
        print(records_line)

    # Server-side verification per business & width
    for rec in records:
        uid = rec["uid"]
        # Exactly 1 billed run used (Run again); 2 free setup calls refunded
        assert r2r_server["user_runs_completed"].get(uid, 0) == 1, rec
        assert r2r_server["user_runs_refunded"].get(uid, 0) == 2, rec
        assert r2r_server["call1_clients"][uid].calls == 1, rec
        assert r2r_server["call2_clients"][uid].calls == 2, rec

        doc = r2r_server["stores"][uid]["document"]
        research = doc["preferences"]["profile_meta"]["research"]
        past_ids = [p["id"] for p in research.get("past_posts", [])]
        first_ids = [p["id"] for p in research.get("first_posts", [])]
        # All 3 Run-1 drafts moved to past_posts; Run-2 drafts sit in first_posts
        for pid in rec["run1_ids"]:
            assert pid in past_ids, (uid, pid, past_ids)
        assert first_ids == rec["run2_ids"], (uid, first_ids, rec["run2_ids"])
        # Both Run-1 draft 1 and Run-1 draft 2 are marked posted in past_posts with preserved timestamps
        past_by_id = {p["id"]: p for p in research["past_posts"]}
        assert past_by_id[rec["run1_ids"][0]]["posted"] is True
        assert past_by_id[rec["run1_ids"][0]]["posted_at"] == rec["draft1_posted_at"]
        assert past_by_id[rec["run1_ids"][1]]["posted"] is True
        assert past_by_id[rec["run1_ids"][1]]["posted_at"] == rec["draft2_posted_at"]
        # Still exactly 1 campaign
        assert len(doc.get("campaigns") or []) == 1, (uid, doc.get("campaigns"))
        # Result saved with post_id & campaign_id
        outcomes = doc.get("outcomes") or []
        assert len(outcomes) == 1
        assert outcomes[0]["post_id"] == rec["run1_ids"][0]
        assert outcomes[0]["campaign_id"] == rec["campaign_id"]


def test_research_off_empty_states_work_and_promise_no_research_e2e(
    r2r_server: dict[str, Any],
) -> None:
    """Step 8: With RESEARCH_RUN_LIVE=false, Market and campaigns show honest empty states
    whose buttons lead somewhere that works (Create), with zero promise of unavailable research."""
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright + Chromium not installed in this environment")

    r2r_server["set_research_live"](False)
    base_url = r2r_server["base_url"]

    script = f"""
import json
import time
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

BASE = {base_url!r}

PROMISE_SUBSTRINGS = (
    "build my market view in setup",
    "see market opportunities",
    "pick an opportunity in market",
    "your offer, what buyers search for",
    "find who buys",
    "write my first 3 posts",
    "run again (uses 1 run)",
)


def block_external(route):
    url = route.request.url
    if url.startswith(BASE) or url.startswith("data:") or url.startswith("blob:"):
        route.continue_()
    else:
        route.abort()


records = []

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for width in (375, 1440):
            uid = f"u-r2r-off-{{width}}"
            ctx = browser.new_context(viewport={{"width": width, "height": 900}})
            ctx.route("**/*", block_external)
            ctx.add_cookies([{{"name": "muse_e2e_user", "value": uid, "url": BASE}}])
            page = ctx.new_page()
            errors = []
            api_calls = []
            page.on("pageerror", lambda e: errors.append(f"pageerror: {{e}}"))
            page.on("console", lambda m: errors.append(f"console.error: {{m.text}}") if m.type == "error" else None)
            page.on(
                "request",
                lambda r: api_calls.append((r.method, urlparse(r.url).path))
                if urlparse(r.url).path.startswith("/api/v1/")
                else None,
            )

            t0 = time.monotonic()
            # Finish step-1 setup with research OFF, then open /profile
            page.goto(BASE + "/welcome", wait_until="networkidle", timeout=20000)
            page.fill("#wkWorkLink", "https://cedar-ridge-prints.test/")
            page.click("#wkReadPagesBtn")
            page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)
            assert not page.locator("#wkStartMarketBtn").is_visible()
            page.click("#wkToRecsBtn")
            page.wait_for_selector("#wkScreenRecs:not([hidden])", timeout=15000)
            page.click("#wkOpenWorkspaceBtn")
            page.wait_for_selector("#msStageBar:not([hidden])", timeout=15000)

            page.locator('#msStageBar .ms-stage-step[data-stage="market"]').click()
            page.wait_for_selector("#cwMarketEmpty", state="visible", timeout=15000)
            page.wait_for_selector("#cwCampaignsEmpty", state="visible", timeout=15000)

            if width <= 480:
                ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
                assert ov <= 2, f"Overflow on research-off profile@{{width}}: {{ov}}px"

            # Neither Market nor Campaigns empty state may link to setup research (/welcome)
            market_btn = page.locator("#cwMarketEmpty a")
            cmp_btn = page.locator("#cwCampaignsEmpty a")
            assert market_btn.count() == 1 and cmp_btn.count() == 1
            m_href = market_btn.get_attribute("href") or ""
            c_href = cmp_btn.get_attribute("href") or ""
            assert not m_href.startswith("/welcome"), f"Market empty button opens setup research: {{m_href}}"
            assert not c_href.startswith("/welcome"), f"Campaigns empty button opens setup research: {{c_href}}"
            assert m_href.startswith("/today"), f"Market empty button should lead to Create: {{m_href}}"
            assert c_href.startswith("/today"), f"Campaigns empty button should lead to Create: {{c_href}}"

            # Nothing on the profile page promises research that can't run
            page_text = page.locator("main").inner_text().lower()
            for banned in PROMISE_SUBSTRINGS:
                assert banned not in page_text, f"Research-off page promised unavailable research: {{banned!r}}"

            # Clicking the Market empty state's button opens Create and works cleanly
            market_btn.click()
            page.wait_for_selector("#postCaption", state="visible", timeout=15000)
            assert "/today" in page.url
            if width <= 480:
                ov = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
                assert ov <= 2, f"Overflow on research-off Create@{{width}}: {{ov}}px"

            elapsed_ms = round((time.monotonic() - t0) * 1000)
            assert errors == [], f"Research-off errors@{{width}}: {{errors}}"
            records.append({{
                "business": "research_off",
                "width": width,
                "uid": uid,
                "elapsed_ms": elapsed_ms,
                "api_calls_total": len(api_calls),
            }})
            ctx.close()

        print("R2R_OFF_JSON:" + json.dumps(records))
        print("RESEARCH_OFF_EMPTY_STATES_OK")
    finally:
        browser.close()
"""

    try:
        res = subprocess.run([pw_python, "-c", script], capture_output=True, text=True, timeout=120)
    finally:
        r2r_server["set_research_live"](True)

    assert res.returncode == 0, f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    assert "RESEARCH_OFF_EMPTY_STATES_OK" in res.stdout
    if os.environ.get("PRINT_R2R_METRICS") == "1":
        for line in res.stdout.splitlines():
            if line.startswith("R2R_OFF_JSON:"):
                print(line)
    for width in (375, 1440):
        uid = f"u-r2r-off-{width}"
        assert r2r_server["user_runs_completed"].get(uid, 0) == 0
        assert r2r_server["user_runs_refunded"].get(uid, 0) == 0
        assert uid not in r2r_server["call1_clients"]
        assert uid not in r2r_server["call2_clients"]
