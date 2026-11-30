# Handoff, Nov 30

- **Production:** `2243b19`, released Nov 30 midday with Nav's "release 2243b19", as PR #5 (production
  check 14/14). It includes the one editor, the YouTube purge and everything below.
- **Auto-release from now on (Nav, Nov 30):** Claude ships each checked merge without asking; the
  rules and what still needs Nav are under "Shipping rules" at the top of AGENTS.md.
- **Agents finishing a brief:** open a PR into `claude/ux-gap-ad-loop-nov17`
  (`gh pr create --base claude/ux-gap-ad-loop-nov17`) and leave nothing uncommitted. Never target
  `main`.
- **Previous production:** `77d7da2`, released Nov 30 early morning with Nav's "release 77d7da2"
  (production check 13/13).
- **Before that:** `7d72c09` (released Nov 29 evening with Nav's "release 7d72c09").
  - Contents: account deletion, one shared header, the phone and keyboard pass, and the YouTube
    channel import (off without `YOUTUBE_API_KEY`).
  - Rollback is in AGENTS.md.
- **Integration:** `claude/ux-gap-ad-loop-nov17`. Agents branch from its tip and never push to it.
- **Don't release:** no pushes to `main` without Nav's explicit "release <sha>".

## Status, Nov 30 afternoon

- **Merged into integration:**
  - **Antigravity's one editor** (`gemini/one-editor-nov30`, `6ccde3b`).
    - Antigravity left four small test fixes uncommitted when it reported done. Claude committed
      them in `8544b76` and added one check: the image carried from `/today` to `/create` must
      pass the same validation as the original.
    - Antigravity wrote no report file; its screenshots are in
      `docs/launch/screenshots/one-editor-nov30/`.
  - **Codex's YouTube purge** (`codex/youtube-purge-nov30`, `18502d8`).
    - Codex ran out of usage before committing. Claude reviewed the uncommitted work in
      `/Users/nav/muse-worktrees/youtube-purge`, reran the targeted tests (114 passed) and three
      mutations (all caught), and committed it.
    - Codex's own report: `docs/launch/CODEX_YOUTUBE_PURGE_NOV30.md`.
- **Gate fix (`e3ebc28`):** the first gate on the merge (`2c81dbd`) failed one test once.
  - In `test_over_budget_handoff_e2e`, `/create` opened without the move.
  - The failure didn't reproduce in 16 parallel and throttled reruns. The fix closes the one race
    found in the code: "Custom post with more options" now falls back to the page's own
    `sm_handoff`, and the click no longer rebuilds the link.
- **Mutations:** all four in the one-editor brief were caught (Today nav item, Change item open,
  moves to `/create`, no "Heads up"), plus three on the purge.
- **Checks on `6c60627`:**
  - gate 1174 passed (none failed);
  - audits 27/27 and 20/20; Node contracts 8/8;
  - preview `meta-smb-qqurj3ter`: `release_check.py` 13/13, including the new
    `youtube_purge_cron` (404 while `CRON_SECRET` is unset).
  - This is the release candidate; Nav reads the new YouTube privacy sentence first.
- **Not started:**
  - Antigravity's accessibility brief;
  - Codex's Monday plan email (waits for Codex's usage to return);
  - Hermes's push.

## Nov 30 afternoon, Claude

- **gstack:** installed. **Credential pre-push check and destructive-command guard:** on (Nav's
  OK). Details are in AGENTS.md's Shipping rules; `.gstack-redact-allowlist` holds the one
  reviewed test URL.
- **Pass 21 (`7536c26`):**
  - **One filled button per view:** only "Make this post" is filled on the own home; the guest
    demo's buttons are outlined, and `.jr-mini` is 14 px and 44 px tall.
  - **Plain words:** no "crawl" or "(0 runs used)" in setup or on the home.
  - **"See their Google ads ↗":** each competitor's own website gets this link, to Google's Ads
    Transparency Center. Never for marketplaces or social sites, and never fetched.
  - **Guest home at 375 px:** 9.1 → 7.6 screens. The formats swipe sideways and the watchlist
    shows two shops until "Show 2 more shops".
  - **Tests:** `test_one_filled_button_google_ads_links_and_a_shorter_guest_page_e2e`, with 5
    mutations caught.
  - **Preview** `meta-smb-93h9vf30c`: 13/13.
  - **Auto-released** as PR #6: gate 1175, audits, contracts. Production `dpl_RQ2LjT69DpNZzYSXCczetfemqjw5`,
    check 14/14.
- **Setup:** "Scan my website (free)" and "Suggest similar shops (1 run)" are outlined, so green
  Continue is the only filled button on each step. Ships with the next release.
- **Antigravity's accessibility pass, merged (`91541c8`):**
  - Branch `gemini/claude-files-a11y-nov30`, report `ANTIGRAVITY_CLAUDE_FILES_A11Y_NOV30.md`;
    committed and clean.
  - Version-line conflicts only; every page now loads `seller-memory.*` and the journey CSS at
    `20261130-a11y1`.
  - The brief's four mutations were caught.
  - **Antigravity next:** the author walkthrough (prompt above). Branch from the integration tip,
    which now has the one editor, the accessibility pass and pass 21.
  - **Auto-released** as PR #7 (`91541c8`, with the outlined setup buttons): gate 1177, audits,
    contracts, preview 13/13. Production `dpl_EVRXthcoBYjG1ypPvJTzFKbCRxC6`, check 14/14.
