# Claude subagent brief: open the first-visit starter in Create

Dec 22, 2026 (night). Branch `claude/starter-in-create-dec22`, worktree
`/Users/nav/muse-worktrees/starter-in-create-dec22`, base `claude/rc-evening-dec22`. Read
[AGENTS.md](../../AGENTS.md) and [CLAUDE_FIRST_VISIT_DEC22.md](CLAUDE_FIRST_VISIT_DEC22.md) first.

## Why

A visitor's first post is reviewed in setup, but it can only be copied. The next step is the
editor: Create (`/today`), with the visitor's own words already in it.

## What to build (`today.js` and its tests only)

- **`/today?from=starter` opens the starter** for the signed-in owner. Setup saved it under
  `muse.starter.v1:<owner>`; it is checked the same way as in `welcome.js` (`validStarter`).
  Create gets:
  - the offer title as the item;
  - the opening and the customer action line as the draft;
  - the channel when Create offers it;
  - the action's link as the destination, never a place to share.
- **One time only.** Reopening the same link must not overwrite a newer draft:
  - remember the starter's `flow_id` as applied on this device;
  - an edited draft wins.
- **When the link fails:**
  - no starter for this owner, or another owner's starter: Create opens as usual, with one
    plain line;
  - a guest who signs in is the same as an owner;
  - signed out: the existing "Sign in to open …" pattern.
- **No business copy in the URL.** Only `from=starter`. No new API calls, no model calls.
- **Events:** reuse the existing ones. If you add one, enum values only, plus a row in
  `EVENT_AUDIT_DEC09.md`.

Do not edit `welcome.js`, `progress.html`, `campaign-workspace.js` or `muse-shell.js`
(Antigravity owns them this round). Claude adds the "Open in Create" link to setup's starter
panel after your PR merges, so note the exact link to use in your report.

## Rules

Same as the coordinator's rules in AGENTS.md:

- no SQL, flags, env, paid calls, emails or deploys;
- browser tests on `127.0.0.1` only;
- never push to `main` or the integration branch, never force push, never `--no-verify`;
- restore mutations from a copy, never `git checkout --` on uncommitted work;
- copy says "we", no em dashes;
- bump `today.js`'s version on every page that loads it, and update the pins.

## Proof

- A browser test, `tests/test_starter_in_create_e2e.py`. It seeds the owner's starter key, opens
  `/today?from=starter` at 375 and 1440 px, and checks:
  - the fields;
  - a second open does not overwrite an edited draft;
  - another owner's starter is ignored;
  - a place to share is refused as the destination;
  - signed out.
- Rerun the Create browser suites.
- At least four mutations caught, each with its test.
- **Report:** `docs/launch/CLAUDE_STARTER_IN_CREATE_DEC22.md`. Commit, push the branch, and open
  a PR into `claude/ux-gap-ad-loop-nov17` with `gh pr create`.
