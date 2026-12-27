# ruff: noqa: E501
"""Round 5 tests: setup reads the link a creator actually pastes (Dec 9).

Covers:
- All 8 creator link kinds (own site, link-in-bio, Etsy, Instagram, LinkedIn, newsletter home,
  Amazon author, Goodreads) plus Facebook.
- Blocked links keep their channel (marked from link, not read) with zero fetches for
  BLOCKED_SCAN_HOSTS, and persist the channel id into preferences.access.channels.
- Suffix matching for `linkedin.com` (`notlinkedin.com` is still read).
- Shape-based link-in-bio recognition, channel merging, second-site admission before I/O,
  robots.txt refusal keeping the links page's result, and the 12-page total budget.
- Newsletter home extraction (About + recent posts as articles, zero fake gallery items,
  no other-writer Substack pollution, `channels.email` + `access.channels` with `email`).
- Playwright E2E on `/welcome` at 375 and 1440 (Etsy blocked flow + link-in-bio flow + no overflow).
"""

from __future__ import annotations

import importlib
import json
import os
import shutil
import socket
import subprocess
import sys
import textwrap
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
import pytest
import uvicorn
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.api.intel import BLOCKED_SCAN_HOSTS, scan_url
from src.api.main import app
from src.services import scan_guard
from src.services.accounts import AccountSession
from src.services.seller_profile import scan_site_for_profile
from src.utils.sitemap import HostRateLimiter

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "profile_sites"


async def _public_resolver(_host: str) -> list[str]:
    return ["93.184.216.34"]


def _fixture_file_for_path(site_dir: Path, path: str) -> Path:
    if path == "/":
        return site_dir / "index.html"
    rel = path.lstrip("/")
    html_candidate = site_dir / f"{rel}.html"
    if html_candidate.is_file():
        return html_candidate
    return site_dir / rel


