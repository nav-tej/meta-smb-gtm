"""Track F: Outcomes persistence and honest ROI calculation service.

Result guarantees (Dec 23): PR #68's guarantees on PR #64's typed results. Report:
docs/launch/CLAUDE_RESULT_GUARANTEES_DEC23.md.
- A retry with the same `request_id` and the same content returns the saved result and writes
  nothing; the same key with other content is refused. Keys are looked up in the verified owner's
  own workspace only.
- Every new result carries the count the Results page asked for (`primary_metric`, from
  `primary_count` of the saved onboarding).
- Net ROI needs revenue from every result.
- A link that doesn't name the owner's records is left off with a plain note. The save is refused
  instead when the request named a post we can't keep and the result would then be credited to
  another post by its title.
- A failed read, an unreadable history or one malformed result never reads as an empty history
  and never breaks a list, a summary or a save.
- The summary carries each campaign's channel history.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from src.models.outcome import (
    COUNT_FIELDS,
    ChannelHistory,
    ChannelPost,
    Outcome,
    OutcomeCount,
    OutcomeSummary,
    decided_counts,
    primary_count,
    result_goal_count,
)
from src.services import campaigns
from src.services.accounts import AccountSession, load_workspace, save_workspace

logger = logging.getLogger(__name__)

UNREADABLE = (
    "We couldn't read your saved results, so we didn't save this one. Reload and try again."
)
PRIOR_UNREADABLE = (
    "We couldn't read the result this form already saved. Reload the page before saving again."
)
KEY_REUSED = "This form already saved a different result. Reload the page to log another one."
LINK_REFUSED = (
    "We couldn't tell which post this result is for, so we didn't save it. "
    "Open the post from Home or its campaign, then log it."
)
# Why part of a link was left off a saved result. None of them asks the seller to log it again.
POST_NOT_FOUND = "Saved, but not linked to that post: we couldn't find it in your setup."
CAMPAIGN_NOT_FOUND = "Saved, but not linked to that campaign: we couldn't find it."
NEITHER_FOUND = "Saved, but not linked: we couldn't find that post or campaign in this account."
NOT_IN_CAMPAIGN = "Saved, but not linked: that post isn't part of that campaign."
OTHER_CAMPAIGN = "Saved, but not linked: that post is part of another campaign."


class OutcomeError(Exception):
    """A result we don't save, with a plain sentence the route returns as is."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class AccountResults(BaseModel):
    """The owner's readable results, and the count the Results page asks for now (for results
    logged without one), from one workspace read."""

    outcomes: list[Outcome] = Field(default_factory=list)
    current_count: OutcomeCount | None = None


class SavedOutcome(BaseModel):
    """A save's answer: the result as stored and the history it was saved into."""

    outcome: Outcome
    results: AccountResults
    link_note: str | None = None
    already_saved: bool = False


@dataclass(frozen=True)
class LinkCheck:
    """The links a result keeps, and a note when part of what the request named was left off."""

    post_id: str | None
    campaign_id: str | None
    note: str | None = None
    post_dropped: bool = False


@dataclass
class _Group:
    logged: int = 0
    reported: int = 0
    # Post id to its latest report of the count; a later report moves the post to the end.
    latest: dict[str, ChannelPost] = field(default_factory=dict)


def channel_history(
    outcomes: list[Outcome], current_count: OutcomeCount | None = None
) -> list[ChannelHistory]:
    """Per campaign, channel and goal count: the linked results, how many reported the count
    (0 included), and the latest two distinct posts that reported it, newest first.

    Read-only context for later channel advice, never compared across campaigns. Only results
    with both a post and a campaign id count (links are checked when a result is saved). Stored
    order is logging order, so a post's later report replaces its earlier one. A result is judged
    by its stored `primary_metric`, else `current_count`, the count the page asks for now. A
    legacy 0 reports nothing, because the old form saved a blank as 0.
    """
    groups: dict[tuple[str, str, OutcomeCount], _Group] = {}
    for outcome in outcomes:
        channel = outcome.channel.strip().lower()
        metric = result_goal_count(outcome, current_count)
        if not (outcome.post_id and outcome.campaign_id and channel and metric):
            continue
        group = groups.setdefault((outcome.campaign_id, channel, metric), _Group())
        group.logged += 1
        value = decided_counts(outcome.model_dump()).get(metric)
        if value is None:
            continue
        group.reported += 1
        group.latest.pop(outcome.post_id, None)
        group.latest[outcome.post_id] = ChannelPost(
            post_id=outcome.post_id, date=outcome.date, value=value
        )
    return [
        ChannelHistory(
            campaign_id=campaign_id,
            channel=channel,
            primary_metric=metric,
            results_logged=group.logged,
            results_reported=group.reported,
            latest=list(reversed(group.latest.values()))[:2],
        )
        for (campaign_id, channel, metric), group in groups.items()
    ]


