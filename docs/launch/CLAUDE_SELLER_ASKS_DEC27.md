# The playbook asks in the seller's words, and "Copy anyway" (Claude, Dec 27)

Branch `claude/seller-asks-dec27`, from `70081d8` (the integration branch tip: the Dec 26 night
candidate and its checks note).

## Why

Nav, Dec 27, picked option A of the open item in the Dec 26 night candidate: rewrite the
playbook's bracket prompts for the seller, and make Create's check gentler (avoid friction).

- **The prompts were written for our reviewers.** Once a seller's saved facts run out, a campaign
  draft asks for its playbook structure's steps in brackets. Those were the steps themselves:
  "[A belief in the field]", "[Preheader: the key message in the first 55 characters, not a
  repeat of the subject]", "[What the seller sees instead, from their own work]". They named the
  seller in the third person, counted characters and used our words (hook, preheader, maker).
- **The check had no way past it.** Copy text, Get post and Share refused while any prompt stayed
  in the words, even when the seller wanted to post as is and edit on the platform.

## What changed

1. **Playbook v2** (`data/playbooks/*.json`, `CHANGELOG.md`):
   - Every structure has `"asks"` right after `"steps"`: one line per step, in the same order, in
     Nav's wording (`~/muse-worktrees/.coordinator/seller_asks_dec27.json`, used verbatim). 13
     structures, 47 lines. The last line of each is the call-to-action step: it is listed in
     Create's guide and never asked in brackets, so 34 lines are bracket prompts.
   - The steps, strategy, calls to action, limits, examples and sources are unchanged. Each cell's
     `version` is 2 (`reviewed_at` kept), so `playbook_version()` and every lineage tag say `v2`.
2. **`src/services/playbooks.py`:**
   - `PlaybookStructure.asks: list[str]`, required. A validator refuses a cell unless there is one
     ask per step and each ask is 1 to 80 characters after trimming, starts with a capital letter
     and has no brackets (Create adds them).
   - `opening_ask(structure)` is `[<first ask>]`; `next_step_asks(structure)` is every ask after
     it but the last, each in brackets. Both docstrings say they ask, never claim.
   - The paid model (`src/services/research_posts.py`) and lineage still read the steps.
3. **`src/services/campaigns.py`:** `create_post` stores `structure_asks` next to
   `structure_steps` (kept). An edit copies the post, so the asks stay. Nothing else changes on the
   server: the drafts' words follow the same rules with the new prompts.
4. **Create** (`today.js`, now `20261227-sa1`):
   - **The guide** ("Where this draft came from") lists `structure_asks` when the post has them,
     else `structure_steps` as before (drafts made before this change).
   - **`reviewed()`** builds its prompts with `campaignPostPrompts(post)`: the asks, exactly as the
     server writes them (`[ask]` for every ask but the last), and the old prompts built from the
     steps, with the Subject and Preheader labels. A draft made before this change still stops on
     its old prompt.
   - **The gentler check:** when Copy text, Get post or Share finds a prompt, the notice keeps its
     words ("Replace the prompt in brackets with your own words first.") and the focus moves to
     the field as before. The notice now has a secondary button: "Copy anyway", "Get post anyway"
     or "Share anyway".
     - Pressing it marks the post on screen accepted (`campaignPostState.promptsAccepted`) and
       runs the same action, which then skips only the prompt check. The photo, review box, empty
       words and X length checks still apply.
     - Later Copy text, Get post and Share on that post don't ask again.
     - Nothing is saved: opening another post, or reloading, asks again.
     - One press runs the action once. A busy page, or a button left from another post, runs
       nothing.
     - "I posted this" keeps `reviewed({ needPhoto: false, prompts: false })` and never asks.
     - Copy text is now the named function `copyPost`, so the button can run it.
   - The button is the notice's usual action button (`secondary notice-action-btn`), so each view
     keeps one filled button. It measured 44 px tall at 375 and 1440 px.

**Docs:** the post fields of `CAMPAIGN_CONTRACT_DEC09.md` (`structure_asks`, and the hook and
caption examples in the seller's wording).

**Not changed:** the notice's wording, the server's draft rules (`_draft_words`, `_caption`),
setup's first posts, Profile, the emails, and any CSS.

## Where the prompts appear

- **Create's opening line and caption**, once the seller's saved facts run out (`_draft_words`
  and `_caption` in `src/services/campaigns.py`).
- **Create's guide list**, on every campaign draft: all of a structure's asks, the call-to-action
  line included, never in brackets.
- **The row title on Profile's campaign card** (`campaign-workspace.js` shows a post's opening
  line).
