# Antigravity: research on, from a new account to a logged result (Dec 22, round 7)

Coordinator: Claude. Nav asked on Dec 22 to keep Antigravity and Codex working.

**Why this round:** the 10-creator test starts when Nav turns `RESEARCH_RUN_LIVE` on. From then
on, what setup research saves feeds Market, campaigns, Create and Results. That path has not
been tested in one run:
- round 6's journey test (`tests/test_campaign_workspace_e2e.py`) starts from hand-built
  workspaces in `tests/fixtures/campaigns/`;
- the setup research tests stop at `/welcome`.

This round runs one account through the whole path first, with every Muse call faked.

## Start

- **Branch:** `gemini/research-to-result-dec22`, already checked out in
  `~/muse-worktrees/research-to-result-dec22` at the integration commit that adds this brief.
- **One PR** into `claude/ux-gap-ad-loop-nov17`. Claude opens it because your `gh` can't reach
  GitHub.
- Commit as you go.

## Build `tests/test_research_to_result_e2e.py`

**Setup:**
- one local server on 127.0.0.1 per module;
- fake accounts, as in `tests/test_campaign_workspace_e2e.py`;
- fake Muse calls and the setup ledger, as in `tests/test_research_run_step_c_e2e.py`
  (`_FakeCall1Client`, `_FakeCall2Client`, `tests/setup_ledger_fixture.install_setup_ledger`);
- `RESEARCH_RUN_LIVE=true`;
- site pages served locally from `tests/fixtures/profile_sites/`, so no real site is fetched.

**Three businesses, each at 375 and 1440 px:**
- **services:** `fractional_services`, with `tests/fixtures/research_run/nplusalpha_call1.json`;
- **art:** `art_shop`;
- **author:** `author`, on a newsletter.

For art and author, write synthetic call-1 and call-2 replies under
`tests/fixtures/research_run/`, with clearly made-up names and no real people.

**The journey, through the UI only.** No injected DOM state and no hand-written workspace.
1. A new verified account finishes `/welcome` steps 1 to 4.
2. Market, opened from the stage bar, shows:
   - the offer;
   - the buyer searches;
   - one opportunity for each audience setup saved.
3. "Use this idea" saves one campaign. The card's next action names its first draft.
4. The draft opens in Create with setup's words, channel and photo.
   - Copying it shows "Copied (not posted yet)".
   - "I posted this" shows "You marked posted".
5. "Log how it did" from the campaign saves a result with the post and the campaign.
   - Results names the campaign.
   - The card moves on to the next post.
6. A reload, and a second browser for the same account, show the same campaign, states and next
   action.
7. "Run again (uses 1 run)" gets a second set of fake replies. Then:
   - the posted draft and the campaign's other drafts move to `past_posts`;
   - the campaign still lists them, and Create still opens them;
   - "I posted this" works on an older draft;
   - there is still exactly one campaign;
   - exactly one run was used.
8. **Research off, with a new account:** Market and campaigns show an empty state.
   - Its button leads somewhere that works with research off, such as Create.
   - Nothing on the page promises research that can't run.

**Record, for each business and width:** the actions, the elapsed ms (fixture timing, not live
timing), the API calls and the runs used.

## Fix what the journey finds

**Known lead:** `mark_setup_post_posted` in `src/api/setup_steps.py` reads only `first_posts`.
- After "Run again", Create opens a campaign draft kept in `past_posts`, but "I posted this"
  answers 404 ("We could not find that draft post.").
- A second tap on an already-posted post also moves its `posted_at`.

Fix both, each with a unit test:
- find the post in either list;
- never move `posted` or `posted_at` once they are set.

**Your files:**
- the new test and its fixtures;
- `welcome.*`, `campaign-workspace.*`, `profile.*`, `today.js`, `progress.html`;
- the navigation parts of `muse-shell.*`;
- `src/api/setup_steps.py` and `src/api/campaigns.py`, only for a fix a failing test proves,
  each with its own unit test.

**Not yours (Codex is working in them):**
- `src/services/campaigns.py`;
- `src/services/weekly_plan_email.py` and `src/services/lifecycle_email.py`;
- `scripts/lifecycle_dry_run.py`;
- their tests.

If a fix belongs in one of those, stop at a failing test. Mark it
`pytest.mark.xfail(strict=True, reason="server: <one line>")` and list it in your report.

**Script versions:** bump `?v=` for every script you change, on every page that loads it, and
update the test pins.

## Acceptance

- **Coverage:** all 3 businesses pass at both widths, with no page overflow at 375 px and no
  console errors.
- **Cost:**
  - no real network and no live Muse calls;
  - opening Market, campaigns and Create uses no run;
  - "Run again" uses exactly one.
- **Speed:** the new module runs in under 2 minutes on this Mac.
- **Existing tests still pass.** Run these:
  - `tests/test_campaign_workspace_e2e.py` and `tests/test_market_workspace_e2e.py`;
  - `tests/test_research_run_step_c_e2e.py` and `tests/test_research_reload_dec06_e2e.py`;
  - `tests/test_setup_per_run_draft_ids.py`;
  - `tests/test_api_calls_per_page_e2e.py` and `tests/test_event_audit_e2e.py`;
  - both launch audits, with `/usr/bin/python3`.

  Claude runs the full gate.

## Mutations (each must fail your test, then revert)

1. "Run again" keeps no history (`_past_posts` returns `[]`).
2. Create reads only `first_posts` (drop the `past_posts` spread in `today.js`).
3. Market ignores the saved audiences, so it shows no opportunities.
4. "I posted this" on an older draft is refused (undo your `setup_steps.py` fix).
5. With research off, the empty state's button opens setup research instead of something that
   works.

## Rules

- **Browser and services:**
  - local server only (127.0.0.1), never `*.vercel.app`;
  - no SQL, env, Vercel changes, live Muse calls or real email.
- **Copy:** say "we", never "Muse". No em dashes and no invented numbers.
- **Git:**
  - never run `git worktree prune` or a bare `git stash`;
  - never push to `main` or the integration branch.
- **Python:** `/Users/nav/meta-smb-gtm/.venv/bin/python`, with `DEMO_MODE=true
  META_MODEL_API_KEY= DEMO_KEY= YOUTUBE_API_KEY= NO_PROXY=127.0.0.1,localhost`.

## Report

Write `docs/launch/ANTIGRAVITY_RESEARCH_TO_RESULT_DEC22.md` with:
- the journey table;
- each bug you found, with its fix or its xfail;
- the tests you ran;
- the 5 mutations.

Leave nothing uncommitted.
