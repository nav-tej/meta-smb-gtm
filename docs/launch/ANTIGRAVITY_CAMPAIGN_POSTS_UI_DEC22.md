# Antigravity Round 8 Report: Campaign Posts UI & Phone Sharing (Dec 22)

Branch: `gemini/campaign-posts-ui-dec22`
Commits:
- Part 1: `8817396` (`Campaign posts UI (Part 1): card post list, Create loop, week-2 rehearsal`)
- Part 2: `82f2bc1` (`Phone sharing on Create (Part 2): Web Share API, post_shared event, tests`)

No push or PR was opened (left for Claude). All browser tests ran against `127.0.0.1` only with zero paid calls and zero network traffic beyond localhost.

## 1. What changed

### Part 1: Campaign posts loop

- **Campaign card (`src/api/static/campaign-workspace.js`, `src/api/static/profile.html`):**
  - Removed `research_off` from `BLOCK_REASON_MESSAGES` and filtered `research_off` out of `view.blocked_by` (`src/api/static/campaign-workspace.js:71-76`, `src/api/static/campaign-workspace.js:1341-1343`).
  - Kept every `next_action` kind (`prepare_draft`, `next_post`, `finish_draft`, `add_photo`, `log_result`, `review`) as a plain `<a>` link to the server's `href` with zero `POST` from the card (`src/api/static/campaign-workspace.js:1426-1467`).
  - Added the `Campaign posts` list for `view.posts` (skipped posts included): renders first words via `.textContent` only (`data-campaign-post-words`), shows `Draft`, `Posted <date>` or `Skipped` status pill, links to Create (`Open post` / `View post`) and Results (`Log how it did` / `Log another result`) for posted items, and adds a `Bring back` button on skipped posts (`src/api/static/campaign-workspace.js:1710-1806`).
  - Added `bringBackCampaignPost(...)` to `PATCH /api/v1/campaigns/{id}/posts/{post}` with `{status: "draft", expected_owner, expected_version}` and `X-Muse-Owner`, handling 409 conflicts with `server_version` and reloading `/api/v1/campaigns` so derived `next_action` and counts update immediately (`src/api/static/campaign-workspace.js:847-915`).
  - Bumped asset pin to `campaign-workspace.js?v=20261222-cp1` (`src/api/static/profile.html:21`).
  - Updated `tests/test_campaign_workspace_e2e.py:290-297` to assert no `[data-blocked-by="research_off"]` warning appears on `Small cafe owners` while `prepare_draft` remains visible.

