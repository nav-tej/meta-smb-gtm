# Goal-specific typed result form and campaign next change (UI), Dec 22

Antigravity round 10, branch `gemini/typed-results-ui-dec22`, worktree
`/Users/nav/muse-worktrees/typed-results-ui-dec22`, base `31940b3` (`claude/rc-evening-dec22`
plus the round 10 brief). Brief:
[`antigravity-typed-results-ui-dec22.md`](antigravity-typed-results-ui-dec22.md). Server
contract: [`CLAUDE_TYPED_RESULTS_DEC22.md`](CLAUDE_TYPED_RESULTS_DEC22.md) and
[`CAMPAIGN_CONTRACT_DEC09.md`](CAMPAIGN_CONTRACT_DEC09.md).

Front-end and test/doc changes only: no `today.js` edits, no server file edits, no SQL, flags,
env changes, paid or model calls, emails, deploys, or pushes.

## What changed

### 1. Goal-specific typed result form on `/progress` (`src/api/static/progress.html`)

- When `/progress` opens from a post's log link (valid `?post=` query parameter, own workspace),
  the dialog switches to typed mode and reads `onboarding.goal` from the workspace read the page
  already makes (zero new API calls):
  - `subscribers`: `"How many new subscribers?"` (`signups`);
  - `sales`: `"How many orders?"` (`orders`);
  - `leads`: `"How many people asked about working with you?"` (`inquiries`);
  - other goals fall back cleanly (`"How many copies sold?"` for `creator_kind === "books"`,
    otherwise `"How many orders or bookings?"`, mapped to `orders`).
- Offers three distinct answers:
  - **Enter a number**: `0` is a real answer; empty fields are omitted from both the request
    body and `measured`. Submitting with nothing filled while this option is selected refuses
    with `"Add a number you counted, or choose I don't know."` instead of sending zeros.
  - **I don't know**: hides number inputs and optional extras, and sends
    `{status: "unknown", measured: []}` with no count fields at all (even if numbers were typed
    before switching).
  - **Check later**: closes the dialog without posting to `/api/v1/outcomes`, writing to
    `localStorage`, or firing `result_logged`. Keeps `?post=&campaign=&title=&channel=` in the
    address, shows a reminder banner (`#pgCheckLaterBanner`) with a 44px+ `"Log how it did"`
    link on `/progress`, and keeps Home's log link intact.
- Reach, clicks, and revenue stay optional extras (labeled `"Not counted"` when blank); only
  filled fields are sent and listed in `measured` in canonical server order.
- Results logged without a post link keep the legacy form unchanged.

### 2. Nothing reads a missing number as 0

- **`src/api/static/progress.html`:**
  - Revenue KPI sums only counted revenue fields (and prefers `serverSummary.counted.revenue`
    when present). When no result counted revenue, `#pgRevenue` displays `"Not counted yet"`
    instead of `"$0"`.
  - When `serverSummary.net_roi_usd` is `null` or no revenue was counted, `#pgNetReturn`
    displays `"Not counted yet"` instead of computing `totalRev - planCost`.
  - Timeline rows render typed outcomes strictly from `measured` (showing measured `0`,
    `signups`, `inquiries`, `bookings`, `orders`, `reach`, `clicks`, and `revenue`, or
    `"Numbers not known yet"` for `status: "unknown"`).
- **`src/api/static/muse-shell.js`:**
  - Own daily brief `"Your logged results"` now prints only counted numbers (including
    `signups`, `inquiries`, `bookings`, and measured `0`) and `"Numbers not known yet"` for
    `status: "unknown"`, eliminating `"null reached"` and `"$null revenue"`.
- **`src/api/static/welcome.js` and `src/api/static/campaign-workspace.js`:**
  - Home's Result row and campaign card evidence lines read typed results strictly from
    `measured`, show `signups`/`inquiries`/`bookings` and `"numbers not known yet"`, and never
    display `"null"` or unmeasured zeros.
- **Event tracking (`src/api/static/progress.html` and `docs/launch/EVENT_AUDIT_DEC09.md`):**
  - `result_logged` now includes `counted: yes | no | unknown` (enum values only, never raw
    counts) beside `has_orders`, and `docs/launch/EVENT_AUDIT_DEC09.md` is updated to match.

### 3. `CampaignView.next_change` on campaign cards and Home

