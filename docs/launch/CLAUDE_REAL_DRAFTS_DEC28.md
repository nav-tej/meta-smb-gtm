# Real campaign drafts (Dec 28)

Claude subagent, branch `claude/real-drafts-dec28` from `5418ad8`. Fixes 3, 4, 5 and 8 of
`MAKE_IT_REAL_DEC28.md` (the two-seller eval). All in `src/services/campaigns.py` and
`src/models/campaigns.py`, with tests. No model call, fetch, SQL or flag.

The setup subagent works in parallel on `claude/make-it-real-dec28` (`research_posts.py`,
`research_run.py`, `clients/meta.py`, `setup_steps.py`, `welcome.js`,
`post_suggestions.validate`). This branch codes against its two new fields as optional:
`research.presets.main_channel` without a `source_url` (a labelled guess) and a paraphrased
offer's `reading`.

## Status

**In progress.** Nothing below is done until its row says so.

| Fix | What | State |
|---|---|---|
| 3 | Drafts built per structure step: suggestion, else the seller's own words, else the ask. Research becomes `evidence` | in progress |
| 4 | Suggestions first; no line repeats across a campaign | in progress |
| 5 | The seller's real channel, with `channel_source` and `channel_guess` on Market's proposal | done, `ec99220` |
| 8a | `generated`, server `edited_share` (checked against today.js in Node), `skip_reason` + `skipped_at` | done, `c85a7d4` |
| 8b | Curation by score from the campaign's own posts, `angle_reason` | in progress |

## Plan (how each fix works)

### Fix 3 and 4: what a draft says

- For every fillable step of the chosen structure (all but the last, the call to action):
  1. setup's suggestion for that step (`post_suggestions.for_draft`), unless an earlier post
     for this audience and offer used it (by id or by its words);
  2. else one line in the seller's own words, from accepted profile entries: the offer's
     item or service title and description (only the entry that names the campaign's offer),
     or the About story's first sentence. A line is used only when it is first-person safe
     (no he, she or they) and fits the step (a title step takes a title, a detail step a
     description, a story step the About sentence). Never a quote, proof, result or price
     step;
  3. else the step's ask in brackets.
- The audience's `what_to_make` and `why_they_buy` and the offer bullets are never post text.
  They go into `evidence`: `{kind: fact | buyer_search | audience | competitor, text,
  source_url?}`.
- `hook_source` and `caption_source` are `suggestion`, `own_words`, `ask` or `none`.
  `line_sources` lists each step's source.

### Fix 5: the channel

`_default_channel` order: setup's first posts for the audience, `preferences.access.channels`,
`research.presets.main_channel` (observed or guessed), the audience's `where_they_are` mapped
to a playbook channel, the scanned `channels.*` entries, then Instagram. Market's proposal
says which (`channel_source`) and marks a guess (`guess`).

### Fix 8: signals and personal curation

- New posts keep `generated` `{hook, caption, cta}`; no PATCH changes it.
- "Posted" stores `edited_share` (0 to 1), today.js's `computeEditedShare` formula.
- A skip may carry `skip_reason` (`not_my_voice`, `not_true`, `wrong_audience`, `no_time`,
  `other`), stored with `skipped_at`.
- The next structure is chosen by score from this campaign's own posts, and the post records
  `angle_reason`.

## Next steps (for whoever picks this up)

1. **Done (WIP commit):** fixes 3, 4 and 8b in `src/services/campaigns.py`: `pick_structure`,
   `own_lines`, `step_kinds`, `draft_lines`, `draft_evidence`, and `create_post` now stores
   `line_sources`, `own_word_ids`, `evidence` and `angle_reason` (no more `opened_with`).
2. **Next:** rewrite the 19 old tests that encode "saved facts first" (they fail on the WIP
   commit, by design): in `tests/test_campaign_draft_variety.py` (8), `tests/test_campaign_posts.py`
   (7) and section 5 of `tests/test_post_suggestions.py` (4). Keep the Dec 23 and 24
   guarantees: no identical drafts with different structures, no line another angle used.
3. **Next:** new tests in `tests/test_real_drafts.py` for fixes 3, 4 and 8b.
4. **Next:** mutation script `/Users/nav/muse-worktrees/.coordinator/mutations/real_drafts_mutations.py`
   (argv[1] = worktree, restore from memory, at least 12 mutations).

## Commands

```bash
cd /Users/nav/muse-worktrees/real-drafts-dec28
export DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= YOUTUBE_API_KEY= PYTHONDONTWRITEBYTECODE=1 NO_PROXY=127.0.0.1,localhost
/Users/nav/meta-smb-gtm/.venv/bin/ruff check . && /Users/nav/meta-smb-gtm/.venv/bin/ruff format --check .
/Users/nav/meta-smb-gtm/.venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_campaigns.py tests/test_campaign_draft_variety.py tests/test_campaign_posts.py \
  tests/test_typed_links.py tests/test_typed_results.py tests/test_post_suggestions.py \
  tests/test_campaign_review_fixes.py tests/test_result_guarantees.py \
  tests/test_attributed_results.py tests/test_playbooks.py
```

Baseline on `5418ad8`: 455 passed.
