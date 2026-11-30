# Antigravity Report: Phone and Keyboard Pass (Nov 29)

- **Branch:** `gemini/mobile-keyboard-nov29` (branched from `origin/claude/ux-gap-ad-loop-nov17` at `43a2797`, after Codex merged `gemini/one-shell-nov29`)
- **Worktree:** `/Users/nav/muse-worktrees/mobile-keyboard`
- **Brief:** `docs/launch/antigravity-mobile-keyboard-nov29.md`
- **Scope hygiene:** Only our owned files were edited, plus script/link version query lines in `src/api/static/index.html` and `src/api/static/welcome.html`. Zero body, style, or logic edits were made to Claude's or Codex's files.

---

## 1. What We Fixed (Before and After)

### Keyboard and Dialog Focus
- **`src/api/static/account.js` (Tab trap skipped links):**
  - **Before:** The dialog `keydown` Tab handler queried only `button`, `input`, and `[tabindex]`, omitting `a[href]`, `select`, and `textarea`. Pressing `Tab` from `Refresh account` jumped back to the close button and skipped `Terms`, `Privacy`, and `Edit setup`.
  - **After:** The Tab trap queries `a[href]`, `button`, `input`, `select`, `textarea`, and `[tabindex]:not([tabindex="-1"])`, filtered for visibility, so every link and control in sign-in, sign-up, and signed-in account modes is reachable by keyboard and wraps cleanly on both `Tab` and `Shift+Tab`.
- **`src/api/static/account.js` and `src/api/static/muse-shell.js` (375 px mobile menu focus return loss):**
  - **Before:** Opening `Sign in`, `Create free account`, or `Plans` from inside the collapsed 375 px mobile header menu triggered `closeMobileNav()`, hiding the opener button. Pressing `Escape` tried to focus the hidden opener, dropping keyboard focus to `<body>`.
  - **After:** Both `account.js` (`close` listener with `lastOpener`) and `muse-shell.js` (`bindDialogFocusReturn`) check whether the saved opener is still visible; if it lives inside the collapsed `header.ms-topbar`, focus returns to the visible `.ms-menu-btn` toggle instead of `<body>`.
- **`src/api/static/today.css`, `src/api/static/creator-feedback.css`, `src/api/static/creator-import.css` (bare `outline: none` on inputs):**
  - **Before:** `input:focus`, `textarea:focus`, and `select:focus` set `outline: none` with a low-contrast `0.12` alpha shadow that disappears in Forced Colors / High Contrast Mode.
  - **After:** Replaced `outline: none` with `outline: 2px solid #1b6e44; outline-offset: 2px;` on `:focus-visible`, paired with a clearer focus shadow.
