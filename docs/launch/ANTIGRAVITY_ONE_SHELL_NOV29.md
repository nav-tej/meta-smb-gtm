# Antigravity Report: One Shared Shell & Task-First Editors (Nov 29)

- **Branch:** `gemini/one-shell-nov29` (branched from `origin/claude/ux-gap-ad-loop-nov17` at `c070542`)
- **Worktree:** `/Users/nav/muse-worktrees/one-shell`
- **Brief:** `docs/launch/antigravity-one-shell-nov29.md` (following `docs/launch/DESIGN_CRITIQUE_NOV29.md`)
- **Ownership released:** Returning the `<header>` of `src/api/static/index.html` and `src/api/static/welcome.html` to Claude. No body content of `index.html` or `welcome.html` was modified.

---

## Before & After Described in Words

### Desktop (1440 px)
- **Before:** Every page had a different top bar, brand mark, and set of links. Home (`/`) used the brown `"M"` tile and linked only to `Weekly digest`, `First ad guide`, and `Plans & pricing` (never to `/today` or `/create`). `/today` and `/create` used a green lowercase `"m"` circle with `"muse GROWTH STUDIO"`, `/today` linked to `← Your plan` and `Full studio ↗`, `/create` had no nav links at all, `/digest` linked only to `← Back to portal`, `/first-ad` had a separate `.fa-topbar` with badges, and `/progress` linked to `← Home loop`, `Daily desk`, `Weekly digest`, and `First ad guide`. Primary actions used four competing fill colors (green, orange-brown, blue, and gold).
- **After:** Every app page (`/`, `/today`, `/create`, `/digest`, `/progress`, `/first-ad`) renders the exact same sticky header via `muse-shell.js`: the `"M"` tile + `"Muse Growth Studio"` on the left, the six mode-preserving nav links (`Home`, `Today`, `Create`, `Digest`, `Progress`, and secondary `First ad`) in the same order with the active page marked by `aria-current="page"` (soft green fill, bold green text, and a bottom green underline indicator), and on the right the workspace switcher, runs left (signed in only), gold `Plans` button, and account controls. `/welcome` renders the calm setup header (`"M"` tile + `"Muse Growth Studio"` / `"Set up your business"`, no runs pill when signed out, and one account action).
- **Editors (`/today` and `/create`):**
  - **Before:** `/today` opened with the full `#smStudioContextBar` card and the entire daily brief stacked above `"One good post today."` `/create` opened with `#smStudioContextBar` and five raw browser buttons (`Save to account`, `Load from account`, `Download draft backup`, `Recover previous device draft`) above its own `<h1>`.
  - **After:** Both `/today` and `/create` open directly with the page title (`<h1>`), followed immediately by a single-line collapsible context bar (`Using: <goal> · <minutes> · Edit`) that expands in place to the full context card on click. On `/today`, `#msBrief` sits directly below `section.desk` so the post task comes first while the brief remains visible below. On `/create`, draft storage is a single quiet status line (`Saved on this device · Save to account · More`) below the wizard footer, with `Load from account`, `Download draft backup`, and `Recover previous device draft` tucked inside the `"More"` `<details>` menu (`#draftMoreMenu`).

### Phone (375 px)
- **Before:** `/today` pushed `"One good post today."` roughly 1,850 px down behind context and brief cards; `/create` stacked the context card, unstyled draft buttons, and the tall `.product-art` preview card above `#shopUrl`, placing the first form field at ~1,216 px; `/welcome` wrapped its title to three lines and showed `"3 runs left"` to signed-out visitors.
- **After:** Every app page shows one single-row sticky bar at 375 px with the `"M"` brand, compact account button, and 44×44 px keyboard-accessible menu toggle (`.ms-menu-btn`, `Enter`/`Space` to open, `Escape` to close and restore focus to the toggle). Inside the menu, all six nav links appear on single unwrapped lines (`height <= 56 px`), followed by `Plans`, workspace switcher, and account controls, with zero sideways scroll on every page. On `/today` and `/create`, the post task's first input sits well inside the first 900 px at 375 px (on `/create`, `.product-grid > .product-art` resets to `order: 0` at `<=760 px` so `.form-card` comes first). On `/welcome`, the setup header stays on one clean row with `"Set up your business"`, one account button, and no runs pill when signed out.

---

## Design Decisions & Tokens Chosen

