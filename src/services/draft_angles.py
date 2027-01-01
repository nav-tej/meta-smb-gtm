"""Pick one playbook structure from the current seller's campaign history."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from src.models.campaigns import Campaign
from src.models.outcome import OutcomeCount, read_result
from src.models.post_angles import ANGLE_BY_STRUCTURE, ANGLES, angle_metric
from src.services.channel_learning import _RESULT_CHANNELS
from src.services.playbooks import PlaybookCell, PlaybookStructure


@dataclass(frozen=True)
class ThirdAngleSpec:
    """Distinct third-draft shape when a playbook cell defines fewer than three structures."""

    angle: str
    label: str
    opening_move: str
    steps: tuple[str, ...]


# Curated third-draft shapes for cells with two structures, using reviewed labels in ANGLES
# without asking for ungrounded numbers, quotes, excerpts or client results.
_THIRD_ANGLE_BY_CELL: dict[str, ThirdAngleSpec] = {
    "linkedin.post.leads": ThirdAngleSpec(
        angle="question",
        label="Direct question, practical take",
        opening_move=(
            "Open with one direct question your audience faces in their work, "
            "not a client problem story or a common myth."
        ),
        steps=(
            "hook: one complete question your audience faces in their work",
            "one practical point grounded in your real offer",
            "one concrete step readers can try right away",
            "soft call to action",
        ),
    ),
    "google_business.post.local": ThirdAngleSpec(
        angle="question",
        label="Common customer question",
        opening_move=(
            "Open with one real question nearby customers ask before booking, "
            "not a general service summary or seasonal update."
        ),
        steps=(
            "one complete question nearby customers ask before booking",
            "a plain answer grounded in your saved service facts",
            "the matching button",
        ),
    ),
    "pinterest.pin.sales": ThirdAngleSpec(
        angle="behind_the_making",
        label="How it is made",
        opening_move=(
            "Open with one complete sentence about how the piece is made, "
            "not a catalog spec or a room idea."
        ),
        steps=(
            "title: a complete sentence about how the piece is made, searchable words first",
            "description: one craft or material detail grounded in saved facts",
            "call to action",
        ),
    ),
    "instagram.feed.readers": ThirdAngleSpec(
        angle="story_or_why",
        label="Why I wrote it",
        opening_move=(
            "Open with one complete sentence on what sparked the book or why you wrote it, "
            "not a quoted line or a reader question."
        ),
        steps=(
            "hook: one complete sentence on what sparked the book or why you wrote it",
            "one spoiler-free detail grounded in saved book facts",
            "call to action",
        ),
    ),
    "email.newsletter.readers": ThirdAngleSpec(
        angle="question",
        label="Reader question note",
        opening_move=(
            "Open with a short question readers of the genre care about, "
            "not an excerpt note or a behind-the-book story."
        ),
        steps=(
            "subject: a short question readers of the genre care about (under 50 characters)",
            "preheader: a distinct preview line adding to the subject",
            "two short sentences connecting that question to the book without spoilers",
            "one link",
        ),
    ),
}

_FALLBACK_THIRD_ANGLES: tuple[ThirdAngleSpec, ...] = (
    ThirdAngleSpec(
        angle="question",
        label="Direct question",
        opening_move=(
            "Open with one complete question your audience actually asks about this offer."
        ),
        steps=(
            "hook: one complete question your audience asks",
            "a plain answer grounded in your saved offer facts",
            "call to action",
        ),
    ),
    ThirdAngleSpec(
        angle="story_or_why",
        label="Why it matters",
        opening_move=(
            "Open with one complete sentence explaining why you built or focus on this offer."
        ),
        steps=(
            "hook: one complete sentence on why you built or focus on this offer",
            "one concrete detail grounded in your saved offer facts",
            "call to action",
        ),
    ),
    ThirdAngleSpec(
        angle="behind_the_making",
        label="How it is made",
        opening_move=(
            "Open with one complete sentence showing one step of how you make or deliver it."
        ),
        steps=(
            "hook: one complete sentence on how you make or deliver it",
            "one concrete detail grounded in your saved offer facts",
            "call to action",
        ),
    ),
    ThirdAngleSpec(
        angle="detail_or_spec",
        label="One concrete detail",
        opening_move=(
            "Open with one complete sentence highlighting a specific detail buyers ask about."
        ),
        steps=(
            "hook: one complete sentence on a specific detail buyers ask about",
            "why that detail helps your audience",
            "call to action",
        ),
    ),
    ThirdAngleSpec(
        angle="scene_or_use",
        label="Where it fits",
        opening_move=(
            "Open with one complete sentence picturing where or when your audience uses it."
        ),
        steps=(
            "hook: one complete sentence showing where or when your audience uses it",
            "one concrete detail grounded in your saved offer facts",
            "call to action",
        ),
    ),
    ThirdAngleSpec(
        angle="offer_or_cta",
        label="Clear offer overview",
        opening_move=(
            "Open with one complete sentence stating who the offer is for and what it covers."
        ),
        steps=(
            "hook: one complete sentence stating who the offer is for",
            "one concrete detail grounded in your saved offer facts",
            "call to action",
        ),
    ),
)


def third_slot_angle(cell: PlaybookCell) -> ThirdAngleSpec:
    """Return a reviewed angle and opening move distinct from a cell's existing structures."""
    used_angles = {ANGLE_BY_STRUCTURE.get(s.id) for s in cell.structures}
    preferred = _THIRD_ANGLE_BY_CELL.get(cell.id)
    if preferred is not None and preferred.angle in ANGLES and preferred.angle not in used_angles:
        return preferred
    for spec in _FALLBACK_THIRD_ANGLES:
        if spec.angle in ANGLES and spec.angle not in used_angles:
            return spec
    return _FALLBACK_THIRD_ANGLES[0]


