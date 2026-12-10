"""Pure function social-handle extractor for crawled storefront pages and markup.

Extracts confirmed, normalized social handles (Instagram, Facebook, Pinterest,
TikTok, YouTube, Twitter/X) from raw HTML (links, meta tags, JSON-LD sameAs) or
crawl data structures without any model calls or network dependencies.
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from typing import Any
from urllib.parse import unquote, urlparse

# Supported platforms and domain matches
PLATFORMS: dict[str, str] = {
    "instagram.com": "instagram",
    "facebook.com": "facebook",
    "fb.com": "facebook",
    "pinterest.com": "pinterest",
    "pinterest.ca": "pinterest",
    "pinterest.co.uk": "pinterest",
    "tiktok.com": "tiktok",
    "youtube.com": "youtube",
    "twitter.com": "twitter",
    "x.com": "twitter",
}

# Subpaths that indicate shares, feeds, or non-profile pages to reject
IGNORED_PATHS = {
    "p",
    "reel",
    "reels",
    "stories",
    "explore",
    "share",
    "sharer",
    "sharer.php",
    "intent",
    "pin",
    "pins",
    "dialog",
    "tr",
    "watch",
    "login",
    "signup",
    "terms",
    "privacy",
    "help",
    "hashtag",
    "tags",
}

URL_REGEX = re.compile(r"""https?://[^\s<>"'\)]+""", re.IGNORECASE)


