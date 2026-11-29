# Release runbook

> Nov 28 (Claude, at merge): `scripts/release_check.py` passed 9/9 against production
> (`3fb9707`, with `--logs`) and 8/8 against its protected preview (historical checker count) (`--transport vercel`).

For the coordinator. Commands below are release instructions, not authorization to run them.
Use [AGENTS.md — Production and releases](../../AGENTS.md) and
[the Nov 26 assignment](codex-release-check-nov26.md) as the release policy.

## Nav's digest go-live steps — separate approval for every action

These are instructions for Nav/Claude, not actions authorized for the scheduled-jobs assignment.
Production tracks **main** (AGENTS.md is authoritative); the historical production-branch switch
plan is dropped. This assignment never pushes main/production or deploys.

1. **Nav approval: verify the sender domain in Resend.** For the configured EMAIL_FROM (default
   Muse Growth Studio <digest@nplusalpha.com>), verify its domain and required DNS records. Confirm
   EMAIL_REPLY_TO (default help@nplusalpha.com) reaches a monitored inbox. Review provider-side
   open/click tracking and keep it disabled unless the privacy policy explicitly covers it;
   generated previews contain no tracking pixels, but provider injection was not inspected. Verification was not
   performed by Codex and a configured string alone does not prove verification.
2. **Nav approval: verify database prerequisites.** docs/launch/BILLING.md records that
   digest_subscribers.sql and the private muse-state bucket migration were applied previously.
   This is historical evidence, not a new hosted check. Nav must verify table/RPC grants, existing
   subscriber data and snapshot storage before activation; approve any missing migration separately.
   Existing SQL is tested on local PGlite. No new SQL migration is needed by this patch.
3. **Nav approval: add/review keys privately.** Set RESEND_API_KEY, EMAIL_FROM and a stable random
   EMAIL_TOKEN_SECRET (at least32 random bytes). Preserve the existing token secret if present:
   rotation invalidates outstanding confirmation and unsubscribe links. Verify existing Supabase
   configuration and canonical HTTPS APP_URL for links; never print/pull secrets into a release log.
4. **Nav approval: add the real EMAIL_POSTAL_ADDRESS.** It must be the business's physical mailing
   address, not the fictional preview address. Missing/blank address now refuses digest and operator
   alert sends with a logged reason. Key enablement can allow confirmation mail immediately on the
   old release, so do not expose the key to the old unauthenticated cron code while awaiting release:
   stage settings for the approved guarded release, or release guards first with mail kept disabled.
5. **Nav approval: add a nonblank CRON_SECRET privately** (at least32 random bytes). Ensure all
   three scheduled paths receive Authorization: Bearer <secret> from the scheduler; this is a
   verification step for Nav, never a credentialed hosted probe from release_check.py. Missing
   secret returns404 with the off message before work. Monitor/digest with a configured secret
   require bearer401 when missing/wrong; disabled watchlist stays404, enabled watchlist requires
   the same secret before work.
   Use an independent nonblank cron secret in each preview/production environment where the
   checker runs with --cron on. A preview without a secret instead uses --cron off.
   Preview needs no Resend key; keep preview email delivery disabled.
6. **Nav approval: release the exact tested SHA** through the current approved main release path
   in AGENTS.md. Re-run full gate with BILLING_PGLITE_DIR, both audits,8contracts, fixture email
   previews and the checker on its protected preview before release. Keep watchlist auto checks off
   unless its separate migration/feature approval has been completed. Config plus deployment can
   enable mail immediately: the next due cron and new signups may send; approval must cover that.
7. **Nav approval: run the uncredentialed release checker** against the exact release and
   production. Default --cron off expects404 from all three scheduled routes; no200 or5xx.
   Once Nav adds CRON_SECRET, Vercel automatically sends Authorization: Bearer <secret> on
   scheduled calls; use --cron on from then on. It expects401 for monitor/digest, and combines
   --watchlist off (404) or --watchlist on (401) for watchlist, as Nav clarified. No secret or
   vercel-cron User-Agent is ever sent by the checker; redirects are not followed. Thus
   --cron on --watchlist off passes without activating automatic watchlist checks.
8. **Nav approval: verify one intended delivery and monitoring** using a consenting fixture/test
   subscriber and the real scheduler after activation. Verify inbox, unsubscribe, reply-to and postal
   footer; no such email or hosted job is authorized here. Record sanitized results and rollback.
   A second serial run within6days must not resend marked subscribers; existing SQL/idempotency
   does not provide a distributed job lease. Review the outstanding concurrency/abuse controls
   before broad rollout or a free-run increase. Missing-key/postal refusal also disables operator
   email alerts, so logs remain essential.

Offline preview (fictional settings only, socket/DNS/send calls blocked):

```sh
/Users/nav/meta-smb-gtm/.venv/bin/python scripts/digest_dry_run.py --output outputs/digest-preview
```

