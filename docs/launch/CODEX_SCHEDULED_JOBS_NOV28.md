# Scheduled jobs and digest readiness — November 28, 2026

**Releasable follow-up complete locally.** Integration04827f8 merged; default404/off and composable --cron/--watchlist modes passed1025 tests (PGlite enabled, no skips), audits27/27 and20/20, contracts8/8 and503-restoration mutations3/3 caught. Initial browser timeouts passed isolated and in the unchanged full rerun; history retained below. No hosted/env changes.

**Complete locally.** Implementation8144adf on codex/scheduled-jobs-nov28: full gate1008 passed (PGlite enabled, no skips), account audit27/27, browser audit20/20, Node contracts8/8 and all4 mutation checks caught. Nav's individually approved go-live steps are below and in RELEASE.md. No email, hosted service call, deployment or env setting/file change was performed.

## Resume checkpoint

- Claude coordinates. Base0fbae41, isolated worktree /Users/nav/muse-worktrees/scheduled-jobs, branch codex/scheduled-jobs-nov28. Abuse-controls finished and pushed9ee05a6; its files remain untouched here.
- Read AGENTS, assignment, PLAN/STATUS and current cron/mail/checker code. Claim assigned monitor/digest routes, digest/alerts services, scripts, RELEASE.md, checker tests and new tests. Nav explicitly approved only the authentication guard in reserved intel.py after the scope conflict was identified. No other intel edits authorized.
- Verified: monitor/digest accept forged User-Agent without secret; watchlist refuses missing secret401 after feature flag. Digest lacks postal-address admission; confirmation has no unsubscribe footer. Client supplies reply_to but HTML lacks it. SQL due query excludes last_sent_at newer than6days; exact boundary test to add locally.
- Plan: fail closed503 without secret before feature checks/work, strict bearer401 otherwise; postal guard for every owned send path; fixture-only offline preview; checker plain GET guards with ordinary User-Agent/no Authorization, no redirects; Nav go-live steps. New behavior needs updates to legacy unsafe assertions and fictional postal fixtures. No real mail or hosted calls permitted.
- Current state: no runtime edits/tests yet; no processes active. Next: implement, run targeted tests and User-Agent mutation, gate with BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite, audits and8contracts; commit/push checkpoints. No env files/settings changes, deploys or secrets in output.


## Implementation checkpoint — November 28, 2026 (PT)

- All3 cron guards now return503 with exact "Scheduled jobs are off until the cron secret is set." when the configured secret is blank/whitespace, before hydration, claims, feature checks or work. With a secret, exact bearer bytes are compared using hmac.compare_digest; missing/wrong/malformed bearer returns401 even with a forged vercel-cron User-Agent. Watchlist flag-off is404 only after valid bearer. intel.py changes are limited to Nav-approved guard plus unused os import removal; no runner body edits.
- Digest availability, direct confirmation and operator alerts refuse missing postal address with a constant logged reason. Rendered confirmation, weekly and pause emails show postal address and reply-to; all have signed unsubscribe links. Confirmation now includes List-Unsubscribe headers and an unsubscribe footer. Delivery client already sends configured reply_to. No provider request was made.
- scripts/digest_dry_run.py reads scripts/fixtures/digest_subscribers.json only, constructs fictional Settings directly (no get_settings/env loading), uses in-memory snapshots and fixture crawl entries, blocks socket/DNS and email.send, and writes6 HTML +6 text previews plus manifest. Rendered to /tmp/codex-scheduled-digest-preview with sent0; .invalid links are deliberately local-test fixtures. tests/test_scheduled_jobs.py follows all6 signed unsubscribe links through the mocked local application (303), verifies reply-to/postal in HTML/text, and asserts no img/tracking pixels. Provider-side tracking cannot be inferred from HTML and remains Nav's review step.
- Existing SQL has last_sent_at < now()-6days: immediately after marking, one second before6days, and exactly6days are not due;6days+1second is due, unsubscribed is never due. New tests/digest_schedule_sql.mjs proves this with local PGlite; Python snapshot reuse is tested before/exactly6days. No SQL migration changed or applied. This proves serial repetition, not a distributed worker lease.
- Release checker adds monitor_cron and digest_cron, ordinary unauthenticated GET, strict401.200, redirects,403/404 and all5xx fail. Explicit Muse-Release-Check/1.0 in HTTP/curl; curl disables default config, clears Authorization, and does not follow redirects. No bearer/User-Agent privilege probe exists; tests inspect both transport paths. Both --watchlist modes now require401 and cannot infer feature state anonymously. Missing CRON_SECRET correctly fails release checks with503; Nav must configure it for a green release.
- Targeted command: DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite /Users/nav/meta-smb-gtm/.venv/bin/pytest tests/test_scheduled_jobs.py tests/test_digest_email.py tests/test_digest_rules.py tests/test_monitor.py tests/test_auto_watchlist.py tests/test_release_check.py -q: **122 passed**. Initial121 pass/1 fail was a missing monkeypatch fixture parameter in the updated feature-off test; corrected. Legacy tests now assert required503 instead of the bypass and use fictional postal addresses. Ruff/diff clean;366 files formatted.
- Mutations **4/4 caught and restored**: restore base User-Agent fallback in monitor, restore it in digest (test_forged_cron_agent_without_secret_never_runs_job fails); remove postal refusal (test_missing_postal_address_refuses_mail_before_any_work fails); accept cron200 (test_scheduled_job_checks_reject_success_redirect_or_server_error fails). Local evidence /tmp/codex-scheduled-mutations.json. No mutant remains.
- Next: full make check with BILLING_PGLITE_DIR set, log /tmp/codex-scheduled-gate.log, exec session87053; both standalone audits and8Node contracts. Scope held, no deployment/service/env changes, no email or hosted calls. RELEASE.md contains individually approved Nav go-live steps and corrects the superseded production-branch plan using AGENTS.md (main deploys production).

