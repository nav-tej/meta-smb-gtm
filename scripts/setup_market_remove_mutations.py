"""Run targeted mutations for Setup Market removal against an isolated copy of the checkout."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

# (label, file, old text, replacement)
CASES: list[tuple[str, str, str, str]] = [
    (
        "onNotMe: skip removeMarketCompetitors for saved sites",
        "src/api/static/welcome.js",
        "                  if (isVerifiedUser(currentUser) && site._watchSaved && siteUrl) {",
        "                  if (false && site._watchSaved && siteUrl) {",
    ),
    (
        "watchInput: clobber _watchSaved on uncheck",
        "src/api/static/welcome.js",
        """            watchInput.addEventListener('change', () => {
              site._watch = watchInput.checked;
            });""",
        """            watchInput.addEventListener('change', () => {
              site._watch = watchInput.checked;
              site._watchSaved = false;
            });""",
    ),
    (
        "Continue: skip removing unchecked saved sites",
        "src/api/static/welcome.js",
        "        if (toRemove.length) {",
        "        if (false && toRemove.length) {",
    ),
    (
        "reload: skip hydrateSimilarWatchFlags",
        "src/api/static/welcome.js",
        """      const savedKeys = savedMarketWatchKeys();
      const hasPriorChoice = Boolean(
        state.market_watchlist_synced || state.completed_at || savedKeys.size > 0
      );""",
        """      const savedKeys = new Set();
      const hasPriorChoice = false;""",
    ),
    (
        "reload: re-check removed sites after prior choice",
        "src/api/static/welcome.js",
        "          site._watch = hasPriorChoice ? isSaved : site.verified !== false;",
        "          site._watch = isSaved ? true : site.verified !== false;",
    ),
    (
        "onNotMe error: dismiss card even when removal fails",
        "src/api/static/welcome.js",
        """                    if (!res.ok) {
                      if (notMeBtn) {
                        notMeBtn.disabled = false;
                        notMeBtn.textContent = 'Not similar';
                      }
                      if (errEl) {
                        errEl.textContent =
                          res.detail ||
                          `Could not remove ${site.name || site.domain || 'that site'} right now.`;
                        errEl.hidden = false;
                      }
                      return;
                    }""",
        """                    if (!res.ok) {
                      if (errEl) {
                        errEl.textContent =
                          res.detail ||
                          `Could not remove ${site.name || site.domain || 'that site'} right now.`;
                        errEl.hidden = false;
                      }
                    }""",
    ),
]


def _run_pytest(python: str, work: Path) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "NO_PROXY": "127.0.0.1,localhost",
        "PYTHONDONTWRITEBYTECODE": "1",
        "DEMO_MODE": "true",
    }
    return subprocess.run(
        [
            python,
            "-B",
            "-m",
            "pytest",
            "-p",
            "no:cacheprovider",
            "-q",
            "tests/test_setup_market_remove_e2e.py",
        ],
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
    with TemporaryDirectory(prefix="muse-mkt-rm-mut-") as tmp:
        work = Path(tmp) / "repo"
        shutil.copytree(
            root,
            work,
            ignore=shutil.ignore_patterns(
                ".git", ".venv", "__pycache__", ".pytest_cache", "node_modules"
            ),
        )
        base = _run_pytest(python, work)
        if base.returncode != 0:
            print(f"Baseline failed:\n{base.stdout}\n{base.stderr}")
            sys.exit(1)
        print(f"Baseline: {base.stdout.strip().splitlines()[-1]}")

        caught = 0
        for label, rel, old, new in CASES:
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
                res = _run_pytest(python, work)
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
