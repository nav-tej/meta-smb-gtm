# Codex brief: scheduled jobs fail closed, and digest email is ready to switch on (Nov 28)

Coordinator: Claude. Report: `docs/launch/CODEX_SCHEDULED_JOBS_NOV28.md`.
Base: `origin/claude/ux-gap-ad-loop-nov17` (the commit that adds this brief, or later). Your
abuse-controls branch may not be merged yet; this task touches none of its files.
Branch: `codex/scheduled-jobs-nov28`. Worktree: `/Users/nav/muse-worktrees/scheduled-jobs`
(never `/tmp`). Commit and push at every checkpoint. Never push to `main` (it deploys
production) or `production`, never deploy. Read AGENTS.md first.

## Why (Claude, Nov 28)

`vercel.json` runs three crons: `/api/v1/monitor/run`, `/api/v1/digest/send` and
`/api/v1/watchlist/run`. Production has no `CRON_SECRET`. Without it:
- `cron_check` in `src/api/monitor.py` falls back to `User-Agent` starting with `vercel-cron`;
- so does `weekly_send` in `src/api/digest_email.py`;
- anyone can send that header.

Today the digest is inert, because production has no `RESEND_API_KEY`, and the monitor has a
cooldown. The day Nav turns on email, a forged header starts the weekly run.

## Part 1: fail closed

- **With no `CRON_SECRET` configured,** every scheduled-job route answers 503 ("Scheduled jobs
  are off until the cron secret is set.") and does no work.
- **With one configured,** only `Authorization: Bearer <secret>` runs the job (compare with
  `hmac.compare_digest`); anything else gets 401.
- **Remove the `User-Agent` fallbacks.** Check that `/watchlist/run` follows the same rule.
- **Tests (TestClient, jobs mocked):**
  - a forged `vercel-cron` User-Agent with no secret gets 503 and the job never runs;
  - a wrong bearer gets 401;
  - the right bearer runs the job once.

  Add one mutation check: put the User-Agent fallback back, and a test fails.

## Part 2: digest email ready to switch on

1. **List exactly what sending needs,** from the code:
   - `RESEND_API_KEY`;
   - a domain verified in Resend for `EMAIL_FROM`;
   - `EMAIL_TOKEN_SECRET`;
   - `EMAIL_POSTAL_ADDRESS`;
   - `CRON_SECRET`;
   - the `digest_subscribers` migration status.
2. **Commercial email needs a physical postal address.** If `EMAIL_POSTAL_ADDRESS` is empty,
   sending must refuse with a logged reason, never send without it. Test it.
3. **Add `scripts/digest_dry_run.py`.** It renders the weekly digest and the confirmation email
   for fixture subscribers into local HTML files and sends nothing. No network: crawls come from
   fixtures. Check each email has:
   - a working unsubscribe link;
   - the postal address;
   - the reply-to;
   - no tracking pixels the policy doesn't mention.
4. **Confirm the 6-day no-repeat rule with a test** if none exists. Use local PGlite for any SQL.

## Part 3: release check

Add checks for `/api/v1/monitor/run` and `/api/v1/digest/send`:
- a plain GET with no secret and an ordinary User-Agent;
- never 200, never 5xx.

Never send a `vercel-cron` User-Agent or a bearer to a hosted target from the checker. On an
older deployment that would run the job.

## Part 4: Nav's steps

In `docs/launch/RELEASE.md`, list the steps to turn on digest email, in order, each needing Nav's
approval: verify the domain, add the keys, add the postal address, add `CRON_SECRET`, release,
run the checker. Never set any of these yourself.

## Scope

- **Yours:**
  - `src/api/monitor.py`, `src/api/digest_email.py`;
  - `src/services/digest_email.py`, `src/services/alerts.py`;
  - `scripts/`, `docs/launch/RELEASE.md`, `tests/test_release_check.py`;
  - new tests.
- **Not yours:**
  - your abuse-controls files: `accounts.py`, `usage_meter.py`, `scan_guard.py`, `credits.py`,
    `demo.py`;
  - Claude's: `src/api/static/`, AGENTS.md, `intel.py`, `main.py`, `onboarding.py`,
    `outcomes.py`;
  - Antigravity's: `src/api/static/legal/`.

## Gate

The full gate (`BILLING_PGLITE_DIR` set), both audits and all 8 Node contracts. No email sends,
no hosted Supabase, Vercel or Resend calls, no env changes, no deploys, no secrets in output.
