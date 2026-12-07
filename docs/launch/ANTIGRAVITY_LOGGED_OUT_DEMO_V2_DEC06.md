# Antigravity Report: Rebuilt Logged-Out Demo v2 (Dec 6)

Branch: `gemini/logged-out-demo-v2-dec06`
Base: `gemini/research-reload-dec06` (`2fea0e2`, stacked on PR A since PR A is not yet merged into `claude/ux-gap-ad-loop-nov17`).
Target PR branch: `claude/ux-gap-ad-loop-nov17`.

## Summary of Changes

Rebuilt cleanly from `docs/launch/REVIEW_LOGGED_OUT_DEMO_DEC04.md` ("How to rebuild it") without merging `logged-out-demo-dec03`, copying only the pieces listed under "Keep from this branch" (hero entry & promise with `"we"`, shop-type chips, format picker, `Sample`/`Estimate`/`Live` badges on numbers, and the 4 activation events).

- **Step 1 inline (`src/api/static/index.html`, `src/api/static/demo-run.js`, `src/api/static/demo-run.css`)**:
  - Uses the existing guarded `POST /api/v1/profile/scan` (goes through `reserve_scan_crawls()` and SSRF checks) inline right under the hero input.
  - Added **no** new public endpoint and **no** in-memory run store (`src/api/setup_runs.py` and `src/services/setup_runs.py` do not exist).
  - HTTP 429 and scan errors render the server's `detail` message verbatim in `#demoEntryError`.
  - Shows only real scanned details (`Live` badges on page/detail counts, business-type guess `"We think you offer ..."` with scanned reason, real Step 1 cards). Never shows sample audiences, sample competitors, or canned captions under the visitor's business name.
- **Steps 2 to 4 sign-in gate (`#demoStep2Gate`)**:
  - Sits directly between Step 1 and Steps 2 to 4 (verified accounts only, behind `RESEARCH_RUN_LIVE`). Guests never call `/api/v1/setup/market` or `/api/v1/setup/posts`.
- **Labelled Sample Shop dossier (`#demoSampleDossier`)**:
  - Guests past Step 1 (or clicking `"Preview the sample shop dossier"`) see the real Art of Sarabjit Singh sample shop (72 works, 9 series, 4 competitors, 300 pages read, Pixels `$14 to $22` vs SikhiArt `$60 to $2,500`, Empowering Women series, Ek Onkar / Naam Japo / Kirat Karo).
  - Every section carries `"Sample shop · Nov 3"`, every number carries a `Sample` or `Estimate` badge directly on the number, and the visitor's business name/URL never appears on sample sections.
  - Includes the interactive Format Picker (`Feed 4:5`, `Story 9:16`, `Square 1:1`) and `"Copy sample caption"` button.
- **Sign-up carry-over (`src/api/static/demo-run.js`, `src/api/static/welcome.js`)**:
  - Saves `muse.signup_handoff.v1` with `{ at, from: 'home_demo', website_url, creator_kind, want_research }`.
  - On `/welcome`, `welcome.js` pre-fills link & business kind and invokes `window.museSetupResearch.startStep2(currentUser)` **only** when `handoff.want_research === true` (seller explicitly clicked to continue to Step 2) and never spends a call the seller did not ask for.
- **Copy & homepage invariants**:
  - Left `<title>`, `#loggedOutHeroTitle` (`Your week’s marketing, drafted for you.`), `[data-hero-subtitle]` positioning line, `.logged-out-hero-ctas` (2 actions), and `.hero-path` (`See plans`) untouched.
  - All new demo copy uses `"we"` (never `"Muse"`), zero em dashes, and `"No account. No card. Nothing is posted for you."`.
- **Activation events**:
  - `demo_started`, `demo_completed`, `first_post_copied`, and `demo_account_created` send **only** safe fields (`{ page, step, kind }`), never the link or any typed/scraped text.
- **Signed-out `/` API ceiling**:
  - Unchanged at **8** (`tests/test_api_calls_per_page_e2e.py` passes with 0 extra requests on initial load).
- **Version tags & pins**:
  - Added `demo-run.css?v=20261206-demo2` and `demo-run.js?v=20261206-demo2` in `index.html`.
  - Bumped `welcome.js?v=20261206-rr2` across `index.html`, `welcome.html`, and `tests/test_ad_loop_links.py`.

## Screenshots (375 px and 1440 px)

- `docs/launch/screenshots/logged-out-demo-v2-dec06/hero-entry-375.png`
- `docs/launch/screenshots/logged-out-demo-v2-dec06/hero-entry-1440.png`
- `docs/launch/screenshots/logged-out-demo-v2-dec06/step1-custom-375.png`
- `docs/launch/screenshots/logged-out-demo-v2-dec06/step1-custom-1440.png`
- `docs/launch/screenshots/logged-out-demo-v2-dec06/sample-dossier-375.png`
- `docs/launch/screenshots/logged-out-demo-v2-dec06/sample-dossier-1440.png`

## Verification

- **New Part 3 test suite (`tests/test_logged_out_demo_v2_e2e.py`)**: 3/3 passed.
  - `test_logged_out_demo_v2_static_and_copy_contracts`
  - `test_logged_out_demo_scan_uses_reserve_scan_crawls_and_returns_429`
  - `test_logged_out_demo_v2_step1_gate_sample_dossier_and_handoff_e2e` (375 px & 1440 px, custom-link honesty guard, `reserve_scan_crawls` guard, 429 verbatim detail, labelled sample dossier, format picker, safe activation event fields, carry-over with & without `want_research`, >=44px tap targets, 0 horizontal overflow)
- **Full gate (`make check`)**:
  - `ruff check .`: All checks passed.
  - `ruff format --check .`: 491 files already formatted.
  - `pytest`: **1284 passed, 0 failed**.
- **Launch browser audits**:
  - `tests/launch_browser_audit.py`: **20 passed, 0 failed**.
  - `tests/launch_account_audit.py`: **27 passed, 0 failed**.
- **Standalone Node JS contracts**: **9/9 passed**.
