# Antigravity Report: Accessibility Pass on Claude's Handed-Over Files (Nov 30)

- **Branch:** `gemini/claude-files-a11y-nov30` (branched from `origin/claude/ux-gap-ad-loop-nov17` at `72e3503`)
- **Worktree:** `/Users/nav/muse-worktrees/claude-files-a11y`
- **Brief:** `docs/launch/antigravity-claude-files-a11y-nov30.md`
- **Scope hygiene:** Only the four handed-over files (`seller-memory.js`, `seller-memory.css`, `portal-journey.css`, `reco-actions.css`), the `?v=20261130-a11y1` lines loading them across six HTML pages, version pins in `tests/test_ad_loop_links.py`, the new E2E test `tests/test_claude_files_a11y_e2e.py`, and this report were edited. Codex's YouTube source panel logic in `seller-memory.js`, `.jr-loop` layout, `index.html` styles/body, and `welcome.css` were left untouched.

---

## 1. Before and After

### 1. Seller-memory dialogs (`src/api/static/seller-memory.js`, `src/api/static/seller-memory.css`)
- **Before:**
  - `#smMemoryModalBackdrop` and `#smConflictModalBackdrop` rendered as custom `<div class="sm-modal-backdrop" role="dialog" aria-modal="true" hidden>` elements toggled with `.hidden`.
  - Neither moved keyboard focus inside on open, trapped `Tab` / `Shift+Tab`, closed on `Escape`, or returned focus to the triggering button on close.
  - `#smConflictModalBackdrop` had no `aria-labelledby` or accessible dialog name.
- **After:**
  - Converted both modals to native `<dialog class="sm-modal-dialog" hidden>` opened via `showModal()` (`openModalDialog`) and closed via `close()` (`closeModalDialog`), with a native `close` listener syncing `dialog.hidden = true` so existing `#smMemoryModalBackdrop[hidden]` and `#smConflictModalBackdrop[hidden]` selectors keep passing unchanged.
  - Added `id="smConflictModalTitle"` on the conflict heading and `aria-labelledby="smConflictModalTitle"` on `#smConflictModalBackdrop`.
  - Inherited `muse-shell.js` `HTMLDialogElement.prototype.showModal` focus move-in, `Tab` / `Shift+Tab` containment, native `Escape` close, and focus return to the opener (`#smOpenMemoryBtn` and `#smSaveDefaultBtn`).
  - Added `.sm-modal-dialog` and `.sm-modal-dialog::backdrop` styles with `overscroll-behavior: contain` and visible `.sm-btn:focus-visible` (`2px solid #1b6e44`).
  - Kept every button ID, label (`Keep my changes`, `Use saved elsewhere`, `Merge both edits`), and handler behavior unchanged.

### 2. Tap targets at 375 px (`src/api/static/seller-memory.css`, `src/api/static/reco-actions.css`)
- **Before:**
  - `.sm-btn` controls (`#smOpenMemoryBtn`, `#smApplyDraftBtn`, `#smSaveDefaultBtn`, `#smExpandContextBtn`) measured **36 px** tall at 375 px.
  - `button.jr-chip-btn` steering chips on Home measured **27.2 px** tall at 375 px.
- **After:**
  - Added `@media (max-width: 760px)` rules raising `.sm-btn` and `button.jr-chip-btn` to `min-height: 44px; padding: 10px 14px;`.
  - Measured at 375 px in headless Chromium: every visible `.sm-btn` measures **44 px** tall, and all four `button.jr-chip-btn` chips measure **44 px** tall, with **0 px** horizontal overflow.

### 3. Computed contrast (`src/api/static/portal-journey.css`)
Darkened `--c3` (`#b7791f` -> `#85550a`) and `--c4` (`#b85d19` -> `#96470e`) inside `.journey`, keeping the warm amber and terracotta hue family while clearing WCAG 2.1 AA (4.5:1) on every surface. Computed live in Chromium from `getComputedStyle` foreground and composited background:

