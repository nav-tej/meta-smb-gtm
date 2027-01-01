"""Run python scripts/paid_refresh_mutations.py [checkout] against a temporary offline copy."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

METER = "src/services/usage_meter.py"
REFRESH = "src/services/growth_memory_refresh.py"
CRON = "src/api/intel.py"
TEST = "tests/test_growth_memory_refresh.py"
BIWEEKLY = "tests/test_biweekly_deltas.py"
WATCHLIST = "tests/test_auto_watchlist.py"
OWNER = "test_refresh_uses_stable_distinct_account_throttles"
PLAN = "test_billing_downgrade_after_preflight_refunds_before_model[trial]"
GUARD = "test_refresh_requires_a_real_meter_and_version"
SAVE = "test_refund_unusable_or_cached_refresh"
CONFLICT = "test_watchlist_cron_hook_respects_live_available_and_409_save_conflict"

# (source, unique target, replacement, test expected to catch the regression)
CASES = [
    (
        CRON,
        'usage.get("live_available") is True',
        'usage.get("live_available") is not False',
        CONFLICT,
    ),
    (REFRESH, 'f"cron:growth-memory:{user_id}"', '"cron:growth-memory"', OWNER),
    (REFRESH, ".encode()).hexdigest()", ".encode()).hexdigest()[:26]", OWNER),
    (
        REFRESH,
        "reserved_id = await usage_meter.authorize_operation(",
        "reserved_id = None if True else await usage_meter.authorize_operation(",
        OWNER,
    ),
    (REFRESH, "allowed_plans=PAID_PLANS", "allowed_plans=None", PLAN),
    (METER, "or plan not in allowed_plans", "or False", PLAN),
    (METER, 'finish_operation("refunded",', 'finish_operation("completed",', PLAN),
    (
        METER,
        'str(UUID(str(result["operation_id"])))',
        'str(result["operation_id"])',
        GUARD + "[invalid_id]",
    ),
    (
        REFRESH,
        "or reserved_id != usage_meter.current_operation_id()\n"
        "            or user_id != usage_meter.current_user_id()",
        "or False",
        GUARD + "[unbound_id]",
    ),
    (REFRESH, "expected_version < 1", "expected_version < 0", GUARD + "[no_version]"),
    (
        METER,
        'return await _rpc(\n        "muse_reserve_setup_provider"',
        'return {"allowed": True}\n    return await _rpc(\n        "muse_reserve_setup_provider"',
        OWNER,
    ),
    (REFRESH, '"p_user_id": user_id', '"p_user_id": "other-owner"', OWNER),
    (REFRESH, '"p_expected_version": expected_version', '"p_expected_version": 0', OWNER),
    (
        REFRESH,
        'or saved.get("version") != expected_version + 1',
        "or False",
        SAVE + "[bad_version]",
    ),
    (REFRESH, "if len(payload) > 3 * 1024 * 1024:", "if False:", SAVE + "[oversize]"),
    (REFRESH, "if next_doc is document:", "if False:", SAVE + "[no_updates]"),
    (
        REFRESH,
        "saved = await supabase.get_supabase_client().rpc(",
        'await usage_meter.finish_operation("completed", operation_id=operation_id)\n'
        "        saved = await supabase.get_supabase_client().rpc(",
        OWNER,
    ),
    (REFRESH, 'settlement = "refunded"', 'settlement = "completed"', CONFLICT),
    (
        REFRESH,
        'settlement = "refunded"',
        'settlement = "failed"',
        "test_save_cancelled_refunds_before_propagating",
    ),
    (REFRESH, 'if calls["calls"] and not calls["fallbacks"]:', "if True:", SAVE + "[cached]"),
    (
        REFRESH,
        "if ANGLE_BY_STRUCTURE.get(item.structure_id) != item.angle:",
        "if False:",
        "test_reject_unrelated_hook_without_charging",
    ),
    (
        REFRESH,
        "if not refs or not set(refs) <= allowed:",
        "if not refs:",
        "test_reject_unrelated_hook_without_charging",
    ),
    (
        REFRESH,
        '"reason": reason,',
        '"reason": item.reason,',
        "test_same_line_cannot_borrow_another_concepts_evidence_or_reason",
    ),
    (
        REFRESH,
        "not campaigns._own_entry(entry)",
        "False",
        "test_refresh_uses_only_current_linked_counts_and_accepted_seller_facts",
    ),
    (
        REFRESH,
        "for row in (prior, current):",
        "for row in (current,):",
        BIWEEKLY + "::test_both_weeks_keep_their_own_dates_for_each_watched_site",
    ),
    (
        REFRESH,
        'or prior.get("source") != "auto"',
        "or False",
        BIWEEKLY + "::test_dedup_and_reject_private_unselected_invalid_or_stale_diffs",
    ),
    (
        CRON,
        "and watchlist_store.confirmed_auto_save(saved, len(rows))",
        "and True",
        WATCHLIST + "::test_pause_during_crawl_or_unconfirmed_save_blocks_billing",
    ),
    (
        CRON,
        'site["url"] in keep_urls',
        "True",
        WATCHLIST + "::test_deselected_sites_cannot_trigger_refresh_for_new_seller_evidence",
    ),
]


def main() -> None:
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    python = next(
        (
            str(path)
            for path in (root / ".venv/bin/python", Path.home() / "meta-smb-gtm/.venv/bin/python")
            if path.is_file()
        ),
        sys.executable,
    )
    with TemporaryDirectory(prefix="muse-paid-refresh-") as temp:
        copy = Path(temp)
        for directory in ("src", "tests", "data/playbooks"):
            shutil.copytree(
                root / directory,
                copy / directory,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "node_modules"),
            )
        shutil.copyfile(root / "pyproject.toml", copy / "pyproject.toml")
        # Do not inherit credentials. The synthetic RPCs and in-process HTTP tests need no network.
        env = {"PATH": os.environ.get("PATH", ""), "HOME": temp, "DEMO_MODE": "true"}
        (copy / "conftest.py").write_text(
            "import sys\n"
            "def offline(event, args):\n"
            "    if event in ('socket.connect', 'socket.getaddrinfo', 'socket.sendto'):\n"
            "        raise RuntimeError('Network access forbidden in mutation tests')\n"
            "sys.addaudithook(offline)\n"
        )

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
                timeout=90,
                check=False,
            )

        baseline = run(
            TEST, BIWEEKLY, *sorted({case[-1] for case in CASES if case[-1].startswith(WATCHLIST)})
        )
        if baseline.returncode or "skipped" in baseline.stdout:
            raise SystemExit(baseline.stdout[-1800:])
        print("Baseline", baseline.stdout.splitlines()[-1], flush=True)
        for name, old, new, test in CASES:
            path = copy / name
            original = path.read_text()
            if original.count(old) != 1:
                raise SystemExit(f"Expected one occurrence of {old!r} in {name}")
            node = test if "::" in test else f"{TEST}::{test}"
            try:
                path.write_text(original.replace(old, new))
                result = run(node)
            finally:
                path.write_text(original)
            if (
                result.returncode != 1
                or f"FAILED {node}" not in result.stdout
                or not re.search(r"^E\s+(?:AssertionError|assert )", result.stdout, re.MULTILINE)
            ):
                raise SystemExit(f"Review {old!r} -> {new!r}\n{result.stdout[-1400:]}")
            print("Caught", old.splitlines()[0], "->", new.splitlines()[0], flush=True)
        print(f"Caught {len(CASES)}/{len(CASES)} mutations")


if __name__ == "__main__":
    main()
