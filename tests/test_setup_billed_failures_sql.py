"""Local PGlite contract for setup_daily_pool_billed_failures.sql."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("mutation", [None, "ignore-failure-cost", "penalize-seller"])
def test_setup_billed_failures_sql(mutation: str | None) -> None:
    base = Path(os.environ.get("BILLING_PGLITE_DIR", ""))
    node = shutil.which("node")
    if not node or not (base / "dist/index.js").is_file():
        pytest.skip("Set BILLING_PGLITE_DIR to local PGlite")
    result = subprocess.run(
        [
            node,
            str(ROOT / "tests/setup_billed_failures_sql.mjs"),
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
        assert "setup billed failures SQL: 8 checks passed" not in result.stdout
    else:
        assert result.returncode == 0, result.stdout + result.stderr
        assert "setup billed failures SQL: 8 checks passed" in result.stdout
