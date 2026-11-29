"""Read public YouTube Data API v3 metadata; no YouTube pages, feeds, or OAuth."""

from __future__ import annotations

import json
import logging
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from src.config import get_settings

logger = logging.getLogger(__name__)
API_BASE = "https://www.googleapis.com/youtube/v3/"
MAX_RESPONSE_BYTES = 512 * 1024
MISSING_KEY = "Channel import is not set up yet. Paste video links instead."


class YouTubeChannelError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        self.user_message, self.status_code = message, status_code
        super().__init__(message)


class APIPage(BaseModel):
    items: list[dict[str, Any]] = Field(default_factory=list, max_length=50)


async def read_page(
    client: httpx.AsyncClient,
    endpoint: Literal["channels", "playlistItems", "videos"],
    params: dict[str, str],
) -> list[dict[str, Any]]:
    key = get_settings().youtube_api_key.strip()
    if not key:
        raise YouTubeChannelError(MISSING_KEY, 503)
    try:
        async with client.stream(
            "GET",
            API_BASE + endpoint,
            params=params,
            headers={"x-goog-api-key": key},
            follow_redirects=False,
        ) as response:
            if response.status_code == 403 or response.status_code == 429:
                raise YouTubeChannelError(
                    "YouTube channel import is unavailable right now. Try again later.", 503
                )
            if response.status_code != 200:
                raise YouTubeChannelError(
                    "YouTube couldn't share this public channel. Check the channel and try again.",
                    502,
                )
            body = bytearray()
            async for chunk in response.aiter_bytes():
                body.extend(chunk)
                if len(body) > MAX_RESPONSE_BYTES:
                    raise YouTubeChannelError("YouTube sent too much data. Try again later.", 502)
            return APIPage.model_validate(json.loads(body)).items
    except httpx.TimeoutException:
        raise YouTubeChannelError(
            "YouTube took too long to answer. Try again later.", 504
        ) from None
    except (httpx.HTTPError, ValueError, ValidationError):
        raise YouTubeChannelError(
            "YouTube couldn't share this channel right now. Try again later.", 502
        ) from None
