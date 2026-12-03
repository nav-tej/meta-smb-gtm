"""Pydantic v2 models for the Setup Research Run and Explee Parity Phase 1 (Dec 3).

Covers:
1. Run API with server-side resumability, progress, ETA, steps, cards, logs, and idempotency.
2. One-sentence business description -> editable structured profile (free deterministic; joins
   Call 1 when ambiguous).
3. Similar businesses verified by a free crawl and scored 0 to 5 on three fit criteria with reasons.
4. Audiences as campaigns: brief, main channel, posting cadence, playbook cell, first post + 3
   playbook-structure variants, and week approval.
5. Deterministic "what's next" state per audience (state, label, blocking reason, next action,
   allowed actions).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

CreatorKind = Literal["art", "books", "services", "mix", "creator"]
BusinessType = Literal["products", "services", "both"]
CardStatus = Literal["proposed", "accepted", "dismissed"]
StepKey = Literal["site", "market", "audiences", "posts"]
StepStatus = Literal["pending", "running", "completed", "blocked", "needs_account", "error"]
WhatsNextCode = Literal[
    "needs_account",
    "needs_photo",
    "out_of_runs",
    "needs_approval",
    "post_due",
    "waiting_for_result",
]
FitCriterionKey = Literal["offer_match", "audience_overlap", "channel_and_price_fit"]


class NoWebsiteAnswers(BaseModel):
    """Three honest answers when the seller has no public website (or only blocked hosts)."""

    model_config = ConfigDict(extra="ignore")

    what_you_make: str = Field(default="", max_length=400)
    who_its_for: str = Field(default="", max_length=300)
    photo_notes: list[str] = Field(default_factory=list, max_length=3)
    business_name: str = Field(default="", max_length=160)
    creator_kind: CreatorKind | None = None
    extra_links: list[str] = Field(default_factory=list, max_length=3)


class DescriptionAudienceHint(BaseModel):
    """One buyer group parsed from a seller's one-sentence description."""

    name: str = Field(min_length=1, max_length=160)
    evidence: str = Field(default="", max_length=240)
    is_guess: bool = False


class StructuredDescriptionProfile(BaseModel):
    """Structured editable profile parsed from a single plain-language sentence (Parity item 2)."""

    sentence: str = Field(min_length=1, max_length=500)
    creator_kind: CreatorKind = "mix"
    business_type: BusinessType = "both"
    offer: str = Field(default="", max_length=240)
    audiences: list[DescriptionAudienceHint] = Field(default_factory=list, max_length=4)
    goal: str = Field(default="sales", max_length=40)
    goal_evidence: str = Field(default="", max_length=240)
    channels: list[str] = Field(default_factory=list, max_length=6)
    location: str | None = Field(default=None, max_length=120)
    price_range: str | None = Field(default=None, max_length=80)
    deterministic: bool = True
    needs_muse_refinement: bool = False
    confidence: Literal["observed", "inferred"] = "observed"
    evidence: list[str] = Field(default_factory=list, max_length=8)


class FitCriterionScore(BaseModel):
    """0 to 5 fit criterion score with a plain-language reason grounded in crawled pages."""

    criterion: FitCriterionKey
    label: str = Field(min_length=1, max_length=80)
    score: int = Field(ge=0, le=5)
    reason: str = Field(min_length=1, max_length=280)


class SimilarBusinessCard(BaseModel):
    """A crawled, verified similar business with 3 fit scores (0-5) and Right/Fix/Not me state."""

    model_config = ConfigDict(extra="allow")

    id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=140)
    domain: str = Field(min_length=1, max_length=160)
    url: str = Field(min_length=1, max_length=500)
    verified: bool = True
    pages_checked: int = Field(default=1, ge=0)
    summary: str = Field(default="", max_length=280)
    channels: list[str] = Field(default_factory=list, max_length=8)
    price_note: str | None = Field(default=None, max_length=120)
    fit_scores: list[FitCriterionScore] = Field(default_factory=list, max_length=3)
    overall_fit_score: float = Field(default=0.0, ge=0.0, le=5.0)
    selected: bool = True
    status: CardStatus = "proposed"
    seller_edited: bool = False
    source_url: str = Field(default="", max_length=500)


