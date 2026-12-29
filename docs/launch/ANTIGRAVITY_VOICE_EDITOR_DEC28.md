# Profile "Your voice" editor (Antigravity, Dec 28)

Branch `gemini/voice-editor-dec28` from `origin/claude/ux-gap-ad-loop-nov17` (`071b6f8`).
Implements Antigravity item 1 from `docs/launch/HANDOFF_DEC28.md` and `GROWTH_MEMORY_PLAN_DEC28.md` (Voice P1 UI).

## What changed

- **Voice model (`src/models/voice.py`):** added additive fields on `VoiceProfile`:
  - `tone` (backward compatible with stored legacy free-form tones);
  - `rules` (up to 10 short lines, max 140 chars each);
  - `sign_off` (optional, max 120 chars);
  - `field_sources` (`read`, `seller`, or `learned` per field).
- **Voice service (`src/services/voice_profile.py`):**
  - `build_voice_profile` tags page-derived fields as `read`;
  - `apply_seller_voice_edit` sanitizes control characters, enforces the 10-rule cap and valid brand tones, syncs hashtag on/off with `avg_hashtags`, and tags edited fields as `seller`;
  - `merge_read_voice_profile` enforces seller-edits-win (`seller > learned > read`) so setup/page scans coordinate cleanly with `claude/make-it-real-dec28` without overwriting seller edits;
  - `preserve_seller_voice_fields` keeps seller-edited voice fields intact across `PUT /api/v1/seller-memory`.
- **Voice API (`src/api/voice.py`):**
  - `GET /api/v1/voice/profile`: `Cache-Control: no-store`, returns `version` and `owner_id`, falls back to `preferences.taste.tone` when `voice_profile.tone` is unset;
  - `PUT /api/v1/voice/profile`: owner-bound, CSRF-checked (`trusted_mutation`), version-checked (409 with `server_version` and `server_profile`), validates tone and 10-rule limit (422), preserves unknown extra keys on `voice_profile`, and mirrors seller-edited `tone` to `preferences.taste.tone`.
- **Workspace protection (`src/api/accounts.py`, `src/api/seller_memory.py`, `src/api/profile.py`):**
  - `PUT /api/v1/account/workspace` now preserves `voice_profile` as stored (or absent), never letting stale workspace saves overwrite or forge it;
  - `PUT /api/v1/seller-memory` preserves seller-edited voice fields;
  - `profile.py` never overwrites a seller-edited `voice.tone`.
- **Profile UI (`src/api/static/voice-editor.js`, `profile.html`, `profile.js`, `profile.css`):**
  - New `#voice` ("Your voice") section on `/profile` editing brand tone, formality, emojis on/off, hashtags on/off, caption length, words to use, words to avoid, phrases to avoid, writing rules (up to 10 with add/remove and counter), sign-off, and example lines;
  - Shows origin pills (`Read from your pages`, `Your edit`, `Learned and confirmed`);
  - Outlined/quiet buttons and `aria-pressed` chips preserve Profile's one-filled-button rule;
  - DOM-only rendering (no HTML string injection), no em dashes, seller copy uses "we", hidden in guest/sample mode, broadcasts `muse:workspace-version` on save.
  - Bumped pins in `profile.html` (`voice-editor.js?v=20261228-ve1`, `profile.js?v=20261228-ve1`, `profile.css?v=20261228-ve1`) and updated existing pin tests.

## Verification

- `ruff check .` and `ruff format --check .`: passed.
- Unit & API tests (`tests/test_voice_profile.py`, `tests/test_voice_editor.py`, `tests/test_seller_memory.py`, `tests/test_campaign_review_fixes.py`, `tests/test_no_secrets_committed.py`, `tests/test_brand_tone.py`): passed.
- Real-browser Playwright E2E on `127.0.0.1` at 375 px and 1440 px (`tests/test_voice_editor_e2e.py`, `tests/test_frontend_followups_e2e.py`, `tests/test_market_workspace_e2e.py`, `tests/test_claude_files_a11y_e2e.py`, `tests/test_research_reload_dec06_e2e.py`): all passed (zero overflow, touch targets >= 44 px, one-filled-button rule intact, persistence across reload, XSS escaped, hidden in sample mode).
- Audits: `tests/launch_account_audit.py` 27/27 passed; `tests/launch_browser_audit.py` 20/20 passed.
- Node contracts: 8/8 passed.
- Mutations (`/Users/nav/muse-worktrees/.coordinator/mutations/voice_editor_mutations.py`): 9/9 caught, files restored byte for byte, unmutated run 7/7 passed.
