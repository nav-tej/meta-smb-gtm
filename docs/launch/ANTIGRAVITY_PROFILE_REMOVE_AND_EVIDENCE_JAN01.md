# Antigravity: Profile Per-Site Removal, Legacy Check Cleanup, and Watched-Site Draft Evidence (Jan 1)

**Branch:** `gemini/profile-remove-and-evidence-jan01` (from `origin/claude/ux-gap-ad-loop-nov17`, `b4ae893`)
**Worktree:** `/Users/nav/muse-worktrees/profile-remove-and-evidence-jan01`

## What changed

1. **Per-site `Remove` button on Profile's "Sites you watch" (`src/api/static/profile.js`, `src/api/static/profile.html`):**
   - Every watched-site card in `#pfCompList` now includes an accessible `Remove` button (`pf-comp-remove-btn`, `aria-label="Remove <name> from watchlist"`, 44px touch target) calling `POST /api/v1/competitors/saved/remove` with `X-Muse-Owner`.
   - Hardened `removeCompetitors(urls)` with owner and `window.museModes?.bindAsyncGuard?.()` checks so an account or workspace-mode switch mid-request never mutates the next account's `workspaceDoc`, status banner, or version.
   - Clears `openBriefKey` and local `workspaceDoc.preferences.competitor_checks` for removed URLs, disables the button (`Removing...`) while in flight, restores it with a plain error banner on failure, and shows `#pfCompEmpty` when the last watched site is removed.
   - Bumped `profile.js?v=20270101-rm1` in `src/api/static/profile.html` and updated the 3 version-pin assertions (`tests/test_claude_files_a11y_e2e.py`, `tests/test_voice_editor_e2e.py`, `tests/test_market_workspace_e2e.py`).
2. **Legacy `preferences.competitor_checks` cleanup on site removal (`src/services/saved_competitors.py`):**
   - `remove_saved_competitors()` now strips matching entries (by normalized URL and host+path key, matching `www.` variants and inner `url` fields) from `preferences.competitor_checks` in addition to `onboarding.competitors`, `preferences.competitor_entries`, and `watch.competitor_urls`.
   - Ensures removing a site deletes both `muse_private.watchlist_checks` rows (via `watchlist_store.forget_dropped_sites` / `muse_watchlist_forget`) and any legacy/manual checks inside `preferences.competitor_checks`, while keeping saved `briefs` intact.
3. **Watched-site names in Create's draft evidence sidebar (`src/services/campaigns.py`):**
   - `_competitors()` now resolves HTTP(S) URLs in `post_suggestions[*].inspired_by` (produced by paid Growth Memory refreshes when citing watched-site changes) against verified `research.similar_businesses` and active (`selected is not False`) watched sites in `preferences.competitor_entries` / `onboarding.competitors`.
   - Deduplicates by host+path key, falls back to the clean hostname without `www.` when a watched site has no display name, and ignores unselected, removed, unverified, or unknown URLs.

## Verification

- **Ruff check & format:** clean on all touched Python files.
- **Unit & API tests:** `158 passed` (`test_profile_remove_and_evidence.py`, `test_saved_competitors.py`, `test_watchlist_forget.py`, `test_campaign_posts.py`, `test_growth_memory_refresh.py`, `test_real_draft_words.py`, `test_what_works.py`, `test_no_secrets_committed.py`, with PGlite enabled).
- **Playwright E2E (127.0.0.1 only):** `21 passed` (`test_profile_remove_and_evidence_e2e.py` at 375px and 1440px including empty state, error recovery, server `forget_sites`, legacy check cleanup, and account-switch race protection; plus `test_any_business_home_e2e.py`, `test_api_calls_per_page_e2e.py`, `test_voice_editor_e2e.py`, `test_market_workspace_e2e.py`, `test_claude_files_a11y_e2e.py`).
- **Launch audits:** `27/27` `tests/launch_account_audit.py` and `20/20` `tests/launch_browser_audit.py`.
- **Node contracts:** `11/11` passed (`editor_drafts_contract`, `account_ui_contract`, `today_studio_contract`, `muse_shell_resilience`, `ui_polish_contract`, `shared_get_contract`, `creator_journey_smoke`, `creator_studio_contract`, `growth_memory_ui_contract`, `voice_ui_contract`, `research_owner`).
- **Mutations (`scripts/profile_remove_and_evidence_mutations.py`):** `Caught 7/7 mutations`.

## Zero overlap with parallel work

Touches only `profile.js`, `profile.html`, `saved_competitors.py`, `campaigns.py`, and their tests/report, with zero overlap with `codex/setup-copy-jan01`. No hosted SQL, Vercel env vars, feature flags, paid calls, or legal pages touched.
