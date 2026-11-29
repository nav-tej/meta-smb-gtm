# Digest claims, monitor lease and owner media deduplication

## Resume — November 28, 2026 (PT)

- Claude coordinates. Read AGENTS, PLAN/STATUS and codex-job-leases-nov28.md. Base d97d157; branch codex/job-leases-nov28, worktree /Users/nav/muse-worktrees/job-leases. No existing diffs; prior branches merged by Claude.
- Part1 first: service-role-only atomic subscriber claims, expiry, fenced renewal/settlement, stable delivery key across retry, monitor run lease; migration/rollback local PGlite only. Mail-off must never call new RPC; missing claim RPC must send no subscriber email, log a constant reason, alert once and return200/skipped. Missing monitor RPC retains legacy behavior; actual store outages should not start unleased work.
- Current adapter erases missing-RPC identity, so add only a typed missing-function signal for PostgREST PGRST202 (no raw body leakage). Current digest snapshot/pause and six-day behavior must remain. Leases do not replace external email idempotency after an ambiguous network outcome; stable per-delivery keys will be retained across expired/failed claims.
- Scope: digest service/route, monitor route, new lease service, narrow client error signal, new migration/rollback/tests, RELEASE.md and this report. Part2 later: media_store and only store_creatives block in creative.py; never static, legal, seller_memory, intel/main/onboarding/outcomes or other creative code. Byte-budget remains a proposal, no SQL/bucket/env changes for dedupe.
- No hosted calls, env changes, real emails, deployment or main/production pushes. Tests use local PGlite and fake mail/storage/crawls. Next: implement Part1 and tests/mutations, checkpoint/gate, then Part2 and final full gate/audits/8contracts. No processes active yet.


## Part 1 implementation checkpoint

- New migration/rollback digest_send_lease.sql: service-role-only subscriber row claims (FOR UPDATE SKIP LOCKED),600s leases, fenced renewal/settlement, stable delivery UUID across failed/expired/unrecorded attempts, DB pause-notified state,6-day spacing after successful normal or pause mail. Monitor singleton job lease300s with fenced release and240s route deadline. Existing due/mark functions remain byte-for-byte unchanged and rollback preserves delivery history. **Not applied:** digest_send_lease.sql (plus earlier not-applied migrations in AGENTS). No hosted SQL/environment changes.
- Python claims before crawl/send; missing/unavailable claim store returns200 sent0/skipped with one constant log reason and one alerts.alert invocation, without subscriber delivery. Mail-off skips claim RPC entirely. Removed redundant digest monitor hydration so the off/missing paths do no unrelated store work. Monitor recognizes typed missing-function fallback, treats real store errors as skip200, rejects overlapping active leases, and releases its own token in finally. Typed adapter signal handles PGRST202 only, never exposes upstream body; unrelated errors retain existing handling.
- Part1 targeted command: DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite pytest tests/test_job_leases.py tests/test_digest_email.py tests/test_digest_rules.py tests/test_monitor.py tests/test_scheduled_jobs.py -q: **75 passed in9.12s**. Ruff lint/format clean (382 files). SQL runner7 checks passed; Python jobs use a JSON-line RPC bridge to the same local PGlite, with fake send/crawls.
- Concurrency evidence is bounded honestly: PGlite provides one SQL session, so tests run overlapping Python jobs plus inspect the actual PostgreSQL EXPLAIN plan for a LockRows node. This detects removal of FOR UPDATE SKIP LOCKED while functional tests verify live-claim exclusion, expiry, stale-owner fencing and retry. Independent hosted multi-session stress was neither allowed nor run.
- Stable external idempotency keys are retained after ambiguous send/mark outcomes; claims prevent active-owner overlap. No live Resend behavior/retention or inbox delivery was verified. This does not claim an atomic transaction across PostgreSQL and an external email provider. Apply/release before keys, and disable mail before rollback; RELEASE.md records it.
- Existing template/rule fakes now speak the new claim protocol; actual delivery semantics are separately tested on PGlite. Part2 untouched. Next: required Part1 mutations, full make check with PGlite, commit/push checkpoint, then Part2. No active processes; all prior targeted sessions completed.


## Part 1 mutation / gate checkpoint

