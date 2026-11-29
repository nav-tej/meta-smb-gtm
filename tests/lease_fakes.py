"""Lease protocol fakes for existing template/rule tests; database semantics have PGlite tests."""

from __future__ import annotations

from typing import Any
from uuid import NAMESPACE_URL, uuid5

import pytest

from src.services import job_leases


def install_template_claims(monkeypatch: pytest.MonkeyPatch, state: dict[str, Any]) -> None:
    paused: dict[str, bool] = {}

    async def rpc(name: str, params: dict[str, Any]) -> dict[str, Any]:
        state["calls"].append((name, params))
        if name == "muse_digest_claim":
            rows = state["replies"].get("muse_digest_due", {}).get("subscribers", [])
            return {
                "allowed": True,
                "subscribers": [
                    {
                        **row,
                        "claim_run_id": params["p_run_id"],
                        "delivery_id": str(uuid5(NAMESPACE_URL, row["id"])),
                        "pause_notified": paused.get(row["id"], False),
                    }
                    for row in rows
                ],
            }
        if name == "muse_digest_renew":
            return {"allowed": True, "claimed": True}
        if name == "muse_digest_settle":
            if params["p_outcome"] in {"paused", "sent"}:
                paused[params["p_id"]] = params["p_outcome"] == "paused"
            return {"allowed": True, "settled": True}
        raise AssertionError("Unexpected lease fixture RPC")

    monkeypatch.setattr(job_leases, "rpc", rpc)
