# Brief (Codex): a campaign's next post, saved and counted (Dec 22)

Coordinator: Claude. On Dec 22 Nav asked what to assign to Codex next.

This builds Option A from your own proposal, [CAMPAIGN_NEXT_POST_DEC22.md](CAMPAIGN_NEXT_POST_DEC22.md), **server side only**. Antigravity builds Create and the campaign cards on top of it after this merges.

**Why:**
- Week 2 of the 10-creator test needs a second post for the same campaign.
- Today a post written in Create never becomes a campaign post. Marking it posted, or logging its result, can't move the campaign forward.
- So the campaign keeps offering "Write the next post".

**Setup:**
- **Branch:** `codex/campaign-posts-dec22`, already checked out in your worktree.
- **One PR** into `claude/ux-gap-ad-loop-nov17`.
- If `git commit` fails in your sandbox, leave the work uncommitted. Claude commits it.

## Decisions already made (don't reopen them)

1. **Where it lives:** `document.campaign_posts`, a new top-level list in the owner's workspace.
   - No new table, so no SQL. Account deletion removes it with the workspace.
   - `PUT /api/v1/account/workspace` must keep this list when a page sends a document without it. Add `campaign_posts` to the `("outcomes", "campaigns")` list at `src/api/accounts.py:423`.
2. **Built on the server, with no model call.** `POST /api/v1/campaigns/{id}/posts` puts the draft together from the saved research and a playbook cell.
   - It makes 0 provider calls and uses 0 runs.
   - No number, quote, price or claim may appear unless it is already one of the saved research's own strings.
   - An unfilled CTA placeholder such as `[item]` stays as written, for the seller to fill.
3. **The words start from what Create's campaign handoff fills in today** (`today.js:2151-2204`): the audience's `what_to_make` and `why_they_buy`, the offer title, the channel and the format. Add two things:
   - the chosen structure's `name` and `steps`, stored as guidance next to the words;
   - the cell's CTA, with its placeholders filled from the offer.
4. **Which cell:** use `playbooks.find_cell(channel, goal, kind)` and record how it matched:
   - `exact`;
   - `other_kind`: same channel and goal, but written for another kind of seller;
   - `none`: the draft carries no structure or CTA guidance and says so. Never quietly borrow a cell from another channel or goal.

   Prefer a structure this campaign hasn't used yet. Once all are used, take the least recently used one and set `revisit: true`. The screen will say the post revisits the offer from a new angle, never that it comes from new research.
5. **Carried forward, each with where it came from:**
   - **The destination:** the campaign's latest posted post, else its first destination, else the audience's source URL, else the saved shop URL. `destination_source` names which.
   - **The photo:** only from the campaign's latest post with the same `offer_ref` that had one (`photo_source: previous_post`). Otherwise there is no photo. Never store image bytes.
6. **States:** `draft`, `posted` and `skipped`.
   - **`posted_at` is set once and never moves.** A repeated "posted" request returns the stored time and saves nothing.
   - **A posted post keeps the words it was posted with:** edits to it get 409.
   - **`skipped` must be set explicitly, and it can go back to `draft`.** A skipped post never counts as posted and never holds up the next post.
   - **Copying is never posting.** No route here records a copy.
7. **Caps:**
   - 24 posts per campaign and 120 in all, skipped posts included. Past either cap, answer with a plain 409. Nothing is ever dropped to make room.
   - Field limits match the ones Create's drafts already use (`src/models/content_plan.py`: hook 180, caption 1,200, CTA 220).
   - Propose a byte budget for the list from those limits and write it into the contract.
8. **The next action.** This extends the table in the contract. After the `none` and `review` rows, look at the campaign's setup drafts and then its campaign posts, in the order they were made, leaving out skipped posts.
   - **The first post that isn't posted:** `add_photo` under the rule setup drafts already use (`channel in PHOTO_CHANNELS` and no `photo_url`), else `finish_draft`.
     - Both link to that post.
     - A campaign post links to `/today?from=campaign&campaign=<id>&post=<post id>`. Setup drafts keep their current link.
   - **The first posted post with no result:** `log_result` with its id, using the same `/progress` link with the campaign post's id.
   - **Every post posted and logged, or skipped:** `next_post`, unchanged.
   - **A campaign with no campaign posts behaves exactly as it does today.** Pin that with the existing fixtures.
