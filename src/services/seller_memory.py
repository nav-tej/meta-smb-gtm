"""Seller Memory & Personalization services (PRD Section 12, Batch 1).

Handles:
1. Grounded shop-scan proposal extraction (observed facts vs interpretations, never invented).
2. Rescan diffs that preserve seller corrections until explicitly accepted.
3. Plain-language & fixture/approved voice transcript interpretation into reviewable entries.
4. Feedback/dismiss-driven update suggestions (explicit approval required).
5. Role-aware competitor & context recommendation ranking ("Why this fits" + editor defaults).
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, NamedTuple, get_args

from src.models.content_plan import Channel
from src.models.seller import (
    CompetitorEntry,
    CompetitorRole,
    DismissSignal,
    SellerMemoryDiffItem,
    SellerMemoryEntry,
    SellerPreferences,
    SuggestedMemoryUpdate,
)
from src.models.voice import VoiceProfile
from src.services import youtube_channels
from src.services.move_posts import (
    TASK_MOVES,
    MoveFacts,
    SellerKind,
    item_page,
    move_post,
)


def _possessive(name: str) -> str:
    """ "Wild Meadow Prints'" and "Kiln Row's": a name ending in s takes an apostrophe only."""
    return f"{name}'" if name.rstrip().lower().endswith("s") else f"{name}'s"


# What callers pass when setup has no name yet (a refused Etsy page, say). Not a name to print:
# "Invite custom orders for Your business" (Dec 26). Create's `realName` keeps the same list.
_NAME_STAND_INS = {"", "your business", "your shop", "your studio", "my shop"}


def _is_named(name: str) -> bool:
    return name.strip().lower() not in _NAME_STAND_INS


def _extract_profile_parts(
    doc: dict[str, Any],
) -> tuple[SellerPreferences, VoiceProfile, list[CompetitorEntry], list[DismissSignal]]:
    raw_pref = doc.get("preferences")
    pref = (
        SellerPreferences.model_validate(raw_pref)
        if isinstance(raw_pref, dict)
        else SellerPreferences()
    )
    onb_doc = doc.get("onboarding")
    if isinstance(onb_doc, dict) and onb_doc.get("creator_kind") in {
        "art",
        "books",
        "services",
        "mix",
    }:
        object.__setattr__(pref, "_inferred_creator_kind", onb_doc["creator_kind"])
    raw_voice = doc.get("voice_profile")
    voice = (
        VoiceProfile.model_validate(raw_voice) if isinstance(raw_voice, dict) else VoiceProfile()
    )

    comps: list[CompetitorEntry] = list(pref.competitor_entries)
    if not comps:
        onb = doc.get("onboarding")
        raw_comps = onb.get("competitors") if isinstance(onb, dict) else None
        if isinstance(raw_comps, list):
            for c in raw_comps:
                if isinstance(c, dict) and c.get("url"):
                    role = c.get("role")
                    if role not in {"similar_audience", "price_reference", "inspiration"}:
                        role = "similar_audience"
                    comps.append(
                        CompetitorEntry(
                            name=str(c.get("name") or "")[:140],
                            url=str(c.get("url"))[:500],
                            role=role,
                            rationale=str(c.get("rationale") or c.get("reason") or "")[:280],
                            reason=str(c.get("reason") or c.get("rationale") or "")[:280],
                            selected=c.get("selected", True) is not False,
                        )
                    )

    raw_signals = doc.get("dismiss_signals") or []
    signals: list[DismissSignal] = []
    if isinstance(raw_signals, list):
        for s in raw_signals:
            if isinstance(s, dict):
                try:
                    signals.append(DismissSignal.model_validate(s))
                except Exception:
                    continue
    return pref, voice, comps, signals


DEMO_VOICE_FIXTURES: dict[str, dict[str, str]] = {
    "watercolor_studio": {
        "id": "watercolor_studio",
        "label": "Sample voice note · Watercolor landscape seller [demo · 0 runs]",
        "transcript": (
            "I run Wild Meadow Studio painting coastal and alpine watercolors. "
            "Archival prints start at $35 and framed originals are $280 on my site. "
            "I only have 15 minutes a week right now, post mostly on Instagram, want to invite "
            "more custom commissions without quoting a price up front, and keep captions short "
            "with zero discount codes."
        ),
    },
    "ceramics_studio": {
        "id": "ceramics_studio",
        "label": "Sample voice note · Handmade ceramics seller [demo · 0 runs]",
        "transcript": (
            "I make small-batch stoneware mugs starting at $42 in my own shop. "
            "I have about 30 minutes a week for Instagram and Facebook, want gift-ready "
            "bundling ideas for weekend markets, and prefer warm captions without hype words."
        ),
    },
}

_GIFT_KEYWORDS = ("gift", "print", "card", "mug", "mini", "watercolor", "landscape", "art", "set")
_COMMISSION_KEYWORDS = ("commission", "custom", "bespoke", "portrait", "made to order")


def _whole_word_pattern(words: tuple[str, ...]) -> re.Pattern[str]:
    """Whole words with simple endings, so "art" never matches "startups", "print" never
    matches "sprint" and "custom" never matches "customers"."""
    return re.compile(r"\b(?:" + "|".join(re.escape(w) for w in words) + r")(?:s|ed|ing)?\b")


_GIFT_RE = _whole_word_pattern(_GIFT_KEYWORDS)
_COMMISSION_RE = _whole_word_pattern(_COMMISSION_KEYWORDS)
BusinessType = Literal["products", "services", "both"]
CreatorKind = Literal["art", "books", "services", "mix"]
_KNOWN_CHANNELS = ("instagram", "facebook", "website", "marketplace", "etsy", "tiktok", "pinterest")

_ROLE_LABELS: dict[CompetitorRole, str] = {
    "similar_audience": "Similar audience",
    "price_reference": "Price reference",
    "inspiration": "Inspiration",
}


def _slugify(text: str, max_len: int = 40) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (cleaned[:max_len] or "entry").strip("-")


def _today_iso() -> str:
    return datetime.now(UTC).date().isoformat()


# Channel keys are lower case ("linkedin", "tiktok"); str.title() would print "Linkedin".
_CHANNEL_NAMES = {
    "linkedin": "LinkedIn",
    "tiktok": "TikTok",
    "youtube": "YouTube",
    "x": "X",
    "facebook": "Facebook",
    "instagram": "Instagram",
    "pinterest": "Pinterest",
    "etsy": "Etsy",
    "substack": "Substack",
    "goodreads": "Goodreads",
    "amazon_author": "Amazon Author",
    "newsletter": "Newsletter",
    "email": "Newsletter",
    "google_business": "Google Business Profile",
    "saatchiart": "Saatchi Art",
}
# Where Create can make a post, by the ids setup and the scan save. "etsy" and "website" are where
# people buy, not where a post goes.
_POST_CHANNELS = {
    **{channel: channel for channel in get_args(Channel)},
    "newsletter": "email",
    "substack": "email",
}
_YOUTUBE_CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{20,}$")


def _channel_name(channel: object) -> str:
    key = str(channel or "").strip()
    return _CHANNEL_NAMES.get(key.lower(), key.title())


class ChannelWords(NamedTuple):
    """How a move's advice names its channel. Empty while we don't know where the seller posts."""

    on: str = ""  # " on LinkedIn", " in your newsletter"
    kind: str = ""  # "LinkedIn " before "post" or "note"

    @property
    def post(self) -> str:
        return f"Post{self.on}" if self.on else "Write a post"


def _channel_words(channel: str) -> ChannelWords:
    name = _channel_name(channel)
    return ChannelWords(f" on {name}", f"{name} ")


def _own_channel_words(channel: str) -> ChannelWords:
    if channel == "email":
        return ChannelWords(" in your newsletter", "newsletter ")
    return _channel_words(channel) if channel else ChannelWords()


def _own_channels(saved: list[str], entries: list[SellerMemoryEntry]) -> list[str]:
    """A seller's channels: the ones they saved, then the ones confirmed on their profile while
    none of the saved ones takes a post. Mirrored by `ownSavedChannels` in today.js.

    A consultant whose site links LinkedIn was told to post on Instagram (Dec 27).
    """
    channels = [channel.lower() for channel in saved]
    if any(channel in _POST_CHANNELS for channel in channels):
        return channels
    keys = [e.key.removeprefix("channels.") for e in entries if e.key.startswith("channels.")]
    found = [key for key in keys if key not in {"active", "extra"}]
    website = ["website"] if found and not channels else []  # where we found them
    return list(dict.fromkeys([*channels, *found, *website]))


_SENTENCE_START = re.compile(r"(?:i|we|my|our|i['’]m|we['’]re)\b", re.IGNORECASE)


def _typed_offer(entries: list[SellerMemoryEntry]) -> str:
    """The first thing the seller named in setup in their own words, else "".

    Setup's chips ("Prints", "Originals") name a kind of thing, so they never count, and neither
    does a sentence ("I paint pet portraits"): a post's opening line needs a name.
    """
    for entry in entries:
        typed = str(entry.data.get("typed") or "")
        if entry.key != "offer.focus" or typed.lower() not in entry.value.lower():
            continue
        first = re.split(r"[,;\n]", typed)[0].strip(" .")
        if 2 < len(first) <= 80 and not _SENTENCE_START.match(first):
            return first[0].upper() + first[1:]
    return ""


def _format_channel_value(platform: str, handle: str, url: str) -> str:
    """Format a channel entry value so every surface shows the platform alongside the handle."""
    plat_name = _channel_name(platform)
    cleaned = handle.strip()
    if platform == "youtube" and _YOUTUBE_CHANNEL_ID_RE.fullmatch(cleaned):
        return f"{plat_name} · Channel linked"
    if cleaned:
        if cleaned.lower() == plat_name.lower():
            return plat_name
        return f"{plat_name} · {cleaned}"[:300]
    if url:
        return f"{plat_name} · {url}"[:300]
    return plat_name


def make_pasted_link_channel_entry(
    channel: dict[str, str],
    *,
    scan_date: str | None = None,
) -> SellerMemoryEntry:
    """Build a Where-you-sell-and-post entry from a pasted link (never marked as read)."""
    when = scan_date or _today_iso()
    platform = str(channel.get("platform") or "").strip().lower()
    handle = str(channel.get("handle") or "").strip()[:120]
    url = str(channel.get("url") or "").strip()[:500]
    plat_name = _channel_name(platform)
    return SellerMemoryEntry(
        id=f"link-channel-{_slugify(platform, 24)}",
        key=f"channels.{platform}",
        label=plat_name,
        value=_format_channel_value(platform, handle, url),
        kind="observation",
        scope="shop_default",
        source="user_input",
        source_url=url or None,
        scan_date=when,
        confidence="confirmed",
        status="accepted",
        url=url or None,
        data={
            "platform": platform,
            "handle": handle,
            "url": url,
            "from_pasted_link": True,
            "page_read": False,
        },
    )


_PRICE_TOKEN_RE = re.compile(
    r"\b(EUR|GBP|USD|CAD|AUD|CHF|JPY|INR)\s*([0-9]{1,5}(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)"
    r"|([$€£¥₹])\s*([0-9]{1,5}(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)",
    re.IGNORECASE,
)


def _norm_scope_token(value: str | None) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().lower())


def _format_currency_amount(prefix: str, amount: float, *, spaced: bool = False) -> str:
    num_str = f"{int(amount)}" if amount.is_integer() else f"{amount:,.2f}"
    return f"{prefix} {num_str}" if spaced else f"{prefix}{num_str}"


def _extract_price_tokens(price_hints: list[str]) -> list[tuple[str, float, str]]:
    """Extract (currency_key, numeric_value, display_str) preserving original currencies."""
    tokens: list[tuple[str, float, str]] = []
    seen_display: set[str] = set()
    for hint in price_hints:
        text = str(hint or "").strip()
        if not text:
            continue
        matched_any = False
        for m in _PRICE_TOKEN_RE.finditer(text):
            matched_any = True
            if m.group(1):
                code = m.group(1).upper()
                raw_num = m.group(2)
                spaced = True
                curr = code
            else:
                curr = m.group(3)
                raw_num = m.group(4)
                spaced = False
            try:
                num = float(raw_num.replace(",", ""))
            except ValueError:
                continue
            if num <= 0:
                continue
            display = _format_currency_amount(curr, num, spaced=spaced)
            if display not in seen_display:
                seen_display.add(display)
                tokens.append((curr, num, display))
        if not matched_any:
            # Bare numeric hints without currency must never be forced into USD "$".
            for m in re.finditer(r"(\d{1,5}(?:,\d{3})*(?:\.\d{1,2})?)", text):
                try:
                    num = float(m.group(1).replace(",", ""))
                except ValueError:
                    continue
                if num <= 0:
                    continue
                display = _format_currency_amount("", num, spaced=False)
                if display not in seen_display:
                    seen_display.add(display)
                    tokens.append(("", num, display))
    return sorted(tokens, key=lambda item: (item[0], item[1]))


def _extract_explicit_currency_prices(text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for m in _PRICE_TOKEN_RE.finditer(str(text or "")):
        item = f"{m.group(1).upper()} {m.group(2)}" if m.group(1) else f"{m.group(3)}{m.group(4)}"
        if item not in seen:
            seen.add(item)
            found.append(item)
    return found


def _extract_short_price(price_claim: str) -> str:
    text = str(price_claim or "").strip()
    if not text:
        return ""
    explicit = _extract_explicit_currency_prices(text)
    if explicit:
        return explicit[0]
    return text[:40]


MAX_PROFILE_ITEMS = 12
MAX_PROFILE_QUOTES = 5
MAX_PROFILE_CHANNELS = 10
MAX_PROFILE_POLICIES = 8
MAX_PROFILE_CONTACTS = 4
MAX_PROFILE_ARTICLES = 6


def _item_key_prefix(
    item: dict[str, Any], *, creator_kind: str | None, business_type: str | None
) -> tuple[str, str]:
    schema_type = str(item.get("schema_type") or "").strip().lower()
    bucket = str(item.get("bucket") or "").strip().lower()
    if creator_kind == "books" or schema_type == "book":
        return "books", "Book"
    if (
        creator_kind == "services"
        or business_type == "services"
        or schema_type == "service"
        or bucket == "services"
    ):
        return "services", "Service"
    return "offer.item", "Item"


def _services_signal_entries(
    signals: dict[str, Any] | None, source_url: str | None, when: str
) -> list[SellerMemoryEntry]:
    """Entries for a services site's main offer, free resources, buyer line and results.

    Read from its buttons and headings (``seller_profile.services_signals``). The buyer line
    is an interpretation the seller confirms; the rest is what the site says.
    """
    if not signals:
        return []
    out: list[SellerMemoryEntry] = []

    def add(entry_id: str, key: str, label: str, value: str, url: str | None, **extra: Any) -> None:
        link = (url or source_url or "").strip()[:500] or None
        out.append(
            SellerMemoryEntry(
                id=entry_id,
                key=key,
                label=label[:120],
                value=value[:300],
                kind=extra.pop("kind", "observation"),
                scope="shop_default",
                source="shop_scan",
                source_url=link,
                scan_date=when,
                confidence=extra.pop("confidence", "observed"),
                status="proposed",
                url=link,
                **extra,
            )
        )

    entry = signals.get("entry_offer") or {}
    if entry.get("text"):
        add(
            "scan-offer-entry",
            "offer.entry",
            "Main offer",
            entry["text"],
            entry.get("url"),
            title=entry["text"],
            data={"cta": entry["text"]},
        )
    for idx, free in enumerate(signals.get("free_resources") or [], start=1):
        if free.get("text"):
            add(
                f"scan-offer-free-{idx}",
                f"offer.free.{idx}",
                f"Free resource {idx}",
                free["text"],
                free.get("url"),
                title=free["text"],
            )
    hint = signals.get("audience_hint") or {}
    if hint.get("text"):
        add(
            "interp-audience-hint",
            "audience.hint",
            "Who it's for (from your headline)",
            hint["text"],
            hint.get("url"),
            kind="interpretation",
            confidence="inferred",
            uncertainty="Read from your headline. Confirm or change who hires you.",
        )
    for idx, result in enumerate(signals.get("result_headlines") or [], start=1):
        if result.get("text"):
            add(
                f"scan-proof-result-{idx}",
                f"proof.result.{idx}",
                f"Result {idx}",
                result["text"],
                result.get("url"),
            )
    return out


def extract_scan_proposals(
    *,
    business_name: str,
    primary_url: str,
    channel_results: list[dict[str, Any]],
    discovered_items: list[dict[str, Any]],
    detected_price_hints: list[str],
    suggested_socials: list[dict[str, Any]] | None = None,
    scan_date: str | None = None,
    product_key: str | None = None,
    destination: str | None = None,
    creator_kind: str | None = None,
    business_type: str | None = None,
    story_about: dict[str, str] | None = None,
    testimonials: list[dict[str, str]] | None = None,
    social_links: list[dict[str, str]] | None = None,
    policy_links: list[dict[str, str]] | None = None,
    contact_links: list[dict[str, str]] | None = None,
    newsletter_links: list[dict[str, str]] | None = None,
    articles: list[dict[str, str]] | None = None,
    services_signals: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Turn a shop scan into separate observed facts, interpretations, and missing questions."""
    when = scan_date or _today_iso()
    proposals: list[SellerMemoryEntry] = []
    partial_warnings: list[str] = []

    fetched_channels = [c for c in channel_results if c.get("status") == "fetched"]
    blocked_channels = [c for c in channel_results if c.get("status") != "fetched"]
    for blocked in blocked_channels:
        partial_warnings.append(
            f"{blocked.get('host') or blocked.get('url')}: could not read automatically "
            f"({blocked.get('note') or 'partial access'}). Enter missing details manually."
        )

    source_url = primary_url.strip() or (
        fetched_channels[0].get("url") if fetched_channels else None
    )

    if business_name.strip():
        proposals.append(
            SellerMemoryEntry(
                id="obs-shop-name",
                key="business_name",
                label="Shop name",
                value=business_name.strip()[:140],
                kind="observation",
                scope="shop_default",
                source="shop_scan",
                source_url=source_url,
                scan_date=when,
                confidence="observed",
                status="proposed",
            )
        )

    # Structured v2 offer/book/service entries (offer.item.<n>, books.<n>, services.<n>).
    item_counters: dict[str, int] = {}
    seen_item_keys: set[tuple[str, str]] = set()
    seen_item_titles: set[str] = set()
    for raw_item in discovered_items:
        if not isinstance(raw_item, dict):
            continue
        item_title = str(raw_item.get("title") or "").strip()[:180]
        item_url = str(raw_item.get("url") or source_url or "").strip()[:500]
        if not item_title:
            continue
        norm_title = item_title.lower()
        dedupe_key = (item_url, norm_title)
        if norm_title in seen_item_titles or dedupe_key in seen_item_keys:
            continue
        if sum(item_counters.values()) >= MAX_PROFILE_ITEMS:
            break
        seen_item_titles.add(norm_title)
        seen_item_keys.add(dedupe_key)
        prefix, label_prefix = _item_key_prefix(
            raw_item, creator_kind=creator_kind, business_type=business_type
        )
        idx = item_counters.get(prefix, 0) + 1
        item_counters[prefix] = idx
        item_price = str(raw_item.get("price_hint") or raw_item.get("price") or "").strip()[:60]
        item_image = str(raw_item.get("image_url") or raw_item.get("image") or "").strip()[:500]
        item_data: dict[str, Any] = {}
        for field_name in (
            "schema_type",
            "availability",
            "isbn",
            "author",
            "description",
            "bucket",
            "retailer_url",
        ):
            val = raw_item.get(field_name)
            if val:
                item_data[field_name] = str(val).strip()[:300]
        display_val = f"{item_title} ({item_price})" if item_price else item_title
        entry_slug = prefix.replace(".", "-")
        proposals.append(
            SellerMemoryEntry(
                id=f"scan-{entry_slug}-{idx}",
                key=f"{prefix}.{idx}",
                label=f"{label_prefix} {idx}",
                value=display_val[:320],
                kind="observation",
                scope="product",
                product_key=item_title[:120],
                destination=destination,
                source="shop_scan",
                source_url=item_url or source_url,
                scan_date=when,
                confidence="observed",
                status="proposed",
                title=item_title,
                price=item_price or None,
                image=item_image or None,
                url=item_url or None,
                data=item_data,
            )
        )

    # Structured v2 About / story entry (story.about).
    if isinstance(story_about, dict):
        story_text = str(story_about.get("text") or "").strip()[:600]
        story_url = str(story_about.get("source_url") or source_url or "").strip()[:500] or None
        if story_text:
            proposals.append(
                SellerMemoryEntry(
                    id="scan-story-about",
                    key="story.about",
                    label="About story",
                    value=story_text,
                    kind="observation",
                    scope="shop_default",
                    source="shop_scan",
                    source_url=story_url,
                    scan_date=when,
                    confidence="observed",
                    status="proposed",
                    url=story_url,
                )
            )

    # Structured v2 marked-up testimonials (proof.quote.<n>).
    for q_idx, raw_quote in enumerate((testimonials or [])[:MAX_PROFILE_QUOTES], start=1):
        if not isinstance(raw_quote, dict):
            continue
        q_text = str(raw_quote.get("quote") or "").strip()[:400]
        q_author = str(raw_quote.get("author") or "").strip()[:100]
        q_url = str(raw_quote.get("source_url") or source_url or "").strip()[:500] or None
        if not q_text or not q_author:
            continue
        proposals.append(
            SellerMemoryEntry(
                id=f"scan-proof-quote-{q_idx}",
                key=f"proof.quote.{q_idx}",
                label=f"Quote from {q_author}"[:120],
                value=f"“{q_text}”, {q_author}"[:600],
                kind="observation",
                scope="shop_default",
                source="shop_scan",
                source_url=q_url,
                scan_date=when,
                confidence="observed",
                status="proposed",
                url=q_url,
                data={"quote": q_text, "author": q_author},
            )
        )

    # Structured v2 social channel entries (channels.<platform>).
    seen_platforms: set[str] = set()
    combined_socials: list[dict[str, Any]] = [*(social_links or []), *(suggested_socials or [])]
    for raw_soc in combined_socials:
        if not isinstance(raw_soc, dict) or len(seen_platforms) >= MAX_PROFILE_CHANNELS:
            continue
        platform = str(raw_soc.get("platform") or "").strip().lower()
        soc_url = str(raw_soc.get("url") or "").strip()[:500]
        soc_handle = str(raw_soc.get("handle") or "").strip()[:120]
        if not platform or platform in seen_platforms or (not soc_url and not soc_handle):
            continue
        seen_platforms.add(platform)
        proposals.append(
            SellerMemoryEntry(
                id=f"scan-channel-{_slugify(platform, 24)}",
                key=f"channels.{platform}",
                label=_channel_name(platform),
                value=_format_channel_value(platform, soc_handle, soc_url),
                kind="observation",
                scope="shop_default",
                source="shop_scan",
                source_url=source_url or soc_url or None,
                scan_date=when,
                confidence="observed",
                status="proposed",
                url=soc_url or None,
                data={"platform": platform, "handle": soc_handle, "url": soc_url},
            )
        )

    # Newsletter links belong in channels (not Policies).
    if (
        "substack" not in seen_platforms
        and "newsletter" not in seen_platforms
        and "email" not in seen_platforms
    ):
        for raw_nl in newsletter_links or []:
            if not isinstance(raw_nl, dict):
                continue
            nl_url = str(raw_nl.get("url") or "").strip()[:500]
            nl_label = str(raw_nl.get("label") or "").strip()[:100]
            if not nl_url:
                continue
            seen_platforms.add("newsletter")
            nl_display = (
                f"Newsletter · {nl_label}"
                if nl_label and nl_label.lower() != "newsletter"
                else "Newsletter"
            )
            proposals.append(
                SellerMemoryEntry(
                    id="scan-channel-newsletter",
                    key="channels.newsletter",
                    label="Newsletter",
                    value=nl_display[:300],
                    kind="observation",
                    scope="shop_default",
                    source="shop_scan",
                    source_url=nl_url,
                    scan_date=when,
                    confidence="observed",
                    status="proposed",
                    url=nl_url,
                    data={
                        "platform": "newsletter",
                        "label": nl_label or "Newsletter",
                        "url": nl_url,
                    },
                )
            )
            break

    # Contact and booking links ("How people reach you", not Policies).
    seen_contact_kinds: set[str] = set()
    for raw_contact in contact_links or []:
        if not isinstance(raw_contact, dict) or len(seen_contact_kinds) >= MAX_PROFILE_CONTACTS:
            continue
        c_kind = str(raw_contact.get("kind") or "").strip().lower()
        c_label = str(raw_contact.get("label") or "").strip()[:100]
        c_url = str(raw_contact.get("url") or "").strip()[:500]
        if not c_kind or not c_url or c_kind in seen_contact_kinds:
            continue
        seen_contact_kinds.add(c_kind)
        display_label = c_label or c_kind.replace("_", " ").title()
        proposals.append(
            SellerMemoryEntry(
                id=f"scan-contact-{_slugify(c_kind, 24)}",
                key=f"contact.{c_kind}",
                label="How people reach you",
                value=f"How people reach you: {display_label}"[:300],
                kind="observation",
                scope="shop_default",
                source="shop_scan",
                source_url=c_url,
                scan_date=when,
                confidence="observed",
                status="proposed",
                title=display_label,
                url=c_url,
                data={"contact_kind": c_kind, "heading": display_label, "url": c_url},
            )
        )

    # Structured v2 real policy links only (policy.faq, policy.shipping, policy.returns,
    # policy.custom_orders).
    seen_policy_kinds: set[str] = set()
    for raw_pol in policy_links or []:
        if not isinstance(raw_pol, dict) or len(seen_policy_kinds) >= MAX_PROFILE_POLICIES:
            continue
        p_kind = str(raw_pol.get("kind") or "").strip().lower()
        p_label = str(raw_pol.get("label") or "").strip()[:100]
        p_url = str(raw_pol.get("url") or "").strip()[:500]
        if not p_kind or not p_url or p_kind in seen_policy_kinds:
            continue
        seen_policy_kinds.add(p_kind)
        display_label = p_label or p_kind.replace("_", " ").title()
        proposals.append(
            SellerMemoryEntry(
                id=f"scan-policy-{_slugify(p_kind, 24)}",
                key=f"policy.{p_kind}",
                label=display_label[:120],
                value=display_label[:300],
                kind="observation",
                scope="shop_default",
                source="shop_scan",
                source_url=p_url,
                scan_date=when,
                confidence="observed",
                status="proposed",
                title=display_label,
                url=p_url,
                data={"policy_kind": p_kind, "heading": display_label, "url": p_url},
            )
        )

    # Articles & blog posts written by the seller (content.article.N — never proof.result.N).
    seen_article_titles: set[str] = set()
    article_idx = 0
    combined_articles: list[dict[str, Any]] = [
        *(articles or []),
        *((services_signals or {}).get("articles") or []),
    ]
    for raw_art in combined_articles:
        if not isinstance(raw_art, dict) or article_idx >= MAX_PROFILE_ARTICLES:
            continue
        art_title = str(raw_art.get("title") or raw_art.get("text") or "").strip().rstrip(".")[:180]
        art_url = str(raw_art.get("url") or source_url or "").strip()[:500] or None
        if not art_title:
            continue
        norm_art = art_title.lower()
        if norm_art in seen_article_titles:
            continue
        seen_article_titles.add(norm_art)
        article_idx += 1
        proposals.append(
            SellerMemoryEntry(
                id=f"scan-article-{article_idx}",
                key=f"content.article.{article_idx}",
                label=f"Article {article_idx}",
                value=art_title,
                kind="observation",
                scope="shop_default",
                source="shop_scan",
                source_url=art_url,
                scan_date=when,
                confidence="observed",
                status="proposed",
                title=art_title,
                url=art_url,
            )
        )

    proposals.extend(_services_signal_entries(services_signals, source_url, when))

    titles = [
        str(item.get("title") or "").strip() for item in discovered_items if item.get("title")
    ]
    pages_found = sum(int(c.get("pages_found") or 0) for c in fetched_channels)
    if titles:
        first_item_url = str(discovered_items[0].get("url") or source_url or "") or None
        sample_summary = "; ".join(titles[:4])
        proposals.append(
            SellerMemoryEntry(
                id="obs-catalog-pages",
                key="catalog_summary",
                label="Scanned public pages",
                value=(
                    f"Read {max(pages_found, len(titles))} public page(s), "
                    f"including {sample_summary}."
                )[:320],
                kind="observation",
                scope="shop_default",
                source="shop_scan",
                source_url=first_item_url,
                scan_date=when,
                confidence="observed",
                status="proposed",
            )
        )
    elif primary_url:
        partial_warnings.append(
            "No product titles were extracted automatically. "
            "You can type a short description below."
        )

    price_tokens = _extract_price_tokens(detected_price_hints)
    lowest_price_display = ""
    price_source_url = source_url
    for item in discovered_items:
        if isinstance(item, dict) and item.get("price_hint") and item.get("url"):
            price_source_url = str(item.get("url"))
            break
    if price_tokens:
        currencies = list(dict.fromkeys(tok[0] for tok in price_tokens))
        if len(currencies) == 1:
            low = price_tokens[0][2]
            high = price_tokens[-1][2]
            lowest_price_display = low
            price_val = (
                f"Listed prices start at {low} (range {low}–{high})"
                if low != high
                else f"Listed item price: {low}"
            )
        else:
            lowest_price_display = price_tokens[0][2]
            price_val = f"Observed prices: {', '.join(tok[2] for tok in price_tokens[:4])}"
        proposals.append(
            SellerMemoryEntry(
                id="obs-price-range",
                key="price_range",
                label="Observed listing prices",
                value=price_val,
                kind="observation",
                scope="product",
                product_key=product_key,
                destination=destination,
                source="shop_scan",
                source_url=price_source_url,
                scan_date=when,
                confidence="observed",
                uncertainty=(
                    "Applies only to scanned pages; confirm destination pricing before posting."
                ),
                status="proposed",
            )
        )

    if suggested_socials:
        handles = ", ".join(
            f"{s.get('platform', 'social')}: {s.get('handle', '')}"
            for s in suggested_socials[:4]
            if s.get("handle")
        )
        if handles:
            proposals.append(
                SellerMemoryEntry(
                    id="obs-social-links",
                    key="linked_socials",
                    label="Social links found on shop",
                    value=handles[:300],
                    kind="observation",
                    scope="shop_default",
                    source="shop_scan",
                    source_url=source_url,
                    scan_date=when,
                    confidence="observed",
                    status="proposed",
                )
            )

    # Interpretations: grounded in scanned words, labeled as uncertain hypotheses.
    combined_titles = " ".join(titles).lower()
    if titles and _GIFT_RE.search(combined_titles):
        proposals.append(
            SellerMemoryEntry(
                id="interp-gift-fit",
                key="audience_hypothesis",
                label="Possible audience angle (interpretation)",
                value=(
                    "Work on these pages may appeal to gift and home-decor buyers"
                    if not lowest_price_display
                    else (
                        f"Pieces starting around {lowest_price_display} may appeal to gift buyers"
                    )
                ),
                kind="interpretation",
                scope="shop_default",
                source="shop_scan",
                source_url=source_url,
                scan_date=when,
                confidence="inferred",
                uncertainty=(
                    "Interpretation from scanned titles only. Confirm who actually buys from you."
                ),
                status="proposed",
            )
        )
    elif titles:
        proposals.append(
            SellerMemoryEntry(
                id="interp-catalog-focus",
                key="catalog_focus_hypothesis",
                label="Catalog focus (interpretation)",
                value=(
                    f"Your services include {titles[0][:80]}"
                    if business_type == "services"
                    else f"Your shop highlights {titles[0][:80]}"
                ),
                kind="interpretation",
                scope="shop_default",
                source="shop_scan",
                source_url=source_url,
                scan_date=when,
                confidence="inferred",
                uncertainty=(
                    "Inferred from scanned page titles. "
                    "Edit or dismiss it if your main focus differs."
                ),
                status="proposed",
            )
        )

    missing_questions = [
        {
            "key": "goal",
            "prompt": "What is your main goal right now?",
            "why_asked": "Decides whether we lead with commissions, gifts or shop visits.",
        },
        {
            "key": "channels",
            "prompt": "Which channels can you post to this week?",
            "why_asked": "Hides moves for channels you don't use.",
        },
        {
            "key": "minutes_per_week",
            "prompt": "How much time do you have per week?",
            "why_asked": "Filters out multi-step shoots when you only have 15 minutes.",
        },
    ]

    return {
        "business_name": business_name.strip(),
        "scan_date": when,
        "source_url": source_url,
        "partial_warnings": partial_warnings,
        "proposed_entries": proposals,
        "missing_questions": missing_questions,
    }


