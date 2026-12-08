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
from typing import Literal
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

_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_META_TAG_RE = re.compile(r"<meta\s+([^>]+)>", re.IGNORECASE)
_ATTR_RE = re.compile(r"""([a-zA-Z0-9_:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""")
_ANCHOR_RE = re.compile(
    r"""<a\s+[^>]*href\s*=\s*(?:"([^"]+)"|'([^']+)')[^>]*>(.*?)</a>""",
    re.IGNORECASE | re.DOTALL,
)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_LD_JSON_RE = re.compile(
    r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", re.IGNORECASE | re.DOTALL
)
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

_LD_ENTITY_TYPES = ("Book", "Product", "Service")
_ABOUT_TOKENS = ("about", "story", "bio", "meet")
_P_TAG_RE = re.compile(r"<p\b[^>]*>(.*?)</p>", re.IGNORECASE | re.DOTALL)
_H1_TAG_RE = re.compile(r"<h1\b[^>]*>(.*?)</h1>", re.IGNORECASE | re.DOTALL)
_BLOCKQUOTE_WITH_FOLLOW_RE = re.compile(
    r"<blockquote\b[^>]*>(.*?)</blockquote>([\s\S]{0,260})",
    re.IGNORECASE | re.DOTALL,
)
_CITE_TAG_RE = re.compile(
    r"<(?:cite|figcaption|footer)\b[^>]*>(.*?)</(?:cite|figcaption|footer)>",
    re.IGNORECASE | re.DOTALL,
)
_AUTHOR_ATTR_TAG_RE = re.compile(
    r"""<([a-z0-9]+)\b[^>]*(?:class|id)\s*=\s*["'][^"']*\b(?:author|cite|source|attribution|reviewer|quote-author|client-name)\b[^"']*["'][^>]*>(.*?)</\1>""",
    re.IGNORECASE | re.DOTALL,
)
_REVIEW_CONTAINER_RE = re.compile(
    r"""<(?P<tag>div|article|section|li|figure)\b[^>]*(?:class|id)\s*=\s*["'][^"']*\b(?:reviews?|testimonials?)\b[^"']*["'][^>]*>(?P<body>[\s\S]{1,2000}?)</(?P=tag)>""",
    re.IGNORECASE,
)
_EMAIL_INPUT_RE = re.compile(r"""<input\b[^>]*type\s*=\s*["']?email["']?""", re.IGNORECASE)
_ADDRESS_TAG_RE = re.compile(r"<address\b[^>]*>([\s\S]{5,400}?)</address>", re.IGNORECASE)
_CART_SIGNAL_RE = re.compile(
    r"""(?:href\s*=\s*["'][^"']*/(?:cart|checkout)\b|add[-_\s]to[-_\s]cart|class\s*=\s*["'][^"']*\b(?:cart|add-to-cart|shopify-payment)\b)""",
    re.IGNORECASE,
)
_MEDIA_KIT_RE = re.compile(
    r"\b(?:media\s+kit|press\s+kit|sponsorships?|sponsor\s+(?:this|my|us)|brand\s+partnerships?)\b",
    re.IGNORECASE,
)


def _ld_node_types(node: dict[str, object]) -> list[str]:
    raw = node.get("@type")
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if item]
    return [str(raw).strip()] if raw else []


def _ld_json_all_nodes(html_text: str) -> list[dict[str, object]]:
    nodes: list[dict[str, object]] = []
    for match in _LD_JSON_RE.finditer(html_text):
        try:
            data = json.loads(match.group(1))
        except ValueError:
            continue
        nodes.extend(_ld_json_nodes(data))
    return nodes


def _ld_json_product_offers(html_text: str) -> list[dict[str, object]]:
    found: list[dict[str, object]] = []
    for node in _ld_json_all_nodes(html_text):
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
    price, _ = _price_from_offers(_ld_json_product_offers(html_text))
    return price


def _clean_text(raw_html: str) -> str:
    return " ".join(html.unescape(_HTML_TAG_RE.sub(" ", raw_html)).split()).strip()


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
    html_text: str, page_url: str | None
) -> tuple[dict[str, str | None], list[dict[str, str]], bool]:
    """Extract Product/Book/Service JSON-LD details, Review testimonials, and address flag."""
    nodes = _ld_json_all_nodes(html_text)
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

    return details, reviews, has_address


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


