# Antigravity brief: setup hands off to the weekly loop (Dec 7)

Coordinator: Claude. Branch `gemini/setup-loop-dec07` from `origin/claude/ux-gap-ad-loop-nov17`.
PR 1 covers parts 1 to 4; PR 2 (`gemini/page-copy-dec07`) covers part 5 after PR 1 is merged.
Local browser tests only (127.0.0.1). No SQL, env, Vercel or live Muse calls.

## Why

Plan v2's 10-creator test asks whether a creator will:
1. post the first post in week 1;
2. come back in week 2;
3. click checkout.

Setup research (steps 2 to 4, `RESEARCH_RUN_LIVE`) is built and about to go on. But everything it
produces stays on `/welcome`:

- **Similar businesses never reach the watchlist.** `setup_steps.py` saves them only in
  `profile_meta.research`. Home's "This week's plan" reads `onboarding.competitors`, so right after
  setup finds 3 similar sites it says "Add a competitor so we can watch what changes."
- **The first posts can't be edited in the real editor.** "Open Create" (`#wkPostsOpenCreateBtn`)
  is a plain link to `/today`, so the post isn't loaded.
- **"Mark posted" stays in setup.** `POST /setup/posts/{id}/posted` updates only
  `research.first_posts`. Home's Result row and `/progress` read `document.outcomes`, so neither
  sees it.

Fix the handoff, then add what the test needs to be measured.

## 1. The guest home hero

At 375 px the hero stacks:
- the subtitle;
- the promise line;
- the link box with a filled "Read my pages";
- four business-type chips across three rows;
- "Preview the sample shop dossier";
- a second filled button.

At 1440 px the header adds a third filled button. That breaks the Nov 30 rule of one filled button
per view.

**Do:**
- **One filled button in the hero:** "Read my pages". The hero's account button
  (`#heroStartFreeBtn`, `.hero-btn-primary`) becomes an outlined button:
  - add `.hero-btn-outline` next to `.hero-btn-primary` in `pricing-modal.css`;
  - keep its id, `data-hero-primary`, `data-track` and the text the shell sets;
  - leave the header button unchanged.
- **Chips after the scan:** hide `.demo-chips-row` until a Step 1 result shows, then show the chips
  under "We think you offer …" as "Not right? Pick one:". The scan's own guess still decides when
  the visitor picks nothing.
- **Subtitle:** "We check what similar sellers changed, pick one move that fits your time, and
  draft the post. You review it and post it yourself."
- **Keep:** the `<title>`, the h1, `.hero-path`, "Explore the free demo ↓", the activation events
  and the signed-out `/` ceiling of 8 calls.

## 2. Setup hands off to the weekly loop

**a. "Watch these" on the similar businesses screen.**
- Each verified similar business gets a checkbox, "Watch for changes (free)". Verified ones start
  checked; unverified ones start unchecked and say why.
- On "Continue", save each checked site through the existing `PUT /api/v1/competitors/saved`. Make
  one call per site, in order, with the owner header, and publish the new workspace version
  (`muse:workspace-version`) after the last one.
- No new write route, no crawl and no run.
- Home's "Changed" row then reads "3 sites: not checked yet. Checking is free."
- A failed save shows the server's message and keeps the other sites.

**b. "Edit in Create" on each first post.**
- The link is `/today?from=setup&post=<post_id>`.
- `today.js` finds that post in `profile_meta.research.first_posts` in the workspace it already
  loads, and loads its text and channel into the editable draft. No new GET; keep `/today`'s call
  ceiling.
- Follow the pattern of `from=profile&item=`, which opens Create on a profile item.
- A missing or removed post opens Create normally, with no error.
- "Open Create" on the posts screen opens the first post not yet posted.

**c. Posted state in both places.**
- "I posted this" in `/today`, on a post opened from setup, also calls the existing
  `POST /setup/posts/{id}/posted`, so setup and Create agree.
- Never create an outcome with zero numbers.

**d. Home's "This week's plan" knows the first posts** (`syncFirstMoveCard` in `welcome.js`):
- **Post row:** "Post 2 of 3 is ready" until all three are posted, linking to the next unposted
  post. After that, the usual move.
- **Result row:** when a first post is posted and no outcome is newer, it reads "You posted
  "<title>". Log how it did", linking to `/progress?title=<title>`. Add that prefill to
  `progress.html` if it's missing.

## 3. What the test needs to measure

**a. Two questions under the first posts**, both optional, one tap each:
- "Is this right about you?": Yes / Mostly / No;
- "Would you post this as-is?": Yes / With a few edits / No.

**How they are saved:**
- in `research.feedback = {profile_right, post_as_is, answered_at}`;
- through a new `POST /api/v1/setup/feedback` in `setup_steps.py`, with the same owner and
  version checks as the posted route;
