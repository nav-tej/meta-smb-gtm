# Codex brief: make your two branches safe to release before Nav's hosted steps (Nov 28)

Coordinator: Claude. Report: append "Releasable follow-up" sections to
`CODEX_ABUSE_CONTROLS_NOV28.md` and `CODEX_SCHEDULED_JOBS_NOV28.md`.
Work on your existing branches `codex/abuse-controls-nov28` and `codex/scheduled-jobs-nov28`.
First merge `origin/claude/ux-gap-ad-loop-nov17` into each (merge, no rebase, no force push).
Commit and push at every checkpoint. Never push to `main` (it deploys production) or
`production`, never deploy. No hosted calls, no env changes.

## Why (Claude's review, Nov 28)

Both branches are good work, and neither can ship yet: each one only works after a hosted step
Nav hasn't taken. A release must work before and after that step.

### `abuse-controls`

- **The problem:** on a hosted server, public scans (with the scan cap on) and account emails
  (sign-up, resend, recovery) call `muse_reserve_public_work`. That function exists only in
  `abuse_controls.sql`, which isn't applied to production. Your report says hosted email
  would then fail with 503. Releasing it would break sign-up.
- **The fix:**
  1. Put every call that depends on the new migration behind one setting,
     `ABUSE_CONTROLS_DB_ENABLED` (default `false`, read in `src/config.py`).
  2. With it off, behave exactly as production does today: keep your in-memory and
     local-credit fixes, but make no call to new SQL.
  3. With it on, use your durable controls as built.
  4. Test both states, including: with it off, a hosted sign-up email and a public scan never
     call `muse_reserve_public_work`.
  5. Mutation check: drop the flag check, and the off-state test fails.
- **Also confirm:** the replaced `muse_begin_operation`, `muse_reserve_provider` and
  `muse_save_workspace` take the same parameters as the current hosted versions, so today's
  Python works against either the old or the new SQL. Write down how you checked.
- **`RELEASE.md`:** the order is apply `abuse_controls.sql` (Nav's approval), release, set
  `ABUSE_CONTROLS_DB_ENABLED=true` (Nav), then run the checker. The scan settings you
  recommend (`SCAN_CACHE_SECONDS=900`, `SCANS_PER_VISITOR_PER_10_MIN=6`) come after that.

### `scheduled-jobs`

- **The problem:** with no `CRON_SECRET`, which is production today, the three cron routes
  answer 503. That logs a 5xx on every scheduled run, which defeats the 5xx log check, and the
  updated checker expects 401, which fails until Nav adds the secret.
- **The fix:**
  1. With no secret configured, answer 404 with "Scheduled jobs are off until the cron secret
     is set." and do no work.
  2. With a secret configured, answer 401 unless the bearer matches.
  3. For `/watchlist/run`, keep 404 while `WATCHLIST_AUTO_CHECK_ENABLED` is off, and check
     the secret before it ever runs.
- **The checker:**
  - Add `--cron off|on` (default `off`). `off` expects 404 from all three cron routes; `on`
    expects 401. Never accept 200 or any 5xx.
  - Keep your rule that the checker never sends a `vercel-cron` User-Agent or a bearer to a
    hosted target.
- **Tests:**
  - no secret with a forged User-Agent gets 404 and no work;
  - a wrong bearer gets 401;
  - the right bearer runs the job.

  Mutation check: answer 503 again with no secret, and a test fails.
- **`RELEASE.md`:** after Nav adds `CRON_SECRET`, Vercel sends it as `Authorization: Bearer`
  on cron calls. Run the checker with `--cron on` from then on.

## Gate

On each branch: the full gate (`BILLING_PGLITE_DIR` set), both audits and all 8 Node contracts.
Then tell Nav "done". Claude merges `scheduled-jobs` first.
