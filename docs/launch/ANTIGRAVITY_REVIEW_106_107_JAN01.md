# Antigravity second-opinion review of PRs #106 and #107 (Jan 1)

Reviewed `2d9899b..a9edf04` (62 files: PR #106 `2d9899b..ad4c264` and PR #107 `ad4c264..a9edf04`)
on branch `gemini/review-106-107-jan01`. Every finding below was reproduced with a failing test on
`a9edf04` and fixed in its own small commit on `gemini/review-106-107-jan01`.

## Findings

| # | Severity | PR | Location (`a9edf04`) | Failure | Status |
| --- | --- | --- | --- | --- | --- |
| 1 | High | #106 | `src/api/demo.py:135`, `src/api/run_owner.py:15`, `src/api/content_plan.py:63` | On `/analyze-competitors?live=true` and `/research-targets?live=true`, `LiveMode` reserves a `muse_private.operations` row against the new cookie account before `run_workspace` rejects a stale `X-Muse-Owner` with 409, consuming the new account's hourly/network attempt limits or returning 429 quota/in-progress errors instead of 409. On `/content-plan?live=true` without `business_type`, and on all three routes with `?workspace=sample`, a mismatched `X-Muse-Owner` is skipped and bills the new account for a completed run. | Fixed in `d026590` |
| 2 | High | #106 | `src/api/static/index.html:3045-3055`, `src/api/static/index.html:3153-3192` | Home's live "Analyze competitor" (`requestBrief`) was missed by #106's run-owner wiring: it sends `POST /api/v1/analyze-competitors?live=true` without `X-Muse-Owner` (dropping growth memory and bypassing server owner checks) and has no account-switch guard. If Account A starts an analysis and switches to Account B before it returns, `briefCache` is poisoned, `saveCompetitor` -> `putCompetitor` reads Account B's live snapshot and persists A's brief into B's workspace under `X-Muse-Owner: user-b`, and A's brief renders on B's page. | Fixed in `6aef870` |
| 3 | Medium | #106 | `src/services/growth_memory.py:1302-1307` | `restore_learning()` checks `_still_grounded()` but not `_evidence_fits_kind()`. A seller can restore a `seller_dismissed` non-market learning whose backing profile card or draft was dismissed/removed or includes competitor IDs; `restore_learning()` returns `status="active"` and bumps version, only for the next `read_memory()` to silently retire it. | Fixed in `bf818bd` |
| 4 | Medium | #107 | `src/api/intel.py:917-926`, `src/services/growth_memory_refresh.py:671-678` | `async with asyncio.timeout(30)` wraps the entire `run_paid_refresh()` call including its `finally` settlement RPC. If `chat_structured` and `muse_save_workspace` commit near the 30-second mark and `finish_operation("completed")` crosses the deadline, the timeout cancels settlement after the workspace save committed, leaving the operation `active` (429 lockout for 20 minutes, then permanently uncharged). | Fixed in `7d30d78` |
| 5 | Medium | #107 | `src/services/campaigns.py:1901` (with `src/services/growth_memory_refresh.py:487,517`) | Paid refresh stores watched-site URLs (such as `https://peerrevops.example`) in `post_suggestions[*].inspired_by` because scheduled checks have no separate `id` field. When `campaigns.create_post()` uses that experiment hook, `_safe_id(ref)` rejects slashes in URLs and writes `inspired_by_competitor=False`, misclassifying watched-site experiment drafts as unassisted in cohort reporting (`scripts/what_works.py`). | Fixed in `a7bfb64` |
| 6 | Medium | #106 | `src/api/static/research.js:29-34,83-124` | When Account A starts a live shortlist or brief request (`busy = true`, `#discoverTargets` disabled) and the user switches to Account B or sample mode before it returns, `restore()` does not reset `busy`, re-enable `#discoverTargets`, or abort the stale request. Account B is locked out until Account A's request settles (up to 285 seconds), and A's late `finally` unconditionally unlocks `busy` and button state. | Fixed in `91b852b` |

## Test evidence per finding

Environment for every Python command below:
`NO_PROXY=127.0.0.1,localhost PYTHONDONTWRITEBYTECODE=1 DEMO_MODE=true`
(plus `BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite` where noted).

### Finding 1 (`d026590`)

- Command:
  `/Users/nav/meta-smb-gtm/.venv/bin/python -m pytest -q tests/test_run_owner.py`
- Before fix (on `a9edf04` + new test):
  `6 failed, 5 passed in 0.34s`
  - `/content-plan?live=true` without `business_type`, `/content-plan?live=true&workspace=sample`, `/research-targets?live=true&workspace=sample`, and `/analyze-competitors?live=true&workspace=sample` all returned HTTP 200 and completed a billed run on Account `b`.
  - `/research-targets?live=true` and `/analyze-competitors?live=true` returned 409 only after calling `authorize_operation("b")` and `finish_operation("failed")`.
- After fix (`d026590`):
  `86 passed in 0.95s` across `tests/test_run_owner.py tests/test_content_plan.py tests/test_research_targets.py tests/test_memory_profile.py tests/test_growth_memory_p1_wiring.py tests/test_api.py`, plus `29 passed in 0.64s` across `tests/test_demo*.py tests/test_usage_meter.py`. Ruff check and format check passed.

### Finding 2 (`6aef870`)

- Command:
  `/Users/nav/meta-smb-gtm/.venv/bin/python -m pytest -q tests/test_run_owner.py -k test_home_live_brief`
- Before fix (on `d026590` + new test):
  `1 failed, 11 deselected in 4.20s`
  Reported all four violations at once:
  - `missing_owner_header` (no `x-muse-owner` header sent on `POST /api/v1/analyze-competitors?live=true`),
  - `saved_under_wrong_owner` (`PUT /api/v1/competitors/saved` sent with `x-muse-owner: user-b` containing Account A's private brief),
  - `rendered_stale_brief` (`"Private brief for Alpha Studio only"` written to `#compSummaryText`),
  - `poisoned_brief_cache` (Account B's button flipped to `"View analysis →"`).
- After fix (`6aef870`):
  `14 passed in 5.49s` across `tests/test_run_owner.py tests/test_competitor_signup_loop_e2e.py`. Ruff check and format check passed.

### Finding 3 (`bf818bd`)

- Command:
  `/Users/nav/meta-smb-gtm/.venv/bin/python -m pytest -q tests/test_growth_memory.py -k test_restore_rejects_dismissed_learning_whose_evidence_no_longer_fits_kind`
- Before fix (on `6aef870` + new test):
  `1 failed, 33 deselected in 0.44s` (`Failed: DID NOT RAISE GrowthMemoryError`).
- After fix (`bf818bd`):
  `63 passed in 0.95s` across `tests/test_growth_memory.py tests/test_voice_fit_and_feedback.py`. Ruff check and format check passed.

### Finding 4 (`7d30d78`)

- Command:
  `/Users/nav/meta-smb-gtm/.venv/bin/python -m pytest -q tests/test_growth_memory_refresh.py -k test_cron_refresh_timeout_does_not_cancel_settlement_after_save`
- Before fix (on `bf818bd` + new test):
  `1 failed, 30 deselected in 0.55s`
  (`AssertionError: assert ['authorize', 'reserve', 'save'] == ['authorize', 'reserve', 'save', 'finish:completed']`, logged `TimeoutError` after `muse_save_workspace` committed).
- After fix (`7d30d78`):
  `63 passed in 1.54s` across `tests/test_growth_memory_refresh.py tests/test_auto_watchlist.py tests/test_biweekly_deltas.py` (with PGlite enabled). Ruff check and format check passed.

### Finding 5 (`a7bfb64`)

- Command:
  `/Users/nav/meta-smb-gtm/.venv/bin/python -m pytest -q tests/test_growth_memory_refresh.py -k test_watched_site_refresh_hook_marks_draft_as_inspired_by_competitor`
- Before fix (on `7d30d78` + new test):
  `1 failed, 31 deselected in 0.26s` (`assert False is True` on `post["inspired_by_competitor"]`).
- After fix (`a7bfb64`):
  `123 passed in 0.94s` across `tests/test_growth_memory_refresh.py tests/test_real_draft_words.py tests/test_campaign_posts.py tests/test_what_works.py`. Ruff check and format check passed.

### Finding 6 (`91b852b`)

- Command:
  `node tests/research_owner.cjs`
- Before fix (on `a7bfb64` + updated test):
  Failed with `AssertionError [ERR_ASSERTION]: true !== false` on `elements.discoverTargets.disabled` after switching from Account `a` to Account `b` while `a`'s request was still pending, and hung the Node process until killed because the 285-second timeout timer on the un-aborted request kept the event loop alive.
- After fix (`91b852b`):
  `node tests/research_owner.cjs` exited 0 immediately, and `23 passed in 41.30s` across `tests/test_run_owner.py tests/test_ux_error_loading_a11y.py tests/test_workspace_modes_e2e.py`.

### Combined verification on branch tip (`91b852b`)

- Ruff check and format check passed on all 10 modified Python files.
- `304 passed in 7.50s` across `tests/test_run_owner.py tests/test_growth_memory.py tests/test_growth_memory_refresh.py tests/test_biweekly_deltas.py tests/test_auto_watchlist.py tests/test_voice_fit_and_feedback.py tests/test_campaign_posts.py tests/test_real_draft_words.py tests/test_what_works.py tests/test_content_plan.py tests/test_research_targets.py tests/test_memory_profile.py tests/test_usage_meter.py tests/test_no_secrets_committed.py` with PGlite enabled.

## Gap analysis (#107 money and quota windows)

1. **Final pause check (`muse_watchlist_save`) -> run allocation (`muse_begin_operation`):**
   - **Window size:** Two sequential Supabase HTTP round-trips (`muse_usage_status` RPC, then `GET /rest/v1/muse_workspaces`) plus local evidence collection and prompt serialization, before `muse_begin_operation` runs.
   - **Effect of a pause in that window:** Because `muse_begin_operation` does not check `muse_private.watchlist_schedule.paused`, a seller who pauses during those two round-trips can still have one paid refresh allocated, executed, saved, and billed. It does not double-charge, and the crawl itself stops earlier if the seller paused before `get_checks` or during the crawl (`confirmed_auto_save` sees `paused: true`). Closing this small window completely requires checking `watchlist_schedule.paused` inside the allocator transaction in SQL.
2. **Workspace save (`muse_save_workspace`) -> quota settlement (`muse_finish_operation`):**
   - **Window size:** One Supabase HTTP round-trip (`muse_finish_operation`) immediately after `muse_save_workspace` returns `allowed: true` and `version == expected_version + 1`. Finding 4 (`7d30d78`) closes the case where the 30-second work timeout cancelled that RPC.
   - **Save succeeds, settlement fails (database/network outage on `muse_finish_operation`):** The refreshed workspace and `last_refreshed_at` are already committed, while `muse_private.operations.status` stays `'active'`. There is no sweeper or settlement retry. Per `supabase/migrations/run_refunds.sql`:
     - For 20 minutes, `muse_begin_operation` refuses the seller's live requests with HTTP 429 (`operation_in_progress`), and `charged_runs` counts the active row.
     - After 20 minutes, `charged_runs` stops counting `'active'` rows older than 20 minutes, so the run is permanently uncharged (1 run leaked, never overcharged, rather than delayed settlement).
   - **Save fails, settlement succeeds (normal rejection, 409 conflict, oversize, or `SupabaseError`):** `settlement` stays `'refunded'`, `muse_finish_operation('refunded')` runs once, and 0 seller runs are charged (upstream provider reservation remains reserved against the shared credit pool, matching the rest of the app). In the rare subcase where Postgres commits `muse_save_workspace` and the HTTP response drops in transit, `SupabaseError` triggers a `'refunded'` settlement, giving the seller that refresh free (1 run leaked, never overcharged).
   - **Both save and settlement fail:** Same as above: row stays `'active'` for 20 minutes (429 lockout), then expires uncharged.

## Checked and found sound

- **`GROWTH_MEMORY_LIVE=false` kill switch:** Checked both in `src/api/intel.py:821` and at the top of `growth_memory_refresh.run_paid_refresh()`; no paid refresh or meter call can run while the flag is off, and `accounts_required` is also enforced in both places and in `usage_meter.authorize_operation(..., allowed_plans=...)`.
- **Plan downgrade and single-settlement paths (#107):** `authorize_operation(..., allowed_plans=PAID_PLANS)` verifies the plan returned by `muse_begin_operation`, refunds once and raises `UsageLimitError(403)` before any provider call when downgraded, and `run_paid_refresh()` never double-settles because `operation_id` is only assigned after `authorize_operation` succeeds. Cached responses (`calls["calls"] == []`), unusable output (`next_doc is document`), oversize saves (> 3 MB), and rejected/409 saves all settle as `'refunded'`.
- **Biweekly cadence and private snapshots (#107):** `scheduled_check_results` + `collect_new_evidence` preserve both week 1 and week 2 auto diffs with distinct dates, reject client-supplied `preferences.competitor_checks`, reject failed/manual baselines (`watchlist_store.scheduled_snapshots`), strip `pages`/`competitor_lines`/`snapshot` via `display_check`, and drop `removed_pages` on partial crawls.
- **Hook evidence and prompt delimiting (#107):** Each hook requires a matching `ANGLE_BY_STRUCTURE`, evidence subset of current campaign posts/outcomes or changed watched sites, server-derived plain `reason` (never model free text), and `<untrusted_competitor_changes>` / `<untrusted_market_notes>` delimiting with `_escaped_json`.
- **Voice votes and result linkage (#106):** `VoiceVote` prevents model JSON from creating, overwriting, reviving, or retiring seller voice votes across both `voice-feedback-*` and legacy `lrn_*` IDs; `_linked_result` enforces publication, timestamp order, channel match, unique IDs, and current measured counts; `POST /api/v1/voice/feedback` only writes a growth memory learning for an unambiguous saved draft of the declared `draft_kind`.
- **Market wording and draft analytics labels (#106):** `campaign-workspace.js` separates observed offer titles from inferred readings and offer bullets (`kind: "reading"`). `today.js` restricts emitted draft analytics labels to the reviewed playbook allowlists (`DRAFT_LABELS`), pinned by `test_only_reviewed_playbook_labels_reach_draft_analytics`.
- **Changed tests (no weakened assertions):** Inspected all 35 changed test files in `2d9899b..a9edf04`. No assertion was silently weakened and no new skip was introduced; existing E2E tests that gained `install_run_sessions` keep real `verify_workspace_owner` active, and the PR #106/#107 test changes strengthened assertions (using real playbook IDs, real `usage_meter` in `_RefreshStore`, and stricter voice-feedback evidence checks).
- **Copy and page-load budgets:** Checked the `src/` diff for em dashes, "Muse" in seller-facing copy, and new page-load calls. No em dashes or seller-facing "Muse" copy were introduced, and `/profile` eliminated a redundant workspace read via `data-setup-check="editor"` and `noteSetup`.

## Left open

- **Database-level pause/save/settlement atomicity (#107):** As noted in the gap analysis above and in `docs/launch/CODEX_REFRESH_JAN01.md`, closing the 2-RPC pause-to-allocation window or adding a retry/reconciler for a failed `muse_finish_operation` after a committed save would require SQL or durable-job changes outside this review's scope.
- **Watched-site names in draft evidence panel:** Finding 5 (`a7bfb64`) fixes `inspired_by_competitor` for watched-site experiment suggestions, while `campaigns._competitors()` still resolves `inspired_by` entries only against `research.similar_businesses` by ID (not watched sites by URL), so watched-site names are not shown as `"Similar business"` chips in Create's draft evidence sidebar. Left untouched as a non-blocking follow-up.
- **No `watchlist_store.py` / watchlist SQL / `remove_competitors_from_workspace` edits:** Left untouched per the brief while another Antigravity branch works on watchlist removal.