- Required mutations3/3 caught and restored: remove FOR UPDATE SKIP LOCKED (concurrent-job test rejects missing LockRows plan), mark sent before send (failed-send retry test fails), remove missing-RPC guard (200/no-5xx test fails). /tmp/codex-job-leases-part1-mutations.json. Initial harness invocation lacked BILLING_PGLITE_DIR and skipped the selected SQL test; it was rejected as invalid evidence and rerun with the path explicitly set. No skipped/timeout result counted as a caught mutation.
- Restored targeted suite **75 passed in7.30s**, lint/format clean382 files. Starting full gate with local PGlite, log /tmp/codex-job-leases-part1-gate.log. Part2 source remains untouched. Next: collect gate, commit/push Part1, then owner/hash dedupe and its mutation, final gate/audits/8contracts. No hosted calls, env changes or actual mail.


- Added a regression for stale legacy pause snapshots: it failed (expected a new pause after a later successful regular digest, got0). SQL state must be authoritative, so removed file-based pause decisions/writes; pause_notified changes atomically with claim settlement. Legacy template fakes now retain that DB-protocol flag. Interrupted the superseded full gate (not counted as a pass), fixing this before the Part1 checkpoint. New regression and full gate will be rerun. No Part2 edits yet.


## Part 1 final-source checkpoint

- Stale-pause regression fixed by making the claimed SQL pause_notified field authoritative; subscriber pause snapshots are no longer read/written. Shop snapshot caching stays unchanged. Targeted suite76 passed in9.07s. All3 mutations rerun after this fix and caught/restored. Lint/format clean382 files.
- Superseded gate intentionally interrupted after558 passing tests in268.96s; not a completed gate. Fresh full gate now runs in session47393 with BILLING_PGLITE_DIR, /tmp/codex-job-leases-part1-final-gate.log (1078 collected). No Part2 edits. Next: collect full gate, commit/push Part1, then media dedupe.

## Not applied / Nav's steps

- **Not applied:** supabase/migrations/digest_send_lease.sql. New claim/monitor RPCs and columns exist only in disposable local PGlite here. Earlier unapplied migration status remains as AGENTS.md records it.
- Keep digest keys disabled until Nav approves/applies this migration, releases the claim-aware code and ensures old sender jobs have stopped. Mail-off needs no new RPC; premature fully configured mail with missing RPC safely skips200 and alerts once. Monitor missing/unconfigured DB retains legacy behavior; no distributed monitor lease exists until migration.
- Before an approved rollback, disable mail/stop jobs and reconcile uncertain deliveries: rollback drops pending claims/delivery UUIDs while preserving recorded last_sent_at and old due/mark functions. Do not treat rollback/reapply as a delivery reset.
- Part2 byte budget remains a proposal (50MiB/owner,1GiB/project, plus existing5MiB/object), requiring new SQL and Nav's approval. No budget migration or bucket setting is changed by this assignment.


## Part 1 verified checkpoint

- Final-source full gate passed: `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite make PY=/Users/nav/meta-smb-gtm/.venv/bin check`: lint/format clean, **1078 passed in482.53s**, one existing Pillow image-size warning. Session47393 finished0; log /tmp/codex-job-leases-part1-final-gate.log. Required Part1 mutations3/3 caught/restored.
- All8 offline Node contracts passed (editor_drafts_contract, account_ui_contract, today_studio_contract, muse_shell_resilience, ui_polish_contract, shared_get_contract, creator_journey_smoke, creator_studio_contract with creator.js argument); log /tmp/codex-job-leases-node-contracts.log.
- Part2 source still untouched. Committing/pushing this Part1 checkpoint now; next executable step is owner/content-hash storage reuse, focused tests and replay mutation, then final gate and both audits. No processes active.


## Part 2 implementation checkpoint

