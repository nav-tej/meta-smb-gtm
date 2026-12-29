"""Sitemap discovery, SSRF-guarded fetching, and safe XML/HTML parsing helpers.

Parses XML exclusively with `defusedxml` (never `xml.etree` on untrusted bytes).
Handles `<urlset>`, `<sitemapindex>`, gzipped sitemaps, `robots.txt` rules, and HTML
`<title>` / listing fallback extraction while enforcing SSRF, redirect, and size guards.
"""

from __future__ import annotations

import asyncio
import html
import ipaddress
import json
import logging
import re
import socket
import time
import zlib
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import Any, Literal
from urllib.parse import urljoin, urlparse, urlunparse
from xml.etree.ElementTree import Element  # Type annotation only; parsing uses defusedxml

import httpx
from defusedxml import DefusedXmlException
from defusedxml import ElementTree as SafeET

from src.config import get_settings
from src.models.intel import SitemapEntry, UrlBucket

logger = logging.getLogger(__name__)

MAX_SITEMAP_BYTES = 10 * 1024 * 1024  # 10 MB cap (raw and gzip-decompressed)
MAX_HTML_HEAD_BYTES = 64 * 1024  # 64 KB cap when reading <head>/<title>
# Product pages: WooCommerce and Fine Art America emit schema.org offers late in the body
MAX_PRODUCT_PAGE_BYTES = 512 * 1024
MAX_LISTING_FALLBACK_BYTES = 256 * 1024  # 256 KB cap for no-sitemap shop page fallback
MAX_REDIRECTS = 5
DEFAULT_REQUEST_TIMEOUT = httpx.Timeout(15.0, connect=5.0)

ResolverFn = Callable[[str], Awaitable[list[str]]]

_BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata",
        "metadata.google.internal",
        "instance-data",
    }
)
_CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")

_ZERO_AMOUNT_RE = re.compile(r"0+(?:\.0+)?")
_PRICE_TEXT_RE = re.compile(r"(?:USD\s*\$|\$|£|€)\s?\d{1,5}(?:,\d{3})*(?:\.\d{2})?")


class SitemapError(Exception):
    """Raised when sitemap discovery, SSRF validation, fetching, or XML parsing fails."""


@dataclass(slots=True)
class ParsedSitemap:
    """Discriminated result from parsing a sitemap XML document."""

    kind: Literal["index", "urlset"]
    child_sitemaps: list[str] = field(default_factory=list)
    entries: list[SitemapEntry] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class RobotsRule:
    allow: bool
    pattern: re.Pattern[str]
    length: int


@dataclass(slots=True)
class RobotsPolicy:
    """Parsed `robots.txt` directives for a competitor origin.

    Matching follows RFC 9309 (`*` and `$` wildcards, longest match wins, Allow wins ties).
    `urllib.robotparser` treats `*` literally, so rules like `/profiles/*/art/*` would be ignored.
    """

    sitemap_urls: list[str] = field(default_factory=list)
    rules: list[RobotsRule] = field(default_factory=list)
    user_agent: str = "*"

    def is_allowed(self, url: str) -> bool:
        parsed = urlparse(url)
        target = (parsed.path or "/") + (f"?{parsed.query}" if parsed.query else "")
        best: RobotsRule | None = None
        for rule in self.rules:
            if not rule.pattern.match(target):
                continue
            if best is None or (rule.length, rule.allow) > (best.length, best.allow):
                best = rule
        return best is None or best.allow


def _compile_robots_pattern(path_pattern: str) -> re.Pattern[str]:
    anchored = path_pattern.endswith("$")
    body = path_pattern[:-1] if anchored else path_pattern
    regex = ".*".join(re.escape(part) for part in body.split("*"))
    return re.compile(regex + ("$" if anchored else ""))


def parse_robots_txt(text: str, user_agent: str) -> RobotsPolicy:
    """Parse robots.txt, applying the group for our product token if present, else `*`."""
    token = user_agent.split("/", 1)[0].strip().lower()
    groups: list[tuple[list[str], list[RobotsRule]]] = []
    sitemap_urls: list[str] = []
    agents: list[str] = []
    rules: list[RobotsRule] = []
    in_rules = False

    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, value = (part.strip() for part in line.split(":", 1))
        key = key.lower()
        if key == "sitemap":
            if value.startswith(("http://", "https://")) and value not in sitemap_urls:
                sitemap_urls.append(value)
        elif key == "user-agent":
            if in_rules:
                groups.append((agents, rules))
                agents, rules, in_rules = [], [], False
            agents.append(value.lower())
        elif key in {"allow", "disallow"}:
            in_rules = True
            if agents and value:
                rules.append(RobotsRule(key == "allow", _compile_robots_pattern(value), len(value)))
    if agents:
        groups.append((agents, rules))

    specific = [rs for names, rs in groups if token in names]
    chosen = specific or [rs for names, rs in groups if "*" in names]
    return RobotsPolicy(
        sitemap_urls=sitemap_urls,
        rules=[rule for rs in chosen for rule in rs],
        user_agent=user_agent,
    )


class HostRateLimiter:
    """Simple per-host async rate limiter for polite crawling."""

    def __init__(self, min_interval_seconds: float = 0.05) -> None:
        self._min_interval = min_interval_seconds
        self._locks: dict[str, asyncio.Lock] = {}
        self._last_request_at: dict[str, float] = {}

    async def wait(self, host: str) -> None:
        if self._min_interval <= 0:
            return
        key = host.lower()
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            now = time.monotonic()
            last = self._last_request_at.get(key)
            if last is not None:
                elapsed = now - last
                if elapsed < self._min_interval:
                    await asyncio.sleep(self._min_interval - elapsed)
            self._last_request_at[key] = time.monotonic()


def normalize_competitor_url(raw_url: str) -> str:
    """Normalize a bare domain or URL (e.g. `fineartamerica.com`) into a full `https://` URL."""
    cleaned = raw_url.strip()
    if not cleaned:
        raise SitemapError("Competitor URL must not be empty.")
    if "://" not in cleaned:
        cleaned = f"https://{cleaned}"
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise SitemapError(f"Unsupported URL scheme '{parsed.scheme}'. Only http/https allowed.")
    if not parsed.hostname:
        raise SitemapError(f"Invalid URL '{raw_url}': missing hostname.")
    normalized_path = parsed.path or "/"
    return urlunparse(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            normalized_path,
            "",
            parsed.query,
            "",
        )
    )


def extract_origin(url: str) -> str:
    """Return `scheme://netloc` for a normalized URL."""
    parsed = urlparse(normalize_competitor_url(url))
    return f"{parsed.scheme}://{parsed.netloc}"


def _is_disallowed_ip(raw_ip: str) -> bool:
    """Return True if an IP falls in private, loopback, link-local, metadata, or reserved space."""
    # Strip IPv6 zone IDs if any (e.g. fe80::1%lo0)
    ip_part = raw_ip.split("%", 1)[0]
    addr = ipaddress.ip_address(ip_part)
    if (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
        or not addr.is_global
    ):
        return True
    return isinstance(addr, ipaddress.IPv4Address) and addr in _CGNAT_NETWORK


async def default_resolve_host(hostname: str) -> list[str]:
    """Resolve `hostname` via the event loop's non-blocking `getaddrinfo`."""
    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror as err:
        raise SitemapError(f"Could not resolve hostname '{hostname}': {err}") from err
    ips = [str(info[4][0]) for info in infos if info[4]]
    if not ips:
        raise SitemapError(f"Hostname '{hostname}' resolved to zero IP addresses.")
    return ips


async def validate_safe_url(url: str, *, resolver: ResolverFn | None = None) -> str:
    """Validate scheme, hostname, and resolved IPs against SSRF rules."""
    parsed = urlparse(url.strip())
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"}:
        raise SitemapError(f"SSRF guard blocked non-HTTP scheme '{scheme}'.")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise SitemapError("SSRF guard blocked URL with empty hostname.")

    if (
        hostname in _BLOCKED_HOSTNAMES
        or hostname.endswith(".localhost")
        or hostname.endswith(".local")
        or hostname.endswith(".internal")
    ):
        raise SitemapError(f"SSRF guard blocked internal hostname '{hostname}'.")

    # Check IP literals directly without DNS
    try:
        ipaddress.ip_address(hostname)
        is_ip_literal = True
    except ValueError:
        is_ip_literal = False

    if is_ip_literal:
        if _is_disallowed_ip(hostname):
            raise SitemapError(f"SSRF guard blocked disallowed IP address '{hostname}'.")
        return url

    resolve = resolver or default_resolve_host
    resolved_ips = await resolve(hostname)
    if not resolved_ips:
        raise SitemapError(f"Hostname '{hostname}' returned no IP addresses.")

    for ip_str in resolved_ips:
        try:
            disallowed = _is_disallowed_ip(ip_str)
        except ValueError as err:
            raise SitemapError(f"Invalid IP '{ip_str}' resolved for '{hostname}'.") from err
        if disallowed:
            raise SitemapError(
                f"SSRF guard blocked '{hostname}' resolving to non-public IP '{ip_str}'."
            )

    return url


def _is_gzip_payload(url: str, raw_bytes: bytes) -> bool:
    path = urlparse(url).path.lower()
    return path.endswith(".gz") or raw_bytes[:2] == b"\x1f\x8b"


def _decompress_gzip_bounded(compressed: bytes, max_bytes: int) -> bytes:
    """Decompress gzip payload while strictly capping decompressed output size."""
    decompressor = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        output = decompressor.decompress(compressed, max_length=max_bytes + 1)
        if not decompressor.unconsumed_tail:
            output += decompressor.flush(max_bytes + 1 - len(output))
    except zlib.error as err:
        raise SitemapError(f"Invalid gzip sitemap payload: {err}") from err

    if len(output) > max_bytes or decompressor.unconsumed_tail:
        raise SitemapError(f"Decompressed gzip sitemap exceeded {max_bytes} byte safety limit.")
    return output


async def _fetch_bytes_guarded(
    url: str,
    client: httpx.AsyncClient,
    *,
    max_bytes: int,
    truncate_on_limit: bool = False,
    resolver: ResolverFn | None = None,
    rate_limiter: HostRateLimiter | None = None,
    user_agent: str | None = None,
) -> tuple[int, bytes, str]:
    """Fetch `url` with SSRF validation on initial hop and every redirect.

    Returns `(status_code, body_bytes, final_url)`.
    """
    ua = user_agent or get_settings().crawler_user_agent
    current_url = await validate_safe_url(url, resolver=resolver)

    for _hop in range(MAX_REDIRECTS + 1):
        host = urlparse(current_url).hostname or ""
        if rate_limiter is not None and host:
            await rate_limiter.wait(host)

        try:
            async with client.stream(
                "GET",
                current_url,
                headers={"User-Agent": ua, "Accept-Encoding": "identity"},
                follow_redirects=False,
            ) as response:
                if response.is_redirect:
                    location = response.headers.get("location")
                    if not location:
                        raise SitemapError(f"Redirect from '{current_url}' missing Location.")
                    next_url = urljoin(current_url, location.strip())
                    current_url = await validate_safe_url(next_url, resolver=resolver)
                    continue

                status = response.status_code
                if status >= 400:
                    return status, b"", current_url

                content_length = response.headers.get("content-length")
                if (
                    not truncate_on_limit
                    and content_length
                    and content_length.isdigit()
                    and int(content_length) > max_bytes
                ):
                    raise SitemapError(
                        f"Response at '{current_url}' declared {content_length} bytes "
                        f"(exceeds {max_bytes} limit)."
                    )

                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes(chunk_size=16_384):
                    total += len(chunk)
                    if total > max_bytes:
                        if truncate_on_limit:
                            overflow = total - max_bytes
                            keep = chunk[:-overflow] if overflow < len(chunk) else b""
                            if keep:
                                chunks.append(keep)
                            break
                        raise SitemapError(
                            f"Response from '{current_url}' exceeded {max_bytes} byte limit."
                        )
                    chunks.append(chunk)

                return status, b"".join(chunks), current_url
        except httpx.HTTPError as err:
            raise SitemapError(f"HTTP error fetching '{current_url}': {err}") from err

    raise SitemapError(f"Exceeded maximum redirects ({MAX_REDIRECTS}) fetching '{url}'.")


async def fetch_sitemap(
    url: str,
    client: httpx.AsyncClient,
    *,
    max_bytes: int = MAX_SITEMAP_BYTES,
    resolver: ResolverFn | None = None,
    rate_limiter: HostRateLimiter | None = None,
) -> bytes:
    """Fetch a sitemap URL with SSRF guard, redirect re-validation, size cap, and gunzip."""
    status, raw_bytes, final_url = await _fetch_bytes_guarded(
        url,
        client,
        max_bytes=max_bytes,
        truncate_on_limit=False,
        resolver=resolver,
        rate_limiter=rate_limiter,
    )
    if status != 200:
        raise SitemapError(f"Failed to fetch sitemap '{url}' (HTTP {status}).")

    if _is_gzip_payload(final_url, raw_bytes):
        return _decompress_gzip_bounded(raw_bytes, max_bytes=max_bytes)
    return raw_bytes


async def fetch_robots_policy(
    origin: str,
    client: httpx.AsyncClient,
    *,
    resolver: ResolverFn | None = None,
    rate_limiter: HostRateLimiter | None = None,
) -> RobotsPolicy:
    """Fetch and parse `/robots.txt` for `origin`, extracting `Sitemap:` URLs and disallow rules."""
    ua = get_settings().crawler_user_agent
    robots_url = f"{origin.rstrip('/')}/robots.txt"
    try:
        status, body, _ = await _fetch_bytes_guarded(
            robots_url,
            client,
            max_bytes=512 * 1024,
            truncate_on_limit=True,
            resolver=resolver,
            rate_limiter=rate_limiter,
            user_agent=ua,
        )
    except SitemapError as err:
        logger.debug("Could not fetch robots.txt at %s: %s", robots_url, err)
        return RobotsPolicy(user_agent=ua)

    if status != 200 or not body:
        return RobotsPolicy(user_agent=ua)

    return parse_robots_txt(body.decode("utf-8", errors="replace"), ua)


def _local_name(tag: str) -> str:
    """Strip `{namespace}` prefix from an ElementTree tag."""
    if "}" in tag:
        return tag.rsplit("}", 1)[1].lower()
    return tag.lower()


