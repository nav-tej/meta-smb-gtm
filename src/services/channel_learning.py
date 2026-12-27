"""Count the owner's recent posts and reported goal results by the channel of each post."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any, NamedTuple

from src.models.campaigns import Campaign, ChannelHistory, ChannelRow, NextChange
from src.models.outcome import goal_count, primary_count, read_result

WINDOW_DAYS = 28
_RESULT_CHANNELS = {
    "instagram_feed": "instagram",
    "instagram_story": "instagram",
    "facebook_feed": "facebook",
}


class _Post(NamedTuple):
    channel: str
    posted_at: datetime
    written_at: datetime | None
    links: set[str | None]


def _normalized(value: Any) -> str:
    return " ".join(value.split()).casefold() if isinstance(value, str) else ""


def _posts(campaign: Campaign, document: dict[str, Any], now: datetime) -> dict[str, _Post]:
    """Index distinct posted drafts by id with their channel, time and allowed result links."""
    from src.services import campaigns

    offer = _normalized(campaign.offer_ref)
    name = _normalized(campaign.audience_name)
    audience = campaigns.audiences(document).get(campaign.audience_id)
    if not offer or not name or audience is None or _normalized(audience.get("name")) != name:
        return {}

    setup = campaigns.first_posts(document)
    owners: dict[str, str] = {}
    setup_links: dict[str, set[str | None]] = defaultdict(set)
    for source in campaigns.campaigns(document):
        if (
            source.audience_id != campaign.audience_id
            or _normalized(source.audience_name) != name
            or _normalized(source.offer_ref) != offer
        ):
            continue
        owners[source.id] = source.goal
        if source.goal != campaign.goal:
            continue
        for draft in campaigns.campaign_drafts(source, setup):
            setup_links[campaigns._safe_id(draft.get("id"))].add(source.id)

    since = now - timedelta(days=WINDOW_DAYS)
    posts: dict[str, _Post] = {}

    def include(post: dict[str, Any], links: set[str | None]) -> None:
        pid = campaigns._safe_id(post.get("id"))
        posted_at = campaigns._when(post.get("posted_at"))
        written = campaigns.written_time(
            post,
            campaigns._when(campaigns.research(document).get("posts_completed_at"))
            if None in links
            else None,
        )
        channel = post.get("channel")
        if (
            not pid
            or not posted_at
            or not since <= posted_at <= now
            or (written and written > posted_at)
            or not isinstance(channel, str)
            or channel not in campaigns.CHANNELS
            or post.get("audience_id") != campaign.audience_id
            or _normalized(post.get("audience_name", name)) != name
            or _normalized(post.get("offer_ref")) != offer
        ):
            return
        posts[pid] = _Post(channel, posted_at, written, links)

    owned = campaigns.campaign_posts(document)
    # An ambiguous id cannot tell us which draft the seller counted.
    occurrences = Counter(campaigns._safe_id(p.get("id")) for p in owned + setup)
    for post in owned:
        owner = post.get("campaign_id")
        if (
            occurrences[campaigns._safe_id(post.get("id"))] == 1
            and isinstance(owner, str)
            and owner in owners
            and post.get("status") == "posted"
            and post.get("goal", owners[owner]) == campaign.goal
        ):
            include(post, {owner})

    # Setup links can name just the post. A shared draft counts once, on its original
    # channel. A setup draft is asked the setup question whichever campaign shows it, so
    # another campaign's goal never hides it here: `channel_history` keeps it only when that
    # question is this campaign's count. Results logged through a campaign with another goal
    # still don't count toward this one.
    for post in setup:
        pid = campaigns._safe_id(post.get("id"))
        if (
            occurrences[pid] == 1
            and post.get("campaign_id") is None
            and post.get("posted") is True
            and setup_links.get(pid)
            and post.get("goal", campaign.goal) == campaign.goal
        ):
            include(post, setup_links[pid] | {None})
    return posts


def channel_history(
    campaign: Campaign, document: dict[str, Any], *, now: datetime
) -> ChannelHistory | None:
    """Show coverage toward this campaign's goal for posts from the same audience and offer."""
    from src.services import campaigns

    metric = goal_count(campaign.goal)
    if campaign.status != "active" or metric is None:
        return None
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    posts = _posts(campaign, document, now)
    if not posts:
        return None

    # A later report replaces an earlier one for the same post, including when the seller
    # no longer has the number. Never infer a link from a matching title.
    latest: dict[str, tuple[datetime, dict[str, Any]]] = {}
    for result in campaigns.outcomes(document):
        pid = campaigns._safe_id(result.get("post_id"))
        if pid not in posts or result.get("starter_goal"):
            continue
        _, posted_at, written_at, links = posts[pid]
        owner = result.get("campaign_id")
        if owner is not None and not isinstance(owner, str):
            continue
        if owner not in links:
            continue
        created = campaigns._when(result.get("created_at"))
        logged_at = campaigns.result_time(result)
        if (
            not created
            or (written_at and created < written_at)
            or not max(created, posted_at) <= logged_at <= now
        ):
            continue
        if pid not in latest or logged_at >= latest[pid][0]:
            latest[pid] = logged_at, result

    # A campaign link alone never changes the question a setup post was measured by.
    # Campaign drafts have already passed their saved goal or owning campaign check.
    # A setup goal without a count of its own is asked the Results page's question, the
    # same fallback a save stamps, so a post not logged yet still counts as posted.
    setup_metric = campaigns.post_metric(document, None, None) or primary_count(
        document.get("onboarding")
    )
    posted: Counter[str] = Counter()
    measured: Counter[str] = Counter()
    positive: Counter[str] = Counter()
    positive_posts: dict[str, str] = {}
    missing_posts: set[str] = set()
    totals: Counter[str] = Counter()
    for pid, post in posts.items():
        result = latest[pid][1] if pid in latest else {}
        recorded = result.get("primary_metric")
        if recorded is None:
            recorded = setup_metric if None in post.links else metric
        if recorded != metric:
            continue
        channel = post.channel
        posted[channel] += 1
        if not result:
            missing_posts.add(pid)
            continue
        reported = _normalized(result.get("channel"))
        if _RESULT_CHANNELS.get(reported, reported) != channel:
            continue
        reading = read_result(result)
        count = reading[metric]
        if reading["legacy"]:
            continue
        if count is None and result.get("status", "reported") in ("unknown", "reported"):
            missing_posts.add(pid)
        if result.get("status", "reported") != "reported":
            continue
        if isinstance(count, int):
            measured[channel] += 1
            if count > 0:
                positive[channel] += 1
                positive_posts[pid] = channel
            totals[channel] += count
    if not posted:
        return None
    rows = [
        ChannelRow(
            channel=channel,
            posted=posted[channel],
            measured=measured[channel],
            positive_posts=positive[channel],
            total=totals[channel] if measured[channel] else None,
        )
        for channel in sorted(posted, key=lambda key: (key != campaign.channel, key))
    ]
    history = ChannelHistory(metric=metric, window_days=WINDOW_DAYS, rows=rows)
    history._positive_posts = positive_posts
    history._missing_posts = missing_posts
    return history


