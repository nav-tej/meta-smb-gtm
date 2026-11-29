"""Competitor monitor routes: change log, on-demand/weekly checks and the weekly digest.

A check crawls public competitor pages (no Muse call, no credits). Hosted, it runs at most once
per MONITOR_COOLDOWN_SECONDS unless the presenter key or the cron secret is sent; otherwise
the latest stored run is returned with `X-Muse-Monitor: cooldown`.
"""

from __future__ import annotations

import asyncio
import hmac
import logging
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse

from src.api.cache_policy import cache_for_everyone
from src.api.demo import valid_demo_key
from src.config import get_settings
from src.services import competitor_monitor as monitor
from src.services import durable_state, job_leases

router = APIRouter(tags=["monitor"])
logger = logging.getLogger(__name__)


@router.get("/monitor", response_model=monitor.ChangeLog)
async def get_change_log(
    response: Response,
    limit: Annotated[int, Query(ge=1, le=60)] = 10,
) -> monitor.ChangeLog:
    """The stored change log, newest run first. Never crawls."""
    cache_for_everyone(response)
    await durable_state.hydrate_monitor()
    log = monitor.load_changelog()
    log.runs = log.runs[:limit]
    return log


async def _run_or_cooldown(response: Response, *, bypass: bool, trigger: str) -> monitor.MonitorRun:
    settings = get_settings()
    await durable_state.hydrate_monitor(force=True)
    since = monitor.seconds_since_last_run()
    cooling = since is not None and since < settings.monitor_cooldown_seconds
    if cooling and not bypass:
        latest = monitor.load_changelog().runs
        if latest:
            response.headers["X-Muse-Monitor"] = "cooldown"
            return latest[0]
    response.headers["X-Muse-Monitor"] = "ran"
    run = await monitor.run_monitor(trigger=trigger)  # type: ignore[arg-type]
    await durable_state.flush_monitor()
    return run


@router.post("/monitor", response_model=monitor.MonitorRun)
async def run_check(
    response: Response,
    x_demo_key: Annotated[str | None, Header()] = None,
) -> monitor.MonitorRun:
    """Check every watched competitor now and log what changed since the last snapshot."""
    bypass = valid_demo_key(x_demo_key) or not get_settings().hosted_environment
    return await _run_or_cooldown(response, bypass=bypass, trigger="manual")


@router.get("/monitor/run", response_model=monitor.MonitorRun, include_in_schema=False)
async def cron_check(
    request: Request,
    response: Response,
    authorization: Annotated[str | None, Header()] = None,
) -> monitor.MonitorRun | Response:
    """Weekly Vercel Cron entry point (see vercel.json)."""
    secret = get_settings().cron_secret.strip()
    if not secret:
        raise HTTPException(404, "Scheduled jobs are off until the cron secret is set.")
    if not authorization or not hmac.compare_digest(
        authorization.encode(), f"Bearer {secret}".encode()
    ):
        raise HTTPException(401, "This scheduled check needs the cron secret.")
    run_id = str(uuid4())
    try:
        acquired = await job_leases.claim_monitor(run_id)
    except job_leases.ClaimsMissing:
        # Pre-migration monitor behavior is explicitly retained; mail has no such fallback.
        logger.info("Monitor lease RPC not installed; using legacy monitor behavior")
        return await _run_or_cooldown(response, bypass=True, trigger="cron")
    except job_leases.ClaimsUnavailable:
        return JSONResponse({"skipped": "lease_store_unavailable"})
    if not acquired:
        return JSONResponse({"skipped": "already_running"})
    try:
        # Finish/cancel before the 300-second lease can expire.
        async with asyncio.timeout(240):
            return await _run_or_cooldown(response, bypass=True, trigger="cron")
    except TimeoutError:
        return JSONResponse({"skipped": "monitor_timeout"})
    finally:
        try:
            await job_leases.release_monitor(run_id)
        except job_leases.ClaimsUnavailable:
            logger.warning("Monitor lease release unavailable; lease will expire")


@router.get("/weekly-digest", response_model=monitor.WeeklyDigest)
async def get_weekly_digest(response: Response) -> monitor.WeeklyDigest:
    """The last 7 days of competitor changes, from the monitor change log."""
    cache_for_everyone(response)
    await durable_state.hydrate_monitor()
    return monitor.weekly_digest()
