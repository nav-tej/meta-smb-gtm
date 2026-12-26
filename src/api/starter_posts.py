"""The starter post route: Create saves a starter post once the seller marks it posted."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, Request, Response

from src.models.starter_posts import StarterPostRequest, StarterPostResponse
from src.services import starter_posts
from src.services.accounts import resolve_account, trusted_mutation, verify_workspace_owner

router = APIRouter(prefix="/starter-posts", tags=["starter-posts"])


@router.post("", response_model=StarterPostResponse)
async def mark_starter_posted(
    body: StarterPostRequest,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> StarterPostResponse:
    """Save the seller's starter post as posted: its title, channel and date, never its words.
    A second tap on the same starter returns the saved post."""
    response.headers["Cache-Control"] = "no-store"
    trusted_mutation(request)
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner, body.expected_owner, require_binding=True)
    return await starter_posts.mark_posted(account, body)
