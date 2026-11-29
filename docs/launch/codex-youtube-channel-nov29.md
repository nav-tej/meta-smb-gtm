# Codex brief: add a whole YouTube channel, not just pasted videos (Nov 29)

Coordinator: Claude. Report: `docs/launch/CODEX_YOUTUBE_CHANNEL_NOV29.md`.
Start after your account deletion branch is done. Base: `origin/claude/ux-gap-ad-loop-nov17` at
the commit that adds this brief, or later. Branch: `codex/youtube-channel-nov29`. Worktree:
`/Users/nav/muse-worktrees/youtube-channel` (never `/tmp`). Commit and push at every checkpoint.
Never push to `main` (it deploys production) or `production`, never deploy. Read AGENTS.md first,
especially the YouTube videos note.

## Why

- **What Nav asked for:** a seller should be able to give Muse their channel (for example
  `https://www.youtube.com/@nplusalpha`) and have Muse use all their recent videos as context.
  Today they paste up to 5 video links, and Muse reads each title through oEmbed.
- **Why there's no crawling:** YouTube's robots.txt disallows its feeds and channel pages for
  every crawler, and AGENTS.md forbids fetching them. The compliant route is the official
  **YouTube Data API v3** with a server API key, for public data only and with no seller
  sign-in.

## What to build

1. **Setting:** `YOUTUBE_API_KEY` in `src/config.py`, default empty.
   - Nav creates it in Google Cloud, restricted to the YouTube Data API v3, and adds it to
     Vercel. Never in code, tests or logs.
   - **With no key:** the channel option says "Channel import is not set up yet. Paste video
     links instead." Pasted video links keep working exactly as today.
2. **Accept a channel:** `@handle`, `https://www.youtube.com/@handle` or
   `https://www.youtube.com/channel/UC…`.
   - Parse it locally, and never fetch `youtube.com` pages.
   - Reject anything else with a plain sentence.
3. **Read through the API only** (`https://www.googleapis.com/youtube/v3/…`):
   - `channels.list` (`forHandle` or `id`; `part=snippet,contentDetails,statistics`), then the
     uploads playlist's `playlistItems.list` (latest 25), then `videos.list` for those IDs
     (`snippet,contentDetails,statistics`).
   - About 3 quota units per refresh; the free daily quota is 10,000. Allow at most one refresh
     per account per hour.
   - Timeouts and size caps are like the crawler's. Error text from Google never reaches the
     seller.
4. **Store** in the workspace document under `preferences.content_sources.youtube_channel`:
   - channel id, title, handle, URL and `fetched_at`;
   - up to 25 videos: id, title, `published_at`, the first 300 characters of the description,
     duration and view count.
   - **Watch and thumbnail URLs** are rebuilt from the validated video ID, as
     `youtube_videos.py` does.
   - **Size:** keep the document inside the existing workspace caps.
5. **Use it** (Claude hands you, for this task only, the video-move code in
   `src/services/seller_memory.py` and the YouTube source panel in `seller-memory.js` and
   `seller-memory.css`):
   - `move-share-video` picks from the channel's videos as well as pasted links: newest not
     dismissed, same dismissal rules.
   - Add one move, "Turn your most-watched recent video into a post", from the most-viewed
     video of the last 90 days.
   - The panel shows the channel name, the video count, "Last updated <date>", and "Refresh
     (free)" and "Remove" buttons.
   - **Copy rules:** never say Muse watches the channel or checks it automatically. Show "Last
     updated" with the real date. `business_type: null` (the sample) is unchanged.
6. **YouTube API Services rules.**
   - **Data older than 30 days:** stored API data must be refreshed or deleted within 30 days.
     Ignore channel data older than 30 days when ranking, and drop it on the next save.
   - **Disclosures:** check the current YouTube API Services Developer Policies and add the
     required sentences to `privacy.html` and `terms.html`. This is a narrow exception to
     Antigravity's ownership, for these sentences only.
     - Muse uses YouTube API Services.
     - A link to the YouTube Terms of Service.
     - A link to the Google Privacy Policy.
     - What is read and stored, and how to remove it.
   - **Tests:** `tests/test_legal_accuracy.py` must pass with the new processor named.
7. **Account deletion:** the channel data lives in the workspace document. Make sure your
   deletion script's coverage test still passes.

## Tests and gate

- **Mocked Google API only** (respx), never the network:
  - handle, URL and channel-ID parsing;
  - a missing key, a quota error, a private or empty channel, and a removed video;
  - the hourly limit;
  - the 30-day rule;
  - ranking picks from the channel;
  - the sample is unchanged;
  - the key never appears in logs or responses.
- **Browser test** (local server, 375 and 1440 px): add a channel, see the videos counted,
  refresh, remove.
- **Mutation checks:**
  - fetch a `youtube.com` channel page instead of the API, and a test fails;
  - keep data older than 30 days, and a test fails;
  - log the key, and a test fails;
  - skip the hourly limit, and a test fails.
- The full gate (`BILLING_PGLITE_DIR` set), both audits and all 8 Node contracts.
- **Report:**
  - Nav's steps to create the key (project, API, restriction);
  - the exact legal sentences added;
  - the quota math.
- Then tell Nav "done".

## Do not touch

- **Antigravity:**
  - `muse-shell.js`, `account.js`, `analytics.js`;
  - `today.js`, `creator.js`, `first-ad.js`, `digest.js`;
  - the legal pages beyond the YouTube sentences.
- **Claude:**
  - `index.html`, `welcome.*`, `reco-actions.js`, `workspace-modes.js`;
  - `seller-memory.*` and `seller_memory.py` beyond the parts named above;
  - `src/api/intel.py`, `main.py`, `onboarding.py`, `outcomes.py`.
