# Turn research into a usable organic campaign — December 9

Status: prepared for Nav to relay. Claude and Antigravity have not acknowledged these new
assignments. This is a follow-up to SETUP_RESEARCH_RUN_DEC03.md and EXPLEE_PARITY_DEC03.md,
not authorization to replace another agent's active work or turn on hosted features.

## Finding

The missing piece is a persistent decision-to-action journey. Explee's screenshots show one
business becoming a market, audience segments, a target list and an editable deliverable. Each
stage carries the earlier decisions forward. Muse has many of the ingredients, but its continuing
app still exposes separate tools and watchlist maintenance. Another copy or card polish round
will not close that gap.

The December 3 brief already promises a shared rail and audiences as campaigns. Its acceptance
criteria mostly test setup speed, citations, corrections and mobile layout. It does not require
that a returning seller can choose an opportunity, finish its draft, record the result and resume
that same campaign. This packet makes that the release unit.

## Evidence and freshness

- Explee: Nav's supplied December 3 screenshots. They establish visible flow and controls, not
  correctness of its traffic estimates, market counts, contact data or promised results.
- Muse: source inspected at a15af5a plus current integration b2e5265 fetched December 9.
  `profile.js` is unchanged between those revisions. `/profile#competitors` renders saved
  sites, notes/roles, check dates, paid analysis and Ad Library links. It does not render the
  setup buyer-search and audience cards as a continuing campaign workbench.
- `research_run.py` models already include offer, buyer phrases, similar businesses and audiences
  with pain/fit/where-to-find fields. `research_posts.py` already links drafts to audience,
  offer, channel and playbook lineage. Reuse these records.
- `welcome.js` restores saved market/audiences/posts. `today.js` already opens a requested setup
  post by ID. Do not claim these handoffs are absent or rebuild them.
- Newer integration fixes plain-page items/books/About extraction, linear-time parsing, LinkedIn
  editing and default saved channels. Do not repeat those assignments.
- Current coordinator notes report setup SQL applied December 8; research remains off pending
  explicit flag approval and bounded live acceptance. This supersedes older notes saying the
  SQL is missing. These are coordinator-reported hosted facts, not new verification here.
- The public web reader could not retrieve `/profile`; no signed-in hosted browser audit was
  performed. Claims here concern inspected source and supplied screenshots, not Nav's private
  current account state.

## What to add to the brief

| Explee's useful step | Muse's organic equivalent | Concrete gap to close |
|---|---|---|
| One project with a continuous stage rail | Business → Market → Campaigns → Posts → Results | Keep business, selected audience and next action visible across existing routes; reload/back/deep links resume the same context. |
| Company research with correction | Editable offer, customer, geography and destination, with evidence | Reuse profile corrections and show their effect on campaign proposals; distinguish a proposed audience from an observed customer. |
| Competitor research that explains the market | Compare a few relevant businesses and identify a usable angle | Show offer/audience/channel overlaps, evidence and one suggested action; a list of domains and analysis buttons is insufficient. |
| Audience segments become campaigns | A saved campaign per chosen audience and offer | Give it a goal, channel, cadence within the seller's time budget, draft list, status and next action. It must survive leaving setup. |
| Named target companies and people | Public places to distribute a post or pitch | Provide relevant public community/event/publication pages, why they fit and how to participate; generic “Instagram” alone is not a destination. |
| A personalized email ready to edit | A channel-correct post using the seller's real offer and photo | Preview the actual copy/image/CTA, explain why, edit and export without rebuilding the brief. Existing setup-post handoff is the starting point. |
| Sending and reply loop | Seller publishes, logs outcome, gets a next suggestion | Copy/download is not publication. Link reported publication and outcomes to the exact campaign/post, then propose a next experiment. |
| Activation at the point of action | Clear free/saved versus paid generation state | Display actual capability and cost; blocked generation offers an actionable recovery while saved work stays usable. |

## One release journey

Given a seller's saved, corrected business:
1. Open Market directly and see the offer, suggested buyer searches and supported comparisons.
2. Choose one opportunity, see the audience/offer/channel it proposes, and save it as a campaign.
3. Open the campaign's existing or newly prepared draft; edit the real copy, destination and
   image in the existing editor. Show the channel actually used by setup.
