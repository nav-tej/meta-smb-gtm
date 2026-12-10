# Per-run setup draft IDs (Dec 10, Codex)

Implemented on `codex/per-run-draft-ids-dec10`, starting at `38c7573`. The implementation is
ready for coordinator review, but remains uncommitted because the sandbox denied Git's index
lock. Mutation validation is unfinished for the same reason, under the brief's commit-first rule.

## Changes

- Setup drafts use `setup-post-<slug>-<tag>-v<n>`, sharing one `secrets.token_hex(3)` tag per run.
  Tests can inject a six-character lowercase hex tag. Both campaign and Results ID patterns accept
  the IDs.
- The posts route stamps each returned and saved draft with `written_at`, exactly equal to that
  run's `posts_completed_at`.
- Before replacing the current drafts, the route retains outgoing drafts that are posted, have
  `posted_at`, or are named by a campaign or outcome. It prepends these to `past_posts`, preserves
  their fields, fills missing `written_at` from the outgoing run, deduplicates by ID, and caps
  history at 36. Unreferenced outgoing drafts are dropped.
- Campaigns read current posts followed by history, filtering unsafe IDs and keeping the first
  copy of each ID. Both explicit-ID and title-only outcome matching use each post's timestamp,
  falling back to the workspace timestamp for legacy drafts. Other campaign rules are unchanged.
- The creator scorecard includes retained publication evidence. It anchors week boundaries to the
  earliest retained delivery timestamp, so a later run does not hide a week-1 post or shift its
  week-2 result out of the reporting window. Outcomes still come from `document.outcomes`.
- Updated the campaign contract's upstream-change section and removed its follow-up note.
  Home and Create still read current `first_posts` only.

## Validation

All Python commands used `/Users/nav/meta-smb-gtm/.venv/bin/python` with
`DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= YOUTUBE_API_KEY=`.
No hosted services, paid model calls, real email, or external network were used.

- `/Users/nav/meta-smb-gtm/.venv/bin/ruff check .`: passed.
- `/Users/nav/meta-smb-gtm/.venv/bin/ruff format --check .`: passed, 560 files already formatted on the final check.
- `git diff --check`: passed.
- `python -m pytest tests/test_setup_per_run_draft_ids.py -q`: **15 passed**. The new tests
  start with each of the art, author and services campaign fixtures, adding an explicit
  publication and linked result to each. They cover shared/unique/injectable run tags, safe
  IDs, route persistence and exact timestamp stamping, all retention reasons, deduplication,
  ordering, the history cap, preservation of old results, title-only timestamp matching,
  legacy timestamp fallback, and scorecard publication/result windows after a rerun.

The complete related-file selection was run with `pytest -q`:

```text
tests/test_campaign_review_fixes.py
tests/test_campaigns.py
tests/test_creator_test_report.py
tests/test_market_and_destinations.py
tests/test_outcomes_server.py
tests/test_research_reload_dec06_e2e.py
tests/test_research_run_review.py
tests/test_research_run_step_a.py
tests/test_research_run_step_b.py
tests/test_research_run_step_c_e2e.py
tests/test_setup_daily_pool.py
tests/test_setup_demo_state_e2e.py
tests/test_setup_edit_and_offer_e2e.py
tests/test_setup_loop_e2e.py
tests/test_setup_per_run_draft_ids.py
tests/test_setup_run_ledger.py
tests/test_setup_runs_sql.py
tests/test_setup_scan_admission.py
tests/test_setup_smooth.py
tests/test_setup_smooth_e2e.py
tests/test_setup_v2_e2e.py
```

There are no existing `test_research_posts*.py` files; the posts implementation's existing tests
are in `test_research_run_step_b.py`. The selection includes the other research-run tests too.

Result: **195 passed, 3 skipped, 9 fixture errors** in 2.63 seconds. All nine errors were
`PermissionError: [Errno 1] Operation not permitted` at `socket.bind(("127.0.0.1", 0))`.
They affect the two research-reload browser tests, both step-C viewport cases, and the browser
flows in setup demo state, edit/offer, setup loop, smooth setup and setup v2. No assertions in
those browser flows ran. Three setup SQL cases initially skipped for missing PGlite configuration.

After the final source adjustments (early tag validation and defensive history parsing), the same
selection excluding filenames ending in `_e2e.py` was run with `pytest -q -rs`:
**187 passed, 3 skipped** in 2.28 seconds. Then the skipped SQL file was run explicitly:

```sh
DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= YOUTUBE_API_KEY= \
BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite \
/Users/nav/meta-smb-gtm/.venv/bin/python -m pytest tests/test_setup_runs_sql.py -q -rs
```

Result: **3 passed** in 2.33 seconds, including its two existing SQL mutations.
These SQL mutations are separate from the five required draft-ID mutations below.

## Required mutations and handoff

**M1 through M5 were not run.** The brief requires committing the good source before breaking
one thing and restoring it with `git checkout -- <file>`. The first `git add` failed:

```text
fatal: Unable to create '/Users/nav/meta-smb-gtm/.git/worktrees/per-run-draft-ids-dec10/index.lock': Operation not permitted
```

No commit was created and no mutation was applied. HEAD remains `38c7573`; all implementation,
tests and report files remain in the worktree. No push was attempted. Sandbox permission changes
are unavailable in this session.

Claude needs to commit the good source, then check these mutations individually and restore the
changed file with `git checkout -- <file>` after each test run:

| Mutation | Change | Regression test selector in `tests/test_setup_per_run_draft_ids.py` |
| --- | --- | --- |
| M1 | Replace random run-tag generation with a constant | `-k run_tags_shared_unique_and_injectable` |
| M2 | Save an empty `past_posts` list on rerun | `-k rerun_saves_history_and_stamps_new_drafts` |
| M3 | Omit `past_posts` from campaigns' post reader | `-k campaign_history_deduplicates_filters_and_preserves_results` |
| M4 | Use only the global timestamp in `after_writing` | `-k campaign_history_deduplicates_filters_and_preserves_results` |
| M5 | Omit `past_posts` from the scorecard | `-k scorecard_keeps_publication_and_results_after_rerun` |

Also rerun the nine blocked browser cases, then the coordinator's full gate, audits, contracts,
preview checks and release process. No full `make check` was run here, as instructed.
