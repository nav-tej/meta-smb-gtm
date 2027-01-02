"""Run targeted mutations for remove-site UI against an isolated, offline copy of the checkout."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

# (label, file, old text, replacement, pytest target)
CASES: list[tuple[str, str, str, str, str]] = [
    (
        "profile: merge shops with differently capitalized paths",
        "src/api/static/profile.js",
        " + parsed.pathname.replace(",
        " + parsed.pathname.toLowerCase().replace(",
        "tests/test_remove_site_ui_e2e.py::test_profile_remove_site_flows_e2e",
    ),
    (
        "welcome: remove every shop at a path regardless of query",
        "src/api/static/welcome.js",
        " + parsed.search;",
        ";",
        "tests/test_remove_site_ui_e2e.py::test_setup_market_revisit_remove_site_e2e",
    ),
    (
        "profile: omit publishWorkspaceVersion after remove",
        "src/api/static/profile.js",
        """        if (data.version) {
          publishWorkspaceVersion(
            data.version,
            { competitorEntries: competitorEntriesForVersion(workspaceDoc) },
            ownerAtStart
          );
        }""",
        """        if (false && data.version) {
          publishWorkspaceVersion(
            data.version,
            { competitorEntries: competitorEntriesForVersion(workspaceDoc) },
            ownerAtStart
          );
        }""",
        "tests/test_remove_site_ui_e2e.py::test_profile_remove_site_flows_e2e",
    ),
    (
        "profile: drop 409 retry after fresh workspace read",
        "src/api/static/profile.js",
        """        if (!isCurrent()) return { ok: false, stale: true };
        if (resp.status === 409 && attempt === 0) {""",
        """        if (!isCurrent()) return { ok: false, stale: true };
        if (false && resp.status === 409 && attempt === 0) {""",
        "tests/test_remove_site_ui_e2e.py::test_profile_remove_site_flows_e2e",
    ),
    (
        "profile: skip mid-request owner and mode switch guard",
        "src/api/static/profile.js",
        """        const data = await resp.json().catch(() => ({}));
        if (!isCurrent()) return { ok: false, stale: true };
        if (resp.status === 409 && attempt === 0) {""",
        """        const data = await resp.json().catch(() => ({}));
        if (resp.status === 409 && attempt === 0) {""",
        "tests/test_remove_site_ui_e2e.py::test_profile_remove_site_flows_e2e",
    ),
    (
        "profile: render Remove button as filled primary button",
        "src/api/static/profile.js",
        "class: 'pf-btn pf-btn-quiet pf-btn-sm pf-comp-remove-btn',",
        "class: 'pf-btn pf-btn-primary pf-btn-sm pf-comp-remove-btn',",
        "tests/test_remove_site_ui_e2e.py::test_profile_remove_site_flows_e2e",
    ),
    (
        "profile: omit site name from Remove button accessible label",
        "src/api/static/profile.js",
        "'aria-label': `Remove ${siteName}`,",
        "'aria-label': 'Remove',",
        "tests/test_remove_site_ui_e2e.py::test_profile_remove_site_flows_e2e",
    ),
    (
        "welcome: skip POST /competitors/saved/remove on Market revisit",
        "src/api/static/welcome.js",
        "        if (toRemove.length) {",
        "        if (false && toRemove.length) {",
        "tests/test_remove_site_ui_e2e.py::test_setup_market_revisit_remove_site_e2e",
    ),
    (
        "welcome: send remove even for never-saved dismissed sites",
        "src/api/static/welcome.js",
        """      const toRemove = allSimilar.filter(
        (site) =>
          site &&
          site._watchSaved === true &&
          (site._dismissed === true || site._watch !== true) &&
          safeHttpHref(site.url)
      );""",
        """      const toRemove = allSimilar.filter(
        (site) =>
          site &&
          (site._dismissed === true || site._watch !== true) &&
          safeHttpHref(site.url)
      );""",
        "tests/test_remove_site_ui_e2e.py::test_setup_market_revisit_remove_site_e2e",
    ),
    (
        "welcome: clear _watchSaved when unticking Watch for changes",
        "src/api/static/welcome.js",
        """            watchInput.addEventListener('change', () => {
              site._watch = watchInput.checked;
            });""",
        """            watchInput.addEventListener('change', () => {
              site._watch = watchInput.checked;
              site._watchSaved = false;
            });""",
        "tests/test_remove_site_ui_e2e.py::test_setup_market_revisit_remove_site_e2e",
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
        NO_PROXY="127.0.0.1,localhost",
    )

    with TemporaryDirectory(prefix="muse-remove-site-ui-mut-") as temp:
        copy = Path(temp)
        for directory in ("src", "scripts", "tests"):
            shutil.copytree(
                root / directory,
                copy / directory,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "node_modules"),
            )
        if (root / "data" / "samples").is_dir():
            shutil.copytree(root / "data" / "samples", copy / "data" / "samples")
        shutil.copyfile(root / "pyproject.toml", copy / "pyproject.toml")

        def run_pytest(target: str) -> subprocess.CompletedProcess[str]:
            cmd = [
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
            return subprocess.run(
                cmd,
                cwd=copy,
                env=env,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=180,
                check=False,
            )

        base = run_pytest("tests/test_remove_site_ui_e2e.py")
        if base.returncode != 0 or "skipped" in base.stdout:
            raise SystemExit(f"Baseline failed:\n{base.stdout[-1800:]}")
        print("Baseline:", base.stdout.splitlines()[-1], flush=True)

        for label, rel_path, old, new, target in CASES:
            path = copy / rel_path
            original = path.read_text(encoding="utf-8")
            if original.count(old) != 1:
                raise SystemExit(f"Expected exactly 1 occurrence for {label!r} in {rel_path}")
            try:
                path.write_text(original.replace(old, new, 1), encoding="utf-8")
                result = run_pytest(target)
            finally:
                path.write_text(original, encoding="utf-8")
            if result.returncode == 0:
                raise SystemExit(f"UNCAUGHT mutation: {label}\n{result.stdout[-1400:]}")
            if "FAILED tests/" not in result.stdout:
                raise SystemExit(f"Unexpected pytest failure for {label}:\n{result.stdout[-1400:]}")
            print(f"CAUGHT: {label}", flush=True)

        print(f"Caught {len(CASES)}/{len(CASES)} mutations", flush=True)


if __name__ == "__main__":
    main()
