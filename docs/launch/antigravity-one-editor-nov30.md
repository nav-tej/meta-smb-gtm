# Antigravity brief: one place to make a post (Nov 30)

Coordinator: Claude. Nav approved merging the two editors on Nov 30 ("fix the today and create
also to simplify and improve that user flow").

Read first:
- AGENTS.md section 11 and the `/today` and `/create` notes in section 12;
- `docs/launch/DESIGN_CRITIQUE_NOV30.md`;
- your own `ANTIGRAVITY_ONE_SHELL_NOV29.md`.

## Why

A creator who wants to make this week's post has to choose between `/today` and `/create`:
- `/today` is a single screen, 6.2 phone screens long.
- `/create` is 3.5 screens plus four steps.
- Both have website import, photo, destinations and the "Using:" line.
- They link to each other at the top ("Open Today's post →").
- On `/today` the post fields start about 1,600 px down, under setup work that setup already
  did.

## The design (decided)

**`/today`, the single-screen editor, is the one place to make a post. The nav calls it
"Create".**
- It is free, already accepts a move handoff (`readRecommendationHandoff`), and shows the post on
  one screen.
- `/create`'s four steps become **"Custom post"**, reached from inside it, for a post built step
  by step (series, scenes, Muse ideas).
- URLs stay as they are (links, tests and bookmarks keep working).

## Branch

`gemini/one-editor-nov30` from `origin/claude/ux-gap-ad-loop-nov17` at its tip (`421f992` or
later). If your `gemini/claude-files-a11y-nov30` is finished but not merged yet, merge it into
this branch first with a merge commit, so `seller-memory.js` carries both.

## Build

1. **Shared header (`muse-shell.js`).**
   - One nav item, **Create**, pointing to `/today`. It is marked current on both `/today` and
     `/create`.
   - Remove the separate "Today" item.
   - Every link text that says "today's studio", "Open Today's post", "Daily desk" or "Full
     studio" becomes "Create" or "Make this week's post".
   - Check `welcome.js`'s "This week's plan" card; it has none of these.
2. **`/today` opens on the post.** Order, top to bottom:
   1. When a move was handed over: one banner with the move's title and its one-line reason,
      labelled "Why this fits", or "Heads up" when `over_budget`, the same rule as `whyLabel()`.
   2. The item line: "<business> · <item> · Change item".
   3. The photo, with **one** "Add photo".
   4. Platform tabs, opening line, your words.
   5. Copy, Download and "I posted this".
   6. A quiet link, "Custom post with more options →", to `/create`, carrying the item and the
      move handoff.
   7. The own brief and plan, below the post.

   Also:
   - **"Change item" panel:** the website and import UI moves into a "Change item" disclosure.
     That covers "Add or change website", Find products, Remember this website, Save website
     only, Choose an image and "Enter details manually".
     - It is closed when a website is saved or an item is set.
     - It opens by itself when the seller has neither, and when the first-visit import needs
       them.
     - The "We could not find listings" note moves inside it and says "below", not "above".
   - **Title:** `<title>` "Create | Muse Growth Studio". The `h1` reads "Make this week's post"
     (keep "One good post today." only for the sample shop if a test needs it). Drop the
     "TODAY'S POST" kicker.
3. **`/create` becomes "Custom post".**
   - **Title:** `<title>` "Custom post | Muse Growth Studio".
   - **`h1`:** "A custom post", with "Step by step: what to promote, the idea, your words, then
     share." under it. No more "Something you made. A story worth sharing." for every products
     seller; authors and services sellers read it too.
   - **Top link:** remove "Open Today's post →". Add a quiet "← Quick post" in the intro instead.
   - **Step 1 for a signed-in own workspace:**
     - no "My workspace / Sample shop" switch; the header's workspace switch has it;
     - the website panel collapses to "Website: <site> · Change" when one is saved.
   - **Status chip:** "Draft & manual mode · 0 runs used" becomes "Free draft".
4. **Move handoffs land on `/today`.**
   - **Links to change:**
     - the ranked move links and `topMoveHref` in `seller-memory.js` (from Claude, Nov 30);
     - `muse-shell.js` line ~1145 (`/create?workspace=own&sm_handoff=`).
   - **`/today` applies the handoff:** the item, the angle and the destination when it has
     one, plus the banner in item 2.1.
   - **`over_budget`:** `tests/test_over_budget_handoff_e2e.py` moves its `/create` assertions
     to `/today`. The "Heads up" wording must survive.
   - **"Custom post with more options"** passes the same handoff on to `/create`.

5. **Activation events (Nov 30 critique item 6).**
   - **Why:** the activation metric is "first post copied or downloaded within 7 days of
     sign-up". No page sends an event for it today; only autocapture clicks reach PostHog.
   - **How:** send through `window.museTrack(name, props)` (`analytics.js`). It respects the
     opt-out, Do Not Track and the scrubber.
   - **Events:**
     - `post_copied`, `post_downloaded` and `post_marked_posted`, from `/today` and `/create`;
     - `result_logged`, from `/progress`.
   - **Props are allowlisted:**
     - `page`: `today` | `create` | `progress`;
     - `workspace`: `own` | `sample`;
     - `platform` (instagram, facebook...);
     - `from_move` (boolean: did a move handoff open this post?);
     - for `result_logged`: `channel` and `has_orders`.
   - **Never send** post text, names, links, prices or amounts.
   - **Tests:** one per event that fires (mock `window.museTrack`), plus one asserting that no
     prop carries the post text.
   - Claude adds `this_week_post_opened` and `this_week_result_opened` on the home card. Nav
     approves the PostHog funnel itself: sign-up, setup done, first draft, first copy or
     download, first result logged.

## Rules that still hold (AGENTS.md section 12)

- **Calls per page:** `tests/test_api_calls_per_page_e2e.py` ceilings do not go up.
- **First-visit import:** it runs once per account per device, only with
  `listing_import.first_visit`, never uses a Muse run, and never locks the page.
- **Paid plans:** `planAfterImport()` never overwrites a paid Muse plan.
- **The sample shop:** keeps its brief and wording.
- **The own workspace:** never shows the sample.
- **Business-type wording:** `business_type: null`, `products`, `services` and `both` keep
  their walkthrough wording. `creator_kind` is new (art, books, services, mix); leave book wording
  for the author walkthrough.

## Tests

- **Update, never weaken:**
  - the one-shell nav test;
  - the today and create tests that click into the import panel (open "Change item" first);
  - the title pins;
  - the over-budget handoff test.
- **Add** `tests/test_one_editor_e2e.py`, covering 375 px and 1440 px:
  - the nav has one Create item, current on both pages;
  - `/today`'s opening line field starts in the first 900 px on a phone for a seller with a
    saved website;
  - "Change item" is closed then, and open for a seller with no website;
  - one "Add photo";
  - a move handoff shows its banner on `/today`;
  - "Custom post with more options" reaches `/create` with the handoff;
  - `/create` has no top link to `/today` and no workspace switch in step 1 for an own seller.

## Mutation checks (each must fail, then restore)

1. Put the "Today" nav item back.
2. Open "Change item" by default for a seller with a saved website.
3. Send the ranked move links to `/create` again.
4. Drop the "Heads up" label from the `/today` move banner.

## Report

- Write it to `docs/launch/ANTIGRAVITY_ONE_EDITOR_NOV30.md`: before and after screenshots at
  375 px for `/today` and `/create`, and the "first screen" measurements.
- **Before you report:** run the full gate (`BILLING_PGLITE_DIR` set), both audits, all 8 Node
  contracts and the four mutations.
- **Local only:** browser tests on `127.0.0.1` only; no deploys, settings or paid calls.
- **Commits:** commit and push after each checkpoint. Never push to the integration branch or
  `main`.
