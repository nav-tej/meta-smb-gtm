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
        "src/services/campaigns.py",
        "return channel_choice(document, audience_id).channel",
        'return "instagram"',
        "tests/test_real_drafts.py",
    ),
    (
        "src/services/campaigns.py",
        "channel_guess=choice.guess",
        "channel_guess=False",
        "tests/test_real_drafts.py",
    ),
    (
        "src/services/campaigns.py",
        '"generated": {"hook": hook',
        '"generated": {"hook": ""',
        "tests/test_real_drafts.py",
    ),
    (
        "src/services/campaigns.py",
        'updated["edited_share"] = edited_share(_post_words(generated), _post_words(updated))',
        'updated["edited_share"] = 0.0',
        "tests/test_real_drafts.py",
    ),
    (
        "src/services/campaigns.py",
        'updated.pop("skip_reason", None)',
        "pass",
        "tests/test_real_drafts.py",
    ),
    (
        "src/services/draft_angles.py",
        "len(self.positives), -self.last",
        "0, -self.last",
        "tests/test_draft_angles.py",
    ),
    (
        "src/services/draft_angles.py",
        "0.6 < share <= 1",
        "0.6 <= share <= 1",
        "tests/test_draft_angles.py",
    ),
    ("src/services/draft_angles.py", "if s.id != last", "if True", "tests/test_draft_angles.py"),
    ("src/services/draft_angles.py", "count > 0:", "count >= 0:", "tests/test_draft_angles.py"),
    (
        "src/services/draft_angles.py",
        'if post.get("skip_reason") in ("not_true", "not_my_voice"):',
        "if False:",
        "tests/test_draft_angles.py",
    ),
    (
        "src/services/campaigns.py",
        "not _repeats(line.text, taken)",
        "True",
        "tests/test_server_followups.py",
    ),
    (
        "src/services/campaigns.py",
        'p.get("offer_ref") in names',
        'p.get("offer_ref") == offer',
        "tests/test_real_draft_words.py",
    ),
    (
        "src/services/campaigns.py",
        "if _safe_own(line)]",
        "if True]",
        "tests/test_real_draft_words.py",
    ),
    (
        "src/services/campaigns.py",
        "and not _repeats(text, taken)",
        "and True",
        "tests/test_real_draft_words.py",
    ),
    (
        "src/services/campaigns.py",
        '"inspired_by_competitor": any(',
        '"inspired_by_competitor": False and any(',
        "tests/test_real_draft_words.py",
    ),
    (
        "src/services/campaigns.py",
        "item = suggested.get(step)",
        "item = None",
        "tests/test_real_draft_words.py",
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
