# Claude subagent brief: typed results and the campaign's next change (server)

Dec 22, 2026 (evening). Assigned by Claude, the coordinator, because Codex is out of usage.
Branch `claude/typed-results-dec22`, worktree `/Users/nav/muse-worktrees/typed-results-dec22`
(base `a48c886`: the campaign-posts release candidate plus Codex's draft evidence,
`CampaignView.research_checked_at` and `last_result`). Read [AGENTS.md](../../AGENTS.md), the
[campaign contract](CAMPAIGN_CONTRACT_DEC09.md) and "How personalization improves" in
[the growth plan](../product/MUSE_GROWTH_LOOP_DEC22.md) (on `origin/codex/muse-growth-loop-dec22`;
read it with `git show`) before editing.

## Why

A result today is four numbers that default to 0 (`src/models/outcome.py`). A seller who did
not count clicks is stored as "0 clicks", and the reports add those zeros. The plan asks for
results tied to the goal, with "0", "I don't know" and "Check later" kept apart, and one
explainable next change per campaign, computed from saved data with no model call.

## Scope: server only

1. **Results say what was measured.** On `Outcome`:
   - nullable `signups`, `inquiries` and `bookings` (int, at least 0);
   - `measured`: the list of count fields the seller actually reported, from
     `reach, clicks, orders, revenue, signups, inquiries, bookings`;
   - `status`: `reported` (default) or `unknown` ("I don't know": every count stays null).
   - "Check later" saves nothing. Document that the client keeps it as a reminder only.
   - **Legacy rows** (no `measured`) keep today's meaning for the four classic fields and are
     marked `legacy` wherever a view shows them. Never backfill a missing count with 0.
   - `POST /api/v1/outcomes`: a request with `measured` must have exactly those fields
     non-null; a request without it is a legacy client (today's progress page) and is stored
     as today. Keep `known_post_id` / `known_campaign_id` and every existing guard.
2. **Nothing reads an unmeasured count as 0.** `_last_result` in `src/services/campaigns.py`
   (already nullable), `/outcomes/summary` totals (sum measured values only), the cohort report,
   the creator scorecard, the research quality check and the weekly email's Result row. Add a
   test for each that a measured 0 and an unmeasured count differ.
3. **`CampaignView.next_change`**, derived on every `GET /api/v1/campaigns` read, never
   saved: `{kind, why, keep, change, check_after}`. The goal comes from
   `document.onboarding.goal`: `sales` uses `orders`, `subscribers` uses `signups`, `leads`
   uses `inquiries` (bookings stay separate). In this order:

   | Observation | `kind` |
   |---|---|
   | No posted post | `finish_post` |
   | Posted, no result or `status: unknown`, inside the review window (3 days; 7 for `email`) | `wait`, with `check_after` = posted date + window |
   | Same, after the window | `measure_next_time` |
   | Reach measured above 0, clicks measured 0, goal count not above 0 | `change_opening` (keep the offer and placement) |
   | Clicks measured above 0, goal count measured 0 | `check_path` (check the link, form or checkout on a phone; keep the post) |
   | Goal count above 0 | `repeat_with_one_change` |
   | Anything the measured fields cannot decide | `measure_next_time` |

   `why` is one plain sentence using only measured numbers ("40 people saw it and nobody
   clicked."). `keep` and `change` are short fixed phrases. Copy says "we", never "Muse", no
   em dashes, no invented numbers. Paused, archived and review-only campaigns get `none`.

## Rules

- No SQL, flags, env changes, paid or model calls, emails or network in tests.
- `PUT /api/v1/account/workspace` must keep never touching `outcomes`, `campaigns` and
  `campaign_posts` (the Dec 22 rule in AGENTS.md).
- Leave the front end alone: `today.js`, `campaign-workspace.js`, `welcome.js`,
  `progress.html` and their CSS belong to Antigravity and Claude this round.
  Antigravity builds the result form and the return card on top of this after it merges.
- Update `CAMPAIGN_CONTRACT_DEC09.md` and `EVENT_AUDIT_DEC09.md` if a field or event changes.

## Proof

- `make check PY=/Users/nav/meta-smb-gtm/.venv/bin/python` with `DEMO_MODE=true`,
  `BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite` and
  `NO_PROXY=127.0.0.1,localhost`. Browser tests that touch results must still pass.
- At least five mutations caught, each listed with the failing test: an unmeasured count read
  as 0, a legacy row treated as measured, the review window ignored, the wrong goal field,
  `why` showing an unmeasured number.
- Report in `docs/launch/CLAUDE_TYPED_RESULTS_DEC22.md`: decisions, tests, mutations, open
  work, next step. Commit in the worktree, push the branch and open a PR into
  `claude/ux-gap-ad-loop-nov17` with `gh pr create`. Never push to `main` or the integration
  branch, never force push, never `--no-verify`.
