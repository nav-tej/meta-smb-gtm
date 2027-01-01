# Antigravity: three first posts that read as three different posts (Jan 1)

**Branch** `gemini/draft-variety-jan01`, from `b4ae893` (integration; Release PR #105).
**Worktree** `/Users/nav/muse-worktrees/draft-variety-jan01`. Work only here.

## Why

Setup's second call (`run_first_posts` in `src/services/research_posts.py`, called from `setup_posts_step`
in `src/api/setup_steps.py`) writes a new seller's first three posts. They're the first thing a creator
judges us by, and the 10-creator invites go out soon. Live results with `RESEARCH_RUN_LIVE` on:
- **Dec 31, a consultant (nplusalpha.com):** all three drafts repeat the same sentence about the services,
  and drafts 1 and 3 share a structure.
- **Dec 28, an art shop:** Call 2 gave openings that were fragments, not sentences.

Leads:
- `_three_structure_slots` (line 275) reuses structure 0 with the second call to action when a cell has
  only two structures. That alone makes drafts 1 and 3 share a structure.
- Around line 742, a draft keeps the model's `structure_id` whenever it's valid for the cell, so two drafts
  can claim the same structure even when the slots differ.
- Nothing checks for the same sentence across drafts, or for a fragment opening.

## What to build

1. **Distinct structures.** When a cell has fewer than three structures, the third draft must still differ
   in shape, not only in its call to action: a different angle (`src/services/draft_angles.py`) and a
   different opening move, stated in the request. Keep the model's `structure_id` only when it matches the
   slot's, so two drafts never claim the same structure unless the slots do.
2. **No sentence twice.** In the request, say each draft must not reuse any sentence from the others. After
   the call, a deterministic check normalizes sentences (case, spacing, punctuation). When a sentence
   appears in more than one draft, keep it in the first and remove it from the later ones, but only when
   that draft still has at least two sentences after the removal. Otherwise keep the draft and record
   `repeated_line` on it.
3. **Full-sentence openings.** In the request, say each draft opens with a complete sentence. After the
   call, a fragment opening (no verb, or under four words, or no closing punctuation before the next line)
   is dropped when the next line is a full sentence; otherwise record `fragment_opening` on the draft.
4. **No new paid call.** Setup still makes exactly two calls under the same caps and costs. Don't retry to
   fix variety.
5. **The operator's quality check** (`scripts/research_quality_check.py`) reports `repeated_line` and
   `fragment_opening` as warnings, never failures.

Every rule in AGENTS.md about drafts still holds: saved facts first, `post_suggestions.validate` untouched,
no invented numbers or claims, seller blocks escaped.

## Tests

- Synthetic fixtures reproducing all three shapes: a repeated services sentence across three drafts, a
  two-structure cell, and fragment openings. Don't copy real seller text.
- Unit tests for the check (normalization, the two-sentence floor, fragments), and the posts step with the
  model faked, asserting what's saved.
- Run ruff, your new tests, `tests/test_research_posts*.py`, `tests/test_setup_*` suites that cover the
  posts step, `tests/test_post_suggestions.py` and the tests for every file you change. Don't run the full
  gate; the coordinator runs it.
- **Mutation checks:** at least 5 (the slot shape, the structure_id rule, the dedupe, the two-sentence
  floor, the fragment rule), in a script under `scripts/` that copies the repo to a temporary folder and
  mutates the copy (see `scripts/watchlist_forget_mutations.py`). It must do nothing when imported.

## Do not edit

The static pages (another Antigravity run has `profile.js` and `welcome.js`), the watchlist code, the
growth memory refresh, SQL, the legal pages, `AGENTS.md`, `docs/launch/NAV_GO_LIVE.md`, `docs/launch/CODEX_*`.

## Rules

- Read `AGENTS.md` first: "Shipping rules", the Dec 27 and Dec 28 entries on post suggestions and drafts,
  then sections 6, 7, 10 and 11.
- Never read anything inside `.git` with file tools, and stay inside this worktree. Use git commands.
- The repo is public. Never read `.env`. Synthetic data only.
- No hosted SQL, flags, env vars, paid or live calls, emails, deploys or `*.vercel.app`. The coordinator
  asks Nav before a live check.
- No em dashes anywhere you write; plain words; never invent numbers.
- Tools: Python `/Users/nav/meta-smb-gtm/.venv/bin/python`, ruff `/Users/nav/meta-smb-gtm/.venv/bin/ruff`;
  export `NO_PROXY=127.0.0.1,localhost` and `PYTHONDONTWRITEBYTECODE=1`.
- Commit everything on your branch with a body that says why. Don't push.

## Report

`docs/launch/ANTIGRAVITY_DRAFT_VARIETY_JAN01.md`: before and after on each fixture, the exact test commands
and results, the mutation results, and anything left open (including what a live check should look for).
