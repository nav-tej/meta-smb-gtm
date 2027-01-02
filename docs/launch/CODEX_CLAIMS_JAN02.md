# January 2 · Setup claims and watched sites

Read [release rules](../../AGENTS.md) and [the January 1 handoff](CODEX_SETUP_JAN01.md).
Check the remote heads and the live deployment again when resuming.

## Where #110 landed

Antigravity rebased #110 onto `aae4403` as [#112](https://github.com/nav-tej/meta-smb-gtm/pull/112).
[Release #114](https://github.com/nav-tej/meta-smb-gtm/pull/114) put it on main at `a033d0d`.
Keep #110 closed. The seven service files it changed match the rebased versions, including
`research_posts.py`. The draft variety code matches `aae4403`, which keeps valid headline
openings without a period. Do not reintroduce `claude/rc-jan01b`.

On January 2 at 1:22 AM Pacific, GitHub's status for `a033d0d` and the production alias
both pointed to `dpl_5nG8iDpFYfoSHBWGype6AB1hkft2`. The signed-out release check passed
35/35 with logs, cron, research and watchlist on and lifecycle off. A read-only catalog
check confirmed that `muse_watchlist_forget(uuid,text[])` exists. Of the three application
roles checked, only the service role can execute it. No repeat migration is needed.
This check did not delete live data.

## Follow-up on the integration branch

The base is `9689472`, including Antigravity's #113 for extra-link scans. Its separate
[release PR #115](https://github.com/nav-tej/meta-smb-gtm/pull/115) was open at the time
of the check. Keep its reviewed commit separate from the new work until the coordinator
has checked the combined changes.

- `0b315fb` covers two ways unverified promises could return in a new draft. A line break
  could split a promise and a generated title could restore it after filtering. The copy
  fallback is now checked independently. The campaign still uses its original offer reference.
  Suggested lines use seller evidence for the chosen offer. Audience guesses and research
  bullets stay available to the writer without serving as proof. Offer matching keeps
  meaningful symbols and vowel marks. Existing drafts are unchanged.
- `3357ced` keeps independent storefronts on the same host separate in Profile and Setup.
  Before the fix, the Profile fixture showed five stores as two and the Setup fixture
  requested six URL removals instead of three. The tests check the exact URLs, the two
  saved lists and the history deletion request, including a conflict retry and a later save.

## Verification and limits

Use demo mode, empty model credentials and local PGlite. Run the full gate and both launch
audits. The focused tests are `test_call2_answers.py`, `test_research_to_result_e2e.py`
and `test_remove_site_ui_e2e.py` under `tests/`. The local browser journey adds synthetic
unsupported claims to the model reply and checks the saved copy again after a rerun.
It keeps the original expected wording for the service, art and author fixtures.

The offline mutation scripts `scripts/evidence_followup_mutations.py` and
`scripts/remove_site_ui_mutations.py` caught 30/30 and 10/10 changes respectively.
Check the PR for the full suite and the preview matching its head. Keep customer replays,
operator data and credentials out of Git.

These English checks cover known patterns. They cannot verify arbitrary prose. The tests
measure behavior on fixtures, with no paid generation or real email. Conversion and
distribution effects still need to be measured.
