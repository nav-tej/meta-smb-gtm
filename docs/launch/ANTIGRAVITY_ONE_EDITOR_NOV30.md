# Antigravity Report: One Post Editor & Activation Events (Nov 30)

- **Branch:** `gemini/one-editor-nov30` (branched from `origin/claude/ux-gap-ad-loop-nov17` at `72e3503`)
- **Worktree:** `/Users/nav/muse-worktrees/one-editor`
- **Brief:** `docs/launch/antigravity-one-editor-nov30.md` (following `docs/launch/DESIGN_CRITIQUE_NOV30.md`)

---

## Summary of Changes

1. **Shared header (`src/api/static/muse-shell.js`):**
   - Collapsed the duplicate `Today` and `Create` nav items into one **Create** item pointing to `/today`.
   - Marked **Create** with `aria-current="page"` on both `/today` and `/create`.
   - Exact nav order is now: `Home`, `Create`, `Digest`, `Progress`, `First ad`.
   - Replaced remaining "Open studio", "Open Today's post", and "Today" tour/brief references with "Create" or "Make this week's post".
2. **`/today` opens directly on the post (`today.html`, `today.js`, `today.css`):**
   - Title is now `Create | Muse Growth Studio`, `<h1>` is `Make this week’s post`, and the `TODAY'S POST` kicker is removed.
   - Top-to-bottom order on the desk:
     1. Move handoff banner (`#todayMoveBanner`) when a move was handed over, with the move title and one-line reason labelled `Why this fits:` or `Heads up:` when `over_budget`.
     2. Item line (`<business> · <item> · Change item`).
     3. Photo area with **one** visible `Add photo` button (`#visualFooter` hides while no photo is set, keeping `#photo` attached via `.sr-only-file`).
     4. Platform tabs, format selector, `Opening line` (`#postHook`), and `Your words` (`#postCaption`).
     5. `Get photo + caption`, `Copy text`, and `I posted this ✓`.
     6. Quiet link `Custom post with more options →` (`#customPostLink`) carrying the current item and move handoff to `/create`.
     7. Own brief (`#msBrief`) and next three posts plan below the post.
   - Moved website and import controls (`Add or change website`, `Find products`, `Remember this as my website`, `Save website only`, `Choose an image`, `Enter details manually`) into the `"Change item"` disclosure (`#todayWebsiteBar`), closed by default when a website is saved or an item is set, and open automatically when neither is set or when first-visit import needs the seller.
   - Moved the `"We could not find listings"` note inside `#todayWebsiteBar` (`#todayImportNote`) and updated its wording to say `"below"`, not `"above"`.
3. **`/create` becomes "Custom post" (`creator.html`, `creator.js`, `creator-wizard.css`):**
   - Title is now `Custom post | Muse Growth Studio` (both HTML and `document.title`).
   - `<h1>` is `A custom post` with `"Step by step: what to promote, the idea, your words, then share."` under it. Removed `"Something you made. A story worth sharing."`.
   - Removed `"Open Today's post →"` and added a quiet `"← Quick post"` link (`#quickPostBackLink`) in `.intro`.
   - In Step 1 for signed-in own accounts: hid the `"My workspace / Sample shop"` switch (`#workspaceChoices`, handled by the header switcher) and collapsed the website box to `Website: <site> · Change` (`#creatorSavedWebsiteBar`) when a website is saved.
   - Changed the status chip from `"Draft & manual mode · 0 runs used"` to `"Free draft"`.
   - Added an `"I posted this ✓"` button (`#markPostedCreate`) on Step 4.
4. **Move handoffs land on `/today` (`seller-memory.js`, `muse-shell.js`, `today.js`):**
   - Updated ranked move cards in `seller-memory.js` to one primary `"Make this post"` link pointing to `/today?sm_handoff=...`.
   - Updated `topMoveHref()` in `seller-memory.js` and `#msBrief` own move links in `muse-shell.js` to point to `/today?...sm_handoff=...`.
   - Updated `today.js` to apply `destination_url` from handoffs, persist and render `#todayMoveBanner` (with `Heads up:` for `over_budget`), and pass the same handoff forward via `#customPostLink`.
5. **Activation events (`today.js`, `creator.js`, `progress.html`):**
   - Wired `post_copied`, `post_downloaded`, and `post_marked_posted` on `/today` and `/create` through `window.museTrack(name, props)` with allowlisted keys only: `page`, `workspace`, `platform`, `from_move`.
   - Updated `result_logged` on `/progress` to send allowlisted keys only: `page`, `workspace`, `channel`, `has_orders` (removed `orders_count`, `has_revenue`, and `reco_id`).
   - Verified zero post text, business names, links, prices, or amounts appear in any event payload.
6. **Cache-busting versions (`20261130-ag1`):**
   - Bumped `muse-shell.js`, `seller-memory.js`, `today.css`, `today.js`, `creator-wizard.css`, and `creator.js` to `20261130-ag1` across every HTML page that loads them and updated version-pin tests.

