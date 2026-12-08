# Codex brief: score the 10-creator test, then the server wording (Dec 8)

Coordinator: Claude. Branch `codex/creator-test-report-dec08`.

**Start only from an integration tip that has PR #32:**

```bash
git fetch origin
git merge-base --is-ancestor origin/codex/trial-pool-emails-dec07 origin/claude/ux-gap-ad-loop-nov17 && echo ready
```

If it doesn't print `ready`, Claude is still merging; tell Nav and wait. One PR into
`claude/ux-gap-ad-loop-nov17`.

**Not allowed:** hosted SQL, env or Vercel changes, live Muse calls, and real emails. Tests stay
offline and local.

## Why

Plan v2's riskiest-assumption test (`PLAN_V2_DEC01.md`, "The riskiest assumption") invites 10
creators. It passes only if:
- at least 7 finish setup in 10 minutes or less;
- at least 6 publish in week 1 without rewriting more than half;
- at least 4 engage in week 2;
- at least 2 click checkout.

Everything needed to measure that now exists:
- `research.started_at`, `posts_completed_at` and `feedback`, plus `first_posts[].posted`, in the
  workspace document;
- `edited_share` on `post_marked_posted` and `setup_completed` minutes, in PostHog;
- the Day-3 check-in answers, in `muse_private.lifecycle_emails` once applied;
- logged results in `document.outcomes`;
- checkout through billing.

Nothing reads it back yet, so Nav can't tell whether the test passed.

## 1. `scripts/creator_test_report.py` (operator-only, read-only)

**Input:**
- a local file of the invited emails (`--cohort path`, one per line), never committed;
- a date window.

**It reads, with the existing operator settings (`get_operator_settings`, as
`scripts/delete_account.py` does):**
- Supabase auth, for user ids;
- each workspace document;
- `muse_private.lifecycle_emails`, skipped with a note while the table is missing;
- billing checkout state, from whatever `src/api/billing.py` records.

**PostHog is optional:**
- read only when `POSTHOG_PERSONAL_API_KEY` and the project id are set in the operator's
  environment;
- use the read-only query API, never anything that writes.

**Per creator** (row label `C1`…`C10` in input order, never the email):
- the minutes from setup start to first posts, and whether that's 10 or fewer;
- the two answers;
- whether they published in week 1, and the `edited_share` bucket;
- whether they engaged in week 2: any logged result, Day-3 answer or own-workspace event from day
  7 to day 14;
- whether they clicked checkout.

**Totals:** against the four bars, with PASS / FAIL / NOT YET per bar.

**Rules:**
- Print to the terminal, or `--out` a local CSV outside the repo.
- Never write to the database, PostHog or Stripe.
- Never print emails, tokens or free-text reasons. The optional "why" from Day 3 is counted
  only.

**Tests:** `tests/test_creator_test_report.py` with in-memory fakes for Supabase, PostHog and
billing:
- the bars at their edges;
- a missing table;
- PostHog unset;
- no email in the output (assert it).

## 2. The release checker knows the new routes

Add `profile_confirm`: a signed-out `POST /api/v1/profile/confirm` answers 401, and a cross-site
POST answers 403. Extend `tests/test_release_check.py`.

## 3. The server wording rows you skipped on Dec 7

Apply the `src/api/*.py` and `src/services/*.py` rows of `docs/launch/HERMES_COPY_AUDIT_DEC06.md`.
Skip:
- `setup_steps.py`, `seller_profile.py` and `seller_memory.py` (Antigravity's);
- rows marked "Keep".

Use "live AI" for the paid switch, keep `tests/test_plain_server_errors.py` green, update pinned
tests in the same commit, and add a test that no seller-facing `detail` in those files starts with
"Muse" or contains an em dash.

## Mutation checks (report each)

1. The report prints an email: the no-email test fails.
2. A bar at its edge reads the wrong way (for example 6 of 10 passes the "7 finish" bar): the bar
   test fails.
3. `profile_confirm` accepts a 200 from a signed-out call: the release-check test fails.
4. One old "Muse couldn't…" message comes back: the copy test fails.

## Yours

- `scripts/creator_test_report.py` and `scripts/release_check.py`;
- server message strings in `src/api/*.py` and `src/services/*.py`, except Antigravity's three;
- your tests.

Don't edit `src/utils/sitemap.py`, `seller_profile.py`, `seller_memory.py` or `src/api/static/`.

## Report

`docs/launch/CODEX_CREATOR_TEST_REPORT_DEC08.md`:
- how Nav runs the report, with an example output from the fakes;
- the full gate, both audits, the 8 Node contracts and the 4 mutations.

Commit and push after each part, open the PR, and leave nothing uncommitted.
