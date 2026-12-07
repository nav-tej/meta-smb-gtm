"""In-memory RPC boundary for older setup route/browser fixtures, never hosted I/O."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest

from src.services import usage_meter


def install_setup_ledger(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mock only setup RPCs while retaining durable totals outside workspace documents."""
    accounts: dict[str, dict[str, Any]] = {}

    async def rpc(name: str, params: dict[str, Any]) -> dict[str, Any]:
        assert name in {
            "muse_read_setup_budget",
            "muse_reserve_setup_call",
            "muse_settle_setup_call",
        }, f"Unexpected RPC in offline setup fixture: {name}"
        row = accounts.setdefault(
            params["p_user_id"], {"calls_used": 0, "cost_micros": 0, "reservation_id": None}
        )
        if name == "muse_reserve_setup_call":
            row["calls_used"] = max(row["calls_used"], params["p_legacy_calls"])
            row["cost_micros"] = max(row["cost_micros"], params["p_legacy_cost_micros"])
            if (
                row["calls_used"] >= 2
                or row["reservation_id"] is not None
                or row["cost_micros"] + params["p_reserved_micros"] > 250000
            ):
                raise usage_meter.UsageLimitError(429, "Setup budget refused")
            row["reservation_id"] = str(uuid4())
        elif name == "muse_settle_setup_call":
            assert params["p_reservation_id"] == row["reservation_id"]
            if params["p_success"]:
                row["calls_used"] += 1
                row["cost_micros"] += params["p_cost_micros"]
            row["reservation_id"] = None
        return {"allowed": True, "settled": True, **row}

    monkeypatch.setattr(usage_meter, "_rpc", rpc)