It writes6 HTML and6 text previews plus a manifest, never sends, never reads deployment keys or
loads .env, and crawls fixture data only. Preview links use .invalid and are verified by offline
route tests; they intentionally do not contact a hosted app. No tracking pixels are generated.

## 1. Pick and verify the exact commit

Choose a full commit SHA on `claude/ux-gap-ad-loop-nov17` after integration, including the
release checker. Record it as `RELEASE_SHA`; never substitute a moving branch tip later.
Use a clean detached worktree at that SHA, outside the dirty main Mac checkout:

```sh
RELEASE_SHA='<full tested commit SHA>'
RELEASE_DIR="/Users/nav/muse-worktrees/release-$RELEASE_SHA"
git merge-base --is-ancestor "$RELEASE_SHA" origin/claude/ux-gap-ad-loop-nov17
git worktree add --detach "$RELEASE_DIR" "$RELEASE_SHA"
cd "$RELEASE_DIR"
test "$(git rev-parse HEAD)" = "$RELEASE_SHA"
test -z "$(git status --porcelain)"
```

Stop on any failed command. Run the full gate, both Chromium audits and all eight Node
contracts below on this exact checkout; save commands, exit codes and counts in the release
record. Previous results on another SHA do not qualify. Record skipped tests explicitly.

```sh
DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= make PY=/Users/nav/meta-smb-gtm/.venv/bin check
DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /usr/bin/python3 tests/launch_account_audit.py
DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /usr/bin/python3 tests/launch_browser_audit.py
node tests/editor_drafts_contract.cjs
node tests/account_ui_contract.cjs
node tests/today_studio_contract.cjs
node tests/muse_shell_resilience.cjs
node tests/ui_polish_contract.cjs
node tests/shared_get_contract.cjs
node tests/creator_journey_smoke.cjs
node tests/creator_studio_contract.cjs src/api/static/creator.js
```

Confirm the protected preview belongs to `meta-smb-gtm`, team
`navtejs-6321s-projects`, is READY, and its Git commit is exactly `RELEASE_SHA`. Pin its
immutable deployment URL as `PREVIEW_BASE`, not a moving branch alias. The coordinator runs:

```sh
/Users/nav/meta-smb-gtm/.venv/bin/python scripts/release_check.py \
  --base "$PREVIEW_BASE" --transport vercel --json
```

Require exit 0 and every applicable check PASS. `--skip-oauth` is for local development only,
never a preview or production release gate. A preview OAuth callback mismatch blocks release;
do not waive it to get a green result. Save only the checker's sanitized output.

