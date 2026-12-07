# Nav's go-live steps (Nov 29)

Everything below is built, tested and released, but switched off until you take the hosted step.
Each step is your action or approval. After each one, Claude redeploys (with your OK) and runs
`scripts/release_check.py` against production. Order matters inside each group.

## 1. Billing: cancel button (done Nov 29)

- **Saved:** the live customer portal on Stripe account n Plus Alpha LLC
  (`acct_1UZnY5PxYcxRFPXn`), default configuration `bpc_1UhFAHPxYcxRFPXnY0fxlGtO`. Claude
  saved it in the dashboard after Nav entered the sign-in code. It allows:
  - cancelling at the end of the billing period, with a short survey;
  - updating payment methods;
  - viewing invoices.
- **Unlocks:** "Manage subscription" in the account dialog opens Stripe's portal.
- **Left for Nav:** the portal's Terms and Privacy links and its name ("n Plus Alpha") come
  from the account-wide Business details. They show on every n Plus Alpha Stripe page, not
  just Muse's, so Claude didn't change them.

## 2. Abuse limits shared across servers (before any growth push)

**Dec 3 status:** the SQL is applied (Claude, with Nav's OK, through the Supabase SQL editor;
recorded as migration `20261203230001`). Its always-on parts work now:
- at most 10 live Muse starts per account and 120 overall per hour;
- browsers can no longer write workspaces directly;
- a storage budget of 100 MB and **1,000 workspaces**. Sign-ups past 1,000 can't save a
  workspace until the cap in `bound_workspace_storage()` is raised.

