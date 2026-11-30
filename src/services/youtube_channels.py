"""Public channel imports and bounded, expiring workspace snapshots. No page scraping."""

from __future__ import annotations

import asyncio
import copy
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import unquote, urlsplit

import httpx
from pydantic import ValidationError

from src.clients.youtube import YouTubeChannelError, read_page
from src.models.youtube import ChannelVideo, YouTubeChannel
from src.services.youtube_videos import VIDEO_ID_RE, _clean_plain_text

CHANNEL_KEY = "youtube_channel"
REFRESH_KEY = "youtube_channel_refresh"
CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
HANDLE_RE = re.compile(r"^@[\w.-]{1,30}$")


def utc_now() -> datetime:
    return datetime.now(UTC)


def timestamp(value: Any) -> datetime | None:
    if not isinstance(value, (str, datetime)):
        return None
    try:
        parsed = (
            datetime.fromisoformat(value.replace("Z", "+00:00"))
            if isinstance(value, str)
            else value
        )
        return parsed.astimezone(UTC) if parsed.tzinfo else None
    except ValueError:
        return None


def parse_channel(raw: str) -> tuple[str, str]:
    clean = raw.strip()
    if HANDLE_RE.fullmatch(clean):
        return "forHandle", clean
    if CHANNEL_ID_RE.fullmatch(clean):
        return "id", clean
    try:
        parsed = urlsplit(clean)
        if (
            parsed.scheme != "https"
            or parsed.hostname not in {"youtube.com", "www.youtube.com"}
            or parsed.username
            or parsed.password
            or parsed.port is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError()
        path = unquote(parsed.path).rstrip("/")
        if HANDLE_RE.fullmatch(path.lstrip("/")) and path.count("/") == 1:
            return "forHandle", path[1:]
        if path.startswith("/channel/") and CHANNEL_ID_RE.fullmatch(path[9:]):
            return "id", path[9:]
    except ValueError:
        pass
    raise YouTubeChannelError(
        "Enter a YouTube @handle or a channel URL, such as youtube.com/@yourchannel."
    )


def current_channel(raw: Any, *, now: datetime | None = None) -> YouTubeChannel | None:
    try:
        channel = YouTubeChannel.model_validate(raw)
        fetched = timestamp(channel.fetched_at)
        age = (now or utc_now()) - fetched if fetched else None
        if age is None or age < timedelta(0) or age >= timedelta(days=30):
            return None
        if any(timestamp(video.published_at) is None for video in channel.videos):
            return None
        return channel
    except (ValidationError, TypeError, ValueError):
        return None


def prune_workspace(document: dict[str, Any]) -> dict[str, Any]:
    doc = copy.deepcopy(document)
    preferences = doc.get("preferences")
    sources = preferences.get("content_sources") if isinstance(preferences, dict) else None
    if isinstance(sources, dict) and CHANNEL_KEY in sources:
        channel = current_channel(sources[CHANNEL_KEY])
        if channel:
            sources[CHANNEL_KEY] = channel.model_dump(mode="json")
        else:
            sources.pop(CHANNEL_KEY, None)
    return doc


def sources(document: dict[str, Any]) -> dict[str, Any]:
    prefs = document.get("preferences")
    value = prefs.get("content_sources") if isinstance(prefs, dict) else None
    return value if isinstance(value, dict) else {}


def preserve_channel(document: dict[str, Any], existing: dict[str, Any]) -> dict[str, Any]:
    doc = copy.deepcopy(document)
    raw_prefs = doc.get("preferences")
    prefs = dict(raw_prefs) if isinstance(raw_prefs, dict) else {}
    raw_data = prefs.get("content_sources")
    data = dict(raw_data) if isinstance(raw_data, dict) else {}
    previous = sources(existing)
    for key in (CHANNEL_KEY, REFRESH_KEY):
        data.pop(key, None)
        if key in previous:
            data[key] = copy.deepcopy(previous[key])
    prefs["content_sources"] = data
    doc["preferences"] = prefs
    return prune_workspace(doc)


def channel_videos(raw_sources: Any) -> list[dict[str, Any]]:
    channel = (
        current_channel(raw_sources.get(CHANNEL_KEY)) if isinstance(raw_sources, dict) else None
    )
    if not channel:
        return []
    return [
        {
            **video.model_dump(mode="json"),
            "added_at": video.published_at.isoformat(),
            "author_name": channel.title,
        }
        for video in channel.videos
    ]


async def import_channel(raw: str) -> YouTubeChannel:
    kind, identifier = parse_channel(raw)
    try:
        async with (
            asyncio.timeout(20),
            httpx.AsyncClient(timeout=httpx.Timeout(10, connect=5)) as client,
        ):
            channels = await read_page(
                client,
                "channels",
                {
                    "part": "snippet,contentDetails,statistics",
                    kind: identifier,
                    "maxResults": "1",
                },
            )
            if not channels:
                raise YouTubeChannelError(
                    "YouTube couldn't find that public channel. Check the handle or URL.", 404
                )
            info = channels[0]
            channel_id = str(info.get("id") or "")
            if not CHANNEL_ID_RE.fullmatch(channel_id) or (
                kind == "id" and channel_id != identifier
            ):
                raise ValueError()
            snippet = info["snippet"]
            title = _clean_plain_text(snippet.get("title"), 140)
            handle = str(snippet.get("customUrl") or "")
            handle = (
                handle
                if HANDLE_RE.fullmatch(handle)
                else (identifier if kind == "forHandle" else "")
            )
            playlist = info["contentDetails"]["relatedPlaylists"]["uploads"]
            if not isinstance(playlist, str) or not re.fullmatch(r"[A-Za-z0-9_-]{10,80}", playlist):
                raise ValueError()
            items = await read_page(
                client,
                "playlistItems",
                {
                    "part": "contentDetails",
                    "playlistId": playlist,
                    "maxResults": "25",
                },
            )
            ids = list(
                dict.fromkeys(
                    item.get("contentDetails", {}).get("videoId")
                    for item in items
                    if isinstance(item.get("contentDetails"), dict)
                    and VIDEO_ID_RE.fullmatch(str(item["contentDetails"].get("videoId") or ""))
                )
            )[:25]
            videos = (
                await read_page(
                    client,
                    "videos",
                    {
                        "part": "snippet,contentDetails,statistics",
                        "id": ",".join(ids),
                        "maxResults": "25",
                    },
                )
                if ids
                else []
            )
            by_id = {}
            for item in videos:
                vid = item.get("id")
                meta = item.get("snippet")
                if (
                    vid not in ids
                    or not isinstance(meta, dict)
                    or meta.get("channelId") != channel_id
                ):
                    continue
                published = timestamp(meta.get("publishedAt"))
                video_title = _clean_plain_text(meta.get("title"), 140)
                if not published or not video_title:
                    continue
                views = str((item.get("statistics") or {}).get("viewCount", ""))
                view_count = (
                    int(views) if views.isascii() and views.isdigit() and len(views) <= 18 else None
                )
                by_id[vid] = ChannelVideo(
                    video_id=vid,
                    title=video_title,
                    published_at=published,
                    description=_clean_plain_text(meta.get("description"), 300),
                    duration=_clean_plain_text(
                        (item.get("contentDetails") or {}).get("duration"), 80
                    ),
                    view_count=view_count,
                )
            return YouTubeChannel(
                channel_id=channel_id,
                title=title,
                handle=handle,
                fetched_at=utc_now(),
                videos=[by_id[vid] for vid in ids if vid in by_id],
            )
    except TimeoutError:
        raise YouTubeChannelError(
            "YouTube took too long to answer. Try again later.", 504
        ) from None
    except (KeyError, TypeError, ValueError, ValidationError):
        raise YouTubeChannelError(
            "YouTube couldn't share valid public channel details. Try again later.", 502
        ) from None
