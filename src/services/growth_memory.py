"""Growth memory service (Dec 28, GROWTH_MEMORY_PLAN_DEC28.md P1).

Provides the shared `memory_context`, `MEMORY_UPDATES`, deterministic `merge` validator,
setup seeder, and seller correction actions (`set_objective`, `dismiss_learning`,
`restore_learning`). Never makes a model call or network request.
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError

from src.models.growth_memory import (
    ANGLE_LABELS,
    MAX_EVIDENCE_PER_ITEM,
    MAX_EXPERIMENTS,
    MAX_HISTORY,
    MAX_LEARNINGS,
    ConfidenceLevel,
    GrowthMemory,
    LearningItem,
    MemoryHistoryEntry,
    NextExperiment,
)
from src.models.outcome import COUNT_FIELDS, decided_counts

GOAL_OBJECTIVES: dict[str, str] = {
    "sales": "Bring in steady orders and sales.",
    "leads": "Bring in qualified inquiries and booked calls.",
    "audience": "Grow a steady audience of right-fit buyers.",
    "readers": "Reach more readers and sell more copies.",
    "subscribers": "Grow newsletter subscribers.",
    "sponsors": "Attract brand partners and sponsors.",
    "local": "Bring in more local customers.",
}

VALID_KINDS: frozenset[str] = frozenset(
    {
        "works",
        "doesnt_work",
        "audience",
        "voice",
        "competitor_pattern",
        "market_trend",
        "open_question",
    }
)
VALID_ANGLES: frozenset[str] = frozenset(ANGLE_LABELS)

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_EM_DASH_RE = re.compile(r"\s*\u2014\s*")
_RESULT_CLAIM_RE = re.compile(
    r"(?i)(?:\b(\d+(?:\.\d+)?)\s+(?:orders?|sales?|inquir(?:y|ies)|bookings?|"
    r"sign-?ups?|subscribers?|clicks?|copies|leads?|clients?|views?|reach(?:ed)?)\b"
    r"|\$\s?(\d+(?:,\d{3})*(?:\.\d{1,2})?))"
)
_UNLOGGED_RESULT_WORD_RE = re.compile(
    r"(?i)\b(?:brought\s+in|generated|drove|resulted\s+in|earned|converted)\s+"
    r"(?:orders?|sales?|inquir(?:y|ies)|bookings?|sign-?ups?|revenue|clients?)\b"
)

# Shared schema/instruction snippet any Muse run can append to request optional memory_updates.
MEMORY_UPDATES: dict[str, Any] = {
    "instruction": (
        "Optionally return `memory_updates` with `learnings_to_add` (at most 4 plain one-line "
        "learnings citing ONLY real evidence ids from this prompt), `learnings_to_retire` "
        "(existing learning ids no longer accurate), and `next_experiments` (1 to 3 angles from "
        + ", ".join(ANGLE_LABELS)
        + "). Never invent numbers or cite ids not present in the input."
    ),
    "schema": {
        "type": "object",
        "properties": {
            "learnings_to_add": {
                "type": "array",
                "maxItems": 4,
                "items": {
                    "type": "object",
                    "required": ["kind", "text", "evidence"],
                    "properties": {
                        "id": {"type": "string"},
                        "kind": {"type": "string", "enum": sorted(VALID_KINDS)},
                        "text": {"type": "string", "maxLength": 240},
                        "evidence": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
            "learnings_to_retire": {"type": "array", "items": {"type": "string"}},
            "next_experiments": {
                "type": "array",
                "maxItems": MAX_EXPERIMENTS,
                "items": {
                    "type": "object",
                    "required": ["angle", "reason", "evidence"],
                    "properties": {
                        "angle": {"type": "string", "enum": list(ANGLE_LABELS)},
                        "reason": {"type": "string", "maxLength": 200},
                        "evidence": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
        },
    },
}


class GrowthMemoryError(Exception):
    """Plain-sentence error raised for invalid seller mutations on growth memory."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _records(value: Any) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _now(now: datetime | None) -> str:
    return (now or datetime.now(UTC)).astimezone(UTC).isoformat()


def _clean_line(raw: Any, limit: int) -> str:
    if not isinstance(raw, str):
        return ""
    cleaned = _CONTROL_RE.sub("", raw)
    cleaned = _EM_DASH_RE.sub(", ", cleaned)
    return " ".join(cleaned.split()).strip()[:limit]


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold().rstrip(" .!?;:")


