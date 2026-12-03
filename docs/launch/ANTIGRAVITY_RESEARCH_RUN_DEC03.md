# Antigravity Completion Report: Setup Research Run + Explee Parity Phase 1 (Items 1–5)

- **Date:** 2026-12-03
- **Branch:** `gemini/research-run-dec03` (branched from `origin/claude/ux-gap-ad-loop-nov17` @ `385589a`)
- **Base PR Target:** `claude/ux-gap-ad-loop-nov17` (never `main`)
- **Specs Implemented:**
  - `docs/launch/SETUP_RESEARCH_RUN_DEC03.md` (4-step Setup Research Run, home hero Step 1 inline, `/welcome` Style C, `/today` profile-first opening)
  - `docs/launch/EXPLEE_PARITY_DEC03.md` Phase 1 items 1–5 (Run API with idempotency/progress/ETA, One-sentence description, Fit criteria 0–5, Audiences as campaigns, "What's next" state per audience)
- **Out of Scope (owned by Claude, untouched):**
  - Supabase `setup_runs` SQL migration, `account_deletion.sql`, sign-up email code template
  - Parity Phase 1 item 6 (Usage) and item 7 (Feedback)

---

## 1. Summary of Changes

### Backend & Models
- **`src/models/setup_run.py` (new):** Complete Pydantic v2 schemas for the Setup Research Run and Parity items 1–5 (`StructuredDescriptionProfile`, `FitCriterionScore`, `SimilarBusinessCard`, `AudienceWhatsNext`, `PostVariantDraft`, `AudienceCampaignCard`, `OfferSummaryCard`, `SiteSnapshotCard`, `SetupRunStepState`, `SetupRunRecord`, and request models).
- **`src/services/setup_run_store.py` (new):** Atomic JSON persistence under `setup_runs_dir` (`data/setup_runs`, `/tmp/muse-setup-runs` on Vercel), unguessable 192-bit `run_id`, 7-day TTL, scoped idempotency key lookup/binding, single-claim ownership enforcement (`403` on cross-account access), and isolated daily onboarding trial pool enforcing strict `<= 2` Muse calls/run and `<= $0.50` ceiling (`$0.25` target).
- **`src/services/setup_research.py` (new):**
  - **Item 2 (`parse_business_description`):** Free deterministic parser mapping plain-language sentences into editable structured profiles (`creator_kind`, `offer`, `audiences`, `channels`, `price_range`, `location`, `goal`, `needs_muse_refinement`).
  - **Step 1 (`run_step_site`):** Free deterministic reading of website URLs (robots + SSRF + blocked-host guard), one-sentence descriptions, or 3-question no-website answers; saves `source: setup_run` profile entries while preserving prior Fixes/dismissals across re-runs.
  - **Item 3 (`verify_and_score_similar_businesses`):** Free crawl verification of candidate similar businesses (robots + SSRF + blocked hosts Etsy/Instagram/Facebook/Saatchi/Amazon excluded, `<= 8` kept), each scored `0..5` on 3 explicit criteria (`offer_match`, `audience_overlap`, `channel_and_price_fit`) with plain-language reasons.
  - **Steps 2 & 3 (`run_step_market` — Onboarding Call 1):** Structured offer summary (uncited claims stripped and marked `is_guess=True`), buyer search phrases, verified similar businesses, and 3–6 audiences as campaigns (`brief`, `channel`, `cadence`, curated `playbook_cell` from `src/services/playbooks.py`, and `"what's next"` state).
  - **Item 5 (`compute_audience_whats_next`):** Deterministic per-audience status machine covering `needs_account`, `needs_photo`, `out_of_runs`, `needs_approval`, `post_due` (`"Post due Thursday"`), and `waiting_for_result` (`"Log how it did"`).
  - **Step 4 (`run_step_posts` — Onboarding Call 2):** First post + 3 variants across the audience's curated playbook cell structures with 5-field `lineage_tag`, seller's own Step 1 photo only, strict exclusion of dismissed offers, week approval (`approve_audience_week`), posted tracking (`mark_post_published`), and workspace sync (`apply_run_to_workspace_doc`).
