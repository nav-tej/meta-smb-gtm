# Antigravity Item 2: Create & Campaign Evidence, One-Tap Skip Reasons, and Honest Labels (Dec 28)

Branch: `gemini/draft-evidence-ui-dec28` (from `origin/claude/ux-gap-ad-loop-nov17` at `071b6f8`).
Scope: `HANDOFF_DEC28.md` Antigravity item 2 (`MAKE_IT_REAL_DEC28.md` fix 7, plus one-tap skip reasons and honest labels).

## What changed

- **Create (`src/api/static/today.html`, `src/api/static/today.js`, `src/api/static/today.css`):**
  - Renders `post.angle_reason` under "Where this draft came from" (`[data-cpost-angle-reason="true"]`), keeping `[data-cpost-suggested="true"]` immediately after `.today-cpost-origin` and keeping `ol.today-cpost-steps` untouched.
  - Uses honest structure labels via `structureFollowsWords(post)`: shows `Structure: <name>` only when the draft's lines follow the structure; shows `Guide for this angle: <name> (these words don't follow every step yet)` on legacy fact-pasted or mismatched drafts; hides the structure label when `cell_match === "none"`.
  - Renders per-line provenance chips (`post.line_sources`: `Opening: Suggested`, `Line 2: Your words`, `Line 3: Your turn`) and structured `post.evidence` items (`From your page`, `Buyer search`, `Similar business`, `Our reading`) with `http(s)`-only source links inside `#campaignPostEvidence`.
  - Adds an inline one-tap skip-reason bar (`#skipReasonBar`) whenever a campaign post is skipped, with 5 outlined `aria-pressed` chips (`not_my_voice`, `not_true`, `wrong_audience`, `no_time`, `other`, `>= 44px` tap targets) that send `PATCH /api/v1/campaigns/{cid}/posts/{pid}` with `{ skip_reason }`.
- **Campaign cards & Market (`src/api/static/campaign-workspace.js`, `src/api/static/campaign-workspace.css`, `src/api/static/profile.html`):**
  - Shows `post.angle_reason` and structured `post.evidence` (up to 4 items + collapsible `More evidence`) on campaign post rows, without changing `[data-campaign-evidence]`'s last-result line.
  - Omits `post.structure_name` from a campaign post row's metadata when `structureFollowsWords(post)` is false.
  - Adds saved skip-reason display and 5 outlined `aria-pressed` one-tap skip-reason chips (`>= 44px`, preserving Profile's one-filled-button rule) on skipped campaign post rows with compare-and-set 409 handling.
  - Labels paraphrased offers (`offer.reading`) as `Our reading:` in `#cwMarketOfferCard` and labels guessed channels (`proposed.channel_guess` or an uncited `main_channel` preset) with an `Our reading` pill in `.cw-proposal-strip`.
- **Cache-busting pins:** bumped `today.js?v=20261228-ev1`, `today.css?v=20261228-ev1`, `campaign-workspace.js?v=20261228-ev1`, and `campaign-workspace.css?v=20261228-ev1` across `today.html`, `profile.html`, and the existing pin tests.
- **No overlap with backend campaign work:** reads all new `claude/real-drafts-dec28` and `claude/make-it-real-dec28` fields as optional so this PR merges cleanly alongside them.

## Verification

- `ruff check .` and `ruff format --check .`: passed.
- Unit & contract checks: 113/113 passed; 8/8 Node UI contracts passed.
- Playwright E2E on `127.0.0.1` at 375 and 1440 px (`test_draft_evidence_dec28_e2e.py`, `test_draft_evidence_e2e.py`, `test_post_suggestions_e2e.py`, `test_seller_asks_e2e.py`, `test_campaign_posts_e2e.py`, `test_market_workspace_e2e.py`, `test_frontend_followups_e2e.py`, `test_create_buyer_link.py`): 27/27 passed.
- Remaining pin & loop E2E (`test_one_shell_e2e.py`, `test_typed_results_ui_e2e.py`, `test_starter_in_create_e2e.py`, `test_mobile_keyboard_e2e.py`, `test_whole_loop_e2e.py`): 19/19 passed.
- Launch audits: `launch_account_audit.py` 27/27, `launch_browser_audit.py` 20/20.
- Mutations (`/Users/nav/muse-worktrees/.coordinator/mutations/draft_evidence_ui_mutations.py`): 14/14 caught, files restored byte-for-byte from memory, unmutated re-verify passed.