def _entry_scope_key(entry: SellerMemoryEntry) -> tuple[str, str, str, str]:
    return (
        entry.key,
        entry.scope,
        _norm_scope_token(entry.product_key),
        _norm_scope_token(entry.destination),
    )


def compute_rescan_diff(
    existing_entries: list[SellerMemoryEntry],
    scanned_entries: list[SellerMemoryEntry],
) -> dict[str, Any]:
    """Compare saved memory against a new scan without overwriting edits or dismissals."""
    by_key: dict[tuple[str, str, str, str], SellerMemoryEntry] = {}
    by_id: dict[str, SellerMemoryEntry] = {}
    dismissed_urls: set[tuple[str, str]] = set()
    for entry in existing_entries:
        if entry.status in {"accepted", "dismissed"}:
            by_key[_entry_scope_key(entry)] = entry
            by_id[entry.id] = entry
        if entry.status == "dismissed" and entry.url:
            prefix = entry.key.split(".", 1)[0]
            dismissed_urls.add((prefix, entry.url.strip().lower()))

    diff_items: list[SellerMemoryDiffItem] = []
    preserved_count = 0

    for candidate in scanned_entries:
        prior = by_key.get(_entry_scope_key(candidate)) or by_id.get(candidate.id)
        if prior is None and candidate.url:
            cand_prefix = candidate.key.split(".", 1)[0]
            if (cand_prefix, candidate.url.strip().lower()) in dismissed_urls:
                preserved_count += 1
                continue
        if prior is None:
            diff_items.append(
                SellerMemoryDiffItem(
                    entry_id=candidate.id,
                    key=candidate.key,
                    label=candidate.label,
                    kind=candidate.kind,
                    before_value=None,
                    after_value=candidate.value,
                    source_url=candidate.source_url,
                    scan_date=candidate.scan_date,
                    change_type="added",
                    preserves_seller_edit=False,
                )
            )
            continue

        if prior.status == "dismissed":
            preserved_count += 1
            continue

        preserves_edit = bool(prior.seller_edited or prior.source == "user_input")
        if preserves_edit and prior.value != candidate.value:
            preserved_count += 1
        change_type = "unchanged" if prior.value.strip() == candidate.value.strip() else "changed"
        diff_items.append(
            SellerMemoryDiffItem(
                entry_id=candidate.id,
                key=candidate.key,
                label=candidate.label,
                kind=candidate.kind,
                before_value=prior.value,
                after_value=candidate.value,
                source_url=candidate.source_url,
                scan_date=candidate.scan_date,
                change_type=change_type,
                preserves_seller_edit=preserves_edit,
            )
        )

    return {
        "diff": diff_items,
        "preserved_edits_count": preserved_count,
    }


