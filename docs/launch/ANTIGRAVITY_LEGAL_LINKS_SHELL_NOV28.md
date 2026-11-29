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

## Part 3 (Nov 28 — Nav's decisions): sign-up & plans notices, Manage subscription, cookieless Europe analytics & opt-out

Merged `origin/claude/ux-gap-ad-loop-nov17` (`bd32bda`) first (fast-forward merge, no rebase, no force push).

### Summary of Part 3 Changes

1. **Sign-up terms notice (`src/api/static/account.js`):**
   - In sign-up mode (`mode === 'signup'`), added `.ma-signup-terms` directly under the `"Create account"` form (no checkbox):
     > By creating an account or continuing with Google, you agree to the [Terms of Service](/static/legal/terms.html) and [Privacy Policy](/static/legal/privacy.html), and confirm you're at least 16.
   - Sign-in mode keeps Part 1's plain `"Terms · Privacy"` links (`.ma-legal`).
2. **Plans dialog renewal notice (`src/api/static/muse-shell.js`):**
   - Next to `"Secure checkout via Stripe"` inside `.ms-muted` (no checkbox):
     > Plans renew automatically until you cancel. Cancel anytime in Account, Manage subscription. By subscribing, you agree to the [Terms of Service](/static/legal/terms.html) and [Refund Policy](/static/legal/refunds.html) and confirm you're 18 or older.
   - Followed by `·` [Privacy](/static/legal/privacy.html), all opening in a new tab.
3. **Self-serve `"Manage subscription"` button (`src/api/static/account.js`):**
   - Shown only when signed in (`mode === 'account'`), `snapshot.usage.plan` is set and not `'trial'`, and not in `?workspace=sample`.
   - Posts to existing `POST /api/v1/billing/portal` and redirects the browser to the returned Stripe customer portal `url`.
   - HTTP `409` displays `"This account has no subscription yet."`; any other error shows the server's plain `detail` message (or `"Billing portal is unavailable. Try again shortly."`).
4. **Always-on PostHog analytics with cookieless Europe mode & footer opt-out (`src/api/static/analytics.js`):**
   - Loads automatically on page load with no consent banner.
   - Detects Europe time zones in the browser via `Intl.DateTimeFormat().resolvedOptions().timeZone` (`Europe/*` plus `Atlantic/Canary`, `Atlantic/Madeira`, `Atlantic/Azores`, `Atlantic/Reykjavik`, `Africa/Ceuta`, `Asia/Nicosia`, `Arctic/Longyearbyen`) and initializes PostHog with `cookieless_mode: 'always'`, `persistence: 'memory'`, and `person_profiles: 'never'` (skipping `identify()`), leaving zero cookies and zero device storage.
   - Injects `"Turn off analytics"` / `"Turn on analytics"` (`[data-analytics-toggle]`) into every `footer.site-footer`. Clicking `"Turn off analytics"` calls `posthog.opt_out_capturing()` and stores `muse.analytics.optout.v1 = "1"` in `localStorage` (wrapped in `try/catch`); while set, PostHog never loads on subsequent page loads. Clicking `"Turn on analytics"` clears the key and re-enables PostHog.
   - Honors Do Not Track (`navigator.doNotTrack` / `window.doNotTrack` / `navigator.msDoNotTrack`) before loading PostHog and keeps `respect_dnt: true` in `posthog.init(...)`.
5. **Script versions:**
   - Bumped `analytics.js?v=20261128-ag3` across all 7 pages (`index.html`, `welcome.html`, `today.html`, `creator.html`, `digest.html`, `first-ad.html`, `progress.html`; script line only in `index.html` and `welcome.html`).
   - Kept `account.js?v=20261128-ag3` and `muse-shell.js?v=20261128-ag3` (neither had been released at `-ag3` yet).

---

### Every Changed Legal Sentence (Part 3 — Before & After)

#### `src/api/static/legal/privacy.html`

1. **Section 1 — Product analytics (`L34`)**
   - **Before:** `When enabled, PostHog loads automatically on page load (there is no separate consent banner) to record pages viewed, clicks, and steps such as signing up, opening plans, starting checkout, and completing a run, and the server also records subscription billing events by internal account ID. Signed-in visitors are identified by an internal account ID, never by email. We do not record your screen, we never send what you type, we strip sign-in tokens and query parameters (other than billing return status) before sending, and we honor your browser’s Do Not Track setting.`
   - **After:** `When enabled, PostHog product analytics is on by default so we can see pages viewed, clicks, and steps such as signing up, opening plans, starting checkout, and completing a run. Visitors in Europe are measured without cookies or device storage. Anyone can switch it off at any time with “Turn off analytics” in the footer, and browsers sending Do Not Track are not measured. Signed-in visitors (outside cookieless mode) are identified by an internal account ID, never by email, and server-side billing events are recorded by internal account ID to run the service. We do not record your screen, we never send what you type, and we strip sign-in tokens and query parameters (other than billing return status) before sending.`
2. **Section 6 — Legal basis and where data is processed (`L59–L64`, new section; renumbered Changes to Section 7 and Contact us to Section 8)**
   - **Before:** *(section did not exist)*
   - **After:**
     - `Providing the service: We process account and workspace data to provide the service you signed up for.`
     - `Legitimate interest: Analytics and security logs rest on our legitimate interest in running and improving Muse Growth Studio, and you can object with the footer switch (“Turn off analytics”) or by emailing help@nplusalpha.com.`
     - `Where data is processed: Our service providers (Section 2) process data in the United States.`

