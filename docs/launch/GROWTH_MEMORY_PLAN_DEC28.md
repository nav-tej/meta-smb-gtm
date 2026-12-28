# Growth memory: each seller's context, summarized and built on over time (Dec 28)

## Why (Nav, Dec 28)

- "make sure we are tracking the context for each user to build their profiles so each subsequent
  recommendation is curated by that personalized context and what we track in aggregate for what
  works or doesn't ie for competitor hooks"
- "hooks and other context should be summarized using muse and stored as memory for each user's
  goals and objectives and built upon over time and as new trends surface additional learnings"

## What we have today (checked on `5418ad8`)

- **Per seller, stored:**
  - profile entries with sources, and the seller's "Looks right / Edit / Remove" on each
    (`preferences.memory_entries`);
  - setup research: offer, buyer searches, audiences, similar businesses, and now their
    `example_lines`;
  - checked post suggestions with `inspired_by` (`document.post_suggestions`);
  - campaigns and campaign posts with lineage (`cell_id`, `structure_id`, `playbook_version`,
    `model_id`) and, since Dec 27, `hook_source`, `caption_source` and `suggestion_ids`;
  - typed results linked to posts by `post_id`;
  - weekly checks of watched sites: new pages, removed pages and price changes
    (`preferences.competitor_checks`).
- **What learns from it:** only channel history. Results per channel over 28 days drive "repeat
  what worked" and the "what to change next" advice (`src/services/channel_learning.py`,
  `posted_change`).
- **What doesn't:**
  - The next draft's angle is plain rotation: first unused structure, then the least recently
    used (`create_post`). A result, a heavy rewrite or a skip changes nothing about it.
  - How much the seller rewrote a draft is computed in the browser and sent to analytics only.
    The post keeps the seller's final words, but not ours.
  - Skips carry no reason.
  - No report adds up results by angle, by where the words came from, or by competitor pattern.
    Analytics events carry page, workspace, platform and `from_move` only.

## The design

Three layers. The first two are deterministic and cost nothing; the third is the Muse summary.

### 1. Signals: what happened (deterministic, stored on the records)

- **Each campaign post:**
  - keeps `generated` (our opening line, words and call to action as first written), which is
    never edited;
  - on "I posted this", the server stores `edited_share` (0 to 1, ours versus the posted words)
    and `posted_at`;
  - on skip, `skipped_at` and one optional reason: `not_my_voice`, `not_true`,
    `wrong_audience`, `no_time` or `other`;
  - carries `angle`, one label from the angle list below, set when it's made.
- **Results:** as today, typed and linked by `post_id`.
- **Competitor lines:** `example_lines` from setup, and the titles of new pages found by weekly
  checks, each with `first_seen`, its source and an `angle` label. Kept per seller, untrusted, and
  never shown as the seller's own words.
- **Seller corrections:** profile card edits, dismissals and confirmed voice traits, as today.
- **Starter posts keep their rule:** their words never leave the browser. Only an `edited_share`
  number may be sent with "I posted this".

**Angle list (shared by posts, suggestions and competitor lines):** `question`,
`belief_vs_reality`, `client_problem`, `behind_the_making`, `scene_or_use`, `gift_idea`,
`detail_or_spec`, `story_or_why`, `seasonal_or_new`, `proof_or_result`, `excerpt`, `offer_or_cta`.
The playbook structures map onto these labels, which lets results be compared across cells.

### 2. Personal curation (deterministic, the seller's own data only)

- **Choosing the next angle:** each structure in the campaign's cell gets a score from this
  seller's own posts:
  - a posted post on that structure whose result answered the goal with a count above 0: prefer
    it again;
  - a skip for `not_my_voice` or `not_true`, or two posts rewritten more than 60%: deprioritize;
  - structures not yet tried come first until each has been tried once;
  - never the same structure twice in a row while another is left.
- **Create says why,** in one line under "Where this draft came from". For example: "We picked
  this angle because your last belief-vs-reality post brought 2 inquiries." With no history: "A
  new angle to try."
- **Voice:** an opening line the seller rewrote and then posted becomes voice evidence for later
  suggestions. It's the seller's own words, kept in their workspace.
- **Rule:** one result is an early sign, never a winner. Confidence comes from counts on the
  server, not from the model: 1 post is `early`, 2 to 3 agreeing posts are `repeated`, 4 or more
  are `strong`.

### 3. Growth memory: the Muse summary, built on over time

- **Where:** `document.growth_memory`, a new protected key, written only by its own service and
  route. `PUT /api/v1/account/workspace` keeps it as stored. It is deleted with the workspace.
