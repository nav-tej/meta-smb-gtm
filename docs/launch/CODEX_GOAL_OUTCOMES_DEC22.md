# Muse | Separate goal outcomes on Results

## Resume here

**New coordination state · Dec 22, 2026 · 22:38 PT.** Antigravity started round 10 in
`gemini/typed-results-ui-dec22` at `31940b3`, based on the evening RC with Claude PR #64
locally included. Its worktree has 27 tracked modifications plus one new focused UI test. The brief adapts Results,
Home and campaign surfaces to Claude's `measured/status/inquiries` schema and `next_change`.
It is uncommitted and has no PR yet. I inspected the branch read-only. PR #63 plus PR #68 is
the earlier `metrics_version/primary_metric/qualified_inquiries` path. Keep these as separate
integration options until round 10 finishes related-flow validation and writes its required report. Its new focused UI test passed 4/4, and `git diff --check` is clean. Do not combine both server schemas.

**Channel-learning boundary.** PR #68 exposes the latest two distinct linked posts for each
individual campaign, channel and goal. It does not compare separate campaigns across channels,
and PR #63 does not render this summary. A later channel recommendation must match offer and
audience, keep the goal and evidence window comparable, and show counts and coverage before
suggesting a change. If PR #64/round 10 is selected, carry these evidence rules over without
merging the incompatible request schemas.

**Dec 22, 2026 · 22:27 PT · Codex · review-ready.** The full offline gate on this exact
code passed Ruff lint, Ruff format and **1,893 tests, zero failed, zero skipped**. The one warning
is Pillow's existing oversized-image rejection fixture. Ran
`DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= YOUTUBE_API_KEY= PYTHONDONTWRITEBYTECODE=1
BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite
NO_PROXY=127.0.0.1,localhost make check PY=/Users/nav/meta-smb-gtm/.venv/bin`.
Ten single-change mutations all failed their intended assertion. The API patch passed 136
focused tests against the campaign release candidate; the combined Agy UI and API passed
25/25 browser, API and walkthrough tests against that same isolated candidate.

All screenshot outputs created by the full gate were restored. Removed the temporary detached
test worktree after recording results. The API and the two launch notes are committed on
`codex/goal-outcomes-dec22`. The branch is pushed, and PR #68 is open and mergeable.
Do not merge or deploy. Claude's separate typed-results contract still needs coordinator
reconciliation with Agy's UI before release.

