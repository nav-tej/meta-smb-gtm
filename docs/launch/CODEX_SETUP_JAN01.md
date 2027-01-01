# January 1 setup and evidence follow-up

Read [the previous handoff](CODEX_HANDOFF_DEC31.md), [paid refresh checks](CODEX_REFRESH_JAN01.md)
and the latest [release instructions](../../AGENTS.md) before resuming. Recheck the remote
heads. Never infer a hosted setting from the presence of code.

## Release and ownership

- Antigravity released #105 at `b4ae893`. On January 1 at 11:23 AM PT, the production alias and
  GitHub commit status matched deployment `dpl_ECBgvDrJRd5x6A2WHFVHjRJCsVUL`. Codex ran
  `scripts/release_check.py --logs --cron on --research on` and got 35/35, including no
  server errors in the preceding 15 minutes. #106 and #107 are both ancestors of that
  commit even though the stacked #107 was closed on GitHub. No second merge is needed.
- Antigravity then recorded a production configuration update. The alias moved to
  `dpl_3iqj5FujrvGfjKNpuwY3YibQrjmP`. Codex repeated the same checks at 11:27 AM
  PT, again 35/35 with watchlist and lifecycle jobs off. A read-only catalog check
  found `muse_watchlist_save` and no `muse_watchlist_forget(uuid,text[])`. Recheck
  before any hosted migration or rollout. The growth memory switch alone does not
  enable automatic checks.
- On the original feature heads the offline gate passed 3,018 tests on #106 and 3,065
  on #107. Both passed launch audits (27 account, 20 browser), 11 Node contracts and
  their 34 preview checks. The mutation runs caught 14/14 and 28/28 respectively.
  Antigravity's subsequent review fixes are included in #105.
- Codex branch `codex/seller-statements-jan01` originally built on `claude/rc-jan01b` at `53fe60e`;
  all 9 commits were rebased onto `aae4403` (`gemini/pr110-rebased-aae4403`) preserving
  `aae4403`'s revision-3 `draft_variety.py`, `AGENTS.md`, and `profile_remove_and_evidence_mutations.py`,
  and bumping `profile.js?v=20270101-rm2` for the multi-tab removal fixes. The backend citation and
  legacy cleanup portions of Antigravity's #108 were adapted from `31f34ff` with tests.
- Changes here are limited to code, synthetic tests and documentation. Deployment,
  hosted SQL, flags, provider settings, real email and paid runs stay with the coordinator
  and the existing approval process. Verify the actual state of `watchlist_forget.sql`
  before promising immediate deletion of hosted rows.

## What sellers should see

1. Setup requests three drafts. If only one or two arrive, show exactly those drafts
   and the correct number. Keep the seller's offer, channel, and structure lineage.
   The third slot of a two-structure playbook keeps its distinct reviewed angle in
   new memory experiments. Existing experiments stay intact.
2. Check generated promises against accepted seller statements. An inferred audience
   description, a different offer or a competitor cannot confirm a claim. Apply this
   to setup copy, suggested openings, refresh experiments and previously saved
   suggestions considered for a new campaign draft. Keep useful sentences, try the
   next safe candidate and leave existing posts and seller edits untouched.
3. An opening inspired by a watched URL can show the site name and link. Ignore bad
   ports. Remove stale local check entries when the seller removes that site, retaining
   independent paths, ports and saved analyses.
4. Setup and Profile remove the URLs actually present in the saved lists, including
   www aliases. A success response with no removals shows an error. The retry path
   preserves a different site added from another tab.

Run `python scripts/evidence_followup_mutations.py "$PWD"` for 26 offline checks.
The runner copies source to a disposable directory. The new cases cover unsupported
claims, one- and two-post replies, third-angle selection and watched-site references.
Run `tests/test_remove_site_ui_e2e.py` at both widths with the local browser and
`tests/test_watchlist_forget.py` with PGlite. Check the PR for full gate results.

The claim filter targets English wording about universal outcomes and processes.
It cannot verify arbitrary statements. A paraphrase may have to be confirmed
again. These checks establish behavior on synthetic fixtures. They do not measure
live draft quality, signup conversion, distribution or sales.
