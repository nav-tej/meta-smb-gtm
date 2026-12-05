# Antigravity Report: Seller Own Workspace in Four Places (Nav D3, Dec 4)

**Branch:** `gemini/own-workspace-d3-dec04` (branched from `origin/claude/ux-gap-ad-loop-nov17` at `58bede1`)
**Target PR:** `claude/ux-gap-ad-loop-nov17`
**Brief:** `docs/launch/antigravity-own-workspace-d3-dec04.md`

---

## 1. Summary of Changes

A signed-in seller's own workspace (`account_own` mode) is now structured around four short, focused pages: **Home, Create, Results, Profile**. Sample shop (`account_sample`) and logged-out guest flows remain unchanged.

### Four-item top nav (`src/api/static/muse-shell.js`)
- Added `OWN_SHELL_NAV_ITEMS`: **Home** (`/`), **Create** (`/today`, matching `today` and `create`), **Results** (`/progress`), **Profile** (`/profile`).
- **Digest** (`/digest`) and **First ad** (`/first-ad`) leave the signed-in own top nav while keeping their routes live and linked from Home, Results, and Profile.
- Guests and sample-shop mode keep the unchanged five-item nav.
- Added `/profile` detection in `detectShellPage()` and dynamic nav re-rendering on mode transitions.
- Bumped `muse-shell.js?v=20261204-d3` across all eight app pages (`index.html`, `welcome.html`, `today.html`, `creator.html`, `digest.html`, `first-ad.html`, `progress.html`, `profile.html`).