def _multi_host_transport(
    host_map: dict[str, tuple[str, dict[str, Any]]],
    *,
    requested_urls: list[str] | None = None,
) -> httpx.MockTransport:
    """Offline MockTransport mapping multiple test hosts to fixture dirs or status behaviors."""

    def handler(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        if requested_urls is not None:
            requested_urls.append(url_str)
        parsed = urlparse(url_str)
        host = (parsed.hostname or "").lower()
        path = parsed.path.rstrip("/") or "/"
        entry = host_map.get(host)
        if entry is None:
            return httpx.Response(404, text="Not found")
        site_name, opts = entry
        if path == "/robots.txt":
            if opts.get("robots_disallow"):
                return httpx.Response(200, text="User-agent: *\nDisallow: /\n")
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if opts.get("status_code"):
            return httpx.Response(int(opts["status_code"]), text="")
        if opts.get("many_pages"):
            if path == "/sitemap.xml":
                urls = [f"<url><loc>https://{host}/</loc></url>"]
                urls.append(f"<url><loc>https://{host}/about</loc></url>")
                for idx in range(1, 21):
                    urls.append(f"<url><loc>https://{host}/products/quilt-{idx}</loc></url>")
                xml = (
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    + "".join(urls)
                    + "</urlset>"
                )
                return httpx.Response(200, text=xml, headers={"Content-Type": "application/xml"})
            if path == "/":
                return httpx.Response(
                    200,
                    text=(
                        "<html><head><title>Quilts by Betsy</title></head>"
                        "<body><h1>Quilts by Betsy</h1><a href='/about'>About</a></body></html>"
                    ),
                    headers={"Content-Type": "text/html"},
                )
            if path == "/about":
                return httpx.Response(
                    200,
                    text=(
                        "<html><head><title>About | Quilts by Betsy</title></head>"
                        "<body><h1>About</h1><p>Betsy sews heirloom patchwork quilts by hand in Vermont using natural cotton batting.</p></body></html>"
                    ),
                    headers={"Content-Type": "text/html"},
                )
            if path.startswith("/products/quilt-"):
                slug = path.rsplit("/", 1)[-1]
                return httpx.Response(
                    200,
                    text=(
                        f"<html><head><title>{slug.title()} | Quilts by Betsy</title>"
                        '<meta property="product:price:amount" content="180" />'
                        '<meta property="product:price:currency" content="USD" />'
                        f"</head><body><h1>{slug.title()}</h1><p>Handcrafted cotton quilt.</p></body></html>"
                    ),
                    headers={"Content-Type": "text/html"},
                )
            return httpx.Response(404, text="Not found")

        site_dir = FIXTURES_DIR / site_name
        if path == "/sitemap.xml":
            fp = site_dir / "sitemap.xml"
            if fp.is_file():
                text = fp.read_text(encoding="utf-8")
                rewrite_from = opts.get("rewrite_origin")
                if rewrite_from:
                    text = text.replace(rewrite_from, f"https://{host}")
                return httpx.Response(200, text=text, headers={"Content-Type": "application/xml"})
            return httpx.Response(404, text="Not found")
        fp = _fixture_file_for_path(site_dir, path)
        if fp.is_file():
            return httpx.Response(
                200,
                content=fp.read_bytes(),
                headers={"Content-Type": "text/html; charset=utf-8"},
            )
        return httpx.Response(404, text="Not found")

    return httpx.MockTransport(handler)


# ---------------------------------------------------------------------------
# 1. LinkedIn host blocking + suffix match
# ---------------------------------------------------------------------------


def test_linkedin_is_in_blocked_scan_hosts_with_suffix_match() -> None:
    assert "linkedin.com" in BLOCKED_SCAN_HOSTS
    assert scan_url("https://www.linkedin.com/in/navtejs/")[2] is True
    assert scan_url("https://linkedin.com/company/nplusalpha")[2] is True
    assert scan_url("https://uk.linkedin.com/in/consultant-jane")[2] is True
    # Suffix match only: a seller domain containing "linkedin.com" is still read.
    assert scan_url("https://notlinkedin.com")[2] is False
    assert scan_url("https://www.notlinkedin.com/about")[2] is False
    assert scan_url("https://linkedin.com.consultant.test/services")[2] is False


# ---------------------------------------------------------------------------
# 2. Blocked links keep their channel and make zero fetches
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw_url", "expected_platform", "expected_value"),
    [
        ("https://www.etsy.com/shop/QuiltsByBetsy", "etsy", "Etsy · QuiltsByBetsy"),
        ("https://www.instagram.com/quiltsbybetsy/", "instagram", "Instagram · @quiltsbybetsy"),
        ("https://www.facebook.com/QuiltsByBetsy/", "facebook", "Facebook · @QuiltsByBetsy"),
        (
            "https://www.linkedin.com/in/dana-reyes-growth/",
            "linkedin",
            "LinkedIn · dana-reyes-growth",
        ),
    ],
)
def test_blocked_host_keeps_channel_with_zero_fetch_and_honest_wording(
    monkeypatch: pytest.MonkeyPatch,
    raw_url: str,
    expected_platform: str,
    expected_value: str,
) -> None:
    fetched: list[str] = []

    async def fail_if_called(url: str, **_kwargs: Any) -> Any:
        fetched.append(url)
        raise AssertionError(f"Blocked host must not be fetched: {url}")

    saved_docs: list[dict[str, Any]] = []
    account = AccountSession(
        user_id="u-blocked-test",
        email="creator@example.test",
        email_verified=True,
        access_token="tok",
        session_id="sess",
    )

    async def fake_resolve(
        _req: Any, _res: Any = None, require_verified: bool = False
    ) -> AccountSession:
        return account

    async def fake_load(_acc: AccountSession) -> dict[str, Any]:
        return {"version": 1, "owner_id": account.user_id, "document": {"preferences": {}}}

    async def fake_save(
        _acc: AccountSession,
        doc: dict[str, Any],
        expected_version: int | None = None,
        expected_owner: str | None = None,
    ) -> dict[str, Any]:
        saved_docs.append(doc)
        return {"version": 2, "owner_id": account.user_id, "document": doc}

    monkeypatch.setattr("src.api.profile.scan_site_for_profile", fail_if_called)
    monkeypatch.setattr("src.api.profile.resolve_account", fake_resolve)
    monkeypatch.setattr("src.api.seller_memory.load_workspace", fake_load)
    monkeypatch.setattr("src.api.profile.save_workspace", fake_save)
    scan_guard.reset()

    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/profile/scan",
            json={"website_url": raw_url, "persist": True},
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert fetched == []
    assert body["blocked"] is True
    assert body["pages_read"] == 0
    reason = body["blocked_reason"]
    assert "does not allow automatic reading." in reason
    assert "we" in reason.lower()
    assert "muse" not in reason.lower()
    assert "\u2014" not in reason
    assert "website" in reason.lower() and "links page" in reason.lower()

    where_card = next(c for c in body["cards"] if c["id"] == "where_you_sell")
    entries = where_card["entries"]
    assert len(entries) == 1
    entry = entries[0]
    assert entry["key"] == f"channels.{expected_platform}"
    assert entry["value"] == expected_value
    assert entry["source"] == "user_input"
    assert entry["data"]["from_pasted_link"] is True
    assert entry["data"]["page_read"] is False

    # Persisted into workspace memory_entries AND preferences.access.channels
    assert len(saved_docs) == 1
    saved_prefs = saved_docs[0]["preferences"]
    assert expected_platform in saved_prefs["access"]["channels"]


