"""Track F: Outcomes and progress endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field

from src.models.outcome import (
    CLASSIC_FIELDS,
    COUNT_FIELDS,
    NEW_FIELDS,
    Outcome,
    OutcomeCount,
    OutcomeStatus,
    OutcomeSummary,
)
from src.services.accounts import AccountSession, resolve_account, verify_workspace_owner
from src.services.outcomes import (
    load_account_outcomes,
    save_account_outcome,
    summarize_outcomes,
)

router = APIRouter(prefix="/outcomes", tags=["outcomes"])

NEW_COUNTS_NEED_MEASURED = "Say which numbers you counted to log signups, inquiries or bookings."
NOTHING_COUNTED = "Add a number you counted, or choose I don't know."
MEASURED_NEEDS_NUMBERS = "Add a number for each result you counted."
ONLY_MEASURED = "Send only the numbers you counted."
UNKNOWN_HAS_NO_NUMBERS = "A result you don't know yet has no numbers."


class OutcomeCreateRequest(BaseModel):
    """A result to log. With `measured` (or `status`) it is typed: exactly the counts named in
    `measured` are numbers, every other count is null, and `status: unknown` ("I don't know")
    has no numbers at all. Without them it is a legacy client (today's progress page): a missing
    classic count is stored as 0, as before. "Check later" never reaches the server; the page
    keeps it as a reminder only."""

    title: str = Field(min_length=1, max_length=150)
    date: str | None = None
    channel: str = Field(default="site", max_length=50)
    minutes: int = Field(default=15, ge=0)
    reach: int | None = Field(default=None, ge=0)
    clicks: int | None = Field(default=None, ge=0)
    orders: int | None = Field(default=None, ge=0)
    revenue: float | None = Field(default=None, ge=0.0)
    signups: int | None = Field(default=None, ge=0)
    inquiries: int | None = Field(default=None, ge=0)
    bookings: int | None = Field(default=None, ge=0)
    measured: list[OutcomeCount] | None = Field(default=None, max_length=len(COUNT_FIELDS))
    status: OutcomeStatus | None = None
    notes: str | None = Field(default=None, max_length=500)
    post_id: str | None = Field(default=None, max_length=120)
    campaign_id: str | None = Field(default=None, max_length=20)


def _counts(body: OutcomeCreateRequest) -> dict[str, Any]:
    """The counts, `measured` and `status` to store, or a plain 422."""
    counts = {key: getattr(body, key) for key in COUNT_FIELDS}
    if body.measured is None and body.status is None:
        if any(counts[key] is not None for key in NEW_FIELDS):
            raise HTTPException(status_code=422, detail=NEW_COUNTS_NEED_MEASURED)
        sent = body.model_fields_set
        nulls = [key for key in CLASSIC_FIELDS if key in sent and counts[key] is None]
        if nulls:
            # A legacy request never accepted a null number; refuse it the same way as before.
            msg = "Input should be a valid number"
            raise RequestValidationError(
                [{"loc": ("body", key), "msg": msg, "type": "int_type"} for key in nulls]
            )
        return {key: 0 if counts[key] is None else counts[key] for key in CLASSIC_FIELDS}
    named = set(body.measured or [])
    measured = [key for key in COUNT_FIELDS if key in named]
    given = [key for key in COUNT_FIELDS if counts[key] is not None]
    if body.status == "unknown":
        if measured or given:
            raise HTTPException(status_code=422, detail=UNKNOWN_HAS_NO_NUMBERS)
        return {"status": "unknown", "measured": []}
    if not measured:
        raise HTTPException(status_code=422, detail=NOTHING_COUNTED)
    if any(counts[key] is None for key in measured):
        raise HTTPException(status_code=422, detail=MEASURED_NEEDS_NUMBERS)
    if any(key not in named for key in given):
        raise HTTPException(status_code=422, detail=ONLY_MEASURED)
    return {"status": "reported", "measured": measured, **{key: counts[key] for key in measured}}


class OutcomesListResponse(BaseModel):
    outcomes: list[Outcome]
    summary: OutcomeSummary


class OutcomeResponse(BaseModel):
    outcome: Outcome
    summary: OutcomeSummary


async def _get_account_plan_cost(account: AccountSession | None) -> float:
    if not account:
        return 0.0
    try:
        from src.services.accounts import snapshot

        snap = await snapshot(account)
        plan = (snap.get("usage") or {}).get("plan")
        # A free account is stored as "trial" (3 free runs); it costs nothing.
        if plan in ("trial", "free"):
            return 0.0
        if plan == "unlimited":
            return 29.0
        if plan == "starter":
            return 12.0
    except Exception:
        pass
    return 12.0


@router.get("", response_model=OutcomesListResponse)
async def list_outcomes(
    request: Request,
    response: Response,
    x_muse_owner: str | None = Header(default=None),
) -> OutcomesListResponse:
    """Retrieve logged outcomes and honest ROI summary for the signed-in account."""
    account = await resolve_account(request, response, require_verified=False)
    if not account:
        return OutcomesListResponse(outcomes=[], summary=summarize_outcomes([], plan_cost_usd=0.0))

    verify_workspace_owner(account, x_muse_owner)
    outcomes = await load_account_outcomes(account)
    plan_cost = await _get_account_plan_cost(account)
    summary = summarize_outcomes(outcomes, plan_cost_usd=plan_cost)
    return OutcomesListResponse(outcomes=outcomes, summary=summary)


@router.post("", response_model=OutcomeResponse)
async def create_outcome(
    body: OutcomeCreateRequest,
    request: Request,
    response: Response,
    x_muse_owner: str | None = Header(default=None),
) -> OutcomeResponse:
    """Log a verified business outcome to the signed-in account workspace."""
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner, require_binding=True)

    kwargs: dict[str, Any] = {
        "title": body.title,
        "channel": body.channel,
        "minutes": body.minutes,
        **_counts(body),
        "notes": body.notes,
        "post_id": body.post_id,
        "campaign_id": body.campaign_id,
    }
    if body.date:
        kwargs["date"] = body.date
    outcome = Outcome(**kwargs)
    saved = await save_account_outcome(account, outcome)
    all_outcomes = await load_account_outcomes(account)
    plan_cost = await _get_account_plan_cost(account)
    summary = summarize_outcomes(all_outcomes, plan_cost_usd=plan_cost)
    return OutcomeResponse(outcome=saved, summary=summary)


@router.get("/summary", response_model=OutcomeSummary)
async def get_summary(
    request: Request,
    response: Response,
    x_muse_owner: str | None = Header(default=None),
) -> OutcomeSummary:
    """Compute aggregate progress metrics from seller-logged outcomes."""
    account = await resolve_account(request, response, require_verified=False)
    if not account:
        return summarize_outcomes([], plan_cost_usd=0.0)

    verify_workspace_owner(account, x_muse_owner)
    outcomes = await load_account_outcomes(account)
    plan_cost = await _get_account_plan_cost(account)
    return summarize_outcomes(outcomes, plan_cost_usd=plan_cost)
