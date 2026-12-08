# Trial pool and lifecycle emails — December 7

## Start checkpoint
- Branch `codex/trial-pool-emails-dec07`, base `6e91120`, durable worktree `/Users/nav/muse-worktrees/trial-pool-emails-dec07`. Read AGENTS.md, HANDOFF_DEC07.md and the assigned brief. Dec 6 assignments are complete per the coordinator; this new scope is claimed by Codex.
- Faraday owns the pool SQL/runtime/tests; Dalton owns lifecycle service and reusable weekly plan renderer/tests; Schrodinger owns lifecycle SQL/deletion/tests. Coordinator owns config, routes, preview generator, release checker, report and verification. Antigravity's UI/setup_steps/seller_profile scope is untouched.
- No hosted SQL, env/settings changes, deployment, live Muse calls or real email. Both lifecycle emails default off. Test clients are mocked; previews render locally.
- Next: agree RPC interfaces, finish isolated slices, run focused tests/mutations, push each completed part, full gate/audits/contracts, open integration PR.


## Route/config checkpoint
- Added `SETUP_DAILY_POOL_USD=5.0` (finite, nonnegative), `LIFECYCLE_EMAIL_ENABLED=false`, and empty `EMAIL_LINK_SECRET` defaults and `.env.example` documentation. No actual environment values changed.
- New lifecycle API routes are mounted. GET check-in/unsubscribe render only; explicit POSTs write. No-store, no-referrer and restrictive CSP protect signed links. Cron checks the existing bearer-secret rule before the disabled response.
- Added lifecycle/check-in modes to the release checker and local-server assertions. Added route tests for scanner GETs, malformed forms, flag-off and cron auth. Verification awaits service completion.
- Privacy review: current page describes digest subscription emails and names Resend, but does not describe account check-ins/plan packs or saved answers. Proposed sentence for Nav (NOT applied): “We use Resend to send account check-ins and plan emails based on your saved workspace; we store your check-in answers and optional reasons in your account, and every email includes an unsubscribe link.” Legal pages unchanged.
- Supabase changelog and RLS documentation reviewed; no relevant SDK/CLI migration is needed for these existing SQL/RPC patterns. All database verification remains local PGlite.

## Resume after usage interruption
- All three workers stopped on a usage-limit error. Existing edits preserved; no part is claimed complete or tested yet. Lifecycle service and test files are still missing, so the new route import is not runnable until that slice is restored.
- Resume workers in their original disjoint scopes; coordinator finishes previews, runbook and integration. No SQL/env/settings/email actions occurred.

## December 8 resume: applied migration boundary
- Nav confirmed `setup_runs.sql` is applied in production. The updated brief requires a NEW `setup_daily_pool.sql` and rollback, tested on top of the unchanged applied migration. Faraday resumed this conversion; lifecycle scopes are now owned by the coordinator after the interrupted workers stopped.
- Restored lifecycle verification: 56 tests passed (service, renderer, routes, offline preview, PGlite wrapper). Prior account/guest audits completed 27/27 and 20/20; all eight Node contracts passed. No final full-gate claim yet.
- Preview generator rendered 20 fixture files in `outputs/lifecycle-preview`, without loading .env or sending/networking. GET-write mutation caught; remaining mandatory mutations being finalized.
- Next: finish additive migration, verify rollback restores the applied functions, commit/push checkpoints and integrate current origin before final gate. No hosted changes or live calls.

## Part 1 checkpoint — additive migration complete
- `setup_runs.sql` and its rollback are byte-for-byte unchanged from the applied upstream files. New `setup_daily_pool.sql` creates the UTC daily pool and replaces allocation/settlement; the new rollback restores the exact applied function definitions and privileges while preserving setup and provider history.
- Free setup has dedicated lease-bound operation/provider RPCs, preserving attempt limits without debiting the paying-seller pool. Paid reruns remain on the existing paid path. A read-budget response-envelope fix lives only in the new migration.
- Focused setup/runtime suite: **64 passed in 5.08s**. PGlite: **35/35**, including base-then-upgrade, exact rollback/reapply, preserved rows and paid-pool isolation. Both required pool mutations caught: ignored live leases and charging daily cost for failure.
- All lifecycle/config/routes files remain in progress for the next checkpoint. Full gate pending; no completion claim for the overall task.

