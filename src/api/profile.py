"""Seller Memory Profile API routes (Phase A, Dec 1).

Endpoints:
- GET  /api/v1/profile                    : cards, recommendations, summary, completeness, goals
- POST /api/v1/profile/scan               : Extraction v2 scan + rescan diff preserving edits
- POST /api/v1/profile/entries/{entry_id} : accept, edit, or dismiss one entry (CAS + owner-checked)
- POST /api/v1/profile/answers            : save gap-fill answers as accepted user_input entries
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from src.api.intel import reserve_scan_crawls, scan_url
from src.api.seller_memory import (
    _business_type,
    _dump_preserving_workspace_extras,
    _load_account_state,
)
from src.config import get_settings
from src.models.seller import SellerMemoryEntry, SellerPreferences
from src.models.voice import VoiceProfile
from src.services.accounts import (
    resolve_account,
    save_workspace,
    trusted_mutation,
    verify_workspace_owner,
)
from src.services.brand_tone import BRAND_TONES
from src.services.seller_memory import (
    _slugify,
    _today_iso,
    merge_rescan_proposals,
)
from src.services.seller_profile import (
    VALID_GOALS,
    build_profile_payload,
    generate_profile_summary,
    make_user_answer_entry,
    normalize_creator_kind,
    scan_site_for_profile,
)
from src.services.voice_profile import build_voice_from_entries

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/profile", tags=["profile"])

_TONE_LABEL_TO_ID = {t.label.lower(): t.value for t in BRAND_TONES.values()}
_TONE_IDS = set(BRAND_TONES.keys())


class ProfileScanRequest(BaseModel):
    website_url: str = Field(default="", max_length=500)
    extra_urls: list[str] = Field(default_factory=list, max_length=5)
    business_name: str = Field(default="", max_length=160)
    creator_kind: str | None = Field(default=None, max_length=40)
    business_type: Literal["products", "services", "both"] | None = None
    expected_owner: str | None = None
    expected_version: int | None = None
    persist: bool = True


class ProfileEntryActionRequest(BaseModel):
    action: Literal["accept", "edit", "dismiss"]
    value: str | None = Field(default=None, max_length=800)
    title: str | None = Field(default=None, max_length=200)
    price: str | None = Field(default=None, max_length=60)
    url: str | None = Field(default=None, max_length=500)
    expected_version: int | None = None
    expected_owner: str | None = None


class ProfileConfirmRequest(BaseModel):
    entry_ids: list[str] = Field(default_factory=list, max_length=200)
    expected_version: int | None = None
    expected_owner: str | None = None


class ProfileAnswerItem(BaseModel):
    key: str = Field(min_length=1, max_length=80)
    label: str | None = Field(default=None, max_length=120)
    value: str = Field(default="", max_length=800)
    values: list[str] = Field(default_factory=list, max_length=12)
    url: str | None = Field(default=None, max_length=500)


class ProfileAnswersRequest(BaseModel):
    answers: list[ProfileAnswerItem] = Field(default_factory=list, max_length=20)
    goal: str | None = Field(default=None, max_length=40)
    expected_version: int | None = None
    expected_owner: str | None = None


def _profile_meta_from_doc(doc: dict[str, Any]) -> dict[str, Any]:
    raw_prefs = doc.get("preferences")
    if isinstance(raw_prefs, dict) and isinstance(raw_prefs.get("profile_meta"), dict):
        return dict(raw_prefs["profile_meta"])
    return {}


# Setup's channel chips are labels ("My own website", "Amazon Author"); the ranker and editors
# use ids ("website", "amazon_author"). Before Dec 8 the label was saved lowercased, so moves
# read "Post on My Own Website".
_CHANNEL_LABEL_TO_ID = {
    "my own website": "website",
    "my website": "website",
    "own website": "website",
    "amazon author": "amazon_author",
    "amazon": "amazon_author",
}


def _channel_ids(value: str) -> list[str]:
    ids: list[str] = []
    for part in re.split(r",|/|&|\band\b", value, flags=re.IGNORECASE):
        label = " ".join(part.strip().lower().split())
        if not label:
            continue
        channel = _CHANNEL_LABEL_TO_ID.get(label, label.replace(" ", "_"))
        if channel not in ids:
            ids.append(channel)
    return ids


def _sync_accepted_entry_to_prefs(
    entry: SellerMemoryEntry, pref: SellerPreferences, voice: VoiceProfile
) -> None:
    if entry.status != "accepted":
        return
    if entry.key == "voice.tone":
        raw = entry.value.strip().lower()
        tone_id = _TONE_LABEL_TO_ID.get(raw) or (raw if raw in _TONE_IDS else None)
        if tone_id and voice.field_sources.get("tone") != "seller":
            pref.taste.tone = tone_id
            voice.tone = tone_id
            voice.field_sources["tone"] = "seller" if entry.seller_edited else "read"
    elif entry.key in {"audience.who", "audience"}:
        pref.audience = entry.value[:180]
    elif entry.key == "channels.active":
        channels = _channel_ids(entry.value)
        if channels:
            pref.access.channels = channels[:8]


def _build_from_workspace(
    *,
    ws: dict[str, Any],
    pref: SellerPreferences,
    comps: list[Any],
    owner_id: str,
) -> dict[str, Any]:
    doc = ws.get("document") if isinstance(ws.get("document"), dict) else {}
    onb = doc.get("onboarding") if isinstance(doc.get("onboarding"), dict) else {}
    biz_name = str(onb.get("business_name") or "")
    biz_type = _business_type(onb)
    creator_kind = normalize_creator_kind(onb.get("creator_kind"))
    website_url = str(onb.get("website_url") or "")
    goal = str(onb.get("goal") or pref.goal or "").strip() or None
    meta = _profile_meta_from_doc(doc)
    return build_profile_payload(
        entries=pref.memory_entries,
        business_name=biz_name,
        business_type=biz_type,
        creator_kind=creator_kind,
        website_url=website_url,
        goal=goal,
        competitors=comps,
        profile_meta=meta,
        owner_id=owner_id,
        version=int(ws.get("version") or 0),
    )


@router.get("")
async def get_profile(
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Return owner-bound seller profile cards, recommendations, completeness, and goals."""
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner)

    ws, pref, _voice, comps, _signals = await _load_account_state(account)
    return _build_from_workspace(ws=ws, pref=pref, comps=comps, owner_id=account.user_id)


