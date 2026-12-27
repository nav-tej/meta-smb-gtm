# Results page parity with PR #63, Dec 23

Claude subagent, branch `claude/results-ui-parity-dec23`, worktree
`/Users/nav/muse-worktrees/results-ui-parity-dec23`, base `2e05851` (the night candidate:
round 10, PR #70, and Starter in Create, PR #69). PR into `claude/rc-night-dec22`.

**The ask:** round 10's Results page (`/progress`) does everything PR #63's browser test
(`tests/test_goal_results_e2e.py` at `56f422b`) checks, on PR #64's typed contract (`measured`,
`status: reported | unknown`, nullable counts), never #63's request schema (`metrics_version`,
`primary_metric`, `qualified_inquiries`). Every account save sends a `request_id`.

**Two additions from the coordinator while this ran:**

- Create's result link for the setup starter (`/progress?title=...&channel=...`, no post id) must
  run the typed form from the saved goal.
- PR #74 (result guarantees) adds `link_note` and `already_saved` to `POST /api/v1/outcomes`.
  PR #74 is merged into this branch, and the page is tested against its real server.

**Files:**

- `src/api/static/progress.html` is the only product file.
- New: `tests/test_results_parity_e2e.py` (1 static test and 6 browser tests).
- Updated for the typed form without a post link: `tests/test_typed_results_ui_e2e.py` (round 10's
  "legacy form without a post" block) and `tests/test_one_editor_e2e.py` (fills the question's box
  when it is visible, as `tests/test_event_audit_e2e.py` already did).
- Screenshots: `docs/launch/screenshots/results-parity-dec23/` (12 files).
- Mutations: `/Users/nav/muse-worktrees/.coordinator/mutations/results_parity_mutations.py`, log
  `/Users/nav/muse-worktrees/.coordinator/logs/results_parity_mutations.log`.

No server file, `today.js`, `welcome.js`, SQL, flag, env, paid call, email or deploy. No shared
script or stylesheet changed, so no `?v=` bump.

## Parity table

"Round 10" is `progress.html` at `2e05851`. Every "This branch" row is checked by a test in
`tests/test_results_parity_e2e.py`.