## What sending needs (code and recorded status)

| Requirement | Source / status |
| --- | --- |
| RESEND_API_KEY and EMAIL_FROM | clients/email.py enabled() checks nonblank values, no domain API verification. Default EMAIL_FROM is Muse Growth Studio <digest@nplusalpha.com>. Brief reports no production Resend key; not inspected remotely. Nav verifies sender domain/DNS in Resend. |
| EMAIL_TOKEN_SECRET | Signs confirm/unsubscribe URLs in digest_email._sign. BILLING.md Nov9 ~14:20 records it set historically; preserve/verify privately, do not rotate casually or old links break. No value read or logged. |
| EMAIL_POSTAL_ADDRESS | New postal_address_ready plus alerts guard require nonblank. Code cannot validate whether an address is real; Nav supplies real business mailing address. Preview address is fictional and never deployment-ready. |
| EMAIL_REPLY_TO | Delivery client sets reply_to; default help@nplusalpha.com. New HTML footer and text expose it for review. Nav checks inbox reachability; not tested remotely. |
| CRON_SECRET | Mandatory for all scheduled-job routes; confirmation rendering/sending is not itself scheduled. Correct bearer runs a mocked job once; User-Agent never authorizes. No production bearer probe permitted in the checker. Each checked preview/production target needs a nonblank cron secret for401; preview email can stay disabled without a Resend key. |
| Supabase configuration / digest_subscribers migration / muse-state | available() requires configured database credentials; runtime requires muse_digest_* service-only RPCs and snapshot storage. BILLING.md Nov9 ~14:20 records digest_subscribers + durable_state applied. This is historical evidence only; Nav verifies current hosted status and separately approves anything missing. Existing SQL plus new boundary test passes on disposable PGlite, no new migration needed. |
| Canonical HTTPS APP_URL | Used in confirm, unsubscribe and product links. Nav verifies correct production origin. Dry-run deliberately uses muse-dry-run.invalid without inspecting actual configured value. |

## Nav's go-live steps

The committed vercel.json schedules monitor Monday14:00 UTC, digest Monday15:00 UTC, and watchlist daily13:00 UTC (its feature remains separately gated). These are repository schedules, not a hosted configuration check.

Each step needs Nav's explicit approval; this report authorizes none of them. Full order/details: [RELEASE.md](RELEASE.md#navs-digest-go-live-steps--separate-approval-for-every-action).

