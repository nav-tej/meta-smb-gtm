"""Growth memory models (Dec 28, GROWTH_MEMORY_PLAN_DEC28.md P1).

Per-seller summarized learnings, next experiments, editable objective, and bounded version
history stored in `document.growth_memory` (a protected server-written workspace key).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ANGLE_LABELS: tuple[str, ...] = (
    "question",
    "belief_vs_reality",
    "client_problem",
    "behind_the_making",
    "scene_or_use",
    "gift_idea",
    "detail_or_spec",
    "story_or_why",
    "seasonal_or_new",
    "proof_or_result",
    "excerpt",
    "offer_or_cta",
)

LearningKind = Literal[
    "works",
    "doesnt_work",
    "audience",
    "voice",
    "competitor_pattern",
    "market_trend",
    "open_question",
]
LearningStatus = Literal["active", "retired", "seller_dismissed"]
ConfidenceLevel = Literal["early", "repeated", "strong"]
ObjectiveSource = Literal["setup", "seller", "run"]

LEARNING_ID_PATTERN = r"^[A-Za-z0-9_-]{4,64}$"
MAX_LEARNINGS = 30
MAX_EXPERIMENTS = 3
MAX_HISTORY = 5
MAX_EVIDENCE_PER_ITEM = 12


class LearningItem(BaseModel):
    """One plain-text learning backed by verified workspace evidence IDs."""

    model_config = ConfigDict(extra="allow")

    id: str = Field(pattern=LEARNING_ID_PATTERN)
    kind: LearningKind
    text: str = Field(min_length=3, max_length=240)
    evidence: list[str] = Field(default_factory=list, max_length=MAX_EVIDENCE_PER_ITEM)
    # Always computed on the server from verified evidence counts (never model-trusted).
    confidence: ConfidenceLevel = "early"
    status: LearningStatus = "active"
    first_seen: str = Field(max_length=64)
    last_confirmed: str = Field(max_length=64)
    dismissed_at: str | None = Field(default=None, max_length=64)


class NextExperiment(BaseModel):
    """One bounded experiment to try next, tied to a known angle and verified evidence."""

    model_config = ConfigDict(extra="allow")

    angle: str = Field(min_length=2, max_length=48)
    reason: str = Field(min_length=3, max_length=200)
    evidence: list[str] = Field(default_factory=list, max_length=8)


class MemoryHistoryEntry(BaseModel):
    """Compact snapshot of one past memory version (last 5 kept)."""

    model_config = ConfigDict(extra="allow")

    version: int = Field(ge=1)
    updated_at: str = Field(max_length=64)
    summary: str = Field(min_length=1, max_length=280)
    active_count: int = Field(ge=0)


class GrowthMemory(BaseModel):
    """The seller's growth memory stored at `document.growth_memory`."""

    model_config = ConfigDict(extra="allow")

    version: int = Field(default=0, ge=0)
    objective: str = Field(default="", max_length=240)
    objective_source: ObjectiveSource = "setup"
    learnings: list[LearningItem] = Field(default_factory=list, max_length=MAX_LEARNINGS)
    next_experiments: list[NextExperiment] = Field(default_factory=list, max_length=MAX_EXPERIMENTS)
    history: list[MemoryHistoryEntry] = Field(default_factory=list, max_length=MAX_HISTORY)
    updated_at: str | None = Field(default=None, max_length=64)
    last_refreshed_at: str | None = Field(default=None, max_length=64)


class GrowthMemoryResponse(BaseModel):
    memory: GrowthMemory
    version: int = 0
    owner_id: str = ""


class ObjectiveUpdateRequest(BaseModel):
    objective: str = Field(max_length=240)
    expected_owner: str | None = Field(default=None, max_length=120)
    expected_version: int | None = None


class LearningActionRequest(BaseModel):
    expected_owner: str | None = Field(default=None, max_length=120)
    expected_version: int | None = None