| # | PR #63 behavior (its test) | Round 10 | This branch |
|---|---|---|---|
| 1 | The goal comes from the owner's workspace; `?goal=` in the address never sets it | Yes (reads `onboarding.goal` only), untested | Tested on a log link with `goal=orders` and signed out with `?goal=subscribers` (RP-M13) |
| 2 | One question leads the form | No: title, channel and minutes came first. At 375 x 667 the input sat below the dialog's fold, and Save was about 400 px further down | The question comes first, then the optional counts, then "About this post". The question takes the focus, and a sticky footer keeps Save in view. Order and in-view checks run at 375 x 667 and 1440 x 900 (RP-M15) |
| 3 | Leads: inquiries and bookings logged apart | Inquiries only; bookings could not be logged at all | A Bookings box for leads, services and "both" sellers. 3 inquiries + 1 booking are stored apart, never as clicks or orders (RP-M14) |
| 4 | Authors: "Copies sold"; no orders, products, shops or artworks on the page | Partly: an author whose goal is sales was asked "How many orders?" | "How many copies sold?" for that author, and copies sold as an extra beside the subscribers question. The page text is checked with the dialog open and after saving (RP-M11) |
| 5 | Check later: no POST, event or save; the link stays and a reminder offers it | Yes, on a post link | Kept. Also on Create's title-only starter link (RP-M10), and Escape works as Check later |
| 6 | A blank form (minutes alone) is refused | Only on a post link; without one, a blank saved zeros | Refused on every path, in plain words, with the focus on the question |
| 7 | An explicit 0 is kept apart from a blank | Only on a post link; the no-link form sent a blank as 0 (reach, clicks, orders, revenue) | Typed on every path (post link, starter link, no link, signed out, sample) (RP-M3) |
| 8 | Unknown revenue is never $0 or a loss | Typed results yes. A blank no-link form stored revenue 0, so the tile read "$0" and net return read "-$12" on a paid plan | Revenue counts only when measured, or above 0 on an older result. Net return needs revenue on every result, and a server null stands (RP-M4, RP-M5) |
| 9 | Partial revenue coverage is stated | No | "Counted on 1 of 2 results" under the revenue tile; net return "Not counted yet" with "Needs revenue on all 2 results (1 counted)" |
| 10 | Older (legacy) results stay recognizable, with no invented signups, inquiries or bookings | Combined labels kept, zeros hidden, no marker | Adds an "Older result (combined counts)" badge, and older rows stay out of the totals (RP-M16) |
| 11 | The saved row shows an entered 0 | Yes | Kept ("New subscribers: 0", "Orders: 0") |
| 12 | A blank main result reads as unknown on the row | No | "Orders: not counted", from PR #74's `primary_metric` stamp (RP-M20) |
| 13 | Separated reported counts | No | A "Counted so far" box: each count's total with how many results counted it, 0 included (RP-M17) |
| 14 | Notes | No notes box | Optional notes (500 characters max), kept through a failed save and shown on the row |
| 15 | A next step after save, linking to the campaign | Shown on campaign cards and Home only | After a save tied to a campaign, the campaign's `next_change`, worded by the server, from one GET after the save. `check_after` is shown only for `wait` (RP-M12) |
| 16 | `request_id`: reused on an identical retry, new on an edit | None | Each account save sends one. It is reused after a failed or timed-out save of the same submission and is new once the form changes (RP-M1, RP-M2) |
| 17 | The local list is deduped by result id | No: rows were pushed | Upsert by id. A lost reply followed by a retry keeps one row (RP-M6) |
| 18 | Failures keep the form (401, 409, 422, network) | Yes; a 422 list or a 5xx page fell back to one generic sentence | Each failure has its own plain sentence. A save that hangs is stopped after 20 s, and the same key is kept for the retry (RP-M7) |
| 19 | A lossy old-server reply is refused | No | A saved result without `measured` is not shown or counted as saved: "We couldn't confirm your numbers were saved the way you typed them..." (RP-M9) |
| 20 | An account change during a save | No: the result landed in the new account's list on this device | Not added or counted, with a plain sentence (RP-M8) |
| 21 | A mismatched owner gets a 409 | Server sentence shown | Tested with the real server's sentence |
| 22 | An account switch clears the other account's rows | Yes | Tested |
| 23 | No extra page-load calls | Yes (5) | Tested: 5 at most, no repeats, and no campaigns read on load |
| 24 | Analytics allowlist; no ids or counts | Yes | Unchanged keys, asserted as exact dicts; `request_id` is never in an event |
| 25 | Signed out, no link: blank refused, zero POSTs, 0 kept on the device | No: legacy form | Tested |
| 26 | Sample shop: saved on the device as the sample's, title "Progress" | Legacy form | Typed; tested |
| 27 | 375 and 1440 px with no horizontal overflow | Yes | Tested. The 375 px page audit from `tests/test_mobile_keyboard_e2e.py` also runs with the dialog open: accessible names, contrast, and 44 px tap targets on phones |
| 28 | Keyboard and labels | Labels yes. The pills stacked into tall cards (`.pg-form label` beat `.pg-choice-pill`), and the question didn't take the focus | Pill layout fixed, the focus starts on the question, and a keyboard-only save is tested (Enter on a blank, type 0, Tab, Tab, 18, Enter). Hidden boxes are disabled, so they can't block a save |

## The coordinator's additions

**Create's starter link.** Fixed in `progress.html`:

- `/progress?title=My starter post&channel=instagram` opens the typed form with the question for
  `onboarding.goal`.
- It offers Check later, and the reminder keeps `title` and `channel`.
- It saves a typed result (tested in `test_starter_link_signed_out_and_sample_paths_e2e`,
  RP-M10).

**What `progress.html` can't fix: the starter's result reaching `next_change`.**

- `next_change` reads a campaign's posted posts and the results matched to them by `post_id`
  (`campaigns.logged_for`).
- Create's link has no post id, because the starter is a draft kept in the browser
  (`muse.starter.v1:<owner>`), not a saved post.
- It needs two things:
  1. The starter saved as a workspace post with an id, in the campaign's drafts, when the seller
     presses "I posted this". That is server work (a route, or setup writing it to
     `research.first_posts` or `campaign_posts`).
  2. `today.js` `buildLogResultHref` adding `post=` (and `campaign=`). It already does this when
     `state.setupPostId` or `state.campaignPostId` is set.
- Then `/progress` sends `post_id` and `campaign_id` with no further change.