def summarize_outcomes(
    outcomes: list[Outcome],
    plan_cost_usd: float = 12.0,
    current_count: OutcomeCount | None = None,
) -> OutcomeSummary:
    """Compute aggregate progress and ROI metrics.

    TRUTH RULE: Never invent modeled revenue, and never read an unmeasured count as 0.
    Totals add only the numbers results reported (a legacy result reports its four classic
    numbers, as before). net_roi_usd is None unless every result reported revenue: a net from
    part of the revenue would misstate the return, and a typed result that didn't count revenue
    never shows a loss. `counted["revenue"]` of `moves_count` keeps the coverage visible.
    `current_count` is the count the page asks for now, for results logged without one (channel
    history).
    """
    moves_count = len(outcomes)
    totals: dict[str, float] = dict.fromkeys(COUNT_FIELDS, 0)
    counted = dict.fromkeys(COUNT_FIELDS, 0)
    for outcome in outcomes:
        for key in COUNT_FIELDS:
            value = getattr(outcome, key)
            if value is None:
                continue
            totals[key] += value
            counted[key] += 1
    total_rev = round(float(totals["revenue"]), 2)
    every_revenue = moves_count > 0 and counted["revenue"] == moves_count
    net_roi = round(total_rev - plan_cost_usd, 2) if every_revenue else None

    return OutcomeSummary(
        moves_count=moves_count,
        total_revenue_usd=total_rev,
        total_minutes=sum(o.minutes for o in outcomes),
        total_reach=int(totals["reach"]),
        total_clicks=int(totals["clicks"]),
        total_orders=int(totals["orders"]),
        total_signups=int(totals["signups"]),
        total_inquiries=int(totals["inquiries"]),
        total_bookings=int(totals["bookings"]),
        counted=counted,
        unknown_results=sum(o.status == "unknown" for o in outcomes),
        legacy_results=sum(o.legacy for o in outcomes),
        plan_cost_usd=plan_cost_usd,
        net_roi_usd=net_roi,
        has_logged_result=moves_count > 0,
        channel_history=channel_history(outcomes, current_count),
    )


def _parse(item: Any) -> Outcome | None:
    if not isinstance(item, dict):
        return None
    try:
        return Outcome.model_validate(item)
    except (ValidationError, TypeError, ValueError):
        # No details: they would carry the seller's words into the logs.
        logger.warning("Skipping an unreadable stored result")
        return None


def readable_outcomes(raw: Any) -> list[Outcome]:
    """The stored results that read, in stored order. A malformed one is skipped here and kept
    as it is on save."""
    if not isinstance(raw, list):
        return []
    return [parsed for item in raw if (parsed := _parse(item)) is not None]


def _asked(document: dict[str, Any]) -> OutcomeCount:
    return primary_count(document.get("onboarding"))


async def load_account_results(account: AccountSession) -> AccountResults:
    """The owner's results and the count the page asks for now. A failed read raises (the
    route answers 503), so a page never takes an empty list for the seller's history."""
    ws = await load_workspace(account)
    doc = ws.get("document") if isinstance(ws.get("document"), dict) else {}
    return AccountResults(
        outcomes=readable_outcomes(doc.get("outcomes")), current_count=_asked(doc)
    )


async def load_account_outcomes(account: AccountSession) -> list[Outcome]:
    """The owner's readable results. A failed read raises."""
    return (await load_account_results(account)).outcomes


def check_links(
    document: dict[str, Any], post_id: str | None, campaign_id: str | None
) -> LinkCheck:
    """Keep a result's links only when they name the owner's records and go together: a post
    must be one of the named campaign's, and a campaign post needs its own campaign (the Dec 9
    and Dec 22 rules, unchanged). The note says in plain words what was left off and why."""
    asked_post, asked_campaign = post_id or None, campaign_id or None
    found_post = campaigns.known_post_id(document, asked_post)
    found_campaign = campaigns.known_campaign_id(document, asked_campaign)
    campaign_post = None
    if found_post:
        campaign_post = next(
            (p for p in campaigns.campaign_posts(document) if p.get("id") == found_post), None
        )
    together = not (
        (campaign_post is not None and campaign_post.get("campaign_id") != found_campaign)
        or (
            found_post
            and found_campaign
            and not campaigns.post_belongs(document, found_campaign, found_post)
        )
    )
    kept_post, kept_campaign = (found_post, found_campaign) if together else (None, None)
    missing_post = asked_post is not None and found_post is None
    missing_campaign = asked_campaign is not None and found_campaign is None
    if missing_post and missing_campaign:
        note: str | None = NEITHER_FOUND
    elif missing_post:
        note = POST_NOT_FOUND
    elif not together:
        note = OTHER_CAMPAIGN if campaign_post is not None else NOT_IN_CAMPAIGN
    elif missing_campaign:
        note = CAMPAIGN_NOT_FOUND
    else:
        note = None
    return LinkCheck(
        post_id=kept_post,
        campaign_id=kept_campaign,
        note=note,
        post_dropped=asked_post is not None and kept_post is None,
    )


