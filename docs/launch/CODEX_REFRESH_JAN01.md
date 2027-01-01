# Scheduled refresh safeguards · January 1

Branch `codex/verified-refresh-dec31` depends on [#106](https://github.com/nav-tej/meta-smb-gtm/pull/106).
Retarget to integration after #106 lands. Never ship this in isolation from #106.
[Release context](CODEX_HANDOFF_DEC31.md) and [rollout instructions](NAV_GO_LIVE.md).

## Why the switch stays separate

The #105 version could finish a billable run before its workspace save. It could also
continue after the seller paused checks during a crawl. This change keeps the existing
default-off switches. No hosted operations are required for local verification.

- Check for an unpaused schedule before scanning. Use server snapshots for scheduled
  comparisons. Check that the save acknowledged every site and still says unpaused.
  Re-read the workspace and confirm a selected site still overlaps the scan.
- Require explicit live availability, a paid plan at preflight and at the actual
  reservation, and an operation for the expected account. Each account gets its own
  64-character cron throttle key. An error or unavailable meter stops generation.
- Verify the workspace version and successful write before completing a run. Refund
  the seller on a rejected or oversized save, unusable output or cache hit. The
  provider spend and seller quota are accounted for separately.
- Keep both weeks of server-observed changes, with dates. Use the prior scheduled row
  captured before it is replaced, plus the current check. A quiet or failed week two
  does not erase week one from that refresh. Ignore client-provided checks, unrelated
  sites, private snapshot pages and partial-crawl removals. A date is when we checked.
- Send only current linked result measurements. Each experiment needs a new post or
  result in its own campaign, or a changed site from the supplied checks. Its angle
  must match the structure. Derive the reason from the cited event so invented wins
  in a model's explanation cannot become saved advice. No reuse of another line's
  metadata when the same wording appears twice.

## Local checks

With demo mode, no live keys and local PGlite, run `python -m pytest -q` on
`tests/test_{growth_memory_refresh,biweekly_deltas,auto_watchlist,auto_watchlist_e2e,competitor_lines,growth_memory,growth_memory_p1_wiring,weekly_plan_email,usage_meter}.py`
in a shell that expands braces. All 170 passed on the combined worktree.
`python scripts/paid_refresh_mutations.py "$PWD"` made a temporary copy with
network access denied and caught all 28 deliberate regressions. Use the PR for the
exact head and preview results.

## Limits to verify before rollout

- The watchlist table retains one check per site. An intervening manual check or extra
  skipped weeks can overwrite the older change. The refresh cannot recover it.
- The final schedule acknowledgement and quota reservation are separate calls. A pause
  in that interval can race the reservation. A strict guarantee would require checking
  consent in the same database transaction. Likewise a database outage after a
  successful save can delay quota settlement.
- Scheduled site checks and paid model refresh eligibility have separate scopes.
  Reconcile the removal and retention behavior recorded in AGENTS.md. Verify permissions
  and the approved rollout independently. No migration, flag, email or paid call is
  part of this branch.