def _parse_lastmod(raw_value: str | None) -> datetime | None:
    """Parse common ISO-8601 sitemap `<lastmod>` formats into a UTC-aware datetime."""
    if not raw_value:
        return None
    cleaned = raw_value.strip()
    if not cleaned:
        return None
    normalized = cleaned[:-1] + "+00:00" if cleaned.endswith("Z") else cleaned
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        # Handle YYYY-MM-DD prefix if trailing garbage exists
        try:
            dt = datetime.strptime(cleaned[:10], "%Y-%m-%d")
        except ValueError:
            return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def classify_url_bucket(url: str) -> UrlBucket:
    """Classify a URL path into an e-commerce / content bucket."""
    path = urlparse(url).path.lower()
    segments = [seg for seg in path.split("/") if seg]
    if not segments:
        return "other"

    first = segments[0]
    # Etsy listings
    if first in {"listing", "listings"} or "/listing/" in path:
        return "listings"
    # Shopify, WooCommerce, FineArtAmerica (/featured/, /products/, /art/, /prints/), and author
    # book pages (/books/, /book/, /novels/)
    if first in {
        "products",
        "product",
        "featured",
        "art",
        "prints",
        "item",
        "items",
        "merch",
        "books",
        "book",
        "novels",
    } or ("/products/" in path):
        return "products"
    if first in {
        "collections",
        "collection",
        "category",
        "categories",
        "product-category",
        "shop",
        "profiles",
        "galleries",
    }:
        return "collections"
    if (
        first
        in {
            "services",
            "service",
            "consulting",
            "advisory",
            "solutions",
            "offerings",
            "capabilities",
            "practices",
        }
        or "/services/" in path
    ):
        return "services"
    if (
        first
        in {
            "case-studies",
            "case-study",
            "case_studies",
            "case_study",
            "client-stories",
            "customer-stories",
            "success-stories",
            "results",
            "testimonials",
            "client-results",
        }
        or "/case-studies/" in path
        or "/case-study/" in path
    ):
        return "case_studies"
    if first in {
        "blogs",
        "blog",
        "news",
        "journal",
        "articles",
        "article",
        "posts",
        "post",
        "guides",
        "writing",
        "essays",
    }:
        return "blogs"
    if first in {
        "pages",
        "page",
        "about",
        "story",
        "bio",
        "meet",
        "contact",
        "faq",
        "shipping",
        "pricing",
        "policies",
    }:
        return "pages"
    return "other"


def slug_to_title(url: str) -> str | None:
    """Derive a clean readable title fallback from the last meaningful URL path segment."""
    path = urlparse(url).path.rstrip("/")
    if not path or path == "/":
        return None
    slug = path.rsplit("/", 1)[-1]
    for ext in (".html", ".htm", ".php", ".aspx"):
        if slug.lower().endswith(ext):
            slug = slug[: -len(ext)]
            break
    cleaned = re.sub(r"[-_+]+", " ", slug).strip()
    if not cleaned or cleaned.isdigit():
        return None
    return cleaned.title()[:160]


def _extract_nested_title(url_elem: Element) -> str | None:
    """Extract `<image:title>` or `<news:title>` from a `<url>` element when present."""
    for child in url_elem:
        child_name = _local_name(child.tag)
        if child_name in {"image", "news"}:
            for sub in child:
                if _local_name(sub.tag) == "title" and sub.text and sub.text.strip():
                    return " ".join(html.unescape(sub.text).split())[:200]
    return None


def parse_sitemap_document(xml_bytes: bytes, *, max_urls: int | None = None) -> ParsedSitemap:
    """Safely parse a `<sitemapindex>` or `<urlset>` XML payload using `defusedxml`."""
    cap = max_urls if max_urls is not None else get_settings().crawler_max_urls
    if not xml_bytes or not xml_bytes.strip():
        raise SitemapError("Sitemap XML payload is empty.")

    try:
        root: Element = SafeET.fromstring(xml_bytes.lstrip())
    except (DefusedXmlException, SafeET.ParseError) as err:
        raise SitemapError(f"Failed to parse sitemap XML safely: {err}") from err

    root_name = _local_name(root.tag)
    if root_name == "sitemapindex":
        children: list[str] = []
        seen_children: set[str] = set()
        for child in root:
            if _local_name(child.tag) != "sitemap":
                continue
            loc_text: str | None = None
            for sub in child:
                if _local_name(sub.tag) == "loc" and sub.text:
                    loc_text = sub.text.strip()
                    break
            if (
                loc_text
                and loc_text.startswith(("http://", "https://"))
                and loc_text not in seen_children
            ):
                seen_children.add(loc_text)
                children.append(loc_text)
                if len(children) >= cap:
                    break
        return ParsedSitemap(kind="index", child_sitemaps=children)

    if root_name == "urlset":
        entries: list[SitemapEntry] = []
        seen_locs: set[str] = set()
        for url_elem in root:
            if _local_name(url_elem.tag) != "url":
                continue
            loc: str | None = None
            lastmod_raw: str | None = None
            changefreq: str | None = None
            priority: float | None = None

            for sub in url_elem:
                sub_name = _local_name(sub.tag)
                text = sub.text.strip() if sub.text else ""
                if not text:
                    continue
                if sub_name == "loc":
                    loc = text
                elif sub_name == "lastmod":
                    lastmod_raw = text
                elif sub_name == "changefreq":
                    changefreq = text.lower()
                elif sub_name == "priority":
                    try:
                        priority = float(text)
                    except ValueError:
                        priority = None

            if not loc or not loc.startswith(("http://", "https://")) or loc in seen_locs:
                continue

            seen_locs.add(loc)
            embedded_title = _extract_nested_title(url_elem) or slug_to_title(loc)
            entries.append(
                SitemapEntry(
                    loc=loc,
                    lastmod=_parse_lastmod(lastmod_raw),
                    changefreq=changefreq,
                    priority=priority,
                    title=embedded_title,
                    bucket=classify_url_bucket(loc),
                )
            )
            if len(entries) >= cap:
                break
        return ParsedSitemap(kind="urlset", entries=entries)

    raise SitemapError(
        f"Unrecognized sitemap root element '<{root_name}>' (expected urlset or sitemapindex)."
    )


def parse_sitemap(
    xml_bytes: bytes, *, max_urls: int | None = None
) -> list[SitemapEntry] | list[str]:
    """Parse sitemap XML into `list[str]` (for `<sitemapindex>`) or `list[SitemapEntry]`."""
    doc = parse_sitemap_document(xml_bytes, max_urls=max_urls)
    if doc.kind == "index":
        return doc.child_sitemaps
    return doc.entries


def _format_price(amount: str, currency: str | None) -> str:
    symbol = "$" if currency in {None, "", "USD"} else f"{currency} "
    return f"{symbol}{amount}".strip()


def _ld_json_nodes(node: object) -> list[dict[str, object]]:
    if isinstance(node, list):
        return [found for item in node for found in _ld_json_nodes(item)]
    if not isinstance(node, dict):
        return []
    return [node, *(found for value in node.values() for found in _ld_json_nodes(value))]


MAX_ABOUT_CHARS = 600
MAX_TESTIMONIALS_PER_PAGE = 5
MAX_SOCIALS_PER_PAGE = 12
MAX_POLICIES_PER_PAGE = 10
MAX_ABOUT_LINKS_PER_PAGE = 3
MAX_DISCOVERY_LINKS_PER_PAGE = 16
MAX_GALLERY_ITEMS_PER_PAGE = 12
MAX_BOOK_RETAILER_LINKS_PER_PAGE = 12

_LD_ENTITY_TYPES = ("Book", "Product", "Service")
_ABOUT_TOKENS = ("about", "story", "bio", "meet")
_PARAGRAPH_DIV_CLASS_RE = re.compile(
    r"\b(?:paragraph|wsite-paragraph|artist-statement|about-text|bio-text|bio)\b",
    re.IGNORECASE,
)
_ABOUT_SECTION_HEADING_RE = re.compile(
    r"\b(?:about(?:\s+(?:me|us|the\s+(?:artist|author|studio|maker|founder)))?"
    r"|bio(?:graphy)?|artist\s+statement|my\s+story|our\s+story"
    r"|meet\s+the\s+(?:artist|author|founder|maker)|who\s+(?:i\s+am|we\s+are))\b",
    re.IGNORECASE,
)
_STORY_BOILERPLATE_RE = re.compile(
    r"\b(?:click\s+here\s+to\s+visit|all\s+rights\s+reserved|copyright\s*©?"
    r"|cookie\s+policy|privacy\s+policy|terms\s+of\s+(?:use|service))\b",
    re.IGNORECASE,
)
_AUTHOR_ATTR_CLASS_RE = re.compile(
    r"\b(?:author|cite|source|attribution|reviewer|quote-author|client-name)\b",
    re.IGNORECASE,
)
_REVIEW_CONTAINER_CLASS_RE = re.compile(r"\b(?:reviews?|testimonials?)\b", re.IGNORECASE)
_CART_HREF_RE = re.compile(r"/(?:cart|checkout)\b", re.IGNORECASE)
_CART_CLASS_RE = re.compile(r"\b(?:cart|add-to-cart|shopify-payment)\b", re.IGNORECASE)
_CART_TEXT_RE = re.compile(r"add[-_\s]to[-_\s]cart", re.IGNORECASE)
_MEDIA_KIT_RE = re.compile(
    r"\b(?:media\s+kit|press\s+kit|sponsorships?|sponsor\s+(?:this|my|us)|brand\s+partnerships?)\b",
    re.IGNORECASE,
)

_RAW_SKIP_TAGS = frozenset({"script", "style", "noscript", "svg", "template"})
_CHROME_TAGS = frozenset({"nav", "header", "footer"})
_GALLERY_SKIP_CHROME_TAGS = frozenset({"nav", "header", "footer"})
_KEEP_HTML_ATTRS = frozenset(
    {
        "type",
        "property",
        "name",
        "content",
        "href",
        "title",
        "class",
        "id",
        "src",
        "data-src",
        "data-lazy-src",
        "alt",
        "width",
        "_width",
        "height",
        "_height",
    }
)
_P_AUTO_CLOSE_TAGS = frozenset(
    {
        "address",
        "article",
        "aside",
        "blockquote",
        "div",
        "dl",
        "fieldset",
        "figure",
        "footer",
        "form",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hr",
        "main",
        "nav",
        "ol",
        "p",
        "pre",
        "section",
        "table",
        "ul",
    }
)
_MAX_DOM_NODES = 25_000
_MAX_DOM_DEPTH = 64
_MAX_ATTR_VALUE_CHARS = 2_000
_VOID_HTML_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)
_SKIP_CONTAINER_ATTR_RE = re.compile(
    r"(?:^|\s)(?:navbar|main-nav|site-nav|nav-menu|wsite-menu(?:-wrap)?|site-header|site-footer"
    r"|page-footer|breadcrumb(?:s)?|cookie[-_](?:banner|notice|consent)|social[-_]links?"
    r"|share[-_]buttons?|widget-area|site-sidebar)(?=$|\s)",
    re.IGNORECASE,
)
_CHROME_CONTAINER_ATTR_RE = re.compile(
    r"(?:^|\s)(?:notification[-_]?bar|announcement[-_]?bar|promo[-_]?bar|top[-_]?bar|topbar"
    r"|cookie[-_](?:banner|notice|consent))(?=$|\s)",
    re.IGNORECASE,
)
_NEVER_SKIP_TAGS = frozenset({"html", "body", "main", "article"})


@dataclass(slots=True)
class _DocNode:
    tag: str
    attrs: dict[str, str] = field(default_factory=dict)
    children: list[_DocNode] = field(default_factory=list)
    parts: list[str | _DocNode] = field(default_factory=list)
    in_chrome: bool = False
    skip_gallery: bool = False
    order: int = 0
    end_order: int = 0
    subtree_imgs: int = 0
    has_div_descendant: bool = False

    def iter_text_pieces(self, *, exclude: _DocNode | None = None) -> list[str]:
        out: list[str] = []
        stack: list[str | _DocNode] = list(reversed(self.parts))
        while stack:
            item = stack.pop()
            if isinstance(item, str):
                stripped = " ".join(item.split())
                if stripped:
                    out.append(stripped)
            elif item is not exclude and item.parts:
                stack.extend(reversed(item.parts))
        return out

    def full_text(self, *, exclude: _DocNode | None = None) -> str:
        return " ".join(self.iter_text_pieces(exclude=exclude))


@dataclass(slots=True)
class _PageDocument:
    root: _DocNode
    preorder: list[_DocNode]
    title: str | None = None
    meta_tags: list[dict[str, str]] = field(default_factory=list)
    ld_json_blocks: list[str] = field(default_factory=list)
    has_email_input: bool = False
    has_address_tag: bool = False
    has_cart: bool = False
    has_media_kit: bool = False
    has_rss_feed: bool = False


