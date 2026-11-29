# Antigravity brief: phone and keyboard pass on every page and dialog (Nov 29)

Coordinator: Claude. Report: `docs/launch/ANTIGRAVITY_MOBILE_KEYBOARD_NOV29.md`.
Base: `origin/claude/ux-gap-ad-loop-nov17` at the commit that adds this brief, or later (your
both walkthrough is merged). Branch: `gemini/mobile-keyboard-nov29`. Worktree:
`/Users/nav/muse-worktrees/mobile-keyboard` (never `/tmp`). Commit and push at every
checkpoint. Never push to `main` (it deploys production) or `production`, never deploy. Read
AGENTS.md first.

## Why

Most sellers will open Muse on a phone, and some only use a keyboard or a screen reader. The
walkthroughs checked wording, not whether each control can be reached, named and tapped.

## The pass

- **Pages:** `/`, `/welcome`, `/today`, `/create`, `/first-ad`, `/digest`, `/progress` and the
  three legal pages.
- **States:** signed out, own workspace and sample shop, at 375 and 1440 px.
- **Dialogs:** sign-in and sign-up, account (including Manage subscription), plans, and any
  conflict or confirm dialog you find.

Check:
1. **Keyboard.**
   - Every action works with Tab, Enter or Space.
   - Opening a dialog moves focus into it, Tab stays inside, Escape closes it, and focus
     returns to the button that opened it.
   - Focus is always visible.
2. **Names.**
   - Every button, link and input has an accessible name. Icon-only buttons get
     `aria-label`, inputs get a `<label>`.
   - Images that carry meaning have `alt`; decorative ones have `alt=""`.
3. **Phone (375 px).**
   - Primary buttons and links in the main flow are at least 44 by 44 px.
   - Body text is at least 14 px.
   - No sideways scroll.
   - Nothing sticky covers a focused input.
4. **Contrast.** Body and muted text reach 4.5:1 against their background (large text 3:1).
   Measure computed colours, don't guess.
5. **Motion.** Animations respect `prefers-reduced-motion`.

Fix what's in your files (your scripts, `account.css`, `muse-shell.css`, `today.css`,
`creator*.css`, legal pages and `legal.css`). In Claude's files (`index.html`, `welcome.*`,
`seller-memory.*`, `reco-actions.js`, `workspace-modes.js`), report the exact element, file,
problem and fix, and don't edit them. Don't change wording except accessible names.

## Versions

- Bump each changed script or stylesheet to `20261129-ag1` on every page that loads it
  (script and link lines only in `index.html` and `welcome.html`), and update its pin.
- The per-page call ceilings in `tests/test_api_calls_per_page_e2e.py` stay the same or go down.

## Tests and gate

- **`tests/test_mobile_keyboard_e2e.py`** (local server, mocked APIs, 375 and 1440 px):
  - a keyboard-only run through sign-up, plans and the footer analytics switch;
  - focus trap and return for every dialog;
  - no unnamed controls on any page;
  - tap-target and contrast checks for the main flow.
- **Mutation checks:**
  - remove focus return from one dialog, and a test fails;
  - remove one `aria-label`, and a test fails;
  - shrink one primary button below 44 px, and a test fails.
- The full gate (`BILLING_PGLITE_DIR` set), both audits and all 8 Node contracts.
- **Report:**
  - what you fixed (before and after);
  - Claude's-file findings as a separate list;
  - anything you could not test without a real screen reader.
- Then tell Nav "done".

## Do not touch

- **Claude:**
  - `index.html` and `welcome.*` (except script and link lines), `seller-memory.*`,
    `reco-actions.js`, `workspace-modes.js`;
  - `src/api/intel.py`, `main.py`, `onboarding.py`, `outcomes.py`;
  - `src/services/saved_competitors.py`, `seller_memory.py`.
- **Codex:**
  - `src/api/monitor.py`, `src/api/digest_email.py`, `src/api/creative.py`;
  - `src/services/` (the digest, media, accounts, usage, scan, credit and lease modules);
  - `supabase/migrations/`, `scripts/`, `docs/launch/RELEASE.md`.
