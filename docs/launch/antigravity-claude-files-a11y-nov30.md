# Antigravity brief: the accessibility findings in Claude's files (Nov 30)

Coordinator: Claude. Read first:
- AGENTS.md, section 11;
- your own report `docs/launch/ANTIGRAVITY_MOBILE_KEYBOARD_NOV29.md`, section 2.

Claude hands these files over to you for this pass. Claude keeps `index.html` and `welcome.css`
(it is rebuilding the setup and the own home there and fixes the `index.html` findings itself).

## Branch

`gemini/claude-files-a11y-nov30` from `origin/claude/ux-gap-ad-loop-nov17` at its current tip
(it holds production `7d72c09`). Worktree under `/Users/nav/muse-worktrees/`.

## Files you own for this pass

- **`src/api/static/seller-memory.js`:** only the two dialogs, `#smMemoryModalBackdrop` and
  `#smConflictModalBackdrop`, and the markup of `.sm-btn` buttons. Codex's YouTube source panel
  in the same file is not yours; leave its logic alone.
- **`src/api/static/seller-memory.css`.**
- **`src/api/static/portal-journey.css`.**
- **`src/api/static/reco-actions.css`.**
- **Version lines only:** the `?v=` query on the `<link>`/`<script>` lines that load these four
  files, in any page.
- **Test pins** for those versions: `tests/test_ad_loop_links.py` pins `seller-memory.js`.

## Fix

1. **Seller-memory dialogs:**
   - Convert both to native `<dialog>` opened with `showModal()`, so `muse-shell.js` focus
     return and the native Escape apply.
   - Give `#smConflictModalBackdrop` an `aria-labelledby` pointing to its heading.
   - Keep every button, its wording and what it does. The conflict dialog must still offer the
     same choices with the same results.
   - Read `tests/test_seller_memory_e2e.py` and the conflict tests first; they must pass
     unchanged except selectors that have to follow the new element.
2. **Tap targets at 375 px:**
   - `.sm-btn` (36 px) to at least 44 px inside `@media (max-width: 760px)`.
   - `button.jr-chip-btn` (27 px, `reco-actions.css`) to at least 44 px on phones.
3. **Contrast:**
   - `p.jr-eyebrow`: 3.88:1.
   - `p.jr-loop-caption`: 3.43:1.
   - Loop step badge 4: 3.64:1 white on `#b7791f`.
   - All of these live in `portal-journey.css`. Reach at least 4.5:1 and keep the hue family.
4. **Small text:**
   - `p.jr-loop-caption` (13.1 px) and `p.sm-sub` (13.4 px) to 14 px.
   - `.sample-format-meta` and `.sample-format-disclaimer` (12.8 px, `portal-journey.css`) to 14 px.
   - Claude already did the `index.html` items: the `#jrSteerInput` label, the 44 px steer button,
     and `p.eyebrow` contrast. Claude also styles the own home's step strip in `index.html`'s
     `<style>` (pass 19b), so leave `.jr-loop` layout alone and only fix the caption and
     badge colours.
5. **Reduced motion:** add a `prefers-reduced-motion: reduce` block to `reco-actions.css` (five
   transitions or animations today).

## Tests

- Extend `tests/test_mobile_keyboard_e2e.py`, or add `tests/test_claude_files_a11y_e2e.py`.
- Cover:
  - both dialogs: focus moves in, Tab stays inside, Escape closes, and focus returns to the
    opener;
  - the conflict dialog has an accessible name;
  - the two tap targets are at least 44 px at 375 px;
  - the four contrast ratios are computed, not hard-coded;
  - the reduced-motion block exists.
- `tests/test_api_calls_per_page_e2e.py` ceilings stay unchanged.

## Mutation checks (each must fail, then restore)

1. Remove `aria-labelledby` from the conflict dialog.
2. Open the memory dialog without `showModal()` (set `open` instead).
3. Set `.sm-btn` back to 36 px on phones.
4. Put the old `jr-loop-caption` colour back.

## Rules

- **Local only:**
  - browser tests on `127.0.0.1` only;
  - no `*.vercel.app`;
  - no deploys, settings or paid calls.
- **Scope:**
  - Edit nothing outside the files above.
  - Report anything else you find in Claude's files in your report instead.
- **Before you report:** run the full gate (`BILLING_PGLITE_DIR` set), both audits, all 8 Node
  contracts and the four mutations.
- **Report:** write it to `docs/launch/ANTIGRAVITY_CLAUDE_FILES_A11Y_NOV30.md`, with before and
  after for each item.
- **Commits:** commit and push your branch after each checkpoint. Never push to the integration
  branch or `main`.