class _PageHTMLParser(HTMLParser):
    """Single-pass O(n) HTML parser producing metadata, JSON-LD, signals, and a bounded DOM."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _DocNode("root")
        self._stack: list[_DocNode] = [self.root]
        self._node_count = 0
        self._raw_skip_tag: str | None = None
        self._raw_skip_depth = 0
        self._in_ld_json = False
        self._ld_chunks: list[str] = []
        self._in_title = False
        self._title_chunks: list[str] = []
        self.title: str | None = None
        self.meta_tags: list[dict[str, str]] = []
        self.ld_json_blocks: list[str] = []
        self.has_email_input = False
        self.has_cart = False
        self.has_media_kit = False
        self.has_rss_feed = False

    def _extract_kept_attrs(self, attrs: list[tuple[str, str | None]]) -> dict[str, str]:
        attr_map: dict[str, str] = {}
        for k, v in attrs:
            if not k:
                continue
            kl = k.lower()
            if kl in _KEEP_HTML_ATTRS and kl not in attr_map:
                attr_map[kl] = (v or "").strip()[:_MAX_ATTR_VALUE_CHARS]
        return attr_map

    def _open_element(
        self, tag: str, attrs: list[tuple[str, str | None]], *, self_closing: bool
    ) -> None:
        tag_l = tag.lower()
        if self._raw_skip_tag is not None:
            if not self_closing and tag_l == self._raw_skip_tag:
                self._raw_skip_depth += 1
            return

        if tag_l in _RAW_SKIP_TAGS:
            if not self_closing:
                self._raw_skip_tag = tag_l
                self._raw_skip_depth = 1
                if tag_l == "script":
                    for k, v in attrs:
                        if k and k.lower() == "type" and v and "application/ld+json" in v.lower():
                            self._in_ld_json = True
                            self._ld_chunks = []
                            break
            return

        attr_map = self._extract_kept_attrs(attrs)

        if tag_l == "title":
            if not self_closing and self.title is None:
                self._in_title = True
                self._title_chunks = []
            return

        if tag_l == "meta":
            if attr_map:
                self.meta_tags.append(attr_map)
            return

        if tag_l == "link":
            rel_val = ""
            type_val = ""
            for k, v in attrs:
                if not k or not v:
                    continue
                kl = k.lower()
                if kl == "rel":
                    rel_val = v.lower()
                elif kl == "type":
                    type_val = v.lower()
            if "alternate" in rel_val and ("rss+xml" in type_val or "atom+xml" in type_val):
                self.has_rss_feed = True
            return

        if tag_l == "input" and attr_map.get("type", "").lower() == "email":
            self.has_email_input = True

        if not self.has_cart:
            href = attr_map.get("href", "")
            cls = attr_map.get("class", "")
            elem_id = attr_map.get("id", "")
            if (
                (href and _CART_HREF_RE.search(href))
                or (cls and (_CART_CLASS_RE.search(cls) or _CART_TEXT_RE.search(cls)))
                or (elem_id and _CART_TEXT_RE.search(elem_id))
            ):
                self.has_cart = True

        if self._node_count >= _MAX_DOM_NODES:
            return

        # Minimal HTML5 implicit closes to keep broken pages shallow and accurate.
        if len(self._stack) > 1:
            top_tag = self._stack[-1].tag
            if (
                (top_tag == "p" and tag_l in _P_AUTO_CLOSE_TAGS)
                or (top_tag == "li" and tag_l == "li")
                or (top_tag == "a" and tag_l == "a")
            ):
                self._stack.pop()

        parent = self._stack[-1]
        cls_id = f"{attr_map.get('class', '')} {attr_map.get('id', '')}".strip()
        in_chrome = (
            parent.in_chrome
            or (tag_l in _CHROME_TAGS)
            or (
                tag_l not in _NEVER_SKIP_TAGS
                and bool(cls_id)
                and bool(_CHROME_CONTAINER_ATTR_RE.search(cls_id))
            )
        )
        skip_gallery = (
            parent.skip_gallery
            or (tag_l in _GALLERY_SKIP_CHROME_TAGS)
            or (
                tag_l not in _NEVER_SKIP_TAGS
                and bool(cls_id)
                and bool(_SKIP_CONTAINER_ATTR_RE.search(cls_id))
            )
        )
        node = _DocNode(tag_l, attr_map, in_chrome=in_chrome, skip_gallery=skip_gallery)
        parent.children.append(node)
        parent.parts.append(node)
        self._node_count += 1
        if not self_closing and tag_l not in _VOID_HTML_TAGS and len(self._stack) < _MAX_DOM_DEPTH:
            self._stack.append(node)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._open_element(tag, attrs, self_closing=False)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._open_element(tag, attrs, self_closing=True)

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if self._raw_skip_tag is not None:
            if tag_l == self._raw_skip_tag:
                if self._in_ld_json and tag_l == "script":
                    raw = "".join(self._ld_chunks).strip()
                    if raw:
                        self.ld_json_blocks.append(raw)
                    self._in_ld_json = False
                    self._ld_chunks = []
                self._raw_skip_depth -= 1
                if self._raw_skip_depth <= 0:
                    self._raw_skip_tag = None
                    self._raw_skip_depth = 0
            return

        if tag_l == "title":
            if self._in_title:
                collapsed = " ".join("".join(self._title_chunks).split())
                if collapsed:
                    self.title = collapsed[:200]
                self._in_title = False
                self._title_chunks = []
            return

        if tag_l in _VOID_HTML_TAGS:
            return

        for idx in range(len(self._stack) - 1, 0, -1):
            if self._stack[idx].tag == tag_l:
                del self._stack[idx:]
                break

    def handle_data(self, data: str) -> None:
        if not data:
            return
        if self._in_ld_json:
            self._ld_chunks.append(data)
            return
        if self._raw_skip_tag is not None:
            return
        if self._in_title:
            self._title_chunks.append(data)
            return
        if not self.has_cart and _CART_TEXT_RE.search(data):
            self.has_cart = True
        if not self.has_media_kit and _MEDIA_KIT_RE.search(data):
            self.has_media_kit = True
        parent = self._stack[-1]
        if parent.parts and isinstance(parent.parts[-1], str):
            parent.parts[-1] += data
        else:
            parent.parts.append(data)


def _parse_html_document(html_text: str) -> _PageDocument:
    """Parse `html_text` once in O(n) time into a `_PageDocument` with subtree metadata."""
    parser = _PageHTMLParser()
    _feed_linear(parser, html_text)

    preorder: list[_DocNode] = []
    stack: list[_DocNode] = [parser.root]
    while stack:
        node = stack.pop()
        node.order = len(preorder)
        preorder.append(node)
        if node.children:
            stack.extend(reversed(node.children))

    has_address_tag = False
    for node in reversed(preorder):
        imgs = 1 if node.tag == "img" else 0
        has_div = False
        for child in node.children:
            imgs += child.subtree_imgs
            if child.tag == "div" or child.has_div_descendant:
                has_div = True
        node.subtree_imgs = imgs
        node.has_div_descendant = has_div
        node.end_order = node.children[-1].end_order if node.children else node.order
        if not has_address_tag and node.tag == "address":
            addr_len = len(node.full_text())
            if 5 <= addr_len <= 400:
                has_address_tag = True

    return _PageDocument(
        root=parser.root,
        preorder=preorder,
        title=parser.title,
        meta_tags=parser.meta_tags,
        ld_json_blocks=parser.ld_json_blocks,
        has_email_input=parser.has_email_input,
        has_address_tag=has_address_tag,
        has_cart=parser.has_cart,
        has_media_kit=parser.has_media_kit,
        has_rss_feed=parser.has_rss_feed,
    )


class _LdJsonParser(HTMLParser):
    """Linear O(n) `<script type="application/ld+json">` extractor."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[str] = []
        self._in_ld_json = False
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "script":
            return
        for k, v in attrs:
            if k and k.lower() == "type" and v and "application/ld+json" in v.lower():
                self._in_ld_json = True
                self._chunks = []
                return

    def handle_data(self, data: str) -> None:
        if self._in_ld_json:
            self._chunks.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._in_ld_json:
            self._in_ld_json = False
            raw = "".join(self._chunks).strip()
            self._chunks = []
            if raw:
                self.blocks.append(raw)


