# Antigravity Setup Loop Handoff Report (Dec 7 — PR 1)

Branch: `gemini/setup-loop-dec07` (base: `origin/claude/ux-gap-ad-loop-nov17` at `6e91120`)  
Brief: `docs/launch/antigravity-setup-loop-dec07.md` (Parts 1–4)

## What changed

1. **Part 1 — Guest home hero (`index.html`, `pricing-modal.css`, `demo-run.css`, `demo-run.js`)**
   - Made `"Read my pages"` (`#demoRunBtn`) the only filled button in `.logged-out-hero` by switching `#heroStartFreeBtn` to `.hero-btn-outline` (`background: transparent`), keeping its id, `data-hero-primary`, `data-track`, and shell-managed label.
   - Removed the pre-scan business-type chips row; chips now render inside `#demoStep1Result` after a Step 1 scan under `"We think you offer …"` as `"Not right? Pick one:"`.
   - Updated the hero subtitle to `"We check what similar sellers changed, pick one move that fits your time, and draft the post. You review it and post it yourself."`.
   - Tightened mobile hero spacing so `"Read my pages"` sits cleanly above the fold at `375 × 812`.
   - Preserved `<title>`, `<h1>`, `.hero-path`, `"Explore the free demo ↓"`, activation events, and signed-out `/` API call ceiling (`<= 8`).

2. **Part 2 — Setup hands off to the weekly loop (`welcome.css`, `welcome.js`, `today.js`, `progress.html`)**
   - **Watchlist (`welcome.js`, `welcome.css`):** Added `"Watch for changes (free)"` checkboxes to each Step 2 similar business card. Verified sites start checked; unverified sites (`verified: false`) start unchecked with a plain reason. Clicking `"Continue"` (`#wkToAudiencesBtn`) saves checked sites sequentially via `PUT /api/v1/competitors/saved` with `X-Muse-Owner`, publishes `muse:workspace-version` after the last save, and surfaces server `detail` on failure while keeping other saved sites.
   - **Edit in Create (`welcome.js`, `today.js`):** Each Step 4 draft includes `"Edit in Create"` linking to `/today?from=setup&post=<post_id>`, and `"Open Create"` (`#wkPostsOpenCreateBtn`) links to the first unposted post. `today.js` loads the post's hook, caption, CTA, channel, and format (`text_post` -> `text`, `video`/`reel` -> `video`) from the already-loaded `ws.document.preferences.profile_meta.research.first_posts` with zero extra GET calls. Missing or removed posts open Create normally with no error.
   - **Posted state (`today.js`, `welcome.js`):** Clicking `"I posted this ✓"` in `/today` on a setup post also calls `POST /api/v1/setup/posts/{id}/posted` and never creates a zero-number outcome. Completing Step 4 persists `onboarding.completed_at` via `/api/v1/onboarding/build` so own Home (`/`), `/today`, and `/api/v1/daily-brief?workspace=own` immediately recognize setup as complete.
   - **Home plan + Progress prefill (`welcome.js`, `progress.html`):** `syncFirstMoveCard` displays `"N sites: not checked yet. Checking is free."`, `"Post 2 of 3 is ready"` (linking to the next unposted setup post until all 3 are posted), and `'You posted "<title>". Log how it did'` linking to `/progress?title=<title>`. `progress.html` prefills `#pgFormTitle` and opens `#pgLogModal` when `?title=` is present.

3. **Part 3 — Test measurement (`src/api/setup_steps.py`, `src/services/seller_profile.py`, `welcome.html`, `welcome.js`, `today.js`, `creator.js`)**
   - Added `POST /api/v1/setup/feedback` in `src/api/setup_steps.py` (guarded by `RESEARCH_RUN_LIVE` -> `404` when off, plus owner and workspace version checks), persisting `research.feedback = {profile_right, post_as_is, answered_at}` and optional `research.started_at`. Allowlisted `feedback` and `started_at` in `_RESEARCH_PUBLIC_KEYS` (`seller_profile.py`).
   - Rendered the two optional one-tap questions under Step 4's first posts (`"Is this right about you?"` and `"Would you post this as-is?"`), emitting `setup_feedback` with only `{profile_right, post_as_is}`.
   - Added `edited_share` (`none`, `under_half`, `over_half`) computed client-side to `post_marked_posted` on `/today` and `/create` (never sending draft text).
   - Emitted `setup_completed` with `{minutes}` bucket (`under_5`, `under_10`, `under_20`, `over_20`) measured from first scan (`research.started_at` / local timestamp) to `posts_completed_at`.