def merge_rescan_proposals(
    existing_entries: list[SellerMemoryEntry],
    scanned_entries: list[SellerMemoryEntry],
) -> tuple[list[SellerMemoryEntry], dict[str, Any]]:
    """Merge fresh scan proposals into existing memory, protecting edits and dismissals."""
    diff_data = compute_rescan_diff(existing_entries, scanned_entries)

    protected: list[SellerMemoryEntry] = []
    protected_ids: set[str] = set()
    protected_keys: set[tuple[str, str, str, str]] = set()
    protected_plain_keys: set[str] = set()
    protected_urls: set[tuple[str, str]] = set()
    kept_proposed: list[SellerMemoryEntry] = []

    for entry in existing_entries:
        is_protected = (
            entry.status == "dismissed"
            or entry.seller_edited
            or entry.source == "user_input"
            or entry.status == "accepted"
        )
        if is_protected:
            protected.append(entry)
            protected_ids.add(entry.id)
            protected_keys.add(_entry_scope_key(entry))
            if entry.seller_edited or entry.source == "user_input" or entry.status == "dismissed":
                protected_plain_keys.add(entry.key)
            if entry.url:
                protected_urls.add((entry.key.split(".", 1)[0], entry.url.strip().lower()))
        elif entry.source != "shop_scan":
            kept_proposed.append(entry)

    merged: list[SellerMemoryEntry] = [*protected, *kept_proposed]
    seen_ids = {e.id for e in merged}
    for cand in scanned_entries:
        cand_prefix = cand.key.split(".", 1)[0]
        if cand.id in protected_ids or _entry_scope_key(cand) in protected_keys:
            continue
        if cand.key in protected_plain_keys:
            continue
        if cand.url and (cand_prefix, cand.url.strip().lower()) in protected_urls:
            continue
        if cand.id in seen_ids:
            continue
        seen_ids.add(cand.id)
        merged.append(cand)

    return merged, diff_data


def parse_context_to_proposals(
    text: str,
    *,
    source_type: str = "typed",
    fixture_id: str | None = None,
    existing_entries: list[SellerMemoryEntry] | None = None,
    preferences: SellerPreferences | None = None,
    product_key: str | None = None,
    destination: str | None = None,
) -> dict[str, Any]:
    """Convert typed seller context or approved/fixture voice transcript into reviewable items."""
    transcript_text = text.strip()
    fixture_meta: dict[str, str] | None = None
    actual_source = "user_input"

    if source_type == "voice_demo_fixture":
        chosen_id = fixture_id or "watercolor_studio"
        fixture = DEMO_VOICE_FIXTURES.get(chosen_id, DEMO_VOICE_FIXTURES["watercolor_studio"])
        transcript_text = transcript_text or fixture["transcript"]
        fixture_meta = {"id": fixture["id"], "label": fixture["label"]}
        actual_source = "voice_demo_fixture"
    elif source_type == "voice_approved_transcript":
        actual_source = "voice_transcript"

    when = _today_iso()
    lower = transcript_text.lower()
    proposals: list[SellerMemoryEntry] = []
    conflicts: list[dict[str, str]] = []
    pref = preferences or SellerPreferences()

    # 1. URLs -> observation
    urls = re.findall(r"https?://[^\s,;]+", transcript_text)
    if urls:
        proposals.append(
            SellerMemoryEntry(
                id="obs-mentioned-url",
                key="shop_url",
                label="Shop URL",
                value=urls[0][:300],
                kind="observation",
                scope="shop_default",
                source=actual_source,  # type: ignore[arg-type]
                source_url=urls[0][:300],
                scan_date=when,
                confidence="confirmed",
                status="proposed",
            )
        )

    # 2. Explicit price facts (tied to product/destination scope & preserving currency)
    unique_prices = _extract_explicit_currency_prices(transcript_text)
    if unique_prices:
        proposals.append(
            SellerMemoryEntry(
                id="obs-stated-prices",
                key="price_range",
                label="Stated product prices",
                value=f"Stated price point(s): {', '.join(unique_prices[:4])}",
                kind="observation",
                scope="product",
                product_key=product_key,
                destination=destination,
                source=actual_source,  # type: ignore[arg-type]
                scan_date=when,
                confidence="confirmed",
                uncertainty="Tied to this product/destination only.",
                status="proposed",
            )
        )
        # Check price conflict ONLY within matching product/destination scope
        if existing_entries:
            norm_req_prod = _norm_scope_token(product_key)
            norm_req_dest = _norm_scope_token(destination)
            for existing in existing_entries:
                if existing.status != "accepted" or existing.key != "price_range":
                    continue
                norm_ex_prod = _norm_scope_token(existing.product_key)
                norm_ex_dest = _norm_scope_token(existing.destination)
                if norm_req_prod and norm_ex_prod and norm_req_prod != norm_ex_prod:
                    continue
                if norm_req_dest and norm_ex_dest and norm_req_dest != norm_ex_dest:
                    continue
                if unique_prices[0] not in existing.value:
                    conflicts.append(
                        {
                            "entry_id": existing.id,
                            "key": "price_range",
                            "message": (
                                f"New price note ({', '.join(unique_prices[:2])}) differs from "
                                f"saved price entry ('{existing.value}'). Review which to keep."
                            ),
                        }
                    )

    # 3. Time constraint -> preference
    min_match = re.search(r"(?:only\s+have\s+|about\s+|under\s+)?(\d{1,3})\s*min", lower)
    if min_match:
        mins = max(5, min(240, int(min_match.group(1))))
        proposals.append(
            SellerMemoryEntry(
                id="pref-minutes-per-week",
                key="minutes_per_week",
                label="Weekly time budget",
                value=f"{mins} minutes / week (prefer quick moves)",
                kind="preference",
                scope="shop_default",
                source=actual_source,  # type: ignore[arg-type]
                scan_date=when,
                confidence="confirmed",
                status="proposed",
            )
        )

    # 4. Excluded channels vs allowed channels
    excluded_channels: list[str] = []
    allowed_channels: list[str] = []
    for ch in _KNOWN_CHANNELS:
        if re.search(
            rf"(?:don'?t sell on|not on|no|skip|avoid|closed)\s+(?:my\s+)?{re.escape(ch)}\b",
            lower,
        ):
            excluded_channels.append(ch)
        elif re.search(rf"\b{re.escape(ch)}\b", lower):
            allowed_channels.append(ch)

    if excluded_channels:
        proposals.append(
            SellerMemoryEntry(
                id="pref-excluded-channels",
                key="excluded_channels",
                label="Unavailable channels",
                value=f"Exclude {', '.join(_channel_name(c) for c in excluded_channels)}",
                kind="preference",
                scope="shop_default",
                source=actual_source,  # type: ignore[arg-type]
                scan_date=when,
                confidence="confirmed",
                status="proposed",
            )
        )
    if allowed_channels:
        proposals.append(
            SellerMemoryEntry(
                id="pref-allowed-channels",
                key="channels",
                label="Active channels",
                value=", ".join(_channel_name(c) for c in allowed_channels),
                kind="preference",
                scope="shop_default",
                source=actual_source,  # type: ignore[arg-type]
                scan_date=when,
                confidence="confirmed",
                status="proposed",
            )
        )
        # Detect channel conflict with currently saved preferences or excluded list
        existing_excluded = {
            e.value.lower()
            for e in (existing_entries or [])
            if e.status == "accepted" and e.key == "excluded_channels"
        }
        for ch in allowed_channels:
            if any(ch in val for val in existing_excluded):
                conflicts.append(
                    {
                        "key": "channels",
                        "message": (
                            f"You mentioned {_channel_name(ch)}, which is currently marked as "
                            "excluded. Choose which preference should win."
                        ),
                    }
                )
        if pref.access.channels:
            missing_ch = [ch for ch in allowed_channels if ch not in pref.access.channels]
            if missing_ch and "etsy" in pref.access.channels and "etsy" in excluded_channels:
                conflicts.append(
                    {
                        "key": "excluded_channels",
                        "message": "Etsy is in your saved channels, while this note excludes it.",
                    }
                )

    # 5. Goal / campaign focus
    if _COMMISSION_RE.search(lower):
        no_quote = "without quoting" in lower or "no commission price" in lower
        goal_val = (
            "Invite commissions without quoting an upfront price"
            if no_quote
            else "Get more custom commissions"
        )
        proposals.append(
            SellerMemoryEntry(
                id="goal-commissions",
                key="goal",
                label="Current campaign goal",
                value=goal_val,
                kind="goal",
                scope="campaign",
                source=actual_source,  # type: ignore[arg-type]
                scan_date=when,
                confidence="confirmed",
                status="proposed",
            )
        )
    elif "gift" in lower:
        proposals.append(
            SellerMemoryEntry(
                id="goal-gifts",
                key="goal",
                label="Current goal",
                value="Reach gift buyers",
                kind="goal",
                scope="campaign",
                source=actual_source,  # type: ignore[arg-type]
                scan_date=when,
                confidence="confirmed",
                status="proposed",
            )
        )

    # 6. Voice / caption constraints & avoidances
    if any(
        p in lower for p in ("short caption", "captions short", "under three sentences", "brief")
    ):
        proposals.append(
            SellerMemoryEntry(
                id="pref-short-captions",
                key="caption_length",
                label="Caption length preference",
                value="Keep captions short and focused",
                kind="preference",
                scope="shop_default",
                source=actual_source,  # type: ignore[arg-type]
                scan_date=when,
                confidence="confirmed",
                status="proposed",
            )
        )

    avoid_items: list[str] = []
    if re.search(r"(?:no|zero|without|avoid)\s+discount", lower):
        avoid_items.append("discount codes")
    if re.search(r"original\s+artwork|use\s+my\s+original", lower):
        proposals.append(
            SellerMemoryEntry(
                id="pref-original-photo",
                key="visual_rule",
                label="Photo rule",
                value="Keep original artwork photo (avoid heavy AI alteration)",
                kind="preference",
                scope="shop_default",
                source=actual_source,  # type: ignore[arg-type]
                scan_date=when,
                confidence="confirmed",
                status="proposed",
            )
        )
    if avoid_items:
        proposals.append(
            SellerMemoryEntry(
                id="pref-avoid-phrases",
                key="subjects_to_avoid",
                label="Phrases & tactics to avoid",
                value=", ".join(avoid_items),
                kind="preference",
                scope="shop_default",
                source=actual_source,  # type: ignore[arg-type]
                scan_date=when,
                confidence="confirmed",
                status="proposed",
            )
        )

    # 7. Free-text fallback context note if nothing structured matched or extra detail present
    if transcript_text and not proposals:
        proposals.append(
            SellerMemoryEntry(
                id=f"ctx-{_slugify(transcript_text, 24)}",
                key="context_note",
                label="Seller note",
                value=transcript_text[:280],
                kind="preference",
                scope="draft",
                source=actual_source,  # type: ignore[arg-type]
                scan_date=when,
                confidence="confirmed",
                uncertainty="Review whether this applies only to this draft or as a shop default.",
                status="proposed",
            )
        )

    return {
        "transcript": transcript_text,
        "source_type": actual_source,
        "fixture": fixture_meta,
        "proposed_entries": proposals,
        "conflicts": conflicts,
        "unclear": (
            "Add a channel or price point if you want recommendations filtered more tightly."
            if not proposals
            else ""
        ),
    }


