# Antigravity Report: Move "Your context" to Profile (D3 Follow-up, Dec 4)

**Branch:** `gemini/context-to-profile-dec04` (branched from `origin/claude/ux-gap-ad-loop-nov17` at `d91f064`)
**Target PR:** `claude/ux-gap-ad-loop-nov17`
**Brief:** `docs/launch/antigravity-context-to-profile-dec04.md`

---

## 1. Summary of Changes

Moved `#smContextPanel` ("Your context": goal, weekly time, target buyer, destination, and YouTube videos) from the signed-in own Home onto `/profile`, added a shared workspace version bus (`muse:workspace-version`) between `profile.js` and `seller-memory.js` so saves in either order never hit a 409 conflict, and updated the context panel and memory modal copy to use `"we"` (never `"Muse"`).

### Profile mount point (`src/api/static/profile.html`, `profile.css`, `profile.js`, `seller-memory.js`)
- Added `<section id="pfContextSection">` with `<div id="smContextMount"></div>` on `/profile` between **"What we know"** (`#pfCardsSection`) and **"Sites you watch"** (`#competitors`).
- Loaded `seller-memory.css?v=20261130-a11y1` and `seller-memory.js?v=20261205-cp1` on `profile.html` (and bumped `profile.js?v=20261205-cp1` and `profile.css?v=20261205-cp1`).
- Updated `renderHomeUI()` in `src/api/static/seller-memory.js` to prefer `#smContextMount` over `#journey`, rendering only `#smContextPanel` (never ranked moves or watchlist controls) and skipping `fetchRecommendations()` when neither `#loop-improve` nor `/today`/`/create` is present.
- In guest and sample modes on `/profile`, `#pfContextSection` stays hidden and `seller-memory.js` skips `GET /api/v1/seller-memory` so sample/guest API call counts remain unchanged.

### Shared workspace version (`muse:workspace-version`)
- After every successful save in `src/api/static/profile.js` (`POST /api/v1/profile/entries/{id}`, `PUT /api/v1/competitors/saved`, `POST /api/v1/competitors/saved/remove`, `PUT /api/v1/seller-memory`) and `src/api/static/seller-memory.js` (`PUT /api/v1/seller-memory`, `POST /api/v1/seller-memory/suggestions/{id}/respond`, `POST /api/v1/seller-memory/sources/youtube`, `POST /api/v1/seller-memory/sources/youtube-channel`, `DELETE /api/v1/seller-memory/entries/{id}`), both scripts dispatch:
  ```js
  window.dispatchEvent(new CustomEvent('muse:workspace-version', { detail: { owner, version } }))
  ```
- Both scripts listen for `muse:workspace-version`, adopt the higher `version` for the same `owner`, and make zero network calls in the listener.
- When `profile.js` saves a profile card entry (`POST /api/v1/profile/entries/{id}`), it includes the updated `entry` in `detail` so `seller-memory.js` updates its in-memory `memoryEntries` and `serverBaseline` immediately; a subsequent goal save from `#smContextPanel` preserves the card confirmation/edit without a 409 or silent overwrite.

### Home cleanup & `"we"` copy (`src/api/static/index.html`, `src/api/static/seller-memory.js`)
- Re-hid `#smContextPanel` in `account_own` mode on `/` (`src/api/static/index.html`), leaving own Home with only **This week's plan** and **What changed at sites you watch**.
- Replaced all seller-facing `"Muse"` strings in `#smContextPanel` and `#smMemoryModalBackdrop` with `"we"`:
  - `"What we remember"` (button and modal heading)
  - `"We rank your moves by ..."`
  - `"We use this note when we rank your moves."`
  - `"We read the title of each video you paste."`
  - `"Anything else we should know? ..."` / `"What we found on your public pages"` / `"We could not reach the server right now."`
- Bumped `seller-memory.js?v=20261205-cp1` across all five pages that load it (`index.html`, `welcome.html`, `today.html`, `creator.html`, `profile.html`) and updated version pins in `tests/test_claude_files_a11y_e2e.py` and `tests/test_ad_loop_links.py`.

---

## 2. API Call Ceilings (`tests/test_api_calls_per_page_e2e.py`)

