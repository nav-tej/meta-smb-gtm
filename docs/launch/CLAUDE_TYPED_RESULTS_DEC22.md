# Typed results and the campaign's next change (server), Dec 22

Claude subagent, branch `claude/typed-results-dec22`, base `a48c886`. Brief:
[`claude-typed-results-dec22.md`](claude-typed-results-dec22.md). Server only: no front-end
file, SQL, flag, env, paid or model call, email or deploy. The contract is updated in
[`CAMPAIGN_CONTRACT_DEC09.md`](CAMPAIGN_CONTRACT_DEC09.md) (Outcome, `last_result`, "Next
change").

## What changed

**1. Results say what was measured** (`src/models/outcome.py`, `src/api/outcomes.py`,
`src/services/outcomes.py`).
- `Outcome` gains nullable `signups`, `inquiries` and `bookings`.
- `measured` lists the counts the seller reported, in a fixed order, from
  `reach, clicks, orders, revenue, signups, inquiries, bookings`.
- `status` is `reported` (default) or `unknown` ("I don't know": every count null and
  `measured: []`).
- `legacy` is derived on every read and never stored: true when `measured` is absent.
- "Check later" saves nothing. The request model's docstring and the contract say the page
  keeps it as a reminder only.
- `POST /api/v1/outcomes`:
  - With `measured` or `status` the request is typed and must name exactly its numbers.
  - The plain 422s are listed in the contract.
  - Without either, it is a legacy client (today's progress page) and is stored exactly as
    before: the same keys, a missing classic count is 0, no `measured` or `status`, and a null
    number is still refused with the same answer as today.
  - `known_post_id`, `known_campaign_id` and the mismatched-pair rule are unchanged. The shape
    checks run after sign-in and the owner binding, before the workspace read.
- Unmeasured counts are left out of the stored row, never written as 0.

**2. Nothing reads an unmeasured count as 0.**
- `read_result` and `decided_counts` in `src/models/outcome.py` are the one reading rule every
  consumer uses.
- `_last_result` (`src/services/campaigns.py`) now returns `signups, inquiries, bookings,
  measured, status, legacy` beside the old keys. A typed result's unmeasured counts are null.
- `/outcomes/summary`:
  - totals add only reported numbers;
  - `counted` gives how many results reported each count;
  - `unknown_results` and `legacy_results` count those rows;
  - `net_roi_usd` stays null until a result reported revenue. Under the old rule, a typed
    result without revenue would have shown the plan's cost as a loss.
- Weekly email, Result row (`src/services/weekly_plan_email.py`):
  - a typed result names every count the seller reported, 0 included ("0 orders"), and nothing
    else;
  - "I don't know" reads "numbers not known yet".
- Creator scorecard (`scripts/creator_test_report.py`): a new `goal_result` column, `counted`,
  `not_counted` or `no_result`, for results logged in the window.
- Cohort report (`scripts/cohort_report.py`): new `goal_counted` and `goal_not_counted`
  columns, with the usual `<5` suppression.
- Research quality check (`scripts/research_quality_check.py`): logged results are checked
  against the rubric's "invented performance" hard failure.
  - A stored count the seller didn't report is `hard`.
  - A counted field without a number, or an older result's 0, is `unknown`.
  - Field names only, so the counts stay out of the report.

**3. `CampaignView.next_change`** (`src/models/campaigns.py`, `src/services/campaigns.py`):
`{kind, why, keep, change, check_after}`.
- It is derived on every `GET /api/v1/campaigns` read, from the latest posted post and the
  result matched to it. Never saved, no model call.
- The table, the goal mapping and the copy are in the contract's "Next change" section.

## Decisions

- **Legacy means "no `measured`".**
  - A stored row from before Dec 22 keeps its classic values exactly as before: the model fills
    a missing classic number with 0, and `_last_result` keeps Codex's null for a missing one.
    Responses only gain the new fields.
  - Neither ever fills `signups`, `inquiries` or `bookings`.
  - A legacy row is never rewritten.
- **A legacy 0 decides nothing.** In the next change and the reports' goal count, a legacy
  result's numbers above 0 count and its zeros don't, because the old form saved a blank as 0.
  - So legacy reach 140, clicks 6, orders 1 reads "It brought in 1 order."
  - Legacy reach 900, clicks 0, orders 0 asks to measure instead of changing the opening.
  - The summary keeps the old meaning: legacy rows count their four numbers, as before.
- **Reading stored typed rows is lenient; the route is strict.**
  - A count a typed row doesn't list is ignored. A listed count without a number is not
    measured.
  - A count name from a newer writer is skipped rather than hiding the whole result, the same
    rollback rule as destination kinds.
  - The quality check flags such rows, since the route never writes them.
- **The summary keeps its integer totals** and adds `counted`, so no field changes type for
  today's page or any reader.
- **The goal comes from `onboarding.goal`, as the brief says,** not the campaign's own `goal`.
  The campaign's goal defaults from it at creation, but a PATCH can change it. See open work.
- **The review window uses the post's channel**, falling back to the campaign's: a newsletter
  post gets 7 days.
- **`check_after` is a full ISO 8601 UTC timestamp,** `posted_at` plus the window, so the page
  can show the seller's local date. A post marked posted without a `posted_at` can't promise a
  date, so it reads as past the window.
- **"Review-only"** is a campaign whose audience left the research (`needs_review`). It gets
  `none`, like paused and archived campaigns.
- **The weekly email shows no "legacy" word to sellers.** A legacy row's zeros stay hidden, as
  before, so the email never shows a zero that may have been a blank. The API views
  (`/outcomes`, `last_result`, the daily brief's `outcomes`) and the quality check carry the
  marker.
- **The three operator scripts read no counts before this branch.** For a measured 0 and an
  unmeasured count to differ there, as the brief asks, each now reports the goal's count. The
  creator kit's four targets and their definitions are unchanged.
- **Copy.** `why` uses only measured numbers. Unmeasured ones are named as unknown ("but we
  don't know how many clicked"). `keep` and `change` are fixed phrases. A test checks every
  kind for "Muse", em dashes and numbers that weren't measured.

## Tests

New: `tests/test_typed_results.py`, 23 tests (44 cases).
- **Route and record:** the stored shape of a typed result, "I don't know", eight refusals, the
  unchanged legacy shape (and its old null refusal), the link guards, and reading a stored row
  without a 0.
- **Summary:** sums only measured values (`counted`, net ROI).
- **`last_result`:** a measured 0, an unmeasured count, unknown and legacy.
- **Next change:** every kind; the 3- and 7-day windows to the second; the UTC check date;
  each goal's field; bookings kept apart; the goal from onboarding; `why` built only from
  measured numbers (seven shapes); legacy zeros; the latest posted post deciding; `none` for
  paused, archived and review campaigns; the copy rules; and the GET route deriving it on every
  read without a save.

One test in each consumer's file shows a measured 0 and an unmeasured count differ:
- `tests/test_weekly_plan_email.py::test_result_row_keeps_a_measured_zero_apart_from_an_unmeasured_count`
- `tests/test_cohort_report.py::test_goal_counted_keeps_a_measured_zero_apart_from_an_unmeasured_count`
- `tests/test_creator_test_report.py::test_goal_result_counts_a_measured_zero_but_never_an_unmeasured_count`
- `tests/test_research_quality_check.py::test_results_a_measured_zero_is_checked_and_an_unmeasured_count_is_invented`

Updated to the new contract:
- `test_campaigns.py::test_list_projects_only_draft_evidence_and_refreshes_without_saving`:
  the exact `last_result` dict gains the typed keys, and the legacy row reads `legacy: true`.
- Two exact cohort rows in `test_cohort_report.py` gain the two goal columns.

Focused suites (outcomes, campaigns, campaign posts, review fixes, weekly email, cohort,
scorecard, quality check, daily brief, lifecycle email, typed results): 366 passed on `09da028`.
The first code commit alone (`292b724`, with that commit's version of every later file) passed
362, the same suites minus the four new consumer tests.

## Mutation checks: 18 of 18 caught

Each mutation replaced one exact snippet, ran the named test, and restored the file from an
in-memory copy (never `git checkout`). The working tree was compared byte for byte afterwards.

The first run reused a stale `.pyc`: M5 and M5b produce files of the same size, written within
one second, so M5b briefly ran M5's bytecode. All 18 were rerun with
`PYTHONDONTWRITEBYTECODE=1` and a fresh `PYTHONPYCACHEPREFIX` per mutation. The table is that
rerun.

| # | Mutation | Test that failed |
|---|---|---|
| M1 | Unmeasured count read as 0: `read_result` fills gaps with 0 | `test_typed_results.py::test_last_result_keeps_a_measured_zero_apart_from_an_unmeasured_count` |
| M1b | Unmeasured count read as 0: the summary counts a missing number | `test_typed_results.py::test_the_summary_sums_measured_values_only` |
| M1c | Unmeasured count read as 0: a stored typed row takes the legacy default | `test_typed_results.py::test_a_stored_typed_result_never_reads_an_unmeasured_count_as_zero` |
| M2 | Legacy row treated as measured: a legacy 0 decides the next change | `test_typed_results.py::test_legacy_zeros_decide_nothing` |
| M2b | Legacy row treated as measured: the scorecard reads a legacy 0 as the goal | `test_creator_test_report.py::test_goal_result_counts_a_measured_zero_but_never_an_unmeasured_count` |
| M3 | Review window ignored: a post waits forever | `test_typed_results.py::test_a_new_post_waits_for_its_review_window` |
| M3b | Newsletter window ignored: 7 days becomes 3 | `test_typed_results.py::test_a_newsletter_gets_seven_days` |
| M4 | Wrong goal field: leads read bookings | `test_typed_results.py::test_the_goal_decides_which_count_is_read` (3 cases) |
| M4b | Wrong goal field: the campaign's goal instead of onboarding's | `test_typed_results.py::test_the_goal_comes_from_onboarding_not_the_campaign` |
| M5 | `why` shows an unmeasured number: missing clicks read as "nobody clicked" | `test_typed_results.py::test_why_states_only_measured_numbers` (3 cases) |
| M5b | `why` shows an unmeasured number: missing orders read as "nobody ordered" | `test_typed_results.py::test_why_states_only_measured_numbers` (5 cases) |
| M6 | The route stores a number the seller didn't count | `test_typed_results.py::test_a_typed_request_must_name_exactly_its_numbers` |
| M7 | Net ROI without any reported revenue | `test_typed_results.py::test_the_summary_sums_measured_values_only` |
| M8 | The weekly email shows a legacy 0 | `test_weekly_plan_email.py::test_result_row_keeps_a_measured_zero_apart_from_an_unmeasured_count` |
| M9 | A legacy request stored with a `status` | `test_typed_results.py::test_a_request_without_measured_is_stored_as_before` |
| M10 | Paused, archived and review campaigns get a next change | `test_typed_results.py::test_paused_archived_and_review_campaigns_propose_no_change` |
| M11 | The quality check lets an unmeasured stored count pass | `test_research_quality_check.py::test_results_a_measured_zero_is_checked_and_an_unmeasured_count_is_invented` |
| M12 | The cohort counts any result as "goal counted" | `test_cohort_report.py::test_goal_counted_keeps_a_measured_zero_apart_from_an_unmeasured_count` |

## Full check

`make check PY=/Users/nav/meta-smb-gtm/.venv/bin` ran on `09da028`, the last code and contract
commit (this report is a docs-only commit on top).
- **Environment** (the same as `run_checks.sh`): `DEMO_MODE=true`,
  `BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite`,
  `NO_PROXY=127.0.0.1,localhost`, `PYTHONDONTWRITEBYTECODE=1`, and empty `META_MODEL_API_KEY`,
  `DEMO_KEY` and `YOUTUBE_API_KEY`.
- **Result:**
  - `ruff check .` passed;
  - `ruff format --check .` passed (600 files);
  - pytest: 1,991 passed, 0 failed, 0 skipped, in 878 s;
  - one warning, the existing `DecompressionBombWarning` in `test_product_reference.py`.
- **Browser tests** ran against local `127.0.0.1` servers, including the ones that log or show
  results: `test_results_channels_e2e.py`, `test_event_audit_e2e.py`,
  `test_research_to_result_e2e.py`, `test_campaign_workspace_e2e.py` and
  `test_home_campaign_e2e.py`. They rewrote 18 tracked screenshots, which were restored from a
  copy taken before the run.
- **The 8 Node contracts:** 8/8 ok.
- **Not run here:** the two Chromium launch audits from `run_checks.sh`. They belong to the
  coordinator's release gate.

**Base issue, fixed separately (`e994520`):** `ruff check .` failed on the base. A 116-character
line from `4d008c4` (round 8) in `tests/test_ux_error_loading_a11y.py` stopped `make check` at
lint before any test ran. The asserted string is unchanged, only split. Drop the commit if the
integration branch fixes it another way.

**Command note:** the Makefile calls `$(PY)/ruff`, so `PY` must be the venv's `bin` directory
(`make check PY=/Users/nav/meta-smb-gtm/.venv/bin`, as `run_checks.sh` does). The brief's
`PY=.../bin/python` would fail.

## Open work

- **Front end** (Antigravity; untouched here, since those files belong to this round's other
  agents):
  - the result form sends `measured` and `status` and keeps "Check later" on the device;
  - the return card reads `next_change`;
  - `progress.html` sums `Number(o.revenue) || 0` for its own revenue tile, and computes
    `totalRev - planCost` when `net_roi_usd` is null. Both read an unmeasured revenue as 0 once
    typed rows exist;
  - the own daily brief in `muse-shell.js` prints `${result.reach} reached` and
    `$${result.revenue} revenue`, which would show "null" for a typed row;
  - `result_logged` keeps `has_orders`, which can't tell 0 from "not counted" (noted in
    `EVENT_AUDIT_DEC09.md`).
- **Today's progress page stays a legacy client**, so every result it saves is `legacy` until
  the typed form ships.
- **Per-campaign goals.** `next_change` follows the brief and reads `onboarding.goal`. If a
  campaign's own goal (PATCH-able) should win, it's a one-line change in `next_change`, and
  M4b's test flips.
- **Gaps in the table:**
  - "Nobody saw it" (reach measured 0) has no kind of its own. It reads `measure_next_time`
    with "Nobody saw your last post, so we can't judge it yet."
  - Bookings have no rule yet.
  - The broader goals (audience, readers, sponsors, local) have no single count, so they can
    reach only `change_opening` or `measure_next_time`.
- **Not built** (in the growth plan, not in this brief):
  - placement ids;
  - result sources and observation windows;
  - a cumulative count that supersedes an earlier snapshot;
  - a retry key on results.
- **`release_check.py`:** no new route or guard, so nothing is added.

## Next step

Claude reviews and gates this PR into `claude/ux-gap-ad-loop-nov17`. Then Antigravity builds
the goal-specific result form and the return card against this contract.
