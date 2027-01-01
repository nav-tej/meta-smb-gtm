"""Server-only persistence for automatic weekly competitor watchlist checks.

Wraps the four `service_role` RPC functions defined in
`supabase/migrations/watchlist_checks.sql`. When `WATCHLIST_AUTO_CHECK_ENABLED`
is off, nothing here calls Supabase.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Literal

from src.clients.supabase import SupabaseError, get_supabase_client
from src.config import get_settings
from src.services.competitor_checks import (
    MAX_STORED_PAGES_PER_COMPETITOR,
    competitor_lines,
    normalize_competitor_url,
)

logger = logging.getLogger(__name__)

# Margins under SQL's 32,768-byte result cap and 65,536-byte snapshot cap.
MAX_RESULT_JSON_BYTES = 30_000
MAX_SNAPSHOT_JSON_BYTES = 60_000


def auto_check_enabled() -> bool:
    """Return True only when WATCHLIST_AUTO_CHECK_ENABLED is explicitly turned on."""
    return bool(get_settings().watchlist_auto_check_enabled)


def display_check(check: dict[str, Any]) -> dict[str, Any]:
    """Never copy private snapshot fields into a result or browser response."""
    return {
        k: v
        for k, v in check.items()
        if k not in ("pages", "competitor_lines", "snapshot_trimmed", "snapshot")
    }


def _normalize_table_checks(
    raw_checks: Any, *, with_snapshots: bool = False
) -> dict[str, dict[str, Any]]:
    by_url: dict[str, dict[str, Any]] = {}
    if not isinstance(raw_checks, list):
        return by_url
    for row in raw_checks:
        if not isinstance(row, dict):
            continue
        site_url = normalize_competitor_url(str(row.get("site_url") or ""))
        if not site_url:
            continue
        result = row.get("result") if isinstance(row.get("result"), dict) else {}
        merged = display_check(result)
        merged["url"] = site_url
        merged["status"] = str(row.get("status") or merged.get("status") or "")
        merged["source"] = str(row.get("source") or merged.get("source") or "manual")
        merged["checked_at"] = str(row.get("checked_at") or merged.get("checked_at") or "")
        merged["summary"] = str(row.get("summary") or merged.get("summary") or "")
        merged["error"] = str(row.get("error") or merged.get("error") or "")
        merged["partial"] = bool(row.get("partial", merged.get("partial", False)))
        snap = row.get("snapshot")
        if with_snapshots and isinstance(snap, dict):
            if isinstance(snap.get("pages"), list):
                merged["pages"] = snap["pages"]
            if snap.get("snapshot_trimmed") is True:
                merged["snapshot_trimmed"] = True
            lines = competitor_lines(
                site_url, snap.get("competitor_lines"), checked_at=merged["checked_at"]
            )
            if lines:
                merged["competitor_lines"] = lines
        by_url[site_url] = merged
    return by_url


async def get_checks(
    user_id: str,
    *,
    with_snapshots: bool = False,
    raise_on_error: bool = False,
) -> dict[str, Any] | None:
    """Read one seller's saved watchlist checks and schedule from Supabase.

    For display reads (`raise_on_error=False`), returns None when the flag is off or
    the table is unavailable so callers can fall back to legacy workspace data.
    For check/write reads (`raise_on_error=True`), raises `SupabaseError` on failure
    so callers never silently overwrite real baselines as "First check".
    """
    if not auto_check_enabled():
        return None
    try:
        data = await get_supabase_client().rpc(
            "muse_watchlist_get",
            {"p_user_id": user_id, "p_with_snapshots": bool(with_snapshots)},
        )
    except SupabaseError as err:
        logger.warning("Watchlist store get_checks unavailable (HTTP %s)", err.status_code)
        if raise_on_error:
            raise
        return None

    sched_raw = data.get("schedule") if isinstance(data.get("schedule"), dict) else {}
    return {
        "enabled": True,
        "checks": _normalize_table_checks(data.get("checks"), with_snapshots=with_snapshots),
        "schedule": {
            # The RPC always returns a boolean. Missing or malformed consent
            # must not be read as permission to start a scheduled check.
            "paused": sched_raw.get("paused") is not False,
            "next_check_at": sched_raw.get("next_check_at"),
            "last_auto_check_at": sched_raw.get("last_auto_check_at"),
        },
    }


def scheduled_snapshots(table_data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """A paid diff can only start from pages saved by the watchlist service.

    A failed first check persists an empty page list. A failed manual check
    can also carry forward a legacy workspace baseline. Neither establishes
    what was on a site. Keep any private history across the next first check.
    """
    snapshots = {}
    for url, row in table_data["checks"].items():
        pages = row.get("pages")
        if (
            not isinstance(pages, list)
            or not pages
            or (row.get("status") == "error" and row.get("source") == "manual")
        ):
            row = {k: v for k, v in row.items() if k != "pages"}
        snapshots[url] = row
    return snapshots


def confirmed_auto_save(result: Any, expected_count: int) -> bool:
    """The save RPC returns the schedule state after its atomic upsert."""
    return (
        isinstance(result, dict)
        and result.get("paused") is False
        and type(result.get("saved")) is int
        and result["saved"] == expected_count > 0
    )


async def save_checks(
    user_id: str,
    *,
    source: Literal["manual", "auto"],
    checks: list[dict[str, Any]],
    keep_urls: list[str],
) -> dict[str, Any]:
    """Upsert checked sites, prune removed sites, and push next_check_at 7 days out."""
    return await get_supabase_client().rpc(
        "muse_watchlist_save",
        {
            "p_user_id": user_id,
            "p_source": source,
            "p_checks": checks,
            "p_keep_urls": keep_urls,
        },
    )


async def claim_due(*, limit: int = 10, lease_seconds: int = 600) -> list[dict[str, Any]]:
    """Claim due unpaused sellers with a lease for the scheduled automatic run."""
    data = await get_supabase_client().rpc(
        "muse_watchlist_claim_due",
        {"p_limit": int(limit), "p_lease_seconds": int(lease_seconds)},
    )
    sellers = data.get("sellers")
    return [s for s in sellers if isinstance(s, dict)] if isinstance(sellers, list) else []


async def set_paused(user_id: str, paused: bool) -> dict[str, Any]:
    """Pause or resume weekly automatic checks for one seller."""
    return await get_supabase_client().rpc(
        "muse_watchlist_set_paused",
        {"p_user_id": user_id, "p_paused": bool(paused)},
    )


async def is_email_confirmed(user_id: str) -> bool:
    """Check `email_confirmed_at` via the Supabase Auth admin API (read-only, never logged).

    Raises `SupabaseError` on lookup failure so a transient Auth outage never deletes
    a seller's saved watchlist rows.
    """
    data = await get_supabase_client().auth(f"admin/users/{user_id}", method="GET", secret=True)
    return bool(str(data.get("email_confirmed_at") or "").strip())


async def load_workspace_document(user_id: str) -> dict[str, Any] | None:
    """Read a seller's workspace document via the secret Supabase client."""
    try:
        rows = await get_supabase_client().workspace(user_id)
    except SupabaseError:
        return None
    if not rows or not isinstance(rows[0], dict):
        return None
    doc = rows[0].get("document")
    return doc if isinstance(doc, dict) else None


