# Brief (Codex): the evidence beside a campaign's next draft, server side (Dec 22)

Coordinator: Claude. Nav asked on Dec 22 to keep the agents working.

**Why:**
- Nav's Monya.io comparison (draft PR #61, `docs/product/MONYA_GAP_ANALYSIS_DEC22.md`, "What to test next" item 2) asks that a seller can see why a draft fits, where its link and photo came from, and what the last post did.
- Campaign posts already carry `cell_match`, `structure_name`, `revisit`, `destination_source` and `photo_source`.
- Two things are missing from the server:
  - the date the saved research was checked;
  - the campaign's last logged result.

**Setup:**
- **Branch:** `codex/draft-evidence-dec22`, already checked out. It holds the full campaign posts work.
- **One PR.** If `git commit` fails in your sandbox, leave the work uncommitted; Claude commits it.
- **This ships after the current release.** Antigravity builds the screen against the fields below, so keep their names and shapes exactly.

## Do

Add two derived fields to `CampaignView` (`src/models/campaigns.py`), filled in `campaigns.view` (`src/services/campaigns.py`). They are computed on every read and never stored.

1. **`research_checked_at: str | None`:** `research.market_completed_at` as stored (an ISO string), else `None`.
2. **`last_result: dict | None`:** the newest outcome for this campaign, by `created_at`, then `date`. An outcome counts when either:
   - it is the result matched to one of the campaign's posts (setup drafts or campaign posts, the same match `logged_for` makes);
   - or it carries this campaign's `campaign_id`.

   The shape is exactly `{title, channel, date, orders, clicks, reach, revenue, post_id}`:
   - copied from the outcome, with numbers as the seller logged them;
   - a missing field is `None`, never a made-up `0`;
   - `title` capped at 150 characters;
   - nothing else from the outcome, so no notes and no ids beyond `post_id`.

Also:
- Update the "Campaign posts (Dec 22)" section of [CAMPAIGN_CONTRACT_DEC09.md](CAMPAIGN_CONTRACT_DEC09.md) with both fields.
- `GET /api/v1/campaigns` returns them through the view. Add no new route and no new call.

## Tests and mutations

Use the synthetic fixtures. Cover:
- a campaign with results linked by post id and by campaign id gets the newest one;
- a result for another campaign never shows;
- notes never appear;
- missing numbers stay `None`;
- no research date gives `None`;
- a campaign with no results gives `None`.

Run each mutation below, confirm a test fails, then restore:
- `last_result` takes the oldest result;
- it includes another campaign's result;
- it copies `notes`;
- it turns a missing number into `0`.

## Rules

- **Your files:** `src/models/campaigns.py`, `src/services/campaigns.py` (the view only), their tests, the contract section and `docs/launch/CODEX_DRAFT_EVIDENCE_DEC22.md`. Nothing under `src/api/static/`.
- **No network, no paid calls,** and never read `.env` files. The repo is public: fixture names only.
- **`make check` must pass,** apart from browser tests your sandbox can't run; say which.

## Report

Write `docs/launch/CODEX_DRAFT_EVIDENCE_DEC22.md` with:
- what changed, with file:line references;
- test counts;
- each mutation and what caught it.
