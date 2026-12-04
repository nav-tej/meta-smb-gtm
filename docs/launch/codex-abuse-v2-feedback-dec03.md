# Codex brief: abuse controls v2, then "Send feedback" (Dec 3, evening)

Nav is away for a while. Work in your own worktree under `/Users/nav/muse-worktrees/`, branched
from `origin/claude/ux-gap-ad-loop-nov17`. Open one PR per task into that branch. Claude reviews,
merges and releases.

## Task 1: make `ABUSE_CONTROLS_DB_ENABLED` safe to turn on

**State (Dec 3):** `abuse_controls.sql`, `digest_send_lease.sql` and `account_deletion.sql` are
applied to hosted Supabase. The flag is still off, because of the scan limit in
`muse_reserve_public_work`:
- **The limit:** 6 sites per hashed IP per 10 minutes (120 an hour overall).
- **It counts signed-in scans too:**
  - `POST /api/v1/competitors/check` with 6 competitors uses all 6 at once;
  - setup plus the first visits to `/today` and `/create` can each scan once;
  - a family testing on one home network shares the 6.

**Build:**
1. **Signed-in, verified requests stop drawing on the per-network public budget.**
   - Covers `competitors/check` and signed-in `profile/scan` and `seller-memory/scan`.
   - Give them a per-account cap instead. Propose the numbers, with the reasoning, in your
     report.
   - Signed-out scans keep the database cap.
2. **A new SQL file `supabase/migrations/abuse_controls_v2.sql`,** with a rollback:
   - a public scan cap that fits real setup (propose it, around 20 per network per 10 minutes);
   - the workspace budget in `bound_workspace_storage()` raised from 1,000 workspaces to 10,000;
     keep 100 MB (the project is on Supabase's free plan).
   - If it adds a table, update `account_deletion.sql` in the same PR.
3. **Tests:**
   - the PGlite contract style of `tests/watchlist_sql.mjs`;
   - `tests/test_scan_guard.py`;
   - a test that a verified seller's 6-competitor check does not consume the public budget.
4. **Mutations:**
   - signed-in checks reserve public units again;
   - the old cap of 6;
   - the 1,000-workspace cap.
5. **Do not** apply SQL or set the flag. Write Nav's steps in `docs/launch/NAV_GO_LIVE.md`,
   step 2.

## Task 2: "Send feedback" in the app (plan v2, Phase 1 item 7)

- **Where:** a "Send feedback" link in the shared footer from `muse-shell.js`, for signed-in
  accounts only.
- **The dialog:** a message (up to 2,000 characters), the page it came from, and a Send button.
  Use the native `<dialog>` pattern from the accessibility pass.
- **The route:** `POST /api/v1/feedback`, stored in `muse_private.feedback` through a
  service-role RPC.
  - New `supabase/migrations/feedback.sql` with a rollback, not applied.
  - Add the table to `account_deletion.sql`'s handlers in the same PR.
  - Keep it in a per-account rolling-hour limit.
  - No email is sent.
- **The flag:** behind `FEEDBACK_ENABLED` (default false). With it off, the link is hidden and
  the route returns 404.
- **Privacy:** it stores what sellers type, so the privacy page needs one sentence.
  - Don't edit the legal pages.
  - Put the exact proposed sentence in your report for Nav.
- **Versions:** bump `muse-shell.js` on every page and update its pins
  (`tests/test_state_aware_copy.py`, `tests/test_signup_followup_e2e.py`).
- **Calls per page:** the ceilings in `tests/test_api_calls_per_page_e2e.py` must not go up.
  Nothing loads until the dialog opens.

## Task 3, if time: register `font/woff2`

- Serve `.woff2` as `font/woff2`; today it is `application/octet-stream`.
- Check it in `scripts/release_check.py` if it fits there.

## Not yours (others are on these now)

- `seller_profile.py`, `welcome.js`, `welcome.html`: Claude, then Antigravity's research run.
- New `src/services/research_run.py` and `src/api/setup_steps.py`: Antigravity.

## Rules (AGENTS.md)

- **Off limits:**
  - paid Muse calls;
  - real email;
  - hosted SQL;
  - env, Vercel, Stripe or Supabase changes.
- **Browser tests:** against `127.0.0.1` only.
- **Copy:** "we" and never "Muse" in seller copy; no em dashes.
- **Each task:**
  - the full gate (`BILLING_PGLITE_DIR` set), both audits and the 8 Node contracts;
  - your mutations, each confirmed caught;
  - a report in `docs/launch/CODEX_<TASK>_DEC03.md`.
- **Checkpoints:** commit and push after each checkpoint, and leave nothing uncommitted. A usage
  limit means interrupted, not done.
