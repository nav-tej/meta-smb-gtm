"""Linear-time O(n) HTML parsing guard tests for public profile & storefront scans (Dec 8).

Every hostile 512 KB shape (MAX_PRODUCT_PAGE_BYTES) must finish `extract_page_metadata` in under
1.5 s on both `/about` and `/gallery.html`, and a whole fixture-site scan containing a hostile
512 KB page must finish in under 10 s.
"""

from __future__ import annotations

import contextlib
import signal
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
import respx

from src.services.seller_profile import scan_site_for_profile
from src.services.social_extract import extract_social_handles
from src.utils.sitemap import (
    MAX_PRODUCT_PAGE_BYTES,
    HostRateLimiter,
    crawl_listing_page_fallback,
    extract_ld_json_price,
    extract_page_metadata,
)

FIXTURES_ROOT = Path(__file__).parent / "fixtures" / "profile_sites"

# Every tag listed in the Dec 8 linear-scan brief tables, plus extra parsed HTML tags.
TABLE_TAGS: tuple[str, ...] = (
    "div",
    "li",
    "nav",
    "header",
    "footer",
    "a",
    "figure",
    "section",
    "article",
    "script",
    "style",
    "button",
    "h1",
    "h2",
    "h3",
    "p",
    "img",
    "meta",
    "span",
    "link",
    "ul",
    "main",
    "picture",
    "source",
    "blockquote",
    "title",
    "address",
)

PAGE_URLS: tuple[str, ...] = (
    "https://seller.example/about",
    "https://seller.example/gallery.html",
)

MAX_SINGLE_PAGE_SECONDS = 1.5
HARD_ALARM_SECONDS = 4
MAX_SITE_SCAN_SECONDS = 10.0


class _ParseTimeout(BaseException):
    """Raised on SIGALRM so `except Exception` can never swallow a non-linear stall."""


@contextlib.contextmanager
def _hard_timeout(seconds: int, label: str) -> Iterator[None]:
    """Interrupt catastrophic regex backtracking cleanly instead of stalling pytest for minutes."""
    if not hasattr(signal, "SIGALRM") or threading.current_thread() is not threading.main_thread():
        yield
        return

    def _on_alarm(_signum: int, _frame: object) -> None:
        raise _ParseTimeout(f"{label} stalled past {seconds}s (non-linear parse regression)")

    prev = signal.signal(signal.SIGALRM, _on_alarm)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, prev)


