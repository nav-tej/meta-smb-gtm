# Antigravity Report: Research Run Steps 2 to 4 (Dec 3)

- **Brief:** `docs/launch/antigravity-research-run-dec03.md`
- **Spec:** `docs/launch/SETUP_RESEARCH_RUN_DEC03.md`
- **Integration target:** `claude/ux-gap-ad-loop-nov17` (never `main`)

---

## Step A — Server for Steps 2 and 3 (Call 1)

- **Branch:** `gemini/research-run-step-a-dec03` (branched from `origin/claude/ux-gap-ad-loop-nov17` @ `484a46a`)
- **PR Compare URL:** `https://github.com/nav-tej/meta-smb-gtm/compare/claude/ux-gap-ad-loop-nov17...gemini/research-run-step-a-dec03?expand=1`

### Files Added / Updated
- `src/models/research_run.py` (new): Pydantic v2 schemas for Call 1 LLM output (matching `tests/fixtures/research_run/nplusalpha_call1.json`), verified presets, offer card, buyer searches, verified similar businesses, verified audience cards, and `/api/v1/setup/market` request/response models.
- `src/services/research_run.py` (new):
  - `run_market_research(...)`: Call 1 over non-dismissed saved profile entries wrapped in `<untrusted_seller_data>`, preserving the seller's and buyers' own domain vocabulary in plain sentences, using `CALL1_MAX_OUTPUT_TOKENS = 6000`.
  - Strict citation validation (`filter_presets`, `filter_offer`, `filter_audiences`): drops any preset (`business_type`, `goal` in `VALID_GOALS`, `main_channel`), offer bullet, or audience card whose `source_url` is missing, `javascript:`, or not in the scanned URL pool.
  - `verify_similar_businesses(...)`: free robots- and SSRF-guarded crawl of candidate sites, dropping marketplaces, directories, social networks, and the seller's own domain, keeping at most 8 live sites with real log lines.
  - Plain-language error handling for `MetaAPIError` (including `empty message content`) charging 0 runs, per-run cost logging (`ONBOARDING_COST_CEILING_USD = 0.25`), and 2-call onboarding cap (`MAX_ONBOARDING_MUSE_CALLS = 2`).
- `src/api/setup_steps.py` (new): `POST /api/v1/setup/market` (verified accounts only, CAS version check, owner binding), persisting proposed `source="setup_run"` entries via `merge_rescan_proposals` without overwriting seller edits/dismissals, saving research details under `preferences.profile_meta.research`, and filling `onboarding.business_type` / `onboarding.goal` only where empty.
- `src/models/seller.py`: added `"setup_run"` to `MemorySource`.
- `src/api/main.py`: mounted `setup_steps.router` under `/api/v1`.
- `tests/test_research_run_step_a.py` (new): offline tests using `tests/fixtures/research_run/nplusalpha_call1.json` (zero live Muse calls).

### Step A Verification Results

| Gate | Command | Result |
| --- | --- | --- |
| Ruff lint | `/Users/nav/meta-smb-gtm/.venv/bin/ruff check .` | **0 errors** (`All checks passed!`) |
| Ruff format | `/Users/nav/meta-smb-gtm/.venv/bin/ruff format --check .` | **466 files already formatted** |
| Full pytest (`make check`) | `BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite NO_PROXY=127.0.0.1,localhost make PY=/Users/nav/meta-smb-gtm/.venv/bin check` | **1,181 passed, 0 failed, 34 skipped** (9m 43s) |
| Step A tests | `pytest -q tests/test_research_run_step_a.py` | **4 passed, 0 failed** |
| Launch browser audit | `NO_PROXY=127.0.0.1,localhost /usr/bin/python3 tests/launch_browser_audit.py` | **20 passed, 0 failed** |
| Launch account audit | `NO_PROXY=127.0.0.1,localhost /usr/bin/python3 tests/launch_account_audit.py` | **27 passed, 0 failed** |
| Node contracts | 10 standalone `tests/*.cjs` (+ 2 pytest-invoked) | **12/12 passed** |