def _json_byte_len(obj: Any) -> int:
    return len(json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def _trim_result_to_budget(result: dict[str, Any], max_bytes: int) -> dict[str, Any]:
    trimmed = dict(result)
    for key in ("new_pages", "removed_pages", "price_changes"):
        if isinstance(trimmed.get(key), list):
            trimmed[key] = list(trimmed[key])
    while _json_byte_len(trimmed) > max_bytes:
        candidates = [
            k
            for k in ("new_pages", "removed_pages", "price_changes")
            if isinstance(trimmed.get(k), list) and trimmed[k]
        ]
        if not candidates:
            break
        longest = max(candidates, key=lambda k: len(trimmed[k]))
        trimmed[longest].pop()
    return trimmed


def _trim_snapshot_to_budget(snapshot: dict[str, Any], max_bytes: int) -> dict[str, Any]:
    trimmed = dict(snapshot)
    pages = list(trimmed.get("pages") or []) if isinstance(trimmed.get("pages"), list) else []
    trimmed["pages"] = pages
    # Keep the diff baseline intact whenever possible. Lines are newest first.
    lines = list(trimmed.get("competitor_lines") or [])
    if lines:
        trimmed["competitor_lines"] = lines
    while lines and _json_byte_len(trimmed) > max_bytes:
        lines.pop()
    if not lines:
        trimmed.pop("competitor_lines", None)
    while pages and _json_byte_len(trimmed) > max_bytes:
        trimmed["snapshot_trimmed"] = True
        pages.pop()
    return trimmed


def build_db_check_rows(
    results: list[dict[str, Any]],
    stored_by_url: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Format checked competitor items for `muse_watchlist_save` within table size caps."""
    rows: list[dict[str, Any]] = []
    for item in results:
        site_url = normalize_competitor_url(str(item.get("url") or ""))[:300]
        if len(site_url) < 8:
            continue
        stored = stored_by_url.get(site_url) or {}
        pages = stored.get("pages") if isinstance(stored.get("pages"), list) else []
        display_result = _trim_result_to_budget(
            display_check(item),
            MAX_RESULT_JSON_BYTES,
        )
        checked_at = str(stored.get("checked_at") or item.get("checked_at") or "")
        lines = competitor_lines(site_url, stored.get("competitor_lines"), checked_at=checked_at)
        snapshot_obj = _trim_snapshot_to_budget(
            {
                "pages": pages[:MAX_STORED_PAGES_PER_COMPETITOR],
                "checked_at": checked_at,
                "partial": bool(stored.get("partial", item.get("partial", False))),
                "competitor_lines": lines,
                **({"snapshot_trimmed": True} if stored.get("snapshot_trimmed") else {}),
            },
            MAX_SNAPSHOT_JSON_BYTES,
        )
        rows.append(
            {
                "site_url": site_url,
                "status": str(item.get("status") or "error"),
                "checked_at": str(item.get("checked_at") or ""),
                "summary": str(item.get("summary") or "")[:600],
                "error": str(item.get("error") or "")[:300],
                "partial": bool(item.get("partial", False)),
                "result": display_result,
                "snapshot": snapshot_obj,
            }
        )
    return rows


def merge_checks_for_display(
    table_data: dict[str, Any] | None,
    legacy_checks: Any,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Merge table checks (first) with legacy `preferences.competitor_checks` fallback."""
    merged: dict[str, dict[str, Any]] = {}
    if isinstance(legacy_checks, dict):
        for raw_key, val in legacy_checks.items():
            if not isinstance(val, dict):
                continue
            key = normalize_competitor_url(str(raw_key or val.get("url") or ""))
            if key:
                entry = display_check(val)
                entry.setdefault("source", "manual")
                merged[key] = entry

    enabled = bool(table_data and table_data.get("enabled"))
    if enabled and isinstance(table_data, dict):
        for key, val in (table_data.get("checks") or {}).items():
            if isinstance(val, dict):
                merged[key] = display_check(val)

    sched = (
        table_data.get("schedule")
        if enabled and isinstance(table_data, dict) and isinstance(table_data.get("schedule"), dict)
        else {}
    )
    auto_check = {
        "enabled": enabled,
        "paused": bool(sched.get("paused", False)) if enabled else False,
        "next_check_at": sched.get("next_check_at") if enabled else None,
        "last_auto_check_at": sched.get("last_auto_check_at") if enabled else None,
    }
    return merged, auto_check
