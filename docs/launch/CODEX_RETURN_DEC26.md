# Muse first post and return visit

**Dec 27 update.** #81 is in the integration branch through #82. Continue from
[the return and result handoff](CODEX_RETURN_DEC27.md). The notes below describe
the Dec 26 build.

## Dec 26 handoff for PR #81

Use [the PR branch](https://github.com/nav-tej/meta-smb-gtm/pull/81) for the
combined changes. The channel recovery worktree is
`/Users/nav/muse-worktrees/channel-recovery-dec26`. Its base is Claude's
`adf50bf`, which already contains `1d0e74e` and #79. If a release branch is at
`adf50bf`, the remaining change is the follow-up after that commit. Keep Claude's
seller-entered links and owner-loading changes when combining the branches. Check
the campaign script version in `profile.html` and `test_whole_loop_e2e.py`.
Claude coordinates release. Use the exact final combined commit for verification.

### What changed after the first preview

1. Claude's server review fixed four issues on `adf50bf`. It limited rechecks
   for older results, guarded repeated device starters, aligned the next question
   with the next campaign post and restored missing setup posts to channel totals.
2. Codex reproduced a second path. Profile constructed links when the server
   returned none. A new save through an old link could turn a single report of
   140 people reached into 280. This build makes the server responsible for
   each post's available action. Profile shows **Update result** for editable
   answers, leaves older matches visible without an edit link and rejects a
   conflicting new save from a stale form. Older unkeyed clients are unchanged.
3. A seller can now act directly on incomplete channel totals. For example, when
   Pinterest shows one of two posts counted, **Record orders for Pinterest** opens
   the most recent eligible missing count in this campaign. A measured zero closes
   the reminder. A later correction still edits the same answer. The next experiment
   in Create updates when the channel has enough evidence.

Antigravity reproduced the Profile fallback on `adf50bf` and supplied
`tests/test_campaign_recheck_links_e2e.py`. Codex extended it to check actions
beside drafts and channel totals, and ran it on the fix at 375 and 1440 px.
Codex subagents covered the stale submission guard and channel boundaries.
The additional direct Claude Code review hit its CLI usage limit. Claude's
independent review and server commit above were available separately.

The original `1d0e74e` preview passed all 28 release checks with cron off. Those
checks cover hosted routes and configuration. The account journeys run on localhost.
The repeatable local checks for this follow-up use the same tools as below.
The local logs are in
`/Users/nav/muse-worktrees/.coordinator/logs/channel-recovery-dec26/`.

The local follow-up passed 2,516 tests in 226 files. The unit group had 2,180,
the four browser groups had 80, 70, 105 and 79, and Agy's two new browser tests
ran separately. No skips. Both launch audits passed (27 and 20), as did eight
Node contracts, Ruff, JavaScript syntax, Git whitespace and seven isolated mutations.
The mutation cases exercise stale links and older clients, legacy results, original
campaign attribution, the review window, zero and ordering of missing counts.

### Combining Claude's parallel changes

The local integration rehearsal used the Dec 26 working copies of
`claude/typed-links-dec26` and `claude/ui-fixes-dec26`. Their script versions
overlap on adjacent lines. Keep these references together when reconciling
`src/api/static/index.html`, `profile.html` and the script assertions in
`tests/test_whole_loop_e2e.py`, `test_market_workspace_e2e.py`,
`test_draft_evidence_e2e.py` and `test_typed_results_ui_e2e.py` if the files
are still at those revisions. Refresh the versions for any further asset edits.

| Script | Version in the rehearsal | Change |
| --- | --- | --- |
| `campaign-workspace.js` | `20261226-recheck1` | Server-supplied links, missing counts, copies and new-subscriber labels |
| `welcome.js` | `20261226-uf1` | Home wording from Claude |
| `demo-run.js` and `today.js` | `20261226-tl1` | Seller-entered link handling from Claude |

The PR itself contains the campaign script change. Claude's other working-copy
changes stay on their own branches. Verify the final release commit separately.

## First combined build at `1d0e74e`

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