- **Shape:**
  - `objective`: the seller's goal in their words, from the setup goal and the goal they typed;
  - `learnings`: each has
    - `id`;
    - `kind` (`works`, `doesnt_work`, `audience`, `voice`, `competitor_pattern`, `market_trend`
      or `open_question`);
    - `text`, one plain line;
    - `evidence`: ids of posts, results, research items, competitor lines or seller entries,
      each checked to exist;
    - `confidence`, computed by the server;
    - `status`: `active`, `retired` or `seller_dismissed`;
    - `first_seen` and `last_confirmed`;
  - `next_experiments`: one to three, each with an angle, a reason and evidence;
  - `history`: the last 5 versions' summaries.
- **Seed, with no extra call:** setup's Call 2 also returns the first memory:
  - the objective;
  - competitor patterns (the angles similar businesses lead with);
  - the three first posts framed as the first experiments.

  This stays inside the 2-call, $0.25 setup cap.
- **Refresh, a paid call behind `GROWTH_MEMORY_LIVE` (off):**
  - **When:** there's new evidence since the last version (a result, two new posts, or a weekly
    check that found changes on a watched site), at most once a week per seller, plus once right
    after the first result.
  - **Input:** the previous memory plus only the new evidence.
  - **Output:**
    - learnings to add, update or retire, each with a reason;
    - updated experiments;
    - fresh suggestions for the active campaign. These go through `post_suggestions.validate`
      and replace the used ones.
  - **Limits:** output capped at 2,000 tokens. Reserved and settled through the usage meter like
    setup calls, inside the account's spend cap. Skipped with no call when nothing is new.
  - **Cost:** about $0.01 to $0.02 per refresh.
- **Validation (never trust the model):**
  - a learning whose evidence ids don't exist is dropped;
  - so is one with a number that doesn't match a stored result, or a claim of a result the
    seller didn't log;
  - competitor text stays in an escaped, untrusted block;
  - a `market_trend` must cite a competitor line or a check change;
  - a learning the seller dismissed comes back only with new evidence.
- **Where it shows:**
  - Profile gets "What we've learned": each learning with its evidence, plus "Not true", which
    dismisses it, and an editable objective;
  - Create's "why this angle";
  - Home's This week, which shows the next experiment;
  - the weekly email, once email is on.
- **What it steers:**
  - the next angle (layer 2 reads the active learnings);
  - suggestion refreshes;
  - the next experiment.

### Across sellers: what works (counts only, operator-only)

- **Data:** per post: kind, channel, goal, cell, structure, `angle`, `hook_source`, the angles
  of the suggestion and of the competitor lines it drew on, `edited_share` in buckets, posted or
  skipped (with reason), and result present or positive. Never words, never a seller id in the
  output.
- **Report:** extend `scripts/cohort_report.py` with "what works" tables:
  - by angle, by channel and by kind of seller;
  - by where the words came from (saved fact, suggestion, prompt);
  - by competitor angle.

  It shows posting rate, median rewrite, skip reasons and result rate, hiding any group under 5
  posts.
- **Analytics:** `post_copied`, `post_marked_posted` and `post_skipped` also carry `angle`,
  `hook_source`, `cell_id` and `structure_id` (labels only).
- **Market trends across sellers** (which angles similar businesses lean into, by niche, over
  time) come from the competitor-line labels. They're report-only for now.
- **Rule (plan v2):** nothing changes the playbook automatically until at least 50 sellers come
  back in week 2. The report informs reviewed playbook changes.

## Phases

| Phase | What | Cost | Who |
|---|---|---|---|
| P0 | Signals: `generated`, server `edited_share`, skip reasons, `angle` labels on posts and suggestions, competitor lines with dates and labels. The "what works" report and analytics labels | None | Codex (server, report), agy (skip chips) |
| P0 | Personal curation: angle scoring from the seller's own posts, and Create's "why this angle" line | None | Claude (rules), agy (UI) |
| P1 | Growth memory seed in setup's Call 2, its validator and storage, Profile's "What we've learned" | None beyond setup's 2 calls | Claude (service), agy (Profile) |
| P1 | Memory refresh behind `GROWTH_MEMORY_LIVE`, with suggestion refresh | ~$0.01 to $0.02 per refresh, off until Nav's OK | Claude |
| P2 | Weekly-check changes turned into `market_trend` learnings; the weekly email section | Within the refresh | Claude, Codex (email) |
| P3 | Cross-seller priors, after 50 sellers return in week 2 | n/a | Later |

Each phase ships behind the existing gate, audits, contracts, mutation checks and preview check.
The live switch is Nav's.

## Decisions for Nav

1. **Refresh policy.** Recommended: free accounts get the seed (inside setup's calls) plus one
   refresh after their first result. Paid accounts get a weekly refresh when there's new
   evidence, about $0.06 a month each, inside the spend cap.
2. **Show the memory to the seller and let them correct it.** Recommended yes: Profile's "What
   we've learned", with evidence and "Not true".
3. **Plan v2 put the auto-research engine and the context network on hold.** This is a lean
   version: per-seller memory and an operator report, with no shared network and no automatic
   playbook changes. Recommended: build P0 and P1 now and keep cross-seller learning on hold.
