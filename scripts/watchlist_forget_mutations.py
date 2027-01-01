"""Run targeted mutations for watchlist-forget against an isolated, offline copy of the checkout."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

DEFAULT_PGLITE_DIR = "/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite"

# (label, file, old text, replacement, runner kind, test target)
CASES: list[tuple[str, str, str, str, str, str]] = [
    (
        "route order: forget before save_workspace",
        "src/api/intel.py",
        """        try:
            saved = await save_workspace(
                account, doc, expected_version=version, expected_owner=account.user_id
            )
        except HTTPException as err:
            if err.status_code == 409 and attempt == 1:
                continue
            raise
        await watchlist_store.forget_dropped_sites(account.user_id, before_doc, doc)""",
        """        await watchlist_store.forget_dropped_sites(account.user_id, before_doc, doc)
        try:
            saved = await save_workspace(
                account, doc, expected_version=version, expected_owner=account.user_id
            )
        except HTTPException as err:
            if err.status_code == 409 and attempt == 1:
                continue
            raise""",
        "pytest",
        "tests/test_watchlist_forget.py",
    ),
    (
        "still-listed site: ignore onboarding.competitors",
        "src/services/watchlist_store.py",
        'for raw_list in (prefs.get("competitor_entries"), onb.get("competitors")):',
        'for raw_list in (prefs.get("competitor_entries"),):',
        "pytest",
        "tests/test_watchlist_forget.py",
    ),
    (
        "still-listed site: ignore preferences.competitor_entries",
        "src/services/watchlist_store.py",
        'for raw_list in (prefs.get("competitor_entries"), onb.get("competitors")):',
        'for raw_list in (onb.get("competitors"),):',
        "pytest",
        "tests/test_watchlist_forget.py",
    ),
    (
        "failure path: re-raise RPC failure instead of warning and succeeding",
        "src/services/watchlist_store.py",
        """    except Exception as err:
        logger.warning("Watchlist forget_sites skipped (%s)", type(err).__name__)
        return False""",
        """    except Exception:
        raise""",
        "pytest",
        "tests/test_watchlist_forget.py",
    ),
    (
        "late check (manual): filter with stale pre-crawl doc",
        "src/api/intel.py",
        """            latest_doc, results, stored_by_url
        )
        rows = watchlist_store.build_db_check_rows(filtered_results, filtered_stored)
        sched = await watchlist_store.save_checks(""",
        """            doc, results, stored_by_url
        )
        rows = watchlist_store.build_db_check_rows(filtered_results, filtered_stored)
        sched = await watchlist_store.save_checks(""",
        "pytest",
        "tests/test_watchlist_forget.py",
    ),
    (
        "late check (weekly run): filter with stale pre-crawl doc",
        "src/api/intel.py",
        """                latest_doc, results, stored_by_url
            )
            rows = watchlist_store.build_db_check_rows(filtered_results, filtered_stored)
            saved = await watchlist_store.save_checks(""",
        """                doc, results, stored_by_url
            )
            rows = watchlist_store.build_db_check_rows(filtered_results, filtered_stored)
            saved = await watchlist_store.save_checks(""",
        "pytest",
        "tests/test_watchlist_forget.py",
    ),
    (
        "SQL account filter: delete across all accounts",
        "supabase/migrations/watchlist_forget.sql",
        """    delete from muse_private.watchlist_checks
    where user_id = p_user_id
      and site_url = any(v_urls);""",
        """    delete from muse_private.watchlist_checks
    where site_url = any(v_urls);""",
        "node",
        "tests/watchlist_forget_sql.mjs",
    ),
    (
        "SQL 50-URL cap: raise limit to 500",
        "supabase/migrations/watchlist_forget.sql",
        "if cardinality(v_urls) > 50 then",
        "if cardinality(v_urls) > 500 then",
        "node",
        "tests/watchlist_forget_sql.mjs",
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
    node = shutil.which("node")
    if not node:
        raise SystemExit("node is required for SQL mutation checks")
    pglite_dir = os.environ.get("BILLING_PGLITE_DIR", DEFAULT_PGLITE_DIR)
    if not Path(pglite_dir, "dist/index.js").is_file():
        raise SystemExit(f"BILLING_PGLITE_DIR missing @electric-sql/pglite at {pglite_dir}")

    env = dict(
        os.environ,
        DEMO_MODE="true",
        META_MODEL_API_KEY="",
        YOUTUBE_API_KEY="",
        DEMO_KEY="",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONPATH="",
        NO_PROXY="127.0.0.1,localhost",
        BILLING_PGLITE_DIR=pglite_dir,
    )

    with TemporaryDirectory(prefix="muse-watchlist-forget-mut-") as temp:
        copy = Path(temp)
        for directory in ("src", "scripts", "tests", "supabase"):
            shutil.copytree(
                root / directory,
                copy / directory,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "node_modules"),
            )
        shutil.copyfile(root / "pyproject.toml", copy / "pyproject.toml")

        def run_case(kind: str, target: str) -> subprocess.CompletedProcess[str]:
            cmd = (
                [
                    python,
                    "-B",
                    "-m",
                    "pytest",
                    "-p",
                    "no:cacheprovider",
                    "--tb=short",
                    "-q",
                    target,
                ]
                if kind == "pytest"
                else [node, target]
            )
            return subprocess.run(
                cmd,
                cwd=copy,
                env=env,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=150,
                check=False,
            )

        base_py = run_case("pytest", "tests/test_watchlist_forget.py")
        if base_py.returncode != 0 or "skipped" in base_py.stdout:
            raise SystemExit(f"Python baseline failed:\n{base_py.stdout[-1800:]}")
        base_sql = run_case("node", "tests/watchlist_forget_sql.mjs")
        if base_sql.returncode != 0:
            raise SystemExit(f"SQL baseline failed:\n{base_sql.stdout[-1800:]}")
        print(
            "Baseline:",
            base_py.stdout.splitlines()[-1],
            "|",
            base_sql.stdout.splitlines()[-1],
            flush=True,
        )

        for label, rel_path, old, new, kind, target in CASES:
            path = copy / rel_path
            original = path.read_text(encoding="utf-8")
            if original.count(old) != 1:
                raise SystemExit(f"Expected exactly 1 occurrence for {label!r} in {rel_path}")
            try:
                path.write_text(original.replace(old, new, 1), encoding="utf-8")
                result = run_case(kind, target)
            finally:
                path.write_text(original, encoding="utf-8")
            if result.returncode == 0:
                raise SystemExit(f"UNCATCHED mutation: {label}\n{result.stdout[-1400:]}")
            if kind == "pytest" and "FAILED tests/" not in result.stdout:
                raise SystemExit(f"Unexpected pytest failure for {label}:\n{result.stdout[-1400:]}")
            if kind == "node" and "AssertionError" not in result.stdout:
                raise SystemExit(f"Unexpected node failure for {label}:\n{result.stdout[-1400:]}")
            print(f"CAUGHT: {label}", flush=True)

        print(f"Caught {len(CASES)}/{len(CASES)} mutations", flush=True)


if __name__ == "__main__":
    main()
