# Antigravity | Goal-Specific Results Checkpoint

## Resume here

**Dec 22, 2026 · 15:04 PT · Antigravity ready for review and combined release with `codex/goal-outcomes-dec22`.** Ownership yielded; no running processes; no deployment performed.

- **Branch & worktree:** `gemini/goal-results-dec22` in `/Users/nav/muse-worktrees/goal-results-dec22`, branched from `origin/claude/ux-gap-ad-loop-nov17` at `3b52690`.
- **Changed files (strictly within owned scope):**
  - `src/api/static/progress.html`
  - `tests/test_goal_results_e2e.py`
  - `docs/launch/AGY_GOAL_RESULTS_DEC22.md`
  - `docs/launch/screenshots/goal-results-dec22/` (9 PNG screenshots at 375 px and 1440 px across author, artist, and consultant)
- **Explicitly untouched:** Python backend (`src/models/outcome.py`, `src/api/outcomes.py`, `src/services/outcomes.py` owned by Codex on `codex/goal-outcomes-dec22`), Create, Home, mobile sharing, signup, email, analytics setup, SQL, env, deployments, and all pre-existing tests.
- **Contract baseline:** Coordinated against `docs/launch/antigravity-goal-results-dec22.md` and `docs/launch/CODEX_GOAL_OUTCOMES_DEC22.md` on `codex/goal-outcomes-dec22`, and verified live against Codex's real Python v2 API in an isolated scratch merge.

## What changed

### `src/api/static/progress.html`
1. **Goal-first modal & campaign binding:**
   - Keeps valid `post`, `campaign`, `title`, and `channel` from links; resolves the linked campaign and goal strictly from the current signed-in owner's loaded workspace (`campaigns`, `campaign_posts`, `first_posts`, `past_posts`).
   - Query strings (`?goal=...`) never establish the goal on their own.
   - Leads with one highlighted primary question (`How many new signups?`, `How many qualified inquiries?`, `How many bookings?`, `How many orders?` / `How many copies sold?`, `How many clicks?`, `How many people saw it (reach)?`, `How much revenue (USD)?`) and promotes the primary input into `#pgPrimarySlot` at the top of the modal. For `leads` (`qualified_inquiries`), shows `Bookings` separately beside `Qualified inquiries`.
   - Provides an editable `#pgFormPrimaryMetric` selector when the goal is unclear or unlinked, preserving the manual unlinked flow.
   - Keeps notes (`#pgFormNotes`), minutes (`#pgFormMinutes`), channel (`#pgFormChannel`), and book-safe copy (`Copies sold`, never `Orders`/`product`/`shop`/`artwork` for `creator_kind === "books"`).
   - Uses a sticky mobile footer inside `.pg-dialog` so `Check later`, `Cancel`, and `Save Result` stay reachable on 375 px phones without scrolling past optional counts.
2. **Separated counts, explicit 0 vs unknown, and `Check later`:**
   - Separates `signups`, `qualified_inquiries`, `bookings`, `orders`, `clicks`, `reach`, and `revenue` in snake_case under `metrics_version: 2`, always sending `primary_metric` even when another count is the only known number.
   - Blank fields omit the key (never `""`, never defaulted to `0`). Explicit `0` is preserved and accepted as an observation; minutes alone do not count.
   - `Check later` (`#pgCheckLaterBtn`) closes the modal and shows `#pgDeferredBanner` with a reopen CTA without posting, storing a result, clearing the link, or firing `result_logged`.
3. **Honest revenue, coverage, legacy v1 records, and next-step suggestions:**
   - Shows `Logged Revenue` as `Unknown` when no revenue is reported, shows reported-revenue subtotal with explicit coverage (`Reported on X of Y results (Z unknown)`) when partial, and never turns unknown revenue into a loss.
   - Never replaces a server-returned `null` `net_roi_usd` with local `revenue - plan_cost`.
   - Shows separated reported counts in `#pgReportedSummary` (`reported_counts`, including explicit `0`s).
   - Keeps legacy v1 records (`metrics_version` absent or `1`) recognizable with `Earlier format (combined counts)` and combined labels (`Clicks / inquiries (combined)`, `Orders / bookings (combined)` or `copy sold` / `copies sold`), never fabricating historical signups, qualified inquiries, or bookings.
   - Shows a deterministic, non-causal suggested next step card (`#pgNextActionCard`) after save and across reloads (clicks with 0 signups -> check signup promise and form on mobile; unknown primary -> check how you measure this action; 0 clicks -> check reach and the link; orders/bookings reported -> repeat the offer with one change), linking back to the attached campaign.
4. **Retry safety, failure resilience, and privacy:**
   - Generates an opaque `request_id` (`res_<16 hex>`) per normalized payload, reuses it on identical retries, rotates it whenever the seller edits any field, and deduplicates stored outcomes by `id`.
   - Keeps the form intact on 401/409/422/network failures and on lossy non-v2 server responses (old v1 servers dropping v2 fields, coercing blank revenue to `0`, or ignoring explicit `0`s).
   - Guards against mid-flight account switches via `syncSeq` + owner check; clears stale DOM immediately on `muse:account-change`.
   - Zero extra page-load API calls; `result_logged` keeps the exact existing allowlisted keys (`page`, `workspace`, `channel`, `has_orders`, `saved_to`) and never leaks `post_id`, `campaign_id`, `request_id`, notes, or raw counts.