- **Left for Antigravity's files:**
  - the digest's "(all advertisers)" wording, and a Google ads link on digest cards;
  - the header's filled "Plans" button at 1440 px (`muse-shell.js`);
  - `.jr-meta-ad-link` at 12 px (`portal-journey.css`; the home's Google link matches it for now).

## Assignments

| Agent | Brief | Branch | Files |
|---|---|---|---|
| Codex | `docs/launch/codex-youtube-purge-nov30.md` (**merged**) | `codex/youtube-purge-nov30` | the new SQL, the purge job, one privacy sentence, NAV_GO_LIVE |
| Antigravity, now | `docs/launch/antigravity-claude-files-a11y-nov30.md` | `gemini/claude-files-a11y-nov30` | seller-memory dialogs and CSS, `portal-journey.css`, `reco-actions.css` |
| Antigravity | `docs/launch/antigravity-one-editor-nov30.md` (**merged**) | `gemini/one-editor-nov30` | `/today` is the one editor ("Create"), opening on the post; `/create` becomes "Custom post"; move handoffs land on `/today` |
| Antigravity, next | `docs/launch/antigravity-author-walkthrough-nov30.md` | `gemini/author-walkthrough-nov30` | book pages count as listings; book wording, moves and starter hooks for `creator_kind: "books"` |
| Codex, when usage returns | `docs/launch/codex-monday-plan-email-nov30.md` | `codex/monday-plan-email-nov30` | the Monday plan email for account holders, off by default, dry-run only |
| Hermes | push its notes (below) | `hermes/architecture-notes-nov29` | `docs/research/` only |
| Claude | merges and checks; then one primary colour and plain words on the home, a shorter guest page, a Google Ads Transparency link per competitor | `claude/ux-gap-ad-loop-nov17` | `welcome.*`, `index.html`, onboarding |

**Antigravity, after the accessibility brief:**

> Read AGENTS.md and docs/launch/HANDOFF_NOV30.md, then do
> docs/launch/antigravity-author-walkthrough-nov30.md on a new branch gemini/author-walkthrough-nov30
> from origin/claude/ux-gap-ad-loop-nov17. Local browser tests only. Commit and push after each
> checkpoint, leave nothing uncommitted, and tell Nav "done" with the final SHA.

## Paste-ready prompts

**Codex:**

> Read AGENTS.md and docs/launch/HANDOFF_NOV30.md, then do docs/launch/codex-youtube-purge-nov30.md
> on a new branch codex/youtube-purge-nov30 from origin/claude/ux-gap-ad-loop-nov17. No hosted
> calls, no SQL applied, no env or Vercel changes. Push your branch after each checkpoint and tell
> Nav "done" with the final SHA.

**Order (Nov 30, after `77d7da2`):**
- **Antigravity:** one-editor first (the biggest UX win, plus the activation events), then the
  accessibility brief.
- **Codex:** the YouTube purge, then the Monday plan email.

**Codex, after the purge:**

> Read AGENTS.md and docs/launch/HANDOFF_NOV30.md, then do docs/launch/codex-monday-plan-email-nov30.md
> on a new branch codex/monday-plan-email-nov30 from origin/claude/ux-gap-ad-loop-nov17. No real email,
> no SQL applied, no env or Vercel changes. Push after each checkpoint and tell Nav "done" with the final SHA.

**Antigravity:**

> Read AGENTS.md and docs/launch/HANDOFF_NOV30.md, then do
> docs/launch/antigravity-claude-files-a11y-nov30.md on a new branch gemini/claude-files-a11y-nov30
> from origin/claude/ux-gap-ad-loop-nov17. Edit only the files that brief hands you. Local browser
> tests only. Push your branch after each checkpoint and tell Nav "done" with the final SHA.

**Antigravity, after the accessibility brief (or now, if that one is done):**

> Read AGENTS.md, docs/launch/HANDOFF_NOV30.md and docs/launch/DESIGN_CRITIQUE_NOV30.md, then do
> docs/launch/antigravity-one-editor-nov30.md on a new branch gemini/one-editor-nov30 from
> origin/claude/ux-gap-ad-loop-nov17 (merge your finished gemini/claude-files-a11y-nov30 into it first if
> Claude has not merged it yet). Local browser tests only. Push after each checkpoint and tell Nav
> "done" with the final SHA.

**Hermes:**

> Your branch hermes/architecture-notes-nov29 was never pushed to GitHub. In the folder where you
> wrote the four notes, run `git status` and `git log --oneline -5`, commit anything under
> docs/research/ that is not committed, then `git push -u origin hermes/architecture-notes-nov29`.
> Reply with the output of `git log --oneline -1` and `git ls-remote origin hermes/architecture-notes-nov29`.
> Change nothing else and start no new work.
>
> If you can't push (no GitHub access on that machine), say so and paste the four files' paths
> and line counts; Claude will arrange a transfer.

## Claude's progress

- **"What do you make?" is done** (`301efb2`). Pending a release.
  - Step 1 offers art and handmade, books and writing, services and expertise, or a mix.
  - The answer is saved as `onboarding.creator_kind` and sets `business_type` on the server.
  - Older setups load their kind from `business_type`. The scan guesses books from book pages.
  - Tests: `tests/test_setup_edit_and_offer_e2e.py`. Three mutations caught.
  - **Next:** an author walkthrough (book wording on `/today`, `/create` and `/digest` for
    `creator_kind: "books"`), like the earlier products and services walkthroughs.
- **Pass 19b is done.** Pending a release.
  - The own home hides empty stats, and the stats hide while "Start here" shows.
  - The steps are one slim row, with no captions or loop arrow.
  - `index.html` accessibility: the steer input label, the 44 px steer button, eyebrow
    contrast, and 14 px setup hints.
  - Not done: the duplicate "Top next move right now" in seller memory while "Start here" shows.
  - Test: `test_own_home_starts_with_the_next_step_not_zero_stats_e2e`. Two mutations caught.

- **Checks on `69de7a2`:** gate 1158 passed (none failed); audits 27/27 and 20/20; Node contracts 8/8;
  preview `meta-smb-dn1w8nedz` `release_check.py` 12/12. Waiting for Nav's release approval.
- **Design critique, Nov 30:** `docs/launch/DESIGN_CRITIQUE_NOV30.md`.
  - Next: a "This week" card on the own home (Claude).
  - Then the editors open on the draft (Antigravity), one primary colour and plain words, the
    guest home, and the author walkthrough.
  - Merging `/today` into `/create` needs Nav's decision.

- **Pass 20, "This week's plan" (`421f992`):** the own home's top card, with four rows.
  - **Changed:** saved competitor checks, with "Check for changes" (free) and the 1-run analysis.
  - **Move:** the top move, from the `muse:moves-ready` event.
  - **Post:** the only filled button, "Make this post".
  - **Result:** the newest logged result, with "Log a result".
  - It replaces Start here and hides the separate Top next move card.
  - The watchlist bar drops its zero count and the sample link. Move titles use "Prints'".
  - **Tests:** `tests/test_first_move_card_e2e.py`, with 3 mutations caught. Home and
    seller-memory tests updated (the old card is attached but hidden; click whichever "See all
    moves" is visible).

- **Guest home (`8dc9502`):**
  - The headline is "Your week's marketing, drafted for you."
  - Two actions: Create free account and Explore the free demo. See plans sits on the Starter step.
  - The 20-second tour button and the gold See plans button are gone.
  - The sample's watchlist bar is tagged "Sample shop" (hidden on the own home).
  - Two mutations caught.
- **Checks on `8dc9502`:** gate 1159 passed (none failed); audits 27/27 and 20/20; Node contracts 8/8;
  preview `meta-smb-q77iwijkq` `release_check.py` 12/12. Waiting for Nav's release approval.

- **Setup wording (`aef0321`):** "Step 1 of 4 · Free" (no crawl or runs). The four kinds are equal
  boxes with examples. **Checks on `aef0321`:** gate 1159 passed; audits 27/27 and 20/20; contracts 8/8.
- **Activation events:** none existed for copy, download, posted or result logged. They were added
  to Antigravity's one-editor brief (item 5, allowlisted props, no post text). Nav approves the
  PostHog funnel.

- **"This week" events (`2153a9e`):** `this_week_changes_opened`, `this_week_post_opened` and
  `this_week_result_opened`, with `from_move` only. One mutation caught.
  **Checks on `2153a9e`:** gate 1159 passed; audits 27/27 and 20/20; contracts 8/8; preview
  `meta-smb-qbr134qf3` `release_check.py` 12/12. This is the release candidate.

## Claude's queue (original)

1. **"What do you make?"** Setup step 1 offers four kinds:
   - Art and handmade;
   - Books and writing;
   - Services and expertise;
   - A mix.

   Each kind sets `business_type` and a new `creator_kind`, and the wording follows it.
2. **Pass 19b:** a simpler own home.
   - Includes the `index.html` items from Antigravity's Nov 29 section 2: the `#jrSteerInput`
     label, 44 px steer button, `p.eyebrow` contrast and `.sample-format-*` text size.
   - Plus `.wk-hint` in `welcome.css`.
3. **Merge** Codex's and Antigravity's branches when they report, with full checks and
   mutations, then ask Nav for the release.

## Nav's steps, unchanged

- **YouTube:** create a restricted YouTube Data API key and review the YouTube legal sentences.
  Setting the key waits for Codex's purge job and its SQL.
- **Hosted setup (`NAV_GO_LIVE.md`):**
  - abuse controls SQL;
  - digest send lease SQL;
  - `CRON_SECRET`;
  - Resend and a postal address.
- **Accounts and services:**
  - Semgrep onboarding;
  - Hermes's GitHub access.
- **Vercel:** check Hobby's commercial-use rules before the Dec 21 downgrade.