_EXPERIMENTS = {
    "email": ("Newsletter", "Try a new subject line on your next send"),
    "pinterest": ("Pinterest", "Try a different cover photo for the same pin idea"),
    "instagram": ("Instagram", "Try a different opening image for the same offer"),
    "facebook": ("Facebook", "Open with a question your buyers often ask"),
    "linkedin": ("LinkedIn", "Lead with a customer question in the first line"),
    "tiktok": ("TikTok", "Show the finished result in the first two seconds"),
    "x": ("X", "Try a shorter opening sentence with the same call to action"),
    "google_business": ("Google Business Profile", "Try a new photo with the same offer"),
}


def repeat_suggestion(
    history: ChannelHistory | None,
    campaign: Campaign,
    latest: dict[str, Any] | None,
    change: NextChange,
    *,
    onboarding: dict[str, Any] | None = None,
) -> NextChange:
    """Suggest a single experiment only after repeated, fully counted results on this channel.
    The count is named as Results asks for it (`onboarding`): copies sold for an author."""
    from src.services import campaigns

    if (
        change.kind != "repeat_with_one_change"
        or not history
        or not latest
        or campaign.status != "active"
        or history.metric != goal_count(campaign.goal)
        or history._positive_posts.get(campaigns._safe_id(latest.get("id"))) != campaign.channel
        or latest.get("campaign_id") not in (None, campaign.id)
        or latest.get("channel") != campaign.channel
        or latest.get("audience_id") != campaign.audience_id
        or _normalized(latest.get("offer_ref")) != _normalized(campaign.offer_ref)
        or latest.get("goal", campaign.goal) != campaign.goal
    ):
        return change
    row = next((item for item in history.rows if item.channel == campaign.channel), None)
    if not row or row.measured != row.posted or row.positive_posts < 2:
        return change
    name, experiment = _EXPERIMENTS[campaign.channel]
    counted = campaigns._goal_words(history.metric, onboarding or {}).to_count
    history.experiment_channel = campaign.channel
    return NextChange(
        kind="repeat_with_one_change",
        why=(
            f"You reported {counted} on {row.positive_posts} of {row.posted} {name} posts "
            f"in the last {history.window_days} days."
        ),
        keep="The same offer and audience",
        change=experiment,
    )
