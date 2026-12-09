"""Campaign continuity (Dec 9): pure functions over the owner's workspace document.

Campaigns live in `document.campaigns`. They point at setup research's audiences, first posts
and the seller's logged results by id; nothing is copied, regenerated or inferred as posted.
What to do next is derived on every read. Contract: docs/launch/CAMPAIGN_CONTRACT_DEC09.md.
"""

from __future__ import annotations

import logging
import secrets
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

from pydantic import ValidationError

from src.models.campaigns import (
    MAX_DRAFTS,
    Campaign,
    CampaignCreateRequest,
    CampaignUpdateRequest,
    CampaignView,
    NextAction,
)
from src.models.content_plan import Channel

logger = logging.getLogger(__name__)

MAX_OPEN_CAMPAIGNS = 12  # active or paused
MAX_STORED_CAMPAIGNS = 30  # archived included; nothing is ever dropped to make room
PHOTO_CHANNELS = frozenset({"instagram", "pinterest", "tiktok"})
CHANNELS: frozenset[str] = frozenset(Channel.__args__)  # type: ignore[attr-defined]
GOALS = frozenset({"sales", "leads", "audience", "readers", "subscribers", "sponsors", "local"})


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


def research(document: dict[str, Any]) -> dict[str, Any]:
    meta = _dict(_dict(document.get("preferences")).get("profile_meta"))
    return _dict(meta.get("research"))


def audiences(document: dict[str, Any]) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for card in _records(research(document).get("audiences")):
        card_id = str(card.get("id") or "").strip()
        if card_id and card_id not in found:
            found[card_id] = card
    return found


def first_posts(document: dict[str, Any]) -> list[dict[str, Any]]:
    return [p for p in _records(research(document).get("first_posts")) if str(p.get("id") or "")]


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
    return str(post.get("offer_ref") or post.get("hook") or "Your post").strip()


def _norm(text: Any) -> str:
    return " ".join(str(text or "").split()).casefold()


