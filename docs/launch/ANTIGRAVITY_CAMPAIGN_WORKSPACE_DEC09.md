# Antigravity Report: One Workspace from Market to Result (Round 6, Dec 9-10)

Built against `docs/launch/antigravity-campaign-workspace-dec09.md`, `docs/launch/EXPLEE_UTILITY_SPRINT_DEC09.md` (Assignment B), and the updated `docs/launch/CAMPAIGN_CONTRACT_DEC09.md`.

## Branches and PR Split

`gh pr create` is skipped because GitHub API access is unavailable in this environment. Claude opens both PRs into `claude/ux-gap-ad-loop-nov17`:

1. **PR 1 (shared navigation + Market):** branch `gemini/campaign-workspace-market-dec09` (pushed at `25cabb0`).
   - Integrated workflow stage control (`Profile -> Market -> Campaign -> Post -> Result`) inside `header.ms-topbar` in `account_own` mode only (`muse-shell.js`, `muse-shell.css`), keeping `.topbar-nav` intact, showing business + current campaign at 1440 px, staying compact on a single scrollable row at 375 px, and tracking reload, Back, hash changes, and deep links with per-owner `sessionStorage` isolation.
   - Market view on `/profile#competitors` (`campaign-workspace.js`, `campaign-workspace.css`, `profile.html`, `profile.js`): offer, buyer searches, similar businesses with check dates or `"unknown"`, opportunity cards with separated observed facts vs. our reading, nested `proposed: {channel, offer_ref}`, and `"Use this idea"` / `"Open campaign"` actions. Secondary watchlist controls and `jumpToLinkedSection` stay intact.
   - Calm 404 fallback (`"not available yet"`) without any localStorage-only substitute.
   - E2E coverage in `tests/test_market_workspace_e2e.py`.
2. **PR 2 (campaigns, editor handoff, and Results continuity):** branch `gemini/campaign-workspace-dec09` (built on top of PR 1).
   - Campaign cards on `/profile#campaigns` (`campaign-workspace.js`, `profile.html`): buyer need, why it fits, offer, channel, weekly minutes, goal, status, `needs_review`, progress counts, `blocked_by` (`research_off`) notes that keep free drafting unblocked, one primary `next_action` button, Pause / Resume / Archive / Edit settings (`PATCH /api/v1/campaigns/{id}`), linked drafts across `research.first_posts` and `research.past_posts` (including later first posts for the audience), and public destinations (`POST/DELETE /api/v1/campaigns/{id}/destinations` with JSON `{expected_owner, expected_version}` body on DELETE, strict `.textContent` rendering, `http(s)`-only linking, unknown kind as `"Other"`, unknown eligibility as `"unknown"`).
   - Optimistic concurrency: every campaign and destination write sends `expected_owner` and `expected_version`; 409 conflicts with `server_version` reload server state while preserving the pending change and offering `"Retry my change"` or `"Keep server version"`.
   - Editor handoff on `/today` (`today.html`, `today.js`): opens linked drafts by id (`/today?from=setup&post=<id>&campaign=<id>` across `first_posts` and `past_posts`) and campaign drafts (`/today?from=campaign&campaign=<id>`), preserves caption, original photo (clearing stale photo when `photo_url` is null), offer, channel (including Newsletter, Pinterest 2:3 canvas, and Google Business Profile), and link, shows the campaign banner with `"<- Back to campaign"`, preserves edits on reload and across upstream profile edits, and separates 3 post states: `Ready`, `Copied (not posted yet)`, and `You marked posted` (export/copy never marks posted).
   - Results continuity on `/progress` (`progress.html`): log links carry `title`, `channel`, `post`, and `campaign`; the modal shows the linked campaign note; saved results show a clickable `Campaign: <name>` link back to `/profile?campaign=<id>#campaigns`; zero extra API calls on `/progress` (reads already-loaded `loadWorkspace` data).
   - Fixed `.ms-stage-cmp` pill overflow rendering (`display: inline-block` with `max-width: 380px`) in `muse-shell.css` (`?v=20261210-cw2`) so long campaign names truncate cleanly with ellipsis instead of clipping.
   - E2E coverage in `tests/test_campaign_workspace_e2e.py`.

## File Ownership and Standing Rules Check

- Zero server files (`src/api/*.py`, `src/services/*`, `src/models/*`) edited.
- Zero hosted SQL, env, flag, Vercel, Stripe, PostHog, or Supabase changes.
- Zero paid model calls, zero run debits, zero real emails, zero external network calls in tests (local `127.0.0.1` server only).
- `welcome.html` was touched only for the required `?v=` cache-bust bump on `muse-shell.js` and `muse-shell.css` so all 8 shell pages share the same asset version pin (`test_one_shell_e2e.py`, `test_mobile_keyboard_e2e.py`).
- Preserved all Dec 9 features: `openPlansFromLink` in `muse-shell.js`, `jumpToLinkedSection` in `profile.js`, Results' Pinterest / Google Business Profile / `?channel=` prefill, and Create's log-link channel and signed-out notice.
- Seller-facing copy uses `"we"`, never `"Muse"`, has zero em dashes, and invents no metrics.

