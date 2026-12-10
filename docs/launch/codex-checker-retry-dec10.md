# Brief (Codex): the release checker retries a failed transport once (Dec 10)

Coordinator: Claude. This is a small fix in Codex's own `scripts/release_check.py`, made while
Nav is away.

- **Branch:** `codex/checker-retry-dec10`, already checked out in your worktree.
- **One PR** into `claude/ux-gap-ad-loop-nov17`. Claude commits, pushes and opens it, because
  your sandbox keeps `.git` read-only and has no network.

## The problem

On Dec 10, preview checks through `--transport vercel` failed three times with a different single
"request failed" each run (`muse-shell.css`, then `account.js` and `digest-signup.js`, then
`today.css`). Every check passed across the runs, and the deployment was fine. Each request
spawns `vercel curl` (`Transport.request`, timeout 30 s), and under load on this Mac one spawn
sometimes fails.

## Do

In `Transport.request`, retry a request once, after about a second, only when the transport
itself failed:
- the subprocess raised `TimeoutExpired` or `OSError`;
- it exited non-zero without HTTP status output;
- its output can't be parsed into a status.

Never retry when an HTTP status came back, whatever it is: a 500, 404 or 403 is an answer the
checks judge.

Never retry a request that could change state twice. Every request the checker sends today is a
GET or a mutation the server refuses (401, 403 or 404). Keep it that way: add a comment, and a
test that every POST, PATCH, DELETE or PUT path the checker sends expects a refusal.

The local transport, if it shares the code path, gets the same rule.

## Tests and mutations

Add tests in `tests/test_release_check.py` that mock `subprocess.run`:
- a timeout, then 200, passes, in two calls;
- two timeouts fail with "request failed";
- a 500 is never retried (one call);
- an unparseable output, then 200, passes.

**Mutations** (each must fail a test):
- M1, retry on any status;
- M2, no retry;
- M3, retry more than once.

The existing tests in that file start a local server, which your sandbox blocks. Run the new
mocked tests, and Claude runs the whole file.

## Rules

- **Writes:** only inside your worktree.
- **Python:** `/Users/nav/meta-smb-gtm/.venv/bin/python`.
- **Lint:** `ruff check .` and `ruff format --check .` must pass.
- **Never:** network calls; reading `.env` files.

## Report

Write `docs/launch/CODEX_CHECKER_RETRY_DEC10.md` (what changed, tests, mutation list); your final
answer repeats it briefly.
