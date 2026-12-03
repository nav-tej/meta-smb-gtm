"""Setup Research Run & Explee Parity Phase 1 API routes (Dec 3).

Endpoints under ``/api/v1/setup``:
- POST /api/v1/setup/describe                         : free 1-sentence -> structured profile
- POST /api/v1/setup/runs                             : start/resume run (idempotency + Step 1)
- GET  /api/v1/setup/runs/{run_id}                    : poll/resume progress, ETA, cards, logs
- POST /api/v1/setup/runs/{run_id}/claim              : bind guest run to verified account
- POST /api/v1/setup/runs/{run_id}/steps/site         : Step 1 (free, preserves fixes)
- POST /api/v1/setup/runs/{run_id}/steps/market       : Steps 2+3 (Call 1, verified only)
- POST /api/v1/setup/runs/{run_id}/steps/posts        : Step 4 (Call 2, verified only)
- POST /api/v1/setup/runs/{run_id}/fix                : Right / Fix / Not me (survives re-runs)
- POST /api/v1/setup/runs/{run_id}/similar            : add & verify one similar business
- POST /api/v1/setup/runs/{run_id}/audiences/{id}/approve : approve week for one audience
- POST /api/v1/setup/runs/{run_id}/approve-week       : approve week for chosen audiences
- POST /api/v1/setup/runs/{run_id}/posts/{id}/posted  : mark a draft posted
"""

from __future__ import annotations

