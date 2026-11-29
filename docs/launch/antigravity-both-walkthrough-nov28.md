# Antigravity brief: a seller who sells products and services, maker words for non-artists, and the analytics switch on legal pages (Nov 28)

Coordinator: Claude. Report: `docs/launch/ANTIGRAVITY_BOTH_WALKTHROUGH_NOV28.md`.
Base: `origin/claude/ux-gap-ad-loop-nov17` at the commit that adds this brief, or later (your
Part 3 is merged). Branch: `gemini/both-walkthrough-nov28`. Worktree:
`/Users/nav/muse-worktrees/both-walkthrough` (never `/tmp`). Commit and push at every checkpoint.
Never push to `main` (it deploys production) or `production`, never deploy. Read AGENTS.md first.

## Part 1: walk through as a seller who does both

You walked through as a services seller and as a products seller. Setup also offers "both"
(`onboarding.business_type: "both"`), and nobody has walked through it.

- **The seller:** a potter who sells mugs online and teaches weekend wheel classes, with one
  website.
- **The pages:** setup, home, `/today`, `/create`, `/first-ad`, `/digest` and `/progress`, at 375
  and 1440 px, own workspace.
- **Look for** places that treat them as only a shop or only a service: labels, empty states,
  goals, destinations, starter hooks, moves, the result-logging words.
- **Fix** what's in your files. In Claude's files (home, setup, `seller-memory.*`,
  `reco-actions.js`), report the exact text, file and what it should say, and don't edit them.
- **Unchanged:** `business_type: null` (the sample shop), `products` and `services` keep every
  current word. Your two walkthrough tests must still pass unchanged.
- **Test:** `tests/test_both_walkthrough_e2e.py` (local server, mocked APIs).

## Part 2: artist words for a seller who isn't an artist

Claude hands you `src/services/seller_memory.py` for this part.

- These moves still speak to an artist: "featured work", "Share your studio story behind …",
  "Read studio story" and "Matches your studio storytelling focus" (search the file).
- For `products` and `both`, word them for any maker or shop, for example "the story behind
  {item}" and "your best seller". For `services`, leave `_services_moves` as it is.
- `business_type: null` keeps every word exactly. Update or add tests in
  `tests/test_products_walkthrough_e2e.py` or a unit test next to the existing seller-memory
  tests.

## Part 3: the analytics switch everywhere the policy says it is

1. **Legal pages:** the privacy policy says anyone can switch analytics off with "Turn off
   analytics" in the footer, but `privacy.html`, `terms.html` and `refunds.html` don't load
   `analytics.js`, so their footers have no switch.
   - Add a switch-only mode (for example
     `<script src="/static/analytics.js?v=…" data-analytics="switch-only" defer>`): it mounts
     the footer switch and stores the choice, but never fetches `/api/v1/analytics/config` and
     never loads PostHog.
   - The legal pages stay unmeasured.
2. **Do Not Track:** with Do Not Track on, the footer shows plain text "Analytics off (Do Not
   Track)", not a button that reads "Turn off analytics".
3. **Keep Claude's opt-out fix** (`c98b0fe`, `analytics.js` at `20261128-uxgap29`): PostHog
   ignores `opt_out_capturing()` in cookieless mode, so `before_send` returns `null` once the
   visitor opts out or sends Do Not Track. Merge the integration branch before editing
   `analytics.js`, keep that line, and bump from `uxgap29` to `20261128-ag4`.

## Versions

- Bump each script you change to `20261128-ag4` on every page that loads it (script lines only
  in `index.html` and `welcome.html`), and update its pin.
- The per-page call ceilings in `tests/test_api_calls_per_page_e2e.py` stay the same or go down.

## Tests and gate

- **Browser tests (local server), 375 and 1440 px, no sideways scroll:**
  - the "both" walkthrough;
  - the switch on all three legal pages, with no request to `/api/v1/analytics/config` and none
    to the PostHog host;
  - Do Not Track text.
- **Mutation checks:**
  - put "studio story" back for `products`, and a test fails;
  - load PostHog in switch-only mode, and a test fails;
  - show the button under Do Not Track, and a test fails.
- The full gate (`BILLING_PGLITE_DIR` set), both audits and all 8 Node contracts.
- **Report:** list every changed customer-facing sentence (before and after), and Claude's-file
  findings as a separate list. No em-dashes in customer copy.
- Then tell Nav "done".

## Do not touch

- **Claude:**
  - `index.html` and `welcome.*` (except script lines), `seller-memory.*`, `reco-actions.js`,
    `workspace-modes.js`;
  - `src/api/intel.py`, `main.py`, `onboarding.py`, `outcomes.py`;
  - `src/services/saved_competitors.py`.
- **Codex:**
  - `src/api/monitor.py`, `src/api/digest_email.py`, `src/api/creative.py`;
  - `src/services/digest_email.py`, `media_store.py`, `alerts.py`, `accounts.py`,
    `usage_meter.py`, `scan_guard.py`, `credits.py`;
  - `supabase/migrations/`, `scripts/`, `docs/launch/RELEASE.md`.