| Element | Before | After | Measured colors |
| --- | --- | --- | --- |
| `p.eyebrow` (Claude's `index.html` fix verified) | 4.16:1 | **5.80:1** | `rgb(154, 72, 15)` on `rgb(253, 243, 235)` |
| `p.jr-eyebrow` | 3.88:1 | **5.60:1** | `rgb(150, 71, 14)` on `rgb(251, 234, 223)` |
| `p.jr-loop-caption` | 3.43:1 | **6.00:1** | `rgb(133, 85, 10)` on `rgb(250, 248, 245)` |
| Loop step badge 4 (`.jr-loop li.c3 span`) | 3.64:1 | **6.36:1** | `rgb(255, 255, 255)` on `rgb(133, 85, 10)` |
| Loop step badge 2 (`.jr-loop li.c4 span`) | 4.55:1 | **6.55:1** | `rgb(255, 255, 255)` on `rgb(150, 71, 14)` |

### 4. Small text raised to 14 px (`src/api/static/portal-journey.css`, `src/api/static/seller-memory.css`)
- **Before:**
  - `p.jr-loop-caption`: `0.82rem` (13.1 px).
  - `p.sm-sub`: `0.84rem` (13.4 px).
  - `.sample-format-meta` and `.sample-format-disclaimer`: `0.8rem` (12.8 px).
- **After:**
  - All four raised to `0.875rem` (**14 px** measured in Chromium at 375 px).

### 5. Reduced motion (`src/api/static/reco-actions.css`, `src/api/static/portal-journey.css`)
- **Before:**
  - `reco-actions.css` had five transition rules and no `@media (prefers-reduced-motion: reduce)` block.
  - During live testing under `prefers-reduced-motion: reduce`, `button.jr-chip-btn` still computed a 5-property `0.15s` transition because `portal-journey.css` line 463 (`button:not(:disabled)`) had higher specificity and was omitted from `portal-journey.css`'s existing reduced-motion block.
- **After:**
  - Added `@media (prefers-reduced-motion: reduce)` to `reco-actions.css` disabling transitions on `.jr-moves-bar span`, `.jr-reco-thumb`, `.jr-placement-btn`, `button.jr-placement-btn:not(:disabled)`, `.jr-post-media`, `.jr-chip-btn`, `button.jr-chip-btn:not(:disabled)`, `.jr-voice-thumb`, `.jr-voice-chip`, `button.jr-voice-chip:not(:disabled)` and hover transform on `.jr-reco-thumb:hover`.
  - Updated `portal-journey.css`'s reduced-motion block to also disable transitions on `.btn, button:not(:disabled), .jr-action, .jr-mini:not(:disabled), .workspace-btn, .step-tab, .channel-chip, .jr-tour-btn`.
  - Verified live in Chromium under `reduced_motion="reduce"`: `button.jr-chip-btn` computes `transitionDuration: "0s"`.

---

## 2. Asset Version Bumps (`20261130-a11y1`)

Updated only the `<link>` / `<script>` lines loading the four handed-over files:
- `src/api/static/index.html`: `portal-journey.css`, `reco-actions.css`, `seller-memory.css`, `seller-memory.js`.
- `src/api/static/welcome.html`: `seller-memory.css`, `seller-memory.js`.
- `src/api/static/today.html`: `seller-memory.css`, `seller-memory.js`.
- `src/api/static/creator.html`: `seller-memory.css`, `seller-memory.js`.
- `src/api/static/digest.html`: `portal-journey.css`.
- `src/api/static/progress.html`: `reco-actions.css`.
- `tests/test_ad_loop_links.py`: updated `seller-memory.js?v=20261130-a11y1` pins.

---

## 3. Notes on Claude's Retained Files (Not Edited)

- `src/api/static/index.html`: `p.eyebrow` now measures **5.80:1**, confirming Claude's fix is in place.
- `src/api/static/welcome.css`: `.wk-hint` remains `12.5px` (previously reported in `ANTIGRAVITY_MOBILE_KEYBOARD_NOV29.md` section 2; left untouched because Claude owns `welcome.css`).

---

## 4. Mutation Checks (4 / 4 Caught and Restored)

Every required mutation was applied to clean code, verified to fail `tests/test_claude_files_a11y_e2e.py`, and restored cleanly:

1. **Remove `aria-labelledby` from `#smConflictModalBackdrop` (`src/api/static/seller-memory.js`):**
   - Result: **FAILED (exit 1)** with `AssertionError: desktop_1440_conflict_dialog: missing aria-labelledby`. Restored cleanly.
2. **Open `#smMemoryModalBackdrop` without `showModal()` (`open` attribute instead, `src/api/static/seller-memory.js`):**
   - Result: **FAILED (exit 1)** with `AssertionError: desktop_1440_memory_dialog: dialog not opened with showModal(): {'tagName': 'DIALOG', 'open': True, 'isModal': False, ..., 'focusInside': False}`. Restored cleanly.
3. **Set `.sm-btn` back to `36px` on phones (`src/api/static/seller-memory.css`):**
   - Result: **FAILED (exit 1)** with `AssertionError: 375 px .sm-btn < 44 px: [{'id': 'smOpenMemoryBtn', 'height': 36}, {'id': 'smApplyDraftBtn', 'height': 36}, {'id': 'smSaveDefaultBtn', 'height': 36}]`. Restored cleanly.
4. **Restore old `jr-loop-caption` color `#b7791f` (`src/api/static/portal-journey.css`):**
   - Result: **FAILED (exit 1)** with `AssertionError: Contrast fail for p_jr_loop_caption: {'found': True, 'color': 'rgb(183, 121, 31)', 'bg': 'rgb(250, 248, 245)', 'ratio': 3.43, 'fontSize': 14}`. Restored cleanly.

---

## 5. Verification Summary

- **Full gate (`make check` with `BILLING_PGLITE_DIR` set):**
  - `ruff check .`: passed.
  - `ruff format --check .`: 417 files already formatted.
  - `pytest`: **1,161 passed, 0 failed** (including `tests/test_claude_files_a11y_e2e.py`, `tests/test_seller_memory_e2e.py`, `tests/test_youtube_videos_e2e.py`, `tests/test_mobile_keyboard_e2e.py`, and `tests/test_api_calls_per_page_e2e.py` with unchanged ceilings).
- **Launch browser audits (local `127.0.0.1` only):**
  - `tests/launch_account_audit.py`: **27 passed, 0 failed**.
  - `tests/launch_browser_audit.py`: **20 passed, 0 failed**.
- **Node contracts:** **10 / 10 passed** (`account_ui_contract.cjs`, `creator_artist_feedback.cjs`, `creator_import_sprint.cjs`, `creator_journey_smoke.cjs`, `editor_drafts_contract.cjs`, `muse_shell_resilience.cjs`, `shared_get_contract.cjs`, `today_studio_contract.cjs`, `ui_polish_contract.cjs`, and `creator_studio_contract.cjs`).