def _extract_marked_testimonials(
    clean_html: str, page_url: str | None, ld_reviews: list[dict[str, str]]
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

    # 1. <blockquote> with a <cite>/<figcaption>/<footer>/author inside or immediately following.
    for match in _BLOCKQUOTE_WITH_FOLLOW_RE.finditer(clean_html):
        bq_inner = match.group(1)
        after = match.group(2)
        author = ""
        cite_in = _CITE_TAG_RE.search(bq_inner) or _AUTHOR_ATTR_TAG_RE.search(bq_inner)
        if cite_in:
            author = _clean_text(cite_in.group(cite_in.lastindex or 1))
            quote_html = bq_inner[: cite_in.start()] + bq_inner[cite_in.end() :]
        else:
            quote_html = bq_inner
            cite_after = _CITE_TAG_RE.search(after) or _AUTHOR_ATTR_TAG_RE.search(after)
            if cite_after:
                # Only treat as nearby attribution if no new heading/section started before it.
                gap = after[: cite_after.start()]
                if not re.search(r"<(?:h[1-6]|section|article|blockquote)\b", gap, re.IGNORECASE):
                    author = _clean_text(cite_after.group(cite_after.lastindex or 1))
        if author:
            _add(_clean_text(quote_html), author)

    # 2. Explicit class/id containing review or testimonial with both quote and author/source.
    for match in _REVIEW_CONTAINER_RE.finditer(clean_html):
        body = match.group("body")
        author_m = _CITE_TAG_RE.search(body) or _AUTHOR_ATTR_TAG_RE.search(body)
        if not author_m:
            continue
        author = _clean_text(author_m.group(author_m.lastindex or 1))
        quote_region = body[: author_m.start()] + body[author_m.end() :]
        p_match = _P_TAG_RE.search(quote_region)
        quote_text = _clean_text(p_match.group(1)) if p_match else _clean_text(quote_region)
        _add(quote_text, author)

    return found


def _is_about_page(page_url: str | None, title: str | None, clean_html: str) -> bool:
    if page_url:
        segs = [s for s in urlparse(page_url).path.lower().split("/") if s]
        for seg in segs:
            tokens = [t for t in re.split(r"[-_]+", seg) if t]
            if any(t in _ABOUT_TOKENS for t in tokens):
                return True
    h1_m = _H1_TAG_RE.search(clean_html)
    h1_text = _clean_text(h1_m.group(1)).lower() if h1_m else ""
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


def _extract_story_excerpt(clean_html: str, page_url: str | None, title: str | None) -> str | None:
    if not _is_about_page(page_url, title, clean_html):
        return None
    # Strip header/nav/footer blocks before collecting body paragraphs.
    body_html = re.sub(
        r"<(?:nav|header|footer)\b[\s\S]*?</(?:nav|header|footer)>",
        "",
        clean_html,
        flags=re.IGNORECASE,
    )
    paragraphs: list[str] = []
    for match in _P_TAG_RE.finditer(body_html):
        text = _clean_text(match.group(1))
        if len(text) < 20:
            continue
        if _looks_like_byline(text):
            continue
        if text not in paragraphs:
            paragraphs.append(text)
        if len(paragraphs) >= 3:
            break
    if not paragraphs:
        return None
    joined = "\n\n".join(paragraphs)
    if len(joined) <= MAX_ABOUT_CHARS:
        return joined
    trimmed = joined[: MAX_ABOUT_CHARS - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return f"{trimmed}…" if trimmed else joined[:MAX_ABOUT_CHARS]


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
_INNER_HEADING_RE = re.compile(r"<h[1-4]\b[^>]*>([\s\S]*?)</h[1-4]\s*>", re.IGNORECASE)
_BOOKING_HOSTS = ("calendly.com", "cal.com", "acuityscheduling.com", "tidycal.com", "savvycal.com")
MAX_CONTACT_LINKS_PER_PAGE = 6
MAX_NEWSLETTER_LINKS_PER_PAGE = 4
MAX_ARTICLE_LINKS_PER_PAGE = 12


def _extract_links_and_signals(
    clean_html: str, page_url: str | None
) -> tuple[
    list[dict[str, str]],
    list[dict[str, str]],
    list[dict[str, str]],
    list[dict[str, str]],
    list[dict[str, str]],
    list[str],
    bool,
    bool,
    bool,
]:
    """Extract social, policy, contact, newsletter, article, and about links plus signals."""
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
    about_links: list[str] = []
    seen_about: set[str] = set()

    base_host = (urlparse(page_url).hostname or "").lower().removeprefix("www.") if page_url else ""
    has_email_signup = bool(_EMAIL_INPUT_RE.search(clean_html))
    has_cart = bool(_CART_SIGNAL_RE.search(clean_html))
    has_media_kit = bool(_MEDIA_KIT_RE.search(clean_html))

    for match in _ANCHOR_RE.finditer(clean_html):
        raw_href = (match.group(1) or match.group(2) or "").strip()
        if not raw_href or raw_href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        resolved = _resolve_http_url(html.unescape(raw_href), page_url)
        if not resolved:
            continue
        inner_html = match.group(3)
        anchor_text = _clean_text(inner_html)[:120]
        parsed = urlparse(resolved)
        link_host = (parsed.hostname or "").lower().removeprefix("www.")
        path_lower = parsed.path.lower()

        social = _classify_social_link(resolved)
        if social and social["platform"] not in seen_social and len(socials) < MAX_SOCIALS_PER_PAGE:
            seen_social.add(social["platform"])
            socials.append(social)
            if social["platform"] == "substack":
                has_email_signup = True
            continue

        same_site = bool(
            base_host and (link_host == base_host or link_host.endswith(f".{base_host}"))
        )
        path_segs = [s for s in path_lower.split("/") if s]

        # About / story link discovery (same-origin only)
        if same_site:
            is_about_path = any(
                any(tok in _ABOUT_TOKENS for tok in re.split(r"[-_]+", seg)) for seg in path_segs
            )
            is_about_text = bool(
                re.search(r"\b(?:about|story|bio|meet)\b", anchor_text, re.IGNORECASE)
            )
            if (
                (is_about_path or is_about_text)
                and resolved not in seen_about
                and len(about_links) < MAX_ABOUT_LINKS_PER_PAGE
            ):
                seen_about.add(resolved)
                about_links.append(resolved)

            # Same-origin links to individual articles (/blog/<slug>, /articles/<slug>, etc.)
            # are blog posts, never store policies (e.g. an article about "revenue delivery").
            if classify_url_bucket(resolved) == "blogs" and len(path_segs) >= 2:
                if resolved not in seen_articles and len(articles) < MAX_ARTICLE_LINKS_PER_PAGE:
                    inner_h = _INNER_HEADING_RE.search(inner_html)
                    art_title = _clean_text(inner_h.group(1))[:160] if inner_h else anchor_text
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
    testimonials: list[dict[str, str]] = field(default_factory=list)
    social_links: list[dict[str, str]] = field(default_factory=list)
    policy_links: list[dict[str, str]] = field(default_factory=list)
    contact_links: list[dict[str, str]] = field(default_factory=list)
    newsletter_links: list[dict[str, str]] = field(default_factory=list)
    article_links: list[dict[str, str]] = field(default_factory=list)
    about_links: list[str] = field(default_factory=list)
    has_email_signup: bool = False
    has_cart: bool = False
    has_media_kit: bool = False
    has_address: bool = False
    site_name: str | None = None
    headings: list[tuple[int, str]] = field(default_factory=list)
    ctas: list[dict[str, str]] = field(default_factory=list)


_HEADING_RE = re.compile(r"<h([1-3])\b[^>]*>([\s\S]*?)</h\1\s*>", re.IGNORECASE)
_CLICKABLE_RE = re.compile(r"<(a|button)\b([^>]*)>([\s\S]*?)</\1\s*>", re.IGNORECASE)
_HREF_RE = re.compile(r"""\bhref\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")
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


def _visible_text(fragment: str) -> str:
    return " ".join(html.unescape(_TAG_RE.sub(" ", fragment)).split())


def _extract_headings(clean_html: str) -> list[tuple[int, str]]:
    """h1-h3 headings in page order, as (level, text)."""
    headings: list[tuple[int, str]] = []
    for match in _HEADING_RE.finditer(clean_html):
        text = _visible_text(match.group(2))
        if text:
            headings.append((int(match.group(1)), text[:160]))
        if len(headings) >= MAX_HEADINGS_PER_PAGE:
            break
    return headings


def _extract_ctas(clean_html: str, page_url: str | None) -> list[dict[str, str]]:
    """Short links and buttons that invite an action or offer a free resource."""
    ctas: list[dict[str, str]] = []
    seen: set[str] = set()
    for match in _CLICKABLE_RE.finditer(clean_html):
        text = _visible_text(match.group(3)).strip(" →›»>-")
        if FREE_RESOURCE_RE.search(text) and not CTA_START_RE.match(text):
            # A resource card links its title and a subtitle; keep the title part.
            parts = [_visible_text(p) for p in _TAG_RE.split(match.group(3))]
            text = next((p for p in parts if FREE_RESOURCE_RE.search(p)), text).strip(" →›»>-")
        if not (3 <= len(text) <= 60) or not (
            CTA_START_RE.match(text) or FREE_RESOURCE_RE.search(text)
        ):
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        href_match = _HREF_RE.search(match.group(2))
        raw_href = next((g for g in href_match.groups() if g), "") if href_match else ""
        url = _resolve_http_url(html.unescape(raw_href), page_url) if raw_href else None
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
    # Extract JSON-LD before stripping <script> tags.
    ld_details, ld_reviews, ld_has_address = _extract_ld_json_details(html_text, page_url)

    # Strip script and style blocks to prevent injection and script tag leaks
    clean_html = re.sub(r"<script[\s\S]*?</script>", "", html_text, flags=re.IGNORECASE)
    clean_html = re.sub(r"<style[\s\S]*?</style>", "", clean_html, flags=re.IGNORECASE)

    title: str | None = None
    title_match = _TITLE_RE.search(clean_html)
    if title_match:
        collapsed = " ".join(html.unescape(title_match.group(1)).split())
        if collapsed:
            title = collapsed[:200]

    meta_amount: str | None = None
    meta_currency: str | None = None
    og_title: str | None = None
    og_image: str | None = None
    meta_desc: str | None = None
    og_desc: str | None = None
    og_site_name: str | None = None

    for tag_match in _META_TAG_RE.finditer(clean_html):
        attrs: dict[str, str] = {}
        for attr_match in _ATTR_RE.finditer(tag_match.group(1)):
            key = attr_match.group(1).lower()
            val = attr_match.group(2) or attr_match.group(3) or attr_match.group(4) or ""
            attrs[key] = html.unescape(val).strip()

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
                for offer in _ld_json_product_offers(html_text)
                if offer.get("priceCurrency")
            ),
            None,
        )
    price_hint = _format_price(meta_amount, meta_currency) if meta_amount else None
    if price_hint is None:
        price_hint = ld_details["price_hint"] or extract_ld_json_price(html_text)
    if price_hint is None:
        haystack = " ".join(part for part in (final_title, meta_desc) if part)
        price_match = _PRICE_TEXT_RE.search(haystack)
        if price_match:
            price_hint = price_match.group(0).strip()

    image_url = og_image or ld_details["image_url"]
    story_excerpt = _extract_story_excerpt(clean_html, page_url, final_title)
    testimonials = _extract_marked_testimonials(clean_html, page_url, ld_reviews)
    (
        socials,
        policies,
        contacts,
        newsletters,
        articles,
        about_links,
        has_email,
        has_cart,
        has_media_kit,
    ) = _extract_links_and_signals(clean_html, page_url)
    has_address = ld_has_address or bool(_ADDRESS_TAG_RE.search(clean_html))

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
        testimonials=testimonials,
        social_links=socials,
        policy_links=policies,
        contact_links=contacts,
        newsletter_links=newsletters,
        article_links=articles,
        about_links=about_links,
        has_email_signup=has_email,
        has_cart=has_cart,
        has_media_kit=has_media_kit,
        has_address=has_address,
        site_name=og_site_name,
        headings=_extract_headings(clean_html),
        ctas=_extract_ctas(clean_html, page_url),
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

    for match in _ANCHOR_RE.finditer(html_text):
        raw_href = (match.group(1) or match.group(2) or "").strip()
        if not raw_href or raw_href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        resolved = urljoin(final_url, html.unescape(raw_href))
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
        anchor_text = " ".join(html.unescape(_HTML_TAG_RE.sub(" ", match.group(3))).split())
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
