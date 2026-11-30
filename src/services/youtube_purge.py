"""Daily bounded removal of expired imported API data; no Google requests."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from src.services import job_leases

logger = logging.getLogger(__name__)
_warned = False
BATCH_SIZE = 500
MAX_BATCHES = 20


def warn_once() -> None:
    global _warned
    if not _warned:
        logger.warning("YouTube purge unavailable; deleted=0")
        _warned = True


async def purge_expired() -> dict[str, int]:
    """Delete at most 10,000 snapshots within a fenced 240-second run."""
    run_id = str(uuid4())
    deleted = 0
    acquired = False
    try:
        if not job_leases.configured():
            raise job_leases.ClaimsMissing()
        lease = await job_leases.rpc(
            "muse_claim_job",
            {
                "p_name": "youtube_purge",
                "p_run_id": run_id,
                "p_lease_seconds": 300,
            },
        )
        acquired = lease.get("claimed") is True
        if not acquired:
            return {"deleted": 0}
        cutoff = (datetime.now(UTC) - timedelta(days=29)).isoformat()
        async with asyncio.timeout(240):
            for _ in range(MAX_BATCHES):
                result = await job_leases.rpc(
                    "muse_purge_youtube_channels",
                    {
                        "p_cutoff": cutoff,
                        "p_limit": BATCH_SIZE,
                    },
                )
                count = result.get("deleted")
                if type(count) is not int or not 0 <= count <= BATCH_SIZE:
                    raise job_leases.ClaimsUnavailable()
                deleted += count
                if count < BATCH_SIZE:
                    break
    except (job_leases.ClaimsUnavailable, TimeoutError):
        warn_once()
        return {"deleted": deleted}
    finally:
        if acquired:
            try:
                await job_leases.rpc(
                    "muse_release_job",
                    {
                        "p_name": "youtube_purge",
                        "p_run_id": run_id,
                    },
                )
            except job_leases.ClaimsUnavailable:
                warn_once()
    logger.info("YouTube purge deleted=%d", deleted)
    return {"deleted": deleted}
