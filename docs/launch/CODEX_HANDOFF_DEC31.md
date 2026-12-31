# Muse Growth Studio handoff · December 31

Start with this note, [release rules](../../AGENTS.md), [December 28 handoff](HANDOFF_DEC28.md)
and [growth memory plan](GROWTH_MEMORY_PLAN_DEC28.md). Recheck GitHub heads before resuming.
This repository is public. Keep raw replays, screenshots of real sellers, report rows, credentials
and operator data out of Git.

## Where the work landed

- #99 and #100 brought the December 28 work to main, including #85 returning sellers,
  #92 Claude's draft follow-up, #93 [the words-free cohort report and dated competitor
  lines](CODEX_GROWTH_EVIDENCE_DEC29.md), and the setup follow-ups. Check ancestry before
  reopening an older PR with an obsolete base.
- #103 brought Antigravity's growth memory wiring and scheduled refresh to main at
  `a834ebc`. The production alias pointed to a Ready deployment
  `dpl_3jxHzp8U843u6TbsVpEgbTNecXog` at the December 31 check.
  This verifies the deployment only. Hosted flags, billing and SQL were not checked.
- Antigravity owns the Results modal, wording, release checker and relative date repair
  in #104, integrated at `1cf3631`. Its release PR is #105. Leave release coordination
  with the coordinator. Codex feature PRs go to `claude/ux-gap-ad-loop-nov17`.
- Codex owns `codex/evidence-followups-dec29`. It includes `1cf3631`. It distinguishes
  observed offer titles from research interpretations, limits draft analytics to
  reviewed labels and real lineage, and checks that outcomes still link to a published
  post before they can support a claim. Corrected counts, dismissed advice and stale
  citations are checked again when reading memory. A seller voice vote needs a unique
  saved draft of the right kind to teach memory. See [run ownership](CODEX_RUN_OWNER_DEC31.md)
  for account switches during planning, discovery and analysis.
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
  explicit approvals in AGENTS.md. In particular, do not infer that
  `watchlist_checks.sql`, `setup_daily_pool_billed_failures.sql`,
  `WATCHLIST_AUTO_CHECK_ENABLED`, `RESEARCH_RUN_LIVE` or `GROWTH_MEMORY_LIVE` are active
  because the code is present.
- Before enabling refresh, check the watchlist job's account scope separately from
  model eligibility. Verify reservation, quota, saved revisions and failed-save refunds.
  The versioned save and final meter settlement are separate calls. A database outage
  between them can delay settlement.