- **Campaign card on `/profile#campaigns`** (`src/api/static/campaign-workspace.js`,
  `src/api/static/campaign-workspace.css`):
  - Placed directly below `[data-campaign-evidence]` (preserving the immediate-sibling contract
    with `.cw-campaign-primary-row`).
  - Renders verbatim `why`, `Keep: <keep>`, and `Change: <change>` via `textContent` only.
  - Renders `Check again: <date>` strictly when `kind === "wait"` and `check_after` is a valid
    date; never renders `check_after` for any other kind.
  - For `measure_next_time`, offers a 44px+ `"Log how it did"` link validated through
    `safeLogHref` (refusing unsafe schemes like `javascript:`).
  - Omitted when `kind === "none"` (paused, archived, or review-only).
- **Home's "This week's plan"** (`src/api/static/welcome.js`, `src/api/static/index.html`):
  - Renders `.tw-next-change` inside `#firstMoveCard` for the active campaign's `next_change`
    (with verbatim `why`, `Keep`, `Change`, `Check again` only for `wait`, and a safe
    `"Log how it did"` link for `measure_next_time`), and reflects `wait`'s check date on the
    campaign's Post/Result rows while keeping one primary filled button and zero extra API calls.

### 4. Asset versions bumped (`20261222-tr1`)

- `muse-shell.js?v=20261222-tr1` on `index.html`, `today.html`, `creator.html`, `digest.html`,
  `first-ad.html`, `progress.html`, `profile.html`, and `welcome.html`.
- `welcome.js?v=20261222-tr1` on `index.html` and `welcome.html`.
- `campaign-workspace.js?v=20261222-tr1` and `campaign-workspace.css?v=20261222-tr1` on
  `profile.html`.
- Pinning tests updated: `tests/test_one_shell_e2e.py`, `tests/test_state_aware_copy.py`,
  `tests/test_legal_links_and_shell_e2e.py`, `tests/test_both_walkthrough_e2e.py`,
  `tests/test_mobile_keyboard_e2e.py`, `tests/test_draft_evidence_e2e.py`,
  `tests/test_market_workspace_e2e.py`, and `tests/test_ad_loop_links.py`.
- Existing E2E tests updated for the new post-link goal input and `counted` property:
  `tests/test_event_audit_e2e.py`, `tests/test_one_editor_e2e.py`,
  `tests/test_results_channels_e2e.py`, `tests/test_campaign_workspace_e2e.py`,
  `tests/test_campaign_posts_e2e.py`, and `tests/test_research_to_result_e2e.py`.

## Verification

All checks ran locally against `127.0.0.1` with `DEMO_MODE=true`,
`NO_PROXY=127.0.0.1,localhost`, and `PYTHONDONTWRITEBYTECODE=1` using
`/Users/nav/meta-smb-gtm/.venv/bin/python`:

- **New browser suite (`tests/test_typed_results_ui_e2e.py`):** 4 passed (goals `subscribers`,
  `sales`, and `leads` at 375 and 1440 px; `0` vs `"I don't know"` vs `"Check later"` checked
  against real `POST /api/v1/outcomes` storage; uncounted values never rendered as `"null"` or
  fake `0` on `/progress`, Home, shell brief, or campaign card; `next_change` for `wait`,
  `change_opening`, `check_path`, `repeat_with_one_change`, `measure_next_time`, `none`, XSS,
  and tampered non-`wait` `check_after` guard).
- **Related browser suites:** 28 passed in 186.39 s:
  - Results & events: `test_results_channels_e2e.py`, `test_event_audit_e2e.py`,
    `test_steer_voice_progress.py`, `test_one_editor_e2e.py`.
  - Home: `test_home_campaign_e2e.py`, `test_first_move_card_e2e.py`.
  - Campaign workspace & evidence: `test_draft_evidence_e2e.py`, `test_market_workspace_e2e.py`,
    `test_campaign_workspace_e2e.py`, `test_campaign_posts_e2e.py`,
    `test_research_to_result_e2e.py`.
  - API call ceilings: `test_api_calls_per_page_e2e.py` (all ceilings unchanged).
