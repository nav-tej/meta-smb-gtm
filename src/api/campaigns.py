"""Campaign routes (Dec 9): list, create and change a seller's campaigns.

Thin: guards, one workspace read, one compare-and-set save. The rules live in
`src/services/campaigns.py`. No model calls and no runs. Contract:
docs/launch/CAMPAIGN_CONTRACT_DEC09.md.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException, Path, Request, Response
from fastapi.responses import JSONResponse

from src.config import get_settings
from src.models.campaigns import (
    CAMPAIGN_ID_PATTERN,
    CAMPAIGN_POST_ID_PATTERN,
    DESTINATION_ID_PATTERN,
    CampaignCreateRequest,
    CampaignListResponse,
    CampaignPostCreateRequest,
    CampaignPostResponse,
    CampaignPostUpdateRequest,
    CampaignResponse,
    CampaignUpdateRequest,
    DestinationCreateRequest,
    DestinationDeleteRequest,
    MarketResponse,
)
from src.services import campaigns as service
from src.services.accounts import (
    AccountSession,
    load_workspace,
    resolve_account,
    save_workspace,
    trusted_mutation,
    verify_workspace_owner,
)

router = APIRouter(prefix="/campaigns", tags=["campaigns"])
market_router = APIRouter(prefix="/market", tags=["campaigns"])

STALE = "Your workspace changed in another tab. Reload before changing campaigns."
UNREADABLE = "This campaign can't be changed here. Reload."


def _document(ws: dict[str, Any]) -> dict[str, Any]:
    doc = ws.get("document")
    return dict(doc) if isinstance(doc, dict) else {}


def _research_live() -> bool:
    return bool(getattr(get_settings(), "research_run_live", False))


def _error(response: Response, status: int, content: dict[str, Any]) -> JSONResponse:
    """An error answer that keeps what this request already set: no-store and a refreshed
    session (a dropped refresh cookie leaves the browser holding a used token)."""
    out = JSONResponse(status_code=status, content=content)
    for key, value in response.headers.items():
        if key.lower() in {"cache-control", "set-cookie"}:
            out.headers.append(key, value)
    return out


def _stale(response: Response, version: int) -> JSONResponse:
    return _error(response, 409, {"detail": STALE, "server_version": version})


async def _guard(
    request: Request,
    response: Response,
    x_muse_owner: str | None,
    expected_owner: str | None,
) -> AccountSession:
    """A campaign write's guards, in order: same site, signed in and verified, owner-bound."""
    response.headers["Cache-Control"] = "no-store"
    trusted_mutation(request)
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner, expected_owner, require_binding=True)
    return account


async def _save(
    account: AccountSession, ws: dict[str, Any], doc: dict[str, Any], response: Response
) -> int | JSONResponse:
    """Compare-and-set save. A write that lost a race gets 409 with the version that won."""
    try:
        saved = await save_workspace(
            account, doc, expected_version=ws.get("version"), expected_owner=account.user_id
        )
    except HTTPException as err:
        if err.status_code != 409:
            raise
        fresh = await load_workspace(account)
        return _stale(response, int(fresh.get("version") or 0))
    return int(saved.get("version") or int(ws.get("version") or 0) + 1)


@router.get("", response_model=CampaignListResponse)
async def list_campaigns(
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> CampaignListResponse:
    """The owner's campaigns, each with what to do next."""
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner)
    ws = await load_workspace(account)
    doc = _document(ws)
    live = _research_live()
    logged = service.logged_for(doc)
    return CampaignListResponse(
        campaigns=[
            service.safe_view(c, doc, research_live=live, logged=logged)
            for c in service.campaigns(doc)
        ],
        version=int(ws.get("version") or 0),
    )