def merge_entries_into_preferences(
    pref: SellerPreferences,
    accepted_entries: list[SellerMemoryEntry],
    voice: VoiceProfile | None = None,
) -> tuple[SellerPreferences, VoiceProfile]:
    """Synchronize accepted structured memory entries onto SellerPreferences & VoiceProfile."""
    next_pref = pref.model_copy(deep=True)
    next_voice = (voice or VoiceProfile()).model_copy(deep=True)

    entry_map: dict[str, SellerMemoryEntry] = {
        e.id: e for e in next_pref.memory_entries if e.status != "dismissed"
    }
    for entry in accepted_entries:
        if entry.status == "dismissed":
            entry_map.pop(entry.id, None)
            continue
        clean = entry.model_copy(update={"status": "accepted", "updated_at": _today_iso()})
        entry_map[clean.id] = clean

        if clean.key == "minutes_per_week":
            nums = re.findall(r"\d+", clean.value)
            if nums:
                next_pref.access.minutes_per_week = max(5, min(240, int(nums[0])))
        elif clean.key == "channels":
            parsed_ch = [ch.strip().lower() for ch in clean.value.split(",") if ch.strip()]
            if parsed_ch:
                next_pref.access.channels = parsed_ch
        elif clean.key == "excluded_channels":
            excl = {ch for ch in _KNOWN_CHANNELS if ch in clean.value.lower()}
            if excl and next_pref.access.channels:
                next_pref.access.channels = [
                    ch for ch in next_pref.access.channels if ch.lower() not in excl
                ]
        elif clean.key == "goal":
            next_pref.goal = clean.value[:200]
        elif clean.key == "audience" or clean.key == "audience_hypothesis":
            next_pref.audience = clean.value[:180]
        elif clean.key == "caption_length" and "short" in clean.value.lower():
            next_voice.caption_length = "short"
            if "shorter" not in next_voice.adjustments:
                next_voice.adjustments.append("shorter")
        elif clean.key == "subjects_to_avoid":
            terms = [t.strip() for t in clean.value.split(",") if t.strip()]
            for t in terms:
                if t not in next_pref.taste.subjects_to_avoid:
                    next_pref.taste.subjects_to_avoid.append(t)
                if t not in next_voice.words_to_avoid:
                    next_voice.words_to_avoid.append(t)
        elif clean.key == "context_note":
            next_pref.context_note = clean.value[:600]

    next_pref.memory_entries = list(entry_map.values())
    return next_pref, next_voice


def forget_memory_entry(
    pref: SellerPreferences,
    voice: VoiceProfile,
    entry_id: str,
) -> tuple[SellerPreferences, VoiceProfile, bool]:
    """Delete one saved entry by id and clean up any directly derived constraint."""
    next_pref = pref.model_copy(deep=True)
    next_voice = voice.model_copy(deep=True)
    target: SellerMemoryEntry | None = None
    remaining: list[SellerMemoryEntry] = []
    for entry in next_pref.memory_entries:
        if entry.id == entry_id:
            target = entry
        else:
            remaining.append(entry)

    if target is None:
        return next_pref, next_voice, False

    next_pref.memory_entries = remaining
    if target.key == "minutes_per_week":
        next_pref.access.minutes_per_week = None
    elif target.key == "goal":
        next_pref.goal = None
    elif target.key in {"audience", "audience_hypothesis"}:
        next_pref.audience = None
    elif target.key == "context_note":
        next_pref.context_note = None
    elif target.key == "caption_length":
        next_voice.caption_length = None
        next_voice.adjustments = [a for a in next_voice.adjustments if a != "shorter"]
    elif target.key == "subjects_to_avoid":
        removed_terms = {t.strip().lower() for t in target.value.split(",") if t.strip()}
        next_pref.taste.subjects_to_avoid = [
            t for t in next_pref.taste.subjects_to_avoid if t.lower() not in removed_terms
        ]
        next_voice.words_to_avoid = [
            t for t in next_voice.words_to_avoid if t.lower() not in removed_terms
        ]
    elif target.key == "channels":
        next_pref.access.channels = []
    return next_pref, next_voice, True


def suggest_memory_updates(
    *,
    preferences: SellerPreferences,
    voice_profile: VoiceProfile,
    dismiss_signals: list[DismissSignal],
) -> list[SuggestedMemoryUpdate]:
    """Derive reviewable update suggestions from repeated feedback or dismiss reasons."""
    existing = {s.id: s for s in preferences.suggested_updates}
    now = _today_iso()
    candidates: list[SuggestedMemoryUpdate] = []

    time_count = sum(1 for s in dismiss_signals if s.reason == "too_much_time")
    if time_count >= 2 and preferences.access.minutes_per_week != 15:
        candidates.append(
            SuggestedMemoryUpdate(
                id="suggest-prefer-15min",
                key="minutes_per_week",
                label="Prefer moves under 15 minutes",
                proposed_value="15 minutes / week",
                kind="preference",
                reason_signal=f"Based on {time_count} dismissals marked 'Too much time'.",
                patch={"minutes_per_week": 15},
                dismiss_count=time_count,
                created_at=now,
            )
        )

    adv_count = sum(1 for s in dismiss_signals if s.reason == "too_advanced")
    if adv_count >= 2 and preferences.experience != "new":
        candidates.append(
            SuggestedMemoryUpdate(
                id="suggest-keep-simple",
                key="experience",
                label="Keep steps beginner-friendly",
                proposed_value="Simple organic moves first (no ad-manager math)",
                kind="preference",
                reason_signal=f"Based on {adv_count} dismissals marked 'Too advanced'.",
                patch={"experience": "new"},
                dismiss_count=adv_count,
                created_at=now,
            )
        )

    for ch in _KNOWN_CHANNELS:
        ch_count = sum(
            1
            for s in dismiss_signals
            if s.reason in {"no_access", "wrong_channel"}
            and ((s.channel or "").lower() == ch or ch in f"{s.title} {s.id}".lower())
        )
        if ch_count >= 1 and (not preferences.access.channels or ch in preferences.access.channels):
            candidates.append(
                SuggestedMemoryUpdate(
                    id=f"suggest-exclude-{ch}",
                    key="excluded_channels",
                    label=f"Stop suggesting {_channel_name(ch)} moves",
                    proposed_value=f"Exclude {_channel_name(ch)} from recommendations",
                    kind="preference",
                    reason_signal=(
                        f"Based on your '{_channel_name(ch)}' unavailable/wrong-channel feedback."
                    ),
                    patch={"exclude_channel": ch},
                    dismiss_count=ch_count,
                    created_at=now,
                )
            )

    if "shorter" in voice_profile.adjustments and voice_profile.caption_length != "short":
        candidates.append(
            SuggestedMemoryUpdate(
                id="suggest-short-captions",
                key="caption_length",
                label="Save 'short captions' as your default voice",
                proposed_value="Keep captions brief (2–3 sentences)",
                kind="preference",
                reason_signal="Based on repeated 'Shorter' voice adjustments.",
                patch={"caption_length": "short"},
                dismiss_count=voice_profile.adjustments.count("shorter"),
                created_at=now,
            )
        )

    # Preserve pending/approved/dismissed statuses cleanly unless count grew after dismissal.
    result: list[SuggestedMemoryUpdate] = []
    seen_ids: set[str] = set()
    for cand in candidates:
        prior = existing.get(cand.id)
        if (
            prior
            and prior.status in {"approved", "dismissed"}
            and prior.dismiss_count >= cand.dismiss_count
        ):
            result.append(prior)
        else:
            result.append(cand)
        seen_ids.add(cand.id)

    for old_id, old_item in existing.items():
        if old_id not in seen_ids:
            result.append(old_item)

    return result


def respond_to_suggestion(
    *,
    preferences: SellerPreferences,
    voice_profile: VoiceProfile,
    suggestion_id: str,
    decision: str,
) -> tuple[SellerPreferences, VoiceProfile, SuggestedMemoryUpdate | None]:
    """Approve or dismiss a suggested memory update explicitly."""
    next_pref = preferences.model_copy(deep=True)
    next_voice = voice_profile.model_copy(deep=True)
    target: SuggestedMemoryUpdate | None = None

    for item in next_pref.suggested_updates:
        if item.id != suggestion_id:
            continue
        target = item
        if decision == "dismiss":
            item.status = "dismissed"
            break
        if decision == "approve":
            item.status = "approved"
            patch = item.patch or {}
            new_entry: SellerMemoryEntry | None = None
            if "minutes_per_week" in patch:
                mins = int(patch["minutes_per_week"])
                next_pref.access.minutes_per_week = mins
                new_entry = SellerMemoryEntry(
                    id="pref-minutes-per-week",
                    key="minutes_per_week",
                    label="Weekly time budget",
                    value=f"{mins} minutes / week (approved from feedback)",
                    kind="preference",
                    scope="shop_default",
                    source="feedback_suggestion",
                    confidence="confirmed",
                    scan_date=_today_iso(),
                )
            elif "experience" in patch:
                next_pref.experience = patch["experience"]
                new_entry = SellerMemoryEntry(
                    id="pref-experience",
                    key="experience",
                    label="Marketing comfort level",
                    value=item.proposed_value,
                    kind="preference",
                    scope="shop_default",
                    source="feedback_suggestion",
                    confidence="confirmed",
                    scan_date=_today_iso(),
                )
            elif "exclude_channel" in patch:
                ch = str(patch["exclude_channel"]).lower()
                if next_pref.access.channels:
                    next_pref.access.channels = [
                        c for c in next_pref.access.channels if c.lower() != ch
                    ]
                new_entry = SellerMemoryEntry(
                    id=f"pref-exclude-{ch}",
                    key="excluded_channels",
                    label=f"Excluded channel: {_channel_name(ch)}",
                    value=f"Exclude {_channel_name(ch)}",
                    kind="preference",
                    scope="shop_default",
                    source="feedback_suggestion",
                    confidence="confirmed",
                    scan_date=_today_iso(),
                )
            elif "caption_length" in patch:
                next_voice.caption_length = "short"
                new_entry = SellerMemoryEntry(
                    id="pref-short-captions",
                    key="caption_length",
                    label="Caption length preference",
                    value="Keep captions short and focused",
                    kind="preference",
                    scope="shop_default",
                    source="feedback_suggestion",
                    confidence="confirmed",
                    scan_date=_today_iso(),
                )

            if new_entry is not None:
                next_pref, next_voice = merge_entries_into_preferences(
                    next_pref, [new_entry], next_voice
                )
            break

    return next_pref, next_voice, target


