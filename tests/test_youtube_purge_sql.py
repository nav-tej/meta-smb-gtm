"""Local PGlite migration checks; no app import, credentials, or hosted SQL."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "case",
    [
        "deletion",
        "malformed",
        "isolation",
        "bounds",
        "permissions",
        "concurrency",
        "leases",
        "rollback",
    ],
)
def test_youtube_purge_sql(case: str) -> None:
    base = Path(os.environ.get("BILLING_PGLITE_DIR", ""))
    candidates = [base / "dist/index.js", base / "node_modules/@electric-sql/pglite/dist/index.js"]
    if not shutil.which("node") or not any(path.is_file() for path in candidates):
        pytest.skip("Set BILLING_PGLITE_DIR to local PGlite")
    result = subprocess.run(
        ["node", str(ROOT / "tests/youtube_purge_sql.cjs"), case],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"PASS {case}" in result.stdout