def logged_posts(
    posts: Iterable[dict[str, Any]], results: Iterable[dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    """Map a posted draft's id to the result logged for it, one result per draft.

    A result names its draft by `post_id` (links from Create, Home and campaigns). Older results
    carry only a title: those match the earliest posted, still unmatched draft with that title
    that was posted before the result was logged.
    """
    posted = sorted(
        (p for p in posts if p.get("posted") or p.get("posted_at")),
        key=lambda p: str(p.get("posted_at") or ""),
    )
    by_id = {str(p["id"]): p for p in posted}
    matched: dict[str, dict[str, Any]] = {}
    ordered = sorted(results, key=lambda r: str(r.get("created_at") or ""))
    for result in ordered:
        post_id = str(result.get("post_id") or "")
        if post_id in by_id and post_id not in matched:
            matched[post_id] = result
    for result in ordered:
        if result.get("post_id"):
            continue
        title = _norm(result.get("title"))
        created = str(result.get("created_at") or "")
        for post in posted:
            pid = str(post["id"])
            if pid in matched or not title:
                continue
            post_title = _norm(_post_title(post))
            if post_title.startswith(title) and str(post.get("posted_at") or "") <= created:
                matched[pid] = result
                break
    return matched


def _draft_link(post_id: str) -> str:
    return "/today?" + urlencode({"from": "setup", "post": post_id})


def _campaign_link(campaign: Campaign) -> str:
    return "/today?" + urlencode({"from": "campaign", "campaign": campaign.id})


def view(campaign: Campaign, document: dict[str, Any], *, research_live: bool) -> CampaignView:
    """The campaign plus its next action, derived from the records it points at."""
    posts = {str(p["id"]): p for p in first_posts(document)}
    drafts = [posts[d] for d in campaign.draft_ids if d in posts]
    logged = logged_posts(drafts, outcomes(document))
    posted = [p for p in drafts if p.get("posted") or p.get("posted_at")]
    counts = {
        "drafts_total": len(drafts),
        "drafts_posted": len(posted),
        "results_logged": len(logged),
    }
    total = len(drafts)

    def numbered(post: dict[str, Any]) -> int:
        return drafts.index(post) + 1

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
    if not drafts:
        action = NextAction(
            kind="prepare_draft", label="Write the first post", href=_campaign_link(campaign)
        )
        blocked = [] if research_live else ["research_off"]
        return CampaignView(campaign=campaign, next_action=action, blocked_by=blocked, **counts)
    waiting = next((p for p in drafts if not (p.get("posted") or p.get("posted_at"))), None)
    if waiting is not None:
        pid = str(waiting["id"])
        n = numbered(waiting)
        if str(waiting.get("channel") or campaign.channel) in PHOTO_CHANNELS and not waiting.get(
            "photo_url"
        ):
            action = NextAction(
                kind="add_photo",
                label=f"Add a photo to post {n}",
                href=_draft_link(pid),
                post_id=pid,
            )
        else:
            action = NextAction(
                kind="finish_draft",
                label=f"Finish post {n} of {total}",
                href=_draft_link(pid),
                post_id=pid,
            )
        return CampaignView(campaign=campaign, next_action=action, **counts)
    unlogged = next((p for p in posted if str(p["id"]) not in logged), None)
    if unlogged is not None:
        pid = str(unlogged["id"])
        params = {
            "title": _post_title(unlogged)[:80],
            "channel": str(unlogged.get("channel") or campaign.channel),
            "post": pid,
            "campaign": campaign.id,
        }
        action = NextAction(
            kind="log_result",
            label=f"Log how post {numbered(unlogged)} did",
            href="/progress?" + urlencode(params),
            post_id=pid,
        )
        return CampaignView(campaign=campaign, next_action=action, **counts)
    action = NextAction(
        kind="next_post", label="Write the next post", href=_campaign_link(campaign)
    )
    blocked = [] if research_live else ["research_off"]
    return CampaignView(campaign=campaign, next_action=action, blocked_by=blocked, **counts)


def _default_channel(document: dict[str, Any], audience_id: str) -> str:
    for post in first_posts(document):
        if str(post.get("audience_id") or "") == audience_id:
            channel = str(post.get("channel") or "").strip().lower()
            if channel in CHANNELS:
                return channel
    access = _dict(_dict(document.get("preferences")).get("access"))
    for raw in access.get("channels") or []:
        channel = str(raw or "").strip().lower()
        if channel in CHANNELS:
            return channel
    return "instagram"


def _default_minutes(document: dict[str, Any]) -> int:
    access = _dict(_dict(document.get("preferences")).get("access"))
    minutes = access.get("minutes_per_week")
    if isinstance(minutes, int) and not isinstance(minutes, bool):
        return max(10, min(600, minutes))
    return 30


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

    onboarding = _dict(document.get("onboarding"))
    goal = body.goal or (onboarding.get("goal") if onboarding.get("goal") in GOALS else "audience")
    offer = _dict(research(document).get("offer"))
    stamp = _now(now)
    draft_ids = [
        str(p["id"])
        for p in first_posts(document)
        if str(p.get("audience_id") or "") == body.audience_id
    ][:MAX_DRAFTS]
    campaign = Campaign(
        id="cmp_" + secrets.token_hex(6),
        audience_id=body.audience_id,
        audience_name=str(audience.get("name") or "")[:160],
        offer_ref=(body.offer_ref or str(offer.get("title") or ""))[:200],
        channel=channel,
        goal=goal,
        weekly_minutes=body.weekly_minutes or _default_minutes(document),
        draft_ids=draft_ids,
        status="active",
        request_id=body.request_id,
        research_rev=str(research(document).get("market_completed_at") or "")[:64],
        created_at=stamp,
        updated_at=stamp,
    )
    raw = list(document.get("campaigns")) if isinstance(document.get("campaigns"), list) else []
    raw.append(campaign.model_dump(mode="json"))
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
        updated = campaign.model_copy(update={**changes, "updated_at": _now(now)})
        raw[index] = {**entry, **updated.model_dump(mode="json")}
        return {**document, "campaigns": raw}, updated, True
    raise CampaignError(404, "We couldn't find that campaign. Reload and try again.")


def known_post_id(document: dict[str, Any], post_id: str | None) -> str | None:
    """A results link's `post` id, kept only when it names one of the owner's first posts."""
    if not post_id:
        return None
    return post_id if any(str(p["id"]) == post_id for p in first_posts(document)) else None


def known_campaign_id(document: dict[str, Any], campaign_id: str | None) -> str | None:
    if not campaign_id:
        return None
    return campaign_id if any(c.id == campaign_id for c in campaigns(document)) else None
