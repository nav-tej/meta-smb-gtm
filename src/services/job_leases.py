"""Fenced scheduled-job claims. No missing-RPC fallback may send subscriber email."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError

from src.clients.supabase import (
    SupabaseError,
    SupabaseRPCMissingError,
    configured,
    get_supabase_client,
)


class ClaimsUnavailable(Exception):
    """The migration/store is unavailable; fail closed before delivery."""


class ClaimsMissing(ClaimsUnavailable):
    """The new RPC is absent; monitor alone may retain its documented legacy fallback."""


class DigestClaim(BaseModel):
    id: UUID
    email: str = Field(min_length=6, max_length=254)
    competitors: list[str] = Field(min_length=1, max_length=3)
    claim_run_id: UUID
    delivery_id: UUID
    pause_notified: bool = False


async def rpc(name: str, params: dict[str, Any]) -> dict[str, Any]:
    """Call only service-role claim functions, without exposing upstream error text."""
    try:
        result = await get_supabase_client().rpc(name, params)
    except SupabaseRPCMissingError as err:
        raise ClaimsMissing() from err
    except SupabaseError as err:
        raise ClaimsUnavailable() from err
    if not isinstance(result, dict) or result.get("allowed") is not True:
        raise ClaimsUnavailable()
    return result


async def claim_digest(run_id: str) -> list[DigestClaim]:
    result = await rpc(
        "muse_digest_claim", {"p_run_id": run_id, "p_limit": 200, "p_lease_seconds": 600}
    )
    try:
        rows = result["subscribers"]
        if not isinstance(rows, list) or len(rows) > 200:
            raise ValueError("Invalid claim batch")
        claims = [DigestClaim.model_validate(row) for row in rows]
        if any(str(row.claim_run_id) != run_id for row in claims):
            raise ValueError("Wrong claim owner")
        return claims
    except (KeyError, ValueError, ValidationError) as err:
        raise ClaimsUnavailable() from err


async def renew_digest(claim: DigestClaim) -> bool:
    result = await rpc(
        "muse_digest_renew",
        {
            "p_id": str(claim.id),
            "p_run_id": str(claim.claim_run_id),
            "p_lease_seconds": 600,
        },
    )
    return result.get("claimed") is True


async def settle_digest(claim: DigestClaim, outcome: str) -> bool:
    result = await rpc(
        "muse_digest_settle",
        {
            "p_id": str(claim.id),
            "p_run_id": str(claim.claim_run_id),
            "p_outcome": outcome,
        },
    )
    return result.get("settled") is True


async def claim_monitor(run_id: str) -> bool:
    if not configured():
        raise ClaimsMissing()
    result = await rpc(
        "muse_claim_job",
        {
            "p_name": "monitor",
            "p_run_id": run_id,
            "p_lease_seconds": 300,
        },
    )
    return result.get("claimed") is True


async def release_monitor(run_id: str) -> None:
    await rpc("muse_release_job", {"p_name": "monitor", "p_run_id": run_id})
