# Antigravity: Three First Posts That Read As Three Different Posts (Jan 1)

**Branch:** `gemini/draft-variety-jan01` (from `b4ae893`, integration; Release PR #105)
**Worktree:** `/Users/nav/muse-worktrees/draft-variety-jan01`

## What changed

1. **Distinct shapes for every slot (`src/services/draft_angles.py`, `src/services/research_posts.py`):**
   - Added `ThirdAngleSpec` and `third_slot_angle(cell)` in `src/services/draft_angles.py` using reviewed labels from `ANGLES` (`src/models/post_angles.py`). When a curated playbook cell has fewer than three structures (all five 2-structure cells plus any future 2-structure cell), slot 3 now gets a distinct reviewed angle, a distinct plain-language label, a distinct `opening_move`, and distinct steps instead of repeating slot 1 with "Alternative CTA angle".
   - Updated `_three_structure_slots` in `src/services/research_posts.py` to return typed `StructureSlot` items and include `angle`, `opening_move`, and `steps` in `requested_structures` in Call 2's prompt payload.
   - Changed `structure_id` resolution in `run_first_posts` so the model's `structure_id` is kept only when it matches the slot's `structure_id`. Two drafts never claim the same structure unless their slots share one, and `lineage_tag` stays pinned to a real structure in the cell.
   - Updated `FIRST_POSTS_SYSTEM_PROMPT` to instruct the model to follow each slot's exact `structure_id`, `angle`, and `opening_move`, open each draft with a complete sentence, and not reuse any sentence across the three drafts.

2. **Deterministic sentence dedupe and fragment-opening checks (`src/services/draft_variety.py`, `src/models/research_posts.py`, `src/services/research_posts.py`):**
   - Added additive boolean fields `repeated_line: bool = False` and `fragment_opening: bool = False` to `VerifiedPostDraft` (older saved drafts without these fields validate with `False`).
   - **Fragment openings (`fix_fragment_opening`):** detects fragment openings under the revision 3 rule: an opening is a fragment only when it has fewer than 4 words (or is empty / hashtag-only). Dropped the closing punctuation test (`_CLOSING_PUNCT_RE` and `has_closing_punctuation`) from `is_full_sentence` and `fix_fragment_opening` so headline hooks without a full stop (such as `"Why most Series A teams misread their pipeline reports"` in `tests/test_research_to_result_e2e.py`) stay intact. When a fragment opening is followed by an opening of 4+ words (either a later line/sentence in the raw hook, or the first prose sentence of the caption while leaving at least one prose sentence in the caption and staying within the 240-character hook limit), the fragment is dropped and the next line becomes the opening. Otherwise the draft is kept intact and `fragment_opening=True` is recorded. Em dash cleanup in raw hooks (`_clean_hook_lines`) is kept.
   - **Revision 2 and 3 cleanup (`src/services/draft_variety.py`, 333 lines):** revision 2 deleted `has_verb`, all hand-written English word lists (`_STRICT_VERBS`, `_VERB_LEANING_*`, `_NOUN_LEANING_*`, `_CONTEXT_VERBS_*`, subject/determiner/preposition/clause/`_NON_VERB_ED` lists), and every helper only they used (`_TOKEN_RE`, `_is_verb_contraction`, `_is_plural_subject`). Revision 3 deleted `_CLOSING_PUNCT_RE` and `has_closing_punctuation`. Kept sentence splitting (including `_ABBREVIATIONS` solely for `split_line_sentences`), normalization, dedupe with its two-sentence floor, `fix_fragment_opening`, em dash cleanup, and `find_repeated_sentence`.
   - **No sentence twice (`dedupe_draft_sentences`):** normalizes prose sentences across case, spacing, and punctuation (`normalize_sentence`), ignoring hashtag-only lines. A sentence appearing in more than one draft stays in the first draft and is removed from later drafts only when the later draft still has at least two prose sentences remaining (with non-empty hook and caption). Otherwise the draft is kept intact and `repeated_line=True` is recorded.
   - **No extra paid call:** setup still makes at most two calls under the exact same caps, leases, and cost bounds (`test_call2_worst_case_fits_its_setup_lease_and_with_call1_the_ceiling`, `test_estimated_cost_bound_fits_reservation`, and `test_two_attempt_worst_case_fits_setup_reservation_for_both_calls` all pass). No retry is ever made to fix variety. `post_suggestions.validate` is untouched.

3. **Operator quality check (`scripts/research_quality_check.py`):**
   - Reports `repeated_line=True` on `first_posts[i].repeated_line` (showing the repeated sentence matched against earlier drafts) and `fragment_opening=True` on `first_posts[i].fragment_opening` (showing the kept opening) with severity `soft` (warnings), never `hard` (failures).

4. **Tests and fixtures (`tests/fixtures/research_posts/variety_cases.json`, `tests/test_research_posts_variety.py`, `tests/test_research_run_step_b.py`):**
   - Added synthetic fixtures covering all three shapes (no real seller text): a services seller on a 2-structure cell (`linkedin.post.leads`) repeating a services sentence (both removable and hitting the 2-sentence floor), all five 2-structure cells plus the 3-structure cell, and an art shop (`instagram.feed.sales`) with fragment openings.
   - **Revision 2 and 3 fixture and test updates:** revision 2 removed cases that only the deleted verb test caught (`"Warm ochre glaze on raw stoneware."` and `"Wheel-thrown clay in warm ochre."` in `variety_cases.json`, `"Pipeline handoffs for growing SaaS teams."` and `"Extra reps without clear stages."` in the setup API test, and 18 verbless multi-word noun phrases ending with a period in `test_is_full_sentence_rejects_fragments`). Revision 3 dropped the closing punctuation test: updated Draft 2 in `variety_cases.json` to use an under-4-words caption opening (`"Warm ochre clay."`), asserted Draft 3's 9-word headline hook without a full stop (`"Why this stoneware bowl warms a quiet morning table"`) is kept intact, updated the setup API test to use under-4-words fragments (`"Pipeline handoff notes."` and `"Adding more reps."`), and added explicit checks for headline hooks without a full stop (including `"Why most Series A teams misread their pipeline reports"`), the exact 4-word boundary, and em dash cleanup.
   - Updated the single assertion in `tests/test_research_run_step_b.py` that previously expected all three LinkedIn drafts to share only two angles (`client_problem` and `belief_vs_reality`), now asserting all three distinct angles (`client_problem`, `belief_vs_reality`, `question`).

## Before and after on each synthetic fixture

### Fixture 1: Services seller repeating one sentence across all three drafts (`linkedin.post.leads`, removable case)

- **Synthetic input (`services_repeated_sentence.raw_drafts_removable`, `cedarops.test`):**
  - Draft 1 (`problem-change-lesson`): caption opens with `"I run a Fractional Revenue Ops Sprint for B2B software founders."`, followed by a unique second sentence.
  - Draft 2 (model wrongly returns `problem-change-lesson`): caption opens with `"  i run a fractional revenue ops sprint for b2b software founders! "`, followed by a unique second sentence.
  - Draft 3 (model returns `myth-reality`): caption opens with `"I run a Fractional Revenue Ops Sprint, for B2B software founders?"`, followed by a unique second sentence.
- **Before:**
  - Slot 3 in the request reused `problem-change-lesson` with the same steps and angle hint `"Alternative CTA angle"`.
  - Draft 2 kept the model's `problem-change-lesson` so Draft 1 and Draft 2 claimed the same structure; Draft 3 took `myth-reality` and repeated `client_problem` or swapped slots.
  - All three saved drafts repeated the services sentence verbatim in their captions.
- **After:**
  - Request slots specify three distinct angles (`client_problem`, `belief_vs_reality`, `question`), three distinct opening moves, and distinct steps for slot 3.
  - Saved `structure_id` follows the slots (`problem-change-lesson`, `myth-reality`, `problem-change-lesson`), saved `angle` is (`client_problem`, `belief_vs_reality`, `question`), and saved `structure_name` has three distinct seller labels (`Problem, change, lesson`, `Common belief, what actually works`, `Direct question, practical take`).
  - Draft 1 keeps `"I run a Fractional Revenue Ops Sprint for B2B software founders."`. Drafts 2 and 3 have the repeated sentence removed cleanly (leaving two prose sentences in each) with `repeated_line=False`.

### Fixture 2: Repeated sentence hitting the two-sentence floor (`services_repeated_sentence.raw_drafts_with_floor`)

- **Synthetic input:**
  - Draft 1 has hook + services sentence + unique sentence (3 prose sentences).
  - Draft 2 has hook + repeated services sentence + unique sentence (3 prose sentences).
  - Draft 3 has hook (`"Where does your reporting lose track of qualified buyers?"`) + repeated services sentence only (2 prose sentences total).
- **Before:**
  - All three drafts kept the repeated sentence with no cleanup and no warning.
- **After:**
  - Draft 1 keeps the services sentence (`repeated_line=False`).
  - Draft 2 removes the repeated sentence and keeps its two remaining prose sentences (`repeated_line=False`).
  - Draft 3 hits the 2-sentence floor (removing the repeated sentence would leave only 1 sentence), so Draft 3 is kept intact and saved with `repeated_line=True`.
  - `scripts/research_quality_check.py` reports `first_posts[3].repeated_line` with severity `soft` (0 hard failures).

### Fixture 3: Art shop fragment openings (`art_fragment_openings`, `instagram.feed.sales`, `linenclay.test`)

- **Synthetic input (`raw_drafts`, model also claims `scene-detail-cta` on all three drafts):**
  - Draft 1: under-four-words opening `"New kiln batch."`, caption starts with `"I threw this terracotta tea bowl by hand in my garage studio."` followed by a second prose sentence and hashtags. (Replaced revision 1's verb-only opening `"Warm ochre glaze on raw stoneware."`.)
  - Draft 2: under-four-words opening `"Fresh kiln pull."`, caption starts with an under-four-words line `"Warm ochre clay."` followed by a full sentence and hashtags. (Updated from revision 2's unpunctuated 5-word line `"Wheel-thrown clay in warm ochre"`.)
  - Draft 3: 9-word headline hook without closing punctuation `"Why this stoneware bowl warms a quiet morning table"`, caption starts with `"Each bowl sits comfortably in two hands for afternoon tea."` followed by a second prose sentence and hashtags.
- **Before:**
  - All three drafts kept `structure_id="scene-detail-cta"` (and `lineage_tag["variant_id"]="scene-detail-cta"`).
  - Drafts 1 and 2 kept their short fragment openings verbatim with no warning.
- **After:**
  - Saved `structure_id` and `lineage_tag["variant_id"]` are locked to the three slots: `scene-detail-cta`, `story-proof-cta`, `gift-idea-cta`.
  - Draft 1 drops `"New kiln batch."`, promotes `"I threw this terracotta tea bowl by hand in my garage studio."` to `hook`, keeps `"The matte finish catches soft light on a kitchen shelf.\n\n#stoneware #ceramics #teabowl"` as `caption`, and sets `fragment_opening=False`.
  - Draft 2 sees that the next line (`"Warm ochre clay."`) also has fewer than 4 words, so it keeps the draft intact and sets `fragment_opening=True`.
  - Draft 3 keeps its 9-word headline hook `"Why this stoneware bowl warms a quiet morning table"` and full caption intact with `fragment_opening=False` (a headline hook without a full stop is a normal opening).
  - `scripts/research_quality_check.py` reports `first_posts[2].fragment_opening` with severity `soft` (0 hard failures).

## Verification commands and results

### 1. Ruff lint and format checks
```bash
/Users/nav/meta-smb-gtm/.venv/bin/ruff check . && /Users/nav/meta-smb-gtm/.venv/bin/ruff format --check .
```
Result: `All checks passed!` and `734 files already formatted`.

### 2. Research-to-result E2E suite (whole file, local 127.0.0.1 server)
```bash
NO_PROXY=127.0.0.1,localhost PYTHONDONTWRITEBYTECODE=1 /Users/nav/meta-smb-gtm/.venv/bin/python -m pytest -q tests/test_research_to_result_e2e.py
```
Result: `2 passed in 26.59s` (0 failed, 0 skipped; includes `test_research_on_full_journey_all_three_businesses_375_and_1440_e2e`).

### 3. Targeted pytest suites (new tests, `test_research_posts*.py`, setup posts suites, `test_post_suggestions.py`, and tests for every changed file)
```bash
NO_PROXY=127.0.0.1,localhost PYTHONDONTWRITEBYTECODE=1 /Users/nav/meta-smb-gtm/.venv/bin/python -m pytest -q tests/test_research_posts_variety.py tests/test_research_run_step_b.py tests/test_research_run_review.py tests/test_research_quality_check.py tests/test_call2_answers.py tests/test_post_suggestions.py tests/test_draft_angles.py tests/test_setup_billed_failures.py tests/test_setup_daily_pool.py tests/test_setup_per_run_draft_ids.py tests/test_setup_post_posted.py tests/test_setup_run_ledger.py tests/test_setup_smooth.py tests/test_setup_goal.py tests/test_playbooks.py tests/test_campaign_draft_variety.py tests/test_growth_memory_p1_wiring.py
```
Result: `480 passed in 14.60s` (0 failed, 0 skipped).

### 4. Secrets check
```bash
NO_PROXY=127.0.0.1,localhost PYTHONDONTWRITEBYTECODE=1 /Users/nav/meta-smb-gtm/.venv/bin/python -m pytest -q tests/test_no_secrets_committed.py
```
Result: `3 passed in 1.17s`.

### 5. Isolated mutation checks (`scripts/draft_variety_mutations.py`)
```bash
NO_PROXY=127.0.0.1,localhost PYTHONDONTWRITEBYTECODE=1 /Users/nav/meta-smb-gtm/.venv/bin/python scripts/draft_variety_mutations.py
```
Result: `Baseline: 52 passed in 0.45s`, **`Caught 11/11 mutations`**:
1. `slot shape: reuse slot 1 shape for third draft on two-structure cells` (`src/services/research_posts.py`) -> caught.
2. `structure_id rule: accept any valid cell structure_id instead of slot match` (`src/services/research_posts.py`) -> caught.
3. `dedupe: skip cross-draft sentence deduplication` (`src/services/research_posts.py`) -> caught.
4. `normalization: compare sentences without case, spacing or punctuation folding` (`src/services/draft_variety.py`) -> caught.
5. `two-sentence floor: raise floor to three so two-sentence dedupe stops working` (`src/services/draft_variety.py`) -> caught.
6. `two-sentence floor: keep draft without recording repeated_line` (`src/services/draft_variety.py`) -> caught.
7. `two-sentence floor: count hashtags as prose sentences and drop below two sentences` (`src/services/draft_variety.py`) -> caught.
8. `fragment rule: do not drop fragment opening when next line is a full sentence` (`src/services/draft_variety.py`) -> caught.
9. `fragment rule: weaken 4-word opening floor to 3 words` (`src/services/draft_variety.py`) -> caught.
10. `fragment rule: reject exact 4-word openings at the floor boundary` (`src/services/draft_variety.py`) -> caught.
11. `quality check: emit repeated_line as hard failure instead of soft warning` (`scripts/research_quality_check.py`) -> caught.

Importing `scripts.draft_variety_mutations` does nothing (verified in `test_mutation_script_does_nothing_when_imported`).

## Left open

- **Full gate (`make check`, browser audits, Node contracts):** left for the coordinator per the brief.
- **Growth memory seeding on 2-structure cells:** `growth_memory.seed_from_setup` maps setup drafts to initial experiments via `ANGLE_BY_STRUCTURE.get(structure_id)` rather than `draft["angle"]`, so on a 2-structure cell it still seeds 2 starter experiments (preserving `tests/test_growth_memory_p1_wiring.py`). If the coordinator wants draft 3's distinct angle seeded as a third starter experiment, that is a separate growth-memory decision.
- **Playbook `structure_id` on 2-structure cells:** because `data/playbooks/*.json` and `playbooks.lineage_tag` require a real structure id from the cell, draft 3 on a 2-structure cell still carries `structs[0].id` as its `structure_id` and `lineage_tag["variant_id"]`, while carrying its own distinct `angle`, `structure_name`, `opening_move`, and `steps`. Adding a true third reviewed structure to each 2-structure cell remains a future playbook v3 PR.
- **Scope of the structural fragment check:** by design (revision 3), the deterministic check flags only openings under 4 words (or empty / hashtag-only), keeping headline hooks without a full stop intact and avoiding brittle punctuation or English word-list rules. Longer verbless labels are left to Call 2's prompt instruction.
- **What an approved live check should look for (coordinator asks Nav first; no live calls were run here):**
  1. **Consultant on `linkedin.post.leads` (2-structure cell):** verify all three drafts open with different moves (client problem, myth vs reality, direct question), carry three distinct `angle` values (`client_problem`, `belief_vs_reality`, `question`) and three distinct `structure_name` labels, do not repeat the same services sentence across drafts, and stay at 2 calls total under $0.25 with `post_suggestions` still populated.
  2. **Art shop on `instagram.feed.sales` (3-structure cell):** verify all three drafts carry three distinct `structure_id` values (`scene-detail-cta`, `story-proof-cta`, `gift-idea-cta`), open with complete sentences (no fragment labels), keep hashtags intact, and trigger zero hard flags in `scripts/research_quality_check.py`.
  3. **Token budget on live Muse Spark:** confirm the small additions to `FIRST_POSTS_SYSTEM_PROMPT` and `opening_move` in `requested_structures` do not trigger `CutRetry` or empty responses at the 8,192 output token cap.
  4. **Operator quality check on the saved workspace:** run `scripts/research_quality_check.py` on the live saved document and verify any `repeated_line` or `fragment_opening` flags show as `soft` warnings rather than `hard` failures.