## Before and After Screenshots (375 px and 1440 px)

Captured against the local `127.0.0.1` server with the synthetic fixtures (`tests/fixtures/campaigns/art.json` and `author.json`), stored in `docs/launch/screenshots/campaign-workspace-dec09/`:

| View | 375 px | 1440 px |
| --- | --- | --- |
| Before: Profile (`#competitors`, watchlist only) | `docs/launch/screenshots/campaign-workspace-dec09/before-profile-market-375.png` | `docs/launch/screenshots/campaign-workspace-dec09/before-profile-market-1440.png` |
| After: Profile (Stage bar + Market + Campaigns) | `docs/launch/screenshots/campaign-workspace-dec09/after-profile-market-375.png` | `docs/launch/screenshots/campaign-workspace-dec09/after-profile-market-1440.png` |
| After: Create editor handoff (Pinterest 2:3 + campaign bar + Add photo) | `docs/launch/screenshots/campaign-workspace-dec09/after-editor-handoff-375.png` | `docs/launch/screenshots/campaign-workspace-dec09/after-editor-handoff-1440.png` |
| After: Results (campaign badge on logged Newsletter outcome) | `docs/launch/screenshots/campaign-workspace-dec09/after-results-375.png` | `docs/launch/screenshots/campaign-workspace-dec09/after-results-1440.png` |

## Five-Action Journey per Fixture

Measured from opening `/` (saved workspace) to reaching an editable draft in Create (`/today`), verified at both 375 px and 1440 px with zero horizontal overflow (`scrollWidth - innerWidth <= 2`), zero console/page errors, and zero live/model calls (`tests/test_campaign_workspace_e2e.py::test_five_action_journey_all_three_fixtures_375_and_1440_e2e`):

| Fixture | Viewport | Actions Taken | Action Count | Elapsed (ms) | Target Channel & Draft State Verified |
| --- | --- | --- | --- | --- | --- |
| `art` (Saffron Clay Studio) | 375 px | 1. Click `Market` in stage bar -> 2. Click `Open campaign` on `Gift buyers for coffee lovers` -> 3. Click `Add a photo to post 2` | 3 (<= 5) | 885 | Pinterest (1080x1620 2:3 canvas), `campaign=cmp_a1b2c3d4e5f6`, `post=art-post-2`, `#noPhoto` Add photo action visible; `art-post-1` preserves original photo + `You marked posted` |
| `art` (Saffron Clay Studio) | 1440 px | 1. Click `Market` in stage bar -> 2. Click `Open campaign` on `Gift buyers for coffee lovers` -> 3. Click `Add a photo to post 2` | 3 (<= 5) | 887 | Same as above + stage bar shows `Saffron Clay Studio` and `Campaign: Gift buyers for coffee lovers · Pinterest` |
| `services` (Northside Advice) | 375 px | 1. Click `Market` in stage bar -> 2. Click `Use this idea` on `Revenue operations leads` -> 3. Click `Write the first post` | 3 (<= 5) | 778 | LinkedIn, `from=campaign&campaign=<new_id>`, `POST /api/v1/campaigns` with `expected_owner` + `expected_version` |
| `services` (Northside Advice) | 1440 px | 1. Click `Market` in stage bar -> 2. Click `Use this idea` on `Revenue operations leads` -> 3. Click `Write the first post` | 3 (<= 5) | 789 | Same as above + stage bar shows `Northside Advice` and created campaign |
| `author` (River Books) | 375 px | 1. Click `Market` in stage bar -> 2. Click `Open campaign` on `Cozy mystery readers` -> 3. Click `Finish post 1 of 3` | 3 (<= 5) | 719 | Newsletter (`email`), text format, 3 states (`Ready` -> `Copied (not posted yet)` -> `You marked posted`), reload preserves copy + copied state, Results logs outcome with `Campaign: Cozy mystery readers` |
| `author` (River Books) | 1440 px | 1. Click `Market` in stage bar -> 2. Click `Open campaign` on `Cozy mystery readers` -> 3. Click `Finish post 1 of 3` | 3 (<= 5) | 722 | Same as above + second fresh browser session sees `1 of 3 marked posted · 1 logged` and `Finish post 2 of 3` |

## Verification Results

Per standing instructions, full `make check` was not run here (Claude runs the full gate). Every check required for this change was run and passed:

