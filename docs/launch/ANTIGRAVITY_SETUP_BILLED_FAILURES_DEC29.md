# Dec 29: Billed Setup Failures SQL + Call 1 Byte-Bounded Payload

Branch: `gemini/setup-billed-failures-sql-dec29` (from `origin/codex/setup-recovery-dec29` at `9ffc9fc`).
Scope:
- `HANDOFF_DEC28.md` "Waiting on Nav" item: draft SQL that counts billed setup failures against the shared $5/day pool (`MAKE_IT_REAL_DEC28.md` fix 2 SQL).
- `NAV_GO_LIVE.md` step 7 paid-path note: bound Call 1's seller payload in UTF-8 bytes as valid JSON so Call 1's two-attempt worst case stays well under the 125,000-micro reservation.

## Status of Hosted SQL

**NOT APPLIED.** Hosted SQL changes wait for Nav's explicit OK.
The runtime changes are backward-compatible with the currently live `setup_daily_pool.sql` (which safely accepts `p_cost_micros >= 0` on `p_success = false`) and begin debiting billed failures against `muse_private.setup_daily_spend.spent_micros` as soon as Nav applies the additive migration.

## What changed

### Additive SQL migration (not applied)
- `supabase/migrations/setup_daily_pool_billed_failures.sql`:
  - Updates `public.muse_settle_setup_call(uuid, uuid, boolean, bigint)` so any settled call with `p_cost_micros > 0` adds `p_cost_micros` to `muse_private.setup_daily_spend.spent_micros`, even when `p_success` is `false`.
  - Leaves `muse_private.setup_runs.calls_used`, `cost_micros`, `market_completed_at`, and `posts_completed_at` untouched on failure so the seller still gets their free retry.
  - Preserves `security invoker`, `set search_path = ''`, lease/UUID fencing, and `service_role`-only grants.
- `supabase/migrations/setup_daily_pool_billed_failures_rollback.sql`:
  - Restores the exact `muse_settle_setup_call` definition and grants from `setup_daily_pool.sql` while keeping all `setup_daily_spend` and `setup_runs` rows.

### Runtime cost tracking and Call 1 byte budget
- `src/clients/meta.py`:
  - Added `track_billed_micros()` (`ContextVar`) recording each dispatched chat attempt's conservative worst-case cost before the upstream request is sent, refining to actual `completion.usage` tokens when returned, and zeroing unbilled client refusals (HTTP 400/401/403/404/429).
- `src/services/research_run.py`:
  - Added `CALL1_SELLER_BLOCK_MAX_BYTES = 24_000` and `market_block_json()` so Call 1's seller block is always valid angle-bracket-escaped JSON within 24,000 UTF-8 bytes (never character-sliced mid-value). This keeps Call 1's 2-attempt worst case under `SETUP_RESERVED_MICROS` (`$0.125`) and both calls combined under `$0.25`.
  - Updated `settle_setup_call()` to pass `p_cost_micros` on failed settlements while keeping local no-accounts seller totals unchanged on failure.
- `src/api/setup_steps.py`:
  - Tracked `billed_micros = track_billed_micros()` in both `POST /api/v1/setup/market` and `POST /api/v1/setup/posts`, passing `sum(billed_micros) / 1_000_000` on failed or timed-out calls to `settle_setup_call()`.

## Apply order for Nav (once approved)

1. Deploy this code (safe before or after SQL).
2. With Nav's OK, apply `supabase/migrations/setup_daily_pool_billed_failures.sql` in the Supabase SQL editor.
3. Rollback (if ever needed): apply `supabase/migrations/setup_daily_pool_billed_failures_rollback.sql`. No data is dropped.

## Verification

- `ruff check .` and `ruff format --check`: passed.
- Unit & PGlite SQL tests (`test_setup_billed_failures_sql.py`, `test_setup_runs_sql.py`, `test_setup_billed_failures.py`, `test_setup_daily_pool.py`, `test_setup_run_ledger.py`, `test_research_run_step_a.py`, `test_research_run_step_b.py`, `test_research_run_review.py`, `test_token_cap_and_call_cache.py`, `test_run_refunds.py`, `test_usage_meter.py`, `test_no_secrets_committed.py`): 92/92 passed (real PGlite 0.4.4, including SQL rollback/reapply and SQL mutation checks).
- Playwright E2E (`test_setup_failure_recovery_e2e.py`, `test_research_run_step_c_e2e.py`): 5/5 passed.
- Audits: `launch_account_audit.py` 27/27, `launch_browser_audit.py` 20/20.
- 8/8 Node UI contracts passed.
- Mutations (`/Users/nav/muse-worktrees/.coordinator/mutations/setup_billed_failures_mutations.py`): 9/9 caught, byte-for-byte restored, unmutated re-verify 26/26 passed.