@pytest.mark.parametrize(
    ("raw_url", "status_code", "expected_platform"),
    [
        ("https://www.amazon.com/stores/author/B001H6N72W", 429, "amazon_author"),
        ("https://www.goodreads.com/author/show/3184071.Claire_Bennett", 202, "goodreads"),
    ],
)
async def test_refused_amazon_and_goodreads_links_keep_channel_and_skip_sitemap(
    raw_url: str,
    status_code: int,
    expected_platform: str,
) -> None:
    requested: list[str] = []
    host = urlparse(raw_url).hostname or ""
    transport = _multi_host_transport(
        {host: ("sparse_site", {"status_code": status_code})},
        requested_urls=requested,
    )
    async with httpx.AsyncClient(transport=transport) as client:
        result = await scan_site_for_profile(
            raw_url,
            http_client=client,
            resolver=_public_resolver,
            rate_limiter=HostRateLimiter(0),
        )

    assert result.blocked is True
    assert result.pages_read == 0
    assert not any("sitemap" in u for u in requested)
    assert any(
        e.key == f"channels.{expected_platform}"
        and e.data.get("from_pasted_link") is True
        and e.data.get("page_read") is False
        for e in result.proposed_entries
    )
    assert "muse" not in result.blocked_reason.lower()
    assert "\u2014" not in result.blocked_reason


# ---------------------------------------------------------------------------
# 3. Link-in-bio pages: shape detection, following, admission, robots, 12-page cap
# ---------------------------------------------------------------------------


async def _admit_all(_url: str) -> bool:
    """The route's admission (reserve_scan_crawls + admit_scan_batch), always granted here."""
    return True


async def test_link_in_bio_without_an_admission_hook_follows_nothing() -> None:
    # A second site is crawled only through admission (Dec 10 review): a caller that passes
    # no admission hook gets the links page alone, and the own site is never fetched.
    requested: list[str] = []
    transport = _multi_host_transport(
        {
            "links.example.test": ("link_in_bio", {}),
            "quiltsbybetsy.test": (
                "art_shop",
                {"rewrite_origin": "https://cedar-ridge-prints.test"},
            ),
        },
        requested_urls=requested,
    )
    async with httpx.AsyncClient(transport=transport) as client:
        result = await scan_site_for_profile(
            "https://links.example.test/",
            http_client=client,
            resolver=_public_resolver,
            rate_limiter=HostRateLimiter(0),
        )
    assert result.pages_read == 1
    assert not any("quiltsbybetsy.test" in url for url in requested), requested


async def test_link_in_bio_recognized_by_shape_and_follows_own_site() -> None:
    requested: list[str] = []
    transport = _multi_host_transport(
        {
            "links.example.test": ("link_in_bio", {}),
            "quiltsbybetsy.test": (
                "art_shop",
                {"rewrite_origin": "https://cedar-ridge-prints.test"},
            ),
        },
        requested_urls=requested,
    )
    async with httpx.AsyncClient(transport=transport) as client:
        result = await scan_site_for_profile(
            "https://links.example.test/",
            http_client=client,
            resolver=_public_resolver,
            rate_limiter=HostRateLimiter(0),
            admit_extra_site=_admit_all,
        )

    assert not result.blocked
    assert result.primary_url.startswith("https://quiltsbybetsy.test")
    assert result.status_lines[0] == "We read your links page and quiltsbybetsy.test."
    assert result.pages_read <= 12
    assert len(result.discovered_items) >= 2
    assert result.story_about is not None
    # Never fetched sitemap on the links page host
    assert not any(u == "https://links.example.test/sitemap.xml" for u in requested)
    # All social, shop, and newsletter links from the links page became channel entries
    entry_keys = {e.key for e in result.proposed_entries}
    assert {"channels.etsy", "channels.instagram", "channels.substack"}.issubset(entry_keys)


