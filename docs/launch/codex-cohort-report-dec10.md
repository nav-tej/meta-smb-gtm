# Brief (Codex): the cohort report (Dec 10)

Coordinator: Claude. This is the second Codex task Nav listed while away (Dec 10 to 21): the
measurement step in [Codex's 30-day plan](CODEX_EFFICACY_GROWTH_DEC09.md) that comes after the
event audit ([EVENT_AUDIT_DEC09.md](EVENT_AUDIT_DEC09.md), released in PR #47).

- **Branch:** `codex/cohort-report-dec10`, already checked out in your worktree.
- **One PR** into `claude/ux-gap-ad-loop-nov17`. Your sandbox has no network, so commit
  everything and Claude pushes the branch and opens the PR.

## Build `scripts/cohort_report.py`

A read-only report of weekly sign-up cohorts. It is built and tested offline here, and later run
by Nav with keys typed into the shell, the way `scripts/creator_test_report.py` runs (reuse its
readers and safety rules; don't duplicate them).

**For each ISO week of account creation, aggregate counts only:**
- signed up;
- finished setup (`onboarding.completed_at`);
- first post published (a first or past post marked `posted`);
- a useful week-2 return (the kit's definition in
  [CREATOR_TEST_KIT_DEC09.md](CREATOR_TEST_KIT_DEC09.md), section 4, Day 14);
- checkout started;
- settled payment (from the server billing events, which now carry `app`).

**Rules for the numbers:**
- A cohort's week-2 figure is `NOT YET` until 14 days after the cohort's last day. Unknown is
  never zero.
- Every PostHog query filters `app = 'muse-growth-studio'` and uses the event names and meanings
  in `EVENT_AUDIT_DEC09.md`. Note the four misfires that audit left.
- Exclude sample-workspace events (`workspace = 'sample'`), and any account in an operator list
  passed by flag (Nav's own accounts).

**Output:** CSV and a short Markdown summary, written only to a path given by `--out` that must
be outside every Git checkout (refuse otherwise). No emails, names or ids in the output: counts
per cohort only. Cohorts under 5 accounts print `<5`.

## Tests

`tests/test_cohort_report.py` uses synthetic fixtures only, with no network. It covers:
- the cohort week math;
- NOT YET;
- the app and sample filters;
- the operator exclusion;
- the `<5` suppression;
- refusing an `--out` inside a checkout;
- the fixed query text (no string building from input).

**Mutations** (each must fail a test):
- M1, drop the app filter;
- M2, count sample events;
- M3, print small cohorts;
- M4, allow `--out` inside the repo;
- M5, report week 2 before the window matures.

Your sandbox keeps `.git` read-only, so you can't commit before mutating. List the mutations and
the test each one should fail, and Claude runs them after committing your work.

## Rules

- **Writes:** only inside your worktree.
- **Python:** `/Users/nav/meta-smb-gtm/.venv/bin/python` with
  `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= YOUTUBE_API_KEY=`.
- **Lint:** `ruff check .` and `ruff format --check .` must pass. Run your tests and
  `tests/test_creator_test_report.py`.
- **Never:** query PostHog or Supabase from here; read `.env` files; add secrets or personal
  data (the repo is public).

## Report

Write `docs/launch/CODEX_COHORT_REPORT_DEC10.md` with what changed, the tests you ran, the
mutation list, and anything unfinished. Your final answer repeats it briefly.