def _competitor_display(comp: CompetitorEntry) -> str:
    return comp.name.strip() or re.sub(r"^https?://(www\.)?", "", comp.url).split("/")[0]


_SCOPE_PRIORITY = {"draft": 4, "campaign": 3, "product": 2, "shop_default": 1}


def _select_scoped_entries(
    entries: list[SellerMemoryEntry],
    *,
    effective_product: str,
    effective_destination: str,
) -> list[SellerMemoryEntry]:
    """Keep only entries matching product_key, destination, and applicable scope (never bleed)."""
    norm_req_prod = _norm_scope_token(effective_product)
    norm_req_dest = _norm_scope_token(effective_destination)

    # Group by entry.key so multi-product/destination ambiguities stay isolated per fact key.
    by_key: dict[str, list[SellerMemoryEntry]] = {}
    for entry in entries:
        by_key.setdefault(entry.key, []).append(entry)

    result: list[SellerMemoryEntry] = []
    for _key, items in by_key.items():
        # Step 1: filter by product_key
        prod_candidates: list[SellerMemoryEntry] = []
        distinct_prods = {
            _norm_scope_token(e.product_key) for e in items if _norm_scope_token(e.product_key)
        }
        has_exact_prod = bool(norm_req_prod) and norm_req_prod in distinct_prods
        for e in items:
            ep = _norm_scope_token(e.product_key)
            if norm_req_prod:
                if ep and ep != norm_req_prod:
                    continue
                if has_exact_prod and not ep and e.scope in {"product", "campaign", "draft"}:
                    continue
            else:
                if ep and len(distinct_prods) > 1:
                    continue
            prod_candidates.append(e)

        # Step 2: filter survivors by destination
        distinct_dests = {
            _norm_scope_token(e.destination)
            for e in prod_candidates
            if _norm_scope_token(e.destination)
        }
        has_exact_dest = bool(norm_req_dest) and norm_req_dest in distinct_dests
        for e in prod_candidates:
            ed = _norm_scope_token(e.destination)
            if norm_req_dest:
                if ed and ed != norm_req_dest:
                    continue
                if has_exact_dest and not ed and e.scope in {"product", "campaign", "draft"}:
                    continue
            else:
                if ed and len(distinct_dests) > 1:
                    continue
            result.append(e)

    result.sort(
        key=lambda e: (
            1 if (_norm_scope_token(e.product_key) == norm_req_prod and norm_req_prod) else 0,
            1 if (_norm_scope_token(e.destination) == norm_req_dest and norm_req_dest) else 0,
            _SCOPE_PRIORITY.get(e.scope, 0),
        ),
        reverse=True,
    )
    return result


def _parse_excluded_channels_from_text(text: str) -> set[str]:
    lower = str(text or "").lower()
    return {ch for ch in _KNOWN_CHANNELS if re.search(rf"\b{re.escape(ch)}\b", lower)}


_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


def _to_base36(num: int) -> str:
    if num == 0:
        return "0"
    chars = "0123456789abcdefghijklmnopqrstuvwxyz"
    out: list[str] = []
    n = num & 0xFFFFFFFF
    while n:
        n, rem = divmod(n, 36)
        out.append(chars[rem])
    return "".join(reversed(out))


def _js_action_id(text: str) -> str:
    """Mirror `muse-shell.js` `actionId(itemTitle(item))`: UTF-16 120-unit slice + first unit."""
    cleaned = re.sub(r"\s+", " ", text.strip())
    raw = cleaned.encode("utf-16-le")
    units = [int.from_bytes(raw[i : i + 2], "little") for i in range(0, len(raw), 2)][:120]
    h = 0
    i = 0
    while i < len(units):
        unit = units[i]
        h = (h * 31 + unit) & 0xFFFFFFFF
        if 0xD800 <= unit <= 0xDBFF and i + 1 < len(units) and 0xDC00 <= units[i + 1] <= 0xDFFF:
            i += 2
        else:
            i += 1
    return f"a{_to_base36(h)}"


def _select_undismissed_video(
    raw_videos: list[dict[str, Any]] | None,
    signals: list[DismissSignal],
    *,
    move_id: str = "move-share-video",
    preserve_order: bool = False,
) -> dict[str, str] | None:
    """Return the newest saved video not dismissed by exact move title, actionId, or video ID."""
    if not raw_videos:
        return None
    for sig in signals:
        if (sig.id or "").strip().lower() == move_id and not (sig.title or "").strip():
            return None

    valid: list[dict[str, str]] = []
    for item in raw_videos:
        if not isinstance(item, dict):
            continue
        vid = str(item.get("video_id") or "").strip()
        title = str(item.get("title") or "").strip()[:140]
        if not _VIDEO_ID_RE.fullmatch(vid) or not title:
            continue
        valid.append(
            {
                "video_id": vid,
                "title": title,
                "author_name": str(item.get("author_name") or "").strip()[:80],
                "added_at": str(item.get("added_at") or "").strip(),
            }
        )
    if not valid:
        return None

    if not preserve_order:
        valid.sort(key=lambda v: v["added_at"], reverse=True)
    for video in valid:
        vid_lower = video["video_id"].lower()
        move_title = (
            "Turn your most-watched recent video into a post"
            if preserve_order
            else f"Share your video “{video['title']}” as a post"
        )
        move_title_lower = move_title.lower()
        act_id_lower = _js_action_id(move_title).lower()
        dismissed = False
        for sig in signals:
            sig_id = (sig.id or "").strip().lower()
            sig_title = (sig.title or "").strip().lower()
            if sig_id in {f"{move_id}:{vid_lower}", act_id_lower}:
                dismissed = True
                break
            if sig_title == move_title_lower:
                dismissed = True
                break
            if sig_id == move_id and (not sig_title or sig_title == move_title_lower):
                dismissed = True
                break
        if not dismissed:
            return video
    return None


def _build_editor_defaults_for_move(
    *,
    move: dict[str, Any] | None,
    business_name: str,
    effective_product: str,
    effective_destination: str,
    effective_goal: str,
    effective_context_note: str,
    effective_minutes: int,
    primary_channel: str | None,
    caption_length: str,
    tone: str,
    avoid_list: list[str],
    short_price: str,
    is_draft_override: bool,
    books: bool = False,
    own: bool = False,
    item: SellerMemoryEntry | None = None,
) -> dict[str, Any]:
    mapped_goal = "story"
    if move is not None:
        raw_goal = str(move.get("goal") or "").lower()
        if raw_goal == "gift":
            mapped_goal = "gift"
        elif raw_goal in {"visits", "visit"}:
            mapped_goal = "visit"
        else:
            mapped_goal = "story"
    elif "gift" in effective_goal.lower():
        mapped_goal = "gift"

    raw_price = move.get("price_claim") if move else None
    move_price = str(raw_price if raw_price is not None else short_price)
    default_placement = (
        "facebook_feed"
        if (move and move.get("channel") == "facebook") or primary_channel == "facebook"
        else "instagram_feed"
    )
    move_video_title = str(move.get("video_title") or "").strip() if move else ""
    move_dest_url = str(move.get("destination_url") or "").strip() if move else ""
    is_video_move = bool(move and move.get("id") in {"move-share-video", "move-most-watched-video"})
    defaults: dict[str, Any] = {
        "recommendation_id": move["id"] if move else None,
        "recommendation_title": move["title"] if move else "",
        "recommendation_action": move["action"] if move else "",
        "business_name": business_name,
        # A business name is not an item: Create asks the seller to choose one instead (Dec 26).
        "product_name": move_video_title or effective_product or ("" if own else business_name),
        "destination": "other" if is_video_move else (effective_destination or "website"),
        "channel": move["channel"] if move else primary_channel,
        "goal": mapped_goal,
        "cta": move["cta"] if move else ("See the book" if books else "Visit shop"),
        "caption_length": caption_length,
        "tone": tone,
        "words_to_avoid": avoid_list,
        "price_claim": move_price,
        "minutes_per_week": effective_minutes,
        "context_summary": effective_context_note or effective_goal,
        "why_this_fits": move["why_this_fits"] if move else "",
        "is_draft_override": is_draft_override,
        "output_provenance": move.get("output_provenance", "suggested_starting_approach")
        if move
        else "suggested_starting_approach",
        "output_label": move.get("output_label", "Suggested starting approach")
        if move
        else "Suggested starting approach",
        "organic_first": move.get("organic_first", True) if move else True,
        "organic_guidance_note": move.get(
            "organic_guidance_note",
            "Organic post first: no paid ad spend or ad account required.",
        )
        if move
        else "Organic post first: no paid ad spend or ad account required.",
        "unconfirmed_audience": move.get("unconfirmed_audience", "") if move else "",
        "audience_confirmed": False,
        "approved_facts": list(move.get("approved_facts", [])) if move else [],
        "missing_facts": list(move.get("missing_facts", [])) if move else [],
        "placement": move.get("placement", default_placement) if move else default_placement,
        "placement_note": "App export preset (not verified Meta policy)",
    }
    if item is not None and not is_video_move:
        # The item's own words and page, so the week's other posts are about it too. A seller who
        # sends buyers elsewhere (Etsy, a booking page) keeps that link.
        defaults["product_description"] = _item_description(item)
        if effective_destination in {"", "website"}:
            move_dest_url = item_page(item.url)
    if move_dest_url:
        defaults["destination_url"] = move_dest_url
        defaults["product_link"] = move_dest_url
    return defaults


def _item_description(item: SellerMemoryEntry | None) -> str:
    raw = (item.data if item else {}).get("description")
    return " ".join(raw.split())[:300] if isinstance(raw, str) else ""


# The goal picked in setup (`onboarding.goal`), in the seller's words: GOAL_LABELS in welcome.js.
# Setup saves it apart from `preferences.goal`, which holds only what a seller types themselves.
SETUP_GOAL_WORDS: dict[str, str] = {
    "sales": "more sales",
    "leads": "more client inquiries",
    "audience": "a bigger audience",
    "readers": "more readers",
    "subscribers": "more email subscribers",
    "sponsors": "sponsors and brand partners",
    "local": "more local visitors",
}


def setup_goal(onboarding: Any) -> str | None:
    """The goal key saved by setup, or None when there is none we know."""
    value = onboarding.get("goal") if isinstance(onboarding, dict) else None
    key = value.strip().lower() if isinstance(value, str) else ""
    return key if key in SETUP_GOAL_WORDS else None


_SERVICES_INQUIRY_WORDS = ("lead", "client", "inquir", "enquir", "call", "book", "consult")


def _services_moves(
    *,
    business_name: str,
    subject_label: str,
    primary_channel: str,
    channel_words: ChannelWords,
    allowed_channels: list[str],
    destination: str,
    short_price: str,
    price_comp: CompetitorEntry | None,
    insp_comp: CompetitorEntry | None,
    any_comp: CompetitorEntry | None,
) -> list[dict[str, Any]]:
    """Moves for a business that sells a service. Same categories, so scoring still applies."""
    who = business_name if _is_named(business_name) else "you"

    def comp_fields(comp: CompetitorEntry | None) -> dict[str, Any]:
        return {
            "competitor_used": _competitor_display(comp) if comp else None,
            "competitor_role": comp.role if comp else None,
            "competitor_rationale": (comp.rationale or comp.reason).strip() if comp else "",
        }

    offer_comp = price_comp or any_comp
    style_comp = insp_comp or any_comp
    style_note = (
        f" (adapted in style from {_competitor_display(style_comp)}, in your own voice)"
        if style_comp
        else ""
    )
    moves: list[dict[str, Any]] = [
        {
            "id": "move-services-offer",
            "category": "price_reference",
            "title": f"Say what a first project with {who} includes",
            "action": (
                f"Publish one {channel_words.kind}post that names {subject_label}, who it is for "
                "and how to start (a call, a message or a short form), and link to that page."
            ),
            "channel": primary_channel,
            "goal": "visits",
            "estimated_minutes": 12,
            "base_score": 58.0,
            **comp_fields(offer_comp),
            "price_claim": short_price,
            "cta": "See the service",
        },
        {
            "id": "move-services-result",
            "category": "similar_audience",
            "title": "Share a recent client result, with permission",
            "action": (
                f"{channel_words.post} about one recent project: what the client needed, "
                "what changed, and only results you can show."
            ),
            "channel": primary_channel,
            "goal": "story",
            "estimated_minutes": 15,
            "base_score": 56.0,
            **comp_fields(any_comp),
            "price_claim": "",
            "cta": "Read the project",
        },
        {
            "id": "move-services-process",
            "category": "inspiration",
            "title": f"Show how {who} {'work' if who == 'you' else 'works'} with clients",
            "action": (
                f"Post a short {channel_words.kind}note or clip about one step of how you work"
                f"{style_note}."
            ),
            "channel": primary_channel,
            "goal": "story",
            "estimated_minutes": 10,
            "base_score": 55.0,
            **comp_fields(style_comp),
            "price_claim": "",
            "cta": "See how it works",
        },
        {
            "id": "move-services-invite",
            "category": "commission",
            "title": f"Answer one question people ask {who}",
            "action": (
                "Answer a question prospects often ask"
                f"{',' + channel_words.on if channel_words.on else ''}, then invite them to "
                "message you or book a call. Do not promise results."
            ),
            "channel": primary_channel,
            "goal": "story",
            "estimated_minutes": 10,
            "base_score": 48.0,
            **comp_fields(any_comp),
            "price_claim": "",
            "cta": "Book a call",
        },
    ]
    page_channel = "website" if "website" in allowed_channels else primary_channel
    moves.append(
        {
            "id": "move-services-page",
            "category": "catalog",
            "title": f"Tighten the services page on {destination or 'your website'}",
            "action": (
                "Rewrite the first lines of your main services page so they say who you help "
                "and how to start, then check the links from your profiles (about 40 minutes)."
            ),
            "channel": page_channel,
            "goal": "visits",
            "estimated_minutes": 40,
            "base_score": 52.0,
            **comp_fields(None),
            "price_claim": "",
            "cta": "Update the services page",
        }
    )
    return moves


