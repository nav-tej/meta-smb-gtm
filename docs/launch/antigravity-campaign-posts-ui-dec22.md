# Brief (Antigravity, round 8): a campaign's next post on screen (Dec 22)

Coordinator: Claude. On Dec 22 Nav asked to keep Antigravity working.

**Why:** week 2 of the 10-creator test needs a second post for the same campaign.
- The server side is built and reviewed on this branch (Codex, plus Claude's fixes; 9/9 mutations caught).
- Read the "Campaign posts (Dec 22)" section of [CAMPAIGN_CONTRACT_DEC09.md](CAMPAIGN_CONTRACT_DEC09.md) first. It's the interface.
- Today nothing on screen uses it: "Write the next post" still opens a plain Create handoff that never joins the campaign.

**Setup:**
- **Branch:** `gemini/campaign-posts-ui-dec22`, already checked out in your worktree.
- **Two parts, one commit or more each.** Part 1 first; start Part 2 only after Part 1 is committed.
- `gh` can't reach GitHub from your environment, so Claude pushes and opens the PRs.

## The API you build on

- **`GET /api/v1/campaigns`:** each campaign carries:
  - `posts`: its campaign posts, skipped ones included;
  - `next_action {kind, label, href, post_id}`;
  - `blocked_by` (now always empty: the next post needs no live research).
- **`POST /api/v1/campaigns/{id}/posts`:**
  - Body: `{request_id, expected_owner, expected_version}`, plus the `X-Muse-Owner` header.
  - Answers `{post, created, version}`.
  - The same `request_id` returns the same post, so a retry never makes two.
- **`PATCH /api/v1/campaigns/{id}/posts/{post}`:**
  - Body: `hook`, `caption`, `cta`, `destination_url`, `photo_url` and `status` (`draft`, `posted`, `skipped`), plus `expected_owner` and `expected_version`.
  - Answers `{post, version}`.
  - **A posted post is fixed:** editing it gets 409, and a repeated `posted` returns the stored `posted_at`.
- **Errors:**
  - A stale or racing write gets 409 with `server_version`.
  - Every other refusal carries a plain `detail` sentence. Show it as is.

## Part 1: the campaign posts loop

1. **Campaign card** (`campaign-workspace.js` on `/profile`):
   - **Every kind links to the server's `href`.** That includes `prepare_draft` and `next_post` (`/today?from=campaign&campaign=<id>`).
   - **The card makes no POST.** Create makes the post (item 2), because Home and the emails link the same way and an email can't POST.
   - **The post list:** list the campaign's posts with:
     - their first words, as text only;
     - a status: Draft, "Posted <date>" or Skipped;
     - "Bring back" on a skipped post (PATCH `status: draft`).
   - **`research_off` is gone from the server.** Remove its card path, and update `tests/test_campaign_workspace_e2e.py` (about line 290), which expects `[data-blocked-by="research_off"]`.
2. **Create** (`today.js`):
   - **Opened with `from=campaign&campaign=<id>` and no `post`:** this is how Home, the card and the emails all link. Read the campaign in `GET /api/v1/campaigns`, then:
     - **`next_action.post_id` names a campaign post (`cpost_…`):** open that post.
     - **`next_post` or `prepare_draft`:**
       - POST with `request_id` = `next-<campaign id>-<number of the campaign's posts, skipped included>`. Two tabs, a reload or a retry then make one post, not two.
       - Then open the post, and put `post=<id>` in the address with `history.replaceState`.
       - **A 409 with `server_version`:** retry once at that version with the same `request_id`.
       - **Any other refusal:** show its sentence and keep today's plain campaign handoff.
     - **A setup draft:** today's setup path.
   - **Opened with `post=<post id>`:** find the post in `GET /api/v1/campaigns`. Keep `/today` within its call ceiling in `tests/test_api_calls_per_page_e2e.py`, or raise it and say why.
   - **Fill the editor:** words, channel and format, destination, and the photo when `photo_url` is set.
   - **Show where the draft came from, in plain words:**
     - the structure's name and steps;
     - `cell_match`: `exact`, `other_kind` (written for another kind of seller), or `none` (no playbook for this channel and goal yet, so the draft is your saved research only);
     - `revisit`: every angle for this offer is used once, so this one comes back to it.

     Never say it's new research.
   - **Saving:**
     - The account save, and every copy, download or "I posted this", first PATCHes the words and destination when they changed.
     - **On a 409:** fetch again. If the server's words differ from what this page loaded, keep the seller's text and say "This post changed on another device. Reload to see it." Otherwise retry at the new version.
   - **"I posted this":**
     - Only that click PATCHes `status: posted`.
     - Then show the log link with `post` and `campaign`.
     - Copy, download and share never post.
   - **"Skip this post":** PATCHes `status: skipped` and links back to the campaign.
   - **A posted post opens read-only,** showing "Posted <date>". Copy, download and the log link still work.
   - **Photos:**
     - Picking one of the seller's own page photos that Create already offers PATCHes `photo_url`.
     - An uploaded photo stays on this device and is never sent.
     - A 422 shows its sentence and keeps the photo local.
   - **Safety:**
     - Words are always text, never HTML.
     - Link only `http(s)` destinations.
3. **The week-2 rehearsal:** add `tests/test_campaign_posts_e2e.py`, built like `tests/test_research_to_result_e2e.py` and reusing its fixtures. For services, art and author, at 375 and 1440 px:
   - post and log the setup posts;
   - "Write the next post";
   - edit;
   - "I posted this";
   - log the result;
   - see the card offer "Write the next post" again.

   Also cover:
   - the second post rotates its structure;
   - skip and bring back;
   - a reload and a second browser context see the same words;
   - two tabs opening the same campaign link at once make one post;
   - a hook such as `<img src=x onerror=alert(1)>` shows as text.
4. **Mutations:** run each one, confirm a test fails, then restore:
   - copying marks the post posted;
   - Create's `request_id` is random, so two tabs make two posts;
   - Create ignores `post` and opens a plain campaign handoff;
   - the log link drops the campaign id;
   - words render as HTML.

## Part 2: sharing from a phone (after Part 1 is committed)

Create already renders each post as an image or video file for Download (`today.js`, around line 1133). On a phone, opening the app with the file is one step shorter.

- **When `navigator.canShare({files: [file]})` is true:** offer "Share".
  - It copies the caption to the clipboard first, then calls `navigator.share({files: [file], text: caption})`.
  - Notice: "Caption copied. If the app doesn't show it, paste it in."
- **Text-only formats:** use `navigator.share({text})` when it exists.
- **Desktop, and browsers without file sharing:** unchanged.
- **The event:** `post_shared {platform, format, outcome: shared | cancelled | failed, caption_copied}`.
  - A cancel (`AbortError`) shows no error.
  - Sharing never marks a post posted.
  - Add the event to the dictionary in `EVENT_AUDIT_DEC09.md`.
- **Tests at 375 px, with `navigator.share` and `canShare` stubbed by an init script:**
  - one file of the right type is shared;
  - the clipboard is written first;
  - the cancel path;
  - the posted state is unchanged;
  - there's no Share button at 1440 px without file sharing.
- **Mutations:**
  - sharing marks the post posted;
  - sharing skips the caption copy;
  - Share shows when `canShare` is false.

## Rules

- **Your files:**
  - `src/api/static/today.js`, `today.html`, `today.css`;
  - `campaign-workspace.js`;
  - `profile.js`, `profile.html`, `profile.css`;
  - `progress.js` and `progress.html` only if a log link needs it;
  - their tests, version bumps and version pins.
- **Not your files:**
  - `welcome.js` and `index.html` (Claude is changing Home);
  - any Python under `src/`. If the server looks wrong, write it in your report; Claude fixes it;
  - `scripts/`.
- **Browser tests use `127.0.0.1` only,** never `*.vercel.app`. No paid calls, and no network beyond localhost.
- **Copy rules:**
  - plain words;
  - "we", never "Muse";
  - no em dashes;
  - no invented numbers.

  Nav reviews the wording before release.
- **Never read `.git` with file tools;** use git commands. Stay inside your worktree.
- **Before each commit:** `ruff check .` and `ruff format --check .`.
- **Run the browser tests you touch,** plus `tests/test_api_calls_per_page_e2e.py`, `tests/test_campaign_workspace_e2e.py` and `tests/test_research_to_result_e2e.py`.

## Report

Write `docs/launch/ANTIGRAVITY_CAMPAIGN_POSTS_UI_DEC22.md` with:
- what changed, with file:line references;
- tests and their results;
- each mutation and what caught it;
- anything left unfinished.
