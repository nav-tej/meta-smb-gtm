"""Track F: Outcomes persistence and honest ROI calculation service."""

from __future__ import annotations

import logging

from src.models.outcome import COUNT_FIELDS, Outcome, OutcomeSummary
from src.services import campaigns
from src.services.accounts import AccountSession, load_workspace, save_workspace

logger = logging.getLogger(__name__)


def summarize_outcomes(outcomes: list[Outcome], plan_cost_usd: float = 12.0) -> OutcomeSummary:
    """Compute aggregate progress and ROI metrics.

    TRUTH RULE: Never invent modeled revenue, and never read an unmeasured count as 0.
    Totals add only the numbers results reported (a legacy result reports its four classic
    numbers, as before). net_roi_usd stays None until a result reported revenue, so a typed
    result that didn't count revenue never shows a loss (displayed as '— Requires 1 logged
    result' when nothing is logged).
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
    net_roi = None if not counted["revenue"] else round(total_rev - plan_cost_usd, 2)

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
    )


async def load_account_outcomes(account: AccountSession) -> list[Outcome]:
    """Retrieve logged outcomes from the user's persisted workspace."""
    try:
        ws = await load_workspace(account)
    except Exception as err:
        logger.warning("Could not load workspace for outcomes: %s", err)
        return []
    doc = ws.get("document") or {}
    raw_outcomes = doc.get("outcomes")
    if not isinstance(raw_outcomes, list):
        return []

    results: list[Outcome] = []
    for item in raw_outcomes:
        if isinstance(item, dict):
            try:
                results.append(Outcome.model_validate(item))
            except Exception as err:
                logger.warning("Skipping invalid outcome entry: %s", err)
    return results


async def save_account_outcome(account: AccountSession, outcome: Outcome) -> Outcome:
    """Atomically append a logged outcome to the user's persisted workspace."""
    ws = await load_workspace(account)
    doc = dict(ws.get("document") or {})
    raw_outcomes = list(doc.get("outcomes") or [])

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
    # Unmeasured counts are left out, never stored as 0. `legacy` is derived on every read.
    outcome_dict = outcome.model_dump(mode="json", exclude_none=True, exclude={"legacy"})
    if outcome.legacy:
        # A legacy client's result is stored exactly as before Dec 22.
        outcome_dict.pop("status", None)
    outcome_dict.setdefault("notes", None)
    raw_outcomes.append(outcome_dict)
    doc["outcomes"] = raw_outcomes

    await save_workspace(
        account,
        doc,
        expected_version=ws.get("version"),
        expected_owner=account.user_id,
    )
    return outcome