### Step A Mutation Checks (3/3 caught and restored)

| # | Injected Mutation | Catching Test & Assertion | Status |
| --- | --- | --- | --- |
| 1 | `src/services/research_run.py` (`filter_presets`): allowed `main_channel` preset without a cited `source_url` | `test_call1_uses_nplusalpha_fixture_filters_citations_and_verifies_sites` & `test_setup_market_route_auth_persistence_empty_reply_and_third_call_cap`: `AssertionError: assert VerifiedPreset(...) is None` | Caught & restored |
| 2 | `src/services/research_run.py` (`run_market_research`): removed `if e.status != "dismissed"` filter | `test_call1_uses_nplusalpha_fixture_filters_citations_and_verifies_sites`: `AssertionError: assert 'DISMISSED_OFFER_DO_NOT_SEND' not in user_prompt` | Caught & restored |
| 3 | `src/services/research_run.py` (`check_onboarding_budget`): bypassed `calls_used >= MAX_ONBOARDING_MUSE_CALLS` | `test_setup_market_route_auth_persistence_empty_reply_and_third_call_cap`: `AssertionError: assert 200 == 429` | Caught & restored |

---

## Step B — Step 4: Your First Posts (Call 2)

- **Branch:** `gemini/research-run-step-b-dec03` (stacked on Step A `cebb961`)
- **PR Compare URL:** `https://github.com/nav-tej/meta-smb-gtm/compare/claude/ux-gap-ad-loop-nov17...gemini/research-run-step-b-dec03?expand=1`

### Files Added / Updated
- `src/models/research_posts.py` (new): Pydantic v2 schemas for Call 2 LLM output (`PostDraftLLM`, `FirstPostsLLMOutput`), `VerifiedPostDraft`, `/api/v1/setup/posts` request/response, and `/api/v1/setup/posts/{post_id}/posted`.
- `src/services/research_posts.py` (new):
  - `run_first_posts(...)`: Call 2 generating 3 drafts for the chosen audience on the main channel from a curated cell in `data/playbooks/*.json`.
  - Attaches the seller's own Step 1 photos (`http(s)` only, rejecting `javascript:` and dismissed photos; zero AI image generation at setup).
  - Strictly excludes dismissed offers, dismissed audiences, and unconfirmed voice traits (`status != "accepted"`).
  - Stamps every draft with `"why_this_post"` (naming playbook cell ID, structure name, and audience) and the 5-field `playbooks.lineage_tag(...)`.
  - Shares the strict 2-call / `$0.25` onboarding cap with Call 1 and logs per-run cost; catches `MetaAPIError` (including `empty message content`) with a plain-language seller message and 0 runs charged.
- `src/api/setup_steps.py`: added `POST /api/v1/setup/posts` and `POST /api/v1/setup/posts/{post_id}/posted` (verified accounts only, CAS version check, owner binding).
- `tests/test_research_run_step_b.py` (new): offline unit & API tests for Call 2, Call 1 -> Call 2 two-call cap, dismissed-card & unconfirmed-trait exclusion, Step 1 photos, 5-field lineage tags, empty-reply handling, and mark-posted persistence.

### Step B Verification Results

| Gate | Command | Result |
| --- | --- | --- |
| Ruff lint | `/Users/nav/meta-smb-gtm/.venv/bin/ruff check .` | **0 errors** (`All checks passed!`) |
| Ruff format | `/Users/nav/meta-smb-gtm/.venv/bin/ruff format --check .` | **470 files already formatted** |
| Full pytest (`make check`) | `BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite NO_PROXY=127.0.0.1,localhost make PY=/Users/nav/meta-smb-gtm/.venv/bin check` | **1,183 passed, 0 failed, 34 skipped** (9m 37s) |
| Step A + Step B tests | `pytest -q tests/test_research_run_step_a.py tests/test_research_run_step_b.py` | **6 passed, 0 failed** |
| Launch browser audit | `NO_PROXY=127.0.0.1,localhost /usr/bin/python3 tests/launch_browser_audit.py` | **20 passed, 0 failed** |
| Launch account audit | `NO_PROXY=127.0.0.1,localhost /usr/bin/python3 tests/launch_account_audit.py` | **27 passed, 0 failed** |
| Node contracts | 10 standalone `tests/*.cjs` (+ 2 pytest-invoked) | **12/12 passed** |

