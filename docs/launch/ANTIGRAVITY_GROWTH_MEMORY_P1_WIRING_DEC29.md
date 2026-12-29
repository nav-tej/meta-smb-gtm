# Growth Memory P1 Wiring + Voice/Memory Loop (Dec 29)

Completes Growth Memory P1 from `docs/launch/GROWTH_MEMORY_PLAN_DEC28.md` on top of the combined Dec 29 release candidate (`8407234`).

## What changed

1. **Setup Call 2 memory seeding (zero extra Muse call):**
   - Added `growth_memory.seed_from_setup()` in `src/services/growth_memory.py` to seed `document.growth_memory` with the seller's default objective (never overwriting a seller-edited objective) and up to 3 starter `next_experiments` mapped via `ANGLE_BY_STRUCTURE` citing each setup draft's real ID.
   - Wired `src/api/setup_steps.py` (`POST /api/v1/setup/posts`) to seed growth memory and merge optional `memory_updates` returned by Call 2 (with `c1..cN` refs resolved back to verified `similar_businesses` IDs in `src/services/research_posts.py`). Bad updates are dropped silently and never fail setup.
2. **Every live Muse run checks and updates growth memory (no extra call):**
   - Added `growth_memory.has_memory_signal()`, `format_memory_prompt()` (separating `<seller_growth_memory>` from `<untrusted_market_notes>` with `<`/`>` JSON-escaped), and `best_effort_merge_account_memory()`.
   - Wired `memory_context` and optional `memory_updates` into Setup Call 1 (`src/services/research_run.py` + `src/api/setup_steps.py`), Setup Call 2 (`src/services/research_posts.py`), Competitor Analysis (`src/services/competitor_intel.py` + `src/api/intel.py`), Competitor Discovery (`src/services/research_targets.py` + `src/api/research_targets.py`), Create's live Content Plan (`src/services/content_plan.py` + `src/api/content_plan.py`), and Profile Summary (`src/services/seller_profile.py` + `src/api/profile.py`).
   - Added `memory` as the first optional block dropped under Call 1 (`24,000` B) and Call 2 (`16,000` B) byte budgets.
3. **Closed deterministic Voice + Growth Memory loop:**
   - Added `growth_memory.angle_scores_from_memory()` (bounded `-0.4..+0.4`, active learnings and experiments only, never dismissed/retired).
   - Updated `post_suggestions.for_draft()` to rank multiple candidates per step using `voice_fit.rank_suggestions()` and memory angle scores.
   - Updated `draft_angles.choose_structure()` to incorporate growth memory angle scores without overriding explicit campaign skips (`not_true` / `not_my_voice`), heavy rewrites, or verified campaign positives.
   - Updated `campaigns.draft_lines()` to apply mechanical voice rules (word swaps, punctuation) and block suggestions that violate updated seller avoid words/phrases.
   - Updated `campaigns.update_post()` to save seller-rewritten posted opening lines into `voice_profile.sample_lines` (`field_sources.sample_lines = "learned"` unless already `"seller"`).

## Verification

- `ruff check src/ tests/` and `ruff format --check`: clean.
- Unit/API suite (`test_growth_memory_p1_wiring.py`, `test_growth_memory.py`, `test_real_drafts.py`, `test_real_draft_words.py`, `test_draft_angles.py`, `test_call2_answers.py`, `test_post_suggestions.py`, `test_research_run_step_a.py`, `test_research_run_step_b.py`, `test_research_targets.py`, `test_content_plan.py`, `test_competitor_intel.py`, `test_memory_profile.py`): 301 passed, 0 failed.
- Mutations:
  - `growth_memory_p1_wiring_mutations.py`: 10/10 caught (files restored byte-for-byte, unmutated passed).
  - `real_drafts_mutations.py`: 16/16 caught.
- Zero paid Muse calls, zero hosted SQL changes, zero feature flag changes.