async def test_link_in_bio_blocked_second_site_honors_robots_and_keeps_links_result() -> None:
    requested: list[str] = []
    transport = _multi_host_transport(
        {
            "links.example.test": ("link_in_bio_blocked_site", {}),
            "blocked-quilts.test": ("art_shop", {"robots_disallow": True}),
        },
        requested_urls=requested,
    )
    async with httpx.AsyncClient(transport=transport) as client:
        result = await scan_site_for_profile(
            "https://links.example.test/",
            http_client=client,
            resolver=_public_resolver,
            rate_limiter=HostRateLimiter(0),
            admit_extra_site=_admit_all,
        )

    assert not result.blocked
    assert result.pages_read == 1
    assert "We read your links page." in result.status_lines[0]
    # Checked robots.txt on blocked-quilts.test, then made ZERO page/sitemap fetches to it.
    followed_fetches = [u for u in requested if "blocked-quilts.test" in u]
    assert followed_fetches == ["https://blocked-quilts.test/robots.txt"]
    entry_keys = {e.key for e in result.proposed_entries}
    assert {"channels.etsy", "channels.instagram", "channels.newsletter"}.issubset(entry_keys)


def test_link_in_bio_followed_site_admitted_before_any_io(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Followed site MUST go through reserve_scan_crawls + admit_scan_batch BEFORE any I/O."""
    events: list[str] = []
    real_scan = scan_site_for_profile

    def transport_handler(request: httpx.Request) -> httpx.Response:
        host = (urlparse(str(request.url)).hostname or "").lower()
        events.append(f"fetch:{host}:{urlparse(str(request.url)).path}")
        inner = _multi_host_transport(
            {
                "links.example.test": ("link_in_bio", {}),
                "quiltsbybetsy.test": (
                    "art_shop",
                    {"rewrite_origin": "https://artshop.example.test"},
                ),
            }
        )
        return inner.handle_request(request)

    async def wrapped_scan(url: str, **kwargs: Any) -> Any:
        async with httpx.AsyncClient(transport=httpx.MockTransport(transport_handler)) as client:
            return await real_scan(
                url,
                http_client=client,
                resolver=_public_resolver,
                rate_limiter=HostRateLimiter(0),
                **kwargs,
            )

    orig_reserve = __import__(
        "src.api.profile", fromlist=["reserve_scan_crawls"]
    ).reserve_scan_crawls

    def spy_reserve(req: Any, res: Any, urls: list[str], max_urls: int, **kwargs: Any) -> None:
        for u in urls:
            events.append(f"reserve:{(urlparse(u).hostname or '').lower()}")
        orig_reserve(req, res, urls, max_urls, **kwargs)

    async def spy_admit(*, consume: bool = False) -> None:
        events.append("admit_batch")

    monkeypatch.setattr("src.api.profile.scan_site_for_profile", wrapped_scan)
    monkeypatch.setattr("src.api.profile.reserve_scan_crawls", spy_reserve)
    monkeypatch.setattr("src.services.scan_guard.admit_scan_batch", spy_admit)
    scan_guard.reset()

    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/profile/scan",
            json={"website_url": "https://links.example.test/", "persist": False},
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status_lines"][0] == "We read your links page and quiltsbybetsy.test."

    reserve_followed_idx = events.index("reserve:quiltsbybetsy.test")
    first_followed_fetch_idx = next(
        i for i, ev in enumerate(events) if ev.startswith("fetch:quiltsbybetsy.test:")
    )
    admit_after_reserve = next(
        i for i, ev in enumerate(events) if i > reserve_followed_idx and ev == "admit_batch"
    )
    assert reserve_followed_idx < admit_after_reserve < first_followed_fetch_idx


def test_link_in_bio_refused_admission_keeps_links_page_without_fetching_second_site(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fetched_hosts: list[str] = []
    real_scan = scan_site_for_profile

    def transport_handler(request: httpx.Request) -> httpx.Response:
        host = (urlparse(str(request.url)).hostname or "").lower()
        fetched_hosts.append(host)
        inner = _multi_host_transport(
            {
                "links.example.test": ("link_in_bio", {}),
                "quiltsbybetsy.test": ("art_shop", {}),
            }
        )
        return inner.handle_request(request)

    async def wrapped_scan(url: str, **kwargs: Any) -> Any:
        async with httpx.AsyncClient(transport=httpx.MockTransport(transport_handler)) as client:
            return await real_scan(
                url,
                http_client=client,
                resolver=_public_resolver,
                rate_limiter=HostRateLimiter(0),
                **kwargs,
            )

    calls = {"n": 0}

    def refuse_second_reserve(
        _req: Any, _res: Any, urls: list[str], _max_urls: int, **_kwargs: Any
    ) -> None:
        calls["n"] += 1
        if calls["n"] >= 2:
            raise HTTPException(429, "Rate limit reached")

    monkeypatch.setattr("src.api.profile.scan_site_for_profile", wrapped_scan)
    monkeypatch.setattr("src.api.profile.reserve_scan_crawls", refuse_second_reserve)
    scan_guard.reset()

    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/profile/scan",
            json={"website_url": "https://links.example.test/", "persist": False},
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert not body["blocked"]
    assert body["pages_read"] == 1
    assert "quiltsbybetsy.test" not in fetched_hosts
    where_card = next(c for c in body["cards"] if c["id"] == "where_you_sell")
    keys = {e["key"] for e in where_card["entries"]}
    assert {"channels.etsy", "channels.instagram", "channels.substack"}.issubset(keys)


async def test_link_in_bio_respects_12_page_budget_across_both_sites() -> None:
    requested: list[str] = []
    transport = _multi_host_transport(
        {
            "links.example.test": ("link_in_bio", {}),
            "quiltsbybetsy.test": ("art_shop", {"many_pages": True}),
        },
        requested_urls=requested,
    )
    async with httpx.AsyncClient(transport=transport) as client:
        result = await scan_site_for_profile(
            "https://links.example.test/",
            http_client=client,
            resolver=_public_resolver,
            rate_limiter=HostRateLimiter(0),
            admit_extra_site=_admit_all,
        )

    assert not result.blocked
    assert result.pages_read <= 12
    html_fetches = [
        u for u in requested if not u.endswith("/robots.txt") and not u.endswith("/sitemap.xml")
    ]
    assert len(html_fetches) <= 12
    assert result.status_lines[0] == "We read your links page and quiltsbybetsy.test."


# ---------------------------------------------------------------------------
# 4. Newsletter home: About + recent posts + `email` channel saved
# ---------------------------------------------------------------------------


def test_newsletter_home_reads_about_recent_posts_and_saves_email_channel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_scan = scan_site_for_profile
    transport = _multi_host_transport(
        {"fieldnotes.newsletter.test": ("newsletter_home", {})},
    )

    async def wrapped_scan(url: str, **kwargs: Any) -> Any:
        async with httpx.AsyncClient(transport=transport) as client:
            return await real_scan(
                url,
                http_client=client,
                resolver=_public_resolver,
                rate_limiter=HostRateLimiter(0),
                **kwargs,
            )

    saved_docs: list[dict[str, Any]] = []
    account = AccountSession(
        user_id="u-newsletter-author",
        email="author@example.test",
        email_verified=True,
        access_token="tok",
        session_id="sess",
    )

    async def fake_resolve(
        _req: Any, _res: Any = None, require_verified: bool = False
    ) -> AccountSession:
        return account

    async def fake_load(_acc: AccountSession) -> dict[str, Any]:
        return {"version": 1, "owner_id": account.user_id, "document": {"preferences": {}}}

    async def fake_save(
        _acc: AccountSession,
        doc: dict[str, Any],
        expected_version: int | None = None,
        expected_owner: str | None = None,
    ) -> dict[str, Any]:
        saved_docs.append(doc)
        return {"version": 2, "owner_id": account.user_id, "document": doc}

    monkeypatch.setattr("src.api.profile.scan_site_for_profile", wrapped_scan)
    monkeypatch.setattr("src.api.profile.resolve_account", fake_resolve)
    monkeypatch.setattr("src.api.seller_memory.load_workspace", fake_load)
    monkeypatch.setattr("src.api.profile.save_workspace", fake_save)
    scan_guard.reset()

    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/profile/scan",
            json={"website_url": "https://fieldnotes.newsletter.test/", "persist": True},
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert not body["blocked"]

    cards = {c["id"]: c for c in body["cards"]}
    # Story from /about
    diff_entries = cards["what_makes_you_different"]["entries"]
    assert len(diff_entries) == 1
    assert "Hannah Mercer" in diff_entries[0]["value"]

    # Recent posts as articles, zero fake gallery items from essay figures
    art_entries = cards["articles_you_wrote"]["entries"]
    assert len(art_entries) == 4
    art_titles = {e["title"] for e in art_entries}
    assert "Building a Quiet Writing Habit That Lasts" in art_titles
    assert "How I Outline a Novel on Three Index Cards" in art_titles
    assert cards["what_you_sell"]["entries"] == []

    # Saved as `channels.email` without other-writer Substack pollution
    where_entries = cards["where_you_sell"]["entries"]
    assert [e["key"] for e in where_entries] == ["channels.email"]
    assert where_entries[0]["value"].startswith("Newsletter")
    assert "otherwriter" not in json.dumps(where_entries).lower()

    # Persisted `email` into preferences.access.channels so Create defaults to Newsletter
    assert len(saved_docs) == 1
    assert saved_docs[0]["preferences"]["access"]["channels"][0] == "email"


# ---------------------------------------------------------------------------
# 5. Own site (table completeness check)
# ---------------------------------------------------------------------------


async def test_own_site_art_shop_still_reads_items_story_and_channels() -> None:
    transport = _multi_host_transport(
        {"cedar-ridge-prints.test": ("art_shop", {})},
    )
    async with httpx.AsyncClient(transport=transport) as client:
        result = await scan_site_for_profile(
            "https://cedar-ridge-prints.test/",
            http_client=client,
            resolver=_public_resolver,
            rate_limiter=HostRateLimiter(0),
        )
    assert not result.blocked
    assert result.creator_kind == "art"
    assert len(result.discovered_items) >= 3
    assert result.story_about is not None


# ---------------------------------------------------------------------------
# 6. Playwright E2E on /welcome at 375 and 1440
# ---------------------------------------------------------------------------


def _find_playwright_python() -> str | None:
    for candidate in (
        os.environ.get("PLAYWRIGHT_PYTHON"),
        "/usr/bin/python3",
        sys.executable,
        shutil.which("python3") or "",
    ):
        if not candidate or not Path(candidate).exists():
            continue
        probe = subprocess.run(
            [candidate, "-c", "import playwright.sync_api"],
            capture_output=True,
            text=True,
            check=False,
        )
        if probe.returncode == 0:
            return candidate
    return None


@pytest.fixture
def creator_links_server(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Local 127.0.0.1 server with offline fixtures for Etsy blocked & link-in-bio E2E."""
    real_scan = scan_site_for_profile
    transport = _multi_host_transport(
        {
            "links.example.test": ("link_in_bio", {}),
            "quiltsbybetsy.test": (
                "art_shop",
                {"rewrite_origin": "https://cedar-ridge-prints.test"},
            ),
        }
    )

    async def fake_scan(primary_url: str, **kwargs: Any) -> Any:
        async with httpx.AsyncClient(transport=transport) as client:
            return await real_scan(
                primary_url,
                http_client=client,
                resolver=_public_resolver,
                rate_limiter=HostRateLimiter(0),
                **kwargs,
            )

    async def fake_resolve(_req: Any, _res: Any = None, require_verified: bool = False) -> None:
        if require_verified:
            raise HTTPException(401, "Sign in required")
        return None

    async def fake_snapshot(_acc: Any) -> dict[str, Any]:
        return {"configured": True, "user": None, "usage": None, "live_available": False}

    for mod_name in ("src.api.accounts", "src.api.profile", "src.api.onboarding"):
        mod = importlib.import_module(mod_name)
        if hasattr(mod, "resolve_account"):
            monkeypatch.setattr(mod, "resolve_account", fake_resolve)
        if hasattr(mod, "snapshot"):
            monkeypatch.setattr(mod, "snapshot", fake_snapshot)
    monkeypatch.setattr("src.api.profile.scan_site_for_profile", fake_scan)
    scan_guard.reset()

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(50):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                break
        except OSError:
            time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)
    scan_guard.reset()