@router.post("", response_model=CampaignResponse)
async def create_campaign(
    body: CampaignCreateRequest,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> CampaignResponse | JSONResponse:
    """Start a campaign for one research audience. Retries return the same campaign."""
    account = await _guard(request, response, x_muse_owner, body.expected_owner)
    ws = await load_workspace(account)
    version = int(ws.get("version") or 0)
    if body.expected_version != version:
        return _stale(response, version)
    try:
        doc, campaign, created = service.create(_document(ws), body)
    except service.CampaignError as err:
        return _error(response, err.status_code, {"detail": err.detail})
    result = service.safe_view(campaign, doc, research_live=_research_live())
    if created:
        saved = await _save(account, ws, doc, response)
        if isinstance(saved, JSONResponse):
            return saved
        version = saved
    return CampaignResponse(campaign=result, created=created, version=version)


@router.patch("/{campaign_id}", response_model=CampaignResponse)
async def update_campaign(
    body: CampaignUpdateRequest,
    request: Request,
    response: Response,
    campaign_id: Annotated[str, Path(pattern=CAMPAIGN_ID_PATTERN)],
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> CampaignResponse | JSONResponse:
    """Pause, archive, resume, or change a campaign's channel, goal or weekly minutes."""
    account = await _guard(request, response, x_muse_owner, body.expected_owner)
    ws = await load_workspace(account)
    version = int(ws.get("version") or 0)
    if body.expected_version != version:
        return _stale(response, version)
    try:
        doc, campaign, changed = service.update(_document(ws), campaign_id, body)
    except service.CampaignError as err:
        return _error(response, err.status_code, {"detail": err.detail})
    result = service.safe_view(campaign, doc, research_live=_research_live())
    if changed:
        saved = await _save(account, ws, doc, response)
        if isinstance(saved, JSONResponse):
            return saved
        version = saved
    return CampaignResponse(campaign=result, created=False, version=version)


@router.post("/{campaign_id}/posts", response_model=CampaignPostResponse)
async def create_campaign_post(
    body: CampaignPostCreateRequest,
    request: Request,
    response: Response,
    campaign_id: Annotated[str, Path(pattern=CAMPAIGN_ID_PATTERN)],
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> CampaignPostResponse | JSONResponse:
    account = await _guard(request, response, x_muse_owner, body.expected_owner)
    ws = await load_workspace(account)
    doc = _document(ws)
    version = int(ws.get("version") or 0)
    # A retry may carry the version from before the first successful save.
    prior = next(
        (
            p
            for p in service.campaign_posts(doc, campaign_id)
            if p.get("request_id") == body.request_id
        ),
        None,
    )
    if prior is not None:
        return CampaignPostResponse(post=prior, version=version)
    if body.expected_version != version:
        return _stale(response, version)
    try:
        doc, post, created = service.create_post(doc, campaign_id, body.request_id)
    except service.CampaignError as err:
        return _error(response, err.status_code, {"detail": err.detail})
    saved = await _save(account, ws, doc, response)
    if isinstance(saved, JSONResponse):
        return saved
    return CampaignPostResponse(post=post, created=created, version=saved)


@router.patch("/{campaign_id}/posts/{post_id}", response_model=CampaignPostResponse)
async def update_campaign_post(
    body: CampaignPostUpdateRequest,
    request: Request,
    response: Response,
    campaign_id: Annotated[str, Path(pattern=CAMPAIGN_ID_PATTERN)],
    post_id: Annotated[str, Path(pattern=CAMPAIGN_POST_ID_PATTERN)],
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> CampaignPostResponse | JSONResponse:
    account = await _guard(request, response, x_muse_owner, body.expected_owner)
    ws = await load_workspace(account)
    version = int(ws.get("version") or 0)
    # An explicit null changes nothing (a null status would leave the post in no state).
    changes = body.model_dump(
        exclude_unset=True, exclude_none=True, exclude={"expected_owner", "expected_version"}
    )
    if changes == {"status": "posted"}:
        prior = next(
            (
                p
                for p in service.campaign_posts(_document(ws), campaign_id)
                if p.get("id") == post_id
            ),
            None,
        )
        if prior is not None and prior.get("status") == "posted":
            return CampaignPostResponse(post=prior, version=version)
    if body.expected_version != version:
        return _stale(response, version)
    try:
        doc, post, changed = service.update_post(_document(ws), campaign_id, post_id, changes)
    except service.CampaignError as err:
        return _error(response, err.status_code, {"detail": err.detail})
    if changed:
        saved = await _save(account, ws, doc, response)
        if isinstance(saved, JSONResponse):
            return saved
        version = saved
    return CampaignPostResponse(post=post, version=version)


@router.post("/{campaign_id}/destinations", response_model=CampaignResponse)
async def add_destination(
    body: DestinationCreateRequest,
    request: Request,
    response: Response,
    campaign_id: Annotated[str, Path(pattern=CAMPAIGN_ID_PATTERN)],
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> CampaignResponse | JSONResponse:
    """Add a public place to share this campaign's posts. A repeat address is kept once."""
    account = await _guard(request, response, x_muse_owner, body.expected_owner)
    ws = await load_workspace(account)
    version = int(ws.get("version") or 0)
    if body.expected_version != version:
        return _stale(response, version)
    try:
        doc, _destination, changed = service.add_destination(_document(ws), campaign_id, body)
    except service.CampaignError as err:
        return _error(response, err.status_code, {"detail": err.detail})
    campaign = next((c for c in service.campaigns(doc) if c.id == campaign_id), None)
    if campaign is None:
        return _error(response, 409, {"detail": UNREADABLE})
    result = service.safe_view(campaign, doc, research_live=_research_live())
    if changed:
        saved = await _save(account, ws, doc, response)
        if isinstance(saved, JSONResponse):
            return saved
        version = saved
    return CampaignResponse(campaign=result, version=version)


@router.delete("/{campaign_id}/destinations/{destination_id}", response_model=CampaignResponse)
async def remove_destination(
    body: DestinationDeleteRequest,
    request: Request,
    response: Response,
    campaign_id: Annotated[str, Path(pattern=CAMPAIGN_ID_PATTERN)],
    destination_id: Annotated[str, Path(pattern=DESTINATION_ID_PATTERN)],
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> CampaignResponse | JSONResponse:
    """Remove one place. The JSON body carries `expected_owner` and `expected_version`."""
    account = await _guard(request, response, x_muse_owner, body.expected_owner)
    ws = await load_workspace(account)
    version = int(ws.get("version") or 0)
    if body.expected_version != version:
        return _stale(response, version)
    try:
        doc, campaign = service.remove_destination(_document(ws), campaign_id, destination_id)
    except service.CampaignError as err:
        return _error(response, err.status_code, {"detail": err.detail})
    result = service.safe_view(campaign, doc, research_live=_research_live())
    saved = await _save(account, ws, doc, response)
    if isinstance(saved, JSONResponse):
        return saved
    return CampaignResponse(campaign=result, version=saved)


@market_router.get("", response_model=MarketResponse)
async def get_market(
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> MarketResponse:
    """Setup research laid out to choose from: offer, buyer searches, comparisons, audiences.

    A read of saved records only: no crawl, no model call, no run.
    """
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner)
    ws = await load_workspace(account)
    result = service.market(_document(ws))
    result.version = int(ws.get("version") or 0)
    return result
