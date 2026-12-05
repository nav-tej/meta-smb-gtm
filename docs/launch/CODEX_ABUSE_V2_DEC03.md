# Abuse controls v2 — Codex

## Resume checkpoint — December 3, 2026 (PT)
- Nav assigned tasks1,2 then3 if time. Task1 claimed on codex/abuse-v2-dec03, durable worktree /Users/nav/muse-worktrees/abuse-v2-dec03, base484a46a. Existing checkout and other agents preserved.
- Read current AGENTS, task brief, PLAN, STATUS and NAV_GO_LIVE. No hosted SQL, env/flag/config-service changes, paid calls, email or deployments authorized/performed.
- Runtime worker Chandrasekhar owns scan_guard, usage_meter, required API identity wiring and focused tests. SQL worker Hegel owns new migration/rollback, account deletion addition if needed, PGlite tests. Coordinator owns runbook, review, full verification and PR.
- Proposed public20 sites/network/10min: accommodates repeated setup/editor visits and multiple people sharing one network. Verified30/account/10min accommodates six competitors plus profile/setup retries without consuming public units. Keep120 scan sites/hour globally across public and account ledgers to preserve crawler capacity; only the per-network public budget is separated. Cache hits stay free. Server-verified identity only; missing RPC fails closed.
- SQL raises workspace count ceiling1000→10000 while preserving100MB byte budget. No hosted migration applied.
- Verification pending: focused/PGlite tests, three caught/restored mutations, full gate, account+guest audits, eight Node contracts. This checkpoint is assignment/documentation only, not a completion claim.
- Next: integrate workers, inspect identity/cap boundaries, run local verification, checkpoint/push, PR into claude/ux-gap-ad-loop-nov17. Task2 and3 not started.

## Verification checkpoint — December 3
- Documentation checkpoint08cff5e pushed to origin/codex/abuse-v2-dec03. No PR yet; implementation under review.
- Both local audits completed: account27/27 (/tmp/abuse-v2-account/report.json), guest20/20 (/tmp/abuse-v2-guest/report.json); session18440. All eight Node contracts passed (/tmp/abuse-v2-contracts.log).
- Runtime draft reviewed: verified identity passed through public scan preflight; profile scan's direct fetch now receives explicit admission before extraction. No public cap bypass when local fast-path cap is zero but durable flag is enabled.
- SQL draft reviewed: separate account ledger, service-role-only RPC, fixed search_path, account deletion hook, preserved email/global/public boundaries and100MB budget. Awaiting worker tests/mutations before full gate; these audits do not prove final backend tests pass.
- Next: obtain stable worker source, inspect focused/PGlite evidence, full gate with BILLING_PGLITE_DIR, commit/push runtime checkpoint, create PR into integration. Task2 remains pending in required order.

## Resume checkpoint — December 4
- Previous runtime/SQL workers stopped on usage limits. Coordinator resumed their exact scope; merged origin integration58bede1 after stashing/restoring all interrupted changes; no conflicts or lost edits.
- Focused runtime tests29 passed. SQL contract1 passed with18 internal checks after finishing interrupted CASE expression. Tests use local PGlite only.
- Required mutations3/3 caught and restored on updated base: signed-in reservespublic again, publiccap6, workspacecap1000. Logs /tmp/abuse-v2-dec04-{public-again,cap-six,cap-thousand}.log.
- Full gate and refreshed audits next. Previous base audit counts do not count as updated-base acceptance. No hosted settings, SQL, flag changes, paid calls or real email.

## Full verification running — December 4
- Final source lint/format clean (481 files). Full gate session89785: `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite make PY=/Users/nav/meta-smb-gtm/.venv/bin check`; log `/tmp/abuse-v2-dec04-gate.log`.
- Updated-base account audit27/27 and guest20/20, logs/reports `/tmp/abuse-v2-dec04-account` and `...-guest`; session25832 completed. All eight Node contracts passed on updated base, `/tmp/abuse-v2-dec04-contracts.log`.
- SQL verification is actual local PostgreSQL WASM with role permissions and trigger/RPC execution; PGlite serializes a single session, so overlapping requests do not establish independent-session lock contention evidence.
- SQL rejects banned/deleted/unverified/anonymous identities and mirrors existing server auth's ban handling. Public and account scans share120 sites/hour; separate account admission does not grant extra global capacity.
- Next executable step: inspect full gate completion, fix any failures, then commit all task files and push codex/abuse-v2-dec03; create PR into claude/ux-gap-ad-loop-nov17 using /tmp/abuse-v2-pr-body.md. Do not deploy or apply SQL.

## Final gate resume — December 4
- Usage-limit interruption prevented the prior final-gate command and checkpoint write from executing. Resumed on Nav's "ship it" instruction; no deployment or hosted changes.
- First full gate1272 passed/3 failed exposed missing account-deletion operator table classification. Added scripts/delete_account.py policy and seeded new ledger in tests/account_deletion_sql.mjs; deletion+SQL targeted rerun29 passed in20.02s.
- Full final gate running session65121, /tmp/abuse-v2-dec04-gate-final.log. Prior updated-base audits27/27 and20/20, Node8/8, mutation3/3 caught/restored.
- Browser tests regenerate two tracked research screenshots; restore these generated artifacts after tests so unrelated images are not included in this PR. Remaining steps: full gate result, report, commit/push, integration PR, clean worktree.

## Completed verification — December 4
- Final full gate: **1275 passed,0failed,0skipped**,1existing Pillow warning in636.60s. Ruff lint and format clean481 files. Command recorded above; /tmp/abuse-v2-dec04-gate-final.log, session65121 completed0.
- Both updated-base local browser audits passed: account27/27, guest20/20. Node contracts8/8 passed. Required mutations3/3 caught/restored: verified checks charged publicly, publiccap6, workspacecap1000.
- Added deletion operator TABLE_POLICIES and complete-schema fixture alongside the SQL handlers; targeted deletion+v2SQL29 passed before final gate.
- All changes remain behind existing ABUSE_CONTROLS_DB_ENABLED deployment approval. No hosted SQL, flag/env changes, paid API calls, real email or deployment. Restored two screenshots regenerated by browser tests; no unrelated image changes included.
- Ready for Claude review/integration. Apply v2 SQL plus updated account_deletion.sql only with Nav approval, release matching runtime, then separately approve enabling the flag. Task2 feedback and optionalTask3 font registration remain separate assignments, not included in this PR.