def test_welcome_etsy_blocked_and_link_in_bio_e2e_at_375_and_1440(
    creator_links_server: str,
) -> None:
    pw_python = _find_playwright_python()
    if pw_python is None:
        pytest.skip("Playwright Python runtime unavailable")

    shots_dir = ""
    if os.environ.get("CAPTURE_CREATOR_LINKS_SHOTS") == "1":
        out = (
            Path(__file__).resolve().parents[1]
            / "docs"
            / "launch"
            / "screenshots"
            / "creator-links-dec09"
        )
        out.mkdir(parents=True, exist_ok=True)
        shots_dir = str(out)

    script = textwrap.dedent(
        """
        import os, sys
        from playwright.sync_api import sync_playwright

        base = sys.argv[1]
        shots = sys.argv[2]

        with sync_playwright() as p:
            browser = p.chromium.launch()
            for width, height in ((375, 812), (1440, 900)):
                # Flow 1: Etsy blocked link -> honest line, both next steps, saved channel, no overflow
                ctx = browser.new_context(viewport={"width": width, "height": height})
                page = ctx.new_page()
                page.goto(f"{base}/welcome", wait_until="networkidle")
                page.fill("#wkWorkLink", "https://www.etsy.com/shop/QuiltsByBetsy")
                page.click("#wkReadPagesBtn")
                page.wait_for_selector("#wkBlockedBox:not([hidden])", timeout=10000)

                blocked_line = page.locator("#wkBlockedLine").inner_text()
                assert "www.etsy.com does not allow automatic reading." in blocked_line, blocked_line
                assert "website" in blocked_line.lower() and "links page" in blocked_line.lower(), blocked_line
                assert "muse" not in blocked_line.lower(), blocked_line
                assert "\\u2014" not in blocked_line, blocked_line

                assert page.locator("#wkAddMyselfBtn").is_visible()
                assert page.locator("#wkTryAnotherLinkBtn").is_visible()

                saved_el = page.locator("#wkBlockedSaved")
                assert saved_el.is_visible()
                saved_txt = saved_el.inner_text()
                assert "Etsy · QuiltsByBetsy" in saved_txt, saved_txt
                assert "from your link" in saved_txt.lower(), saved_txt

                if width == 375:
                    overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
                    assert not overflow, "Horizontal overflow on blocked Etsy view at 375px"
                if shots:
                    page.screenshot(path=os.path.join(shots, f"etsy-blocked-{width}.png"), full_page=False)

                # Clicking Add my items myself -> Skip to profile shows saved Etsy entry marked From your link
                page.click("#wkAddMyselfBtn")
                page.wait_for_selector("#wkScreenGaps:not([hidden])", timeout=10000)
                page.click("#wkGapsSkipBtn")
                page.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=10000)
                if not page.locator("#where_you_sell").is_visible():
                    page.click("#wkProfileDetails > summary")  # the cards start folded
                where_txt = page.locator("#where_you_sell").inner_text()
                assert "Etsy · QuiltsByBetsy" in where_txt, where_txt
                assert "From your link (not read)" in where_txt, where_txt
                ctx.close()

                # Flow 2: Link-in-bio page -> follows quiltsbybetsy.test + status line + channels, no overflow
                ctx2 = browser.new_context(viewport={"width": width, "height": height})
                page2 = ctx2.new_page()
                page2.goto(f"{base}/welcome", wait_until="networkidle")
                page2.fill("#wkWorkLink", "https://links.example.test/")
                page2.click("#wkReadPagesBtn")
                page2.wait_for_selector("#wkScreenProfile:not([hidden])", timeout=15000)

                page2.click("#wkProfileDetails > summary")  # the cards start folded
                status_txt = page2.locator("#wkProfileScanSummary").inner_text()
                assert "We read your links page and quiltsbybetsy.test." in status_txt, status_txt
                where_txt2 = page2.locator("#where_you_sell").inner_text()
                assert "Etsy · QuiltsByBetsy" in where_txt2, where_txt2
                assert "Instagram · @" in where_txt2, where_txt2
                assert "Substack · quiltsbybetsy" in where_txt2, where_txt2

                if width == 375:
                    overflow2 = page2.evaluate("document.documentElement.scrollWidth > window.innerWidth")
                    assert not overflow2, "Horizontal overflow on link-in-bio view at 375px"
                if shots:
                    page2.screenshot(path=os.path.join(shots, f"link-in-bio-{width}.png"), full_page=False)
                ctx2.close()
            browser.close()
        print("E2E_OK")
        """
    )

    proc = subprocess.run(
        [pw_python, "-c", script, creator_links_server, shots_dir],
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    assert proc.returncode == 0, (
        f"Playwright failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )
    assert "E2E_OK" in proc.stdout
