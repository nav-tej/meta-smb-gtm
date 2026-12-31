"""Explicit live, guarded competitor discovery and refinement."""

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response

from src.api.demo import LiveMode
from src.services import growth_memory, result_cache
from src.services.accounts import load_workspace, resolve_account
from src.services.research_targets import ResearchTargets, ResearchTargetsRequest, discover_targets

router = APIRouter(tags=["research"])


@router.post("/research-targets", response_model=ResearchTargets)
async def research_targets(
    body: ResearchTargetsRequest, request: Request, live: LiveMode, response: Response
) -> ResearchTargets:
    if not live or request.query_params.get("live", "").lower() not in {"true", "1"}:
        raise HTTPException(
            403, "Personalized discovery needs a live session. Saved research remains available."
        )
    account = await resolve_account(request, response, require_verified=False)
    mem_ctx: dict[str, Any] | None = None
    if account is not None and getattr(account, "email_verified", False):
        try:
            ws = await load_workspace(account)
            mem_ctx = growth_memory.memory_context(ws.get("document") or {})
        except Exception:
            mem_ctx = None
    memory_updates_out: list[dict[str, Any]] = []

    async def _run() -> ResearchTargets:
        if growth_memory.accepts_kwarg(discover_targets, "memory_context"):
            return await discover_targets(
                body,
                memory_context=mem_ctx,
                memory_updates_out=memory_updates_out,
            )
        return await discover_targets(body)

    cache_payload = growth_memory.memory_cache_scope(account, mem_ctx, body)
    result = await result_cache.cached(
        "research-targets", cache_payload, ResearchTargets, _run, response
    )
    if memory_updates_out and account is not None:
        await growth_memory.best_effort_merge_account_memory(
            account,
            memory_updates_out[-1],
            extra_evidence_ids=result.evidence_urls[:12],
        )
    return result


@router.get("/research-example", response_model=ResearchTargets)
def research_example() -> ResearchTargets:
    """Return the saved nplusalpha.com rehearsal without crawling or spending credits."""
    path = Path(__file__).resolve().parents[2] / "data/samples/nplusalpha_research_live.json"
    result = ResearchTargets.model_validate_json(path.read_text())
    result.provenance = "Saved example for nplusalpha.com. No new research was run."
    return result
