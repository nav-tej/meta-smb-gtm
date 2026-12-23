# Antigravity round 10: a result form tied to the goal, and the campaign's next change

Dec 22, 2026 (night). Branch `gemini/typed-results-ui-dec22`, worktree
`/Users/nav/muse-worktrees/typed-results-ui-dec22`. Base `claude/rc-evening-dec22`: your round 9,
Claude's first visit and the subagent's typed results (PR #64). Read [AGENTS.md](../../AGENTS.md),
[CLAUDE_TYPED_RESULTS_DEC22.md](CLAUDE_TYPED_RESULTS_DEC22.md) (the server contract) and "One
customer journey", steps 4 and 5, in the growth plan (`git show
origin/codex/muse-growth-loop-dec22:docs/product/MUSE_GROWTH_LOOP_DEC22.md`).

## Why

The server now keeps "0", "I don't know" and "not counted" apart. It also derives each
campaign's next change: `CampaignView.next_change {kind, why, keep, change, check_after}`. No
screen uses either yet, and two screens still read a missing number as 0.

## What to build

1. **The result form on `/progress`** (`progress.html`), when it is opened from a post's log
   link:
   - Ask one question tied to the seller's goal (`onboarding.goal` from the workspace read the
     page already makes):
     - `subscribers`: "How many new subscribers?" (`signups`);
     - `sales`: "How many orders?" (`orders`);
     - `leads`: "How many people asked about working with you?" (`inquiries`).
   - Offer three distinct answers:
     - a number, where 0 is a real answer;
     - "I don't know" (`status: "unknown"`, no numbers);
     - "Check later": saves nothing, and keeps the log link on the page and on Home.
   - Reach, clicks and revenue stay optional extras. Send only what was filled in, and list
     exactly those fields in `measured`.
   - Keep the legacy form for results logged without a post.
2. **Nothing reads a missing number as 0:**
   - `progress.html` sums revenue with `Number(o.revenue) || 0` and falls back to
     `totalRev - planCost` when `net_roi_usd` is null. Show "not counted yet" instead.
   - `muse-shell.js` prints `${result.reach} reached …`, which shows "null" for typed results.
     Print only the counted numbers.
   - `result_logged.has_orders` cannot tell 0 from "not counted". Add `counted: yes | no |
     unknown` beside it (enum values only) and update `docs/launch/EVENT_AUDIT_DEC09.md`.
3. **The next change, where the seller decides:**
   - on the campaign card on `/profile` (`campaign-workspace.js`);
   - in Home's "This week" card (`welcome.js`, `syncFirstMoveCard` and the campaign rows).

   Show the server's `why`, what to keep, what to change and when to check again
   (`check_after`, as a date). For `wait`, say when. For `measure_next_time`, offer the log
   link. Never invent numbers or rewrite `why`.

## Rules

- Do not edit `today.js`: a Claude subagent owns it this round.
- Do not edit server files. If the contract seems wrong, write it in your report instead.
- Text through `textContent` only, links through the existing safe-link helpers, no new API
  calls. Keep `tests/test_api_calls_per_page_e2e.py` ceilings unless you say why.
- Seller-facing copy says "we", never "Muse". No em dashes. Never invent numbers.
- Bump the version of every script and CSS file you change, on every page that loads it, and
  update the pinning tests.
- No SQL, flags, env, paid calls, emails or deploys. Browser tests on `127.0.0.1` only. Never
  read `.git` with file tools.

## Proof

- A new browser test, `tests/test_typed_results_ui_e2e.py`:
  - **Goals:** subscribers, sales and leads at 375 and 1440 px.
  - **Answers:** 0 versus "I don't know" versus "Check later". Check what is stored through the
    real route, and that "Check later" saves nothing.
  - **Missing numbers:** a typed result never shows "null" or a made-up 0 on `/progress`, Home
    or the shell.
  - **The next change:** shown on the card and on Home for `wait`, `change_opening`,
    `check_path` and `repeat_with_one_change`.
- Rerun the related browser tests: results, Home, the campaign workspace, and API calls per
  page.
- **Mutations caught, each with the test that catches it:**
  - "I don't know" sent as 0;
  - "Check later" saving a row;
  - a missing count shown as 0;
  - the wrong count field for the goal;
  - `check_after` shown for a kind without it.
- **Report:** `docs/launch/ANTIGRAVITY_TYPED_RESULTS_UI_DEC22.md`. Commit in the worktree and
  leave nothing uncommitted. Claude opens the PR.
