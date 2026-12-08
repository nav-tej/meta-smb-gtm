"""Guardrail: seller-facing pages use "we", never "Muse <verb>" (Dec 7 copy audit).

Scans every ``src/api/static/*.html`` and ``src/api/static/*.js`` (excluding ``legal/`` and
comments) and fails if "Muse" is followed by any actor verb outside the explicit allowlist
("Muse Growth Studio", model credits, and the creator.js photo-transmission disclosure).
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = REPO_ROOT / "src" / "api" / "static"

VERBS = (
    "can",
    "can't",
    "cannot",
    "could",
    "couldn't",
    "is",
    "checks",
    "reads",
    "finds",
    "prepares",
    "walks",
    "will",
    "did",
    "didn't",
    "does",
    "doesn't",
    "never",
    "understood",
    "returned",
    "finished",
    "took",
)

MUSE_VERB_RE = re.compile(
    r"\bMuse\s+(?:" + "|".join(re.escape(v) for v in VERBS) + r")\b",
    re.IGNORECASE,
)

# Explicit allowlist per docs/launch/antigravity-setup-loop-dec07.md (Part 5):
# - Product name ("Muse Growth Studio")
# - Model credits ("Muse Spark", "Muse Image", "Muse Vision")
# - Photo transmission note in creator.js (line 967)
ALLOWLIST_PATTERNS = (
    re.compile(r"\bMuse\s+Growth\s+Studio\b"),
    re.compile(r"\bMuse\s+(?:Spark|Image|Vision)\b"),
    re.compile(r"A live request sends it to Muse only when you choose to generate\."),
)


def _strip_comments(text: str, *, is_html: bool) -> str:
    """Remove HTML and JS comments while preserving line numbers."""

    def _keep_newlines(match: re.Match[str]) -> str:
        return "\n" * match.group(0).count("\n")

    cleaned = text
    if is_html:
        cleaned = re.sub(r"<!--.*?-->", _keep_newlines, cleaned, flags=re.DOTALL)

    # Strip JS block comments (/* ... */) and line comments (// ...) outside string literals.
    out: list[str] = []
    i = 0
    n = len(cleaned)
    in_quote: str | None = None
    while i < n:
        ch = cleaned[i]
        nxt = cleaned[i + 1] if i + 1 < n else ""
        if in_quote:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(nxt)
                i += 2
                continue
            if ch == in_quote or (ch == "\n" and in_quote in ("'", '"')):
                in_quote = None
            i += 1
            continue
        if ch in ("'", '"', "`"):
            in_quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "/" and nxt == "*":
            end = cleaned.find("*/", i + 2)
            if end == -1:
                end = n
            else:
                end += 2
            out.append("\n" * cleaned[i:end].count("\n"))
            i = end
            continue
        if ch == "/" and nxt == "/":
            # Avoid stripping URLs like https:// in HTML text
            prev = cleaned[i - 1] if i > 0 else ""
            if prev == ":":
                out.append(ch)
                i += 1
                continue
            end = cleaned.find("\n", i + 2)
            if end == -1:
                end = n
            i = end
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _line_is_allowlisted(line: str, match: re.Match[str]) -> bool:
    for pat in ALLOWLIST_PATTERNS:
        for am in pat.finditer(line):
            if am.start() <= match.start() and am.end() >= match.start():
                return True
            if "sends it to Muse only" in pat.pattern and pat.search(line):
                return True
    return False


def find_muse_verb_violations(static_dir: Path = STATIC_DIR) -> list[str]:
    violations: list[str] = []
    files = sorted(p for p in static_dir.iterdir() if p.is_file() and p.suffix in {".html", ".js"})
    for path in files:
        raw = path.read_text(encoding="utf-8")
        stripped = _strip_comments(raw, is_html=path.suffix == ".html")
        for lineno, line in enumerate(stripped.splitlines(), start=1):
            for match in MUSE_VERB_RE.finditer(line):
                if _line_is_allowlisted(line, match):
                    continue
                snippet = line.strip()[:120]
                violations.append(f"{path.name}:{lineno}: {match.group(0)!r} in {snippet!r}")
    return violations


def test_seller_copy_uses_we_not_muse_actor() -> None:
    """No seller-facing HTML or JS file under src/api/static/ uses 'Muse <verb>'."""
    violations = find_muse_verb_violations()
    assert not violations, (
        "Found 'Muse <verb>' in seller-facing static files (use 'we' or 'live AI' instead):\n"
        + "\n".join(violations)
    )
