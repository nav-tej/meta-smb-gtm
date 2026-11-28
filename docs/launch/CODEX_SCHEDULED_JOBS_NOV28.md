# Scheduled jobs and digest readiness — November 28, 2026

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
