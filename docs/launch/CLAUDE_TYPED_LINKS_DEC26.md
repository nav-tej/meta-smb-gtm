# A link the seller types is kept (Claude, Dec 26)

Branch `claude/typed-links-dec26`, from `1d0e74e` (Codex's combined release candidate on top of
production `15bda31`).

## Why

Nav, Dec 26: avoid user friction. A link the seller or visitor types is always kept. We skip
social and community pages (venue hosts such as instagram.com, facebook.com and meetup.com) and
the places a seller saved to share in only when we pick a link ourselves.

- **Who was blocked:** sellers whose buyers act on social media (Instagram DM orders, a TikTok or
  Facebook shop, WhatsApp orders). Their own Instagram link was refused or dropped.
- **What stays:** the Dec 23 protection. Automatic picks had sent buyers to the forum a post was
  shared in, so every link we pick still skips a venue host and a saved place.

## What changed

1. **The home page's guest preview** (`demo-run.js`, now `20261226-tl1`):
   - `checkPastedLink` keeps a typed link on a venue host, and the post ends with it.
   - It still refuses, with "That link does not look right. Paste a full web address.", an
     address that isn't http(s), carries credentials or has no public name (localhost, a `.local`
     name, an IP address, a host without a dot).
   - `linkProblem` is now `unsafeLink`, the safety half only. The "place to share" refusal is gone.
   - `buyerLink` is unchanged. It handles only the links the preview reads from the scan (an
     offer's page, the main button, a free resource, contact and newsletter links), so those
     still skip venue hosts.
2. **Create opening a starter** (`today.js`, now `20261226-tl1`):
   - `openStarter` keeps the starter's link when `publicLink` accepts it (http(s), no
     credentials, a public name).
   - The refused path stays only for an address buyers can't open. Only a hand-edited note can
     hold one, since the home page refuses them. Its line now reads: "The link in your starter
     post does not look right, so we left it out. Add the link buyers should use in Edit details."
   - `starterBuyerLink` is now `pickedBuyerLink`. Only Create's own picks use it (the setup,
     campaign and profile paths), and they still skip venue hosts and saved places.
3. **The server's next campaign draft** (`src/services/campaigns.py`, buyer-link code only):
   - **Who set a post's link, before:** the PATCH marked `destination_source: "seller"` whenever
     the body had `destination_url`. Create sent one after an untouched Edit details save too: a
     browser spells a bare host with a trailing slash (`https://northside.test` became
     `https://northside.test/`), so a link we picked could pass as the seller's. Not reliable.
   - **The marker, end to end:**
     - Create sends `destination_source: "seller"` with `destination_url` only when the seller
       typed in the Destination link field or changed the link in Edit details
       (`campaignPostState.linkFromSeller`).
     - An Edit details save that leaves the link alone no longer sends the link at all.
     - The PATCH model takes `destination_source: Literal["seller"]`. Any other value gets 422,
       and the marker without a link changes nothing.
     - `update_post` stores `seller` with the marker. A link change without it (an older page)
       is `edited`. The same link keeps its source.
   - **The next draft** (`create_post`):
     - It keeps the last posted post's link as is when that link's source is `seller`, a venue
       host or a saved place included. The link only has to clean as a public address.
     - The new draft records `seller` too, so the draft after it keeps the link.
     - Every other candidate still goes through `_buyer_url` and skips venue hosts and saved
       places: an earlier post's link we picked or that is `edited`, the offer page and the shop
       links.
   - `BUYER_LINK_SOURCES` gains `edited`, so such a link is still carried, checked like a pick.
4. **"I posted this"** (`today.js`) calls `reviewed({ needPhoto: false, prompts: false })`, which
   skips only the bracketed playbook prompt check. Copy text, Get post and Share run it as before.
   The prompts and the message are unchanged.

**Docs:** the `destination_url` row and the PATCH route row of `CAMPAIGN_CONTRACT_DEC09.md`.

**Not changed:** the venue host lists (still equal in the three files), the bracketed prompt
wording, results logic, `progress.html` and channel learning.

## Tests

**New, `tests/test_typed_links.py`** (23, no browser):
- (c) the next draft carries a link the seller typed: five venue links, a saved place, and on to
  the draft after;
- the latest post's link wins;
- a planted unsafe `seller` link is skipped;
- a cleared seller link gives way to our pick;
- the marker is stored only with a link and only as `seller`;
- the route refuses any other value with 422 and stores `edited` without the marker;
- (d) a venue link we picked on the last post (`previous_post`, `offer`, `shop`, `edited`) is
  skipped, and so is our pick once its page is a saved place;
- a Node check that the home page's typed check equals Create's `publicLink`, and their picks
  agree, on 16 addresses.