The flag is **still off**. The applied v1 SQL alone would cap scans at 6 sites per network
per 10 minutes, verified sellers included, so the flag waits for v2 (Codex, PR #24).

What v2 changes:
- **Signed-out scans:** 20 sites per network per 10 minutes (was 6).
- **Verified sellers:** their own budget of 30 sites per 10 minutes, taken from the signed-in
  session, never from the request. A six-competitor "Check now" no longer touches the
  network's budget.
- **Both together:** still at most 120 sites an hour across everyone. Email limits are
  unchanged.
- **Workspaces:** room for 10,000 (was 1,000). The 100 MB storage budget is unchanged, so
  large documents can reach it first. Watch both.

1. **Claude (done, released Dec 5 as `2920a48`, PR #26):** the matching code. With the flag off it only
   gives each verified seller their own per-server limit instead of sharing the network's.
2. **You:** run `supabase/migrations/abuse_controls_v2.sql`, then the updated
   `supabase/migrations/account_deletion.sql` (it now also deletes an owner's scan
   reservations), in the Supabase SQL editor.
3. **You:** set `ABUSE_CONTROLS_DB_ENABLED=true` for Production in Vercel. Keep
   `SCANS_PER_VISITOR_PER_10_MIN` at 20; don't lower it to 6.
4. **Claude, with your OK:** redeploy and run the checker, then check that a signed-in
   six-competitor check draws only on the account budget. No paid Muse calls for this.

- **Unlocks:** sign-up, resend and recovery email, plus scans, limited per network, per
  account and overall across every server instance. Today the limits are per instance only.
- **Order matters:** turning the flag on before step 2 makes every verified seller's scan
  fail with "We can't start this website check right now" (the account check isn't there).
- **Rollback:** turn the flag off first (your OK), then run
  `supabase/migrations/abuse_controls_v2_rollback.sql`. It restores the applied v1 functions
  exactly and keeps the reservation history.

## 3. Scheduled jobs: weekly competitor monitor

**Dec 3 status: done.** `digest_send_lease.sql` is applied (migration `20261203230002`), and
`CRON_SECRET` has been live since `102bc05`. `account_deletion.sql` is applied too (migration
`20261203230003`; billing foreign keys are now `on delete set null`).

1. **You:** run `supabase/migrations/digest_send_lease.sql` (claims and run leases).
2. **You:** add `CRON_SECRET` for Production, at least 32 random characters (for example the
   output of `openssl rand -hex 32`).
3. **Claude, with your OK:** redeploy, then run the checker with `--cron on`.

- **Unlocks:** the weekly monitor runs again (it stopped on Nov 28 because the old unprotected
  route was closed), with a lease so overlapping runs can't double up.

## 4. Weekly digest email (after 3)

1. **You:** verify the sending domain in Resend.
2. **You:** add these for Production:
   - `RESEND_API_KEY`;
   - `EMAIL_POSTAL_ADDRESS`, a real mailing address the law requires in marketing email;
   - `EMAIL_FROM`, only if not `digest@nplusalpha.com`.
3. **Claude, with your OK:** redeploy, then send one test digest to your own address and check
   the unsubscribe link, the reply-to and the footer.

- **Unlocks:** the weekly digest email. Each subscriber gets one email per week even if runs
  overlap.

## 5. Automatic weekly watchlist checks (optional, after 3)

1. **You:** run `supabase/migrations/watchlist_checks.sql`.
2. **You:** set `WATCHLIST_AUTO_CHECK_ENABLED=true`.
3. **Claude, with your OK:** redeploy, then run the checker with `--cron on --watchlist on`.

## 6. A 6-digit code in the sign-up email (Dec 3, built, off)

New sign-ups can type the code into the box that's still open, so setup carries on in the same tab.
The link stays in the email as a backup.

**Why the order matters:** a code is guessable where the link's token is not, so codes are only
checked through a guess cap every server shares. Without the cap, every code is refused (fails
closed).

1. **Claude, with your OK:** apply `supabase/migrations/email_code_attempts.sql`, then re-apply
   `account_deletion.sql` (it now also deletes an owner's code attempts). Hosted SQL.
2. **You, or Claude with your OK:** in Supabase → Authentication → Emails → "Confirm signup", add
   one line under the existing link. The exact text:
   `<p>Or enter this code in the sign-up box: <strong>{{ .Token }}</strong></p>`
   Until step 3, people just see a code they don't need; the link works as before.
3. **Claude, with your OK:** set `EMAIL_CODE_ENABLED=true` for Production, redeploy, and run the
   checker (`cross_site_code` stays 403).

**What it limits:**
- 5 tries per address per 15 minutes and 20 a day;
- 20 per network per 15 minutes;
- 2,000 an hour overall.

So a guesser's odds stay near 1 in 50,000 a day. Someone burning an address's tries only blocks
codes for it, never the link.

**Rollback:** set the flag off, then run `email_code_attempts_rollback.sql`.

## 7. Setup research, steps 2 to 4 (Dec 4, built, off)

After the free scan, a verified seller gets:
- similar businesses, each checked by a free crawl;
- who buys, each with a cited page;
- three first posts.

The guest sees "Create your free account to see who buys from you and your first posts".
Antigravity built it (Dec 3). Claude's review added:
- the off switch;
- the run-ledger fix: without it, every verified seller got "sign in to use live Muse" in
  production.

**Cost:** two Muse Spark calls per onboarding, about $0.03 to $0.05 together.
- **Limits:**
  - capped at 2 free calls and $0.25;
  - each call counts toward the existing 10-per-account and 120-overall hourly limits and the
    shared cost pool.
- **Runs:** the free calls charge no run; a re-run uses one.

**Before switching it on (Claude, then your OK):**
1. Reloading `/welcome` after step 2 loses the steps 2 to 4 view. Pressing the button again then
   spends the second free call on step 2 again, leaving none for posts. Fix: load the saved
   research back.
2. With Nav's approval, apply `supabase/migrations/setup_runs.sql`, then the updated
   `supabase/migrations/account_deletion.sql`, before enabling the flag. Release the matching
   server code. Free setup calls are reserved atomically per account; old workspace counts
   seed a non-decreasing ledger. There is no guest-to-account carry-over. Missing RPCs fail closed.
3. Release the similar-business admission guard and the verified-account storefront/YouTube
   admission fixes. A refused similar-site check keeps the paid market result and reports
   that the websites could not be checked. Scan budgets require the separately approved
   abuse-v2 migration/flag from step 2 above; do not enable it implicitly here.
4. One live test on your own account: call 1 and call 2, about $0.05 (your OK).

Then:
- **You, or Claude with your OK:** set `RESEARCH_RUN_LIVE=true` for Production.
- **Claude:** redeploy and run the checker with `--research on` (`setup_research` expects a
  signed-out 401).

**Rollback:** with Nav's approval, turn `RESEARCH_RUN_LIVE` off first and stop/drain in-flight
setup requests. Revert dependent runtime before applying `setup_runs_rollback.sql`. Review
its data-retention behavior before applying; keep the ledger while rolling back runtime if
setup may be re-enabled, so successful free-call history is not reset. The deletion handlers
retain their missing-table checks. No SQL or flag changes have been applied by Codex.

## Decisions waiting on you

- **The homepage title** says "AI marketing help for makers and artists". The product now
  serves services and mixed businesses too. Claude suggests "AI marketing help for small
  businesses". This is your positioning call.
- **Repository visibility:** public or private.
- **The Vercel plan:**
  - the reminder on Dec 21 is to downgrade to Hobby;
  - Vercel's Hobby terms exclude commercial use, and Muse now takes payments;
  - check before downgrading.

## YouTube channel data

Before enabling imports: (1) approve and apply `youtube_channel_purge.sql` after its `digest_send_lease.sql` prerequisite; (2) release the purge code; (3) set `CRON_SECRET` as in step 3; (4) create a restricted YouTube Data API key; (5) set `YOUTUBE_API_KEY`; (6) have the release coordinator run `release_check.py --logs`. Codex has not applied SQL, configured keys, or run hosted checks. Nav must review the privacy sentence before release.

The fourth cron runs daily at 12:00 UTC (Hobby may invoke within the hour). Snapshot reads expire at 29 days. Each run deletes at most 10,000 expired snapshots in 500-row batches, with a 240-second timeout and 300-second lease. Missing RPCs fail closed. Monitor daily completion/counts; a failed or saturated job must be rerun by the operator before the 30-day retention deadline. The schedule alone cannot guarantee deletion during an outage or backlog.
