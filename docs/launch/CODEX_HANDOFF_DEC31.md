# Muse Growth Studio handoff · December 31, updated January 1

Start with this note, [release rules](../../AGENTS.md), [December 28 handoff](HANDOFF_DEC28.md)
and [growth memory plan](GROWTH_MEMORY_PLAN_DEC28.md). Recheck GitHub heads before resuming.
This repository is public. Keep raw replays, screenshots of real sellers, report rows, credentials
and operator data out of Git.

## Where the work landed

- #99 and #100 brought the December 28 work to main, including #85 returning sellers,
  #92 Claude's draft follow-up, #93 [the words-free cohort report and dated competitor
  lines](CODEX_GROWTH_EVIDENCE_DEC29.md), and the setup follow-ups. Check ancestry before
  reopening an older PR with an obsolete base.
- #103 brought Antigravity's growth memory wiring and scheduled refresh to main.
  [Claude's December 31 record](../../AGENTS.md) confirms both SQL migrations,
  a live setup with two calls and a no-call reload. It also identifies repeated
  service wording and unverified absolutes as remaining draft quality issues.
- January 1 at 02:06 PT, main and the Ready production deployment
  `dpl_2iVnMWtaUqUQUVnMFgnkZZrU7ar8` matched Antigravity's `1cf3631` (#104).
  That includes the Results modal, author wording, release checker and relative
  dates. #105 is still open at `2d9899b` with Claude's privacy and email changes.
  Keep release coordination separate from feature PRs and verify heads again.
- Codex owns [#106](https://github.com/nav-tej/meta-smb-gtm/pull/106),
  `codex/evidence-followups-dec29`. It includes `2d9899b`. It distinguishes
  observed offer titles from research interpretations, limits draft analytics to
  reviewed labels and real lineage, and checks that outcomes still link to a published
  post before they can support a claim. Corrected counts, dismissed advice and stale
  citations are checked again when reading memory. A seller voice vote needs a unique
  saved draft of the right kind to teach memory. See [run ownership](CODEX_RUN_OWNER_DEC31.md)
  for account switches during planning, discovery and analysis. Profile reuses its
  workspace read to avoid an extra request. Only a seller vote on another saved draft
  can bring back a dismissed voice preference. A generic model update cannot do so.
- The separate Codex follow-up `codex/verified-refresh-dec31` covers paid refresh
  metering, hook validation and weekly changes for a two-week schedule. Stack it on
  the evidence work, then target integration once the first PR lands.

## What the offline replay established

An earlier replay at `5d776d3` used saved setup responses for two sellers, before #103.
It measures this fixture only. No seller words or identifiers are needed here.

| Check | Observation |
| --- | --- |
| Suggestion validation | 8 of 8 requested on the served prompts passed. The original requests covered 11 slots. One retry reduced 6 to 3, giving 8 of 11 original slots. |
| Normal drafts | 7 unique suggestions used across 12 drafts. 8 of 12 drafts still asked the seller for every line. 29 of 36 slots asked for input. |
| Result and skip linkage | All four replay cases saved the expected links and skips. |
| Subsequent draft | 0 of 12 matched comparisons changed the next angle or wording. Explanations changed. Early exploration and two-structure rotation can select the same post. |
| Home | 8 of 8 checks passed. |

For the next comparison, use the same evidence with and without results and keep the
same channel, campaign and position. Count a different angle or opening separately
from a changed explanation. Include a three-angle case where the preferred second
structure can actually change. Treat signup, distribution and sales impact as unmeasured.

## Verification and rollout

- Run the offline suites with demo mode, empty provider credentials and local PGlite.
  Include `tests/research_owner.cjs`, both launch audits and
  `python scripts/evidence_followup_mutations.py "$PWD"`. This script makes a disposable
  copy before it alters any code. Run the preview release checker against the exact head.
- Keep hosted SQL, environment variables, real emails and paid calls under the
  approvals in AGENTS.md. Check the state in [Nav's go-live steps](NAV_GO_LIVE.md).
  Do not repeat the December 31 SQL. Confirm production flags independently.
  Hold `GROWTH_MEMORY_LIVE` until the separate refresh protections ship. The code
  in #105 alone can use quota before the workspace save succeeds.
- Before enabling refresh, check the watchlist job's account scope separately from
  model eligibility. Verify reservation, quota, saved revisions and failed-save refunds.
  The versioned save and final meter settlement are separate calls. A database outage
  between them can delay settlement.