- **Shell, legal, mobile, copy, walkthrough, and server contract suites:**
  - `test_one_shell_e2e.py`, `test_legal_links_and_shell_e2e.py`, `test_mobile_keyboard_e2e.py`,
    `test_no_secrets_committed.py`, `test_plain_server_errors.py`, `test_ui_polish.py`,
    `test_ux_error_loading_a11y.py`: 68 passed.
  - `test_both_walkthrough_e2e.py`, `test_author_walkthrough_e2e.py`,
    `test_products_walkthrough_e2e.py`, `test_services_walkthrough_e2e.py`: 13 passed.
  - `test_seller_copy_we.py`, `test_ad_loop_links.py`, `test_state_aware_copy.py`,
    `test_typed_results.py`: 49 passed.
- **Lint, formatting, and JS checks:**
  - `ruff check .` passed; `ruff format --check .` passed (609 files);
  - `node --check` passed on `muse-shell.js`, `campaign-workspace.js`, `welcome.js`, and the
    inline script extracted from `progress.html`;
  - standalone Node contracts (`account_ui_contract.cjs`, `creator_artist_feedback.cjs`,
    `creator_import_sprint.cjs`, `creator_journey_smoke.cjs`, `editor_drafts_contract.cjs`,
    `muse_shell_resilience.cjs`, `shared_get_contract.cjs`, `today_studio_contract.cjs`,
    `ui_polish_contract.cjs`) all passed.

## Mutation checks: 9 of 9 caught

Each mutation replaced one exact snippet in the target file, ran the named guard test with
`PYTHONDONTWRITEBYTECODE=1`, and restored the exact original bytes from an in-memory copy
(never `git checkout`) with SHA-256 verification.

| # | Mutation | File | Test that caught it |
|---|---|---|---|
| M1 | "I don't know" sent as 0 (`status: 'reported'`, `[spec.field]: 0`) | `src/api/static/progress.html` | `tests/test_typed_results_ui_e2e.py::test_goal_specific_result_form_and_answers_375_and_1440_e2e` |
| M2 | "Check later" saving a row | `src/api/static/progress.html` | `tests/test_typed_results_ui_e2e.py::test_goal_specific_result_form_and_answers_375_and_1440_e2e` |
| M3a | Missing revenue count shown as `$0` on `/progress` | `src/api/static/progress.html` | `tests/test_typed_results_ui_e2e.py::test_missing_numbers_never_shown_as_null_or_zero_e2e` |
| M3b | Missing count shown as `0 orders` in `muse-shell.js` daily brief | `src/api/static/muse-shell.js` | `tests/test_typed_results_ui_e2e.py::test_missing_numbers_never_shown_as_null_or_zero_e2e` |
| M3c | Missing count shown as `0 orders` on Home's Result row | `src/api/static/welcome.js` | `tests/test_typed_results_ui_e2e.py::test_missing_numbers_never_shown_as_null_or_zero_e2e` |
| M4a | Wrong count field for `subscribers` goal (`orders` instead of `signups`) | `src/api/static/progress.html` | `tests/test_typed_results_ui_e2e.py::test_goal_specific_result_form_and_answers_375_and_1440_e2e` |
| M4b | Wrong count field for `leads` goal (`orders` instead of `inquiries`) | `src/api/static/progress.html` | `tests/test_typed_results_ui_e2e.py::test_goal_specific_result_form_and_answers_375_and_1440_e2e` |
| M5a | `check_after` shown for non-`wait` kind on campaign card | `src/api/static/campaign-workspace.js` | `tests/test_typed_results_ui_e2e.py::test_next_change_on_campaign_card_and_home_e2e` |
| M5b | `check_after` shown for non-`wait` kind on Home | `src/api/static/welcome.js` | `tests/test_typed_results_ui_e2e.py::test_next_change_on_campaign_card_and_home_e2e` |

Post-mutation rerun of `ruff check .`, `ruff format --check .`, `test_typed_results_ui_e2e.py`,
`test_seller_copy_we.py`, and `test_no_secrets_committed.py`: 8 passed.

## Contract notes for the coordinator

- No server contract bug was hit. One small note: when `next_change.kind === "measure_next_time"`
  results from an `"unknown"` or partial outcome (rather than no outcome at all), the server's
  `CampaignView.log_href` is `null` because the post already has a matched outcome. In that case
  the card and Home fall back to a safe `/progress` link for the campaign's latest posted post
  (or `/progress?campaign=<id>`), while still refusing any unsafe `log_href` string.
- `today.html` was updated only to bump `muse-shell.js?v=20261222-tr1` (required by the shell
  version pins across all pages); `today.js` and `today.css` were not touched.
