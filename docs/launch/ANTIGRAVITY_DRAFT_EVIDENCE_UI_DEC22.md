# Antigravity Round 9 Report: Draft Evidence UI on Create and Campaign Cards (Dec 22)

Branch: `gemini/draft-evidence-ui-dec22` (base `662f9fe`)
Worktree: `/Users/nav/muse-worktrees/draft-evidence-ui-dec22`

No server file and no part of `welcome.js` was modified. No SQL, flags, env changes, paid/model calls, emails, deploys or pushes were performed (PR left for Claude). All Playwright runs targeted `127.0.0.1` only.

## 1. What changed

### Create (`src/api/static/today.html`, `src/api/static/today.css`, `src/api/static/today.js`)

- Added `<section id="campaignPostEvidence" class="today-cpost-evidence" aria-label="What this is based on" hidden></section>` directly under `#campaignPostGuide` (`src/api/static/today.html:29`).
- Reused the `CampaignView` already fetched from `GET /api/v1/campaigns` when opening or refreshing a campaign post (zero new API calls; `src/api/static/today.js:439`, `src/api/static/today.js:806`, `src/api/static/today.js:3322`):
  - `extractCampaignEvidence(view)` (`src/api/static/today.js:264-284`) preserves `research_checked_at`, numeric `last_result` metrics (including explicit `0`, keeping `null` strictly `null`), and validates `log_href` via `safeLogHref` (routed through `safeURL`, allowing only same-origin `/progress` paths; `src/api/static/today.js:237-262`).
  - `formatMonthDay(value)` (`src/api/static/today.js:159-181`) formats ISO timestamps and calendar `YYYY-MM-DD` dates without UTC off-by-one shifts (e.g. `"Dec 8"`, `"Dec 4"`), returning `""` for invalid/null dates.
  - `formatEvidenceMetrics(result)` and `buildLastResultParts(result)` (`src/api/static/today.js:195-235`) include only reported numbers (`typeof v === 'number' && Number.isFinite(v)`), use singular/plural (`1 order`, `0 clicks`, `1 click`, `140 reached`, unrounded `$48.75 revenue`), and fall back to `"Last result: <title>..., numbers not reported"` when all four metrics are `null`.
  - `renderCampaignPostEvidence(container, evidence)` (`src/api/static/today.js:589-652`) renders `"What this is based on"`, omits `"Research checked <date>"` completely when `research_checked_at` is `null`/invalid, renders all text strictly through `.textContent`, and shows `"No result logged yet"` plus `"Log how it did"` (`log_href`) when `last_result` is `null` and a safe `log_href` exists. Hidden and cleared whenever no campaign post is open (`src/api/static/today.js:670-674`).
- Styled `.today-cpost-evidence` (`src/api/static/today.css:1275-1339`) and added `min-width: 0` on `.editor` (`src/api/static/today.css:265`) so long titles truncate to a single line with an ellipsis (`.today-cpost-evidence-title`) with zero horizontal overflow, while `.today-cpost-evidence-log-link` maintains a `>= 44px` touch target and `:focus-visible` ring.
- Bumped asset pins to `today.css?v=20261222-de1` and `today.js?v=20261222-de1` (`src/api/static/today.html:3-4`).

### Campaign cards on `/profile` (`src/api/static/profile.html`, `src/api/static/campaign-workspace.css`, `src/api/static/campaign-workspace.js`)

