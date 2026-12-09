# Creator test report — December 8

## Start checkpoint
- Read AGENTS.md and the current brief after fetching origin. Required ancestry check printed `ready`; base `a15af5a`, branch `codex/creator-test-report-dec08`, worktree `/Users/nav/muse-worktrees/creator-test-report-dec08`.
- Codex owns the operator report and integration; Sartre owns release checker/tests; Bacon owns scoped server wording/tests. No other agent files or static files will be edited.
- No hosted calls, SQL applied, environment/Vercel changes, live AI calls or email sends. Tests use fakes/local servers only.
- Next: implement privacy-safe read-only cohort scoring, finish independent checker/copy slices, run gate/audits/contracts/mutations and push each checkpoint.
- Evidence caveat: a saved posted flag does not establish the fraction edited; billing does not persist checkout starts. Unknown evidence must remain NOT YET, never invented as success or failure. Private-schema REST availability must be reported explicitly without changing exposed schemas.

## Implementation checkpoint
- Operator report implemented with process-only credentials, fixed SELECT/GET adapters, cohort labels C1–C10, UTC date windows, fixed 7/6/4/2 bars, private CSV outside any Git checkout, and generic redacted failures. Hosted execution was not performed.
- Important data contracts: billing_subscriptions stores current status, while billing_payments stores invoice IDs, not checkout IDs. Billing status is context only; dated checkout_started events establish clicks. Private tables may be unexposed (PGRST106) or absent; report notes missing evidence rather than changing schema settings. PostHog is optional and anonymous/opted-out activity cannot be attributed.
- Week windows start at saved posts_completed_at. Report uses exact timestamps for setup minutes, buckets only when exact values are absent. The current over_half bucket includes exactly 50%, so it cannot establish failure of the “no more than half” criterion. Published flags/quality answers do not invent an edit fraction. Engagement uses outcome created_at, not seller-entered outcome date.
- Part 1 focused suite: 39 passed. Mutations 1 (printing cohort email) and 2 (6 passing the 7-creator bar) caught and restored; logs /tmp/creator-mutation-email.log and /tmp/creator-mutation-threshold.log.
- Part 2 found a real origin-guard gap. Added trusted_mutation before auth in src/api/profile.py’s confirm route; updated three unit fixture headers. This small runtime correction is necessary for the requested cross-site 403 check; no excluded profile service files changed. Checker/profile suite: 111 passed. Mutation 3 caught (200 accepted signed out), restored; /tmp/creator-part2-mutation.log.
- Part 3 worker finished and released its scope: 279 passed, 3 skipped without PGlite configured; full gate below sets PGlite. 29 new wording cases, legacy database messages translated without SQL changes. Mutation 4 restored “Muse couldn’t…” and failed as expected, restored; /tmp/creator-part3-mutation4.log.
- Starting integrated gate/audits/contracts. No completion claim until they pass. No SQL, env/settings, hosted data or emails changed.

## Independent review checkpoint
- Fixed both review findings: empty analytics never proves an absence of activity (opt-out, Do Not Track and cookieless events are unobservable); a window starting after setup retains the earlier completion as the week anchor and intersects activity with the requested window.
- Focused report suite now **41 passed**. A stale same-length mutation bytecode cache was cleared; restored threshold is verified as 7 and the fake example regenerated. The initial full-gate attempt was interrupted and restarted after these fixes; final run log `/tmp/creator-report-gate.log` (session 81103).
- Browser audits complete: account **27 passed, 0 failed** (`/tmp/creator-report-account`), guest **20 passed, 0 failed** (`/tmp/creator-report-guest`). Both use `/usr/bin/python3` with existing Playwright; the application venv lacks Playwright, so the first direct audit invocation failed at import before running cases. All **8 Node contracts passed**, `/tmp/creator-report-contracts.log`.

## How Nav runs the report

Prepare a local file outside every Git checkout containing exactly ten unique invited addresses,
one per line. Do not commit or share it. Use existing Supabase operator credentials in the process;
the command never loads `.env`. No actual cohort was read for this implementation.

