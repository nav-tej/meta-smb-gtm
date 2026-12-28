# Make it real: the setup side (Claude subagent, Dec 28)

Branch `claude/make-it-real-dec28` from `5418ad8`. Plan: `MAKE_IT_REAL_DEC28.md` (fixes 1, 2, 5,
6 and 11). The campaign-draft fixes (3, 4) run in parallel on `claude/real-drafts-dec28`; this
branch stays out of `src/services/campaigns.py` and `post_suggestions.for_draft`.

This file is kept current while the work runs, so anyone can finish the branch from the repo.

## Status

| Fix | What | State |
|---|---|---|
| 1 | Call 2 answers: smaller request, 8,192 cap, one cut retry with fewer steps | in progress |
| 6 | The seller's own offer name, `reading`, one offer in Call 2 | next |
| 11 | Voice from the seller's own scanned text, voice guide in Call 2, validator drops | next |
| 5 | A channel preset without a source kept as `guessed: true` | next |
| live | `verify_call2.py --live`, one Call 2 per seller (Nav approved, $0.20 cap) | after 1, 6, 11, 5 |
| 2 | Setup finishes without first posts, "Try again", Home never shows the sample | next |
| mut | `.coordinator/mutations/make_it_real_setup_mutations.py` | last |

## Next steps (in order)

1. Fix 1 in `src/clients/meta.py` (`CutRetry`, `MetaOutputCutError`) and
   `src/services/research_posts.py` (compact lines, no seller-only steps, cap 8,192, the
   openings-only retry), with tests in `tests/test_call2_answers.py`.
2. Fix 6 in `src/services/research_run.py` (`reconcile_offer`), fix 11 in
   `src/services/voice_profile.py` and `post_suggestions.validate`, fix 5 in `filter_presets`.
3. The live check, then fix 2 (`welcome.js`, `workspace-modes.js`, `setup_steps.py`) with a
   browser test at 375 and 1440 px on 127.0.0.1.
4. Mutations, then this report's final numbers.

## Commands

To be filled in as each fix lands.
