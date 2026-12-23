# Starter post in Create (Claude subagent, Dec 22)

Brief: [claude-starter-in-create-dec22.md](claude-starter-in-create-dec22.md). Branch
`claude/starter-in-create-dec22`, worktree `/Users/nav/muse-worktrees/starter-in-create-dec22`,
built on the evening release candidate (`9382e5a` plus the brief, `56b89bb`). PR into
`claude/ux-gap-ad-loop-nov17`.

Files changed: `src/api/static/today.js`, `src/api/static/today.html` (version only), the five
tests that pin today.js's version, the new `tests/test_starter_in_create_e2e.py` and this report.
Nothing in `welcome.js`, `progress.html`, `campaign-workspace.js`, `muse-shell.js` or the server.

## The link setup should use

```
/today?from=starter
```

- **Exactly that,** with no other parameters, as a plain link in the same tab. Label: "Open in
  Create".
- **Where:** `#wkStarterPanel` in its review state (`data-state="review"`), next to "Copy post".
  The starter is under `muse.starter.v1:<owner>` there, which is the only place Create reads it.
- `own('/today?from=starter')` in `welcome.js` returns the same string, so either form works.
- Never add the offer, the words or the link to the address: Create reads them from the owner's
  key on this device.

## What the seller sees

**Signed in, with this owner's starter in this browser:** Create opens it as a new draft.

- **The item:** the offer title. The source line says "From your starter post", and the reason
  line under the page title is the starter's own "why this post".
- **The words:** Create's opening line holds one line of up to 180 characters, so it gets the
  offer title, or else the first sentence of the visitor's opening. "Your words" gets the rest of
  the opening, a blank line, then the customer action line exactly as setup shows it
  (`<label>: <link>`, or the reply line).
  - Copied, the post reads like setup's "Copy post", plus one paragraph break after the first
    sentence.
  - The action's label is the post's call to action, so Create adds no other one, and a link
    already in the words is not added again.
  - On Instagram and TikTok, a post with a link still gets Create's usual "through the link in my
    profile" line, as every draft does.
- **The channel:** the starter's channel. All five starter channels (Instagram, Facebook,
  LinkedIn, Pinterest, Newsletter) are Create channels.
  - The format is the channel's usual one: a text post for a newsletter, a photo post for the
    others.
  - A starter with no channel starts on the seller's first saved channel, like any new draft.
- **The destination:** the action's link when buyers act there.
  - It shows as "Booking or contact page" for a booked call, "My website" otherwise.
  - A reply has no link, so there is no destination and nothing is added to the copied post.
- **The rest of the week:** the other two posts come from the local starter plan, so opening the
  starter adds no request to the page load.
- **The address:** once Create has handled the link, it drops `from=starter`
  (`history.replaceState`). A reload, or the stage bar's Post step, reopens the draft, not the
  link.

**Otherwise, one plain line in `#notice`:**

| When | Create does | The line |
|---|---|---|
| No starter for this owner in this browser, another account's starter, the guest's sign-up note, or a starter setup would refuse | Opens as usual | "We could not find a starter post for this account in this browser." |
| This starter was opened here before, and a draft is here | Keeps the draft | "We opened your starter post here before, so we kept your latest draft." |
| First open, but the draft here has words the seller typed | Keeps the draft | "Your draft here has your edits, so we kept it and did not open your starter post." |
| The starter's link is a place to share | Opens it without that link | "Your starter post linked to a place to share, not where buyers act, so we left that link out. Add the link buyers should use in Edit details." |
| Signed out | The existing pattern, with a Sign in button | "Sign in to open your starter post." |

Signing in on that page reloads it (today.js already reloads on an account change), and it then
opens the starter exactly as for an owner who arrived signed in.

## Rules the code keeps

- **This owner's key only.** Create reads `muse.starter.v1:<owner>`, never the address, the
  server, another account's key, or the guest's `muse.signup_handoff.v1` note. Setup asks about
  that note first ("Did you make a starter post in this browser?"), and nothing on `/today` reads
  it, so a shared browser never attaches a stranger's post here.
- **The same checks as setup.** `validStarter` is ported from `welcome.js` with the same gates:
  version 1, a save time, a title and an opening, an http(s) link without credentials or a reply,
  a non-empty label, and the same length limits. The owner's own key has no age limit, as in
  setup's `readOwnStarter`.
- **Once per device.** When Create opens a starter, it writes its flow id to
  `muse.starter.opened.v1:<owner>` (`saved-<saved_at>` when a starter has none).
  - The same link again keeps whatever draft is here.
  - A newer starter (another flow) opens over an untouched starter draft.
  - With no draft left on the device, there is nothing to overwrite, so it opens again.
- **An edited draft wins**, even on a first open.
  - `draftWordsEdited()` compares the words on screen with every text the page put there itself:
    a handoff's words, the plan's post and the item.
  - A channel or format change is not an edit; typed words are.