**New, `tests/test_typed_links_e2e.py`** (2, Chromium on 127.0.0.1):
- (c) in Create, an untouched Edit details save sends no link (the shop link stays `shop`);
  typing an Instagram link sends the marker; "I posted this", then the server's next draft keeps
  that link; changing it in Edit details sends the marker again.
- (e) at 375 and 1440 px, with "[The client's problem in the first 140 characters]" still in the
  draft: Copy text and Get post stop and send nothing; "I posted this" posts.

**Updated:**
- (a) `test_first_visit_preview_e2e.py`: the preview accepts `instagram.com/someartist`, the
  post ends with it and the saved starter carries it. A meetup.com link is kept over the site's
  booking link. Localhost, an IP and a dotless host are still refused.
- (b) `test_starter_in_create_e2e.py`: Instagram, Facebook event and meetup.com starters open in
  Create with their link. Localhost, an IP and a dotless host are left out with the new line.
- `test_campaign_draft_variety.py`: the old "seller link" helper sends no marker now, so it is
  `_unmarked_link_on_last_post`. Its cases still expect the place to be skipped.
- `test_research_quality_check.py`: the seller's link now carries the marker and is carried as
  `seller`.
- `test_create_structure_prompts.py`: `reviewed()` with `prompts: false`, and which buttons pass
  it.
- The nine version pins.

**Runs** (from the worktree, `NO_PROXY=127.0.0.1,localhost`):
- 278 passed, none failed or skipped, across the suites that touch these files:
  - the new and updated tests above;
  - `test_create_buyer_link`, `test_campaign_posts`, `test_campaigns`, `test_campaign_posts_e2e`,
    `test_whole_loop_e2e`, `test_logged_out_demo_v2_e2e`, `test_mark_posted_hang_e2e`,
    `test_mobile_share_e2e`;
  - `test_first_visit_import_e2e`, `test_setup_demo_state_e2e`, `test_today_own_brief_e2e`,
    `test_workspace_modes_e2e`, `test_api_calls_per_page_e2e`;
  - `test_seller_copy_we`, `test_ux_error_loading_a11y`, `test_analytics` and the five
    walkthrough version tests.
- The 8 Node contracts pass.
- `ruff check .` and `ruff format --check .` are clean.
- The full gate is the coordinator's.

## Mutations

`~/muse-worktrees/.coordinator/mutations/typed_links_mutations.py`, log
`~/muse-worktrees/.coordinator/logs/typed_links_mutations.log`. Each mutation edits one file,
runs the tests named for it and restores the file from an in-memory copy (never `git
checkout`). **23 of 23 caught**, the files were restored byte for byte, and the unmutated run
passed (41).
- **Home preview (3):** a typed social link refused again; an unsafe typed link accepted; a
  venue link picked from the scan.
- **Create (9):**
  - the starter's social link refused again;
  - an unsafe starter link kept;
  - Create's own picks taking a venue link;
  - "I posted this" running the prompt check again;
  - Copy text skipping it;
  - the marker dropped;
  - not set when typing, or when changing the link in Edit details;
  - an untouched Edit details save respelling the link.
- **Server (9):**
  - the marker ignored;
  - the refusal re-added for a seller's link;
  - a carried seller link recorded as our pick;
  - a link we picked passing as the seller's;
  - an unmarked change counted as the seller's;
  - an `edited` link never carried;
  - a seller link carried without cleaning;
  - the marker alone changing the source;
  - the same link losing its source.
- **Route (2):** any marker value accepted; the marker ignored.

## Open

- **`scripts/research_quality_check.py`** (fixed on `claude/rc-dec26` by the coordinator): a
  `seller` or `edited` link is now an info row ("Seller chose the destination", "Changed in
  Create"), a saved place included. Only a link we picked can be "A place to share, not a buyer
  link" or "No matching saved destination". Guard:
  `test_a_link_the_seller_set_is_never_a_failure`, 4/4 mutations caught
  (`quality_typed_links_mutations.py`).
- **Create tabs opened before `20261226-tl1`** send link changes without the marker. The link
  stays on that post as `edited`, and the next draft checks it like a pick until a reload.
- **Posts already marked `seller`** (production since Dec 25) are trusted as the seller's. Since
  Dec 25 our picks never chose a venue host or saved place, so a false `seller` can only be one
  of our own picks respelled by an Edit details save.
- **`CLAUDE_STARTER_IN_CREATE_DEC22.md`** still describes the Dec 22 refusal. It is a dated
  report, left as is.
- **Merging with `claude/review-fixes-dec26`:** this branch touches only the buyer-link code in
  `campaigns.py`: `BUYER_LINK_SOURCES`, `_clean_url` and `_buyer_url`, the buyer-link block of
  `create_post`, and the `destination_url` lines of `update_post`.