- **The weekly email**, when it's on (`weekly_plan_email.py` quotes the post's words).
- Also: Create's preview card draws the opening line, so an image made with "Get post anyway"
  carries the prompt as written.

## The 34 prompts, before and after

Two read the same as before in Nav's wording: "[What's new this season]" and "[One lesson others
can use]".

| Cell / structure | Where | Before (v1, the reviewers' step) | After (v2, the seller's ask) |
|---|---|---|---|
| `email.newsletter.readers` / `note-excerpt-link` | opening line | [Subject: specific and under 50 characters] | [A short, specific subject line] |
| `email.newsletter.readers` / `note-excerpt-link` | caption, step 2 | [Preheader: the key message in the first 55 characters, not a repeat of the subject] | [A short preview line that adds to the subject] |
| `email.newsletter.readers` / `note-excerpt-link` | caption, step 3 | [A personal opener (one or two sentences)] | [A personal note from you, one or two sentences] |
| `email.newsletter.readers` / `note-excerpt-link` | caption, step 4 | [An excerpt the author chose, quoted] | [A short passage from your book, in quotes] |
| `email.newsletter.readers` / `behind-the-book` | opening line | [Subject] | [A subject line about where the book came from] |
| `email.newsletter.readers` / `behind-the-book` | caption, step 2 | [Preheader] | [A short preview line that adds to the subject] |
| `email.newsletter.readers` / `behind-the-book` | caption, step 3 | [Where the idea came from] | [Where the idea for the book came from] |
| `google_business.post.local` / `service-detail-button` | opening line | [What the service is and who it's for] | [What you offer and who it's for] |
| `google_business.post.local` / `service-detail-button` | caption, step 2 | [One concrete detail (time, area, what's included)] | [One detail people ask about: hours, area or what's included] |
| `google_business.post.local` / `seasonal-update` | opening line | [What's new this season] | [What's new this season] |
| `google_business.post.local` / `seasonal-update` | caption, step 2 | [Why it matters to nearby customers] | [Why it matters to people nearby] |
| `instagram.feed.readers` / `excerpt-why-cta` | opening line | [A line the author chose from the book, quoted] | [A line from your book, in quotes] |
| `instagram.feed.readers` / `excerpt-why-cta` | caption, step 2 | [Why the author wrote it, one or two sentences] | [Why you wrote it, in a sentence or two] |
| `instagram.feed.readers` / `reader-question-cta` | opening line | [A question readers of the genre care about] | [A question readers of your genre care about] |
| `instagram.feed.readers` / `reader-question-cta` | caption, step 2 | [How the book answers it, without spoilers] | [How your book answers it, without spoilers] |
| `instagram.feed.sales` / `scene-detail-cta` | opening line | [Where the piece lives or who it's for, in the first 125 characters] | [A short line on where this piece would live or who it's for] |
| `instagram.feed.sales` / `scene-detail-cta` | caption, step 2 | [One concrete detail: size, material or process] | [One detail buyers ask about: size, material or how you made it] |
| `instagram.feed.sales` / `scene-detail-cta` | caption, step 3 | [Price, if the seller shows prices] | [The price, if you share prices] |
| `instagram.feed.sales` / `story-proof-cta` | opening line | [One line about making it] | [One line about making this piece] |
| `instagram.feed.sales` / `story-proof-cta` | caption, step 2 | [Why it matters to the maker] | [Why this piece matters to you] |
| `instagram.feed.sales` / `story-proof-cta` | caption, step 3 | [Proof: an accepted quote, only if one exists] | [What a buyer said about your work, if you have it] |
| `instagram.feed.sales` / `gift-idea-cta` | opening line | [Who it's a gift for] | [Who this would make a good gift for] |
| `instagram.feed.sales` / `gift-idea-cta` | caption, step 2 | [The detail that makes it a good gift] | [What makes it a good gift] |
| `instagram.feed.sales` / `gift-idea-cta` | caption, step 3 | [Price and shipping note, if known] | [Price and shipping details, if you share them] |
| `linkedin.post.leads` / `problem-change-lesson` | opening line | [The client's problem in the first 140 characters] | [A problem a client came to you with, in one line] |
| `linkedin.post.leads` / `problem-change-lesson` | caption, step 2 | [What changed, with no invented numbers (only results the seller gave)] | [What changed for them, using only real results you can share] |
| `linkedin.post.leads` / `problem-change-lesson` | caption, step 3 | [One lesson others can use] | [One lesson others can use] |
| `linkedin.post.leads` / `myth-reality` | opening line | [A belief in the field] | [Something people in your field often believe] |
| `linkedin.post.leads` / `myth-reality` | caption, step 2 | [What the seller sees instead, from their own work] | [What you see instead, from your own work] |
| `linkedin.post.leads` / `myth-reality` | caption, step 3 | [One practical step] | [One practical step readers can take] |
| `pinterest.pin.sales` / `what-style-use` | opening line | [Title: what it is + style + where it's used, the most searchable words first] | [Pin title: what it is, its style and where it goes] |
| `pinterest.pin.sales` / `what-style-use` | caption, step 2 | [Description: two natural keywords, the use case, size or material] | [Describe it the way people search: what it's for, size or material] |
| `pinterest.pin.sales` / `room-idea` | opening line | [Title: the idea (e.g. a reading nook print)] | [Pin title: the room or gift idea, like a reading nook print] |
| `pinterest.pin.sales` / `room-idea` | caption, step 2 | [Description: why this piece fits it] | [Why this piece fits that idea] |

## Tests

**New** (14 tests):
- `tests/test_playbooks.py` (+9, 15 in the file):
  - every cell is version 2 and `playbook_version()` is `v2`;
  - every structure has one ask per step, and each ask reads like the seller's words: no
    "seller", "author", "maker", "Muse", "hook", "preheader" or "call to action", no digits (so
    no character counts), no en or em dash, at most 80 characters, a capital first letter and no
    brackets;
  - `opening_ask` and `next_step_asks` read the asks and never ask for the last one, with one
    pinned example: myth-reality opens with "[Something people in your field often believe]";
  - a cell with a bad ask fails loudly (one too few, one too many, empty, over 80 characters,
    lowercase, with brackets, missing).
- `tests/test_campaign_posts.py` (+3): a new post stores `structure_asks` equal to its
  structure's asks (art, services and author, three drafts each) and an edit keeps them. The
  existing no-cell test now also checks `structure_asks == []`.
- `tests/test_create_structure_prompts.py` (+1, 3 in the file), Create's `reviewed()` under node:
  - `test_campaign_review_requires_replacing_structure_prompts` (rewritten): all 13 structures,
    as new posts (asks and steps) and as old posts (steps only). The page builds exactly the
    server's prompts, then the old ones. Every new and old prompt is caught in the opening line,
    caption and call to action, with the focus on that field. A seller's own bracketed aside,
    and an ask's words outside brackets, pass.
  - `test_copy_get_post_and_share_go_ahead_anyway_once_per_post` (new): the first call returns
    false with "Copy anyway"; a busy page runs nothing; pressing it runs the action once (a
    second press does nothing) and the flag is never on the saved draft state; later calls pass
    for that post, Get post and Share included; the photo, review box, empty words and X length
    checks still block after acceptance; a newly opened post asks again, and a button left from
    the post before runs nothing; an old draft offers all three; "I posted this" never asks.
  - `test_only_i_posted_this_skips_the_prompts` (rewritten): only "I posted this" passes
    `prompts: false`; Copy text (`copyPost`), Get post and Share pass their "... anyway"; these
    four are every `reviewed()` call.
- `tests/test_seller_asks_e2e.py` (+1), Chromium at 375 and 1440 px on the local campaign server
  only (any other address is refused):
  - the guide lists the seller's asks, all four, in order, with no reviewer words;
  - Copy text on a draft that opens with a prompt shows the notice with one secondary "Copy
    anyway", keeps the focus on the opening line and copies nothing;
  - pressing it copies the post as it is, and a second Copy text doesn't ask;
  - after a reload Copy text asks again, and "I posted this" posts without asking;
  - a draft made before Dec 27 lists its steps, and Get post offers "Get post anyway", which
    copies the text.

**Updated:**
- `test_campaign_draft_variety.py` and `test_server_followups.py`: the pins on the old wording
  read the asks from the cells, so Nav can still reword a line.
  `test_each_structure_asks_its_own_next_steps` now checks that another structure always has
  something else to ask (see Open), that the asks are the cell's own in brackets and that the
  last one is never asked.
- `test_typed_links_e2e.py`: the opening prompt comes from the cell.
- The seven pins of `today.js`'s version. `demo-run.js` keeps `20261226-tl1`.

**Runs before the gate** (from the worktree, `NO_PROXY=127.0.0.1,localhost`):
- the changed suites;
- every browser test that uses Copy text, Get post, Share or the guide: `test_campaign_posts_e2e`,
  `test_typed_links_e2e`, `test_mobile_share_e2e`, `test_mark_posted_hang_e2e`,
  `test_copy_events_e2e`, `test_campaign_workspace_e2e`, `test_research_to_result_e2e`,
  `test_one_editor_e2e`, `test_draft_evidence_e2e` and the walkthrough version pins;
- `ruff check .`, `ruff format --check .` and the 8 Node contracts.

## Mutations

`~/muse-worktrees/.coordinator/mutations/seller_asks_mutations.py`, log
`~/muse-worktrees/.coordinator/logs/seller_asks_mutations.log`. Each mutation edits one file
(one of them in two places), runs the tests named for it and restores the file from an in-memory
copy (never `git checkout`). An unmutated run must pass first. **24 of 24 caught** on `e57df7b`;
the files were restored byte for byte, and the unmutated runs passed before and after (24 tests
each).
- **Server and cells (9):** `opening_ask` reads the steps again; `next_step_asks` asks for the
  call to action; the validator stops checking one ask per step, brackets, capitals or the 80
  characters; a cell's ask brings back "the seller", or the v1 opening with its character count;
  a new post stops storing `structure_asks`.
- **Create (15):**
  - the guide ignores `structure_asks`;
  - the check drops the ask prompts, or the old step prompts, or takes the call-to-action ask as
    a prompt;
  - no "... anyway" on the notice, or none for Get post, or for Share;
  - Copy text skips the prompt check;
  - acceptance kept on the page instead of the post (another post would not ask again);
  - acceptance also skips the photo check;
  - the button runs on a busy page, or runs the action again on a second press;
  - a button left from another post runs the action, or accepts the post on screen;
  - "I posted this" checks the prompts again.

The first run, on `7dd436f`, caught 18 of 23. Four of the misses were caught but went
uncounted: the script couldn't read parametrized test ids that hold spaces, now fixed. The fifth
was a real gap. Without the guard against a button left from another post, the action ran
again; the new post stayed unaccepted, since acceptance lands on the post the notice was for.
`e57df7b` checks that such a press runs nothing. SA-M22b adds the more harmful form of the bug:
accepting whichever post is on screen.

## Checks

- **Gate on `7dd436f`** (`~/muse-worktrees/.coordinator/logs/seller_asks_gate.log`):
  - 2,565 passed, 0 failed, nothing skipped: 2,551 before plus the 14 new;
  - audits 27/27 and 20/20;
  - 8/8 contracts.
- **`e57df7b`** only adds assertions to one test. `test_create_structure_prompts.py` passed 3/3
  on it, and so did both unmutated mutation runs (24/24).
- **The report commit** adds only this note and one line of contract wording.

## Open

- **Drafts made before this change keep the old wording.** Their hook or caption may still hold a
  v1 prompt such as "[A belief in the field]", and their guide shows the old steps (they have no
  `structure_asks`). Create still catches their prompts, with the same "... anyway" button.
- **The newsletter's two structures share their second ask** ("A short preview line that adds to
  the subject"). `_caption` passes over an ask the previous draft made, so two drafts in a row
  still never ask alike. `test_each_structure_asks_its_own_next_steps` now checks that property
  (another structure always has something else to ask) instead of "the first next asks differ",
  which this wording doesn't meet.
- **Older mutation anchors are gone,** by design of this change:
  - TL-M8 in `typed_links_mutations.py` anchors on the anonymous Copy text listener, now
    `copyPost`;
  - SF-M14 in `server_followups_mutations.py` anchors on the old `next_step_asks` line.

  Both rules are in this set: SA-M17 (Copy text skips the prompt check) and SA-M2 (the call to
  action is asked). CD-M9 in `campaign_drafts_mutations.py` was already stale at `70081d8`.
- **Acceptance lasts one page view.** If the same post re-opens in place (another tab changed it
  and Create re-reads it), its state is rebuilt and Copy text asks again.
