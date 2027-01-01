# Antigravity: second-opinion review of Codex's PRs #106 and #107 (Jan 1)

**Branch** `gemini/review-106-107-jan01`, from `a9edf04` (PR #107's head, which contains PR #106's
head `ad4c264` and the integration branch at `2d9899b`).
**Worktree** `/Users/nav/muse-worktrees/review-106-107-jan01`. Work only here.

## Why

Codex wrote both PRs tonight. Claude, the coordinator, merges them into the integration branch
only after the full gate, mutation checks and a review. A reviewer from a different model catches
different bugs. On Dec 29 your review of PRs #101 and #102 found 7 real bugs before they merged.

- **#106** (`codex/evidence-followups-dec29`, into `claude/ux-gap-ad-loop-nov17`): a late planning
  or research response can no longer appear after an account switch (`src/api/run_owner.py` and the
  pages). Only saved drafts and current, linked results teach memory. Market keeps what was seen
  apart from an interpretation. Analytics uses reviewed playbook labels only. Codex's notes:
  `docs/launch/CODEX_HANDOFF_DEC31.md` and `docs/launch/CODEX_RUN_OWNER_DEC31.md`.
- **#107** (`codex/verified-refresh-dec31`, stacked on #106): before the paid Growth Memory refresh
  spends a run, it checks the account, the pause state and the live plan. Quota settles after the
  versioned workspace save. Each proposed opening needs a fresh citation. Both check dates survive a
  two-week cadence, and snapshot contents stay private. Codex's notes:
  `docs/launch/CODEX_REFRESH_JAN01.md`.
- `GROWTH_MEMORY_LIVE` stays off until #107 ships. `RESEARCH_RUN_LIVE` is on in production, so
  #106's setup and research paths serve real sellers as soon as it's released.

See the whole change with `git diff 2d9899b a9edf04` (62 files). `git diff 2d9899b ad4c264` is #106
alone.

## What to look for

Read every changed line under `src/`, then the tests that claim to cover it. Priorities:
1. **Money and quota (#107):**
   - Can a run be spent without consent, while paused, on a lapsed plan, or twice for one refresh?
   - What happens when the save succeeds and settlement fails, or the reverse? Codex says the final
     pause check and the allocation are separate calls, as are the save and the settlement. Work out
     whether either gap loses or leaks a run and how large the window is.
   - Is any paid call possible with `GROWTH_MEMORY_LIVE=false`?
   - Is every failure refunded or settled exactly once?
2. **Account switches (#106):**
   - Can one seller's plan, research, drafts or memory reach another seller's page or workspace,
     through a late response, a cached result or a retry?
   - Is the owner check on the server, not only in the page?
3. **What teaches memory:**
   - Can an unsaved draft, a guest or sample run, a stale or unlinked result, or another account's
     data still change voice or growth memory?
   - Can a dismissed voice preference come back without a seller vote on a saved draft?
4. **Weakened tests.** About 20 test files changed. For each changed assertion, check it still
   tests the behaviour its name claims. A looser assertion, a removed check or a new skip is a
   finding unless the PR explains it.
5. **The rest:** errors that reach a seller as 5xx or raw text, new calls per page view (the
   ceilings in `tests/test_api_calls_per_page_e2e.py`), prompts built from untrusted data without
   delimiting, and copy that says "Muse" or has em dashes.

## What to deliver

- **Findings only where you can show a failure:** the inputs or state, and what goes wrong. Rank
  them high, medium or low. Skip style preferences.
- **For each high or medium finding:**
  - a test that fails on `a9edf04`;
  - if the fix is small and local (under about 30 lines), the fix, in the same commit as the test;
  - one commit per finding, so the coordinator can take each one separately;
  - if the fix is bigger, the test alone stays out of the branch: describe it and the fix in the
    report instead. A failing test must never be left committed.
- Don't refactor, rename or reformat code you're not fixing.

## Rules

- Read `AGENTS.md` first: "Shipping rules", then sections 6, 7, 10 and 11.
- Never read anything inside `.git` with file tools, and stay inside this worktree. Use git
  commands for git.
- **Codex owns #106 and #107.** Never check out, commit to or push its branches. Work only on
  `gemini/review-106-107-jan01`.
- **Mutation scripts:** read `scripts/evidence_followup_mutations.py` and
  `scripts/paid_refresh_mutations.py` as text only. Never run or import them; the coordinator
  runs them. Other agents' scripts in other folders are off limits too.
- Another Antigravity run is changing the watchlist removal code on its own branch. Don't work on
  `src/services/watchlist_store.py`, the watchlist SQL, or `remove_competitors_from_workspace`.
- **The repo is public.** Never read `.env`. Use synthetic test data only.
- No hosted SQL, flags or env vars, paid or live calls, emails, deploys, or anything on
  `*.vercel.app`.
- **Writing:** no em dashes anywhere you write; plain words; never invent numbers.
- **Tools:** Python is `/Users/nav/meta-smb-gtm/.venv/bin/python` and ruff is
  `/Users/nav/meta-smb-gtm/.venv/bin/ruff`. Export `NO_PROXY=127.0.0.1,localhost` and
  `PYTHONDONTWRITEBYTECODE=1`. For SQL tests, also export
  `BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite`.
- **Tests:** run ruff and the tests for every file you change or cite. Do not run the full gate
  (`make check`); the coordinator is running it on `a9edf04` now.
- **Commits:** commit everything on your branch, each with a body that says why. Do not push. Leave
  nothing uncommitted. Restore any regenerated tracked screenshots first.

## Report

Write `docs/launch/ANTIGRAVITY_REVIEW_106_107_JAN01.md` with:
- a findings table: severity, PR, `file:line`, the failure, fixed in a commit or described only;
- for each finding, the exact test command and its result before and after the fix;
- what you checked and found sound, in one short list, so the coordinator knows what was covered;
- anything left open.