- Part1 committed/pushed as4b77be6. New images now use owner/SHA256(bytes).extension; a read verifies identical bytes before reusing the URL. Immutable create (no upsert) plus read-back handles concurrent creators and ambiguous acknowledgements. An existing different object is never overwritten. Storage failures preserve inline delivery and clear any earlier owner's asset reference. Legacy32-hex assets remain readable alongside64-hex hashes; no existing objects are deleted/backfilled. Only the permitted comment in creative.py changed; call/owner scope remains.
- Offline tests cover same-owner cached replay (zero additional PUTs), separate owner objects, changed bytes/new upload, simultaneous misses (one stored object; two create attempts allowed), lost acknowledgement, content mismatch, failure fallback and legacy reads. Focused media suite22 passed in0.40s; lint clean. Required hash-check mutation caught: skipping the first existence read makes replay test fail; source restored. Log /tmp/codex-job-leases-media-mutation.log.
- Byte budget remains proposal only; reuse performs an object read, not a new upload, and does not retrofit historical random-name duplicates. No SQL/bucket/env changes or hosted storage calls. Next: final full gate with PGlite, both standalone audits, rerun8contracts, commit/push completed checkpoint.

- Final gate active in session32737, log /tmp/codex-job-leases-final-gate.log;1086 collected, lint/format clean383 files. Final-source Node contracts8/8 passed, log /tmp/codex-job-leases-final-node-contracts.log. Audits will run serially after the full gate to avoid concurrent browser load.


## Part 2 verified checkpoint

- Final-source full gate passed: `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite make PY=/Users/nav/meta-smb-gtm/.venv/bin check`: lint/format clean383 files; **1086 passed in488.01s**, one existing Pillow image-size warning; no skipped tests. Session32737 completed0; /tmp/codex-job-leases-final-gate.log.
- All8 final-source Node contracts passed. All4 required mutations caught and restored (three lease/send/off-state mutations plus media replay mutation). No runtime edits after gate start.
- Commit/push media checkpoint, then run both audits serially. Commands: `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /usr/bin/python3 tests/launch_account_audit.py --output /tmp/codex-job-leases-account-nov28` and corresponding `tests/launch_browser_audit.py --output /tmp/codex-job-leases-browser-nov28`. Both use frozen local static files and fixture APIs, not hosted services. No processes active before audit launch.

- Media checkpoint committed/pushed as589eb29 (origin branch matched). Serial audits active in session44477. Logs: /tmp/codex-job-leases-account-audit.log then /tmp/codex-job-leases-browser-audit.log; next executable step: collect both reports, record final results and commit/push this report.


## Completed — November 28, 2026 (PT)

- Implementations committed/pushed:4b77be6 (digest claims/monitor lease) and589eb29 (owner/content-hash media). Final source: full gate **1086 passed**, lint/format clean; local PGlite enabled, no skips. Eight Node contracts **8/8 passed**. Required mutation checks **4/4 caught**, each selected test actually failed, then source restored.
- Both audits completed0 in session44477 against589eb29: account **27 passed,0 failed**, browser **20 passed,0 failed**. Evidence: /tmp/codex-job-leases-account-nov28/report.json and /tmp/codex-job-leases-browser-nov28/report.json; screenshots/requests beside them. Full gate /tmp/codex-job-leases-final-gate.log; contracts /tmp/codex-job-leases-final-node-contracts.log; mutations /tmp/codex-job-leases-part1-mutations.json and /tmp/codex-job-leases-media-mutation.log.
- Verified SQL7 checks include role isolation, actual LockRows plan and overlapping Python jobs, failure/expiry retry fencing, six-day success spacing, pause state, monitor exclusion and rollback preservation. PGlite remains a single-session local test, not independent hosted multi-session stress. Provider idempotency/delivery was not tested live; stable keys cover ambiguous retry identity but cannot create a cross-provider transaction.
- **Not applied:** digest_send_lease.sql. Nav must approve/apply it and ensure old sender jobs have stopped before enabling mail keys. RELEASE.md includes this order and rollback requirements. Before rollback, disable mail/stop jobs and reconcile uncertain deliveries. Until migration, configured mail skips200 with the constant reason/operator alert; monitor retains its specified legacy fallback.
- Image storage uses immutable owner/hash paths and avoids repeat uploads for the same owner. Historical random-name objects stay readable and are not automatically removed. Byte budget remains proposed only:50MiB/owner and1GiB/project alongside existing5MiB/object; any enforcement needs new SQL and Nav's approval.
- No hosted Supabase/Vercel/Resend/Stripe calls, real email, env/bucket changes, deployments, main/production pushes or reserved-file edits. Only authorized branch was pushed. No active sessions remain; no required work remains. Claude coordinates integration; this worktree's assignment is complete.
