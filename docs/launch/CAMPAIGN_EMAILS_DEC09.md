# Claude: the test emails follow the seller's campaign (Dec 9 to 10)

Report for `docs/launch/codex-campaign-emails-dec09.md`, taken by a Claude subagent.
- **Branch:** `claude/campaign-emails-dec09`, one PR into `claude/ux-gap-ad-loop-nov17`.
- **Base:** started on `b9d46d7` (has PR #39). Merged the integration tip twice before the final
  checks: `64aef06` (the PR #44 campaign review fixes), then `df910af` (the PR #45 event audit).
- **Not done here:** no hosted SQL, env, flag, Vercel or Supabase change, no live AI call and no
  email. `LIFECYCLE_EMAIL_ENABLED` stays off by default and the routes still answer 404 when off.
- **Read-only:** `src/services/campaigns.py` and `src/models/campaigns.py` are unchanged. The
  emails call `campaigns.view`, `campaigns.campaigns`, `campaigns.first_posts` and
  `campaigns.research`.

## What changed

### 1. The week-2 pack and the Monday plan email (`src/services/weekly_plan_email.py`)

- **With an active campaign, the Post row follows its next action** from `campaigns.view`:
  "Your campaign: <audience> on <channel>", then the action's own words and link.
  - finish post N, or add a photo: the draft's hook, caption and call to action follow, with
    "Open in Create" (`/today?from=setup&post=<id>`);
  - log how post N did: the post's hook, with "Log how it did" (the campaign's `/progress` link);
  - write the next post, or the first one: "Open in Create" (`/today?from=campaign&campaign=<id>`);
  - the audience left the research: "Review your research" (`/profile#competitors`).
- **Which campaign:** the first active one in stored order. One that only asks for a review goes
  after the ones with a post to finish or log. Paused and archived campaigns propose nothing.
- **The Result row's link names the post** for the first posted draft that still has no result:
  `/progress?title=…&channel=…&post=…&campaign=…`, the same link the campaign card gives.
  - It looks at the active campaigns in the same order.
  - `campaigns.view` finishes a waiting draft before it logs an earlier one, so it is asked again
    over a copy of the document that holds only the posted drafts. That keeps one source for the
    link (title cap, channel, ids) whichever way drafts are linked (by id or, since PR #44, by
    audience on read).
  - When no posted draft is waiting for a result, the link stays `/progress`.
- **No active campaign** (none, paused, archived or malformed): the four rows are exactly
  today's. A test compares them.
- Changed and Move rows are untouched in every case.

### 2. The Day-3 check-in (`src/services/lifecycle_email.py`, `src/api/lifecycle_email.py`)

- **The links name the post the email shows.** Every answer link signs, next to `user_id`,
  `kind`, `answer` and `expires`:
  - `post_id`: the first post's id, only in the shape every link accepts (`campaigns.SAFE_ID`,
    `^[A-Za-z0-9_.:-]{1,120}$`; a test keeps the two patterns equal);
  - `title_hash`: the first 16 hex characters of the SHA-256 of the words the email showed (the
    post's title, else its hook).
- **Why the hash (Claude's review note):** setup's "Run again" can save a different post under the
  same draft id. An answer marks the post only while its id and its words still match what the
  email showed. On a mismatch nothing is marked.
- **The token stays strict.** The two fields come together or not at all, only on Day-3 answers
  (never on unsubscribe or the week-2 kind), with exact formats. A link sent before this carries
  neither, keeps its original canonical bytes, still verifies and marks nothing.
- **"Posted" and "Edited and posted"** (an explicit POST only):
  1. save the answer as before (`muse_lifecycle_answer`);
  2. then mark the named first post `posted: true`, `posted_at` = the answer's time, if it isn't
     already posted.
- **How it saves:** a compare-and-set save of the link owner's workspace, the rule of
  `POST /setup/posts/{id}/posted`:
  - `accounts.load_workspace`, then `accounts.save_workspace` with the version read and
    `expected_owner` = the token's user;
  - a lost race (409) gets one fresh read and one more try; an older version is never written
    over, and a second 409 is a plain 503;
  - only that one post changes, and the rest of the document (outcomes, campaigns) is kept as
    read;
  - no workspace, a sample workspace, a missing post or an already posted one: nothing is saved
    and the version doesn't move.
  - An email link has no browser session, so the owner comes only from the signed token. A
    browser signed in as someone else changes nothing (tested).
- **Never writes:** "Skipped", any GET (the landing page still only renders the form), a second
  answer (`posted_at` never moves), an old link without a post.
- **The saved page** says "Thanks. Your answer is saved." and adds "We marked your post as
  posted." only when it did.
- **Storage trouble after the answer is saved** shows the plain "unavailable" page. Trying the
  link again is safe: the answer is overwritten as before and the post is marked once.

### 3. The scorecard (`scripts/creator_test_report.py`)

- The three rules were already in the code. This states them in comments and pins them in tests:
  - a result with a `post_id` counts as week-2 engagement when its `created_at` is in week 2
    (one without a `post_id` still counts, as the approved bar always did; a typed `date` alone
    does not);
  - a "Posted" or "Edited and posted" answer given in week 1 counts as published in week 1, and
    never stands in for the edit share;
  - unknown stays NOT YET ("Skipped" proves nothing either way).
- **With the new marking:** the post a Day-3 answer marks carries the answer's time. An answer on
  day 8 (and the post it marked) leaves week 1 unknown; one in week 1 counts once; without the
  private answers table, the marked post alone is the evidence.
- **Kept on purpose:** the efficacy review asks to keep the approved bars' definitions, so no
  stricter post-only companion column was added here.

### 4. The previews (`scripts/lifecycle_dry_run.py`)

- The dry run also renders the three campaign fixtures as `campaign-art`, `campaign-consultant`
  and `campaign-author`, read in place from `tests/fixtures/campaigns/` (never copied).
- `python scripts/lifecycle_dry_run.py --output outputs/lifecycle-preview` writes 35 files
  offline: no settings, network or email (`tests/test_lifecycle_dry_run.py`).

## Before and after: the week-2 pack for the three fixtures

Changed and Move are the same before and after; only Post and Result change. The links use the
preview's `https://lifecycle-preview.invalid`.

### Art (Saffron Clay Studio, Pinterest)

Before:

```
Post
Why speckles happen

Iron in the clay comes through the glaze.

See the glaze up close.
Open in Create: /today?from=setup&post=art-post-2

Result
Last logged: Speckled stoneware mug · 2026-12-04 · 1 orders · 6 clicks
Log a result: /progress
```

After:

```
Post
Your campaign: Gift buyers for coffee lovers on Pinterest
Add a photo to post 2

Why speckles happen

Iron in the clay comes through the glaze.

See the glaze up close.
Open in Create: /today?from=setup&post=art-post-2

Result
Last logged: Speckled stoneware mug · 2026-12-04 · 1 orders · 6 clicks
Log a result: /progress
```

Post 1 is posted and logged, so no post is waiting for a result and the link stays `/progress`.

### Consultant (Northside Advice, LinkedIn)

Before:

```
Post
Open Create to draft your next post.
Open in Create: /today

Result
Last logged: GTM audit · 2026-12-04 · 1 orders · 3 clicks
Log a result: /progress
```

After:

```
Post
Your campaign: Seed-stage founders on LinkedIn
Log how post 3 did

The CRM field nobody fills in
Log how it did: /progress?title=GTM+audit&channel=linkedin&post=svc-post-3&campaign=cmp_b1c2d3e4f5a6

Result
Last logged: GTM audit · 2026-12-04 · 1 orders · 3 clicks
Log a result: /progress?title=GTM+audit&channel=linkedin&post=svc-post-3&campaign=cmp_b1c2d3e4f5a6
```

All three posts are posted. Before, the pack told this seller to draft something new while post
3 still had no result.

### Author (River Books, newsletter)

Before:

```
Post
Chapter one opens in a storm

A personal note to readers.

Read the first chapter on my website.
Open in Create: /today?from=setup&post=book-post-1

Result
No results logged yet. Log a result after you post.
Log a result: /progress
```

After:

```
Post
Your campaign: Cozy mystery readers on your newsletter
Finish post 1 of 3

Chapter one opens in a storm

A personal note to readers.

Read the first chapter on my website.
Open in Create: /today?from=setup&post=book-post-1

Result
No results logged yet. Log a result after you post.
Log a result: /progress
```

The author's second active campaign ("Thriller readers") lost its audience. It only asks for a
review, so the campaign with a post to finish leads.

### The Day-3 check-in (art fixture)

```
Did you post your first post?

The mug for slow mornings

Posted: /api/v1/checkin?t=…
Edited and posted: /api/v1/checkin?t=…
Skipped: /api/v1/checkin?t=…
```

Each `t` carries `post_id: art-post-1` and the hash of "The mug for slow mornings" (checked in
`tests/test_lifecycle_dry_run.py` for all three fixtures).

## Checks

All offline, with `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= YOUTUBE_API_KEY=`.

- **Lint:** `ruff check .` passed; `ruff format --check .` 558 files formatted.
- **Related tests** on the final tree: 406 passed, 2 skipped (the PGlite SQL tests, which need
  `BILLING_PGLITE_DIR`):
  - `tests/test_lifecycle_email.py`, `tests/test_lifecycle_routes.py`,
    `tests/test_lifecycle_dry_run.py`, `tests/test_lifecycle_emails_sql.py`;
  - `tests/test_weekly_plan_email.py`, `tests/test_creator_test_report.py`;
  - `tests/test_campaigns.py`, `tests/test_campaign_review_fixes.py`,
    `tests/test_market_and_destinations.py`, `tests/test_outcomes_server.py`;
  - `tests/test_release_check.py`, `tests/test_no_secrets_committed.py`,
    `tests/test_seller_copy_we.py`, `tests/test_plain_server_errors.py`,
    `tests/test_analytics.py`.
- **Previews:** the dry run rendered 35 files; no email sent.
- **Left to the coordinator** (the Mac's CPU is shared; the coordinator's instruction): the full
  gate, both launch audits and the 8 Node contracts.
- **Pre-push credential scan:** nothing blocked. Four MEDIUM warnings, all false positives: the
  word "token" in a docstring and two `token = ...` lines, and the far-future `expires` value the
  existing tests already use.

## Mutations

Committed first. Each was applied to a clean tree on `d04d558` (after the PR #44 merge), failed
the named tests, and was restored with `git checkout -- <file>`; the tree was clean after each.
The PR #45 merge after them touched none of the mutated files.

| # | Mutation | Tests that failed |
|---|---|---|
| 1 | The GET check-in saves the answer (and marks the post) | `test_get_never_marks_the_post_and_post_does`, `test_get_never_answers` |
| 2 | "Skipped" marks the post posted | `test_skipped_and_the_landing_page_never_touch_the_workspace`, `test_skipped_answer_saves_without_marking` |
| 3 | The week-2 pack ignores an active campaign | 12: every `test_post_row_follows_the_campaigns_next_action` case, the Result link, the review order, the three fixtures, `test_offline_previews` |
| 4a | A token for one owner, relabelled with another owner's id, is accepted (signature not checked) | `test_token_for_one_owner_never_marks_another_owners_post`, plus the existing changed-field token tests |
| 4b | The answer marks the post in whichever account is signed in on that browser | `test_link_marks_its_owner_even_in_another_accounts_browser` (and, incidentally, `test_get_never_answers`) |
| 5 | The title hash isn't checked, so a rerun's new post under the same id is marked | `test_rerun_that_reuses_the_id_marks_nothing`, `test_posted_document_changes_only_that_post` |
| 6 | An already posted post is marked again (a second answer moves `posted_at`) | both `test_posted_answer_marks_the_named_post_once` cases, `test_post_marked_elsewhere_keeps_its_time` |
| 7 | After a lost race the retry saves the stale document at the new version | `test_a_save_that_wins_the_race_is_kept` |

Mutations 1 to 4 are the brief's; 5 is the title-hash check Claude asked for; 6 and 7 guard the
brief's "never moves `posted_at`" and compare-and-set rules.

## Choices and open questions

- **Closed Dec 22:** [part 2 report](CODEX_CAMPAIGN_EMAILS_2_DEC22.md) names a newer posted
  setup post in the Result link when there is no active campaign. Originally, without one, the
  Result link stays `/progress`, even when a setup post was posted after the newest result. Home
  already names that post in its own log link, so the email could too; that needs Claude's call.
- **The Result link names only a posted post without a result.** For the art and author fixtures
  nothing is waiting, so the link stays `/progress`. It never names a post the seller hasn't
  posted yet.
- **Closed Dec 22:** Day-3 now names the first draft of the first active campaign with drafts;
  without one it keeps `first_posts[0]`. See the [part 2 report](CODEX_CAMPAIGN_EMAILS_2_DEC22.md).
- **The title hash is plain SHA-256** (16 hex). The token's HMAC protects it, and the email shows
  the same words in clear text, so a keyed hash would hide nothing more.
- **The email link's owner** is passed to `accounts.load_workspace` and `save_workspace` as an
  `AccountSession` with no token (an email link has no browser session; both read only
  `user_id`). If `save_workspace` ever needs the session's token, this path will fail loudly,
  never fall back to another account.
- **Closed Dec 22:** `campaigns.log_link(campaign, document)` replaces the posted-only copy and
  reads `past_posts`. See the [part 2 report](CODEX_CAMPAIGN_EMAILS_2_DEC22.md).
- **Closed Dec 22:** the Result row now says "1 order" and "1 click". See the
  [part 2 report](CODEX_CAMPAIGN_EMAILS_2_DEC22.md).
- **Per-run setup draft ids** (open before `RESEARCH_RUN_LIVE`) would make the title hash a second
  check rather than the only one.
