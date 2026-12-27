"""Track F: Verified seller outcomes, move logging, and honest ROI metrics.

Typed results (Dec 22): a result says which counts the seller reported (`measured`), or that they
didn't know (`status: unknown`, every count null). "Check later" saves nothing: the page keeps it
as a reminder only. A result without `measured` is legacy (logged before Dec 22): its four
classic numbers keep their old meaning, where the form saved a blank as 0, and every view marks
it `legacy`. Nothing reads an unmeasured count as 0, and a missing count is never backfilled with
0. Contract: docs/launch/CAMPAIGN_CONTRACT_DEC09.md.

Result guarantees (Dec 23): a result keeps the count the Results page asked for when it was logged
(`primary_metric`, stamped by the server), so changing the goal later never re-judges it, and
the page's retry key
(`request_id`, never the result's id). Both read leniently: a stored value that isn't valid reads
as none instead of hiding the result. Report: docs/launch/CLAUDE_RESULT_GUARANTEES_DEC23.md.
"""

from __future__ import annotations

import math
import re
from datetime import UTC, datetime
from typing import Any, Literal, cast
from uuid import uuid4

from pydantic import BaseModel, Field, computed_field, field_validator, model_validator

from src.models.campaigns import REQUEST_ID_PATTERN

OutcomeCount = Literal["reach", "clicks", "orders", "revenue", "signups", "inquiries", "bookings"]
OutcomeStatus = Literal["reported", "unknown"]
StarterGoal = Literal["subscribers", "book_sales", "sale", "reply", "message", "call"]
STARTER_METRICS: dict[StarterGoal, OutcomeCount] = {
    "subscribers": "signups",
    "book_sales": "orders",
    "sale": "orders",
    "reply": "inquiries",
    "message": "inquiries",
    "call": "bookings",
}
COUNT_FIELDS: tuple[OutcomeCount, ...] = (
    "reach",
    "clicks",
    "orders",
    "revenue",
    "signups",
    "inquiries",
    "bookings",
)
CLASSIC_FIELDS: tuple[OutcomeCount, ...] = COUNT_FIELDS[:4]
NEW_FIELDS: tuple[OutcomeCount, ...] = COUNT_FIELDS[4:]
STATUSES: frozenset[str] = frozenset({"reported", "unknown"})
# The count that shows each setup goal. Bookings stay a separate step. The broader goals
# (audience, readers, sponsors, local) are judged by the question the Results page asks instead:
# see `primary_count`.
GOAL_COUNTS: dict[str, OutcomeCount] = {
    "sales": "orders",
    "subscribers": "signups",
    "leads": "inquiries",
}
# The counts a result can be judged by. A stored `primary_metric` outside these reads as none.
PRIMARY_METRICS: frozenset[str] = frozenset(GOAL_COUNTS.values())
BUSINESS_TYPES: frozenset[str] = frozenset({"products", "services", "both"})
REQUEST_ID_RE = re.compile(REQUEST_ID_PATTERN)


def count_value(value: Any) -> int | float | None:
    """A stored count as a number, or None when it isn't one. Never a default 0."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value if value >= 0 else None


def measured_names(value: Any) -> list[OutcomeCount]:
    """A stored `measured` list in a fixed order. A name a newer writer added is skipped rather
    than failing the whole result, so a rollback never hides it."""
    if not isinstance(value, list):
        return []
    names = {item for item in value if isinstance(item, str)}
    return [name for name in COUNT_FIELDS if name in names]


def is_typed(raw: dict[str, Any]) -> bool:
    """A result that says what was measured (or that nothing was known)."""
    return raw.get("measured") is not None or raw.get("status") == "unknown"


def goal_count(goal: Any) -> OutcomeCount | None:
    """Return a goal's explicit count. Broad goals get a fallback only on Results."""
    return GOAL_COUNTS.get(goal) if isinstance(goal, str) else None


def _setting(value: Any) -> str:
    """A saved onboarding setting as the Results page reads it: trimmed, lowercased text."""
    return value.strip().lower() if isinstance(value, str) else ""


