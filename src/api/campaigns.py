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
    CampaignCreateRequest,
    CampaignListResponse,
    CampaignResponse,
    CampaignUpdateRequest,
)
from src.services import campaigns as service
from src.services.accounts import (
    load_workspace,
    resolve_account,
    save_workspace,
    trusted_mutation,
    verify_workspace_owner,
)

router = APIRouter(prefix="/campaigns", tags=["campaigns"])

STALE = "Your workspace changed in another tab. Reload before changing campaigns."


def _document(ws: dict[str, Any]) -> dict[str, Any]:
    doc = ws.get("document")
    return dict(doc) if isinstance(doc, dict) else {}


def _research_live() -> bool:
    return bool(getattr(get_settings(), "research_run_live", False))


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
    return CampaignListResponse(
        campaigns=[service.view(c, doc, research_live=live) for c in service.campaigns(doc)],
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
    response.headers["Cache-Control"] = "no-store"
    trusted_mutation(request)
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner, body.expected_owner, require_binding=True)
    ws = await load_workspace(account)
    version = int(ws.get("version") or 0)
    if body.expected_version is not None and body.expected_version != version:
        return JSONResponse(status_code=409, content={"detail": STALE, "server_version": version})
    try:
        doc, campaign, created = service.create(_document(ws), body)
    except service.CampaignError as err:
        raise HTTPException(err.status_code, err.detail) from err
    if created:
        saved = await save_workspace(
            account, doc, expected_version=ws.get("version"), expected_owner=account.user_id
        )
        version = int(saved.get("version") or version + 1)
    return CampaignResponse(
        campaign=service.view(campaign, doc, research_live=_research_live()),
        created=created,
        version=version,
    )


@router.patch("/{campaign_id}", response_model=CampaignResponse)
async def update_campaign(
    body: CampaignUpdateRequest,
    request: Request,
    response: Response,
    campaign_id: Annotated[str, Path(pattern=CAMPAIGN_ID_PATTERN)],
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> CampaignResponse | JSONResponse:
    """Pause, archive, resume, or change a campaign's channel, goal or weekly minutes."""
    response.headers["Cache-Control"] = "no-store"
    trusted_mutation(request)
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner, body.expected_owner, require_binding=True)
    ws = await load_workspace(account)
    version = int(ws.get("version") or 0)
    if body.expected_version is not None and body.expected_version != version:
        return JSONResponse(status_code=409, content={"detail": STALE, "server_version": version})
    try:
        doc, campaign, changed = service.update(_document(ws), campaign_id, body)
    except service.CampaignError as err:
        raise HTTPException(err.status_code, err.detail) from err
    if changed:
        saved = await save_workspace(
            account, doc, expected_version=ws.get("version"), expected_owner=account.user_id
        )
        version = int(saved.get("version") or version + 1)
    return CampaignResponse(
        campaign=service.view(campaign, doc, research_live=_research_live()),
        created=False,
        version=version,
    )
