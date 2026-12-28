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
- **Every Muse run also checks the memory (Nav, Dec 28: "muse should also evaluate on each run
  whether there is new context to incorporate").** No extra call:
  - every run a seller already makes gets the memory in its prompt, so its output is shaped by
    it. That covers setup's two calls, a competitor analysis, finding similar businesses, a live
    post or plan in Create, and the profile summary;
  - the run returns an optional `memory_updates` block: new learnings, each pointing only at ids
    in that run's own input or output;
  - `growth_memory.merge` checks them and merges them. A bad update is dropped and never fails
    the run's own result;
  - one shared helper (`src/services/growth_memory.py`: `memory_context`, `MEMORY_UPDATES`,
    `merge`) is adopted run by run: setup's Call 2 first, then the competitor analysis and
    Create's live runs;
  - **cost:** about 500 more input tokens and 300 more output tokens per run, roughly $0.002.
- **Paid subscribers: a refresh with each weekly or biweekly check (Nav, Dec 28: "for paid
  subscribers it should run with the weekly/biweekly checks and scans and update learnings and
  new hook concepts to test"):**
  - **When:** right after the account's scheduled watched-site checks finish, on the seller's own
    weekly or biweekly schedule (weekly by default). Skipped with no call when there's nothing
    new: no new result, post or site change since the last version.
  - **Input:** the previous memory plus only the new evidence: results, posts with their
    rewrites and skips, and the checks' new pages, removed pages and price changes.
  - **Output:**
    - learnings to add, update or retire, each with a reason;
    - **new hook concepts to test:** 2 to 4 per active campaign, each with an angle, a line, the
      reason and the evidence (often a competitor change). They're checked by
      `post_suggestions.validate`, stored as suggestions marked `experiment`, and used by the
      next drafts. Their results come back by angle, so each test feeds the next learning;
    - the updated next experiments.
  - **Limits:**
    - paid plans only;
    - output capped at 2,000 tokens;
    - reserved and settled through the usage meter, inside the plan's spend cap.

    About $0.01 to $0.02 per refresh, so roughly $0.06 a month weekly or $0.03 biweekly per seller.
  - **Depends on:** the scheduled checks running for paid accounts. That means
    `WATCHLIST_AUTO_CHECK_ENABLED`, which is off, and `watchlist_checks.sql`, which isn't applied.
    Both need Nav's OK. The refresh ships behind its own flag, `GROWTH_MEMORY_LIVE`, also off.
- **Free accounts:** the memory is written at setup and checked on each run they use. There's no
  scheduled refresh.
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

### Voice: write the way each seller writes (Nav, Dec 28)

Nav: "similar to the humanizer repo we want to also adapt the voice we use to write per each
user's tone and existing requirements and let them modify this and weigh that into our own
understanding of suggestions for each".

- **What exists:** `VoiceProfile` (`src/models/voice.py`), read from the seller's pages
  (`build_voice_profile`) and adjusted through `src/api/voice.py`. It holds:
  - sentence length, formality, emojis, hashtags;
  - `recurring_words`, `words_to_avoid`, `phrases_to_avoid`;
  - `preferred_cta_style`, `caption_length`, `sample_lines` and "Sounds like you?" adjustments.

  Around it sit the humanizer rules in `src/utils/humanizer.py` (banned AI words, inflated claims,
  em dashes, rule of three) and the four brand tones. Home's ideas, the daily brief and the digest
  use it. Setup's posts and suggestions, campaign drafts and the planned refreshes don't.
- **The voice guide is that profile, made editable and used everywhere:**
  - **New fields:**
    - `rules`: up to 10 short lines in the seller's words, such as "Say clients, not customers"
      or "No exclamation marks";
    - `sign_off`;
    - the brand tone.

    Each item records where it came from: `read` from their pages, `seller`, or `learned` and
    then confirmed by the seller.
  - **Seller control:** Profile gets "Your voice". It covers tone, formality, emojis and hashtags
    on or off, caption length, words to use and avoid, rules and example lines, all in plain
    words. The seller's edits always win over what we read or learned.
    - **Rule:** the profile has its own route, so `PUT /api/v1/account/workspace` keeps it as
      stored, like the other server-written keys.
- **Every place we write applies it:**
  - every Muse prompt gets the voice guide, through `memory_context`: setup's calls, every run
    and the paid refresh;
  - every generated line passes a deterministic voice check before it's saved:
    - the humanizer's banned AI words and inflated claims;
    - the seller's words and phrases to avoid;
    - their emoji, hashtag and length choices;
    - their rules, where a rule is mechanical, such as a word swap or "no exclamation marks";
  - a line that breaks an avoid-list item or a rule is dropped. Mechanical fixes such as a word
    swap or removing an em dash are applied, then checked again.
- **Weighed into suggestions:**
  - each suggestion gets a voice-fit score: their vocabulary, sentence length near their
    average, formality, and no avoid-list words;
  - the score and the growth memory's angle score together pick which suggestion a draft uses
    when there's more than one, such as a refresh's 2 to 4 new hook concepts.
- **Built on over time:**
  - when a seller makes the same edit three times (for example "customers" to "clients"), we
    offer it as a rule: "Use 'clients' from now on?" A yes makes it `learned`. A no is
    remembered, so we don't ask again;
  - "Sounds like you?" moves from Home's ideas onto drafts and suggestions. Answers are saved as
    `voice` learnings with the draft as evidence;
  - lines a seller rewrote and posted become example lines (their own words, in their
    workspace).
- **Phases:**
  - **P0:** the existing `words_to_avoid`, `phrases_to_avoid` and the humanizer lists go into
    `post_suggestions.validate` and campaign drafts, and the voice guide goes into Call 2's
    prompt.
  - **P1:**
    - Profile's "Your voice" editor;
    - rules and the sign-off;
    - voice-fit ranking;
    - learning from repeated edits;
    - "Sounds like you?" on drafts.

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
| P1 | Growth memory seeded in setup's Call 2; `growth_memory.py` (context, updates, merge, validator); Profile's "What we've learned" | None beyond setup's 2 calls | Claude (service), agy (Profile) |
| P1 | Every Muse run checks the memory: the competitor analysis, finding similar businesses, Create's live runs, the profile summary | About $0.002 more per run | Claude |
| P2 | Paid refresh with the weekly or biweekly checks: learnings, `market_trend` from site changes, new hook concepts to test, behind `GROWTH_MEMORY_LIVE` | ~$0.01 to $0.02 per refresh; needs the checks on (SQL and flag, Nav's OK) | Claude, Codex (check scheduling, email section) |
| P3 | Cross-seller priors, after 50 sellers return in week 2 | n/a | Later |

Each phase ships behind the existing gate, audits, contracts, mutation checks and preview check.
The live switch is Nav's.

## Decisions

1. **Refresh policy (Nav, Dec 28):**
   - the memory is written at setup;
   - every Muse run checks for new context to add;
   - paid subscribers get a refresh with each weekly or biweekly check, which updates the
     learnings and adds new hook concepts to test.

   Free accounts get no scheduled refresh. One refresh after a free seller's first result stays
   an option if Nav wants it.
2. **Show the memory to the seller and let them correct it.** Taken as the default (Nav didn't
   object): Profile's "What we've learned", with evidence and "Not true".
3. **Plan v2's hold on the auto-research engine and context network.** Default: build this lean
   version now (per-seller memory, the operator report). Learning across sellers stays on hold
   until 50 sellers return in week 2.
