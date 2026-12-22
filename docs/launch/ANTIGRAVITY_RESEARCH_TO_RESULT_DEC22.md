# Antigravity Report: Research On, From a New Account to a Logged Result (Dec 22, Round 7)

Branch: `gemini/research-to-result-dec22` (from `10e1d4e` on `origin/claude/ux-gap-ad-loop-nov17`)
Target PR: one PR into `claude/ux-gap-ad-loop-nov17` (opened by Claude because `gh` cannot reach GitHub from this environment)
Brief: `docs/launch/antigravity-research-to-result-dec22.md`

---

## 1. Journey table (fixture timing, not live timing)

Measured end-to-end through the UI only (`tests/test_research_to_result_e2e.py`) against one local `127.0.0.1` FastAPI server per module, with fake accounts, local `tests/fixtures/profile_sites/` pages via `httpx.MockTransport`, synthetic Call 1 / Call 2 replies in `tests/fixtures/research_run/`, and the offline setup ledger (`tests/setup_ledger_fixture.install_setup_ledger`). External requests are blocked in Chromium; zero live model calls and zero real websites were fetched.

Every row below ran with **zero horizontal overflow at 375 px** (`scrollWidth - innerWidth <= 2`) and **zero console or page errors**. Opening Market, campaigns, Create, Results, reload, and the second browser used **0 runs**; `"Run again (uses 1 run)"` used **exactly 1 run**.

| Business & mode | Viewport | Channel & playbook cell | Actions taken | Elapsed ms (fixture) | `/api/v1/*` calls | Runs used |
| --- | --- | --- | --- | --- | --- | --- |
| `services` (`fractional_services`, `nplusalpha_call1.json`) | 375 px | LinkedIn (`linkedin.post.leads`) | 23 actions: Steps 1 to 4 (`/welcome`) -> Open Home -> stage bar Market -> Use this idea -> Open draft 1 in Create -> Copy (`Copied (not posted yet)`) -> I posted this (`You marked posted`) -> Back to campaign -> Log how it did -> Save result -> Return to campaign -> Reload -> Second browser check -> Edit setup -> Continue to Steps 2 & 3 -> Run again (uses 1 run) -> Return to campaign -> Open older draft in Create -> I posted this (older draft + repeat tap check) | 3,627 ms | 137 | 1 |
| `services` (`fractional_services`, `nplusalpha_call1.json`) | 1440 px | LinkedIn (`linkedin.post.leads`) | Same 23 UI actions | 3,592 ms | 137 | 1 |
| `art` (`art_shop`, `art_shop_call1.json`) | 375 px | Instagram (`instagram.feed.sales`) | Same 23 UI actions | 3,489 ms | 137 | 1 |
| `art` (`art_shop`, `art_shop_call1.json`) | 1440 px | Instagram (`instagram.feed.sales`) | Same 23 UI actions | 3,626 ms | 137 | 1 |
| `author` (`author`, `author_call1.json`) | 375 px | Newsletter (`email.newsletter.readers`) | Same 23 UI actions (plus verified `Copies sold` copy on Results) | 3,587 ms | 137 | 1 |
| `author` (`author`, `author_call1.json`) | 1440 px | Newsletter (`email.newsletter.readers`) | Same 23 UI actions (plus verified `Copies sold` copy on Results) | 3,536 ms | 137 | 1 |
| `research_off` (`RESEARCH_RUN_LIVE=false`, new account) | 375 px | Step 1 only -> `/profile` -> Create (`/today`) | Finish Step 1 (no Steps 2 to 4 shown) -> Open Home -> stage bar Market -> verify Market & Campaigns empty states point to `/today` and promise no unavailable research -> Open Create | 874 ms | 36 | 0 |
| `research_off` (`RESEARCH_RUN_LIVE=false`, new account) | 1440 px | Step 1 only -> `/profile` -> Create (`/today`) | Same research-off flow | 926 ms | 36 | 0 |

Total runtime for `tests/test_research_to_result_e2e.py` (all 8 flows on one local server): **24.88 s** (well under the 2-minute ceiling).

---

## 2. Bugs found and fixes

No bugs were found in Codex's reserved files (`src/services/campaigns.py`, `src/services/weekly_plan_email.py`, `src/services/lifecycle_email.py`, `scripts/lifecycle_dry_run.py`), so zero `xfail` markers were needed.

