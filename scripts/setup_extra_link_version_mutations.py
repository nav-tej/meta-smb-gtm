#!/usr/bin/env python3
"""Mutation checks for setup gap extra-link workspaceVersion sync and 409 reload notice."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WELCOME_JS = ROOT / "src/api/static/welcome.js"
TEST_FILE = "tests/test_setup_extra_link_version_e2e.py"

MUTATIONS: list[tuple[str, str, str]] = [
    (
        "extra-link: skip workspaceVersion advance when extraData is blocked",
        "if (ownerAtStart && Number.isFinite(nextVer) && nextVer > workspaceVersion) {",
        (
            "if (ownerAtStart && !extraData.blocked && "
            "Number.isFinite(nextVer) && nextVer > workspaceVersion) {"
        ),
    ),
    (
        "extra-link: omit expected_version on secondary /profile/scan",
        "expected_version: ownerAtStart && workspaceVersion ? workspaceVersion : undefined,",
        "expected_version: undefined,",
    ),
    (
        "extra-link: omit business_name on secondary /profile/scan",
        (
            "website_url: extraLink,\n"
            "                business_name: "
            "profileData?.business_name || state.business_name || '',"
        ),
        "website_url: extraLink,\n                business_name: '',",
    ),
    (
        "extra-link: drop merged cards from blocked extra link response",
        "cards: Array.isArray(extraData.cards) ? extraData.cards : profileData.cards,",
        "cards: profileData.cards,",
    ),
    (
        "extra-link: overwrite primary website_url with readable extra link",
        "website_url: prevUrl || extraData.website_url,",
        "website_url: extraData.website_url,",
    ),
    (
        "handleEntryAction: drop 409 inline reload notice",
        "'Your profile changed in another tab. We reloaded it; please apply your change again.';",
        "'';",
    ),
]


def _run_test() -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "NO_PROXY": "127.0.0.1,localhost"}
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", TEST_FILE],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def main() -> int:
    original = WELCOME_JS.read_text(encoding="utf-8")
    baseline = _run_test()
    if baseline.returncode != 0:
        print(f"BASELINE FAILED:\n{baseline.stdout}\n{baseline.stderr}", file=sys.stderr)
        return 1
    print(f"Baseline: {baseline.stdout.strip().splitlines()[-1]}")

    caught = 0
    try:
        for label, target, replacement in MUTATIONS:
            assert original.count(target) == 1, f"Anchor not unique for {label}: {target!r}"
            WELCOME_JS.write_text(original.replace(target, replacement, 1), encoding="utf-8")
            res = _run_test()
            if res.returncode != 0:
                print(f"CAUGHT: {label}")
                caught += 1
            else:
                print(f"MISSED: {label}", file=sys.stderr)
    finally:
        WELCOME_JS.write_text(original, encoding="utf-8")

    assert WELCOME_JS.read_text(encoding="utf-8") == original, "Restore mismatch!"
    post = _run_test()
    if post.returncode != 0:
        print(f"POST-RESTORE FAILED:\n{post.stdout}\n{post.stderr}", file=sys.stderr)
        return 1
    print(f"Caught {caught}/{len(MUTATIONS)} mutations")
    return 0 if caught == len(MUTATIONS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
