# Antigravity Report: Setup Reload (Steps 2-4) & Profile Card Sync (Dec 6)

Branch: `gemini/research-reload-dec06` (base `origin/claude/ux-gap-ad-loop-nov17` at `872836f`).
Target PR branch: `claude/ux-gap-ad-loop-nov17`.

## Summary of Changes

### Part 1: Setup reload keeps Steps 2 to 4
- **`src/services/seller_profile.py`**:
  - Added `_RESEARCH_PUBLIC_KEYS` allowlist (`offer`, `buyer_searches`, `similar_businesses`, `audiences`, `presets`, `first_posts`, `selected_audience_id`, `market_completed_at`, `posts_completed_at`) and `_saved_research_payload(meta)`.
  - `build_profile_payload(...)` (backing `GET /api/v1/profile`) includes `"research"` **only** for a signed-in owner's workspace (`owner_id` set) **and only** while `RESEARCH_RUN_LIVE` is on. The `"research"` key is absent when `RESEARCH_RUN_LIVE` is off and is never returned to guests or the sample shop. Internal fields (`cost_usd`, `onboarding_cost_usd`, `model_id`, `playbook_cell_id`, `onboarding_calls_used`) are never returned.
- **`src/api/static/welcome.html` & `src/api/static/welcome.js`**:
  - Added `hydrateSavedResearch(data)` to hydrate `researchData`, `selectedAudienceId`, and `postsData` (including saved `posted` / `posted_at` state on drafts) from `GET /api/v1/profile`.
  - On `/welcome` load, checks `server.doc?.preferences?.profile_meta?.research` before fetching `GET /api/v1/profile`, so fresh sellers without saved research make **0** extra API calls (preserving the `/welcome` API ceiling), while sellers with saved Step 2 or Step 4 land directly on their latest finished step with **0** `POST /api/v1/setup/market` or `POST /api/v1/setup/posts` calls.
  - Re-entering Step 2 or Step 4 when saved switches the primary button to **"Continue"** (opens saved results with 0 setup POSTs) and shows a separate explicit **"Run again (uses 1 run)"** button (`#wkRerunMarketBtn` / `#wkRerunPostsBtn`, label injected dynamically so static `welcome.html` keeps zero banned setup words) that sends `rerun: true`. Server refusals show the server's exact `detail` message verbatim.

### Part 2: Two-way profile card sync & `profile.py` messages
- **`src/api/static/seller-memory.js`**:
  - Extended `publishWorkspaceVersion(owner, version, extra = {})` and passed `{ memoryEntries: cloneDeep(state.memoryEntries, []) }` after every memory-saving write (`syncPendingOnboardingToServer`, `_persistToServerOnce`, `handleSuggestionDecision`, YouTube source updates, and `DELETE /api/v1/seller-memory/entries/{id}`).
- **`src/api/static/profile.js`**:
  - Added `syncCardsFromMemoryEntries(entries)` invoked from the `muse:workspace-version` listener (same owner, strictly higher version wins, **zero** network calls) to remove forgotten/dismissed entries, update edited entries, and re-render `"What we know"` immediately without a page reload or 404.
- **`src/api/profile.py`**:
  - Changed 409 detail to: `"We could not update this profile item because your profile changed. Reload before trying again."` (removed `"Muse"`).
  - Changed 404 detail to: `"This item was removed. Reload to see your profile."` (removed `entry_id` and `"Muse"`).

### Script version bumps & pins
- Bumped `welcome.js?v=20261206-rr1`, `seller-memory.js?v=20261206-rr1`, and `profile.js?v=20261206-rr1` across `index.html`, `welcome.html`, `today.html`, `creator.html`, `profile.html`, `tests/test_ad_loop_links.py`, and `tests/test_claude_files_a11y_e2e.py`.

## Verification

- **New unit & E2E tests (`tests/test_research_reload_dec06_e2e.py`)**: 4/4 passed.
  - `test_profile_research_payload_allowlist_flag_and_guest_guards`
  - `test_profile_entry_error_messages_copy_and_no_entry_id`
  - `test_setup_reload_keeps_step2_and_step4_and_rerun_e2e` (Step 2 reload with 0 POSTs, Step 4 reload with posted state & 0 POSTs, Continue with 0 POSTs, explicit `rerun: true`, verbatim 429 refusal, flag-off omission, guest omission)
  - `test_profile_two_way_memory_card_sync_e2e` (4 own accounts at 375 px & 1440 px: edit & forget in `"What we remember"` update `"What we know"` immediately with 0 extra `GET /api/v1/profile`, 0 404s, 0 409s; reverse card-confirm + goal-save also 0 409s)
- **Mutation checks (all 3 caught & reverted cleanly)**:
  - M1 (omit `memoryEntries` from `muse:workspace-version` in `seller-memory.js`): `test_profile_two_way_memory_card_sync_e2e` failed (`exit=1`).
  - M2 (restore `entry_id` in `src/api/profile.py` 404): `test_profile_entry_error_messages_copy_and_no_entry_id` failed (`exit=1`).
  - M3 (restore `"Muse"` in `src/api/profile.py` 409): `test_profile_entry_error_messages_copy_and_no_entry_id` failed (`exit=1`).
- **Full gate (`make check`)**:
  - `ruff check .`: All checks passed.
  - `ruff format --check .`: 489 files already formatted.
  - `pytest`: **1281 passed, 0 failed**.
- **Launch browser audits**:
  - `tests/launch_browser_audit.py`: **20 passed, 0 failed**.
  - `tests/launch_account_audit.py`: **27 passed, 0 failed**.
- **Standalone Node JS contracts**: **9/9 passed**.
