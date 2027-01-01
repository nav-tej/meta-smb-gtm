# Antigravity: draft variety, revision 3 (coordinator's gate, Jan 1)

Context: the brief, revision 2 and your report in `docs/launch/`.

## What the gate found

`tests/test_research_to_result_e2e.py::test_research_on_full_journey_all_three_businesses_375_and_1440_e2e`
fails on your branch, alone and in the full gate. Its faked Call 2 opens a services draft with the
headline hook "Why most Series A teams misread their pipeline reports". Revision 2's punctuation test
calls that a fragment and replaces it with the next caption sentence. A headline hook without a full stop
is a normal, good opening. The coordinator's revision 2 rule was too strict.

## Change

- An opening is a fragment only when it has fewer than 4 words. Drop the closing punctuation test from
  `is_full_sentence` and from `fix_fragment_opening`.
- Keep everything else: slot shapes, the structure_id rule, the dedupe with its two-sentence floor, the
  em dash cleanup, and the quality check warnings.
- Update the fixtures, tests and `scripts/draft_variety_mutations.py` (keep at least 5 mutations; replace
  the punctuation ones with one on the 4-word floor boundary).
- Run `tests/test_research_to_result_e2e.py` (the whole file) plus the suites in your report. Don't run
  the full gate. Update your report. Commit on `gemini/draft-variety-jan01`. Don't push.

Same rules as before: never read `.git` with file tools, stay in this worktree, never read `.env`, no paid
or live calls, no em dashes, restore mutations from a temporary copy only.
