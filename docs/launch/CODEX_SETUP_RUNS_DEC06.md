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


## Resume checkpoint, December 6
- Coordinator resumed after interrupted workers; cbda8ff is confirmed on origin. Preserved all pending ledger/runtime/SQL/deletion changes. Hume now owns the remaining SQL read-budget RPC and local SQL verification; coordinator owns runtime tests and final verification.
- Focused runtime/admission/research-review tests: 23 passed, 1.19s (`DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= ... pytest -q tests/test_setup_run_ledger.py tests/test_setup_scan_admission.py tests/test_research_run_review.py`).
- Found and am closing a handoff gap: reruns call a read-only budget RPC absent from the draft SQL. Added runtime regression coverage for durable rerun totals and settlement failure cleanup.
- Previous account audit timed out navigating local pages and taking a screenshot; no acceptance claim from that run. Rerun both audits after review. Full gate, contracts and remaining mutations still pending.


## Verification checkpoint, December 6
- Account audit retry: **27 passed, 0 failed**. Guest audit retry: **20 passed, 0 failed**. Both run unchanged against loopback fixtures only; the earlier timed-out audit was not counted.
- All eight Node contracts passed (exit 0 each): editor_drafts_contract, account_ui_contract, today_studio_contract, muse_shell_resilience, ui_polish_contract, shared_get_contract, creator_journey_smoke, creator_studio_contract. The last receives `src/api/static/creator.js`.
- SQL worker completed and released ownership. PGlite: **23/23**; focused deletion + SQL pytest: **29 passed**. Added a third, read-only `muse_read_setup_budget` RPC so seller-run reruns report durable free totals without mutating them; legacy totals remain preserved in responses. The two mutating RPCs are reserve and settle.
- Required mutations: **5/5 caught and restored**: document-only budget and failed-call count (in-memory SQL mutations); skipped similar-site admission (source restored in finally); dropped ingest account; dropped YouTube account. SQL mutations execute the actual migration text, not string-only assertions.
- Full `make check` running, session 69766, output `/tmp/setup-runs-gate.log`, 1302 tests collected. No final full-gate claim yet. Next: inspect the result, fix any failures, commit/push, open the integration PR.

### Limits and rollout
- No live Muse calls, hosted SQL, env/flag changes or Vercel changes. All API clients in verification are mocked; browser fixtures block external traffic.
- Local execution without accounts uses the existing document budget, explicitly non-concurrent. Hosted execution requires the durable RPCs and fails closed if unavailable.
- Reservations last 120 seconds; route execution is bounded at 90 seconds to leave settlement time. Expired/stale settlement cannot charge a replacement lease. An abruptly killed process or provider that continues after cancellation can still consume provider money: this is an admission budget, not provider-side cancellation or financial reconciliation.
- PGlite queues concurrent submissions on one connection. The last-slot test verifies one admission; independent PostgreSQL backend contention has not been exercised.
- The rollout order and rollback are in NAV_GO_LIVE step 7. Rollback drops usage history; keep the table for a runtime-only rollback if setup might be re-enabled. No migration was applied.


## Full-gate fixture correction
- First gate finished with **1298 passed, 4 failed**, 1 expected Pillow warning, 649.73s. Earlier progress lines did not show the final failure summary. The failures were the older Step A/Step B route fixtures and both Step C Chromium viewports, which lacked a mock for the newly required durable RPCs and therefore received the intended fail-closed 503.
- Added `tests/setup_ledger_fixture.py` with account-keyed, workspace-independent mock totals. Updated only the ledger/admission fixture lines in `test_research_run_step_a.py`, `test_research_run_step_b.py`, and `test_research_run_step_c_e2e.py`; assertions and browser flows unchanged.
- Focused rerun of all three files: **9 passed in 4.40s**, including both real Chromium viewports. No production bypass or local fallback was added to make tests pass.
- Rerunning the entire gate on the corrected fixtures; output `/tmp/setup-runs-gate-final.log`. Audits and UI contracts remain applicable because runtime/static files did not change after their passing runs.


## Final verification checkpoint, December 7
- Full gate **PASS: 1302 passed, 1 expected Pillow DecompressionBombWarning, 650.04s**. Ruff lint and format checks passed. Log: `/tmp/setup-runs-gate-final.log`.
- Command: `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite make PY=/Users/nav/meta-smb-gtm/.venv/bin check`.
- Account audit: `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /usr/bin/python3 tests/launch_account_audit.py --output /tmp/setup-runs-account-retry` — **27/27**.
- Guest audit: same environment, `/usr/bin/python3 tests/launch_browser_audit.py --output /tmp/setup-runs-guest-retry` — **20/20**.
- Node contracts: `node tests/<contract>.cjs` for the eight names above; creator_studio_contract additionally takes `src/api/static/creator.js` — **8/8**.
- PGlite: `BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite node tests/setup_runs_sql.mjs` — **23/23**. This also passed within the full pytest gate. Both SQL mutation flags fail as expected; all **5/5** required mutations caught.
- Final reviewed scope includes only the assigned backend, SQL/deletion, runbook/report and related test-fixture changes. No UI files changed. Account deletion rollback requires no change because it only removes the deletion RPC, not per-table policy lists.
- Ready for integration review. Claude owns merge/release. SQL approval, application and enabling the research flag remain separate; none occurred here.


## Handoff, December 7
- Implementation pushed at `5b61b9a`; PR **#28**: https://github.com/nav-tej/meta-smb-gtm/pull/28, targeting `claude/ux-gap-ad-loop-nov17`.
- All assigned work complete and ownership released to Claude for review/integration. The final follow-up commit only records this PR link; verified runtime and tests are unchanged.
- No migration, live call, configuration change, merge or deployment performed. Next executable step: coordinator review of PR #28, then the separately approved rollout described in NAV_GO_LIVE step 7.
