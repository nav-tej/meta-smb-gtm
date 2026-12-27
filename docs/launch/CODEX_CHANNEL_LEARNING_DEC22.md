# Muse channel history and result corrections

## Resume here

Continue in [the combined Dec 26 handoff](CODEX_RETURN_DEC26.md) on
`codex/growth-return-dec26`. This file records how the earlier branches came together.

### Checkpoint before the saved-goal changes

**Dec 26, 2026 · 6:34 PM PT · local checkpoint** in
`/Users/nav/muse-worktrees/results-starter-dec26` on `codex/results-starter-dec26`.
The branch tip is Claude's [#79](https://github.com/nav-tej/meta-smb-gtm/pull/79)
at `b3d6da2`. The combination of #79 and Codex's `23f8915` is in the working tree.
It has both staged and unstaged changes plus a new test. Read `git status -sb`,
`git diff --cached` and `git diff` before editing. Checking out the tip alone misses
the work. Do not reopen the Dec 24 branch as a separate implementation.

| Area | Verified state |
| --- | --- |
| Production | Vercel CLI resolved the production alias to the Ready deployment `meta-smb-3ed0h3pi3` of [#78](https://github.com/nav-tej/meta-smb-gtm/pull/78), `15bda31`. GitHub main and the integration branch match. The setup goal now reaches creation, recommendations and follow-up. |
| Antigravity | [#70](https://github.com/nav-tej/meta-smb-gtm/pull/70) and [#72](https://github.com/nav-tej/meta-smb-gtm/pull/72) shipped through [#65](https://github.com/nav-tej/meta-smb-gtm/pull/65). The old #63 proposal uses a different schema. No newer Agy PR appeared in this check. |
| Claude Code | #79 is open for saving posted starters and connecting Home to Results. [#80](https://github.com/nav-tej/meta-smb-gtm/pull/80) is open against the older night branch. Its `progress.html` and `test_results_parity_e2e.py` match `6669e4b`, already used to build the local integration. Preserve the local corrections and goal handling when integrating. |
| Codex | The local combined work adds corrections, per-channel coverage, goal and report timing, and a single experiment in Create. #79's preview result does not validate the combined work. |

The initial Dec 24 suite had 2,213 passes and one failure in `test_steer_voice_progress`.
That work is captured in `f790dcc` and superseded by `7770b7d` (2,342 passes on Dec 25)
and `23f8915` on the Dec 26 release. The Dec 26 first pass had a setup-goal failure
that passed in the focused rerun. These are separate builds.

**Latest check on the combination.** 208 focused checks passed before the starter follow-up.
Home now has a direct recheck link for a typed starter answer once a number is due.
If setup changed, Home names the old question separately from what to count on the next
post. A correction's save time determines recency. Added `tests/test_starter_recheck.py`.
The rerun passed 211 checks including the starter browser flows, channel experiments,
corrections, retry guarantees, cache, setup and the prior voice-progress failure. Ruff
lint and format checks and both Git whitespace checks passed. No combined full gate,
preview or release yet.

**Follow-up.** The combined branch now saves the starter's goal and keeps it across
setup changes. Agy verified the return visit on localhost. The current handoff above
supersedes the earlier assignment and release plan.

### Prior checkpoint

**Dec 26, 2026 · Local integration on `codex/results-dec26`** in
`/Users/nav/muse-worktrees/results-dec26`. This branch starts from `15bda31` (PR #77)
and includes the work saved at `7770b7d`. The Vercel production alias pointed to
`15bda31` when checked. This branch still needs its own preview before release.

Setup supplies one goal to Create, Profile, the digest and the weekly plan. A goal the
seller types takes precedence. For a consultant with no specific count in setup,
Results asks for inquiries. A campaign link without a post uses the campaign's own
goal when it has a count. Once a linked result is saved, its original question
survives setup changes. An older order count remains editable on a services account.

The browser regressions in `tests/test_result_corrections_e2e.py` change setup in
another tab after recording zero inquiries. `tests/test_results_parity_e2e.py` covers
a subscriber campaign, returning to a fresh form, and correcting an older order.

### Dec 25 baseline

The previous integration is saved on `codex/reconcile-dec25` at `7770b7d`.
The base was `claude/rc-night-dec22` at `c5f8dd0`. The local branch combines the Dec 24
server and frontend follow-ups, Results parity at `6669e4b`, and the channel and correction
snapshot at `f790dcc`. The original parity worktree still has an unfinished merge. Its
untracked report and screenshots stay in that worktree.

[PR #75](https://github.com/nav-tej/meta-smb-gtm/pull/75) at `ec5266d` passed 26 checks
on its own Vercel preview and shipped in PR #65. The local branch keeps the
buyer-link behavior for setup, campaign and profile items using the Dec 24 helper,
plus the PR's browser regression cases and a check for equivalent addresses.

### Customer journey

1. A signed-in creator can open their device starter in Create. The link to Results carries
   the starter marker only while the same saved starter and offer are still open. The
   owner's local starter determines the question. A booked call means a booking.
2. A campaign draft carries its original goal. Setup drafts use onboarding. The result keeps
   its question when settings change. Leads can record inquiries and bookings separately.
3. The first answer can be unknown. The seller can return from Home, the campaign or the
   Results timeline, add the missing number or correct an existing one. Saving preserves the
   original row, date, minutes and any omitted counts. Zero is a measurement. An earlier tab
   must reload if another tab already saved a change. A retry is not another conversion.
4. A campaign shows reported orders, signups or inquiries per channel alongside measured
   and posted counts. It compares the last 28 days of the same owner, offer, audience and goal.
   A channel experiment needs complete coverage and at least two positive posts, including
   the latest one. These are conservative product choices, not evidence of incremental sales.
   The Dec 23 rules still govern missing reach, clicks, checkout and booking follow-up.
5. Creator and cohort reports use the time the goal was first counted. A later correction
   can show a return without assigning that result to the original week.

### Integration checks

- At 375 px, the correction test changes an unknown result to zero, then to a measured
  value. It also reopens a starter after local storage is cleared and refuses access
  from another account. The parity tests check keyboard entry, retries, link warnings,
  totals and incomplete revenue at phone and desktop widths.
- The Results form requires a typed saved record before counting an account save.
  An empty success response leaves the form open and emits no success event.
- The pre-setup brief check keeps Home's dashboard banner separate from the editor notice.
  An editor can resume after setup finishes in another tab.
- Create checks the campaign structure's prompts before copying or marking a post as
  posted. This check runs in the editor. The existing server API still accepts reports
  of posts published elsewhere.
- For an author whose setup goal is `readers`, Results asks for copies sold. The campaign
  comparison only runs for goals with a specified measure. A broad `readers` goal does
  not produce a cross-campaign recommendation.

## Earlier work

**Dec 22, 2026 · 23:54 PT · implementation in progress.** Campaigns now include goal
snapshots, 28-day coverage and explicit recheck links. The Results page can revise a linked
answer. The save checks the previous result ID and revision, keeps omitted numbers and the
initial date, then returns a summary of the saved snapshot. Create displays the goal counts.
Static review found a further gap when a device starter lacks a post ID. The form owner is
adding a correction via that account's saved outcome ID. The reporting owner is updating the
creator and cohort reports to use the recorded goal and when it was first counted.
Earlier Ruff formatting and JS syntax checks passed before the latest edits. Recheck the
final diff. The combined branch has no runtime test result yet.

**Dec 22, 2026 · 23:48 PT · Codex working on `codex/channel-learning-dec22`.**
Use `git status -sb` and `git log -5 --oneline` in the worktree named
`channel-learning-dec22`. The integration branch was `9382e5a` with #64, #66 and #67 merged.
Use its `measured` and `status` contract. The earlier #63 and #68 contracts are superseded.
The local starting point `8bd4cb6` combines Antigravity's #70 (`bff1608`) with Claude's
#69 (`0f89fd1`), keeping both script versions in today.html. Both PRs were open at pickup.
This branch belongs after those two. Claude coordinates integration and release.

Nav wants a creator's next visit to reflect their own earlier sales, signups and distribution.
The [strategy and demo](https://github.com/nav-tej/meta-smb-gtm/pull/62) and the
[previous API investigation](https://github.com/nav-tej/meta-smb-gtm/pull/68) explain the context.

- Codex owns campaign and outcome models, services and routes, Home, Create, cache references
  and this record. Handle rechecking the right post, protecting previous numbers on correction,
  and preserving a starter's goal on the trip to Results.
- The three parallel assignments cover `src/services/channel_learning.py`, the campaign card
  in `campaign-workspace.js`, its CSS and profile.html, and `progress.html` for goal selection,
  stale accounts and corrections.
- The initial review found one result can be counted twice while the earliest answer still drives
  the next change. A starter also has no post ID and therefore opens the legacy form.
- Next wire the projection and correction rules into the same owner workspace. Inspect the
  combined changes and record evidence here. No check result on this branch yet.