9. **Results:**
   - `POST /api/v1/outcomes` accepts a campaign post's id only together with that post's own `campaign_id`, and both must be in the owner's document.
   - A mismatched pair is dropped together, never stored as two unrelated ids that each look valid.
   - Matching (`logged_posts`) and `campaigns.log_link` include campaign posts.
   - Title matching counts only results logged after the post's `created_at`, the same guard setup drafts have.

## Routes

All routes need a signed-in, verified account. Writes also need `trusted_mutation`, `X-Muse-Owner`, `expected_owner` and `expected_version`, like the other campaign writes in `src/api/campaigns.py`. A stale or racing write gets 409 with `server_version`.

| Route | Does |
|---|---|
| `POST /api/v1/campaigns/{id}/posts` | Takes `{request_id, expected_owner, expected_version}`, then builds and saves the next draft. A retry with the same `request_id` returns the same post and saves nothing. A paused or archived campaign, or one whose audience is gone, gets 409 with a plain sentence. |
| `PATCH /api/v1/campaigns/{id}/posts/{post}` | Edits the words, the destination, the photo and `status`. `photo_url` may only be one of the owner's own known photos, and a destination goes through `clean_destination_url`. A post from another campaign gets 404. |
| `GET /api/v1/campaigns` | Each campaign also carries its `posts` and the next action above. Still no model calls and no runs. |

**Also:**
- Error answers keep the session cookies (`KeepSessionCookies`). Add a test for one of the new routes.
- `scripts/release_check.py`: add a signed-out `POST .../posts` (401) and a cross-site one (403), like `campaign_update` and `cross_site_destinations`, and cover them in `tests/test_release_check.py`.

## Contract

Add a "Campaign posts (Dec 22)" section to [CAMPAIGN_CONTRACT_DEC09.md](CAMPAIGN_CONTRACT_DEC09.md) with:
- the record: each field, its type and its rule;
- the new next-action rows;
- the routes;
- the caps.

Update the existing "Next action" and "Routes" tables where they change. Keep "Not in this contract" honest: Option B, the paid rewrite, isn't built.

## Tests and mutations

Use the three synthetic fixtures in `tests/fixtures/campaigns/`: art on Pinterest, a consultant on LinkedIn and an author on a newsletter. Cover at least:
- each fixture's draft has its own offer, channel, destination and cell, and no number or claim that its research lacks;
- a channel and goal with no cell give `none` and no borrowed guidance;
- the structure rotation and `revisit`;
- **save and retry:** a reload and a second device see the same words, and a retried create makes one post;
- **posting:**
  - a PATCH that only edits words never posts;
  - posting moves the next action to `log_result`, and a matching result moves it to `next_post`;
  - a repeated "posted" request keeps `posted_at`;
- skip and unskip;
- **refusals:**
  - a wrong owner;
  - a post from another campaign;
  - a stale version;
  - an oversized field;
  - each cap;
  - a workspace PUT without `campaign_posts`;
- an outcome with a mismatched campaign and post drops both ids;
- a campaign with no campaign posts reads exactly as before.

Run each mutation below, confirm a test fails, then restore the code:
- **M1:** the create doesn't save the post;
- **M2:** the PATCH skips the check that the post belongs to the campaign;
- **M3:** a PATCH that only edits words sets `posted`;
- **M4:** an outcome keeps a campaign post id paired with another campaign's id;
- **M5:** the cell lookup ignores the goal;
- **M6:** a retried `request_id` makes a second post;
- **M7:** the next action ignores campaign posts;
- **M8:** the workspace PUT drops `campaign_posts`.

## Rules

- **No frontend changes.** `src/api/static/` belongs to Antigravity's follow-up, and today's Create must keep working unchanged.
- **No network and no paid calls.** Never read `.env` files.
- **The repo is public:** use fixture names only.
- **Copy rules for every sentence a seller can see, error messages included:**
  - plain words;
  - "we", not "Muse";
  - no em dashes;
  - no invented numbers.

  Nav reviews the seller-facing wording before release.
- **`make check` must pass.** Leave the browser tests alone; Claude runs them.

## Report

Write `docs/launch/CODEX_CAMPAIGN_POSTS_DEC22.md` with:
- what changed, with file:line references;
- test counts;
- each mutation and the test that caught it;
- anything you decided that this brief didn't settle.

Your final answer gives the same, in short.