### Step B Mutation Checks (3/3 caught and restored)

| # | Injected Mutation | Catching Test & Assertion | Status |
| --- | --- | --- | --- |
| 1 | `src/services/research_posts.py`: removed `e.status != "dismissed"` filter in `run_first_posts` and `_extract_active_offers` | `test_call2_excludes_dismissed_cards_uses_step1_photos_and_lineage_tags`: `AssertionError: assert 'DISMISSED_TOP_SERVICE' not in user_prompt` | Caught & restored |
| 2 | `src/services/research_run.py`: bypassed `calls_used >= MAX_ONBOARDING_MUSE_CALLS` across Call 1 + Call 2 | `test_setup_posts_route_two_call_cap_empty_reply_and_mark_posted`: `AssertionError: assert 200 == 429` | Caught & restored |
| 3 | `src/services/research_posts.py`: relaxed `_extract_confirmed_voice_traits` from `status == "accepted"` to `status != "dismissed"` | `test_call2_excludes_dismissed_cards_uses_step1_photos_and_lineage_tags`: `AssertionError: assert 'UNCONFIRMED_TRAIT_DO_NOT_SEND' not in user_prompt` | Caught & restored |


---

## Step C — UI for Steps 2 to 4 in `/welcome`

- **Branch:** `gemini/research-run-step-c-dec03` (branched from latest `origin/claude/ux-gap-ad-loop-nov17` @ `b0623ee`, confirming Claude's `6259b72` `"Setup guesses what you offer from your site, with its reason"` is present, with Step A + Step B cherry-picked cleanly on top)
- **PR Compare URL:** `https://github.com/nav-tej/meta-smb-gtm/compare/claude/ux-gap-ad-loop-nov17...gemini/research-run-step-c-dec03?expand=1`

### Files Added / Updated
- `src/api/static/welcome.html`: preserved Setup v2 screens (`#wkScreenLink`, `#wkScreenReading`, `#wkScreenGaps`, `#wkScreenProfile`, Claude's `#wkKindGuess`, `#wkScreenRecs`), added `.wk-shell` with 4-step rail (`#wkResearchRail`: Your business, Similar businesses, Who buys, Posts + compact mobile top bar `#wkRailMobileBar` + `Fix` button), guest gate `#wkGuestResearchGate` (`"Create your free account to see who buys from you and your first posts"`), verified `#wkStartMarketBtn`, and screens `#wkScreenMarket`, `#wkScreenAudiences`, and `#wkScreenPosts`. Bumped `welcome.css?v=20261203-rr2` & `welcome.js?v=20261203-rr2` with zero banned words in `<main>`.
- `src/api/static/index.html` & `tests/test_ad_loop_links.py`: synced pinned `welcome.js?v=20261203-rr2`.
- `src/api/static/welcome.css`: responsive Style C layout for the 4-step left rail (desktop) and compact top bar (375 px), pure white/stone post cards (`#fff` / `#f7f6f2`), mint only on small status pills, forest `#0f4d2e` only on the single primary button per screen, and `>= 44px` tap targets.
- `src/api/static/welcome.js`:
  - Wired rail syncing, Step 1 guest gate vs verified Step 2 trigger, serialized `persistProfileEntryAction` queue so `Right` / `Fix` / `Not me` saves never race Step 4 Call 2 or trigger 409 conflicts.
  - Rendered Call 1 presets with reason + `See the page` + `Change` where saved answers always win and uncited presets never render (`safeHttpHref(preset.source_url)` guard).
  - Wired `Right` / `Fix` / `Not me` on every Step 2 and Step 3 card, persisting audience/offer confirmations and dismissals to `/api/v1/profile/entries/{id}`.
  - Rendered Step 4's 3 drafts with the seller's Step 1 photo, `"Why this post"`, `Copy`, `Download`, and `"I posted this"` (`POST /api/v1/setup/posts/{id}/posted`) + `"What happens next"` banner.
  - Exposed carry-over hook `window.museSetupResearch.startStep2(verifiedAccount)` for Claude's sign-up carry-over.
- `src/api/setup_steps.py`: fixed `_merge_setup_run_cards(...)` so saving Step 2/4 `setup_run` cards preserves all Step 1 `shop_scan` offers and photos (caught by the Step C full-stack E2E test!) while still protecting seller edits and dismissals.
- `tests/test_research_run_step_c_e2e.py` (new): dual-viewport (375 px & 1440 px) headless Chromium E2E test walking Step 1 (guest gate + Claude's `#wkKindGuess`) -> `window.museSetupResearch.startStep2(...)` hook -> Step 2 (presets, saved answer wins, uncited preset hidden, offer Fix, similar business Not me) -> Step 3 (audience Not me + Right) -> Step 4 (3 white/stone drafts, Step 1 photo loaded, Why this post, dismissed audience absent from UI & Call 2 prompt, Copy, Download, I posted this).
- `docs/launch/screenshots/research-run-step-c-dec03/`: captured & visually inspected 375 px screenshots (`step1-guest-gate-375.png`, `step2-market-presets-375.png`, `step3-audiences-375.png`, `step4-posts-375.png`).

### Step C Verification Results

| Gate | Command | Result |
| --- | --- | --- |
| Ruff lint | `/Users/nav/meta-smb-gtm/.venv/bin/ruff check .` | **0 errors** (`All checks passed!`) |
| Ruff format | `/Users/nav/meta-smb-gtm/.venv/bin/ruff format --check .` | **471 files already formatted** |
| JS syntax | `node --check src/api/static/welcome.js` | **Passed** |
| Full pytest (`make check`) | `BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite NO_PROXY=127.0.0.1,localhost make PY=/Users/nav/meta-smb-gtm/.venv/bin check` | **1,194 passed, 0 failed, 34 skipped** (9m 45s) |
| Step A + B + C tests | `pytest -v tests/test_research_run_step_a.py tests/test_research_run_step_b.py tests/test_research_run_step_c_e2e.py` | **9 passed, 0 failed** (375 px & 1440 px) |
| Launch browser audit | `NO_PROXY=127.0.0.1,localhost /usr/bin/python3 tests/launch_browser_audit.py` | **20 passed, 0 failed** |
| Launch account audit | `NO_PROXY=127.0.0.1,localhost /usr/bin/python3 tests/launch_account_audit.py` | **27 passed, 0 failed** |
| Node contracts | 10 standalone `tests/*.cjs` + 2 pytest wrappers (`test_portal_demo.py`, `test_youtube_purge_sql.py`) | **12/12 passed** |

### Step C Mutation Checks (3/3 caught and restored)

| # | Injected Mutation | Catching Test & Assertion | Status |
| --- | --- | --- | --- |
| 1 | `src/api/static/welcome.js` (`renderResearchPresets`): removed `safeHttpHref(chPreset.source_url)` guard so an uncited `main_channel` preset rendered | `test_step_c_full_flow_guest_gate_carryover_and_posts[viewport0]`: `AssertionError: Uncited main_channel preset must NEVER be rendered` | Caught & restored |
| 2 | `src/api/static/welcome.js` (`renderAudiencesScreen`): omitted `persistProfileEntryAction(aud.id, 'dismiss')` on `Not me` | `test_step_c_full_flow_guest_gate_carryover_and_posts[viewport0]`: `AssertionError: assert (... and 'proposed' == 'dismissed')` | Caught & restored |
| 3 | `src/services/research_run.py` (`check_onboarding_budget`): bypassed `calls_used >= MAX_ONBOARDING_MUSE_CALLS` | `test_setup_market_route_auth_persistence_empty_reply_and_third_call_cap` & `test_setup_posts_route_two_call_cap_empty_reply_and_mark_posted`: `AssertionError: assert 200 == 429` | Caught & restored |
