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

## 5. Automatic weekly watchlist checks & Growth Memory P2 paid refresh (optional, after 3)

**January 1 update.** Keep `GROWTH_MEMORY_LIVE` off until the [paid refresh
follow-up](CODEX_HANDOFF_DEC31.md) ships. The #105 version can finish an operation
before a successful save. Verify authorization at reservation time, pause handling,
version conflicts and refunds on the shipped code. Watchlist checks have their own
switch. Confirm the removal and retention behavior in AGENTS.md before rollout.

**Removal deletes stored checks (Jan 1, `claude/rc-jan01`).** Before `WATCHLIST_AUTO_CHECK_ENABLED`:
release the code, then apply `supabase/migrations/watchlist_forget.sql`
(`sha256: e2d46b0180cb86c828f92a9f1b40c82761c4696287e147592465c2114926b279`, your OK; one function, no
tables), check it with the read-only query in `ANTIGRAVITY_WATCHLIST_FORGET_JAN01.md`, then set the
flag. Rollback: turn the flag off, then apply `watchlist_forget_rollback.sql`.

**Dec 31 status:** items 1 and 2 are done. `watchlist_checks.sql` is applied (migration `20261231210417`, your OK), and the privacy wording you approved ships in `60d96ac` in place of the proposed addition below. Left: items 3 and 4.

1. **You:** run `supabase/migrations/watchlist_checks.sql` (`sha256: 9e4e0fb7477c7ee5faf903cae39550c6de620e2b6c4589ed51d7a386eb57cf6a`) in the Supabase SQL editor. (`account_deletion.sql` already deletes `muse_private.watchlist_checks` and `muse_private.watchlist_schedule`.)
2. **You (legal wording review before turning on `WATCHLIST_AUTO_CHECK_ENABLED`):** review and approve updating `src/api/static/legal/privacy.html` Section 1 ("Public site checks & temporary caches"). Proposed addition (NOT applied):
   > "When automatic weekly watchlist checks are enabled for your account, the server reads the public competitor links you chose once a week and stores snapshots of page changes in Supabase. For paid plans when Growth Memory refresh is enabled, those public site changes and your saved post results are summarized through Meta's Muse Model API to refresh your workspace learnings and suggested hooks."
3. **You:** set `WATCHLIST_AUTO_CHECK_ENABLED=true` when ready for site checks.
4. **Coordinator, with your OK:** redeploy, then run the checker with `--cron on --watchlist on`.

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
- **Since Dec 27, the second call also writes post suggestions.** It returns one line per playbook
  step, which campaign drafts use once saved facts run out (`CLAUDE_POST_SUGGESTIONS_DEC27.md`).
  Its output cap went from 4,096 to 6,000 tokens. The worst case of both calls with a retry each
  is about $0.237, still under the $0.25 cap.
- **Limits:**
  - capped at 2 free calls and $0.25;
  - each call counts toward the existing 10-per-account and 120-overall hourly limits and the
    shared cost pool.
- **Runs:** the free calls charge no run; a re-run uses one.

**Done and released (Dec 7):**
- **Reload:** reloading `/welcome` shows the saved steps 2 to 4 without a new call. "Run again
  (uses 1 run)" is a separate button.
- **The free-call count:** it lives in its own table keyed by account (`setup_runs`), not in the
  workspace document.
  - Two tabs can't both pass the check, a seller's save can't reset it, and a failed or timed-out
    call gives its slot back.
  - Old workspace counts carry over upward. There is no guest carry-over.
  - Until the SQL below is applied, a setup call answers "We couldn't check your free setup
    budget" and makes no Muse call. This matters only once the flag is on.
- **Similar-business crawls:** the check goes through the scan limits before it fetches. A
  refused check keeps the paid result and says "We couldn't check similar websites right now."
  The editor import and the YouTube title reads now use the seller's own scan budget. The
  stricter account budgets still need the separate abuse v2 SQL and flag (step 2).