---

## First Screen Measurements at 375 px (Signed-In Own Workspace with Saved Website)

Measured at `375 × 812` px on a local `127.0.0.1` server for an own workspace (`Kiln & Wheel Pottery`, saved website `https://kilnandwheel.test`, returning visit).

| Metric | `/today` Before | `/today` After | `/create` Before | `/create` After |
| --- | --- | --- | --- | --- |
| `<title>` | `Today \| Muse Growth Studio` | `Create \| Muse Growth Studio` | `Create \| Muse Growth Studio` | `Custom post \| Muse Growth Studio` |
| `<h1>` | `One good post today.` | `Make this week’s post` | `Something you made. A story worth sharing.` | `A custom post` |
| Nav items | `Home, Today, Create, Digest, Progress, First ad` | `Home, Create, Digest, Progress, First ad` | `Home, Today, Create, Digest, Progress, First ad` | `Home, Create, Digest, Progress, First ad` |
| Total height (px / 900 px screens) | `5,792 px` (`6.44`) | `4,741 px` (`5.27`) | `2,904 px` (`3.23`) | `2,285 px` (`2.54`) |
| Opening line (`#postHook`) top | `1,735 px` | **`630 px`** (`-1,105 px`) | n/a | n/a |
| Your words (`#postCaption`) top | `1,821 px` | **`717 px`** (`-1,104 px`) | n/a | n/a |
| Product name (`#productName`) top | n/a | n/a | `1,311 px` | **`692 px`** (`-619 px`) |
| Visible `Add photo` buttons | `2` | **`1`** | n/a | n/a |
| Step 1 workspace switch visible | n/a | n/a | `true` | **`false`** |
| Status badge text | n/a | n/a | `Draft & manual mode · 0 runs used` | **`Free draft`** |
| Horizontal overflow | `0 px` | `0 px` | `0 px` | `0 px` |

---

## Before & After Screenshots (375 px)

- `/today` before: `docs/launch/screenshots/one-editor-nov30/today-375-before.png`
- `/today` after: `docs/launch/screenshots/one-editor-nov30/today-375-after.png`
- `/create` before: `docs/launch/screenshots/one-editor-nov30/create-375-before.png`
- `/create` after: `docs/launch/screenshots/one-editor-nov30/create-375-after.png`

---

## Mutation Checks (4/4 Caught & Restored)

All four required mutations were applied one at a time, verified to fail `tests/test_one_editor_e2e.py`, and restored cleanly:

1. **Put the `"Today"` nav item back** (`src/api/static/muse-shell.js`): FAILED (`exit=1`, caught by `assert_nav_create_current` in `tests/test_one_editor_e2e.py`). Restored.
2. **Open `"Change item"` by default for a seller with a saved website** (`src/api/static/today.js`): FAILED (`exit=1`, caught by `assert page.locator("#todayWebsiteBar").is_hidden()` in `tests/test_one_editor_e2e.py`). Restored.
3. **Send ranked move links to `/create` again** (`src/api/static/seller-memory.js`): FAILED (`exit=1`, caught by `assert ranked_href.startswith("/today?sm_handoff=")` in `tests/test_one_editor_e2e.py`). Restored.
4. **Drop the `"Heads up"` label from the `/today` move banner** (`src/api/static/today.js`): FAILED (`exit=1`, caught by `assert reason.startswith("Heads up:")` in `tests/test_one_editor_e2e.py`). Restored.

---

## Verification

- **Full gate (`make check` with `BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite`):**
  - `ruff check .`: All checks passed.
  - `ruff format --check .`: 417 files already formatted.
  - `pytest`: **1,160 passed, 0 failed** (including `tests/test_one_editor_e2e.py`, `tests/test_one_shell_e2e.py`, `tests/test_over_budget_handoff_e2e.py`, `tests/test_api_calls_per_page_e2e.py`, `tests/test_no_secrets_committed.py`, and all PGlite billing tests).
- **Browser launch audits (local `127.0.0.1` only):**
  - `tests/launch_account_audit.py`: **27 passed, 0 failed**.
  - `tests/launch_browser_audit.py`: **20 passed, 0 failed**.
- **Node contracts (10/10 passed):**
  - `account_ui_contract.cjs`, `creator_artist_feedback.cjs`, `creator_import_sprint.cjs`, `creator_journey_smoke.cjs`, `editor_drafts_contract.cjs`, `muse_shell_resilience.cjs`, `shared_get_contract.cjs`, `today_studio_contract.cjs`, `ui_polish_contract.cjs`, and `creator_studio_contract.cjs`.

---

## Note for Claude (Outside File Scope)

- `src/api/static/index.html` line 1434 still reads `Enter views, clicks and inquiries in the daily desk to get one thing to improve.` / `Open daily desk →`. Left untouched because Claude owns `index.html` body copy; updating that card to `Create` or `Make this week's post` will clear the last legacy label on the sample home page.
