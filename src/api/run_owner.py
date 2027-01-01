"""Bind optional run personalization to the seller who opened the workspace."""

from typing import Any

from fastapi import Request, Response

from src.services import accounts


async def run_workspace(
    request: Request, response: Response, *, load: bool = True
) -> tuple[accounts.AccountSession | None, dict[str, Any]]:
    """Guests, sample pages and older clients without a binding run without saved context."""
    owner = request.headers.get("x-muse-owner")
    if not owner:
        return None, {}
    account = await accounts.resolve_account(request, response, require_verified=True)
    assert account is not None
    accounts.verify_workspace_owner(account, owner, require_binding=True)
    if not load or request.query_params.get("workspace", "own") != "own":
        return None, {}
    response.headers["Cache-Control"] = "no-store"
    try:
        ws = await accounts.load_workspace(account)
    except Exception:
        # An unpersonalized fallback must not update a workspace it could not read.
        return None, {}
    accounts.verify_workspace_owner(account, ws.get("owner_id"))
    return account, ws.get("document") or {}