def request_fingerprint(outcome: Outcome) -> str:
    """What a retry must repeat to be the same request: everything the page sent, with the links
    as sent (before `check_links`) and the date only when the page sent one, since a retry can
    cross midnight. Stored beside `request_id` as `request_hash`."""
    skip = {"id", "created_at", "legacy", "primary_metric", "request_id"}
    if "date" not in outcome.model_fields_set:
        skip.add("date")
    content = outcome.model_dump(mode="json", exclude=skip)
    text = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _prior(rows: list[Any], request_id: str, fingerprint: str) -> Outcome | None:
    """The result an earlier attempt of this request saved in this workspace, if any."""
    for row in rows:
        if not isinstance(row, dict) or row.get("request_id") != request_id:
            continue
        if row.get("request_hash") != fingerprint:
            raise OutcomeError(409, KEY_REUSED)
        prior = _parse(row)
        if prior is None:
            raise OutcomeError(409, PRIOR_UNREADABLE)
        return prior
    return None


def _credited_by_title(
    document: dict[str, Any], rows: list[Any], candidate: dict[str, Any]
) -> bool:
    """Whether a result without a post id would be matched to one of the owner's posts by its
    title, as an older title-only result is (`campaigns.logged_for`)."""
    probe = {**document, "outcomes": [*rows, candidate]}
    return any(result is candidate for result in campaigns.logged_for(probe).values())


async def save_account_outcome(account: AccountSession, outcome: Outcome) -> SavedOutcome:
    """Append a logged result to the owner's workspace: one read and one version-checked write.

    - A retry of a saved request returns that result and writes nothing (`already_saved`).
    - The count the Results page asks for, from this same read, is stamped as
      `primary_metric` (`primary_count`).
    - Links go through `check_links`. When the request named a post we can't keep and the
      result would then be credited to another post by its title, nothing is saved: that post
      would count a result its link didn't name, and its own result would count it again.
    - An unreadable document or results list is never replaced.
    """
    fingerprint = request_fingerprint(outcome)
    ws = await load_workspace(account)
    stored = ws.get("document")
    if stored is not None and not isinstance(stored, dict):
        raise OutcomeError(409, UNREADABLE)
    doc = dict(stored or {})
    raw = doc.get("outcomes")
    if raw is not None and not isinstance(raw, list):
        raise OutcomeError(409, UNREADABLE)
    rows = list(raw or [])
    asked = _asked(doc)
    links = check_links(doc, outcome.post_id, outcome.campaign_id)

    if outcome.request_id:
        prior = _prior(rows, outcome.request_id, fingerprint)
        if prior is not None:
            history = AccountResults(outcomes=readable_outcomes(rows), current_count=asked)
            return SavedOutcome(
                outcome=prior, results=history, link_note=links.note, already_saved=True
            )

    outcome = outcome.model_copy(
        update={
            "post_id": links.post_id,
            "campaign_id": links.campaign_id,
            "primary_metric": asked,
        }
    )
    # Unmeasured counts are left out, never stored as 0. `legacy` is derived on every read.
    row = outcome.model_dump(mode="json", exclude_none=True, exclude={"legacy"})
    if outcome.legacy:
        # A legacy client's result keeps its pre-Dec 22 keys, plus `primary_metric` and, when
        # the page sent one, its retry key.
        row.pop("status", None)
    row.setdefault("notes", None)
    if outcome.request_id:
        row["request_hash"] = fingerprint
    if links.post_dropped and _credited_by_title(doc, rows, row):
        raise OutcomeError(409, LINK_REFUSED)
    rows.append(row)
    doc["outcomes"] = rows

    await save_workspace(
        account,
        doc,
        expected_version=ws.get("version"),
        expected_owner=account.user_id,
    )
    return SavedOutcome(
        outcome=Outcome.model_validate(row),
        results=AccountResults(outcomes=readable_outcomes(rows), current_count=asked),
        link_note=links.note,
    )
