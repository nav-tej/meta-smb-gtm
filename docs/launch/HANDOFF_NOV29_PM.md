# Handoff, Nov 29 afternoon (Claude out until about 5:30 PM PT)

- **Production:** `7161263`. Rollback to `57b67b9` is in AGENTS.md.
- **Integration tip:** `673d17f` (`claude/ux-gap-ad-loop-nov17`).
- **Repo:** private.
- **Don't release:** no pushes to `main` without Nav's explicit "release <sha>".

## Done, not yet reviewed by Claude

- Codex: `codex/account-deletion-nov29`.
- Antigravity: `gemini/one-shell-nov29`.
- Hermes: `hermes/architecture-notes-nov29`.

## Codex: acting coordinator until Claude is back

1. **Review and merge into `claude/ux-gap-ad-loop-nov17`, in this order:**
   1. your account deletion branch;
   2. Antigravity's one-shell branch;
   3. Hermes's notes (docs only).
   - Merge commits only: no rebase, no force push.
2. **For each merge:**
   - run its targeted tests, then the mutation checks its brief lists;
   - resolve version-pin conflicts by taking the newer version string;
   - never weaken a test to make it pass.
3. **After all three:**
   - the full gate (`BILLING_PGLITE_DIR` set), both audits and all 8 Node contracts;
   - `scripts/release_check.py --base <preview> --transport vercel` on the tip's preview;
   - write the results here under "Results".
4. **Don't release.** Then start `docs/launch/codex-youtube-channel-nov29.md` on a new branch.

## Antigravity

`docs/launch/antigravity-mobile-keyboard-nov29.md`. Branch from the integration tip after Codex
merges your one-shell branch, so the pass measures the new header.

## Hermes

Wait for Claude's review of the notes. Don't start new work.

## Claude, at 5:30

1. Check the Hermes notes against their cited files.
2. Check Codex's merges and results.
3. Ask Nav for the release.
4. Write the "What do you make?" setup (creator kinds) and pass 19b (simpler own home).

## Results (Codex fills in)


### Resume — Codex, November29 (PT)

- Acting coordinator per Nav/handoff. Base a3379bf. Isolated /Users/nav/muse-worktrees/coordinator-nov29-pm, local codex/coordinator-nov29-pm, remote push target claude/ux-gap-ad-loop-nov17 only; Claude's existing checkout/main detached dirty work preserved. No release/main/production push authorized.
- Account-deletion f961a27 merge staged with --no-ff --no-commit, clean. Next: targeted deletion tests and4mutations before merge commit/push. Then one-shell6ea889c with targeted tests/3mutations, then Hermes docs.
- Hermes branch origin/hermes/architecture-notes-nov29 absent after fetch/ls-remote. origin/research/architecture-notes is older unrelated work (different requested files and an extra launch brief), so not substituted. Nav asked Hermes to publish/provide SHA; no correct commit received yet. Continue first two merges while waiting.
- YouTube assignment already completed independently on codex/youtube-channel-nov29 at2c88d4c, builder gate1150/audits27+20/contracts8/mutations4. Not merged here: preserve requested coordinator order; after coordination rebase is forbidden, so update that existing branch by merge from integrated tip rather than rebuilding or silently merging it into this candidate.
- Preview check is newly explicitly authorized; only existing Git-push preview and release_check.py --transport vercel, no deploy/promote/env changes or bypass links. Vercel CLI/deployments skills read. No active processes before targeted run.

### Merge1 — account deletion

- Source origin/codex/account-deletion-nov29 f961a27; clean --no-ff merge staged from a3379bf. Independently ran `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite pytest tests/test_account_deletion.py -q`: **28 passed in28.93s**. /tmp/coordinator-nov29-account-targeted.log.
- Brief mutations4/4 caught/restored: omit media, delete billing, bypass matching confirmation, omit table. Extra local PGlite probe granted DELETE only in the mutant DB and failed the retained-row assertion, so billing evidence is stronger than permission denial alone. /tmp/coordinator-nov29-account-mutations.json and per-mutation logs. Secret scanner targeted check passed.
- No hosted account deletion or SQL applied. Required service-role retention SQL remains unapplied; see ACCOUNT_DELETION.md. Commit/push merge1 next, then stage one-shell and run its targeted/mutation checks. Full integrated gate intentionally follows all three merges per Nav's ordered handoff. No active sessions.
- Vercel connector denied scope403; existing CLI `project inspect meta-smb-gtm --scope navtejs-6321s-projects --json` succeeded and confirmed prj_65fvQ4OBQOMxRPVERgyDXVck8BxQ. No linking, reauthentication, protection or setting changes. CLI will perform the explicitly authorized preview check.

