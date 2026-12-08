"""Offline PGlite lifecycle permissions, state transitions and deletion mutation."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("mutation", [False, True])
def test_lifecycle_emails_sql(mutation: bool) -> None:
    base = Path(os.environ.get("BILLING_PGLITE_DIR", ""))
    node = shutil.which("node")
    if not node or not (base / "dist/index.js").is_file():
        pytest.skip("Set BILLING_PGLITE_DIR to local PGlite")
    command = [node, str(ROOT / "tests/lifecycle_emails_sql.mjs")]
    if mutation:
        command.append("--mutation-delete")
    result = subprocess.run(
        command, cwd=ROOT, capture_output=True, text=True, timeout=120, check=False
    )
    if mutation:
        assert result.returncode != 0
        assert "lifecycle deletion removes both kinds" in result.stderr
    else:
        assert result.returncode == 0, result.stdout + result.stderr
        assert "checks passed" in result.stdout