```bash
python scripts/creator_test_report.py \
  --cohort "$HOME/private/muse-creator-cohort.txt" \
  --start 2026-11-01T00:00:00Z --end 2026-11-21T00:00:00Z \
  --out "$HOME/private/muse-creator-report.csv"
```

Choose the actual test's UTC window; the end is exclusive and must not be in the future. Omit
`--out` for terminal CSV. A CSV file is created with owner-only permissions, never overwritten,
and cannot be inside a Git checkout (including through symlinks). Labels C1–C10 retain input
order; neither addresses, user IDs, credentials nor free-text reasons are rendered.

Optional process settings: `POSTHOG_PERSONAL_API_KEY` with project query read permission and
`POSTHOG_PROJECT_ID`. `POSTHOG_QUERY_HOST` defaults to `https://us.posthog.com`; use
`https://eu.posthog.com` for EU Cloud. Only a fixed SELECT query is sent to the read-only Query
API; there are no capture, identify, billing or state-mutating RPC calls. The Supabase adapter
uses GET for Auth pagination, own workspace documents and private-table reads. Redirects are
not followed. Invalid credentials, malformed responses and analytics truncation fail closed with
constant diagnostics, never raw provider messages.

Current data limitations (not hidden as failures):
- An unexposed `muse_private` schema or unapplied lifecycle table produces an explicit note and
  unknown evidence. Existing service-role credentials alone cannot expose that schema. No schema
  exposure, grants or SQL are changed by this script; the task does not certify hosted access.
- Billing exposes current subscription state, not click timestamps or an owner-linked checkout
  event history. It is shown as context only. Checkout scoring needs `checkout_started` analytics.
- Missing analytics, including opt-out/cookieless identities, means NOT YET. A successful query
  with no events also remains unknown; it is not proof a creator did nothing.
- Exact setup minutes come from saved start/completion timestamps. Analytics buckets can establish
  under-10 or over-20 but cannot invent exact minutes; `under_20` straddles the ten-minute boundary.
- Saved posted flags and Day-3 answers establish reported posting, not the fraction rewritten.
  The `over_half` analytics bucket includes exactly half in the current UI, so it remains unknown
  against “without rewriting more than half.” The two quality answers remain descriptive.
- Weeks are [completion, completion+7d) and [completion+7d, completion+14d). Result activity uses
  its recording timestamp, never a backdated result date. Feedback/answers outside the requested
  window are excluded. Missing completion means no invented week boundaries.
- PASS means the observed count meets the fixed bar; FAIL only when known outcomes make that bar
  impossible; otherwise NOT YET. This is an evidence report, not a claim about unobserved activity.

Example from in-memory fakes (`/tmp/creator-report-example.csv`, not real creators):

```text
C1: setup 10.0 min; profile yes; post with_edits; Day-3 edited_and_posted;
    reason count 1; published week 1; edits under_half; engaged week 2; checkout clicked.
measure,observed,target,unknown,status
setup_10m,10,7,0,PASS
published_low_edit,10,6,0,PASS
engaged_week2,10,4,0,PASS
checkout_clicked,10,2,0,PASS
```

