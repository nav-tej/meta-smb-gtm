# Antigravity: draft variety, revision 2 (coordinator's review, Jan 1)

Context: `docs/launch/antigravity-draft-variety-jan01.md` (the brief) and your report
`docs/launch/ANTIGRAVITY_DRAFT_VARIETY_JAN01.md`. Your commit `c3e3ffa` is accepted except one part.

## Change

The brief asked for a "no verb" test in the fragment rule. That was the coordinator's mistake: it led to
about 1,100 lines of hand-written English word lists in `src/services/draft_variety.py`
(`_STRICT_VERBS`, `_VERB_LEANING_*`, `_NOUN_LEANING_*`, `_CONTEXT_VERBS_*`, the subject, determiner,
preposition, clause and `_NON_VERB_ED` lists, and `has_verb`). They are English only, hard to maintain
and will misfire. Replace them with this rule:

- an opening is a fragment when it has fewer than 4 words, or when it has no closing punctuation
  (`.`, `!`, `?`, optionally followed by a closing quote or bracket) before the next line.

Delete `has_verb`, every word list and every helper only they use. Keep sentence splitting,
normalization, the dedupe with its two-sentence floor, `fix_fragment_opening`, the slot shapes in
`research_posts.py`, the third-slot angles in `draft_angles.py` and the quality check warnings.
Keep abbreviation handling only if sentence splitting needs it. Aim for `draft_variety.py` under about
350 lines.

## Then

- Update the fixtures, tests and `scripts/draft_variety_mutations.py` to the new rule (at least 5
  mutations, including one on the 4-word floor and one on the punctuation test). A fixture that only a
  verb test caught can go, with a line in the report saying so.
- Run ruff, your tests, and the suites listed in your report. Don't run the full gate.
- Update your report. Commit on `gemini/draft-variety-jan01` with a body that says why. Don't push.

Same rules as the brief: never read `.git` with file tools, stay in this worktree, never read `.env`, no
paid or live calls, no em dashes, restore mutations from a temporary copy only.
