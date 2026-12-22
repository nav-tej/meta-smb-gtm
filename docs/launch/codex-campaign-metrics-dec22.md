# Brief (Codex): the creator test counts campaign posts (Dec 22)

Coordinator: Claude. Nav asked on Dec 22 to keep Codex working.

**Why:**
- Your saved campaign posts (`document.campaign_posts`) are how a creator makes the week-2 post.
- The reports that score the 10-creator test read only setup's `first_posts` and `past_posts`.
- So a creator who posts week 2's campaign post would count as not returning. That is the measure the test exists to get right.

**Setup:**
- **Branch:** `codex/campaign-metrics-dec22`, already checked out in your worktree. It includes the campaign posts server and Claude's review fixes.
- **One PR.** If `git commit` fails in your sandbox, leave the work uncommitted; Claude commits it.

## Do

1. **`scripts/cohort_report.py`:**
   - `useful_week2_return` counts a campaign post whose `posted_at` falls in week 2. Week 2 is the same window, days 7 to 14 after first posts were delivered.
   - A result linked to a campaign post counts as a post-linked result.
   - Skipped posts never count.
2. **`scripts/creator_test_report.py`:** week-1 publishing and week-2 engagement read campaign posts' `posted_at` with the same windows and unknowns as today.
   - **Keep the scorecard's original definitions.** Add a campaign-posts count beside them; don't widen an existing measure silently.
3. **`scripts/research_quality_check.py`:** add rows for each campaign post, checking where its parts came from:
   - `offer_ref` is the campaign's offer;
   - `channel` is the campaign's channel;
   - the destination:
     - from a saved source (the campaign's places, the audience's page, the shop address, an earlier post): fine;
     - `destination_source: seller`: the seller's own link, reported as info, never as a failure;
   - `photo_url` is one of the seller's own photos (`campaigns.own_photos`);
   - `cell_match: none` is an info row ("no playbook for this channel and goal yet").

   The seller edits the words, so don't score words for invented numbers here.
4. **Playbook coverage:** in your report, a table of the 6 cells in `data/playbooks/`, covering:
   - each channel and goal a campaign can have (`src/models/campaigns.py`, `src/services/campaigns.py`);
   - which channel and goal pairs get `none` today;
   - for the three reference sellers (art, services, author), which of their likely pairs are uncovered.

   Recommend which cells to write first. Don't write cells: they need reviewed sources.
5. **Check, and fix only if wrong:** the week-2 pack and Monday email renders (`src/services/weekly_plan_email.py`, off) name a campaign post's next action correctly. Add a test either way.

## Tests and mutations

Use the synthetic fixtures (`tests/fixtures/campaigns/`, plus the cohort and report fixtures), with campaign posts added by `campaigns.create_post` and `update_post`.

Run each mutation below, confirm a test fails, then restore:
- the cohort report ignores campaign posts;
- the scorecard counts a skipped post;
- the quality check accepts a pasted photo address;
- the quality check fails a seller-set destination;
- a campaign post posted on day 15 counts as week 2.

## Rules

- **Your files:**
  - `scripts/cohort_report.py`, `scripts/creator_test_report.py` and `scripts/research_quality_check.py`;
  - their tests;
  - a test for the email render;
  - `docs/launch/CODEX_CAMPAIGN_METRICS_DEC22.md`;
  - one line in `CREATOR_TEST_KIT_DEC09.md`'s run sheet.
- **Not your files:**
  - `src/services/campaigns.py`, `src/api/` and `src/api/static/` (Claude and Antigravity are in them);
  - the email service, unless step 5 finds a bug. In that case, the smallest fix.
- **No network, no paid calls,** and never read `.env` files.
- **The repo is public:** fixture names only, and keep report output outside every checkout (the existing `--out` rule).
- **Copy rules:**
  - plain words;
  - "we", not "Muse";
  - no em dashes;
  - no invented numbers.
- **`make check` must pass,** apart from the browser tests your sandbox can't run; say which.

## Report

Write `docs/launch/CODEX_CAMPAIGN_METRICS_DEC22.md` with:
- what changed, with file:line references;
- test counts;
- each mutation and the test that caught it;
- the coverage table.

Your final answer gives the short version.
