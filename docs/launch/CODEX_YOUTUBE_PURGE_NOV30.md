# YouTube purge — Codex, November 30

## Resume checkpoint
- Assigned to Codex by Nav; isolated branch codex/youtube-purge-nov30 from 72e3503. Main checkout and other agents preserved.
- Scope: SQL + rollback, purge service/route and minimal registration/schedule wiring, channel read expiry, privacy sentence, runbook, release checker and tests. SQL/PGlite delegated to Linnaeus; runtime and integration owned by coordinator.
- Read AGENTS, HANDOFF_NOV30, PLAN, STATUS, both task briefs and prior YouTube report. No hosted service calls, credentials read, migration applied or deployment.
- Current Vercel documentation: https://vercel.com/docs/schedules/cron-jobs/usage-and-pricing permits 100 jobs, daily minimum, hourly precision on Hobby. New fourth daily cron fits.
- Decision: no workspace version bump; preserve_channel strips submitted server-owned channel fields and prune_workspace drops expired snapshots. Tests will prove stale save cannot resurrect deleted data.
- Next: implement fail-closed lease and count-only purge, local SQL and route tests; then four mutations, full gate, audits and contracts. No verified test counts yet.

## Implementation checkpoint — November 30
- Purge route/service implemented, count-only output, 29-day cutoff, max20 batches of500 under240sec/300sec lease. No fallback on missing RPC. Minimal route registration and fourth cron wiring are included to make the requested route executable.
- SQL worker completed: local PGlite8/8, permissions/retention/isolation/bounds/lease/rollback. Concurrency tests queue overlapping calls on PGlite and inspect LockRows; independent database-session contention is not tested.
- Targeted runtime/channel/checker tests103 passed; legal tests passed in earlier76-test run. Actual accounts.save_workspace test proves purged data is not restored by stale version-preserving save.
- Mutations4/4 caught/restored: runtime cutoff31 and skipped secret (exit1); SQL entire content_sources deletion and authenticated grant (exit1, in-memory SQL mutation). Logs /tmp/youtube-purge-mutations-runtime.json and /tmp/youtube-purge-sql-mutation-*.log.
- Node contracts8/8 passed (/tmp/youtube-purge-contracts.log). Browser audits running session82837, local fixture servers only. Full gate starts next with local PGlite enabled. No hosted calls or deployment.

## Verification checkpoint — November 30
- Both audits completed: account27/27 and guest20/20 (session82837, /tmp/youtube-purge-account/report.json and /tmp/youtube-purge-guest/report.json). Eight contracts passed.
- Full gate running session68145, /tmp/youtube-purge-gate.log, collected1173 tests, local PGlite enabled. Small log-only correction after launch: missing RPC now returns immediately after its one warning, avoiding repeated INFO logs; focused5/5 passed with INFO capture. Remaining full gate evidence pending.
- No version bump: SQL preserves version/updated_at; generic workspace save strips client channel metadata and reuses only current server snapshot. Expired snapshot cannot be resurrected even if another request loaded it before the purge because prune_workspace checks its timestamp.
- Read and purge cutoff29days; actual daily deletion depends on successful cron execution and bounded backlog. Runbook explicitly requires monitoring/retry before30days. New sentence describes daily cleanup rather than promising an unconditional time guarantee.
- Tests4/4 mutations caught; SQL lock planning/queued overlap is local PGlite evidence, not a claim of multi-session PostgreSQL contention coverage.