class _AnchorExtractor(HTMLParser):
    """Linear O(n) `<a href="...">text</a>` extractor for listing fallback pages."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.anchors: list[tuple[str, str]] = []
        self._skip_tag: str | None = None
        self._skip_depth = 0
        self._current_href: str | None = None
        self._chunks: list[str] = []

    def _flush_anchor(self) -> None:
        if self._current_href is not None:
            text = " ".join(" ".join(self._chunks).split())
            self.anchors.append((self._current_href, text))
            self._current_href = None
            self._chunks = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        if self._skip_tag is not None:
            if tag_l == self._skip_tag:
                self._skip_depth += 1
            return
        if tag_l in _RAW_SKIP_TAGS:
            self._skip_tag = tag_l
            self._skip_depth = 1
            return
        if tag_l == "a":
            self._flush_anchor()
            for k, v in attrs:
                if k and k.lower() == "href" and v:
                    self._current_href = v.strip()[:_MAX_ATTR_VALUE_CHARS]
                    self._chunks = []
                    return

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._skip_tag is not None or tag.lower() != "a":
            return
        for k, v in attrs:
            if k and k.lower() == "href" and v:
                self.anchors.append((v.strip()[:_MAX_ATTR_VALUE_CHARS], ""))
                return

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if self._skip_tag is not None:
            if tag_l == self._skip_tag:
                self._skip_depth -= 1
                if self._skip_depth <= 0:
                    self._skip_tag = None
                    self._skip_depth = 0
            return
        if tag_l == "a":
            self._flush_anchor()

    def handle_data(self, data: str) -> None:
        if self._skip_tag is not None or self._current_href is None or not data:
            return
        self._chunks.append(data)

    def flush(self) -> None:
        self._flush_anchor()


def _feed_linear(parser: HTMLParser, html_text: str) -> None:
    """Feed `html_text` to `parser` in O(n) time without triggering CPython's O(n^2) `close()`.

    Python's `HTMLParser.close()` runs `goahead(end=True)`, which rescans to EOF at every `<`
    when truncated input ends in repeated unclosed tags (e.g. `<div <div ...` with no `>`).
    `feed()` already processes all complete tags and text; we only flush trailing plain text
    that did not start a tag (such as text containing a bare `&` near EOF).
    """
    parser.feed(html_text)
    leftover = getattr(parser, "rawdata", "")
    if leftover and not leftover.startswith("<") and not getattr(parser, "cdata_elem", None):
        parser.handle_data(html.unescape(leftover))
        parser.rawdata = ""


def _extract_ld_json_blocks(html_text: str) -> list[str]:
    if "<" not in html_text:
        return []
    parser = _LdJsonParser()
    _feed_linear(parser, html_text)
    return parser.blocks


def _ld_node_types(node: dict[str, object]) -> list[str]:
    raw = node.get("@type")
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if item]
    return [str(raw).strip()] if raw else []


def _ld_json_nodes_from_blocks(blocks: list[str]) -> list[dict[str, object]]:
    nodes: list[dict[str, object]] = []
    for raw in blocks:
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        nodes.extend(_ld_json_nodes(data))
    return nodes


def _ld_json_product_offers_from_nodes(nodes: list[dict[str, object]]) -> list[dict[str, object]]:
    found: list[dict[str, object]] = []
    for node in nodes:
        types = _ld_node_types(node)
        if not any(t in _LD_ENTITY_TYPES for t in types):
            continue
        offers = node.get("offers")
        found += [
            o for o in (offers if isinstance(offers, list) else [offers]) if isinstance(o, dict)
        ]
    return found


def _price_from_offers(offers: list[dict[str, object]]) -> tuple[str | None, str | None]:
    availability: str | None = None
    for offer in offers:
        raw_avail = offer.get("availability")
        if raw_avail and not availability:
            avail_str = str(raw_avail).strip()
            availability = avail_str.rsplit("/", 1)[-1] if "/" in avail_str else avail_str
        currency = offer.get("priceCurrency")
        currency = str(currency).upper() if currency else None
        amounts = [
            str(offer[key])
            for key in ("lowPrice", "highPrice", "price")
            if offer.get(key) not in (None, "") and not _ZERO_AMOUNT_RE.fullmatch(str(offer[key]))
        ]
        if not amounts:
            continue
        low, high = amounts[0], amounts[1] if len(amounts) > 1 else amounts[0]
        if low == high or ("price" in offer and "lowPrice" not in offer):
            return _format_price(low, currency), availability
        return f"{_format_price(low, currency)} - {_format_price(high, currency)}", availability
    return None, availability


def extract_ld_json_price(html_text: str) -> str | None:
    """Price (or 'low - high' range) from schema.org Product/Book/Service offers in JSON-LD."""
    nodes = _ld_json_nodes_from_blocks(_extract_ld_json_blocks(html_text))
    price, _ = _price_from_offers(_ld_json_product_offers_from_nodes(nodes))
    return price


def _resolve_http_url(raw_url: str | None, page_url: str | None) -> str | None:
    cleaned = str(raw_url or "").strip()
    if not cleaned:
        return None
    resolved = urljoin(page_url, cleaned) if page_url else cleaned
    parsed = urlparse(resolved)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None
    return resolved[:500]


def _extract_ld_image(raw_image: object, page_url: str | None) -> str | None:
    if isinstance(raw_image, str):
        return _resolve_http_url(raw_image, page_url)
    if isinstance(raw_image, dict):
        return _resolve_http_url(str(raw_image.get("url") or ""), page_url)
    if isinstance(raw_image, list):
        for item in raw_image:
            found = _extract_ld_image(item, page_url)
            if found:
                return found
    return None


def _extract_ld_author(raw_author: object) -> str | None:
    if isinstance(raw_author, str):
        val = " ".join(raw_author.split()).strip()
        return val[:120] if val else None
    if isinstance(raw_author, dict):
        name = str(raw_author.get("name") or "").strip()
        return " ".join(name.split())[:120] if name else None
    if isinstance(raw_author, list):
        names = [n for item in raw_author if (n := _extract_ld_author(item))]
        return ", ".join(names)[:120] if names else None
    return None


def _extract_ld_json_details(
    ld_json_blocks: list[str], page_url: str | None
) -> tuple[dict[str, str | None], list[dict[str, str]], bool, list[dict[str, object]]]:
    """Extract Product/Book/Service JSON-LD details, Review quotes, address flag, and nodes."""
    nodes = _ld_json_nodes_from_blocks(ld_json_blocks)
    details: dict[str, str | None] = {
        "schema_type": None,
        "schema_name": None,
        "price_hint": None,
        "image_url": None,
        "availability": None,
        "isbn": None,
        "author": None,
    }
    reviews: list[dict[str, str]] = []
    has_address = False
    best_rank = 99

    for node in nodes:
        types = _ld_node_types(node)
        if any(t in {"LocalBusiness", "Store", "PostalAddress"} for t in types) or node.get(
            "address"
        ):
            has_address = True

        if "Review" in types:
            body = str(node.get("reviewBody") or node.get("description") or "").strip()
            author = _extract_ld_author(node.get("author"))
            if body and author and len(reviews) < MAX_TESTIMONIALS_PER_PAGE:
                reviews.append(
                    {
                        "quote": " ".join(html.unescape(body).split())[:400],
                        "author": author[:100],
                        "source_url": page_url or "",
                    }
                )

        matched_type = next((t for t in _LD_ENTITY_TYPES if t in types), None)
        if matched_type is None:
            continue
        rank = _LD_ENTITY_TYPES.index(matched_type)
        offers_raw = node.get("offers")
        offers = [
            o
            for o in (offers_raw if isinstance(offers_raw, list) else [offers_raw])
            if isinstance(o, dict)
        ]
        price_hint, availability = _price_from_offers(offers)
        image_url = _extract_ld_image(node.get("image"), page_url)
        raw_name = str(node.get("name") or "").strip()
        schema_name = " ".join(html.unescape(raw_name).split())[:200] if raw_name else None
        raw_isbn = str(node.get("isbn") or "").strip()
        isbn = raw_isbn[:40] if raw_isbn else None
        author = _extract_ld_author(node.get("author"))

        if rank < best_rank:
            best_rank = rank
            details["schema_type"] = matched_type
            details["schema_name"] = schema_name or details["schema_name"]
            details["price_hint"] = price_hint or details["price_hint"]
            details["image_url"] = image_url or details["image_url"]
            details["availability"] = availability or details["availability"]
            details["isbn"] = isbn or details["isbn"]
            details["author"] = author or details["author"]
        else:
            details["price_hint"] = details["price_hint"] or price_hint
            details["image_url"] = details["image_url"] or image_url
            details["availability"] = details["availability"] or availability
            details["isbn"] = details["isbn"] or isbn
            details["author"] = details["author"] or author

    return details, reviews, has_address, nodes


def _strip_quote_marks(text: str) -> str:
    return text.strip().strip('"\u201c\u201d\u2018\u2019').strip()


_NON_AUTHOR_LABELS = frozenset(
    {
        "permalink",
        "read more",
        "continue reading",
        "share",
        "reply",
        "comment",
        "comments",
        "link",
        "source",
        "more",
        "here",
        "top",
        "back",
        "previous",
        "next",
    }
)
_BLOCKQUOTE_BREAK_TAGS = frozenset(
    {"h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "blockquote"}
)


def _is_author_node(node: _DocNode) -> bool:
    if node.tag in {"cite", "figcaption", "footer"}:
        return True
    cls_id = f"{node.attrs.get('class', '')} {node.attrs.get('id', '')}".strip()
    return bool(cls_id and _AUTHOR_ATTR_CLASS_RE.search(cls_id))


def _extract_marked_testimonials(
    doc: _PageDocument, page_url: str | None, ld_reviews: list[dict[str, str]]
) -> list[dict[str, str]]:
    """Extract testimonials only when marked up (Review JSON-LD, cited quote, or review tag)."""
    found: list[dict[str, str]] = []
    seen: set[str] = set()

    def _add(quote: str, author: str) -> None:
        q = _strip_quote_marks(" ".join(quote.split()))[:400]
        a = " ".join(author.split()).lstrip("-—– ").strip()[:100]
        if len(q) < 12 or len(a) < 2:
            return
        if a.lower().strip(" .:#→»›") in _NON_AUTHOR_LABELS:
            return
        key = q.lower()
        if key in seen or len(found) >= MAX_TESTIMONIALS_PER_PAGE:
            return
        seen.add(key)
        found.append({"quote": q, "author": a, "source_url": page_url or ""})

    for rev in ld_reviews:
        _add(rev.get("quote", ""), rev.get("author", ""))

    preorder = doc.preorder

    # 1. <blockquote> with a <cite>/<figcaption>/<footer>/author inside or immediately following.
    for bq in preorder:
        if len(found) >= MAX_TESTIMONIALS_PER_PAGE:
            break
        if bq.tag != "blockquote":
            continue
        desc_end = min(bq.end_order + 1, bq.order + 81)
        cite_in = next((n for n in preorder[bq.order + 1 : desc_end] if _is_author_node(n)), None)
        author = ""
        if cite_in is not None:
            author = cite_in.full_text()
            quote_text = bq.full_text(exclude=cite_in)
        else:
            quote_text = bq.full_text()
            chars_seen = 0
            for nxt in preorder[bq.end_order + 1 : bq.end_order + 25]:
                if nxt.tag in _BLOCKQUOTE_BREAK_TAGS:
                    break
                if _is_author_node(nxt):
                    author = nxt.full_text()
                    break
                for part in nxt.parts:
                    if isinstance(part, str):
                        chars_seen += len(part)
                if chars_seen > 260:
                    break
        if author:
            _add(quote_text, author)

    # 2. Explicit class/id containing review or testimonial with both quote and author/source.
    for node in preorder:
        if len(found) >= MAX_TESTIMONIALS_PER_PAGE:
            break
        if node.tag not in {"div", "article", "section", "li", "figure"}:
            continue
        cls_id = f"{node.attrs.get('class', '')} {node.attrs.get('id', '')}".strip()
        if not (cls_id and _REVIEW_CONTAINER_CLASS_RE.search(cls_id)):
            continue
        if node.end_order - node.order > 80:
            continue
        desc = preorder[node.order + 1 : node.end_order + 1]
        # Skip outer wrapper sections that contain nested review/testimonial cards.
        if any(
            d.tag in {"div", "article", "section", "li", "figure"}
            and _REVIEW_CONTAINER_CLASS_RE.search(
                f"{d.attrs.get('class', '')} {d.attrs.get('id', '')}"
            )
            for d in desc
        ):
            continue
        author_node = next((d for d in desc if _is_author_node(d)), None)
        if author_node is None:
            continue
        author = author_node.full_text()
        p_node = next(
            (
                d
                for d in desc
                if d.tag == "p"
                and not (author_node.order <= d.order <= author_node.end_order)
                and not (d.order <= author_node.order <= d.end_order)
            ),
            None,
        )
        quote_text = (
            p_node.full_text() if p_node is not None else node.full_text(exclude=author_node)
        )
        if len(quote_text) <= 2000:
            _add(quote_text, author)

    return found


def _is_about_page(page_url: str | None, title: str | None, doc: _PageDocument) -> bool:
    if page_url:
        if classify_url_bucket(page_url) == "blogs":
            return False
        segs = [s for s in urlparse(page_url).path.lower().split("/") if s]
        for seg in segs:
            stem = re.sub(r"\.(?:html?|php|aspx)$", "", seg)
            tokens = [t for t in re.split(r"[-_]+", stem) if t]
            if any(t in _ABOUT_TOKENS for t in tokens):
                return True
    first_h1 = next((n for n in doc.preorder if n.tag == "h1"), None)
    h1_text = first_h1.full_text().lower() if first_h1 is not None else ""
    check_text = f"{(title or '').lower()} {h1_text}"
    return bool(re.search(r"\b(?:about|our story|my story|biography|bio|meet)\b", check_text))


def _looks_like_byline(text: str) -> bool:
    """A role, place or company line ("Founder · San Francisco, California"), not a sentence.

    Without this, the About story began "Founder & Managing Partner San Francisco, California ·
    n+α Ventures Nav Singh is…" because the byline ran into the first real paragraph (Dec 7).
    """
    stripped = text.strip()
    if re.search(r"[.!?…\"”’)]$", stripped):
        return False
    return "·" in stripped or "|" in stripped or len(stripped) < 90


def _collect_story_paragraphs_from_nodes(nodes: list[_DocNode]) -> list[str]:
    """Extract up to 3 prose paragraphs from non-chrome `<p>` or static paragraph `<div>` nodes."""
    paragraphs: list[str] = []
    for node in nodes:
        if node.in_chrome:
            continue
        if node.tag == "p":
            text = node.full_text()
        elif (
            node.tag == "div"
            and not node.has_div_descendant
            and _PARAGRAPH_DIV_CLASS_RE.search(node.attrs.get("class", ""))
        ):
            if any(child.tag == "p" and len(child.full_text()) >= 20 for child in node.children):
                continue
            text = node.full_text()
            if len(text) > 25000:
                continue
        else:
            continue
        if len(text) < 20:
            continue
        if _looks_like_byline(text) or _STORY_BOILERPLATE_RE.search(text):
            continue
        if text not in paragraphs:
            paragraphs.append(text)
        if len(paragraphs) >= 3:
            break
    return paragraphs


def _trim_story(paragraphs: list[str]) -> str | None:
    if not paragraphs:
        return None
    joined = "\n\n".join(paragraphs)
    if len(joined) <= MAX_ABOUT_CHARS:
        return joined
    trimmed = joined[: MAX_ABOUT_CHARS - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return f"{trimmed}…" if trimmed else joined[:MAX_ABOUT_CHARS]


def _extract_story_excerpt(
    doc: _PageDocument,
    page_url: str | None,
    title: str | None,
    fallback_description: str | None = None,
) -> str | None:
    if not _is_about_page(page_url, title, doc):
        return None
    excerpt = _trim_story(_collect_story_paragraphs_from_nodes(doc.preorder))
    if excerpt:
        return excerpt
    # When a heavy <header> pushes <main> past MAX_PRODUCT_PAGE_BYTES on an About page,
    # fall back to the About page's own meta description if it reads like a real summary.
    desc = (fallback_description or "").strip()
    if len(desc) >= 30 and not _looks_like_byline(desc) and not _STORY_BOILERPLATE_RE.search(desc):
        return _trim_story([desc])
    return None


def _extract_home_about_section(doc: _PageDocument) -> str | None:
    """Fallback About story from an 'About' / 'Bio' / 'Artist statement' / 'My story' section."""
    preorder = doc.preorder
    total = len(preorder)
    scanned_budget = 0
    for node in preorder:
        if node.in_chrome or node.tag not in {"h1", "h2", "h3"}:
            continue
        heading_text = node.full_text()
        if not heading_text or len(heading_text) > 80:
            continue
        if not _ABOUT_SECTION_HEADING_RE.search(heading_text):
            continue
        section_nodes: list[_DocNode] = []
        chars_seen = 0
        for idx in range(node.end_order + 1, total):
            nxt = preorder[idx]
            if nxt.in_chrome or nxt.tag in {"h1", "h2", "h3", "section", "footer"}:
                break
            section_nodes.append(nxt)
            scanned_budget += 1
            for part in nxt.parts:
                if isinstance(part, str):
                    chars_seen += len(part)
            if chars_seen > 4500 or len(section_nodes) >= 250 or scanned_budget >= 2000:
                break
        excerpt = _trim_story(_collect_story_paragraphs_from_nodes(section_nodes))
        if excerpt:
            return excerpt
    return None


def _classify_social_link(resolved_url: str) -> dict[str, str] | None:
    parsed = urlparse(resolved_url)
    host = (parsed.hostname or "").lower().removeprefix("www.")
    path = parsed.path.rstrip("/")
    segs = [s for s in path.split("/") if s]
    lower_path = path.lower()

    if any(skip in lower_path for skip in ("/sharer", "/share", "/intent/", "/dialog/")):
        return None

    if (
        host in {"instagram.com", "instagr.am"}
        and segs
        and segs[0].lower() not in {"p", "reel", "explore", "accounts"}
    ):
        return {
            "platform": "instagram",
            "handle": f"@{segs[0].lstrip('@')}",
            "url": resolved_url,
        }
    if (
        host in {"facebook.com", "fb.com"}
        and segs
        and segs[0].lower() not in {"sharer.php", "share.php", "plugins", "tr"}
    ):
        return {"platform": "facebook", "handle": segs[0], "url": resolved_url}
    if host == "tiktok.com" and segs and segs[0].startswith("@"):
        return {"platform": "tiktok", "handle": segs[0], "url": resolved_url}
    if host in {"youtube.com", "youtu.be"} and segs:
        if segs[0].startswith("@"):
            return {"platform": "youtube", "handle": segs[0], "url": resolved_url}
        if segs[0].lower() in {"channel", "c", "user"} and len(segs) >= 2:
            return {"platform": "youtube", "handle": segs[1], "url": resolved_url}
    if host == "linkedin.com" and len(segs) >= 2 and segs[0].lower() in {"in", "company"}:
        return {"platform": "linkedin", "handle": segs[1], "url": resolved_url}
    if host == "pinterest.com" and segs and segs[0].lower() not in {"pin", "search"}:
        return {"platform": "pinterest", "handle": segs[0], "url": resolved_url}
    if host == "etsy.com" or host.endswith(".etsy.com"):
        shop = ""
        if host != "etsy.com":
            sub = host.removesuffix(".etsy.com").split(".")[-1]
            if sub and sub not in {"m", "help", "community", "blog", "investors", "news", "api"}:
                shop = sub
        if not shop and segs:
            idx = 1 if len(segs) >= 3 and len(segs[0]) == 2 and segs[0].isalpha() else 0
            if len(segs) > idx + 1 and segs[idx].lower() in {"shop", "people"}:
                shop = segs[idx + 1]
        if shop:
            return {"platform": "etsy", "handle": shop, "url": resolved_url}
        return None
    if host.endswith(".substack.com") and host != "substack.com":
        sub = host.removesuffix(".substack.com")
        return {"platform": "substack", "handle": sub, "url": resolved_url}
    if host == "substack.com" and segs and segs[0].startswith("@"):
        return {"platform": "substack", "handle": segs[0], "url": resolved_url}
    if host == "goodreads.com" and segs:
        first_seg = segs[0].lower()
        if first_seg in {
            "quotes",
            "book",
            "books",
            "review",
            "reviews",
            "list",
            "group",
            "genres",
            "shelf",
            "search",
            "choiceawards",
        }:
            return None
        handle = segs[-1] if len(segs) >= 2 else segs[0]
        return {"platform": "goodreads", "handle": handle, "url": resolved_url}
    if (
        host.startswith("amazon.")
        and segs
        and (
            segs[0].lower() in {"author", "stores"}
            or (len(segs) >= 2 and segs[-2].lower() == "e" and segs[-1].startswith("B"))
        )
    ):
        return {"platform": "amazon_author", "handle": segs[-1], "url": resolved_url}
    return None


_POLICY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("faq", re.compile(r"\b(?:faq|frequently\s+asked)\b", re.IGNORECASE)),
    ("shipping", re.compile(r"\b(?:shipping|delivery)\b", re.IGNORECASE)),
    ("returns", re.compile(r"\b(?:returns?|refunds?|exchanges?)\b", re.IGNORECASE)),
    (
        "custom_orders",
        re.compile(
            r"\b(?:custom\s+orders?|commissions?|bespoke|made\s+to\s+order)\b", re.IGNORECASE
        ),
    ),
)
_CONTACT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "booking",
        re.compile(
            r"\b(?:book\s+a\s+call|booking|schedule|consult(?:ation)?|discovery\s+call)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "contact",
        re.compile(
            r"\b(?:contact|get\s+in\s+touch|inquir(?:e|y)|work\s+with\s+me)\b", re.IGNORECASE
        ),
    ),
)
_NEWSLETTER_RE = re.compile(
    r"\b(?:newsletter|subscribe|mailing\s+list|email\s+list|reader\s+list)\b",
    re.IGNORECASE,
)
_GENERIC_ARTICLE_ANCHOR_RE = re.compile(
    r"^(?:read\s+(?:more|article|post|essay|now)|all\s+(?:writing|posts|articles|essays)|"
    r"view\s+all|continue\s+reading|blog|articles?|writing|essays?|news|journal|more)$",
    re.IGNORECASE,
)
_BOOKING_HOSTS = ("calendly.com", "cal.com", "acuityscheduling.com", "tidycal.com", "savvycal.com")
MAX_CONTACT_LINKS_PER_PAGE = 6
MAX_NEWSLETTER_LINKS_PER_PAGE = 4
MAX_ARTICLE_LINKS_PER_PAGE = 12


_BOOK_RETAILER_DOMAINS = (
    "bookshop.org",
    "barnesandnoble.com",
    "indiebound.org",
    "powells.com",
    "waterstones.com",
    "kobo.com",
    "audible.com",
)
_BOOK_LINK_TEXT_RE = re.compile(
    r"\b(?:book|books|hardcover|paperback|ebook|kindle|audiobook|buy\s+the\s+book"
    r"|order\s+now|order\s+the\s+book|read\s+on\s+goodreads)\b",
    re.IGNORECASE,
)
_DISCOVERY_PATH_TOKENS = frozenset(
    {
        "gallery",
        "galleries",
        "portfolio",
        "books",
        "novels",
        "publications",
        "shop",
        "store",
        "products",
        "product",
        "art",
        "artwork",
        "artworks",
        "paintings",
        "prints",
        "drawings",
        "murals",
        "portraits",
        "sculptures",
        "ceramics",
        "pottery",
        "jewelry",
        "works",
        "services",
        "service",
        "coaching",
        "programs",
        "courses",
        "workshops",
        "gurus",
    }
)
_ARCHIVE_OR_BOILERPLATE_SEGMENTS = frozenset(
    {
        "tag",
        "tags",
        "tagged",
        "category",
        "categories",
        "book-genre",
        "author",
        "authors",
        "privacy",
        "privacy-policy",
        "gdpr-privacy",
        "terms",
        "terms-of-service",
        "terms-of-use",
        "cookie-policy",
        "cookies",
        "ccpa",
        "disclaimers",
        "disclaimer",
        "legal",
        "search",
        "cart",
        "checkout",
        "login",
        "signin",
        "account",
        "feed",
        "wp-json",
    }
)
_YEAR_SEG_RE = re.compile(r"^(?:19|20)\d{2}$")


def is_book_retailer_url(url: str, anchor_text: str = "") -> bool:
    """True when `url` points to a book retailer or Goodreads book page (never /quotes/)."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().removeprefix("www.")
    path = parsed.path.lower()
    segs = [s for s in path.split("/") if s]
    if not host:
        return False
    if host == "goodreads.com":
        return bool(segs and segs[0] in {"book", "series"})
    if any(host == dom or host.endswith(f".{dom}") for dom in _BOOK_RETAILER_DOMAINS):
        return True
    if host.startswith("amazon."):
        if segs and segs[0] in {"author", "stores"}:
            return False
        if "/dp/" in path or "/gp/product/" in path or "/exec/obidos/" in path:
            return True
        return bool(_BOOK_LINK_TEXT_RE.search(anchor_text))
    return False