def primary_count(onboarding: Any) -> OutcomeCount:
    """The count the Results page asks for first (`currentGoalSpec` in progress.html), from the
    saved onboarding, so a result is judged by the question the seller answered (Dec 23):
    - goal sales: orders ("How many copies sold?" for an author); subscribers: signups; leads:
      inquiries (the `GOAL_COUNTS` goals);
    - any other goal (readers, audience, sponsors, local) or none: orders for an author
      (`creator_kind` exactly "books"), inquiries for a services business (`business_type`
      services, or no known business type and `creator_kind` services), else orders.
    Goal and business type are read trimmed and lowercased, as the page does; a value that isn't
    text counts as unset. Keep this in step with the page."""
    saved = onboarding if isinstance(onboarding, dict) else {}
    by_goal = GOAL_COUNTS.get(_setting(saved.get("goal")))
    if by_goal:
        return by_goal
    if saved.get("creator_kind") == "books":
        return "orders"
    business = _setting(saved.get("business_type"))
    if business not in BUSINESS_TYPES:
        business = "services" if _setting(saved.get("creator_kind")) == "services" else ""
    return "inquiries" if business == "services" else "orders"


def result_goal_count(raw: Any, current: OutcomeCount | None = None) -> OutcomeCount | None:
    """The count a result is judged by: the one stored when it was logged (`primary_metric`),
    else `current`, the count the page asks for now (`primary_count`). The stored one wins, so
    changing the goal never re-judges a result that has one. Takes a stored row or an
    `Outcome`. A device starter carries its own question, including booked calls."""
    if isinstance(raw, dict):
        stored = raw.get("primary_metric")
        starter = raw.get("starter_goal")
    else:
        stored = getattr(raw, "primary_metric", None)
        starter = getattr(raw, "starter_goal", None)
    if isinstance(starter, str) and starter in STARTER_METRICS:
        return STARTER_METRICS[cast(StarterGoal, starter)]
    if isinstance(stored, str) and stored in PRIMARY_METRICS:
        return cast(OutcomeCount, stored)
    return current


def read_result(raw: Any) -> dict[str, Any]:
    """How a stored result reads, without filling a gap with 0.

    Returns every count (a number or None) plus `measured`, `status` and `legacy`:
    - typed: only the measured counts that hold a number; "I don't know" keeps them all null;
    - legacy: the four classic numbers as stored (null when missing), the newer counts null.
    """
    row = raw if isinstance(raw, dict) else {}
    counts: dict[str, Any] = dict.fromkeys(COUNT_FIELDS)
    if not is_typed(row):
        for key in CLASSIC_FIELDS:
            counts[key] = count_value(row.get(key))
        return {**counts, "measured": None, "status": "reported", "legacy": True}
    status = "unknown" if row.get("status") == "unknown" else "reported"
    listed = [] if status == "unknown" else measured_names(row.get("measured"))
    measured = [key for key in listed if count_value(row.get(key)) is not None]
    for key in measured:
        counts[key] = count_value(row.get(key))
    return {**counts, "measured": measured, "status": status, "legacy": False}


def decided_counts(raw: Any) -> dict[str, int | float]:
    """The counts a decision may rest on: a typed result's measured counts, or a legacy result's
    numbers above 0. A legacy 0 is left out because the old form saved a blank as 0."""
    reading = read_result(raw)
    if reading["legacy"]:
        return {key: reading[key] for key in CLASSIC_FIELDS if reading[key]}
    return {key: reading[key] for key in reading["measured"]}