class _SocialHTMLParser(HTMLParser):
    """Single-pass O(n) HTML parser extracting JSON-LD blocks, `<a href>`, and `<meta>` values."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ld_json_blocks: list[str] = []
        self.candidates: list[str] = []
        self._in_ld_json = False
        self._ld_chunks: list[str] = []

    def _inspect_tag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        if tag_l == "script":
            for k, v in attrs:
                if k and k.lower() == "type" and v and "application/ld+json" in v.lower():
                    self._in_ld_json = True
                    self._ld_chunks = []
                    return
        elif tag_l == "a":
            for k, v in attrs:
                if k and k.lower() == "href" and v:
                    self.candidates.append(v)
        elif tag_l == "meta":
            for k, v in attrs:
                if k and k.lower() in {"content", "property", "name"} and v:
                    self.candidates.append(v)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._inspect_tag(tag, attrs)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._inspect_tag(tag, attrs)
        if tag.lower() == "script" and self._in_ld_json:
            self._in_ld_json = False
            self._ld_chunks = []

    def handle_data(self, data: str) -> None:
        if self._in_ld_json:
            self._ld_chunks.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._in_ld_json:
            self._in_ld_json = False
            raw = "".join(self._ld_chunks).strip()
            self._ld_chunks = []
            if raw:
                self.ld_json_blocks.append(raw)


def _clean_handle(raw_handle: str) -> str:
    handle = raw_handle.strip().lstrip("@")
    handle = handle.split("?")[0].split("#")[0].strip("/")
    return f"@{handle}" if handle else ""


def _canonical_url(platform: str, handle: str) -> str:
    clean = handle.lstrip("@")
    if platform == "instagram":
        return f"https://instagram.com/{clean}"
    if platform == "facebook":
        return f"https://facebook.com/{clean}"
    if platform == "pinterest":
        return f"https://pinterest.com/{clean}"
    if platform == "tiktok":
        return f"https://tiktok.com/@{clean}"
    if platform == "youtube":
        return f"https://youtube.com/@{clean}"
    if platform == "twitter":
        return f"https://x.com/{clean}"
    return f"https://{platform}.com/{clean}"


def _parse_candidate_url(raw_url: str) -> tuple[str, str, str] | None:
    """Parse a URL into (platform, handle, canonical_url) or None if invalid/non-profile."""
    trimmed = unquote(raw_url.strip())
    if not trimmed or not re.match(r"^https?://", trimmed, re.IGNORECASE):
        return None

    try:
        parsed = urlparse(trimmed)
    except Exception:
        return None

    netloc = (parsed.netloc or "").lower().replace("www.", "")
    platform: str | None = None
    for domain_pattern, name in PLATFORMS.items():
        if netloc == domain_pattern or netloc.endswith(f".{domain_pattern}"):
            platform = name
            break

    if not platform:
        return None

    # Path segments
    path_segments = [p for p in parsed.path.strip("/").split("/") if p]
    if not path_segments:
        return None

    first = path_segments[0].lower()
    if first in IGNORED_PATHS or first.startswith(("_", ".", "#")):
        return None

    # Platform-specific path parsing
    handle = ""
    if platform in ("instagram", "facebook", "pinterest"):
        handle = path_segments[0]
    elif platform == "tiktok":
        handle = path_segments[0] if path_segments[0].startswith("@") else f"@{path_segments[0]}"
    elif platform == "youtube":
        if first in ("c", "channel", "user") and len(path_segments) > 1:
            handle = path_segments[1]
        else:
            handle = path_segments[0]
    elif platform == "twitter":
        handle = path_segments[0]

    cleaned = _clean_handle(handle)
    if not cleaned or len(cleaned) <= 2:
        return None

    # Reject handles that look like system scripts, query strings, or common non-usernames
    if cleaned.lower() in ("@null", "@undefined", "@true", "@false", "@admin", "@user"):
        return None

    canonical = _canonical_url(platform, cleaned)
    return platform, cleaned, canonical


def extract_social_handles(content: str | dict[str, Any] | list[Any]) -> list[dict[str, Any]]:
    """Extract and normalize unique social handles from HTML or crawl data structures.

    Returns a list of dicts:
    [
        {
            "platform": "instagram",
            "handle": "@artofsarabjit",
            "url": "https://instagram.com/artofsarabjit",
            "confirmed": True,
            "source": "crawl",
        },
        ...
    ]
    """
    candidates: list[str] = []

    def _collect(obj: Any) -> None:
        if isinstance(obj, str):
            if "<" in obj:
                parser = _SocialHTMLParser()
                # Use feed() without close() to avoid CPython's O(n^2) EOF rescan on
                # truncated unclosed tags (e.g. repeated `<a ` with no closing `>`).
                parser.feed(obj)
                for script_body in parser.ld_json_blocks:
                    try:
                        data = json.loads(script_body)
                        _collect(data)
                    except Exception:
                        pass
                candidates.extend(parser.candidates)
            # Also raw URL regex (linear O(n), no nested quantifiers)
            candidates.extend(URL_REGEX.findall(obj))
        elif isinstance(obj, dict):
            # Inspect sameAs in JSON-LD
            same_as = obj.get("sameAs")
            if isinstance(same_as, list):
                candidates.extend(str(item) for item in same_as if item)
            elif isinstance(same_as, str):
                candidates.append(same_as)

            # Inspect common crawl keys
            for key in (
                "url",
                "loc",
                "social_urls",
                "links",
                "channels",
                "suggested_socials",
                "socials",
            ):
                val = obj.get(key)
                if val is not None:
                    _collect(val)
        elif isinstance(obj, list):
            for item in obj:
                _collect(item)

    _collect(content)

    results: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    for raw in candidates:
        parsed = _parse_candidate_url(raw)
        if not parsed:
            continue
        platform, handle, canonical = parsed
        key = (platform, handle.lower())
        if key in seen:
            continue
        seen.add(key)
        results.append(
            {
                "platform": platform,
                "handle": handle,
                "url": canonical,
                "confirmed": True,
                "source": "crawl",
            }
        )

    # Sort deterministically by platform then handle
    results.sort(key=lambda s: (s["platform"], s["handle"].lower()))
    return results


_ETSY_NON_SHOP_SUBDOMAINS = frozenset(
    {"www", "m", "help", "community", "blog", "investors", "news", "api", "developers", "status"}
)
_GOODREADS_NON_PROFILE_SEGS = frozenset(
    {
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
        "user",
    }
)
_SAATCHI_NON_PROFILE_SEGS = frozenset(
    {"paintings", "art", "photography", "drawings", "sculpture", "prints", "search", "account"}
)


def extract_channel_from_url(raw_url: str) -> dict[str, str] | None:
    """Extract a single channel dict (`platform`, `handle`, `url`) from a pasted creator link.

    Covers blocked or platform-hosted links (Etsy, Instagram, Facebook, LinkedIn, Amazon Author,
    Goodreads, Saatchi Art, Substack, Pinterest, TikTok, YouTube, X) without any network I/O.
    """
    trimmed = unquote(str(raw_url or "").strip())
    if not trimmed:
        return None
    if "://" not in trimmed:
        trimmed = f"https://{trimmed.lstrip('@')}"
    try:
        parsed = urlparse(trimmed)
    except Exception:
        return None

    host = (parsed.hostname or "").lower().rstrip(".")
    bare_host = host.removeprefix("www.")
    if not bare_host:
        return None
    segs = [s for s in parsed.path.strip("/").split("/") if s]

    # Etsy shop / subdomain / profile
    if bare_host == "etsy.com" or bare_host.endswith(".etsy.com"):
        shop = ""
        if bare_host != "etsy.com":
            sub = bare_host.removesuffix(".etsy.com").split(".")[-1]
            if sub and sub not in _ETSY_NON_SHOP_SUBDOMAINS:
                shop = sub
        if not shop and segs:
            # Handle optional 2-letter locale prefix such as /uk/shop/Name
            idx = 1 if len(segs) >= 3 and len(segs[0]) == 2 and segs[0].isalpha() else 0
            if len(segs) > idx + 1 and segs[idx].lower() in {"shop", "people"}:
                shop = segs[idx + 1]
        clean_shop = shop.split("?")[0].split("#")[0].strip("/")
        canonical = (
            f"https://www.etsy.com/shop/{clean_shop}"
            if clean_shop
            else f"https://{host}{parsed.path}"
        )
        return {"platform": "etsy", "handle": clean_shop, "url": canonical}

    # LinkedIn personal / company profile
    if bare_host == "linkedin.com" or bare_host.endswith(".linkedin.com"):
        handle = ""
        kind_seg = "in"
        if len(segs) >= 2 and segs[0].lower() in {"in", "company"}:
            kind_seg = segs[0].lower()
            handle = segs[1]
        elif len(segs) >= 3 and segs[0].lower() == "pub":
            kind_seg = "in"
            handle = segs[1]
        clean_handle = handle.split("?")[0].split("#")[0].strip("/")
        canonical = (
            f"https://www.linkedin.com/{kind_seg}/{clean_handle}"
            if clean_handle
            else f"https://{host}{parsed.path}"
        )
        return {"platform": "linkedin", "handle": clean_handle, "url": canonical}

    # Amazon author / storefront
    if bare_host.startswith("amazon."):
        handle = ""
        if segs and segs[0].lower() == "author" and len(segs) >= 2:
            handle = segs[1]
        elif segs and segs[0].lower() == "stores":
            if len(segs) >= 3 and segs[1].lower() == "author":
                handle = segs[2]
            elif (
                len(segs) >= 4
                and segs[2].lower() == "author"
                or len(segs) >= 2
                and segs[1].lower() not in {"page", "node"}
            ):
                handle = segs[1]
        elif len(segs) >= 2 and segs[-2].lower() == "e" and segs[-1].upper().startswith("B"):
            handle = segs[-3] if len(segs) >= 3 else segs[-1]
        elif segs and segs[0].lower() in {"dp", "gp"}:
            return None
        clean_handle = handle.split("?")[0].split("#")[0].strip("/")
        canonical = f"https://{host}{parsed.path}"
        if clean_handle or (segs and segs[0].lower() in {"author", "stores"}):
            return {"platform": "amazon_author", "handle": clean_handle, "url": canonical}
        return None

    # Goodreads author profile
    if bare_host == "goodreads.com" or bare_host.endswith(".goodreads.com"):
        if not segs:
            return None
        first = segs[0].lower()
        if first in _GOODREADS_NON_PROFILE_SEGS:
            return None
        if first == "author" and len(segs) >= 3 and segs[1].lower() == "show":
            raw_slug = segs[2]
            # Strip leading numeric author ID when followed by ".Author_Name"
            if "." in raw_slug and raw_slug.split(".", 1)[0].isdigit():
                handle = raw_slug.split(".", 1)[1].replace("_", " ")
            else:
                handle = raw_slug
        else:
            handle = segs[-1]
        return {
            "platform": "goodreads",
            "handle": handle.strip(),
            "url": f"https://{host}{parsed.path}",
        }

    # Saatchi Art profile
    if bare_host == "saatchiart.com" or bare_host.endswith(".saatchiart.com"):
        handle = ""
        if segs and segs[0].lower() not in _SAATCHI_NON_PROFILE_SEGS:
            handle = segs[0]
        return {
            "platform": "saatchiart",
            "handle": handle.strip(),
            "url": f"https://www.saatchiart.com/{handle}"
            if handle
            else f"https://{host}{parsed.path}",
        }

    # Substack publication or writer profile
    if bare_host.endswith(".substack.com") and bare_host != "substack.com":
        sub = bare_host.removesuffix(".substack.com")
        return {"platform": "substack", "handle": sub, "url": f"https://{bare_host}"}
    if bare_host == "substack.com" and segs and segs[0].startswith("@"):
        return {"platform": "substack", "handle": segs[0], "url": f"https://substack.com/{segs[0]}"}

    # instagr.am short domain
    if bare_host == "instagr.am" and segs and segs[0].lower() not in IGNORED_PATHS:
        cleaned = _clean_handle(segs[0])
        if cleaned and len(cleaned) > 2:
            return {
                "platform": "instagram",
                "handle": cleaned,
                "url": _canonical_url("instagram", cleaned),
            }

    # Standard social platforms (Instagram, Facebook, Pinterest, TikTok, YouTube, X)
    parsed_social = _parse_candidate_url(trimmed)
    if parsed_social is not None:
        platform, handle, canonical = parsed_social
        if platform == "twitter":
            platform = "x"
        return {"platform": platform, "handle": handle, "url": canonical}

    # Bare blocked social root without a handle (e.g. https://instagram.com/)
    if bare_host in {"instagram.com", "instagr.am"}:
        return {"platform": "instagram", "handle": "", "url": f"https://{host}{parsed.path}"}
    if bare_host in {"facebook.com", "fb.com"}:
        return {"platform": "facebook", "handle": "", "url": f"https://{host}{parsed.path}"}

    return None
