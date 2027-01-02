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
        'title_observed=raw_offer.get("title_observed") is True',
        "title_observed=True",
        "tests/test_market_and_destinations.py",
    ),
    (
        "src/services/campaigns.py",
        'reading=_text(raw_offer.get("reading"), 240) or None',
        "reading=None",
        "tests/test_market_and_destinations.py",
    ),
    (
        "src/services/campaigns.py",
        'add("reading", bullet.get("text")',
        'add("fact", bullet.get("text")',
        "tests/test_real_draft_words.py",
    ),
    (
        "src/services/research_posts.py",
        "angle=slot.angle,",
        "angle=None,",
        "tests/test_research_run_step_b.py::test_call2_excludes_dismissed_cards_uses_step1_photos_and_lineage_tags",
    ),
    (
        "src/services/research_posts.py",
        'hook_source="suggestion" if (raw_opening or hook != fallback) else None,',
        "hook_source=None,",
        "tests/test_research_run_step_b.py::test_call2_excludes_dismissed_cards_uses_step1_photos_and_lineage_tags",
    ),
    (
        "src/api/voice.py",
        "_collect_workspace_posts(doc, feedback.draft_kind)",
        "_collect_workspace_posts(doc)",
        "tests/test_voice_fit_and_feedback.py",
    ),
    (
        "src/api/voice.py",
        "doc = _record_voice_learning(doc, body, now)",
        "doc = doc",
        "tests/test_voice_fit_and_feedback.py",
    ),
    (
        "src/services/growth_memory.py",
        'if vote.draft_id not in index["draft_ids"]:',
        "if False:",
        "tests/test_voice_fit_and_feedback.py",
    ),
    (
        "src/api/static/today.js",
        'hook_source: new Set(["ask",',
        'hook_source: new Set(["any",',
        "tests/test_analytics_and_home_exp_e2e.py::test_only_reviewed_playbook_labels_reach_draft_analytics",
    ),
    (
        "src/services/growth_memory.py",
        "dict.fromkeys([*evidence, *existing.evidence])",
        "dict.fromkeys([*existing.evidence, *evidence])",
        "tests/test_growth_memory.py",
    ),
    (
        "src/services/growth_memory.py",
        'and _evidence_fits_kind("experiment", exp.evidence, index)',
        "and True",
        "tests/test_growth_memory.py",
    ),
    (
        "src/services/growth_memory.py",
        "if _is_voice_vote(item):",
        "if False:",
        "tests/test_growth_memory.py",
    ),
    (
        "src/services/growth_memory.py",
        'item.kind == "voice" and _norm(item.text) in _FEEDBACK_TEXTS',
        "False",
        "tests/test_voice_fit_and_feedback.py",
    ),
    (
        "src/services/growth_memory.py",
        "or norm_text in _FEEDBACK_TEXTS:",
        ":",
        "tests/test_voice_fit_and_feedback.py",
    ),
    # January 1 setup and watched-site regressions
    (
        "src/services/research_posts.py",
        "_without_unsupported_promises(offer_title, checks.statement_text)",
        "offer_title",
        "tests/test_call2_answers.py",
    ),
    (
        "src/services/post_suggestions.py",
        "for sentence in draft_variety.split_line_sentences(text):",
        "for sentence in _sentences(text):",
        "tests/test_call2_answers.py",
    ),
    (
        "src/services/research_posts.py",
        '[payload["business_name"], *statements],',
        '[payload["business_name"], *offer_bullets, *statements],',
        "tests/test_call2_answers.py",
    ),
    (
        "src/services/post_suggestions.py",
        "if normalized_offer_name(title) == offer:",
        "if _key(title) == _key(offer):",
        "tests/test_call2_answers.py",
    ),
    (
        "src/services/research_posts.py",
        "if not post_suggestions.unsupported_absolute(text, statements):",
        "if True:",
        "tests/test_call2_answers.py",
    ),
    (
        "src/services/research_posts.py",
        "zip(slots, raw_out.drafts, strict=False)",
        "zip(slots, raw_out.drafts + [raw_out.drafts[-1]] * 2, strict=False)",
        "tests/test_call2_answers.py",
    ),
    (
        "src/services/post_suggestions.py",
        "if unsupported_absolute(text, checks.statement_text) or _claimed(",
        "if _claimed(",
        "tests/test_post_suggestions.py",
    ),
    (
        "src/services/post_suggestions.py",
        'and not unsupported_absolute(_clean(item["text"], LINE_MAX), statements)',
        "and True",
        "tests/test_real_draft_words.py",
    ),
    (
        "src/services/campaigns.py",
        "and not post_suggestions.unsupported_absolute(line.text, statements)",
        "and True",
        "tests/test_real_draft_words.py",
    ),
    (
        "src/services/growth_memory_refresh.py",
        "statement_facts=post_suggestions.statement_facts(entries, offer_title=cmp.offer_ref),",
        "statement_facts=None,",
        "tests/test_growth_memory_refresh.py",
    ),
    (
        "src/services/growth_memory.py",
        "angle = _setup_angle(draft, cell_id)",
        "angle = ANGLE_BY_STRUCTURE.get(draft['structure_id'], '')",
        "tests/test_growth_memory_p1_wiring.py",
    ),
    (
        "src/services/growth_memory.py",
        'if draft.get("angle") == reviewed:',
        "if True:",
        "tests/test_growth_memory_p1_wiring.py",
    ),
    (
        "src/services/growth_memory.py",
        'and draft.get("channel") == cell.channel',
        "and True",
        "tests/test_growth_memory_p1_wiring.py",
    ),
    (
        "src/services/campaigns.py",
        "site = sites_by_url.get(key) if key else None",
        "site = None",
        "tests/test_watched_site_evidence.py",
    ),
    (
        "src/services/saved_competitors.py",
        'aliases = {watched_site_key(k) for k in keys} - {""}',
        "aliases = set()",
        "tests/test_watched_site_evidence.py",
    ),
    (
        "src/services/competitor_checks.py",
        'if port is not None and port != (443 if parts.scheme == "https" else 80):',
        "if False:",
        "tests/test_watched_site_evidence.py",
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
