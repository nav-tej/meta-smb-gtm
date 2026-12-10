# Brief (Codex): "Run again" keeps posted history (Dec 10)

Coordinator: Claude. Nav chose this for Codex while Nav is away (Dec 10 to 21). It must land
before `RESEARCH_RUN_LIVE` goes on (`CAMPAIGN_CONTRACT_DEC09.md`, "Upstream changes").

- **Branch:** `codex/per-run-draft-ids-dec10`, already checked out in your worktree.
- **One PR** into `claude/ux-gap-ad-loop-nov17`. Codex's sandbox has no network, so commit
  everything and Claude pushes the branch and opens the PR.

## The problem

Setup's posts step writes `research.first_posts` with ids like
`setup-post-<audience slug>-v1` (`src/services/research_posts.py`, around line 486) and replaces
the list on every run (`src/api/setup_steps.py`, around line 444). After "Run again":
- the new posts reuse the old ids, so an old result's `post_id` names a new post;
- posted drafts disappear, so campaigns lose their posted history and Day-3 or Results links to
  old posts stop resolving.

Since Dec 10, `src/services/campaigns.py` refuses any result logged before
`research.posts_completed_at` for any post. That's correct for reused ids, but after this change
it would wrongly drop old posts' results.

## Do

1. **Ids unique per run.** Every draft of one posts run shares a run tag of 6 lowercase hex
   characters:
   - format `setup-post-<slug>-<tag>-v<n>`;
   - the tag is made once per run (`secrets.token_hex(3)`), injectable so tests can fix it;
   - ids still match `campaigns.SAFE_ID` and progress.html's `/^[A-Za-z0-9_.:-]{1,120}$/`.
2. **Stamp each new draft** with `written_at`, the run's `posts_completed_at`.
3. **Keep history on a rerun.** Before replacing `first_posts`, move each previous draft that
   is still referenced into `research.past_posts`. A draft is referenced when it is:
   - posted (`posted` or `posted_at`);
   - named by a campaign's `draft_ids`;
   - named by an outcome's `post_id`.

   In `past_posts`:
   - newest run first, at most 36, deduplicated by id;
   - each keeps its fields, plus `written_at` set to the old run's `posts_completed_at` if it
     has none.

   Unreferenced old drafts are dropped, as today.
4. **Campaigns read both lists** (`src/services/campaigns.py`):
   - `first_posts(document)` returns `first_posts`, then `past_posts`, deduplicated by id (the
     first one wins), ids filtered by `SAFE_ID` as now.
   - In `logged_posts`, a result counts for a post only when it was logged at or after that
     post's own `written_at`. Fall back to the `written_at` argument (the workspace's
     `posts_completed_at`) for older drafts without one.
   - Keep everything else in that file as is.
5. **Home and Create don't change:** they keep reading `first_posts` only, so "Post N of 3"
   counts the current run.
6. **The scorecard** (`scripts/creator_test_report.py`) counts publication and results from
   `first_posts` and `past_posts`, so a rerun never hides a creator's week-1 post.
7. **Docs:** update `CAMPAIGN_CONTRACT_DEC09.md`, "Upstream changes", to describe this
   behavior, and remove the follow-up note there.

## Tests and mutations

Add tests that start from the campaign fixtures (`tests/fixtures/campaigns/`). Each mutation
below must fail at least one test:
- M1, the run tag is constant, so ids repeat across runs;
- M2, posted drafts are dropped on a rerun;
- M3, campaigns ignore `past_posts`;
- M4, the per-post `written_at` is ignored (global only), so an old post's earlier result stops
  counting after a rerun;
- M5, the scorecard ignores `past_posts`.

Mutation discipline: commit first, break one thing, show a test fails, then restore with
`git checkout -- <file>`.

## Rules

- **Writes:** only inside your worktree, plus its git data.
- **Python:** `/Users/nav/meta-smb-gtm/.venv/bin/python` with
  `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= YOUTUBE_API_KEY=`.
- **Lint:** `ruff check .` and `ruff format --check .` must pass.
- **Tests:** don't run the full `make check` (Claude runs the gate). Run ruff and every related
  test file:
  - `test_campaigns`, `test_campaign_review_fixes`, `test_market_and_destinations`;
  - `test_setup_*`, `test_research_posts*`, `test_creator_test_report`;
  - `test_outcomes_server`.
- **Never:** hosted SQL; env, flag or settings changes; paid model calls; real emails; network
  in tests; reading `.env` files.
- **Public repo:** no secrets or personal data.
- **Copy:** seller copy says "we". No em dashes.

## Report

Write `docs/launch/CODEX_PER_RUN_DRAFT_IDS_DEC10.md`. Cover:
- what changed;
- the exact tests and mutations, with results;
- anything unfinished.

Your final answer must repeat it briefly.