4. Copy/download, explicitly mark it posted, and add a result tied to that post.
5. Reload or sign in on another browser: the campaign, edits and next action remain intact.

A recommendation is not accepted silently. Upstream edits mark dependent proposals as needing
review; they never overwrite an edited draft. Missing evidence is shown as unknown. A fetched
page supports its contents, not every AI inference about the business.

## Shared contract first — Claude owns the decision

Prefer additive fields in the existing versioned owner workspace. Do not create a second copy
of profile, research or editor state. Publish a short contract and representative fixtures before
Antigravity connects the interface. Exact names below are proposed, not existing API claims:

- Campaign: stable ID, audience ID, offer reference, goal, channel, weekly minutes/cadence,
  selected destination IDs, linked draft IDs, active/paused/archived lifecycle, updated timestamp.
- Opportunity: stable ID, observed evidence references and dates, inferred rationale, proposed
  action, source research revision, optional campaign ID. Keep observation and inference separate.
- Destination: public URL, type, fit reason, evidence date, participation guidance and known/unknown
  eligibility. A URL is not proof that promotions are permitted. Permit seller-added destinations.
- Draft/outcome links: retain existing IDs, audience/offer/channel/playbook lineage; add campaign
  link without breaking old records. Never infer publication from opening the platform or export.
- Derive the next action from records plus capabilities: review context, choose audience,
  add required asset, prepare draft, finish draft, report publication, log result. Paused/archived
  campaigns do not schedule work. Treat cost/provider blocks as separate blocking reasons.
- Writes use existing account ownership, expected version/conflict handling and same-origin
  protections. IDs are untrusted input. Repeated save/create retries must not duplicate campaigns.
- Old workspaces load without migration or fabricated campaign history. Explicitly offer to turn
  an existing selected setup audience into a campaign. Preserve every existing draft.

## Assignment A — Claude: campaign continuity and useful decisions

Suggested branch: `claude/campaign-continuity-dec09`, from the current integration tip after
reviewing this packet. Confirm scope before changing files another agent still owns.

1. Inventory existing research, plan, draft and outcome structures; publish the shared contract,
   transition table and synthetic art/services/author fixtures. Reuse existing services.
2. Implement versioned campaign create/update/pause/archive and deterministic next-action
   projection, with additive models/services and thin routes. Own backend tests and one narrowly
   scoped router registration. No frontend runtime ownership in this assignment.
3. Build the Market read projection from saved research/checks: offer, buyer searches, comparisons,
   evidence and candidate actions. No model calls on page load. Do not treat crawl success or a
   model's `why_similar` as a measured fit score. Use explained qualitative fit until a real
   scoring rubric has testable evidence.
4. Support saved/seller-added public destinations first. Automatic discovery is a later bounded
   slice requiring a source strategy, limits, evidence verification and existing spend guards.
   An empty list must have an add/search action, not invented entries.
5. Link existing post/outcome IDs to campaigns and return the next suggestion as reviewable.
   Do not add automatic sending or publishing.

Exclusive proposed scope: new `src/models/campaigns.py`, `src/services/campaigns.py`,
`src/api/campaigns.py`, associated tests/fixtures; minimal registration in `src/api/main.py`.
Any changes needed to existing workspace merge rules or research/outcome services must be
listed in the contract and coordinated before editing. Do not bypass existing validation just
because the new model is additive.

Deliver in two reviewable PRs: contract + campaign persistence/state; then market evidence and
post/result linkage. Report `CLAUDE_CAMPAIGN_CONTINUITY_DEC09.md` with exact tested revisions.

## Assignment B — Antigravity: one workspace from market to result

Suggested branch: `gemini/campaign-workspace-dec09` from the current integration tip.
**Dependency:** coordinate with the latest queued/active briefs before claiming files:
`antigravity-create-channels-dec08.md` owns today.* and content-plan channels; the newer
`antigravity-creator-links-dec09.md` (95261c7, seen at final handoff) addresses links supplied to
setup. Finish or explicitly yield overlapping work first. This packet does not interrupt either.

1. Implement the shared workflow navigation across Profile/Market/Campaigns/Posts/Results,
   preserving existing URLs, editor drafts and account behavior. At 375px use a compact stage
   control; at desktop show the business context and current campaign. No second navigation
   system competing with the old header. Keep direct `/profile#competitors` links working.