**Before the flag (both Dec 27 code fixes are DONE and live in `a834ebc`, PR #100 / PR #103):**
- Call 2 uses byte-bounded valid JSON (`CALL2_SELLER_BLOCK_MAX_BYTES = 16_000`, dropping optional fields cleanly instead of slicing mid-value) and retries once on an empty length-cut answer (`CutRetry`, 8,192 cap; live-verified on two sellers at `$0.09055` total).
- Call 1 uses byte-bounded valid JSON (`market_block_json()`), keeping its 2-attempt worst case under the 125,000-micro reservation.
- **Additive SQL (applied Dec 31 with your OK, migration `20261231205354`):** `supabase/migrations/setup_daily_pool_billed_failures.sql` (`sha256: cafde993f859dcf848f7d71650b30bc9718f20f0c35f7c1897dd2ea5e50f4e8d`, rollback: `setup_daily_pool_billed_failures_rollback.sql`) counts billed failed or timed-out setup calls against `muse_private.setup_daily_spend.spent_micros` without charging the seller's personal retry allowance. Runtime code is backward-compatible with the already-applied `setup_daily_pool.sql`.

**What's left, in order (each needs your OK):**
1. **SQL: all done** (your OK each time). Claude applied each file in the Supabase SQL editor
   with matching SHA-256, then checked it with read-only queries.
   - **Dec 7:** `setup_runs.sql`, then the updated `account_deletion.sql` (migrations
     `20261207170001` and `…02`).
   - **Dec 8:**
     - `setup_daily_pool.sql`: the $5-a-day free setup budget, the 6-argument reserve
       function (the old 5-argument one is dropped), and two new functions for free setup
       operations;
     - `lifecycle_emails.sql`: the email ledger, plus a widened `job_leases` name rule and
       `muse_claim_job`, which now also accepts `youtube_purge` and lifecycle leases;
     - the updated `account_deletion.sql` (now also covering `lifecycle_emails` and lifecycle
       leases).

     These are migrations `20261208210001` to `…03`.
   - **Verified:**
     - RLS is on, and only service_role can execute or read;
     - a dry run of the deletion function for a random id executes over every table;
     - all 17 live tables are classified in `scripts/delete_account.py`;
     - production `release_check.py --logs --cron on` passes 18/18 afterwards.
   - Do not reapply or edit `setup_runs.sql`.
2. **The flag (done Dec 31):** `RESEARCH_RUN_LIVE=true` for Production, redeployed as `meta-smb-dmdn04860`.
3. **One live test on your account (done Dec 31: $0.0446, both steps finished, and the reload made no setup call):**
   - steps 2 and 4 on `/welcome`, about $0.05;
   - read the saved post suggestions (`post_suggestions`) and check each one is true for
     nplusalpha.com;
   - then a reload, which must show both steps and make no new call;
   - if anything looks wrong, the flag goes off again.
4. **Claude:** run the checker with `--research on` (`setup_research` expects a signed-out 401). Done Dec 31: 35/35.

**Rollback:**
1. Turn `RESEARCH_RUN_LIVE` off first (your OK); setup calls then answer 404.
2. Keep the `setup_runs` table if setup may come back: dropping it with
   `setup_runs_rollback.sql` loses which accounts already used their free calls, and the
   workspace counts can't restore that.
3. Roll back the code before running `setup_runs_rollback.sql`.

Account deletion skips a missing table, so it keeps working either way.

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

## Test emails (built, off)

**Dec 31 status:** emails use the same Resend account as nplusalpha.com (domain verified, sending on), from `digest@nplusalpha.com`. The privacy sentence is approved and ships in `60d96ac`. Waiting on you: `EMAIL_LINK_SECRET`, `RESEND_API_KEY` and `EMAIL_POSTAL_ADDRESS`, Supabase Auth SMTP through Resend (the built-in mailer reaches only team addresses), then the flag. Email copy fixed on `claude/email-copy-dec31`: the Day-3 subject reads "Did you share your first post?", and the weekly plan calls an author's orders copies sold, as Home does.

1. **Done Dec 8:** the SQL in step 7 (`setup_daily_pool.sql`, `lifecycle_emails.sql`, then
   `account_deletion.sql`) is applied, and the matching code is live (PR #34) with
   `LIFECYCLE_EMAIL_ENABLED=false`.
2. Set `EMAIL_LINK_SECRET`, then verify the Resend sending domain and set `RESEND_API_KEY`
   and `EMAIL_POSTAL_ADDRESS`. Do not enable sending without the postal address.
3. Review offline previews from `scripts/lifecycle_dry_run.py` and the proposed privacy
   sentence in `CODEX_TRIAL_POOL_EMAILS_DEC07.md` before approving any real email.
4. With Nav's separate approval, enable the lifecycle flag. The daily cron uses the existing
   `CRON_SECRET`; verified accounts receive the Day-3 check-in and Day-7 pack after their saved
   first posts. Unsubscribe, durable delivery IDs and job leases apply to both emails.
5. Check release behavior with `--lifecycle on --cron on`. Signed links expire after 14 days;
   opening a check-in link never records an answer. Only Save (POST) writes it.

Rollback: disable lifecycle mail and drain workers before rolling back runtime. Keep its ledger
for delivery/unsubscribe history. The SQL rollback drops that history and can allow repeat mail
if recreated. No SQL, mail or flags were changed by this implementation task.