@dataclass
class _History:
    last: int = -1
    skipped: bool = False
    rewritten: int = 0
    positives: list[tuple[OutcomeCount, int]] = field(default_factory=list)

    def rank(self) -> tuple[bool, int, int]:
        # A seller's explicit rejection or repeated rewrites outweigh earlier
        # successes. Break ties with the least recently tried structure.
        return not self.skipped and self.rewritten < 2, len(self.positives), -self.last


def choose_structure(
    document: dict[str, Any],
    campaign: Campaign,
    cell: PlaybookCell | None,
    *,
    now: datetime | None = None,
) -> tuple[PlaybookStructure | None, bool, str, str | None]:
    """Explore once in playbook order, then score eligible structures, skipping the last."""
    from src.services import campaigns, growth_memory

    if (
        not cell
        or not cell.structures
        or cell.goal != campaign.goal
        or cell.channel != campaign.channel
        or campaign.status != "active"
    ):
        return None, False, "", None
    current = now or datetime.now(UTC)
    if current.tzinfo is None:
        current = current.replace(tzinfo=UTC)
    history = {s.id: _History() for s in cell.structures}
    posts = campaigns.campaign_posts(document)
    occurrences = Counter(
        campaigns._safe_id(p.get("id"))
        for p in posts + campaigns.first_posts(document) + campaigns.starter_posts(document)
    )
    # Resolve corrections before checking the count. An unknown answer or zero
    # replaces an older positive. A title match never earns credit.
    latest: dict[str, dict[str, Any]] = {}
    for result in campaigns.outcomes(document):
        pid = campaigns._safe_id(result.get("post_id"))
        if not pid or pid not in occurrences:
            continue
        if pid not in latest or campaigns.result_time(result) >= campaigns.result_time(latest[pid]):
            latest[pid] = result

    last = None
    for index, post in enumerate(posts):
        pid = campaigns._safe_id(post.get("id"))
        structure_id = post.get("structure_id")
        if (
            not pid
            or occurrences[pid] != 1
            or post.get("campaign_id") != campaign.id
            or post.get("audience_id") != campaign.audience_id
            or campaigns._norm(post.get("offer_ref")) != campaigns._norm(campaign.offer_ref)
            or post.get("channel") != campaign.channel
            or post.get("goal") != campaign.goal
            or post.get("cell_id") != cell.id
            or post.get("status") not in ("posted", "skipped", "draft")
            or not isinstance(structure_id, str)
            or structure_id not in history
        ):
            continue
        entry = history[structure_id]
        entry.last = index
        last = structure_id
        if post.get("status") == "skipped":
            if post.get("skip_reason") in ("not_true", "not_my_voice"):
                entry.skipped = True
            continue
        posted = campaigns._when(post.get("posted_at"))
        written = campaigns.written_time(post)
        if (
            post.get("status") != "posted"
            or not posted
            or posted > current
            or (written and written > posted)
        ):
            continue
        share = post.get("edited_share")
        sources = post.get("line_sources")
        # Filling in a prompt is the intended action. Only fully written drafts
        # can tell us that the seller replaced most of our wording.
        if (
            isinstance(sources, list)
            and sources
            and all(source in ("suggestion", "own_words", "fact") for source in sources)
            and type(share) in (int, float)
            and 0.6 < share <= 1
        ):
            entry.rewritten += 1
        result = latest.get(pid)
        if not result:
            continue
        metric = angle_metric(campaign.goal, result.get("primary_metric"))
        if not metric:
            continue
        created = campaigns._when(result.get("created_at"))
        channel = campaigns._channel_id(result.get("channel"), "")
        if (
            not created
            or result.get("campaign_id") != campaign.id
            or result.get("starter_goal")
            or (result.get("updated_at") is not None and not campaigns._when(result["updated_at"]))
            or not posted <= created <= campaigns.result_time(result) <= current
            or result.get("status", "reported") != "reported"
            or _RESULT_CHANNELS.get(channel, channel) != campaign.channel
        ):
            continue
        reading = read_result(result)
        count = reading[metric]
        if not reading["legacy"] and isinstance(count, int) and count > 0:
            entry.positives.append((metric, count))

    memory_scores = growth_memory.angle_scores_from_memory(document)

    untried = [s for s in cell.structures if history[s.id].last < 0]
    if untried:
        if memory_scores:
            chosen_new = max(
                untried,
                key=lambda s: memory_scores.get(ANGLE_BY_STRUCTURE.get(s.id, ""), 0.0),
            )
            return (
                chosen_new,
                False,
                "A new angle to try.",
                ANGLE_BY_STRUCTURE.get(chosen_new.id),
            )
        return untried[0], False, "A new angle to try.", ANGLE_BY_STRUCTURE.get(untried[0].id)

    candidates = [s for s in cell.structures if s.id != last] or cell.structures

    def _score_candidate(s: PlaybookStructure) -> tuple[bool, int, float, int]:
        eligible, positives, neg_last = history[s.id].rank()
        mem_score = memory_scores.get(ANGLE_BY_STRUCTURE.get(s.id, ""), 0.0)
        return (eligible, positives, mem_score, neg_last)

    chosen = max(candidates, key=_score_candidate)
    signal = history[chosen.id]
    reason = "Another angle to try after your last draft."
    if signal.skipped or signal.rewritten >= 2:
        reason = (
            "We ran out of new angles. You skipped this one before, so check that it fits."
            if signal.skipped
            else "You rewrote most of two drafts with this angle. Check the wording before posting."
        )
    elif signal.positives:
        # A broad goal may have asked different questions over time. Never
        # describe mixed counts as repeated evidence for the same question.
        metric, count = signal.positives[-1]
        words = campaigns._goal_words(metric, campaigns._dict(document.get("onboarding")))
        n = sum(question == metric for question, _ in signal.positives)
        if n == 1:
            label = words.one if count == 1 else words.many
            reason = (
                f"You reported {count:,} {label} on a post with this angle. That's an early sign."
            )
        else:
            reason = f"You reported {words.to_count} on {n} posts with this angle."
    elif any(history[s.id].skipped for s in candidates):
        reason = "We moved away from an angle you skipped for its wording or accuracy."
    elif any(history[s.id].rewritten >= 2 for s in candidates):
        reason = "We tried a different angle after you rewrote most of two drafts."
    return chosen, True, reason, ANGLE_BY_STRUCTURE.get(chosen.id)
