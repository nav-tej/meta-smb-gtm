# Dec 29: Analytics Lineage Labels + Home "This week" Next Experiment Row

Branch: `gemini/analytics-and-home-exp-dec29` (built on `origin/gemini/growth-memory-p1-dec28`, PR #91).
Scope: `GROWTH_MEMORY_PLAN_DEC28.md` analytics labels (lines 249-250) and Home `"This week"` next-experiment surface (line 167).

## What changed

### Labels-only analytics on Create (`src/api/static/today.js`, `src/api/static/today.html`)
- Added `draftAnalyticsLabels()` and strict label validation (`ANALYTICS_LABEL_RE = /^[a-z0-9_.:-]{1,64}$/i`) so `post_copied`, `post_downloaded`, `post_marked_posted`, and newly tracked `post_skipped` carry `angle`, `hook_source`, `cell_id`, and `structure_id` when present on a campaign or setup post.
- Never sends any seller words, titles, captions, or URLs; omits keys on plain/starter drafts so existing 4-key contracts stay intact.

### Home `"This week's plan"` next-experiment row (`src/api/static/welcome.js`, `src/api/static/index.html`, `src/api/static/welcome.html`)
- Surfaces `doc.growth_memory.next_experiments[0]` as a `"Next test"` row (`#thisWeekExperimentRow`) inside `#firstMoveCard` using data already present on the workspace (zero extra network calls).
- Maps all 12 growth-memory angle ids to plain-English labels (e.g., `Try: Belief vs reality`), shows the 1-line reason, and links quietly (`tw-quiet`, preserving Home's single filled button) to `/profile#learned`.
- Hidden cleanly when `next_experiments` is empty.

### Asset pins
- Pinned `today.js?v=20261229-an1` and `welcome.js?v=20261229-an1` across pages and pin tests.

## Verification

- `ruff check .` and `ruff format --check`: passed.
- Unit & analytics tests (`test_analytics.py`, `test_no_secrets_committed.py`, `test_seller_copy_we.py`): 19/19 passed.
- Playwright E2E at 375 and 1440 px (`test_whole_loop_e2e.py`, `test_api_calls_per_page_e2e.py`, `test_growth_memory.py`, `test_growth_memory_e2e.py`, `test_analytics_and_home_exp_e2e.py`, `test_one_editor_e2e.py`, `test_starter_in_create_e2e.py`, `test_event_audit_e2e.py`): 23/23 passed.
- Audits: `launch_account_audit.py` 27/27, `launch_browser_audit.py` 20/20.
- 8/8 Node UI contracts passed.
- Mutations (`/Users/nav/muse-worktrees/.coordinator/mutations/analytics_and_home_exp_mutations.py`): 7/7 caught, byte-for-byte restored.
