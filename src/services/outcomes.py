"""Track F: Outcomes persistence and honest ROI calculation service."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import HTTPException
from pydantic import ValidationError

from src.models.outcome import (
    METRICS,
    ChannelHistory,
    GoalObservation,
    Metric,
    Outcome,
    OutcomeSummary,
)
from src.services import campaigns
from src.services.accounts import AccountSession, load_workspace, save_workspace

logger = logging.getLogger(__name__)


def _channel_history(outcomes: list[Outcome]) -> list[ChannelHistory]:
    """Use append order. A second report about one post cannot count as a second post."""
    groups: dict[tuple[str, str, Metric], dict[str, Outcome]] = {}
    for report in reversed(outcomes):
        channel = report.channel.strip().lower()
        if not (report.campaign_id and channel and report.primary_metric and report.post_id):
            continue
        key = (report.campaign_id, channel, report.primary_metric)
        groups.setdefault(key, {}).setdefault(report.post_id, report)

    history = []
    for (campaign_id, channel, metric), posts in groups.items():
        recent = [
            GoalObservation(post_id=pid, date=o.date, value=getattr(o, metric))
            for pid, o in list(posts.items())[:2]
        ]
        history.append(
            ChannelHistory(
                campaign_id=campaign_id,
                channel=channel,
                primary_metric=metric,
                posts_with_results=len(posts),
                measured_posts=sum(getattr(o, metric) is not None for o in posts.values()),
                recent=recent,
            )
        )
    return history


def summarize_outcomes(outcomes: list[Outcome], plan_cost_usd: float = 12.0) -> OutcomeSummary:
    """Sum reported values, and subtract plan cost only with complete revenue coverage."""
    moves_count = len(outcomes)
    reported_counts = {}
    totals = {}
    for key in METRICS:
        values = [value for o in outcomes if (value := getattr(o, key)) is not None]
        reported_counts[key] = len(values)
        # Keep the zero totals of the original empty state.
        totals[key] = sum(values) if values or not outcomes else None
    revenue = totals["revenue"]
    total_rev = round(revenue, 2) if revenue is not None else None
    net_roi = None
    if moves_count and reported_counts["revenue"] == moves_count:
        net_roi = round(total_rev - plan_cost_usd, 2)

    return OutcomeSummary(
        moves_count=moves_count,
        total_revenue_usd=total_rev,
        total_minutes=sum(o.minutes for o in outcomes),
        total_reach=totals["reach"],
        total_clicks=totals["clicks"],
        total_orders=totals["orders"],
        total_signups=totals["signups"],
        total_qualified_inquiries=totals["qualified_inquiries"],
        total_bookings=totals["bookings"],
        reported_counts=reported_counts,
        channel_history=_channel_history(outcomes),
        plan_cost_usd=plan_cost_usd,
        net_roi_usd=net_roi,
        has_logged_result=moves_count > 0,
    )


async def load_account_outcomes(account: AccountSession) -> list[Outcome]:
    """Surface a failed workspace read so the UI can keep its last known results."""
    ws = await load_workspace(account)
    doc = ws.get("document") or {}
    return _reports(doc.get("outcomes"))


def _reports(raw_outcomes: Any) -> list[Outcome]:
    if not isinstance(raw_outcomes, list):
        return []
    results: list[Outcome] = []
    for item in raw_outcomes:
        if isinstance(item, dict):
            try:
                results.append(Outcome.model_validate(item))
            except ValidationError:
                logger.warning("Skipping invalid outcome entry")
    return results


def _previous_submission(records: list[Any], outcome: Outcome) -> Outcome | None:
    """Retry keys apply only inside this account's workspace."""
    if not outcome.request_id:
        return None
    for row in records:
        if not isinstance(row, dict) or row.get("request_id") != outcome.request_id:
            continue
        excluded = {"id", "created_at"}
        # A retry can cross midnight. Only compare dates supplied by the form.
        if "date" not in outcome.model_fields_set:
            excluded.add("date")
        try:
            prior = Outcome.model_validate(row)
        except ValidationError:
            raise HTTPException(409, "Reload your results before saving again.") from None
        if prior.model_dump(exclude=excluded) != outcome.model_dump(exclude=excluded):
            raise HTTPException(409, "This submission was already used for a different result.")
        return prior
    return None


def _check_setup_draft(document: dict[str, Any], outcome: Outcome) -> None:
    """Two known IDs can still point to different campaigns in the same workspace."""
    if not outcome.campaign_id or not outcome.post_id:
        return
    posts = campaigns.first_posts(document)
    if not any(str(post.get("id")) == outcome.post_id for post in posts):
        return
    campaign = next((c for c in campaigns.campaigns(document) if c.id == outcome.campaign_id), None)
    if not campaign or not any(
        str(post.get("id")) == outcome.post_id
        for post in campaigns.campaign_drafts(campaign, posts)
    ):
        raise HTTPException(409, "Reopen this post from its campaign before saving.")


async def save_account_outcome(
    account: AccountSession, outcome: Outcome
) -> tuple[Outcome, list[Outcome]]:
    """Return the report and the same version of the history that was saved."""
    ws = await load_workspace(account)
    doc = dict(ws.get("document") or {})
    if doc.get("outcomes") is not None and not isinstance(doc["outcomes"], list):
        raise HTTPException(409, "Could not read your existing results. Nothing was saved.")
    raw_outcomes = list(doc.get("outcomes") or [])
    previous = _previous_submission(raw_outcomes, outcome)
    if previous:
        return previous, _reports(raw_outcomes)
    requested_links = (outcome.post_id, outcome.campaign_id)
    if outcome.metrics_version == 2:
        _check_setup_draft(doc, outcome)

    # A link's ids are untrusted: keep them only when they name this owner's records.
    post_id = campaigns.known_post_id(doc, outcome.post_id)
    campaign_id = campaigns.known_campaign_id(doc, outcome.campaign_id)
    campaign_post = next((p for p in campaigns.campaign_posts(doc) if p.get("id") == post_id), None)
    # A campaign post needs its own campaign, and when both ids are named the post must be one
    # of that campaign's, setup drafts included. A mismatched pair is dropped together (Dec 22).
    mismatched = (campaign_post and campaign_post.get("campaign_id") != campaign_id) or (
        post_id and campaign_id and not campaigns.post_belongs(doc, campaign_id, post_id)
    )
    if mismatched:
        post_id = campaign_id = None
    outcome = outcome.model_copy(
        update={
            "post_id": post_id,
            "campaign_id": campaign_id,
        }
    )
    if outcome.metrics_version == 2 and (outcome.post_id, outcome.campaign_id) != requested_links:
        raise HTTPException(409, "This post or campaign changed. Reopen it before saving.")
    outcome_dict = outcome.model_dump(mode="json", exclude_none=True)
    outcome_dict.setdefault("notes", None)
    raw_outcomes.append(outcome_dict)
    doc["outcomes"] = raw_outcomes

    await save_workspace(
        account,
        doc,
        expected_version=ws.get("version"),
        expected_owner=account.user_id,
    )
    return outcome, _reports(raw_outcomes)
