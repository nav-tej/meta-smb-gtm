# Antigravity brief: legal links where people sign up and pay, and the shell's leftover shop words (Nov 28)

Coordinator: Claude. Report: `docs/launch/ANTIGRAVITY_LEGAL_LINKS_SHELL_NOV28.md`.
Base: `origin/claude/ux-gap-ad-loop-nov17` (the commit that adds this brief, or later; your
products walkthrough and legal fixes are merged). Branch: `gemini/legal-links-shell-nov28`.
Worktree: `/Users/nav/muse-worktrees/legal-links-shell` (never `/tmp`). Commit and push at every
checkpoint. Never push to `main` (it deploys production) or `production`, never deploy. Read
AGENTS.md first.

Claude hands you `account.js` and `muse-shell.js` for this task, and the script and footer lines
of `index.html` and `welcome.html`. Claude stays out of them until you're merged.

## Part 1: legal links (from your legal report)

Links only. No "you agree" wording, no checkbox, no new promise: those are Nav's decision. Each
link opens the page in a new tab.
1. **The sign-up and sign-in dialog** (`account.js`): one small line with links to Terms and
   Privacy, under the buttons.
2. **The plans dialog** (`muse-shell.js` pricing): links to Terms, Privacy and Refunds next to
   "Secure checkout via Stripe".
3. **The site footer** with the three legal links on `first-ad.html`, `progress.html` and
   `welcome.html`, matching `index.html`, `today.html`, `creator.html` and `digest.html`.

## Part 2: leftover shop words (from your walkthroughs)

1. **`account.js`:**
   - "Edit shop setup" becomes "Edit setup";
   - the invalid-email hint "name@shop.com" becomes "name@example.com";
   - update `tests/test_setup_edit_and_offer_e2e.py` where it asserts the old label.
2. **`muse-shell.js`, logged results in `/today`'s brief:**
   - show channel names, not keys: `linkedin` becomes "LinkedIn", `shop_direct` becomes
     "Website or direct", and use the existing channel-name helpers if there are any;
   - singular and plural: "1 order", "2 orders";
   - the sample shop's wording stays.

## Versions

Bump `account.js` to `20261128-ag3` on every page that loads it, with its pin in
`tests/test_signup_followup_e2e.py` (and `account.css` if you change it). Bump `muse-shell.js`
to `20261128-ag3` on every page, with its pin in `tests/test_state_aware_copy.py`. In
`index.html` and `welcome.html`, change only those script lines and the footer.

## Tests

- Browser tests (local server) at 375 and 1440 px, with no sideways scroll:
  - the legal links in both dialogs and on the three footers, each loading its page;
  - the logged-results labels;
  - "Edit setup".
- The per-page call ceilings in `tests/test_api_calls_per_page_e2e.py` stay as they are.
- **Mutation checks:**
  - remove the pricing dialog's Refunds link, and a test fails;
  - put `shop_direct` back, and a test fails.

## Do not touch

- **Claude:**
  - the rest of `index.html` and `welcome.*`, plus `seller-memory.*`, `reco-actions.js`,
    `workspace-modes.js`;
  - `src/api/intel.py`, `main.py`, `onboarding.py`, `outcomes.py`;
  - `src/services/saved_competitors.py`, `seller_memory.py`.
- **Codex:**
  - `src/api/monitor.py`, `src/api/digest_email.py`;
  - `src/services/digest_email.py`, `alerts.py`, `accounts.py`, `usage_meter.py`,
    `scan_guard.py`, `credits.py`;
  - `scripts/`, `docs/launch/RELEASE.md`.

## Gate

The full gate, both audits and all 8 Node contracts. No live calls, no deploys, no
`*.vercel.app` targets, no secrets.