@router.post("/scan")
async def scan_profile(
    body: ProfileScanRequest,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Run deterministic Extraction v2 on seller URL(s) through scan_guard, robots, and diffing."""
    response.headers["Cache-Control"] = "no-store"

    account = await resolve_account(request, response, require_verified=False)
    ws: dict[str, Any] | None = None
    existing_pref = SellerPreferences()
    existing_voice = VoiceProfile()
    existing_comps: list[Any] = []
    existing_meta: dict[str, Any] = {}
    if account is not None:
        verify_workspace_owner(account, x_muse_owner, body.expected_owner)
        try:
            ws, existing_pref, existing_voice, existing_comps, _sig = await _load_account_state(
                account
            )
            doc = ws.get("document") if isinstance(ws.get("document"), dict) else {}
            existing_meta = _profile_meta_from_doc(doc)
        except Exception:
            ws = None

    raw_urls = [u.strip() for u in [body.website_url, *body.extra_urls] if u and u.strip()]
    targets = [scan_url(u) for u in raw_urls]
    allowed_urls = [norm for norm, _host, blocked in targets if not blocked]
    from src.api.intel import BLOCKED_SCAN_HOSTS
    from src.services.scan_guard import admit_scan_batch
    from src.services.seller_profile import build_blocked_link_result

    def _merge_access_channels(current: list[str], additions: list[str]) -> list[str]:
        out = [c for c in current if c]
        for ch in additions:
            clean = str(ch or "").strip().lower()
            if clean and clean not in out:
                out.append(clean)
        return out[:8]

    if allowed_urls:
        reserve_scan_crawls(request, response, allowed_urls, 25, account=account, use_cache=False)
        # Extraction does its own HTTP reads rather than scan_guard.crawl.
        await admit_scan_batch()

    primary_target = targets[0] if targets else None
    if primary_target is not None and primary_target[2]:
        # Domain blocks automated crawlers (e.g. Etsy/Instagram/LinkedIn direct crawl guard).
        norm_url, host, _ = primary_target
        blocked_result = build_blocked_link_result(
            norm_url,
            host=host,
            reason_kind="host_blocked",
            business_name=body.business_name,
            creator_kind=body.creator_kind,
            business_type=body.business_type,
        )
        merged_entries, diff_data = merge_rescan_proposals(
            existing_pref.memory_entries, blocked_result.proposed_entries
        )
        next_meta = {**existing_meta, "signals": blocked_result.signals}
        new_version = int(ws.get("version") or 0) if ws else 0
        if account is not None and ws is not None and body.persist:
            ws_version = int(ws.get("version") or 0)
            if body.expected_version is not None and body.expected_version != ws_version:
                return JSONResponse(
                    status_code=409,
                    content={
                        "detail": (
                            "Your profile changed in another tab. Reload before scanning again."
                        ),
                        "server_version": ws_version,
                    },
                )
            next_pref = existing_pref.model_copy(deep=True)
            next_pref.memory_entries = merged_entries
            saved_ch = blocked_result.signals.get("saved_channel_from_link")
            if isinstance(saved_ch, str) and saved_ch:
                next_pref.access.channels = _merge_access_channels(
                    next_pref.access.channels, [saved_ch]
                )
            merged_pref, merged_voice = _dump_preserving_workspace_extras(
                ws, next_pref, existing_voice
            )
            merged_pref["profile_meta"] = next_meta
            doc = dict(ws.get("document") or {})
            doc["preferences"] = merged_pref
            doc["voice_profile"] = merged_voice
            saved = await save_workspace(
                account,
                doc,
                expected_version=ws.get("version"),
                expected_owner=account.user_id,
            )
            new_version = int(saved.get("version") or ws_version + 1)

        profile_payload = build_profile_payload(
            entries=merged_entries,
            business_name=blocked_result.business_name,
            business_type=blocked_result.business_type,
            creator_kind=blocked_result.creator_kind,
            website_url=norm_url,
            competitors=existing_comps,
            profile_meta=next_meta,
            owner_id=account.user_id if account else None,
            version=new_version,
        )
        return {
            **profile_payload,
            "blocked": True,
            "blocked_reason": blocked_result.blocked_reason,
            "status_lines": blocked_result.status_lines,
            "pages_read": 0,
            "diff": [d.model_dump(mode="json") for d in diff_data["diff"]],
            "preserved_edits_count": diff_data["preserved_edits_count"],
            "runs_used": 0,
        }

    async def _admit_followed_site(followed_url: str) -> bool:
        norm_extra, _extra_host, extra_blocked = scan_url(followed_url)
        if extra_blocked:
            return False
        try:
            reserve_scan_crawls(
                request, response, [norm_extra], 25, account=account, use_cache=False
            )
            await admit_scan_batch()
        except HTTPException:
            return False
        return True

    scan_result = await scan_site_for_profile(
        primary_target[0] if primary_target else "",
        business_name=body.business_name,
        creator_kind=body.creator_kind,
        business_type=body.business_type,
        extra_urls=[norm for norm, _h, blk in targets[1:] if not blk],
        admit_extra_site=_admit_followed_site,
        blocked_hosts=BLOCKED_SCAN_HOSTS,
    )

    merged_entries, diff_data = merge_rescan_proposals(
        existing_pref.memory_entries, scan_result.proposed_entries
    )

    # Feature-flagged summary (PROFILE_SUMMARY_LIVE=false by default: never calls Muse when off).
    summary_payload = existing_meta.get("summary")
    summary_generated_at = existing_meta.get("summary_generated_at")
    # The paid summary is for a signed-in seller with a verified email only (plan v2): a guest or an
    # unverified account has no saved "already generated" marker, so it would call on every scan.
    may_summarize = account is not None and bool(getattr(account, "email_verified", False))
    summary_memory_updates: list[dict[str, Any]] = []
    if (
        get_settings().profile_summary_live
        and may_summarize
        and not summary_generated_at
        and not scan_result.blocked
    ):
        from src.services import growth_memory

        summary_kwargs: dict[str, Any] = {
            "allowed_source_urls": scan_result.source_urls,
            "already_generated": bool(summary_generated_at),
        }
        if growth_memory.accepts_kwarg(generate_profile_summary, "memory_context"):
            summary_kwargs["memory_context"] = growth_memory.memory_context(
                ws.get("document") or {} if ws else {}
            )
            summary_kwargs["memory_updates_out"] = summary_memory_updates
        new_summary, summary_entries = await generate_profile_summary(
            merged_entries, **summary_kwargs
        )
        if new_summary is not None:
            summary_payload = new_summary
            summary_generated_at = datetime.now(UTC).isoformat()
            merged_entries, _ = merge_rescan_proposals(merged_entries, summary_entries)

    next_meta: dict[str, Any] = {
        **existing_meta,
        "signals": scan_result.signals,
        "summary": summary_payload if get_settings().profile_summary_live else None,
    }
    if summary_generated_at:
        next_meta["summary_generated_at"] = summary_generated_at

    new_version = int(ws.get("version") or 0) if ws else 0
    if account is not None and ws is not None and body.persist:
        ws_version = int(ws.get("version") or 0)
        if body.expected_version is not None and body.expected_version != ws_version:
            return JSONResponse(
                status_code=409,
                content={
                    "detail": "Your profile changed in another tab. Reload before scanning again.",
                    "server_version": ws_version,
                },
            )
        next_pref = existing_pref.model_copy(deep=True)
        next_pref.memory_entries = merged_entries
        new_channels: list[str] = []
        if scan_result.signals.get("is_newsletter_home"):
            new_channels.append("email")
        saved_from_link = scan_result.signals.get("saved_channel_from_link")
        if isinstance(saved_from_link, str) and saved_from_link:
            new_channels.append(saved_from_link)
        if new_channels:
            next_pref.access.channels = _merge_access_channels(
                next_pref.access.channels, new_channels
            )
        next_voice = build_voice_from_entries(merged_entries, existing=existing_voice)
        merged_pref, merged_voice = _dump_preserving_workspace_extras(ws, next_pref, next_voice)
        merged_pref["profile_meta"] = next_meta
        doc = dict(ws.get("document") or {})
        doc["preferences"] = merged_pref
        doc["voice_profile"] = merged_voice
        onb = dict(doc.get("onboarding") or {}) if isinstance(doc.get("onboarding"), dict) else {}
        if scan_result.business_name and not onb.get("business_name"):
            onb["business_name"] = scan_result.business_name
        if scan_result.primary_url and not onb.get("website_url"):
            onb["website_url"] = scan_result.primary_url
        if scan_result.creator_kind and not onb.get("creator_kind"):
            onb["creator_kind"] = scan_result.creator_kind
        if scan_result.business_type and not onb.get("business_type"):
            onb["business_type"] = scan_result.business_type
        doc["onboarding"] = onb
        if summary_memory_updates:
            from src.services import growth_memory

            doc, _, _ = growth_memory.merge(doc, summary_memory_updates[-1])
        saved = await save_workspace(
            account,
            doc,
            expected_version=ws.get("version"),
            expected_owner=account.user_id,
        )
        new_version = int(saved.get("version") or ws_version + 1)

    profile_payload = build_profile_payload(
        entries=merged_entries,
        business_name=scan_result.business_name,
        business_type=scan_result.business_type,
        creator_kind=scan_result.creator_kind,
        website_url=scan_result.primary_url,
        competitors=existing_comps,
        profile_meta=next_meta,
        owner_id=account.user_id if account else None,
        version=new_version,
    )
    return {
        **profile_payload,
        "blocked": scan_result.blocked,
        "blocked_reason": scan_result.blocked_reason,
        "kind_reason": scan_result.kind_reason,
        "status_lines": scan_result.status_lines,
        "pages_read": scan_result.pages_read,
        "diff": [d.model_dump(mode="json") for d in diff_data["diff"]],
        "preserved_edits_count": diff_data["preserved_edits_count"],
        "runs_used": 0,
    }


@router.post("/entries/{entry_id}")
async def update_profile_entry(
    entry_id: str,
    body: ProfileEntryActionRequest,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Accept, edit, or dismiss one profile memory entry with version and owner checks."""
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner, body.expected_owner, require_binding=True)

    ws, cur_pref, cur_voice, cur_comps, _signals = await _load_account_state(account)
    ws_version = int(ws.get("version") or 0)
    if body.expected_version is None or body.expected_version != ws_version:
        return JSONResponse(
            status_code=409,
            content={
                "detail": (
                    "We could not update this profile item because your profile changed. "
                    "Reload before trying again."
                ),
                "server_version": ws_version,
            },
        )

    next_pref = cur_pref.model_copy(deep=True)
    next_voice = cur_voice.model_copy(deep=True)
    updated_entry: SellerMemoryEntry | None = None
    today = _today_iso()

    for idx, entry in enumerate(next_pref.memory_entries):
        if entry.id != entry_id:
            continue
        if body.action == "accept":
            updated_entry = entry.model_copy(update={"status": "accepted", "updated_at": today})
        elif body.action == "edit":
            patch: dict[str, Any] = {
                "status": "accepted",
                "seller_edited": True,
                "confidence": "confirmed",
                "updated_at": today,
            }
            if body.value is not None:
                patch["value"] = body.value.strip()[:800]
            if body.title is not None:
                patch["title"] = body.title.strip()[:200] or None
            if body.price is not None:
                patch["price"] = body.price.strip()[:60] or None
            if body.url is not None:
                patch["url"] = body.url.strip()[:500] or None
            updated_entry = entry.model_copy(update=patch)
        elif body.action == "dismiss":
            updated_entry = entry.model_copy(update={"status": "dismissed", "updated_at": today})
        assert updated_entry is not None
        next_pref.memory_entries[idx] = updated_entry
        _sync_accepted_entry_to_prefs(updated_entry, next_pref, next_voice)
        break

    if updated_entry is None:
        raise HTTPException(404, "This item was removed. Reload to see your profile.")

    merged_pref, merged_voice = _dump_preserving_workspace_extras(ws, next_pref, next_voice)
    doc = dict(ws.get("document") or {})
    doc["preferences"] = merged_pref
    doc["voice_profile"] = merged_voice
    saved = await save_workspace(
        account,
        doc,
        expected_version=ws.get("version"),
        expected_owner=account.user_id,
    )
    saved_ws = {**ws, "document": doc, "version": int(saved.get("version") or ws_version + 1)}
    profile_payload = _build_from_workspace(
        ws=saved_ws, pref=next_pref, comps=cur_comps, owner_id=account.user_id
    )
    return {
        "success": True,
        "entry": updated_entry.model_dump(mode="json"),
        **profile_payload,
    }