1. Verify EMAIL_FROM domain/DNS in Resend; confirm monitored EMAIL_REPLY_TO and review/disable undisclosed provider tracking.
2. Verify recorded digest_subscribers/service-role grants and muse-state migration status; approve any missing migration separately.
3. Add/review Resend key and stable email-token secret privately, correct From/Reply-To and canonical APP_URL; preserve existing token secret where possible.
4. Add the real EMAIL_POSTAL_ADDRESS. Stage configuration for guarded code or release the guards first with mail disabled; do not activate email on the old User-Agent fallback code.
5. Add strong nonblank CRON_SECRET privately and verify scheduler credential delivery through Nav's approved scheduler path, never a checker bearer probe.
6. Approve/release the exact tested SHA through AGENTS.md's current main policy. Keep watchlist automatic checks off until separately approved; adding mail config/releasing can immediately enable signup and scheduled sends.
7. Approve/run the ordinary unauthenticated checker; require401 for all scheduled routes, no200/5xx, and sanitized release logs. --watchlist no longer establishes feature enablement.
8. Approve one intended scheduler/inbox test with a consenting test subscriber, validate unsubscribe/reply-to/postal/no-repeat, monitor failures and record rollback. No such send or hosted job was performed here.

Known limits: no live inbox/domain/provider tracking verification, no new distributed digest/monitor lease. The6-day rule selects due rows then marks after successful delivery; overlapping authorized workers still need coordination/idempotency review. Resend idempotency is retained, but this assignment does not prove external retention or independent-worker serialization. OPERATIONS.md's historical "optional CRON_SECRET" language is superseded by the mandatory guards here; Claude owns any wider doc reconciliation. No abuse-controls runtime file was touched.


## Gate checkpoint — November 28, 2026 (PT)

- Full command above completed successfully: **1008 passed, 0 failed, 0 skipped**,439.66s; Ruff lint and366-file format check clean. One expected Pillow oversized-image fixture warning. Session87053 finished; log /tmp/codex-scheduled-gate.log. No test selection/exclusion or network email used.
- All8 Node contracts passed: editor_drafts_contract.cjs, account_ui_contract.cjs, today_studio_contract.cjs, muse_shell_resilience.cjs, ui_polish_contract.cjs, shared_get_contract.cjs, creator_journey_smoke.cjs and creator_studio_contract.cjs (last takes src/api/static/creator.js). Commands node tests/<name>; log /tmp/codex-scheduled-contracts.log. All4 mutation failures above verified, sources restored before full gate.
- Commit/push implementation checkpoint now; next executable step: run launch_account_audit.py and launch_browser_audit.py against local mock-backed servers, then final report-only checkpoint. No active test processes at this checkpoint; no hosted call, mail send, deployment or env file/setting change.


## Audit resume checkpoint — November 28, 2026 (PT)

- Implementation checkpoint8144adf committed/pushed to origin/codex/scheduled-jobs-nov28; upstream tracks only that task branch. Working code is the1008-pass gate tree; no further runtime changes planned.
- Both audits running sequentially, exec session34598: DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /usr/bin/python3 tests/launch_account_audit.py --output /tmp/codex-scheduled-account-nov28; same environment tests/launch_browser_audit.py --output /tmp/codex-scheduled-browser-nov28. Logs /tmp/codex-scheduled-account.log and /tmp/codex-scheduled-browser.log. Local mocks only, no emails or hosted targets. Next: collect both totals, record final status/ownership release, push report-only checkpoint. Do not mark done before both finish.


## Final verification and handoff — November 28, 2026 (PT)