The checker supports the protected-preview transport. Its per-request command shape is `vercel curl PATH --deployment BASE -- --request METHOD
--include --max-redirs 0 ...` (curl options after `--`, explicit base, no redirect following).
It must parse the response internally, including expected 302/422/401 responses, without
printing raw headers, cookies, OAuth state or code challenges. `--json` above belongs to the
checker, not Vercel. Use existing CLI authentication; do not weaken protection or read/pull
env files to make checks pass. Official syntax: [Vercel curl](https://vercel.com/docs/cli/curl).

## 2. Obtain Nav's approval for this release

Present the full SHA, gate/audit/contract results, preview deployment and checker results,
chosen release path, current production and rollback target. Obtain explicit approval for
**this release, every time**, including the rollback plan. Any change to the release SHA
requires new verification and approval. Migrations, env changes and feature activation are
separate approvals; this runbook does not authorize them.

## 3. Release the approved SHA and verify production

Follow AGENTS.md's current production policy: main tracks production. Nav must explicitly
approve this exact SHA and its rollback before the coordinator advances main. The older
production-branch switch and detached CLI deployment plan is superseded. This document and
this assignment do not authorize any release command.

After the approved release, wait for READY, verify the new deployment belongs to the intended project
and approved SHA, and verify the production alias resolves to it. Then run:

```sh
/Users/nav/meta-smb-gtm/.venv/bin/python scripts/release_check.py \
  --base https://meta-smb-gtm.vercel.app --logs --json
```

Require exit 0, all checks PASS and no 5xx in the requested log window. `--logs` uses
`vercel logs requests -p meta-smb-gtm --scope navtejs-6321s-projects --since 15m
--query 'httpStatus >= 500' --limit 1000 --json`. It follows each summary's
`pagination.next` with `vercel logs requests --next <cursor> --limit 1000 --json` until
`hasMore` is false, up to 10 pages. The cursor preserves the original team, project,
filter and time window; those flags cannot be repeated with `--next`. A filtered empty
summary with `recordsReturned: 0`, `hasMore: false` and no excluded intervals passes.
Missing/repeated cursors, incomplete summaries, excluded intervals, CLI failures or more
than 10 pages fail closed. Never save or print the cursor;
retain only sanitized checker results (failure method/path, no query strings or identities).
An unavailable log check is incomplete verification. If production is protected, use the
same `--transport vercel` option; never disable protection to run the check.

## 4. Roll back on a failed release

Use the approved rollback plan if the new production fails the checker, serves the wrong
commit/assets, breaks sign-in, or causes customer-facing regressions or 5xx errors. Pause
further releases. AGENTS.md's top section records the rollback command for the current
release; it changes with every release. On Nov 28 (production `3fb9707`) it was:

```sh
vercel rollback meta-smb-8k71amikr-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects
```

That target is `6c7da99`, deployment `dpl_DkUMsPbSio6bW7w5hEp2Fa3kukxq`. Before each new
release, record the outgoing production deployment as the new rollback target rather than
reusing an older one. After rollback completes, verify the production alias and
rerun the production checker with `--logs`; the 15-minute window can still contain the
failed release's errors, which must be attributed rather than hidden. Record recovery
separately from a clean log result. Rollback affects production domain auto-assignment;
restoring it via promotion needs Nav's approval. See [Vercel rollback](https://vercel.com/docs/cli/rollback).

## 5. Record the release

The coordinator updates **AGENTS.md and Nav's vault** with timestamp/time zone, full tested
and deployed SHA, Nav's approval, all gate/audit/contract results and evidence paths, preview
URL/ID, production URL/ID, verified branch setting/release path, sanitized post-release
checker/log results, previous production and rollback target, and any rollback or remaining
uncertainty. The documentation worker does not edit either record.

## Evidence boundary for this document

Repository-verified: the assignment, production instructions, Makefile and eight contract
paths above. AGENTS.md records the current production deployment and that `main` is still configured
for production; these are recorded facts, not a fresh hosted inspection. Official CLI syntax was checked against the
linked Vercel documentation. The checker and its Vercel transport are covered by local tests;
every hosted result still requires coordinator verification. Local execution results are in
[the release-check report](CODEX_RELEASE_CHECK_NOV26.md). No release SHA is certified by
this document. This assignment pushed only `codex/release-check-nov26`; no application env
reads, hosted target checks, settings changes or deployment commands were performed.


## Releasable cron modes — November 28 follow-up

A code release with CRON_SECRET absent is safe: cron paths return404 and do no work; use the
checker's default --cron off. After Nav separately approves/adds CRON_SECRET, the scheduler
supplies its Bearer automatically, while the checker remains unauthenticated and uses --cron on.
Watchlist remains separately controlled: --watchlist off expects404, and only --cron on plus
--watchlist on expects401 from watchlist. Never enable watchlist merely to make a checker pass.
Historical503/off and unconditional401 instructions in older report checkpoints are superseded.

## Abuse-controls DB rollout — default off until Nav's approval

`ABUSE_CONTROLS_DB_ENABLED=false` is the code default. Before the new migration, releases keep
in-memory scan/email controls and local-credit fixes and never call muse_reserve_public_work.
Existing begin-operation/provider/save-workspace RPC names and arguments remain compatible.
Each hosted action below requires Nav's approval; this task performs none:

1. Apply supabase/migrations/abuse_controls.sql after review and local PGlite verification.
2. Release the tested code with ABUSE_CONTROLS_DB_ENABLED still false. This also permits a
   code-first release before step1: no new RPC is called while the flag is off.
3. Nav enables ABUSE_CONTROLS_DB_ENABLED=true only after the migration exists.
4. Run the read-only checker and inspect sanitized failures. No secret/bypass cron probe.
5. Only after that, Nav considers SCAN_CACHE_SECONDS=900 and
   SCANS_PER_VISITOR_PER_10_MIN=6. No setting is changed by this assignment.

The flag gates Python's new public-work RPC, not already-applied SQL wrappers on the existing
RPCs. Turning it off does not undo a migration or its provider/workspace caps; SQL rollback
is a separate approved action. Historical instructions saying migration-before-code is
mandatory are superseded by this default-off rollout.


## Digest send claims and monitor lease — not applied

`supabase/migrations/digest_send_lease.sql` is **not applied** by this assignment. It needs
Nav's explicit approval and the existing digest_subscribers migration. Keep mail keys disabled
until this migration and the claim-aware code are both in place and old jobs have stopped.
Apply SQL before Nav adds RESEND_API_KEY/other mail settings; deployment and key activation
remain separate approvals. `digest_send_lease_rollback.sql` removes only lease state/functions,
preserves subscriber last_sent_at and the old due/mark RPCs, and reopens legacy overlap risk:
disable mail and stop jobs before an approved rollback.

Before the migration, incomplete mail settings cause no new RPC calls. Fully configured mail
with missing claims sends no subscriber email, logs DIGEST_SEND_CLAIMS_UNAVAILABLE, attempts
one throttled operator alert and answers200 with sent0/skipped=send_claims_unavailable. There
is no fallback to legacy due/send/mark. Monitor alone retains legacy behavior when its lease
RPC is missing (or its DB is unconfigured); installed-store outages skip work. Once installed,
monitor lease300s bounds its job to240s, and digest claim600s is renewed before each20s send.
Expired/released retries keep a stable provider delivery key; operator/provider verification
is still a separate live approval. Lease/state tests use local PGlite only.
