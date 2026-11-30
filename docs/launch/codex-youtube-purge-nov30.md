# Codex brief: delete expired YouTube channel data on a schedule (Nov 30)

Coordinator: Claude. Read first:
- AGENTS.md: the production section and section 11;
- `docs/launch/CODEX_YOUTUBE_CHANNEL_NOV29.md`, your own report: activation review, item 2;
- `src/services/youtube_channels.py` and `src/services/job_leases.py`.

## Why

YouTube's Developer Policies (III.E) allow storing public API data for 30 days at most, unless
it is refreshed. Today an expired channel snapshot is ignored when read and deleted on the
seller's next save. A seller who never comes back keeps it in `muse_workspaces.document`
indefinitely. This blocks setting `YOUTUBE_API_KEY` in production.

## Branch

`codex/youtube-purge-nov30` from `origin/claude/ux-gap-ad-loop-nov17` at its current tip (it
holds production `7d72c09`). Use a worktree under `/Users/nav/muse-worktrees/`.

## Build

1. **SQL, in a new migration** `supabase/migrations/youtube_channel_purge.sql`, plus a rollback
   file. It is **not applied**: applying it needs Nav's approval.
   - Write a `service_role`-only function that deletes
     `document #> '{preferences,content_sources,youtube_channel}'` from every row where that
     snapshot's `fetched_at` is older than a given cutoff or can't be read as a timestamp.
   - Bound each call: a row limit, and `for update skip locked`.
   - Return the count only, never owner ids or channel names.
   - Revoke the function from `public`, `anon` and `authenticated`, like `muse_claim_job`.
   - **Version:** decide whether the purge bumps `version` and say why in the report.
     - If it does, an open page sees a conflict; check what seller memory does on that version.
     - If it doesn't, check that a client save carrying the old snapshot can't put it back.
       Today `prune_workspace` and `preserve_channel` would drop it; prove it with a test.
   - Leave `youtube_channel_refresh` (the hourly marker) alone. It is not API data.
2. **The job:**
   - **The cutoff is 29 days.** The job runs once a day, so nothing can outlive 30 days.
   - **Read rule:** align `current_channel` with the same 29-day limit, or say in the report
     why you keep 30. Either way the privacy sentence must match exactly what the code does.
   - **Where it runs:** check Vercel's current cron limits for the Hobby plan in the docs.
     Production is on Hobby until Nav's Dec 21 decision.
     - If a fourth cron fits, add `GET /api/v1/youtube/purge`, daily.
     - If not, run the purge at the end of the existing daily `/api/v1/watchlist/run` handler,
       under its own try block, so one failing never stops the other.
   - **Auth:** the same rule as the other three cron routes.
     - With no `CRON_SECRET`, answer 404 "Scheduled jobs are off until the cron secret is set."
     - With it set, only `Authorization: Bearer <secret>` runs the job.
   - **Lease:** take a run lease with `muse_claim_job` (`job_leases.claim_monitor` is the
     pattern). With the RPC missing, do nothing and log once.
   - **Logs and answer:** log and return counts only.
3. **Privacy page:** replace only the sentence "Channel data older than 30 days is not used and
   is deleted on your next workspace save unless refreshed." with the truthful one, for example
   "Muse deletes imported channel data within 30 days unless you refresh it." Nav reads it
   before release. `tests/test_legal_accuracy.py` must still pass.
4. **Runbook:** add a "YouTube channel data" section to `docs/launch/NAV_GO_LIVE.md`. Order:
   1. apply `youtube_channel_purge.sql`;
   2. release;
   3. `CRON_SECRET` is set (step 3 of that file);
   4. create the restricted key;
   5. set `YOUTUBE_API_KEY`;
   6. run `release_check.py --logs`.
5. **Release checker:** if you add a route, `scripts/release_check.py` must expect 404 with
   `--cron off` and 401 with `--cron on`, with tests.

## Tests (local PGlite only, `BILLING_PGLITE_DIR` set)

- **Deletion:**
  - an old snapshot is deleted;
  - a 28-day snapshot is kept;
  - an unreadable `fetched_at` is deleted.
- **Bounds and isolation:**
  - the row limit is honoured;
  - other `content_sources` keys (`youtube` pasted links) and the rest of the document are
    unchanged;
  - two concurrent runs never double-process.
- **Permissions:** the function refuses `anon` and `authenticated`.
- **Route:** with no secret, 404; with a wrong secret, 401; with the RPC missing, no work and
  one log line.
- **Your version decision**, proved either way.

## Mutation checks (each must fail a test, then restore)

1. Cutoff of 31 days.
2. Delete the whole `content_sources` key instead of `youtube_channel`.
3. Grant the function to `authenticated`.
4. Skip the `CRON_SECRET` check.

## Rules

- **No hosted calls of any kind:**
  - no SQL applied, no Vercel settings or env changes, no deploys;
  - no real Google API calls; mock everything.
- **Scope:**
  - Edit only the files named above, your tests and your report
    `docs/launch/CODEX_YOUTUBE_PURGE_NOV30.md`.
  - Ask Claude before touching anything else.
- **Before you report:** run the full gate, both audits, all 8 Node contracts and the four
  mutations.
- **Commits:** commit and push your branch after each checkpoint. Never push to the integration
  branch or `main`.