- **Full gate:**1008 passed,0 failed,0 skipped,439.66s; one expected Pillow oversized-fixture warning. Exact command: DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite make PY=/Users/nav/meta-smb-gtm/.venv/bin check. Ruff lint/format passed (366 files); all existing SQL suites and new six-day boundary test ran locally. /tmp/codex-scheduled-gate.log, session87053 completed. No changed runtime/test source since this gate; final checkpoint updates this report only.
- **Account audit:**27 passed,0 failed. DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /usr/bin/python3 tests/launch_account_audit.py --output /tmp/codex-scheduled-account-nov28; log /tmp/codex-scheduled-account.log.
- **Browser audit:**20 passed,0 failed. Same environment, /usr/bin/python3 tests/launch_browser_audit.py --output /tmp/codex-scheduled-browser-nov28; log /tmp/codex-scheduled-browser.log. Both used local127.0.0.1 mocked servers; sequential session34598 completed.
- **Contracts:**8/8 passed; exact names and command forms at the gate checkpoint above, /tmp/codex-scheduled-contracts.log. **Mutations:**4/4 rejected; both restored User-Agent fallbacks execute the forbidden mocked job and fail test_forged_cron_agent_without_secret_never_runs_job. Postal refusal removal and checker200 acceptance also fail their named tests. All source files restored before final full gate and audits; /tmp/codex-scheduled-mutations.json. Targeted affected suite122 passed in12.69s.
- **Preview:**6 fictional HTML +6 text files and manifest in /tmp/codex-scheduled-digest-preview; script command python scripts/digest_dry_run.py --output /tmp/codex-scheduled-digest-preview reported sent0. Tests render the same templates and validate all6 signed unsubscribe links through mocked local routes, postal address, reply-to and zero img/tracking pixels. No live inbox/provider tracking/domain verification claim.
- **Scope:** only assigned files plus Nav's explicit approval for the watchlist auth guard in intel.py (and its unused os import). No abuse-controls files, static/legal files, migrations or env files edited. No main/production push, deploy, hosted Supabase/Vercel/Resend call, or actual mail send. Provider/header tests use mocks; no hosted checker target was contacted.
- **Handoff:** Codex releases this scope to Claude. No active test/audit processes remain. Implementation checkpoint8144adf is pushed; this final report-only checkpoint is committed/pushed next. Nav's next executable work is the individually approved go-live sequence above; live settings and any missing hosted migration remain Nav's decision. Outstanding distributed-worker lease and provider-side verification limits are explicitly retained, not certified by offline success.


## Releasable follow-up — November 28, 2026 (PT)

- Merged integration04827f8 with merge commit e1e0c0d and pushed (no rebase/force). Source production metadata and Antigravity changes preserved. No hosted calls or env changes.
- Missing/blank CRON_SECRET now returns404 with the same off message, no hydration/job/claim. With a configured secret, monitor/digest require bearer401 otherwise. Watchlist remains404 while its feature is off; its secret is checked before any enabled runner work.
- Added --cron off|on, default off. Off expects404 from all3. Nav explicitly resolved the watchlist interaction: --cron on --watchlist off expects monitor/digest401 and watchlist404, allowing secret activation without enabling watchlist. With both flags on all3 expect401. No bearer or privileged User-Agent probe; transport safety unchanged.
- Tests cover all4 flag combinations, default CLI behavior, 404/no-work under forged User-Agent, wrong bearer401 and correct once-only mocked jobs, disabled watchlist404 and rejecting200/all5xx in both modes. RELEASE.md updated with Vercel's automatic scheduler bearer after Nav adds CRON_SECRET and --cron on from then on. Older503/off and unconditional401 instructions in historical checkpoints are superseded.
- Next: 503-removal mutations, targeted tests, full gate with BILLING_PGLITE_DIR, both audits and8contracts, commit/push checkpoints. No email sends, hosted calls, env changes, deployments or main/production pushes.


### Follow-up targeted checkpoint

- Affected suites129 passed in15.07s (scheduled routes, checker, monitor, digest and watchlist), with BILLING_PGLITE_DIR set. All3 mutations restoring503 for missing cron secret fail the forged-User-Agent404/no-work test; all sources restored before further verification. Evidence /tmp/codex-scheduled-releasable-mutations.json.
- Ruff lint/format clean (372 files), diff --check clean, contracts8/8 passed on merged source (/tmp/codex-scheduled-jobs-releasable-contracts.log). Waiting for abuse-controls' browser-heavy gate/audits before this branch's full gate, to avoid parallel Chromium contention. No active scheduled-jobs test process; no runtime changes planned before full verification.


### Active follow-up full gate

- Abuse-controls completed its browser-heavy gate and both audits; starting this branch's gate now without parallel browser processes. Exact command: DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite make PY=/Users/nav/meta-smb-gtm/.venv/bin check. Log /tmp/codex-scheduled-releasable-gate.log; exec session67226.
- Source frozen after129 targeted passes,3 caught/restored503 mutations and8/8 contracts. Next: collect full gate and run this branch's own2 audits, then commit/push its releasable checkpoint. No hosted calls or env changes.


