# Codex brief: a reliable account deletion script Nav runs on request (Nov 29)

Coordinator: Claude. Report: `docs/launch/CODEX_ACCOUNT_DELETION_NOV29.md`.
Base: `origin/claude/ux-gap-ad-loop-nov17` at the commit that adds this brief, or later (your
job-leases branch is merged). Branch: `codex/account-deletion-nov29`. Worktree:
`/Users/nav/muse-worktrees/account-deletion` (never `/tmp`). Commit and push at every
checkpoint. Never push to `main` (it deploys production) or `production`, never deploy. Read
AGENTS.md first.

## Why

- **What the privacy page promises** (section 3): on request we delete the account, saved
  workspace drafts, associated usage records, stored generated images and any digest
  subscription, within 30 days. We keep payment and tax records as the law requires.
- **What exists today:** nothing does this. Nav would have to find each row and object by hand.
- **Nav's decision on Nov 28:** the deletion script comes after the legal pages. That's now.

## What to build

1. **`scripts/delete_account.py`**, run by Nav on Nav's machine with the production settings
   already in Nav's environment. You never run it against a hosted service and never read
   `.env`.
   - **Input:** `--user-id <uuid>` or `--email <address>`. With an email, look up the user ID
     first.
   - **Default: dry run.** Print a sanitized inventory of what would be deleted and what is
     kept. Show counts and kinds only: auth user, workspace document, usage and operation rows,
     digest subscription, watchlist check rows, stored media objects (count and bytes), and any
     other per-user data you find in `supabase/migrations/`. Never print the email, tokens or
     document contents.
   - **`--apply --confirm <same user id>`:** delete in a safe order, then delete the auth user.
     - Refuse with a plain message if the account has an active or past-due Stripe
       subscription: Nav cancels it in Stripe first. Read only; never call a Stripe write
       method.
     - Keep billing and tax records (invoices, billing events), unlinked from the deleted
       account where the schema allows.
     - Idempotent: a second run on a half-deleted account finishes the job and reports what
       was already gone.
   - **Receipt:** write `deletion-<hashed id>-<UTC date>.json` to a path Nav chooses
     (`--receipt-dir`), with counts, timestamps and what was kept and why. No email or raw ID.
2. **`docs/launch/ACCOUNT_DELETION.md`:** Nav's runbook.
   - How to verify the requester owns the account (reply from the account email).
   - The dry run, cancelling in Stripe if needed, the apply, keeping the receipt, and replying
     within 30 days.
   - What isn't covered and why: Vercel and PostHog logs. Check what the privacy page says
     about those, and report any mismatch instead of editing the legal pages (they're
     Antigravity's).
3. **Coverage check:** add a test that lists every per-user table and storage prefix in
   `supabase/migrations/` and fails when a new one isn't handled by the script, so future
   migrations can't silently skip deletion.

## Tests and gate

- **Local only:** PGlite with the repository migrations, plus fake storage, fake Auth admin and
  a fake Stripe lookup. No hosted calls, no env changes.
- **Cover:**
  - a dry run changes nothing;
  - apply removes every listed item and keeps billing records;
  - an active subscription refuses;
  - a second run is idempotent;
  - another user's data is untouched;
  - the receipt carries no email or raw ID.
- **Mutation checks:**
  - skip the media objects, and a test fails;
  - delete billing records, and a test fails;
  - apply without a matching `--confirm`, and a test fails;
  - drop one table from the script, and the coverage check fails.
- The full gate (`BILLING_PGLITE_DIR` set), both audits and all 8 Node contracts.
- Then tell Nav "done".

## Do not touch

- **Antigravity:** `src/api/static/` (all pages, scripts and legal pages).
- **Claude:**
  - `src/api/intel.py`, `main.py`, `onboarding.py`, `outcomes.py`;
  - `src/services/saved_competitors.py`, `seller_memory.py`.
- **Migrations:** no SQL changes unless the script truly needs a new service-role function.
  If it does, add it as a separate unapplied migration with a rollback, and say why in the
  report.
