# Campaign posts server handoff (Dec 22)

## Changes

- `src/services/campaigns.py:133,241,308,570,678`: campaign posts join campaign views, next actions, result matching and log links. Creation uses saved audience words and a playbook cell for the campaign's channel and goal, rotates structures, carries a known destination and photo, and stores one bounded draft in `document.campaign_posts`. Editing, skipping and posting are explicit; a posted time and its words stay fixed.
- `src/models/campaigns.py:94` and `src/api/campaigns.py:178`: typed create and update bodies and owner-bound, same-origin, version-checked routes. A create retry with its request id returns the saved post.
- `src/services/outcomes.py:71`: a campaign post id paired with a different campaign id drops both ids. `src/api/accounts.py:423` preserves campaign posts when a page saves a document without them.
- `scripts/release_check.py:299,432`: signed-out and cross-site post creation checks. `docs/launch/CAMPAIGN_CONTRACT_DEC09.md:197` records the fields, caps, routes and next actions.

## Tests

`tests/test_campaign_posts.py`, `tests/test_campaigns.py`, and `tests/test_campaign_review_fixes.py` cover synthetic art, services and author workspaces, retry, rotation, no matching cell, posting, skip, caps, wrong campaign, outcome pairing, workspace preservation, route guards and refreshed error cookies. The final campaign suites passed 64/64. A broader focused run passed 117 non-localhost tests across the campaign and release-check files, with one localhost release-check test blocked by sandbox permissions. The checker-only refusal test passed 2/2.

`DEMO_MODE=true make check PY=/Users/nav/meta-smb-gtm/.venv/bin`: Ruff lint and format passed. Pytest reported 1,641 passed, 49 skipped, 83 failed and 110 errors. The failures and errors are browser or localhost fixtures that cannot bind `127.0.0.1` in this sandbox; Claude runs those gates outside it.

## Mutations

Each mutation was applied to one file, the named test failed, and the original file was restored:

| Mutation | Caught by |
|---|---|
| M1: create returns without saving | `test_draft_is_saved_and_retry_is_one_post` |
| M2: PATCH ignores campaign membership | `test_wrong_campaign_and_caps` |
| M3: words edit sets posted | `test_edit_post_skip_and_posting_progress` |
| M4: mismatched outcome pair survives | `test_campaign_post_outcome_pair_must_match` |
| M5: cell lookup uses another goal | `test_draft_is_saved_and_retry_is_one_post` |
| M6: request id retry makes another post | `test_draft_is_saved_and_retry_is_one_post` |
| M7: next action ignores campaign posts | `test_campaign_post_progress_and_result` |
| M8: workspace PUT drops campaign posts | `test_a_workspace_save_without_results_or_campaigns_keeps_them` |

## Decisions

- The campaign posts list has a 300,000-byte stored JSON cap, in addition to 24 posts per campaign and 120 total.
- A previous post for destination and photo carry-forward includes setup drafts linked to this campaign, including retained `past_posts`.
- A free next post with saved campaign posts has no `research_off` blocker. Existing workspaces without campaign posts retain their previous next-action behavior.
- No frontend, SQL, provider, runs, settings or live data changed. Seller-facing wording needs Nav's review before release.
- `git add` could not create the worktree's index lock in this sandbox, so the changes remain uncommitted for Claude to commit.