### Follow-up full-gate retry checkpoint

- First full gate:1023 passed,2 failed,0 skipped in458.02s. Both failures are browser actionability timeouts: brand-tone summary click (#writingHelp summary) never stable, and seller-memory ignore-budget button never stable. No cron/mode test failed. Do not mark the branch complete on this result.
- Reproducing the2 failing tests alone with unchanged source and BILLING_PGLITE_DIR set, session78834, log /tmp/codex-scheduled-releasable-browser-retry.log. No assertion/timeouts weakened, no tests skipped, no reserved UI edits. Next: inspect retry and local resource/process state, then rerun full gate and both audits. Original failing log /tmp/codex-scheduled-releasable-gate.log retained until retry gate is logged separately.


- Isolated retry **2 passed in12.38s**, unchanged source/settings; session78834 completed. Process inventory showed only the active retry browser family, not a stale test-browser buildup. No cleanup or source workaround applied. Restarting the exact full gate, exec session39174, log /tmp/codex-scheduled-releasable-gate-retry.log, preserving the initial failure log. Still requires a full successful run before completion.


### Releasable successful-gate checkpoint

- Full retry **1025 passed,0 failed,0 skipped**,460.43s with BILLING_PGLITE_DIR set; lint/format clean (372 files), one expected Pillow oversized-fixture warning. Session39174 completed. Command: DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite make PY=/Users/nav/meta-smb-gtm/.venv/bin check. Log /tmp/codex-scheduled-releasable-gate-retry.log. First failure and isolated retry logs retained above; no source/assertion/timeouts changed to obtain success.
- Targeted129 passed;3/3 restoring503 mutations rejected/restored;8/8 contracts passed. Commit/push the implementation checkpoint, then this branch's own local account/browser audits. No active test process, no hosted/env changes, no deployment.


### Releasable follow-up final handoff

- Implementationbe30006 pushed after integration mergee1e0c0d (04827f8); no rebase/force. Successful full gate **1025 passed,0 failed,0 skipped** in460.43s with BILLING_PGLITE_DIR set, lint/format clean (372 files), one expected Pillow oversized-fixture warning. Source unchanged between initial browser timeouts, isolated2-pass retry and full successful retry. Initial failure log remains /tmp/codex-scheduled-releasable-gate.log; successful log /tmp/codex-scheduled-releasable-gate-retry.log, session39174 completed.
- Both standalone audits: account **27/27**, browser **20/20**,0 failures. Commands: DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /usr/bin/python3 tests/launch_account_audit.py --output /tmp/codex-scheduled-releasable-account-nov28; same environment tests/launch_browser_audit.py --output /tmp/codex-scheduled-releasable-browser-nov28. Logs /tmp/codex-scheduled-releasable-account.log and /tmp/codex-scheduled-releasable-browser.log; session57888 completed.
- Contracts **8/8** passed (/tmp/codex-scheduled-jobs-releasable-contracts.log); targeted affected suites **129 passed**. Restoring503 in each of the3 cron routes is rejected by the404/no-work test; all mutations restored before gate/audits (/tmp/codex-scheduled-releasable-mutations.json). No test skipped, force-clicked or weakened to obtain success.
- Default --cron off now passes with all3 routes404 and no job work before Nav sets the secret. --cron on requires monitor/digest401, and composes --watchlist off404 / on401 as Nav explicitly clarified. No privileged User-Agent or bearer added to any checker request. After Nav adds CRON_SECRET, scheduler bearer behavior and --cron on are documented in RELEASE.md; adding secrets or enabling watchlist remains Nav's separate approval, not this task.
- Codex releases the scheduled follow-up scope to Claude, to merge first. Both branches are independently fully gated; coordinator checks the combined integration before any release. Retain this branch's cron-mode instructions and abuse-controls' DB rollout section in RELEASE.md. No active tests/audits remain, no hosted call/email send/env file or setting change/deploy/main or production push occurred. Final checkpoint changes this report only; runtime/test source remains the successful-gate tree.
