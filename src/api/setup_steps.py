"""Setup Research Run API endpoints (Steps 2-4, Dec 3).

Exposes:
- POST /api/v1/setup/market                 : Call 1 (Steps 2 & 3) for verified accounts only.
- POST /api/v1/setup/posts                  : Call 2 (Step 4: 3 first posts) for verified accounts.
- POST /api/v1/setup/posts/{post_id}/posted : Mark one setup post draft as posted.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import Annotated, Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from src.api.intel import reserve_scan_crawls
from src.api.seller_memory import _dump_preserving_workspace_extras, _load_account_state
from src.clients.meta import track_billed_micros
from src.config import get_settings
from src.models.research_posts import (
    MarkPostedRequest,
    MarkPostedResponse,
    SetupPostsRequest,
    SetupPostsResponse,
)
from src.models.research_run import SetupMarketRequest, SetupMarketResponse
from src.models.seller import SellerMemoryEntry
from src.services import growth_memory, post_suggestions, scan_guard, usage_meter
from src.services.accounts import (
    request_ip_hash,
    resolve_account,
    save_workspace,
    verify_workspace_owner,
)
from src.services.research_posts import (
    WHAT_HAPPENS_NEXT_LOG,
    WHAT_HAPPENS_NEXT_POST,
    run_first_posts,
)
from src.services.research_run import (
    ResearchRunError,
    read_setup_budget,
    reserve_setup_call,
    run_market_research,
    settle_setup_call,
)
from src.services.voice_profile import build_voice_from_entries

logger = logging.getLogger(__name__)

SETUP_EXECUTION_SECONDS = 90

router = APIRouter(prefix="/setup", tags=["setup"])


def _past_posts(document: dict[str, Any], research_meta: dict[str, Any]) -> list[dict[str, Any]]:
    """Keep referenced drafts from the outgoing run ahead of earlier retained runs."""

    def records(value: Any) -> list[dict[str, Any]]:
        return [p for p in value if isinstance(p, dict)] if isinstance(value, list) else []

    referenced = {
        post_id
        for campaign in records(document.get("campaigns"))
        for post_id in (
            campaign["draft_ids"] if isinstance(campaign.get("draft_ids"), list) else []
        )
        if isinstance(post_id, str)
    }
    referenced.update(
        result["post_id"]
        for result in records(document.get("outcomes"))
        if isinstance(result.get("post_id"), str)
    )
    outgoing = [
        {**post, "written_at": post.get("written_at") or research_meta.get("posts_completed_at")}
        for post in records(research_meta.get("first_posts"))
        if post.get("posted")
        or post.get("posted_at")
        or (isinstance(post.get("id"), str) and post["id"] in referenced)
    ]
    retained: dict[str, dict[str, Any]] = {}
    for post in outgoing + records(research_meta.get("past_posts")):
        post_id = post.get("id")
        if isinstance(post_id, str) and post_id and post_id not in retained:
            retained[post_id] = post
    return list(retained.values())[:36]


def _merge_setup_run_cards(
    existing_entries: list[SellerMemoryEntry],
    new_cards: list[SellerMemoryEntry],
) -> list[SellerMemoryEntry]:
    """Merge `setup_run` cards while preserving all Step 1 `shop_scan` entries and seller edits."""
    incoming_ids = {c.id for c in new_cards}
    merged: list[SellerMemoryEntry] = []
    protected_ids: set[str] = set()

    for entry in existing_entries:
        is_protected = (
            entry.status in {"dismissed", "accepted"}
            or entry.seller_edited
            or entry.source == "user_input"
        )
        if is_protected:
            merged.append(entry)
            protected_ids.add(entry.id)
        elif entry.source == "setup_run" and entry.id in incoming_ids:
            # Replace unconfirmed previous setup_run proposal with the fresh one.
            continue
        else:
            # Preserve all Step 1 `shop_scan` entries (offers, photos, voice, testimonials).
            merged.append(entry)

    seen_ids = {e.id for e in merged}
    for cand in new_cards:
        if cand.id in protected_ids or cand.id in seen_ids:
            continue
        seen_ids.add(cand.id)
        merged.append(cand)
    return merged


def _profile_meta_from_doc(doc: dict[str, Any]) -> dict[str, Any]:
    raw_prefs = doc.get("preferences")
    if isinstance(raw_prefs, dict) and isinstance(raw_prefs.get("profile_meta"), dict):
        return dict(raw_prefs["profile_meta"])
    return {}


def _require_research_live() -> None:
    """Both Muse calls stay unreachable until Nav turns RESEARCH_RUN_LIVE on."""
    if not get_settings().research_run_live:
        raise HTTPException(404, "Setup research isn't switched on yet.")


async def _open_operation(account: Any, request: Request) -> str | None:
    """Open a run-ledger operation for every live call, setup's free ones included.

    The Meta client refuses any live call without one when accounts are required, and the
    operation is what applies the per-account and overall hourly caps and the shared cost pool.
    """
    if not get_settings().accounts_required:
        return None
    return await usage_meter.authorize_operation(
        account.user_id, request_ip_hash(request), str(uuid4()), account.session_id
    )


def _finish_status(*, succeeded: bool, rerun: bool) -> str:
    # Setup's two first calls are free (spec: "A re-run of steps 2 to 4 uses the seller's
    # runs"), so they finish as refunded: no run is charged, while the provider reservation
    # stays against the shared pool and the attempt still counts toward the hourly caps.
    if not succeeded:
        return "failed"
    return "completed" if rerun else "refunded"


@router.post("/market", response_model=SetupMarketResponse)
async def setup_market_step(
    body: SetupMarketRequest,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> SetupMarketResponse | JSONResponse:
    """Run onboarding Call 1 (Steps 2 & 3): offer, buyer searches, verified similar sites,
    audiences, and cited presets. Verified accounts only."""
    response.headers["Cache-Control"] = "no-store"
    _require_research_live()
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner, body.expected_owner)

    ws, cur_pref, cur_voice, _cur_comps, _signals = await _load_account_state(account)
    ws_version = int(ws.get("version") or 0)
    if body.expected_version is not None and body.expected_version != ws_version:
        return JSONResponse(
            status_code=409,
            content={
                "detail": (
                    "Your profile changed in another tab. Reload before running research again."
                ),
                "server_version": ws_version,
            },
        )

    doc = dict(ws.get("document") or {})
    onb = dict(doc.get("onboarding") or {}) if isinstance(doc.get("onboarding"), dict) else {}
    existing_meta = _profile_meta_from_doc(doc)
    research_meta = (
        dict(existing_meta.get("research"))
        if isinstance(existing_meta.get("research"), dict)
        else {}
    )

    website_url = (body.website_url or str(onb.get("website_url") or "")).strip()
    if not website_url and isinstance(onb.get("shop_urls"), list) and onb["shop_urls"]:
        website_url = str(onb["shop_urls"][0] or "").strip()
    business_name = (body.business_name or str(onb.get("business_name") or "")).strip()

    # Combine saved workspace entries with any supplied entries, keeping dismissed items excluded.
    entries = list(cur_pref.memory_entries)
    if body.entries:
        dismissed_ids = {e.id for e in entries if e.status == "dismissed"}
        seen_ids = {e.id for e in entries}
        for incoming in body.entries:
            if incoming.id in dismissed_ids or incoming.status == "dismissed":
                continue
            if incoming.id not in seen_ids:
                entries.append(incoming)
                seen_ids.add(incoming.id)

    async def admit_similar(urls: list[str]) -> None:
        reserve_scan_crawls(request, response, urls, 1, account=account, use_cache=False)
        await scan_guard.admit_scan_batch()

    # Re-runs spend a seller run; initial onboarding uses the 2-call / $0.25 free setup cap,
    # checked before an operation opens so a refused call never counts toward the hourly caps.
    try:
        reservation = await reserve_setup_call(
            account.user_id, "market", research_meta, rerun=body.rerun
        )
    except ResearchRunError as err:
        return JSONResponse(
            status_code=err.status_code, content={"detail": err.detail, "runs_used": 0}
        )
    operation_id = None
    ledger = reservation
    if body.rerun:
        try:
            ledger = await read_setup_budget(account.user_id, research_meta)
        except ResearchRunError as err:
            raise HTTPException(err.status_code, err.detail) from err
    if ledger is not None:
        research_meta = {
            **research_meta,
            "onboarding_calls_used": ledger["calls_used"],
            "onboarding_cost_usd": ledger["cost_micros"] / 1_000_000,
        }
    runs_used = 0
    succeeded = False
    billed_micros = track_billed_micros()
    mem_ctx = growth_memory.memory_context(doc)
    market_kwargs: dict[str, Any] = {
        "website_url": website_url,
        "business_name": business_name,
        "research_meta": research_meta,
        "rerun": body.rerun,
        "user_id": account.user_id,
        "admit_scan_batch": admit_similar,
    }
    if growth_memory.accepts_kwarg(run_market_research, "memory_context"):
        market_kwargs["memory_context"] = mem_ctx
    try:
        async with asyncio.timeout(SETUP_EXECUTION_SECONDS):
            operation_id = await _open_operation(account, request)
            result = await run_market_research(entries, **market_kwargs)
        succeeded = True
        if operation_id is not None and body.rerun:
            runs_used = 1
    except ResearchRunError as err:
        return JSONResponse(
            status_code=err.status_code,
            content={"detail": err.detail, "runs_used": 0},
        )
    except TimeoutError:
        return JSONResponse(
            status_code=503,
            content={
                "detail": "This setup step took too long. Please try again.",
                "runs_used": 0,
            },
        )
    finally:
        try:
            if reservation is not None:
                failed_cost_usd = sum(billed_micros) / 1_000_000 if billed_micros else 0.0
                ledger = await settle_setup_call(
                    account.user_id,
                    reservation,
                    success=succeeded,
                    cost_usd=result.cost_usd if succeeded else failed_cost_usd,
                )
        except ResearchRunError as err:
            raise HTTPException(err.status_code, err.detail) from err
        finally:
            if operation_id is not None:
                await usage_meter.finish_operation(
                    _finish_status(succeeded=succeeded, rerun=body.rerun), operation_id=operation_id
                )

    merged_entries = _merge_setup_run_cards(entries, result.cards)
    next_pref = cur_pref.model_copy(deep=True)
    next_pref.memory_entries = merged_entries

    calls_used = int(research_meta.get("onboarding_calls_used") or 0)
    total_cost = float(research_meta.get("onboarding_cost_usd") or 0.0)
    if ledger is not None:
        calls_used = ledger["calls_used"]
        total_cost = ledger["cost_micros"] / 1_000_000

    next_research = {
        **research_meta,
        "offer": result.offer.model_dump(mode="json"),
        "buyer_searches": [p.model_dump(mode="json") for p in result.buyer_searches],
        "similar_businesses": [s.model_dump(mode="json") for s in result.similar_businesses],
        "presets": result.presets.model_dump(mode="json"),
        "audiences": [a.model_dump(mode="json") for a in result.audiences],
        "onboarding_calls_used": calls_used,
        "onboarding_cost_usd": total_cost,
        "market_completed_at": datetime.now(UTC).isoformat(),
        "model_id": result.model_id,
    }
    next_meta = {**existing_meta, "research": next_research}

    next_voice = build_voice_from_entries(merged_entries, existing=cur_voice)
    merged_pref, merged_voice = _dump_preserving_workspace_extras(ws, next_pref, next_voice)
    merged_pref["profile_meta"] = next_meta
    doc["preferences"] = merged_pref
    doc["voice_profile"] = merged_voice

    # Saved answers ALWAYS win: only fill business_type and goal where currently empty.
    if result.presets.business_type and not onb.get("business_type"):
        onb["business_type"] = result.presets.business_type.value
    if result.presets.goal and not onb.get("goal"):
        onb["goal"] = result.presets.goal.value
    doc["onboarding"] = onb

    raw_mem_updates = getattr(result, "memory_updates", None)
    if isinstance(raw_mem_updates, dict) and raw_mem_updates:
        doc, _, _ = growth_memory.merge(doc, raw_mem_updates)

    saved = await save_workspace(
        account,
        doc,
        expected_version=ws.get("version"),
        expected_owner=account.user_id,
    )
    new_version = int(saved.get("version") or ws_version + 1)

    return SetupMarketResponse(
        cards=[e.model_dump(mode="json") for e in result.cards],
        log=result.log,
        presets=result.presets,
        offer=result.offer,
        buyer_searches=result.buyer_searches,
        similar_businesses=result.similar_businesses,
        audiences=result.audiences,
        cost_usd=result.cost_usd,
        onboarding_calls_used=calls_used,
        runs_used=runs_used,
        version=new_version,
    )


async def _finish_setup_without_posts(
    account: Any,
    ws: dict[str, Any],
    doc: dict[str, Any],
    onb: dict[str, Any],
    cur_pref: Any,
    next_voice: Any,
) -> tuple[int, bool]:
    """Mark setup finished when initial Call 2 fails so Home never traps the seller in sample."""
    ws_version = int(ws.get("version") or 0)
    if onb.get("completed_at"):
        return ws_version, True
    try:
        next_onb = {
            **onb,
            "completed": True,
            "completed_at": datetime.now(UTC).isoformat(),
            "used_run": bool(onb.get("used_run", False)),
        }
        merged_pref, merged_voice = _dump_preserving_workspace_extras(ws, cur_pref, next_voice)
        next_doc = {
            **doc,
            "onboarding": next_onb,
            "preferences": merged_pref,
            "voice_profile": merged_voice,
        }
        saved = await save_workspace(
            account,
            next_doc,
            expected_version=ws.get("version"),
            expected_owner=account.user_id,
        )
        return int(saved.get("version") or ws_version + 1), True
    except Exception as err:
        # The page then finishes setup through /onboarding/build instead.
        logger.warning(
            "Could not save setup as finished after Call 2 failed (%s)", type(err).__name__
        )
        return ws_version, False


@router.post("/posts", response_model=SetupPostsResponse)
async def setup_posts_step(
    body: SetupPostsRequest,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> SetupPostsResponse | JSONResponse:
    """Run onboarding Call 2 (Step 4): three first post drafts from the curated playbook."""
    response.headers["Cache-Control"] = "no-store"
    _require_research_live()
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner, body.expected_owner)

    ws, cur_pref, cur_voice, _cur_comps, _signals = await _load_account_state(account)
    ws_version = int(ws.get("version") or 0)
    if body.expected_version is not None and body.expected_version != ws_version:
        return JSONResponse(
            status_code=409,
            content={
                "detail": (
                    "Your profile changed in another tab. Reload before drafting posts again."
                ),
                "server_version": ws_version,
            },
        )

    doc = dict(ws.get("document") or {})
    onb = dict(doc.get("onboarding") or {}) if isinstance(doc.get("onboarding"), dict) else {}
    existing_meta = _profile_meta_from_doc(doc)
    research_meta = (
        dict(existing_meta.get("research"))
        if isinstance(existing_meta.get("research"), dict)
        else {}
    )

    business_name = str(onb.get("business_name") or "").strip()
    creator_kind = str(onb.get("creator_kind") or "").strip() or None
    if not creator_kind and onb.get("business_type") == "services":
        creator_kind = "services"
    goal = (body.goal or str(onb.get("goal") or cur_pref.goal or "")).strip() or None

    try:
        reservation = await reserve_setup_call(
            account.user_id, "posts", research_meta, rerun=body.rerun
        )
    except ResearchRunError as err:
        return JSONResponse(
            status_code=err.status_code, content={"detail": err.detail, "runs_used": 0}
        )
    operation_id = None
    ledger = reservation
    if body.rerun:
        try:
            ledger = await read_setup_budget(account.user_id, research_meta)
        except ResearchRunError as err:
            raise HTTPException(err.status_code, err.detail) from err
    if ledger is not None:
        research_meta = {
            **research_meta,
            "onboarding_calls_used": ledger["calls_used"],
            "onboarding_cost_usd": ledger["cost_micros"] / 1_000_000,
        }
    next_voice = build_voice_from_entries(list(cur_pref.memory_entries), existing=cur_voice)
    runs_used = 0
    succeeded = False
    billed_micros = track_billed_micros()
    mem_ctx = growth_memory.memory_context(doc)
    posts_kwargs: dict[str, Any] = {
        "research_meta": research_meta,
        "business_name": business_name,
        "creator_kind": creator_kind,
        "goal": goal,
        "channel": body.channel,
        "audience_id": body.audience_id,
        "voice_profile": next_voice,
        "brand_tone": cur_pref.taste.tone,
        "rerun": body.rerun,
        "user_id": account.user_id,
    }
    if growth_memory.accepts_kwarg(run_first_posts, "memory_context"):
        posts_kwargs["memory_context"] = mem_ctx
    try:
        async with asyncio.timeout(SETUP_EXECUTION_SECONDS):
            operation_id = await _open_operation(account, request)
            result = await run_first_posts(list(cur_pref.memory_entries), **posts_kwargs)
        succeeded = True
        if operation_id is not None and body.rerun:
            runs_used = 1
    except ResearchRunError as err:
        content: dict[str, Any] = {"detail": err.detail, "runs_used": 0}
        if not body.rerun and err.status_code in {502, 503}:
            new_ver, done = await _finish_setup_without_posts(
                account, ws, doc, onb, cur_pref, next_voice
            )
            content["setup_completed"] = done
            content["can_retry"] = True
            content["version"] = new_ver
        return JSONResponse(status_code=err.status_code, content=content)
    except TimeoutError:
        content_to: dict[str, Any] = {
            "detail": "This setup step took too long. Please try again. No run was used.",
            "runs_used": 0,
        }
        if not body.rerun:
            new_ver, done = await _finish_setup_without_posts(
                account, ws, doc, onb, cur_pref, next_voice
            )
            content_to["setup_completed"] = done
            content_to["can_retry"] = True
            content_to["version"] = new_ver
        return JSONResponse(status_code=503, content=content_to)
    finally:
        try:
            if reservation is not None:
                failed_cost_usd = sum(billed_micros) / 1_000_000 if billed_micros else 0.0
                ledger = await settle_setup_call(
                    account.user_id,
                    reservation,
                    success=succeeded,
                    cost_usd=result.cost_usd if succeeded else failed_cost_usd,
                )
        except ResearchRunError as err:
            raise HTTPException(err.status_code, err.detail) from err
        finally:
            if operation_id is not None:
                await usage_meter.finish_operation(
                    _finish_status(succeeded=succeeded, rerun=body.rerun), operation_id=operation_id
                )

    merged_entries = _merge_setup_run_cards(cur_pref.memory_entries, result.cards)
    next_pref = cur_pref.model_copy(deep=True)
    next_pref.memory_entries = merged_entries
    # The first posts were written for this channel; with no channels saved yet, it becomes
    # the seller's channel, so Home's next move doesn't fall back to Instagram (Dec 8).
    first_channel = str(result.channel or "").strip().lower()
    if first_channel and not next_pref.access.channels:
        next_pref.access.channels = [first_channel]

    calls_used = int(research_meta.get("onboarding_calls_used") or 0)
    total_cost = float(research_meta.get("onboarding_cost_usd") or 0.0)
    if ledger is not None:
        calls_used = ledger["calls_used"]
        total_cost = ledger["cost_micros"] / 1_000_000

    completed_at = datetime.now(UTC).isoformat()
    for draft in result.drafts:
        draft.written_at = completed_at
    next_research = {
        **research_meta,
        "past_posts": _past_posts(doc, research_meta),
        "first_posts": [d.model_dump(mode="json") for d in result.drafts],
        "selected_audience_id": result.audience_id,
        "playbook_cell_id": result.playbook_cell_id,
        "onboarding_calls_used": calls_used,
        "onboarding_cost_usd": total_cost,
        "posts_completed_at": completed_at,
    }
    if result.research_offer is not None:
        # One offer everywhere: a Market campaign takes the offer the suggestions were for.
        next_research["offer"] = result.research_offer
    next_meta = {**existing_meta, "research": next_research}

    merged_pref, merged_voice = _dump_preserving_workspace_extras(ws, next_pref, next_voice)
    merged_pref["profile_meta"] = next_meta
    doc["preferences"] = merged_pref
    doc["voice_profile"] = merged_voice
    # This run's checked suggestions replace the last run's (Dec 27). Only this route writes
    # them; PUT /api/v1/account/workspace keeps them as stored.
    doc["post_suggestions"] = post_suggestions.records(
        result.suggestions,
        run_tag=result.run_tag,
        audience_id=result.audience_id,
        offer_ref=result.suggestion_offer_ref,
        channel=result.channel,
        cell_id=result.playbook_cell_id,
        written_at=completed_at,
        model_id=result.model_id,
    )
    # Seed initial growth memory at setup Call 2 (zero extra Muse call) and merge any valid
    # optional updates returned by Call 2. Bad updates are dropped and never fail Call 2.
    doc, _, _ = growth_memory.seed_from_setup(
        doc,
        drafts=[d.model_dump(mode="json") for d in result.drafts],
    )
    raw_mem_updates = getattr(result, "memory_updates", None)
    if isinstance(raw_mem_updates, dict) and raw_mem_updates:
        doc, _, _ = growth_memory.merge(doc, raw_mem_updates)

    saved = await save_workspace(
        account,
        doc,
        expected_version=ws.get("version"),
        expected_owner=account.user_id,
    )
    new_version = int(saved.get("version") or ws_version + 1)

    return SetupPostsResponse(
        drafts=result.drafts,
        cards=[e.model_dump(mode="json") for e in result.cards],
        log=result.log,
        playbook_cell_id=result.playbook_cell_id,
        audience_id=result.audience_id,
        audience_name=result.audience_name,
        channel=result.channel,
        what_happens_next=WHAT_HAPPENS_NEXT_POST,
        cost_usd=result.cost_usd,
        onboarding_calls_used=calls_used,
        runs_used=runs_used,
        version=new_version,
    )


@router.post("/posts/{post_id}/posted", response_model=MarkPostedResponse)
async def mark_setup_post_posted(
    post_id: str,
    body: MarkPostedRequest,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> MarkPostedResponse | JSONResponse:
    """Mark one Step 4 setup post draft as posted by the seller."""
    response.headers["Cache-Control"] = "no-store"
    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner, body.expected_owner)

    ws, cur_pref, cur_voice, _cur_comps, _signals = await _load_account_state(account)
    ws_version = int(ws.get("version") or 0)
    if body.expected_version is not None and body.expected_version != ws_version:
        return JSONResponse(
            status_code=409,
            content={
                "detail": "Your profile changed in another tab. Reload before updating this post.",
                "server_version": ws_version,
            },
        )

    doc = dict(ws.get("document") or {})
    existing_meta = _profile_meta_from_doc(doc)
    research_meta = (
        dict(existing_meta.get("research"))
        if isinstance(existing_meta.get("research"), dict)
        else {}
    )
    now = datetime.now(UTC).isoformat()
    target_key: str | None = None
    updated_list: list[dict[str, Any]] = []
    posted_at: str | None = None
    changed = False

    for key in ("first_posts", "past_posts"):
        raw_posts = research_meta.get(key)
        if not isinstance(raw_posts, list):
            continue
        candidate_list: list[dict[str, Any]] = []
        found_here = False
        for item in raw_posts:
            if not isinstance(item, dict):
                continue
            if not found_here and str(item.get("id") or "") == post_id:
                found_here = True
                raw_posted_at = item.get("posted_at")
                existing_at = (
                    raw_posted_at.strip()
                    if isinstance(raw_posted_at, str) and raw_posted_at.strip()
                    else None
                )
                already_posted = item.get("posted") is True
                posted_at = existing_at or now
                if already_posted and existing_at is not None:
                    candidate_list.append(item)
                else:
                    candidate_list.append({**item, "posted": True, "posted_at": posted_at})
                    changed = True
            else:
                candidate_list.append(item)
        if found_here:
            target_key = key
            updated_list = candidate_list
            break

    if target_key is None or posted_at is None:
        raise HTTPException(404, "We could not find that draft post.")

    new_version = ws_version
    if changed:
        next_meta = {**existing_meta, "research": {**research_meta, target_key: updated_list}}
        merged_pref, merged_voice = _dump_preserving_workspace_extras(ws, cur_pref, cur_voice)
        merged_pref["profile_meta"] = next_meta
        doc["preferences"] = merged_pref
        doc["voice_profile"] = merged_voice

        saved = await save_workspace(
            account,
            doc,
            expected_version=ws.get("version"),
            expected_owner=account.user_id,
        )
        new_version = int(saved.get("version") or ws_version + 1)

    return MarkPostedResponse(
        post_id=post_id,
        posted=True,
        posted_at=posted_at,
        what_happens_next=WHAT_HAPPENS_NEXT_LOG,
        version=new_version,
    )


class SetupFeedbackRequest(BaseModel):
    """Two optional one-tap quality questions under Step 4's first posts."""

    profile_right: Literal["yes", "mostly", "no"] | None = None
    post_as_is: Literal["yes", "with_edits", "no"] | None = None
    started_at: str | None = Field(default=None, max_length=64)
    expected_owner: str | None = Field(default=None, max_length=120)
    expected_version: int | None = None