| Page | `signed_out` | `own` | `sample` | Reason |
| --- | ---: | ---: | ---: | --- |
| `/profile` | 4 (unchanged) | **7** (was 6, +1) | 4 (unchanged) | Own mode adds 1 `GET /api/v1/seller-memory` to populate `#smContextPanel`; zero `/recommend` calls and zero idle calls over 20s |

All other pages held their existing ceilings across all 3 states.

---

## 3. Screenshots (`/profile` with "Your context", `375px` & `1440px`)

- Desktop (1440px): ![Profile 1440px](screenshots/context-to-profile-dec04/profile-1440.png)
- Phone (375px): ![Profile 375px](screenshots/context-to-profile-dec04/profile-375.png)

---

## 4. Mutation Checks (3 of 3 Caught and Reverted)

| # | Mutation injected | Failing test | Observed failure |
| --- | --- | --- | --- |
| 1 | Suppress `muse:workspace-version` dispatch in `src/api/static/profile.js` | `tests/test_own_home_full_workspace_e2e.py::test_profile_context_panel_persists_edits_youtube_and_shares_version_e2e` | `AssertionError: ('svc', 375, 409)` on goal save immediately after confirming a profile card |
| 2 | Leave `#smContextPanel` visible on own Home (`src/api/static/index.html`) | `tests/test_own_home_full_workspace_e2e.py::test_own_home_and_full_workspace_have_no_sample_dead_or_dev_copy_e2e` | `PROBLEMS 8`: `#smContextPanel visible on own /` across all 4 own accounts at `375px` and `1440px` |
| 3 | Put `"What Muse remembers"` back in `#smContextPanel` (`src/api/static/seller-memory.js`) | `tests/test_own_home_full_workspace_e2e.py::test_own_home_and_full_workspace_have_no_sample_dead_or_dev_copy_e2e` | `PROBLEMS 8`: `Muse wording inside #smContextPanel on /profile` across all 4 own accounts at `375px` and `1440px` |

---

## 5. Verification Results

- **Ruff lint & format:** `ruff check .` (All checks passed) and `ruff format --check .` (479 files already formatted).
- **Full pytest gate (`make check`):** **1,255 passed, 0 failed** (10m 43s).
- **Profile context E2E (`tests/test_own_home_full_workspace_e2e.py`):**
  - `test_own_home_and_full_workspace_have_no_sample_dead_or_dev_copy_e2e`: `PROBLEMS 0` (`#smContextPanel` hidden on own `/`, visible inside `#smContextMount` on `/profile`, zero `"Muse"` copy, zero ranked moves on `/profile`).
  - `test_profile_context_panel_persists_edits_youtube_and_shares_version_e2e`: `PROFILE_CONTEXT_SYNC_OK` across all 4 own accounts (`svc`, `prod`, `rich`, `empty`) at `375px` and `1440px` (goal, minutes, YouTube paste all persist after reload; profile card confirm + goal edit succeed in both orders with zero 409s).
- **Updated E2E suites:** `test_claude_files_a11y_e2e.py`, `test_youtube_channel_e2e.py`, `test_youtube_videos_e2e.py`, `test_any_business_home_e2e.py`, `test_seller_memory_e2e.py`, `test_api_calls_per_page_e2e.py`, `test_ad_loop_links.py`, `test_release_check.py` all passed (with the temporary Home CSS injection hacks removed from `test_claude_files_a11y_e2e.py`, `test_youtube_channel_e2e.py`, and `test_youtube_videos_e2e.py`).
- **Standalone Node JS contracts:** **9/9 passed** (`account_ui_contract.cjs`, `creator_artist_feedback.cjs`, `creator_import_sprint.cjs`, `creator_journey_smoke.cjs`, `editor_drafts_contract.cjs`, `muse_shell_resilience.cjs`, `shared_get_contract.cjs`, `today_studio_contract.cjs`, `ui_polish_contract.cjs`), plus pytest-driven `.cjs` contracts.
- **Launch Browser Audit (`tests/launch_browser_audit.py`):** **20 passed, 0 failed**.
- **Launch Account Audit (`tests/launch_account_audit.py`):** **27 passed, 0 failed**.