- **A place to share is never the buyer's link.**
  - `VENUE_HOSTS` is the home page's list, and a test keeps the two lists equal.
  - Also refused, as on the home page: IP addresses, local names and links with credentials.
  - A refused link is left out of the destination and of the words, and the line asks for the
    buyer's link.
- **No new calls, no model calls.**
  - Opening the starter asks for nothing a plain own `/today` load doesn't: the account, the
    workspace, credits, the daily brief, readiness and seller memory.
  - No request carries the starter's words. Opening it puts nothing in the address beyond
    `from=starter`, which is then dropped. The Log result link is the one exception, as for every
    draft (see Open, below).
  - The server recorded no crawl or model call in any test.
- **Events: none added.**
  - `post_started` fires on open as it always does.
  - `post_copied`, `post_downloaded`, `post_shared` and `post_marked_posted` fire as for any
    draft, with their existing properties. The test checks `post_copied`: only `page`,
    `workspace`, `platform` and `from_move: false`, with no offer words or links.
  - `EVENT_AUDIT_DEC09.md` is unchanged.
- **Copy** says "we", with no em dashes and no "Muse" (checked in the test).

## Versions

`today.js` is `20261222-sc1` on `today.html`, its only page. The pins in
`test_one_shell_e2e.py`, `test_draft_evidence_e2e.py`, `test_both_walkthrough_e2e.py`,
`test_author_walkthrough_e2e.py` and `test_products_walkthrough_e2e.py` follow. `today.css` stays
`20261222-de1`.

## Tests and proof

All on a local `127.0.0.1` server (`_start_campaign_server`), `DEMO_MODE=true`, Playwright
Chromium.

- **`tests/test_starter_in_create_e2e.py` (new): 8 passed.** Five browser tests, each at 375 and
  1440 px:
  - **The fields** (`test_starter_opens_in_create_with_the_visitors_own_words`), for three
    starters:
    - an artist's link from their own site on Instagram, opened over an untouched profile-item
      draft;
    - a consultant's booking link on LinkedIn, copied as written with the link once;
    - an author's reply on a newsletter, with two lines of their own words, copied exactly with
      no link.

    Each checks the item, both fields of the words, the channel chip, the format, the
    destination and its label, the call to action, the source and reason lines, no notice and
    an empty `location.search`. It also checks:
    - the API calls are a subset of a plain own `/today` load's, with no `content-plan`;
    - no address or request body carries the starter's words;
    - the events on open are ones a plain load fires (only `post_started` was seen), with no
      offer words or links in any event;
    - no page or console errors, and no overflow at 375 px.
  - **Once only** (`test_reopening_the_link_never_overwrites_a_newer_draft`): a newer flow opens
    over an untouched starter draft; a format change survives the same link; typed words
    survive it; with no draft left it opens again; typed words win on a first open, and nothing
    is recorded.
  - **Owners** (`test_other_owner_guest_note_and_refused_starters_are_ignored`): another
    account's key and an unasked guest note are ignored and left untouched. Seven starters setup
    would refuse are refused (version 2, no save time, blank opening, no title, a `javascript:`
    link, an empty label, an unknown action).
  - **Places to share** (`test_a_place_to_share_is_refused_as_the_destination`): Instagram, a
    Facebook event (`m.facebook.com`) and Meetup. No destination, no host anywhere in the draft,
    no link in Edit details, and a copied post without it.
  - **Signed out** (`test_signed_out_link_asks_to_sign_in_then_opens_like_an_owner`): the line,
    a 44 px Sign in button on phones, the account dialog, then a real sign-in on the page
    (`museAccount.refresh()` with the session cookie): the page reloads and opens the starter.
  - **Node checks:**
    - `test_create_checks_a_starter_the_way_setup_does` runs setup's `validStarter` (taken from
      `welcome.js`) and Create's on 28 inputs, with the same results.
    - `test_opening_line_split_keeps_every_word_in_order` covers 9 openings: a title with "St.",
      "2.0", no sentence end, CRLF lines, and a 286-character line cut at a word.
    - `test_starter_contracts_match_setup_and_the_home_page`: the version pin, the shared key, the
      same `VENUE_HOSTS` as `demo-run.js`, every starter channel in Create, the copy rules, and
      no read of the sign-up note.
- **The Create browser suites, rerun after the change: 24 passed** (the same 24 passed before
  it). Files:
  - `test_campaign_posts_e2e.py` (2), `test_one_editor_e2e.py` (1), `test_one_shell_e2e.py` (2);
  - `test_api_calls_per_page_e2e.py` (1), `test_draft_evidence_e2e.py` (3),
    `test_mobile_share_e2e.py` (1);
  - `test_both_walkthrough_e2e.py` (3), `test_author_walkthrough_e2e.py` (7),
    `test_products_walkthrough_e2e.py` (2);
  - `test_signed_out_links_e2e.py` (1), `test_create_buyer_link.py` (1).