**Pull request · Dec 22, 2026 · 22:29 PT.** Committed as `f6e2f95`, pushed as
`codex/goal-outcomes-dec22`, and opened [PR #68](https://github.com/nav-tej/meta-smb-gtm/pull/68)
to `claude/ux-gap-ad-loop-nov17`. The pre-push scanner marked the dynamic grouping tuple on
line 32 as a medium env-value pattern. That is a false positive. It marked the synthetic test
contact in the new fixture as a medium email pattern. Both findings were reviewed. The test
contact is fabricated and no credentials or personal data were pushed.
GitHub now reports the PR mergeable. No merge or deployment.

**Dec 22, 2026 · 22:12 PT · Codex.** Agy completed on `gemini/goal-results-dec22` and published
commit `56f422b` in [PR #63](https://github.com/nav-tej/meta-smb-gtm/pull/63). Its Results page,
1,217-line browser test and screenshots follow this API contract. The worktree checkpoint
reports the full gate at **1,873 passed, zero failed, zero skipped**, plus 41 and then 25 passing
combined API/browser checks against this branch. Verified that Agy handles null ROI without
calculating a loss and reports partial revenue coverage.

**Antigravity handoff verified · Dec 22, 2026 · 22:30 PT.** GitHub confirms PR #63 already
exists for `gemini/goal-results-dec22`, is open and targets the same integration branch. It
pairs with PR #68. No duplicate PR was created.

**Metrics decision · Dec 22, 2026.** No Vercel Custom Metrics call was added to this Python
FastAPI route. The documented `metric()` entry point is `@vercel/functions` for Node.js. The
per-campaign/channel history stays in each owner's workspace response and does not emit raw
result fields or identifiers to analytics. Revisit only if Vercel documents a supported Python
emitter. See the [Vercel Functions API](https://vercel.com/docs/functions/functions-api-reference/vercel-functions-package).

Claude's separate `claude/typed-results-dec22` branch implements a different server contract.
It uses `measured`, `status`, and `inquiries`. Agy uses `metrics_version`,
`primary_metric`, `qualified_inquiries`, and `request_id`. These branches need one contract
chosen before combination. Keep this API paired with Agy. Do not merge the typed-results server
branch into the same release without translating its UI contract and rerunning both suites.
See [Claude's handoff](https://github.com/nav-tej/meta-smb-gtm/blob/claude/typed-results-dec22/docs/launch/CLAUDE_TYPED_RESULTS_DEC22.md).

Independent review found no additional blocking issue in this API diff. It identified the
temporary base UI's null ROI fallback. Agy fixed and tested it.

**Full gate restarted · Dec 22, 2026 · 22:12 PT.** This worktree's own first full gate was
interrupted by context compaction before the output could be recovered. The clean rerun began
with Ruff passing and all 588 Python files formatted. The active unified shell session is 5653.
Use `functions.exec` with `tools.write_stdin({session_id:5653, chars:"", yield_time_ms:1000})`
to collect output. If a context is compacted, inspect `ps` before restarting.

**Combined UI and API · Dec 22, 2026 · 22:14 PT.** In the detached candidate worktree at
`c558b1b`, applied Agy's current `progress.html` and `test_goal_results_e2e.py` from
`gemini/goal-results-dec22` on top of this staged API diff. The combined command passed
**25/25 in 19.68s**. This matched the test result Antigravity reported. This temporary
application of Agy's two files is only in the detached test worktree.

**Dec 22, 2026 · 14:19 PT · Codex.** Mutation session 60035 (PID 87227) finished.
**10/10** caught in the isolated tree. For each mutation run
`python -m pytest -q tests/test_goal_outcomes.py --tb=short -k <case>` with bytecode
writes off. Restore after each. `git diff --exit-code -- src tests` passed after all ten.

| Change tried | Failing test filter |
|---|---|
| Default missing signups to zero | `unreported_goal` |
| Allow empty measurements | `invalid_or_empty` |
| Calculate net from partial revenue | `linked_orders` |
| Drop reported zero values | `zero_signups` |
| Bypass replay check | `retry_is_bound` |
| Bypass POST owner check | `retry_is_bound` |
| Remove stale link guard | `stale_or_mismatched` |
| Select oldest observation | `channel_history` |
| Merge all channels | `channel_history` |
| Count unmeasured posts as measured | `channel_history` |

The first full-gate session (53084) ended during context compaction and its final output is not
available. It wrote 17 unrelated old screenshot fixtures, which were restored. No test output
was claimed from that run.

**Dec 22, 2026 · 14:18 PT · Codex.** The updated API patch applied cleanly by three-way merge to
`c558b1b` and passed **136/136** in the isolated tree. The four-file Python diff is staged in
both places. Run ten single-change mutations against the isolated copy, restoring the file
after each and confirm `git diff --exit-code -- src tests`. The full gate remains in 53084.

**Dec 22, 2026 · 14:17 PT · Codex.** Full gate running in this worktree, PID 86670,
tool session 53084. Lint passed and all 588 files were formatted. Waiting on pytest.
Do not change the Python files under test. Only restore screenshots generated by this gate.
Next reapply the staged Python diff to the clean isolated candidate, then run the focused
tests and mutations there. No second full gate is running in the isolated tree.

**Dec 22, 2026 · 14:17 PT · Codex.** Added `summary.channel_history` in the same three API files,
the shared contract and `tests/test_goal_outcomes.py`. A missing-field failure on
`python -m pytest -q tests/test_goal_outcomes.py -k channel_history --tb=short` now passes.
The base focused suite above (including `tests/test_non_sample_artist.py`) passed **100/100**.
Ruff check and format and `git diff --cached --check` passed. The four Python files are staged.
Next start the full gate on this branch and retest the updated patch against the candidate.
The separate detached tree still holds the earlier staged patch only. The command for the gate
on this Mac is

```bash
DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= YOUTUBE_API_KEY= PYTHONDONTWRITEBYTECODE=1 BILLING_PGLITE_DIR=$HOME/muse-tools/pglite/node_modules/@electric-sql/pglite NO_PROXY=127.0.0.1,localhost make check PY=$HOME/meta-smb-gtm/.venv/bin
```

**Dec 22, 2026 · 14:16 PT · Codex.** Ruff and **99 focused tests** passed after removing the
follow-up workspace read. Provider errors now surface to the UI. Added tests for one read,
unreadable history, a failed read and retrying a dated observation. The focused command above
plus `tests/test_non_sample_artist.py` passed. Created the isolated worktree
`goal-outcomes-check-dec22` (detached at `c558b1b`). From the API tree ran
`git diff --cached --binary -- src tests | git -C ../goal-outcomes-check-dec22 apply --3way -`.
It applied cleanly, including the candidate's post membership rules. The same focused tests
plus `tests/test_campaign_posts.py` passed **135/135** in that tree. No processes running.
Next project the two most recently reported distinct posts per goal and channel from the
same account data. Then repeat the checks, mutation checks and full offline gate.

**Dec 22, 2026 · 14:15 PT · Codex.** Implemented `src/services/outcomes.py` with metric coverage,
revenue handling, retry checks and campaign link validation. The first focused run passed
**92 tests** with `$HOME/meta-smb-gtm/.venv/bin/python -m pytest -q tests/test_goal_outcomes.py tests/test_outcomes_server.py tests/test_campaigns.py tests/test_campaign_review_fixes.py tests/test_daily_brief.py tests/test_daily_brief_own.py --tb=short`.
Ruff flagged SIM102 on the numeric validator. Direct `git apply --check` against the coordinator's
newer code failed on adjacent changes in the links block. Test a three-way merge in a separate
worktree. First remove the second read after save, check error cases and resolve lint.

**Dec 22, 2026 · 14:14 PT · Codex.** Added shared validated measurements to `src/models/outcome.py`
and accepted those fields in `src/api/outcomes.py` without accepting client-generated outcome IDs.
The new form requires a primary metric and at least one observed value. Omitted measurements
remain null. Next update `src/services/outcomes.py` before re-running the tests.

**Dec 22, 2026 · 14:13 PT · Codex.** Wrote `tests/test_goal_outcomes.py` against the existing API.
`$HOME/meta-smb-gtm/.venv/bin/python -m pytest -q tests/test_goal_outcomes.py --tb=short`
on unchanged `3b52690` Python gave **15 failures and 3 passes**. Explicit nulls, wrong keys,
stale links and legacy handling expose the gaps. No process running. Next implement the shared
model and endpoint, summary and owner-scoped retries. Re-run these tests and the campaign suite.

**Dec 22, 2026 · 14:12 PT · Codex.** Verified that Antigravity started on `gemini/goal-results-dec22`
and read both notes, per its local `docs/launch/AGY_GOAL_RESULTS_DEC22.md`. Updated the contract
with retry and stale link behavior. Existing API fills blanks with zero, accepts an empty report
and has no retry key. Next run new synthetic regression tests against the unchanged API.

**Dec 22, 2026 · 14:10 PT · Codex implementing the API.** Nav confirmed he assigned
[the guest preview](https://github.com/nav-tej/meta-smb-gtm/pull/62) to Claude and
[the Results UI](antigravity-goal-results-dec22.md) to Antigravity. Assignment is user-confirmed.
Implementation and release are separate checkpoints.

- Dedicated worktree `goal-outcomes-dec22`, branch `codex/goal-outcomes-dec22`, base
  `origin/claude/ux-gap-ad-loop-nov17` at `3b52690`. Read [AGENTS.md](../../AGENTS.md),
  [the strategy handoff](https://github.com/nav-tej/meta-smb-gtm/blob/a3effcc2f716cad25c00927274ebe5ccea407d28/docs/launch/MUSE_GROWTH_HANDOFF.md)
  and [the shared API contract](antigravity-goal-results-dec22.md) before resuming. Run
  `git worktree list`, `git status -sb`, `git diff`, `git diff --cached` and
  `git log -5 --oneline`. Verify other assignments on integration and in the coordinator's RC.
- My scope is `src/models/outcome.py`, `src/api/outcomes.py`, `src/services/outcomes.py`,
  focused tests and these two notes. No frontend or campaign view edits. Another Codex session
  owns campaign evidence. Keep the coordinator's newer campaign membership logic intact.
- Goal is to make real signups, qualified inquiries, bookings and orders distinguishable. Missing
  measurements must survive the API and storage as unknown. Keep the current routes, workspace,
  authenticated owner check and save version. No SQL, live services, messages or deployments.
- Next write failing API tests using synthetic data. Verify old records, explicit zeros, blank
  values, retry safety and the result links on both the base and the saved-post candidate.
  Run the gate and publish a separate review PR. No processes running at this checkpoint.
