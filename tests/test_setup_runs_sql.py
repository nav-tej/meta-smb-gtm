"""Local PGlite setup ledger contract; no application/config imports."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("mutation", [None, "live-leases", "failed-cost"])
def test_setup_runs_sql(mutation: str | None) -> None:
    base = Path(os.environ.get("BILLING_PGLITE_DIR", ""))
    node = shutil.which("node")
    if not node or not (base / "dist/index.js").is_file():
        pytest.skip("Set BILLING_PGLITE_DIR to local PGlite")
    result = subprocess.run(
        [
            node,
            str(ROOT / "tests/setup_runs_sql.mjs"),
            *([f"--mutate-{mutation}"] if mutation else []),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if mutation:
        assert result.returncode == 1, result.stdout + result.stderr
        assert "AssertionError" in result.stderr
        marker = (
            "ok 22 Auth deletion cascades owner only"
            if mutation == "live-leases"
            else "ok 24 daily spent inclusive edge and zero pool"
        )
        assert marker in result.stdout
        assert "setup runs SQL: 35 checks passed" not in result.stdout
    else:
        assert result.returncode == 0, result.stdout + result.stderr
        assert "setup runs SQL: 35 checks passed" in result.stdout