MAX_OUTBOUND_LINKS_PER_PAGE = 40
_NEWSLETTER_HOST_SUFFIXES = (
    "substack.com",
    "beehiiv.com",
    "buttondown.com",
    "buttondown.email",
    "ghost.io",
    "ck.page",
    "kit.com",
    "convertkit.com",
    "mailchi.mp",
)
_NEWSLETTER_HOME_HOST_SUFFIXES = (
    "substack.com",
    "beehiiv.com",
    "buttondown.com",
    "buttondown.email",
    "ghost.io",
)
_NEWSLETTER_GENERATOR_RE = re.compile(
    r"\b(?:substack|beehiiv|ghost|buttondown|convertkit|kit)\b", re.IGNORECASE
)
_NEWSLETTER_POST_SEGS = frozenset(
    {"p", "post", "posts", "issue", "issues", "archive", "newsletter", "newsletters"}
)
_NON_PRIMARY_SITE_HOSTS = (
    # Blocked social/marketplaces (also checked against BLOCKED_SCAN_HOSTS)
    "instagram.com",
    "instagr.am",
    "facebook.com",
    "fb.com",
    "fb.me",
    "saatchiart.com",
    "etsy.com",
    "linkedin.com",
    # Other social, video, audio, community platforms
    "tiktok.com",
    "youtube.com",
    "youtu.be",
    "twitter.com",
    "x.com",
    "pinterest.com",
    "pinterest.ca",
    "pinterest.co.uk",
    "threads.net",
    "bsky.app",
    "mastodon.social",
    "snapchat.com",
    "twitch.tv",
    "spotify.com",
    "podcasts.apple.com",
    "apple.com",
    "soundcloud.com",
    "discord.gg",
    "discord.com",
    "reddit.com",
    "vimeo.com",
    "behance.net",
    "dribbble.com",
    "flickr.com",
    "tumblr.com",
    "medium.com",
    # Book retailers, marketplaces, tipping & crowdfunding
    "goodreads.com",
    "bookshop.org",
    "barnesandnoble.com",
    "indiebound.org",
    "powells.com",
    "waterstones.com",
    "kobo.com",
    "audible.com",
    "patreon.com",
    "ko-fi.com",
    "buymeacoffee.com",
    "venmo.com",
    "paypal.me",
    "paypal.com",
    "cash.app",
    "gofundme.com",
    "kickstarter.com",
    "indiegogo.com",
    "redbubble.com",
    "society6.com",
    "teepublic.com",
    # Booking, forms, link-in-bio platforms, shorteners
    "calendly.com",
    "cal.com",
    "acuityscheduling.com",
    "tidycal.com",
    "savvycal.com",
    "typeform.com",
    "forms.gle",
    "docs.google.com",
    "linktr.ee",
    "beacons.ai",
    "bio.site",
    "lnk.bio",
    "taplink.cc",
    "campsite.bio",
    "stan.store",
    "snipfeed.co",
    "hoo.be",
    "solo.to",
    "milkshake.app",
    "later.com",
    "allmylinks.com",
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "goo.gl",
    "ow.ly",
    # Newsletter platforms (recorded as newsletter channel entries, not own website)
    *_NEWSLETTER_HOST_SUFFIXES,
)
_OWN_SITE_ANCHOR_RE = re.compile(
    r"\b(?:website|site|shop|store|studio|portfolio|gallery|books?|work|home|originals?|prints?)\b",
    re.IGNORECASE,
)


def _host_matches_suffix(host: str, suffix: str) -> bool:
    clean_host = host.lower().rstrip(".").removeprefix("www.")
    clean_suffix = suffix.lower().rstrip(".").removeprefix("www.")
    return clean_host == clean_suffix or clean_host.endswith(f".{clean_suffix}")


def is_newsletter_host(host: str) -> bool:
    """True when `host` is a dedicated newsletter hosting domain (Substack, Beehiiv, etc.)."""
    clean = host.lower().rstrip(".").removeprefix("www.")
    if not clean:
        return False
    return any(_host_matches_suffix(clean, suf) for suf in _NEWSLETTER_HOME_HOST_SUFFIXES)


def is_newsletter_post_url(url: str) -> bool:
    """True for newsletter post paths such as `/p/<slug>`, `/issues/<slug>`, `/archive/<slug>`."""
    segs = [s for s in urlparse(url).path.lower().split("/") if s]
    return (
        len(segs) >= 2
        and segs[0] in _NEWSLETTER_POST_SEGS
        and segs[1] not in _ARCHIVE_OR_BOILERPLATE_SEGMENTS
    )


def pick_link_in_bio_primary_site(
    outbound_links: list[dict[str, str]],
    *,
    blocked_hosts: tuple[str, ...] = (),
    newsletter_urls: set[str] | None = None,
) -> str | None:
    """Pick the creator's own readable website or shop from a link-in-bio page's outbound links."""
    nl_set = {u.rstrip("/").lower() for u in (newsletter_urls or set()) if u}
    candidates: list[tuple[int, int, str]] = []
    seen_hosts: set[str] = set()

    for idx, item in enumerate(outbound_links):
        url = str(item.get("url") or "").strip()
        if not url:
            continue
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower().rstrip(".")
        bare = host.removeprefix("www.")
        if not bare or bare in seen_hosts:
            continue
        if bare.startswith("amazon."):
            continue
        if any(_host_matches_suffix(host, bh) for bh in blocked_hosts):
            continue
        if any(_host_matches_suffix(bare, skip) for skip in _NON_PRIMARY_SITE_HOSTS):
            continue
        if url.rstrip("/").lower() in nl_set:
            continue
        anchor = str(item.get("text") or "").strip()
        path = parsed.path.rstrip("/").lower()
        score = 0
        if _OWN_SITE_ANCHOR_RE.search(anchor):
            score -= 2
        if path in {"", "/shop", "/store", "/work", "/gallery", "/books", "/portfolio"}:
            score -= 1
        seen_hosts.add(bare)
        candidates.append((score, idx, url))

    if not candidates:
        return None
    candidates.sort(key=lambda t: (t[0], t[1]))
    return candidates[0][2]


def _count_non_link_prose_words(doc: _PageDocument) -> int:
    """Count words inside non-chrome `<p>` elements excluding `<a>` link text (linear O(n))."""
    words = 0
    for node in doc.preorder:
        if node.in_chrome or node.tag != "p":
            continue
        for part in node.parts:
            if isinstance(part, str):
                words += len(part.split())
                if words > 300:
                    return words
    return words


def _extract_links_and_signals(
    doc: _PageDocument, page_url: str | None
) -> tuple[
    list[dict[str, str]],
    list[dict[str, str]],
    list[dict[str, str]],
    list[dict[str, str]],
    list[dict[str, str]],
    list[str],
    list[str],
    list[dict[str, str]],
    list[dict[str, str]],
    list[dict[str, str]],
    int,
    bool,
    bool,
    bool,
]:
    """Extract social, policy, contact, newsletter, article, outbound, about & book links."""
    socials: list[dict[str, str]] = []
    seen_social: set[str] = set()
    policies: list[dict[str, str]] = []
    seen_policy: set[tuple[str, str]] = set()
    contacts: list[dict[str, str]] = []
    seen_contact: set[tuple[str, str]] = set()
    newsletters: list[dict[str, str]] = []
    seen_newsletter: set[str] = set()
    articles: list[dict[str, str]] = []
    seen_articles: set[str] = set()
    newsletter_posts: list[dict[str, str]] = []
    seen_nl_posts: set[str] = set()
    about_links: list[str] = []
    seen_about: set[str] = set()
    discovery_links: list[str] = []
    seen_discovery: set[str] = set()
    book_retailer_links: list[dict[str, str]] = []
    seen_book_retailers: set[str] = set()
    outbound_links: list[dict[str, str]] = []
    seen_outbound: set[str] = set()
    same_site_content_links: set[str] = set()

    base_parsed = urlparse(page_url) if page_url else None
    base_host = (base_parsed.hostname or "").lower().removeprefix("www.") if base_parsed else ""
    base_path = (base_parsed.path or "/").rstrip("/").lower() if base_parsed else ""
    has_email_signup = doc.has_email_input
    has_cart = doc.has_cart
    has_media_kit = doc.has_media_kit

    preorder = doc.preorder
    for node in preorder:
        if node.tag != "a":
            continue
        raw_href = node.attrs.get("href", "").strip()
        if not raw_href or raw_href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        resolved = _resolve_http_url(raw_href, page_url)
        if not resolved:
            continue
        anchor_text = node.full_text()[:120]
        parsed = urlparse(resolved)
        link_host = (parsed.hostname or "").lower().removeprefix("www.")
        path_lower = parsed.path.lower()
        path_segs = [s for s in path_lower.split("/") if s]
        same_site = bool(
            base_host and (link_host == base_host or link_host.endswith(f".{base_host}"))
        )

        # Track outbound links (used for shape-based link-in-bio recognition)
        if not same_site and link_host:
            if (
                not any(
                    skip in path_lower for skip in ("/sharer", "/share", "/intent/", "/dialog/")
                )
                and resolved not in seen_outbound
                and len(outbound_links) < MAX_OUTBOUND_LINKS_PER_PAGE
            ):
                seen_outbound.add(resolved)
                outbound_links.append({"url": resolved, "host": link_host, "text": anchor_text})
        elif same_site:
            norm_path = path_lower.rstrip("/")
            if (
                norm_path
                and norm_path != base_path
                and not any(seg in _ARCHIVE_OR_BOILERPLATE_SEGMENTS for seg in path_segs)
            ):
                same_site_content_links.add(norm_path)

        if (
            is_book_retailer_url(resolved, anchor_text)
            and resolved not in seen_book_retailers
            and len(book_retailer_links) < MAX_BOOK_RETAILER_LINKS_PER_PAGE
        ):
            seen_book_retailers.add(resolved)
            book_retailer_links.append({"label": anchor_text or link_host, "url": resolved})

        social = _classify_social_link(resolved)
        if social and social["platform"] not in seen_social and len(socials) < MAX_SOCIALS_PER_PAGE:
            seen_social.add(social["platform"])
            socials.append(social)
            if social["platform"] == "substack":
                has_email_signup = True
            continue

        # Dedicated newsletter platform links (Beehiiv, Buttondown, Kit, Ghost, Mailchimp)
        if not same_site and any(
            _host_matches_suffix(link_host, nh) for nh in _NEWSLETTER_HOST_SUFFIXES
        ):
            has_email_signup = True
            if resolved not in seen_newsletter and len(newsletters) < MAX_NEWSLETTER_LINKS_PER_PAGE:
                seen_newsletter.add(resolved)
                label = anchor_text or "Newsletter"
                newsletters.append({"kind": "newsletter", "label": label[:100], "url": resolved})
            continue

        # About / story link discovery (same-origin only)
        if same_site:
            is_about_path = any(
                any(
                    tok in _ABOUT_TOKENS
                    for tok in re.split(r"[-_]+", re.sub(r"\.(?:html?|php|aspx)$", "", seg))
                )
                for seg in path_segs
            )
            is_about_text = bool(
                re.search(r"\b(?:about|story|bio|meet)\b", anchor_text, re.IGNORECASE)
            )
            if (
                (is_about_path or is_about_text)
                and classify_url_bucket(resolved) != "blogs"
                and not is_newsletter_post_url(resolved)
                and resolved not in seen_about
                and len(about_links) < MAX_ABOUT_LINKS_PER_PAGE
            ):
                seen_about.add(resolved)
                about_links.append(resolved)

            # Priority work-showcase pages (gallery, books, shop, portfolio, services)
            if (
                path_segs
                and resolved not in seen_discovery
                and len(discovery_links) < MAX_DISCOVERY_LINKS_PER_PAGE
                and classify_url_bucket(resolved) != "blogs"
                and not is_newsletter_post_url(resolved)
                and not any(
                    seg in _ARCHIVE_OR_BOILERPLATE_SEGMENTS or _YEAR_SEG_RE.match(seg)
                    for seg in path_segs
                )
            ):
                seg_tokens = {
                    tok
                    for seg in path_segs
                    for tok in re.split(r"[-_]+", re.sub(r"\.(?:html?|php|aspx)$", "", seg))
                    if tok
                }
                if seg_tokens & _DISCOVERY_PATH_TOKENS:
                    seen_discovery.add(resolved)
                    discovery_links.append(resolved)

            # Same-origin links to newsletter posts (/p/<slug>, /issues/<slug>, /archive/<slug>)
            if (
                is_newsletter_post_url(resolved)
                and resolved not in seen_nl_posts
                and len(newsletter_posts) < MAX_ARTICLE_LINKS_PER_PAGE
            ):
                desc_end = min(node.end_order + 1, node.order + 41)
                inner_h = next(
                    (
                        d
                        for d in preorder[node.order + 1 : desc_end]
                        if d.tag in {"h1", "h2", "h3", "h4"}
                    ),
                    None,
                )
                post_title = inner_h.full_text()[:160] if inner_h is not None else anchor_text
                post_title = post_title.strip(" →›»>-")
                if len(post_title) >= 10 and not _GENERIC_ARTICLE_ANCHOR_RE.match(post_title):
                    seen_nl_posts.add(resolved)
                    newsletter_posts.append({"title": post_title, "url": resolved})

            # Same-origin links to individual articles (/blog/<slug>, /articles/<slug>, etc.)
            # are blog posts, never store policies (e.g. an article about "revenue delivery").
            if classify_url_bucket(resolved) == "blogs" and len(path_segs) >= 2:
                if resolved not in seen_articles and len(articles) < MAX_ARTICLE_LINKS_PER_PAGE:
                    desc_end = min(node.end_order + 1, node.order + 41)
                    inner_h = next(
                        (
                            d
                            for d in preorder[node.order + 1 : desc_end]
                            if d.tag in {"h1", "h2", "h3", "h4"}
                        ),
                        None,
                    )
                    art_title = inner_h.full_text()[:160] if inner_h is not None else anchor_text
                    art_title = art_title.strip(" →›»>-")
                    if len(art_title) >= 12 and not _GENERIC_ARTICLE_ANCHOR_RE.match(art_title):
                        seen_articles.add(resolved)
                        articles.append({"title": art_title, "url": resolved})
                continue

        path_words = path_lower.replace("-", " ").replace("_", " ")
        haystack = f"{path_words} {anchor_text}"
        # "Start Shipping" on a consultant's site is a call to action, not a shipping
        # policy: a policy named only by a button's words needs a non-action label.
        action_label = bool(CTA_START_RE.match(anchor_text.strip()))

        # Real policies only: FAQ, shipping, returns, custom orders.
        matched_policy: str | None = None
        if len(policies) < MAX_POLICIES_PER_PAGE:
            for kind, pat in _POLICY_PATTERNS:
                if not pat.search(haystack):
                    continue
                if kind in {"shipping", "returns"} and action_label and not pat.search(path_words):
                    continue
                matched_policy = kind
                break
            if matched_policy:
                key = (matched_policy, resolved)
                if key not in seen_policy:
                    seen_policy.add(key)
                    label = anchor_text or matched_policy.replace("_", " ").title()
                    policies.append({"kind": matched_policy, "label": label[:100], "url": resolved})
                continue

        # Contact and booking links (How people reach you — NOT Policies).
        if len(contacts) < MAX_CONTACT_LINKS_PER_PAGE:
            matched_contact: str | None = None
            if any(link_host == bh or link_host.endswith(f".{bh}") for bh in _BOOKING_HOSTS):
                matched_contact = "booking"
            else:
                for kind, pat in _CONTACT_PATTERNS:
                    if pat.search(haystack):
                        matched_contact = kind
                        break
            if matched_contact:
                c_key = (matched_contact, resolved)
                if c_key not in seen_contact:
                    seen_contact.add(c_key)
                    label = anchor_text or matched_contact.replace("_", " ").title()
                    contacts.append(
                        {"kind": matched_contact, "label": label[:100], "url": resolved}
                    )
                continue

        # Newsletter / mailing list links (channel + email signup signal — NOT Policies).
        if _NEWSLETTER_RE.search(haystack):
            has_email_signup = True
            if resolved not in seen_newsletter and len(newsletters) < MAX_NEWSLETTER_LINKS_PER_PAGE:
                seen_newsletter.add(resolved)
                label = anchor_text or "Newsletter"
                newsletters.append({"kind": "newsletter", "label": label[:100], "url": resolved})

    return (
        socials,
        policies,
        contacts,
        newsletters,
        articles,
        about_links,
        discovery_links,
        book_retailer_links,
        outbound_links,
        newsletter_posts,
        len(same_site_content_links),
        has_email_signup,
        has_cart,
        has_media_kit,
    )