- Added `formatMonthDay`, `formatEvidenceMetrics`, `buildLastResultParts`, `safeLogHref` (using `safeHttpUrl`), and `renderCampaignLastResult(view)` (`src/api/static/campaign-workspace.js:154-312`).
- Appended `renderCampaignLastResult(view)` directly under `.cw-campaign-primary-row` (the card's next action) in `renderCampaignCard` (`src/api/static/campaign-workspace.js:1732`), reusing the `GET /api/v1/campaigns` response already loaded by `/profile` (zero new API calls).
- Styled `.cw-last-result`, `.cw-last-result-title` (1-line ellipsis), and `.cw-evidence-log-link` (`min-height: var(--gs-target)` = `44px`) and added `grid-template-columns: minmax(0, 1fr)` on `.cw-campaign-card` (`src/api/static/campaign-workspace.css:300-389`).
- Bumped asset pins to `campaign-workspace.css?v=20261222-de1` and `campaign-workspace.js?v=20261222-de1` (`src/api/static/profile.html:15`, `src/api/static/profile.html:21`).

### Asset version pinning tests updated

- `tests/test_author_walkthrough_e2e.py:91` (`today.js?v=20261222-de1`)
- `tests/test_both_walkthrough_e2e.py:60` (`today.js?v=20261222-de1`)
- `tests/test_products_walkthrough_e2e.py:41` (`today.js?v=20261222-de1`)
- `tests/test_mobile_keyboard_e2e.py:55` (`today.css?v=20261222-de1`)
- `tests/test_one_shell_e2e.py:53,56` (`today.css?v=20261222-de1`, `today.js?v=20261222-de1`)
- `tests/test_market_workspace_e2e.py:61-62` (`campaign-workspace.css?v=20261222-de1`, `campaign-workspace.js?v=20261222-de1`)

### New browser test (`tests/test_draft_evidence_e2e.py`)

- Covers `art`, `services` and `author` synthetic fixtures at `375 px` and `1440 px` on both `/profile#campaigns` and `/today` (campaign post view):
  - `art`: `"Research checked Dec 8"`, `"Last result: Speckled stoneware mug on Pinterest, Dec 4: 1 order, 0 clicks, $48.75 revenue"` (null `reach` omitted, unrounded revenue, evidence block directly follows `.cw-campaign-primary-row`).
  - `services`: `"Research checked Dec 1"`, all four metrics `null` -> `"numbers not reported"`, 150-char title truncated to 1 line with ellipsis and zero horizontal overflow, plus paused campaign with no result and no log link.
  - `author`: `research_checked_at: null` -> research line hidden completely, `last_result: null` + `log_href` -> `"No result logged yet"` with `"Log how it did"` link (`>= 44 px` height) carrying `post` and `campaign` params; second campaign with `log_href: null` shows no link.
  - XSS & edge cases: title containing `<img src=x onerror=...>` / `<b>` / `<script>` renders as plain text only on both pages; explicit `0` metrics (`0 reached`, `$0 revenue`) render accurately; tampered `javascript:alert(1)` `log_href` is rejected on both pages.
  - Verifies at most 1 `GET /api/v1/campaigns` request per page load and zero external/paid calls.

## 2. Tests and results

All commands run in `/Users/nav/muse-worktrees/draft-evidence-ui-dec22` with `DEMO_MODE=true` and `NO_PROXY=127.0.0.1,localhost`:

| Command / Suite | Result |
|---|---|
| `pytest tests/test_draft_evidence_e2e.py -v` (with `CAPTURE_EVIDENCE_SHOTS=1`) | 3 passed in 11.83s |
| `pytest tests/test_draft_evidence_e2e.py tests/test_campaign_posts_e2e.py tests/test_campaign_workspace_e2e.py tests/test_research_to_result_e2e.py tests/test_mobile_share_e2e.py tests/test_api_calls_per_page_e2e.py tests/test_market_workspace_e2e.py tests/test_seller_copy_we.py tests/test_campaigns.py tests/test_campaign_posts.py tests/test_campaign_review_fixes.py -v` | 106 passed in 119.78s |
| `pytest -k "version or static_asset or script_versions" tests/test_one_shell_e2e.py tests/test_both_walkthrough_e2e.py tests/test_author_walkthrough_e2e.py tests/test_products_walkthrough_e2e.py tests/test_mobile_keyboard_e2e.py tests/test_market_workspace_e2e.py tests/test_draft_evidence_e2e.py -v` | 7 passed in 0.48s |
| `node tests/today_studio_contract.cjs && node tests/account_ui_contract.cjs` | Both passed (`DAILY STUDIO CONTRACT PASSED`, `ACCOUNT UI CONTRACT PASSED`) |
| `ruff check` & `ruff format --check` on all 7 added/edited Python files | Passed (0 issues, 7 files formatted) |
| Post-mutation clean verification (`pytest tests/test_draft_evidence_e2e.py tests/test_seller_copy_we.py -v` + Node contracts) | 4 passed in 11.97s; both Node contracts passed |

Note on repo-wide `ruff check .`: a pre-existing line-length issue exists on the base branch in `tests/test_ux_error_loading_a11y.py:58` (`E501`, 116 > 100 chars from commit `4d008c4`). Left untouched as outside round 9 scope.

API calls per page (`tests/test_api_calls_per_page_e2e.py`) passed with all ceilings unchanged (`/today` 9, `/profile` 9 in own mode).

## 3. Mutations caught (4/4 caught, then restored)

| # | Mutation injected | Failing test in `tests/test_draft_evidence_e2e.py` | Observed failure |
|---|---|---|---|
| 1 | Coerce `null` `reach` to `0 reached` in `formatEvidenceMetrics` (`today.js`) | `test_draft_evidence_all_three_businesses_375_and_1440_e2e` | `AssertionError: Unexpected art create evidence@375: 'Last result: Speckled stoneware mug on Pinterest, Dec 4: 1 order, 0 clicks, 0 reached, $48.75 revenue'` |
| 2 | Render `[data-evidence-research]` as `"Research checked unknown"` when `research_checked_at` is `null` (`today.js`) | `test_draft_evidence_all_three_businesses_375_and_1440_e2e` | `AssertionError: Research line must be hidden when research_checked_at is null: 'WHAT THIS IS BASED ON\n\nResearch checked unknown\n\nNo result logged yet\nLog how it did'` |
| 3 | Omit `card.appendChild(renderCampaignLastResult(view))` on campaign cards (`campaign-workspace.js`) | `test_draft_evidence_all_three_businesses_375_and_1440_e2e` | `AssertionError: Missing evidence block on art card@375` |
| 4 | Render last-result title via `titleSpan.innerHTML = title` instead of `textContent` (`today.js`) | `test_draft_evidence_xss_markup_explicit_zeros_and_unsafe_log_href_e2e` | `AssertionError: XSS executed on /today!` |

## 4. Screenshots (synthetic fixtures, 375 px and 1440 px)

Saved under `docs/launch/screenshots/draft-evidence-ui-dec22/` and inspected visually:

- `art-card-375.png`, `art-card-1440.png` — Saffron Clay Studio campaign card on `/profile#campaigns` showing `"Last result: Speckled stoneware mug on Pinterest, Dec 4: 1 order, 0 clicks, $48.75 revenue"` directly under the next-action row.
- `art-create-375.png`, `art-create-1440.png` — Create campaign post view showing `"What this is based on"` with `"Research checked Dec 8"` and partial metrics (null `reach` omitted).
- `services-create-375.png`, `services-create-1440.png` — Northside Advice showing `"Research checked Dec 1"`, single-line ellipsized long title, and `"on LinkedIn, Dec 4, numbers not reported"`.
- `author-create-375.png`, `author-create-1440.png` — River Books with `research_checked_at: null` (research line absent), `"No result logged yet"`, and 44 px `"Log how it did"` link.

## 5. Open work / left for Claude

- **Home (`welcome.js`):** Left untouched per brief (Claude's round 9 scope).
- **Push and PR:** Intentionally not run (left for Claude).
- **Pre-existing lint note:** `tests/test_ux_error_loading_a11y.py:58` has a pre-existing `E501` line length warning on base commit `4d008c4`.
- **Next round (not built):** Goal-specific result form on `/progress` and return card showing `next_change`, queued after `claude/typed-results-dec22` merges.
