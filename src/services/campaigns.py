"""Campaign continuity (Dec 9): pure functions over the owner's workspace document.

Campaigns live in `document.campaigns`. They point at setup research's audiences, first posts
and the seller's logged results by id; nothing is copied, regenerated or inferred as posted.
What to do next is derived on every read. Contract: docs/launch/CAMPAIGN_CONTRACT_DEC09.md.

Everything read from research is page-written data (a page can save any research through
`PUT /workspace`), so every field is type-checked here and a bad one reads as missing.
"""

from __future__ import annotations

import json
import logging
import re
import secrets
from collections import Counter
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import Any, NamedTuple
from urllib.parse import quote, quote_plus, urlencode, urlsplit, urlunsplit

from pydantic import ValidationError

from src.models.campaigns import (
    MAX_DESTINATIONS,
    MAX_DRAFTS,
    Campaign,
    CampaignCreateRequest,
    CampaignUpdateRequest,
    CampaignView,
    Destination,
    DestinationCreateRequest,
    MarketComparison,
    MarketOffer,
    MarketOpportunity,
    MarketProposal,
    MarketResponse,
    NextAction,
    NextChange,
    Observed,
    PostResultAction,
    SkipReason,
)
from src.models.content_plan import Channel
from src.models.outcome import (
    COUNT_FIELDS,
    OutcomeCount,
    decided_counts,
    goal_count,
    is_typed,
    primary_count,
    read_result,
    result_goal_count,
)
from src.services import playbooks, post_suggestions
from src.services.channel_learning import channel_history, repeat_suggestion
from src.services.competitor_checks import normalize_competitor_url
from src.services.draft_angles import choose_structure

logger = logging.getLogger(__name__)

MAX_OPEN_CAMPAIGNS = 12  # active or paused
MAX_STORED_CAMPAIGNS = 30  # archived included; nothing is ever dropped to make room
PHOTO_CHANNELS = frozenset({"instagram", "pinterest", "tiktok"})
CHANNELS: frozenset[str] = frozenset(Channel.__args__)  # type: ignore[attr-defined]
GOALS = frozenset({"sales", "leads", "audience", "readers", "subscribers", "sponsors", "local"})
# The ids a results link can carry (progress.html accepts the same shape).
SAFE_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,120}$")
# A log link carries at most 80 characters of a post's title, and never more than this
# encoded, so a title in any script fits the link.
LINK_TITLE_CHARS = 80
LINK_TITLE_ENCODED = 360
# The campaigns list's share of the 3 MB workspace, measured as stored (escaped) JSON.
CAMPAIGNS_BYTE_BUDGET = 1_000_000
POSTS_BYTE_BUDGET = 300_000
# Where a campaign post's buyer link came from, when the next draft may carry it on: `seller`
# (Create said the seller typed or changed it, kept as is), `edited` (changed without that
# marker, by an older page) or a link we picked (`previous_post`, `offer`, `shop`). Only a
# seller's own link may be a place to share (Dec 26, Nav: a typed link is always kept).
BUYER_LINK_SOURCES = frozenset({"seller", "edited", "previous_post", "offer", "shop"})
# Where sellers share posts, never where buyers act: the same list as VENUE_HOSTS in
# src/api/static/demo-run.js and today.js (tests/test_campaign_draft_variety.py keeps them equal).
VENUE_HOSTS = frozenset(
    {
        "instagram.com",
        "facebook.com",
        "fb.com",
        "linkedin.com",
        "x.com",
        "twitter.com",
        "tiktok.com",
        "threads.net",
        "pinterest.com",
        "youtube.com",
        "youtu.be",
        "reddit.com",
        "meetup.com",
        "eventbrite.com",
        "discord.com",
        "discord.gg",
        "goodreads.com",
        "nextdoor.com",
        "quora.com",
        "t.me",
        "whatsapp.com",
        "slack.com",
    }
)
# The saved shop links a draft tries for its buyer link, in order.
MAX_SHOP_LINKS = 10
MAX_POSTS_PER_CAMPAIGN = 24
MAX_CAMPAIGN_POSTS = 120
FULL = "Your campaigns are full. Remove a few saved places first."
_EARLIEST = datetime.min.replace(tzinfo=UTC)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_UNSAFE_URL = re.compile(r"[\x00-\x20\x7f]")


class CampaignError(Exception):
    """A refusal the route turns into an HTTP status with a plain sentence."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _records(value: Any) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _text(value: Any, limit: int) -> str:
    """A stored string, trimmed and capped, or "" when it isn't a string."""
    return value.strip()[:limit] if isinstance(value, str) else ""


def _safe_id(value: Any) -> str:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return ""
    text = str(value)
    return text if SAFE_ID.match(text) else ""