def rank_seller_recommendations(
    *,
    business_name: str = "Your Studio",
    business_type: BusinessType | None = None,
    creator_kind: CreatorKind | None = None,
    product_name: str | None = None,
    preferences: SellerPreferences | None = None,
    voice_profile: VoiceProfile | None = None,
    competitor_entries: list[CompetitorEntry] | None = None,
    draft_override: dict[str, Any] | None = None,
    dismiss_signals: list[DismissSignal] | None = None,
    previous_top_id: str | None = None,
    content_videos: list[dict[str, Any]] | None = None,
    setup_goal: str | None = None,
) -> dict[str, Any]:
    """Compute context-aware ranked recommendations, clear explanations, and editor defaults.

    A services business (from setup) gets moves about its offer, client results and how to get
    in touch instead of the shop moves (entry prices, gifts, commissions, listing titles).
    An independent author (creator_kind == 'books') gets book-worded moves with the exact same
    move IDs, minutes, and ranking as products so dismissals keep matching.

    `setup_goal` is the goal key picked in setup. It counts only while the seller has no goal they
    typed themselves, and only client inquiries (`leads`) names a move here, for a business that
    sells services. The other goals fit no single move, so they change nothing rather than guess.
    """
    services = business_type == "services"
    effective_creator_kind = creator_kind
    if effective_creator_kind is None and preferences is not None:
        inferred = getattr(preferences, "_inferred_creator_kind", None)
        if inferred in {"art", "books", "services", "mix"}:
            effective_creator_kind = inferred
    books = business_type is not None and not services and effective_creator_kind == "books"
    pref = (preferences or SellerPreferences()).model_copy(deep=True)
    voice = voice_profile or VoiceProfile()
    override = draft_override or {}
    signals = dismiss_signals or []
    raw_videos = content_videos
    if raw_videos is None:
        raw_sources = getattr(pref, "content_sources", None)
        if isinstance(raw_sources, dict):
            raw_yt = raw_sources.get("youtube")
            if isinstance(raw_yt, dict) and isinstance(raw_yt.get("videos"), list):
                raw_videos = [v for v in raw_yt["videos"] if isinstance(v, dict)]

    raw_sources = getattr(pref, "content_sources", None)
    channel_videos = youtube_channels.channel_videos(raw_sources)
    raw_videos = [*(raw_videos or []), *channel_videos]
    now = datetime.now(UTC)
    recent_popular = [
        video
        for video in channel_videos
        if (published := youtube_channels.timestamp(video.get("published_at"))) is not None
        and timedelta(0) <= now - published <= timedelta(days=90)
        and isinstance(video.get("view_count"), int)
    ]
    recent_popular.sort(
        key=lambda video: (video["view_count"], video["published_at"]), reverse=True
    )

    # Step 1: Resolve draft_override identity scope & ignored entries BEFORE deriving defaults.
    effective_product = str(override.get("product_name") or product_name or "").strip()
    effective_destination = str(override.get("destination") or "").strip()

    raw_ignored = (
        override.get("ignore_entry_ids")
        if override.get("ignore_entry_ids") is not None
        else override.get("ignored_entry_ids")
    )
    ignored_entry_ids = {str(x).strip() for x in (raw_ignored or []) if str(x).strip()}

    accepted_entries = [e for e in pref.memory_entries if e.status == "accepted"]
    ignored_entries = [e for e in accepted_entries if e.id in ignored_entry_ids]
    ignored_keys = {e.key for e in ignored_entries}
    unignored_entries = [e for e in accepted_entries if e.id not in ignored_entry_ids]

    # Step 2: Filter surviving accepted entries by product_key, destination, and scope.
    active_entries = _select_scoped_entries(
        unignored_entries,
        effective_product=effective_product,
        effective_destination=effective_destination,
    )

    def _first_entry(key: str) -> SellerMemoryEntry | None:
        return next((e for e in active_entries if e.key == key), None)

    # Step 3: Derive effective constraints after applying ignore_entry_ids & scope filters.
    if override.get("minutes_per_week") is not None:
        effective_minutes = int(override["minutes_per_week"])
    else:
        min_entry = _first_entry("minutes_per_week")
        if min_entry is not None:
            nums = re.findall(r"\d+", min_entry.value)
            effective_minutes = max(5, min(240, int(nums[0]))) if nums else 30
        elif "minutes_per_week" in ignored_keys:
            effective_minutes = 30
        else:
            effective_minutes = pref.access.minutes_per_week or 30

    goal_override = str(override.get("goal") or "").strip()
    if goal_override:
        effective_goal = goal_override
    else:
        goal_entry = _first_entry("goal")
        if goal_entry is not None:
            effective_goal = goal_entry.value.strip()
        elif "goal" in ignored_keys:
            effective_goal = ""
        else:
            effective_goal = str(pref.goal or "").strip()

    note_override = str(override.get("context_note") or "").strip()
    if note_override:
        effective_context_note = note_override
    else:
        note_entry = _first_entry("context_note")
        if note_entry is not None:
            effective_context_note = note_entry.value.strip()
        elif "context_note" in ignored_keys:
            effective_context_note = ""
        else:
            effective_context_note = str(pref.context_note or "").strip()

    if "channels" in override and isinstance(override["channels"], list):
        effective_channels = [
            str(c).strip().lower() for c in override["channels"] if str(c).strip()
        ]
        channels_explicit = True
    else:
        channels_explicit = False
        ch_entry = _first_entry("channels")
        if ch_entry is not None:
            effective_channels = [
                ch.strip().lower() for ch in ch_entry.value.split(",") if ch.strip()
            ]
        elif "channels" in ignored_keys:
            effective_channels = []
        else:
            effective_channels = (
                _own_channels(pref.access.channels, active_entries)
                if business_type is not None
                else [c.lower() for c in pref.access.channels]
            )

    # Accepted structured profile facts (own workspace only; never sample, proposed, or dismissed).
    accepted_profile_item: SellerMemoryEntry | None = None
    accepted_story_entry: SellerMemoryEntry | None = None
    item_candidates: list[SellerMemoryEntry] = []
    if business_type is not None:
        item_candidates = [
            e for e in unignored_entries if e.key.startswith(("offer.item.", "books.", "services."))
        ]
        if item_candidates:
            item_candidates.sort(
                key=lambda e: (
                    1 if e.image else 0,
                    1 if e.price else 0,
                    1 if (e.title or e.value) else 0,
                    1 if e.url else 0,
                ),
                reverse=True,
            )
            accepted_profile_item = item_candidates[0]
            if not effective_product:
                effective_product = str(
                    accepted_profile_item.title or accepted_profile_item.value or ""
                ).strip()[:180]
        if not effective_product:
            # No page to read an item from (Etsy refuses us): the item is what they typed.
            effective_product = _typed_offer(unignored_entries)
        accepted_story_entry = next(
            (e for e in unignored_entries if e.key == "story.about" and e.value.strip()),
            None,
        )

    # Collect price fact strictly from active scoped entries or override (preserve currency!)
    price_entry = _first_entry("price_range")
    if price_entry and not effective_destination and _norm_scope_token(price_entry.destination):
        effective_destination = str(price_entry.destination).strip()
    # The item's own price beats the shop's range: a suggestion never pairs a $48 print with the
    # $24 that "Listed prices start at $24" names (Dec 26).
    chosen_item = next(
        (
            e
            for e in item_candidates
            if str(e.title or e.value or "").strip()[:180].lower() == effective_product.lower()
        ),
        None,
    )
    item_price = str(chosen_item.price or "").strip() if chosen_item else ""
    price_names_item = bool(
        price_entry
        and effective_product
        and _norm_scope_token(price_entry.product_key) == _norm_scope_token(effective_product)
    )
    price_claim = str(
        override.get("price_claim")
        or (price_entry.value if price_entry and (price_names_item or not item_price) else "")
        or item_price
    ).strip()
    short_price = _extract_short_price(price_claim)
    # Only the shop's prices are known: they say where prices start, never what one item costs.
    shop_price_only = bool(short_price) and not (
        item_price or price_names_item or override.get("price_claim")
    )
    price_from_range = shop_price_only and chosen_item is not None
    if price_from_range:
        in_range = _extract_price_tokens([price_claim])
        same = [token for token in in_range if token[0] == in_range[0][0]]
        short_price = min(same, key=lambda token: token[1])[2] if same else short_price
    claim = "" if price_from_range else short_price
    # A price is "the lowest" only when we know a higher one and none lower, or the seller's price
    # fact says prices start there: a $48 print led as the entry offer beside a $24 one (Dec 26).
    known = [
        (currency, amount)
        for text in [price_claim, *(item.price or "" for item in item_candidates)]
        for currency, amount, _display in _extract_price_tokens([text])
    ]
    is_lowest_price = False
    for currency, lead, _display in _extract_price_tokens([short_price])[:1]:
        amounts = [amount for other, amount in known if other == currency]
        starts_here = re.search(r"\b(?:start|from\b)", price_claim, re.IGNORECASE)
        is_lowest_price = min(amounts, default=0) >= lead and bool(
            starts_here or max(amounts) > lead
        )

    # Gather excluded channels from active unignored entries, override, and dismiss signals.
    excluded_channels: set[str] = set()
    for ch in override.get("excluded_channels") or []:
        if str(ch).strip():
            excluded_channels.add(str(ch).strip().lower())
    for e in active_entries:
        if e.key == "excluded_channels":
            excluded_channels |= _parse_excluded_channels_from_text(e.value)
    for sig in signals:
        if sig.reason in {"no_access", "wrong_channel"}:
            detected_ch = (sig.channel or "").lower() or next(
                (ch for ch in _KNOWN_CHANNELS if ch in f"{sig.title} {sig.id}".lower()), ""
            )
            if detected_ch:
                excluded_channels.add(detected_ch)

    if channels_explicit or effective_channels:
        allowed_channels = [ch for ch in effective_channels if ch not in excluded_channels]
    else:
        allowed_channels = [
            ch for ch in ("instagram", "facebook", "website") if ch not in excluded_channels
        ]

    all_channels_excluded = len(allowed_channels) == 0
    primary_channel: str | None = allowed_channels[0] if allowed_channels else None
    channel_words = _channel_words(primary_channel or "")
    their_channels = set(effective_channels)
    if business_type is not None:
        # The post goes to a channel Create has, and the advice names it only when it is theirs.
        posting = [_POST_CHANNELS[ch] for ch in allowed_channels if ch in _POST_CHANNELS]
        primary_channel = posting[0] if posting else primary_channel
        if effective_channels:
            their_channels.update(posting)
        channel_words = _own_channel_words(posting[0] if posting and effective_channels else "")
    active_comps = [c for c in (competitor_entries or pref.competitor_entries) if c.selected]

    comp_by_role: dict[CompetitorRole, CompetitorEntry] = {}
    for comp in active_comps:
        comp_by_role.setdefault(comp.role, comp)

    price_comp = comp_by_role.get("price_reference")
    audience_comp = comp_by_role.get("similar_audience")
    insp_comp = comp_by_role.get("inspiration")
    any_comp = active_comps[0] if active_comps else None

    non_artist_shop = business_type in {"products", "both"}
    both = business_type == "both"
    # The sample artist (no business type) keeps its original wording.
    own = business_type is not None
    named = not own or _is_named(business_name)
    whose = _possessive(business_name) if named else "your"
    for_whom = f" for {business_name}" if named else ""
    subject_label = effective_product or (
        f"{whose} main service"
        if services
        else (
            (f"a book by {business_name}" if named else "your book")
            if books
            else (
                f"{whose} best seller"
                if non_artist_shop
                else (f"{business_name} featured work" if named else "your featured work")
            )
        )
    )

    # Build role-differentiated candidate moves only when at least one allowed channel remains.
    candidates: list[dict[str, Any]] = []
    if primary_channel is not None and services:
        candidates = _services_moves(
            business_name=business_name,
            subject_label=subject_label,
            primary_channel=primary_channel,
            channel_words=channel_words,
            allowed_channels=allowed_channels,
            destination=effective_destination,
            short_price=claim,
            price_comp=price_comp,
            insp_comp=insp_comp,
            any_comp=any_comp,
        )
    elif primary_channel is not None and books:
        # Move A (same ID, minutes, base_score, category as products): author-chosen excerpt
        comp_a = price_comp or any_comp
        comp_a_name = _competitor_display(comp_a) if comp_a else "watched authors"
        comp_a_why = (comp_a.rationale or comp_a.reason).strip() if comp_a else ""
        candidates.append(
            {
                "id": "move-price-positioning",
                "category": "price_reference",
                "title": f"Share a short excerpt you choose from {subject_label}",
                "action": (
                    f"Paste a few lines you choose from {subject_label}{channel_words.on}"
                    + (f" ({claim})" if claim else "")
                    + " and link straight to your book page or bookstore link."
                ),
                "channel": primary_channel,
                "goal": "visits",
                "estimated_minutes": 12,
                "base_score": 58.0,
                "competitor_used": comp_a_name if comp_a else None,
                "competitor_role": comp_a.role if comp_a else None,
                "competitor_rationale": comp_a_why,
                "price_claim": claim,
                "cta": f"See the book ({claim})" if claim else "See the book",
            }
        )

        # Move B (same ID, minutes, base_score, category as products): honest reader review
        comp_b = audience_comp or any_comp
        comp_b_name = _competitor_display(comp_b) if comp_b else "similar authors"
        comp_b_why = (comp_b.rationale or comp_b.reason).strip() if comp_b else ""
        candidates.append(
            {
                "id": "move-similar-audience",
                "category": "similar_audience",
                "title": f"Ask readers who finished {subject_label} for an honest review",
                "action": (
                    f"{channel_words.post} inviting readers who finished {subject_label} "
                    "to leave an honest review in their own words on their bookstore or "
                    "reading site."
                ),
                "channel": primary_channel,
                "goal": "gift",
                "estimated_minutes": 15,
                "base_score": 56.0,
                "competitor_used": comp_b_name if comp_b else None,
                "competitor_role": comp_b.role if comp_b else None,
                "competitor_rationale": comp_b_why,
                "price_claim": claim,
                "cta": "Leave an honest review",
            }
        )

        # Move C (same ID, minutes, base_score, category as products): The story behind the book
        comp_c = insp_comp or any_comp
        comp_c_name = _competitor_display(comp_c) if comp_c else ""
        comp_c_why = (comp_c.rationale or comp_c.reason).strip() if comp_c else ""
        style = f"adapted in style from {comp_c_name}, " if comp_c else ""
        candidates.append(
            {
                "id": "move-inspiration-story",
                "category": "inspiration",
                "title": f"The story behind {subject_label}",
                "action": (
                    f"Share a cover or desk photo for {subject_label}{channel_words.on} with "
                    f"2–3 sentences about what sparked the book ({style}in your own voice)."
                ),
                "channel": primary_channel,
                "goal": "story",
                "estimated_minutes": 10,
                "base_score": 55.0,
                "competitor_used": comp_c_name if comp_c else None,
                "competitor_role": comp_c.role if comp_c else None,
                "competitor_rationale": comp_c_why,
                "price_claim": "",
                "cta": "Read the story",
            }
        )

        # Move D (same ID, minutes, base_score, category as products): Reader conversation / signing
        candidates.append(
            {
                "id": "move-commission-invite",
                "category": "commission",
                "title": f"Ask readers a question about {subject_label}",
                "action": (
                    f"Post a question tied to {subject_label}{channel_words.on} and invite "
                    "reader replies, book club notes, or signing inquiries."
                ),
                "channel": primary_channel,
                "goal": "story",
                "estimated_minutes": 10,
                "base_score": 48.0,
                "competitor_used": _competitor_display(any_comp) if any_comp else None,
                "competitor_role": any_comp.role if any_comp else None,
                "competitor_rationale": (
                    (any_comp.rationale or any_comp.reason).strip() if any_comp else ""
                ),
                "price_claim": "",
                "cta": "Join the conversation",
            }
        )

        # Move E (same ID, minutes, base_score, category as products): Refresh book pages
        if "website" in allowed_channels or primary_channel:
            refresh_channel = "website" if "website" in allowed_channels else primary_channel
            candidates.append(
                {
                    "id": "move-catalog-refresh",
                    "category": "catalog",
                    "title": (
                        "Refresh book descriptions and links on "
                        f"{effective_destination or 'your website'}"
                    ),
                    "action": (
                        "Update your book page descriptions and verify bookstore links across "
                        "your website and social profiles (requires ~40 minutes)."
                    ),
                    "channel": refresh_channel,
                    "goal": "visits",
                    "estimated_minutes": 40,
                    "base_score": 52.0,
                    "competitor_used": None,
                    "competitor_role": None,
                    "competitor_rationale": "",
                    "price_claim": "",
                    "cta": "Update book pages",
                }
            )
    elif primary_channel is not None:
        # Move A: Price positioning / Entry offer (rises when competitor role == "price_reference")
        comp_a = price_comp or any_comp
        comp_a_name = _competitor_display(comp_a) if comp_a else "watched shops"
        comp_a_why = (comp_a.rationale or comp_a.reason).strip() if comp_a else ""
        lead_words = short_price or "a clear starting price"
        if own:
            if shop_price_only and not is_lowest_price:
                lead_words = "a clear price"
            # Name another shop only when the seller watches one.
            against = f" against {comp_a_name}" if comp_a else ""
            if short_price and is_lowest_price:
                price_lead_headline = f"Lead with your lowest price ({short_price}){against}"
            elif short_price and effective_product:
                price_lead_headline = f"Lead with {subject_label} at {short_price}{against}"
            elif short_price:
                price_lead_headline = f"Lead with a clear price ({short_price}){against}"
            else:
                price_lead_headline = f"Show a clear starting price{against}"
        else:
            price_lead_headline = (
                f"Lead with your {short_price} entry work against {comp_a_name}"
                if short_price
                else f"Clarify your entry price tier against {comp_a_name}"
            )
        candidates.append(
            {
                "id": "move-price-positioning",
                "category": "price_reference",
                "title": price_lead_headline,
                "action": (
                    (
                        f"Publish one {channel_words.kind}post that shows {subject_label}, says "
                        f"your prices start at {short_price} and links straight to your "
                        f"{'product or booking page' if both else 'listing'}."
                    )
                    if own and shop_price_only and is_lowest_price
                    else (
                        f"Publish one {channel_words.kind}post pairing {subject_label} with "
                        f"{lead_words} and link straight to your "
                        f"{'product or booking page' if both else 'listing'}."
                    )
                ),
                "channel": primary_channel,
                "goal": "visits",
                "estimated_minutes": 12,
                "base_score": 58.0,
                "competitor_used": comp_a_name if comp_a else None,
                "competitor_role": comp_a.role if comp_a else None,
                "competitor_rationale": comp_a_why,
                "price_claim": claim,
                "cta": (f"Shop {claim}" if claim else ("See options" if both else "See listing")),
            }
        )

        # Move B: Audience & Gift Angle (rises on similar_audience or gift goal)
        comp_b = audience_comp or any_comp
        comp_b_name = _competitor_display(comp_b) if comp_b else "similar sellers"
        comp_b_why = (comp_b.rationale or comp_b.reason).strip() if comp_b else ""
        candidates.append(
            {
                "id": "move-similar-audience",
                "category": "similar_audience",
                "title": (
                    f"Reach {whose} audience with a gift or class angle"
                    if both
                    else (
                        f"Reach {whose} buyer audience with a ready-to-gift angle"
                        if named
                        else "Reach your buyers with a ready-to-gift angle"
                    )
                ),
                "action": (
                    (
                        f"Share {subject_label}{channel_words.on} showing how people buy, gift, "
                        "or book it."
                    )
                    if both
                    else (
                        f"Share {subject_label}{channel_words.on} showing how buyers place or "
                        "gift it in a real home setting."
                    )
                ),
                "channel": primary_channel,
                "goal": "gift",
                "estimated_minutes": 15,
                "base_score": 56.0,
                "competitor_used": comp_b_name if comp_b else None,
                "competitor_role": comp_b.role if comp_b else None,
                "competitor_rationale": comp_b_why,
                "price_claim": claim,
                "cta": "Explore gift or booking option" if both else "Explore gift option",
            }
        )

        # Move C: Creative / Process Inspiration (rises on inspiration or story goal)
        comp_c = insp_comp or any_comp
        comp_c_name = _competitor_display(comp_c) if comp_c else "inspiring studios"
        comp_c_why = (comp_c.rationale or comp_c.reason).strip() if comp_c else ""
        style = f"adapted in style from {comp_c_name}, " if comp_c or not own else ""
        candidates.append(
            {
                "id": "move-inspiration-story",
                "category": "inspiration",
                "title": (
                    f"Share the story behind {subject_label}"
                    if non_artist_shop
                    else f"Share your studio story behind {subject_label}"
                ),
                "action": (
                    f"Post your original photo of {subject_label} with 2–3 sentences about your "
                    f"process and materials ({style}in your own voice)."
                ),
                "channel": primary_channel,
                "goal": "story",
                "estimated_minutes": 10,
                "base_score": 55.0,
                "competitor_used": comp_c_name if comp_c else None,
                "competitor_role": comp_c.role if comp_c else None,
                "competitor_rationale": comp_c_why,
                "price_claim": "",
                "cta": "Read the story" if non_artist_shop else "Read studio story",
            }
        )

        # Move D: Commission / Custom inquiry post (rises on commission/inquiry goal)
        candidates.append(
            {
                "id": "move-commission-invite",
                "category": "commission",
                "title": (
                    f"Invite bookings or custom orders{for_whom}"
                    if both
                    else (
                        f"Invite custom orders{for_whom}"
                        if non_artist_shop
                        else f"Invite custom commissions{for_whom}"
                    )
                ),
                "action": (
                    (
                        f"Show {subject_label}{channel_words.on} and invite people to message "
                        "about bookings, services, or custom orders."
                    )
                    if both
                    else (
                        (
                            f"Show {subject_label}{channel_words.on} and invite buyers to message "
                            "for custom options without quoting an upfront custom price."
                        )
                        if non_artist_shop
                        else (
                            f"Show {subject_label}{channel_words.on} and invite buyers to message "
                            "for custom sizes without quoting an upfront commission price."
                        )
                    )
                ),
                "channel": primary_channel,
                "goal": "story",
                "estimated_minutes": 10,
                "base_score": 48.0,
                "competitor_used": _competitor_display(any_comp) if any_comp else None,
                "competitor_role": any_comp.role if any_comp else None,
                "competitor_rationale": (
                    (any_comp.rationale or any_comp.reason).strip() if any_comp else ""
                ),
                "price_claim": "",
                "cta": (
                    "Ask about bookings or custom orders"
                    if both
                    else (
                        "Message for a custom order"
                        if non_artist_shop
                        else "Message for a custom piece"
                    )
                ),
            }
        )

        # Move E: Multi-listing catalog / time-heavy update (gets penalized when time <= 15 mins)
        if "website" in allowed_channels or primary_channel:
            refresh_channel = "website" if "website" in allowed_channels else primary_channel
            candidates.append(
                {
                    "id": "move-catalog-refresh",
                    "category": "catalog",
                    "title": (
                        "Refresh titles & descriptions for up to 5 listings on "
                        f"{effective_destination or 'your shop'}"
                    ),
                    "action": (
                        "Update up to 5 listing titles with the words buyers search for, then "
                        "check the links between your pages (about 40 minutes)."
                        if own
                        else "Update up to 5 shop titles with room-specific search terms and "
                        "verify cross-channel links (requires ~40 minutes)."
                    ),
                    "channel": refresh_channel,
                    "goal": "visits",
                    "estimated_minutes": 40,
                    "base_score": 52.0,
                    "competitor_used": None,
                    "competitor_role": None,
                    "competitor_rationale": "",
                    "price_claim": "",
                    "cta": "Update shop titles",
                }
            )

    if business_type is not None and primary_channel is not None:
        selections = [
            ("move-share-video", _select_undismissed_video(raw_videos, signals)),
            (
                "move-most-watched-video",
                _select_undismissed_video(
                    recent_popular, signals, move_id="move-most-watched-video", preserve_order=True
                ),
            ),
        ]
        for video_move_id, selected_video in selections:
            if selected_video is None:
                continue
            v_id = selected_video["video_id"]
            v_title = selected_video["title"]
            v_watch_url = f"https://www.youtube.com/watch?v={v_id}"
            if business_type == "services":
                v_action = (
                    f"{channel_words.post} about what you cover in “{v_title}”, who the "
                    "service helps, and link to the video so prospective clients can watch "
                    "and get in touch."
                )
            elif business_type == "both":
                v_action = (
                    f"{channel_words.post} sharing a takeaway from “{v_title}”, how it "
                    "connects to your products and services, and link to the video."
                )
            elif books:
                v_action = (
                    f"{channel_words.post} introducing what you share in “{v_title}”, "
                    f"connect it to {subject_label}, and link to the video for readers "
                    "who want a closer look."
                )
            else:
                v_action = (
                    f"{channel_words.post} introducing what you show in “{v_title}”, "
                    f"connect it to {subject_label}, and link to the video for buyers "
                    "who want a closer look."
                )
            candidates.append(
                {
                    "id": video_move_id,
                    "category": "inspiration",
                    "title": (
                        "Turn your most-watched recent video into a post"
                        if video_move_id == "move-most-watched-video"
                        else f"Share your video “{v_title}” as a post"
                    ),
                    "action": v_action,
                    "channel": primary_channel,
                    "goal": "story",
                    "estimated_minutes": 10,
                    "base_score": 64.0,
                    "competitor_used": None,
                    "competitor_role": None,
                    "competitor_rationale": "",
                    "price_claim": "",
                    "cta": "Watch the video",
                    "video_id": v_id,
                    "video_title": v_title,
                    "destination_url": v_watch_url,
                }
            )

    if business_type is not None:
        proof = next(
            (e for e in unignored_entries if e.key.startswith("proof.result.") and e.value.strip()),
            None,
        )
        facts = MoveFacts(
            title=effective_product,
            description=_item_description(chosen_item),
            price=claim,
            prices_start_at=short_price if price_from_range else "",
            story=accepted_story_entry.value if accepted_story_entry else "",
            result=proof.value if proof else "",
            link=item_page(chosen_item.url) if chosen_item else "",
        )
        kind: SellerKind = "books" if books else business_type
        for move in candidates:
            move["makes_post"] = move["id"] not in TASK_MOVES
            move["post"] = move_post(
                move["id"],
                facts._replace(video_title=str(move.get("video_title") or "")),
                kind=kind,
                channel=str(move["channel"]),
            )

    already_tried = {
        s.title.lower().strip() for s in signals if s.reason == "already_tried" and s.title
    }

    ranked: list[dict[str, Any]] = []
    for move in candidates:
        if move["channel"] in excluded_channels:
            continue
        score = float(move["base_score"])
        reasons: list[str] = []
        used_entries: list[dict[str, str]] = []

        # 1. Competitor role & rationale boost (or saved video grounding)
        cat = move["category"]
        if move["id"] in {"move-share-video", "move-most-watched-video"}:
            reasons.append(f"Uses your saved video “{move['video_title']}”{channel_words.on}")
            used_entries.append(
                {
                    "id": f"video:{move['video_id']}",
                    "label": "Saved YouTube video",
                    "value": str(move["video_title"]),
                    "source": "user_input",
                    "scope": "shop_default",
                }
            )
        elif cat in {"price_reference", "similar_audience", "inspiration"}:
            role_match = comp_by_role.get(cat)  # type: ignore[arg-type]
            if role_match is not None:
                score += 55.0
                c_name = _competitor_display(role_match)
                why_text = (role_match.rationale or role_match.reason or "").strip()
                role_label = _ROLE_LABELS[role_match.role]
                reasons.append(
                    f"Prioritized by watched competitor {c_name} ({role_label})"
                    + (f": “{why_text}”" if why_text else "")
                )
                used_entries.append(
                    {
                        "id": f"comp:{c_name}",
                        "label": f"Competitor · {role_label}",
                        "value": f"{c_name}" + (f": {why_text}" if why_text else ""),
                        "source": "competitor_watchlist",
                        "scope": "shop_default",
                    }
                )
            elif any_comp is None:
                score -= 10.0

        # 2. Price control & price fact grounding
        if cat == "price_reference":
            if not pref.access.can_change_prices and not services:
                score -= 70.0
                reasons.append("Lowered because listing prices are fixed")
            elif price_entry is not None:
                score += 18.0
                used_entries.append(
                    {
                        "id": price_entry.id,
                        "label": price_entry.label,
                        "value": price_entry.value,
                        "source": price_entry.source,
                        "scope": price_entry.scope,
                    }
                )

        # 3. Time constraint fit
        est_mins = int(move["estimated_minutes"])
        if est_mins <= effective_minutes:
            if effective_minutes <= 15:
                score += 24.0
                reasons.append(f"Fits your {effective_minutes} minutes this week")
        else:
            score -= 75.0 if effective_minutes <= 15 else 500.0
            reasons.append(
                f"Takes about {est_mins} minutes, more than your {effective_minutes} "
                "minutes this week"
            )

        # 4. Goal & plain-language context match (draft goal overrides shop defaults)
        goal_lower = effective_goal.lower()
        note_lower = effective_context_note.lower()
        combined_intent = f"{goal_lower} {note_lower}"
        setup_leads = setup_goal == "leads" and not effective_goal and (services or both)
        draft_goal_raw = str(override.get("goal") or "").strip()
        override_goal_changed = bool(draft_goal_raw) and draft_goal_raw != (pref.goal or "").strip()
        if setup_leads or (
            (services or both) and any(w in combined_intent for w in _SERVICES_INQUIRY_WORDS)
        ):
            intent_cat: str | None = "commission"
        elif "commission" in combined_intent:
            intent_cat = "commission"
        elif "story" in combined_intent:
            intent_cat = "inspiration"
        elif "gift" in combined_intent:
            intent_cat = "similar_audience"
        elif any(w in combined_intent for w in ("price", "print", "visit")):
            intent_cat = "price_reference"
        else:
            intent_cat = None

        if intent_cat == cat:
            if cat == "commission":
                score += 120.0
                reasons.append(
                    "Matches your goal of more inquiries"
                    if services
                    else (
                        "Matches your goal of more bookings or inquiries"
                        if both
                        else (
                            "Matches your reader outreach goal"
                            if books
                            else (
                                "Matches your custom order goal"
                                if non_artist_shop
                                else "Matches your commission goal"
                            )
                        )
                    )
                )
            elif cat == "similar_audience":
                score += 115.0 if override_goal_changed else 32.0
                reasons.append(
                    "Matches your reader goal" if books else "Matches your gift-buyer goal"
                )
            elif cat == "inspiration":
                score += 115.0 if override_goal_changed else 30.0
                reasons.append(
                    "Matches your storytelling focus"
                    if (services or non_artist_shop)
                    else "Matches your studio storytelling focus"
                )
            elif cat == "price_reference":
                score += 115.0 if override_goal_changed else 26.0

        if move["title"].lower() in already_tried:
            score -= 120.0

        if accepted_profile_item is not None:
            used_entries.append(
                {
                    "id": accepted_profile_item.id,
                    "label": accepted_profile_item.label,
                    "value": accepted_profile_item.title or accepted_profile_item.value,
                    "source": accepted_profile_item.source,
                    "scope": accepted_profile_item.scope,
                }
            )
        if accepted_story_entry is not None and cat == "inspiration":
            score += 8.0
            reasons.append("Grounded in your confirmed About story")
            used_entries.append(
                {
                    "id": accepted_story_entry.id,
                    "label": accepted_story_entry.label,
                    "value": accepted_story_entry.value[:160],
                    "source": accepted_story_entry.source,
                    "scope": accepted_story_entry.scope,
                }
            )

        for e in active_entries:
            if e.key in {
                "goal",
                "minutes_per_week",
                "caption_length",
                "subjects_to_avoid",
                "context_note",
            }:
                used_entries.append(
                    {
                        "id": e.id,
                        "label": e.label,
                        "value": e.value,
                        "source": e.source,
                        "scope": "draft" if override else e.scope,
                    }
                )
        # De-duplicate used_entries by id
        dedup_entries = list({u["id"]: u for u in used_entries}.values())

        if reasons:
            why_this_fits = "; ".join(reasons)
        elif own and move["channel"] not in their_channels:
            why_this_fits = f"Based on {whose} saved setup, not new research."
        else:
            place = _channel_name(move["channel"])
            place = "website" if own and place == "Website" else f"{place} channel"
            why_this_fits = f"Uses {whose} {place}. Based on your setup, not new research."
        # Explicit missing-fact prompts (never fabricate price, audience, or checkout readiness)
        missing_facts: list[str] = []
        if not claim:
            missing_facts.append(
                "Price not set. Leave it blank or add your starting price before sharing."
            )
        if not effective_product:
            missing_facts.append(
                "Service not named: choose the service or offer to promote."
                if services
                else (
                    "Offer not specified. Choose a product or service."
                    if both
                    else (
                        "Book not specified. Choose a book to feature."
                        if books
                        else (
                            "Product not specified. Choose an item to feature."
                            if non_artist_shop
                            else "Product not specified. Choose a product or artwork."
                        )
                    )
                )
            )
        if any(tok in combined_intent for tok in ("sale", "sales", "buy", "checkout", "order")):
            if not effective_destination:
                missing_facts.append(
                    "Sales goal selected without a verified checkout destination. "
                    + (
                        "Start with book page visits or reader inquiries."
                        if books
                        else "Start with shop visits or buyer inquiries."
                    )
                )
            else:
                missing_facts.append(
                    "Checkout and conversion tracking are not verified. "
                    + (
                        "Start with organic reach or book page visits."
                        if books
                        else "Start with organic reach or shop visits."
                    )
                )
        audience_entry = _first_entry("audience")
        raw_audience = (
            (audience_entry.value if audience_entry else "") or (pref.audience or "")
        ).strip()
        if not raw_audience:
            missing_facts.append(
                "Audience not confirmed. Review and edit the starting audience hypothesis."
            )
            unconfirmed_audience = (
                f"Unconfirmed starting hypothesis (edit before sharing): "
                f"{'Readers' if books else 'Buyers'} interested in {subject_label}"
            )
        else:
            unconfirmed_audience = (
                f"Unconfirmed starting hypothesis (edit before sharing): {raw_audience}"
            )
        if not active_comps:
            missing_facts.append(
                "No watched competitor yet. Ranked from your saved author profile only."
                if books
                else "No watched competitor yet. Ranked from your saved shop profile only."
            )

        approved_facts: list[dict[str, str]] = [
            {
                "id": u["id"],
                "label": u["label"],
                "value": u["value"],
                "source": u["source"],
                "scope": u["scope"],
            }
            for u in dedup_entries
        ]
        if effective_goal:
            approved_facts.append(
                {
                    "id": "fact:goal",
                    "label": "Selected goal",
                    "value": effective_goal,
                    "source": "draft_override" if draft_goal_raw else "seller_preferences",
                    "scope": "draft" if draft_goal_raw else "shop_default",
                }
            )
        draft_price_raw = str(override.get("price_claim") or "").strip()
        if short_price:
            if draft_price_raw:
                approved_facts.append(
                    {
                        "id": "fact:draft_price",
                        "label": "Draft price (not saved)",
                        "value": short_price,
                        "source": "draft_override",
                        "scope": "draft",
                    }
                )
            elif chosen_item and item_price and not price_names_item:
                approved_facts.append(
                    {
                        "id": f"{chosen_item.id}:price",
                        "label": "Listed price",
                        "value": claim,
                        "source": chosen_item.source,
                        "scope": "product",
                    }
                )
            elif price_entry and not any(f["id"] == price_entry.id for f in approved_facts):
                price_scope = price_entry.scope
                if price_scope == "shop_default" and price_entry.product_key:
                    price_scope = "product"
                elif price_scope == "shop_default" and price_entry.destination:
                    price_scope = "destination"
                approved_facts.append(
                    {
                        "id": price_entry.id,
                        "label": price_entry.label or "Starting price",
                        "value": short_price,
                        "source": price_entry.source,
                        "scope": price_scope,
                        "product_key": price_entry.product_key or "",
                        "destination": price_entry.destination or "",
                    }
                )

        move_placement = "facebook_feed" if move.get("channel") == "facebook" else "instagram_feed"
        ranked.append(
            {
                **move,
                "score": round(score, 1),
                "priority": "high" if score >= 85 else ("medium" if score >= 55 else "low"),
                "why_this_fits": why_this_fits,
                # True when the move takes longer than this week's minutes (it can only lead the
                # list when nothing fits), so the page can say so instead of "Why this fits".
                "over_budget": est_mins > effective_minutes,
                "used_entries": dedup_entries,
                "output_provenance": "suggested_starting_approach",
                "output_label": "Suggested starting approach",
                "organic_first": True,
                "organic_guidance_note": (
                    "Organic post first: no paid ad spend or ad account required."
                ),
                "unconfirmed_audience": unconfirmed_audience,
                "audience_confirmed": False,
                "approved_facts": approved_facts,
                "missing_facts": missing_facts,
                "placement": move_placement,
                "placement_note": "App export preset (not verified Meta policy)",
            }
        )

    all_over_budget = bool(ranked) and all(
        int(item["estimated_minutes"]) > effective_minutes for item in ranked
    )
    if all_over_budget:
        ranked.sort(key=lambda item: (item["estimated_minutes"], -item["score"]))
    else:
        ranked.sort(key=lambda item: (-item["score"], item["estimated_minutes"]))

    ignored_avoid = {
        t.strip().lower()
        for e in ignored_entries
        if e.key == "subjects_to_avoid"
        for t in e.value.split(",")
        if t.strip()
    }
    active_avoid_terms = [
        t.strip()
        for e in active_entries
        if e.key == "subjects_to_avoid"
        for t in e.value.split(",")
        if t.strip()
    ]
    base_avoid = [
        t
        for t in [*pref.taste.subjects_to_avoid, *voice.words_to_avoid]
        if t.strip().lower() not in ignored_avoid
    ]
    avoid_list = list(dict.fromkeys([*base_avoid, *active_avoid_terms]))

    caption_entry = _first_entry("caption_length")
    if override.get("caption_length"):
        eff_caption_len = str(override["caption_length"])
    elif caption_entry is not None and "short" in caption_entry.value.lower():
        eff_caption_len = "short"
    elif "caption_length" in ignored_keys:
        eff_caption_len = "medium"
    else:
        eff_caption_len = voice.caption_length or (
            "short" if "shorter" in voice.adjustments else "medium"
        )
    eff_tone = str(override.get("tone") or pref.taste.tone or voice.formality or "neutral")

    for item in ranked:
        item["editor_defaults"] = _build_editor_defaults_for_move(
            move=item,
            business_name=business_name,
            effective_product=effective_product,
            effective_destination=effective_destination,
            effective_goal=effective_goal,
            effective_context_note=effective_context_note,
            effective_minutes=effective_minutes,
            primary_channel=primary_channel,
            caption_length=eff_caption_len,
            tone=eff_tone,
            avoid_list=avoid_list,
            short_price=claim,
            is_draft_override=bool(override),
            books=books,
            own=own,
            item=chosen_item,
        )

    top = ranked[0] if ranked else None
    what_changed: str | None = None
    if top and previous_top_id and top["id"] != previous_top_id:
        role_note = (
            f" ({_ROLE_LABELS[top['competitor_role']]})" if top.get("competitor_role") else ""
        )
        comp_note = (
            f" driven by {top['competitor_used']}{role_note}" if top.get("competitor_used") else ""
        )
        what_changed = f"Top recommendation changed to “{top['title']}”{comp_note}."
    elif override:
        what_changed = (
            "Ranked using temporary draft-only context (your saved defaults were not altered)."
            if books
            else (
                "Ranked using temporary draft-only context "
                "(your saved shop defaults were not altered)."
            )
        )

    editor_defaults = (
        dict(top["editor_defaults"])
        if top is not None
        else _build_editor_defaults_for_move(
            move=None,
            business_name=business_name,
            effective_product=effective_product,
            effective_destination=effective_destination,
            effective_goal=effective_goal,
            effective_context_note=effective_context_note,
            effective_minutes=effective_minutes,
            primary_channel=primary_channel,
            caption_length=eff_caption_len,
            tone=eff_tone,
            avoid_list=avoid_list,
            short_price=claim,
            is_draft_override=bool(override),
            books=books,
            own=own,
            item=chosen_item,
        )
    )

    if all_channels_excluded:
        excl_names = ", ".join(_channel_name(c) for c in sorted(excluded_channels))
        missing_prompt = (
            f"All available channels are excluded ({excl_names}). "
            "Restore a posting channel in Your context or clear channel exclusions "
            "to generate moves."
        )
    elif not active_comps:
        missing_prompt = (
            "Add your primary channel or one watched competitor to sharper rank your next moves."
        )
    else:
        missing_prompt = ""

    return {
        "recommendations": ranked,
        "what_changed": what_changed,
        "editor_defaults": editor_defaults,
        "excluded_channels": sorted(excluded_channels),
        "all_channels_excluded": all_channels_excluded,
        "missing_info_prompt": missing_prompt,
    }