class Outcome(BaseModel):
    """A business outcome a seller logged for something they posted."""

    id: str = Field(default_factory=lambda: str(uuid4()))
    title: str = Field(min_length=1, max_length=150)
    date: str = Field(default_factory=lambda: datetime.now(UTC).date().isoformat())
    channel: str = Field(default="site", max_length=50)
    minutes: int = Field(default=15, ge=0)
    # The classic defaults are the legacy meaning (a blank was saved as 0). A typed result's
    # unmeasured counts are null instead; see `_typed_counts_start_unknown`.
    reach: int | None = Field(default=0, ge=0)
    clicks: int | None = Field(default=0, ge=0)
    orders: int | None = Field(default=0, ge=0)
    revenue: float | None = Field(default=0.0, ge=0.0)
    signups: int | None = Field(default=None, ge=0)
    inquiries: int | None = Field(default=None, ge=0)
    bookings: int | None = Field(default=None, ge=0)
    # Dec 22: the counts the seller reported. None marks a legacy result.
    measured: list[OutcomeCount] | None = None
    status: OutcomeStatus = "reported"
    notes: str | None = Field(default=None, max_length=500)
    # Dec 9: the first post and campaign a result belongs to, when the seller logged it from
    # their links. Kept only when they name the owner's own records.
    post_id: str | None = Field(default=None, max_length=120)
    campaign_id: str | None = Field(default=None, max_length=20)
    # The server freezes the linked draft, campaign or setup question on the first save.
    # A device starter has no workspace post. Its goal also covers calls (bookings), which
    # are separate from the setup goal counts allowed in primary_metric.
    starter_goal: StarterGoal | None = None
    primary_metric: OutcomeCount | None = None
    # Dec 23: the page's retry key for this submission. Never the result's id.
    request_id: str | None = None
    created_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    updated_at: str | None = None
    first_goal_counted_at: str | None = None

    @field_validator("starter_goal", mode="before")
    @classmethod
    def _a_starter_goal_or_none(cls, value: Any) -> Any:
        """A stored goal this version does not recognize must not hide the result."""
        return value if isinstance(value, str) and value in STARTER_METRICS else None

    @field_validator("updated_at", "first_goal_counted_at", mode="before")
    @classmethod
    def _a_timestamp_or_none(cls, value: Any) -> Any:
        return value if isinstance(value, str) and value else None

    @field_validator("primary_metric", mode="before")
    @classmethod
    def _a_goal_count_or_none(cls, value: Any) -> Any:
        """A stored value that isn't a goal's count (a newer writer's, or a malformed one) reads
        as none, so readers fall back to the current goal instead of losing the result."""
        return value if isinstance(value, str) and value in PRIMARY_METRICS else None

    @field_validator("request_id", mode="before")
    @classmethod
    def _a_retry_key_or_none(cls, value: Any) -> Any:
        """A malformed stored key reads as none rather than hiding the result."""
        return value if isinstance(value, str) and REQUEST_ID_RE.fullmatch(value) else None

    @model_validator(mode="before")
    @classmethod
    def _typed_counts_start_unknown(cls, data: Any) -> Any:
        """A typed result's unmeasured counts are null, never the legacy default 0."""
        if not isinstance(data, dict):
            return data
        data = dict(data)
        # A malformed stored status (a list, say) is dropped; `not in` on it would raise TypeError,
        # which no reader catches (Dec 23).
        status = data.get("status")
        if "status" in data and not (isinstance(status, str) and status in STATUSES):
            data.pop("status")
        if is_typed(data):
            data["measured"] = measured_names(data.get("measured"))
            for key in COUNT_FIELDS:
                data.setdefault(key, None)
        return data

    @model_validator(mode="after")
    def _keep_only_measured(self) -> Outcome:
        """Read a typed result by what it says it measured: a count it didn't list is null, and
        a listed count without a number is not measured."""
        if self.measured is None:
            return self
        if self.status == "unknown":
            measured: list[OutcomeCount] = []
        else:
            measured = [key for key in self.measured if getattr(self, key) is not None]
        for key in COUNT_FIELDS:
            if key not in measured:
                setattr(self, key, None)
        self.measured = measured
        return self

    @computed_field  # type: ignore[prop-decorator]
    @property
    def legacy(self) -> bool:
        """Logged before results said what was measured: a 0 here may be a blank."""
        return self.measured is None


class ChannelPost(BaseModel):
    """One linked post's latest reported value of its group's goal count."""

    post_id: str
    date: str
    value: int | float


class ChannelHistory(BaseModel):
    """One campaign's linked results on one channel for one goal count: read-only context for
    later channel advice. Never compared across campaigns."""

    campaign_id: str
    channel: str
    primary_metric: OutcomeCount
    # Linked results in this group, and how many of them reported the count (0 included).
    results_logged: int
    results_reported: int
    # Up to two distinct posts that reported the count, newest first.
    latest: list[ChannelPost] = Field(default_factory=list)


class OutcomeSummary(BaseModel):
    """Aggregate business metrics computed from seller-logged outcomes only.

    Totals add only numbers a result reported. `counted` says how many results reported each
    count, so 0 orders from three results that counted them differs from nobody counting orders.
    A legacy result counts its four classic numbers, as before. `net_roi_usd` needs revenue from
    every result (Dec 23): `counted["revenue"]` of `moves_count` shows the coverage.
    """

    moves_count: int = 0
    total_revenue_usd: float = 0.0
    total_minutes: int = 0
    total_reach: int = 0
    total_clicks: int = 0
    total_orders: int = 0
    total_signups: int = 0
    total_inquiries: int = 0
    total_bookings: int = 0
    counted: dict[str, int] = Field(default_factory=lambda: dict.fromkeys(COUNT_FIELDS, 0))
    unknown_results: int = 0
    legacy_results: int = 0
    plan_cost_usd: float = 12.0
    net_roi_usd: float | None = None
    has_logged_result: bool = False
    channel_history: list[ChannelHistory] = Field(default_factory=list)