def _confirmable(entry: SellerMemoryEntry) -> bool:
    """Read from the seller's own pages and not yet decided; guesses stay for the seller."""
    return (
        entry.status == "proposed"
        and entry.confidence == "observed"
        and entry.kind != "interpretation"
    )


@router.post("/confirm")
async def confirm_profile_entries(
    body: ProfileConfirmRequest,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Confirm, in one save, the listed entries read from the seller's own pages.

    Setup's "Continue" sends the ids it showed. Guesses (inferred or interpretation entries),
    removed entries and anything the seller already decided are left as they are.
    """
    response.headers["Cache-Control"] = "no-store"
    trusted_mutation(request)
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner, body.expected_owner, require_binding=True)

    ws, cur_pref, cur_voice, cur_comps, _signals = await _load_account_state(account)
    ws_version = int(ws.get("version") or 0)
    if body.expected_version is None or body.expected_version != ws_version:
        return JSONResponse(
            status_code=409,
            content={
                "detail": (
                    "We could not confirm your profile because it changed. "
                    "Reload before trying again."
                ),
                "server_version": ws_version,
            },
        )

    wanted = set(body.entry_ids)
    next_pref = cur_pref.model_copy(deep=True)
    next_voice = cur_voice.model_copy(deep=True)
    today = _today_iso()
    confirmed = 0
    for idx, entry in enumerate(next_pref.memory_entries):
        if entry.id not in wanted or not _confirmable(entry):
            continue
        updated = entry.model_copy(update={"status": "accepted", "updated_at": today})
        next_pref.memory_entries[idx] = updated
        _sync_accepted_entry_to_prefs(updated, next_pref, next_voice)
        confirmed += 1

    if not confirmed:
        # Nothing to change: no save, so the workspace version stays where the page has it.
        unchanged = _build_from_workspace(
            ws=ws, pref=cur_pref, comps=cur_comps, owner_id=account.user_id
        )
        return {"success": True, "confirmed_count": 0, **unchanged}

    merged_pref, merged_voice = _dump_preserving_workspace_extras(ws, next_pref, next_voice)
    doc = dict(ws.get("document") or {})
    doc["preferences"] = merged_pref
    doc["voice_profile"] = merged_voice
    saved = await save_workspace(
        account,
        doc,
        expected_version=ws.get("version"),
        expected_owner=account.user_id,
    )
    saved_ws = {**ws, "document": doc, "version": int(saved.get("version") or ws_version + 1)}
    profile_payload = _build_from_workspace(
        ws=saved_ws, pref=next_pref, comps=cur_comps, owner_id=account.user_id
    )
    return {"success": True, "confirmed_count": confirmed, **profile_payload}


@router.post("/answers")
async def save_profile_answers(
    body: ProfileAnswersRequest,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Store sparse-profile gap answers as accepted user_input entries (preserved on rescan)."""
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner, body.expected_owner, require_binding=True)

    ws, cur_pref, cur_voice, cur_comps, _signals = await _load_account_state(account)
    ws_version = int(ws.get("version") or 0)
    if body.expected_version is not None and body.expected_version != ws_version:
        return JSONResponse(
            status_code=409,
            content={
                "detail": "Your profile changed in another tab. Reload before saving answers.",
                "server_version": ws_version,
            },
        )

    next_pref = cur_pref.model_copy(deep=True)
    next_voice = cur_voice.model_copy(deep=True)
    by_id: dict[str, int] = {e.id: i for i, e in enumerate(next_pref.memory_entries)}
    saved_entries: list[SellerMemoryEntry] = []

    for item in body.answers:
        combined = ", ".join(v.strip() for v in item.values if v and v.strip())
        if item.value.strip():
            combined = f"{combined}, {item.value.strip()}" if combined else item.value.strip()
        if not combined:
            continue
        entry = make_user_answer_entry(
            key=item.key,
            value=combined,
            label=item.label,
            url=item.url,
        )
        # If answering channels.active with specific platforms, also allow explicit channel entries.
        if item.key == "source.extra_link":
            entry = entry.model_copy(
                update={
                    "id": f"user-source-{_slugify(combined, 24)}",
                    "key": "channels.extra",
                    "label": "Additional link",
                    "url": combined[:500] if combined.startswith(("http://", "https://")) else None,
                }
            )
        if entry.id in by_id:
            next_pref.memory_entries[by_id[entry.id]] = entry
        else:
            by_id[entry.id] = len(next_pref.memory_entries)
            next_pref.memory_entries.append(entry)
        _sync_accepted_entry_to_prefs(entry, next_pref, next_voice)
        saved_entries.append(entry)

    merged_pref, merged_voice = _dump_preserving_workspace_extras(ws, next_pref, next_voice)
    doc = dict(ws.get("document") or {})
    doc["preferences"] = merged_pref
    doc["voice_profile"] = merged_voice

    if body.goal is not None:
        clean_goal = body.goal.strip().lower()
        if clean_goal and clean_goal not in VALID_GOALS:
            allowed_goals = ", ".join(sorted(VALID_GOALS))
            raise HTTPException(
                422,
                f"Unsupported goal '{clean_goal}'. Expected one of: {allowed_goals}.",
            )
        onb = dict(doc.get("onboarding") or {}) if isinstance(doc.get("onboarding"), dict) else {}
        if clean_goal:
            onb["goal"] = clean_goal
            doc["onboarding"] = onb

    saved = await save_workspace(
        account,
        doc,
        expected_version=ws.get("version"),
        expected_owner=account.user_id,
    )
    saved_ws = {**ws, "document": doc, "version": int(saved.get("version") or ws_version + 1)}
    profile_payload = _build_from_workspace(
        ws=saved_ws, pref=next_pref, comps=cur_comps, owner_id=account.user_id
    )
    return {
        "success": True,
        "saved_entries": [e.model_dump(mode="json") for e in saved_entries],
        **profile_payload,
    }