class SetupFeedbackResponse(BaseModel):
    """Saved feedback state and updated workspace version."""

    feedback: dict[str, Any]
    version: int


@router.post("/feedback", response_model=SetupFeedbackResponse)
async def save_setup_feedback(
    body: SetupFeedbackRequest,
    request: Request,
    response: Response,
    x_muse_owner: Annotated[str | None, Header()] = None,
) -> SetupFeedbackResponse | JSONResponse:
    """Save the seller's optional one-tap answers under Step 4's first posts."""
    response.headers["Cache-Control"] = "no-store"
    _require_research_live()
    if body.profile_right is None and body.post_as_is is None:
        raise HTTPException(422, "Pick at least one answer before saving.")

    account = await resolve_account(request, response, require_verified=True)
    assert account is not None
    verify_workspace_owner(account, x_muse_owner, body.expected_owner)

    ws, cur_pref, cur_voice, _cur_comps, _signals = await _load_account_state(account)
    ws_version = int(ws.get("version") or 0)
    if body.expected_version is not None and body.expected_version != ws_version:
        return JSONResponse(
            status_code=409,
            content={
                "detail": "Your profile changed in another tab. Reload before saving feedback.",
                "server_version": ws_version,
            },
        )

    doc = dict(ws.get("document") or {})
    existing_meta = _profile_meta_from_doc(doc)
    research_meta = (
        dict(existing_meta.get("research"))
        if isinstance(existing_meta.get("research"), dict)
        else {}
    )
    prev_fb = (
        dict(research_meta.get("feedback"))
        if isinstance(research_meta.get("feedback"), dict)
        else {}
    )
    now = datetime.now(UTC).isoformat()
    next_fb: dict[str, Any] = {
        "profile_right": body.profile_right
        if body.profile_right is not None
        else prev_fb.get("profile_right"),
        "post_as_is": body.post_as_is if body.post_as_is is not None else prev_fb.get("post_as_is"),
        "answered_at": now,
    }
    next_research = {**research_meta, "feedback": next_fb}
    if body.started_at and not next_research.get("started_at"):
        next_research["started_at"] = body.started_at.strip()[:64]

    next_meta = {**existing_meta, "research": next_research}
    merged_pref, merged_voice = _dump_preserving_workspace_extras(ws, cur_pref, cur_voice)
    merged_pref["profile_meta"] = next_meta
    doc["preferences"] = merged_pref
    doc["voice_profile"] = merged_voice

    saved = await save_workspace(
        account,
        doc,
        expected_version=ws.get("version"),
        expected_owner=account.user_id,
    )
    new_version = int(saved.get("version") or ws_version + 1)
    return SetupFeedbackResponse(feedback=next_fb, version=new_version)
