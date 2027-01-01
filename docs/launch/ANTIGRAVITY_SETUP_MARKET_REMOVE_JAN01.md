# Antigravity: Setup Market Screen Removes Saved Watched Sites (Jan 1)

**Branch:** `gemini/setup-market-remove-jan01` (from `origin/claude/ux-gap-ad-loop-nov17`, `b4ae893`)
**Worktree:** `/Users/nav/muse-worktrees/setup-market-remove-jan01`

## What changed

1. **Hydrate saved watchlist state on Market load/reload (`src/api/static/welcome.js`):**
   - Added `savedMarketWatchKeys()` and `hydrateSimilarWatchFlags()` so similar businesses already present in `state.competitors` or `server.doc.preferences.competitor_entries` start with `_watchSaved = true` across Back navigation and page reloads.
   - Unchecking `"Watch for changes (free)"` updates only `site._watch` and no longer clobbers `site._watchSaved`, so Continue knows which saved sites were unchecked.
2. **Clicking `"Not similar"` removes already-saved sites on the server (`src/api/static/welcome.js`):**
   - If the site was already saved (`site._watchSaved === true`), `"Not similar"` disables the button (`Removing...`), calls `POST /api/v1/competitors/saved/remove` (with `X-Muse-Owner` and `bindAsyncGuard()` account-switch protection), updates `state.competitors`, `workspaceVersion`, `localStorage`, and `muse:workspace-version`, and only dismisses the card after the server confirms removal.
   - If the server fails, `#wkMarketError` shows the plain error and the card stays visible with the button re-enabled.
   - Before Continue (unsaved sites), `"Not similar"` remains an instant local dismiss with zero network requests.
3. **Unchecking `"Watch for changes (free)"` on a saved site and pressing Continue removes it (`src/api/static/welcome.js`):**
   - `saveCheckedSimilarBusinesses()` now batches previously saved sites that were unchecked or dismissed into one `POST /api/v1/competitors/saved/remove` call, clearing `site._watchSaved` on success or showing `#wkMarketError` and staying on Market on failure.
4. **Asset version bump:** bumped `welcome.js?v=20270101-mr1` in `src/api/static/index.html`, `src/api/static/welcome.html`, and the 6 pinned contract tests.

## Verification

- Ruff check & format: clean.
- Playwright E2E (127.0.0.1): `test_setup_market_remove_e2e.py`, `test_research_reload_dec06_e2e.py`, `test_ad_loop_links.py`, `test_setup_failure_recovery_e2e.py`, `test_starter_and_scan_fixes_dec28.py`.
- Launch audits: `27/27` `launch_account_audit.py` and `20/20` `launch_browser_audit.py`.
- Node contracts: `11/11` passed.
- Mutations (`scripts/setup_market_remove_mutations.py`): `Caught 6/6 mutations`.

No hosted SQL, Vercel flags/env vars, paid Muse calls, or legal pages changed.