4. **Part 4 — New items reach profile cards without reload (`src/services/seller_profile.py`, `src/api/static/profile.js`)**
   - Added `card.keys` to every card in `build_profile_cards` (`seller_profile.py`).
   - Updated `syncCardsFromMemoryEntries` in `profile.js` to place newly added `status === 'accepted'` entries onto their matching card (un-hiding if needed) or onto a trailing `"Also on your profile"` card with zero network calls, never placing `dismissed` or `proposed` entries.

## Screenshots (375 px and 1440 px)

All 10 screenshots captured locally against `127.0.0.1` via `tests/test_setup_loop_e2e.py` and visually verified with zero horizontal overflow:

- Guest hero before scan:
  - `docs/launch/screenshots/setup-loop-dec07/hero-before-375.png`
  - `docs/launch/screenshots/setup-loop-dec07/hero-before-1440.png`
- Guest hero after Step 1 scan (business-type chips under `"We think you offer …"`):
  - `docs/launch/screenshots/setup-loop-dec07/hero-after-375.png`
  - `docs/launch/screenshots/setup-loop-dec07/hero-after-1440.png`
- Step 2 similar businesses with `"Watch for changes (free)"` checkboxes (verified checked, unverified unchecked with reason):
  - `docs/launch/screenshots/setup-loop-dec07/step2-watch-375.png`
  - `docs/launch/screenshots/setup-loop-dec07/step2-watch-1440.png`
- `/today` opened from a setup post via `"Edit in Create"`:
  - `docs/launch/screenshots/setup-loop-dec07/today-from-setup-375.png`
  - `docs/launch/screenshots/setup-loop-dec07/today-from-setup-1440.png`
- Home `"This week's plan"` after setup and posting Post 1 (`"2 sites: not checked yet."`, `"Post 2 of 3 is ready"`, `'You posted "Speckled Latte Mug". Log how it did'`):
  - `docs/launch/screenshots/setup-loop-dec07/home-plan-after-setup-375.png`
  - `docs/launch/screenshots/setup-loop-dec07/home-plan-after-setup-1440.png`

## Verification

- **Full gate (`make check`):**
  - `ruff check .` — All checks passed!
  - `ruff format --check .` — All files formatted cleanly.
  - Full `pytest` suite (`1,315` tests, including `tests/test_setup_loop_e2e.py` across 4 own accounts `products`/`services`/`both`/`books` using `tests/setup_ledger_fixture.py`, `tests/test_logged_out_demo_v2_e2e.py`, `tests/test_research_reload_dec06_e2e.py`, `tests/test_api_calls_per_page_e2e.py`, `tests/test_setup_demo_state_e2e.py`, `tests/test_legal_accuracy.py`): **all passing** (zero API call ceiling increases needed).
- **Launch browser audits:**
  - `/usr/bin/python3 tests/launch_browser_audit.py`: **20 passed, 0 failed**.
  - `/usr/bin/python3 tests/launch_account_audit.py`: **27 passed, 0 failed**.
- **Standalone Node contracts (9/9 passed):**
  - `tests/account_ui_contract.cjs` — PASSED
  - `tests/muse_shell_resilience.cjs` — PASSED
  - `tests/today_studio_contract.cjs` — PASSED
  - `tests/editor_drafts_contract.cjs` — PASSED
  - `tests/creator_artist_feedback.cjs` — PASSED
  - `tests/ui_polish_contract.cjs` — PASSED
  - `tests/shared_get_contract.cjs` — PASSED
  - `tests/creator_import_sprint.cjs` — PASSED
  - `tests/creator_journey_smoke.cjs` — PASSED

## Mutation Checks (5/5 caught & reverted)

1. **M1 — Make `#heroStartFreeBtn` filled again (`hero-btn-outline` -> `hero-btn-primary` in `index.html`):**
   - Caught by `tests/test_logged_out_demo_v2_e2e.py` (`rc=1`, after hardening the hero filled-button check to inspect CSS `backgroundImage !== 'none'` in addition to `backgroundColor`). Reverted.
2. **M2 — Save every similar business, including unchecked ones (drop `site._watch === true` in `welcome.js`):**
   - Caught by `tests/test_setup_loop_e2e.py` (`rc=1`). Reverted.
3. **M3 — Drop `from=setup` handling in `today.js`:**
   - Caught by `tests/test_setup_loop_e2e.py` (`rc=1`). Reverted.
4. **M4 — Include draft text (`text: finalCopy`) in `post_marked_posted` in `today.js`:**
   - Caught by `tests/test_setup_loop_e2e.py` (`rc=1`). Reverted.
5. **M5 — Drop placing of new entries in `syncCardsFromMemoryEntries` in `profile.js`:**
   - Caught by `tests/test_research_reload_dec06_e2e.py::test_profile_two_way_memory_card_sync_e2e` (`rc=1`). Reverted.
