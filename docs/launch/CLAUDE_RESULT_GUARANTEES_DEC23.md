# Result guarantees on typed results (server), Dec 23

Claude subagent, branch `claude/result-guarantees-dec23`, base `2e05851` (the night release
candidate). PR into `claude/rc-night-dec22`. Server only: no static file, no
`src/services/campaigns.py`, no SQL, flag, env, paid or model call, email or deploy.

**The job:** carry Codex's PR #68 guarantees (branch `codex/goal-outcomes-dec22`) onto PR #64's
typed results (`measured`, `status`, nullable counts), without #68's request schema
(`metrics_version`, client `primary_metric`, `qualified_inquiries`). Every #64 rule holds: nothing
reads an unmeasured count as 0, "I don't know" (`status: unknown`) stays, and legacy results keep
their meaning.

Files: `src/models/outcome.py`, `src/services/outcomes.py`, `src/api/outcomes.py`, new
`tests/test_result_guarantees.py`, and two pinned tests in `tests/test_typed_results.py`.

## What the base did (probed on `2e05851`, synthetic data)

- `{"bookings": true}` saved as 1; `"revenue": Infinity` reached the save and answered 500.
- The same submission sent twice stored two results; each POST read the workspace twice.
- Net ROI from 1 of 2 results with revenue: `38.0`, a net from part of the revenue.
- A stored `outcomes` that wasn't a list (`{"old": ...}`) was replaced by its keys on the next
  save (`["old", {...}]`).
- A failed workspace read answered `GET /outcomes` with 200 and an empty list.
- A stored result whose `status` was a list raised `TypeError` in `Outcome.model_validate`. The
  own daily brief catches only `ValidationError`, so one such row would break it.
- A bad link was dropped silently. Codex's review finding 4 (`CODEX_REVIEW_CAMPAIGN_POSTS_DEC22.md`)
  showed the dropped result can then be credited to another post by its title.

## What changed

