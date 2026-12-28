# Return visits and result accuracy

## Dec 28 resume checkpoint

Nav requested an integration refresh of [#85](https://github.com/nav-tej/meta-smb-gtm/pull/85)
before the report and weekly checks in [the handoff](HANDOFF_DEC28.md). Claude released
#83 at `5418ad8`. This branch now includes integration `071b6f8`. All eight conflicts
were the same script version. The HTML and seven tests now use `20261228-return1`.
The campaign and quality checks merged without manual edits. Rerun all pytest
files, both launch audits, eight Node contracts, mutations and the preview before
marking ready. The PR will carry the exact commit and results. Local evidence lives
under `/Users/nav/muse-worktrees/.coordinator/logs/codex-dec28/`.
The notes below are the original Dec 27 record.

## Where to resume

Use `codex/return-results-dec27` in `/Users/nav/muse-worktrees/return-goals-dec27`.
The base is `70081d8` on `claude/ux-gap-ad-loop-nov17`. Claude included
[#81](https://github.com/nav-tej/meta-smb-gtm/pull/81) in
[#82](https://github.com/nav-tej/meta-smb-gtm/pull/82). The earlier local
`codex/return-goals-dec27` branch is a checkpoint from before that merge.
Do not reapply it or #80.

Claude owns [release #83](https://github.com/nav-tej/meta-smb-gtm/pull/83).
At the Dec 27 evening check, main was still `15bda31`. This branch does not
change production, run a migration, enable live research, send mail or call a
paid model. Verify the current refs again before coordinating a release.

## What to exercise

1. A seller marks a starter posted before completing setup, then signs in on a
   different device. Home and Results should offer the saved post and its own
   question. The post body stays in the original browser. An unknown answer can
   return for a recheck. A measured zero ends the reminder. Switching account
   or opening the sample shop clears the seller's action.
2. A device-only post with a result can reopen that answer from Create. Match
   one typed answer for the same owner, goal, title and platform. Exclude
   posts and campaigns with their own IDs. Ambiguity must never select a result.
   Long names wrap on a phone. The first 80 Unicode code points in a link
   must agree with the Results page, including an emoji at the cutoff.
3. Start logging two inquiries. Change setup to sales in a second tab and save
   the first form. The answer stays unsaved, with its notes and two inquiries
   intact. Review the new orders question, enter zero and confirm. Expect
   exactly one saved answer. The same transition from a subscriber count keeps
   a measured zero. If the seller chose “I don't know”, the hidden numbers stay
   out of the submission until they explicitly choose to enter numbers again.
4. Enter a public checkout URL with a route such as `#/checkout?item=kit`.
   Save, reopen and create the next draft. The seller's route survives. Automatic
   picks still exclude social links and saved distribution venues across campaigns.
   The quality report treats valid `seller` and older `edited` links as info on
   their original post. It omits invalid addresses from its output.
5. In the cohort report, count a qualifying campaign-only first publication once
   per account in the observation window. Keep a copy or download separate
   from a reported publication. The tests use synthetic records. They establish
   measurement behavior and do not establish a sales or conversion lift.
6. Open a different recommendation from Create. Even on the same offer and
   channel, it starts a new post with no old post, result or campaign ID. A
   different item can use its own link or a suitable shop link from the first
   ten saved slots. It must never inherit the old item's checkout. A link the
   seller edited for the same item survives when the new move supplies none.

## Contracts

- The optional `X-Muse-Expected-Metric` header is a precondition on first saves.
  The server still derives the actual metric from that owner's saved context.
  On a mismatch the response is HTTP 409 with a controlled
  `X-Muse-Current-Goal` value and no write. An owner mismatch never sends a
  question. A successful retry and a correction retain the original metric.
  A wording-only change on the same metric does not prompt. Older clients that
  omit the header keep their prior behavior.
- Reuse the existing owner-checked workspace read for the next action. The
  Results link contains only the saved post ID. A failed refresh retires an
  outdated suggestion. Never derive a saved post's primary question from a URL.
- Antigravity supplied the two-tab Chromium regression in
  [test_goal_switch_e2e.py](../../tests/test_goal_switch_e2e.py). Codex extended
  it for unknown counts. Codex subagents implemented and tested publication
  reporting, the link checks, device-only updates and Home recovery. Codex
  integrated those changes with the server precondition and Results UI.

## Adjacent Claude work

Keep the feature PR independent. A separate local trial in
`/Users/nav/muse-worktrees/return-trial-dec27` combines it with
[#84](https://github.com/nav-tej/meta-smb-gtm/pull/84) at `bc2d7ed` and
`claude/post-suggestions-dec27` at `c75aaa2`. That commit already contains
`claude/seller-asks-dec27` at `86bf6bb`.

When reconciling the branches, keep the pre-setup return in `welcome.js`
immediately before #84's conditional competitor section. Keep #84's shell and
folded controls. Choose fresh common asset versions for welcome, demo-run and
today in HTML and the corresponding browser assertions. Keep the suggested
posts and the Copy anyway interaction. Use a fresh full gate on the actual
combined commit before release.

The local trial at `83b1086` also shows the reconciliation for
`applyRecommendationHandoff`. Keep #84's post words, seller edits, business
name handling and product description. Reset the previous attribution after
checking for edits, then select the new item's link with the same exclusions
as the server. For the seller-asks test, choose a photo post to exercise the
separate Copy text action. A text-only LinkedIn post now has one primary action.
The first combined run found this hidden control, and the updated test passes
at 375 and 1440 px. This trial branch is local and separate from the feature PR.

## Verification and follow-up

The code commits are `48457eb`, `23b9878` and `9ecfdbe`. Local run logs and
file lists live under
`/Users/nav/muse-worktrees/.coordinator/logs/return-goals-dec27/final/`.
The PR tracks the final check totals and the hosted preview. The full gate
uses demo mode, synthetic workspaces, Chromium on localhost, PGlite, Ruff,
the two launch audits and the eight Node contracts. Keep screenshots generated
by the walkthroughs out of the PR. The preview checker runs with cron off.

All 14 targeted mutations were caught in a temporary copy. These cover changed
goals and corrections, first publication, seller routes, the quality checker,
linking a new recommendation, the shop link limit and seven existing channel
attribution cases. The new browser regressions live in
`test_goal_switch_e2e.py`, `test_device_starter_return_e2e.py`,
`test_recommendation_handoff_e2e.py`, `test_starter_return_results_e2e.py`
and `test_unfinished_starter_e2e.py`.

After release, compare the share of signups reporting a first publication,
week-two returns with a linked result, and reported orders or signups by
channel. Keep unknown counts separate from measured zeros. Count a correction
once. Check for enough reported posts before favoring a channel. No live
customer records were read for this work.