def compute_confidence(evidence_ids: Iterable[str]) -> ConfidenceLevel:
    """Server-only confidence tier from evidence count (1=early, 2-3=repeated, 4+=strong)."""
    count = len({str(eid).strip() for eid in evidence_ids if str(eid).strip()})
    if count >= 4:
        return "strong"
    if count >= 2:
        return "repeated"
    return "early"


def default_objective(document: dict[str, Any]) -> str:
    """Derive a plain default objective from onboarding when the seller hasn't written one."""
    onb = _dict(document.get("onboarding"))
    for key in ("goal_text", "objective", "custom_goal"):
        typed = _clean_line(onb.get(key), 240)
        if typed:
            return typed
    goal = str(onb.get("goal") or "").strip().lower()
    return GOAL_OBJECTIVES.get(goal, "")


def read_memory(document: dict[str, Any]) -> GrowthMemory:
    """Read stored growth memory safely, filling default objective on read without mutating doc."""
    raw = document.get("growth_memory")
    memory = GrowthMemory()
    if isinstance(raw, dict):
        try:
            memory = GrowthMemory.model_validate(raw)
        except ValidationError:
            memory = GrowthMemory()
    # Recompute server confidence on every read so corrupted or old stored tiers stay truthful.
    recomputed = [
        item.model_copy(update={"confidence": compute_confidence(item.evidence)})
        for item in memory.learnings
    ]
    objective = memory.objective or default_objective(document)
    return memory.model_copy(update={"objective": objective, "learnings": recomputed})


