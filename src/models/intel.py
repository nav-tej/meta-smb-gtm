"""Pydantic v2 models for Flow 1: Competitor Intel."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, Field, field_validator, model_validator

from src.models.directive import ResearchDirective

UrlBucket = Literal[
    "products",
    "listings",
    "collections",
    "services",
    "case_studies",
    "blogs",
    "pages",
    "other",
]

BusinessType = Literal["products", "services", "both"]


class SitemapEntry(BaseModel):
    """A single discovered URL entry from a competitor sitemap or fallback page crawl."""

    loc: str
    lastmod: datetime | None = None
    changefreq: str | None = None
    priority: float | None = None
    title: str | None = None
    description: str | None = None
    price_hint: str | None = None
    bucket: UrlBucket = "other"


class SocialAdSummary(BaseModel):
    """Normalized summary of an active Facebook/Instagram ad from the Meta Ad Library."""

    ad_id: str
    page_name: str
    platforms: list[str] = Field(default_factory=list)
    days_running: int = Field(default=0, ge=0)
    headline: str = ""
    body_excerpt: str = ""
    start_date: str | None = None
    library_url: str = ""


class CompetitorAdSignalsResponse(BaseModel):
    """Server-side response for competitor Meta Ad Library queries."""

    query: str
    public_library_url: str
    status: Literal["live", "zero", "no_token", "error"]
    message: str
    total_active_ads: int = 0
    ads: list[SocialAdSummary] = Field(default_factory=list)
    is_cached: bool = False
    cache_label: str | None = None


class SocialCompetitorSignals(BaseModel):
    """Deterministic metrics computed in Python from Meta Ad Library IG/FB ads."""

    query: str
    total_active_ads: int = Field(default=0, ge=0)
    proven_30d_winners_count: int = Field(default=0, ge=0)
    platform_counts: dict[str, int] = Field(default_factory=dict)
    top_longevity_ads: list[SocialAdSummary] = Field(default_factory=list)


class CompetitorSignals(BaseModel):
    """Deterministic metrics computed in Python from crawled competitor URLs."""

    competitor_domain: str
    sitemaps_discovered: list[str] = Field(default_factory=list)
    total_urls: int = Field(ge=0)
    bucket_counts: dict[str, int] = Field(default_factory=dict)
    recent_30d_count: int = Field(default=0, ge=0)
    recent_90d_count: int = Field(default=0, ge=0)
    unknown_lastmod_count: int = Field(default=0, ge=0)
    growing_categories: list[str] = Field(default_factory=list)
    publishing_cadence_per_week: float | None = Field(default=None, ge=0)
    detected_price_hints: list[str] = Field(default_factory=list)
    usd_priced_pages: int = Field(default=0, ge=0)
    usd_price_min: float | None = Field(default=None, ge=0)
    usd_price_max: float | None = Field(default=None, ge=0)
    seasonal_themes: list[str] = Field(default_factory=list)
    social_signals: SocialCompetitorSignals | None = None


class ActionableInsight(BaseModel):
    """A concrete, five-minute action an SMB seller can take based on competitor findings."""

    title: str = Field(min_length=1, description="Short headline for the recommended action.")
    action: str = Field(
        min_length=1,
        description=(
            "Plain-language next step (listing idea, collection page, blog post, or promo)."
        ),
    )
    why: str = Field(
        min_length=1,
        description="One-line explanation citing what was observed on the competitor site.",
    )
    priority: Literal["high", "medium", "low"] = "medium"


Confidence = Literal["high", "medium", "low"]
COMPUTED_SIGNALS_SOURCE = "computed_signals"


class EvidenceRef(BaseModel):
    """A citation as Muse Spark returns it. Verified against the crawled pages in Python."""

    source_url: str = Field(
        min_length=1,
        description=(
            "An exact `url` copied from the competitor data, or 'computed_signals' for a number "
            "taken from <computed_signals>."
        ),
    )
    detail: str = Field(
        min_length=1,
        max_length=300,
        description="What this source shows: the product name, its price, or the page text used.",
    )


class Evidence(EvidenceRef):
    """A verified citation. `product_name` and `price` come from the crawl, not the model."""

    product_name: str | None = None
    price: str | None = None


class ResearchFindingLLM(BaseModel):
    finding: str = Field(min_length=1, description="What was observed, e.g. 'No prints under $60'.")
    evidence: list[EvidenceRef] = Field(min_length=1, max_length=5)
    recommendation: str = Field(min_length=1, description="What the seller should do about it.")


class ResearchFinding(BaseModel):
    """One cited finding. Downstream recommendations reference it by `id`."""

    id: str = Field(description="Stable id such as 'F1'.")
    finding: str
    evidence: list[Evidence] = Field(min_length=1)
    confidence: Confidence = Field(
        description="From the number of verified sources: 3+ high, 2 medium, 1 low."
    )
    recommendation: str


class CitedInsightLLM(ActionableInsight):
    evidence: list[EvidenceRef] = Field(min_length=1, max_length=5)


class CitedInsight(ActionableInsight):
    evidence: list[Evidence] = Field(default_factory=list)


class BatchAnalysis(BaseModel):
    """Muse Spark structured findings for a single batch of competitor URLs and page titles."""

    product_categories: list[str] = Field(default_factory=list)
    pricing_signals: list[str] = Field(default_factory=list)
    content_strategy_patterns: list[str] = Field(default_factory=list)
    seo_keywords: list[str] = Field(default_factory=list)
    new_product_frequency: str = ""
    notable_gaps: list[str] = Field(default_factory=list)
    key_evidence: list[EvidenceRef] = Field(
        default_factory=list,
        max_length=10,
        description="The specific pages (exact url + what they show) behind the findings above.",
    )


class CompetitorBriefLLMOutput(BaseModel):
    """Structured output schema requested from Muse Spark when synthesizing a CompetitorBrief."""

    summary: str = Field(
        min_length=1,
        description="Plain-language 2-3 sentence overview written for a solo shop owner.",
    )
    product_categories: list[str] = Field(
        default_factory=list,
        description="Main and emerging product categories or niches spotted.",
    )
    pricing_signals: list[str] = Field(
        default_factory=list,
        description="Observed price points, size/format tiers, bundles, or promotional cues.",
    )
    content_strategy_patterns: list[str] = Field(
        default_factory=list,
        description="Recurring landing page, collection, gift guide, or blog patterns.",
    )
    seo_keywords: list[str] = Field(
        default_factory=list,
        description="High-intent search keywords and phrases extracted from URLs and titles.",
    )
    new_product_frequency: str = Field(
        min_length=1,
        description="Plain-language assessment of launch cadence grounded in the supplied metrics.",
    )
    doubling_down_on: list[str] = Field(
        default_factory=list,
        description="Themes, formats, or categories the competitor is actively investing in.",
    )
    competitor_gaps: list[str] = Field(
        default_factory=list,
        description=(
            "Underserved niches, missing content angles, or weaknesses the seller can exploit."
        ),
    )
    research_brief: list[ResearchFindingLLM] = Field(
        min_length=1,
        max_length=8,
        description=(
            "3 to 6 cited findings covering the competitor gaps and pricing/positioning "
            "observations, each with evidence and a recommendation."
        ),
    )
    actionable_insights: list[CitedInsightLLM] = Field(
        min_length=1,
        max_length=7,
        description="3 to 5 concrete, plain-language actions, each with a 'why' and evidence.",
    )
    memory_updates: dict[str, Any] | None = None

    @field_validator("memory_updates", mode="before")
    @classmethod
    def _keep_memory_dict(cls, value: Any) -> dict[str, Any] | None:
        return value if isinstance(value, dict) else None


class CompetitorIntelRequest(BaseModel):
    """Service/API input parameters for running a Competitor Intel analysis.

    `competitor_url` may be a site root (sitemap crawl) or a seller's profile/shop page.
    `pasted_urls` (also accepted as `urls`) adds specific pages, or is the only input.
    """

    competitor_url: str | None = Field(default=None, min_length=1)
    seller_context: str = ""
    business_type: BusinessType | None = None
    pasted_urls: list[str] = Field(
        default_factory=list,
        max_length=500,
        validation_alias=AliasChoices("pasted_urls", "urls"),
    )
    batch_size: int = Field(default=100, ge=1, le=500)
    max_batches: int = Field(default=5, ge=1, le=20)
    max_urls: int | None = Field(default=None, ge=1, le=10_000)
    fetch_titles: bool = True
    directive: ResearchDirective | None = None

    @model_validator(mode="after")
    def _require_a_source(self) -> CompetitorIntelRequest:
        if not self.competitor_url and not any(u.strip() for u in self.pasted_urls):
            raise ValueError("Provide competitor_url, a list of urls, or both.")
        return self


class CompetitorBrief(BaseModel):
    """Final structured competitive intelligence brief returned to the SMB seller."""

    competitor_url: str
    competitor_domain: str
    seller_context: str = ""
    summary: str
    product_categories: list[str] = Field(default_factory=list)
    pricing_signals: list[str] = Field(default_factory=list)
    content_strategy_patterns: list[str] = Field(default_factory=list)
    seo_keywords: list[str] = Field(default_factory=list)
    new_product_frequency: str
    doubling_down_on: list[str] = Field(default_factory=list)
    competitor_gaps: list[str] = Field(default_factory=list)
    actionable_insights: list[CitedInsight] = Field(default_factory=list)
    research_brief: list[ResearchFinding] = Field(default_factory=list)
    unverified_citations_dropped: int = Field(
        default=0,
        ge=0,
        description="Citations removed because their URL was not in the data Muse Spark saw.",
    )
    signals: CompetitorSignals
    batches_analyzed: int = Field(default=0, ge=0)