- **Brand mark chosen:** The **"M" rounded-square tile** (`.ms-brand-mark`, 34×34 px desktop / 32×32 px phone, `linear-gradient(135deg, #181816 0%, #b85d19 100%)`, white bold `"M"`) paired with `"Muse Growth Studio"` in sans-serif `750`. Chosen because it was already the mark on 4 of 7 pages (`/`, `/welcome`, `/digest`, `/progress`), reads as a product mark rather than an artist monogram, and stays crisp at 32 px on 375 px screens.
- **Display face chosen:** **`Georgia, "Times New Roman", serif`** (`--ms-font-display`) for page `<h1>` titles across all our pages (`/today`, `/create`, `/digest`, `/progress`, `/first-ad`) and shell dialogs, keeping the system sans-serif stack (`--ms-font-body`) for body copy, nav, buttons, and labels. Chosen because Georgia requires zero external font downloads (fast LCP, offline-safe), was already used on `/today`, `/create`, `/digest`, and account dialogs, and unifies page hierarchy without altering body legibility.
- **Tokens in `src/api/static/muse-shell.css` (existing palette only, no new colors):**
  - `--ms-paper: #f6f3eb` / `--ms-surface: #fffefa` / `--ms-ink: #22221f` / `--ms-muted: #536259` / `--ms-border: #e6e1d6`
  - **Primary actions (`.ms-primary`, `.primary`, `.fa-btn-primary`):** `--ms-green: #1b6e44` (hover `--ms-green-hover: #155a37`, white text `#fff`) — replaced orange `#b85d19` on `.ms-primary`/`.ms-signup-btn` and dark-forest `#183b2b` on `.fa-btn-primary`, and removed blue `#2f5fb3` from progress bars/action accents.
  - **Secondary actions (`.ms-secondary`, `.secondary`, `.fa-btn-secondary`):** outline (`background: var(--ms-surface)`, `border: 1px solid #bdc6b6`, `color: var(--ms-green)`).
  - **Quiet actions (`.ms-quiet`, `.quiet`, `.text-button`, `.ms-link`):** text-link style (`background: none`, `border: 0`, `color: var(--ms-green)`).
  - **Context chips only:** `--ms-orange: #b85d19` / `--ms-orange-soft: #fbeadf` (used on `#smStudioContextBar` context chip and sample switcher pill).
  - **Plans only:** `--ms-gold: #c59341` / `--ms-gold-soft: #f6e7c4` / `--ms-gold-ink: #6e480b` (removed gold fill from `.dg-hero-cta` in `digest.css` so gold belongs exclusively to Plans).
  - **Bonus grid fix:** Updated `.pg-kpi-grid` in `progress.html` from `minmax(180px, 1fr)` to `minmax(155px, 1fr)` so all five KPI cards fit on one 5-up row on desktop instead of leaving `"Hours Logged"` alone on row 2.

---

## Every Renamed Label (Part 2: One Name Per Page)

| File | Before | After |
| --- | --- | --- |
| `muse-shell.js` (shared nav on all 6 app pages) | Mixed per-page links (`Weekly digest`, `First ad guide`, `Plans & pricing`, `← Your plan`, `Full studio ↗`, `← Back to portal`, `← Home loop`, `Daily desk`) | `Home`, `Today`, `Create`, `Digest`, `Progress`, `First ad`, `Plans` |
| `muse-shell.js` (tour step 4) | `Log how a post did in the daily desk, try the next idea...` | `Log how a post did in Today, try the next idea...` |
| `today.html` `<title>` | `Daily Post Studio \| Muse Growth Studio` | `Today \| Muse Growth Studio` |
| `today.html` header & eyebrow | `Your daily studio`, `← Your plan`, `Full studio ↗`, `A LITTLE MARKETING. THEN BACK TO YOUR WORK.` | Shared header + `TODAY'S POST` |
| `today.js` fallback post title | `Daily Desk Post` | `Today’s Post` |
| `creator.html` `<title>` & `creator.js` `document.title` | `Create Your Next Shop Post \| Muse Growth Studio` / `Create Your Next Post \| Muse Growth Studio` | `Create \| Muse Growth Studio` |
| `creator.html` intro link | `Get today’s post in the quick daily desk →` | `Open Today’s post →` |
| `creator.html` bottom link | `Open detailed research workspace ↗` | `Open Home →` |
| `digest.html` `<title>`, `<h1>` & `digest.js` `document.title` | `Weekly competitor digest for small shops \| Muse Growth Studio` / `Weekly competitor digest \| Muse Growth Studio` / `Weekly Market Digest` | `Digest \| Muse Growth Studio` / `Digest` |
| `first-ad.html` `<title>`, eyebrow & `<h1>` | `Run Your First Ad \| Muse Growth Studio` / `GUIDED 4-STEP PREPARATION` / `Run your first ad` | `First ad \| Muse Growth Studio` / `FIRST AD · 4-STEP PREPARATION` / `First ad` |
| `progress.html` `<title>` & `<h1>` | `Progress & ROI Tracker \| Muse Growth Studio` / `Progress & ROI Tracker` | `Progress \| Muse Growth Studio` / `Progress` |
| `welcome.html` header subtitle | `Workspace setup · 4 quick steps` | `Set up your business` |

---

## Claude's-File Findings (Not Edited)

Reported for Claude (outside our file scope; none of these lines were touched):

1. `src/api/static/index.html:1420`
   - **Current:** `<span>Enter views, clicks and inquiries in the daily desk to get one thing to improve.</span><em>Open daily desk →</em>`
   - **Suggested:** `<span>Enter views, clicks and inquiries in Today to get one thing to improve.</span><em>Open Today →</em>`
2. `src/api/static/welcome.html` (body, removed from `<header>` per brief)
   - **Missing in body:** `"Explore the sample shop"` (`href="/?workspace=sample"`, previously `#wkViewSampleShopLink` in the header) should be placed cleanly under the setup form inside `<main>`.
