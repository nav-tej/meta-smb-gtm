"""Pydantic v2 models for Setup Research Run Step B (Step 4: Your first posts, Call 2)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_RAW_SUGGESTIONS = 40
MAX_RAW_SUGGESTION_CHARS = 2000


class PostDraftLLM(BaseModel):
    """One post draft emitted by onboarding Muse Call 2."""

    model_config = ConfigDict(extra="ignore")

    structure_id: str = Field(min_length=1, max_length=80)
    hook: str = Field(min_length=1, max_length=240)
    caption: str = Field(min_length=1, max_length=2200)
    cta: str = Field(min_length=1, max_length=240)


class FirstPostsLLMOutput(BaseModel):
    """Structured JSON output expected from onboarding Muse Call 2 (three post drafts)."""

    model_config = ConfigDict(extra="ignore")

    drafts: list[PostDraftLLM] = Field(min_length=1, max_length=3)
    # Plain lines with ids, "s2 c1: the line" (Dec 28: compact, so the answer fits its cap).
    # Optional and lenient: an answer without suggestions, or with a malformed one, still
    # saves its drafts. A non-string item is dropped here; the service reads and checks the
    # rest (`post_suggestions.parse_lines`, then `validate`).
    suggestions: list[str] = Field(default_factory=list)
    memory_updates: dict[str, Any] | None = None

    @field_validator("memory_updates", mode="before")
    @classmethod
    def _keep_memory_dict(cls, value: Any) -> dict[str, Any] | None:
        return value if isinstance(value, dict) else None

    @field_validator("suggestions", mode="before")
    @classmethod
    def _keep_lines(cls, value: Any) -> list[str]:
        if not isinstance(value, list):
            return []
        return [
            item[:MAX_RAW_SUGGESTION_CHARS]
            for item in value[:MAX_RAW_SUGGESTIONS]
            if isinstance(item, str)
        ]


class VerifiedPostDraft(BaseModel):
    """Ready-to-share post draft backed by a curated playbook cell and seller's Step 1 photo."""

    id: str = Field(min_length=1, max_length=120)
    variant_index: int = Field(ge=1, le=3)
    structure_id: str = Field(min_length=1, max_length=80)
    structure_name: str = Field(min_length=1, max_length=120)
    channel: str = Field(min_length=1, max_length=40)
    format: str = Field(min_length=1, max_length=40)
    hook: str = Field(min_length=1, max_length=240)
    caption: str = Field(min_length=1, max_length=2200)
    cta: str = Field(min_length=1, max_length=240)
    photo_url: str | None = Field(default=None, max_length=500)
    photo_alt: str = Field(default="", max_length=200)
    offer_ref: str = Field(min_length=1, max_length=200)
    offer_source_url: str | None = Field(default=None, max_length=500)
    audience_id: str = Field(min_length=1, max_length=120)
    audience_name: str = Field(min_length=1, max_length=160)
    why_this_post: str = Field(min_length=1, max_length=400)
    lineage_tag: dict[str, str] = Field(default_factory=dict)
    angle: str | None = None
    hook_source: str | None = None
    repeated_line: bool = False
    fragment_opening: bool = False
    posted: bool = False
    posted_at: str | None = None
    written_at: str | None = None


class SetupPostsRequest(BaseModel):
    """Request payload for POST /api/v1/setup/posts (Call 2: Step 4)."""

    model_config = ConfigDict(extra="ignore")

    audience_id: str | None = Field(default=None, max_length=120)
    channel: str | None = Field(default=None, max_length=40)
    goal: str | None = Field(default=None, max_length=40)
    expected_version: int | None = None
    expected_owner: str | None = None
    rerun: bool = False


class SetupPostsResponse(BaseModel):
    """Response payload for POST /api/v1/setup/posts."""

    drafts: list[VerifiedPostDraft] = Field(default_factory=list)
    cards: list[dict[str, Any]] = Field(default_factory=list)
    log: list[str] = Field(default_factory=list)
    playbook_cell_id: str
    audience_id: str
    audience_name: str
    channel: str
    what_happens_next: str
    cost_usd: float = 0.0
    onboarding_calls_used: int = 0
    runs_used: int = 0
    version: int = 0


class MarkPostedRequest(BaseModel):
    """Request payload for POST /api/v1/setup/posts/{post_id}/posted."""

    model_config = ConfigDict(extra="ignore")

    expected_version: int | None = None
    expected_owner: str | None = None


class MarkPostedResponse(BaseModel):
    """Response payload for POST /api/v1/setup/posts/{post_id}/posted."""

    post_id: str
    posted: bool = True
    posted_at: str
    what_happens_next: str
    version: int = 0
