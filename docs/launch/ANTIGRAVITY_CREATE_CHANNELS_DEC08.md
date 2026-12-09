# Antigravity: Create Opens Every Channel Setup Writes For (Dec 8, round 4)

- **Branch:** `gemini/create-channels-dec08` (branched from `origin/claude/ux-gap-ad-loop-nov17` at `b2e5265`, after verifying `fe2ec7f` is an ancestor)
- **Target PR:** into `claude/ux-gap-ad-loop-nov17`
- **Brief:** `docs/launch/antigravity-create-channels-dec08.md`

## What Changed

Create (`/today`) and the content plan API now support all eight channels that setup and weekly moves write for, adding Newsletter (`email`), Pinterest (`pinterest`), and Google Business Profile (`google_business`) alongside Instagram, Facebook, X, TikTok, and LinkedIn:

1. **Server (`src/models/content_plan.py`, `src/services/content_plan.py`):**
   - Extended `Channel` to accept `email`, `pinterest`, and `google_business` and bumped `ContentPlanRequest.channels` `max_length` to 8.
   - Added validation in `ContentPost.supported_format` rejecting text-only Pinterest Pins (`A Pinterest Pin needs an image or video.`).
   - Updated `starter_plan` formats so `email` defaults to `text`, `pinterest` uses `image` / `video` (never `text`), and `google_business` defaults to `image`; CTAs never mention a profile link for the new channels.
   - Added plain, unsupported-claim-free `TIPS` for `email`, `pinterest`, and `google_business`, and added one plain format sentence for all three to `SYSTEM_PROMPT`.
   - Added verified official `GUIDANCE` sources for `pinterest` and `google_business`; left `email` without a fabricated source and updated `sources` construction in both `starter_plan` and `ContentPlanService.generate` to tolerate channels without a `GUIDANCE` entry.
   - Left Codex's two strings in `src/services/content_plan.py` untouched.
2. **Create UI (`src/api/static/today.html`, `src/api/static/today.css`, `src/api/static/today.js`, bumped to `20261208-ch2`):**
   - Added Newsletter (`email`), Pinterest (`pinterest`), and Google Business Profile (`google_business`) to `names`, default formats, `#channelTip`, `captionText()`, local starter templates, setup-post loading (`format: "newsletter"` opens on `email` as `text`), and move handoffs.
   - **Copied text rules:**
     - **Newsletter (`email`):** appends the destination link in the email text; never adds a profile-link line.
     - **Pinterest (`pinterest`):** keeps the destination URL out of the description unless the seller adds it; `#channelTip` tells the seller to put the link in the pin's destination link field, and the preview/export canvas uses a 2:3 vertical `1080 x 1620` frame.
     - **Google Business Profile (`google_business`):** keeps the destination URL out of the body unless added; `#channelTip` tells the seller to put the link in the post's button.
   - **Compact channel control (`#channelPicker`):** orders the seller's saved channels (`preferences.access.channels`) first, then the setup post's channel, then defaults; shows three primary channel buttons plus one `More channels` toggle (`aria-expanded`, `aria-controls="channelMoreTray"`), promoting the active channel into the primary row whenever the tray is closed so the pressed channel is always visible. Keeps `>= 44 px` touch targets, `ArrowLeft` / `ArrowRight` movement without losing focus, zero 375 px overflow, and exactly one pressed channel at all times.
3. **Tests:**
   - Added 21 unit & route tests in `tests/test_create_channels.py` and updated the unknown-channel test in `tests/test_create_linkedin.py`.
   - Extended `tests/test_create_saved_channel_e2e.py` and `tests/test_today_destinations_e2e.py` at 375 px and 1440 px covering saved channels, setup posts, move handoffs, copied text, `#channelTip`, 2:3 vertical Pinterest canvas, `More channels` toggle, arrow-key movement, 44 px tap targets, and zero overflow.
   - Updated the `books` account in `tests/test_setup_loop_e2e.py` to `channel: "email"` and `format: "newsletter"` so the full setup-to-Create loop exercises Newsletter directly.
   - Updated asset version pins (`today.js?v=20261208-ch2`, `today.css?v=20261208-ch2`) in `tests/test_author_walkthrough_e2e.py`, `tests/test_both_walkthrough_e2e.py`, `tests/test_one_shell_e2e.py`, `tests/test_products_walkthrough_e2e.py`, and `tests/test_mobile_keyboard_e2e.py`.

## Official Source Pages Checked

