"""Campaign continuity (Dec 9): one audience, offer and channel a seller chose to work on.

Stored in `document.campaigns` of the owner's workspace, next to `document.outcomes`. A
campaign links setup research's existing records (audiences, first posts, outcomes) by id and
copies none of them. Contract: `docs/launch/CAMPAIGN_CONTRACT_DEC09.md`.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.models.content_plan import Channel

# Setup's own goal keys (GOAL_LABELS in welcome.js), so a campaign never needs a mapping.
CampaignGoal = Literal["sales", "leads", "audience", "readers", "subscribers", "sponsors", "local"]
CampaignStatus = Literal["active", "paused", "archived"]
NextActionKind = Literal[
    "none", "review", "prepare_draft", "finish_draft", "add_photo", "log_result", "next_post"
]
BlockReason = Literal["research_off"]

CAMPAIGN_ID_PATTERN = r"^cmp_[0-9a-f]{12}$"
REQUEST_ID_PATTERN = r"^[A-Za-z0-9_-]{8,64}$"
MAX_CAMPAIGNS = 12
MAX_DRAFTS = 12


class Campaign(BaseModel):
    """The stored record. Unknown fields from a newer writer are kept on save."""

    model_config = ConfigDict(extra="allow")

    id: str = Field(pattern=CAMPAIGN_ID_PATTERN)
    audience_id: str = Field(min_length=1, max_length=120)
    audience_name: str = Field(default="", max_length=160)
    offer_ref: str = Field(default="", max_length=200)
    channel: Channel
    goal: CampaignGoal = "audience"
    weekly_minutes: int = Field(default=30, ge=10, le=600)
    draft_ids: list[str] = Field(default_factory=list, max_length=MAX_DRAFTS)
    status: CampaignStatus = "active"
    request_id: str = Field(pattern=REQUEST_ID_PATTERN)
    research_rev: str = Field(default="", max_length=64)
    created_at: str = Field(max_length=64)
    updated_at: str = Field(max_length=64)


class NextAction(BaseModel):
    kind: NextActionKind
    label: str = Field(default="", max_length=120)
    href: str = Field(default="", max_length=600)
    post_id: str | None = Field(default=None, max_length=120)


class CampaignView(BaseModel):
    """A campaign as the pages read it: the record plus what to do next, derived on read."""

    campaign: Campaign
    next_action: NextAction
    blocked_by: list[BlockReason] = Field(default_factory=list)
    needs_review: bool = False
    drafts_total: int = 0
    drafts_posted: int = 0
    results_logged: int = 0


class CampaignCreateRequest(BaseModel):
    audience_id: str = Field(min_length=1, max_length=120)
    request_id: str = Field(pattern=REQUEST_ID_PATTERN)
    channel: Channel | None = None
    goal: CampaignGoal | None = None
    weekly_minutes: int | None = Field(default=None, ge=10, le=600)
    offer_ref: str | None = Field(default=None, max_length=200)
    expected_owner: str | None = Field(default=None, max_length=120)
    expected_version: int | None = None


class CampaignUpdateRequest(BaseModel):
    status: CampaignStatus | None = None
    channel: Channel | None = None
    goal: CampaignGoal | None = None
    weekly_minutes: int | None = Field(default=None, ge=10, le=600)
    expected_owner: str | None = Field(default=None, max_length=120)
    expected_version: int | None = None


class CampaignListResponse(BaseModel):
    campaigns: list[CampaignView] = Field(default_factory=list)
    version: int = 0


class CampaignResponse(BaseModel):
    campaign: CampaignView
    created: bool = False
    version: int = 0
