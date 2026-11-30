"""Authenticated daily YouTube API data retention job."""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException

from src.config import get_settings
from src.services.youtube_purge import purge_expired

router = APIRouter(tags=["youtube"])


@router.get("/youtube/purge", include_in_schema=False)
async def purge(authorization: Annotated[str | None, Header()] = None) -> dict[str, int]:
    secret = get_settings().cron_secret.strip()
    if not secret:
        raise HTTPException(404, "Scheduled jobs are off until the cron secret is set.")
    if not authorization or not hmac.compare_digest(
        authorization.encode(), f"Bearer {secret}".encode()
    ):
        raise HTTPException(401, "This scheduled check needs the cron secret.")
    return await purge_expired()
