# Codex brief: the Monday plan email for account holders (Nov 30)

> **Plan v2 (Dec 1):** read `docs/launch/PLAN_V2_DEC01.md` first. Where it differs from this doc, it wins.

Coordinator: Claude. Do this after `codex-youtube-purge-nov30.md`.

Read first:
- AGENTS.md: the scheduled jobs, abuse controls and job leases notes;
- `docs/launch/INTEGRATIONS_PLAN_NOV29.md` ("The weekly loop everything feeds");
- `docs/launch/DESIGN_CRITIQUE_NOV30.md`;
- `welcome.js` `syncFirstMoveCard` ("This week's plan", shipped in `77d7da2`).

## Why

The product is a weekly loop: what changed, one move, the post, the result. The own home now
shows it as "This week's plan". The existing digest emails people who subscribed to watch shops,
often guests, and knows nothing about an account's moves or results. Account holders need the
same plan by email on Monday, so the loop runs without them remembering to open Muse.

## What to build (off by default: `WEEKLY_PLAN_EMAIL_ENABLED=false`)

1. **Opt-in, stored in the workspace document.**
   - Store it under `preferences.weekly_plan_email = {"enabled": bool, "updated_at": ...}`. No
     new table for consent.
   - The address is the account's verified sign-in email. It is read server-side at send time,
     never stored in the document.
   - Add `POST /api/v1/weekly-plan/subscription` (signed in and verified, owner and version
     checked like other workspace writes), with an unsubscribe link in every email
     (`List-Unsubscribe` headers, as in the digest).
   - Claude adds the "Email me this plan on Mondays" switch on the home card after you merge.
     Expose what the page needs in your report.
2. **The plan, computed on the server from the saved workspace, the same four rows as the card:**
   - **Changed:** `preferences.competitor_checks` (or the watchlist table when its flag is on),
     using the same wording rules as the card and `/digest`.
   - **Move:** `rank_seller_recommendations` (`src/services/seller_memory.py`), the top move
     with its action and minutes, and the "Heads up" label when `over_budget`.
   - **Post:** a link to `/today`. The editor's handoff lives in the browser, so the email links
     the page, not a handoff id.
   - **Result:** the newest item in `document.outcomes`, or "Log a result" linking `/progress`.
   - **Never:** invented numbers, sample-shop content, or anything the workspace does not hold.
     Honor `business_type` and `creator_kind` wording where the card does.
3. **Render** HTML and plain text with the digest's `_wrap`, the company line and the postal
   address. Refuse to send without `EMAIL_POSTAL_ADDRESS`, as the digest does. Add
   `scripts/weekly_plan_dry_run.py` to render fixture previews offline (art shop, consultant,
   author, an empty workspace).
4. **Sending:**
   - **Where it runs:** inside the existing Monday cron, or a new route if Vercel's Hobby cron
     limits allow it. Check the current docs and say which in the report.
   - **Auth:** the same `CRON_SECRET` rule as the other three cron routes.
   - **Claims:** a per-account send claim with a stable `delivery_id` as the Resend idempotency
     key, following `muse_digest_claim`.
   - **SQL:** a new migration `supabase/migrations/weekly_plan_send.sql` plus a rollback, **not
     applied**.
   - **Missing RPC:** with the RPC missing, send nothing and log once.
   - **Bounds:** a cap per run.
5. **Release checker:** if you add a route, `scripts/release_check.py` expects 404 with
   `--cron off` and 401 with `--cron on`, with tests.
6. **Legal:** the privacy page already names Resend. Add one sentence for the plan email in the
   same change, if `tests/test_legal_accuracy.py` or the copy requires it. Nav reads it before
   release.

## Tests (offline; local PGlite for the SQL)

- **The four rows, for each fixture:**
  - an art shop with a changed check and a logged result;
  - a consultant with no checks;
  - an author (`creator_kind: "books"`);
  - an empty workspace.
- **Moves:** an over-budget move says "Heads up".
- **Never sent:** no sample-shop terms in an own plan, and no email for a workspace without
  opt-in.
- **Send rules:**
  - unsubscribe works;
  - no send without the postal address;
  - two concurrent runs send once;
  - the flag off answers like the other scheduled jobs.

## Mutation checks (each must fail, then restore)

1. Send without the opt-in.
2. Drop the unsubscribe headers.
3. Use a sample-shop move in an own plan.
4. Skip the send claim.

## Rules

- **No hosted calls of any kind:**
  - no real email or Resend calls;
  - no SQL applied, no env, Vercel or Supabase changes, no deploys.
- **Scope:**
  - Edit only your new files, `src/api/digest_email.py` and `src/services/digest_email.py` where
    sharing helpers, `scripts/release_check.py`, the privacy sentence and your tests.
  - Ask Claude before touching `welcome.js`, `index.html` or the editors.
- **Before you report:**
  - run the full gate (`BILLING_PGLITE_DIR` set), both audits, all 8 Node contracts and the four
    mutations;
  - write the report to `docs/launch/CODEX_MONDAY_PLAN_EMAIL_NOV30.md`, with rendered previews
    for the four fixtures.
- **Commits:** push your branch `codex/monday-plan-email-nov30` after each checkpoint. Never
  push to the integration branch or `main`.
