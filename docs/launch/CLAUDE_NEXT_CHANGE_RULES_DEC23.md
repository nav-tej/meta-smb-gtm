# The campaign's next change: nobody saw it, bookings and review windows (Dec 23)

Claude subagent, branch `claude/next-change-rules-dec23`, base `2e05851` (the night release
candidate, `claude/rc-night-dec22`). Server only: no static file, SQL, flag, env, model or paid
call, email or deploy. Scope: `next_change` and its helpers in `src/services/campaigns.py`, the
new `tests/test_next_change_rules.py`, and the contract's "Next change" section. No model field
was needed, so `src/models/campaigns.py` is unchanged.

Before: [`CLAUDE_TYPED_RESULTS_DEC22.md`](CLAUDE_TYPED_RESULTS_DEC22.md) (PR #64) built the
table and listed two gaps: "nobody saw it" had no rule of its own, and bookings had none.

## The rules

Every rule reads only `decided_counts` (`src/models/outcome.py`): a typed result's measured
counts, or a legacy result's numbers above 0. An unmeasured count, a count listed without a
number, "I don't know" and a legacy 0 never trigger a rule. The first row that applies wins;
the new rows sit after the review window and before the Dec 22 rows.

| # | Observation | `kind` | `keep` | `change` |
|---|---|---|---|---|
| 1 | Reach measured 0, no measured count above 0 | `repeat_with_one_change` | Your opening line and offer | Where or when you post it |
| 2 | Leads: bookings measured above 0 | `repeat_with_one_change` | What worked in this post | One thing, like the opening line or the photo |
| 3 | Leads: bookings measured 0, inquiries above 0 | `check_path` | Your post | Check your reply to people who ask |
| 4 | Leads: bookings measured 0, clicks above 0 | `check_path` | Your post | Check your booking page on a phone |

`why` for row 1 is "Nobody saw your last post, so the words weren't the problem." The others
state the measured numbers ("12 people clicked and nobody booked.", "3 inquiries came in and
nobody booked.", "It brought in 3 inquiries and 1 booking.").

### 1. Nobody saw it

- **Source.**
  - The brief: when reach is reported as 0, the words are not what failed, so keep the
    opening and change where or when the post goes out.
  - The growth plan's decision order (`docs/product/MUSE_GROWTH_LOOP_DEC22.md`, on
    `codex/muse-growth-loop-dec22` at `a3effcc`, not on this base; read it with `git show`):
    - "Too early or too little exposure: Wait for the agreed review window or test one
      additional eligible placement."
    - "Views but no visits or qualified replies: Change the opening or the call to action. Keep
      the offer and placement." That row is today's `change_opening`, which needs reach above 0.
- **What it reads:** `reach` is measured and is 0, and every other measured count is 0. The
  goal doesn't matter, so it applies to every seller.
- **Why an existing kind.**
  - The campaign cards (`NEXT_CHANGE_KINDS` and `renderCampaignNextChange` in
    `campaign-workspace.js`) render only the six known kinds and return nothing for any other.
  - Home (`NEXT_CHANGE_KINDS` and `changeView` in `welcome.js`) does the same.
  - A new kind would hide the box on both. `repeat_with_one_change` fits: post the same words
    again with one change, the place or the time.
- **Reach unknown, other counts 0 (the brief's careful case):** not "nobody saw it".
  - Zero clicks and a zero goal count without a reach could mean nobody saw the post (move it)
    or people saw it and nobody clicked (reword it). Those need opposite changes, and only
    reach tells them apart.
  - So it stays `measure_next_time`. The `why` already said "but we don't know how many people
    saw it". `change` now asks for that number ("Count how many people see your next post")
    instead of the goal's count, which the seller had already given.
  - That `change` applies only when clicks were counted as 0 and nothing else decided. In that
    state reach is always unknown, because a reach above 0 would have meant `change_opening`.
- **Reach 0 beside a count above 0:** someone saw the post, so the reach can't be right.
  - It decides nothing and `why` leaves it out, so the other counts decide as on Dec 22.
  - Before this branch, reach 0 with 3 clicks and no single-count goal read "Nobody saw your
    last post, so we can't judge it yet." Now it reads "3 people clicked, but we don't have a
    number for your goal yet."

### 2. Bookings

- **How setup stores a booking goal:** as `leads`. There is no bookings goal.
  - Setup's goal keys are `sales`, `leads`, `audience`, `readers`, `subscribers`, `sponsors`
    and `local` (`GOAL_LABELS` and `STARTER_GOALS` in `welcome.js`, `GOALS` in
    `src/services/campaigns.py`, `CampaignGoal` in `src/models/campaigns.py`). `leads` reads
    "more client inquiries".
  - The guest starter for a consultant (`GOALS.services` in `demo-run.js`) offers "A qualified
    reply" and "A booked call", and both save `goal: 'leads'`. "A booked call" links the site's
    main button or booking page (`currentAction`); "A qualified reply" asks for a message.
  - The scan counts a booking link as evidence for the leads goal (`contact.booking` in
    `src/services/seller_profile.py`).
  - `GOAL_COUNTS` in `src/models/outcome.py` maps leads to inquiries, with the comment
    "Bookings stay a separate step". The growth plan says the same ("Keep bookings as a
    separate step"), and its consultant row reads: "Invite a reply or use one booking page.
    Record qualified replies and held calls separately."
- **So bookings are the step after an inquiry, for `leads` only.** Every other goal keeps its
  own count, and a goal without one stays undecided, as on Dec 22.
- **What the rules read:** `bookings`, `inquiries` and `clicks`, each only when measured.
- **Row 2:** bookings above 0 repeat what worked, even when clicks or inquiries were 0. Someone
  booked, so the opening and the path worked.
- **Rows 3 and 4: the step where people stopped.**
  - People who asked and didn't book stopped at the reply.
  - People who clicked and didn't book stopped at the booking page.
  - With both, the reply wins: inquiries are the furthest step people reached.
- **A change from Dec 22, on purpose:** with bookings counted as 0, inquiries above 0 now read
  `check_path` (the reply) instead of `repeat_with_one_change`. This is the brief's rule.
  Without a bookings count, inquiries above 0 still repeat.
- **Nobody booked and nothing else decides:** `why` now says so ("Nobody booked, but we don't
  know how many clicked."). Before, it read "We don't have the numbers to judge your last post."

### 3. Review windows: unchanged

`check_after` stays 3 days after posting, 7 when the post's channel is `email`. The repo has no
sourced window for any channel, so no channel gets its own. Searched:
- `data/playbooks/*.json`: no timing fields.
- The measurement contract in [`CODEX_EFFICACY_GROWTH_DEC09.md`](CODEX_EFFICACY_GROWTH_DEC09.md):
  cohort windows per creator (week 1, week 2, 28 days for business outcomes), not per post or
  channel.
- The growth plan: "After an appropriate interval", "the agreed review window" and, for the
  artist, "allow more time". It gives no number.
- The 3 and 7 days come from the Dec 22 brief
  ([`claude-typed-results-dec22.md`](claude-typed-results-dec22.md), recorded in the
  contract). Plan v2's Day-3 check-in and the week-2 pack (`KINDS` in
  `src/services/lifecycle_email.py`) use the same numbers, but they count from the first posts'
  delivery (`posts_completed_at`), not from a post going out or its channel.

A test now pins the one rule for all eight Create channels, so an unsourced window fails it
(mutation NC-M10).

### 4. Measured counts only

- Each new rule reads `known = decided_counts(result)`.
- Tests cover a reach or bookings stored but not listed in `measured`, a listed count without a
  number, "I don't know" with a stray reach of 0, and legacy rows.
- Legacy results keep their treatment: their zeros decide nothing, and `read_result` never
  reads `bookings` or `inquiries` from them.

## Examples (synthetic fixtures, output of the code)

**The art shop** (Pinterest, goal `sales`):

| Logged | Next change |
|---|---|
| Reach 0, clicks 0 | `repeat_with_one_change`: "Nobody saw your last post, so the words weren't the problem." Keep: Your opening line and offer. Change: Where or when you post it. |
| Clicks 0, orders 0, reach not counted | `measure_next_time`: "Nobody clicked and nobody ordered, but we don't know how many people saw it." Change: Count how many people see your next post. |
| Reach 0, orders 2 | `repeat_with_one_change`: "It brought in 2 orders." |
| Legacy: reach 0, clicks 0, orders 0 | `measure_next_time`: "We don't have the numbers to judge your last post." (unchanged) |

**The consultant** (LinkedIn, goal `leads`):

| Logged | Next change |
|---|---|
| Clicks 12, bookings 0 | `check_path`: "12 people clicked and nobody booked." Keep: Your post. Change: Check your booking page on a phone. |
| Inquiries 3, bookings 0 | `check_path`: "3 inquiries came in and nobody booked." Change: Check your reply to people who ask. |
| Inquiries 3, bookings 1 | `repeat_with_one_change`: "It brought in 3 inquiries and 1 booking." Keep: What worked in this post. |
| Inquiries 2, bookings not counted | `repeat_with_one_change`: "It brought in 2 inquiries." (unchanged) |
| Clicks 0, inquiries 0, bookings 0, reach not counted | `measure_next_time`: "Nobody clicked, nobody sent an inquiry and nobody booked, but we don't know how many people saw it." Change: Count how many people see your next post. |

**The author** (newsletter):

| Logged | Next change |
|---|---|
| Goal `subscribers`: reach 0, clicks 0, signups 0 | `repeat_with_one_change`: nobody saw it, as above. |
| Goal `subscribers`: clicks 0, signups 0, reach not counted | `measure_next_time`: "Nobody clicked and nobody signed up, but we don't know how many people saw it." Change: Count how many people see your next post. |
| Goal `subscribers`: clicks 18, signups 0, bookings 0 | `check_path`: "18 people clicked and nobody signed up." Bookings don't decide for subscribers. |
| Goal `readers`: reach 0, clicks 3 | `measure_next_time`: "3 people clicked, but we don't have a number for your goal yet." |

## Tests

Environment for every run: `DEMO_MODE=true`, `NO_PROXY=127.0.0.1,localhost`,
`PYTHONDONTWRITEBYTECODE=1`, `/Users/nav/meta-smb-gtm/.venv/bin/python -m pytest -q -p
no:cacheprovider`. Browser tests start their own `127.0.0.1` server.

**New:** `tests/test_next_change_rules.py`, 13 tests (34 cases):
- nobody saw it, for each of the three sellers;
- zeros without a reach;
- "I don't know" and no result;
- a count above 0 beside reach 0;
- legacy rows;
- the step where people stopped;
- a booking repeats what worked;
- unmeasured bookings;
- bookings only for leads;
- nobody booked alone;
- the one review window on all eight channels;
- the copy rules;
- `GET /api/v1/campaigns` deriving both new rules on every read without a save.

**Updated** (`tests/test_typed_results.py`, two tests whose expectations the brief changes):
- `test_the_goal_decides_which_count_is_read`: leads with 2 bookings now repeats ("It brought
  in 2 bookings.").
- `test_why_states_only_measured_numbers`:
  - the reach 0 case moved to the new file as "nobody saw it";
  - clicks counted as 0 now asks for reach.

| Command | Result |
|---|---|
| `tests/test_next_change_rules.py tests/test_typed_results.py tests/test_campaigns.py tests/test_campaign_review_fixes.py` | 140 passed |
| Related server suites (the four above plus `test_campaign_posts.py`, `test_outcomes_server.py`, `test_weekly_plan_email.py`, `test_cohort_report.py`, `test_creator_test_report.py`, `test_research_quality_check.py`, `test_lifecycle_email.py`) | 387 passed |
| `tests/test_typed_results_ui_e2e.py` (mentions `next_change`; cards and Home at 375 and 1440 px) | 4 passed |
| `tests/test_home_campaign_e2e.py tests/test_campaign_workspace_e2e.py tests/test_research_to_result_e2e.py tests/test_campaign_posts_e2e.py` | 9 passed |
| `ruff check` and `ruff format --check` on the three touched Python files | passed |

No tracked screenshot changed. The full gate (`make check`) was not run here: the coordinator
runs it on the merged candidate.

## Mutation checks: 12 of 12 caught

Script: `/Users/nav/muse-worktrees/.coordinator/mutations/next_change_rules_mutations.py`.
Log: `/Users/nav/muse-worktrees/.coordinator/logs/next_change_rules_mutations.log`.

How it runs:
- Each mutation replaces one exact snippet in `src/services/campaigns.py` and runs one focused
  test.
- The file is restored from an in-memory copy (never `git checkout`), and each run gets an
  empty `PYTHONPYCACHEPREFIX`.
- At the end, the file matched the original byte for byte.

| # | Mutation | Test that failed |
|---|---|---|
| NC-M1 | An unmeasured reach read as 0 | `test_zeros_without_a_reach_never_mean_nobody_saw_it` (3 cases) |
| NC-M2 | A count above 0 ignored, so a reach of 0 alone decides | `test_a_count_above_zero_means_someone_saw_it` |
| NC-M3 | A legacy 0 read as measured | `test_legacy_results_keep_their_treatment` |
| NC-M4 | Unmeasured bookings read as 0 | `test_unmeasured_bookings_change_nothing` |
| NC-M5 | The reply and the booking page swapped | `test_nobody_booked_checks_the_step_where_people_stopped` (5 cases) |
| NC-M6 | Bookings decide for every goal | `test_bookings_decide_only_for_leads` |
| NC-M7 | A booking above 0 never repeats | `test_a_booking_repeats_what_worked` (4 cases) |
| NC-M8 | Nobody saw it changes the opening | `test_nobody_saw_it_keeps_the_words_and_changes_where_or_when` (3 cases) |
| NC-M9 | A reach of 0 beside a count above 0 kept | `test_a_count_above_zero_means_someone_saw_it` |
| NC-M10 | An unsourced window (Pinterest gets 7 days) | `test_every_channel_keeps_the_one_review_window` (pinterest) |
| NC-M11 | Zeros without a reach ask for the goal's count | `test_zeros_without_a_reach_never_mean_nobody_saw_it` (3 cases) |
| NC-M12 | A measured 0 bookings left out of the why | `test_nobody_booked_alone_decides_nothing` (3 cases) |

## Open

- **No form sends bookings yet.** The server rules are ready, but no result reaches them today.
  - In typed mode, Results (`progress.html`) asks for the goal's count plus optional reach,
    clicks and revenue.
  - The legacy form's "Orders / bookings" and the typed fallback "How many orders or bookings?"
    both save `orders`.
  - A consultant needs a bookings question after "How many people asked about working with
    you?". That belongs to the Results page work.
- **Legacy bookings sit in `orders`.** A consultant's legacy "Orders / bookings" number is
  stored as `orders`, which leads don't read. The brief keeps legacy treatment as it was.
- **Too early.** A reported reach of 0 decides at once, even inside the review window, like
  every reported result. The growth plan allows either waiting for the window or trying
  another placement. If Nav prefers `wait` when reach 0 is logged inside the window, it is a
  small change here.
- **Pinterest.** The growth plan's artist row says "With little reach, test a use-specific
  title and allow more time". A pin's title is part of how people find it, so on Pinterest
  low reach may come from the words. The brief's rule keeps the words. Worth Nav's call.
- **Where to post next.** "Where or when you post it" names no place. A campaign's saved places
  have `eligibility: unknown` until the seller says otherwise, and a link is not permission
  (contract, Destination), so we don't suggest one yet.
- **`measure_next_time` with clicks missing.** When the goal was counted and clicks were not
  ("Nobody ordered, but we don't know how many clicked."), `change` still names the goal's
  count. Only the reach case changed here. Naming the missing number in every case is a small
  follow-up.
- **The windows themselves.** 3 and 7 days are a product decision from the Dec 22 brief, not a
  measured or cited window.
- **The growth plan is not on this base.** It lives on `codex/muse-growth-loop-dec22`.