@dataclass(slots=True)
class PageMetadata:
    title: str | None = None
    price_hint: str | None = None
    description: str | None = None
    image_url: str | None = None
    schema_type: str | None = None
    schema_name: str | None = None
    availability: str | None = None
    isbn: str | None = None
    author: str | None = None
    story_excerpt: str | None = None
    home_story_excerpt: str | None = None
    testimonials: list[dict[str, str]] = field(default_factory=list)
    social_links: list[dict[str, str]] = field(default_factory=list)
    policy_links: list[dict[str, str]] = field(default_factory=list)
    contact_links: list[dict[str, str]] = field(default_factory=list)
    newsletter_links: list[dict[str, str]] = field(default_factory=list)
    article_links: list[dict[str, str]] = field(default_factory=list)
    about_links: list[str] = field(default_factory=list)
    discovery_links: list[str] = field(default_factory=list)
    book_retailer_links: list[dict[str, str]] = field(default_factory=list)
    gallery_items: list[dict[str, Any]] = field(default_factory=list)
    has_email_signup: bool = False
    has_cart: bool = False
    has_media_kit: bool = False
    has_address: bool = False
    site_name: str | None = None
    headings: list[tuple[int, str]] = field(default_factory=list)
    heading_descriptions: dict[str, str] = field(default_factory=dict)
    ctas: list[dict[str, str]] = field(default_factory=list)
    outbound_links: list[dict[str, str]] = field(default_factory=list)
    newsletter_post_links: list[dict[str, str]] = field(default_factory=list)
    is_link_in_bio: bool = False
    is_newsletter_home: bool = False


# Buttons and links that ask the visitor to act ("Book a GTM audit", "Get the playbook").
CTA_START_RE = re.compile(
    r"^(?:book|request|schedule|claim|get|start|try|download|grab|join|apply|reserve|order|buy"
    r"|shop|see|explore|learn|read|watch|subscribe|sign\s+up)\b",
    re.IGNORECASE,
)
FREE_RESOURCE_RE = re.compile(
    r"\b(?:playbook|guide|template|checklist|e-?book|toolkit|calculator|worksheet|workbook"
    r"|webinar|course|report|framework)s?\b",
    re.IGNORECASE,
)
MAX_HEADINGS_PER_PAGE = 40
MAX_CTAS_PER_PAGE = 15


def _extract_headings(doc: _PageDocument) -> list[tuple[int, str]]:
    """h1-h3 headings in page order, as (level, text)."""
    headings: list[tuple[int, str]] = []
    for node in doc.preorder:
        if node.tag in {"h1", "h2", "h3"}:
            text = node.full_text()
            if text:
                headings.append((int(node.tag[1]), text[:160]))
            if len(headings) >= MAX_HEADINGS_PER_PAGE:
                break
    return headings


def _extract_heading_descriptions(doc: _PageDocument) -> dict[str, str]:
    """First concise paragraph after each h1-h3 heading, keyed by normalized heading text."""
    descs: dict[str, str] = {}
    preorder = doc.preorder
    total = len(preorder)
    for idx, node in enumerate(preorder):
        if node.tag not in {"h1", "h2", "h3"}:
            continue
        heading_text = node.full_text().rstrip(".").strip()
        if not heading_text:
            continue
        key = heading_text.lower()
        if key in descs:
            continue
        for j in range(idx + 1, min(total, idx + 25)):
            nxt = preorder[j]
            if nxt.order <= node.end_order:
                continue
            if nxt.tag in {"h1", "h2", "h3", "section", "article", "footer", "nav"}:
                break
            if nxt.tag == "p":
                para = " ".join(nxt.full_text().split()).strip()
                if (
                    20 <= len(para) <= 280
                    and not _STORY_BOILERPLATE_RE.search(para)
                    and not _looks_like_byline(para)
                ):
                    descs[key] = para[:240]
                    break
        if len(descs) >= MAX_HEADINGS_PER_PAGE:
            break
    return descs


def _extract_ctas(doc: _PageDocument, page_url: str | None) -> list[dict[str, str]]:
    """Short links and buttons that invite an action or offer a free resource."""
    ctas: list[dict[str, str]] = []
    seen: set[str] = set()
    for node in doc.preorder:
        if node.tag not in {"a", "button"}:
            continue
        text = node.full_text().strip(" →›»>-")
        if FREE_RESOURCE_RE.search(text) and not CTA_START_RE.match(text):
            # A resource card links its title and a subtitle; keep the title part.
            parts = node.iter_text_pieces()
            text = next((p for p in parts if FREE_RESOURCE_RE.search(p)), text).strip(" →›»>-")
        if not (3 <= len(text) <= 60) or not (
            CTA_START_RE.match(text) or FREE_RESOURCE_RE.search(text)
        ):
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        raw_href = node.attrs.get("href", "").strip()
        url = _resolve_http_url(raw_href, page_url) if raw_href else None
        ctas.append({"text": text, "url": url or ""})
        if len(ctas) >= MAX_CTAS_PER_PAGE:
            break
    return ctas


def extract_html_metadata(html_text: str) -> tuple[str | None, str | None]:
    """Extract `(page_title, price_hint)` from an HTML `<head>` / top-of-page snippet."""
    metadata = extract_page_metadata(html_text)
    return metadata.title, metadata.price_hint


def extract_page_metadata(html_text: str, *, page_url: str | None = None) -> PageMetadata:
    """Extract title, price, description, images, JSON-LD, story, proof, socials, and policies."""
    doc = _parse_html_document(html_text)
    ld_details, ld_reviews, ld_has_address, ld_nodes = _extract_ld_json_details(
        doc.ld_json_blocks, page_url
    )

    title = doc.title

    meta_amount: str | None = None
    meta_currency: str | None = None
    og_title: str | None = None
    og_image: str | None = None
    meta_desc: str | None = None
    og_desc: str | None = None
    og_site_name: str | None = None

    for attrs in doc.meta_tags:
        prop = (attrs.get("property") or attrs.get("name") or "").lower()
        content = attrs.get("content", "")
        if not content:
            continue
        if prop in {"product:price:amount", "og:price:amount"} and not meta_amount:
            # Marketplaces publish 0.00 for works that aren't for sale in that format
            if not _ZERO_AMOUNT_RE.fullmatch(content.replace(",", "")):
                meta_amount = content
        elif prop in {"product:price:currency", "og:price:currency"} and not meta_currency:
            meta_currency = content.upper()
        elif prop == "og:title" and not og_title:
            og_title = " ".join(content.split())[:200]
        elif prop in {"og:image", "og:image:secure_url"} and not og_image:
            og_image = _resolve_http_url(content, page_url)
        elif prop == "description" and not meta_desc:
            meta_desc = " ".join(content.split())[:300]
        elif prop == "og:description" and not og_desc:
            og_desc = " ".join(content.split())[:300]
        elif prop == "og:site_name" and not og_site_name:
            og_site_name = " ".join(content.split())[:120]

    final_title = title or og_title or ld_details["schema_name"]
    if meta_amount and not meta_currency:
        # Some stores mislabel the currency tag (gallerist.in sends a second ...:amount = "INR")
        meta_currency = next(
            (
                str(offer["priceCurrency"]).upper()
                for offer in _ld_json_product_offers_from_nodes(ld_nodes)
                if offer.get("priceCurrency")
            ),
            None,
        )
    price_hint = _format_price(meta_amount, meta_currency) if meta_amount else None
    if price_hint is None:
        price_hint = ld_details["price_hint"]
        if price_hint is None and ld_nodes:
            price_hint, _ = _price_from_offers(_ld_json_product_offers_from_nodes(ld_nodes))
    if price_hint is None:
        haystack = " ".join(part for part in (final_title, meta_desc) if part)
        price_match = _PRICE_TEXT_RE.search(haystack)
        if price_match:
            price_hint = price_match.group(0).strip()

    image_url = og_image or ld_details["image_url"]
    page_desc = meta_desc or og_desc
    story_excerpt = _extract_story_excerpt(doc, page_url, final_title, page_desc)
    home_story_excerpt = None if story_excerpt else _extract_home_about_section(doc)
    testimonials = _extract_marked_testimonials(doc, page_url, ld_reviews)
    (
        socials,
        policies,
        contacts,
        newsletters,
        articles,
        about_links,
        discovery_links,
        book_retailer_links,
        outbound_links,
        newsletter_posts,
        same_site_link_count,
        has_email,
        has_cart,
        has_media_kit,
    ) = _extract_links_and_signals(doc, page_url)
    has_address = ld_has_address or doc.has_address_tag

    base_host = (urlparse(page_url).hostname or "").lower().rstrip(".") if page_url else ""
    generator_val = next(
        (
            attrs.get("content", "")
            for attrs in doc.meta_tags
            if (attrs.get("name") or "").lower() == "generator" and attrs.get("content")
        ),
        "",
    )
    is_nl_post = bool(page_url and is_newsletter_post_url(page_url))
    gallery_items = (
        []
        if is_nl_post
        else _extract_gallery_items(
            doc,
            page_url=page_url,
            page_title=final_title,
            site_name=og_site_name,
            schema_type=ld_details["schema_type"],
        )
    )

    nl_title_marker = bool(
        final_title
        and re.search(r"[|\-]\s*(?:substack|beehiiv|buttondown)\s*$", final_title, re.IGNORECASE)
        and has_email
    )
    nl_gen_marker = bool(
        generator_val
        and _NEWSLETTER_GENERATOR_RE.search(generator_val)
        and (has_email or len(newsletter_posts) >= 1 or doc.has_rss_feed)
    )
    nl_shape_marker = bool(
        (
            has_email
            or doc.has_rss_feed
            or _NEWSLETTER_RE.search(f"{final_title or ''} {page_desc or ''}")
        )
        and len(newsletter_posts) >= 2
        and len(gallery_items) < 2
        and not discovery_links
    )
    is_newsletter_home = (
        not is_nl_post
        and not has_cart
        and ld_details["schema_type"] not in {"Product", "Book", "Service"}
        and (is_newsletter_host(base_host) or nl_gen_marker or nl_title_marker or nl_shape_marker)
    )

    if is_newsletter_home and newsletter_posts:
        seen_art_urls = {a["url"] for a in articles}
        for np in newsletter_posts:
            if np["url"] not in seen_art_urls and len(articles) < MAX_ARTICLE_LINKS_PER_PAGE:
                seen_art_urls.add(np["url"])
                articles.append(np)

    distinct_outbound_hosts = {item["host"] for item in outbound_links if item.get("host")}
    total_nav_links = len(outbound_links) + same_site_link_count
    prose_words = _count_non_link_prose_words(doc) if len(outbound_links) >= 3 else 0
    is_link_in_bio = (
        not is_newsletter_home
        and not has_cart
        and ld_details["schema_type"]
        not in {"Product", "Book", "Service", "Article", "BlogPosting", "NewsArticle"}
        and len(gallery_items) < 2
        and len(outbound_links) >= 3
        and len(distinct_outbound_hosts) >= 2
        and same_site_link_count <= 3
        and (len(outbound_links) / max(1, total_nav_links)) >= 0.6
        and prose_words <= 180
    )

    return PageMetadata(
        title=final_title,
        price_hint=price_hint,
        description=meta_desc or og_desc,
        image_url=image_url,
        schema_type=ld_details["schema_type"],
        schema_name=ld_details["schema_name"],
        availability=ld_details["availability"],
        isbn=ld_details["isbn"],
        author=ld_details["author"],
        story_excerpt=story_excerpt,
        home_story_excerpt=home_story_excerpt,
        testimonials=testimonials,
        social_links=socials,
        policy_links=policies,
        contact_links=contacts,
        newsletter_links=newsletters,
        article_links=articles,
        about_links=about_links,
        discovery_links=discovery_links,
        book_retailer_links=book_retailer_links,
        gallery_items=gallery_items,
        has_email_signup=has_email,
        has_cart=has_cart,
        has_media_kit=has_media_kit,
        has_address=has_address,
        site_name=og_site_name,
        headings=_extract_headings(doc),
        heading_descriptions=_extract_heading_descriptions(doc),
        ctas=_extract_ctas(doc, page_url),
        outbound_links=outbound_links,
        newsletter_post_links=newsletter_posts,
        is_link_in_bio=is_link_in_bio,
        is_newsletter_home=is_newsletter_home,
    )


