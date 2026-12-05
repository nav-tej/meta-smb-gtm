"""Local PGlite contract for abuse v2; no hosted SQL or application imports."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_abuse_v2_sql() -> None:
    base = Path(os.environ.get("BILLING_PGLITE_DIR", ""))
    node = shutil.which("node")
    if not node or not (base / "dist/index.js").is_file():
        pytest.skip("Set BILLING_PGLITE_DIR to local PGlite")
    result = subprocess.run(
        [node, str(ROOT / "tests/test_abuse_v2_sql.mjs")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "abuse v2 SQL: 18 checks passed" in result.stdout
