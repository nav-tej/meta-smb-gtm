"""Pydantic v2 models for the Setup Research Run (Steps 2-4, Dec 3)."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from src.models.seller import SellerMemoryEntry

BusinessTypeChoice = Literal["products", "services", "both"]
ExampleLine = Annotated[str, StringConstraints(min_length=1, max_length=160)]


class CitedLine(BaseModel):
    """One plain-language line citing a page from the seller's free scan."""

    model_config = ConfigDict(extra="ignore")

    text: str = Field(default="", max_length=280)
    source_url: str | None = Field(default=None, max_length=500)


class OfferDraftLLM(BaseModel):
    """Structured offer summary returned by Call 1."""

    model_config = ConfigDict(extra="ignore")

    title: str = Field(min_length=1, max_length=180)
    source_url: str | None = Field(default=None, max_length=500)
    bullets: list[CitedLine] = Field(default_factory=list, max_length=6)


class BuyerSearchPhrase(BaseModel):
    """One phrase buyers search when looking for what the seller offers."""

    model_config = ConfigDict(extra="ignore")

    phrase: str = Field(min_length=1, max_length=140)
    why: str = Field(default="", max_length=240)


class SimilarBusinessCandidateLLM(BaseModel):
    """Candidate similar business suggested by Call 1 before free-crawl verification."""

    model_config = ConfigDict(extra="ignore")

    name: str = Field(min_length=1, max_length=140)
    website: str = Field(min_length=3, max_length=300)
    why_similar: str = Field(default="", max_length=240)


class AudienceCardLLM(BaseModel):
    """Buyer audience segment proposed by Call 1."""

    model_config = ConfigDict(extra="ignore")

    name: str = Field(min_length=1, max_length=140)
    what_to_make: str = Field(min_length=1, max_length=280)
    why_they_buy: str = Field(min_length=1, max_length=280)
    fit_signs: list[str] = Field(default_factory=list, max_length=6)
    where_they_are: str = Field(default="", max_length=200)
    example_types: list[str] = Field(default_factory=list, max_length=6)
    source_url: str | None = Field(default=None, max_length=500)


class MarketResearchLLMOutput(BaseModel):
    """Structured JSON output expected from onboarding Muse Call 1 (Steps 2 and 3)."""

    model_config = ConfigDict(extra="ignore")

    business_type: BusinessTypeChoice | None = None
    business_type_evidence: CitedLine | str | None = None
    goal: str | None = Field(default=None, max_length=60)
    goal_why: CitedLine | str | None = None
    main_channel: str | None = Field(default=None, max_length=60)
    main_channel_why: CitedLine | str | None = None
    offer: OfferDraftLLM
    buyer_searches: list[BuyerSearchPhrase] = Field(default_factory=list, max_length=8)
    similar_businesses: list[SimilarBusinessCandidateLLM] = Field(
        default_factory=list, max_length=12
    )
    audiences: list[AudienceCardLLM] = Field(default_factory=list, max_length=6)
    memory_updates: dict[str, Any] | None = None

    @field_validator("memory_updates", mode="before")
    @classmethod
    def _keep_memory_dict(cls, value: Any) -> dict[str, Any] | None:
        return value if isinstance(value, dict) else None


class VerifiedPreset(BaseModel):
    """One opinionated setup preset backed by a verified scanned page URL, or a labelled channel
    guess (`guessed=True`, `source_url=None`) when Call 1 gave a reason without a scanned URL."""

    value: str = Field(min_length=1, max_length=60)
    reason: str = Field(min_length=1, max_length=280)
    source_url: str | None = Field(default=None, max_length=500)
    guessed: bool = False


class ResearchPresets(BaseModel):
    """Opinionated presets from Call 1; business_type and goal need a scanned source_url, while
    main_channel without a scanned URL is kept as a labelled guess."""

    business_type: VerifiedPreset | None = None
    goal: VerifiedPreset | None = None
    main_channel: VerifiedPreset | None = None


class VerifiedOfferBullet(BaseModel):
    """Offer bullet whose source_url matches a scanned page."""

    text: str = Field(min_length=1, max_length=280)
    source_url: str = Field(min_length=8, max_length=500)


class VerifiedOfferCard(BaseModel):
    """Verified offer summary returned by Step 2.

    `title` keeps the seller's own scanned offer name (`reconcile_offer`). When Call 1
    paraphrased it or combined several items, Call 1's wording stays in `reading` so Market
    can label it "our reading" instead of "Observed".

    `title_observed` is true only when `title` is a scanned offer name, word for word. Without
    one (no offer entries were scanned), the title is Call 1's own wording: Market labels it
    "Our reading" too. Bullets are always Call 1's reading of the page they cite.
    """

    title: str = Field(min_length=1, max_length=180)
    source_url: str | None = Field(default=None, max_length=500)
    bullets: list[VerifiedOfferBullet] = Field(default_factory=list, max_length=3)
    reading: str | None = Field(default=None, max_length=240)
    title_observed: bool = False


class VerifiedSimilarBusiness(BaseModel):
    """Similar business checked by a free robots- and SSRF-guarded crawl."""

    id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=140)
    domain: str = Field(min_length=3, max_length=200)
    url: str = Field(min_length=8, max_length=500)
    why_similar: str = Field(default="", max_length=240)
    page_title: str = Field(default="", max_length=200)
    page_description: str = Field(default="", max_length=300)
    # Up to 3 of the site's own headings, read by the same free fetch (Dec 27). Untrusted
    # third-party text: setup's second call may borrow their shape, never their words.
    example_lines: list[ExampleLine] = Field(default_factory=list, max_length=3)
    verified: bool = True


class VerifiedAudienceCard(BaseModel):
    """Verified audience card from Step 3 with cited source page and example types only."""

    id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=140)
    what_to_make: str = Field(min_length=1, max_length=280)
    why_they_buy: str = Field(min_length=1, max_length=280)
    fit_signs: list[str] = Field(default_factory=list, max_length=3)
    where_they_are: str = Field(default="", max_length=200)
    example_types: list[str] = Field(default_factory=list, max_length=4)
    source_url: str = Field(min_length=8, max_length=500)


class SetupMarketRequest(BaseModel):
    """Request payload for POST /api/v1/setup/market (Call 1: Steps 2 and 3)."""

    model_config = ConfigDict(extra="ignore")

    entries: list[SellerMemoryEntry] | None = None
    website_url: str = Field(default="", max_length=500)
    business_name: str = Field(default="", max_length=160)
    expected_version: int | None = None
    expected_owner: str | None = None
    rerun: bool = False


class SetupMarketResponse(BaseModel):
    """Response payload for POST /api/v1/setup/market."""

    cards: list[dict[str, Any]] = Field(default_factory=list)
    log: list[str] = Field(default_factory=list)
    presets: ResearchPresets = Field(default_factory=ResearchPresets)
    offer: VerifiedOfferCard
    buyer_searches: list[BuyerSearchPhrase] = Field(default_factory=list)
    similar_businesses: list[VerifiedSimilarBusiness] = Field(default_factory=list)
    audiences: list[VerifiedAudienceCard] = Field(default_factory=list)
    cost_usd: float = 0.0
    onboarding_calls_used: int = 0
    runs_used: int = 0
    version: int = 0