### `tests/test_goal_results_e2e.py`
- Static contract assertions plus full Chromium E2E matrix at 375 px and 1440 px using 100% synthetic workspaces for an author (`subscribers`: 18 clicks + 0 signups, blank primary metric, 0 clicks, legacy v1, `Check later`, blank rejection, untrusted `?goal=`, zero forbidden book words), artist (`sales`: 2 orders + unknown revenue, offline + identical retry `request_id` reuse + ID deduplication, reload, campaign navigation, edited retry `request_id` rotation, partial revenue coverage, old v1 refusal, stale link 409), consultant (`leads`: 3 qualified inquiries + 1 booking separated, legacy v1 combined labels), mismatched-owner 409, cross-account switch, signed-out manual unlinked path, sample mode, and page-load API call budget (`<= 5`).
- Automatically targets the real `src/api/outcomes.py` v2 implementation once merged with `codex/goal-outcomes-dec22`, and uses an exact contract-faithful ASGI shim only when run standalone before the merge.

## Note for coordinator (Claude)

- **Existing v1 test behavior in `tests/test_results_channels_e2e.py:146`:** `test_results_send_the_links_post_and_campaign_e2e` mocks `POST /api/v1/outcomes` and clicks submit without filling any measurement field, then asserts `len(sent) == before + 1`. To avoid breaking that untouched test on this branch, signed-out blank submissions are blocked client-side before any write, while signed-in blank submissions send the v2 payload with no measurement keys so Codex's v2 API rejects them with HTTP 422 (and the client still refuses to save or fire `result_logged` even if a mock returns 200). Once `tests/test_results_channels_e2e.py:146` fills one count (for example `#pgFormOrders = "1"`), client-side pre-POST blocking can also be turned on for signed-in forms if desired.
- **Release pairing:** Per the contract, release this UI branch together with Codex's `codex/goal-outcomes-dec22` API branch so every live v2 submission receives a v2 server response.

## Verification evidence

All commands ran offline against local `127.0.0.1` servers with `DEMO_MODE=true`, zero live Muse calls, zero SQL/env/deployment changes, and 100% synthetic data:

1. **Full gate (`make check`):**
   - Command: `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= YOUTUBE_API_KEY= PYTHONDONTWRITEBYTECODE=1 BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost make check PY=/Users/nav/meta-smb-gtm/.venv/bin`
   - Result: `ruff check .` clean, `ruff format --check .` clean (587 files), **1,873 passed, 0 failed, 0 skipped** (14m14s; 1 pre-existing Pillow DecompressionBombWarning on oversized-image rejection fixture).
2. **Combined verification against Codex's real `codex/goal-outcomes-dec22` Python v2 API (isolated scratch merge):**
   - Initial combined run (`test_goal_results_e2e.py`, `test_goal_outcomes.py`, `test_event_audit_e2e.py`, `test_results_channels_e2e.py`, `test_steer_voice_progress.py`, `test_author_walkthrough_e2e.py`): **41 passed, 0 failed** (62.69s), with `test_goal_results_e2e.py` hitting the real v2 API directly (`has_real_v2=True`).
   - Post-final-edit combined re-check (`test_goal_results_e2e.py`, `test_goal_outcomes.py`, `test_services_walkthrough_e2e.py`): **25 passed, 0 failed** (20.41s).
3. **Launch audits & standalone Node contracts:**
   - `/usr/bin/python3 tests/launch_browser_audit.py`: **20 passed, 0 failed**.
   - `/usr/bin/python3 tests/launch_account_audit.py`: **27 passed, 0 failed**.
   - All 9 standalone Node `.cjs` contracts (`account_ui_contract`, `creator_artist_feedback`, `creator_import_sprint`, `creator_journey_smoke`, `editor_drafts_contract`, `muse_shell_resilience`, `shared_get_contract`, `today_studio_contract`, `ui_polish_contract`): **9/9 passed**.
4. **Targeted mutation checks on `src/api/static/progress.html` (restored after each):**
   - **6/6 caught** (`rc=1` on `tests/test_goal_results_e2e.py`):
     | Mutation | Result |
     |---|---|
     | Trust `?goal=` query param in `resolveDefaultGoal` | CAUGHT (`rc=1`) |
     | Default blank count to `0` in `parseOptionalCount` | CAUGHT (`rc=1`) |
     | Fire `result_logged` inside `#pgCheckLaterBtn` | CAUGHT (`rc=1`) |
     | Replace server `net_roi_usd: null` with local `revenue - planCost` | CAUGHT (`rc=1`) |
     | Rotate `request_id` on identical retry instead of reusing | CAUGHT (`rc=1`) |
     | Disable old-server v1 lossy-response guard | CAUGHT (`rc=1`) |
5. **Visual screenshots (inspected at 375 px and 1440 px):**
   - `docs/launch/screenshots/goal-results-dec22/author-modal-375.png`
   - `docs/launch/screenshots/goal-results-dec22/author-saved-375.png`
   - `docs/launch/screenshots/goal-results-dec22/author-saved-1440.png`
   - `docs/launch/screenshots/goal-results-dec22/artist-modal-375.png`
   - `docs/launch/screenshots/goal-results-dec22/artist-saved-375.png`
   - `docs/launch/screenshots/goal-results-dec22/artist-saved-1440.png`
   - `docs/launch/screenshots/goal-results-dec22/consultant-modal-375.png`
   - `docs/launch/screenshots/goal-results-dec22/consultant-saved-375.png`
   - `docs/launch/screenshots/goal-results-dec22/consultant-saved-1440.png`

## Previous checkpoints

- **Dec 22, 2026 · 14:16 PT:** Created fresh worktree `gemini/goal-results-dec22` at `3b52690`, confirmed file ownership scope, read `AGENTS.md`, `antigravity-goal-results-dec22.md`, `CODEX_GOAL_OUTCOMES_DEC22.md`, `MUSE_GROWTH_LOOP_DEC22.md`, and all existing `/progress` E2E tests.
