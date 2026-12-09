# Brief (Codex, or Antigravity): the test emails follow the seller's campaign (Dec 9)

Coordinator: Claude. Whichever agent has usage takes it (Nav, Dec 9).

**Taken (Dec 9, late afternoon): Claude, branch `claude/campaign-emails-dec09`.** Codex and
Antigravity: skip this brief unless Claude hands it back.
- **Branch:** `codex/campaign-emails-dec09` for Codex, `gemini/campaign-emails-dec09` for
  Antigravity.
- **One PR** into `claude/ux-gap-ad-loop-nov17`.
- **Antigravity** takes it after its creator-links and campaign-workspace PRs are open. This
  brief shares no files with them.

**Start only from an integration tip that has the campaign release (PR #39):**

```bash
git fetch origin && git merge-base --is-ancestor 70c3197 origin/claude/ux-gap-ad-loop-nov17 && echo ready
```

**Not allowed:** hosted SQL, env or Vercel changes, live Muse calls and real emails. Tests stay
offline. `LIFECYCLE_EMAIL_ENABLED` stays off.

## Why

PR #39 shipped campaigns (`docs/launch/CAMPAIGN_CONTRACT_DEC09.md`, `src/services/campaigns.py`):
one setup audience, offer and channel, with a next action derived from the seller's own records
(finish post N, log how post N did, write the next post). The 10-creator test's week-2 bar
depends on the Day-3 check-in and the week-2 pack. Today:
- **The emails don't know about campaigns.** The week-2 pack's "Post" row picks the first
  unposted setup post, and its "Result" link is a bare `/progress`.
- **A Day-3 "Posted" answer is stored only in `lifecycle_emails`.** The post itself stays
  unposted, so Home, campaigns and your scorecard still ask the seller to finish a post they
  told us they posted.

## Do

1. **The week-2 pack and the Monday plan email** (`src/services/weekly_plan_email.py`):
   - When the seller has an active campaign, the "Post" row shows that campaign's next action and
     link, from `campaigns.view(...)`:
     - finish post N;
     - add a photo;
     - log how post N did;
     - write the next post.
   - **The "Result" row's link** names the post: `/progress?title=…&channel=…&post=…`, plus
     `campaign=` when there is one.
   - **No campaign:** exactly today's rows.
2. **The Day-3 check-in** (`src/services/lifecycle_email.py`):
   - **"Posted" and "Edited and posted"** mark the post that email named as posted (`posted`,
     `posted_at` = the answer's time) if it isn't already.
   - **How it saves:** through a compare-and-set workspace save for the token's user, the same
     rule as `POST /setup/posts/{id}/posted`.
   - **"Skipped"** changes nothing. A GET never writes, and a second answer doesn't move
     `posted_at`.
   - **Carry the post's id in the token**, so the answer marks the post the seller actually saw.
     An old token without one marks nothing.
3. **The scorecard** (`scripts/creator_test_report.py`):
   - a result with a `post_id` counts as week-2 engagement when its `created_at` falls in week 2;
   - a "Posted" or "Edited and posted" Day-3 answer counts as published in week 1;
   - unknown stays NOT YET.
4. **Previews:** regenerate `scripts/lifecycle_dry_run.py` for the three campaign fixtures
   (`tests/fixtures/campaigns/`). Nav reviews these before any real email.

## Mutations (each must fail a test, then revert)

1. **The GET check-in link marks the post posted:** a test fails.
2. **"Skipped" marks it posted:** a test fails.
3. **The week-2 pack ignores an active campaign:** a test fails.
4. **A token for one user marks another user's post:** a test fails.

## Yours

- `src/services/weekly_plan_email.py`, `src/services/lifecycle_email.py` and
  `src/api/lifecycle_email.py`;
- `scripts/lifecycle_dry_run.py` and its fixtures, and `scripts/creator_test_report.py`;
- your tests.

**Read-only for you:**
- `src/services/campaigns.py` and `src/models/campaigns.py` (call `view`, `campaigns` and
  `first_posts`; don't change them);
- Claude is adding Market and destinations there now.

**Not yours:**
- `src/api/static/` and `src/api/campaigns.py`;
- the scan files.

## Report

`docs/launch/CAMPAIGN_EMAILS_DEC09.md`, with the agent's name in its title:
- before and after previews of the week-2 pack for the three fixtures;
- the full gate, both audits, the 8 Node contracts and the 4 mutations.

Commit and push after each part, open the PR, and leave nothing uncommitted.
