# Antigravity Report: Setup v2 & Create from the Profile (Dec 1, Phase B)

- **Branch:** `gemini/setup-v2-dec01` (stacked on PR #10 `gemini/author-walkthrough-nov30` and PR #11 `gemini/memory-profile-dec01`, targeting `claude/ux-gap-ad-loop-nov17`)
- **Worktree:** `/Users/nav/muse-worktrees/setup-v2`
- **Brief:** `docs/launch/antigravity-setup-v2-dec01.md`
- **Scope respected:** `index.html`, `muse-shell.js`, and the Home section of `welcome.js` (`// 2. HOME PAGE` to EOF, 50,396 bytes) are byte-for-byte unchanged. `welcome.html` keeps `/static/welcome.js?v=20261130-uxgap35` to stay in version-pin parity with `index.html` (Claude can bump both together when merging).

## 1. Clicks from link to first post

| Seller path | Clicks to profile | Clicks to first post in Create (ready to edit/copy) |
|---|---|---|
| Rich site (art shop, consultant, author) | **1 click** (`Read my pages (free)`) | **3 clicks** (`Read my pages (free)` -> `See what to do first` -> `Make this post`) |
| Sparse site (gaps screen shown) | **2 clicks** (`Read my pages (free)` -> `Save and see my profile`, pre-selected chips) | **4 clicks** (`Read my pages (free)` -> `Save and see my profile` -> `See what to do first` -> `Make this post`) |
| Blocked site (`robots.txt` / fetch blocked) | **2 clicks** (`Read my pages (free)` -> `Add my items myself` -> `Save and see my profile`) | **4 clicks** (one line + `Add my items myself` -> gaps -> profile -> recs -> Create) |

## 2. What was built

### Setup v2 (`src/api/static/welcome.html`, `welcome.css`, `welcome.js`, `src/api/onboarding.py`)
- **Direction C ("Clear"):** CSS custom properties in `welcome.css` (`--clear-ink: #0f2a1d`, `--clear-primary: #0f4d2e`, `--clear-surface: #ffffff`, `--clear-soft: #eef7ea`, `--clear-selected: #c9efb6`, Figtree system fallback without external CDN requests, pill buttons, 16 px cards, 1.5 px outlined chips, 44 px tap targets, reduced motion honored).
- **Screen 1 (`#wkScreenLink`, "Where can Muse see your work?"):** single link/handle input (website, Etsy, Shopify, Amazon author/Bookshop, YouTube, or `@handle`), kind cards including **Creator** (`YouTube, podcast, newsletter, social`) auto-guessed from the link, and one primary button: **Read my pages (free)**.
- **Screen 2 (`#wkScreenReading`):** real progress lines from `POST /api/v1/profile/scan` (never a spinner alone). Blocked sites display one honest line and **Add my items myself** (opening Screen 3a).
- **Screen 3a (`#wkScreenGaps`, "Help us fill in the gaps"):** shown automatically before Screen 3 whenever `completeness.sparse` is true. Pre-selected tap chips, one extra link field, one-sentence story field with voice-note helper, posting to `POST /api/v1/profile/answers`.
- **Screen 3 (`#wkScreenProfile`, "Here's what we learned."):** up to 6 cards from `GET /api/v1/profile` / scan response. Every card shows a clickable **Source** link and **Looks right / Edit / Remove** buttons backed by `POST /api/v1/profile/entries/{entry_id}` (persisting across reload). `"What people say"` is hidden when empty; `"Who it's for"` carries the `"A guess from your pages"` badge; top goal chip banner shows `"Looks like you want <goal> (we saw <evidence>) · Change"`.
- **Screen 4 (`#wkScreenRecs`, "Three things to start with"):** renders up to 3 recommendations; **Make this post** opens `/today?from=profile&item=<id>` pre-filled from the profile.
- **Compatibility preserved:** `/welcome?edit=1` opens the profile directly (without adding API calls to default `/welcome`); `onboarding.business_type`, `creator_kind` (including `"creator"`), `goal`, and legacy brand tone migration (`collector_gallery` -> `polished_premium`) keep working on `POST /api/v1/onboarding/build`; guest sign-up handoff (`muse.signup_handoff.v1`) stays intact.
- **Banned words & em-dashes:** zero occurrences of `run`, `crawl`, `watchlist`, `digest`, `handoff`, `placement`, or model names on the setup screens.

### Create from the profile (`src/api/static/today.html`, `today.css`, `today.js`)
- **Profile-first opening (0 extra API calls):** `/today` reads `workspace.document.preferences.memory_entries` from the already-loaded workspace, picks the requested `?item=<id>` or top active `offer.item.*` / `books.*` / `services.*` entry (accepted labelled `"From your profile"`, proposed labelled `"From your pages"`), and strictly excludes `status === 'dismissed'` entries.
- **Accepted voice only:** `voice.trait.*` and `voice.sample.*` entries with `status === 'accepted'` are passed on `POST /api/v1/content-plan`; proposed/dismissed entries and sample mode never leak.
- **One-line failed import:** when first-visit auto-import fails, `/today` displays the compact one-line `#todayImportFailLine` (`"We couldn't read your shop. Add an item yourself"` — adapted for books/services) and keeps `#todayWebsiteBar` collapsed instead of opening the 6-control failure panel.
- **One edit control at the top:** `#openSetup` moved out of `.intro` into the secondary footer row (`.today-custom-link-row`), and `#smStudioContextBar .ms-context-toggle` is labelled `"Details"` (kept in sync via a `MutationObserver`), leaving **only one** edit control at the top of `/today` (`Change item` / `Change book` / `Change service`).
- **Mobile 375 px layout:** `#postHook` ("Opening line") sits well inside the first 900 px (`< 500 px`).

## 3. Screenshots at 375 px

| Screen | Screenshot (375 px) |
|---|---|
| Screen 1: Link + kind | ![Screen 1 link](screenshots/setup-v2-dec01/screen1-link-375.png) |
| Screen 2: Reading / Blocked | ![Screen 2 blocked](screenshots/setup-v2-dec01/screen2-reading-blocked-375.png) |
| Screen 3a: Fill in the gaps | ![Screen 3a gaps](screenshots/setup-v2-dec01/screen3a-gaps-375.png) |
| Screen 3: Profile cards | ![Screen 3 profile](screenshots/setup-v2-dec01/screen3-profile-375.png) |
| Screen 4: Three things to start with | ![Screen 4 recommendations](screenshots/setup-v2-dec01/screen4-recs-375.png) |
| Create (`/today`) from profile | ![Create from profile](screenshots/setup-v2-dec01/create-today-375.png) |

## 4. Verification Results

- **Full gate (`make PY=/Users/nav/meta-smb-gtm/.venv/bin check` with `BILLING_PGLITE_DIR` and `NO_PROXY=127.0.0.1,localhost`):** `ruff check .` passed, `ruff format --check .` (448 files) passed, **`1,196 passed, 0 failed`** (601.75s).
- **Launch browser audit (`tests/launch_browser_audit.py`):** **20 passed, 0 failed**
- **Launch account audit (`tests/launch_account_audit.py`):** **27 passed, 0 failed**
- **Node contracts (10/10 passed):**
  - `tests/account_ui_contract.cjs` — PASS
  - `tests/creator_artist_feedback.cjs` — PASS
  - `tests/creator_import_sprint.cjs` — PASS
  - `tests/creator_journey_smoke.cjs` — PASS
  - `tests/creator_studio_contract.cjs src/api/static/creator.js` — PASS
  - `tests/editor_drafts_contract.cjs` — PASS
  - `tests/muse_shell_resilience.cjs` — PASS
  - `tests/shared_get_contract.cjs` — PASS
  - `tests/today_studio_contract.cjs` — PASS
  - `tests/ui_polish_contract.cjs` — PASS
- **New E2E suite:** `tests/test_setup_v2_e2e.py` (2/2 passed across 375 px & 1440 px for art, consultant, author, blocked, sparse, dismissed-entry guard, and one-line failed-import guard).
- **API call ceilings (`tests/test_api_calls_per_page_e2e.py`):** unchanged and passing.

## 5. Mutation Checks (all 4 failed a test, then restored cleanly)

| # | Mutation | Target file | Failing test & error | Restored |
|---|---|---|---|---|
| 1 | Show a card without its source link (omit `srcLink` in `meta.append`) | `src/api/static/welcome.js` | `tests/test_setup_v2_e2e.py::test_setup_v2_full_browser_flows_at_375_and_1440` — `AssertionError: Card 0 missing source link on art-profile-375` | Yes |
| 2 | Use a dismissed entry in Create (remove `e.status !== 'dismissed'` filter) | `src/api/static/today.js` | `tests/test_setup_v2_e2e.py::test_setup_v2_full_browser_flows_at_375_and_1440` — `TimeoutError` waiting for accepted item `Misty Harbor` when dismissed entry loaded instead | Yes |
| 3 | Put the four-step setup back (re-insert `id="wkStep1"` / `"Step 1 of 4"`) | `src/api/static/welcome.html` | `tests/test_setup_v2_e2e.py::test_setup_v2_html_has_no_four_step_wizard_or_banned_words` — `AssertionError: Old 4-step marker still in welcome.html: id="wkStep1"` | Yes |
| 4 | Show the import failure panel instead of one line (`setChangeItemOpen(true)` + hide `#todayImportFailLine`) | `src/api/static/today.js` | `tests/test_setup_v2_e2e.py::test_setup_v2_full_browser_flows_at_375_and_1440` — `TimeoutError` waiting for `#todayImportFailLine:not([hidden])` | Yes |