def _repeat_to_512kb(chunk: str) -> str:
    reps = max(1, MAX_PRODUCT_PAGE_BYTES // len(chunk))
    return f"<html><body>{chunk * reps}</body></html>"


def _make_special_512kb(kind: str) -> str:
    if kind == "unclosed_bio_quote":
        prefix = '<div class="bio '
        reps = max(1, (MAX_PRODUCT_PAGE_BYTES - len(prefix)) // 4)
        body = prefix + ("bio " * reps)
    elif kind == "unclosed_nav_single":
        prefix = "<nav "
        reps = max(1, (MAX_PRODUCT_PAGE_BYTES - len(prefix)) // 2)
        body = prefix + ("x " * reps)
    elif kind == "unclosed_nav_repeated":
        reps = max(1, MAX_PRODUCT_PAGE_BYTES // 5)
        body = "<nav " * reps
    elif kind == "unclosed_comment_single":
        prefix = "<!-- "
        reps = max(1, (MAX_PRODUCT_PAGE_BYTES - len(prefix)) // 2)
        body = prefix + ("x " * reps)
    elif kind == "unclosed_comment_repeated":
        reps = max(1, MAX_PRODUCT_PAGE_BYTES // 5)
        body = "<!-- " * reps
    elif kind == "unclosed_a_href":
        reps = max(1, MAX_PRODUCT_PAGE_BYTES // 9)
        body = '<a href="' * reps
    elif kind == "repeated_h2_about":
        chunk = "<h2>About</h2>"
        body = chunk * (MAX_PRODUCT_PAGE_BYTES // len(chunk))
    elif kind == "deep_nested_cards":
        chunk = '<div class="card"><img src="/x.jpg">'
        body = chunk * (MAX_PRODUCT_PAGE_BYTES // len(chunk))
    elif kind == "repeated_blockquote":
        chunk = "<blockquote>"
        body = chunk * (MAX_PRODUCT_PAGE_BYTES // len(chunk))
    elif kind == "eof_truncated_div":
        return "<html><body>" + ("<div " * (MAX_PRODUCT_PAGE_BYTES // 5))
    elif kind == "eof_truncated_a_href":
        return "<html><body>" + ('<a href="' * (MAX_PRODUCT_PAGE_BYTES // 9))
    elif kind == "eof_truncated_comment":
        return "<html><body>" + ("<!-- " * (MAX_PRODUCT_PAGE_BYTES // 5))
    else:
        raise ValueError(f"Unknown special shape: {kind}")
    return f"<html><body>{body}</body></html>"


@pytest.mark.parametrize("tag", TABLE_TAGS)
@pytest.mark.parametrize("with_class", [False, True], ids=["bare", "with_class"])
def test_extract_page_metadata_linear_for_all_table_tags_at_512kb(
    tag: str, with_class: bool
) -> None:
    chunk = f'<{tag} class="' if with_class else f"<{tag} "
    doc = _repeat_to_512kb(chunk)
    for page_url in PAGE_URLS:
        label = f"{chunk!r} @ {page_url}"
        t0 = time.perf_counter()
        with _hard_timeout(HARD_ALARM_SECONDS, label):
            meta = extract_page_metadata(doc, page_url=page_url)
        dt = time.perf_counter() - t0
        assert dt < MAX_SINGLE_PAGE_SECONDS, (
            f"{label} took {dt:.3f}s (>= {MAX_SINGLE_PAGE_SECONDS}s)"
        )
        assert meta is not None


@pytest.mark.parametrize(
    "kind",
    [
        "unclosed_bio_quote",
        "unclosed_nav_single",
        "unclosed_nav_repeated",
        "unclosed_comment_single",
        "unclosed_comment_repeated",
        "unclosed_a_href",
        "repeated_h2_about",
        "deep_nested_cards",
        "repeated_blockquote",
        "eof_truncated_div",
        "eof_truncated_a_href",
        "eof_truncated_comment",
    ],
)
def test_extract_page_metadata_linear_for_special_unclosed_shapes_at_512kb(kind: str) -> None:
    doc = _make_special_512kb(kind)
    for page_url in PAGE_URLS:
        label = f"{kind} @ {page_url}"
        t0 = time.perf_counter()
        with _hard_timeout(HARD_ALARM_SECONDS, label):
            meta = extract_page_metadata(doc, page_url=page_url)
        dt = time.perf_counter() - t0
        assert dt < MAX_SINGLE_PAGE_SECONDS, (
            f"{label} took {dt:.3f}s (>= {MAX_SINGLE_PAGE_SECONDS}s)"
        )
        assert meta is not None


@pytest.mark.parametrize("chunk", ["<script ", "<meta ", "<a ", '<a href="', "<!-- "])
def test_social_extract_and_ld_json_price_linear_at_512kb(chunk: str) -> None:
    doc = _repeat_to_512kb(chunk)

    t0 = time.perf_counter()
    with _hard_timeout(HARD_ALARM_SECONDS, f"extract_social_handles({chunk!r})"):
        socials = extract_social_handles(doc)
    dt_social = time.perf_counter() - t0
    assert dt_social < MAX_SINGLE_PAGE_SECONDS, f"social_extract {chunk!r} took {dt_social:.3f}s"
    assert socials == []

    t0 = time.perf_counter()
    with _hard_timeout(HARD_ALARM_SECONDS, f"extract_ld_json_price({chunk!r})"):
        price = extract_ld_json_price(doc)
    dt_ld = time.perf_counter() - t0
    assert dt_ld < MAX_SINGLE_PAGE_SECONDS, f"extract_ld_json_price {chunk!r} took {dt_ld:.3f}s"
    assert price is None


@pytest.mark.asyncio
@respx.mock
async def test_crawl_listing_page_fallback_linear_at_256kb() -> None:
    hostile = "<html><body>" + ('<a href="' * (256 * 1024 // 9)) + "</body></html>"
    url = "https://shop-fallback.test/listings"
    respx.get(url).mock(return_value=httpx.Response(200, text=hostile))

    async def _public_resolver(_host: str) -> list[str]:
        return ["93.184.216.34"]

    t0 = time.perf_counter()
    async with httpx.AsyncClient() as client:
        with _hard_timeout(HARD_ALARM_SECONDS, "crawl_listing_page_fallback"):
            entries = await crawl_listing_page_fallback(
                url,
                client,
                resolver=_public_resolver,
                rate_limiter=HostRateLimiter(0),
            )
    dt = time.perf_counter() - t0
    assert dt < MAX_SINGLE_PAGE_SECONDS, f"crawl_listing_page_fallback took {dt:.3f}s"
    assert entries == []


@pytest.mark.asyncio
@respx.mock
async def test_whole_fixture_site_scan_with_one_hostile_512kb_page_finishes_under_10s() -> None:
    """Whole profile scan with one hostile 512 KB page still finishes quickly and cleanly."""
    site_dir = FIXTURES_ROOT / "static_gallery"
    origin = "https://sunlit-studio.test"

    hostile_page = (
        "<html><head><title>Prints — Sunlit Studio</title></head><body>"
        + ("<nav " * 36000)
        + '<div class="bio '
        + ("bio " * 45000)
        + "<!-- "
        + ("x " * 90000)
        + "</body></html>"
    )
    assert len(hostile_page.encode("utf-8")) >= MAX_PRODUCT_PAGE_BYTES

    respx.get(f"{origin}/robots.txt").mock(return_value=httpx.Response(404))
    respx.get(f"{origin}/sitemap.xml").mock(
        return_value=httpx.Response(200, text=(site_dir / "sitemap.xml").read_text())
    )
    respx.get(f"{origin}/sitemap_index.xml").mock(return_value=httpx.Response(404))
    respx.get(f"{origin}/").mock(
        return_value=httpx.Response(200, text=(site_dir / "index.html").read_text())
    )
    respx.get(f"{origin}/gallery").mock(
        return_value=httpx.Response(200, text=(site_dir / "gallery.html").read_text())
    )
    # Replace /prints with a hostile 512 KB page.
    respx.get(f"{origin}/prints").mock(return_value=httpx.Response(200, text=hostile_page))
    blog_html = (site_dir / "blog" / "post-1.html").read_text()
    for i in range(1, 13):
        respx.get(f"{origin}/blog/post-{i}").mock(return_value=httpx.Response(200, text=blog_html))
    respx.get(f"{origin}/tag/coastal").mock(return_value=httpx.Response(200, text=blog_html))
    respx.get(f"{origin}/2021/news").mock(return_value=httpx.Response(200, text=blog_html))

    async def _public_resolver(_host: str) -> list[str]:
        return ["93.184.216.34"]

    t0 = time.perf_counter()
    async with httpx.AsyncClient() as client:
        with _hard_timeout(int(MAX_SITE_SCAN_SECONDS), "whole fixture scan with hostile page"):
            result = await scan_site_for_profile(
                f"{origin}/",
                http_client=client,
                resolver=_public_resolver,
                rate_limiter=HostRateLimiter(0),
            )
    dt = time.perf_counter() - t0

    assert dt < MAX_SITE_SCAN_SECONDS, (
        f"Whole site scan took {dt:.3f}s (>= {MAX_SITE_SCAN_SECONDS}s)"
    )
    assert not result.blocked
    assert f"{origin}/prints" in result.source_urls
    # Non-hostile gallery works and homepage Artist statement still extracted cleanly.
    titles = {item["title"] for item in result.discovered_items}
    assert "Morning Fog Over Bay" in titles
    assert "Terracotta Courtyard" in titles
    assert any(
        e.key == "story.about" and "Mira Patel paints quiet coastal horizons" in e.value
        for e in result.proposed_entries
    )
