"""Run targeted mutations against an isolated, offline copy of a checkout."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

# (file, old expression, replacement, test file)
CASES = [
    (
        "scripts/cohort_report.py",
        "works.add(document, signup, now)",
        "pass",
        "tests/test_what_works.py",
    ),
    ("scripts/what_works.py", "MIN_POSTS = 5", "MIN_POSTS = 4", "tests/test_what_works.py"),
    (
        "scripts/what_works.py",
        'pid = _key(row.get("post_id"))',
        'pid = _key(row.get("title"))',
        "tests/test_what_works.py",
    ),
    (
        "scripts/what_works.py",
        'share = post.get("edited_share")',
        'share = post.get("generated")',
        "tests/test_what_works.py",
    ),
    ("scripts/what_works.py", "and value in allowed", "", "tests/test_what_works.py"),
    ("scripts/what_works.py", "if n >= MIN_POSTS", "if n >= 1", "tests/test_what_works.py"),
    (
        "scripts/what_works.py",
        "counted and count > 0",
        "counted and count >= 0",
        "tests/test_what_works.py",
    ),
    (
        "scripts/what_works.py",
        "at >= latest[pid][0]",
        "at <= latest[pid][0]",
        "tests/test_what_works.py",
    ),
    (
        "scripts/what_works.py",
        "rate(self.positive, self.measured)",
        "rate(self.positive, self.results)",
        "tests/test_what_works.py",
    ),
    (
        "scripts/what_works.py",
        "if not item or any(",
        "if not item or all(",
        "tests/test_what_works.py",
    ),
    ("scripts/what_works.py", "median(self.edits)", "max(self.edits)", "tests/test_what_works.py"),
    (
        "scripts/what_works.py",
        "signup <= created < now",
        "created <= now",
        "tests/test_what_works.py",
    ),
    (
        "scripts/what_works.py",
        "occurrences[key] == 1",
        "occurrences[key] >= 1",
        "tests/test_what_works.py",
    ),
    (
        "scripts/what_works.py",
        'row.get("campaign_id") != post["campaign_id"]',
        "False",
        "tests/test_what_works.py",
    ),
    (
        "src/services/competitor_checks.py",
        'automatic=source == "auto"',
        "automatic=True",
        "tests/test_competitor_lines.py",
    ),
    (
        "src/services/competitor_checks.py",
        '"untrusted": True,',
        '"untrusted": False,',
        "tests/test_competitor_lines.py",
    ),
    (
        "src/services/competitor_checks.py",
        "if not url or (url in by_url and by_url[url][0] <= at):",
        "if not url:",
        "tests/test_competitor_lines.py",
    ),
    (
        "src/services/competitor_checks.py",
        "newest[:MAX_COMPETITOR_LINES]",
        "newest",
        "tests/test_competitor_lines.py",
    ),
    (
        "src/services/watchlist_store.py",
        "if with_snapshots and isinstance(snap, dict):",
        "if isinstance(snap, dict):",
        "tests/test_competitor_lines.py",
    ),
]


def main() -> None:
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    python = next(
        (
            str(p)
            for p in (root / ".venv/bin/python", Path.home() / "meta-smb-gtm/.venv/bin/python")
            if p.is_file()
        ),
        sys.executable,
    )
    env = dict(
        os.environ,
        DEMO_MODE="true",
        META_MODEL_API_KEY="",
        YOUTUBE_API_KEY="",
        DEMO_KEY="",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONPATH="",
        NO_PROXY="localhost,127.0.0.1",
    )
    with TemporaryDirectory(prefix="muse-mutations-") as temp:
        copy = Path(temp)
        for directory in ("src", "scripts", "tests", "data/playbooks"):
            shutil.copytree(
                root / directory,
                copy / directory,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "node_modules"),
            )
        shutil.copyfile(root / "pyproject.toml", copy / "pyproject.toml")

        def run(*tests: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [
                    python,
                    "-B",
                    "-m",
                    "pytest",
                    "-p",
                    "no:cacheprovider",
                    "--tb=short",
                    "-q",
                    *tests,
                ],
                cwd=copy,
                env=env,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=150,
                check=False,
            )

        baseline = run(*sorted({test for _, _, _, test in CASES}))
        if baseline.returncode or "skipped" in baseline.stdout:
            raise SystemExit(baseline.stdout[-1800:])
        print("Baseline", baseline.stdout.splitlines()[-1], flush=True)
        for name, old, new, test in CASES:
            path = copy / name
            original = path.read_text()
            if original.count(old) != 1:
                raise SystemExit(f"Expected one occurrence of {old!r} in {name}")
            try:
                path.write_text(original.replace(old, new))
                result = run(test)
            finally:
                path.write_text(original)
            if (
                result.returncode != 1
                or "FAILED tests/" not in result.stdout
                or not any(
                    t in result.stdout for t in ("AssertionError", "E   assert ", "E    assert ")
                )
            ):
                raise SystemExit(f"Review {old!r} -> {new!r}\n{result.stdout[-1400:]}")
            print("Caught", old, flush=True)
        print(f"Caught {len(CASES)}/{len(CASES)} mutations")


if __name__ == "__main__":
    main()