def _when(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def research(document: dict[str, Any]) -> dict[str, Any]:
    meta = _dict(_dict(document.get("preferences")).get("profile_meta"))
    return _dict(meta.get("research"))


def audiences(document: dict[str, Any]) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for card in _records(research(document).get("audiences")):
        card_id = _safe_id(card.get("id"))
        if card_id and card_id not in found:
            found[card_id] = card
    return found


def first_posts(document: dict[str, Any]) -> list[dict[str, Any]]:
    """Setup's first posts that a link can name."""
    meta = research(document)
    found: dict[str, dict[str, Any]] = {}
    for post in _records(meta.get("first_posts")) + _records(meta.get("past_posts")):
        post_id = _safe_id(post.get("id"))
        if post_id and post_id not in found:
            found[post_id] = post
    return list(found.values())


def campaign_posts(
    document: dict[str, Any], campaign_id: str | None = None
) -> list[dict[str, Any]]:
    posts = _records(document.get("campaign_posts"))
    return [p for p in posts if p.get("campaign_id") == campaign_id] if campaign_id else posts


def starter_posts(document: dict[str, Any]) -> list[dict[str, Any]]:
    """The visitor's own first posts, saved once marked posted (src/services/starter_posts.py).
    They belong to no campaign."""
    return [p for p in _records(document.get("starter_posts")) if _safe_id(p.get("id"))]


def own_photos(document: dict[str, Any]) -> set[str]:
    """Photo addresses from the seller's own records: their pages' photos (the same non-dismissed
    profile entries setup offers) and photos already on their posts. Never a pasted address."""
    found: set[str] = set()
    prefs = _dict(document.get("preferences"))
    for entry in _records(prefs.get("memory_entries")):
        image = entry.get("image")
        if (
            entry.get("status") != "dismissed"
            and isinstance(image, str)
            and image.startswith(("https://", "http://"))
            and not _UNSAFE_URL.search(image)
        ):
            found.add(image)
    for post in first_posts(document) + campaign_posts(document):
        if isinstance(post.get("photo_url"), str) and post["photo_url"]:
            found.add(post["photo_url"])
    return found


def outcomes(document: dict[str, Any]) -> list[dict[str, Any]]:
    return _records(document.get("outcomes"))


def campaigns(document: dict[str, Any]) -> list[Campaign]:
    """Valid campaigns in stored order. A malformed entry is skipped here and kept on save."""
    result: list[Campaign] = []
    for raw in _records(document.get("campaigns")):
        try:
            result.append(Campaign.model_validate(raw))
        except ValidationError:
            logger.warning("Skipping a malformed campaign entry")
    return result


def _now(now: datetime | None) -> str:
    return (now or datetime.now(UTC)).astimezone(UTC).isoformat()


def _post_title(post: dict[str, Any]) -> str:
    # The same words Home and Create put in their "log how it did" links.
    return _text(post.get("offer_ref"), 400) or _text(post.get("hook"), 400) or "Your post"


def _norm(text: Any) -> str:
    return " ".join(str(text or "").split()).casefold()


def _channel_id(value: Any, fallback: str) -> str:
    text = value.strip().lower() if isinstance(value, str) else ""
    return text if re.fullmatch(r"[a-z_]{1,40}", text) else fallback


def _platform(value: Any) -> str:
    """A channel id reduced to its platform, so Create's `instagram` meets Results'
    `instagram_feed`. Empty or "other" is unknown."""
    text = _channel_id(value, "")
    for platform in ("instagram", "facebook"):
        if text.startswith(platform):
            return platform
    return "" if text == "other" else text


def result_time(result: dict[str, Any]) -> datetime:
    """A correction changes which observation is current, while keeping its original log date."""
    return _when(result.get("updated_at")) or _when(result.get("created_at")) or _EARLIEST


def written_time(post: dict[str, Any], fallback: datetime | None = None) -> datetime | None:
    """A regenerated setup post can reuse an old id. Only its own results belong to it."""
    return _when(post.get("written_at")) or _when(post.get("created_at")) or fallback


def logged_posts(
    posts: Iterable[dict[str, Any]],
    results: Iterable[dict[str, Any]],
    *,
    written_at: datetime | None = None,
) -> dict[str, dict[str, Any]]:
    """Map a posted draft's id to the result logged for it: one result per draft and one draft
    per result.

    A result names its draft by `post_id` (links from Create, Home and campaigns). Older results
    carry only a title: those match the earliest posted, still unmatched draft with exactly that
    title (or the 80 characters a log link carries) on the same platform, posted before the
    result was logged. Nothing logged before the post was written counts for it;
    `written_at` is the fallback for older drafts without their own timestamp. A campaign post
    matches by id only: its log links always carry the id, and a campaign's posts share the
    offer's title, so a title can't tell them apart (Codex review, Dec 22).

    A title credits a post only when both times are known (Dec 24): a post marked posted without
    a readable `posted_at` may have gone out after the result, and a result without a readable
    `created_at` can't show it came after the post, so either matches by its id only.
    """
    posted = sorted(
        (p for p in posts if _safe_id(p.get("id")) and (p.get("posted") or p.get("posted_at"))),
        key=lambda p: _when(p.get("posted_at")) or _EARLIEST,
    )
    by_id = {_safe_id(p.get("id")): p for p in posted}
    ordered = sorted(
        (r for r in results if isinstance(r, dict)),
        key=result_time,
    )

    def after_writing(result: dict[str, Any], post: dict[str, Any]) -> bool:
        created = _when(result.get("created_at"))
        boundary = written_time(post, written_at)
        return boundary is None or created is None or created >= boundary

    matched: dict[str, dict[str, Any]] = {}
    for result in ordered:
        post_id = _safe_id(result.get("post_id"))
        post = by_id.get(post_id)
        if not post or not after_writing(result, post) or result.get("starter_goal"):
            continue
        # Older clients could append a second answer after an unknown one. Use
        # the latest explicit typed answer and keep legacy matching one-to-one.
        if is_typed(result):
            published = _when(post.get("posted_at"))
            if published and published > result_time(result):
                continue
            platform = _platform(result.get("channel"))
            if platform in CHANNELS and platform != _platform(post.get("channel")):
                continue
            if (
                result.get("campaign_id")
                and post.get("campaign_id")
                and result["campaign_id"] != post["campaign_id"]
            ):
                continue
        elif post_id in matched:
            continue
        matched[post_id] = result
    for result in ordered:
        title = _norm(result.get("title"))
        created = _when(result.get("created_at"))
        if result.get("post_id") or result.get("starter_goal") or not title or created is None:
            continue
        platform = _platform(result.get("channel"))
        for post in posted:
            pid = _safe_id(post.get("id"))
            if pid in matched or post.get("campaign_id") or not after_writing(result, post):
                continue
            full = _post_title(post)
            if title not in {_norm(full), _norm(full[:LINK_TITLE_CHARS])}:
                continue
            if platform and platform != _platform(post.get("channel")):
                continue
            # Only a post that went out before the result was logged; without a posting time we
            # can't tell, so its own link is the only way to credit it.
            posted_at = _when(post.get("posted_at"))
            if posted_at is None or posted_at > created:
                continue
            matched[pid] = result
            break
    return matched


def logged_for(document: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Every first post's logged result, matched once for the whole workspace."""
    return logged_posts(
        first_posts(document) + campaign_posts(document),
        outcomes(document),
        written_at=_when(research(document).get("posts_completed_at")),
    )


def campaign_drafts(campaign: Campaign, posts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The drafts the campaign started with, then any later first post for its audience (setup's
    posts step can run after the campaign starts)."""
    by_id = {_safe_id(p.get("id")): p for p in posts}
    drafts: list[dict[str, Any]] = []
    seen: set[str] = set()
    for pid in campaign.draft_ids:
        if pid in by_id and pid not in seen:
            drafts.append(by_id[pid])
            seen.add(pid)
    for post in posts:
        pid = _safe_id(post.get("id"))
        if pid not in seen and _safe_id(post.get("audience_id")) == campaign.audience_id:
            drafts.append(post)
            seen.add(pid)
    return drafts[:MAX_DRAFTS]


def _draft_link(post_id: str) -> str:
    return "/today?" + urlencode({"from": "setup", "post": post_id})


def _campaign_link(campaign: Campaign) -> str:
    return "/today?" + urlencode({"from": "campaign", "campaign": campaign.id})


def _link_title(text: str) -> str:
    title = text[:LINK_TITLE_CHARS]
    while title and len(quote_plus(title)) > LINK_TITLE_ENCODED:
        title = title[:-1]
    return title.strip()


def _is_posted(post: dict[str, Any]) -> bool:
    return bool(post.get("posted") or post.get("posted_at"))


def _result_href(campaign: Campaign, post: dict[str, Any], *, standalone: bool = False) -> str:
    return "/progress?" + urlencode(
        {
            "title": _link_title(_post_title(post)),
            "channel": _channel_id(post.get("channel"), campaign.channel),
            "post": _safe_id(post.get("id")),
            **({} if standalone else {"campaign": campaign.id}),
        }
    )


def _result_action(
    campaign: Campaign, post: dict[str, Any], result: dict[str, Any] | None
) -> PostResultAction:
    if result is None:
        return PostResultAction(kind="log", href=_result_href(campaign, post))
    # Title attribution and older results can establish that a post was counted,
    # but Results needs its exact typed record and revision to make a correction.
    if (
        result.get("post_id") == post.get("id")
        and is_typed(result)
        and result.get("id")
        and _when(result.get("created_at"))
        and result.get("campaign_id") in (None, campaign.id)
        and (not post.get("campaign_id") or result.get("campaign_id") == campaign.id)
    ):
        return PostResultAction(
            kind="update",
            href=_result_href(campaign, post, standalone=not result.get("campaign_id")),
        )
    return PostResultAction(kind="recorded")


def log_link(campaign: Campaign, document: dict[str, Any]) -> str | None:
    """Results link for the first posted campaign draft without a logged result."""
    drafts = campaign_drafts(campaign, first_posts(document)) + campaign_posts(
        document, campaign.id
    )
    logged = logged_for(document)
    post = next((p for p in drafts if _is_posted(p) and _safe_id(p.get("id")) not in logged), None)
    return _result_href(campaign, post) if post else None


def _last_result(
    campaign_id: str, document: dict[str, Any], matched: Iterable[dict[str, Any]]
) -> dict[str, Any] | None:
    """An explicit campaign wins over a shared setup post or title match."""
    candidates = [r for r in matched if not r.get("campaign_id")]
    candidates.extend(r for r in outcomes(document) if r.get("campaign_id") == campaign_id)
    if not candidates:
        return None

    def recency(result: dict[str, Any]) -> tuple[datetime, datetime]:
        date = _when(result.get("date")) or _EARLIEST
        return _when(result.get("updated_at")) or _when(result.get("created_at")) or date, date

    newest = max(candidates, key=recency)
    # Only project scalar fields, read from the stored record: a typed result's unmeasured
    # counts and a legacy result's missing ones stay null, never 0.
    summary: dict[str, Any] = {}
    for key in ("title", "channel", "date", "post_id"):
        value = newest.get(key)
        summary[key] = value if isinstance(value, str) else None
    if summary["title"] is not None:
        summary["title"] = summary["title"][:150]
    reading = read_result(newest)
    for key in (*COUNT_FIELDS, "measured", "status", "legacy"):
        summary[key] = reading[key]
    return summary


# ---------- the next change (derived on every read, never saved; no model call) ----------

# How long a post gets before its result is judged: 3 days, 7 for a newsletter (the contract's
# Next change table, from the Dec 22 brief). The repo has no sourced window for any other
# channel, so none gets its own (Dec 23).
REVIEW_DAYS = 3
EMAIL_REVIEW_DAYS = 7
FINISH_WHY = "Nothing from this campaign is posted yet."
WAIT_WHY = "Your post is still new, so it's too early to judge it."
NO_RESULT_WHY = "We don't have a result for your last post."
UNKNOWN_WHY = "You didn't have numbers for your last post."
NO_NUMBERS_WHY = "We don't have the numbers to judge your last post."
# Nobody saw it (Dec 23): nobody read the words, so keep them and move the post.
UNSEEN_WHY = "Nobody saw your last post, so the words weren't the problem."
UNSEEN_KEEP = "Your opening line and offer"
UNSEEN_CHANGE = "Where or when you post it"
KEEP_OFFER = "Your offer and channel"
KEEP_WORKED = "What worked in this post"
REPEAT_CHANGE = "One thing, like the opening line or the photo"
# Clicks counted as 0 with reach unknown: only reach tells "nobody saw it" from "nobody clicked".
COUNT_REACH = "Count how many people see your next post"
# Leads (setup saves "a booked call" as leads): the step where people stopped before booking.
BOOKING_PAGE_STEP = "Check your booking page on a phone"
REPLY_STEP = "Check your reply to people who ask"


class _GoalWords(NamedTuple):
    """How the next change says one goal count."""

    nobody: str
    ask: str
    to_count: str
    one: str
    many: str
    # "It brought in 3 orders." or, for people and copies, "3 people signed up."
    brought_in: bool = True


_GOAL_WORDS: dict[str, _GoalWords] = {
    "bookings": _GoalWords(
        "nobody booked", "we don't know how many booked", "bookings", "booking", "bookings"
    ),
    "orders": _GoalWords(
        "nobody ordered", "we don't know how many ordered", "orders", "order", "orders"
    ),
    "signups": _GoalWords(
        "nobody signed up",
        "we don't know how many signed up",
        "new signups",
        "person signed up",
        "people signed up",
        brought_in=False,
    ),
    "inquiries": _GoalWords(
        "nobody sent an inquiry",
        "we don't know how many sent an inquiry",
        "inquiries",
        "inquiry",
        "inquiries",
    ),
}
# An author's orders are copies: Results asks them "How many copies sold?".
_COPIES = _GoalWords(
    "nobody bought a copy",
    "we don't know how many copies sold",
    "copies sold",
    "copy sold",
    "copies sold",
    brought_in=False,
)


def _goal_words(
    goal: OutcomeCount, onboarding: dict[str, Any], starter_goal: str | None = None
) -> _GoalWords:
    if goal == "orders":
        if starter_goal == "sale":
            return _GOAL_WORDS["orders"]
        if starter_goal == "book_sales" or onboarding.get("creator_kind") == "books":
            return _COPIES
    return _GOAL_WORDS[goal]


def _amount(value: int | float, one: str, many: str) -> str:
    whole = int(value) if float(value).is_integer() else value
    return f"{whole:,} {one if whole == 1 else many}"


def _people(value: int | float) -> str:
    return _amount(value, "person", "people")


def _measure_change(words: _GoalWords) -> str:
    return f"Count {words.to_count} on your next post"


def _booked_why(inquiries: int | float | None, booked: int | float) -> str:
    bookings = _amount(booked, "booking", "bookings")
    if inquiries:
        return f"It brought in {_amount(inquiries, 'inquiry', 'inquiries')} and {bookings}."
    return f"It brought in {bookings}."


def _undecided_why(known: dict[str, int | float], goal: OutcomeCount, words: _GoalWords) -> str:
    """One sentence for a result the measured numbers can't decide. It states only measured
    numbers, then names the missing one a rule would need. A reach of 0 never gets here: it is
    "nobody saw it", or it sits beside a count above 0 and was left out."""
    reach, clicks = known.get("reach"), known.get("clicks")
    done = known.get(goal)
    facts = []
    if reach is not None:
        facts.append(f"{_people(reach)} saw it")
    if clicks is not None:
        facts.append(f"{_people(clicks)} clicked" if clicks else "nobody clicked")
    if done == 0:
        facts.append(words.nobody)
    if goal == "inquiries" and known.get("bookings") == 0:
        facts.append("nobody booked")
    if not facts:
        return NO_NUMBERS_WHY
    if clicks is None:
        ask = "we don't know how many clicked"
    elif not clicks:
        ask = "we don't know how many people saw it"
    else:
        ask = words.ask
    text = facts[0] if len(facts) == 1 else ", ".join(facts[:-1]) + " and " + facts[-1]
    return f"{text[0].upper()}{text[1:]}, but {ask}."


def post_metric(
    document: dict[str, Any], campaign_id: str | None, post: dict[str, Any] | None
) -> OutcomeCount | None:
    """Resolve a verified link using the draft's original goal, then the campaign or setup."""
    if campaign_id and (post is None or post.get("campaign_id") == campaign_id):
        if post and _text(post.get("goal"), 40) in GOALS:
            return goal_count(post["goal"])
        campaign = next((c for c in campaigns(document) if c.id == campaign_id), None)
        return goal_count(campaign.goal) if campaign else None
    return goal_count(_dict(document.get("onboarding")).get("goal"))


def _latest_posted(drafts: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Latest publication, with stored order breaking ties."""
    posted = [(i, post) for i, post in enumerate(drafts) if _is_posted(post)]
    if not posted:
        return None
    return max(posted, key=lambda pair: (_when(pair[1].get("posted_at")) or _EARLIEST, pair[0]))[1]


def next_change(
    campaign: Campaign,
    document: dict[str, Any],
    post: dict[str, Any] | None,
    result: dict[str, Any] | None,
    *,
    now: datetime,
    next_post: dict[str, Any] | None = None,
) -> NextChange:
    """One explainable change for an active campaign, from its latest posted post and the result
    matched to that post (the contract's table, first row that applies).

    Use the recorded question, then the linked draft's goal, then the Results page's
    current question. What to count next names the question of the campaign's next post:
    `next_post`, the draft still waiting to go out, else a new campaign post, which carries
    the campaign's goal. Only measured counts decide, and bookings are a separate step after
    inquiries.
    """
    if post is None:
        return NextChange(
            kind="finish_post",
            why=FINISH_WHY,
            keep=KEEP_OFFER,
            change="Finish and post your draft",
        )
    return posted_change(
        post,
        result,
        document,
        campaign.channel,
        now=now,
        next_metric=post_metric(document, campaign.id, next_post),
    )


def posted_change(
    post: dict[str, Any],
    result: dict[str, Any] | None,
    document: dict[str, Any],
    channel: str,
    *,
    now: datetime,
    next_metric: OutcomeCount | None = None,
) -> NextChange:
    """Apply the same rules to a campaign's latest post and an account starter.

    Campaign drafts and saved starters keep their original question. For older posts
    fall back to setup. A saved result's question takes precedence in either case.
    `next_metric` is the count the seller's next post will be asked for, when the caller
    knows it (a campaign's next draft can carry its own goal); otherwise today's setup.
    """
    onboarding = _dict(document.get("onboarding"))
    asked = primary_count(onboarding)
    starter_metric = result_goal_count(post) if post.get("starter_goal") else None
    # Before the first report, name the question Results will open. After a report,
    # the correction keeps that question but the next post asks its own.
    measure_goal = starter_metric if result is None and starter_metric else (next_metric or asked)
    measure_next = _measure_change(
        _goal_words(measure_goal, onboarding, post.get("starter_goal") if result is None else None)
    )
    if result is None or read_result(result)["status"] == "unknown":
        posted_at = _when(post.get("posted_at"))
        posted_on = _channel_id(post.get("channel"), channel)
        days = EMAIL_REVIEW_DAYS if posted_on == "email" else REVIEW_DAYS
        due = posted_at + timedelta(days=days) if posted_at else None
        if due is not None and now < due:
            return NextChange(
                kind="wait",
                why=WAIT_WHY,
                keep="Your post as it is",
                change="Nothing yet",
                check_after=due.astimezone(UTC).isoformat(),
            )
        # No numbers to judge: ask for the count the page asks for now.
        return NextChange(
            kind="measure_next_time",
            why=UNKNOWN_WHY if result is not None else NO_RESULT_WHY,
            keep=KEEP_OFFER,
            change=measure_next,
        )
    linked = post_metric(document, post.get("campaign_id"), post)
    goal = result_goal_count(result, starter_metric or linked) or asked
    words = _goal_words(goal, onboarding, result.get("starter_goal"))
    known = decided_counts(result)
    if known.get("reach") == 0:
        # Nobody saw it, so the words weren't tested. An unmeasured reach never gets here.
        if not any(known.values()):
            return NextChange(
                kind="repeat_with_one_change",
                why=UNSEEN_WHY,
                keep=UNSEEN_KEEP,
                change=UNSEEN_CHANGE,
            )
        # A count above 0 means someone saw it, so this reach can't be right: it decides
        # nothing, and the why leaves it out.
        known = {key: value for key, value in known.items() if key != "reach"}
    reach, clicks = known.get("reach"), known.get("clicks")
    done = known.get(goal)
    booked = known.get("bookings") if goal in ("inquiries", "bookings") else None
    inquiries = known.get("inquiries")
    if booked:
        return NextChange(
            kind="repeat_with_one_change",
            why=_booked_why(inquiries, booked),
            keep=KEEP_WORKED,
            change=REPEAT_CHANGE,
        )
    if booked == 0 and (inquiries or clicks):
        # People asked and nobody booked: the reply. People clicked and nobody booked: the page.
        step = REPLY_STEP if inquiries else BOOKING_PAGE_STEP
        return NextChange(
            kind="check_path",
            why=(
                f"{_amount(inquiries, 'inquiry', 'inquiries')} came in and nobody booked."
                if inquiries
                else f"{_people(clicks)} clicked and nobody booked."
            ),
            keep="Your post",
            change=step,
        )
    if reach and clicks == 0 and not done:
        return NextChange(
            kind="change_opening",
            why=f"{_people(reach)} saw it and nobody clicked.",
            keep="Your offer and where you posted it",
            change="The opening line",
        )
    if clicks and done == 0:
        return NextChange(
            kind="check_path",
            why=f"{_people(clicks)} clicked and {words.nobody}.",
            keep="Your post",
            change="Check the link, form or checkout on a phone",
        )
    if done:
        came_in = _amount(done, words.one, words.many)
        return NextChange(
            kind="repeat_with_one_change",
            why=f"It brought in {came_in}." if words.brought_in else f"{came_in}.",
            keep=KEEP_WORKED,
            change=REPEAT_CHANGE,
        )
    return NextChange(
        kind="measure_next_time",
        why=_undecided_why(known, goal, words),
        keep=KEEP_OFFER,
        # Clicks counted as 0 end up here only when reach is unknown, so ask for reach.
        change=COUNT_REACH if clicks == 0 else measure_next,
    )


def view(
    campaign: Campaign,
    document: dict[str, Any],
    *,
    research_live: bool,
    logged: dict[str, dict[str, Any]] | None = None,
    now: datetime | None = None,
) -> CampaignView:
    """The campaign plus its next action and next change, derived from the records it points at."""
    setup_drafts = campaign_drafts(campaign, first_posts(document))
    own_posts = campaign_posts(document, campaign.id)
    drafts = setup_drafts + [p for p in own_posts if p.get("status") != "skipped"]
    if logged is None:
        logged = logged_for(document)
    ids = [_safe_id(p.get("id")) for p in drafts]
    posted = [i for i, post in enumerate(drafts) if _is_posted(post)]
    matched = [
        logged[pid]
        for pid in ids
        if pid in logged and logged[pid].get("campaign_id") in (None, campaign.id)
    ]
    checked_at = research(document).get("market_completed_at")
    counts: dict[str, Any] = {
        "drafts_total": len(drafts),
        "drafts_posted": len(posted),
        "results_logged": len(matched),
        "research_checked_at": checked_at if _when(checked_at) else None,
        "last_result": _last_result(campaign.id, document, matched),
    }
    counts["posts"] = own_posts
    actions = {
        ids[i]: _result_action(campaign, drafts[i], logged.get(ids[i])) for i in posted if ids[i]
    }
    counts["result_actions"] = actions
    # The first posted post still waiting for a result, even while a later one is unposted.
    # Home's Result row uses it, as the weekly email uses `log_link`.
    unlogged = next((i for i in posted if ids[i] not in logged), None)
    counts["log_href"] = _result_href(campaign, drafts[unlogged]) if unlogged is not None else None
    total = len(drafts)
    # The first draft not posted yet: the next action finishes it before any new post.
    waiting = next((i for i, post in enumerate(drafts) if not _is_posted(post)), None)
    # Paused, archived and review-only campaigns propose no change.
    if campaign.status == "active" and campaign.audience_id in audiences(document):
        current = now or datetime.now(UTC)
        history = channel_history(campaign, document, now=current)
        counts["channel_history"] = history
        # History may span related campaigns. Link only posts this card can open,
        # one per channel, after the same waiting period as Home.
        if history and history._missing_posts:
            followups: dict[str, str] = {}
            recent = sorted(
                posted, key=lambda i: _when(drafts[i].get("posted_at")) or _EARLIEST, reverse=True
            )
            for i in recent:
                pid = ids[i]
                if pid not in history._missing_posts or not actions[pid].href:
                    continue
                post = drafts[i]
                channel = post["channel"]
                days = EMAIL_REVIEW_DAYS if channel == "email" else REVIEW_DAYS
                posted_at = _when(post.get("posted_at"))
                if posted_at and posted_at + timedelta(days=days) <= current:
                    followups.setdefault(channel, pid)
            counts["channel_followups"] = followups
        # A shared setup post may already have been credited to a different campaign.
        latest = _latest_posted(
            [
                draft
                for draft, pid in zip(drafts, ids, strict=True)
                if logged.get(pid, {}).get("campaign_id") in (None, campaign.id)
            ]
        )
        result = logged.get(_safe_id(latest.get("id"))) if latest else None
        change = next_change(
            campaign,
            document,
            latest,
            result,
            now=current,
            next_post=drafts[waiting] if waiting is not None else None,
        )
        counts["next_change"] = repeat_suggestion(
            counts["channel_history"],
            campaign,
            latest,
            change,
            onboarding=_dict(document.get("onboarding")),
        )
        if latest and change.kind == "measure_next_time":
            action = actions.get(_safe_id(latest.get("id")))
            if action and action.kind == "update" and result:
                original = result_goal_count(
                    result, post_metric(document, campaign.id, latest)
                ) or primary_count(document.get("onboarding"))
                if original not in decided_counts(result):
                    counts["recheck_href"] = action.href
            # Results can only correct a typed result saved with this post's id. Opening the
            # post again for a legacy or title-matched result would save a second record, so
            # only a post without a result gets this link.
            elif result is None and unlogged is not None and latest is not drafts[unlogged]:
                counts["recheck_href"] = _result_href(campaign, latest)

    if campaign.status != "active":
        label = "Paused" if campaign.status == "paused" else "Archived"
        return CampaignView(
            campaign=campaign, next_action=NextAction(kind="none", label=label), **counts
        )
    if campaign.audience_id not in audiences(document):
        action = NextAction(
            kind="review",
            label="Your research changed. Review this campaign",
            href="/profile#competitors",
        )
        return CampaignView(campaign=campaign, next_action=action, needs_review=True, **counts)
    if not drafts and not own_posts:
        action = NextAction(
            kind="prepare_draft", label="Write the first post", href=_campaign_link(campaign)
        )
        return CampaignView(campaign=campaign, next_action=action, **counts)
    if waiting is not None:
        post, pid = drafts[waiting], ids[waiting]
        channel = _channel_id(post.get("channel"), campaign.channel)
        href = (
            _campaign_link(campaign) + "&" + urlencode({"post": pid})
            if waiting >= len(setup_drafts)
            else _draft_link(pid)
        )
        if channel in PHOTO_CHANNELS and not post.get("photo_url"):
            action = NextAction(
                kind="add_photo",
                label=f"Add a photo to post {waiting + 1}",
                href=href,
                post_id=pid,
            )
        else:
            action = NextAction(
                kind="finish_draft",
                label=f"Finish post {waiting + 1} of {total}",
                href=href,
                post_id=pid,
            )
        return CampaignView(campaign=campaign, next_action=action, **counts)
    unlogged = next((i for i in posted if ids[i] not in logged), None)
    if unlogged is not None:
        post, pid = drafts[unlogged], ids[unlogged]
        action = NextAction(
            kind="log_result",
            label=f"Log how post {unlogged + 1} did",
            href=_result_href(campaign, post),
            post_id=pid,
        )
        return CampaignView(campaign=campaign, next_action=action, **counts)
    action = NextAction(
        kind="next_post", label="Write the next post", href=_campaign_link(campaign)
    )
    # The next post is built from saved research with no live call (Dec 22), so the research
    # flag no longer blocks it.
    return CampaignView(campaign=campaign, next_action=action, **counts)


def safe_view(
    campaign: Campaign,
    document: dict[str, Any],
    *,
    research_live: bool,
    logged: dict[str, dict[str, Any]] | None = None,
    now: datetime | None = None,
) -> CampaignView:
    """`view`, except one campaign whose records don't read never breaks a list or a save."""
    try:
        return view(campaign, document, research_live=research_live, logged=logged, now=now)
    except (ValidationError, ValueError, TypeError, KeyError, AttributeError):
        logger.warning("Showing a campaign without its next step: its records didn't read")
        return CampaignView(
            campaign=campaign, next_action=NextAction(kind="none", label="Reload to see this")
        )


# Where research says an audience is, read as a channel the playbook has cells for (Dec 28: a
# LinkedIn consultant was proposed Instagram). Only explicit names: "Google" alone may mean search,
# not a Business Profile.
_WHERE_CHANNELS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\blinked\s?in\b"), "linkedin"),
    (re.compile(r"(?i)\binstagram\b"), "instagram"),
    (re.compile(r"(?i)\bpinterest\b"), "pinterest"),
    (re.compile(r"(?i)\b(?:newsletters?|substack|e-?mail)\b"), "email"),
    (re.compile(r"(?i)\bgoogle (?:business|maps|reviews?|profile)\b"), "google_business"),
)
# The scan's platform names for a channel Create knows under another id.
_SCANNED_CHANNELS = {"twitter": "x", "newsletter": "email", "substack": "email"}


class ChannelChoice(NamedTuple):
    """A new campaign's channel, where it came from, and whether it is only a guess."""

    channel: str
    source: str
    guess: bool


def _playbook_channels() -> frozenset[str]:
    return frozenset(cell.channel for cell in playbooks.load_cells().values())


def _where_channel(text: str) -> str:
    """The playbook channel `where_they_are` names first, or ""."""
    found = [
        (match.start(), channel)
        for pattern, channel in _WHERE_CHANNELS
        if (match := pattern.search(text)) and channel in _playbook_channels()
    ]
    return min(found)[1] if found else ""


def _scanned_channel(document: dict[str, Any]) -> str:
    """A channel from the seller's own pages (`channels.<platform>` profile entries the seller
    hasn't removed), one the playbook has cells for first."""
    found: list[str] = []
    for entry in _records(_dict(document.get("preferences")).get("memory_entries")):
        key = entry.get("key")
        if entry.get("status") == "dismissed" or not isinstance(key, str):
            continue
        platform = key.removeprefix("channels.") if key.startswith("channels.") else ""
        channel = _channel_id(_SCANNED_CHANNELS.get(platform, platform), "")
        if channel in CHANNELS and channel not in found:
            found.append(channel)
    playable = [channel for channel in found if channel in _playbook_channels()]
    return (playable or found or [""])[0]


def channel_choice(document: dict[str, Any], audience_id: str) -> ChannelChoice:
    """The channel a new campaign for this audience starts on, in order: setup's first posts for
    it, the seller's saved channels, research's main channel (observed, or a guess without a
    page), where research says the audience is, the channels found on the seller's pages. Only
    when none is known, Instagram, marked as a guess so Market can say so (Dec 28)."""
    for post in first_posts(document):
        if _safe_id(post.get("audience_id")) == audience_id:
            channel = _channel_id(post.get("channel"), "")
            if channel in CHANNELS:
                return ChannelChoice(channel, "first_post", False)
    access = _dict(_dict(document.get("preferences")).get("access"))
    saved = access.get("channels")
    for raw in saved if isinstance(saved, list) else []:
        channel = _channel_id(raw, "")
        if channel in CHANNELS:
            return ChannelChoice(channel, "access", False)
    preset = _dict(_dict(research(document).get("presets")).get("main_channel"))
    channel = _channel_id(preset.get("value"), "")
    if channel in CHANNELS:
        guessed = (
            preset.get("guessed") is True
            or preset.get("guess") is True
            or not _http_url(preset.get("source_url"))
        )
        return ChannelChoice(channel, "preset", guessed)
    audience = audiences(document).get(audience_id) or {}
    channel = _where_channel(_text(audience.get("where_they_are"), 1000))
    if channel:
        return ChannelChoice(channel, "audience", False)
    channel = _scanned_channel(document)
    if channel:
        return ChannelChoice(channel, "scan", False)
    return ChannelChoice("instagram", "fallback", True)


def _default_channel(document: dict[str, Any], audience_id: str) -> str:
    return channel_choice(document, audience_id).channel


def _default_minutes(document: dict[str, Any]) -> int:
    access = _dict(_dict(document.get("preferences")).get("access"))
    minutes = access.get("minutes_per_week")
    if isinstance(minutes, int) and not isinstance(minutes, bool):
        return max(10, min(600, minutes))
    return 30


def _fits(raw: list[Any]) -> bool:
    return len(json.dumps(raw, separators=(",", ":"), default=str)) <= CAMPAIGNS_BYTE_BUDGET


def create(
    document: dict[str, Any], body: CampaignCreateRequest, *, now: datetime | None = None
) -> tuple[dict[str, Any], Campaign, bool]:
    """Add a campaign for one research audience; a retry or a duplicate returns the existing one.

    Returns (document, campaign, created). `document` is a new dict when created.
    """
    existing = campaigns(document)
    for campaign in existing:
        if campaign.request_id == body.request_id:
            return document, campaign, False
    audience = audiences(document).get(body.audience_id)
    if audience is None:
        raise CampaignError(404, "We couldn't find that audience. Reload and try again.")
    channel = body.channel or _default_channel(document, body.audience_id)
    for campaign in existing:
        if (
            campaign.status == "active"
            and campaign.audience_id == body.audience_id
            and campaign.channel == channel
        ):
            return document, campaign, False
    if sum(1 for c in existing if c.status != "archived") >= MAX_OPEN_CAMPAIGNS:
        raise CampaignError(
            409, f"You have {MAX_OPEN_CAMPAIGNS} campaigns open. Archive one to start another."
        )
    if len(_records(document.get("campaigns"))) >= MAX_STORED_CAMPAIGNS:
        raise CampaignError(409, "You have too many campaigns saved to start another.")

    raw_goal = _dict(document.get("onboarding")).get("goal")
    goal = body.goal or (
        raw_goal if isinstance(raw_goal, str) and raw_goal in GOALS else "audience"
    )
    offer = _dict(research(document).get("offer"))
    stamp = _now(now)
    draft_ids = [
        _safe_id(p.get("id"))
        for p in first_posts(document)
        if _safe_id(p.get("audience_id")) == body.audience_id
    ][:MAX_DRAFTS]
    campaign = Campaign(
        id="cmp_" + secrets.token_hex(6),
        audience_id=body.audience_id,
        audience_name=_text(audience.get("name"), 160),
        offer_ref=(body.offer_ref or _text(offer.get("title"), 200))[:200],
        channel=channel,
        goal=goal,
        weekly_minutes=body.weekly_minutes or _default_minutes(document),
        draft_ids=draft_ids,
        status="active",
        request_id=body.request_id,
        research_rev=_text(research(document).get("market_completed_at"), 64),
        created_at=stamp,
        updated_at=stamp,
    )
    raw = list(document.get("campaigns")) if isinstance(document.get("campaigns"), list) else []
    raw.append(campaign.model_dump(mode="json"))
    if not _fits(raw):
        raise CampaignError(409, FULL)
    return {**document, "campaigns": raw}, campaign, True


def update(
    document: dict[str, Any],
    campaign_id: str,
    body: CampaignUpdateRequest,
    *,
    now: datetime | None = None,
) -> tuple[dict[str, Any], Campaign, bool]:
    """Change a campaign's status, channel, goal or weekly minutes. Drafts are never touched.

    Returns (document, campaign, changed).
    """
    raw = list(document.get("campaigns")) if isinstance(document.get("campaigns"), list) else []
    for index, entry in enumerate(raw):
        if not isinstance(entry, dict) or entry.get("id") != campaign_id:
            continue
        try:
            campaign = Campaign.model_validate(entry)
        except ValidationError as err:
            raise CampaignError(409, "This campaign can't be changed here. Reload.") from err
        changes = body.model_dump(
            exclude_none=True, include={"status", "channel", "goal", "weekly_minutes"}
        )
        if all(getattr(campaign, key) == value for key, value in changes.items()):
            return document, campaign, False
        if changes.get("status") in {"active", "paused"} and campaign.status == "archived":
            open_count = sum(1 for c in campaigns(document) if c.status != "archived")
            if open_count >= MAX_OPEN_CAMPAIGNS:
                raise CampaignError(
                    409,
                    f"You have {MAX_OPEN_CAMPAIGNS} campaigns open. "
                    "Archive one to reopen this one.",
                )
        # One active campaign per audience and channel, also after a resume or a channel change.
        status = changes.get("status", campaign.status)
        channel = changes.get("channel", campaign.channel)
        if status == "active" and {"status", "channel"} & changes.keys():
            for other in campaigns(document):
                if (
                    other.id != campaign.id
                    and other.status == "active"
                    and other.audience_id == campaign.audience_id
                    and other.channel == channel
                ):
                    raise CampaignError(
                        409,
                        "You already have an active campaign for this audience on that channel. "
                        "Pause it first.",
                    )
        updated = campaign.model_copy(update={**changes, "updated_at": _now(now)})
        raw[index] = {**entry, **updated.model_dump(mode="json")}
        return {**document, "campaigns": raw}, updated, True
    raise CampaignError(404, "We couldn't find that campaign. Reload and try again.")


def known_post_id(document: dict[str, Any], post_id: str | None) -> str | None:
    """A results link's `post` id, kept only when it names one of the owner's posts."""
    if not post_id:
        return None
    return (
        post_id
        if any(
            _safe_id(p.get("id")) == post_id
            for p in first_posts(document) + campaign_posts(document) + starter_posts(document)
        )
        else None
    )


def post_belongs(document: dict[str, Any], campaign_id: str, post_id: str) -> bool:
    """The post is one of the named campaign's: a setup draft it links or its own post."""
    campaign = next((c for c in campaigns(document) if c.id == campaign_id), None)
    if campaign is None:
        return False
    drafts = campaign_drafts(campaign, first_posts(document)) + campaign_posts(
        document, campaign_id
    )
    return any(_safe_id(p.get("id")) == post_id for p in drafts)


def known_campaign_id(document: dict[str, Any], campaign_id: str | None) -> str | None:
    if not campaign_id:
        return None
    return campaign_id if any(c.id == campaign_id for c in campaigns(document)) else None


def is_venue_host(host: str) -> bool:
    """A host where sellers share posts (a social network, forum, event or chat site), with its
    subdomains: never where buyers act."""
    name = host.strip().lower().rstrip(".")
    name = name[4:] if name.startswith("www.") else name
    return any(name == venue or name.endswith("." + venue) for venue in VENUE_HOSTS)


def _page(url: str) -> tuple[str, str, str]:
    """Compare clean addresses without the scheme, www, default port or trailing slash."""
    parts = urlsplit(url)
    netloc = (parts.hostname or "").removeprefix("www.")
    if parts.port is not None and parts.port != (443 if parts.scheme == "https" else 80):
        netloc += f":{parts.port}"
    # Browsers resolve dot segments, including encoded dots. Keep other escapes and
    # interior empty segments intact, since those can refer to different pages.
    path: list[str] = []
    for segment in parts.path.removeprefix("/").split("/"):
        dots = segment.lower().replace("%2e", ".")
        if dots == "..":
            if path:
                path.pop()
        elif dots != ".":
            path.append(segment)
    return netloc, ("/" + "/".join(path)).rstrip("/"), parts.query


def _places_to_share(document: dict[str, Any]) -> set[tuple[str, str, str]]:
    """Every place the seller saved on any campaign (a community, event or submission page),
    whatever its eligibility, as pages."""
    found: set[tuple[str, str, str]] = set()
    for campaign in campaigns(document):
        for place in campaign.destinations:
            try:
                found.add(_page(clean_destination_url(place.url)))
            except CampaignError:
                continue
    return found


def _clean_url(raw: Any, *, seller: bool = False) -> str | None:
    """A clean public address, or None when it doesn't clean."""
    if not isinstance(raw, str):
        return None
    try:
        return clean_seller_url(raw) if seller else clean_destination_url(raw)
    except CampaignError:
        return None


def _buyer_url(raw: Any, places: set[tuple[str, str, str]]) -> str | None:
    """A link we pick for buyers: a clean public address, or None. An address that doesn't clean,
    a saved place to share or an address on a venue host is never one."""
    url = _clean_url(raw)
    if url is None:
        return None
    if is_venue_host(urlsplit(url).hostname or "") or _page(url) in places:
        return None
    return url


# ---------- what a campaign draft says (Dec 28: posts, not research notes) ----------

# The two-seller eval (MAKE_IT_REAL_DEC28.md, fixes 3 and 4): drafts pasted the audience's
# `what_to_make` (an instruction to us), `why_they_buy` (third person) and the offer's bullets
# (fragments) into posts, and setup's suggestions were used only once those ran out, which
# never happened. A draft is now built step by step from setup's suggestion for the step, else
# one line in the seller's own words, else the step's ask. Research is the evidence beside it.
MAX_EVIDENCE = 8
EVIDENCE_CHARS = 160
CAPTION_CHARS = 1200  # what `CampaignPostUpdateRequest` takes back from Create
OPENING_CHARS = 180
# Profile entries for the seller's items, services and books (`seller_memory`).
OWN_ITEM_KEYS = ("offer.item.", "services.", "books.")
# Profile entries that are our reading or a sample, never the seller's own words.
_NOT_OWN_SOURCES = frozenset({"setup_run", "sample_snapshot", "feedback_suggestion"})
# Which of the seller's own lines a structure step can take, read from the reviewers' words
# for the step (data/playbooks). A step that needs a quote, proof, result or price never takes
# one; nor does one that needs a new idea (a belief, a problem, a question, where a piece lives),
# which waits for the seller's ask. tests/test_real_drafts.py lists every reviewed step.
_OWN_NEVER = re.compile(r"(?i)\b(?:quotes?|quoted|excerpts?|proof|results?|prices?|shipping)\b")
_OWN_SLOTS: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    (re.compile(r"(?i)^\s*subject\b|\bwhat it is\b"), ("title",)),
    (re.compile(r"(?i)\bwhat the service is\b"), ("detail", "title")),
    (
        re.compile(
            r"(?i)\bconcrete detail\b|\bthe detail\b|^\s*preheader\b"
            r"|^\s*description\b.*\b(?:size|material)\b"
        ),
        ("detail",),
    ),
    (
        re.compile(
            r"(?i)\bpersonal opener\b|\bwhere the idea came from\b|\bwhy the author wrote\b"
            r"|\babout making it\b|\bwhy it matters to the maker\b"
        ),
        ("story",),
    ),
)
# Without a playbook cell there are no steps: an opening, then up to two caption lines.
_FREE_SLOTS: tuple[tuple[str, ...], ...] = (("title", "story"), ("detail",), ("story",))
_THIRD_PERSON = re.compile(
    r"(?i)\b(?:he|she|they|him|her|them|his|hers|their|theirs|himself|herself|themselves)\b"
)
_FIRST_PERSON = re.compile(r"(?i)\b(?:i|me|my|mine|myself|we|us|our|ours|ourselves)\b")
_WEB_ADDRESS = re.compile(
    r"(?i)\bhttps?://|\bwww\.|\b[a-z0-9-]+\.(?:com|net|org|io|co|shop|store|art|studio|app)\b"
)
_SENTENCE_END = re.compile(r"[.!?](?=\s|$)")
_SEARCH_WORD = re.compile(r"[^\W\d_]{3,}")


class _OwnLine(NamedTuple):
    """One line in the seller's own words, from one accepted profile entry."""

    id: str  # "<entry id>:<kind>"; a shorter form of the same words keeps the id
    kind: str  # title, detail or story
    text: str
    source_url: str


class _Line(NamedTuple):
    text: str
    source: str  # suggestion, own_words or ask
    ref: str = ""  # the suggestion's or the own line's id
    evidence: tuple[dict[str, str], ...] = ()


class _Used(NamedTuple):
    """What earlier posts for this audience and offer already said."""

    keys: set[str]
    suggestion_ids: set[str]
    own_ids: set[str]


def _one_line(value: Any) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def _line_key(text: Any) -> str:
    """A line compared the way a reader would: case, spacing and closing punctuation aside."""
    return _norm(text).rstrip(" .!?;:,")


def _first_sentence(text: str) -> str:
    match = _SENTENCE_END.search(text)
    return text[: match.end()] if match else text


def _clip(text: str, limit: int) -> str:
    """Evidence shown beside a draft: whole words, marked when cut."""
    if len(text) <= limit:
        return text
    cut = text[: limit - 3].rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:") + "..."


def _own_entry(entry: dict[str, Any]) -> bool:
    """An accepted profile entry in the seller's own words: read from their pages or typed by
    them, never our reading of them."""
    return (
        entry.get("status") == "accepted"
        and entry.get("kind") != "interpretation"
        and entry.get("source") not in _NOT_OWN_SOURCES
    )


def _offer_names(document: dict[str, Any], offer: str) -> list[str]:
    """The campaign's offer, plus the saved offer's other name when it is the same offer: the
    scanned name and, from Dec 28, our paraphrase of it (`reading`)."""
    saved = _dict(research(document).get("offer"))
    names = [_text(saved.get("title"), 200), _text(saved.get("reading"), 200)]
    found = [offer]
    if offer in names:
        found += [name for name in names if name and name not in found]
    return found


def _names_match(name: str, want: str) -> bool:
    """The same name, or one name holding the other as whole words (a size or price after it)."""
    if not name or not want:
        return False
    if name == want:
        return True
    short, long = sorted((name, want), key=len)
    return (
        len(short) >= 8 and re.search(r"(?<!\w)" + re.escape(short) + r"(?!\w)", long) is not None
    )


def _offer_entry(document: dict[str, Any], offer: str) -> dict[str, Any] | None:
    """The accepted item, service or book entry that names this offer. Another item's words never
    go into this offer's post."""
    entries = [
        e
        for e in _records(_dict(document.get("preferences")).get("memory_entries"))
        if isinstance(e.get("key"), str) and e["key"].startswith(OWN_ITEM_KEYS) and _own_entry(e)
    ]
    for want in (_line_key(name) for name in _offer_names(document, offer)):
        named = [(e, _line_key(e.get("title") or e.get("value"))) for e in entries]
        found = next((e for e, name in named if name == want), None) or next(
            (e for e, name in named if _names_match(name, want)), None
        )
        if found:
            return found
    return None


def _safe_own(line: _OwnLine) -> bool:
    """A line we may post as the seller: one line, no web address (a caption's link isn't
    clickable, and the post carries its own) or brackets (those are asks). A description or a
    story never speaks of anyone as he, she or they, and a story is in the first person."""
    text = line.text
    if not text or _WEB_ADDRESS.search(text) or "[" in text or "]" in text:
        return False
    if line.kind == "title":
        return len(text) >= 3
    if len(text.split()) < 4 or _THIRD_PERSON.search(text):
        return False
    return line.kind != "story" or _FIRST_PERSON.search(text) is not None


def own_lines(document: dict[str, Any], offer: str) -> list[_OwnLine]:
    """The seller's own words a draft for this offer may use: the offer's title and description
    from its accepted profile entry, then the About story's first sentence. A description too long
    for a step offers its first sentence too, under the same id."""
    found: list[_OwnLine] = []
    item = _offer_entry(document, offer)
    if item:
        entry_id = _text(item.get("id"), 100) or _text(item.get("key"), 80)
        url = _http_url(item.get("url")) or _http_url(item.get("source_url")) or ""
        found.append(_OwnLine(f"{entry_id}:title", "title", _one_line(item.get("title")), url))
        description = _one_line(_dict(item.get("data")).get("description"))
        for text in dict.fromkeys((description, _first_sentence(description))):
            found.append(_OwnLine(f"{entry_id}:detail", "detail", text, url))
    about = next(
        (
            e
            for e in _records(_dict(document.get("preferences")).get("memory_entries"))
            if e.get("key") == "story.about" and _own_entry(e)
        ),
        None,
    )
    if about:
        entry_id = _text(about.get("id"), 100) or "story.about"
        url = _http_url(about.get("url")) or _http_url(about.get("source_url")) or ""
        story = _first_sentence(_one_line(about.get("value")))
        found.append(_OwnLine(f"{entry_id}:story", "story", story, url))
    # An old profile may mark an inferred description as accepted. It must
    # not reintroduce the same promise after its saved suggestion was dropped.
    statements = "\n".join(
        post_suggestions.statement_facts(
            [item, about],
            offer_title=_text(item.get("title") or item.get("value"), 200) if item else None,
        )
    )
    return [
        line
        for line in found
        if _safe_own(line) and not post_suggestions.unsupported_absolute(line.text, statements)
    ]


def step_kinds(step: str) -> tuple[str, ...]:
    """The kinds of the seller's own lines a structure step takes, from the step's words."""
    if _OWN_NEVER.search(step):
        return ()
    return next((kinds for pattern, kinds in _OWN_SLOTS if pattern.search(step)), ())


def _used_lines(posts: Iterable[dict[str, Any]], document: dict[str, Any]) -> _Used:
    """Every line earlier posts said, as first written and as they read now (a seller's edits
    included), and the suggestions and own lines they used, by id. Asks may repeat."""
    stored = {s["id"]: s["text"] for s in post_suggestions.stored(document)}
    keys: set[str] = set()
    suggestion_ids: set[str] = set()
    own_ids: set[str] = set()
    for post in posts:
        generated = _dict(post.get("generated"))
        texts = [post.get("hook"), post.get("caption"), post.get("opened_with")]
        texts += [generated.get("hook"), generated.get("caption")]
        for ref in (
            post.get("suggestion_ids") if isinstance(post.get("suggestion_ids"), list) else []
        ):
            if isinstance(ref, str):
                suggestion_ids.add(ref)
                texts.append(stored.get(ref))
        for ref in post.get("own_word_ids") if isinstance(post.get("own_word_ids"), list) else []:
            if isinstance(ref, str):
                own_ids.add(ref)
        for text in texts:
            for line in text.splitlines() if isinstance(text, str) else []:
                if line.strip() and not line.strip().startswith("["):
                    keys.add(_line_key(line))
    return _Used(keys, suggestion_ids, own_ids)


def _site_url_key(value: Any) -> str:
    """Host-and-path key matching http(s) and www variants of the same watched site."""
    url = _http_url(value)
    if not url:
        return ""
    norm = normalize_competitor_url(url)
    if not norm:
        return ""
    parts = urlsplit(norm)
    host = (parts.hostname or "").lower().removeprefix("www.")
    if not host:
        return ""
    port = f":{parts.port}" if parts.port not in (None, 80, 443) else ""
    path = parts.path.rstrip("/").lower()
    return f"{host}{port}{path}"


def _watched_sites_by_url(document: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Active watched sites keyed by normalized URL, preferring preferences over onboarding."""
    prefs = document.get("preferences") if isinstance(document.get("preferences"), dict) else {}
    onboarding = document.get("onboarding") if isinstance(document.get("onboarding"), dict) else {}
    by_url: dict[str, dict[str, Any]] = {}
    for source in (prefs.get("competitor_entries"), onboarding.get("competitors")):
        for entry in _records(source):
            if entry.get("selected") is False:
                continue
            key = _site_url_key(entry.get("url"))
            if not key:
                continue
            existing = by_url.get(key)
            if existing is None or (
                not _text(existing.get("name"), 140) and _text(entry.get("name"), 140)
            ):
                by_url[key] = entry
    return by_url


def _competitors(document: dict[str, Any], item: dict[str, Any]) -> tuple[dict[str, str], ...]:
    """The similar businesses or watched sites a suggestion drew on (`inspired_by`)."""
    verified_similar = [
        s
        for s in _records(research(document).get("similar_businesses"))
        if s.get("verified") is not False
    ]
    sites_by_id = {_text(s.get("id"), 120): s for s in verified_similar if _text(s.get("id"), 120)}
    sites_by_url: dict[str, dict[str, Any]] = {}
    for s in verified_similar:
        key = _site_url_key(s.get("url"))
        if key:
            sites_by_url.setdefault(key, s)
    for key, watched in _watched_sites_by_url(document).items():
        sites_by_url.setdefault(key, watched)

    found: list[dict[str, str]] = []
    seen: set[str] = set()
    refs = item.get("inspired_by") if isinstance(item.get("inspired_by"), list) else []
    for ref in refs[:3]:
        if not isinstance(ref, str):
            continue
        site = sites_by_id.get(ref)
        if site is None:
            key = _site_url_key(ref)
            site = sites_by_url.get(key) if key else None
        if not site:
            continue
        url = _http_url(site.get("url"))
        host = (urlsplit(url).hostname or "").lower().removeprefix("www.") if url else ""
        name = _text(site.get("name"), 140) or _text(site.get("domain"), 140) or host
        if not name:
            continue
        dedupe_key = _site_url_key(url) if url else name.casefold()
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        found.append({"kind": "competitor", "text": name, **({"source_url": url} if url else {})})
    return tuple(found)


def _repeats(text: str, taken: _Used) -> bool:
    """Also catch a line kept inside an edit or cut to the old opening limit."""
    for form in {_line_key(text), _line_key(text[:OPENING_CHARS])}:
        if not form:
            continue
        pattern = re.compile(r"(?<!\w)" + re.escape(form) + r"(?!\w)")
        if any(pattern.search(words) for words in taken.keys):
            return True
    return False


def _place(candidates: Iterable[_OwnLine], limit: int, taken: _Used) -> _OwnLine | None:
    """The first own line that fits `limit` and that no earlier post or line used."""
    return next(
        (
            line
            for line in candidates
            if len(line.text) <= limit
            and line.id not in taken.own_ids
            and not _repeats(line.text, taken)
        ),
        None,
    )


def _take(taken: _Used, line: _Line) -> None:
    taken.keys.add(_line_key(line.text))
    (taken.suggestion_ids if line.source == "suggestion" else taken.own_ids).add(line.ref)


def _own(line: _OwnLine) -> _Line:
    fact = {
        "kind": "fact",
        "text": line.text,
        **({"source_url": line.source_url} if line.source_url else {}),
    }
    return _Line(line.text, "own_words", line.id, (fact,))


def draft_lines(
    document: dict[str, Any],
    cell: playbooks.PlaybookCell | None,
    structure: playbooks.PlaybookStructure | None,
    suggested: dict[int, dict[str, Any] | list[dict[str, Any]]],
    own: list[_OwnLine],
    used: _Used,
) -> list[_Line]:
    """A draft's lines, the opening first, with no model call. Each fillable step of the
    structure (all but the last, the call to action the draft carries itself) is setup's
    suggestion for it, else a line in the seller's own words that fits the step, else the step's
    ask in brackets. No suggestion or own line an earlier post for this audience and offer used
    (by id, or the same words) comes back, so a revisit gets what is left or the asks. Without a
    cell: up to three of the seller's own lines and no asks."""
    taken = _Used(set(used.keys), set(used.suggestion_ids), set(used.own_ids))
    lines: list[_Line] = []
    if cell is None or structure is None:
        for kinds in _FREE_SLOTS:
            limit = OPENING_CHARS if not lines else post_suggestions.LINE_MAX
            placed = _place((o for k in kinds for o in own if o.kind == k), limit, taken)
            if placed:
                lines.append(_own(placed))
                _take(taken, lines[-1])
        return lines
    # An old setup run can have saved a research note as a suggestion.
    # Short facts may inform a sentence, but never become the whole sentence.
    saved = research(document)
    notes = {
        _line_key(audience.get(field))
        for audience in _records(saved.get("audiences"))
        for field in ("why_they_buy", "what_to_make")
    }
    bullets = _dict(saved.get("offer")).get("bullets")
    if isinstance(bullets, list):
        notes.update(_line_key(b.get("text") if isinstance(b, dict) else b) for b in bullets)
    raw_voice = document.get("voice_profile")
    voice_profile = None
    if isinstance(raw_voice, dict) and raw_voice:
        from src.models.voice import VoiceProfile

        try:
            voice_profile = VoiceProfile.model_validate(raw_voice)
        except ValidationError:
            voice_profile = None
    for step, ask in enumerate(structure.asks[:-1]):
        limit = min(
            post_suggestions.step_limit(cell, structure, step),
            OPENING_CHARS if step == 0 else CAPTION_CHARS,
        )
        line: _Line | None = None
        raw_entry = suggested.get(step)
        candidates = (
            raw_entry
            if isinstance(raw_entry, list)
            else ([raw_entry] if isinstance(raw_entry, dict) else [])
        )
        for item in candidates:
            if not isinstance(item, dict):
                continue
            text = _one_line(item.get("text"))
            voice_blocked = False
            if text and voice_profile is not None:
                has_voice_constraints = bool(
                    voice_profile.rules
                    or voice_profile.words_to_avoid
                    or voice_profile.phrases_to_avoid
                    or voice_profile.field_sources.get("uses_emojis") == "seller"
                    or voice_profile.field_sources.get("uses_hashtags") == "seller"
                )
                if has_voice_constraints:
                    from src.services import voice_fit

                    rewritten, violations = voice_fit.apply_mechanical_rules(text, voice_profile)
                    if any(
                        v.startswith(("avoid_word:", "avoid_phrase:", "ban_rule:"))
                        for v in violations
                    ):
                        voice_blocked = True
                    elif rewritten:
                        text = _one_line(rewritten)
            if (
                not voice_blocked
                and text
                and len(text) <= limit
                and item.get("id") not in taken.suggestion_ids
                and _line_key(text) not in notes
                and (not _THIRD_PERSON.search(text) or _FIRST_PERSON.search(text))
                and not _WEB_ADDRESS.search(text)
                and not _repeats(text, taken)
                and "[" not in text
                and "]" not in text
            ):
                line = _Line(text, "suggestion", item["id"], _competitors(document, item))
                break
        if line is None:
            kinds = step_kinds(structure.steps[step])
            placed = _place((o for k in kinds for o in own if o.kind == k), limit, taken)
            if placed:
                line = _own(placed)
        if line is None:
            lines.append(_Line(f"[{ask.strip()}]", "ask"))
        else:
            lines.append(line)
            _take(taken, line)
    # A caption Create can save back: never cut inside a line.
    while len("\n\n".join(line.text for line in lines[1:])) > CAPTION_CHARS:
        lines.pop()
    return lines


def _combined(sources: list[str]) -> str:
    """One source for a caption's lines: a suggestion if any, else the seller's own words, else
    an ask, else none."""
    return next((s for s in ("suggestion", "own_words", "ask") if s in sources), "none")


def draft_evidence(
    document: dict[str, Any],
    audience: dict[str, Any],
    lines: list[_Line],
    offer_bullets: list[Any],
) -> list[dict[str, str]]:
    """What a draft rests on, for Create to show beside it (Dec 28): the page each own line came
    from and the similar businesses a suggestion drew on, then the offer page's facts, why the
    audience buys, the buyer searches closest to the draft's words, and research's idea for the
    audience. Research's words are evidence here and never post text."""
    found: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, raw: Any, url: Any = None) -> None:
        text = _clip(_one_line(raw), EVIDENCE_CHARS)
        key = (kind, _line_key(text))
        if text and key not in seen and len(found) < MAX_EVIDENCE:
            seen.add(key)
            link = _http_url(url)
            found.append({"kind": kind, "text": text, **({"source_url": link} if link else {})})

    for line in lines:
        for item in line.evidence:
            add(item["kind"], item["text"], item.get("source_url"))
    for bullet in offer_bullets:
        if isinstance(bullet, dict):
            add("reading", bullet.get("text"), bullet.get("source_url"))
        else:
            add("reading", bullet)
    page = audience.get("source_url")
    add("audience", audience.get("why_they_buy"), page)
    said = {
        w.casefold()
        for line in lines
        if line.source != "ask"
        for w in _SEARCH_WORD.findall(line.text)
    }
    searches = [
        _text(s.get("phrase"), 200)
        for s in _records(research(document).get("buyer_searches"))
        if _text(s.get("phrase"), 200)
    ]
    ranked = sorted(
        enumerate(searches),
        key=lambda pair: (
            -len(said & {w.casefold() for w in _SEARCH_WORD.findall(pair[1])}),
            pair[0],
        ),
    )
    for _, phrase in ranked[:2]:
        add("buyer_search", phrase)
    add("audience", audience.get("what_to_make"), page)
    return found


def create_post(
    document: dict[str, Any], campaign_id: str, request_id: str, *, now: datetime | None = None
) -> tuple[dict[str, Any], dict[str, Any], bool]:
    """Make one bounded draft with no model call: the next structure of the matching playbook cell
    (`choose_structure`), its lines from setup's suggestions, the seller's own words and the asks
    (`draft_lines`), and what it rests on (`draft_evidence`)."""
    campaign = next((c for c in campaigns(document) if c.id == campaign_id), None)
    if campaign is None:
        raise CampaignError(404, "We couldn't find that campaign. Reload and try again.")
    old = campaign_posts(document)
    for post in old:
        if post.get("campaign_id") == campaign_id and post.get("request_id") == request_id:
            return document, post, False
    if campaign.status != "active":
        raise CampaignError(409, "Open this campaign before writing a post.")
    audience = audiences(document).get(campaign.audience_id)
    if audience is None:
        raise CampaignError(409, "We couldn't find this audience. Review the campaign.")
    if len(campaign_posts(document, campaign_id)) >= MAX_POSTS_PER_CAMPAIGN:
        raise CampaignError(409, "This campaign has all the posts it can hold.")
    if len(old) >= MAX_CAMPAIGN_POSTS:
        raise CampaignError(409, "Your saved campaign posts are full.")
    kind = _text(_dict(document.get("onboarding")).get("creator_kind"), 40)
    cell = playbooks.find_cell(campaign.channel, campaign.goal, kind)
    if cell and (cell.channel != campaign.channel or cell.goal != campaign.goal):
        cell = None
    structure, revisit, reason, angle = choose_structure(document, campaign, cell, now=now)
    offer = campaign.offer_ref
    saved_offer = _dict(research(document).get("offer"))
    saved_names = {_text(saved_offer.get(k), 200) for k in ("title", "reading")} - {""}
    same_offer = offer in saved_names
    bullets = saved_offer.get("bullets") if same_offer else None
    # Every campaign post for this audience and offer (a second campaign on another channel uses
    # the same seller's words) and the setup drafts this campaign started with: no line they
    # said comes back.
    names = _offer_names(document, offer)
    earlier = [
        p
        for p in campaign_posts(document)
        if p.get("audience_id") == campaign.audience_id and p.get("offer_ref") in names
    ]
    used = _used_lines(earlier + campaign_drafts(campaign, first_posts(document)), document)
    # Setup's checked suggestions (Dec 27), only for this audience, offer, channel, cell and
    # structure. They come first (Dec 28): before, saved facts always came first and no draft
    # ever reached one.
    suggested: dict[int, list[dict[str, Any]]] = {}
    seen_sug_ids: set[str] = set()
    for name in names:
        found = post_suggestions.for_draft_candidates(
            document,
            audience_id=campaign.audience_id,
            offer_ref=name,
            channel=campaign.channel,
            cell_id=cell.id if cell else None,
            structure_id=structure.id if structure else None,
        )
        for step, items in found.items():
            bucket = suggested.setdefault(step, [])
            for item in items:
                sid = str(item.get("id") or "")
                if sid and sid in seen_sug_ids:
                    continue
                if sid:
                    seen_sug_ids.add(sid)
                bucket.append(item)
    lines = draft_lines(document, cell, structure, suggested, own_lines(document, offer), used)
    hook = lines[0].text if lines else ""
    caption = "\n\n".join(line.text for line in lines[1:])
    sources = [line.source for line in lines]
    evidence = draft_evidence(
        document, audience, lines, bullets if isinstance(bullets, list) else []
    )
    # The cell's default call to action only: the others hold only when a fact we may not have
    # is true ("DM me to order or ask about commissions", "Call now"), and one is advice to the
    # seller rather than words to post (Dec 23).
    cta = playbooks.default_cta(cell).text if cell else ""
    # The reviewed cells name the offer as [item] (a pin) or [book] (an author's cells).
    for placeholder in ("item", "book", "product", "service", "offer", "title"):
        cta = cta.replace(f"[{placeholder}]", offer)
    previous = campaign_drafts(campaign, first_posts(document)) + campaign_posts(
        document, campaign_id
    )
    posted = [p for p in previous if _is_posted(p)]
    # The link of the post that went out last (by posted_at; stored order breaks ties), not
    # the last one in the list: a post brought back and posted later is the newer one.
    latest = (
        max(
            enumerate(posted),
            key=lambda pair: (_when(pair[1].get("posted_at")) or _EARLIEST, pair[0]),
        )[1]
        if posted
        else None
    )

    # The buyer's link: where the last post sent buyers, the offer's own page, else a saved shop
    # link; the page where an audience was seen is never a candidate. A link the seller set
    # themselves is carried over as is, a social or community page included (Dec 26, Nav: a typed
    # link is always kept; sellers whose buyers order by Instagram DM or WhatsApp need it). A link
    # we pick is never a place to share (Dec 22 growth review), whichever of these it comes
    # through (Dec 23): a place the seller saved on any campaign (a community, event or submission
    # page, whatever its eligibility) or an address on a venue host such as instagram.com or
    # meetup.com.
    def buyer_link(post: dict[str, Any]) -> tuple[Any, str]:
        """The link `post` sent buyers to, and its source on the next draft."""
        if post.get("campaign_id"):
            source = post.get("destination_source")
            if source == "seller":
                return post.get("destination_url"), "seller"
            link = post.get("destination_url") if source in BUYER_LINK_SOURCES else None
            return link, "previous_post"
        return post.get("offer_source_url"), "previous_post"

    places = _places_to_share(document)
    shops = _dict(document.get("onboarding")).get("shop_urls")
    shops = shops[:MAX_SHOP_LINKS] if isinstance(shops, list) else []
    destination = ""
    destination_source = "none"
    for candidate, source in (
        buyer_link(latest) if latest else (None, "previous_post"),
        (saved_offer.get("source_url") if same_offer else None, "offer"),
        *((shop, "shop") for shop in shops),
    ):
        link = (
            _clean_url(candidate, seller=True)
            if source == "seller"
            else _buyer_url(candidate, places)
        )
        if link:
            destination, destination_source = link, source
            break
    photo = next(
        (
            p.get("photo_url")
            for p in reversed(previous)
            if p.get("offer_ref") == offer and p.get("photo_url")
        ),
        None,
    )
    suggested_by_id = {
        str(item["id"]): item
        for items in suggested.values()
        for item in items
        if isinstance(item, dict) and item.get("id")
    }
    post = {
        "id": "cpost_" + secrets.token_hex(6),
        "campaign_id": campaign_id,
        "request_id": request_id,
        "audience_id": campaign.audience_id,
        "offer_ref": offer,
        "channel": campaign.channel,
        "goal": campaign.goal,
        "format": cell.format if cell else "",
        "source": "playbook",
        "cell_match": ("exact" if kind in cell.kinds else "other_kind") if cell else "none",
        "cell_id": cell.id if cell else None,
        "cell_version": cell.version if cell else None,
        "structure_id": structure.id if structure else None,
        "angle": angle,
        "creator_kind": kind if kind in ("art", "books", "services", "mix", "creator") else None,
        "structure_name": structure.name if structure else "",
        "structure_steps": structure.steps if structure else [],
        # What Create's guide lists for the seller, one per step (playbook v2, Dec 27). The
        # prompts in brackets come from these too; posts made before then carry only the steps.
        "structure_asks": structure.asks if structure else [],
        "revisit": revisit,
        "hook": hook,
        "caption": caption,
        "cta": cta[:220],
        # The words as first written (Dec 28). A PATCH never changes them, so "posted" can
        # measure the seller's rewrite (`edited_share`) and later drafts know what was said.
        "generated": {"hook": hook, "caption": caption, "cta": cta[:220]},
        # Where each line came from, the opening first (Dec 28): `suggestion`, `own_words` or
        # `ask`. `hook_source` and `caption_source` sum them up, `none` when empty; a post made
        # before Dec 28 may say `fact`. Not editable; Create says when we suggested words.
        "hook_source": sources[0] if sources else "none",
        "caption_source": _combined(sources[1:]),
        "line_sources": sources,
        "suggestion_ids": [line.ref for line in lines if line.source == "suggestion"],
        # A new setup can replace suggestions. Keep only the presence of a citation
        # for lines actually used, so the aggregate stays accurate after a rerun.
        "inspired_by_competitor": any(
            line.source == "suggestion"
            and isinstance((item := suggested_by_id.get(line.ref, {})).get("inspired_by"), list)
            and any(_safe_id(ref) or _http_url(ref) for ref in item["inspired_by"])
            for line in lines
        ),
        "own_word_ids": [line.ref for line in lines if line.source == "own_words"],
        # What the draft rests on, for Create to show beside it: `{kind, text, source_url?}`,
        # kind `fact`, `reading`, `buyer_search`, `audience` or `competitor`.
        "evidence": evidence,
        # Why this structure, in one plain sentence from this campaign's own posts.
        "angle_reason": reason,
        "destination_url": destination,
        "destination_source": destination_source,
        "photo_url": photo,
        "photo_source": "previous_post" if photo else "none",
        "status": "draft",
        "created_at": _now(now),
        "posted_at": None,
    }
    raw = (
        list(document.get("campaign_posts"))
        if isinstance(document.get("campaign_posts"), list)
        else []
    )
    raw.append(post)
    if len(json.dumps(raw, separators=(",", ":"), ensure_ascii=False).encode()) > POSTS_BYTE_BUDGET:
        raise CampaignError(409, "Your saved campaign posts are full.")
    return {**document, "campaign_posts": raw}, post, True


# What a PATCH may change on a campaign post (`CampaignPostUpdateRequest`).
EDITABLE = frozenset(
    {
        "hook",
        "caption",
        "cta",
        "destination_url",
        "destination_source",
        "photo_url",
        "status",
        "skip_reason",
    }
)
SKIP_REASONS = frozenset(SkipReason.__args__)  # type: ignore[attr-defined]
# JavaScript's `\s`, which `computeEditedShare` in today.js trims and collapses.
_JS_SPACE = re.compile(r"[\t\n\v\f\r    -     　﻿]+")


def _post_words(post: dict[str, Any]) -> str:
    """A post's opening line and caption, the words Create measures a rewrite on."""
    hook = post.get("hook") if isinstance(post.get("hook"), str) else ""
    caption = post.get("caption") if isinstance(post.get("caption"), str) else ""
    return f"{hook}\n{caption}"


def edited_share(generated: str, final: str) -> float:
    """How much the seller rewrote, 0 to 1: `computeEditedShare` in today.js before its buckets,
    so the server and the analytics agree. Both texts are trimmed with whitespace runs made one
    space, then split on spaces; the share is 1 minus the final words found among ours (each as
    often as ours had it) over the longer word count. No words of ours, or the same text, is 0."""
    ours = _JS_SPACE.sub(" ", generated).strip(" ")
    theirs = _JS_SPACE.sub(" ", final).strip(" ")
    if not ours or ours == theirs:
        return 0.0
    ours_words, their_words = ours.split(" "), theirs.split(" ")
    left = Counter(ours_words)
    kept = 0
    for word in their_words:
        if left[word] > 0:
            kept += 1
            left[word] -= 1
    changed = 1 - kept / max(len(ours_words), len(their_words), 1)
    # Four places keep every bucket edge (0.5, and curation's 0.6) on the same side for any
    # post a draft can hold.
    return round(max(changed, 0.0), 4)


def update_post(
    document: dict[str, Any],
    campaign_id: str,
    post_id: str,
    changes: dict[str, Any],
    *,
    now: datetime | None = None,
) -> tuple[dict[str, Any], dict[str, Any], bool]:
    raw = (
        list(document.get("campaign_posts"))
        if isinstance(document.get("campaign_posts"), list)
        else []
    )
    index = next(
        (
            i
            for i, p in enumerate(raw)
            if isinstance(p, dict)
            and p.get("id") == post_id
            and p.get("campaign_id") == campaign_id
        ),
        None,
    )
    if index is None:
        raise CampaignError(404, "We couldn't find that post in this campaign.")
    post = raw[index]
    if post.get("status") == "posted":
        if changes == {"status": "posted"}:
            return document, post, False
        raise CampaignError(409, "This post is already posted. Its words are saved.")
    updated = dict(post)
    for key, value in changes.items():
        # Only what Create edits. `generated`, `edited_share`, `skipped_at` and where the words
        # came from are written here or by `create_post`, never by a PATCH.
        if value is None or key not in EDITABLE or key == "skip_reason":
            continue
        if key in ("hook", "caption", "cta"):
            value = _clean_text(value)
        if key == "destination_source":
            continue  # who set the link is recorded with the link, never on its own
        if key == "destination_url":
            # Create sends `destination_source: "seller"` when the seller typed or changed the
            # link (Dec 26), and the next draft keeps such a link as is. A change without it (an
            # older page) is `edited`, checked like a link we picked; the same link keeps its
            # source.
            previous_url = post.get("destination_url")
            same_seller_link = (
                post.get("destination_source") == "seller" and value.strip() == previous_url
            )
            if changes.get("destination_source") == "seller" or same_seller_link:
                value = clean_seller_url(value) if value else ""
                updated["destination_source"] = "seller"
            else:
                value = clean_destination_url(value) if value else ""
                if value != previous_url:
                    updated["destination_source"] = "edited"
        if key == "photo_url":
            if value and value not in own_photos(document):
                raise CampaignError(422, "Choose one of your saved photos.")
            updated["photo_source"] = "seller" if value else "none"
        updated[key] = value
    if updated.get("status") == "posted" and post.get("status") != "posted":
        updated["posted_at"] = _now(now)
        # How much of our words the seller rewrote (Dec 28): the words as first written against
        # the words posted. A post made before `generated` existed has nothing to compare.
        generated = post.get("generated")
        if isinstance(generated, dict):
            updated["edited_share"] = edited_share(_post_words(generated), _post_words(updated))
    if updated.get("status") == "skipped":
        if post.get("status") != "skipped":
            updated["skipped_at"] = _now(now)
        if changes.get("skip_reason") in SKIP_REASONS:
            updated["skip_reason"] = changes["skip_reason"]
    elif post.get("status") == "skipped":
        # Brought back: the skip and its reason no longer describe the post.
        updated.pop("skipped_at", None)
        updated.pop("skip_reason", None)
    if updated == post:
        return document, post, False
    raw[index] = updated
    if len(json.dumps(raw, separators=(",", ":"), ensure_ascii=False).encode()) > POSTS_BYTE_BUDGET:
        raise CampaignError(409, "Your saved campaign posts are full.")
    next_doc = {**document, "campaign_posts": raw}
    if updated.get("status") == "posted" and post.get("status") != "posted":
        next_doc = _learn_posted_voice_sample(next_doc, updated)
    return next_doc, updated, True


def _learn_posted_voice_sample(document: dict[str, Any], posted: dict[str, Any]) -> dict[str, Any]:
    """Keep a seller-rewritten posted opening line as voice evidence in their workspace."""
    from src.models.voice import VoiceProfile
    from src.services import voice_fit

    raw_voice = document.get("voice_profile")
    try:
        profile = (
            VoiceProfile.model_validate(raw_voice)
            if isinstance(raw_voice, dict)
            else VoiceProfile()
        )
    except ValidationError:
        profile = VoiceProfile()
    new_lines = voice_fit.extract_posted_sample_lines([posted], profile)
    if not new_lines:
        return document
    merged_samples = [*profile.sample_lines, *new_lines][:8]
    if merged_samples == profile.sample_lines:
        return document
    sources = dict(profile.field_sources)
    if sources.get("sample_lines") != "seller":
        sources["sample_lines"] = "learned"
    updated_voice = profile.model_copy(
        update={"sample_lines": merged_samples, "field_sources": sources}
    )
    dumped = updated_voice.model_dump(mode="json")
    if isinstance(raw_voice, dict):
        for k, v in raw_voice.items():
            if k not in dumped:
                dumped[k] = v
    return {**document, "voice_profile": dumped}


# ---------- destinations (stored inside their campaign) ----------

BAD_DESTINATION = "Use a public web address, like example.com/events."
TOO_LONG = "That address is too long. Use a shorter link to the same page."
MAX_DESTINATION_URL = 500
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://")
_LABEL = re.compile(r"^[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?$")
# A last label that is a number in any spelling makes the host an IP address to a browser
# (127.1, 0x7f.0.0.1, 0177.0.0.1).
_NUMERIC_LABEL = re.compile(r"^(?:0x[0-9a-f]*|[0-9]+)$")
_LOCAL_TLDS = frozenset({"localhost", "local", "internal", "arpa", "lan"})


def _public_host(hostname: str) -> str:
    """A domain name in its ASCII form. IP addresses in any spelling and local names are refused:
    a place to share a post has a name."""
    host = hostname.rstrip(".")
    if not host or ":" in host or len(host) > 253:
        raise CampaignError(422, BAD_DESTINATION)
    try:
        # IDNA maps fullwidth and other lookalike forms to ASCII first ("ｌｏｃａｌｈｏｓｔ").
        host = host.encode("idna").decode("ascii").lower()
    except UnicodeError as err:
        raise CampaignError(422, BAD_DESTINATION) from err
    labels = host.split(".")
    if len(labels) < 2 or not all(_LABEL.match(label) for label in labels):
        raise CampaignError(422, BAD_DESTINATION)
    if _NUMERIC_LABEL.match(labels[-1]) or labels[-1] in _LOCAL_TLDS:
        raise CampaignError(422, BAD_DESTINATION)
    return host


def clean_destination_url(raw: str) -> str:
    """A public http(s) address without credentials or a fragment, or a plain refusal. Never
    fetched by the server, and not an SSRF guard: only the owner sees these links."""
    return _public_url(raw, keep_fragment=False)


def clean_seller_url(raw: str) -> str:
    """Keep a seller's checkout route, including any query inside its fragment."""
    return _public_url(raw, keep_fragment=True)


def _public_url(raw: str, *, keep_fragment: bool) -> str:
    text = raw.strip()
    if not text or _UNSAFE_URL.search(text):
        raise CampaignError(422, BAD_DESTINATION)
    if not _SCHEME.match(text):
        text = "https://" + text
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError as err:
        raise CampaignError(422, BAD_DESTINATION) from err
    if parts.scheme.lower() not in {"http", "https"} or "@" in parts.netloc:
        raise CampaignError(422, BAD_DESTINATION)
    host = _public_host(parts.hostname or "")
    netloc = host + (f":{port}" if port else "")
    try:
        path = quote(parts.path, safe="/%:@!$&'()*+,;=-._~")
        query = quote(parts.query, safe="/?%:@!$&'()*+,;=-._~")
        fragment = quote(parts.fragment, safe="/?%:@!$&'()*+,;=-._~#") if keep_fragment else ""
    except UnicodeError as err:
        raise CampaignError(422, BAD_DESTINATION) from err
    url = urlunsplit((parts.scheme.lower(), netloc, path, query, fragment))
    if len(url) > MAX_DESTINATION_URL:
        raise CampaignError(422, TOO_LONG)
    return url


def _replace_campaign(
    document: dict[str, Any], campaign_id: str
) -> tuple[list[Any], int, dict[str, Any], Campaign]:
    raw = list(document.get("campaigns")) if isinstance(document.get("campaigns"), list) else []
    for index, entry in enumerate(raw):
        if isinstance(entry, dict) and entry.get("id") == campaign_id:
            try:
                return raw, index, entry, Campaign.model_validate(entry)
            except ValidationError as err:
                raise CampaignError(409, "This campaign can't be changed here. Reload.") from err
    raise CampaignError(404, "We couldn't find that campaign. Reload and try again.")


def _clean_text(value: str) -> str:
    return _CONTROL.sub("", value).strip()


def add_destination(
    document: dict[str, Any],
    campaign_id: str,
    body: DestinationCreateRequest,
    *,
    now: datetime | None = None,
) -> tuple[dict[str, Any], Destination, bool]:
    """Add a seller's destination; the same address twice returns the one already there."""
    raw, index, entry, campaign = _replace_campaign(document, campaign_id)
    url = clean_destination_url(body.url)
    for existing in campaign.destinations:
        if existing.url == url:
            return document, existing, False
    if len(campaign.destinations) >= MAX_DESTINATIONS:
        raise CampaignError(
            409, f"A campaign keeps {MAX_DESTINATIONS} places at most. Remove one first."
        )
    stamp = _now(now)
    destination = Destination(
        id="dst_" + secrets.token_hex(6),
        url=url,
        kind=body.kind,
        name=_clean_text(body.name),
        fit_reason=_clean_text(body.fit_reason),
        how_to_take_part=_clean_text(body.how_to_take_part),
        eligibility=body.eligibility,
        added_by="seller",
        added_at=stamp,
    )
    updated = campaign.model_copy(
        update={"destinations": [*campaign.destinations, destination], "updated_at": stamp}
    )
    raw[index] = {**entry, **updated.model_dump(mode="json")}
    if not _fits(raw):
        raise CampaignError(409, FULL)
    return {**document, "campaigns": raw}, destination, True


def remove_destination(
    document: dict[str, Any],
    campaign_id: str,
    destination_id: str,
    *,
    now: datetime | None = None,
) -> tuple[dict[str, Any], Campaign]:
    raw, index, entry, campaign = _replace_campaign(document, campaign_id)
    kept = [d for d in campaign.destinations if d.id != destination_id]
    if len(kept) == len(campaign.destinations):
        raise CampaignError(404, "That place is already gone. Reload to see the list.")
    updated = campaign.model_copy(update={"destinations": kept, "updated_at": _now(now)})
    raw[index] = {**entry, **updated.model_dump(mode="json")}
    return {**document, "campaigns": raw}, updated


# ---------- Market (read-only; nothing here is stored or paid for) ----------


def _http_url(value: Any) -> str | None:
    """A stored address a page may put in a link: http(s), no spaces, 500 characters at most."""
    text = value.strip() if isinstance(value, str) else ""
    if not text or len(text) > 500 or _UNSAFE_URL.search(text):
        return None
    return text if re.match(r"(?i)^https?://[^/]", text) else None


def _texts(value: Any, *, limit: int = 8, chars: int = 200) -> list[str]:
    items = value if isinstance(value, list) else []
    return [text for text in (_text(item, chars) for item in items) if text][:limit]


def market(document: dict[str, Any]) -> MarketResponse:
    """What setup research found, laid out to choose from, with where and when each was read.

    Observation (a page we read, and when) and inference (a model's reading of it) stay
    separate. Missing evidence is `None`, which the page shows as "unknown".
    """
    found = research(document)
    rev = _text(found.get("market_completed_at"), 64)
    raw_offer = _dict(found.get("offer"))
    offer_title = _text(raw_offer.get("title"), 200)
    offer = None
    if offer_title:
        offer = MarketOffer(
            title=offer_title,
            title_observed=raw_offer.get("title_observed") is True,
            reading=_text(raw_offer.get("reading"), 240) or None,
            source_url=_http_url(raw_offer.get("source_url")),
            bullets=[
                {
                    "text": _text(b.get("text"), 1000),
                    "source_url": _http_url(b.get("source_url")) or "",
                }
                for b in _records(raw_offer.get("bullets"))
                if _text(b.get("text"), 1000)
            ],
        )
    searches = [
        {"phrase": _text(item.get("phrase"), 200), "why": _text(item.get("why"), 1000)}
        for item in _records(found.get("buyer_searches"))
        if _text(item.get("phrase"), 200)
    ]
    checks = _dict(_dict(document.get("preferences")).get("competitor_checks"))
    comparisons: list[MarketComparison] = []
    for similar in _records(found.get("similar_businesses")):
        url = _http_url(similar.get("url"))
        if not url:
            continue
        saved = _dict(checks.get(normalize_competitor_url(url)))
        comparisons.append(
            MarketComparison(
                id=_text(similar.get("id"), 120) or url[:120],
                name=_text(similar.get("name"), 140) or _text(similar.get("domain"), 140) or url,
                url=url,
                why_similar=_text(similar.get("why_similar"), 1000),
                observed=Observed(source_url=url, checked_at=rev) if rev else None,
                check_status=_text(saved.get("status"), 40) or None,
                checked_at=_text(saved.get("checked_at"), 64) or None,
            )
        )
    active: dict[str, str] = {}
    for campaign in campaigns(document):
        if campaign.status == "active":
            active.setdefault(campaign.audience_id, campaign.id)
    opportunities: list[MarketOpportunity] = []
    for audience_id, card in audiences(document).items():
        source = _http_url(card.get("source_url"))
        choice = channel_choice(document, audience_id)
        opportunities.append(
            MarketOpportunity(
                id=f"opp_{audience_id}",
                audience_id=audience_id,
                name=_text(card.get("name"), 160),
                what_to_make=_text(card.get("what_to_make"), 1000),
                why_they_buy=_text(card.get("why_they_buy"), 1000),
                where_they_are=_text(card.get("where_they_are"), 1000),
                fit_signs=_texts(card.get("fit_signs")),
                observed=Observed(source_url=source, checked_at=rev) if source and rev else None,
                inferred=_text(card.get("why_they_buy"), 1000),
                proposed=MarketProposal(
                    channel=choice.channel,
                    offer_ref=offer_title,
                    channel_source=choice.source,
                    channel_guess=choice.guess,
                ),
                campaign_id=active.get(audience_id),
            )
        )
    return MarketResponse(
        offer=offer,
        buyer_searches=searches,
        comparisons=comparisons,
        opportunities=opportunities,
        research_rev=rev,
    )