- **`src/api/static/muse-shell.css`, `src/api/static/account.css`, `src/api/static/first-ad.css`, `src/api/static/legal/legal.css` (focus ring coverage and contrast):**
  - **Before:** `muse-shell.css` used `#c59341` for global `:focus-visible` (2.65:1 on `#faf8f5`, under WCAG 1.4.11's 3:1 floor); `account.css` used `#73996c` and omitted `a:focus-visible`; `legal.css` styled `a:focus-visible` but not `button:focus-visible` (leaving the footer analytics switch unstyled); `first-ad.css` relied on browser defaults.
  - **After:** Unified visible `:focus-visible` rings to `#1b6e44` (~5.9:1 on light paper/white) across `muse-shell.css`, `account.css` (including links), and `first-ad.css`, and added `button:focus-visible` alongside `a:focus-visible` in `legal.css`.
- **Modal backdrop scroll containment (`account.css`, `muse-shell.css`, `today.css`, `progress.html`):**
  - **Before:** Open dialogs allowed scroll chaining to the underlying page.
  - **After:** Added `overscroll-behavior: contain` on modal dialogs and `overflow: hidden; overscroll-behavior: contain` on `::backdrop` (without locking `html`/`body` scroll).

### Phone (375 px): Tap Targets, Body Text, Overflow, and Sticky Inputs
- **Sticky footer covering focused inputs on `/create` (`src/api/static/creator-wizard.css`):**
  - **Before:** `footer.flow-footer` (`position: sticky; bottom: 0`) covered focused inputs (`#sellerName`, `#productCollection`, `#productPrice`, `#productLink`) by 7 to 45 px at 375 px and 1440 px.
  - **After:** Added `scroll-padding-top: 88px; scroll-padding-bottom: 120px;` on `html`, `scroll-margin` on form controls, and `main:has(input:focus, textarea:focus, select:focus) .flow-footer { position: static; box-shadow: none; }` so `.flow-footer` never covers a focused input while staying sticky when browsing or clicking `#nextButton`. Added `html { scroll-padding-top: 84px; }` in `muse-shell.css` for the sticky header.
- **Unstyled and undersized primary/dialog controls (`account.css`, `muse-shell.css`, `today.css`, `creator.css`, `creator-import.css`, `digest.css`, `first-ad.css`, `progress.html`, `analytics.js`, `legal/legal.css`):**
  - **Before:**
    - `Manage subscription` (`.ma-secondary.ma-manage-sub`) had no CSS rule in `account.css` and rendered as a 151x27 px unstyled button.
    - Account close button `.ma-close` was 16x39 px; `.ma-primary` was 43 px and `.ma-google` / inputs were 41 px at 375 px; `.ma-tabs button` was 32 px.
    - `#pgOpenLogBtn` on `/progress` was 32.6 px tall; `#pgSubmitBtn` and `#pgCancelBtn` were 35 px tall; `.pg-form` inputs were 42 px tall.
    - On `/today`, `#closeSetup` was 29x30 px, channel buttons were 33 px tall, `.quiet` / `.ms-primary.ms-small` links were 30 to 32 px tall at 375 px.
    - `header.ms-topbar .ms-brand` was 32 px tall at 375 px; legal page header nav links were 22 px tall; the footer `Turn off analytics` button injected by `analytics.js` had `padding: 0` (20 px tall).
  - **After:**
    - Styled `.ma-dialog .ma-secondary` cleanly and raised `.ma-close`, `.ma-primary`, `.ma-secondary`, `.ma-google`, `.ma-dialog input`, and mobile `.ma-account-button` / `.ma-signup-button` to `>= 44 px`, while keeping vertical spacing inside `.ma-dialog` compact on `<= 600 px` viewports so the signup dialog fits a 375x667 phone screen without internal scroll.
    - Raised `.ms-topbar .ms-brand`, `.ms-close`, `.ms-primary`, `.ms-secondary`, `.ms-brief-toggle`, `.ms-context-toggle`, `.muse-image-sources` buttons, `.muse-image-card button`, `/today` main controls + `#closeSetup`, `/create` controls, `/digest` CTA/tabs, `/progress` `#pgOpenLogBtn` / `#pgSubmitBtn` / `#pgCancelBtn` / form inputs, legal mobile nav links, and the `analytics.js` footer toggle button to `>= 44 px` on phone (375 px), with 0 px sideways overflow on all 10 pages.
- **Body prose below 14 px:**
  - **Before:** Secondary paragraphs and footers dropped to 12 to 13.8 px (`.ma-dialog p` 12.5 to 13 px, `/today` `.tip` / `#draftStatus` / `#visualDirection` / `#sceneNote` / `.results p` 12.5 to 13.5 px, `/create` `.small` / `.import-box > p` / `.try-next` copy 12 px, `/digest` `.dg-status` / `.dg-reco p` / `.dg-draft-banner` / `.dg-note` 12.5 to 13.8 px, `/first-ad` `.fa-small` 13.3 px, `/progress` `.pg-kpi-sub` / `.pg-item-date` / modal copy 12 to 13.6 px, and `footer.site-footer` 12.5 px across owned and legal pages).
  - **After:** Raised body copy, form hints, dialog text, and footers across all owned pages and dialogs to `>= 14 px`.

### Computed Color Contrast
- **`src/api/static/today.css` & `src/api/static/account.css`:** Darkened `--muted` / muted text from `#687167` (4.27:1 on `#edece4` empty photo frame, failing 4.5:1) to `#535d53` (5.85:1 on `#edece4`, 6.3:1 on `#f6f3eb`, 6.9:1 on `#fffefa`).
- **`src/api/static/creator.css`:** Darkened `--muted` from `#64736a` (4.07:1 on `#eae8df` and 4.20:1 on `#e9ede1`) to `#4d5c53` (5.7:1+ on `#eae8df`), darkened `--accent` from `#b44e35` (4.19:1 on `#eae8df`) to `#9a3e28` (5.5:1+), and darkened `.draft-sep` to `#5e5a50`.
- **`src/api/static/progress.html`:** Darkened `.pg-kpi-sub`, `.pg-item-date`, and `#pgTimelineCount` from `#888277` (3.81:1 on `#fff`, failing 4.5:1) to `#5d584e` (6.9:1 on `#fff`).
- **`src/api/static/digest.css` & `src/api/static/first-ad.css`:** Darkened `--text-muted` from `#615e57` to `#54514b` (7.4:1 on `#fff`), replaced `.dg-card.paused { opacity: 0.7 }` (which pushed muted text below 4.5:1) with a subtle surface background, and darkened `.fa-muted` to `#4d5c53`.

### Reduced Motion (`prefers-reduced-motion: reduce`)
- Added `@media (prefers-reduced-motion: reduce)` blocks to `account.css`, `creator-feedback.css`, and `creator-import.css` (all previously had zero reduced-motion rules despite active transitions/transforms).
- Expanded existing reduced-motion blocks in `muse-shell.css` and `today.css` to remove spatial `transform` / hover movement transitions as well as keyframe animations.

---

## 2. Claude's-File Findings (Not Edited)

Reported for Claude with exact element, file, problem, and recommended fix (none of these files were edited beyond the allowed script/link version lines in `index.html` and `welcome.html`):

1. **Unnamed text input on Home (`/`):**
   - **Element & file:** `input#jrSteerInput` in `src/api/static/index.html:1313`
   - **Problem:** Has only a `placeholder` attribute and no `<label>`, `aria-label`, or `aria-labelledby`.
   - **Suggested fix:** Add a visible `<label for="jrSteerInput">` or `aria-label="Ask Muse what to do next"` on `#jrSteerInput`.
2. **Custom `<div>` dialogs lack keyboard focus management:**
   - **Elements & file:** `#smMemoryModalBackdrop` (`src/api/static/seller-memory.js:2174-2201`) and `#smConflictModalBackdrop` (`src/api/static/seller-memory.js:2528-2660`).
   - **Problem:** Both render as `<div role="dialog" aria-modal="true" hidden>` instead of native `<dialog>`. Neither moves focus inside on open, traps `Tab`/`Shift+Tab`, closes on `Escape`, or returns focus to the triggering button on close. `#smConflictModalBackdrop` also lacks `aria-labelledby` or `aria-label`.
   - **Suggested fix:** Convert both to native `<dialog>` opened with `showModal()` (which automatically inherits `muse-shell.js` focus management and native `Escape` handling) and give `#smConflictModalBackdrop` an `aria-labelledby` pointing to its heading.
3. **Computed contrast failures on Home (`/`):**
   - **`p.eyebrow`** (`src/api/static/index.html:225,1105`): `#b85d19` on `#fdf3eb` measures **4.16:1** (< 4.5:1). Suggested fix: darken foreground to `#9a480f` (~5.6:1).
   - **`p.jr-eyebrow`** (`src/api/static/portal-journey.css:17`, `index.html:1190`): `#b85d19` on `#fbeadf` measures **3.88:1** (< 4.5:1). Suggested fix: darken `--c4` text color to `#94440d` (~5.4:1).
   - **`p.jr-loop-caption`** (`src/api/static/portal-journey.css:129`, `index.html:1217`): `#b7791f` on `#faf8f5` measures **3.43:1** (< 4.5:1). Suggested fix: darken caption text to `#7c510d` (~6.5:1).
   - **Step badge `4` in `.jr-loop`** (`src/api/static/portal-journey.css`, `#ffffff` on `#b7791f`): measures **3.64:1** (< 4.5:1). Suggested fix: darken badge fill to `#8b5b10` (~5.8:1 with white text).
4. **Undersized primary/main-flow tap targets at 375 px:**
   - **`button#jrSteerSubmitBtn`** (`src/api/static/index.html:1314`): inline `min-height:42px` renders at 42 px (< 44 px). Suggested fix: bump to `min-height:44px` (and same on `#jrSteerInput`).
   - **`button#smExpandContextBtn` and `button#smSaveDefaultBtn`** (`src/api/static/seller-memory.js:1438,1621`, `src/api/static/seller-memory.css:186`): `.sm-btn` renders at 36 px tall (< 44 px). Suggested fix: set `min-height: 44px` on `.sm-btn` inside `@media (max-width: 760px)`.
   - **`button.jr-chip-btn`** (`src/api/static/reco-actions.css:586`, `index.html:1319-1322`): renders at 27.2 px tall on 375 px. Suggested fix: add `min-height: 44px` on mobile.
5. **Small body/hint text (< 14 px) and missing reduced-motion guards:**
   - `p.jr-loop-caption` (13.1 px in `portal-journey.css:129`), `p.sm-sub` (13.4 px in `seller-memory.css:36`), `p.sample-format-meta` / `p.sample-format-disclaimer` (12.8 px in `index.html`), and `.wk-hint` (12.5 px in `welcome.css:229`). Suggested fix: raise to `14px` (0.875rem).
   - `src/api/static/reco-actions.css`: has 5 transitions/animations and zero `@media (prefers-reduced-motion: reduce)` guards. Suggested fix: add a reduced-motion media block disabling transitions/transforms.

---

## 3. Asset Version Bumps (`20261129-ag2`)

Bumped from `20261129-ag1` (and earlier versions) to `20261129-ag2` so all changes bust caches on top of the merged `one-shell` branch:
- `account.css?v=20261129-ag2`, `account.js?v=20261129-ag2`, `analytics.js?v=20261129-ag2`, `muse-shell.css?v=20261129-ag2`, `muse-shell.js?v=20261129-ag2` on `index.html`, `welcome.html`, `today.html`, `creator.html`, `digest.html`, `first-ad.html`, `progress.html`.
- `today.css?v=20261129-ag2` on `today.html`.
- `creator.css?v=20261129-ag2`, `creator-import.css?v=20261129-ag2`, `creator-feedback.css?v=20261129-ag2`, `creator-wizard.css?v=20261129-ag2` on `creator.html`.
- `digest.css?v=20261129-ag2` on `digest.html` and `progress.html`.
- `first-ad.css?v=20261129-ag2` on `first-ad.html`.
- `legal.css?v=20261129-ag2` and `analytics.js?v=20261129-ag2` on `legal/privacy.html`, `legal/terms.html`, `legal/refunds.html`.
- Updated version pin assertions in `tests/test_one_shell_e2e.py`, `tests/test_legal_links_and_shell_e2e.py`, `tests/test_both_walkthrough_e2e.py`, `tests/test_state_aware_copy.py`, and `tests/test_signup_followup_e2e.py`, and added full pins in `tests/test_mobile_keyboard_e2e.py`.

---

## 4. What Could Not Be Tested Without a Real Screen Reader or Physical Phone

- **Live screen reader announcements (VoiceOver on macOS/iOS, NVDA/JAWS on Windows, TalkBack on Android):** Automated Playwright checks verify DOM roles, `aria-labelledby`, `aria-label`, `aria-live`, and focus order, but cannot verify actual speech phrasing, announcement timing collisions between `role="status"` live regions and dialog open/close announcements, or virtual-cursor navigation quirks in Safari/VoiceOver.
- **Physical mobile OS virtual keyboard viewport resizing:** Headless Chromium at 375x812 verifies sticky-footer clearance (`main:has(input:focus...)`) and zero horizontal overflow, but does not simulate iOS Safari `visualViewport` shrink/scroll behavior when the native touch keyboard opens.
- **OS-level Forced Colors / Windows High Contrast Mode rendering:** We replaced `outline: none` with real CSS `outline` properties so focus rings survive Forced Colors Mode, but actual visual rendering was not inspected on Windows High Contrast or macOS Increase Contrast.

---

## 5. Mutation Checks (3 / 3 Caught and Restored)

All three required mutations were applied against clean code, verified to fail `tests/test_mobile_keyboard_e2e.py`, and restored cleanly:

1. **Remove focus return from dialogs** (`src/api/static/muse-shell.js`, disabled `target.focus(...)` in `bindDialogFocusReturn`):
   - Result: **FAILED (exit 1)** with `AssertionError: plans_375_from_menu: focus did not return to .ms-menu-btn (active=BODY#.)`. Restored cleanly.
2. **Remove one `aria-label`** (`src/api/static/muse-shell.js`, cleared `'aria-label': 'Open menu'` on `.ms-menu-btn`):
   - Result: **FAILED (exit 1)** with `AssertionError: / unnamed: ['BUTTON#.ms-menu-btn']`. Restored cleanly.
3. **Shrink one primary button below 44 px** (`src/api/static/progress.html`, shrunk `.pg-roi-banner .jr-btn-primary` / `.pg-actions .jr-btn-primary` height to 28 px):
   - Result: **FAILED (exit 1)** with `AssertionError: Progress submit too small: {'x': 237.984375, 'y': 720.046875, 'width': 98.015625, 'height': 28}`. Restored cleanly.

---

## 6. Verification Gate Results (verified on `7ce0b26`)

- **Full `make check` with PGlite:**
  - Command: `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite make PY=/Users/nav/meta-smb-gtm/.venv/bin check`
  - Result: **`ruff check .` passed, `ruff format --check .` passed (404 files), `1125 passed, 0 failed, 0 skipped` in 577.89s** (includes `test_mobile_keyboard_e2e.py` 2/2, `test_signup_followup_e2e.py` 3/3, `test_api_calls_per_page_e2e.py` 1/1 with all per-page ceilings unchanged, `test_one_shell_e2e.py` 2/2, `test_no_secrets_committed.py`, and all PGlite SQL tests).
- **Launch account audit:** `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /usr/bin/python3 tests/launch_account_audit.py`: **27 passed, 0 failed**.
- **Launch browser audit:** `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /usr/bin/python3 tests/launch_browser_audit.py`: **20 passed, 0 failed**.
- **Node contracts (10 / 10 passed, including all 8 core contracts):**
  - `tests/account_ui_contract.cjs`: PASSED
  - `tests/creator_artist_feedback.cjs`: PASSED
  - `tests/creator_import_sprint.cjs`: PASSED (5/5)
  - `tests/creator_journey_smoke.cjs`: PASSED (7/7)
  - `tests/creator_studio_contract.cjs src/api/static/creator.js`: PASSED
  - `tests/editor_drafts_contract.cjs`: PASSED
  - `tests/muse_shell_resilience.cjs`: PASSED
  - `tests/shared_get_contract.cjs`: PASSED
  - `tests/today_studio_contract.cjs`: PASSED
  - `tests/ui_polish_contract.cjs`: PASSED
