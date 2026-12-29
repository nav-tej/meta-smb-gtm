"""Campaign continuity (Dec 9): one audience, offer and channel a seller chose to work on.

Stored in `document.campaigns` of the owner's workspace, next to `document.outcomes`. A
campaign links setup research's existing records (audiences, first posts, outcomes) by id and
copies none of them. Contract: `docs/launch/CAMPAIGN_CONTRACT_DEC09.md`.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

from src.models.content_plan import Channel

# Setup's own goal keys (GOAL_LABELS in welcome.js), so a campaign never needs a mapping.
CampaignGoal = Literal["sales", "leads", "audience", "readers", "subscribers", "sponsors", "local"]
CampaignStatus = Literal["active", "paused", "archived"]
NextActionKind = Literal[
    "none", "review", "prepare_draft", "finish_draft", "add_photo", "log_result", "next_post"
]
NextChangeKind = Literal[
    "none",
    "finish_post",
    "wait",
    "measure_next_time",
    "change_opening",
    "check_path",
    "repeat_with_one_change",
]
# `runs_used` and `budget` come with paid campaign drafts; today only `research_off` is sent.
BlockReason = Literal["research_off", "runs_used", "budget"]
DestinationKind = Literal["community", "event", "publication", "marketplace", "other"]
Eligibility = Literal["unknown", "allowed", "not_allowed"]

# Why a seller skipped a campaign post (Dec 28, the growth memory's signals). Optional.
SkipReason = Literal["not_my_voice", "not_true", "wrong_audience", "no_time", "other"]

CAMPAIGN_ID_PATTERN = r"^cmp_[0-9a-f]{12}$"
REQUEST_ID_PATTERN = r"^[A-Za-z0-9_-]{8,64}$"
MAX_CAMPAIGNS = 12
MAX_DRAFTS = 12
MAX_DESTINATIONS = 20
DESTINATION_ID_PATTERN = r"^dst_[0-9a-f]{12}$"
CAMPAIGN_POST_ID_PATTERN = r"^cpost_[0-9a-f]{12}$"


class Destination(BaseModel):
    """A public place to share the post or take part. A link is not permission to promote."""

    model_config = ConfigDict(extra="allow")

    id: str = Field(pattern=DESTINATION_ID_PATTERN)
    url: str = Field(min_length=8, max_length=500)
    # Stored values stay readable when a newer writer adds one (a rollback must not hide the
    # campaign); requests still accept only the known ones (DestinationCreateRequest).
    kind: str = Field(default="other", max_length=40)
    name: str = Field(default="", max_length=140)
    fit_reason: str = Field(default="", max_length=240)
    how_to_take_part: str = Field(default="", max_length=240)
    eligibility: str = Field(default="unknown", max_length=40)
    added_by: str = Field(default="seller", max_length=40)
    added_at: str = Field(max_length=64)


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
    destinations: list[Destination] = Field(default_factory=list, max_length=MAX_DESTINATIONS)
    status: CampaignStatus = "active"
    request_id: str = Field(pattern=REQUEST_ID_PATTERN)
    research_rev: str = Field(default="", max_length=64)
    created_at: str = Field(max_length=64)
    updated_at: str = Field(max_length=64)


class NextAction(BaseModel):
    kind: NextActionKind
    label: str = Field(default="", max_length=120)
    href: str = Field(default="", max_length=2048)
    post_id: str | None = Field(default=None, max_length=120)


class NextChange(BaseModel):
    """The campaign's one next change, derived from its latest posted post and that post's result
    on every read (never saved, no model call). `why` uses only numbers the seller reported;
    `keep` and `change` are fixed phrases; `check_after` (ISO 8601 UTC) is set only for `wait`."""

    kind: NextChangeKind = "none"
    why: str = Field(default="", max_length=240)
    keep: str = Field(default="", max_length=120)
    change: str = Field(default="", max_length=120)
    check_after: str | None = Field(default=None, max_length=64)


class ChannelRow(BaseModel):
    """Distinct posts on one channel and the subset with an explicit goal count."""

    channel: Channel
    posted: int = Field(ge=1)
    measured: int = Field(ge=0)
    positive_posts: int = Field(ge=0)
    total: int | None = Field(ge=0)


class ChannelHistory(BaseModel):
    metric: Literal["orders", "signups", "inquiries"]
    window_days: int = Field(ge=1)
    rows: list[ChannelRow]
    # Set only when this history supplied next_change, so Create can show the same
    # experiment beside the matching draft without recomputing the decision.
    experiment_channel: Channel | None = None
    # For the current read only. Advice needs to know if this exact post contributed.
    _positive_posts: dict[str, str] = PrivateAttr(default_factory=dict)
    _missing_posts: set[str] = PrivateAttr(default_factory=set)


class PostResultAction(BaseModel):
    """The safe Results action for one posted draft, derived from its account attribution."""

    kind: Literal["log", "update", "recorded"]
    href: str | None = None


class CampaignView(BaseModel):
    """A campaign as the pages read it: the record plus what to do next, derived on read."""

    campaign: Campaign
    next_action: NextAction
    next_change: NextChange = Field(default_factory=NextChange)
    channel_history: ChannelHistory | None = None
    result_actions: dict[str, PostResultAction] = Field(default_factory=dict)
    channel_followups: dict[Channel, str] = Field(default_factory=dict)
    recheck_href: str | None = None
    blocked_by: list[BlockReason] = Field(default_factory=list)
    needs_review: bool = False
    drafts_total: int = 0
    drafts_posted: int = 0
    results_logged: int = 0
    research_checked_at: str | None = None
    last_result: dict | None = None
    posts: list[dict] = Field(default_factory=list)
    # Results link for the first posted post without a result (`campaigns.log_link`'s choice).
    log_href: str | None = None


class CampaignPostCreateRequest(BaseModel):
    request_id: str = Field(pattern=REQUEST_ID_PATTERN)
    expected_owner: str | None = Field(default=None, max_length=120)
    expected_version: int | None = None


class CampaignPostUpdateRequest(BaseModel):
    hook: str | None = Field(default=None, max_length=180)
    caption: str | None = Field(default=None, max_length=1200)
    cta: str | None = Field(default=None, max_length=220)
    destination_url: str | None = Field(default=None, max_length=500)
    # Create sends "seller" with destination_url when the seller typed or changed the link, so
    # the next draft keeps it as is (Dec 26). Any other value is refused.
    destination_source: Literal["seller"] | None = None
    photo_url: str | None = Field(default=None, max_length=500)
    status: Literal["draft", "posted", "skipped"] | None = None
    # Kept only with a skip (this one, or the post is already skipped), next to `skipped_at`.
    # Bringing the post back clears both.
    skip_reason: SkipReason | None = None
    expected_owner: str | None = Field(default=None, max_length=120)
    expected_version: int | None = None


class CampaignPostResponse(BaseModel):
    post: dict
    created: bool = False
    version: int


class CampaignCreateRequest(BaseModel):
    audience_id: str = Field(min_length=1, max_length=120)
    request_id: str = Field(pattern=REQUEST_ID_PATTERN)
    channel: Channel | None = None
    goal: CampaignGoal | None = None
    weekly_minutes: int | None = Field(default=None, ge=10, le=600)
    offer_ref: str | None = Field(default=None, max_length=200)
    expected_owner: str | None = Field(default=None, max_length=120)
    # Every write is compare-and-set: without it, or stale, the route answers 409 with
    # server_version.
    expected_version: int | None = None


class CampaignUpdateRequest(BaseModel):
    status: CampaignStatus | None = None
    channel: Channel | None = None
    goal: CampaignGoal | None = None
    weekly_minutes: int | None = Field(default=None, ge=10, le=600)
    expected_owner: str | None = Field(default=None, max_length=120)
    # Every write is compare-and-set: without it, or stale, the route answers 409 with
    # server_version.
    expected_version: int | None = None


class CampaignListResponse(BaseModel):
    campaigns: list[CampaignView] = Field(default_factory=list)
    version: int = 0


class CampaignResponse(BaseModel):
    campaign: CampaignView
    created: bool = False
    version: int = 0


class DestinationCreateRequest(BaseModel):
    url: str = Field(min_length=4, max_length=500)
    kind: DestinationKind = "other"
    name: str = Field(default="", max_length=140)
    fit_reason: str = Field(default="", max_length=240)
    how_to_take_part: str = Field(default="", max_length=240)
    eligibility: Eligibility = "unknown"
    expected_owner: str | None = Field(default=None, max_length=120)
    # Every write is compare-and-set: without it, or stale, the route answers 409 with
    # server_version.
    expected_version: int | None = None


class DestinationDeleteRequest(BaseModel):
    expected_owner: str | None = Field(default=None, max_length=120)
    # Every write is compare-and-set: without it, or stale, the route answers 409 with
    # server_version.
    expected_version: int | None = None


# ---------- Market: a read-only projection of saved research (never stored) ----------


class Observed(BaseModel):
    """Where a claim was read and when. Missing either one makes it unknown, never invented."""

    source_url: str = Field(max_length=500)
    checked_at: str = Field(max_length=64)


class MarketOffer(BaseModel):
    title: str = ""
    title_observed: bool = False
    reading: str | None = None
    source_url: str | None = None
    bullets: list[dict[str, str]] = Field(default_factory=list)


class MarketComparison(BaseModel):
    id: str
    name: str
    url: str
    why_similar: str = ""
    observed: Observed | None = None
    check_status: str | None = None
    checked_at: str | None = None


ChannelSource = Literal["first_post", "access", "preset", "audience", "scan", "fallback"]


class MarketProposal(BaseModel):
    """What a new campaign for this audience would start with."""

    channel: str
    offer_ref: str = ""
    # Where the channel came from (Dec 28, `campaigns.channel_choice`): setup's first posts, the
    # seller's saved channels, research's main channel, where the audience is, the seller's
    # scanned pages, or the Instagram fallback when nothing is known.
    channel_source: ChannelSource = "fallback"
    # True for the fallback and for research's main channel given without a page, so Market can
    # say the channel is our guess.
    channel_guess: bool = True


class MarketOpportunity(BaseModel):
    id: str
    audience_id: str
    name: str
    what_to_make: str = ""
    why_they_buy: str = ""
    where_they_are: str = ""
    fit_signs: list[str] = Field(default_factory=list)
    observed: Observed | None = None
    inferred: str = ""
    proposed: MarketProposal
    campaign_id: str | None = None


class MarketResponse(BaseModel):
    offer: MarketOffer | None = None
    buyer_searches: list[dict[str, str]] = Field(default_factory=list)
    comparisons: list[MarketComparison] = Field(default_factory=list)
    opportunities: list[MarketOpportunity] = Field(default_factory=list)
    research_rev: str = ""
    version: int = 0
