"""Server-only persistence for automatic weekly competitor watchlist checks.

Wraps the `service_role` RPC functions defined in
`supabase/migrations/watchlist_checks.sql` and
`supabase/migrations/watchlist_forget.sql`. When `WATCHLIST_AUTO_CHECK_ENABLED`
is off, display reads and scheduled checks stay off, while `forget_sites` still
deletes stored rows for removed sites if any exist.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable
from typing import Any, Literal

from src.clients.supabase import SupabaseError, get_supabase_client
from src.config import get_settings
from src.services.competitor_checks import (
    MAX_STORED_PAGES_PER_COMPETITOR,
    competitor_lines,
    extract_selected_competitors,
    normalize_competitor_url,
)

logger = logging.getLogger(__name__)

# Margins under SQL's 32,768-byte result cap and 65,536-byte snapshot cap.
MAX_RESULT_JSON_BYTES = 30_000
MAX_SNAPSHOT_JSON_BYTES = 60_000
MAX_FORGET_URLS_PER_CALL = 50


def normalize_site_url(raw_url: str) -> str:
    """Normalize a competitor URL with the same 300-char cap used by watchlist_checks."""
    site_url = normalize_competitor_url(str(raw_url or ""))[:300]
    return site_url if len(site_url) >= 8 else ""


def _normalize_forget_urls(site_urls: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    cleaned: list[str] = []
    for raw in site_urls:
        site_url = normalize_site_url(str(raw or ""))
        if not site_url or site_url in seen:
            continue
        seen.add(site_url)
        cleaned.append(site_url)
    return cleaned


def listed_watchlist_urls(doc: Any, *, selected_only: bool = False) -> list[str]:
    """Normalized site URLs listed in either `preferences.competitor_entries` or
    `onboarding.competitors`."""
    if not isinstance(doc, dict):
        return []
    prefs = doc.get("preferences") if isinstance(doc.get("preferences"), dict) else {}
    onb = doc.get("onboarding") if isinstance(doc.get("onboarding"), dict) else {}

    seen: set[str] = set()
    urls: list[str] = []
    for raw_list in (prefs.get("competitor_entries"), onb.get("competitors")):
        if not isinstance(raw_list, list):
            continue
        for item in raw_list:
            if isinstance(item, str):
                raw_url = item.strip()
                is_selected = True
            elif isinstance(item, dict):
                is_selected = item.get("selected", True) is not False
                raw_url = str(item.get("url") or "").strip()
            else:
                continue
            if selected_only and not is_selected:
                continue
            site_url = normalize_site_url(raw_url)
            if site_url and site_url not in seen:
                seen.add(site_url)
                urls.append(site_url)
    return urls


def dropped_watchlist_urls(before_doc: Any, after_doc: Any) -> list[str]:
    """Return normalized URLs that left the watchlist across both lists.

    A site removed from one list but still present (and selected, when active) in the
    other list keeps its check.
    """
    before_active = listed_watchlist_urls(before_doc, selected_only=True)
    after_active_set = set(listed_watchlist_urls(after_doc, selected_only=True))
    before_all = listed_watchlist_urls(before_doc, selected_only=False)
    after_all_set = set(listed_watchlist_urls(after_doc, selected_only=False))

    seen: set[str] = set()
    dropped: list[str] = []
    for site_url in before_active:
        if site_url not in after_active_set and site_url not in seen:
            seen.add(site_url)
            dropped.append(site_url)
    for site_url in before_all:
        if site_url not in after_all_set and site_url not in seen:
            seen.add(site_url)
            dropped.append(site_url)
    return dropped


def filter_results_for_doc(
    doc: Any,
    results: list[dict[str, Any]],
    stored_by_url: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], list[str]]:
    """Drop crawled results and keep URLs for sites no longer on the current watchlist."""
    current_selected = extract_selected_competitors(doc if isinstance(doc, dict) else {})
    keep_urls = _normalize_forget_urls(item["url"] for item in current_selected)
    keep_set = set(keep_urls)
    filtered_results = [
        item for item in results if normalize_site_url(str(item.get("url") or "")) in keep_set
    ]
    filtered_stored = {k: v for k, v in stored_by_url.items() if normalize_site_url(k) in keep_set}
    return filtered_results, filtered_stored, keep_urls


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


async def forget_sites(user_id: str, site_urls: Iterable[str]) -> dict[str, Any]:
    """Delete one account's stored watchlist checks for the given removed site URLs."""
    if not str(user_id or "").strip():
        return {"deleted": 0}
    cleaned = _normalize_forget_urls(site_urls)
    if not cleaned:
        return {"deleted": 0}
    if len(cleaned) <= MAX_FORGET_URLS_PER_CALL:
        return await get_supabase_client().rpc(
            "muse_watchlist_forget",
            {"p_user_id": user_id, "p_site_urls": cleaned},
        )
    deleted = 0
    for offset in range(0, len(cleaned), MAX_FORGET_URLS_PER_CALL):
        batch = cleaned[offset : offset + MAX_FORGET_URLS_PER_CALL]
        res = await get_supabase_client().rpc(
            "muse_watchlist_forget",
            {"p_user_id": user_id, "p_site_urls": batch},
        )
        deleted += int(res.get("deleted") or 0)
    return {"deleted": deleted}


async def forget_dropped_sites(user_id: str, before_doc: Any, after_doc: Any) -> bool:
    """Best-effort delete for sites that left the watchlist between two workspace docs.

    Logs one warning without URLs or the account id if the RPC fails or is missing so
    workspace saves still succeed and the next check's prune stays as fallback.
    """
    dropped = dropped_watchlist_urls(before_doc, after_doc)
    if not dropped:
        return False
    try:
        await forget_sites(user_id, dropped)
    except Exception as err:
        logger.warning("Watchlist forget_sites skipped (%s)", type(err).__name__)
        return False
    return True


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
        site_url = normalize_site_url(str(item.get("url") or ""))
        if not site_url:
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
