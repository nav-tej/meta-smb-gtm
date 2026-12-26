"""Starter posts: the post a visitor wrote on our home page, once they mark it posted.

The words stay in the seller's browser. Marking the post posted saves only its title, channel
and date in the workspace (`document.starter_posts`), so a result can name the post and Home can
say what to change next. A starter post belongs to no campaign.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

from fastapi import HTTPException

from src.models.starter_posts import StarterNext, StarterPostRequest, StarterPostResponse
from src.services import campaigns
from src.services.accounts import AccountSession, load_workspace, save_workspace

logger = logging.getLogger(__name__)

# The newest are kept. A dropped post's results stay: they carry their own title and numbers.
MAX_STARTER_POSTS = 12
SAVE_TRIES = 2


def post_id(flow_id: str) -> str:
    return "starter_" + hashlib.sha256(flow_id.encode()).hexdigest()[:12]


def with_post(
    document: dict[str, Any], body: StarterPostRequest, now: datetime
) -> tuple[dict[str, Any], dict[str, Any], bool]:
    """The document with this starter post in it, the post, and whether it is new. A post
    already saved keeps its first date."""
    stored = campaigns.starter_posts(document)
    pid = post_id(body.flow_id)
    found = next((p for p in stored if p.get("id") == pid and p.get("posted_at")), None)
    if found:
        return document, found, False
    post = {
        "id": pid,
        "offer_ref": body.title,
        "channel": body.channel,
        "posted": True,
        "posted_at": now.astimezone(UTC).isoformat(),
    }
    kept = [p for p in stored if p.get("id") != pid]
    return {**document, "starter_posts": [*kept, post][-MAX_STARTER_POSTS:]}, post, True


async def mark_posted(account: AccountSession, body: StarterPostRequest) -> StarterPostResponse:
    """Save the post at the version it was read at. Losing a race gets one fresh read: the save
    only adds this post, so nothing newer is written over."""
    now = datetime.now(UTC)
    for attempt in range(SAVE_TRIES):
        ws = await load_workspace(account)
        stored = ws.get("document")
        document, post, created = with_post(stored if isinstance(stored, dict) else {}, body, now)
        version = int(ws.get("version") or 0)
        if created:
            try:
                saved = await save_workspace(
                    account,
                    document,
                    expected_version=ws.get("version"),
                    expected_owner=account.user_id,
                )
            except HTTPException as err:
                if err.status_code != 409 or attempt == SAVE_TRIES - 1:
                    raise
                continue
            version = int(saved.get("version") or version + 1)
        return StarterPostResponse(
            post_id=post["id"], posted_at=str(post["posted_at"]), created=created, version=version
        )
    raise AssertionError("unreachable")


def _logged_at(result: dict[str, Any]) -> datetime:
    when = campaigns._when(result.get("created_at")) or campaigns._when(result.get("date"))
    return when or campaigns._EARLIEST


def view(document: dict[str, Any], *, now: datetime | None = None) -> StarterNext | None:
    """The latest starter post and its next change, while it is the last thing the seller did.

    None once an active campaign leads Home, a later post went out, or a later result was logged
    for something else: old advice about a first post shouldn't outlive the work after it.
    """
    dated = [(campaigns._when(p.get("posted_at")), p) for p in campaigns.starter_posts(document)]
    posted = [(when, p) for when, p in dated if when]
    if not posted or any(c.status == "active" for c in campaigns.campaigns(document)):
        return None
    posted_at, post = max(posted, key=lambda pair: pair[0])
    pid, title = str(post["id"]), campaigns._text(post.get("offer_ref"), 120)
    if not title:
        return None
    others = campaigns.first_posts(document) + campaigns.campaign_posts(document)
    if any(
        (campaigns._when(p.get("posted_at")) or campaigns._EARLIEST) > posted_at for p in others
    ):
        return None
    results = campaigns.outcomes(document)
    own = [r for r in results if r.get("post_id") == pid]
    result = max(own, key=_logged_at, default=None)
    since = max(posted_at, _logged_at(result)) if result else posted_at
    if any(_logged_at(r) > since for r in results if r.get("post_id") != pid):
        return None
    channel = campaigns._channel_id(post.get("channel"), "")
    href = "/progress?" + urlencode(
        {"title": campaigns._link_title(title), "channel": channel, "post": pid}
    )
    return StarterNext(
        post_id=pid,
        title=title,
        channel=channel,
        posted_at=posted_at.isoformat(),
        log_href=None if result else href,
        next_change=campaigns.posted_change(
            post, result, document, channel, now=now or datetime.now(UTC)
        ),
    )


def safe_view(document: Any) -> StarterNext | None:
    """`view` for a page that must load whatever the stored record looks like."""
    try:
        return view(document) if isinstance(document, dict) else None
    except Exception as err:
        logger.warning("Skipping an unreadable starter post (%s)", type(err).__name__)
        return None