Every official page below was fetched live (HTTP 200) and read before writing `GUIDANCE` and `TIPS`:

- **Pinterest:**
  - Cited in `GUIDANCE["pinterest"]`: `https://business.pinterest.com/creative-best-practices/` (`Pinterest Ads: Creative Best Practices | Pinterest Business`, HTTP 200; recommends vertical 2:3 imagery, putting products front and center, and clear brand visibility; labeled honestly as `(ads; adapted for organic Pins)`).
  - Also checked: `https://business.pinterest.com/how-to-make-pins/` (`How to Create Pins for Business | Pinterest Business`, HTTP 200; confirms every Pin uses images or video and attaches a destination URL directly to the Pin).
- **Google Business Profile:**
  - Cited in `GUIDANCE["google_business"]`: `https://support.google.com/business/answer/7342169` (`Create & manage posts on your Business Profile - Google Business Profile Help`, HTTP 200; note that `support.google.com/business/answer/7662907` redirects directly to `answer/7342169`; confirms Updates accept text, photos, videos, and an action button with a link).
- **Newsletter (`email`):**
  - No single platform owns email newsletters, so `GUIDANCE` intentionally omits `"email"` and `ContentPlan.sources` returns `[]` for email-only plans instead of citing a vendor blog.

## Screenshots (375 px and 1440 px)

### Newsletter Post Opened From Setup

- 375 px: `docs/launch/screenshots/create-channels-dec08/newsletter-from-setup-375.png`
- 1440 px: `docs/launch/screenshots/create-channels-dec08/newsletter-from-setup-1440.png`

### Channel Control (`More channels` Expanded)

- 375 px: `docs/launch/screenshots/create-channels-dec08/channel-control-375.png`
- 1440 px: `docs/launch/screenshots/create-channels-dec08/channel-control-1440.png`

## Verification Gates

- **Full `make check`** (`BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite`):
  - `ruff check .`: All checks passed
  - `ruff format --check .`: 531 files already formatted
  - `pytest`: **1,518 passed, 0 failed, 0 skipped**
- **Launch browser audit** (`/usr/bin/python3 tests/launch_browser_audit.py`): **20 passed, 0 failed**
- **Launch account audit** (`/usr/bin/python3 tests/launch_account_audit.py`): **27 passed, 0 failed**
- **Standalone Node `.cjs` contracts (all 9 passing):**
  1. `tests/account_ui_contract.cjs`: PASSED
  2. `tests/creator_artist_feedback.cjs`: PASSED
  3. `tests/creator_import_sprint.cjs`: PASSED (5/5 scenarios)
  4. `tests/creator_journey_smoke.cjs`: PASSED (7/7 criteria)
  5. `tests/editor_drafts_contract.cjs`: PASSED
  6. `tests/muse_shell_resilience.cjs`: PASSED
  7. `tests/shared_get_contract.cjs`: PASSED
  8. `tests/today_studio_contract.cjs`: PASSED
  9. `tests/ui_polish_contract.cjs`: PASSED
  *(Parameterized `.cjs` helpers `creator_studio_contract.cjs`, `portal_demo_smoke.cjs`, and `youtube_purge_sql.cjs` also passed inside `make check`.)*

## Mutations (All 4 Failed with `rc=1`, Then Reverted Cleanly)

1. **Newsletter copy gets the profile-link line:** added `'email'` to the profile-link branch in `captionText()` (`src/api/static/today.js`) -> `tests/test_create_saved_channel_e2e.py::test_create_starts_on_the_saved_channel[375]` failed (`rc=1`, `setup-email-1` included the profile-link line). Reverted.
2. **A setup post on `pinterest` opens on Instagram:** skipped `'pinterest'` when applying `matchedSetupPost.channel` in `src/api/static/today.js` -> `tests/test_create_saved_channel_e2e.py::test_create_starts_on_the_saved_channel[375]` failed (`rc=1`, `('setup-pin-1', ['instagram'])`). Reverted.
3. **The server rejects `google_business`:** removed `"google_business"` from `Channel` in `src/models/content_plan.py` -> `tests/test_create_channels.py` failed (`rc=1`, HTTP `422 Unprocessable Content`). Reverted.
4. **The new channels sit in one row:** placed all 8 channels into `#channelPrimaryRow` in `src/api/static/today.js` -> `tests/test_create_saved_channel_e2e.py::test_create_starts_on_the_saved_channel[375]` failed (`rc=1`, `rowOverflow: True` and buttons clipped past 375 px). Reverted.