async def fetch_page_metadata(
    url: str,
    client: httpx.AsyncClient,
    *,
    resolver: ResolverFn | None = None,
    rate_limiter: HostRateLimiter | None = None,
    max_bytes: int = MAX_HTML_HEAD_BYTES,
) -> PageMetadata:
    """Politely fetch `url` and return its title, price hint, description, and v2 signals."""
    try:
        status, snippet_bytes, final_url = await _fetch_bytes_guarded(
            url,
            client,
            max_bytes=max_bytes,
            truncate_on_limit=True,
            resolver=resolver,
            rate_limiter=rate_limiter,
        )
    except SitemapError as err:
        logger.debug("Skipping metadata fetch for %s: %s", url, err)
        return PageMetadata()

    if status != 200 or not snippet_bytes:
        return PageMetadata()

    return extract_page_metadata(
        snippet_bytes.decode("utf-8", errors="replace"),
        page_url=final_url,
    )


async def crawl_listing_page_fallback(
    shop_url: str,
    client: httpx.AsyncClient,
    *,
    robots: RobotsPolicy | None = None,
    max_urls: int = 200,
    resolver: ResolverFn | None = None,
    rate_limiter: HostRateLimiter | None = None,
    require_path_prefix: str | None = None,
) -> list[SitemapEntry]:
    """Fallback for Etsy/FineArtAmerica shop pages without a dedicated per-shop sitemap.

    With `require_path_prefix`, returns nothing if the page redirected elsewhere (marketplaces
    send unknown profiles to a directory page whose links would be mistaken for the seller's).
    """
    if robots is not None and not robots.is_allowed(shop_url):
        return []

    status, raw_bytes, final_url = await _fetch_bytes_guarded(
        shop_url,
        client,
        max_bytes=MAX_LISTING_FALLBACK_BYTES,
        truncate_on_limit=True,
        resolver=resolver,
        rate_limiter=rate_limiter,
    )
    if status != 200 or not raw_bytes:
        return []
    if require_path_prefix and not urlparse(final_url).path.startswith(require_path_prefix):
        logger.info("%s redirected to %s; ignoring its links", shop_url, final_url)
        return []

    html_text = raw_bytes.decode("utf-8", errors="replace")
    base_host = (urlparse(final_url).hostname or "").lower()
    entries: list[SitemapEntry] = []
    seen: set[str] = set()

    extractor = _AnchorExtractor()
    _feed_linear(extractor, html_text)
    extractor.flush()

    for raw_href, anchor_text in extractor.anchors:
        if not raw_href or raw_href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        resolved = urljoin(final_url, raw_href)
        parsed = urlparse(resolved)
        if parsed.scheme.lower() not in {"http", "https"}:
            continue
        link_host = (parsed.hostname or "").lower()
        if link_host != base_host and not link_host.endswith(f".{base_host}"):
            continue

        clean_loc = urlunparse(
            (parsed.scheme.lower(), parsed.netloc.lower(), parsed.path or "/", "", "", "")
        )
        if clean_loc in seen or clean_loc.rstrip("/") == final_url.rstrip("/"):
            continue
        if robots is not None and not robots.is_allowed(clean_loc):
            continue

        seen.add(clean_loc)
        price_match = _PRICE_TEXT_RE.search(anchor_text)
        price_hint = price_match.group(0).strip() if price_match else None
        title = anchor_text[:160] if anchor_text else slug_to_title(clean_loc)

        entries.append(
            SitemapEntry(
                loc=clean_loc,
                title=title,
                price_hint=price_hint,
                bucket=classify_url_bucket(clean_loc),
            )
        )
        if len(entries) >= max_urls:
            break

    return entries


# ---------------------------------------------------------------------------
# Plain gallery / listing extraction & 12-page coverage prioritization (Dec 8)
# ---------------------------------------------------------------------------

_DECORATIVE_IMG_RE = re.compile(
    r"(?:logo|favicon|sprite|avatar|badge|emoji|spacer|pixel|arrow|chevron|gravatar"
    r"|spinner|loader|placeholder|paypal|visa|mastercard|amex|stripe|facebook|instagram"
    r"|twitter|youtube|linkedin|pinterest|tiktok|social[-_]?icon|icon[-_])",
    re.IGNORECASE,
)
_GENERIC_ITEM_TITLES = frozenset(
    {
        "picture",
        "image",
        "photo",
        "img",
        "thumbnail",
        "thumb",
        "icon",
        "logo",
        "banner",
        "background",
        "slide",
        "hero",
        "untitled",
        "click here",
        "read more",
        "buy now",
        "shop now",
        "learn more",
        "view",
        "view more",
        "see more",
        "more",
        "order now",
        "order",
        "buy",
        "shop",
        "home",
        "about",
        "contact",
        "view details",
        "details",
        "buy the book",
        "order the book",
    }
)
_STRICT_GALLERY_ATTR_RE = re.compile(
    r"(?:gallery[-_]?image|gallery[-_]?item|gallery[-_]?tile|gallery[-_]?card"
    r"|portfolio[-_]?item|artwork|work[-_]?card|work[-_]?item|book[-_]?card|book[-_]?item"
    r"|product[-_]?card|product[-_]?item|shop[-_]?item|listing[-_]?card)",
    re.IGNORECASE,
)
_GENERIC_CARD_ATTR_RE = re.compile(
    r"(?:one-third|one-half|one-fourth|grid[-_]?item|column|card)",
    re.IGNORECASE,
)
_NON_ITEM_LINK_SEGMENTS = frozenset(
    {
        "blog",
        "blogs",
        "article",
        "articles",
        "post",
        "posts",
        "news",
        "press",
        "video",
        "videos",
        "watch",
        "podcast",
        "podcasts",
        "episode",
        "episodes",
        "newsletter",
        "newsletters",
        "donate",
        "giving",
        "giving-back",
        "team",
        "careers",
        "jobs",
        "about",
        "contact",
        "privacy",
        "terms",
        "cookie",
        "faq",
        "review",
        "reviews",
        "show",
        "book-notes",
    }
)
_CAPTION_CLASS_RE = re.compile(
    r"(?:caption|gallerycaptioninnertext|item[-_]?title|product[-_]?title|book[-_]?title"
    r"|work[-_]?title|card[-_]?title)",
    re.IGNORECASE,
)
_CARD_PRICE_RE = re.compile(
    r"(?:(?:US|CA|AU|NZ)?\$\s?\d{1,4}(?:,\d{3})*(?:\.\d{2})?(?!\s*[KkMmBb+])"
    r"|(?:£|€|¥|₹)\s?\d{1,5}(?:,\d{3})*(?:\.\d{2})?(?!\s*[KkMmBb+]))"
)
_GALLERY_PAGE_PATH_TOKENS = frozenset(
    {
        "gallery",
        "galleries",
        "portfolio",
        "books",
        "novels",
        "publications",
        "shop",
        "store",
        "art",
        "artwork",
        "artworks",
        "paintings",
        "prints",
        "drawings",
        "murals",
        "portraits",
        "sculptures",
        "ceramics",
        "pottery",
        "jewelry",
        "works",
        "gurus",
        "sikh",
        "abstract",
        "functional",
        "goddess",
        "public",
        "women",
        "catalog",
        "catalogue",
    }
)
_BOOK_PAGE_TOKENS = frozenset({"books", "novels", "novel", "publications", "bibliography"})
_BOOK_NOTES_SEG_RE = re.compile(
    r"/(?:book-notes|book-summar(?:y|ies)|book-reviews?|reading-list)\b", re.IGNORECASE
)
_BOOK_TEXT_CUES_RE = re.compile(
    r"\b(?:hardcover|paperback|ebook|audiobook|isbn|buy\s+the\s+book|order\s+the\s+book"
    r"|bookshop|goodreads|barnes\s*&\s*noble)\b",
    re.IGNORECASE,
)
_SKETCHBOOK_RE = re.compile(r"\bsketchbooks?\b", re.IGNORECASE)


def _parse_dim(val: str) -> int | None:
    cleaned = val.strip().lower().removesuffix("px")
    return int(cleaned) if cleaned.isdigit() else None


def _is_content_image(img: _DocNode, page_url: str | None) -> str | None:
    """Return resolved image URL if `img` is a real artwork/product/book photo, else None."""
    raw_src = (
        img.attrs.get("src") or img.attrs.get("data-src") or img.attrs.get("data-lazy-src") or ""
    ).strip()
    if not raw_src or raw_src.lower().startswith("data:"):
        return None
    resolved = _resolve_http_url(raw_src, page_url)
    if not resolved:
        return None
    path_l = urlparse(resolved).path.lower()
    if path_l.endswith(".svg"):
        return None
    cls = img.attrs.get("class", "")
    alt = img.attrs.get("alt", "")
    if _DECORATIVE_IMG_RE.search(f"{path_l} {cls} {alt}"):
        return None
    w = _parse_dim(img.attrs.get("width", "") or img.attrs.get("_width", ""))
    h = _parse_dim(img.attrs.get("height", "") or img.attrs.get("_height", ""))
    if (w is not None and w < 48) or (h is not None and h < 48):
        return None
    return resolved


def _clean_item_title(raw: str | None) -> str | None:
    if not raw:
        return None
    text = " ".join(raw.split()).strip(" -–—|:•·")
    if not text or len(text) < 2:
        return None
    low = text.lower()
    if low in _GENERIC_ITEM_TITLES or low.startswith(("http://", "https://", "www.")):
        return None
    return text[:140]


