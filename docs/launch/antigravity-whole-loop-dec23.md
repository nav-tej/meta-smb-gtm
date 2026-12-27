# Antigravity round 11: the whole loop, as a stranger sees it (Dec 23)

**Branch** `gemini/loop-rehearsal-dec23`, from `2e05851` (the night release candidate).
**Worktree** `/Users/nav/muse-worktrees/loop-rehearsal-dec23`. Work only here.

## Why

On Dec 22 several agents built the loop in pieces. Each piece has its own tests:
- the guest preview and "Save my starter" (PR #66);
- setup's starter panel, "Open in Create" and Create opening the starter (PR #69, `2e05851`);
- typed results and the goal-specific result form (PR #64, round 10);
- the evidence beside the next draft (round 9);
- campaign next posts.

Nobody has walked the whole loop in one go as a stranger on a phone. The seams between pieces
are where a new seller gives up.

## What to build

`tests/test_whole_loop_e2e.py` runs one rehearsal per reference seller: an art shop, a
consultant's services and an independent author.
- **Sizes:** each at 375 x 812, plus the consultant at 1440 x 900.
- **Where:** a local 127.0.0.1 server only. Every outside call is faked; nothing reaches the
  network.

Reuse the fixtures that already work:
- the guest scan and the sign-up cookie from `tests/test_first_visit_preview_e2e.py`
  (`fv_server`);
- the faked setup research, Market and campaign from `tests/test_research_to_result_e2e.py`
  (`r2r_server`).

Combine what you need into one module fixture of your own. Do not change those two files.

The walk, for each seller:
1. **Guest home.** Paste the seller's site. The preview card shows one grounded post. Edit the
   opening, then press "Save my starter".
2. **Sign up and setup.** Signed in as a new verified account, `/welcome` asks "Did you make a
   starter post in this browser?". Answer yes. The review panel shows the edited words.
3. **Setup research**, faked as round 7 does, through Market to a campaign.
4. **Create.** "Open in Create" opens the starter. Copy it, then press "I posted this".
5. **Results.** Log one result for the seller's goal with round 10's form, using its stable ids.
   - Another agent is editing `progress.html` tonight. Keep this step short.
   - Check what the server saved through the API, not the page's inner layout.
6. **Back on Home and the campaign card.**
   - The next change matches the result.
   - Open the campaign's next post in Create.
   - The evidence beside the draft shows the result.
   - A count the seller did not report is never shown as 0.

At every step check:
- no horizontal overflow;
- one filled button per view;
- seller copy says "we", never "Muse";
- no em dashes;
- no console errors and no 5xx responses;
- every page offers the next step, with no dead ends;
- the same thing has the same name on every page (the post, the result, the goal).

## Fix the seams you find

**You may fix them in:**
- `demo-run.js` and `demo-run.css`;
- `welcome.js` and `welcome.css`;
- `today.js` and `today.css`;
- `campaign-workspace.js` and `campaign-workspace.css`;
- `muse-shell.js`;
- `index.html`, `welcome.html` and `today.html`.

For every asset you change:
- bump its `?v=` on every page that loads it;
- update the test pins (`grep -rn "<asset>?v=" tests/`).

**Do not edit:**
- `src/api/static/progress.html` (another agent has it);
- any Python under `src/` (three other agents own the result, campaign and next-change code
  tonight);
- SQL;
- the legal pages.

A seam in one of these goes in your report: the step, what the seller sees, and the fix you
suggest.

## Rules

- Read `AGENTS.md` first: "Shipping rules", sections 6, 7, 10 and 11, and the browser
  guardrails.
- Never read anything inside `.git` with file tools. Use git commands only.
- **The repo is public.** Never read `.env`. Use synthetic test data only.
- No paid or live calls, no emails, no SQL, no deploys, nothing on `*.vercel.app`.
- **Writing:** no em dashes anywhere you write; plain words; never invent numbers.
- **Tools:** Python is `/Users/nav/meta-smb-gtm/.venv/bin/python` and ruff is
  `/Users/nav/meta-smb-gtm/.venv/bin/ruff`. Export `NO_PROXY=127.0.0.1,localhost` and
  `PYTHONDONTWRITEBYTECODE=1`.
- **Tests:** run ruff, your new test, and the test suites for every file you change. Do not run
  the full gate (`make check`); the coordinator runs it.
- **Mutation checks:** at least 4 in all, covering every fix.
  - Change the code and see a test fail.
  - Restore the file from a copy, never with `git checkout`.
- **Screenshots:** restore the tracked screenshots your runs regenerate. Keep your own under
  `docs/launch/screenshots/whole-loop-dec23/`.
- **Commits:** commit everything on your branch. Do not push: the coordinator pushes and opens
  the PR.

## Report

Write `docs/launch/ANTIGRAVITY_WHOLE_LOOP_DEC23.md` with:
- a seam table (step, what a stranger sees, the problem, fixed or reported);
- the exact test commands and results;
- the mutation results;
- anything left open.