| # | Bug found | Fix | Unit / E2E proof |
| --- | --- | --- | --- |
| 1 | `mark_setup_post_posted` in `src/api/setup_steps.py` read only `research.first_posts`, so after `"Run again (uses 1 run)"` moved campaign drafts into `research.past_posts`, clicking `"I posted this"` on an older draft returned HTTP 404 (`We could not find that draft post.`). | Updated `mark_setup_post_posted` to search `first_posts` and then `past_posts` (including when `first_posts` is empty or missing) and persist only the matched list (`6897737`). | `tests/test_setup_post_posted.py` (`test_mark_posted_finds_draft_in_past_posts`, `test_mark_posted_finds_past_posts_when_first_posts_missing`) and `tests/test_research_to_result_e2e.py` Step 7 + Mutation 4. |
| 2 | A second tap on an already-posted draft in `mark_setup_post_posted` overwrote `posted_at` with a fresh timestamp. | Preserved existing `posted` and `posted_at` once set (skipping redundant workspace writes when both are already set, and keeping existing `posted_at` when filling a missing `posted: true`) (`6897737`). | `tests/test_setup_post_posted.py` (`test_mark_posted_second_tap_never_moves_posted_at`, `test_mark_posted_preserves_existing_posted_at_when_posted_flag_missing`) and `tests/test_research_to_result_e2e.py` Step 7 repeat tap. |
| 3 | With `RESEARCH_RUN_LIVE=false` on a new account, `/profile` showed a Market empty state (`#cwMarketEmpty`) whose button opened `/welcome?edit=1` (`Build my market view in setup`), a Campaigns empty state (`#cwCampaignsEmpty`) pointing to non-existent Market opportunities (`See Market opportunities`), and a Market subtitle promising research that cannot run. | Passed `researchLive: Boolean(prof?.research_run)` from `src/api/static/profile.js` into `window.museCampaignWorkspace.sync(...)`, updated `src/api/static/campaign-workspace.js` so research-off empty states link to `/today` (`Open Create`) with honest copy and update `#pfCompetitorsSub`, bumped `?v=20261222-r2r1` on `campaign-workspace.js` and `profile.js` in `src/api/static/profile.html`, and updated version pins in `tests/test_market_workspace_e2e.py` and `tests/test_claude_files_a11y_e2e.py` (`81e9c16`). | `tests/test_research_to_result_e2e.py::test_research_off_empty_states_work_and_promise_no_research_e2e` + Mutation 5. |

---

## 3. Synthetic fixtures added

Created under `tests/fixtures/research_run/` (`56d7107`), using clearly made-up `.test` studio/imprint names, zero real people, zero em dashes, and zero invented numbers:

- `tests/fixtures/research_run/art_shop_call1.json` and `tests/fixtures/research_run/art_shop_call2.json` (`run1` + `run2` drafts for `instagram.feed.sales`)
- `tests/fixtures/research_run/author_call1.json` and `tests/fixtures/research_run/author_call2.json` (`run1` + `run2` drafts for `email.newsletter.readers`)
- `tests/fixtures/research_run/services_call2.json` (`run1` + `run2` drafts for `linkedin.post.leads` paired with existing `nplusalpha_call1.json`)

---

## 4. Tests run

All Python runs used `/Users/nav/meta-smb-gtm/.venv/bin/python` with `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= YOUTUBE_API_KEY= NO_PROXY=127.0.0.1,localhost`, and both launch audits used `/usr/bin/python3`. (Ruff lint/format checks ran via an offline local uv venv in `/tmp/r2r-venv` inside the sandbox, leaving no extra files in the repository.)

