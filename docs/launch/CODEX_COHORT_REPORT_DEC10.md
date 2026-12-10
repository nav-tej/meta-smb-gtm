# Cohort report — Dec 10

## Changed

- Added `scripts/cohort_report.py`, a read-only weekly signup cohort report. It reuses the creator scorecard's Supabase GET reader, credential validation, timestamp parser and outside-checkout path guard. It requires `--start`, `--end` and an `--out` prefix; optional `--operators` is a private file of account UUIDs, one per line. It writes `<prefix>.csv` and `<prefix>.md` with mode 0600 and refuses existing files.
- Counts distinct accounts for signup, completed onboarding, a first or past post marked posted, useful week-2 return, checkout start and paid invoice. Week 2 uses days 7–14 after the earliest first-post delivery timestamp. A second marked post or a saved result linked to an owned post qualifies. An immature cohort prints `NOT YET`; a cohort with fewer than five accounts prints `<5` for every count. Operator accounts and sample workspaces/events are excluded. The output contains only week labels and counts.
- The one fixed PostHog query selects only the three audited events needed here (`post_marked_posted`, `checkout_started`, `subscription_paid`), filters `app = 'muse-growth-studio'` and removes sample events. Its text never incorporates CLI input or account data. An incomplete result fails the run instead of yielding a partial report.
- Copies, downloads, email opens and page views do not prove a reviewed export, so they do not qualify for useful return. A paid invoice does not establish that it was never later refunded; the report says so.

## Tests

- `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= YOUTUBE_API_KEY= /Users/nav/meta-smb-gtm/.venv/bin/python -m pytest -q tests/test_cohort_report.py tests/test_creator_test_report.py` — 63 passed.
- `/Users/nav/meta-smb-gtm/.venv/bin/ruff check .` — passed.
- `/Users/nav/meta-smb-gtm/.venv/bin/ruff format --check .` — passed.
- Direct `python scripts/cohort_report.py --help` — passed.

All fixtures are synthetic. No PostHog or Supabase request was made.

## Mutation handoff

Claude should run each mutation after committing the branch, then restore it:

| Mutation | Change | Test expected to fail |
|---|---|---|
| M1 | Remove `properties.app = 'muse-growth-studio'` from `EVENT_QUERY` | `test_fixed_query_app_and_sample_filters` |
| M2 | Remove sample filtering from the query and Python aggregation | `test_fixed_query_app_and_sample_filters` and `test_sample_and_operator_exclusions_and_small_cohort` |
| M3 | Return the integer from `safe_count` for cohorts under five | `test_sample_and_operator_exclusions_and_small_cohort` |
| M4 | Allow `--out` in a Git checkout | `test_cli_writes_only_outside_checkout` and `test_output_path_refuses_checkout_and_symlink` |
| M5 | Mark week 2 mature before `week + 21 days` | `test_week2_not_yet_until_last_day_plus_fourteen` |

## Unfinished

- No live cohort was queried; Nav must supply private credentials and any operator exclusion file outside the checkout. The fixed PostHog query refuses results over 10,000 rows; if that cap is reached, the query needs a reviewed pagination design before a live report can run.
- Mutations are listed for Claude but were not run here because this work is left uncommitted in the headless sandbox.
