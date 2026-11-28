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

## Part 3 (added Nov 28, Nav's decisions): sign-up terms, a cancel button, analytics on by default with an opt-out

Nav decided: a self-serve cancel button, sign-up terms and analytics always on where possible
(no opt-in banner; see item 4); the deletion script later. Do this on the same branch after Parts 1 and 2. It replaces
Part 1's "links only" rule for the two dialogs below. Use these words exactly, so Nav reviews
one wording. No em-dashes.

1. **Sign-up terms** (`account.js`). In sign-up mode, directly under "Create account" and
   "Continue with Google":
   > By creating an account or continuing with Google, you agree to the Terms of Service and
   > Privacy Policy, and confirm you're at least 16.

   "Terms of Service" and "Privacy Policy" link to the legal pages (new tab). Sign-in mode
   keeps Part 1's plain "Terms · Privacy" links. No checkbox.
2. **Plans dialog** (`muse-shell.js`), next to "Secure checkout via Stripe":
   > Plans renew automatically until you cancel. Cancel anytime in Account, Manage
   > subscription. By subscribing, you agree to the Terms of Service and Refund Policy and
   > confirm you're 18 or older.
3. **Cancel button** (`account.js`). For a signed-in seller whose `usage.plan` is not `trial`,
   the account dialog shows "Manage subscription".
   - It calls the existing `POST /api/v1/billing/portal` and sends the browser to the returned
     `url`, Stripe's customer portal, where the seller can cancel, update the card and see
     invoices.
   - A 409 shows "This account has no subscription yet."; any other error shows the server's
     plain message.
   - The button is hidden on trial accounts, signed out, and in the sample shop.
   - No other server change.
4. **Analytics on by default, with an opt-out** (`analytics.js`). This replaces the opt-in
   banner: Nav wants PostHog always on where possible.
   - **Everyone:** PostHog loads on page load, as today. There's no consent banner.
   - **Visitors in Europe** (EU, EEA, UK, Switzerland), detected in the browser from
     `Intl.DateTimeFormat().resolvedOptions().timeZone`:
     - which zones count: anything starting with `Europe/`, plus `Atlantic/Canary`,
       `Atlantic/Madeira`, `Atlantic/Azores`, `Atlantic/Reykjavik`, `Africa/Ceuta`,
       `Asia/Nicosia` and `Arctic/Longyearbyen`; the list is an approximation and may only
       err on the side of including more people;
     - PostHog runs in cookieless mode there, with nothing stored on the device. Check
       PostHog's current docs (posthog.com/docs) for the option. It's `cookieless_mode` in
       recent posthog-js, and needs a project setting Nav turns on. If that option isn't
       available, use `persistence: 'memory'`.
     - Don't use the server's country header: `/api/v1/analytics/config` is cached for
       everyone at the CDN.
   - **Opting out:** add "Turn off analytics" to every site footer.
     - It calls `posthog.opt_out_capturing()` and stores `muse.analytics.optout.v1 = "1"` on
       the device, wrapped in try/catch.
     - With that set, PostHog never loads again on that device.
     - The link then reads "Turn on analytics", which reverses it.
   - **Do Not Track:** a browser with it on still gets no analytics. Keep `respect_dnt: true`.
5. **Legal pages** (yours), so the text matches what ships:
   - **`privacy.html`, analytics.** Replace the "no separate consent banner" sentence: PostHog
     product analytics is on by default; visitors in Europe are measured without cookies or
     device storage; anyone can switch it off with "Turn off analytics" in the footer, and
     browsers sending Do Not Track are not measured. Server-side billing events (by internal
     account ID) are recorded to run the service.
   - **`privacy.html`, new short section "Legal basis and where data is processed"** (facts
     only):
     - we process account and workspace data to provide the service you signed up for;
     - analytics and security logs rest on our legitimate interest in running and improving
       it, and you can object with the footer switch or by email;
     - our providers (Section 2) process data in the United States.
   - **`terms.html` and `refunds.html`:** cancel anytime from Account, Manage subscription, or
     by emailing help@nplusalpha.com; access continues to the end of the paid period.
   - Update "Last updated".
6. **Versions:**
   - bump `analytics.js` to `20261128-ag3` on every page (script lines only in `index.html` and
     `welcome.html`);
   - keep `account.js` and `muse-shell.js` at `20261128-ag3`, or `-ag4` if they're already
     released;
   - update the pins.
7. **Tests:**
   - **Browser tests (local server), 375 and 1440 px, with the PostHog host route-intercepted:**
     - PostHog loads with no click;
     - a `Europe/Berlin` timezone (set through Playwright's `timezone_id`) loads it cookieless
       and leaves nothing stored on the device;
     - `America/Los_Angeles` loads it normally;
     - "Turn off analytics" stops it and survives a reload, and "Turn on analytics" brings it
       back;
     - Do Not Track gives no PostHog.
   - **Account and dialogs:**
     - "Manage subscription" shows only for a paid plan, posts to `/billing/portal` (mocked)
       and follows the URL;
     - a 409 shows the message;
     - the sign-up notice and plans notice appear with working links.
   - **API calls:** the per-page ceilings in `tests/test_api_calls_per_page_e2e.py` stay the
     same or go down.
   - **Mutation checks:**
     - load PostHog with cookies for a `Europe/` timezone, and a test fails;
     - drop the stored opt-out, and a test fails;
     - show "Manage subscription" on a trial account, and a test fails.
   - **Report:** add the before and after of every legal sentence you change.

**Nav's steps** (in the report, not yours):
- In PostHog's project settings, turn on cookieless mode. Report the exact setting name from
  PostHog's docs.
- Turn on Stripe's customer portal in live mode
(Stripe dashboard, Settings, Billing, Customer portal), allow cancelling at the end of the
period, updating the payment method and seeing invoices, and add the Terms and Privacy links
there. Until then, the button answers "Billing portal is unavailable."