import logging
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Header, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from src.api.demo import _client_ip_hash
from src.api.intel import reserve_scan_crawls
from src.models.setup_run import CreatorKind, NoWebsiteAnswers
from src.services.accounts import (
    AccountSession,
    load_workspace,
    resolve_account,
    save_workspace,
    snapshot,
    verify_workspace_owner,
)
from src.services.setup_research import (
    apply_card_fix,
    apply_run_to_workspace_doc,
    approve_audience_week,
    create_new_run,
    is_blocked_research_url,
    mark_post_published,
    parse_business_description,
    refresh_all_whats_next,
    run_step_market,
    run_step_posts,
    run_step_site,
    serialize_run_response,
    verify_and_score_similar_businesses,
)
from src.services.setup_run_store import (
    RunAccessError,
    assert_can_access,
    bind_idempotency_key,
    claim_run_for_account,
    load_run,
    lookup_idempotent_run,
    save_run,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/setup", tags=["setup-research-run"])


class DescribeBusinessRequest(BaseModel):
    sentence: str = Field(min_length=3, max_length=500)


class CreateSetupRunRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    website_url: str = Field(default="", max_length=500)
    extra_urls: list[str] = Field(default_factory=list, max_length=5)
    description: str = Field(default="", max_length=500)
    no_website_answers: NoWebsiteAnswers | None = None
    creator_kind: CreatorKind | None = None
    business_name: str = Field(default="", max_length=160)
    idempotency_key: str | None = Field(default=None, max_length=128)


class SiteStepRequest(BaseModel):
    website_url: str | None = Field(default=None, max_length=500)
    extra_urls: list[str] | None = Field(default=None, max_length=5)
    description: str | None = Field(default=None, max_length=500)
    no_website_answers: NoWebsiteAnswers | None = None
    creator_kind: CreatorKind | None = None
    business_name: str | None = Field(default=None, max_length=160)


class MarketStepRequest(BaseModel):
    extra_candidates: list[dict[str, str]] = Field(default_factory=list, max_length=8)
    force: bool = False


class PostsStepRequest(BaseModel):
    audience_id: str | None = Field(default=None, max_length=100)
    force: bool = False


class CardFixRequest(BaseModel):
    target_id: str = Field(min_length=1, max_length=120)
    target_kind: Literal["site", "offer", "item", "similar", "audience", "description"]
    action: Literal["accept", "fix", "dismiss"]
    fields: dict[str, Any] = Field(default_factory=dict)


class AddSimilarBusinessRequest(BaseModel):
    url: str = Field(min_length=3, max_length=500)
    name: str = Field(default="", max_length=140)
    reason: str = Field(default="", max_length=200)


class ApproveWeekRequest(BaseModel):
    audience_ids: list[str] = Field(default_factory=list, max_length=6)
    selected_variants: dict[str, str] = Field(default_factory=dict)
    complete_onboarding: bool = True


async def _remaining_runs(account: AccountSession | None) -> int | None:
    if account is None:
        return None
    try:
        snap = await snapshot(account)
        rem = (snap.get("usage") or {}).get("remaining")
        if rem is not None:
            return int(rem)
    except Exception:
        pass
    return None


async def _persist_run_to_workspace(
    account: AccountSession | None,
    run_record: Any,
    *,
    complete_onboarding: bool = False,
) -> None:
    if account is None or not getattr(account, "email_verified", False):
        return
    try:
        ws = await load_workspace(account)
        doc = ws.get("document") if isinstance(ws.get("document"), dict) else {}
        next_doc = apply_run_to_workspace_doc(
            run_record, doc, complete_onboarding=complete_onboarding
        )
        await save_workspace(
            account,
            next_doc,
            expected_version=ws.get("version"),
            expected_owner=account.user_id,
        )
    except Exception as err:
        logger.warning("Setup run workspace sync skipped (%s)", type(err).__name__)


def _require_run_or_404(run_id: str, *, user_id: str | None) -> Any:
    run = load_run(run_id)
    if run is None:
        raise HTTPException(
            404,
            "That research run expired or could not be found. Start a fresh check.",
        )
    try:
        assert_can_access(run, user_id=user_id)
    except RunAccessError as err:
        raise HTTPException(err.status_code, err.detail) from err
    return run


@router.post("/describe")
async def describe_business(
    body: DescribeBusinessRequest,
    response: Response,
) -> dict[str, Any]:
    """Turn one plain-language sentence into an editable structured profile (free, 0 Muse calls)."""
    response.headers["Cache-Control"] = "no-store"
    profile = parse_business_description(body.sentence)
    return {
        "profile": profile.model_dump(mode="json"),
        "runs_used": 0,
        "muse_calls_used": 0,
    }


@router.post("/runs")
async def create_setup_run(
    body: CreateSetupRunRequest,
    request: Request,
    response: Response,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Start (or idempotently resume) a server-side research run and run free Step 1."""
    response.headers["Cache-Control"] = "no-store"

    has_input = bool(
        body.website_url.strip()
        or body.description.strip()
        or (
            body.no_website_answers
            and (
                body.no_website_answers.what_you_make.strip()
                or body.no_website_answers.who_its_for.strip()
                or body.no_website_answers.business_name.strip()
            )
        )
    )
    if not has_input:
        raise HTTPException(
            422,
            "Enter a website link, describe your business in a sentence, or answer the questions.",
        )

    account = await resolve_account(request, response, require_verified=False)
    if account is not None:
        verify_workspace_owner(account, x_muse_owner)

    verified = bool(account is not None and getattr(account, "email_verified", False))
    ip_h = _client_ip_hash(request)
    caller_scope = f"user:{account.user_id}" if account is not None else f"ip:{ip_h}"
    effective_key = (idempotency_key or body.idempotency_key or "").strip() or None

    if effective_key:
        existing = lookup_idempotent_run(caller_scope, effective_key)
        if existing is not None:
            try:
                assert_can_access(existing, user_id=account.user_id if account else None)
            except RunAccessError as err:
                raise HTTPException(err.status_code, err.detail) from err
            rem = await _remaining_runs(account)
            if rem is not None:
                existing.runs_remaining_snapshot = rem
            refresh_all_whats_next(existing, authenticated=verified, runs_remaining=rem)
            return {**serialize_run_response(existing), "idempotent_replay": True}

    raw_urls = [u.strip() for u in [body.website_url, *body.extra_urls] if u and u.strip()]
    crawlable = [
        norm for norm, _h, blk in (is_blocked_research_url(u) for u in raw_urls) if norm and not blk
    ]
    if crawlable:
        reserve_scan_crawls(request, response, crawlable, 15)

    rem = await _remaining_runs(account)
    run = create_new_run(
        website_url=body.website_url,
        extra_urls=body.extra_urls,
        description=body.description,
        no_website_answers=body.no_website_answers,
        creator_kind=body.creator_kind,
        business_name=body.business_name,
        idempotency_key=effective_key,
        owner_id=account.user_id if account is not None else None,
        ip_hash=ip_h,
        runs_remaining=rem,
    )
    save_run(run)
    if effective_key:
        bind_idempotency_key(caller_scope, effective_key, run)

    run = await run_step_site(run, authenticated=verified)
    await _persist_run_to_workspace(account, run, complete_onboarding=False)
    step1 = next((s for s in run.steps if s.key == "site"), None)
    return {
        **serialize_run_response(run, step="site", step_log=step1.logs if step1 else []),
        "idempotent_replay": False,
    }


@router.get("/runs/{run_id}")
async def get_setup_run(
    run_id: str,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Poll or resume a server-side setup research run with progress, ETA, steps, cards, logs."""
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=False)
    if account is not None:
        verify_workspace_owner(account, x_muse_owner)
    run = _require_run_or_404(run_id, user_id=account.user_id if account else None)
    verified = bool(account is not None and getattr(account, "email_verified", False))
    rem = await _remaining_runs(account)
    if rem is not None:
        run.runs_remaining_snapshot = rem
    refresh_all_whats_next(run, authenticated=verified, runs_remaining=rem)
    return serialize_run_response(run)


@router.post("/runs/{run_id}/claim")
async def claim_setup_run(
    run_id: str,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Attach an unclaimed guest run to the signed-in verified account (one claim per run)."""
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner)
    try:
        run = claim_run_for_account(run_id, account.user_id)
    except RunAccessError as err:
        raise HTTPException(err.status_code, err.detail) from err
    rem = await _remaining_runs(account)
    if rem is not None:
        run.runs_remaining_snapshot = rem
    if run.status == "needs_account":
        run.status = "site_ready"
        run.current_step = 2
        for st in run.steps:
            if st.key == "market" and st.status == "needs_account":
                st.status = "pending"
    refresh_all_whats_next(run, authenticated=True, runs_remaining=rem)
    save_run(run)
    await _persist_run_to_workspace(account, run, complete_onboarding=False)
    return {"claimed": True, **serialize_run_response(run)}


@router.post("/runs/{run_id}/steps/site")
async def run_site_step(
    run_id: str,
    body: SiteStepRequest,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Step 1 endpoint: free deterministic site reading (preserves seller fixes on re-run)."""
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=False)
    if account is not None:
        verify_workspace_owner(account, x_muse_owner)
    run = _require_run_or_404(run_id, user_id=account.user_id if account else None)

    if body.website_url is not None:
        run.website_url = body.website_url.strip()[:500]
    if body.extra_urls is not None:
        run.extra_urls = [u.strip()[:500] for u in body.extra_urls if u and u.strip()][:5]
    if body.description is not None:
        run.description = body.description.strip()[:500]
    if body.no_website_answers is not None:
        run.no_website_answers = body.no_website_answers
    if body.creator_kind is not None:
        run.creator_kind = body.creator_kind
    if body.business_name is not None:
        run.business_name = body.business_name.strip()[:160]

    raw_urls = [u for u in [run.website_url, *run.extra_urls] if u]
    crawlable = [
        norm for norm, _h, blk in (is_blocked_research_url(u) for u in raw_urls) if norm and not blk
    ]
    if crawlable:
        reserve_scan_crawls(request, response, crawlable, 15)

    verified = bool(account is not None and getattr(account, "email_verified", False))
    run = await run_step_site(run, authenticated=verified)
    await _persist_run_to_workspace(account, run, complete_onboarding=False)
    step1 = next((s for s in run.steps if s.key == "site"), None)
    return serialize_run_response(run, step="site", step_log=step1.logs if step1 else [])


@router.post("/runs/{run_id}/steps/market")
async def run_market_step(
    run_id: str,
    body: MarketStepRequest,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Steps 2 & 3 endpoint: verified accounts only. Onboarding Muse call 1 + crawl fit scores."""
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner)

    run = _require_run_or_404(run_id, user_id=account.user_id)
    if run.owner_id is None:
        run = claim_run_for_account(run_id, account.user_id)
    rem = await _remaining_runs(account)
    if rem is not None:
        run.runs_remaining_snapshot = rem

    run = await run_step_market(
        run,
        authenticated=True,
        extra_candidates=body.extra_candidates,
        force=body.force,
    )
    await _persist_run_to_workspace(account, run, complete_onboarding=False)
    step2 = next((s for s in run.steps if s.key == "market"), None)
    step3 = next((s for s in run.steps if s.key == "audiences"), None)
    combined_logs = [*(step2.logs if step2 else []), *(step3.logs if step3 else [])]
    return serialize_run_response(run, step="market", step_log=combined_logs)


@router.post("/runs/{run_id}/steps/posts")
async def run_posts_step(
    run_id: str,
    body: PostsStepRequest,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Step 4 endpoint: verified accounts only. Onboarding call 2 -> first post + 3 variants."""
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner)

    run = _require_run_or_404(run_id, user_id=account.user_id)
    if run.owner_id is None:
        run = claim_run_for_account(run_id, account.user_id)
    rem = await _remaining_runs(account)
    if rem is not None:
        run.runs_remaining_snapshot = rem

    try:
        run = await run_step_posts(
            run,
            authenticated=True,
            audience_id=body.audience_id,
            force=body.force,
        )
    except ValueError as err:
        raise HTTPException(422, str(err)) from err

    await _persist_run_to_workspace(account, run, complete_onboarding=False)
    step4 = next((s for s in run.steps if s.key == "posts"), None)
    return serialize_run_response(run, step="posts", step_log=step4.logs if step4 else [])


@router.post("/runs/{run_id}/fix")
async def fix_run_card(
    run_id: str,
    body: CardFixRequest,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Apply Right / Fix / Not me to any card; saved on the run so fixes survive re-runs."""
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=False)
    if account is not None:
        verify_workspace_owner(account, x_muse_owner)
    run = _require_run_or_404(run_id, user_id=account.user_id if account else None)
    verified = bool(account is not None and getattr(account, "email_verified", False))

    run = apply_card_fix(
        run,
        target_id=body.target_id,
        target_kind=body.target_kind,
        action=body.action,
        fields=body.fields,
        authenticated=verified,
    )
    await _persist_run_to_workspace(account, run, complete_onboarding=False)
    return {"fixed": True, **serialize_run_response(run)}


@router.post("/runs/{run_id}/similar")
async def add_similar_business(
    run_id: str,
    body: AddSimilarBusinessRequest,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Verify and score one seller-added similar business URL (free crawl, 0-5 x 3 fit criteria)."""
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=False)
    if account is not None:
        verify_workspace_owner(account, x_muse_owner)
    run = _require_run_or_404(run_id, user_id=account.user_id if account else None)

    norm, host, blocked = is_blocked_research_url(body.url)
    if blocked or not norm:
        raise HTTPException(
            422,
            f"{host or 'That link'} does not allow automatic reading. Use their own website.",
        )
    reserve_scan_crawls(request, response, [norm], 5)

    verified_cards, logs = await verify_and_score_similar_businesses(
        run, [{"url": norm, "name": body.name, "reason": body.reason}]
    )
    if not verified_cards:
        raise HTTPException(
            422,
            f"We couldn't read public pages on {host}. Check the address or try another site.",
        )
    added = verified_cards[0].model_copy(update={"seller_edited": True, "status": "accepted"})
    existing_domains = {b.domain for b in run.similar_businesses}
    if added.domain in existing_domains:
        run.similar_businesses = [
            added if b.domain == added.domain else b for b in run.similar_businesses
        ]
    else:
        run.similar_businesses = [added, *run.similar_businesses][:8]
    save_run(run)
    await _persist_run_to_workspace(account, run, complete_onboarding=False)
    return {"added": added.model_dump(mode="json"), **serialize_run_response(run, step_log=logs)}


@router.post("/runs/{run_id}/audiences/{audience_id}/approve")
async def approve_single_audience_week(
    run_id: str,
    audience_id: str,
    request: Request,
    response: Response,
    body: ApproveWeekRequest | None = None,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Approve this week's plan for one audience campaign."""
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner)
    run = _require_run_or_404(run_id, user_id=account.user_id)
    if run.owner_id is None:
        run = claim_run_for_account(run_id, account.user_id)
    req = body or ApproveWeekRequest()
    run = approve_audience_week(
        run,
        audience_ids=[audience_id],
        selected_variants=req.selected_variants,
    )
    await _persist_run_to_workspace(account, run, complete_onboarding=req.complete_onboarding)
    return {"approved": True, **serialize_run_response(run)}


@router.post("/runs/{run_id}/approve-week")
async def approve_run_week(
    run_id: str,
    body: ApproveWeekRequest,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Approve this week's plan for the chosen audience campaigns and persist to workspace."""
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner)
    run = _require_run_or_404(run_id, user_id=account.user_id)
    if run.owner_id is None:
        run = claim_run_for_account(run_id, account.user_id)
    run = approve_audience_week(
        run,
        audience_ids=body.audience_ids or None,
        selected_variants=body.selected_variants,
    )
    await _persist_run_to_workspace(account, run, complete_onboarding=body.complete_onboarding)
    return {"approved": True, **serialize_run_response(run)}


@router.post("/runs/{run_id}/posts/{post_id}/posted")
async def mark_run_post_published(
    run_id: str,
    post_id: str,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Mark a draft as posted by the seller and update its audience's 'what's next' state."""
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner)
    run = _require_run_or_404(run_id, user_id=account.user_id)
    try:
        run = mark_post_published(run, post_id)
    except KeyError as err:
        raise HTTPException(404, str(err)) from err
    await _persist_run_to_workspace(account, run, complete_onboarding=False)
    return {"marked_posted": True, **serialize_run_response(run)}
