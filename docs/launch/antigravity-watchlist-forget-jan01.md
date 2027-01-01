# Antigravity: removing a site deletes its stored checks (Jan 1)

**Branch** `gemini/watchlist-forget-jan01`, from `2d9899b` (the integration branch, Release PR #105).
**Worktree** `/Users/nav/muse-worktrees/watchlist-forget-jan01`. Work only here.

## Why

The privacy policy in Release PR #105 (Nav approved the exact text on Dec 31) says:

> When weekly checks are on, we read the public pages of the competitor sites you chose once a
> week and store what changed in Supabase; removing a site stops its checks and deletes them.

Today that is only partly true:
- Stored checks live in `muse_private.watchlist_checks`, one row per account and site
  (`supabase/migrations/watchlist_checks.sql`, applied Dec 31 as migration `20261231210417`).
- The only delete is inside `public.muse_watchlist_save`. It prunes the sites missing from
  `p_keep_urls`, but only when a check runs: the manual `POST /api/v1/competitors/check` or the
  weekly cron `GET /api/v1/watchlist/run`. It also pushes `next_check_at` 7 days out, so removal
  can't reuse it.
- `POST /api/v1/competitors/saved/remove` (`remove_competitors_from_workspace` in
  `src/api/intel.py`) changes only the workspace. The removed site's stored check stays until the
  next check, and forever if no check runs again for that account.

`WATCHLIST_AUTO_CHECK_ENABLED` is approved by Nav but stays off until removal deletes right away.
Codex's Jan 1 handoff asks for the same.

## What to build

1. **A new SQL function in a new file**, `supabase/migrations/watchlist_forget.sql`, plus
   `supabase/migrations/watchlist_forget_rollback.sql`. Do not edit `watchlist_checks.sql`: it is
   already applied.
   - `public.muse_watchlist_forget(p_user_id uuid, p_site_urls text[]) returns jsonb`,
     `language plpgsql security invoker set search_path = ''`, in the style of
     `muse_watchlist_save`.
   - It deletes only that account's rows whose `site_url` is in the list, and returns
     `{"deleted": <count>}`.
   - It never touches `muse_private.watchlist_schedule`, so removing a site never moves the next
     weekly check.
   - A null or empty list deletes nothing. More than 50 URLs raises an error.
   - `revoke all on function ... from public, anon, authenticated;` then
     `grant execute ... to service_role;`.
   - Header lines like the other migrations: what it does, the rollback file, and "NOT applied".
   - It creates no table, so `account_deletion.sql` and `scripts/delete_account.py` need no
     change. Say so in your report.
2. **`watchlist_store.forget_sites(user_id, site_urls)`** in `src/services/watchlist_store.py`.
   - Normalize each URL with `normalize_competitor_url` and the same `[:300]` cut that
     `build_db_check_rows` uses. Drop empties and duplicates.
   - Call the RPC. With nothing left to forget, make no call.
3. **Removal deletes right away.** In `remove_competitors_from_workspace`, after `save_workspace`
   succeeds, call `forget_sites` for the sites that actually left the watchlist.
   - Never before the save, and never when the save failed: a site still listed keeps its check.
   - A site removed from one list but still in the other list the app reads keeps its check. Read
     `remove_saved_competitors` in `src/services/saved_competitors.py` for the two lists.
   - If the RPC fails or is missing (the SQL isn't applied yet), the removal still succeeds with
     the same response. Log one warning without URLs or the account id. The old prune at the next
     check stays as the fallback.
   - The response shape does not change.
4. **Every other way a site leaves the watchlist.** Find them all. Handle each the same way, or
   say in your report why it needs nothing. Start with:
   - `PUT /api/v1/competitors/saved` (`src/api/intel.py`, line 131) when the new list drops a
     site;
   - `PUT /api/v1/account/workspace` (`src/api/accounts.py`), if a page can drop competitor
     entries through it;
   - setup's "Not similar" and Profile's "Sites you watch".
5. **A check that finishes after the removal must not bring the row back.** The manual check
   (`src/api/intel.py`, around line 733) and the weekly run (`run_scheduled_watchlist_checks`,
   around line 793) build their keep list before crawling.
   - Before `save_checks`, re-read the workspace's current sites and drop the results and keep
     URLs for sites no longer listed.
   - Reuse a read the code already makes where you can. Add at most one read per account per run.

## Tests

- **SQL (PGlite):** extend `tests/watchlist_sql.mjs`, or add `tests/watchlist_forget_sql.mjs`
  beside it and wire it in the same way (find how `watchlist_sql.mjs` is run: the Makefile, a
  pytest wrapper or `run_checks.sh`). It must show:
  - only the named sites for that account are deleted; other accounts and other sites stay;
  - the schedule row is unchanged;
  - an empty list deletes nothing, and 51 URLs are refused;
  - anon and authenticated can't execute it, and service_role can;
  - the rollback drops the function.

  Run it with `BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite`.
- **Python**, with the Supabase client faked. Extend `tests/test_auto_watchlist.py` or add
  `tests/test_watchlist_forget.py`:
  - removal calls the RPC once, after the save, with the normalized removed URLs;
  - no call when nothing was removed, when the save fails (409 twice, or a 5xx), or when the
    site is still in the other list;
  - a failing or missing RPC still gets the normal removal response;
  - the `PUT /competitors/saved` drop, and every other path you handled;
  - the late check: a site removed while a check runs doesn't come back in its save.
- Run ruff, your new tests, `tests/test_auto_watchlist.py`, `tests/test_auto_watchlist_e2e.py`
  and the tests for every module you change. Do not run the full gate (`make check`); the
  coordinator runs it.

## Mutation checks

At least 5, covering:
- the route's order (forget before the save);
- the still-listed site;
- the failure path;
- the late check;
- the SQL function's account filter.

For each, change the code and see a test fail. Then restore the file from a copy you made first,
never with `git checkout`, `git restore` or `git stash`. Keep the script at
`scripts/watchlist_forget_mutations.py`. It must do nothing when imported: all work goes under
`if __name__ == "__main__":`.

## Do not edit

- `supabase/migrations/watchlist_checks.sql` or any other applied migration.
- `docs/launch/NAV_GO_LIVE.md`, `AGENTS.md` and `docs/launch/CODEX_*`. Codex and the coordinator
  are editing them. Put your go-live lines in your report instead.
- The legal pages.
- Codex's open work (PR #106 and its paid refresh follow-up):
  - `src/services/growth_memory*.py`;
  - `src/services/campaigns.py`, `src/services/research_posts.py` and
    `src/services/voice_profile.py`;
  - `src/api/run_owner.py`, `src/api/voice.py`, `src/api/content_plan.py` and
    `src/api/research_targets.py`;
  - the static pages.
- In `src/api/intel.py`, change only the functions named above. PR #106 changes its imports and
  `analyze_competitors`.

If a fix seems to need one of these files, stop and put it in your report.

## Rules

- Read `AGENTS.md` first: "Shipping rules", then sections 6, 7, 10 and 11.
- Never read anything inside `.git` with file tools, and stay inside this worktree. Use git
  commands for git.
- **The repo is public.** Never read `.env`. Use synthetic test data only.
- No hosted SQL, flags or env vars, paid or live calls, emails, deploys, or anything on
  `*.vercel.app`. The coordinator asks Nav before the SQL is applied.
- **Writing:** no em dashes anywhere you write; plain words; never invent numbers.
- **Tools:** Python is `/Users/nav/meta-smb-gtm/.venv/bin/python` and ruff is
  `/Users/nav/meta-smb-gtm/.venv/bin/ruff`. Export `NO_PROXY=127.0.0.1,localhost` and
  `PYTHONDONTWRITEBYTECODE=1`.
- **Commits:** commit everything on your branch, each with a body that says why. Do not push: the
  coordinator pushes and opens the PR. Leave nothing uncommitted.

## Report

Write `docs/launch/ANTIGRAVITY_WATCHLIST_FORGET_JAN01.md` with:
- what removal does now, and the retention rule as a short list:
  - one row per site, holding the latest check only;
  - deleted on removal once the SQL is applied;
  - deleted with the account;
  - what a paused account keeps;
- every removal path and what you did with it;
- the SQL file's SHA-256 (`shasum -a 256`) and the go-live lines for Nav: apply
  `watchlist_forget.sql`, check it with read-only SQL, then set the flag;
- the exact test commands and results, and the mutation results;
- anything left open.