class AudienceWhatsNext(BaseModel):
    """One deterministic 'what's next' status per audience campaign (Parity item 5)."""

    state: WhatsNextCode
    label: str = Field(min_length=1, max_length=100)
    blocking_reason: str | None = Field(default=None, max_length=240)
    next_action: str = Field(min_length=1, max_length=160)
    next_action_href: str | None = Field(default=None, max_length=300)
    due_day: str | None = Field(default=None, max_length=32)
    allowed_actions: list[str] = Field(default_factory=list, max_length=8)


class PostVariantDraft(BaseModel):
    """One ready-to-post draft bound to a curated playbook cell structure and lineage tag."""

    model_config = ConfigDict(extra="allow")

    id: str = Field(min_length=1, max_length=100)
    variant_index: int = Field(ge=1, le=3)
    structure_id: str = Field(min_length=1, max_length=80)
    structure_name: str = Field(min_length=1, max_length=120)
    channel: str = Field(min_length=1, max_length=40)
    format: str = Field(default="feed", max_length=40)
    hook: str = Field(min_length=1, max_length=240)
    caption: str = Field(min_length=1, max_length=2000)
    cta: str = Field(min_length=1, max_length=240)
    photo_url: str | None = Field(default=None, max_length=600)
    photo_alt: str | None = Field(default=None, max_length=200)
    offer_ref: str = Field(default="", max_length=200)
    offer_source_url: str | None = Field(default=None, max_length=500)
    why_this_post: str = Field(min_length=1, max_length=360)
    lineage_tag: dict[str, str] = Field(default_factory=dict)
    is_guess: bool = False
    marked_posted: bool = False


class AudienceCampaignCard(BaseModel):
    """An audience treated as an organic distribution campaign (Parity item 4)."""

    model_config = ConfigDict(extra="allow")

    id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=140)
    brief: str = Field(default="", max_length=360)
    what_to_make: str = Field(default="", max_length=260)
    why_they_buy: str = Field(default="", max_length=260)
    fit_signs: list[str] = Field(default_factory=list, max_length=4)
    example_types: list[str] = Field(default_factory=list, max_length=4)
    channel: str = Field(default="instagram", max_length=40)
    cadence: str = Field(default="2 posts a week · Tue & Thu", max_length=120)
    due_day: str = Field(default="Thursday", max_length=32)
    playbook_cell: dict[str, Any] = Field(default_factory=dict)
    selected: bool = False
    week_approved: bool = False
    approved_at: str | None = Field(default=None, max_length=64)
    status: CardStatus = "proposed"
    seller_edited: bool = False
    source_url: str | None = Field(default=None, max_length=500)
    is_guess: bool = True
    whats_next: AudienceWhatsNext
    first_post: PostVariantDraft | None = None
    variants: list[PostVariantDraft] = Field(default_factory=list, max_length=3)
    selected_variant_id: str | None = Field(default=None, max_length=100)


class OfferSummaryBullet(BaseModel):
    text: str = Field(min_length=1, max_length=260)
    source_url: str | None = Field(default=None, max_length=500)
    is_guess: bool = False


class OfferSummaryCard(BaseModel):
    """Step 2 offer summary and 'How buyers search' phrases."""

    id: str = "offer-summary"
    title: str = Field(default="", max_length=180)
    bullets: list[OfferSummaryBullet] = Field(default_factory=list, max_length=5)
    search_phrases: list[str] = Field(default_factory=list, max_length=6)
    status: CardStatus = "proposed"
    seller_edited: bool = False


