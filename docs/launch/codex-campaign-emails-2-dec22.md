# Brief (Codex): the emails follow the campaign, part 2 (Dec 22)

Coordinator: Claude. Nav asked on Dec 22 to keep Antigravity and Codex working.

This closes the "Choices and open questions" in
[CAMPAIGN_EMAILS_DEC09.md](CAMPAIGN_EMAILS_DEC09.md) (PR #46, released Dec 10). The emails stay
off behind `LIFECYCLE_EMAIL_ENABLED`. This work makes them right before Nav turns them on for the
10-creator test.

- **Branch:** `codex/campaign-emails-2-dec22`, already checked out in your worktree at the
  integration commit that adds this brief.
- **One PR** into `claude/ux-gap-ad-loop-nov17`.
- **Committing:** your sandbox has no network and may refuse Git's index lock. If `git commit`
  fails, leave the work uncommitted and say so. Claude commits, pushes and opens the PR.

## Do

1. **Add `campaigns.log_link(campaign, document) -> str | None`** in `src/services/campaigns.py`.
   - It returns the Results link for the campaign's first posted draft that has no result yet.
     That is the same href `view()` gives for `log_result`.
   - It reads drafts from both `first_posts` and `past_posts`.
   - It replaces `_posted_only` and `_campaign_log_link` in `src/services/weekly_plan_email.py`.
   - **The bug it fixes:** `_posted_only` filters only `first_posts`. After "Run again", an
     unposted campaign draft kept in `past_posts` makes `view()` answer "finish" again, so the
     Result row loses the posted draft's link.
2. **Make Day-3 name the campaign's post.** Today `render_day3` in
   `src/services/lifecycle_email.py` names `first_posts[0]`.
   - **With an active campaign:** name that campaign's first draft (`campaign_drafts`), taking
     campaigns in the order `weekly_plan_email.active_campaigns` uses. "Posted" then marks the
     post the seller has been working on.
   - **Without one:** keep `first_posts[0]`.
   - `posted_document` finds the named post in `first_posts` or `past_posts`, by id and title
     hash. It still never moves `posted` or `posted_at` once set and never touches another post.
3. **Name the post in the Result row when there's no campaign.** Mirror Home's `setupPostedNewer`
   rule in `welcome.js` ("This week's plan").
   - When the latest posted setup post was posted after the newest logged result, link
     `/progress` with its `title`, `channel` and `post`. Pass the title through
     `campaigns._link_title`.
   - Otherwise keep the plain `/progress` link.
4. **Fix the plurals: "1 order", "1 click".** The Result row says "1 orders" today, in production
   code.
5. **Previews:** `scripts/lifecycle_dry_run.py` renders Day-3 and the week-2 pack for the three
   campaign fixtures in `tests/fixtures/campaigns/`, plus one document without a campaign.
6. In `CAMPAIGN_EMAILS_DEC09.md`, mark each open question this closes and link your report.

**Unchanged:**
- signed tokens (HMAC, 14 days);
- a GET never records an answer;
- no new email kinds, no sending and no SQL.

## Tests

**Extend, offline only:**
- `tests/test_lifecycle_email.py`;
- `tests/test_weekly_plan_email.py`;
- `tests/test_lifecycle_dry_run.py`;
- `tests/test_campaigns.py`, for `log_link`.

**Also run:**
- `tests/test_lifecycle_routes.py`;
- `tests/test_setup_per_run_draft_ids.py`;
- `tests/test_campaign_review_fixes.py`;
- `tests/test_creator_test_report.py`.

## Mutations

List each one and the test it should fail. Claude runs them after committing your work.
- **M1:** Day-3 names `first_posts[0]` even with an active campaign.
- **M2:** `posted_document` reads only `first_posts`.
- **M3:** `log_link` reads only `first_posts`.
- **M4:** the Result row says "1 orders".
- **M5:** the link without a campaign names a post that was posted before the newest result.
- **M6:** `posted_document` moves `posted_at` on a post that is already posted.

## Rules

- **Writes:** only inside your worktree.
- **Python:** `/Users/nav/meta-smb-gtm/.venv/bin/python`, with `DEMO_MODE=true
  META_MODEL_API_KEY= DEMO_KEY= YOUTUBE_API_KEY= PYTHONDONTWRITEBYTECODE=1`.
- **Lint:** `/Users/nav/meta-smb-gtm/.venv/bin/ruff check .` and `ruff format --check .` must
  pass.
- **Never:**
  - read `.env` files;
  - query PostHog or Supabase;
  - send email;
  - add secrets or personal data (the repo is public).
- **Antigravity's files right now:** `src/api/setup_steps.py`, `welcome.*`, `today.js`,
  `campaign-workspace.*` and `profile.*`. Don't edit them.

## Report

Write `docs/launch/CODEX_CAMPAIGN_EMAILS_2_DEC22.md` with:
- what changed;
- before and after Day-3 and Result rows for the three fixtures;
- the tests you ran;
- the mutation list;
- anything unfinished.

Your final answer repeats it briefly.
