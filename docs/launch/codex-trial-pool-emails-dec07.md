# Codex brief: a daily budget for free setup, and the test's emails (Dec 7)

Coordinator: Claude. Branch `codex/trial-pool-emails-dec07` from
`origin/claude/ux-gap-ad-loop-nov17`. One PR into `claude/ux-gap-ad-loop-nov17`.

**Not allowed:** applying SQL, env or Vercel changes, live Muse calls, and real email sends. All
tests are offline or local PGlite.

## Why

- **The budget.** Plan v2 (Dec 1, approved) keeps free onboarding spend in "a separate daily trial
  pool kept apart from paying customers' `credit_pool`", $5 a day by default. It isn't built.
  - Free setup calls draw from the same $100 pool paying sellers use, bounded only by your
    per-account `setup_runs` cap and 120 live starts an hour overall.
  - Once `RESEARCH_RUN_LIVE` is on, anyone with enough inboxes could drain it and block paying
    sellers' live runs.
- **The emails.** Plan v2's 10-creator test needs a Day-3 check-in ("did you post it?") and a
  week-2 pack with a checkout link. Neither exists, and neither does the Monday plan email
  (`codex-monday-plan-email-nov30.md`, briefed, never built).

## 1. The daily budget for free setup calls

**Changed Dec 7: `setup_runs.sql` IS applied in production** (Nav's OK, migration `20261207170001`).
Don't edit it. Put the budget in a new `supabase/migrations/setup_daily_pool.sql`, plus a rollback:
- it creates the table below;
- it `create or replace`s `muse_reserve_setup_call` and `muse_settle_setup_call` with the pool
  checks, keeping their grants;
- the rollback restores the two functions exactly as `setup_runs.sql` defines them, then drops the
  table.

Test it in PGlite on top of `setup_runs.sql`.

**The SQL:**
- **Table:** `muse_private.setup_daily_spend (day date primary key, spent_micros bigint not null
  default 0)`.
- **`muse_reserve_setup_call`** gains `p_daily_pool_micros`. It refuses with code
  `setup_daily_pool` (429) when today's `spent_micros`, plus the `reserved_micros` of all
  unexpired leases in `setup_runs`, plus this reservation would exceed it.
  - Lock today's row first, so two accounts can't both take the last dollar.
  - "Today" is UTC.
- **`muse_settle_setup_call`** adds the actual successful cost to today's `spent_micros`. A
  failure adds nothing.
- **`account_deletion.sql`:** the table holds no per-account data. Classify it in
  `scripts/delete_account.py`'s `TABLE_POLICIES` as "global daily total, no owner data", and say so
  in the PR.

**The code:**
- `SETUP_DAILY_POOL_USD` in `src/config.py`, default `5.0`, documented in `.env.example`.
- `reserve_setup_call` in `research_run.py` passes it.
- **The local non-account fallback** keeps its document budget and needs no pool.
- **The refusal reaches the seller as:** "Free setup research is busy today. Try again tomorrow,
  or fill in the details yourself."

**Tests:**
- extend `tests/setup_runs_sql.mjs`:
  - the pool refuses at the edge;
  - expired leases don't count;
  - settle adds only success;
  - the day rolls over;
- extend `tests/setup_ledger_fixture.py` so other tests keep passing.

## 2. The Day-3 check-in

Off by default: `LIFECYCLE_EMAIL_ENABLED=false`.

- **Who:** verified accounts whose `profile_meta.research.posts_completed_at` is 3 days old and
  who haven't had this email or unsubscribed.
- **What it says:** "Did you post your first post?", with the post's title and three links:
  **Posted**, **Edited and posted**, **Skipped**.
- **The links:**
  - signed with HMAC-SHA256 over `{user_id, kind, answer, expires}` using a new secret
    `EMAIL_LINK_SECRET` (Nav sets it; the route answers 503 without it);
  - expire after 14 days.
- **Landing (scanner-safe):**
  - `GET /api/v1/checkin?t=…` never writes. It shows a small page with the chosen answer, an
    optional "Why?" box and one "Save" button.
  - `POST` saves. Answering again overwrites. A bad or expired token gets a plain sentence and no
    detail.
- **Where it's stored:** a new `muse_private.lifecycle_emails` table, so a send never bumps the
  workspace version and causes 409s in open tabs:
  - columns: `user_id`, `kind` (`day3_checkin`, `week2_pack`), `sent_at`, `delivery_id`,
    `answer`, `why` (≤300 chars), `answered_at`, `unsubscribed_at`;
  - in `lifecycle_emails.sql` plus a rollback, NOT applied;
  - service_role only.
- **Account deletion:** `account_deletion.sql` (both lists), its rollback, `delete_account.py` and
  `tests/account_deletion_sql.mjs` all cover the new table.
- **Sending:**
  - reuse the digest's sender, `EMAIL_POSTAL_ADDRESS` refusal, `List-Unsubscribe` headers and
    Resend idempotency (`delivery_id`);
  - claim work with a job lease (`muse_claim_job`, applied Dec 3) so two runs never double-send.
- **The cron:** add `GET /api/v1/lifecycle/run` (daily, `CRON_SECRET` rules like the other jobs) to
  `vercel.json`. With the flag off it answers 200 `skipped: disabled` to an authorized call.

## 3. The week-2 pack (Day 7)

- **When:** the same job, for accounts at Day 7.
- **What:** this week's plan in four rows, computed on the server from the saved workspace, as in
  `codex-monday-plan-email-nov30.md` (Changed, Move, Post, Result). Never invented numbers, never
  the sample shop.
  - **The Post row:** the next unposted first post's text inline, with "Open in Create" →
    `/today?from=setup&post=<id>`. Antigravity is building that link.
  - **Free accounts:** a line "3 free runs used? Starter is $12 a month" linking to `/?plans=1`
    (whatever opens the plans dialog today; no direct Stripe link).
- **Build the plan renderer once,** so the recurring Monday email from the Nov 30 brief can reuse
  it later. Don't build the weekly opt-in now.

## 4. Previews and the checker

- **Previews:** `scripts/lifecycle_dry_run.py` writes both emails and the landing page to HTML
  files from fixtures, offline, like `scripts/digest_dry_run.py`.
- **`release_check.py`:**
  - `lifecycle_cron`: 401 without the bearer when `--cron on`, 404 when off;
  - `checkin`: a bad token gets a plain 400 page, and 404 while the flag is off;
  - extend `tests/test_release_check.py`.
- **Privacy:** if `src/api/static/legal/privacy.html` doesn't already cover account emails like
  these, put the proposed sentence in your report for Nav. Don't edit the legal pages.

## 5. If there's time: the server copy rows

Apply the `src/api/*.py` and `src/services/*.py` rows of `docs/launch/HERMES_COPY_AUDIT_DEC06.md`.
Skip:
- `setup_steps.py` and `seller_profile.py` (Antigravity's);
- rows marked "Keep".

Use "live AI" unless `HANDOFF_DEC07.md` says otherwise, keep `tests/test_plain_server_errors.py`
passing, and update pinned tests in the same commit.

## Mutation checks (report each)

1. The pool ignores live leases: the PGlite pool test fails.
2. Settle adds a failed call's cost: the PGlite test fails.
3. `GET /checkin` saves the answer: the landing test fails.
4. A token with a changed answer still verifies: the token test fails.
5. Deletion skips `lifecycle_emails`: `tests/account_deletion_sql.mjs` fails.
6. The job sends with the flag off: the job test fails.

## Yours

- `src/services/research_run.py`, `src/services/usage_meter.py`;
- the new lifecycle modules and routes, `src/config.py` and `.env.example`;
- the new `setup_daily_pool*.sql` and `lifecycle_emails*.sql`, `account_deletion*.sql`
  and `scripts/delete_account.py`;
- `vercel.json` crons, `scripts/release_check.py`, `scripts/lifecycle_dry_run.py`;
- your tests;
- part 5's server files.

Antigravity owns `src/api/static/`, `setup_steps.py` and `seller_profile.py` this round.

## Report

`docs/launch/CODEX_TRIAL_POOL_EMAILS_DEC07.md`:
- the apply order for Nav: `setup_daily_pool.sql`, then `lifecycle_emails.sql`, then
  `account_deletion.sql`; then `EMAIL_LINK_SECRET`; then the Resend domain and keys;
- the dry-run files;
- the full gate, both audits, the 8 Node contracts, PGlite and the 6 mutations.

Update `NAV_GO_LIVE.md` step 7 with the new SQL order, and add a short "Test emails" step.

Push after each part, open the PR, leave nothing uncommitted, and tell Nav "done" with the link.
