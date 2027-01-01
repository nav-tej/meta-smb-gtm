# Antigravity: a Remove button for every watched site (Jan 1)

**Branch** `gemini/remove-site-ui-jan01`, from `b4ae893` (integration; Release PR #105).
**Worktree** `/Users/nav/muse-worktrees/remove-site-ui-jan01`. Work only here.

## Why

Your stored-check deletion (`ANTIGRAVITY_WATCHLIST_FORGET_JAN01.md`) makes every server route that drops a
site delete its stored weekly checks. Your report found that no screen offers a plain way to remove a
watched site:
- Profile's "Sites you watch" (`src/api/static/profile.js`) shows Remove only for old example
  directories (clutch.co, upwork.com, toptal.com);
- setup's Market step (`src/api/static/welcome.js`): after Continue has saved a site, "Not similar" or
  unticking "Watch for changes (free)" on a later visit only changes flags in the page.

The privacy policy says removing a site stops its checks and deletes them, and weekly checks go on after
this release. Sellers need a visible way to remove a site first.

## What to build

1. **Profile, "Sites you watch":** every watched site gets a Remove button.
   - It's an outline or text button, never filled (one filled button per view).
   - It calls `POST /api/v1/competitors/saved/remove` with `{urls: [<site url>]}`, `X-Muse-Owner` set to the
     owner the page loaded for, and the existing cross-site headers the page already sends.
   - Success: the row leaves the list, and the status line says "<site name> removed from your watchlist."
     Don't promise when stored data is deleted.
   - It adopts the returned version and publishes it with `muse:workspace-version`, like every other save
     on `/profile` (AGENTS.md, "One workspace version").
   - A 409 gets one retry after a fresh read. Any other failure keeps the row and says "We couldn't remove
     <site name>. Try again."
   - Account or mode switched mid-request: ignore the late answer (compare the owner captured at the
     start, as `ownerAtStart` does elsewhere in `profile.js`).
   - The button's accessible name includes the site: "Remove <site name>".
2. **Setup's Market step, on a later visit:** when a site was already saved and the seller presses
   "Not similar" or unticks "Watch for changes (free)", call the same route for that site when they press
   Continue. Don't call it for a site that was never saved.
3. **No new calls on page load.** `tests/test_api_calls_per_page_e2e.py` ceilings must not move.

## Tests

- A browser test on a local `127.0.0.1` server at 375 x 812 and 1440 x 900, with Supabase faked:
  - remove a site on `/profile`: the row goes, the status line shows, the next context save doesn't 409;
  - a failed remove keeps the row and shows the retry line;
  - an account switch mid-request leaves the new account's list untouched;
  - setup's revisit: "Not similar" on a saved site removes it on Continue; a never-saved site makes no call.
- For every asset you change, bump its `?v=` on every page that loads it and update the test pins
  (`grep -rn "<asset>?v=" tests/`).
- Run ruff, your new tests, `tests/test_api_calls_per_page_e2e.py`, `tests/test_own_home_full_workspace_e2e.py`
  and the tests for every file you change. Don't run the full gate; the coordinator runs it.
- **Mutation checks:** at least 4. Use a script under `scripts/` that copies the repo to a temporary
  folder and mutates the copy (see `scripts/watchlist_forget_mutations.py`). It must do nothing when
  imported.

## Do not edit

Python under `src/` (the route already exists), SQL, the legal pages, `AGENTS.md`,
`docs/launch/NAV_GO_LIVE.md`, `docs/launch/CODEX_*`. Another Antigravity run is working on setup's draft
generation (server side); don't touch `src/services/research_posts.py` or `src/api/setup_steps.py`.

## Rules

- Read `AGENTS.md` first: "Shipping rules", then sections 6, 7, 10 and 11, and the browser guardrails.
- Never read anything inside `.git` with file tools, and stay inside this worktree. Use git commands.
- The repo is public. Never read `.env`. Synthetic data only.
- No hosted SQL, flags, env vars, paid or live calls, emails, deploys or `*.vercel.app`.
- Seller copy says "we", never "Muse"; no em dashes anywhere; plain words; never invent numbers.
- Tools: Python `/Users/nav/meta-smb-gtm/.venv/bin/python`, ruff `/Users/nav/meta-smb-gtm/.venv/bin/ruff`;
  export `NO_PROXY=127.0.0.1,localhost` and `PYTHONDONTWRITEBYTECODE=1`.
- Restore tracked screenshots your runs regenerate. Commit everything on your branch with a body that says
  why. Don't push.

## Report

`docs/launch/ANTIGRAVITY_REMOVE_SITE_UI_JAN01.md`: what the seller sees on each page, the exact test
commands and results, the mutation results, anything left open.
