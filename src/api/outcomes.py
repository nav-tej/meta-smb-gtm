"""Track F: Outcomes and progress endpoints."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field

from src.models.campaigns import REQUEST_ID_PATTERN
from src.models.outcome import (
    CLASSIC_FIELDS,
    COUNT_FIELDS,
    NEW_FIELDS,
    Outcome,
    OutcomeCount,
    OutcomeStatus,
    OutcomeSummary,
    StarterGoal,
)
from src.services.accounts import AccountSession, resolve_account, verify_workspace_owner
from src.services.outcomes import (
    GoalChanged,
    OutcomeError,
    load_account_results,
    save_account_outcome,
    summarize_outcomes,
)

router = APIRouter(prefix="/outcomes", tags=["outcomes"])

NEW_COUNTS_NEED_MEASURED = "Say which numbers you counted to log signups, inquiries or bookings."
NOTHING_COUNTED = "Add a number you counted, or choose I don't know."
MEASURED_NEEDS_NUMBERS = "Add a number for each result you counted."
ONLY_MEASURED = "Send only the numbers you counted."
UNKNOWN_HAS_NO_NUMBERS = "A result you don't know yet has no numbers."

# A count is a whole JSON number: never true or false, text or a fraction (Dec 23). Revenue may be
# a whole or decimal number, never text or a non-finite value ("Infinity").
Count = Annotated[int, Field(ge=0, strict=True)]
Money = Annotated[float, Field(ge=0.0, strict=True, allow_inf_nan=False)]


class OutcomeCreateRequest(BaseModel):
    """A result to log. With `measured` (or `status`) it is typed: exactly the counts named in
    `measured` are numbers, every other count is null, and `status: unknown` ("I don't know")
    has no numbers at all. Without them it is a legacy client (today's progress page): a missing
    classic count is stored as 0, as before. "Check later" never reaches the server; the page
    keeps it as a reminder only.

    `request_id` (Dec 23) is the page's retry key: the same key and content return the saved
    result without a second save; the same key with other content gets 409. There is no
    `primary_metric` here: the server stamps the count the page asks for. To correct a typed
    result send its id and latest updated_at (created_at before the first correction)."""

    title: str = Field(min_length=1, max_length=150)
    date: str | None = None
    channel: str = Field(default="site", max_length=50)
    minutes: int = Field(default=15, ge=0)
    reach: Count | None = None
    clicks: Count | None = None
    orders: Count | None = None
    revenue: Money | None = None
    signups: Count | None = None
    inquiries: Count | None = None
    bookings: Count | None = None
    measured: list[OutcomeCount] | None = Field(default=None, max_length=len(COUNT_FIELDS))
    status: OutcomeStatus | None = None
    notes: str | None = Field(default=None, max_length=500)
    post_id: str | None = Field(default=None, max_length=120)
    campaign_id: str | None = Field(default=None, max_length=20)
    request_id: str | None = Field(default=None, pattern=REQUEST_ID_PATTERN)
    previous_result_id: str | None = Field(default=None, min_length=1, max_length=120)
    previous_updated_at: str | None = Field(default=None, min_length=1, max_length=64)
    starter_goal: StarterGoal | None = None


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
    # Dec 23: why part of the link was left off ("Saved, but not linked..."), for the page.
    link_note: str | None = None
    # Dec 23: a retry of a result already saved. Nothing new was written or counted.
    already_saved: bool = False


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
    # A failed read answers 503 (SupabaseError), never an empty history the page could believe.
    results = await load_account_results(account)
    plan_cost = await _get_account_plan_cost(account)
    summary = summarize_outcomes(
        results.outcomes, plan_cost_usd=plan_cost, current_count=results.current_count
    )
    return OutcomesListResponse(outcomes=results.outcomes, summary=summary)


@router.post("", response_model=OutcomeResponse)
async def create_outcome(
    body: OutcomeCreateRequest,
    request: Request,
    response: Response,
    x_muse_owner: str | None = Header(default=None),
    x_muse_expected_metric: str | None = Header(
        default=None, pattern=r"^(orders|inquiries|signups|bookings)$"
    ),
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
        "request_id": body.request_id,
        "starter_goal": body.starter_goal,
    }
    if body.date:
        kwargs["date"] = body.date
    outcome = Outcome(**kwargs)
    if body.starter_goal and (outcome.legacy or body.campaign_id or body.post_id):
        raise HTTPException(422, "Open your starter separately to log its result.")
    try:
        saved = await save_account_outcome(
            account,
            outcome,
            previous_result_id=body.previous_result_id,
            previous_updated_at=body.previous_updated_at,
            expected_metric=x_muse_expected_metric,
        )
    except GoalChanged as err:
        raise HTTPException(
            status_code=409, detail=err.detail, headers={"X-Muse-Current-Goal": err.question}
        ) from None
    except OutcomeError as err:
        raise HTTPException(status_code=err.status_code, detail=err.detail) from None
    # The summary comes from the history the save wrote: no second read that could fail after
    # the save and report an empty history.
    plan_cost = await _get_account_plan_cost(account)
    summary = summarize_outcomes(
        saved.results.outcomes, plan_cost_usd=plan_cost, current_count=saved.results.current_count
    )
    return OutcomeResponse(
        outcome=saved.outcome,
        summary=summary,
        link_note=saved.link_note,
        already_saved=saved.already_saved,
    )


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
    results = await load_account_results(account)
    plan_cost = await _get_account_plan_cost(account)
    return summarize_outcomes(
        results.outcomes, plan_cost_usd=plan_cost, current_count=results.current_count
    )
