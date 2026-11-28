# Antigravity Legal Links & Shell Copy Report (Nov 28)

- **Brief:** `docs/launch/antigravity-legal-links-and-shell-nov28.md`
- **Branch:** `gemini/legal-links-shell-nov28`
- **Base:** `origin/claude/ux-gap-ad-loop-nov17` (`0e6796d`)
- **Worktree:** `/Users/nav/muse-worktrees/legal-links-shell`

---

## Changes Made

### Part 1: Legal links (links only — no "you agree" wording, no checkbox, no new promise)
All new legal links open in a new tab (`target="_blank" rel="noopener noreferrer"`):

1. **Sign-up and sign-in dialog (`src/api/static/account.js`):**
   - Added a small `.ma-legal` line under the dialog buttons linking to `Terms` (`/static/legal/terms.html`) and `Privacy` (`/static/legal/privacy.html`).
2. **Plans / pricing dialog (`src/api/static/muse-shell.js`):**
   - Added a `.ms-pricing-legal` span inside `.ms-muted` next to `"Secure checkout via Stripe..."` with links to `Terms` (`/static/legal/terms.html`), `Privacy` (`/static/legal/privacy.html`), and `Refunds` (`/static/legal/refunds.html`).
   - Updated `refreshPlanButtons()` to update `.ms-pricing-note-text` so refreshing the pricing note preserves the legal links.
3. **Site footer on 3 remaining pages (`src/api/static/first-ad.html`, `src/api/static/progress.html`, `src/api/static/welcome.html`):**
   - Added the matching `.site-footer` (`Muse Growth Studio is operated by n Plus Alpha LLC · help@nplusalpha.com · Terms · Privacy · Refunds`) with each legal link opening in a new tab.

### Part 2: Leftover shop words & `/today` brief logged results
1. **`src/api/static/account.js`:**
   - Renamed `"Edit shop setup"` to `"Edit setup"` (`setupLink`).
   - Changed invalid-email validation hint from `"name@shop.com"` to `"name@example.com"`.
   - Updated `tests/test_setup_edit_and_offer_e2e.py` to expect `"Edit setup"`.
2. **`src/api/static/muse-shell.js` (`/today` `#msBrief` `Your logged results`):**
   - Added `OUTCOME_CHANNEL_LABELS` / `formatOutcomeChannel()` inside `if (own)` so channel keys render cleanly (`linkedin` → `"LinkedIn"`, `shop_direct` → `"Website or direct"`, `instagram_feed` → `"Instagram Feed"`, `instagram_story` → `"Instagram Story"`, `facebook_feed` → `"Facebook Feed"`, `tiktok` → `"TikTok"`, `x` → `"X"`, `email` → `"Email or newsletter"`).
   - Fixed singular/plural counts (`"1 order"` vs `"2 orders"`, `"1 click"` vs `"14 clicks"`).
   - Sample shop (`!own`) wording stays untouched (`Performance trends`).

---

## Script Versions & Pins

- **`account.js` bumped to `20261128-ag3`** on all 7 pages that load it:
  - `src/api/static/index.html` *(script lines only)*
  - `src/api/static/today.html`
  - `src/api/static/creator.html`
  - `src/api/static/digest.html`
  - `src/api/static/first-ad.html`
  - `src/api/static/progress.html`
  - `src/api/static/welcome.html` *(script line and footer only)*
  - Updated pin: `tests/test_signup_followup_e2e.py` (`account.js?v=20261128-ag3`).
- **`muse-shell.js` bumped to `20261128-ag3`** on all 6 pages that load it:
  - `src/api/static/index.html`, `today.html`, `creator.html`, `digest.html`, `first-ad.html`, `progress.html`
  - Updated pin: `tests/test_state_aware_copy.py` (`muse-shell.js?v=20261128-ag3`).
- `account.css` was not modified (kept at `20261112-integrated`).

---

## New Tests & Mutation Checks

- **New test file:** `tests/test_legal_links_and_shell_e2e.py`
  - `test_account_and_shell_script_versions_and_links_only_contract`: pins `20261128-ag3` on every page and asserts zero `"you agree"`, `"name@shop.com"`, or `"Edit shop setup"` regressions.
  - `test_legal_links_and_shell_leftovers_e2e`: runs local Chromium at `375px` and `1440px` verifying zero overflow and zero page errors across:
    - auth dialog (`Terms`, `Privacy`, `target="_blank"`, no checkbox / no `"you agree"`, `"name@example.com"`, signed-in `"Edit setup"`);
    - plans dialog (`Terms`, `Privacy`, `Refunds`, `target="_blank"`, next to `"Secure checkout via Stripe"`, no checkbox / no `"you agree"`);
    - footers on `/first-ad`, `/progress`, and `/welcome`, with every legal link returning HTTP 200;
    - `/today` brief logged results (`LinkedIn`, `Website or direct`, no `shop_direct`, `1 order`, `2 orders`, `1 click`) and sample mode (`Performance trends`) unchanged.
- **Mutation 1 (remove pricing dialog Refunds link):**
  - Command: remove the `/static/legal/refunds.html` line from `src/api/static/muse-shell.js` and run `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /Users/nav/meta-smb-gtm/.venv/bin/pytest -q --tb=short tests/test_legal_links_and_shell_e2e.py -k leftovers`.
  - Result: **FAILED as expected (`MUT1_REFUNDS_EXIT=1`)** — `AssertionError: [['Terms', '/static/legal/terms.html', '_blank'], ['Privacy', '/static/legal/privacy.html', '_blank']]`. Restored cleanly.
- **Mutation 2 (put raw `shop_direct` back):**
  - Command: replace `formatOutcomeChannel(result.channel)` with `String(result.channel || '')` in `src/api/static/muse-shell.js` and run `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /Users/nav/meta-smb-gtm/.venv/bin/pytest -q --tb=short tests/test_legal_links_and_shell_e2e.py -k leftovers`.
  - Result: **FAILED as expected (`MUT2_CHANNEL_EXIT=1`)** — `#msBrief` rendered `2026-11-24 · shop_direct` instead of `Website or direct`. Restored cleanly (`git diff --exit-code` = 0).

---

## Gate, Audits & Node Contracts

- **Full offline gate** (`DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= make PY=/Users/nav/meta-smb-gtm/.venv/bin check`):
  - `ruff check .` — **All checks passed**
  - `ruff format --check .` — **369 files already formatted**
  - `pytest` — **978 passed, 3 skipped, 0 failed** (`tests/test_api_calls_per_page_e2e.py` ceilings unchanged and passing)
- **Launch audits (offline, `/usr/bin/python3`):**
  - `tests/launch_account_audit.py` — **27 passed, 0 failed**
  - `tests/launch_browser_audit.py` — **20 passed, 0 failed**
- **Node contracts (10/10 passed):**
  - `account_ui_contract.cjs`, `creator_artist_feedback.cjs`, `creator_import_sprint.cjs`, `creator_journey_smoke.cjs`, `creator_studio_contract.cjs`, `editor_drafts_contract.cjs`, `muse_shell_resilience.cjs`, `shared_get_contract.cjs`, `today_studio_contract.cjs`, `ui_polish_contract.cjs` — **all PASS**.

---

## Ownership released

All changes on `gemini/legal-links-shell-nov28` are committed, verified, and pushed. Ownership of `account.js`, `muse-shell.js`, and the script/footer lines of `index.html` and `welcome.html` is released back to Claude.
