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