2. Turn that competitor view into Market: offer/search terms, side-by-side supported comparisons,
   then opportunity cards with “Use this idea”. Keep watchlist editing/checks accessible as
   secondary controls. No paid call merely to view or switch a card.
3. Campaign cards show buyer need, fit, actual offer, selected channel, weekly commitment, status
   and one primary next action. Add/edit/pause/archive use Claude's contract. Until it is available,
   build against clearly synthetic local fixtures; do not ship a localStorage-only substitute.
4. Open the linked draft in the existing editor by ID; keep caption, photo, offer, channel and
   destination unchanged. Return to the campaign without losing edits. Reuse the current channel
   work, including newsletter/Pinterest/Google Business Profile.
5. Show public destination details and add/remove controls; provide export and the existing
   explicit publication/result steps. Distinguish “ready”, “copied” and “you marked posted”.

Exclusive proposed scope: new campaign/market frontend files and tests; profile.*, shared
navigation in muse-shell.*, narrow navigation mounts in page HTML. today.* handoff changes only
after the current channel owner releases them. No backend/model/service edits in this assignment.

Deliver in two PRs: shared navigation + Market; then campaign/editor/results continuity.
Report `ANTIGRAVITY_CAMPAIGN_WORKSPACE_DEC09.md` with before/after screenshots and journey evidence.

## Acceptance that blocks release

Use synthetic fixtures for an art seller, consultant and author; own workspace is the default.
Run the journey at 375 and 1440px in a local browser, not by injecting finished DOM state.

- Within the first five deliberate actions after opening a saved workspace, the seller can select
  an opportunity and reach its editable draft without re-entering their business. Record the
  actions and elapsed time; distinguish fixture timing from any live-model performance.
- Every comparison includes a source/date or explicit unknown. Every proposed opportunity says
  why it fits. No made-up traffic, market size, customer logos, prices or availability.
- An art post uses the original selected artwork/photo; services use a real service; newsletter
  remains a newsletter through copy/export. Missing assets get a concrete add-photo/text action.
- Refresh, Back and a second authenticated browser preserve the selected campaign and saved draft.
  Account B and signed-out mode expose none of A's data. Sample mode stays explicitly separate.
- 409 conflicts preserve both work and a recovery path. An upstream profile edit does not erase
  copy or silently regenerate it. Reruns/retries do not duplicate records or spend twice.
- Opening saved research/navigation uses zero model calls and zero run debits. Flag-off, exhausted
  budget and provider-failure cases preserve saved work and explain the available next step.
- Copy/download never marks posted. Marked-posted and logged-result records keep exact campaign
  and post identity; next actions reflect those records after reload.
- Mobile has no page overflow, usable touch targets and keyboard/focus navigation. Inspect actual
  download contents and dimensions, not just whether a toast appeared.
- Full offline gate, both launch audits and eight existing Node contracts pass on each integrated
  runtime candidate. Add behavioral tests for these paths, not only string-presence tests.
- Required mutations: drop campaign ID on editor handoff; replace channel with Instagram; count
  export as posted; let an old response render after account switch. Each must fail a test.

## Order and release boundaries

1. Claude reviews current assignments and publishes the contract/fixtures; Antigravity finishes
   the already assigned channel work. They acknowledge exact scopes in their own reports.
2. Backend persistence and fixture-backed UI can then run in parallel. Connect against the same
   contract; integrate a complete art/services/author journey before adding more visual polish.
3. Coordinator verifies the current research activation prerequisite separately. An unavailable
   generation flag is an activation issue; it is not proof the new navigation failed, and fixture
   success is not hosted acceptance. Do not reapply already-recorded SQL.
4. Agents open PRs into `claude/ux-gap-ad-loop-nov17`, never main/integration pushes. Claude retains
   release coordination. No hosted SQL, flags/settings, paid calls or real emails under this packet.

Not part of this sprint: people/email enrichment, cold outreach infrastructure, automatic posting,
traffic estimation or a public API. Preserve the already-agreed organic distribution scope. The
product promise is a relevant campaign and a usable post the seller can finish, with a clear way
to learn from its result.

Final reference check: PR #37 targets integration bd2f2ee at handoff. Newer coordinator work also
fixes blocked-host substring matching and plans-link routing; neither is assigned again here.