class SiteSnapshotCard(BaseModel):
    """Step 1 deterministic site reading card (free, no account)."""

    model_config = ConfigDict(extra="allow")

    business_name: str = Field(default="", max_length=160)
    domain: str = Field(default="", max_length=160)
    website_url: str = Field(default="", max_length=500)
    logo_url: str | None = Field(default=None, max_length=500)
    one_line_description: str = Field(default="", max_length=360)
    one_line_source_url: str | None = Field(default=None, max_length=500)
    is_guess: bool = False
    creator_kind: CreatorKind | None = None
    business_type: BusinessType | None = None
    location: str | None = Field(default=None, max_length=120)
    location_source_url: str | None = Field(default=None, max_length=500)
    offers: list[dict[str, Any]] = Field(default_factory=list, max_length=8)
    main_offer: dict[str, Any] | None = None
    free_resources: list[dict[str, Any]] = Field(default_factory=list, max_length=4)
    result_headlines: list[dict[str, Any]] = Field(default_factory=list, max_length=4)
    channels: list[dict[str, Any]] = Field(default_factory=list, max_length=10)
    photos: list[dict[str, Any]] = Field(default_factory=list, max_length=12)
    blocked: bool = False
    blocked_reason: str = Field(default="", max_length=300)
    pages_read: int = Field(default=0, ge=0)
    goal_inference: dict[str, Any] = Field(default_factory=dict)
    status: CardStatus = "proposed"
    seller_edited: bool = False


class RunStepState(BaseModel):
    """Progress and real server log lines for one of the four research run steps."""

    key: StepKey
    number: Literal[1, 2, 3, 4]
    label: str
    status: StepStatus = "pending"
    progress_pct: int = Field(default=0, ge=0, le=100)
    eta_seconds: int = Field(default=0, ge=0)
    logs: list[str] = Field(default_factory=list, max_length=20)
    completed_at: str | None = None


class RunLogEntry(BaseModel):
    step: StepKey
    message: str = Field(min_length=1, max_length=240)
    at: str


class RunCardFix(BaseModel):
    """Seller edit/confirmation stored on the run so fixes survive any re-run."""

    model_config = ConfigDict(extra="allow")

    target_id: str = Field(min_length=1, max_length=120)
    target_kind: Literal["site", "offer", "item", "similar", "audience", "description"]
    action: Literal["accept", "fix", "dismiss"]
    fields: dict[str, Any] = Field(default_factory=dict)
    updated_at: str


class SetupRunRecord(BaseModel):
    """Complete server-side resumable research run state (7-day TTL)."""

    model_config = ConfigDict(extra="allow")

    run_id: str = Field(min_length=12, max_length=80)
    idempotency_key: str | None = Field(default=None, max_length=128)
    owner_id: str | None = Field(default=None, max_length=120)
    ip_hash: str = Field(default="", max_length=128)
    created_at: str
    updated_at: str
    expires_at: str

    # Inputs
    website_url: str = Field(default="", max_length=500)
    extra_urls: list[str] = Field(default_factory=list, max_length=5)
    description: str = Field(default="", max_length=500)
    no_website_answers: NoWebsiteAnswers | None = None
    creator_kind: CreatorKind | None = None
    business_name: str = Field(default="", max_length=160)
    goal: str | None = Field(default=None, max_length=40)

    # Progress & ETA
    status: Literal[
        "created", "site_ready", "needs_account", "market_ready", "posts_ready", "approved", "error"
    ] = "created"
    current_step: Literal[1, 2, 3, 4] = 1
    progress_pct: int = Field(default=0, ge=0, le=100)
    eta_seconds: int = Field(default=35, ge=0)
    steps: list[RunStepState] = Field(default_factory=list)

    # Step cards & artifacts
    site_card: SiteSnapshotCard | None = None
    description_profile: StructuredDescriptionProfile | None = None
    offer_card: OfferSummaryCard | None = None
    similar_businesses: list[SimilarBusinessCard] = Field(default_factory=list)
    audiences: list[AudienceCampaignCard] = Field(default_factory=list)
    first_posts: list[PostVariantDraft] = Field(default_factory=list)

    # Persistent seller fixes, dismissals & profile entries
    fixes: dict[str, RunCardFix] = Field(default_factory=dict)
    dismissed_ids: list[str] = Field(default_factory=list)
    profile_entries: list[dict[str, Any]] = Field(default_factory=list)
    source_urls: list[str] = Field(default_factory=list)
    signals: dict[str, Any] = Field(default_factory=dict)

    # Real logs & cost accounting (max 2 Muse calls, $0.25 target, $0.50 hard ceiling)
    logs: list[RunLogEntry] = Field(default_factory=list)
    muse_calls_used: int = Field(default=0, ge=0, le=2)
    cost_micros: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0.0)
    runs_remaining_snapshot: int | None = None
    last_error: str | None = None
