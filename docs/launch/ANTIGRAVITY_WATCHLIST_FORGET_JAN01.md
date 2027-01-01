# Antigravity: Removing a Site Deletes Its Stored Checks (Jan 1)

**Branch:** `gemini/watchlist-forget-jan01` (from `2d9899b`, Release PR #105)
**Worktree:** `/Users/nav/muse-worktrees/watchlist-forget-jan01`

## What removal does now

When a competitor site leaves a seller's watchlist across both lists the app reads (`preferences.competitor_entries` and `onboarding.competitors`), the server now deletes that account's stored rows in `muse_private.watchlist_checks` right after `save_workspace` succeeds:

1. **New SQL RPC (`supabase/migrations/watchlist_forget.sql`, NOT applied):** `public.muse_watchlist_forget(p_user_id uuid, p_site_urls text[]) returns jsonb` (`security invoker`, `set search_path = ''`, executable by `service_role` only). It deletes only rows in `muse_private.watchlist_checks` matching `user_id = p_user_id` and `site_url = any(p_site_urls)`, returns `{"deleted": <count>}`, never modifies `muse_private.watchlist_schedule`, deletes nothing on a null or empty list, and raises an error if more than 50 URLs are passed.
2. **Store helpers (`src/services/watchlist_store.py`):**
   - `forget_sites(user_id, site_urls)` normalizes each URL with `normalize_competitor_url` and the same `[:300]` cut used by `build_db_check_rows`, drops empties and duplicates, makes no RPC call when nothing is left, and batches into calls of at most 50 URLs.
   - `dropped_watchlist_urls(before_doc, after_doc)` compares both `preferences.competitor_entries` and `onboarding.competitors` so any site still listed in the other list keeps its check.
   - `forget_dropped_sites(user_id, before_doc, after_doc)` calls `forget_sites` after a workspace save succeeds. If the RPC fails or is missing (before the SQL is applied), it logs one warning without URLs or the account ID and returns `False`, so removal still succeeds with the exact same response shape and the next check's prune in `muse_watchlist_save` stays as fallback.
3. **Late checks cannot bring deleted rows back (`src/api/intel.py`):**
   - Manual check (`POST /api/v1/competitors/check`, when `WATCHLIST_AUTO_CHECK_ENABLED` is on) and weekly cron (`GET /api/v1/watchlist/run`) re-read the seller's workspace once right before `save_checks` (adding at most one workspace read per account per run) and drop results and `keep_urls` for sites no longer listed.
   - If the post-crawl re-read fails, the manual check answers 503 and the weekly run records an error without calling `save_checks`.
4. **Account deletion needs no change:** `watchlist_forget.sql` creates only one function and no tables, so `supabase/migrations/account_deletion.sql` and `scripts/delete_account.py` need no update (`muse_private.watchlist_checks` and `muse_private.watchlist_schedule` are already deleted on account deletion).

## Retention rule for stored watchlist checks

- **One row per site, latest check only:** `muse_private.watchlist_checks` has primary key `(user_id, site_url)` and upserts in place, so each watched site holds only its latest check result and baseline snapshot.
- **Deleted on removal once the SQL is applied:** removing or unselecting a site across both watchlist lists deletes its row right after the workspace save succeeds, and late-finishing checks drop removed sites before saving.
- **Deleted with the account:** both `muse_private.watchlist_checks` and `muse_private.watchlist_schedule` cascade on `auth.users(id)` deletion and are explicitly deleted by `public.muse_account_deletion` and `scripts/delete_account.py`.
- **What a paused account keeps:** pausing weekly automatic checks (`POST /api/v1/competitors/auto-check` with `paused: true`) sets `muse_private.watchlist_schedule.paused = true` and clears any active lease, while keeping existing rows in `muse_private.watchlist_checks` so the seller can still view their last saved checks and resume later without losing diff baselines. Removing a site while paused still deletes that site's stored check right away.

## Every removal path and what was done

| Path | File | Action taken / why |
|---|---|---|
| `POST /api/v1/competitors/saved/remove` | `src/api/intel.py` (`remove_competitors_from_workspace`) | Calls `watchlist_store.forget_dropped_sites` after `save_workspace` succeeds (after any 409 retry). Never called before save, on failed save, when nothing was removed, or when a site stays in the other list. Response shape unchanged. |
| `PUT /api/v1/competitors/saved` | `src/api/intel.py` (`save_competitor_to_workspace`) | Accepts a single `competitor_url` and merges/adds one competitor via `merge_saved_competitor` (it does not accept a list). Still calls `watchlist_store.forget_dropped_sites` after `save_workspace` succeeds: zero RPC calls on normal adds/updates, and cleans up any legacy bare-string entry stripped during normalization. |
| `PUT /api/v1/account/workspace` | `src/api/accounts.py` (`update_workspace`) | Reuses `existing_doc` (already loaded for server-owned key preservation, zero extra reads) and calls `watchlist_store.forget_dropped_sites` after `save_workspace` succeeds when a site leaves both lists or is unselected in both. |
| `PUT /api/v1/seller-memory` | `src/api/seller_memory.py` (`save_seller_memory`) | Replaces `preferences.competitor_entries` (and `onboarding.competitors` when `competitor_entries` is sent); calls `watchlist_store.forget_dropped_sites` after `save_workspace` succeeds. |
| `POST /api/v1/onboarding/build` and `POST /api/v1/onboarding/complete` | `src/api/onboarding.py` (`complete_onboarding`) | Replaces `onboarding.competitors` (and `preferences.competitor_entries` when non-empty); calls `watchlist_store.forget_dropped_sites` after `save_workspace` succeeds in both edit and initial-save branches. |
| `PUT /api/v1/preferences` | `src/api/preferences.py` (`update_preferences`) | Replaces `doc["preferences"]` (including `competitor_entries`); calls `watchlist_store.forget_dropped_sites` after `save_workspace` succeeds. Sites still in `onboarding.competitors` keep their checks. |
| Manual check (`POST /api/v1/competitors/check`) | `src/api/intel.py` (`check_own_competitors`) | When `WATCHLIST_AUTO_CHECK_ENABLED` is on, re-reads workspace once before `save_checks` and filters results and `keep_urls` to current sites so a mid-crawl removal is never overwritten. (When the flag is off, `save_workspace` CAS already rejects stale writes with 409.) |
| Weekly cron (`GET /api/v1/watchlist/run`) | `src/api/intel.py` (`run_scheduled_watchlist_checks`) | Re-reads workspace once before `save_checks` and filters results, `keep_urls`, `sites_checked`, and `check_results` passed to paid refresh to current sites. |
| Home "Remove these examples" and Profile "Remove these examples" | `src/api/static/index.html`, `src/api/static/welcome.js`, `src/api/static/profile.js` | Both already call `POST /api/v1/competitors/saved/remove`, so they delete stored checks right away with no static-page edits. |
| Setup's "Not similar" | `src/api/static/welcome.js` | Before pressing Continue on Market, "Not similar" only sets in-memory `site._dismissed = true` before any `PUT /api/v1/competitors/saved` call, so no row exists to delete. Re-visiting Market after already saving is a static-page gap noted under "Left open" below. |
| Profile's "Sites you watch" | `src/api/static/profile.js`, `src/api/static/profile.html` | "Remove these examples" calls `POST /api/v1/competitors/saved/remove` and "Edit note" calls `PUT /api/v1/seller-memory`. Ordinary watched sites have no per-site "Remove" button yet; noted under "Left open" below because static pages are in this task's do-not-edit list. |
| All other workspace-writing routes | `src/api/setup_steps.py`, `src/api/profile.py`, `src/api/directives.py`, `src/api/campaigns.py`, `src/api/voice.py`, `src/api/growth_memory.py`, `src/api/preferences.py` (`/signals`), `src/api/seller_memory.py` (`/entries`, `/suggestions`, `/sources/youtube*`), `src/services/starter_posts.py`, `src/services/digest_preview.py`, `src/services/outcomes.py`, `src/services/lifecycle_email.py` | Audited: none modify or drop `preferences.competitor_entries` or `onboarding.competitors`, so no change is needed. |

## SQL SHA-256 and go-live lines for Nav

Checksums (`shasum -a 256`):
- `supabase/migrations/watchlist_forget.sql`: `e2d46b0180cb86c828f92a9f1b40c82761c4696287e147592465c2114926b279`
- `supabase/migrations/watchlist_forget_rollback.sql`: `7d5ff68e5132010159b6455dca58c70ac9db263524b0b1a401f02a3d28f19267`

Go-live steps to fold into `docs/launch/NAV_GO_LIVE.md` section 5 (before enabling `WATCHLIST_AUTO_CHECK_ENABLED`):

1. **Release the code first.** While `watchlist_forget.sql` is not yet applied, removing a site logs one warning without URLs or account ID and returns the normal response; the next check's prune stays as fallback.
2. **Nav (hosted SQL, explicit OK):** run `supabase/migrations/watchlist_forget.sql` (`sha256: e2d46b0180cb86c828f92a9f1b40c82761c4696287e147592465c2114926b279`) in the Supabase SQL editor. It creates no tables, so `account_deletion.sql` and `scripts/delete_account.py` need no change.
3. **Read-only SQL verification:** confirm the function exists, is `security invoker` with `search_path = ''`, and is executable only by `service_role`:
   ```sql
   select proname, prosecdef, proconfig,
          has_function_privilege('anon', oid, 'execute') as anon_exec,
          has_function_privilege('authenticated', oid, 'execute') as auth_exec,
          has_function_privilege('service_role', oid, 'execute') as svc_exec
   from pg_proc
   where pronamespace = 'public'::regnamespace
     and proname = 'muse_watchlist_forget';
   ```
   Expected row: `prosecdef = false`, `proconfig = {search_path=}`, `anon_exec = false`, `auth_exec = false`, `svc_exec = true`.
4. **Nav (flag, explicit OK):** set `WATCHLIST_AUTO_CHECK_ENABLED=true` for Production in Vercel.
5. **Coordinator:** redeploy if needed and run `scripts/release_check.py --logs --cron on --watchlist on`.
6. **Rollback:** turn `WATCHLIST_AUTO_CHECK_ENABLED` off first, then apply `supabase/migrations/watchlist_forget_rollback.sql` (`sha256: 7d5ff68e5132010159b6455dca58c70ac9db263524b0b1a401f02a3d28f19267`).

## Verification commands and results

### 1. Local PGlite SQL checks
```bash
BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite node tests/watchlist_forget_sql.mjs && BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite node tests/watchlist_sql.mjs
```
Result: `5 watchlist forget SQL checks passed` and `6 watchlist SQL checks passed`.

### 2. Ruff lint and format checks
```bash
PYTHONDONTWRITEBYTECODE=1 /Users/nav/meta-smb-gtm/.venv/bin/ruff check src/services/watchlist_store.py src/api/intel.py src/api/accounts.py src/api/seller_memory.py src/api/onboarding.py src/api/preferences.py tests/test_watchlist_forget.py scripts/watchlist_forget_mutations.py && /Users/nav/meta-smb-gtm/.venv/bin/ruff format --check src/services/watchlist_store.py src/api/intel.py src/api/accounts.py src/api/seller_memory.py src/api/onboarding.py src/api/preferences.py tests/test_watchlist_forget.py scripts/watchlist_forget_mutations.py
```
Result: `All checks passed!` and `8 files already formatted`.

### 3. New tests and tests for every changed module
```bash
NO_PROXY=127.0.0.1,localhost PYTHONDONTWRITEBYTECODE=1 BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite /Users/nav/meta-smb-gtm/.venv/bin/python -m pytest tests/test_watchlist_forget.py tests/test_auto_watchlist.py tests/test_saved_competitors.py tests/test_own_competitor_checks.py tests/test_competitor_lines.py tests/test_growth_memory_refresh.py tests/test_account_ui.py tests/test_seller_memory.py tests/test_onboarding_server.py tests/test_seller_preferences.py tests/test_account_deletion.py -q
```
Result: `124 passed in 20.75s` (0 failed, 0 skipped; includes both PGlite SQL wrappers).

### 4. Auto-watchlist Chromium E2E and review behavior tests
```bash
NO_PROXY=127.0.0.1,localhost PYTHONDONTWRITEBYTECODE=1 BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite /Users/nav/meta-smb-gtm/.venv/bin/python -m pytest tests/test_auto_watchlist_e2e.py tests/test_review_behaviors.py -q
```
Result: `9 passed in 6.52s`.

### 5. Mutation checks (`scripts/watchlist_forget_mutations.py`)
```bash
NO_PROXY=127.0.0.1,localhost PYTHONDONTWRITEBYTECODE=1 BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite /Users/nav/meta-smb-gtm/.venv/bin/python -c "import scripts.watchlist_forget_mutations; print('import ok')" && NO_PROXY=127.0.0.1,localhost PYTHONDONTWRITEBYTECODE=1 BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite /Users/nav/meta-smb-gtm/.venv/bin/python scripts/watchlist_forget_mutations.py
```
Result: `import ok`, `Baseline: 14 passed in 1.18s | 5 watchlist forget SQL checks passed`, **`Caught 8/8 mutations`**:
1. `route order: forget before save_workspace` (`src/api/intel.py`) -> caught by `tests/test_watchlist_forget.py`.
2. `still-listed site: ignore onboarding.competitors` (`src/services/watchlist_store.py`) -> caught by `tests/test_watchlist_forget.py`.
3. `still-listed site: ignore preferences.competitor_entries` (`src/services/watchlist_store.py`) -> caught by `tests/test_watchlist_forget.py`.
4. `failure path: re-raise RPC failure instead of warning and succeeding` (`src/services/watchlist_store.py`) -> caught by `tests/test_watchlist_forget.py`.
5. `late check (manual): filter with stale pre-crawl doc` (`src/api/intel.py`) -> caught by `tests/test_watchlist_forget.py`.
6. `late check (weekly run): filter with stale pre-crawl doc` (`src/api/intel.py`) -> caught by `tests/test_watchlist_forget.py`.
7. `SQL account filter: delete across all accounts` (`supabase/migrations/watchlist_forget.sql`) -> caught by `tests/watchlist_forget_sql.mjs`.
8. `SQL 50-URL cap: raise limit to 500` (`supabase/migrations/watchlist_forget.sql`) -> caught by `tests/watchlist_forget_sql.mjs`.

## Left open

- **UI per-site remove button on Profile's "Sites you watch" (`src/api/static/profile.js`):** Profile currently only exposes a remove button for old example directories (`clutch.co`, `upwork.com`, `toptal.com`), not for ordinary watched sites (and Home's `#sellerList` and `/digest` also lack per-site remove buttons). Static pages are in this task's do-not-edit list while PR #106 is open; wiring a per-site "Remove" button to `POST /api/v1/competitors/saved/remove` should be a small follow-up once static pages are unlocked.
- **UI removal when revisiting Setup's Market screen (`src/api/static/welcome.js`):** clicking "Not similar" or unchecking "Watch for changes (free)" before pressing Continue prevents the site from being saved. If a seller already pressed Continue (saving the site via `PUT /api/v1/competitors/saved`) and later goes Back or reopens `/welcome` and clicks "Not similar" or unchecks "Watch for changes (free)", `welcome.js` only updates in-memory flags and never calls `POST /api/v1/competitors/saved/remove`. Should be addressed in the same static-page follow-up.
- **Full gate (`make check`):** left for the coordinator per the brief.
- **Hosted SQL and flag:** `supabase/migrations/watchlist_forget.sql` is NOT applied and `WATCHLIST_AUTO_CHECK_ENABLED` is unchanged; both wait on Nav's explicit OK.