### Home (`/`, `src/api/static/index.html`, `src/api/static/welcome.js`)
- In `account_own` mode, Home now shows only two sections:
  1. **This week's plan** (`#firstMoveCard`: Changed, Move, Post with the single filled primary button, and Result).
  2. **What changed at sites you watch** (`#ownHomeChangesCard`, summarizing each watched competitor's latest check status with links to `/profile#competitors` and `/digest`).
- In `account_own` mode, the four-stage journey (`.jr-loop`, `#loop-research`, `#loop-create`, `#loop-improve`, `#loop-iterate`, `#smContextPanel`, `.ra-moves-strip`, `.ms-myactions`, `.monitoring-bar`, `#sampleAdFormatsGallery`) and the **"Open full workspace"** toggle and detail tabs (`.ms-workspace-bar`, `#workspaceDetail`) are hidden.
- Updated `#firstMoveCard` and `#ownHomeChangesCard` copy to say `"we"` (never `"Muse"`) with zero em dashes, and pointed competitor and profile actions to `/profile#competitors` and `/profile` so no button points to a hidden section.
- Bumped `welcome.js?v=20261204-d3` in `index.html` and `welcome.html`.

### Create (`/today`, `/create`)
- Unchanged (loads the shared 4-item own nav via `muse-shell.js?v=20261204-d3`).

### Results (`/progress`, `src/api/static/progress.html`, `src/api/static/first-ad.js`, `src/api/static/first-ad.html`)
- Heading updates to **Results** in own mode (`#pgPageTitle`) while keeping logged results and ROI transparency intact.
- Moved **Ad results** (`#tab-bids`: CSV upload, summary cards, and ad-set table) onto `/progress`, preserving Claude's Dec 4 own-workspace CSV path:
  - `ownResultsFromMetrics` computes spend, sales, return on ad spend, and 7-day trends from the seller's own CSV.
  - Sends `competitor_brief: null` and `deterministic_only: true` on `POST /api/v1/advise-bids`.
  - Result cards and table stay hidden until a CSV is uploaded; `#runBidsBtn` remains `data-sample-only`.
  - Includes **"No ad running yet? Prepare your first ad"** (`/first-ad`) and **"Weekly market digest"** (`/digest`).
  - Adds zero extra API calls on page load.
- Updated `first-ad.js?v=20261204-d3` so `#faBidAdviceLink` points to `/progress#tab-bids` in own mode (keeping `/?workspace=sample#tab-bids` in sample mode).

### Profile (new `/profile`: `src/api/main.py`, `src/api/static/profile.html`, `profile.css`, `profile.js`, `src/api/static/digest.js`)
- Registered `GET /profile` in `src/api/main.py` with `NOINDEX_PAGE_HEADERS` and added `mimetypes.add_type("font/woff2", ".woff2")`.
- **What we know:** fetches `GET /api/v1/profile` with owner binding (`X-Muse-Owner`), renders non-empty profile cards (including `main_offer`, `entries`, and `free_resources`), and supports **Looks right / Edit / Remove** via `POST /api/v1/profile/entries/{id}`.
- **Sites you watch:** renders watched competitors with saved briefs (**View analysis** / **Hide analysis**), **Analyze competitor · 1 run** (`POST /api/v1/analyze-competitors?live=true` carrying `sellerContextForAnalysis()` and `business_type`, persisted via `PUT /api/v1/competitors/saved`), inline editable takeaway notes and watch roles (`PUT /api/v1/seller-memory`), Meta Ad Library exact-page linking (`PUT /api/v1/competitors/saved`) and Google Ads Transparency links (`See their Google ads ↗`, skipping shared marketplaces/social hosts), one-click removal of old example competitors (`POST /api/v1/competitors/saved/remove`), and an add-site form.
- Header links **Edit setup** (`/welcome?edit=1`), **Weekly digest** (`/digest`), and **First ad** (`/first-ad`).
- Updated `digest.js?v=20261204-d3` links from `/#loop-research` to `/profile#competitors`.
- Added `/profile` to `scripts/release_check.py` (`PAGES`) and added the `missing_profile` mutation test to `tests/test_release_check.py`.

---

## 2. API Call Ceilings (`tests/test_api_calls_per_page_e2e.py`)

All existing page ceilings held without increase. `/profile` was added with its own ceilings (and zero idle background polling over 20 seconds):

| Page | `signed_out` ceiling | `own` ceiling | `sample` ceiling | Notes |
| --- | ---: | ---: | ---: | --- |
| `/profile` | 4 | 6 | 4 | `account/me` + `account/workspace` + `profile` (deduplicated single load, 0 idle calls) |
| `/progress` | 3 (unchanged) | 5 (unchanged) | 4 (unchanged) | Moving `#tab-bids` added 0 load-time calls |
| `/` | 8 (unchanged) | 13 (unchanged) | 11 (unchanged) | Held across all 3 states |

---

## 3. Screenshots (Own Workspace, `375px` and `1440px`)

### Home (`/`)
- Desktop (1440px): ![Home 1440px](screenshots/own-workspace-d3-dec04/home-1440.png)
- Phone (375px): ![Home 375px](screenshots/own-workspace-d3-dec04/home-375.png)

### Results (`/progress`)
- Desktop (1440px): ![Results 1440px](screenshots/own-workspace-d3-dec04/results-1440.png)
- Phone (375px): ![Results 375px](screenshots/own-workspace-d3-dec04/results-375.png)

### Profile (`/profile`)
- Desktop (1440px): ![Profile 1440px](screenshots/own-workspace-d3-dec04/profile-1440.png)
- Phone (375px): ![Profile 375px](screenshots/own-workspace-d3-dec04/profile-375.png)

---

## 4. Mutation Checks (3 of 3 Caught and Reverted)

| # | Mutation injected | Failing test | Observed failure |
| --- | --- | --- | --- |
| 1 | Show `.jr-loop` journey in `account_own` mode (`src/api/static/index.html`) | `tests/test_own_home_full_workspace_e2e.py::test_own_home_and_full_workspace_have_no_sample_dead_or_dev_copy_e2e` | `PROBLEMS 8`: `.jr-loop visible on own /` caught on all 4 own accounts (`svc`, `prod`, `rich`, `empty`) at `375px` and `1440px` |
| 2 | Send non-null sample `competitor_brief` (`{"competitor_name": "SikhiArt"}`) with own CSV on `/progress` (`src/api/static/progress.html`) | `tests/test_own_home_full_workspace_e2e.py::test_own_csv_is_read_alone_and_shows_only_the_sellers_numbers_e2e` | `AssertionError` rejecting non-null `competitor_brief` in `POST /api/v1/advise-bids` payload |
| 3 | Add 5th nav item (`Digest`) to `OWN_SHELL_NAV_ITEMS` (`src/api/static/muse-shell.js`) | `tests/test_own_home_full_workspace_e2e.py::test_own_home_and_full_workspace_have_no_sample_dead_or_dev_copy_e2e` and `tests/test_signup_followup_e2e.py` | `PROBLEMS 24`: `nav mismatch: ['Home', 'Create', 'Results', 'Profile', 'Digest'] != ['Home', 'Create', 'Results', 'Profile']` across all 4 own accounts, 3 pages, and 2 viewports |

---

## 5. Verification Results

- **Ruff lint & format:** `ruff check .` (All checks passed) and `ruff format --check .` (477 files formatted).
- **Full pytest gate (`make check`):** **1,254 passed, 0 failed** (10m 18s).
- **Extended D3 E2E checks:**
  - `tests/test_own_home_full_workspace_e2e.py`: `PROBLEMS 0` across `/`, `/progress`, `/profile` for all 4 own accounts (`svc`, `prod`, `rich`, `empty`) at `375px` and `1440px`, plus own CSV on `/progress` (`OWN_CSV_OK`).
  - `tests/test_own_pages_no_sample_e2e.py`: passed with `/profile` and `/profile?workspace=sample` added.
  - `tests/test_api_calls_per_page_e2e.py`: passed across all 24 state x page loads (including `/profile`).
  - `tests/test_signup_followup_e2e.py`: passed (4-item own nav at `375px`, zero overflow).
  - `tests/test_release_check.py`: 4/4 passed (including `missing_profile` mutation).
- **Standalone Node JS contracts:** 9/9 passed (`account_ui_contract.cjs`, `creator_artist_feedback.cjs`, `creator_import_sprint.cjs`, `creator_journey_smoke.cjs`, `editor_drafts_contract.cjs`, `muse_shell_resilience.cjs`, `shared_get_contract.cjs`, `today_studio_contract.cjs`, `ui_polish_contract.cjs`), plus `creator_studio_contract.cjs`, `portal_demo_smoke.cjs`, and `youtube_purge_sql.cjs` via pytest.
- **Launch Browser Audit (`tests/launch_browser_audit.py`):** **20 passed, 0 failed**.
- **Launch Account Audit (`tests/launch_account_audit.py`):** **27 passed, 0 failed**.
- **Copy checks:** 0 em dashes across all new/changed UI copy; seller-facing text uses `"we"`, never `"Muse"`.