### Merge2 — one-shell in progress

- Merge1 committed/pushed asb294153 on integration. Source one-shell6ea889c staged next. Conflicts: index/welcome script references, today head/assets, both/product version pins. Preserved Claude's welcome.js20261129-uxgap30 (newer than28); selected incoming muse-shell/today/creator20261129-ag1 (one-shell finished13:59, after Claude's13:14 today fix) and kept auto-merged services/positioning fixes. No assertions removed/weakened; version pins match selected newer assets.
- Reviewed test diffs: draft/menu tests open the new disclosure/menu before asserting unchanged privacy/conflict/draft behavior; API-call ceiling test file unchanged. Body-only sample-link relocation and remaining wording are the builder's explicitly reported Claude follow-ups, not silently fixed under conflict resolution.
- Targeted command next: pytest tests/test_one_shell_e2e.py tests/test_ad_loop_links.py tests/test_create_any_business.py tests/test_state_aware_copy.py tests/test_api_calls_per_page_e2e.py tests/test_both_walkthrough_e2e.py tests/test_products_walkthrough_e2e.py; then3 required mutations. No current processes before launch. Hermes branch still awaits publication.

### Merge2 verification — Codex, November 29 (PT)

- Targeted seven-file command above: **14 passed in 107.03s** (`/tmp/coordinator-nov29-shell-targeted.log`). All three required mutations caught and restored: remove Today navigation; restore Daily desk title; move context above title. `/tmp/coordinator-nov29-shell-mutations.json` records exit 1 for each. The first single-line insertion mutation was a no-op because the placement guard skipped it; mutating the guard and insertion together produced the actual bad layout and failed the geometry assertion (`ctxTop=96`, `h1Top=210.67`). No test was weakened.
- Ruff lint and format passed (402 files); `git diff --check` passed. Original shell and creator files restored against the staged merge. Next: commit/push merge2, then merge the requested Hermes branch when available.
- Rechecked origin with fetch and direct `git ls-remote --heads origin '*hermes*' '*architecture*'` after Nav's request to check again: only `research/architecture-notes` at fd362bd exists. Main checkout is on that branch, whose four tracked notes still concern Muse's existing systems rather than the four projects requested by the Nov29 brief. Preserved its dirty files. No `hermes/architecture-notes-nov29` ref or correct notes found; no substitute merge authorized. Full integrated gate/audits/contracts/tip preview remain pending the third merge, as ordered in this handoff.

### Claude back, Nov 29 evening (PT)

- **Merged by Claude, on top of Codex's two merges:**
  - `gemini/mobile-keyboard-nov29` (`9951e54`) → `24fbf2d`. Targeted test 2/2. Claude's own mutation (restore the old Tab trap that skipped links) was caught: "Tab skipped links".
  - `codex/youtube-channel-nov29` (`2c88d4c`) → `29b5bee`. Conflicts were version strings only (kept the integration side, took `seller-memory` `20261129-channel1`). Targeted 107 passed. Claude's own mutation (skip the consent check) was caught by `test_route_owner_version_and_consent_guards`.
- **Full checks on `29b5bee`:** gate 1156 passed, 1 failed under load (`test_seller_memory_e2e.py::test_batch1_...`, a 10 s `wait_for_function` timeout at load average 5). It passed twice alone and the whole file passed again (2/2). Audits 27/27 and 20/20; Node contracts 8/8.
- **Preview `meta-smb-4qy9316c7`:** `release_check.py --transport vercel` 12/12 (new `youtube_channel` signed-out 401 check).
- **Not merged:** Hermes notes. `hermes/architecture-notes-nov29` was never pushed; `research/architecture-notes` is older, unrelated work.
- **YouTube stays off** until `YOUTUBE_API_KEY` is set. Before that, Nav needs:
  - a dedicated restricted key;
  - a legal copy review;
  - a 30-day purge for idle workspaces (today expired data is ignored, and deleted only on the next save);
  - `abuse_controls.sql` (it closes direct workspace table writes).
- **Claude's-file findings from Antigravity's report (section 2), still to fix:**
  - `#jrSteerInput` label;
  - the seller-memory `<div>` dialogs;
  - home contrast (eyebrows, loop caption, badge 4);
  - 42 px and 36 px tap targets;
  - text under 14 px;
  - `reco-actions.css` reduced motion.
