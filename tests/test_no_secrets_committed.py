"""No live keys or private keys in tracked files.

The repository went private on Nov 29, 2026, which turned off GitHub's free secret scanning and
push protection (both work only on public repositories for personal accounts). This test runs in
the gate instead: it scans every tracked text file for the key shapes this app uses. Placeholder
values in tests (containing "placeholder", "test", "fake", "example" or "dummy") are allowed.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BINARY = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".pdf", ".woff", ".woff2", ".ttf"}
PLACEHOLDER = re.compile(r"placeholder|test|fake|example|dummy|fixture|xxxx", re.I)
NOT_B64 = r"(?<![A-Za-z0-9+/])"
END_B64 = r"(?![A-Za-z0-9+/=])"
PATTERNS = {
    "Stripe secret key": re.compile(r"\b[sr]k_live_[0-9A-Za-z]{20,}"),
    "Stripe webhook secret": re.compile(r"\bwhsec_[0-9A-Za-z]{24,}"),
    "Resend API key": re.compile(r"\bre_[0-9A-Za-z]{6,}_[0-9A-Za-z]{16,}"),
    "Google API key": re.compile(r"\bAIza[0-9A-Za-z_-]{35}"),
    "Meta access token": re.compile(NOT_B64 + r"EAA[0-9A-Za-z]{90,}" + END_B64),
    "Supabase secret key": re.compile(r"\bsb_secret_[0-9A-Za-z_-]{20,}"),
    "JWT (service role or session)": re.compile(
        r"\beyJhbGciOi[0-9A-Za-z_-]{10,}\.eyJ[0-9A-Za-z_-]{30,}\.[0-9A-Za-z_-]{20,}"
    ),
    "GitHub token": re.compile(r"\b(?:ghp_[0-9A-Za-z]{36}|github_pat_[0-9A-Za-z_]{60,})"),
    "Slack token": re.compile(r"\bxox[abpr]-[0-9A-Za-z-]{20,}"),
    "AWS access key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "Private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}


def _tracked_files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPO, capture_output=True, check=True
    ).stdout.decode()
    return [REPO / name for name in out.split("\0") if name]


def find_secrets(text: str) -> list[str]:
    """Kinds of key-shaped strings in `text`, skipping obvious placeholders."""
    found = []
    for kind, pattern in PATTERNS.items():
        for match in pattern.finditer(text):
            if not PLACEHOLDER.search(match.group(0)):
                found.append(kind)
    return found


def test_scanner_catches_each_kind_and_skips_placeholders() -> None:
    samples = {
        "Stripe secret key": "sk_live_" + "Ab3" * 10,
        "Stripe webhook secret": "whsec_" + "Qz9" * 10,
        "Resend API key": "re_Ab3Cd4_" + "Ef5Gh6" * 4,
        "Google API key": "AIza" + "B" * 35,
        "Meta access token": "token=EAA" + "Bq7" * 40 + "&",
        "GitHub token": "ghp_" + "K" * 36,
        # Built in pieces so this file never contains the header it scans for.
        "Private key": "-----BEGIN " + "PRIVATE KEY-----",
    }
    for kind, sample in samples.items():
        assert kind in find_secrets(sample), kind
    assert find_secrets("whsec_placeholder_for_tests_only_000000") == []
    assert find_secrets("def test_images_are_rejected_politely(): pass") == []
    # Base64 image data can contain "EAAA..." runs; those are not tokens.
    assert find_secrets("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk") == []


def test_no_secrets_in_tracked_files() -> None:
    hits = []
    for path in _tracked_files():
        if path.suffix.lower() in BINARY or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for kind in find_secrets(text):
            hits.append(f"{path.relative_to(REPO)}: {kind}")
    assert not hits, "Key-shaped strings in tracked files (values not shown):\n" + "\n".join(hits)


def test_no_env_files_tracked() -> None:
    names = [p.relative_to(REPO).as_posix() for p in _tracked_files()]
    env_files = [
        n for n in names if re.search(r"(^|/)\.env(\.|$)", n) and not n.endswith(".example")
    ]
    assert not env_files, env_files
