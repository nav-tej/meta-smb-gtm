# Setup runs — Codex, December 6

## Initial checkpoint
- Branch codex/setup-runs-dec06 from872836f; worktree /Users/nav/muse-worktrees/setup-runs-dec06. Read AGENTS,HANDOFF_DEC06 and assigned brief. Exclusive scopes preserved; no seller_profile/welcome/profile UI edits.
- SQL worker Locke owns setup_runs migration/rollback, deletion handlers/registry and localPGlite tests. Runtime worker Turing owns setup_steps/research_run and focused tests. Coordinator owns ingest/YouTube admission, reserve_public_work wording, runbook step7 and integration verification.
- No liveMuse calls, hostedSQL, env/flags orVercel changes. Tests local127.0.0.1 andPGlite only.
- Plan: account-keyed2call/$0.25ledger with fenced120slease, legacymax migration onadmission, settle independentlyofworkspace save; reruns do notspendfreebudget. Similar-site admission denial preservespaidmarket result.
- All verification pending: focused tests, five mutations, fullgate, bothaudits and8contracts. Next: implement/test disjoint slices, integrate andreview, commit/pushcheckpoints thenPRinto integration.

## Scan checkpoint
- Storefront import resolves an optional server session and passes it to admission; guests remain supported. YouTube oEmbed admission passes its existing verified account. reserve_public_work's two requested messages now use we; no other wording changed.
- tests/test_setup_scan_admission.py:8 passed (offline real routes, mockedHTTP/auth), verified/guest/unverified identity and refusals beforefetch. Required dropped-account mutations foringest andYouTube both caught/restored; /tmp/setup-runs-mutation-{ingest,youtube}.log.
- Runbook step7 updated with setup_runs.sql thenaccount_deletion.sql order, no guestcarryover, failclosedbehavior, scan prerequisites androllback review. SQL/runtime workers stillactive; fullverificationpending.