**PR #74 (`link_note`, `already_saved`, its 409s).** Merged into this branch (`39f664f`), then the
night branch too (`0fd5ebd`, with PRs #71 to #73). Both merges were clean.

- **After every save:** `#pgSavedNote` says "Saved to your account." or "Saved on this device."
  When the server sends a `link_note`, it appears verbatim beside that sentence ("Saved, but not
  linked to that post: we couldn't find it in your setup.").
- **`already_saved: true`:** "Already saved: this is the result you logged before, so we didn't
  add it again." The returned result replaces its row instead of adding one. `result_logged` is
  sent at most once per result id on this page.
- **Both 409s** (a key reused for other numbers; a link whose title would count one result twice)
  show the server's sentence and keep the form.
- **Tested against PR #74's real server** in `test_pr74_link_note_already_saved_and_refusals_e2e`
  (RP-M18, RP-M19).

## Decisions and reasons

- **One typed form, with or without a post link.** This reverses round 10's brief ("keep the
  legacy form for results logged without a post").
  - The legacy form is where a blank became 0, and so where unknown revenue read as "$0" and a
    loss.
  - The server takes typed requests with or without links.
  - The only differences left are Check later (a link) and Cancel (no link).
- **The optional counts.** Every count the old form held, split apart, minus the question's own:
  - reach, clicks and revenue for everyone;
  - inquiries, except for authors;
  - orders (copies sold for authors), except for services-only sellers;
  - bookings, except for authors and products-only sellers.

  Without the split, making the no-link form typed would have stopped an author with a subscribers
  goal from logging copies sold at all.
- **The question when the goal has no count of its own:**
  - copies sold for an author;
  - inquiries for services;
  - orders otherwise (round 10 asked "How many orders or bookings?", which folded bookings into
    orders).

  PR #74's server stamps the same count (`primary_count`, written to mirror `currentGoalSpec`), so
  the page sends no `primary_metric`.
- **Revenue and net return.**
  - Revenue counts only when a result measured it, or when an older result holds more than 0. The
    old form saved a blank as 0, the same reading rule as the server's `decided_counts`.
  - Net return shows only when every result counted revenue. A server null always stands.
  - PR #74's summary nulls a partial net too. It still counts an older result's revenue 0 as
    reported, so with an older 0 the page is the stricter of the two.
- **The next change after a save.**
  - It is the server's `next_change`, not rules copied into the page. PR #71 changed those rules
    tonight, and the card followed without an edit.
  - It costs one GET after the save. It is not shown again after a reload: Home's "This week" card
    and the campaign card show it, and the page-load budget stays at 5.
- **`request_id`.**
  - It is `res_` plus 24 random hex digits from `crypto.getRandomValues` (28 characters; PR #74
    accepts `^[A-Za-z0-9_-]{8,64}$`).
  - It is kept for the same submission (every field sent) by the same owner until a save is
    confirmed. Any change makes a new one.
  - A save that hangs is aborted at 20 s, so a slow server never leaves Save disabled.
- **One `result_logged` per result.** An `already_saved` reply sends the event only if this page
  hasn't sent one for that result id.
  - The key is cleared once a save is confirmed, so on this page an `already_saved` reply only
    follows a lost or timed-out first reply. Nothing was counted for that result yet, so it is
    counted once.
  - To send nothing at all on `already_saved` instead, delete one condition.
- **Freezing the question.** The first number typed freezes the question and the boxes on screen.
  Before, a workspace that finished loading after the seller started typing could turn a number
  typed as orders into signups.
- **Validation in words.** The form is `novalidate`, and every refusal is one plain sentence in
  `#pgFormError` (`role="alert"`). Hidden boxes are disabled, so a hidden invalid number can never
  block a save silently.

## Tests

All runs used `NO_PROXY=127.0.0.1,localhost` and `PYTHONDONTWRITEBYTECODE=1`, with local
127.0.0.1 servers only.

**New file `tests/test_results_parity_e2e.py`:**

- `test_results_parity_static_contract`
- `test_author_question_keyboard_coverage_and_next_change_e2e`
- `test_artist_failed_saves_keep_the_form_and_reuse_request_id_e2e`
- `test_consultant_inquiries_apart_from_bookings_e2e`
- `test_starter_link_signed_out_and_sample_paths_e2e`
- `test_pr74_link_note_already_saved_and_refusals_e2e`

Command: `/Users/nav/meta-smb-gtm/.venv/bin/python -m pytest -q -p no:cacheprovider
tests/test_results_parity_e2e.py`. Result: **7 passed**. The 6 browser tests take about 15 s
together.

**Related suites:** 40 files covering every test that logs, renders or pins Results, the Home,
campaign and walkthrough suites that visit `/progress`, the API calls ceiling, the 375 px audit,
and the copy and secrets checks.

- Before PR #74: **218 passed**.
- On PR #74's server, with `tests/test_result_guarantees.py` added (41 files): **335 passed**.
- After the last page change: **25 passed** (11 files: the suites that save results, the 375 px
  audit, the call ceilings, and the copy and secrets checks).
- On the merged night branch (`0fd5ebd`): **271 passed** (29 files, including round 11's
  `tests/test_whole_loop_e2e.py`, `tests/test_next_change_rules.py` and
  `tests/test_mark_posted_hang_e2e.py`).

**Checks:**

- `ruff check` and `ruff format --check` pass on every Python file touched.
- `node --check` passes on `progress.html`'s inline script.
- No em dash, `innerHTML`, `outerHTML` or `insertAdjacentHTML` in `progress.html`.
- Tracked screenshots the suites rewrote (`setup-loop-dec07`) were restored with `git restore`.

**Not run:** the full gate (`make check`) and the launch audits. They belong to the coordinator's
merged-candidate gate.

## Mutations: 20 of 20 caught

Each run replaced exact snippets in `progress.html` and ran one focused test. It restored the file
from an in-memory copy (never `git checkout`), and the SHA-256 matched after all 20.

| # | Mutation | Test that failed |
|---|---|---|
| RP-M1 | a retry after a failed save gets a new `request_id` | artist |
| RP-M2 | `request_id` is not sent | author |
| RP-M3 | a blank count is sent as 0 | consultant |
| RP-M4 | net return shown with revenue unknown on some results | starter / signed out (device) |
| RP-M5 | an older result's 0 counts as revenue | consultant |
| RP-M6 | a replayed reply adds a second row (no dedupe by id) | artist |
| RP-M7 | a hung save is never stopped | artist |
| RP-M8 | a save that finishes after an account change is added and counted | artist |
| RP-M9 | a save the server can't confirm as typed is shown as saved | artist |
| RP-M10 | Create's title-only starter link gets no Check later | starter |
| RP-M11 | an author whose goal is sales is asked for orders | author |
| RP-M12 | the next change shows a review date for a kind other than `wait` | author |
| RP-M13 | the address's `?goal=` picks the question | starter |
| RP-M14 | a consultant can't log bookings apart | consultant |
| RP-M15 | the question doesn't take the keyboard focus | author |
| RP-M16 | older results' combined counts go into the totals | consultant |
| RP-M17 | a measured 0 is left out of the totals | author |
| RP-M18 | an `already_saved` reply for a counted result sends a second event | PR #74 |
| RP-M19 | the server's `link_note` is not shown | PR #74 |
| RP-M20 | a row whose asked count was left blank says nothing about it | PR #74 |

**The first run caught 19 of 20.** RP-M4 survived: PR #74's server now nulls a partial net return
on account saves, which hid the page's own rule. The signed-out test now logs revenue on 1 of 2
results on the device, where no server summary decides. The rerun caught all 20.

## Screenshots

`docs/launch/screenshots/results-parity-dec23/`:

- the dialog: `author-modal-375.png`, `author-modal-1440.png`, `artist-modal-375.png`,
  `artist-modal-1440.png`, `consultant-modal-375.png`, `consultant-modal-1440.png`;
- the saved page, full length: `author-saved-375.png`, `author-saved-1440.png`,
  `artist-saved-375.png`, `artist-saved-1440.png`, `consultant-saved-375.png`,
  `consultant-saved-1440.png`.

To regenerate, set `MUSE_RESULTS_PARITY_SHOTS` to that folder and run the author, artist and
consultant tests.

## Open

- **The starter's result and `next_change`** need a saved post id (server, then `today.js`). See
  "The coordinator's additions" above.
- **`data-workspace-loaded` on a signed-out page** (a test marker; round 10's code, unchanged) is
  never set. The account-change listener bumps the sync sequence during the first load, and nothing
  re-syncs. Tests wait for the signed-out snapshot instead.
- **A legacy-shaped mock in `tests/test_results_channels_e2e.py`.** Its outcome has an id and no
  `measured`, so the page now shows "couldn't confirm". The test checks only the request, so it
  passes; the mock could add `measured`.
- **Older results' revenue 0.** The page reads it as unknown, and PR #74's summary reads it as
  reported (old meaning). If the server should agree, it is a one-line change in
  `summarize_outcomes`.