- **Create (`src/api/static/today.js`, `src/api/static/today.html`, `src/api/static/today.css`):**
  - Added `CPOST_ID_RE` (`^cpost_[0-9a-f]{12}$`), `campaignPostState`, `createOrResumeCampaignPost`, `patchCampaignPost`, `savedPagePhotoCandidates`, `syncCampaignPostReadOnly`, `renderCampaignPostUi`, and `openCampaignPost` (`src/api/static/today.js:140-650`).
  - When opened with `from=campaign&campaign=<id>` (and no `post`) or `post=cpost_...`, fetches `GET /api/v1/campaigns` once (plain `/today` loads do not call `/api/v1/campaigns`, keeping `/today` within its 9-call ceiling) (`src/api/static/today.js:3050-3170`).
    - If `post` names a `cpost_...`: opens that saved campaign post directly (`src/api/static/today.js:3085-3115`).
    - If `next_action.post_id` names a `cpost_...`: opens it and writes `post=<id>` via `history.replaceState` (`src/api/static/today.js:3123-3134`).
    - If `next_action.kind` is `next_post` or `prepare_draft`: POSTs `/api/v1/campaigns/{id}/posts` with deterministic `request_id = next-<campaign id>-<view.posts.length>` (skipped posts included), retries once at `server_version` on 409 with the same `request_id`, writes `post=<id>` with `history.replaceState`, and falls back to the plain campaign handoff with the server's `detail` sentence on any other refusal (`src/api/static/today.js:215-254`, `src/api/static/today.js:3135-3159`).
    - If `next_action.post_id` names a setup draft: routes to the existing setup draft path (`src/api/static/today.js:3160-3167`).
  - Added campaign-post-only Call to action (`#campaignPostCta`) and Destination link (`#campaignPostDestUrl`) fields, raised `#postHook` `maxlength` to `180`, and added `#campaignPostGuide` (`src/api/static/today.html:25-30`, `src/api/static/today.css:1216-1274`).
  - `#campaignPostGuide` explains draft origin in plain words via `.textContent` only (structure name and ordered steps, `cell_match` handling for `exact`, `other_kind`, and `none`, `revisit` notice, and explicit "No new research was run.") (`src/api/static/today.js:449-546`).
  - Saving and 409 handling: `#saveAccountDraft`, `#copyOnly`, `#getPost`, `#sharePost`, and `#markPosted` first PATCH dirty `{hook, caption, cta, destination_url}` when changed; on 409, re-fetches `/api/v1/campaigns`, keeps the seller's text with `"This post changed on another device. Reload to see it."` when server words differ from loaded words, and retries once at the new version when only unrelated workspace state bumped (`src/api/static/today.js:256-349`, `src/api/static/today.js:844-867`, `src/api/static/today.js:1733-1740`, `src/api/static/today.js:2575-2636`).
  - `"I posted this"` is the only control that PATCHes `status: "posted"`; it updates `#logResultLink` with both `post=<cpost_id>` and `campaign=<cmp_id>` and switches the editor to read-only showing `"Posted <date>"` while keeping Copy, Download, Share, and Log result enabled (`src/api/static/today.js:391-447`, `src/api/static/today.js:1135-1146`, `src/api/static/today.js:1432-1435`, `src/api/static/today.js:2610-2642`).
  - Added `"Skip this post"` (`#skipCampaignPost`, PATCHes `status: "skipped"` and links back to the campaign) and `"Bring back"` (`#bringBackCampaignPost`, PATCHes `status: "draft"`) (`src/api/static/today.html:36`, `src/api/static/today.js:2662-2694`).
  - Photos: populates `#todayImagePicker` with the seller's saved page and post photos (`savedPagePhotoCandidates`), adds a `#noPhotoSavedBtn` ("Choose from your pages") shortcut inside `#noPhoto`, PATCHes `photo_url` when picking a saved page photo, shows the server's 422 `detail` while keeping the photo local on refusal, and never sends local uploaded files (`src/api/static/today.html:21`, `src/api/static/today.js:351-389`, `src/api/static/today.js:1579-1581`, `src/api/static/today.js:1934-1949`, `src/api/static/today.js:2452-2460`).
  - Safety: zero `innerHTML` usage; `#destinationLink` removes `href` and stays hidden for any non-`http(s)` URL (`src/api/static/today.js:1554`, `src/api/static/today.js:2562-2568`).
  - Deduplicated repeated same-mode `applyTodayMode` callbacks (`lastAppliedModeKey`) so `museModes.resolve().then(...)` does not re-run `recoverDevice()` over an open campaign post (`src/api/static/today.js:2872-2892`).
  - Added `tests/test_campaign_posts_e2e.py` covering the full week-2 rehearsal for `services`, `art`, and `author` at 375 px and 1440 px plus edge cases.

### Part 2: Phone sharing