- **`src/api/setup_runs.py` (new):** Mounted at `/api/v1/setup/*`:
  - `POST /api/v1/setup/describe`
  - `POST /api/v1/setup/runs` (supports `Idempotency-Key` header and body)
  - `GET /api/v1/setup/runs/{run_id}` (progress %, ETA, step logs, cards)
  - `POST /api/v1/setup/runs/{run_id}/claim`
  - `POST /api/v1/setup/runs/{run_id}/steps/site`
  - `POST /api/v1/setup/runs/{run_id}/steps/market`
  - `POST /api/v1/setup/runs/{run_id}/steps/posts`
  - `POST /api/v1/setup/runs/{run_id}/fix`
  - `POST /api/v1/setup/runs/{run_id}/similar`
  - `POST /api/v1/setup/runs/{run_id}/audiences/{audience_id}/approve`
  - `POST /api/v1/setup/runs/{run_id}/approve-week`
  - `POST /api/v1/setup/runs/{run_id}/posts/{post_id}/posted`
- **`src/api/profile.py`:** Added single-CAS batch accept endpoint `POST /api/v1/profile/accept`.
- **`src/api/onboarding.py`:** Added `creator_kind="creator"`, optional `goal`, `website_url`, server-side legacy tone normalization (`normalize_tone`), and preservation of `memory_entries`, `profile_meta`, `audience_campaigns`, `setup_run_id`.
- **`src/api/main.py` & `src/config.py` & `.gitignore`:** Mounted `setup_runs.router`, registered `font/woff2` MIME type, added onboarding budget/storage settings, and gitignored `data/setup_runs/`.
- **`src/models/seller.py`, `src/models/content_plan.py`, `src/models/outcome.py`:** Added `"setup_run"` and `"interview"` to `MemorySource` and optional `lineage_tag` to plan/outcome models.

### Frontend & Design System (Style C)
- **`src/api/static/welcome.html`, `src/api/static/welcome.css`, `src/api/static/research-run.js`:**
  - Rebuilt `/welcome` in Style C (`tokens.css?v=20261203-rr1`, self-hosted Figtree, pure white/neutral stone surfaces around cards, mint reserved for small non-visual status pills, forest `#0f4d2e` on the single primary CTA per view).
  - Start screen supports website link, one-sentence description (`POST /api/v1/setup/describe` with inline editable preview), 3-question no-website flow, kind chips (`>= 44px` targets), and `?edit=1` workspace prefill.
  - 4-step rail on desktop (`>= 900px`) and compact single top progress bar on mobile (`375px`) with live server log lines, inline `Right` / `Fix` / `Not me` controls, 3 fit score bars (`0–5`) per verified similar business, audiences as campaigns with `"What's next"` bars, Step 4 first post + 3 playbook variant tabs, `"Approve this week's plan"`, and `"I posted this"`.
  - Uses `#rrMain` so legacy `#wkMain` code exits early with zero extra API calls.
- **`src/api/static/index.html`:** Upgraded `#loggedOutHero` (`#homeResearchHero`) with inline Step 1 website input running `POST /api/v1/setup/runs` before sign-up, real clickable business examples (Artist / Consulting / Author — zero API calls on load), 5-row weekly loop, guest phone height `< 8.0` screens, and shared asset pin `research-run.js?v=20261203-rr1`.
- **`src/api/static/today.js`:** Profile-first opening preferring accepted/edited `offer.item.*`/`books.*`/`services.*` (excluding `dismissed`), naming the active campaign's `playbook_cell.id` in `#dailyReason`, and skipping redundant storefront auto-import when a profile offer is already active.

---

## 2. Visual Verification (375 px Mobile Screenshots)

All 5 real-browser screenshots at `375x844` were captured by `tests/test_setup_research_run_e2e.py` and visually inspected for contrast, zero horizontal overflow, `[hidden]` handling, touch target height (`>= 44px`), and Style C surface rules (white/stone post cards, mint restricted to small status pills, single forest primary CTA per view):

