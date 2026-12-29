"""Aggregate campaign metadata within a signup cohort. Never index seller copy or URLs."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from statistics import median
from typing import Any, get_args

from scripts.creator_test_report import mapping, records, timestamp
from src.models.campaigns import CampaignGoal
from src.models.content_plan import Channel
from src.models.outcome import read_result
from src.models.post_angles import ANGLE_BY_STRUCTURE, ANGLES, angle_metric
from src.services.playbooks import load_cells

MIN_POSTS = 5
SOURCES = {"fact", "suggestion", "own_words", "ask", "none"}
SKIPS = ("not_my_voice", "not_true", "wrong_audience", "no_time", "other")
KINDS = {"art", "craft", "books", "products", "services", "both", "mix", "creator"}
CHANNELS = set(get_args(Channel))
GOALS = set(get_args(CampaignGoal))
PLATFORMS = {
    "instagram_feed": "instagram",
    "instagram_story": "instagram",
    "facebook_feed": "facebook",
}


def _label(value: Any, allowed: Any) -> str:
    return value if isinstance(value, str) and value in allowed else "unknown"


def _key(value: Any) -> str:
    # Identifiers are used within one account only, never printed or carried between accounts.
    return value if isinstance(value, str) and 0 < len(value) <= 160 else ""


def _inspiration(post: dict, suggestions: dict[str, dict]) -> tuple[str, set[str]]:
    """Credit each explicitly linked angle at most once per post, never guess from a site."""
    refs = post.get("suggestion_ids")
    if not isinstance(refs, list) or not refs:
        source = (
            "unknown"
            if "suggestion" in (post.get("hook_source"), post.get("caption_source"))
            else "none"
        )
        return source, set()
    # A subsequent setup run replaces the suggestion list. Prefer the saved yes/no signal.
    frozen = post.get("inspired_by_competitor")
    if frozen is False:
        return "unassisted", set()
    cited = frozen is True
    angles = set()
    missing = False
    for ref in refs:
        item = suggestions.get(_key(ref))
        if not item or any(
            not _key(item.get(k)) or item.get(k) != post.get(k)
            for k in ("structure_id", "cell_id", "channel", "audience_id")
        ):
            missing = True
            continue
        ids = item.get("inspired_by")
        if not isinstance(ids, list) or any(not _key(i) for i in ids):
            missing = True
        elif ids:
            cited = True
            # Current setup emits business IDs alone. Only a source that also
            # records categorical evidence can contribute to the angle table.
            labels = item.get("inspired_by_angles")
            if isinstance(labels, list):
                angles.update(label for label in labels if _key(label) in ANGLES)
    if cited:
        return "competitor", angles
    return ("unknown" if missing else "unassisted"), set()


def _latest(document: dict, end: datetime) -> dict[str, dict]:
    latest: dict[str, tuple[datetime, dict]] = {}
    for row in records(document.get("outcomes")):
        pid = _key(row.get("post_id"))
        created = timestamp(row.get("created_at"))
        at = timestamp(row.get("updated_at") or row.get("created_at"))
        if (
            pid
            and created
            and at
            and created <= at < end
            and (pid not in latest or at >= latest[pid][0])
        ):
            latest[pid] = at, row
    return {pid: row for pid, (_, row) in latest.items()}


def _result(post: dict, row: dict, posted_at: datetime | None) -> tuple[bool, bool, bool]:
    created = timestamp(row.get("created_at"))
    channel = _key(row.get("channel"))
    if (
        not posted_at
        or not created
        or created < posted_at
        or not _key(post.get("campaign_id"))
        or row.get("campaign_id") != post["campaign_id"]
        or row.get("starter_goal")
        or row.get("status", "reported") not in ("unknown", "reported")
        or _key(post.get("channel")) not in CHANNELS
        or PLATFORMS.get(channel, channel) != post.get("channel")
    ):
        return False, False, False
    reading = read_result(row)
    if reading["legacy"]:
        return False, False, False
    metric = angle_metric(post.get("goal"), row.get("primary_metric"))
    count = reading[metric] if metric else None
    counted = isinstance(count, int)
    return True, counted, counted and count > 0


@dataclass
class _Group:
    drafts: int = 0
    posted: int = 0
    edits: list[float] = field(default_factory=list)
    skipped: Counter[str] = field(default_factory=Counter)
    results: int = 0
    measured: int = 0
    positive: int = 0

    def cells(self) -> list[str]:
        def rate(n: int, of: int) -> str:
            return f"{n}/{of} ({n / of:.0%})" if of >= MIN_POSTS else "–"

        return [
            str(self.drafts),
            rate(self.posted, self.drafts),
            f"{median(self.edits):.1%}" if len(self.edits) >= MIN_POSTS else "–",
            rate(sum(self.skipped.values()), self.drafts),
            ", ".join(f"{key} {n}" for key, n in sorted(self.skipped.items()) if n >= MIN_POSTS)
            or "–",
            rate(self.results, self.posted),
            rate(self.measured, self.posted),
            rate(self.positive, self.measured),
        ]


class WhatWorks:
    """Keep only counters and measured rewrite fractions after processing each owner."""

    def __init__(self) -> None:
        self.groups: dict[str, dict[str, _Group]] = defaultdict(lambda: defaultdict(_Group))

    def add(self, document: dict, signup: datetime, now: datetime) -> None:
        posts = records(document.get("campaign_posts"))
        if not posts:
            return
        ids = Counter(_key(p.get("id")) for p in posts)
        stored = records(document.get("post_suggestions"))
        occurrences = Counter(_key(s.get("id")) for s in stored)
        suggestions = {
            key: s for s in stored if (key := _key(s.get("id"))) and occurrences[key] == 1
        }
        latest = _latest(document, now)
        kind = mapping(document.get("onboarding")).get("creator_kind")
        cells = load_cells()
        for post in posts:
            pid = _key(post.get("id"))
            created = timestamp(post.get("created_at"))
            status = post.get("status")
            if (
                not pid
                or ids[pid] != 1
                or not created
                or not signup <= created < now
                or status not in ("draft", "posted", "skipped")
            ):
                continue
            published = timestamp(post.get("posted_at"))
            posted = status == "posted" and published is not None and created <= published < now
            skipped_at = timestamp(post.get("skipped_at"))
            skipped = status == "skipped" and (
                not post.get("skipped_at")
                or (skipped_at is not None and created <= skipped_at < now)
            )
            result, measured, positive = _result(
                post, latest.get(pid, {}), published if posted else None
            )
            share = post.get("edited_share")
            cell_id = _label(post.get("cell_id"), cells)
            cell = cells.get(cell_id)
            structure = _label(
                post.get("structure_id"),
                {s.id for s in cell.structures} if cell else ANGLE_BY_STRUCTURE,
            )
            inspiration, angles = _inspiration(post, suggestions)
            labels = {
                "structure_id": structure,
                "cell_id": cell_id,
                "channel": _label(post.get("channel"), CHANNELS),
                "kind": _label(post.get("creator_kind") or kind, KINDS),
                "goal": _label(post.get("goal"), GOALS),
                "angle": _label(post.get("angle") or ANGLE_BY_STRUCTURE.get(structure), ANGLES),
                "hook_source": _label(post.get("hook_source"), SOURCES),
                "caption_source": _label(post.get("caption_source"), SOURCES),
                "inspired_by": inspiration,
            }
            categories = list(labels.items())
            categories.extend(("competitor_angle", a) for a in angles)
            for field_name, key in categories:
                group = self.groups[field_name][key]
                group.drafts += 1
                group.posted += int(posted)
                group.results += int(result)
                group.measured += int(measured)
                group.positive += int(positive)
                if posted and type(share) in (float, int) and 0 <= share <= 1:
                    group.edits.append(share)
                if skipped:
                    group.skipped[_label(post.get("skip_reason"), SKIPS)] += 1

    def markdown(self) -> list[str]:
        lines = [
            "## What works",
            "",
            "Campaign drafts created since signup, pooled across the selected account weeks. "
            "Posted and skipped rates use all drafts. Result and goal rates use posted drafts. "
            "A result includes an explicit unknown. A measured zero counts toward goal coverage. "
            "Positive rate uses only measured goals. Corrections replace earlier reports.",
            "",
            "Groups smaller than five drafts are omitted. A dash hides rates with fewer than five "
            "eligible posts, medians with fewer than five measured rewrites and individual skip "
            "reasons below five. Inspiration records whether a suggestion cited a competitor. "
            "Competitor angles require an explicit label on a cited suggestion. A draft can "
            "count once in each relevant angle. These observations do not change playbooks.",
            "",
        ]
        shown = False
        for name, groups in self.groups.items():
            rows = [(key, g) for key, g in sorted(groups.items()) if g.drafts >= MIN_POSTS]
            if not rows:
                continue
            shown = True
            lines += [
                f"### {name}",
                "",
                "| Group | Drafts | Posted | Median rewrite | Skipped | Skip reasons "
                "| Result | Goal counted | Positive |",
                "|---|---:|---:|---:|---:|---|---:|---:|---:|",
            ]
            for key, group in rows:
                lines.append("| " + " | ".join([key, *group.cells()]) + " |")
            lines.append("")
        if not shown:
            lines.append("No group has five eligible drafts yet.")
        return lines
