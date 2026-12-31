# Growth Memory P2: Paid Weekly/Biweekly Refresh + Weekly Email Section (Dec 29)

Builds Growth Memory P2 from `docs/launch/GROWTH_MEMORY_PLAN_DEC28.md` on top of Growth Memory P1 wiring (`gemini/growth-memory-p1-wiring-dec29`).

## What changed

1. **Feature flag (`src/config.py`):**
   - Added `growth_memory_live: bool = False` (`GROWTH_MEMORY_LIVE`). Off by default; waits for Nav's OK (alongside `watchlist_checks.sql` and `WATCHLIST_AUTO_CHECK_ENABLED`).
2. **Paid refresh service (`src/services/growth_memory_refresh.py`, `src/models/growth_memory.py`):**
   - Added optional `last_refreshed_at` timestamp on `GrowthMemory`.
   - `run_paid_refresh()` enforces four strict gates before any Muse call or usage-meter reservation:
     - `GROWTH_MEMORY_LIVE=true` (`flag_off` otherwise);
     - paid subscription plan only (`starter`, `growth`, `unlimited`; never `trial`/free);
     - cadence due check (`weekly` = 7 days default, `biweekly` = 14 days via `preferences.growth_memory_cadence`);
     - non-empty incremental delta (`collect_new_evidence`: new results, posted/skipped posts, or changed watched sites since `last_refreshed_at`; skips with zero calls when nothing changed).
   - Caps Muse Spark output at `2,000` tokens (`REFRESH_MAX_OUTPUT_TOKENS = 2000`), separates `<untrusted_competitor_changes>` from `<new_seller_evidence>` and `<seller_growth_memory>` with `<`/`>` JSON-escaped, and reserves/settles through `usage_meter.authorize_operation` / `finish_operation`.
   - Validates learnings through `growth_memory.merge()` and validates 2 to 4 proposed hook concepts per active campaign through `post_suggestions.validate()` (dropping seller avoid words, invented numbers, em dashes, and unverified quotes) before storing them in `document.post_suggestions` marked `experiment: True`, `source: "growth_memory_refresh"`.
3. **Scheduled watchlist check hook (`src/api/intel.py`):**
   - Runs `run_paid_refresh()` right after `watchlist_store.save_checks()` succeeds inside `GET /api/v1/watchlist/run` ONLY when `GROWTH_MEMORY_LIVE=true`. Any refresh failure is logged and isolated so watchlist checks keep succeeding.
4. **Weekly email `"What we learned"` section (`src/services/weekly_plan_email.py`):**
   - Keeps `plan_rows()` strictly at its 4 existing rows (`Changed`, `Move`, `Post`, `Result`).
   - Renders an optional HTML-escaped `"What we learned"` section (top active learning + `"Next test"` experiment, linking to `/profile#learned`) in `render_weekly_plan()` only for own workspaces with active memory; omitted when empty or in sample mode.

## Verification

- `ruff check src/ tests/` and `ruff format --check`: clean.
- `test_growth_memory_refresh.py`, `test_weekly_plan_email.py`, `test_auto_watchlist.py`, `test_lifecycle_email.py`, `test_no_secrets_committed.py`: 109 passed, 0 skipped, 0 failed.
- Mutations (`growth_memory_p2_refresh_mutations.py`): 10/10 caught (files restored byte-for-byte, unmutated passed).
- Zero paid Muse calls, zero hosted SQL changes, zero feature flag changes, zero real emails.
