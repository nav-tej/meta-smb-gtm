# Real campaign drafts (Dec 28)

Claude began and Codex finished branch `claude/real-drafts-dec28` from `5418ad8`. Fixes 3, 4, 5 and 8 of
`MAKE_IT_REAL_DEC28.md` (the two-seller eval). See `src/services/campaigns.py`, `src/services/draft_angles.py` and
`src/models/campaigns.py`, with tests. No model call, fetch, SQL or flag.

The setup subagent works in parallel on `claude/make-it-real-dec28` (`research_posts.py`,
`research_run.py`, `clients/meta.py`, `setup_steps.py`, `welcome.js`,
`post_suggestions.validate`). This branch codes against its two new fields as optional:
`research.presets.main_channel` without a `source_url` (a labelled guess) and a paraphrased
offer's `reading`.

## Status

**Ready for joint review, Dec 29.** This is server work. Pair it with #88 for setup and #89 for Create.

| Fix | What | State |
|---|---|---|
| 3 | Drafts built per structure step: suggestion, else the seller's own words, else the ask. Research becomes `evidence` | implemented |
| 4 | Suggestions first; no line repeats across a campaign | implemented |
| 5 | The seller's real channel, with `channel_source` and `channel_guess` on Market's proposal | done, `ec99220` |
| 8a | `generated`, server `edited_share` (checked against today.js in Node), `skip_reason` + `skipped_at` | done, `c85a7d4` |
| 8b | Curation by score from the campaign's own posts, `angle_reason` | implemented |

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
says which (`channel_source`) and marks a guess (`channel_guess`).

### Fix 8: signals and personal curation

- New posts keep `generated` `{hook, caption, cta}`; no PATCH changes it.
- "Posted" stores `edited_share` (0 to 1), today.js's `computeEditedShare` formula.
- A skip may carry `skip_reason` (`not_my_voice`, `not_true`, `wrong_audience`, `no_time`,
  `other`), stored with `skipped_at`.
- The next structure is chosen by score from this campaign's own posts, and the post records
  `angle_reason`.

## Dec 29 handoff

Codex continued from Claude's `0ecbeb3` with integration `071b6f8`. No frontend files
or setup validators changed here. This branch supplies the fields read by #89 and the
aggregate report. Campaign PATCH cannot set the initial words or derived signals.

- `choose_structure` tries every structure before ranking repeats. It avoids an immediate
  repeat if there is another choice. A positive result on the second structure can move
  it ahead of the first. A result on the structure already due to return may only change
  the explanation. Two structures necessarily alternate. A single result is an early sign.
- Count an unambiguous post's latest typed, measured result only within the same campaign,
  goal, audience, offer, channel and cell. Validate the publication, log and correction times.
  For broad goals use the original saved primary metric. No title-based credit. Filling
  prompts is expected, so it does not count as a heavy rewrite against the angle.
- Never recycle a prior line embedded in an edit, a legacy truncated opening, or an offer
  detail under the offer's alternate setup name. A suggestion cannot simply repeat an
  audience note or bullet. Save `creator_kind`, `angle` and `inspired_by_competitor` for the
  actual selected lines. The final field survives replacement of the suggestion list.
- Offline coverage includes the original draft suites, synthetic seller regressions,
  cross-channel reuse, correction and skip tests, Node rewrite parity, browser workflows
  and 16 mutations in an isolated copy. Tests for words and scoring are split into
  `test_real_draft_words.py` and `test_draft_angles.py`.
- The private replay of the two original setup failures (without #88) chose the expected
  channels and saved edits, results and skips. It had no successful setup suggestions
  or matching accepted details. The 12 drafts fell back to prompts. Home showed sample
  content in that standalone run. This is not a passing combined seller evaluation.
  Recheck Home after #88 and replay the latest successful setup responses in the combined
  build before release. Keep private recordings and site text out of this repository.

## Commands

```bash
cd /Users/nav/muse-worktrees/real-drafts-final-dec28
export DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= YOUTUBE_API_KEY= PYTHONDONTWRITEBYTECODE=1 NO_PROXY=127.0.0.1,localhost
/Users/nav/meta-smb-gtm/.venv/bin/ruff check . && /Users/nav/meta-smb-gtm/.venv/bin/ruff format --check .
/Users/nav/meta-smb-gtm/.venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_campaigns.py tests/test_campaign_draft_variety.py tests/test_campaign_posts.py \
  tests/test_typed_links.py tests/test_typed_results.py tests/test_post_suggestions.py \
  tests/test_campaign_review_fixes.py tests/test_result_guarantees.py \
  tests/test_attributed_results.py tests/test_playbooks.py \
  tests/test_real_drafts.py tests/test_real_draft_words.py tests/test_draft_angles.py \
  tests/test_research_quality_check.py tests/test_server_followups.py tests/test_create_structure_prompts.py
/Users/nav/meta-smb-gtm/.venv/bin/python scripts/real_drafts_mutations.py "$PWD"
```

Baseline on `5418ad8`: 455 passed.