- `research` stays behind `RESEARCH_RUN_LIVE`, so the route answers 404 with the flag off;
- event `setup_feedback` with `{profile_right, post_as_is}` only.

**b. How much was edited.** `post_marked_posted` on `/today` and `/create` gets `edited_share`:
- the values are `none`, `under_half` or `over_half`;
- it compares the posted text with the draft the seller started from (the setup post, or the move's
  draft), computed in the browser;
- never send text.

**c. How long setup took.**
- Event `setup_completed` with `minutes` as `under_5`, `under_10`, `under_20` or `over_20`.
- Measure from the first scan to `posts_completed_at`.
- If no start time is saved, save `research.started_at` when step 1's scan starts.

Add any new event or prop to the allowlist `analytics.js` uses, and check
`tests/test_legal_accuracy.py`.

## 4. New items reach the profile cards

The cards already follow edits and removals from "What we remember". An item **added** there still
shows only after a reload.

**Do it without a network call in the listener:**
- add to each card in the profile payload the entry keys it groups, for example `card.keys`
  (`seller_profile.py`);
- place an accepted entry that is on no card into the card whose keys include `entry.key`, or a
  last "Also on your profile" card;
- never place `dismissed` or `proposed` entries.

## 5. Page copy (PR 2, after PR 1 is merged)

Apply every `src/api/static/` row of `docs/launch/HERMES_COPY_AUDIT_DEC06.md`, plus its row for
`seller_profile.py` 1128. Leave out:
- the `legal/` rows (Nav approves those);
- rows whose suggestion is "Keep";
- the "Local tools" row (Nav decides).

**Rules:**
- Use "live AI" for the paid switch unless `HANDOFF_DEC07.md` says Nav chose another word.
- Change every pinned test in the same commit.
- Bump every `?v=` you change, on every page that loads it.
- Add `tests/test_seller_copy_we.py`. It fails when `src/api/static/*.html` or `*.js` has "Muse"
  followed by a verb ("can", "could", "couldn't", "is", "checks", "reads", "finds", "prepares",
  "walks", "will", "did", "does", "never", "understood", "returned", "finished", "took") outside
  comments. Keep an allowlist for "Muse Growth Studio", model credits and the photo note in
  `creator.js` 967.

## Tests (PR 1)

- `tests/test_logged_out_demo_v2_e2e.py`:
  - one filled button in `.logged-out-hero` at 375 and 1440 px;
  - no chip before a scan, chips after one;
  - "Read my pages" above the fold at 375 × 812.
- A new `tests/test_setup_loop_e2e.py` (4 own accounts, 375 and 1440 px, `RESEARCH_RUN_LIVE` on
  with Codex's ledger fixture `tests/setup_ledger_fixture.py`):
  - checked similar businesses land in `onboarding.competitors` and Home's "Changed" row;
  - an unchecked one doesn't;
  - "Edit in Create" loads the post text with no extra GET;
  - "I posted this" on `/today` marks the setup post posted;
  - Home shows "Post 2 of 3 is ready", then the Result row's prefilled log link;
  - both questions save, and the events carry only the allowed props;
  - with the flag off, `/setup/feedback` answers 404.
- Extend `test_profile_two_way_memory_card_sync_e2e`: an item added in "What we remember" appears
  on a card with zero extra `GET /api/v1/profile` calls.
- Update `tests/test_api_calls_per_page_e2e.py` only if a ceiling must rise, and say why.

## Mutation checks (report each)

1. Make the hero account button filled again: the hero test fails.
2. Save every similar business, including unchecked ones: the loop test fails.
3. Drop `from=setup` handling in `today.js`: the loop test fails.
4. Send the draft text in `post_marked_posted`: the loop test fails.
5. Drop the placing of new entries in `syncCardsFromMemoryEntries`: the profile sync test fails.

## Yours

- `src/api/static/` except `legal/`;
- `src/api/setup_steps.py` (the posted route and the new feedback route only);
- `src/services/seller_profile.py` (`card.keys` and the copy row);
- your tests and version pins.

Codex is changing `research_run.py`, `usage_meter.py`, the SQL files, the email modules and
`vercel.json`. Don't edit those.

## Report

`docs/launch/ANTIGRAVITY_SETUP_LOOP_DEC07.md`, with:
- screenshots at 375 and 1440 px:
  - the hero before and after a scan;
  - the similar businesses screen with "Watch these";
  - Home's plan after setup;
  - `/today` opened from a setup post;
- the full gate, both audits, the 8 Node contracts and the 5 mutations.

Commit and push after each part. Leave nothing uncommitted.
