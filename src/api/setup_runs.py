"""Phase 1 Setup Research Run API routes (logged-out 60-second demo).

Endpoints:
- POST /api/v1/setup/runs              : start (or idempotently replay) a 6-step run
- GET  /api/v1/setup/runs/{run_id}     : poll progress, ETA, steps, cards, dossier, logs
- POST /api/v1/setup/runs/{run_id}/selection : save visitor's audience/format/variant pick
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Header, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from src.services.setup_runs import (
    ShopType,
    create_setup_run,
    get_setup_run,
    update_setup_run_selection,
)

router = APIRouter(prefix="/setup", tags=["setup-runs"])


class SetupRunCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    website_url: str = Field(default="", max_length=500)
    description: str = Field(default="", max_length=300)
    shop_type: ShopType | None = None
    use_sample: bool = False
    idempotency_key: str | None = Field(default=None, max_length=120)


class SetupRunSelectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    audience_id: str | None = Field(default=None, max_length=60)
    format_id: Literal["feed_4x5", "story_9x16", "square_1x1"] | None = None
    variant_index: int | None = Field(default=None, ge=0, le=2)


@router.post("/runs")
async def start_setup_run(
    body: SetupRunCreateRequest,
    response: Response,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> dict[str, Any]:
    """Start a 6-step logged-out demo run (free, 0 Muse runs, idempotent)."""
    response.headers["Cache-Control"] = "no-store"
    has_input = bool(
        body.use_sample
        or body.website_url.strip()
        or body.description.strip()
        or body.shop_type is not None
    )
    if not has_input:
        raise HTTPException(
            422,
            "Enter a shop link, describe your shop in one sentence, or explore the sample shop.",
        )

    effective_key = (idempotency_key or body.idempotency_key or "").strip() or None
    view, is_replay = await create_setup_run(
        website_url=body.website_url,
        description=body.description,
        shop_type=body.shop_type,
        use_sample=body.use_sample,
        idempotency_key=effective_key,
    )
    response.status_code = 200 if is_replay else 201
    return view


@router.get("/runs/{run_id}")
async def read_setup_run(
    run_id: str,
    response: Response,
    instant: bool = Query(default=False),
) -> dict[str, Any]:
    """Read progress, ETA, steps, cards, dossier, and logs for an existing run."""
    response.headers["Cache-Control"] = "no-store"
    view = get_setup_run(run_id, instant=instant)
    if view is None:
        raise HTTPException(404, "That demo run expired or could not be found. Start a fresh run.")
    return view


@router.post("/runs/{run_id}/selection")
async def save_setup_run_selection(
    run_id: str,
    body: SetupRunSelectionRequest,
    response: Response,
) -> dict[str, Any]:
    """Save the visitor's audience, format, or caption variant pick on the run."""
    response.headers["Cache-Control"] = "no-store"
    view = update_setup_run_selection(
        run_id,
        audience_id=body.audience_id,
        format_id=body.format_id,
        variant_index=body.variant_index,
    )
    if view is None:
        raise HTTPException(404, "That demo run expired or could not be found. Start a fresh run.")
    return view
