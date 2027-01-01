"""Run targeted mutations for draft-variety checks against an isolated, offline copy."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

# (label, relative path, original snippet, mutated snippet, pytest target)
CASES: list[tuple[str, str, str, str, str]] = [
    (
        "slot shape: reuse slot 1 shape for third draft on two-structure cells",
        "src/services/research_posts.py",
        """        StructureSlot(
            structure=structs[0],
            structure_name=third.label,
            angle=third.angle,
            opening_move=third.opening_move,
            steps=third.steps,
        ),""",
        """        StructureSlot(
            structure=structs[0],
            structure_name=structs[0].name,
            angle=ANGLE_BY_STRUCTURE.get(structs[0].id) or "client_problem",
            opening_move=structs[0].steps[0],
            steps=tuple(structs[0].steps),
        ),""",
        "tests/test_research_posts_variety.py",
    ),
    (
        "structure_id rule: accept any valid cell structure_id instead of slot match",
        "src/services/research_posts.py",
        """        chosen_sid = (
            raw_item.structure_id
            if raw_item.structure_id == slot.structure.id
            else slot.structure.id
        )""",
        """        chosen_sid = (
            raw_item.structure_id
            if raw_item.structure_id in struct_by_id
            else slot.structure.id
        )""",
        "tests/test_research_posts_variety.py",
    ),
    (
        "dedupe: skip cross-draft sentence deduplication",
        "src/services/research_posts.py",
        "    drafts = draft_variety.dedupe_draft_sentences(drafts)",
        "    drafts = list(drafts)",
        "tests/test_research_posts_variety.py",
    ),
    (
        "normalization: compare sentences without case, spacing or punctuation folding",
        "src/services/draft_variety.py",
        """def normalize_sentence(text: str) -> str:
    \"\"\"Normalize a sentence by case, spacing, and punctuation for duplicate checks.\"\"\"
    folded = unicodedata.normalize("NFKC", text).casefold()
    folded = re.sub(r"(?<=\\w)['\\u2019](?=\\w)", "", folded)
    return " ".join(re.findall(r"[^\\W_]+", folded))""",
        """def normalize_sentence(text: str) -> str:
    \"\"\"Normalize a sentence by case, spacing, and punctuation for duplicate checks.\"\"\"
    return text.strip()""",
        "tests/test_research_posts_variety.py",
    ),
    (
        "two-sentence floor: raise floor to three so two-sentence dedupe stops working",
        "src/services/draft_variety.py",
        "MIN_DRAFT_SENTENCES = 2",
        "MIN_DRAFT_SENTENCES = 3",
        "tests/test_research_posts_variety.py",
    ),
    (
        "two-sentence floor: keep draft without recording repeated_line",
        "src/services/draft_variety.py",
        """        if remaining_prose < MIN_DRAFT_SENTENCES:
            seen.update(draft_norms)
            output.append(draft.model_copy(update={"repeated_line": True}))
            continue""",
        """        if remaining_prose < MIN_DRAFT_SENTENCES:
            seen.update(draft_norms)
            output.append(draft)
            continue""",
        "tests/test_research_posts_variety.py",
    ),
    (
        "two-sentence floor: count hashtags as prose sentences and drop below two sentences",
        "src/services/draft_variety.py",
        """def _count_prose_sentences(blocks: list[list[list[str]]]) -> int:
    return sum(
        1
        for para in blocks
        for line in para
        for sent in line
        if sent.strip() and not is_hashtag_line(sent)
    )""",
        """def _count_prose_sentences(blocks: list[list[list[str]]]) -> int:
    return sum(
        1
        for para in blocks
        for line in para
        for sent in line
        if sent.strip()
    )""",
        "tests/test_research_posts_variety.py",
    ),
    (
        "fragment rule: do not drop fragment opening when next line is a full sentence",
        "src/services/draft_variety.py",
        """    if (
        next_sent is not None
        and is_full_sentence(next_sent)
        and len(next_sent) <= max_hook_len
        and _count_prose_sentences(remaining_blocks) >= 1
    ):""",
        """    if (
        next_sent is not None
        and False
        and len(next_sent) <= max_hook_len
        and _count_prose_sentences(remaining_blocks) >= 1
    ):""",
        "tests/test_research_posts_variety.py",
    ),
    (
        "fragment rule: weaken 4-word opening floor to 3 words",
        "src/services/draft_variety.py",
        "MIN_OPENING_WORDS = 4",
        "MIN_OPENING_WORDS = 3",
        "tests/test_research_posts_variety.py",
    ),
    (
        "fragment rule: skip closing punctuation check on openings",
        "src/services/draft_variety.py",
        "    return word_count(first) >= MIN_OPENING_WORDS and has_closing_punctuation(first)",
        "    return word_count(first) >= MIN_OPENING_WORDS",
        "tests/test_research_posts_variety.py",
    ),
    (
        "fragment rule: reject closing quote or bracket after sentence punctuation",
        "src/services/draft_variety.py",
        (
            "_CLOSING_PUNCT_RE = re.compile("
            'r"(?:(?<!\\.)\\.|[!?])[\\"\'\\u201d\\u2019)\\]\\}\\u00bb]*$")'
        ),
        '_CLOSING_PUNCT_RE = re.compile(r"(?:(?<!\\.)\\.|[!?])$")',
        "tests/test_research_posts_variety.py",
    ),
    (
        "quality check: emit repeated_line as hard failure instead of soft warning",
        "scripts/research_quality_check.py",
        """            add(
                f"{base}.repeated_line",
                repeated_text,
                "Draft kept a sentence repeated from an earlier draft",
                "soft",
            )""",
        """            add(
                f"{base}.repeated_line",
                repeated_text,
                "Draft kept a sentence repeated from an earlier draft",
                "hard",
            )""",
        "tests/test_research_posts_variety.py",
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

    with TemporaryDirectory(prefix="muse-draft-variety-mut-") as temp:
        copy = Path(temp)
        for directory in ("src", "scripts", "tests", "data"):
            shutil.copytree(
                root / directory,
                copy / directory,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "node_modules"),
            )
        shutil.copyfile(root / "pyproject.toml", copy / "pyproject.toml")

        def run_pytest(target: str) -> subprocess.CompletedProcess[str]:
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
                    target,
                ],
                cwd=copy,
                env=env,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=120,
                check=False,
            )

        baseline = run_pytest("tests/test_research_posts_variety.py")
        if baseline.returncode != 0 or "skipped" in baseline.stdout:
            raise SystemExit(f"Baseline failed:\n{baseline.stdout[-1800:]}")
        print("Baseline:", baseline.stdout.splitlines()[-1], flush=True)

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
                raise SystemExit(f"Unexpected failure for {label}:\n{result.stdout[-1400:]}")
            print(f"CAUGHT: {label}", flush=True)

        print(f"Caught {len(CASES)}/{len(CASES)} mutations", flush=True)


if __name__ == "__main__":
    main()
