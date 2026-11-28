# Antigravity brief: do the legal pages match what the app does? (Nov 28)

Coordinator: Claude. Report: `docs/launch/ANTIGRAVITY_LEGAL_ACCURACY_NOV28.md`.
Base: `origin/claude/ux-gap-ad-loop-nov17` (the commit that adds this brief, or later). Your
products walkthrough may not be merged yet; this task touches none of its files.
Branch: `gemini/legal-accuracy-nov28`. Worktree: `/Users/nav/muse-worktrees/legal-accuracy`
(never `/tmp`). Commit and push at every checkpoint. Never push to `main` (it deploys
production) or `production`, never deploy. Read AGENTS.md first.

## Why

Production has accounts, Google sign-in, Stripe billing settings, PostHog analytics,
Supabase storage and Meta app settings configured, and competitor crawling. The pages that
describe this are:
- `src/api/static/legal/privacy.html`;
- `src/api/static/legal/terms.html`;
- `src/api/static/legal/refunds.html`.

They have to be true. This is a facts check, not legal advice. Nav decides the policy and may
have a lawyer review it.

## Part 1: check every factual claim against the code

For each claim on the three pages, find the code that makes it true or false, and record the
file and line. Cover at least:

**Data and storage**
- What data is collected: account email, workspace document fields, uploads and generated
  images, competitor crawl data, digest sign-ups, logged outcomes, analytics events.
- Where it's stored and for how long. Saved briefs are capped; caches live in `/tmp` per
  instance.

**Who processes it**
- Supabase, Vercel, Stripe, Google, Meta (Muse models and the Ad Library), PostHog, Resend.
  Name the ones the code actually uses, and nothing it doesn't use.

**Cookies and analytics**
- Cookies and local storage: names, purpose, and whether analytics loads before any consent.

**Money**
- Refunds: what `run_refunds` and the billing code actually do for a failed run, against what
  `refunds.html` promises.
- Payments: plans, prices and renewal as the pricing dialog and `src/api/billing.py` show them.

**Accounts**
- Deleting an account or data: the process the pages describe, and whether it's possible.
- Ages, contact addresses, company name, and every "Last updated" date.

Write down each claim, then either the code reference that proves it, or the code reference that
contradicts it and what the code actually does.

## Part 2: fix what's factually wrong

- **Edit the three pages so every factual statement matches the code.** Keep each fix to one or
  two plain sentences, no em-dashes.
- **Never add a new promise** (a deadline, a right, a retention period) that the code or Nav
  hasn't committed to. Put those under "Needs Nav's decision" in the report.
- **Update "Last updated" truthfully** on every page you change.
- **In the report, list every changed sentence:** before, after, and the code reference.
- **Report-only items,** because they're Claude's files:
  - a consent banner, if analytics needs one;
  - missing legal links in the sign-up or checkout flow (`account.js`, `muse-shell.js`).

## Tests

- **A browser test** (local server): each legal page loads at 375 and 1440 px with no sideways
  scroll, and every page footer that links to them points to a page that loads.
- **A small text test** that pins the facts most likely to drift: the processors named on the
  privacy page match the integrations the code uses (Supabase, Stripe, Google, PostHog, Resend,
  Vercel, Meta). Adding a provider then forces a policy update.
- **A mutation check:** remove a processor from `privacy.html`, and the test fails.

## Do not touch

- Everything outside `src/api/static/legal/`, your report and your new tests.
- In particular, Claude's `index.html`, `account.js`, `muse-shell.*`, and Codex's
  `src/api/digest_email.py` and `src/services/digest_email.py`.

## Gate

The full gate, both audits and all 8 Node contracts. No live calls, no deploys, no
`*.vercel.app` targets, no secrets, no reading `.env`. Production setting names in AGENTS.md
and this brief are enough.