def _title_from_work_url(
    url: str, *, site_name: str | None = None, page_title: str | None = None
) -> str | None:
    """Derive a clean artwork/book/product title from recognizable item listing URLs."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().removeprefix("www.")
    segs = [s for s in parsed.path.split("/") if s]
    if not segs:
        return None

    raw_slug: str | None = None
    first = segs[0].lower()
    if host in {"fineartamerica.com", "pixels.com"} or host.endswith(".pixels.com"):
        if first == "featured" and len(segs) >= 2:
            raw_slug = segs[1]
    elif host == "saatchiart.com" and first == "art" and len(segs) >= 2:
        raw_slug = re.sub(
            r"^(?:painting|print|drawing|photography|sculpture|collage)-",
            "",
            segs[1],
            flags=re.IGNORECASE,
        )
    elif host == "etsy.com" and first == "listing" and len(segs) >= 3:
        raw_slug = segs[2]
    elif (
        first
        in {
            "products",
            "product",
            "books",
            "book",
            "artworks",
            "artwork",
            "paintings",
            "prints",
            "works",
            "portfolio",
            "gallery",
        }
        and len(segs) >= 2
    ):
        raw_slug = segs[-1]

    if not raw_slug:
        return None
    for ext in (".html", ".htm", ".php"):
        if raw_slug.lower().endswith(ext):
            raw_slug = raw_slug[: -len(ext)]
            break
    words = [w for w in re.split(r"[-_+]+", raw_slug) if w]
    if not words or all(w.isdigit() for w in words):
        return None
    # Strip trailing artist/brand name repeated at the end of marketplace slugs
    # (e.g. "purple-mountain-sarabjit-singh" on artofsarabjitsingh.com -> "Purple Mountain").
    brand_words = {
        w.lower()
        for src in (site_name or "", page_title or "")
        for w in re.findall(r"[a-zA-Z]{3,}", src)
    }
    while len(words) >= 2 and words[-1].lower() in brand_words:
        words.pop()
    title = " ".join(words).title()
    return _clean_item_title(title)


def _page_path_tokens(page_url: str | None) -> set[str]:
    if not page_url:
        return set()
    segs = [s for s in urlparse(page_url).path.lower().split("/") if s]
    tokens: set[str] = set()
    for seg in segs:
        stem = re.sub(r"\.(?:html?|php|aspx)$", "", seg)
        tokens.update(t for t in re.split(r"[-_]+", stem) if t)
    return tokens


def _extract_gallery_items(
    doc: _PageDocument,
    *,
    page_url: str | None,
    page_title: str | None = None,
    site_name: str | None = None,
    schema_type: str | None = None,
) -> list[dict[str, Any]]:
    """Extract artworks, books, or items from plain HTML galleries, figures, and cards.

    Never invents a price: `price_hint` is set only when printed inside the item's own card.
    """
    # Single-item JSON-LD pages are already extracted via schema; skip to avoid "related items".
    if schema_type in {"Product", "Book", "Service"}:
        return []
    if page_url and _BOOK_NOTES_SEG_RE.search(urlparse(page_url).path):
        return []
    bucket = classify_url_bucket(page_url) if page_url else "other"
    path_tokens = _page_path_tokens(page_url)
    is_book_page = bool(path_tokens & _BOOK_PAGE_TOKENS)
    is_gallery_page = bool(path_tokens & _GALLERY_PAGE_PATH_TOKENS) or bucket in {
        "products",
        "listings",
    }
    # Never mine gallery items from blog posts, about, contact, or legal pages unless explicitly a
    # gallery/books/shop page.
    if not is_gallery_page and (
        bucket in {"blogs", "pages", "services", "case_studies"}
        or bool(path_tokens & (_ARCHIVE_OR_BOILERPLATE_SEGMENTS | set(_ABOUT_TOKENS) | {"contact"}))
    ):
        return []

    preorder = doc.preorder
    items: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    seen_images: set[str] = set()

    def _record_item(container: _DocNode) -> bool:
        if len(items) >= MAX_GALLERY_ITEMS_PER_PAGE:
            return False
        # Fast O(1) subtree rejection for empty leaves or page-sized wrappers.
        if container.subtree_imgs == 0 or container.subtree_imgs > 12:
            return False
        if container.end_order - container.order > 200:
            return False
        descendants = preorder[container.order + 1 : container.end_order + 1]
        if container.tag == "a":
            descendants = [container, *descendants]
        imgs = [n for n in descendants if n.tag == "img"]
        content_imgs: list[tuple[_DocNode, str]] = []
        for img in imgs:
            img_url = _is_content_image(img, page_url)
            if img_url:
                content_imgs.append((img, img_url))
        # A real item tile/figure/card holds 1 (at most 2) content image, not the whole page.
        if not (1 <= len(content_imgs) <= 2):
            return False
        img_node, img_url = content_imgs[0]
        if img_url in seen_images:
            return False

        # Skip testimonial/quote figures (e.g. <figure><blockquote>...</blockquote></figure>).
        if any(n.tag == "blockquote" for n in descendants):
            return False

        anchors = [n for n in descendants if n.tag == "a" and n.attrs.get("href")]
        item_url = page_url or ""
        retailer_url = ""
        anchor_title: str | None = None
        for a in anchors:
            raw_href = a.attrs.get("href", "").strip()
            if not raw_href or raw_href.startswith(("#", "javascript:", "mailto:", "tel:")):
                continue
            resolved_a = _resolve_http_url(raw_href, page_url)
            if not resolved_a:
                continue
            if _classify_social_link(resolved_a):
                continue
            # Lightbox zoom links pointing directly to an image file aren't work pages; keep
            # the gallery page URL so "Source:" opens the artist's gallery page.
            if (
                urlparse(resolved_a)
                .path.lower()
                .endswith((".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif"))
            ):
                if not anchor_title and a.attrs.get("title"):
                    anchor_title = _clean_item_title(a.attrs.get("title"))
                continue
            a_text = a.full_text()
            if is_book_retailer_url(resolved_a, a_text):
                if not retailer_url:
                    retailer_url = resolved_a
                if item_url == (page_url or ""):
                    item_url = resolved_a
            elif item_url == (page_url or ""):
                item_url = resolved_a
            if not anchor_title and a.attrs.get("title"):
                anchor_title = _clean_item_title(a.attrs.get("title"))

        if item_url and item_url != (page_url or ""):
            item_path_segs = [s for s in urlparse(item_url).path.lower().split("/") if s]
            if classify_url_bucket(item_url) == "blogs" or (
                item_path_segs and item_path_segs[0] in _NON_ITEM_LINK_SEGMENTS
            ):
                return False

        # Title priority: caption -> heading -> <a title> -> concise img[alt] -> work URL slug.
        title: str | None = None
        for n in descendants:
            if n.tag == "figcaption" or (
                n.attrs.get("class") and _CAPTION_CLASS_RE.search(n.attrs.get("class", ""))
            ):
                cand = _clean_item_title(n.full_text())
                if cand:
                    title = cand
                    break
        if not title:
            for n in descendants:
                if n.tag in {"h2", "h3", "h4"}:
                    cand = _clean_item_title(n.full_text())
                    if cand:
                        title = cand
                        break
        if not title and anchor_title:
            title = anchor_title
        if not title:
            raw_alt = (img_node.attrs.get("alt") or "").strip()
            if raw_alt and len(raw_alt) <= 110 and not raw_alt.startswith(('"', "\u201c", "'")):
                title = _clean_item_title(raw_alt)
        if not title and item_url and item_url != (page_url or ""):
            title = _title_from_work_url(item_url, site_name=site_name, page_title=page_title)
        if not title:
            return False

        # Remove trailing price from title if caption combined them (e.g. "Misty Vase — $48").
        container_text = container.full_text()
        price_m = _CARD_PRICE_RE.search(container_text)
        price_hint = price_m.group(0).strip() if price_m else None
        if price_hint and price_hint in title:
            stripped = title.replace(price_hint, "").strip(" -–—|:•·()")
            if len(stripped) >= 2:
                title = stripped

        norm_title = title.lower()
        if norm_title in seen_titles:
            return False
        seen_titles.add(norm_title)
        seen_images.add(img_url)

        is_sketchbook = bool(_SKETCHBOOK_RE.search(f"{title} {item_url or ''}"))
        is_book = not is_sketchbook and (
            is_book_page or bool(retailer_url) or bool(_BOOK_TEXT_CUES_RE.search(container_text))
        )
        items.append(
            {
                "title": title,
                "image_url": img_url,
                "url": item_url or (page_url or ""),
                "price_hint": price_hint,
                "schema_type": "Book" if is_book else None,
                "retailer_url": retailer_url or None,
                "from_gallery": True,
            }
        )
        return True

    # Walk non-chrome / non-skipped body nodes top-down, preferring smallest explicit containers.
    all_nodes = [n for n in preorder[1:] if not n.skip_gallery]
    # Pass 1: <figure> elements and explicit gallery/product/book cards (plus generic grid cards
    # on dedicated gallery/books/shop/portfolio pages).
    for node in all_nodes:
        if len(items) >= MAX_GALLERY_ITEMS_PER_PAGE:
            break
        cls_id = f"{node.attrs.get('class', '')} {node.attrs.get('id', '')}".strip()
        is_explicit_card = node.tag == "figure" or (
            node.tag in {"div", "article", "li", "section"}
            and bool(
                cls_id
                and (
                    _STRICT_GALLERY_ATTR_RE.search(cls_id)
                    or (is_gallery_page and _GENERIC_CARD_ATTR_RE.search(cls_id))
                )
            )
        )
        if is_explicit_card:
            _record_item(node)

    # Pass 2: On gallery/books/shop/collections pages, check <article>, <li>, or linked <a><img>.
    if len(items) < MAX_GALLERY_ITEMS_PER_PAGE and is_gallery_page:
        for node in all_nodes:
            if len(items) >= MAX_GALLERY_ITEMS_PER_PAGE:
                break
            if node.tag in {"article", "li", "a"}:
                _record_item(node)

    return items


def _sitemap_tokens(url: str) -> set[str]:
    path = urlparse(url).path.lower().replace("sitemap", "")
    return {t for t in re.split(r"[/._-]+", path) if t and not t.isdigit()}


def prioritize_child_sitemaps(urls: list[str]) -> list[str]:
    """Order `<sitemapindex>` child sitemaps so products, books, galleries and pages come first.

    Uses whole-token matching so `sitemap_articles_1.xml` never matches `art`.
    """

    def _rank(sitemap_url: str) -> tuple[int, str]:
        tokens = _sitemap_tokens(sitemap_url)
        path_l = urlparse(sitemap_url).path.lower()
        if tokens & {
            "taxonomy",
            "taxonomies",
            "category",
            "categories",
            "tag",
            "tags",
            "user",
            "users",
            "author",
            "authors",
            "attachment",
            "image",
            "video",
            "archive",
        }:
            return (4, path_l)
        if tokens & {
            "product",
            "products",
            "listing",
            "listings",
            "featured",
            "book",
            "books",
            "shop",
            "store",
            "gallery",
            "galleries",
            "portfolio",
            "art",
            "prints",
            "works",
            "service",
            "services",
        }:
            return (0, path_l)
        if tokens & {"page", "pages"}:
            return (1, path_l)
        if tokens & {"collection", "collections", "case", "studies"}:
            return (2, path_l)
        if tokens & {"blog", "blogs", "article", "articles", "post", "posts", "news", "journal"}:
            return (3, path_l)
        return (2, path_l)

    return sorted(urls, key=_rank)


def profile_url_priority(url: str, bucket: str | None = None) -> tuple[int, int]:
    """Rank candidate pages inside the 12-page scan budget, preserving original order per tier.

    Lower tier wins:
    0: About / bio / story pages (non-blog)
    1: Gallery, books, shop, products, listings, services, portfolio, coaching/programs
    2: Case studies, collections (non-taxonomy), short top-level pages
    3: Blog / articles / press / newsletter pages
    4: Date archives (/2005/...), tag/category/genre archives, legal/boilerplate
    """
    parsed = urlparse(url)
    path = parsed.path.lower()
    segs = [s for s in path.split("/") if s]
    b = bucket or classify_url_bucket(url)

    if not segs or segs == ["index.html"] or segs == ["index.htm"]:
        return (4, 99)

    # Archive / taxonomy / legal boilerplate always rank last.
    if any(seg in _ARCHIVE_OR_BOILERPLATE_SEGMENTS or _YEAR_SEG_RE.match(seg) for seg in segs) or (
        len(segs) >= 2 and segs[-2] == "page" and segs[-1].isdigit()
    ):
        return (4, len(segs))

    seg_tokens: set[str] = set()
    for seg in segs:
        stem = re.sub(r"\.(?:html?|php|aspx)$", "", seg)
        seg_tokens.update(t for t in re.split(r"[-_]+", stem) if t)

    # Legal/boilerplate pages (e.g. /cookie-policy-programs) always rank last.
    if seg_tokens & {
        "cookie",
        "cookies",
        "privacy",
        "terms",
        "gdpr",
        "ccpa",
        "disclaimer",
        "disclaimers",
        "legal",
    }:
        return (4, len(segs))

    # Blog / press / news / newsletter / book-notes archives rank after work-showcase pages.
    if (
        b == "blogs"
        or segs[0] in {"press", "newsletter", "newsletters", "book-notes", "archive"}
        or bool(_BOOK_NOTES_SEG_RE.search(path))
    ):
        return (3, len(segs))

    # About / bio / story pages (non-blog).
    if seg_tokens & set(_ABOUT_TOKENS):
        return (0, len(segs))

    # Bare /book is typically a booking redirect, not a books catalog.
    if segs == ["book"]:
        return (3, 1)

    # Gallery, books, shop, products, listings, services, portfolio, coaching/programs.
    if b in {"products", "listings", "services"} or bool(
        seg_tokens & (_GALLERY_PAGE_PATH_TOKENS | _DISCOVERY_PATH_TOKENS)
    ):
        return (1, len(segs))

    # Collections hub pages rank after direct products/gallery/books pages.
    if b == "collections":
        return (2, len(segs))

    # Contact-only or FAQ-only pages rank below showcase pages.
    if seg_tokens & {"contact", "faq", "shipping", "returns"}:
        return (3, len(segs))

    # Case studies and other short top-level pages.
    return (2, len(segs))


def select_profile_pages(
    candidates: list[tuple[str, str | None]],
    *,
    primary_url: str,
    max_pages: int = 12,
    max_about: int = 2,
) -> list[tuple[str, str, bool]]:
    """Select up to `max_pages - 1` prioritized pages, putting gallery/books/shop/about first."""
    budget = max(0, max_pages - 1)
    if budget == 0:
        return []

    root_key = primary_url.rstrip("/")
    deduped: list[tuple[str, str, tuple[int, int]]] = []
    seen: set[str] = {root_key}
    for raw_url, raw_bucket in candidates:
        norm = raw_url.strip()
        if not norm:
            continue
        parsed = urlparse(norm)
        path_l = parsed.path.lower()
        if path_l in {"/index.html", "/index.htm"} and (
            f"{parsed.scheme}://{parsed.netloc}".rstrip("/") == root_key
        ):
            continue
        key = norm.rstrip("/")
        if key in seen:
            continue
        seen.add(key)
        bucket = raw_bucket or classify_url_bucket(norm)
        deduped.append((norm, bucket, profile_url_priority(norm, bucket)))

    deduped.sort(key=lambda item: item[2])

    about_picked: list[tuple[str, str, bool]] = []
    other_picked: list[tuple[str, str, bool]] = []
    for url, bucket, prio in deduped:
        is_about = prio[0] == 0
        if is_about:
            if len(about_picked) < max_about:
                about_picked.append((url, "pages", True))
        else:
            other_picked.append((url, bucket, False))

    combined = about_picked + other_picked
    return combined[:budget]


async def discover_profile_sitemap_entries(
    origin: str,
    client: httpx.AsyncClient,
    *,
    robots: RobotsPolicy,
    max_urls: int = 80,
    per_child_limit: int = 25,
    max_child_sitemaps: int = 4,
    resolver: ResolverFn | None = None,
    rate_limiter: HostRateLimiter | None = None,
) -> list[SitemapEntry]:
    """Discover prioritized sitemap URLs for profile scanning (honouring robots.txt & SSRF).

    When a `<sitemapindex>` has multiple children (e.g. Shopify products + pages + articles, or
    WordPress pages + posts + categories), samples top-ranked children first so blog archives and
    tag pages never starve gallery, books, shop, and about pages.
    """
    candidates: list[str] = list(robots.sitemap_urls) if robots.sitemap_urls else []
    candidates.extend([f"{origin}/sitemap.xml", f"{origin}/sitemap_index.xml"])

    seed_docs: list[tuple[str, ParsedSitemap]] = []
    seen_seeds: set[str] = set()
    for cand in candidates:
        if cand in seen_seeds:
            continue
        seen_seeds.add(cand)
        try:
            xml_bytes = await fetch_sitemap(
                cand, client, resolver=resolver, rate_limiter=rate_limiter
            )
            doc = parse_sitemap_document(xml_bytes, max_urls=max(max_urls, 1))
            seed_docs.append((cand, doc))
            break
        except SitemapError:
            continue

    if not seed_docs:
        return []

    entries: list[SitemapEntry] = []
    seen_locs: set[str] = set()
    queue: list[tuple[str, int, ParsedSitemap | None]] = [(u, 0, d) for u, d in seed_docs]
    visited: set[str] = set()
    children_fetched = 0

    while queue and len(entries) < max_urls:
        sm_url, depth, prefetched = queue.pop(0)
        if sm_url in visited or depth > 2:
            continue
        visited.add(sm_url)

        doc = prefetched
        if doc is None:
            if children_fetched >= max_child_sitemaps:
                continue
            children_fetched += 1
            try:
                xml_bytes = await fetch_sitemap(
                    sm_url, client, resolver=resolver, rate_limiter=rate_limiter
                )
                doc = parse_sitemap_document(xml_bytes, max_urls=per_child_limit)
            except SitemapError:
                continue

        if doc.kind == "index":
            ordered = prioritize_child_sitemaps(doc.child_sitemaps)
            # Sample at most 2 child sitemaps per bucket (e.g. products + pages) so a 3-shard
            # product sitemap does not starve the studio's /pages/ (About) sitemap.
            picked: list[str] = []
            overflow: list[str] = []
            bucket_counts: dict[str, int] = {}
            for child in ordered:
                toks = _sitemap_tokens(child)
                group = (
                    "products"
                    if toks & {"product", "products", "listing", "listings"}
                    else ("pages" if toks & {"page", "pages"} else "other")
                )
                if bucket_counts.get(group, 0) < 2:
                    bucket_counts[group] = bucket_counts.get(group, 0) + 1
                    picked.append(child)
                else:
                    overflow.append(child)
            for child in (picked + overflow)[: max_child_sitemaps * 2]:
                if child not in visited:
                    queue.append((child, depth + 1, None))
        elif doc.kind == "urlset":
            added_here = 0
            limit_here = per_child_limit if depth > 0 else max_urls
            for entry in doc.entries:
                if entry.loc in seen_locs or not robots.is_allowed(entry.loc):
                    continue
                seen_locs.add(entry.loc)
                entries.append(entry)
                added_here += 1
                if len(entries) >= max_urls or added_here >= limit_here:
                    break

    return entries