## Parts 2–4 checkpoint
- Day-3 and Day-7 emails, scanner-safe signed check-in forms, unsubscribe and bounded lease-based delivery are implemented; flag defaults off. Delivery addresses are resolved from verified Auth users. Responses and email bookkeeping never change workspace versions.
- Stable delivery IDs and token issue dates are reused on retry. Unknown delivery results stop automatic retries after 23 hours, before Resend's idempotency window ends; this avoids duplicate sends at the cost of requiring operator review for a stuck delivery.
- Focused lifecycle suite **56 passed**; route/release checker **87 passed**; additive SQL/deletion/setup integration **68 passed**. Lifecycle SQL contract and deletion handling exercised locally. No hosted execution.
- All six requested mutations caught/restored: live leases omitted; failure charged to daily pool; GET saves answer; altered signed payload; lifecycle deletion skipped (pytest driver through account_deletion_sql.mjs); flag-off job side effects.
- Apply order supersedes earlier notes: existing setup_runs is already applied. Approve/apply NEW setup_daily_pool.sql, then lifecycle_emails.sql, then account_deletion.sql. Set EMAIL_LINK_SECRET, then verified Resend domain/key/postal address, then separately approve email flag. None done by this task.
- Core checkpoint ready; merging current integration for final gate/audits next. Optional broad server-copy pass deferred to keep this financial/email change bounded.

## Integration checkpoint
- Integrated current origin `079c539`, preserving Antigravity's setup smoothing/UI work. The only merge conflict was NAV_GO_LIVE's new migration note; retained the applied-migration history and new additive apply order. No owned frontend changes authored here.
- Lifecycle PGlite contract: **101 checks passed**. Deletion omission caught through the pytest driver using account_deletion_sql.mjs; the bridge alone does not execute assertions without its driver. All six mutations now caught.
- Plans URL follows the brief (`/?plans=1`). Current shell exposes the plans button but does not auto-open the dialog from that query; flag this for Antigravity/coordinator before email activation, without editing their reserved static scope.
- Final full gate and fresh audits/contracts on integrated code are next.

## December 8 final verification and handoff
- Full integrated gate: `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite make PY=/Users/nav/meta-smb-gtm/.venv/bin check`: **1401 passed in 682.24s**, lint passed, **515 files** formatted. One expected Pillow decompression-size warning from the oversized-image rejection test; pytest-asyncio also emits its existing unset fixture-loop-scope deprecation notice. Log: `/tmp/trial-pool-full-gate.log`.
- Fresh account browser audit **27 passed, 0 failed**; guest browser audit **20 passed, 0 failed**. All **8 Node contracts passed**. Logs: `/tmp/trial-final-account.log`, `/tmp/trial-final-guest.log`, `/tmp/trial-final-contracts.log`. Test-generated tracked screenshots restored to committed versions, with copies retained under `/tmp/trial-final-generated-screenshots`.
- PGlite **35 daily-pool checks** and **101 lifecycle checks** passed. All six mandatory mutations caught and restored as detailed above. Preview generator produced **20 offline HTML/text files** under `outputs/lifecycle-preview`; no email sent.
- PR: https://github.com/nav-tej/meta-smb-gtm/pull/32 into `claude/ux-gap-ad-loop-nov17`; runtime checkpoint `b04b99c`. Applied `setup_runs.sql` and its rollback remain byte-for-byte unchanged. New SQL is additive and unapplied.
- Implementation complete; ownership released for coordinator review after this documentation checkpoint is pushed. No merge, production deployment, hosted calls, SQL application, environment or flag changes. Lifecycle emails remain disabled.
- Activation follow-ups remain: approve/apply migrations in the documented order; configure delivery/signing only with Nav approval; review proposed privacy wording and wire the reserved frontend plans-query behavior before enabling emails. Optional broad server-copy cleanup was not part of this completed scope.
