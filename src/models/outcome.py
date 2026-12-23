"""Seller-reported results. A missing measurement and an observed zero are distinct."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Literal, Self, get_args
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationInfo, field_validator, model_validator

from src.models.campaigns import REQUEST_ID_PATTERN

Metric = Literal[
    "reach", "clicks", "signups", "qualified_inquiries", "bookings", "orders", "revenue"
]
METRICS = get_args(Metric)
Count = Annotated[int, Field(ge=0)]


class OutcomeFields(BaseModel):
    """Fields shared by the creation form and the saved record."""

    title: str = Field(min_length=1, max_length=150)
    channel: str = Field(default="site", max_length=50)
    minutes: int = Field(default=15, ge=0)
    # Version 1 combined clicks with inquiries and orders with bookings. Never infer a split.
    metrics_version: Literal[1, 2] = 1
    primary_metric: Metric | None = None
    reach: Count | None = None
    clicks: Count | None = None
    signups: Count | None = None
    qualified_inquiries: Count | None = None
    bookings: Count | None = None
    orders: Count | None = None
    revenue: float | None = Field(default=None, ge=0.0, allow_inf_nan=False)
    request_id: str | None = Field(default=None, pattern=REQUEST_ID_PATTERN)
    notes: str | None = Field(default=None, max_length=500)
    # Dec 9: the first post and campaign a result belongs to, when the seller logged it from
    # their links. Kept only when they name the owner's own records.
    post_id: str | None = Field(default=None, max_length=120)
    campaign_id: str | None = Field(default=None, max_length=20)

    @field_validator(*METRICS, mode="before")
    @classmethod
    def numeric_observations(cls, value: object, info: ValidationInfo) -> object:
        if (
            info.data.get("metrics_version") == 2
            and value is not None
            and (isinstance(value, bool) or not isinstance(value, (int, float)))
        ):
            raise ValueError("Enter a number or leave this measurement blank.")
        return value

    @model_validator(mode="after")
    def validate_report(self) -> Self:
        if self.metrics_version == 2:
            if not self.primary_metric or all(getattr(self, key) is None for key in METRICS):
                raise ValueError("Choose a goal and report at least one measurement.")
        elif any(
            value is not None
            for value in (
                self.primary_metric,
                self.signups,
                self.qualified_inquiries,
                self.bookings,
            )
        ):
            raise ValueError("Use metrics_version 2 for goal-specific results.")
        return self


class Outcome(OutcomeFields):
    """A report with its server-assigned identity and timestamps."""

    id: str = Field(default_factory=lambda: str(uuid4()))
    date: str = Field(default_factory=lambda: datetime.now(UTC).date().isoformat())
    created_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


class GoalObservation(BaseModel):
    post_id: str
    date: str
    value: int | float | None


class ChannelHistory(BaseModel):
    """Coverage and the two most recently reported distinct posts for one goal."""

    campaign_id: str
    channel: str
    primary_metric: Metric
    posts_with_results: int
    measured_posts: int
    recent: list[GoalObservation]


class OutcomeSummary(BaseModel):
    """Aggregate business metrics computed from seller-logged outcomes only."""

    moves_count: int = 0
    total_revenue_usd: float | None = 0.0
    total_minutes: int = 0
    total_reach: int | None = 0
    total_clicks: int | None = 0
    total_orders: int | None = 0
    total_signups: int | None = 0
    total_qualified_inquiries: int | None = 0
    total_bookings: int | None = 0
    reported_counts: dict[Metric, int] = Field(default_factory=dict)
    channel_history: list[ChannelHistory] = Field(default_factory=list)
    plan_cost_usd: float = 12.0
    net_roi_usd: float | None = None
    has_logged_result: bool = False
