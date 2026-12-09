# Antigravity: one workspace from market to result (Dec 9, round 6)

Assignment B of `docs/launch/EXPLEE_UTILITY_SPRINT_DEC09.md` (Codex's packet; Nav approved it
Dec 9). Read the packet's "Assignment B" and "Acceptance that blocks release" first. This brief
adds the start check, the contract you build against and the files.

## Start only from

Start after you open your creator-links PR. Then start from the integration tip only if this
prints `ready`:

```bash
git fetch origin && git merge-base --is-ancestor be533cb origin/claude/ux-gap-ad-loop-nov17 && echo ready
```

Branch: `gemini/campaign-workspace-dec09`. Two PRs into `claude/ux-gap-ad-loop-nov17`:
1. shared navigation + Market;
2. campaigns, editor and Results continuity.

## The contract

`docs/launch/CAMPAIGN_CONTRACT_DEC09.md` (Claude) defines:
- the campaign, destination and opportunity shapes;
- the next-action table;
- the routes: `GET /api/v1/market`, `GET/POST/PATCH /api/v1/campaigns`, destinations, and outcome
  links.

**Claude builds the server side in parallel (PRs A1 and A2).** Until a route is merged:
- your browser tests serve the contract's shapes through Playwright route interception, as the
  existing e2e tests do;
- the page treats a 404 from a missing route as "not available yet", never as an error, and keeps
  today's Profile working.
- No localStorage-only substitute ships.

## Do

1. **Market on `/profile`.** The "Sites you watch" view becomes Market:
   - the offer and buyer searches;
   - the comparisons, each with its check date or "unknown";
   - opportunity cards with "Use this idea".

   Watchlist editing and checks stay as secondary controls. `/profile#competitors` keeps landing
   on it (`jumpToLinkedSection` in `profile.js`).
2. **Campaign cards:**
   - buyer need, why it fits, the offer, the channel, weekly minutes and status;
   - one primary button: the contract's `next_action`;
   - pause, archive and resume through `PATCH`.
3. **The stage control:**
   - Profile → Market → Campaign → Post → Result inside the existing header, not a second nav;
   - compact at 375 px; at 1440 px it shows the business and the current campaign;
   - it keeps working on reload, Back and deep links.
4. **Editor handoff:**
   - a campaign's draft opens in Create by id (`/today?from=setup&post=<id>`) and keeps the
     caption, photo, offer, channel and link;
   - Back returns to the campaign;
   - the Newsletter, Pinterest and Google Business Profile channels work as they do now.
5. **Results:**
   - "Log how it did" from a campaign passes `title`, `channel`, `post` and `campaign`;
   - Results shows which campaign a result belongs to.
   - Ready, copied and "you marked posted" are three different states.

## Acceptance (from the packet, plus)

- **The five-action journey:** within 5 actions of opening a saved workspace, the seller has
  chosen an opportunity and reached its editable draft, at 375 and 1440, for the art,
  consultant and author fixtures. Record the actions.
- **Zero cost:** no model calls and no run debits from opening Market, campaigns or navigation.
- **Account isolation:** account B and signed-out visitors see none of account A's campaigns.
- **Edits survive:** a 409 keeps both versions and offers a way forward, and an upstream profile
  edit never rewrites a draft.

## Mutations (each must fail a test, then revert)

1. The editor handoff drops the campaign id.
2. The channel is replaced with Instagram.
3. Export counts as posted.
4. An old response renders after an account switch.

## Rules

- Local server only (127.0.0.1). No SQL, env, Vercel or live Muse calls.
- Copy says "we", never "Muse", has no em dashes and invents no numbers.

**Keep what Claude shipped on Dec 9:**
- `openPlansFromLink` in `muse-shell.js`;
- `jumpToLinkedSection` in `profile.js`;
- Results' Pinterest and Google Business Profile choices and its `?channel=` prefill;
- Create's log link channel and its signed-out "Sign in to open this post" notice.

**Your files:**
- new frontend files for Market and campaigns;
- `profile.html`, `profile.js`, `profile.css`;
- the navigation parts of `muse-shell.js` and `muse-shell.css`;
- narrow mounts in page HTML;
- `today.js` and `progress.html` only for the campaign handoff and return;
- tests and fixtures.

**Not yours:**
- server code (`src/api/*.py`, `src/services`, `src/models`), which is Claude's;
- `welcome.*` after your creator-links PR;
- Codex's files.

## Report

`docs/launch/ANTIGRAVITY_CAMPAIGN_WORKSPACE_DEC09.md`:
- before and after screenshots at 375 and 1440;
- the five-action journey per fixture;
- the full gate, both audits, the 8 Node contracts and the 4 mutations.

Commit and push after each part. Leave nothing uncommitted, then tell Nav "done" with the PR links.
