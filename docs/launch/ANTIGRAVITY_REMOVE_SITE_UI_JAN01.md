# Antigravity: Remove Button for Every Watched Site (Jan 1)

**Branch:** `gemini/remove-site-ui-jan01` (from `03df518` / `b4ae893`, Release PR #105)
**Worktree:** `/Users/nav/muse-worktrees/remove-site-ui-jan01`

## What the seller sees on each page

### 1. Profile (`/profile`, "Sites you watch")
- **Per-site Remove button (`src/api/static/profile.js`):** every watched site row in `#pfCompList` now has a quiet text button labeled `Remove` (`pf-btn pf-btn-quiet pf-btn-sm pf-comp-remove-btn`, never filled, preserving Profile's one-filled-button rule). Its accessible name includes the site: `Remove <site name>`.
- **Request and owner binding:** clicking `Remove` disables the button (`Removing...`) and sends `POST /api/v1/competitors/saved/remove` with `{urls: [<site url>]}`, `credentials: 'same-origin'`, `Content-Type: application/json`, and `X-Muse-Owner` set to the owner the page loaded for (`loadedOwner` / `renderedOwner`).
- **Success:** the row leaves `#pfCompList` (if it was the last site, the existing empty state appears), `#pfCompStatus` reads `<site name> removed from your watchlist.` (no promise about when stored data is deleted), and `profile.js` adopts the returned version and dispatches `muse:workspace-version` with `{owner, version, competitorEntries}` (always an array, falling back to the remaining merged competitors if `preferences.competitor_entries` was absent) so an immediate context save in `#smContextPanel` has zero 409s and never re-adds the removed site.
- **409 conflict and other errors:** a 409 triggers one fresh workspace read (`window.museAccount.loadWorkspace(ownerAtStart)` with a `GET /api/v1/account/workspace` fallback) followed by one retry of `POST /api/v1/competitors/saved/remove`. Any other failure (or a failed retry) keeps the row in place, restores the button, and shows `We couldn't remove <site name>. Try again.` in `#pfCompStatus`.
- **Account or mode switch mid-request:** `removeCompetitors` checks `ownerAtStart` against `currentUser`, `loadedOwner`, `window.museModes.bindAsyncGuard()`, `window.museAccount.getSnapshot()`, and `isSampleMode()` before and after each await, and `muse:account-change` / `museModes.subscribe` clear `loadedOwner` immediately on owner or mode change. Late answers are ignored cleanly so the new account's watchlist, status line, and workspace version stay untouched.
- **Zero new calls on page load:** `/profile` load calls are unchanged (`tests/test_api_calls_per_page_e2e.py` passes with existing ceilings).

### 2. Setup's Market step (`/welcome`, "Similar businesses")
- **Tracking already-saved sites (`src/api/static/welcome.js`):** from the workspace already loaded during `initWelcomePage()` (`server.doc.onboarding.competitors` and `server.doc.preferences.competitor_entries`, zero new load calls), setup records every active watched URL in `savedWatchKeys` and marks matching `similar_businesses` entries with `_watchSaved = true`. On a revisit after a prior watch decision or completed setup, saved sites start checked and unsaved sites start unchecked; unticking `Watch for changes (free)` no longer clears `_watchSaved`.
- **Removing on Continue (`#wkToAudiencesBtn`):** when the seller presses `Not similar` or unticks `Watch for changes (free)` on a site that was already saved (`_watchSaved === true`), pressing Continue calls `POST /api/v1/competitors/saved/remove` with `{urls: [...]}` and `X-Muse-Owner` set to the active owner (with one 409 retry after a fresh read, owner/mode guard, local state cleanup, and `muse:workspace-version` dispatch) before saving any newly ticked sites.
- **Never-saved sites make no remove call:** pressing `Not similar` or unticking `Watch for changes (free)` on a site that was never saved (`_watchSaved !== true`) makes zero `POST /api/v1/competitors/saved/remove` calls.
- **Remove failure:** if removal fails, setup stays on Market, keeps `_watchSaved = true` so Continue can retry, and shows `We couldn't remove <site name>. Try again.` (or `We couldn't update your watchlist. Try again.` for multiple sites) in `#wkMarketError`.

### 3. Asset version bumps and test pins
- `src/api/static/profile.html`: `profile.js?v=20261231-owner2` -> `profile.js?v=20270101-rm1`
- `src/api/static/welcome.html` and `src/api/static/index.html`: `welcome.js?v=20261229-rc1` -> `welcome.js?v=20270101-rm1`
- Updated test version pins in:
  - `tests/test_claude_files_a11y_e2e.py`
  - `tests/test_voice_editor_e2e.py`
  - `tests/test_market_workspace_e2e.py`
  - `tests/test_analytics_and_home_exp_e2e.py`
  - `tests/test_typed_results_ui_e2e.py`
  - `tests/test_ad_loop_links.py`
  - `tests/test_starter_and_scan_fixes_dec28.py`
  - `tests/test_setup_failure_recovery_e2e.py`
  - `tests/test_whole_loop_e2e.py`

## Verification commands and results

### 1. JavaScript syntax check
```bash
node --check src/api/static/profile.js && node --check src/api/static/welcome.js
```
Result: exited 0 (no syntax errors).

### 2. Ruff lint and format checks
```bash
PYTHONDONTWRITEBYTECODE=1 /Users/nav/meta-smb-gtm/.venv/bin/ruff check tests/test_remove_site_ui_e2e.py scripts/remove_site_ui_mutations.py tests/test_claude_files_a11y_e2e.py tests/test_voice_editor_e2e.py tests/test_market_workspace_e2e.py tests/test_analytics_and_home_exp_e2e.py tests/test_typed_results_ui_e2e.py tests/test_ad_loop_links.py tests/test_starter_and_scan_fixes_dec28.py tests/test_setup_failure_recovery_e2e.py tests/test_whole_loop_e2e.py && /Users/nav/meta-smb-gtm/.venv/bin/ruff format --check tests/test_remove_site_ui_e2e.py scripts/remove_site_ui_mutations.py tests/test_claude_files_a11y_e2e.py tests/test_voice_editor_e2e.py tests/test_market_workspace_e2e.py tests/test_analytics_and_home_exp_e2e.py tests/test_typed_results_ui_e2e.py tests/test_ad_loop_links.py tests/test_starter_and_scan_fixes_dec28.py tests/test_setup_failure_recovery_e2e.py tests/test_whole_loop_e2e.py
```
Result: `All checks passed!` and `11 files already formatted`.

### 3. New browser E2E tests, API call ceilings, and own-home full-workspace E2E
```bash
NO_PROXY=127.0.0.1,localhost PYTHONDONTWRITEBYTECODE=1 /Users/nav/meta-smb-gtm/.venv/bin/python -m pytest tests/test_remove_site_ui_e2e.py tests/test_api_calls_per_page_e2e.py tests/test_own_home_full_workspace_e2e.py -q
```
Result: `7 passed in 95.57s` (0 failed, 0 skipped; all page ceilings unchanged).

### 4. Tests for every changed file (pin-updated suites, one-filled-button check, a11y, secrets)
```bash
NO_PROXY=127.0.0.1,localhost PYTHONDONTWRITEBYTECODE=1 /Users/nav/meta-smb-gtm/.venv/bin/python -m pytest tests/test_remove_site_ui_e2e.py tests/test_frontend_followups_e2e.py tests/test_ad_loop_links.py tests/test_starter_and_scan_fixes_dec28.py tests/test_analytics_and_home_exp_e2e.py tests/test_typed_results_ui_e2e.py tests/test_setup_failure_recovery_e2e.py tests/test_voice_editor_e2e.py tests/test_market_workspace_e2e.py tests/test_claude_files_a11y_e2e.py tests/test_no_secrets_committed.py -q
```
Result: `34 passed in 100.34s` (0 failed, 0 skipped).

### 5. Home watchlist, setup loop, and whole-loop E2E tests
```bash
NO_PROXY=127.0.0.1,localhost PYTHONDONTWRITEBYTECODE=1 /Users/nav/meta-smb-gtm/.venv/bin/python -m pytest tests/test_any_business_home_e2e.py tests/test_setup_loop_e2e.py tests/test_whole_loop_e2e.py -q
```
Result: `17 passed in 56.15s` (0 failed, 0 skipped; 31 regenerated tracked PNGs under `docs/launch/screenshots/` were restored from `HEAD` afterward).

### 6. Mutation checks (`scripts/remove_site_ui_mutations.py`)
```bash
NO_PROXY=127.0.0.1,localhost PYTHONDONTWRITEBYTECODE=1 /Users/nav/meta-smb-gtm/.venv/bin/python -c "import scripts.remove_site_ui_mutations; print('import ok')" && NO_PROXY=127.0.0.1,localhost PYTHONDONTWRITEBYTECODE=1 /Users/nav/meta-smb-gtm/.venv/bin/python scripts/remove_site_ui_mutations.py
```
Result: `import ok`, `Baseline: 3 passed in 12.37s`, **`Caught 8/8 mutations`**:
1. `profile: omit publishWorkspaceVersion after remove` (`src/api/static/profile.js`) -> caught by `test_profile_remove_site_flows_e2e`.
2. `profile: drop 409 retry after fresh workspace read` (`src/api/static/profile.js`) -> caught by `test_profile_remove_site_flows_e2e`.
3. `profile: skip mid-request owner and mode switch guard` (`src/api/static/profile.js`) -> caught by `test_profile_remove_site_flows_e2e`.
4. `profile: render Remove button as filled primary button` (`src/api/static/profile.js`) -> caught by `test_profile_remove_site_flows_e2e`.
5. `profile: omit site name from Remove button accessible label` (`src/api/static/profile.js`) -> caught by `test_profile_remove_site_flows_e2e`.
6. `welcome: skip POST /competitors/saved/remove on Market revisit` (`src/api/static/welcome.js`) -> caught by `test_setup_market_revisit_remove_site_e2e`.
7. `welcome: send remove even for never-saved dismissed sites` (`src/api/static/welcome.js`) -> caught by `test_setup_market_revisit_remove_site_e2e`.
8. `welcome: clear _watchSaved when unticking Watch for changes` (`src/api/static/welcome.js`) -> caught by `test_setup_market_revisit_remove_site_e2e`.

## Left open

- **Full gate (`make check`):** left for the coordinator per the brief.
- **No other pages modified:** Home's `#sellerList` and `/digest` still link sellers to `/profile#competitors` ("Manage sites you watch") to add or remove ordinary watched sites, keeping zero new calls on those pages.
- **Hosted SQL and flag:** unchanged (`supabase/migrations/watchlist_forget.sql` and `WATCHLIST_AUTO_CHECK_ENABLED` still wait on Nav's explicit OK).