- **Create (`src/api/static/today.html`, `src/api/static/today.js`):**
  - Added `#sharePost` ("Share") button inside `.primary-actions`, hidden unless `canShareCurrentFormat()` is true (`src/api/static/today.html:33`, `src/api/static/today.js:1686-1708`).
  - For image and video formats, probes `navigator.canShare({files: [file]})` with the target MIME type (`image/png` or `preferredVideoMime()`); for text-only formats, checks `navigator.share` (and `navigator.canShare({text})` when present). Desktop and browsers without file sharing remain unchanged (`src/api/static/today.js:1681-1708`).
  - `sharePost()` PATCHes dirty campaign-post words (never `status: "posted"`), renders the image/video `File` (or uses text for `format === "text"`), writes the caption to the clipboard first via `tryClipboardCopy(caption)`, then calls `navigator.share({files: [file], text: caption})` (or `navigator.share({text: caption})` for text-only) (`src/api/static/today.js:1751-1827`).
  - Displays `"Caption copied. If the app doesn't show it, paste it in."` on success, shows no error on `AbortError`, and emits `post_shared {platform, format, outcome: shared | cancelled | failed, caption_copied}` without ever changing posted state (`src/api/static/today.js:1792-1825`).
  - Bumped asset pins: `today.css?v=20261222-cp1`, `today.js?v=20261222-cp2` (`src/api/static/today.html:3-4`, plus pins in `tests/test_one_shell_e2e.py`, `tests/test_both_walkthrough_e2e.py`, `tests/test_author_walkthrough_e2e.py`, `tests/test_products_walkthrough_e2e.py`, `tests/test_mobile_keyboard_e2e.py`, `tests/test_market_workspace_e2e.py`).
- **Event dictionary (`docs/launch/EVENT_AUDIT_DEC09.md:87`):**
  - Documented `post_shared` with its properties (`page`, `workspace`, `platform`, `format`, `from_move`, `outcome`, `caption_copied`), what it proves, and that sharing never marks a post posted.
- **Tests (`tests/test_mobile_share_e2e.py`):**
  - Added 375 px phone sharing E2E tests (image file share, clipboard-first order, cancel `AbortError` with no error, failed path, text-only share, posted state unchanged on UI & server, `canShare: false` hides Share) and 1440 px desktop check (no Share button).

## 2. Server note for Claude (read-only observation; no `src/` Python edited)