def collect_evidence_index(
    document: dict[str, Any],
    *,
    extra_evidence_ids: Iterable[str] | None = None,
    extra_competitor_ids: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Inventory every verified evidence ID and logged outcome number in the workspace."""
    prefs = _dict(document.get("preferences"))
    research = _dict(_dict(prefs.get("profile_meta")).get("research"))

    post_ids: set[str] = set()
    for pool in (
        research.get("first_posts"),
        research.get("past_posts"),
        document.get("campaign_posts"),
        document.get("starter_posts"),
    ):
        for p in _records(pool):
            pid = _clean_line(p.get("id"), 120)
            if pid:
                post_ids.add(pid)

    outcome_ids: set[str] = set()
    outcome_numbers: set[float] = set()
    for out in _records(document.get("outcomes")):
        oid = _clean_line(out.get("id"), 120)
        if oid:
            outcome_ids.add(oid)
        known = decided_counts(out)
        for field_name in COUNT_FIELDS:
            val = known.get(field_name)
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                outcome_numbers.add(float(val))
        rev = out.get("revenue")
        if isinstance(rev, (int, float)) and not isinstance(rev, bool):
            outcome_numbers.add(float(rev))

    competitor_ids: set[str] = set()
    for sim in _records(research.get("similar_businesses")):
        sid = _clean_line(sim.get("id"), 120)
        if sid:
            competitor_ids.add(sid)
    for comp_key, comp_val in _dict(prefs.get("competitor_checks")).items():
        if isinstance(comp_key, str) and comp_key.strip():
            competitor_ids.add(comp_key.strip()[:160])
        if isinstance(comp_val, dict):
            cid = _clean_line(comp_val.get("id"), 120)
            if cid:
                competitor_ids.add(cid)
    for line in _records(prefs.get("competitor_lines")):
        lid = _clean_line(line.get("id"), 120)
        if lid:
            competitor_ids.add(lid)
    for extra_c in extra_competitor_ids or ():
        cleaned = _clean_line(extra_c, 160)
        if cleaned:
            competitor_ids.add(cleaned)

    entry_ids: set[str] = set()
    for entry in _records(prefs.get("memory_entries")):
        if entry.get("status") == "dismissed":
            continue
        eid = _clean_line(entry.get("id"), 120)
        if eid:
            entry_ids.add(eid)

    audience_ids: set[str] = set()
    for aud in _records(research.get("audiences")):
        aid = _clean_line(aud.get("id"), 120)
        if aid:
            audience_ids.add(aid)

    suggestion_ids: set[str] = set()
    for sug in _records(document.get("post_suggestions")):
        sid = _clean_line(sug.get("id"), 120)
        if sid:
            suggestion_ids.add(sid)

    extra_ids = {_clean_line(e, 160) for e in (extra_evidence_ids or ()) if _clean_line(e, 160)}
    all_ids = (
        post_ids
        | outcome_ids
        | competitor_ids
        | entry_ids
        | audience_ids
        | suggestion_ids
        | extra_ids
    )
    return {
        "all_ids": all_ids,
        "post_ids": post_ids,
        "outcome_ids": outcome_ids,
        "outcome_numbers": outcome_numbers,
        "competitor_ids": competitor_ids,
        "entry_ids": entry_ids,
        "audience_ids": audience_ids,
        "suggestion_ids": suggestion_ids,
    }


def _claims_unverified_result(text: str, index: dict[str, Any]) -> bool:
    """Drop claims of numeric results that don't match any stored outcome, or any claimed result
    when the seller has logged zero outcomes."""
    outcome_numbers: set[float] = index["outcome_numbers"]
    has_outcomes = bool(index["outcome_ids"] or outcome_numbers)
    matches = list(_RESULT_CLAIM_RE.finditer(text))
    if matches:
        if not has_outcomes:
            return True
        for m in matches:
            raw_num = (m.group(1) or m.group(2) or "").replace(",", "")
            try:
                num = float(raw_num)
            except ValueError:
                return True
            if num not in outcome_numbers:
                return True
    return bool(not has_outcomes and _UNLOGGED_RESULT_WORD_RE.search(text))


def _compact_voice_guide(document: dict[str, Any]) -> dict[str, Any]:
    """Extract a compact voice summary for Muse prompts without failing on older voice dicts."""
    raw = _dict(document.get("voice_profile"))
    out: dict[str, Any] = {}
    for key in ("tone", "formality", "caption_length", "sign_off"):
        val = _clean_line(raw.get(key), 120)
        if val:
            out[key] = val
    for flag in ("uses_emojis", "uses_hashtags"):
        if isinstance(raw.get(flag), bool):
            out[flag] = raw[flag]
    for list_key, cap in (
        ("words_to_avoid", 12),
        ("phrases_to_avoid", 8),
        ("recurring_words", 10),
        ("rules", 10),
    ):
        vals = raw.get(list_key)
        if isinstance(vals, list):
            cleaned = [_clean_line(v, 140) for v in vals[:cap] if _clean_line(v, 140)]
            if cleaned:
                out[list_key] = cleaned
    return out


def memory_context(document: dict[str, Any]) -> dict[str, Any]:
    """Bounded prompt context block (~500 tokens max) for any Muse run.

    Competitor patterns and market trends are separated into `untrusted_market_notes` so callers
    can keep competitor text out of seller instructions.
    """
    mem = read_memory(document)
    active = [item for item in mem.learnings if item.status == "active"]
    active.sort(key=lambda item: item.last_confirmed, reverse=True)

    seller_learnings: list[dict[str, Any]] = []
    market_notes: list[dict[str, Any]] = []
    for item in active[:10]:
        row = {
            "id": item.id,
            "kind": item.kind,
            "text": item.text,
            "confidence": item.confidence,
            "evidence": item.evidence[:4],
        }
        if item.kind in {"competitor_pattern", "market_trend"}:
            market_notes.append(row)
        else:
            seller_learnings.append(row)

    dismissed = [item.text for item in mem.learnings if item.status == "seller_dismissed"][:5]
    experiments = [
        {"angle": exp.angle, "reason": exp.reason, "evidence": exp.evidence[:3]}
        for exp in mem.next_experiments[:MAX_EXPERIMENTS]
    ]
    return {
        "memory_version": mem.version,
        "objective": mem.objective,
        "learnings": seller_learnings,
        "untrusted_market_notes": market_notes,
        "do_not_repeat_dismissed": dismissed,
        "next_experiments": experiments,
        "voice": _compact_voice_guide(document),
    }


def _append_history(memory: GrowthMemory, stamp: str, summary: str) -> list[MemoryHistoryEntry]:
    active_count = sum(1 for item in memory.learnings if item.status == "active")
    entry = MemoryHistoryEntry(
        version=memory.version,
        updated_at=stamp,
        summary=_clean_line(summary, 280) or f"Memory updated to version {memory.version}.",
        active_count=active_count,
    )
    return [*memory.history, entry][-MAX_HISTORY:]


def merge(
    document: dict[str, Any],
    updates: Any,
    *,
    extra_evidence_ids: Iterable[str] | None = None,
    extra_competitor_ids: Iterable[str] | None = None,
    now: datetime | None = None,
) -> tuple[dict[str, Any], GrowthMemory, dict[str, int]]:
    """Validate and merge optional `memory_updates` into `document.growth_memory`.

    Never raises on bad model output; invalid updates are counted in `stats["dropped"]` and
    ignored so the calling Muse run still succeeds.
    """
    current = read_memory(document)
    stats = {"added": 0, "updated": 0, "retired": 0, "dropped": 0}
    if not isinstance(updates, dict):
        return document, current, stats

    stamp = _now(now)
    index = collect_evidence_index(
        document,
        extra_evidence_ids=extra_evidence_ids,
        extra_competitor_ids=extra_competitor_ids,
    )
    all_ids: set[str] = index["all_ids"]
    competitor_ids: set[str] = index["competitor_ids"]

    learnings = [item.model_copy(deep=True) for item in current.learnings]
    by_id = {item.id: i for i, item in enumerate(learnings)}
    by_text = {_norm(item.text): i for i, item in enumerate(learnings)}
    changed = False

    # 1. Retire active learnings listed in learnings_to_retire (never override seller_dismissed).
    retire_list = updates.get("learnings_to_retire")
    if isinstance(retire_list, list):
        for raw_id in retire_list[:10]:
            lid = _clean_line(raw_id, 64)
            idx = by_id.get(lid)
            if idx is None:
                continue
            if learnings[idx].status == "active":
                learnings[idx] = learnings[idx].model_copy(
                    update={"status": "retired", "last_confirmed": stamp}
                )
                stats["retired"] += 1
                changed = True

    # 2. Validate and merge learnings_to_add.
    to_add = updates.get("learnings_to_add")
    if isinstance(to_add, list):
        for raw_item in to_add[:10]:
            if not isinstance(raw_item, dict):
                stats["dropped"] += 1
                continue
            kind = str(raw_item.get("kind") or "").strip()
            text = _clean_line(raw_item.get("text"), 240)
            raw_ev = raw_item.get("evidence")
            if kind not in VALID_KINDS or len(text) < 3 or not isinstance(raw_ev, list):
                stats["dropped"] += 1
                continue
            evidence = list(
                dict.fromkeys(_clean_line(eid, 160) for eid in raw_ev if _clean_line(eid, 160))
            )[:MAX_EVIDENCE_PER_ITEM]
            # Every cited evidence id MUST exist in the workspace or this run.
            if not evidence or any(eid not in all_ids for eid in evidence):
                stats["dropped"] += 1
                continue
            # A market_trend MUST cite at least one competitor line or watched-site check.
            if kind == "market_trend" and not any(eid in competitor_ids for eid in evidence):
                stats["dropped"] += 1
                continue
            # Never allow unlogged results or mismatched outcome numbers.
            if _claims_unverified_result(text, index):
                stats["dropped"] += 1
                continue

            req_id = _clean_line(raw_item.get("id"), 64)
            match_idx = by_id.get(req_id) if req_id in by_id else by_text.get(_norm(text))
            if match_idx is not None:
                existing = learnings[match_idx]
                merged_ev = list(dict.fromkeys([*existing.evidence, *evidence]))[
                    :MAX_EVIDENCE_PER_ITEM
                ]
                has_new_ev = any(eid not in existing.evidence for eid in evidence)
                # Seller-dismissed learnings come back ONLY with genuinely new evidence.
                if existing.status == "seller_dismissed" and not has_new_ev:
                    stats["dropped"] += 1
                    continue
                learnings[match_idx] = existing.model_copy(
                    update={
                        "text": text,
                        "evidence": merged_ev,
                        "confidence": compute_confidence(merged_ev),
                        "status": "active",
                        "last_confirmed": stamp,
                        "dismissed_at": None,
                    }
                )
                by_text[_norm(text)] = match_idx
                stats["updated"] += 1
                changed = True
            else:
                if len(learnings) >= MAX_LEARNINGS:
                    # Drop oldest retired item first to stay bounded; never drop dismissed items.
                    ret_idx = next(
                        (i for i, item in enumerate(learnings) if item.status == "retired"), None
                    )
                    if ret_idx is None:
                        stats["dropped"] += 1
                        continue
                    learnings.pop(ret_idx)
                    by_id = {item.id: i for i, item in enumerate(learnings)}
                    by_text = {_norm(item.text): i for i, item in enumerate(learnings)}
                new_id = "lrn_" + secrets.token_hex(6)
                item = LearningItem(
                    id=new_id,
                    kind=kind,  # type: ignore[arg-type]
                    text=text,
                    evidence=evidence,
                    confidence=compute_confidence(evidence),
                    status="active",
                    first_seen=stamp,
                    last_confirmed=stamp,
                )
                by_id[new_id] = len(learnings)
                by_text[_norm(text)] = len(learnings)
                learnings.append(item)
                stats["added"] += 1
                changed = True

    # 3. Validate next_experiments when provided.
    next_experiments = list(current.next_experiments)
    raw_exps = updates.get("next_experiments")
    if isinstance(raw_exps, list):
        valid_exps: list[NextExperiment] = []
        for raw_exp in raw_exps[:MAX_EXPERIMENTS]:
            if not isinstance(raw_exp, dict):
                stats["dropped"] += 1
                continue
            angle = _clean_line(raw_exp.get("angle"), 48)
            reason = _clean_line(raw_exp.get("reason"), 200)
            raw_ev = raw_exp.get("evidence")
            if angle not in VALID_ANGLES or len(reason) < 3 or not isinstance(raw_ev, list):
                stats["dropped"] += 1
                continue
            ev_ids = list(
                dict.fromkeys(_clean_line(eid, 160) for eid in raw_ev if _clean_line(eid, 160))
            )[:8]
            if not ev_ids or any(eid not in all_ids for eid in ev_ids):
                stats["dropped"] += 1
                continue
            valid_exps.append(NextExperiment(angle=angle, reason=reason, evidence=ev_ids))
        if valid_exps:
            next_experiments = valid_exps
            changed = True

    if not changed:
        return document, current, stats

    next_version = current.version + 1
    summary = (
        f"Added {stats['added']}, updated {stats['updated']}, retired {stats['retired']} learnings."
    )
    updated = current.model_copy(
        update={
            "version": next_version,
            "learnings": learnings,
            "next_experiments": next_experiments,
            "updated_at": stamp,
        }
    )
    updated = updated.model_copy(update={"history": _append_history(updated, stamp, summary)})
    return {**document, "growth_memory": updated.model_dump(mode="json")}, updated, stats


def set_objective(
    document: dict[str, Any],
    objective: str,
    *,
    now: datetime | None = None,
) -> tuple[dict[str, Any], GrowthMemory, bool]:
    """Save the seller's own objective in `document.growth_memory`."""
    current = read_memory(document)
    cleaned = _clean_line(objective, 240)
    if not cleaned:
        raise GrowthMemoryError(422, "Write a short objective before saving.")
    if cleaned == current.objective and current.objective_source == "seller":
        return document, current, False
    stamp = _now(now)
    next_version = current.version + 1
    updated = current.model_copy(
        update={
            "version": next_version,
            "objective": cleaned,
            "objective_source": "seller",
            "updated_at": stamp,
        }
    )
    updated = updated.model_copy(
        update={"history": _append_history(updated, stamp, "Updated seller objective.")}
    )
    return {**document, "growth_memory": updated.model_dump(mode="json")}, updated, True


def dismiss_learning(
    document: dict[str, Any],
    learning_id: str,
    *,
    now: datetime | None = None,
) -> tuple[dict[str, Any], GrowthMemory, bool]:
    """Mark a learning `seller_dismissed` ("Not true")."""
    current = read_memory(document)
    learnings = [item.model_copy(deep=True) for item in current.learnings]
    idx = next((i for i, item in enumerate(learnings) if item.id == learning_id), None)
    if idx is None:
        raise GrowthMemoryError(404, "We couldn't find that learning. Reload and try again.")
    if learnings[idx].status == "seller_dismissed":
        return document, current, False
    stamp = _now(now)
    learnings[idx] = learnings[idx].model_copy(
        update={"status": "seller_dismissed", "dismissed_at": stamp}
    )
    next_version = current.version + 1
    updated = current.model_copy(
        update={"version": next_version, "learnings": learnings, "updated_at": stamp}
    )
    updated = updated.model_copy(
        update={"history": _append_history(updated, stamp, f"Seller dismissed {learning_id}.")}
    )
    return {**document, "growth_memory": updated.model_dump(mode="json")}, updated, True


def restore_learning(
    document: dict[str, Any],
    learning_id: str,
    *,
    now: datetime | None = None,
) -> tuple[dict[str, Any], GrowthMemory, bool]:
    """Restore a `seller_dismissed` learning back to `active`."""
    current = read_memory(document)
    learnings = [item.model_copy(deep=True) for item in current.learnings]
    idx = next((i for i, item in enumerate(learnings) if item.id == learning_id), None)
    if idx is None:
        raise GrowthMemoryError(404, "We couldn't find that learning. Reload and try again.")
    if learnings[idx].status == "active":
        return document, current, False
    stamp = _now(now)
    learnings[idx] = learnings[idx].model_copy(
        update={"status": "active", "dismissed_at": None, "last_confirmed": stamp}
    )
    next_version = current.version + 1
    updated = current.model_copy(
        update={"version": next_version, "learnings": learnings, "updated_at": stamp}
    )
    updated = updated.model_copy(
        update={"history": _append_history(updated, stamp, f"Seller restored {learning_id}.")}
    )
    return {**document, "growth_memory": updated.model_dump(mode="json")}, updated, True
