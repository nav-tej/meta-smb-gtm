"""A starter post the seller marked posted, and what to do about it next."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from src.models.campaigns import NextChange
from src.models.content_plan import Channel
from src.models.outcome import StarterGoal


class StarterPostRequest(BaseModel):
    """What Create sends when the seller marks their starter post posted. `flow_id` is the
    starter's own id in that browser, so a second tap names the same post. The post's words are
    never sent."""

    flow_id: str = Field(pattern=r"^[A-Za-z0-9_-]{8,64}$")
    title: str = Field(min_length=1, max_length=120)
    channel: Channel
    starter_goal: StarterGoal | None = None
    expected_owner: str | None = Field(default=None, max_length=120)

    @field_validator("title", mode="before")
    @classmethod
    def _plain_title(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        return " ".join("".join(c if c.isprintable() else " " for c in value).split())


class StarterPostResponse(BaseModel):
    """The saved post's id for the results link, and the workspace version after the save."""

    post_id: str
    posted_at: str
    created: bool
    version: int


class StarterNext(BaseModel):
    """Home's view of the seller's latest starter post, derived on every read, never saved."""

    post_id: str
    title: str
    channel: str
    posted_at: str
    # The results link, while the post has no result.
    log_href: str | None = None
    # The next-change link can revisit an incomplete answer after the review window.
    recheck_href: str | None = None
    next_change: NextChange