API conventions checked against [PostHog Query API](https://posthog.com/docs/sql) and
[Supabase custom schemas](https://supabase.com/docs/guides/api/using-custom-schemas).
The Supabase changelog review found no applicable breaking change to these HTTP reads.

## Reproducible verification commands

Application tests use `/Users/nav/meta-smb-gtm/.venv/bin`; browser audits use the existing
`/usr/bin/python3` Playwright installation. All runtime verification is local.

```bash
DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= \
  BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite \
  make PY=/Users/nav/meta-smb-gtm/.venv/bin check
DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /usr/bin/python3 tests/launch_account_audit.py --output /tmp/creator-report-account
DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /usr/bin/python3 tests/launch_browser_audit.py --output /tmp/creator-report-guest
node tests/editor_drafts_contract.cjs
node tests/account_ui_contract.cjs
node tests/today_studio_contract.cjs
node tests/muse_shell_resilience.cjs
node tests/ui_polish_contract.cjs
node tests/shared_get_contract.cjs
node tests/creator_journey_smoke.cjs
node tests/creator_studio_contract.cjs src/api/static/creator.js
```

Four mutations, each restored:
1. `build_report` uses the cohort email as the row label: `test_no_email_or_free_text_output` fails.
2. `totals` lowers setup target from 7 to 6: `test_bar_edges` fails at 6/10 and on the target count.
3. Checker accepts signed-out confirm 200: `test_profile_confirm_status_contract` fails for 200/401.
4. Bids error restored to “Muse couldn't read the campaign file.”: the scoped wording test fails.

No generated screenshots or real cohort output belong in the commits. Final counts and commit/PR
handoff follow after the running gate completes.

## Resume checkpoint — December 9
- Resumed isolated branch; preserved shared checkout. Gate session 81103 finished: 1497 passed, five failures in old copy expectations (including the full daily-brief JSON hash), one expected image-size warning, 677.90s. This is not a passing gate.
- Next: update the four stale text assertions; normalize only the changed source sentence when comparing the historical JSON hash, preserving all other payload assertions. Run those five tests, then the full gate again. No runtime change required by these failures.
- Concurrent requested follow-up: prepare a screenshot-grounded organic utility work packet for Claude and Antigravity, pending acknowledgment; no new runtime scope claimed.

- Five failing copy assertions now pass (5 passed in 0.37s). The historical daily-brief JSON hash remains unchanged: only the intentionally changed sentence is normalized for that comparison and the new sentence is asserted separately. Final gate restarted in session 74472, log `/tmp/creator-report-gate-final.log`.
- Fetched latest integration b2e5265; newer source changes include plain-page/linear parsing and channel fixes. Follow-up utility packet records those as already delivered and respects Antigravity's current create-channels assignment. `EXPLEE_UTILITY_SPRINT_DEC09.md` is prepared, not acknowledged or dispatched.

## Final verification checkpoint — December 9
- Final `make check` PASSED: lint clean, 526 files formatted, **1502 passed, zero failed/skipped, one expected Pillow excessive-image warning in 686.87s**. Session 74472 exited 0; log `/tmp/creator-report-gate-final.log`.
- Account audit **27/27**, guest audit **20/20**, Node contracts **8/8**, all four mutations detected and restored. No runtime edits after the passing gate.
- Test-generated tracked screenshots copied to `/tmp/creator-report-generated-screenshots` and restored to HEAD; excluded runtime scopes remain unchanged. `git diff --check` clean.
- Verification covers this branch based on a15af5a, not a merge with current integration b2e5265. Coordinator must verify the integrated candidate. No hosted data was read by the new report; no deployment, SQL, setting/flag change, paid call or real email performed.
- Next: publish separate report/checker/wording commits, then the utility packet; open one PR into integration and record the link.

## Published handoff — December 9
- PR: https://github.com/nav-tej/meta-smb-gtm/pull/37 into `claude/ux-gap-ad-loop-nov17`.
- Separate pushed checkpoints: `eb7789b` report; `d62b989` profile guard/checker; `0ba07e0` wording/tests; `3e3e67c` utility packet. This final documentation-only commit records handoff.
- Latest remote integration is `bd2f2ee`. GitHub reports MERGEABLE, with no conflict. Local 1502-test evidence still applies to the tested branch, not a new merged-candidate run.
- At inspection, automatic Vercel preview and its comment check passed; Semgrep remained pending. No hosted preview acceptance was performed and these checks are not a release approval.
- Work complete and runtime scope released. Claude retains integration/release. The utility sprint assignments are prepared for relay and acknowledgment; no external agent was messaged. Follow their current briefs, including the newer creator-links packet, before claiming scope.
- No active local test process remains. Next coordinator action: review PR #37, verify the integrated candidate and choose/acknowledge the proposed utility scopes.