| Check | Scope | Result |
| --- | --- | --- |
| New E2E suite | `tests/test_research_to_result_e2e.py` | **PASS** (2/2 in 24.88 s) |
| New posted unit tests | `tests/test_setup_post_posted.py` | **PASS** (6/6) |
| Required existing suites + regression checks (batch 1) | `tests/test_research_to_result_e2e.py`, `tests/test_setup_post_posted.py`, `tests/test_campaign_workspace_e2e.py`, `tests/test_market_workspace_e2e.py`, `tests/test_research_run_step_b.py`, `tests/test_research_run_step_c_e2e.py`, `tests/test_research_reload_dec06_e2e.py`, `tests/test_setup_per_run_draft_ids.py`, `tests/test_claude_files_a11y_e2e.py`, `tests/test_seller_copy_we.py`, `tests/test_no_secrets_committed.py` | **PASS** (43/43 in 62.27 s) |
| Required existing suites (batch 2) | `tests/test_api_calls_per_page_e2e.py`, `tests/test_event_audit_e2e.py` | **PASS** (3/3 in 55.29 s) |
| Launch browser audit | `/usr/bin/python3 tests/launch_browser_audit.py` | **PASS** (20/20) |
| Launch account audit | `/usr/bin/python3 tests/launch_account_audit.py` | **PASS** (27/27) |
| Ruff lint & format | `ruff check . && ruff format --check .` | **PASS** (0 issues, 576 files formatted) |

---

## 5. Mutations (5/5 caught and reverted)

Each mutation was applied individually, confirmed to fail `tests/test_research_to_result_e2e.py` (`rc=1`), and immediately reverted with `git checkout -- <file>`.

| # | Required mutation | Injected fault | Guard test | Observed failure (`rc=1`) | Reverted |
| --- | --- | --- | --- | --- | --- |
| 1 | `"Run again"` keeps no history (`_past_posts` returns `[]`) | Returned `[]` at top of `_past_posts` in `src/api/setup_steps.py` | `tests/test_research_to_result_e2e.py -k test_research_on_full_journey` | `AssertionError: Missing older draft setup-post-research-audience-1-soft-54d307-v1 after Run again` (3.78 s) | Yes (`git checkout -- src/api/setup_steps.py`) |
| 2 | Create reads only `first_posts` (drop `past_posts` spread in `today.js`) | Removed `...(Array.isArray(researchMeta.past_posts) ? researchMeta.past_posts : []),` in `src/api/static/today.js` | `tests/test_research_to_result_e2e.py -k test_research_on_full_journey` | `TimeoutError: Page.wait_for_function: Timeout 15000ms exceeded` waiting for older draft `setupPostId` to load in Create (18.84 s) | Yes (`git checkout -- src/api/static/today.js`) |
| 3 | Market ignores the saved audiences, so it shows no opportunities | Set `const opportunities = [];` in `renderMarket()` in `src/api/static/campaign-workspace.js` | `tests/test_research_to_result_e2e.py -k test_research_on_full_journey` | `TimeoutError: Page.wait_for_selector: Timeout 15000ms exceeded` waiting for `#cwMarketOpportunities .cw-opp-card` (16.88 s) | Yes (`git checkout -- src/api/static/campaign-workspace.js`) |
| 4 | `"I posted this"` on an older draft is refused (undo `setup_steps.py` fix) | Restricted `mark_setup_post_posted` loop to `("first_posts",)` in `src/api/setup_steps.py` | `tests/test_research_to_result_e2e.py -k test_research_on_full_journey` | `AssertionError: ('services', 404)` on `POST /api/v1/setup/posts/{older_draft}/posted` (3.89 s) | Yes (`git checkout -- src/api/setup_steps.py`) |
| 5 | With research off, the empty state's button opens setup research instead of something that works | Pointed research-off `#cwMarketEmpty` button back to `/welcome?edit=1` (`Build my market view in setup`) in `src/api/static/campaign-workspace.js` | `tests/test_research_to_result_e2e.py -k test_research_off_empty_states` | `AssertionError: Market empty button opens setup research: /welcome?edit=1` (1.74 s) | Yes (`git checkout -- src/api/static/campaign-workspace.js`) |

Post-revert verification: `tests/test_research_to_result_e2e.py` and `tests/test_setup_post_posted.py` re-ran green (8/8).

---

## 6. Standing rules check

- Local `127.0.0.1` servers only; never touched `*.vercel.app`.
- Zero SQL, env, Vercel, Stripe, PostHog, or Supabase changes; zero live Muse calls or real emails.
- Zero edits to Codex's reserved files (`src/services/campaigns.py`, `src/services/weekly_plan_email.py`, `src/services/lifecycle_email.py`, `scripts/lifecycle_dry_run.py`, or their tests).
- Never pushed to `main` or `claude/ux-gap-ad-loop-nov17`; never ran `git worktree prune` or `git stash`.
- Nothing left uncommitted.
