"""Growth memory API routes (Dec 28, GROWTH_MEMORY_PLAN_DEC28.md P1).

Thin owner-bound routes for Profile's "What we've learned" panel:
- GET /api/v1/growth-memory
- PUT /api/v1/growth-memory/objective
- POST /api/v1/growth-memory/learnings/{learning_id}/dismiss
- POST /api/v1/growth-memory/learnings/{learning_id}/restore
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException, Path, Request, Response
from fastapi.responses import JSONResponse

from src.models.growth_memory import (
    LEARNING_ID_PATTERN,
    GrowthMemoryResponse,
    LearningActionRequest,
    ObjectiveUpdateRequest,
)
from src.services import accounts as accounts_service
from src.services import growth_memory as service
from src.services.accounts import (
    AccountSession,
    trusted_mutation,
    verify_workspace_owner,
)

_ORIG_RESOLVE = accounts_service.resolve_account
_ORIG_LOAD = accounts_service.load_workspace
_ORIG_SAVE = accounts_service.save_workspace
resolve_account = _ORIG_RESOLVE
load_workspace = _ORIG_LOAD
save_workspace = _ORIG_SAVE


async def _resolve_account(*args: Any, **kwargs: Any) -> AccountSession | None:
    fn = (
        resolve_account
        if resolve_account is not _ORIG_RESOLVE
        else accounts_service.resolve_account
    )
    return await fn(*args, **kwargs)


async def _load_workspace(*args: Any, **kwargs: Any) -> dict[str, Any]:
    fn = load_workspace if load_workspace is not _ORIG_LOAD else accounts_service.load_workspace
    return await fn(*args, **kwargs)


async def _save_workspace(*args: Any, **kwargs: Any) -> dict[str, Any]:
    fn = save_workspace if save_workspace is not _ORIG_SAVE else accounts_service.save_workspace
    return await fn(*args, **kwargs)


router = APIRouter(prefix="/growth-memory", tags=["growth-memory"])

STALE = "Your workspace changed in another tab. Reload before updating what we learned."


def _document(ws: dict[str, Any]) -> dict[str, Any]:
    doc = ws.get("document")
    return dict(doc) if isinstance(doc, dict) else {}


def _error(response: Response, status: int, content: dict[str, Any]) -> JSONResponse:
    out = JSONResponse(status_code=status, content=content)
    for key, value in response.headers.items():
        if key.lower() in {"cache-control", "set-cookie"}:
            out.headers.append(key, value)
    return out


def _stale(response: Response, version: int, doc: dict[str, Any]) -> JSONResponse:
    return _error(
        response,
        409,
        {
            "detail": STALE,
            "server_version": version,
            "server_memory": service.read_memory(doc).model_dump(mode="json"),
        },
    )


async def _guard(
    request: Request,
    response: Response,
    x_muse_owner: str | None,
    expected_owner: str | None,
) -> AccountSession:
    response.headers["Cache-Control"] = "no-store"
    trusted_mutation(request)
    account = await _resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner, expected_owner, require_binding=True)
    return account


async def _save(
    account: AccountSession, ws: dict[str, Any], doc: dict[str, Any], response: Response
) -> int | JSONResponse:
    try:
        saved = await _save_workspace(
            account, doc, expected_version=ws.get("version"), expected_owner=account.user_id
        )
    except HTTPException as err:
        if err.status_code != 409:
            raise
        fresh = await _load_workspace(account)
        return _stale(response, int(fresh.get("version") or 0), _document(fresh))
    return int(saved.get("version") or int(ws.get("version") or 0) + 1)


@router.get("", response_model=GrowthMemoryResponse)
async def get_growth_memory(
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> GrowthMemoryResponse:
    """Read the owner's summarized growth memory (no crawl, no model call)."""
    response.headers["Cache-Control"] = "no-store"
    account = await _resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner)
    ws = await _load_workspace(account)
    doc = _document(ws)
    return GrowthMemoryResponse(
        memory=service.read_memory(doc),
        version=int(ws.get("version") or 0),
        owner_id=account.user_id,
    )


@router.put("/objective", response_model=GrowthMemoryResponse)
async def update_objective(
    body: ObjectiveUpdateRequest,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> GrowthMemoryResponse | JSONResponse:
    """Save the seller's own objective."""
    account = await _guard(request, response, x_muse_owner, body.expected_owner)
    ws = await _load_workspace(account)
    doc = _document(ws)
    version = int(ws.get("version") or 0)
    if body.expected_version != version:
        return _stale(response, version, doc)
    try:
        next_doc, memory, changed = service.set_objective(doc, body.objective)
    except service.GrowthMemoryError as err:
        return _error(response, err.status_code, {"detail": err.detail})
    if changed:
        saved = await _save(account, ws, next_doc, response)
        if isinstance(saved, JSONResponse):
            return saved
        version = saved
    return GrowthMemoryResponse(memory=memory, version=version, owner_id=account.user_id)


@router.post("/learnings/{learning_id}/dismiss", response_model=GrowthMemoryResponse)
async def dismiss_learning(
    body: LearningActionRequest,
    request: Request,
    response: Response,
    learning_id: Annotated[str, Path(pattern=LEARNING_ID_PATTERN)],
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> GrowthMemoryResponse | JSONResponse:
    """Mark one learning as 'Not true' (seller_dismissed)."""
    account = await _guard(request, response, x_muse_owner, body.expected_owner)
    ws = await _load_workspace(account)
    doc = _document(ws)
    version = int(ws.get("version") or 0)
    if body.expected_version != version:
        return _stale(response, version, doc)
    try:
        next_doc, memory, changed = service.dismiss_learning(doc, learning_id)
    except service.GrowthMemoryError as err:
        return _error(response, err.status_code, {"detail": err.detail})
    if changed:
        saved = await _save(account, ws, next_doc, response)
        if isinstance(saved, JSONResponse):
            return saved
        version = saved
    return GrowthMemoryResponse(memory=memory, version=version, owner_id=account.user_id)


@router.post("/learnings/{learning_id}/restore", response_model=GrowthMemoryResponse)
async def restore_learning(
    body: LearningActionRequest,
    request: Request,
    response: Response,
    learning_id: Annotated[str, Path(pattern=LEARNING_ID_PATTERN)],
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> GrowthMemoryResponse | JSONResponse:
    """Restore a previously dismissed learning to active."""
    account = await _guard(request, response, x_muse_owner, body.expected_owner)
    ws = await _load_workspace(account)
    doc = _document(ws)
    version = int(ws.get("version") or 0)
    if body.expected_version != version:
        return _stale(response, version, doc)
    try:
        next_doc, memory, changed = service.restore_learning(doc, learning_id)
    except service.GrowthMemoryError as err:
        return _error(response, err.status_code, {"detail": err.detail})
    if changed:
        saved = await _save(account, ws, next_doc, response)
        if isinstance(saved, JSONResponse):
            return saved
        version = saved
    return GrowthMemoryResponse(memory=memory, version=version, owner_id=account.user_id)
