"""Explicit-opt-in content plans; ordinary visits never make billed provider requests."""

from __future__ import annotations

import contextlib
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response

from src.api.demo import live_mode
from src.models.content_plan import ContentPlan, ContentPlanRequest
from src.services import result_cache
from src.services.accounts import load_workspace, resolve_account
from src.services.content_plan import ContentPlanService, starter_plan

router = APIRouter(tags=["content"])


def get_content_plan_service() -> ContentPlanService:
    return ContentPlanService()


async def _attach_accepted_voice(
    body: ContentPlanRequest, request: Request, response: Response
) -> ContentPlanRequest:
    """For an own workspace only (never sample shop), attach accepted voice traits/samples."""
    if body.business_type is None or (body.voice_traits and body.voice_samples):
        return body
    account = await resolve_account(request, response, require_verified=False)
    if account is None:
        return body
    try:
        ws = await load_workspace(account)
    except Exception:
        return body
    doc = ws.get("document") if isinstance(ws, dict) else None
    prefs = doc.get("preferences") if isinstance(doc, dict) else None
    raw_entries = prefs.get("memory_entries") if isinstance(prefs, dict) else None
    if not isinstance(raw_entries, list):
        return body
    traits = list(body.voice_traits)
    samples = list(body.voice_samples)
    for item in raw_entries:
        if not isinstance(item, dict) or item.get("status") != "accepted":
            continue
        key = str(item.get("key") or "")
        val = str(item.get("value") or "").strip()
        if not val:
            continue
        if key.startswith("voice.trait.") and val not in traits and len(traits) < 6:
            traits.append(val[:120])
        elif key.startswith("voice.sample.") and val not in samples and len(samples) < 4:
            samples.append(val[:280])
    if traits == body.voice_traits and samples == body.voice_samples:
        return body
    return body.model_copy(update={"voice_traits": traits, "voice_samples": samples})


@router.post("/content-plan", response_model=ContentPlan)
async def content_plan(
    body: ContentPlanRequest,
    request: Request,
    response: Response,
    service: Annotated[ContentPlanService, Depends(get_content_plan_service)],
    live: Annotated[bool, Query()] = False,
    x_demo_key: Annotated[str | None, Header()] = None,
) -> ContentPlan:
    if body.use_muse != live:
        raise HTTPException(
            422,
            "A Muse plan needs both use_muse=true and ?live=true; use neither for a starter plan.",
        )
    effective_body = await _attach_accepted_voice(body, request, response)
    if not effective_body.use_muse:
        return starter_plan(effective_body)
    live_request = live_mode(request, response, live=True, x_demo_key=x_demo_key)
    await live_request.__anext__()
    try:
        plan = await result_cache.cached(
            "content-plan",
            effective_body,
            ContentPlan,
            lambda: service.generate(effective_body),
            response,
            fallback=lambda: starter_plan(effective_body),
        )
    except BaseException as err:
        with contextlib.suppress(StopAsyncIteration):
            await live_request.athrow(err)
        raise
    with contextlib.suppress(StopAsyncIteration):
        await live_request.__anext__()
    return plan
