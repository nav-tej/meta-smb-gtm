"""Reviewed labels only. No seller or competitor text is used to infer a post angle."""

from typing import Any

from src.models.outcome import PRIMARY_METRICS, OutcomeCount, goal_count

# Structure IDs are unique across the reviewed cells. Classify the intended angle
# from the playbook, never from the seller's caption or the language of a competitor.
ANGLE_BY_STRUCTURE = {
    "scene-detail-cta": "scene_or_use",
    "story-proof-cta": "behind_the_making",
    "gift-idea-cta": "gift_idea",
    "problem-change-lesson": "client_problem",
    "myth-reality": "belief_vs_reality",
    "what-style-use": "detail_or_spec",
    "room-idea": "scene_or_use",
    "service-detail-button": "offer_or_cta",
    "seasonal-update": "seasonal_or_new",
    "excerpt-why-cta": "excerpt",
    "reader-question-cta": "question",
    "note-excerpt-link": "excerpt",
    "behind-the-book": "story_or_why",
}

ANGLES = frozenset(ANGLE_BY_STRUCTURE.values()) | {"proof_or_result"}


def angle_metric(goal: Any, saved: Any) -> OutcomeCount | None:
    """Use the original goal or the actual question saved by Results for a broad goal."""
    explicit = goal_count(goal)
    if explicit:
        return explicit if saved in (None, explicit) else None
    if (
        goal in ("readers", "local", "audience", "sponsors")
        and isinstance(saved, str)
        and saved in PRIMARY_METRICS
    ):
        return saved
    return None