- **Also:** `ruff check .` and `ruff format --check .` are clean (610 files), and
  `node tests/today_studio_contract.cjs` passes.
- **Not run here:** the full `make check`, both audits, the other Node contracts and
  `release_check.py`. Those are the coordinator's gate.
- **Screenshots** (not committed, `outputs/` is ignored): `outputs/starter_in_create_e2e/`, each
  case at 375 and 1440 px.

## Mutations

**14 of 14 caught.** Each was applied to `today.js`, its test was run, and the file was then
restored from a saved copy, never with `git checkout --`. The checksum matched every time, and
`today.js` equals the commit afterwards. "Fails at" is the line in the test where it failed.

| # | Mutation in `today.js` | Caught by | Fails at |
|---|---|---|---|
| M1 | `readOwnStarter` falls back to the guest's sign-up note | `test_other_owner_guest_note_and_refused_starters_are_ignored` | The "could not find" line never shows: the guest's post opened |
| M2 | `readOwnStarter` reads the first `muse.starter.v1:` key, whoever owns it | same | The same: another account's post opened |
| M3 | The "opened here before" check is skipped | `test_reopening_the_link_never_overwrites_a_newer_draft` | After a format change, the same link reopens the starter over it |
| M4 | The typed-words check is skipped | same | Typed words are overwritten on a first open |
| M5 | The record blocks even with no draft on the device | same | The starter never opens again |
| M6 | A place to share is accepted as the buyer's link | `test_a_place_to_share_is_refused_as_the_destination` | `destination_url` is the Instagram profile |
| M7 | No sign-in line for `from=starter` | `test_signed_out_link_asks_to_sign_in_then_opens_like_an_owner` | The sign-in line never shows |
| M8 | `validStarter` drops the version check | `test_other_owner_guest_note_and_refused_starters_are_ignored` | A version 2 starter opens |
| M13 | The same (Node) | `test_create_checks_a_starter_the_way_setup_does` | Setup refuses a version 2 starter and Create takes it |
| M14 | `validStarter` allows an empty label | same | Setup refuses it and Create takes it |
| M9 | The whole opening goes into the opening line | `test_starter_opens_in_create_with_the_visitors_own_words` | The words: the caption holds only the action line |
| M10 | The action line loses its link | same | The words: "See Ash Glaze Serving Bowl" without its link |
| M11 | `from=starter` stays in the address | same | `location.search` is still `?from=starter` |
| M12 | The offer title rule is dropped from the split | `test_opening_line_split_keeps_every_word_in_order` | "St. Ives Harbor Print." splits into "St." |

M1 writes the note's key as `'muse.signup' + '_handoff.v1'`, so the static check (no
`signup_handoff` in today.js) cannot catch it first: only the browser test does.

## Open for the owner of each part

- **Setup's "Open in Create" link** (Claude, after this merges): `/today?from=starter`, as above.
- **Another device.** The starter lives in one browser. On a phone, the link signs in and then
  shows the "could not find" line. Keeping it across devices needs a server field, as in
  `CLAUDE_FIRST_VISIT_DEC22.md`.
- **Edits versus the starter.** When the draft here has typed words, the seller cannot choose the
  starter over them from Create. "Copy post" in setup still works. A "Use my starter instead"
  button could save the old draft to the existing "Recover previous device draft" backup first.
  Not built: the brief says an edited draft wins.
- **The image's call to action is cut at 55 characters** (`layout()` in today.js, every draft).
  A reply line is often longer, so a reply starter on a photo post shows a cut line on the image.
  The copied text is whole. A word-boundary cut with an ellipsis would fix it for every draft.
- **The Log result link carries the item title** in its address (`/progress?title=…`,
  `buildLogResultHref`, since Dec 9), for this draft as for every other. Results uses it to fill
  in its form, so dropping it would change `progress.html` too.
- **No event says a starter opened in Create.** If the pilot needs it, add `starter` as a
  `post_started` source value, with a row in `EVENT_AUDIT_DEC09.md`.
- **The notice's Sign in button** is 44 px tall on phones (the `.secondary` phone rule) and
  smaller on desktop, as for the existing setup and campaign sign-in lines.

## Checkpoint

- **Dec 22, night · Claude subagent.**
  - **Done:** Create opens the starter, the browser and Node tests, the version bump and pins,
    14/14 mutations, and this report.
  - **Commits:** `e62cbe6` (code and tests), then this report.
  - **Proof:** the new test 8/8; the Create suites 24/24 before and after; ruff clean;
    `today_studio_contract.cjs` passes.
  - **Next:**
    - the coordinator's full gate on the branch, and review of PR into
      `claude/ux-gap-ad-loop-nov17`;
    - after the merge, setup's "Open in Create" link (`/today?from=starter`).