3. `src/api/static/welcome.html:281`
   - **Current:** `aria-label="Email for weekly digest"`
   - **Suggested:** `aria-label="Email for Digest"` (optional consistency with the page name).
4. `src/api/static/welcome.js:2179`
   - **Current:** `const postLink = make('a', 'first-move-btn', "Open today's studio");`
   - **Suggested:** `"Open Today"` or `"Make today’s post"`.
5. `src/api/static/reco-actions.js:875,885`
   - **Current:** `'Sign up to get weekly digest'` / `'Subscribe to weekly digest'`
   - **Suggested:** `'Sign up to get the Digest'` / `'Subscribe to Digest'` (or keep if referring to the weekly cadence).

---

## Script & Stylesheet Versions (`20261129-ag1`)

- `muse-shell.css?v=20261129-ag1` and `muse-shell.js?v=20261129-ag1`: `index.html`, `welcome.html`, `today.html`, `creator.html`, `digest.html`, `first-ad.html`, `progress.html`
- `today.css?v=20261129-ag1` and `today.js?v=20261129-ag1`: `today.html`
- `creator.css?v=20261129-ag1`, `creator-wizard.css?v=20261129-ag1`, and `creator.js?v=20261129-ag1`: `creator.html`
- `digest.css?v=20261129-ag1` and `digest.js?v=20261129-ag1`: `digest.html` (`digest.css?v=20261129-ag1` also on `progress.html`)
- `first-ad.css?v=20261129-ag1`: `first-ad.html`
- Updated test pins in `tests/test_state_aware_copy.py`, `tests/test_create_any_business.py`, `tests/test_legal_links_and_shell_e2e.py`, `tests/test_products_walkthrough_e2e.py`, `tests/test_both_walkthrough_e2e.py`, `tests/test_own_competitor_checks.py`, and added `tests/test_one_shell_e2e.py`. (`tests/test_ad_loop_links.py` pins `first-ad.js?v=20261128-ag4`, unchanged; `tests/test_signup_followup_e2e.py` has no `?v=` pins and passes unchanged.)

---

## Mutation Checks (3 / 3 Killed & Restored)

1. **Drop `Today` from the nav in `src/api/static/muse-shell.js`**
   - Command: `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /Users/nav/meta-smb-gtm/.venv/bin/pytest -q tests/test_one_shell_e2e.py -k test_one_shell_navigation_and_editors_e2e`
   - Result: **FAILED (exit 1)** — `AssertionError: Nav mismatch on Home (signed_out@375): ['Home', 'Create', 'Digest', 'Progress', 'First ad']`. Restored cleanly.
2. **Put `"Daily desk"` back in `src/api/static/creator.html`**
   - Command: `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /Users/nav/meta-smb-gtm/.venv/bin/pytest -q tests/test_one_shell_e2e.py -k test_one_shell_versions_and_page_names`
   - Result: **FAILED (exit 1)** — `AssertionError: Old page name 'daily desk' still in src/api/static/creator.html`. Restored cleanly.
3. **Move the context card back above the title on `/today` in `src/api/static/muse-shell.js`** (`intro.insertAdjacentElement('beforebegin', bar)`)
   - Command: `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /Users/nav/meta-smb-gtm/.venv/bin/pytest -q tests/test_one_shell_e2e.py -k test_one_shell_navigation_and_editors_e2e`
   - Result: **FAILED (exit 1)** — `/today context bar above title` assertion failed. Restored cleanly.

---

## Verification Gate Results

- **Full `make check` with PGlite:**
  - Command: `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite make PY=/Users/nav/meta-smb-gtm/.venv/bin check`
  - Result: **`ruff check .` passed, `ruff format --check .` passed (391 files), `1091 passed, 0 failed, 0 skipped` (699.69s)** — includes `test_one_shell_e2e.py` (2/2), `test_api_calls_per_page_e2e.py` (1/1, all 21 page-load ceilings unchanged), all PGlite SQL tests, and every existing editor & walkthrough test.
- **Launch account audit:** `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /usr/bin/python3 tests/launch_account_audit.py` → **27 passed, 0 failed**.
- **Launch browser audit:** `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /usr/bin/python3 tests/launch_browser_audit.py` → **20 passed, 0 failed**.
- **Node contracts (10 / 10 passed, unchanged):**
  - `tests/account_ui_contract.cjs` — PASSED
  - `tests/creator_artist_feedback.cjs` — PASSED
  - `tests/creator_import_sprint.cjs` — PASSED (5/5)
  - `tests/creator_journey_smoke.cjs` — PASSED (7/7)
  - `tests/creator_studio_contract.cjs src/api/static/creator.js` — PASSED
  - `tests/editor_drafts_contract.cjs` — PASSED (unchanged)
  - `tests/muse_shell_resilience.cjs` — PASSED
  - `tests/shared_get_contract.cjs` — PASSED
  - `tests/today_studio_contract.cjs` — PASSED
  - `tests/ui_polish_contract.cjs` — PASSED