- During the `art` week-2 rehearsal (`cedar-ridge-prints.test` via setup steps 1–4), `src/services/research_posts.py` sets each setup draft's `offer_ref` to the chosen `memory_entries` product title (`"Misty Harbor Archival Print"`), while `src/services/campaigns.py` sets `campaign.offer_ref` from `research.offer.title` (`"Small-batch coastal watercolor prints on cotton rag paper"`).
- Because `p.get("offer_ref") == offer` in `campaigns.create_post()` (`src/services/campaigns.py:678`) compares those two strings strictly, `create_post()` returns `photo_url: None` for the first campaign post even though all three setup drafts carry a valid `photo_url`. (The second campaign post inherits the photo once the seller attaches one on post 1 because post 1's `offer_ref` matches `campaign.offer_ref`.)
- Workaround on screen: `#noPhotoSavedBtn` ("Choose from your pages") lets the seller attach their saved page photo in one tap and PATCHes `photo_url`. If Claude wants `create_post()` to inherit the setup draft's photo automatically after setup steps 1–4, `campaigns.create_post()` could fall back to the latest campaign draft's `photo_url` when no exact `offer_ref` match is found (or align `offer_ref`).

## 3. Tests and results

All commands run in `/Users/nav/muse-worktrees/campaign-posts-ui-dec22` with `DEMO_MODE=true` and `NO_PROXY=127.0.0.1,localhost`:

| Command / Suite | Result |
|---|---|
| `ruff check .` | Passed (0 issues) |
| `ruff format --check .` | Passed (591 files formatted) |
| `node tests/today_studio_contract.cjs` | Passed (`DAILY STUDIO CONTRACT PASSED`) |
| `node tests/account_ui_contract.cjs` | Passed (`ACCOUNT UI CONTRACT PASSED`) |
| `pytest tests/test_mobile_share_e2e.py tests/test_campaign_posts_e2e.py tests/test_api_calls_per_page_e2e.py tests/test_campaign_workspace_e2e.py tests/test_research_to_result_e2e.py tests/test_market_workspace_e2e.py tests/test_copy_events_e2e.py tests/test_seller_copy_we.py tests/test_analytics.py -v` | 28 passed in 110.28s |
| `pytest -k "version or static_asset or script_versions" tests/test_one_shell_e2e.py tests/test_both_walkthrough_e2e.py tests/test_author_walkthrough_e2e.py tests/test_products_walkthrough_e2e.py tests/test_mobile_keyboard_e2e.py tests/test_market_workspace_e2e.py -v` | 6 passed in 0.38s |
| `pytest tests/test_campaign_posts.py tests/test_campaigns.py tests/test_campaign_review_fixes.py -q` | 69 passed in 0.83s |

Note on `/today` call ceiling: `test_api_calls_per_page_e2e.py` passed with the existing `/today` ceiling unchanged (9 in own mode) because `/api/v1/campaigns` is fetched only when Create is opened with `from=campaign` or a `cpost_...` id.

## 4. Mutations (8/8 caught, then restored)

### Part 1 mutations (5/5 caught)

| # | Mutation injected | Guard test that failed | Observed failure |
|---|---|---|---|
| 1 | Copying (`#copyOnly`) also PATCHes `status: "posted"` (`today.js`) | `test_week2_campaign_posts_rehearsal_all_three_businesses_375_and_1440_e2e` | `AssertionError: Copy must NEVER mark posted: {..., 'status': 'posted', 'posted_at': '...'}` |
| 2 | Create uses a random `request_id` (`today.js`) | `test_campaign_posts_skip_bring_back_two_tabs_xss_conflicts_and_photos_e2e` | `AssertionError` in `run_two_tabs_race`: two distinct `cpost_*` ids created across two concurrent tabs after 409 retry |
| 3 | Create ignores `?post=cpost_...` (`isRequestedCpost = false` in `today.js`) | `test_campaign_posts_skip_bring_back_two_tabs_xss_conflicts_and_photos_e2e` | `TimeoutError` waiting for `campaignPostId === revisit_post_id` (Create ignored `post` and loaded the wrong draft instead of the requested campaign post) |
| 4 | Log result link omits `campaign` param (`buildLogResultHref` in `today.js`) | `test_week2_campaign_posts_rehearsal_all_three_businesses_375_and_1440_e2e` | `AssertionError` on `lq.get("campaign") == [cmp_id]`: href was `/progress?title=...&channel=linkedin&post=cpost_...` without `campaign` |
| 5 | Campaign card post words rendered with `innerHTML` (`campaign-workspace.js`) | `test_campaign_posts_skip_bring_back_two_tabs_xss_conflicts_and_photos_e2e` | `AssertionError: XSS alert fired on campaign card: ['1']` |

### Part 2 mutations (3/3 caught)

| # | Mutation injected | Guard test that failed | Observed failure |
|---|---|---|---|
| 6 | Sharing PATCHes `status: "posted"` (`sharePost` in `today.js`) | `test_mobile_share_flow_events_and_desktop_guard_e2e` | `AssertionError: Sharing must NEVER mark post posted: {..., 'status': 'posted', 'posted_at': '...'}` |
| 7 | Sharing skips `tryClipboardCopy(caption)` before `navigator.share` (`today.js`) | `test_mobile_share_flow_events_and_desktop_guard_e2e` | `AssertionError: Expected [clipboard, share], got: [{'op': 'share', ...}]` |
| 8 | `syncShareButton()` checks only `navigator.share` and ignores `canShare` (`today.js`) | `test_mobile_share_flow_events_and_desktop_guard_e2e` | `AssertionError: Share must NOT show when canShare returns false!` |

## 5. Anything left unfinished

- **Video file share path (`format === "video"`):** Implemented in `canShareCurrentFormat()` and `sharePost()` (reuses `makeClip()` and shares `video/mp4` or `video/webm`), while the headless Chromium test in `tests/test_mobile_share_e2e.py` directly exercises the image (`image/png`) and text-only (`{text}`) share paths to keep the browser test fast and deterministic without running a 6-second real-time `MediaRecorder` capture.
- **Push and PR:** Intentionally not run (left for Claude per brief).
- **Copy review:** New seller-facing strings (`Where this draft came from`, `No new research was run.`, `Bring back`, `Skip this post`, `Caption copied. If the app doesn't show it, paste it in.`) use plain wording, "we" never "Muse", no em dashes, and no invented numbers; ready for Nav's wording review before release.