### 1. Retry key
- `POST /api/v1/outcomes` takes an optional `request_id` (8 to 64 of `[A-Za-z0-9_-]`, the
  campaign routes' `REQUEST_ID_PATTERN`). Anything else is 422 with `fields: ["request_id"]`.
- Same key and same content: the saved result comes back with `already_saved: true`. No write,
  no version bump, no second count.
- Same key, other content: 409 "This form already saved a different result. Reload the page to
  log another one."
- The key is stored on the result as `request_id` (returned by GET) and is never its `id`.
- Keys are looked up only in the verified owner's workspace: another account using the same key
  gets its own result.
- Without a key, nothing changes: two posts are two results.

### 2. The count a result is judged by (`primary_metric`)
- **Coordinator's addition:** the stamp follows the question the Results page actually asks.
  `primary_count(onboarding)` in `src/models/outcome.py` mirrors `currentGoalSpec` as rewritten on
  `claude/results-ui-parity-dec23` (see the mapping below).
- Every new result (typed, "I don't know", or the legacy shape) is stamped with
  `primary_count` of the onboarding read in the same request, so changing the goal later never
  re-judges it.
- `result_goal_count(result, current)` is the reader: the stored count wins, else `current`.
  The channel history passes `primary_count` of the current onboarding as `current`.
- `goal_count` keeps its meaning (sales, subscribers and leads only) for its callers.

### 3. Revenue
- `net_roi_usd` is null unless every result in the summary reported revenue. An "I don't know"
  result has unknown revenue, so it makes net ROI null too.
- `counted["revenue"]` of `moves_count`, with `total_revenue_usd`, keeps the coverage visible.
- Legacy rows report their four numbers, as before, so an all-legacy history keeps its net.

### 4. Links
- The Dec 9 and Dec 22 rules are unchanged:
  - a post or campaign id is kept only when it names the owner's records;
  - a post must be one of the named campaign's;
  - a campaign post needs its own campaign;
  - a mismatched pair drops both ids.
- What's new:
  - **A note:** when part of a link is left off, the POST answers a plain `link_note`.
  - **A refusal:** when the request named a post we can't keep and the result, saved without
    it, would be credited to another post by its title (`campaigns.logged_for`), nothing is
    saved: 409 "We couldn't tell which post this result is for, so we didn't save it. Open the
    post from Home or its campaign, then log it."
- The cases:

| Case | Saved as | `link_note` |
|---|---|---|
| Stale post | without the post; a known campaign stays | "Saved, but not linked to that post: we couldn't find it in your setup." |
| Unknown campaign | without the campaign; a known setup post stays | "Saved, but not linked to that campaign: we couldn't find it." |
| Both unknown | without both | "Saved, but not linked: we couldn't find that post or campaign in this account." |
| Mismatched pair (setup post) | without both | "Saved, but not linked: that post isn't part of that campaign." |
| Campaign post with another, no or an unknown campaign | without both | "Saved, but not linked: that post is part of another campaign." |
| Any dropped post that its title would credit elsewhere | nothing (409) | none |

### 5. Failed reads and malformed history
- **A failed read:** GET, GET summary and POST answer the account service's 503. A page never
  takes an empty list for the seller's history.
- **One read per POST:** the summary comes from the history the save wrote. The second read is
  gone.
- **Unreadable history:** a results list that isn't a list, or a document that isn't an object,
  is never replaced. The POST answers 409 and saves nothing; GET stays 200 with an empty list.
- **Malformed rows:**
  - one malformed row is skipped on read and kept as it was on save;
  - `primary_metric` and `request_id` read leniently (an invalid stored value reads as none);
  - a malformed `status` no longer raises `TypeError`;
  - the skip log no longer prints the row (it carried the seller's words).
- **Numbers:** counts must be whole JSON numbers. `true`, `false`, text and fractions, `2.0`
  included, are 422. Revenue may be whole or decimal; text, `true` and non-finite values are 422.
  This applies to legacy-shaped requests too.

### 6. Channel history
- **Shape:** `summary.channel_history` is a list of
  `{campaign_id, channel, primary_metric, results_logged, results_reported, latest}`, with
  `latest` holding up to two `{post_id, date, value}`, newest first.
- **One row per** campaign, channel and count: never across campaigns. It is read-only context
  for later channel advice.
- **Which results count:** only those with both a post and a campaign id.
  - `results_logged` counts them.
  - `results_reported` counts those that reported the count, a measured 0 included.
  - "I don't know", a count not measured, and a legacy 0 (maybe a blank) report nothing.
- **Recency:** stored order is logging order. A post's later report replaces its earlier one,
  and a later report that didn't count the number keeps the earlier value.

## Decisions and reasons

- **A client's `primary_metric` is ignored, whatever it says (a count name or not, any type).**
  - The request model doesn't define the field, so it is dropped like any unknown field: no 422.
  - The server's stamp comes from the same version-checked read the save writes into, so a
    client value can't be more current.
  - Refusing would cost the seller numbers for a field they never typed.
  - The tests send `bookings`, `signups`, `qualified_inquiries`, `likes`, `""`, null, a list, an
    object and a number: each saves with the server's count.
- **Legacy-shaped results are stamped too.** Today's page sends the legacy shape for every log
  without a post link, so they would otherwise never get the guarantee.
  - The stored row gains `primary_metric` (and `request_id` with `request_hash` when a key was
    sent); its counts and meaning are unchanged.
  - `test_a_request_without_measured_is_stored_as_before` now expects the one new key.
- **Same content means a fingerprint, stored as `request_hash`.**
  - It is a SHA-256 of what the page sent: the links as sent, before the checks, and the date
    only when the page sent one.
  - Why not compare the stored row: links may be dropped by the checks, and a defaulted date
    changes at midnight.
  - The tests move the model's clock across midnight.
  - `request_hash` is not on the model, so no route returns it.
- **The retry check runs before the link checks.** A retry of a saved result is answered even
  if a new save would now be refused (a same-titled post went out in between). It carries the
  same `link_note`.
- **Mismatched pairs still drop both ids (the Dec 22 rule).**
  - Keeping the post was considered: it avoids title matching. But Codex's review framed a
    mismatched pair as rejected: it should advance no campaign.
  - The title refusal gets the same effect without touching `campaigns.py`: a dropped result is
    either saved crediting no post, or not saved.
- **"Unless that would double count" is the title-credit case.**
  - A result saved without its post is matched by title like a manual log. That credits a post
    the link didn't validly name and hides its log prompt.
  - When that post's own result is logged, the same numbers count twice.
  - The refusal applies only when a requested post was dropped. A manual log without a link is
    title-matched as before.
- **Notes never ask the seller to log again.** A logged-again result would count twice; a test
  checks every note for it.
- **`already_saved` and `link_note` are new fields on the POST answer only.** GET is unchanged
  apart from `primary_metric`, `request_id` and `summary.channel_history`.
- **Recency is stored order, not dates.**
  - Results are only ever appended, under a version check, so stored order is the true logging
    order.
  - `date` is the seller's and can be backdated; `created_at` comes from server clocks that can
    differ.
- **Channel ids group as stored (trimmed, lowercased).** `instagram_feed` and `instagram_story`
  stay apart: they are different placements.
- **The history trusts links checked at save time.** It doesn't re-check them against the
  document on read, because the summary takes only results. A pair saved before the Dec 22 rule
  is grouped as stored.
- **Strict numbers apply to the legacy shape too.** No client sends `true` or text for a count
  (the page sends `parseInt` numbers), and both were wrong before.

## `primary_count(onboarding)`: the mapping

Mirrors `currentGoalSpec` in `progress.html` on `claude/results-ui-parity-dec23` (uncommitted
there when read). `goal` and `business_type` are read trimmed and lowercased, as the page does. The
books check is exact (`creator_kind === 'books'`). A value that isn't text counts as unset (the
page would coerce it; setup never saves one).

| Saved onboarding | The page asks | `primary_metric` |
|---|---|---|
| goal `sales` | "How many orders?" ("How many copies sold?" for an author) | `orders` |
| goal `subscribers` | "How many new subscribers?" | `signups` |
| goal `leads` | "How many people asked about working with you?" | `inquiries` |
| any other goal (`readers`, `audience`, `sponsors`, `local`) or none, `creator_kind` `books` | "How many copies sold?" | `orders` |
| same, `business_type` `services` (or no known type and `creator_kind` `services`) | the leads question | `inquiries` |
| same, anything else (`products`, `both`, nothing saved) | "How many orders?" | `orders` |

The author fixture (goal `readers`, `creator_kind` `books`) now gets `orders`: the copies-sold
question it answers. Before, its goal had no count, so nothing could judge the result.
`test_primary_count_follows_the_results_page_question` has one row per branch, including
precedence and normalization.

## #68's guarantees, mapped

| #68 guarantee (its test) | Here | Tests |
|---|---|---|
| A zero survives reload; unknown revenue is never invented; the client can't pick the id (`test_zero_signups_survives_reload_without_inventing_revenue`) | Already true in #64 (`measured`). Now also one read per POST and GET equal to the POST's answer. | `test_a_retry_returns_the_saved_result_without_a_second_save`, `test_one_workspace_read_per_save` |
| Orders, inquiries and bookings separate; no net with partial revenue (`test_linked_orders_and_bookings_stay_separate_with_partial_revenue`) | #64's names; net ROI rule changed | `test_orders_inquiries_and_bookings_stay_separate_with_partial_revenue`, `test_net_roi_needs_revenue_from_every_result` |
| Unreported goal and legacy values not inferred (`test_unreported_goal_and_legacy_values_are_not_inferred`) | #64's legacy rules kept; a legacy 0 reports nothing in the history | `test_channel_history_reads_only_reported_counts`, `test_the_summary_judges_older_results_by_the_question_asked_now` |
| Zero alone is an observation (`test_zero_alone_is_an_observation`) | Kept | `test_zero_revenue_alone_is_an_observation` |
| Invalid or empty reports never count (`test_invalid_or_empty_report_cannot_count_as_progress`) | Booleans, text, fractions and non-finite values now 422; the `metrics_version` and client `primary_metric` cases don't apply (decision above) | `test_an_invalid_number_never_counts`, `test_a_non_finite_revenue_is_refused`, `test_an_empty_report_never_counts`, `test_a_malformed_retry_key_is_refused` |
| Retry bound to the same content and account (`test_retry_is_bound_to_the_same_content_and_account`) | `request_id` + `request_hash`, per workspace | `test_the_same_key_with_other_content_is_refused` (10 changes), `test_retry_keys_belong_to_one_workspace`, `test_without_a_key_every_post_saves_as_before`, `test_a_legacy_request_with_a_key_keeps_its_old_shape` |
| Channel history of distinct posts per campaign and goal (`test_channel_history_compares_distinct_posts_for_one_campaign_and_goal`) | `channel_history`, posts that reported the count (the brief's wording; #68 also listed a post whose latest report lacked it, as null) | three `test_channel_history_*` tests |
| A failed load can't clear history or confirm a save (`test_failed_load_cannot_clear_history_or_confirm_a_save`) | 503 on all three routes | `test_a_failed_read_never_reads_as_an_empty_history` |
| Unreadable history preserved on write (`test_unreadable_history_is_preserved_on_write`) | 409, never replaced; a non-object document too | `test_an_unreadable_history_is_never_replaced`, `test_an_unreadable_document_is_never_replaced` |
| Retries respect an explicit date (`test_retries_respect_an_explicit_observation_date`) | Kept; plus a defaulted date across midnight | `test_an_explicit_date_is_part_of_the_request`, `test_a_retry_across_midnight_without_a_date_is_the_same_request` |
| Stale or mismatched links never silently unlinked (`test_stale_or_mismatched_links_do_not_silently_create_unlinked_results`) | Different decision: saved without the bad part with a `link_note`; refused (409) only when a dropped post would let its title credit another post | the seven link tests |
| Primary metric fixed at logging time (contract) | Server-stamped `primary_count` | `test_the_goal_count_is_stamped_when_a_result_is_logged`, `test_changing_the_goal_never_rejudges_a_logged_result`, `test_a_client_primary_metric_is_ignored` |
| Channel-learning boundary (report) | Never across campaigns; read-only; counts and coverage shown | `test_channel_history_never_compares_across_campaigns` |

## Tests

All offline, synthetic fixtures, no SQL test (no PGlite needed). Run from the worktree with
`export PYTHONDONTWRITEBYTECODE=1 NO_PROXY=127.0.0.1,localhost`.

```bash
/Users/nav/meta-smb-gtm/.venv/bin/ruff check src/models/outcome.py src/services/outcomes.py \
  src/api/outcomes.py tests/test_result_guarantees.py tests/test_typed_results.py
/Users/nav/meta-smb-gtm/.venv/bin/ruff format --check src/models/outcome.py \
  src/services/outcomes.py src/api/outcomes.py tests/test_result_guarantees.py \
  tests/test_typed_results.py
# All checks passed; 5 files already formatted.

/Users/nav/meta-smb-gtm/.venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_result_guarantees.py
# 116 passed

/Users/nav/meta-smb-gtm/.venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_result_guarantees.py tests/test_outcomes_server.py tests/test_typed_results.py \
  tests/test_campaigns.py tests/test_campaign_review_fixes.py tests/test_daily_brief_own.py \
  tests/test_daily_brief.py tests/test_cohort_report.py tests/test_creator_test_report.py \
  tests/test_research_quality_check.py tests/test_weekly_plan_email.py \
  tests/test_campaign_posts.py tests/test_non_sample_artist.py \
  tests/test_steer_voice_progress.py tests/test_plain_server_errors.py \
  tests/test_lifecycle_email.py
# 545 passed. Before any change, the first 12 of these files (all but the new one,
# test_daily_brief, test_plain_server_errors and test_lifecycle_email) passed 309 on the base.

# Browser tests, local 127.0.0.1 server only (every test file that mentions `measured` or
# posts a result):
/Users/nav/meta-smb-gtm/.venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_typed_results_ui_e2e.py tests/test_results_channels_e2e.py \
  tests/test_event_audit_e2e.py
# 8 passed in 71.6 s
/Users/nav/meta-smb-gtm/.venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_campaign_posts_e2e.py tests/test_campaign_workspace_e2e.py \
  tests/test_mobile_keyboard_e2e.py tests/test_research_to_result_e2e.py \
  tests/test_api_calls_per_page_e2e.py
# 10 passed in 118.1 s; no tracked screenshot changed
```

The full gate (`make check`) was not run, as briefed: the coordinator runs it on the merged
candidate.

**Pinned tests changed** (`tests/test_typed_results.py`, both deliberate):
- `test_a_request_without_measured_is_stored_as_before`: the stored key set gains
  `primary_metric` (`orders` for the art fixture).
- `test_the_summary_sums_measured_values_only`: the mixed case (revenue from 1 of 4 results)
  now has `net_roi_usd` null, with the $30 and the coverage asserted.

## Mutations

`/Users/nav/muse-worktrees/.coordinator/mutations/result_guarantees_mutations.py`; log:
`/Users/nav/muse-worktrees/.coordinator/logs/result_guarantees_mutations.log`.
- Each mutation replaces one exact snippet in one of the three source files and runs one focused
  test, which must fail.
- Files are restored from an in-memory copy (never `git checkout`) and compared byte for byte.
- **25/25 caught; all three files restored byte for byte.**

| # | Mutation | Caught by |
|---|---|---|
| M1 | a retry saves a second result | `test_a_retry_returns_the_saved_result_without_a_second_save` |
| M2 | the same key with other content replays | `test_the_same_key_with_other_content_is_refused` (10 of 10) |
| M3 | a defaulted date is part of the fingerprint | `test_a_retry_across_midnight_without_a_date_is_the_same_request` |
| M4 | the key becomes the result's id | `test_a_retry_returns_the_saved_result_without_a_second_save` |
| M5 | any key format accepted | `test_a_malformed_retry_key_is_refused` (7 of 7) |
| M6 | the stamp is never saved | `test_the_goal_count_is_stamped_when_a_result_is_logged` (9 of 9) |
| M7 | a services business asked for orders | `test_primary_count_follows_the_results_page_question` (5 rows) |
| M8 | an author with a services type asked for inquiries | same test (1 row) |
| M9 | the current count beats the stored one | `test_changing_the_goal_never_rejudges_a_logged_result` |
| M10 | a net from partial revenue | `test_net_roi_needs_revenue_from_every_result` |
| M11 | a dropped post credited by title is saved | `test_a_dropped_post_that_its_title_would_credit_elsewhere_is_refused` (4 of 4) |
| M12 | a mismatched pair keeps both ids | `test_a_mismatched_pair_is_saved_without_both_and_says_so` |
| M13 | a stale post dropped silently | `test_a_stale_post_is_saved_without_it_and_says_so` |
| M14 | a failed read reads as empty | `test_a_failed_read_never_reads_as_an_empty_history` |
| M15 | an unreadable list replaced on save | `test_an_unreadable_history_is_never_replaced` (3 of 3) |
| M16 | a list `status` raises `TypeError` | `test_a_malformed_stored_status_reads_without_a_type_error` |
| M17 | a second read after the save | `test_one_workspace_read_per_save` |
| M18 | lax counts (`true` as 1, `"3"`, `2.0`) | `test_an_invalid_number_never_counts` (5 cases) |
| M19 | non-finite revenue accepted | `test_a_non_finite_revenue_is_refused` (2 cases) |
| M20 | history merges campaigns | `test_channel_history_never_compares_across_campaigns` |
| M25 | history merges a campaign's channels | `test_channel_history_keeps_the_latest_two_posts_per_campaign_channel_and_goal` |
| M21 | history keeps the oldest posts | same test |
| M22 | an unreported count counts as reported | `test_channel_history_reads_only_reported_counts` |
| M23 | a legacy 0 reports the count | same test |
| M24 | a later report doesn't move the post to newest | `test_channel_history_keeps_the_latest_two_posts_per_campaign_channel_and_goal` |

#68's ten mutations map to M10 (net from partial revenue), M1/M2 (replay bypassed), M11 to M13
(stale link guard), M21/M24 (oldest observation), M20/M25 (merged channels) and M22/M23
(unmeasured counted). Its "default missing signups to zero", "allow empty measurements" and
"drop reported zeros" are #64's own rules, guarded by #64's tests (and
`test_an_empty_report_never_counts`). Its "bypass POST owner check" is
`verify_workspace_owner`, unchanged here and still covered by `test_owner_mismatch_rejected` and
`test_retry_keys_belong_to_one_workspace`.

**The mutations found two weak tests**, fixed in `9199c18`:
- The first midnight test edited the stored date, so it didn't fail with the date in the
  fingerprint. It now moves the clock.
- Most invalid-number cases kept `orders` from the base body, so they were refused for the wrong
  reason. Each is now a complete body that names exactly its field.

## Open

- **Results page (`progress.html`, the parallel subagent):**
  - show `link_note` after a save;
  - on `already_saved: true`, skip a second `result_logged` and dedupe the local list by `id`;
  - keep the form filled on the new 409s;
  - never compute a local net from partial revenue (null means unknown);
  - once both branches merge, a parity test between `currentGoalSpec` and `primary_count` would
    keep them in step.
- **`next_change` (PR #71, not touched):** to judge by the stored count, use
  `result_goal_count(result, primary_count(onboarding))` where it now calls
  `goal_count(onboarding.goal)`. `_GOAL_NOBODY`, `_GOAL_ASK` and `_GOAL_TO_COUNT` already cover
  all three counts `primary_count` returns. With it, goals without a count get a question's
  count (the author's readers goal reads orders), which changes those next changes.
- **Merge:** PR #71 also edits `tests/test_typed_results.py`, in other hunks (its lines 344 to
  390, mine 138 to 215), so it should merge cleanly.
- **Scripts:** `creator_test_report.goal_result` and `cohort_report` still use
  `goal_count(onboarding.goal)`. They could use `result_goal_count`/`primary_count`.
- **A result saved without its post can still be title-matched later** by a post with no
  `posted_at`. `logged_posts` skips posts that went out after the result only when `posted_at`
  is set. A stored "link left off" marker that `logged_posts` skips (Codex's review suggestion)
  would close this, in `campaigns.py`.
- **Another account's link** (say, from an email): when neither id is found, the result is saved
  in the signed-in account with the "couldn't find that post or campaign in this account" note,
  unless its title credits a post there.
- **Contract doc:** `CAMPAIGN_CONTRACT_DEC09.md` (Outcome, summary) doesn't list `request_id`,
  `primary_metric`, `link_note`, `already_saved` or `channel_history` yet. Outside this brief's
  files.
