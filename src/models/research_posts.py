"""Pydantic v2 models for Setup Research Run Step B (Step 4: Your first posts, Call 2)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

MAX_RAW_SUGGESTIONS = 40


class PostSuggestionLLM(BaseModel):
    """One suggested line for one playbook step (Dec 27). The service checks every one before
    it is kept (`post_suggestions.validate`); this only reads its shape."""

    model_config = ConfigDict(extra="ignore")

    structure_id: str = Field(min_length=1, max_length=80)
    step: int = Field(ge=0, le=7)
    text: str | None = Field(default=None, max_length=2000)
    inspired_by: list[str] = Field(default_factory=list)

    @field_validator("step", mode="before")
    @classmethod
    def _no_bool_step(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("step is an index")
        return value

    @field_validator("inspired_by", mode="before")
    @classmethod
    def _ids(cls, value: Any) -> list[str]:
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, list):
            return []
        return [v[:100] for v in value if isinstance(v, str)][:8]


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
    # Optional and lenient: an answer without suggestions, or with a malformed one, still
    # saves its drafts. A bad item is dropped here; the rest are checked by the service.
    suggestions: list[PostSuggestionLLM] = Field(default_factory=list)

    @field_validator("suggestions", mode="before")
    @classmethod
    def _keep_readable(cls, value: Any) -> list[PostSuggestionLLM]:
        if not isinstance(value, list):
            return []
        kept: list[PostSuggestionLLM] = []
        for item in value[:MAX_RAW_SUGGESTIONS]:
            try:
                kept.append(PostSuggestionLLM.model_validate(item))
            except ValidationError:
                continue
        return kept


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