| Screen | Screenshot |
| --- | --- |
| Guest Home Hero — inline Step 1 preview before sign-up | `docs/launch/screenshots/research-run-dec03/home-hero-step1-375.png` |
| `/welcome` Step 1 — compact mobile progress bar, Fix persistence, sign-in gate | `docs/launch/screenshots/research-run-dec03/welcome-step1-rail-375.png` |
| `/welcome` Step 2 — offer summary + verified similar business with 3 fit scores (`0–5`) | `docs/launch/screenshots/research-run-dec03/welcome-step2-fit-375.png` |
| `/welcome` Step 3 — audiences as campaigns (`linkedin.post.leads`, cadence, `"What's next"`) | `docs/launch/screenshots/research-run-dec03/welcome-step3-audiences-375.png` |
| `/welcome` Step 4 — first post + 3 playbook variant tabs, `"Post due Thursday"`, `"I posted this"` | `docs/launch/screenshots/research-run-dec03/welcome-step4-posts-375.png` |

---

## 3. Verification Results

All checks were executed offline with zero live Muse calls, zero hosted SQL changes, and `NO_PROXY=127.0.0.1,localhost`:

| Gate | Command | Result |
| --- | --- | --- |
| Ruff lint | `/Users/nav/meta-smb-gtm/.venv/bin/ruff check .` | **0 errors** (`All checks passed!`) |
| Ruff format | `/Users/nav/meta-smb-gtm/.venv/bin/ruff format --check .` | **464 files already formatted** |
| Full pytest suite (`make check`) | `BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite NO_PROXY=127.0.0.1,localhost make PY=/Users/nav/meta-smb-gtm/.venv/bin check` | **1,183 passed, 0 failed, 34 skipped** (9m 37s) |
| New unit & API contract tests | `pytest -q tests/test_setup_research_run.py` | **6 passed, 0 failed** |
| New dual-viewport browser E2E | `pytest -q tests/test_setup_research_run_e2e.py` | **2 passed, 0 failed** (375 px & 1440 px) |
| API call-ceiling gate | `pytest -q tests/test_api_calls_per_page_e2e.py` | **Passed** (existing ceilings unchanged) |
| Release check tests | `pytest -q tests/test_release_check.py` | **68 passed, 0 failed** |
| Launch browser audit | `NO_PROXY=127.0.0.1,localhost /usr/bin/python3 tests/launch_browser_audit.py` | **20 passed, 0 failed** |
| Launch account audit | `NO_PROXY=127.0.0.1,localhost /usr/bin/python3 tests/launch_account_audit.py` | **27 passed, 0 failed** |
| Node JS contract suites | `node tests/*.cjs` (10 standalone + 2 pytest-invoked) | **12/12 passed** |

---

## 4. Mutation Verification Checks

Four targeted mutations were injected one at a time, confirmed caught by `tests/test_setup_research_run.py`, and restored cleanly (with all tests re-verified green afterward):

| # | Injected Mutation | Catching Test & Failure | Outcome |
| --- | --- | --- | --- |
| 1 | `src/services/setup_research.py`: Set `is_guess=False` on uncited offer bullets after stripping invalid `source_url` | `test_services_research_run_full_loop_fit_scores_fixes_and_cap`: `AssertionError: assert False is True` on `fake_bullet.is_guess` | Caught & restored |
| 2 | `src/services/setup_run_store.py`: Bypassed `run.muse_calls_used >= MAX_ONBOARDING_MUSE_CALLS` guard | `test_services_research_run_full_loop_fit_scores_fixes_and_cap`: `AssertionError: assert 3 == 2` on `len(fake_meta.calls)` | Caught & restored |
| 3 | `src/services/setup_research.py`: Removed dismissed-item filter in `_active_site_offers` | Initially survived because earlier test only dismissed before a Step 1 re-run; strengthened test to also dismiss top active offer right before Step 4 -> caught `AssertionError: assert 'Launch sprint' in ['Advisory']` | Test strengthened, caught & restored |
| 4 | `src/services/setup_research.py`: Replaced `merge_rescan_proposals` with raw `incoming_entries` and skipped `_apply_fixes_to_run` on re-run | `test_services_research_run_full_loop_fit_scores_fixes_and_cap`: `AssertionError: assert 'Fractional CMO' not in ['Fractional CMO', 'Launch sprint', 'Advisory']` | Caught & restored |
