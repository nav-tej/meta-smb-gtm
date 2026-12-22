# Antigravity round 9: the evidence beside a campaign's next draft

Dec 22, 2026 (evening). Branch `gemini/draft-evidence-ui-dec22`, worktree
`/Users/nav/muse-worktrees/draft-evidence-ui-dec22` (base `2b9211d`: the campaign-posts release
candidate with your round 8, plus Codex's draft evidence). Read [AGENTS.md](../../AGENTS.md),
[the campaign contract](CAMPAIGN_CONTRACT_DEC09.md) and Codex's report
[CODEX_DRAFT_EVIDENCE_DEC22.md](CODEX_DRAFT_EVIDENCE_DEC22.md) first.

## Why

A seller deciding whether to post a campaign's next draft cannot see what it is based on.
`GET /api/v1/campaigns` now returns, per campaign view:

- `research_checked_at`: when setup research last checked the market, or null;
- `last_result`: the newest result linked to this campaign or its posts,
  `{title, channel, date, orders, clicks, reach, revenue, post_id}`. Any metric can be
  **null, meaning not reported. Null is never 0.**

## What to build

1. **Create** (`today.js`, the campaign post view from round 8): under the draft, a compact
   "What this is based on" block:
   - "Research checked Dec 8" from `research_checked_at`, hidden when null;
   - "Last result: <title> on Pinterest, Dec 4: 1 order, 0 clicks". Show only the metrics
     that are not null, singular or plural ("1 order"). When every metric is null, say
     "Last result: <title>, numbers not reported". Keep long titles to one line with an
     ellipsis;
   - with no `last_result`: "No result logged yet", plus the existing log link (`log_href`)
     when there is one.
2. **Campaign cards** on `/profile` (`campaign-workspace.js`): the same last-result line,
   under the card's next action.
3. Leave Home (`welcome.js`) alone: Claude is editing it this round.

## Rules

- Text through `textContent` only, no new `innerHTML`. Links through the existing `safeURL`.
- No new API call: both pages already read `GET /api/v1/campaigns`. Keep
  `tests/test_api_calls_per_page_e2e.py` ceilings unchanged.
- Seller-facing copy says "we", never "Muse". No em dashes. Never invent or round metrics.
- Bump `today.js`, `campaign-workspace.js` and any CSS versions on every page that loads them,
  and update the pinning tests.
- No SQL, flags, env, paid calls, emails or deploys. Browser tests on `127.0.0.1` only, never
  `*.vercel.app`. Never read `.git` with file tools.

## Proof

- A new browser test, `tests/test_draft_evidence_e2e.py`, for art, services and author at
  375 and 1440 px: evidence shown, a null metric never shown as 0, no result, no research
  date, no horizontal overflow, 44 px targets.
- Rerun the campaign browser tests (`test_campaign_posts_e2e.py`, `test_campaign_workspace_e2e.py`,
  `test_research_to_result_e2e.py`, `test_mobile_share_e2e.py`).
- Mutations caught (list each with its failing test): a null metric shown as 0, the research
  line shown for null, the evidence block missing on the card, a title with markup rendered as
  HTML.
- Report `docs/launch/ANTIGRAVITY_DRAFT_EVIDENCE_UI_DEC22.md` with tests, screenshots and open
  work. Commit in the worktree and leave nothing uncommitted. Claude opens the PR.

## Next round (not now)

After Claude's server branch `claude/typed-results-dec22` merges: the goal-specific result form
on `/progress` ("How many new subscribers?", with "0", "I don't know" and "Check later" kept
apart) and a return card showing the campaign's `next_change`.
