# Antigravity brief: one shell on every page, and the post task first (Nov 29)

Coordinator: Claude. Report: `docs/launch/ANTIGRAVITY_ONE_SHELL_NOV29.md`.
Base: `origin/claude/ux-gap-ad-loop-nov17` at the commit that adds this brief, or later (your
both walkthrough is merged). Branch: `gemini/one-shell-nov29`. Worktree:
`/Users/nav/muse-worktrees/one-shell` (never `/tmp`). Commit and push at every checkpoint.
Never push to `main` (it deploys production) or `production`, never deploy. Read AGENTS.md and
`docs/launch/DESIGN_CRITIQUE_NOV29.md` first.

This replaces the phone and keyboard pass as your next task. That brief
(`antigravity-mobile-keyboard-nov29.md`) comes after this one, so it measures the final shell.

## Why (from the critique)

- **Every page has a different header, nav and brand mark.** The home page never links to
  Today or Create.
- **The same page has several names.** `/today` is "Daily desk", "today's studio", "quick daily
  desk" and "Daily Post Studio".
- **Primary actions use four colours.**
- **The editors put context and draft buttons above the post task.**

## Part 1: one shared header

1. **`muse-shell.js` renders the header on every page:** `/`, `/welcome` (setup mode, see below),
   `/today`, `/create`, `/first-ad`, `/digest` and `/progress`.
   - **Brand:** one mark and the name "Muse Growth Studio". Choose the existing "M" tile or the
     "m" circle, and say why in the report.
   - **Nav, with the current page marked (`aria-current="page"`):**
     - Home (`/`);
     - Today (`/today`);
     - Create (`/create`);
     - Digest (`/digest`);
     - Progress (`/progress`);
     - First ad (`/first-ad`), as a secondary link, or under "More" at 375 px.
   - **Right side:**
     - the workspace switcher (own or sample, as today);
     - runs left (signed in only);
     - Plans;
     - the account button.
   - **At 375 px:** brand, account and a menu button. The nav lives in the menu, with no wrapped
     labels. No sideways scroll.
   - **Mode links:** nav links keep `data-mode-link` so the sample or own workspace carries over
     (see AGENTS.md, `workspace-modes.js`).
2. **Setup mode on `/welcome`:**
   - brand plus "Set up your business", and one account action;
   - no runs pill when signed out;
   - "Explore the sample shop" moves into the page body (that's Claude's file, so report it).
3. **Claude hands you, for this task only:** the `<header>` element and its contents in
   `index.html` and `welcome.html` (replace each with the shell's mount point), plus the script
   and link lines. Nothing else in those files.
   - Keep every id that other scripts use. The account button, the bell, the workspace switcher
     and `#addCompetitorBtn` are all referenced. Search before removing.
   - `tests/test_api_calls_per_page_e2e.py` ceilings stay the same or go down. The header must
     not add `/api/v1` calls.

## Part 2: one name per page

- Use these names everywhere: nav, `<title>`, buttons and links.
  - **Today:** "Today", or "Today's post" where a sentence needs it.
  - **Create:** "Create".
  - **The rest:** "Digest", "Progress", "First ad", "Home".
- Replace "Daily desk", "quick daily desk", "today's studio", "Full studio", "Home loop" and
  "detailed research workspace" in your files.
- List any in Claude's files (`index.html`, `welcome.*`, `seller-memory.*`, `reco-actions.js`)
  for Claude, with file and line.

## Part 3: button roles and one display face

- **Button roles in `muse-shell.css`, used in your files:**
  - `primary`: filled green, one per screen region;
  - `secondary`: outline;
  - `quiet`: text link style.
- **Colour meanings:**
  - orange stays for the seller's own context chips;
  - gold only for Plans;
  - blue is no longer a primary action colour.
- **Display face:** one face for page titles across your pages, and say which in the report.
  Keep the body face.
- **No new colours.** Use the existing palette and record the tokens you settle on in the report.

## Part 4: task first in the editors

- **`/today` and `/create` open with the page title and the post task.**
  - "Your context" becomes one line, for example "Using: Invite bookings · 45 min a week ·
    Edit", which expands to today's full card.
  - The daily brief on `/today` moves below the post task, or into a collapsible "Today's
    brief" section.
- **`/create` draft controls become one quiet status line:**
  - "Saved on this device · Save to account" (the existing save);
  - a "More" menu holding Load from account, Download draft backup and Recover previous device
    draft;
  - the same behaviour and the same functions, with no saving changes.
- **Unchanged:**
  - the sample shop (`business_type: null`) keeps its content;
  - every existing editor test passes;
  - the draft and conflict contracts (`editor_drafts_contract.cjs` and the others) pass
    unchanged.

## Versions

Bump every script and stylesheet you change to `20261129-ag1` on every page that loads it, and
update the pins in `tests/test_signup_followup_e2e.py`, `tests/test_state_aware_copy.py`,
`tests/test_ad_loop_links.py`, `tests/test_create_any_business.py` and
`tests/test_legal_links_and_shell_e2e.py`.

## Tests and gate

- **`tests/test_one_shell_e2e.py`** (local server, mocked APIs, 375 and 1440 px, signed out, own
  and sample):
  - every page shows the same nav in the same order, with the current page marked;
  - every nav link loads its page and keeps the workspace mode;
  - no sideways scroll;
  - the menu opens and closes with the keyboard at 375 px.
- **Editors:** on `/today` and `/create` at 375 px, the post task's first field is within the
  first 900 px of the page.
- **Mutation checks:**
  - drop Today from the nav, and a test fails;
  - put "Daily desk" back, and a test fails;
  - move the context card back above the title on `/today`, and a test fails.
- The full gate (`BILLING_PGLITE_DIR` set), both audits and all 8 Node contracts.
- **Report:**
  - before and after screenshots described in words;
  - every renamed label;
  - the tokens you chose;
  - Claude's-file findings.
- Then tell Nav "done".

## Do not touch

- **Claude:**
  - `index.html` and `welcome.*` beyond the header, script and link lines;
  - `seller-memory.*`, `reco-actions.js`, `workspace-modes.js`;
  - `src/api/intel.py`, `main.py`, `onboarding.py`, `outcomes.py`;
  - `src/services/saved_competitors.py`, `seller_memory.py`.
- **Codex:**
  - `src/api/monitor.py`, `src/api/digest_email.py`, `src/api/creative.py`;
  - `src/services/` (the digest, media, accounts, usage, scan, credit and lease modules);
  - `supabase/migrations/`, `scripts/`, `docs/launch/RELEASE.md`.
