# Codex brief: the setup research run's server side (Dec 6)

Coordinator: Claude. Branch `codex/setup-runs-dec06` from `origin/claude/ux-gap-ad-loop-nov17`,
one PR back into it. This covers items 2 and 3 of `NAV_GO_LIVE.md` step 7, which must land before
`RESEARCH_RUN_LIVE` goes on. Antigravity is working on item 1 (the reload) at the same time, so
keep to the files listed under "Yours" in `HANDOFF_DEC06.md`.

## 1. Move the free-call count out of the workspace document

**Today:**
- `check_onboarding_budget` (`src/services/research_run.py:500`) reads
  `profile_meta.research.onboarding_calls_used` from the workspace document.
- `setup_market_step` and `setup_posts_step` (`src/api/setup_steps.py:213` and `:348`) add 1
  after the paid call and save it back into the same document.

**Three problems:**
- A seller's own save can drop or lower that number.
- Two tabs can both pass the check before either saves.
- If the save loses a version race after the call, the money is spent but the count is never
  recorded.

**Build:**
- **A new `supabase/migrations/setup_runs.sql`** plus `setup_runs_rollback.sql`. Don't apply
  either one.
  - **The table:** `muse_private.setup_runs`, one row per account (`user_id`). It records free
    calls used, free cost in micros, and when market and posts finished.
  - **One in-flight reservation with a lease** (about 120 s), so a crashed request frees its
    slot.
  - **Two RPCs:**
    - `muse_reserve_setup_call(...)` checks the 2-call and $0.25 caps atomically, under a row
      lock, and returns a reservation id or a coded refusal.
    - `muse_settle_setup_call(...)`: success counts the call and adds its cost. Failure
      releases the slot, as today, where a failed call never counts.
  - **Access:** service_role only, RLS on, nothing the browser can reach. Follow
    `email_code_attempts.sql` for style.
- **The route reserves before it opens the run-ledger operation**, where `check_onboarding_budget`
  runs today. It settles in the same `finally` that finishes the operation. A re-run still
  spends a seller run and never touches the free count.
- **Accounts that ran setup before the switch:** the count used is the greater of the ledger and
  the document's old `onboarding_calls_used`. That keeps their count, and lowering the document's
  number changes nothing.
  - Keep writing `onboarding_calls_used` in the response, now from the ledger.
  - Stop treating the document's value as the authority.
- **Hosted with the RPC missing** (the SQL is not applied yet): refuse with a plain 503 and make
  no Muse call. The flag stays off until the SQL is in, so fail closed. Locally, without
  accounts, an in-memory or document fallback is fine; say which one you chose.
- **Account deletion:**
  - Add `muse_private.setup_runs` (`user_id=$1`) to both lists in `account_deletion.sql`, keeping
    the `to_regclass` skip for a missing table.
  - Update `account_deletion_rollback.sql` if it needs it, and `scripts/delete_account.py`.
  - Extend `tests/account_deletion_sql.mjs`.
- **A PGlite contract, `tests/setup_runs_sql.mjs`:**
  - the cap of 2;
  - two reservations racing for the last slot, where exactly one wins;
  - the cost ceiling;
  - failure releases the slot;
  - lease expiry;
  - no grants beyond service_role;
  - the rollback drops cleanly.
- **Don't build a guest-to-account carry-over.** Key the table by account only.

## 2. Send the remaining crawls through the scan guard

AGENTS.md section 11 says every crawl goes through `reserve_scan_crawls()` (`src/api/intel.py:310`)
and `scan_guard`. Three still don't:

1. **The similar-business check.** `verify_similar_businesses` (`research_run.py:389`) fetches
   robots and page metadata straight through httpx for up to 8 sites.
   - Admit them first, with `reserve_scan_crawls(..., account=account, use_cache=False)` and then
     `await scan_guard.admit_scan_batch()`, before any I/O. That's the pattern for scanners that
     don't use `scan_guard.crawl()`.
   - The candidates only exist after the paid call, so pass the admission into the service; don't
     move the crawl into the route.
   - **A refused admission must not throw away the paid result.** Save the market research with no
     similar businesses and a plain line such as "We couldn't check similar websites right now."
2. **`POST /api/v1/ingest-storefront`** (`intel.py:359`) passes no account, so a signed-in
   seller's editor import uses the network budget.
   - Resolve the session server-side when one is present and pass it as `account=`.
   - Never require sign-in, and never read the account from a request field.
3. **The YouTube oEmbed reads** (`src/api/seller_memory.py:915`): the route already has the
   account, so pass `account=account`.

**Tests:**
- a verified account's similar checks, ingest and YouTube reads hit the account budget, and a
  guest's ingest hits the network budget;
- a refused admission makes no fetch;
- the market result survives a refused similar check.

## 3. "we" in the public-work refusals

In `reserve_public_work` (`src/services/usage_meter.py:231`):
- "Muse has received many website checks." becomes "We've received many website checks.";
- "Muse can't start this request right now." becomes "We can't start this request right now."

Update any test that pins them. Leave the file's other "Muse" strings alone: Hermes is auditing
them (`hermes-copy-audit-dec06.md`).

## Acceptance

- **Mutation checks, each caught by a test:**
  - the budget read from the document only;
  - settle counting a failed call;
  - the similar check skipping admission;
  - the account dropped from ingest;
  - the account dropped from the YouTube reads.
- **`NAV_GO_LIVE.md` step 7:** write the apply order into items 2 and 3 (`setup_runs.sql`, then
  the updated `account_deletion.sql`, before the flag) and give the rollback.
- **The usual:**
  - the full gate, both audits and the 8 contracts;
  - no SQL applied, no env or Vercel changes, no live Muse calls;
  - a report in `docs/launch/CODEX_SETUP_RUNS_DEC06.md` with the commands you ran and their
    results;
  - nothing left uncommitted.
