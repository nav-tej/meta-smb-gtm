"""Run targeted mutations for Profile per-site removal and watched-site draft evidence."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

# (label, file, old text, replacement, test target)
CASES: list[tuple[str, str, str, str, str]] = [
    (
        "saved_competitors: keep legacy competitor_checks on remove",
        "src/services/saved_competitors.py",
        """        if isinstance(prefs.get("competitor_checks"), dict):
            prefs["competitor_checks"] = _without_check_entries(
                prefs.get("competitor_checks"), keys
            )""",
        """        if False and isinstance(prefs.get("competitor_checks"), dict):
            prefs["competitor_checks"] = _without_check_entries(
                prefs.get("competitor_checks"), keys
            )""",
        "tests/test_profile_remove_and_evidence.py",
    ),
    (
        "campaigns: drop watched-site URL fallback in _competitors",
        "src/services/campaigns.py",
        """    for key, watched in _watched_sites_by_url(document).items():
        sites_by_url.setdefault(key, watched)""",
        """    for key, watched in {}.items():
        sites_by_url.setdefault(key, watched)""",
        "tests/test_profile_remove_and_evidence.py",
    ),
    (
        "campaigns: include unselected watched sites in _watched_sites_by_url",
        "src/services/campaigns.py",
        """            if entry.get("selected") is False:
                continue""",
        """            if False and entry.get("selected") is False:
                continue""",
        "tests/test_profile_remove_and_evidence.py",
    ),
    (
        "campaigns: skip deduplication in _competitors",
        "src/services/campaigns.py",
        """        if dedupe_key in seen:
            continue""",
        """        if False and dedupe_key in seen:
            continue""",
        "tests/test_profile_remove_and_evidence.py",
    ),
    (
        "profile.js: omit per-site Remove button",
        "src/api/static/profile.js",
        "      actions.appendChild(removeBtn);",
        "      // mutation: omit per-site Remove button",
        "tests/test_profile_remove_and_evidence_e2e.py",
    ),
    (
        "profile.js: drop account-switch guard in removeCompetitors",
        "src/api/static/profile.js",
        """      const data = await resp.json().catch(() => ({}));
      if (!current()) return { ok: false, stale: true };""",
        """      const data = await resp.json().catch(() => ({}));
      if (false && !current()) return { ok: false, stale: true };""",
        "tests/test_profile_remove_and_evidence_e2e.py",
    ),
    (
        "profile.js: leave Remove button disabled after error",
        "src/api/static/profile.js",
        """          removeBtn.disabled = false;
          removeBtn.textContent = 'Remove';""",
        """          removeBtn.disabled = true;
          removeBtn.textContent = 'Removing...';""",
        "tests/test_profile_remove_and_evidence_e2e.py",
    ),
]


def _run_pytest(python: str, work: Path, target: str) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "NO_PROXY": "127.0.0.1,localhost",
        "PYTHONDONTWRITEBYTECODE": "1",
        "DEMO_MODE": "true",
    }
    return subprocess.run(
        [python, "-B", "-m", "pytest", "-p", "no:cacheprovider", "-q", target],
        cwd=work,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )


def main() -> None:
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    python = next(
        (
            str(p)
            for p in (
                root / ".venv/bin/python",
                Path("/Users/nav/meta-smb-gtm/.venv/bin/python"),
                Path(sys.executable),
            )
            if p.exists()
        ),
        sys.executable,
    )
    with TemporaryDirectory(prefix="muse-prof-rm-mut-") as tmp:
        work = Path(tmp) / "repo"
        shutil.copytree(
            root,
            work,
            ignore=shutil.ignore_patterns(
                ".git", ".venv", "__pycache__", ".pytest_cache", "node_modules"
            ),
        )
        for base_target in (
            "tests/test_profile_remove_and_evidence.py",
            "tests/test_profile_remove_and_evidence_e2e.py",
        ):
            base = _run_pytest(python, work, base_target)
            if base.returncode != 0:
                print(f"Baseline failed on {base_target}:\n{base.stdout}\n{base.stderr}")
                sys.exit(1)
            print(f"Baseline {base_target}: {base.stdout.strip().splitlines()[-1]}")

        caught = 0
        for label, rel, old, new, target in CASES:
            path = work / rel
            original = path.read_text(encoding="utf-8")
            if original.count(old) != 1:
                print(
                    f"MUTATION SETUP ERROR ({label}): "
                    f"expected 1 match in {rel}, got {original.count(old)}"
                )
                sys.exit(1)
            path.write_text(original.replace(old, new, 1), encoding="utf-8")
            try:
                res = _run_pytest(python, work, target)
            finally:
                path.write_text(original, encoding="utf-8")
            if res.returncode != 0:
                caught += 1
                print(f"CAUGHT: {label}")
            else:
                print(f"MISSED: {label}")
                sys.exit(1)
        print(f"Caught {caught}/{len(CASES)} mutations")


if __name__ == "__main__":
    main()
