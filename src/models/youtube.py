"""Bounded public YouTube API metadata, with URLs derived only from validated IDs."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, computed_field

from src.services.youtube_videos import build_video_urls


class ChannelVideo(BaseModel):
    video_id: str = Field(pattern=r"^[A-Za-z0-9_-]{11}$")
    title: str = Field(min_length=1, max_length=140)
    published_at: datetime
    description: str = Field(default="", max_length=300)
    duration: str = Field(default="", max_length=80)
    view_count: int | None = Field(default=None, ge=0, le=10**18)

    @computed_field
    @property
    def url(self) -> str:
        return build_video_urls(self.video_id)[0]

    @computed_field
    @property
    def thumbnail_url(self) -> str:
        return build_video_urls(self.video_id)[1]


class YouTubeChannel(BaseModel):
    channel_id: str = Field(pattern=r"^UC[A-Za-z0-9_-]{22}$")
    title: str = Field(min_length=1, max_length=140)
    handle: str = Field(default="", max_length=31, pattern=r"^(?:@[\w.-]{1,30})?$")
    fetched_at: datetime
    videos: list[ChannelVideo] = Field(default_factory=list, max_length=25)

    @computed_field
    @property
    def url(self) -> str:
        return "https://www.youtube.com/" + (self.handle or "channel/" + self.channel_id)
