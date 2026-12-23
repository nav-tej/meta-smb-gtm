"""Track F: Verified seller outcomes, move logging, and honest ROI metrics.

Typed results (Dec 22): a result says which counts the seller reported (`measured`), or that they
didn't know (`status: unknown`, every count null). "Check later" saves nothing: the page keeps it
as a reminder only. A result without `measured` is legacy (logged before Dec 22): its four
classic numbers keep their old meaning, where the form saved a blank as 0, and every view marks
it `legacy`. Nothing reads an unmeasured count as 0, and a missing count is never backfilled with
0. Contract: docs/launch/CAMPAIGN_CONTRACT_DEC09.md.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field, computed_field, model_validator

OutcomeCount = Literal["reach", "clicks", "orders", "revenue", "signups", "inquiries", "bookings"]
OutcomeStatus = Literal["reported", "unknown"]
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
# The count that shows each setup goal. Bookings stay a separate step, and the broader goals
# (audience, readers, sponsors, local) have no single count yet.
GOAL_COUNTS: dict[str, OutcomeCount] = {
    "sales": "orders",
    "subscribers": "signups",
    "leads": "inquiries",
}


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
    """The count a setup goal is judged by, or None for a goal without one."""
    return GOAL_COUNTS.get(goal) if isinstance(goal, str) else None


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
    created_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())

    @model_validator(mode="before")
    @classmethod
    def _typed_counts_start_unknown(cls, data: Any) -> Any:
        """A typed result's unmeasured counts are null, never the legacy default 0."""
        if not isinstance(data, dict):
            return data
        data = dict(data)
        if "status" in data and data["status"] not in STATUSES:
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


class OutcomeSummary(BaseModel):
    """Aggregate business metrics computed from seller-logged outcomes only.

    Totals add only numbers a result reported. `counted` says how many results reported each
    count, so 0 orders from three results that counted them differs from nobody counting orders.
    A legacy result counts its four classic numbers, as before.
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