#### `src/api/static/legal/terms.html`

1. **Section 3 — Cancel anytime (`L46`)**
   - **Before:** `Cancel anytime: You can cancel at any time by emailing help@nplusalpha.com from your account email; we confirm every cancellation by email. After cancellation, your access continues through the end of your current paid billing period.`
   - **After:** `Cancel anytime: You can cancel at any time from Account, Manage subscription, or by emailing help@nplusalpha.com from your account email; we confirm email cancellations by email. After cancellation, your access continues through the end of your current paid billing period.`

#### `src/api/static/legal/refunds.html`

1. **Section 2 — Cancel anytime (`L30`)**
   - **Before:** `Cancel anytime: You can cancel at any time by emailing help@nplusalpha.com from your account email. We confirm every cancellation by email.`
   - **After:** `Cancel anytime: You can cancel at any time from Account, Manage subscription, or by emailing help@nplusalpha.com from your account email. We confirm email cancellations by email.`

*(Last updated remains `November 28, 2026.` on all three pages.)*

---

### Nav's Steps (Dashboard Configuration — Not Done in Code)

1. **PostHog (required for Europe cookieless events):**
   - Open your PostHog project → **Settings** → **Project** → **Web analytics** → turn on **Enable cookieless tracking** and save. (Per PostHog's documentation, PostHog drops `cookieless_mode: 'always'` events until **Enable cookieless tracking** is enabled in project settings.)
2. **Stripe Customer Portal (required for "Manage subscription" in live mode):**
   - Open the Stripe Dashboard (live mode) → **Settings** → **Billing** → **Customer portal**.
   - Enable the portal, allow customers to **cancel at the end of the billing period**, **update payment methods**, and **view invoice history**.
   - Add your **Terms of Service** (`https://meta-smb-gtm.vercel.app/static/legal/terms.html`) and **Privacy Policy** (`https://meta-smb-gtm.vercel.app/static/legal/privacy.html`) URLs there.
   - Until this is activated in live mode, clicking **Manage subscription** displays `"Billing portal is unavailable. Try again shortly."`

---

### Part 3 Tests, Mutation Checks & Gate Results

- **Updated tests:** `tests/test_legal_links_and_shell_e2e.py` and `tests/test_legal_accuracy.py`
  - Verified at `375px` and `1440px` with PostHog host route-intercepted (zero external traffic): automatic PostHog load; `Europe/Berlin` cookieless mode with zero cookies/localStorage; `America/Los_Angeles` normal load; `"Turn off analytics"` / `"Turn on analytics"` toggle surviving reload; Do Not Track blocking PostHog; `"Manage subscription"` visible only on paid plans, posting to `/api/v1/billing/portal` (redirect + 409 handling), hidden on trial/signed-out/sample; exact sign-up and plans notices with working links.
- **Part 3 Mutation checks (all 3 failed `test_legal_links_and_shell_e2e.py` and restored cleanly):**
  1. **Load PostHog with cookies for a `Europe/` timezone** (`if (cookieless)` → `if (false)` in `src/api/static/analytics.js`): **FAILED (`MUT_EU_COOKIES_EXIT=1`)** — Europe cookieless assertion caught missing `cookieless_mode: 'always'` and written cookies/localStorage. Restored cleanly.
  2. **Drop the stored opt-out** (`if (value) localStorage.setItem(OPTOUT_KEY, '1');` → `if (value) { /* dropped opt-out */ }` in `src/api/static/analytics.js`): **FAILED (`MUT_OPTOUT_CLEAN_EXIT=1`)** — assertion caught missing `muse.analytics.optout.v1` and opt-out not surviving reload. Restored cleanly.
  3. **Show `"Manage subscription"` on a trial account** (`plan && plan !== 'trial'` → `plan` in `src/api/static/account.js`): **FAILED (`MUT_TRIAL_MANAGE_EXIT=1`)** — `AssertionError: Manage subscription must be hidden on trial accounts`. Restored cleanly.
- **Full offline gate** (`DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= make PY=/Users/nav/meta-smb-gtm/.venv/bin check`):
  - `ruff check .` — **All checks passed**
  - `ruff format --check .` — **371 files already formatted**
  - `pytest` — **978 passed, 3 skipped, 0 failed** (`tests/test_api_calls_per_page_e2e.py` ceilings unchanged and passing)
- **Launch audits (offline, `/usr/bin/python3`):**
  - `tests/launch_account_audit.py` — **27 passed, 0 failed**
  - `tests/launch_browser_audit.py` — **20 passed, 0 failed**
- **Node contracts (10/10 passed):**
  - `account_ui_contract.cjs`, `creator_artist_feedback.cjs`, `creator_import_sprint.cjs`, `creator_journey_smoke.cjs`, `creator_studio_contract.cjs`, `editor_drafts_contract.cjs`, `muse_shell_resilience.cjs`, `shared_get_contract.cjs`, `today_studio_contract.cjs`, `ui_polish_contract.cjs` — **all PASS**.

---

## Ownership released

All Parts 1, 2, and 3 changes on `gemini/legal-links-shell-nov28` are committed, verified, and pushed. Ownership of `account.js`, `muse-shell.js`, `analytics.js`, `src/api/static/legal/`, and the script/footer lines of `index.html` and `welcome.html` is released back to Claude.
