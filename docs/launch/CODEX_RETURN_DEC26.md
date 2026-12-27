# Muse first post and return visit

## Pick up here

Dec 26, 2026, evening PT. Use `codex/growth-return-dec26` in
`/Users/nav/muse-worktrees/growth-return-dec26`. It starts from #79 at `b3d6da2`
and includes the combined local work from `results-starter-dec26` as of 6:35 PM.
That source worktree and its index were left intact. The [earlier checkpoint](CODEX_CHANNEL_LEARNING_DEC22.md)
explains #78, #79, #80, the Dec 25 reconciliation and 211 focused checks.

Use **one combined PR** into `claude/ux-gap-ad-loop-nov17`. This branch includes
[Claude's #79](https://github.com/nav-tej/meta-smb-gtm/pull/79) in its history and the
Results parity changes from [#80](https://github.com/nav-tej/meta-smb-gtm/pull/80) in
its files. Applying #80 again would risk losing the correction form. The older
`codex/results-starter-dec26` checkout is a checkpoint. The production baseline
when this work began was [#78](https://github.com/nav-tej/meta-smb-gtm/pull/78) at
`15bda31`.

## Assignments

- Codex integrates and verifies the combined build. Keep a creator's chosen goal from the
  starter through account save, first report, follow-up, correction and Home advice.
  The first post's words stay in the browser.
- Direct Claude Code assignment, `claude/return-report-dec26`. Check how saved starter posts
  and corrected answers affect publication and week two reporting without inferring a
  missing setup date. The CLI returned a usage limit before beginning. A Codex subagent
  picked up this bounded task in the same isolated worktree. Both reports and eight
  regression cases are included here.
- Direct Antigravity assignment, `gemini/starter-recheck-dec26`. Exercise the 375 and
  1440 px Home return link for a saved unknown answer after setup changes, save zero and
  reopen. Agy delivered [the test](../../tests/test_starter_recheck_e2e.py) and passed
  both sizes locally. Agy and an independent Codex reviewer spotted a redundant prompt
  after zero. Codex fixed it and added two assertions to Agy's test.
- A Codex subagent extended the Create and whole-loop browser tests. A second review
  caught a product sale being relabeled as a book sale after a profile change.
  The tests now cover both directions.

## What a seller can do

1. Mark their first post published in Create. Their account keeps the title, channel,
   date, derived ID and one of six goals. Repeating the action preserves the first date
   and goal while that post is retained. Keep post text out of the save request.
2. Open Results on another device. A call asks for bookings, a subscriber post asks for
   signups, and order and copy labels follow the original offer. Buyer messages and
   qualified replies have separate questions and share the inquiries count.
3. Report an unknown number. After the review window, Home and the Monday plan link to
   the original question. Correct it in place. A reported zero is a measured answer.
   A later setup change guides the next post. It never changes the goal of an existing
   typed answer. Edits and retries preserve a single result and its original date.
4. For an active campaign, compare posts from the last 28 days for the same audience,
   offer and goal. Only suggest a channel experiment if every eligible post on that
   channel was measured and at least two were positive, including the latest one.
   A missing report remains a gap. Starter posts stay outside campaign comparisons.

## Reporting boundaries

- A saved starter counts as a publication at the earliest recorded post date. It
  cannot establish when setup was delivered. A linked correction in week two can
  count as returning activity. A copy, a view or a retry cannot establish a second post.
- The first explicit goal measurement has its own timestamp. A correction must never
  move that milestone back to the date of an unknown report.
- Only the newest 12 saved starters remain available for post attribution. Older
  results keep their own title and counts. A starter saved before this change without
  a goal uses setup at its first report.
- This validates how the product records self-reported outcomes. There is no observed
  improvement in signup conversion, revenue or distribution yet. Compare cohorts
  from signup through first publication, first measured result and useful second week
  using `scripts/creator_test_report.py` and `scripts/cohort_report.py` once released.

## Verification and handoff

Dec 26 local verification passed **2,467 tests across 222 files** with PGlite and
localhost Chromium. The final groups were `unitFinal` (2,133), `browser1` (70),
`browser2` (105), `browser3` (79), `repeat0a` (57) and `repeat0b` (23). The last
two groups replace `browser0`, where a browser assertion still expected four orders
for an author after the UI started saying four copies sold. No skipped tests.
The only warning in the final summary was Pillow's oversized image fixture.
Ruff lint and formatting, JavaScript syntax, both launch audits (27 and 20),
eight Node contracts and Git whitespace checks passed.

Use `make check` with the repository virtual environment, PGlite and localhost proxy
exclusions described in AGENTS.md. The focused return tests are
`test_starter_recheck.py`, `test_starter_recheck_e2e.py`, `test_starter_posts_e2e.py`,
`test_starter_return_report.py`, `test_result_corrections.py` and `test_channel_learning.py`.
Use localhost for all browser automation.

Nine isolated mutations caught missing or ignored starter goals, a duplicate prompt
after zero, a generic email link, stale next-post guidance, duplicate publications,
lost corrections, incomplete channel coverage and missing experiment suggestions.
The mutation runner and logs are in
`/Users/nav/muse-worktrees/.coordinator/logs/growth-return-dec26/checked/`.

Claude coordinates the final review and release checks. Use this branch's exact
commit for the preview and recheck after any edits. No separate PR is needed for
the earlier working tree or Antigravity's test.

Claude's parallel work on pasted links and unfinished draft prompts is separate.
Reconcile any new edits against this branch, especially the current `today.js`
starter save and asset version. The previous follow-up branch used an older file.
Keep explicit seller links distinct from links selected automatically. The suggested
Copy confirmation and changes to the wording of draft prompts are outside this build.

No approval for production release, database changes or external communications is
implied by these assignments.
