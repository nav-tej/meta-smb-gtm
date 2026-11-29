# Codex brief: one email per subscriber per week, even when scheduled runs overlap (Nov 28)

Coordinator: Claude. Report: `docs/launch/CODEX_JOB_LEASES_NOV28.md`.
Base: `origin/claude/ux-gap-ad-loop-nov17` at the commit that adds this brief, or later (your
scheduled-jobs and abuse-controls branches are merged). Branch: `codex/job-leases-nov28`.
Worktree: `/Users/nav/muse-worktrees/job-leases` (never `/tmp`). Commit and push at every
checkpoint. Never push to `main` (it deploys production) or `production`, never deploy. No hosted
calls, no env changes, no email sends. Read AGENTS.md first.

## Why

Your abuse-controls report (item 5, and the checklist line "parallel-job/send-lease tests pass
before enabling delivery") and your scheduled-jobs report both note the same gap:
`run_weekly` reads up to 200 due subscribers with `muse_digest_due`, sends, and only then marks
them sent. Two runs that overlap (a slow run, a duplicate scheduler call, a manual retry) read the
same rows and email the same people twice. The 6-day rule only protects runs that happen one
after the other. This must be closed before Nav turns digest email on.

## Part 1: digest send claims

1. **Claim before sending.** Add a migration `supabase/migrations/digest_send_lease.sql` (plus
   `digest_send_lease_rollback.sql`) with an RPC that atomically claims due subscribers for a
   short lease (for example `FOR UPDATE SKIP LOCKED` plus a `claimed_until` column), returns only
   rows this run claimed, and a way to mark each one sent or release it. Your design, with these
   rules:
   - two overlapping runs never claim the same subscriber;
   - a run that dies leaves its claims to expire, and the next run picks them up;
   - marking sent clears the claim; a failed send releases it so a later run can retry, and the
     6-day rule still holds;
   - service_role only, same grant style as `digest_subscribers.sql`.
2. **Release-safe before the migration.** A release must work before and after Nav applies it:
   - with mail not fully set up (no Resend key, token secret or postal address), the run behaves
     exactly as today and never calls the new RPC;
   - with mail set up and the claim RPC missing, the run sends nothing, logs one constant
     reason, sends one operator alert and answers 200 with `"sent": 0` and a `skipped` reason.
     No 5xx (the release check counts every 5xx).
3. **Monitor run lease.** Two overlapping `/api/v1/monitor/run` calls must not both crawl. Use a
   run-level lease (a small `job_leases` table in the same migration is fine). With the RPC
   missing, the monitor behaves as it does today. Keep the watchlist's existing leases.
4. **`RELEASE.md`:** apply `digest_send_lease.sql` (Nav's approval) before Nav adds the mail
   keys. Add it to the "Not applied" list in your report.

## Part 2: don't store the same picture twice

Claude hands you `src/api/creative.py` (only the block that calls `media_store.store_creatives`)
and `src/services/media_store.py` for this part.

- Today a shared cache hit is uploaded again for every signed-in owner, and the same owner
  re-running the same request uploads a second copy.
- Store each object at a path made from the owner and a content hash, check for it before
  uploading, and reuse it. No new SQL and no bucket setting changes.
- Tests: the same owner replaying a cached result uploads nothing new; two owners each get
  their own copy; a changed image uploads again.
- The byte budget from your item 10 stays a proposal in the report (it needs SQL and Nav's
  approval).

## Tests and gate

- **Part 1, on local PGlite only:**
  - two concurrent runs over the same due list send each email once;
  - an expired claim is picked up by the next run;
  - a failed send is retried by a later run and never inside 6 days of a success;
  - rollback restores the old functions;
  - the Python off states: mail off, RPC missing, both answer as above with no 5xx.
- **Mutation checks:**
  - claim without the lock, and the concurrency test fails;
  - mark sent before sending, and the retry test fails;
  - drop the missing-RPC guard, and the "no 5xx" test fails;
  - store without the hash check, and the replay test fails.
- The full gate (`BILLING_PGLITE_DIR` set), both audits and all 8 Node contracts.
- Then tell Nav "done".

## Do not touch

- **Antigravity:**
  - `analytics.js`, `account.js`, `muse-shell.js`;
  - `today.js`, `creator.js`, `first-ad.js`, `digest.js`;
  - `src/services/seller_memory.py` and the legal pages.
- **Claude:**
  - `index.html`, `welcome.*`, `seller-memory.*`, `reco-actions.js`, `workspace-modes.js`;
  - `src/api/intel.py`, `main.py`, `onboarding.py`, `outcomes.py`;
  - `src/services/saved_competitors.py`;
  - the rest of `creative.py`.