| Check | Command / Scope | Result |
| --- | --- | --- |
| Ruff lint & format | `ruff check . && ruff format --check .` | PASS (0 issues, 565 files formatted) |
| Standalone Node JS contracts (9) | `account_ui_contract.cjs`, `creator_artist_feedback.cjs`, `creator_import_sprint.cjs`, `creator_journey_smoke.cjs`, `editor_drafts_contract.cjs`, `muse_shell_resilience.cjs`, `shared_get_contract.cjs`, `today_studio_contract.cjs`, `ui_polish_contract.cjs` | PASS (9/9) |
| Launch browser audit | `/usr/bin/python3 tests/launch_browser_audit.py` | PASS (20/20) |
| Launch account audit | `/usr/bin/python3 tests/launch_account_audit.py` | PASS (27/27) |
| Related pytest batch 1 (30 suites) | `test_campaign_workspace_e2e.py`, `test_market_workspace_e2e.py`, `test_campaigns.py`, `test_market_and_destinations.py`, `test_campaign_review_fixes.py`, `test_setup_per_run_draft_ids.py`, `test_outcomes_server.py`, `test_create_channels.py`, `test_create_saved_channel_e2e.py`, `test_results_channels_e2e.py`, `test_plans_link_e2e.py`, `test_profile_anchor_e2e.py`, `test_signed_out_links_e2e.py`, `test_copy_events_e2e.py`, `test_event_audit_e2e.py`, `test_steer_voice_progress.py`, `test_one_shell_e2e.py`, `test_one_editor_e2e.py`, `test_api_calls_per_page_e2e.py`, `test_ui_polish.py`, `test_ux_error_loading_a11y.py`, `test_seller_copy_we.py`, `test_pass15_wording.py`, `test_state_aware_copy.py`, `test_ad_loop_links.py`, `test_analytics.py`, `test_muse_shell_resilience.py`, `test_today_studio.py`, `test_editor_drafts.py`, `test_no_secrets_committed.py` | PASS (182/182) |
| Related pytest batch 2 (17 E2E suites) | `test_own_home_full_workspace_e2e.py`, `test_own_pages_no_sample_e2e.py`, `test_any_business_home_e2e.py`, `test_both_walkthrough_e2e.py`, `test_author_walkthrough_e2e.py`, `test_products_walkthrough_e2e.py`, `test_services_walkthrough_e2e.py`, `test_legal_links_and_shell_e2e.py`, `test_mobile_keyboard_e2e.py`, `test_claude_files_a11y_e2e.py`, `test_today_any_business_e2e.py`, `test_today_brief_states_e2e.py`, `test_today_destinations_e2e.py`, `test_today_own_brief_e2e.py`, `test_workspace_modes_e2e.py`, `test_over_budget_handoff_e2e.py`, `test_seller_memory_e2e.py` | PASS (69/69) |

## Mutation Checks (4/4 Caught and Reverted)

All 4 required mutations were applied one at a time after committing `3404248`, verified to fail their guard test (`exit code 1`), and immediately restored with `git checkout -- <file>`:

| # | Required Mutation | Injected Fault | Guard Test | Result | Reverted |
| --- | --- | --- | --- | --- | --- |
| 1 | Editor handoff drops the campaign id | In `src/api/static/campaign-workspace.js` (`buildEditorHandoffHref`), replaced `u.searchParams.set('campaign', campaignId)` with `u.searchParams.delete('campaign')` | `pytest tests/test_campaign_workspace_e2e.py -k test_five_action_journey` | FAIL (`rc=1`, `AssertionError: /today?from=setup&post=art-post-2`) | `git checkout -- src/api/static/campaign-workspace.js` |
| 2 | Channel is replaced with Instagram | In `src/api/static/today.js` (`matchedSetupPost` handoff), forced `state.channel = 'instagram'` instead of `rawChannel` | `pytest tests/test_campaign_workspace_e2e.py -k test_five_action_journey` | FAIL (`rc=1`, Pinterest `aria-pressed == "true"` assertion failed) | `git checkout -- src/api/static/today.js` |
| 3 | Export counts as posted | In `src/api/static/today.js` (`recordDraftCopied`), added `state.posted[id] = state.copied[id]` | `pytest tests/test_campaign_workspace_e2e.py -k test_five_action_journey` | FAIL (`rc=1`, `#postedStatus` `data-post-state == "copied"` assertion failed) | `git checkout -- src/api/static/today.js` |
| 4 | Old response renders after account switch | In `src/api/static/campaign-workspace.js` (`sync`), removed `if (ownSeq !== loadSeq || !guard.isCurrent() || !isSameActiveOwner(ownerId)) return;` | `pytest tests/test_campaign_workspace_e2e.py -k test_account_isolation_and_stale_response_guard_e2e` | FAIL (`rc=1`, `AssertionError: Leaked Account A term 'Speckled stoneware mug' into Account B!`) | `git checkout -- src/api/static/campaign-workspace.js` |

Post-revert verification: `pytest tests/test_campaign_workspace_e2e.py tests/test_market_workspace_e2e.py` passed 5/5.
