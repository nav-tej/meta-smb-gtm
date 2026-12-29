# What works and weekly evidence

Dec 29 follow-up to items 2 and 3 in [the handoff](HANDOFF_DEC28.md).
Branch `codex/growth-evidence-dec28` starts at integration `071b6f8`. The changes
work on their own. [#92](https://github.com/nav-tej/meta-smb-gtm/pull/92) supplies
more precise metadata on new drafts. Both branches share the same reviewed structure
labels in `src/models/post_angles.py`.

## What the report measures

Run `scripts/cohort_report.py` with the existing operator credentials, UTC signup
window, operator exclusion file and an unused output prefix outside Git. Use
`python scripts/cohort_report.py --help` for the flags. The CSV stays at its current
weekly account grain. The Markdown adds post-level tables pooled across those signup
weeks. Use the same observation window when comparing reports. This work used
synthetic data only.

- Campaign drafts created from signup through the report cutoff are grouped by
  structure, playbook cell, channel, kind, goal, angle, opening and caption sources,
  and whether a suggestion cited a competitor. Count each unique draft once per group.
  The report excludes sample workspaces and operator accounts via the existing filter.
- Posted and skipped rates divide by all drafts. The rewrite measure is the median
  saved edit fraction for posted drafts with a valid observation. Individual skip
  reasons show counts. Omit groups and reason counts below five posts. A dash hides
  rates or medians with fewer than five eligible observations.
- A result means the latest typed response linked to the same published draft,
  campaign and channel, including explicit unknown. Goal coverage counts zero if it
  was measured. For broad goals only a recorded question qualifies. Positive rate
  divides positive answers by measured goal answers. Count a correction once.
- A setup rerun can replace suggestions. New drafts preserve whether an actually used
  suggestion cited a competitor. Older ones can match a unique suggestion ID within
  the same owner, audience, channel, cell and structure. Missing or ambiguous links
  stay unknown. The optional `competitor_angle` table requires explicit categorical
  `inspired_by_angles` on cited suggestions. Setup currently records business IDs,
  which cannot identify a particular title or angle. No inferred line attribution.
- The existing private reader fetches workspace documents. The aggregation indexes
  metadata only. Never inspect outcome titles, words, URLs, `generated`, evidence,
  offer names or `angle_reason`. No identifiers are output. These tables describe
  observations. They do not select a winner, alter a playbook or train on sellers.

## What a scheduled check keeps

Each private site snapshot holds at most 12 distinct new page URLs, newest first,
with site, source URL, up to 140 title characters, first successful observation in
UTC, `untrusted: true` and a supported angle or null. A retained returning URL keeps
its first date. A sitemap last-modified date can qualify a partial-window change,
but is never the observation time. Initial, manual, blocked and failed scans add
nothing. Existing lines survive routine refreshes. Guessed slug titles, cross-site
URLs, invalid dates and legacy client history are excluded. Under byte pressure,
drop old lines before shrinking the diff baseline. The display path exposes no
private snapshot history. Existing change cards can still show public new pages.

## Rollout remains off

1. The existing daily 13:00 UTC job calls `/api/v1/watchlist/run` with
   `CRON_SECRET`. Weekly storage and claims use
   `supabase/migrations/watchlist_checks.sql` and `WATCHLIST_AUTO_CHECK_ENABLED`.
   `WATCHLIST_AUTO_CHECK_ACCOUNTS_PER_RUN` defaults to 10. The SQL schedules a
   seven-day interval. The JSON snapshot fits the existing column.
2. **The current job is not paid-only.** `muse_watchlist_claim_due` considers
   completed, unpaused, due accounts. The runner checks email confirmation and a
   selected watchlist. Neither enforces billing eligibility. Before enabling a
   paid-only schedule add a server entitlement check, recheck before spend and
   cover expired, canceled and free accounts. Biweekly cadence also requires work.
3. Existing snapshot saves replace the entire JSON value. A concurrent older manual
   save can overwrite an automatic one. Add an atomic stale-write guard to the save
   RPC before rollout. Hosted SQL and flags require Nav's approval.
4. Future paid refreshes need separate metering and `GROWTH_MEMORY_LIVE`. Nothing
   here calls a model, emails a seller, copies third-party wording into a draft,
   activates a schedule, or changes a hosted database or environment.

## Offline checks

Run from a checkout with the project's Python environment. PGlite is optional for
the extra database tests. Mutation scripts copy the relevant tree to a temporary
directory and restore each mutation there.

```sh
python -m pytest -q tests/test_what_works.py tests/test_cohort_report.py \
  tests/test_creator_test_report.py tests/test_competitor_lines.py \
  tests/test_auto_watchlist.py tests/test_own_competitor_checks.py
python scripts/growth_evidence_mutations.py "$PWD"
```

134 focused tests passed and 19 of 19 mutations were caught. The local PGlite
round trip also covered two owners, manual checks and a large multilingual snapshot.
