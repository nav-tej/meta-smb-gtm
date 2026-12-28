# Campaign continuity: the shared contract (Dec 9)

Claude's part 1 of Assignment A in `EXPLEE_UTILITY_SPRINT_DEC09.md` (Codex's packet, which Nav
approved on Dec 9: "just do it"). Antigravity's Assignment B builds its screens against this
contract.

**Status:**
- **Live (PR #39):** campaigns, their next action and result links (A1).
- **Live (PR #41):** Market and destinations (A2).
- **In release PR #65 (`9382e5a`), not released yet:** typed results and the campaign's next
  change (Dec 22). Report: `CLAUDE_TYPED_RESULTS_DEC22.md`.
- **On the night candidate (`claude/rc-night-dec22`), not released yet:** the next change's
  Dec 23 rules (PR #71), draft variety (PR #73) and result guarantees (PR #74).
- **Dec 24 (`claude/server-followups-dec24`):** the next change judges a result by the count its
  seller was asked for, title matching needs a known posting time, and a caption never repeats
  the previous draft. Report: `CLAUDE_SERVER_FOLLOWUPS_DEC24.md`.

## What a campaign is

A campaign is one audience from setup research, one offer and one channel the seller chose to
work on. It keeps the drafts, posting and results that belong to it. It is how a seller who
comes back in week 2 finds where they left off: "Pinterest for gift buyers: post 2 is ready".

It reuses what setup already saves and copies nothing:
- **The audience, offer and similar businesses:** `document.preferences.profile_meta.research`
  (`audiences[]`, `offer`, `buyer_searches[]`, `similar_businesses[]`).
- **The drafts:** `research.first_posts[]`. They already carry `audience_id`, `offer_ref`,
  `channel`, `lineage_tag`, `posted` and `posted_at`.
- **The results:** `document.outcomes[]`.

## Where it lives

`document.campaigns`: a list at the top of the owner's workspace document, next to
`document.outcomes`.
- **It's additive:** an older workspace has no `campaigns`, and nothing is made up for it.
- **Writes go through `save_workspace`** with the expected version and owner, the same 409 rule
  as every other save.
- **No new table, so no SQL.** Account deletion removes it with the workspace row.
- **Bounds:** at most 12 active or paused campaigns and 30 in all (archived included), and 20
  destinations per campaign.

## Records

### Campaign (stored)

| Field | Type | Rule |
|---|---|---|
| `id` | `cmp_` + 12 hex | Server-made. Never taken from the client. |
| `audience_id` | str ≤ 120 | Must name a `research.audiences[].id` when created. |
| `audience_name` | str ≤ 160 | Copied for display. The audience stays the source. |
| `offer_ref` | str ≤ 200 | `research.offer.title` by default, or a profile item's title. |
| `channel` | Create channel id | `instagram`, `facebook`, `x`, `tiktok`, `linkedin`, `email`, `pinterest`, `google_business`. |
| `goal` | setup's goal keys: `sales`, `leads`, `audience`, `readers`, `subscribers`, `sponsors`, `local` | Defaults from `onboarding.goal`, else `audience`. |
| `weekly_minutes` | int 10 to 600 | Defaults to `preferences.access.minutes_per_week`, else 30. |
| `draft_ids` | list ≤ 12 | `research.first_posts[].id` values at create. On every read the campaign also takes any later first post for its audience (setup's posts step can run after the campaign starts). |
| `destinations` | list ≤ 20 | See Destination below. |
| `status` | `active`, `paused`, `archived` | Paused and archived campaigns propose no work. |
| `request_id` | str ≤ 64 | The client's idempotency key. A retried create returns the same campaign. |
| `research_rev` | str ≤ 64 | `research.market_completed_at` when created. |
| `created_at`, `updated_at` | ISO 8601 UTC | Server-set. |

### Destination (stored inside its campaign)

A public place to share the post or take part (a community, an event, a publication or a
marketplace page).
- **A link is not permission:** `eligibility` stays `unknown` until the seller says otherwise.

| Field | Type | Rule |
|---|---|---|
| `id` | `dst_` + 12 hex | Server-made. |
| `url` | http(s), ≤ 500 | A domain name only: credentials, spaces, control characters, IP addresses in any spelling (`127.1`, `0x7f.0.0.1`, IPv6) and local names are refused; an address too long after cleaning is a plain 422. The host is stored in its ASCII (IDNA) form, the path and query percent-encoded, the fragment dropped. Never fetched by the server. |
| `kind` | `community`, `event`, `publication`, `marketplace`, `other` | Requests accept only these. A stored value from a newer release reads as is: show an unknown kind as "Other". |
| `name` | str ≤ 140 | |
| `fit_reason` | str ≤ 240 | Why it fits, in the seller's or research's words. |
| `how_to_take_part` | str ≤ 240 | |
| `eligibility` | `unknown`, `allowed`, `not_allowed` | Defaults to `unknown`. Treat any other stored value as `unknown`. |
| `added_by` | `seller`, `research` | Only `seller` in this release. Automatic discovery comes later. |
| `added_at` | ISO 8601 UTC | |

**Screens:**
- show `name`, `fit_reason` and `how_to_take_part` as text only (never as HTML);
- link only `http(s)` addresses, including Market's page-written research URLs.

The campaigns list has a 1 MB budget inside the 3 MB workspace: past it, adding a place or a
campaign answers 409 "Your campaigns are full."

### Outcome (existing; typed since Dec 22)

An outcome can link a setup or campaign draft by `post_id` and its campaign by `campaign_id`.
An outcome without them still counts toward account totals. The seller must mark a post as
published before it contributes to campaign advice.

**Typed results (Dec 22).** A result says what the seller counted, so "0", "I don't know" and
"Check later" stay apart (`src/models/outcome.py`):

| Field | Type | Rule |
|---|---|---|
| `reach`, `clicks`, `orders` | int ≥ 0 or null | Null means not counted. |
| `revenue` | number ≥ 0 or null | Null means not counted. |
| `signups`, `inquiries`, `bookings` | int ≥ 0 or null | New. Never backfilled with 0, on any row. |
| `measured` | list of the seven count names, or absent | The counts the seller reported, in a fixed order. Absent marks a legacy result. |
| `status` | `reported` (default) or `unknown` | `unknown` is "I don't know": every count stays null and `measured` is `[]`. |
| `legacy` | bool, derived on every read, never stored | True when `measured` is absent. |
| `primary_metric` | `orders`, `signups`, `inquiries` or null | The server saves the question asked at the first log. A client cannot set it. |
| `starter_goal` | `sale`, `book_sales`, `subscribers`, `message`, `reply`, `call` or absent | The server copies this from the owner's saved starter. Only an unlinked typed starter can supply it directly on a result request. A call uses `bookings` and leaves `primary_metric` null. |
| `updated_at`, `first_goal_counted_at` | server timestamps or absent | Last correction and first explicit goal measurement, including zero. The original date and creation time stay fixed. |
| `request_id` | optional retry key | Scoped to the owner. A correction uses a fresh key. |

- **"Check later"** saves nothing. The page keeps it as a reminder only.
- **`POST /api/v1/outcomes`:**
  - With `measured` (or `status`) the request is typed. Exactly the counts it lists are numbers.
    Any other count must be null or left out.
  - `status: unknown` carries no numbers.
  - A refusal is a plain 422: "Add a number for each result you counted.", "Send only the
    numbers you counted.", "Add a number you counted, or choose I don't know." or "A result you
    don't know yet has no numbers."
  - Older clients can still omit both `measured` and `status`. For those requests, a missing classic count is 0, there is no `measured` or `status`, and a
    null number is still refused. A legacy request with `signups`, `inquiries` or `bookings`
    gets 422 "Say which numbers you counted to log signups, inquiries or bookings."
  - The server checks links against the signed-in owner's document. It explains omitted links
    in `link_note`. If losing a link would credit another post by title, the save gets 409.
  - The same key and payload return the saved row with `already_saved: true`, including
    after a later correction. The row reflects the most recent correction. The link warning
    belongs to the specific attempt, even after a setup refresh removes or restores a post.
    The workspace stores warning codes by request ID in `link_warnings` and the API returns
    only the relevant message. Reusing a key with a different payload gets 409.
  - To revise a typed answer, send `previous_result_id` and `previous_updated_at` from
    the saved row. Use `created_at` before the first edit. Both the latest row and its
    original links must match. A device starter uses its own saved result ID and starter
    goal. A new keyed submission for an already answered post or a stale edit gets 409.
    A starter saved to the account is a post: its result is matched by that post's id. A
    device starter has no saved post, so a second keyed submission with the same starter
    goal, title (spacing and case aside) and platform also gets 409 ("This starter already
    has a result. Use Update result on it to change your numbers."). It never matches a
    result linked to a post or campaign, so two different starters never share a result.
    Older clients without keys can still append observations.
  - The edit keeps the ID, title, channel, dates of origin, minutes, original question
    and omitted measurements. The form shows saved notes and extra counts when reopened.
    Numbers can replace an unknown answer. Changing a measured
    answer to unknown gets 422. The summary reads the updated history once.
- **Stored:** unmeasured counts are left out, never stored as 0.
- **Reading a stored result:** a typed result keeps only the counts it lists that hold a number.
  A count it doesn't list is ignored, and a name from a newer writer is skipped, not fatal.
- **Legacy results** keep their old meaning: the four classic numbers, where the form saved a
  blank as 0. Every view marks them `legacy`. A decision (the next change, the reports' goal
  count) uses only their numbers above 0, because a legacy 0 may be a blank.
- **`GET /api/v1/outcomes` and `/summary`:**
  - each outcome carries `measured`, `status` and `legacy`;
  - totals add only reported numbers (legacy results report their four classic ones);
  - `counted` says how many results reported each count, so 0 orders from three results that
    counted orders differs from nobody counting orders;
  - `unknown_results` and `legacy_results` count those rows;
  - `net_roi_usd` is null unless every result reported revenue (Dec 23; an "I don't know"
    result's revenue is unknown too). `counted["revenue"]` of `moves_count`, with
    `total_revenue_usd`, keeps the coverage visible. Legacy rows report their four numbers, so an
    all-legacy history keeps its net.
  - The summary groups linked reports by campaign, channel and question. Its last two
    reported posts per group differ from the campaign card's coverage of posted drafts.

**Result guarantees (Dec 23, PR #74; `CLAUDE_RESULT_GUARANTEES_DEC23.md`):**

| Field | Where | Rule |
|---|---|---|
| `request_id` | POST request; stored; returned by GET | The page's optional retry key: 8 to 64 of `[A-Za-z0-9_-]` (the campaign routes' `REQUEST_ID_PATTERN`), else 422 with `fields: ["request_id"]`. The same key with the same content returns the saved result with `already_saved: true` and writes nothing (no version bump, no second count). The same key with other content gets 409 "This form already saved a different result. Reload the page to log another one." Keys are looked up only in the verified owner's workspace, and a key is never the result's `id`. Without a key, two posts are two results. "Same content" is `request_hash`, a SHA-256 of what the page sent (the links as sent, the date only when the page sent one), stored beside the key and returned by no route. A stored key that isn't valid reads as none. |
| `primary_metric` | stored and returned by GET and POST | The server records the question at the first save. Campaign posts use their original goal or the campaign's goal. A campaign with no post uses its own goal. Setup posts use onboarding, and device starters use their own question. When a goal has no count, the Results page's current question supplies the fallback. Corrections preserve the original question and let sellers edit saved numbers even if their business type has changed. A client cannot override the question. Only `orders`, `signups` and `inquiries` are stored in this field. |
| `link_note` | POST answer only | Why part of a link was left off, in plain words, or null. Notes never ask the seller to log again (a second log would count twice). The cases are below. |
| `already_saved` | POST answer only | True when the POST was a retry of a result already saved: nothing new was written or counted. |
| `summary.channel_history` | `GET /summary`, and the summary in GET and POST answers | A list of `{campaign_id, channel, primary_metric, results_logged, results_reported, latest}`, one row per campaign, channel and count, never across campaigns. Only results with both a post and a campaign id count. `results_logged` counts them; `results_reported` counts those that reported the row's count, a measured 0 included ("I don't know", an unmeasured count and a legacy 0 report nothing). `latest` holds up to two `{post_id, date, value}`, newest first: stored order is logging order, and a post's later report replaces its earlier one unless it didn't count the number. Read-only context for later channel advice. |

The count the Results page asks for (`primary_count`, mirroring `currentGoalSpec` in
`progress.html` as rewritten on `claude/results-ui-parity-dec23`). `goal` and `business_type` are
read trimmed and lowercased; the books check is exact; a value that isn't text counts as unset.

| Saved onboarding | The page asks | Count |
|---|---|---|
| goal `sales` | "How many orders?" ("How many copies sold?" for an author) | `orders` |
| goal `subscribers` | "How many new subscribers?" | `signups` |
| goal `leads` | "How many people asked about working with you?" | `inquiries` |
| any other goal or none, `creator_kind` `books` | "How many copies sold?" | `orders` |
| same, `business_type` `services` (or no known type and `creator_kind` `services`) | the leads question | `inquiries` |
| same, anything else | "How many orders?" | `orders` |

Links on a POST (the Dec 9 and Dec 22 rules, unchanged: a post or campaign id is kept only when
it names the owner's records, a post must be one of the named campaign's, a campaign post needs
its own campaign, and a mismatched pair drops both):

| Case | Saved as | `link_note` |
|---|---|---|
| Stale post | without the post; a known campaign stays | "Saved, but not linked to that post: we couldn't find it in your setup." |
| Unknown campaign | without the campaign; a known setup post stays | "Saved, but not linked to that campaign: we couldn't find it." |
| Both unknown | without both | "Saved, but not linked: we couldn't find that post or campaign in this account." |
| Mismatched pair (setup post) | without both | "Saved, but not linked: that post isn't part of that campaign." |
| Campaign post with another, no or an unknown campaign | without both | "Saved, but not linked: that post is part of another campaign." |
| A dropped post that its title would credit to another post | nothing: 409 "We couldn't tell which post this result is for, so we didn't save it. Open the post from Home or its campaign, then log it." | none |

The retry check runs before the link checks, so a retry of a saved result is answered (with the
same note) even if a new save would now be refused.

Other POST and GET rules (Dec 23):
- **Counts are whole JSON numbers:** `true`, `false`, text and fractions (`2.0` included) are
  422. Revenue may be whole or decimal; text, `true` and non-finite values are 422. Legacy-shaped
  requests too.
- **A failed workspace read** answers the account service's 503 on GET, GET summary and POST,
  never an empty history.
- **An unreadable history** (results that aren't a list, or a document that isn't an object) is
  never replaced: the POST answers 409 and saves nothing; GET stays 200 with an empty list.
- **One malformed stored result** is skipped on read and kept as it was on save.

**How a result meets its post** (matched once per workspace, one result per post):
- by `post_id`, preferring the latest explicit typed answer by save time. The original report
  must belong to this draft generation. A correction after publication can complete a report
  first saved before the seller marked it posted. An explicit link can still credit a post
  without a readable `posted_at`. Device starter results never match workspace posts.
- otherwise by the whole title (or the 80 characters a log link carries), on the same
  platform (`instagram` meets `instagram_feed`), posted before the result was logged. Since
  Dec 24 both times must be readable: a post marked posted without a readable `posted_at` may
  have gone out after the result, and a result without a readable `created_at` can't show it
  came after the post, so neither is credited by title. A campaign post matches by id only.
- never a result logged before the posts were written (`research.posts_completed_at`): "Run
  again" gives new posts the ids of the old ones.

The POST's title refusal (above) uses this same match. A post marked posted after a result was
saved gets a later `posted_at` from its route, so the title never credits that result to it
later either.

### Opportunity (read-only, never stored)

The Market view's projection of each `research.audiences[]` card:

| Field | Source |
|---|---|
| `id` | `opp_` + the audience id |
| `audience_id`, `name`, `what_to_make`, `why_they_buy`, `where_they_are`, `fit_signs` | The audience card. |
| `observed` | `{source_url, checked_at}` from the card and `market_completed_at`. If either is missing, `unknown`. |
| `inferred` | `why_they_buy`. It's a model's reading of the page, labelled as such, not a score. |
| `proposed` | `{channel, offer_ref}`: the setup channel, else the first saved channel, else `instagram`. |
| `campaign_id` | The active campaign for this audience, if any. |

The Market projection also returns:
- `offer`;
- `buyer_searches`;
- `comparisons`: each similar business with its own check from `preferences.competitor_checks`
  (date and status) or `unknown`.

## Next action (derived on every read, never stored)

The first row that applies wins:

| State | `next_action.kind` | Link |
|---|---|---|
| `paused` or `archived` | `none` | |
| The audience id is no longer in `research.audiences` | `review` ("Your research changed") | `/profile#competitors` |
| No linked draft or campaign post | `prepare_draft` | `/today?from=campaign&campaign=<id>` (until Create reads it, a normal draft opens) |
| A linked draft that isn't posted | `finish_draft` | `/today?from=setup&post=<id>` |
| An art or craft draft with no `photo_url` | `add_photo` | `/today?from=setup&post=<id>` |
| Posted, with no outcome for that post | `log_result` | `/progress?title=…&channel=…&post=<id>&campaign=<id>` |
| Every linked draft posted and logged | `next_post` | `/today?from=campaign&campaign=<id>` |
| A campaign post is unposted and needs a photo | `add_photo` | `/today?from=campaign&campaign=<id>&post=<post id>` |
| A campaign post is unposted, with a photo if needed | `finish_draft` | Same campaign post link. |
| A campaign post is posted without a result | `log_result` | `/progress` with this campaign and post id. |
| All unskipped posts posted and logged | `next_post` | `/today?from=campaign&campaign=<id>` |

**Blocking reasons are separate** (`blocked_by`, a list):
- `research_off`: `RESEARCH_RUN_LIVE` is off;
- `runs_used`: no runs left for a paid draft;
- `budget`: the free setup pool is used for the day.

Since Dec 22 none is sent: the next post is built from saved research with no live call, so
`research_off` no longer blocks it. The other two arrive with paid campaign drafts.

A blocked step still shows its free alternative (edit the saved draft, write your own).

## Routes

All of them need a signed-in, verified account. Writes also need:
- a same-origin request (`trusted_mutation`);
- `X-Muse-Owner`, plus `expected_owner` and `expected_version`. A write without the version,
  with a stale one, or one that loses a race to another tab gets 409 with `server_version`.

Ids in paths and bodies are untrusted, so they are format-checked and looked up in the owner's
own document.

| Route | Does | Notes |
|---|---|---|
| `GET /api/v1/campaigns` | Campaigns with `posts`, `next_action`, `next_change`, `channel_history`, `log_href`, `recheck_href` and `blocked_by` | No model calls, no runs. |
| `POST /api/v1/campaigns/{id}/posts` | Make and save a playbook draft | `request_id`, owner and version bound. A retry returns the same post. |
| `PATCH /api/v1/campaigns/{id}/posts/{post}` | Edit words, destination (with `destination_source: "seller"` when the seller set it), known photo or status | A posted post's words and time are fixed. Any other `destination_source` gets 422. |
| `POST /api/v1/campaigns` | Create from `{audience_id, channel?, goal?, weekly_minutes?, offer_ref?, request_id}` | Links the audience's existing first posts. With the same `request_id`, the same campaign comes back. One active campaign per audience and channel; another create for it returns the existing one. |
| `PATCH /api/v1/campaigns/{id}` | `status`, `channel`, `goal`, `weekly_minutes` | Changing the channel never rewrites a draft. A resume or channel change that would make a second active campaign for the same audience and channel gets 409. |
| `POST /api/v1/campaigns/{id}/destinations` | Add a seller destination | 20 at most. |
| `DELETE /api/v1/campaigns/{id}/destinations/{dst}` | Remove one | Send a JSON body with `expected_owner` and `expected_version` (without one: 422). |
| `GET /api/v1/market` | The Market projection | No model calls, no runs. Signed out, it answers 401. |
| `POST /api/v1/outcomes` (existing) | Accepts `post_id` and `campaign_id`, since Dec 22 typed counts (`measured`, `status`), and since Dec 23 a retry key (`request_id`) | Ids are checked against the owner's document; unknown ids are dropped, not stored, with a `link_note`. A typed request names exactly its numbers. The server stamps `primary_metric`; the answer carries `link_note` and `already_saved` (see Outcome). |

**Release order:**
- **PR A1:** contract, fixtures, campaign create/update/list, the next action and outcome links
  (Results sends `post` and `campaign` from its link).
- **PR A2:** Market and destinations.

## Upstream changes

- **A setup rerun replaces `research.audiences`:**
  - a campaign whose audience disappeared shows `review`;
  - it is never deleted or rewritten.
- **"Run again" replaces `research.first_posts`** with ids unique to that run:
  - `setup-post-<slug>-<6 lowercase hex characters>-v<n>`, one random tag per run;
  - each draft's `written_at` equals that run's `posts_completed_at`;
  - posted drafts and drafts named by campaigns or outcomes move to `research.past_posts`,
    newest run first, deduplicated by id, at most 36. Other outgoing drafts are dropped;
  - campaigns read the current drafts followed by retained history. Results count against each
    post's own `written_at`, with the workspace timestamp as a fallback for older drafts;
  - Home and Create count only current drafts. The creator scorecard includes retained history
    and keeps the first retained delivery timestamp as its week boundary anchor.
- **A profile edit** never regenerates a draft or overwrites edited copy.

## Fixtures

`tests/fixtures/campaigns/`: synthetic workspace documents for an art seller, a consultant and an
author. Each has research (offer, audiences, similar businesses), first posts on the seller's
channel (Pinterest, LinkedIn, newsletter), some posted and logged, and campaigns in each state.
Names and sites are made up (`.test` domains).

## Not in this contract

The paid rewrite in Option B of `CAMPAIGN_NEXT_POST_DEC22.md` is not built.
- people or email enrichment;
- outreach or sending;
- automatic posting;
- traffic or market-size numbers;
- automatic destination discovery.

## Starter posts (Dec 26)

When the seller marks a starter posted, `document.starter_posts[]` stores `id`
(`starter_` plus 12 hex characters), `offer_ref`, `channel`, optional validated
`starter_goal`, `posted` and `posted_at`. The post text stays in the browser. The newest
12 stay on the account. They belong to no campaign, and no campaign counts their results.
A normal workspace PUT preserves the list. Repeating the same flow within that history
keeps its original question and date. See [the starter route](CLAUDE_STARTER_POSTS_DEC26.md).

For a linked result, use the saved post ID. The server supplies the question from the
owner's post. When correcting a result, keep its saved question. Older starters without
a goal use setup for their first report. Book sales and product sales both count as
`orders`, with distinct wording. Replies and buyer messages both use `inquiries`.

Home and the Monday plan can reopen an unanswered question after the review window
through `starter_next.recheck_href`. A measured zero ends the prompt. The answer stays
editable in Results. A correction changes recency, preserving the initial log date.
See [verification and reporting](CODEX_RETURN_DEC26.md).

## Campaign posts (Dec 22)

`document.campaign_posts[]` is a separate list in the owner's workspace. A workspace PUT
without this key preserves it. Account deletion removes it with the workspace. No SQL or
provider call is involved. A draft is assembled from the saved audience's `what_to_make` and
`why_they_buy`, the campaign's offer and channel, and a playbook cell for the same channel and
goal. A cell for another seller kind is labelled `other_kind`; a missing cell is `none` and has
no structure or CTA guidance. The seller reviews all words before posting.

| Field | Type | Rule |
|---|---|---|
| `id`, `campaign_id`, `request_id` | strings | Server id, owning campaign id and idempotency key. |
| `goal` | campaign goal | Saved when the draft is created. Earlier drafts fall back to the campaign's current goal. |
| `audience_id`, `offer_ref`, `channel`, `format` | strings | Saved campaign and research references; format comes from the cell when available. |
| `source`, `cell_match`, `cell_id`, `cell_version` | strings / integer / null | `playbook`; match is `exact`, `other_kind` or `none`. Cell id and version are absent for `none`. |
| `structure_id`, `structure_name`, `structure_steps`, `structure_asks`, `revisit` | strings / lists / boolean | Guidance beside the words. Use an unused structure first, then least recently used. `structure_asks` (playbook v2, Dec 27) holds one seller-facing line per step, in the same order: Create's guide lists it, and the prompts in brackets are its lines (never the last one, the call to action). `structure_steps` stays the reviewers' wording; a post made before Dec 27 has no `structure_asks`, so its guide lists the steps and its prompts are the steps' v1 wording. |
| `hook`, `caption`, `cta` | strings | Seller editable, at most 180, 1,200 and 220 characters. The words are only saved facts, in this order: the audience's `what_to_make`, its `why_they_buy`, then the offer page's bullets (only when the campaign's offer is that offer), or a structure's own ask for a step in brackets (its seller-facing line, `structure_asks`). A draft's angle is its cell and structure (`none` without a cell). |
| `hook` | string | The first fact no earlier campaign post for this audience and offer opened with, across campaigns; else, on a revisit, the fact this angle opened with longest ago. A fact another angle opened with is never reused, so another structure or cell never opens alike (Dec 23). With no fact left for its angle, the hook asks for the structure's first step in brackets for the seller to fill in, in the seller's words ("[Something people in your field often believe]"; the structure's first ask, never a claim); without a cell it is empty. |
| `caption` | string | Never repeats the previous draft's words (Dec 24; the previous draft is the latest campaign post for this audience and offer, across campaigns). Up to two saved facts, in order after the hook (from the first when the hook asks), that the previous draft didn't say word for word: not its `opened_with`, nor any sentence in its `hook` or `caption` as saved, the seller's edits included (spacing and case aside; a fact inside a longer sentence counts, part of a word doesn't). With no such fact, the caption asks for the structure's next step in brackets (`playbooks.next_step_asks`: the asks after the opening, without the last one, which is the call to action, button or link), for example "[Why this piece fits that idea]". A step the previous caption already asked for is passed over for the following one. Without a cell it is empty, since there is no reviewed step to ask for. |
| `cta` | string | The cell's default one (its `when` starts with "default"), with known offer placeholders filled: the others hold only when a fact we may not have is true (commissions, a phone number, a booking link, readers who have the book). |
| `opened_with` | string, not editable | The saved fact the draft opened with (Dec 23), `""` when its hook asked for the first step. The PATCH model has no such field, so a seller's edit never frees the fact for another angle, and the next caption never repeats it. Older posts without it count by their hook. |
| `hook_source`, `caption_source`, `suggestion_ids` | strings, list, not editable | Where the words came from when the draft was made (Dec 27): `fact`, `suggestion`, `ask` or `none`, and the ids of setup's post suggestions used (`document.post_suggestions`, written only by setup's posts step, replaced on "Run again" and kept by a workspace PUT). A suggestion comes before the asks above and after every saved fact: the hook takes the structure's step-0 suggestion unless an earlier post in this campaign used it (by id, or by its words after a rerun), and `opened_with` stays `""`; a caption with no fact left writes each middle step as its suggestion or, without one, its ask, skipping one the previous draft said. Only suggestions written for the campaign's audience, offer, channel and cell count. Create adds "We suggested some of these words for <offer>..." to the guide when either source is `suggestion`. Older posts have none. Report: [post suggestions](CLAUDE_POST_SUGGESTIONS_DEC27.md). |
| `destination_url`, `destination_source` | string | The buyer's link, a clean public URL, and who set it. In order: the link the last posted post sent buyers to (a campaign post's only when its source is in `BUYER_LINK_SOURCES`), the offer's page (`offer`), the first usable saved shop link of the first 10 (`shop`), else blank (`none`). **A link the seller typed is always kept (Dec 26, Nav):** `seller` means the seller set the link in Create, which sends `destination_source: "seller"` with `destination_url` only when the seller typed it in the Destination link field or changed it in Edit details (saving Edit details without touching the link sends nothing for it, not even the same page spelled another way). The PATCH refuses any other value with 422 and ignores the marker without a link. The next draft carries a `seller` link over as is, a social or community page or a saved place included, and it stays `seller` until the seller changes it; only one that no longer cleans as a public address is skipped. A link changed without the marker (an older page) is `edited`; the same link keeps its source. **A link we pick is never a place to share**, whichever source it comes through (Dec 23): the last post's link when we picked it or it is `edited` (`previous_post` on the next draft), the offer page and the shop links all skip a place saved on any campaign (a community, event or submission page, matched as a page: scheme, `www.` and a trailing slash don't count), whatever its eligibility, and an address on a venue host (`campaigns.VENUE_HOSTS`, the same list as `VENUE_HOSTS` in `demo-run.js` and `today.js`, subdomains included). The page an audience was seen on is never a candidate. The pages follow the same rule: the home preview keeps a link the visitor types and never picks a venue link from the scan, and Create opens a starter with the visitor's own link. Report: [typed links](CLAUDE_TYPED_LINKS_DEC26.md). |
| `photo_url`, `photo_source` | string or null, string | Only a photo from the seller's own records: a non-dismissed profile entry's image (the photos setup offers) or a photo already on one of their posts. A pasted address gets 422. Carried from the latest post for the same offer, or chosen by the seller. No image bytes. |
| `status`, `created_at`, `posted_at` | enum, timestamps | `draft`, `posted`, `skipped`; creation is server time. Posting sets `posted_at` once. A posted post is immutable; skipped can return to draft. |

Post ids are `cpost_` plus 12 hex characters; a PATCH naming any other shape gets 422. Edited
words lose control characters (line breaks stay), and a null field changes nothing.

At most 24 posts fit one campaign and 120 fit the workspace, skipped posts included. The list
has a 300,000-byte stored JSON budget. Writes past a cap return 409 and remove nothing.
The first unposted setup or campaign post, in that order, determines `add_photo` or
`finish_draft`. The first posted post without a result determines `log_result`. Skipped posts
do not block `next_post`. The result link uses the campaign post's id; a result with mismatched
campaign and post ids drops both. Title matching only considers results after post creation.

`GET /api/v1/campaigns` derives these fields on each `CampaignView` from the same workspace
read. None of them is stored.

- `research_checked_at: str | None` is the saved ISO string from
  `research.market_completed_at`, or null when unavailable.
- `last_result: dict | None` is the newest outcome linked by `campaign_id` or matched by
  `logged_for` to a setup draft or campaign post. An explicit campaign id takes precedence
  over a shared post or title match. Order by `updated_at` or `created_at`, using `date` for missing or tied
  timestamps. Return null if there is no result. Otherwise return exactly
  `{title, channel, date, orders, clicks, reach, revenue, signups, inquiries, bookings,
  measured, status, legacy, post_id}` from the outcome (the typed fields since Dec 22).
  Cap the title at 150 characters, preserve logged numbers including zero, and use null
  for missing fields. A typed result's unmeasured counts are null. Omit notes and all other
  ids.
- `log_href` opens the first post awaiting a result. When `next_change` asks for a number,
  `recheck_href` can override that link to open the specific post to revisit. A setup
  result originally saved without a campaign keeps that association. Only a post with a
  typed result saved under its id (which Results corrects) or a post without a result gets
  this link. A legacy or title-matched result has no correction. Profile respects
  empty links. A new keyed submission from a stale link that would displace a
  legacy or title-only match gets HTTP 409. Same-key retries keep their original
  reply and the API still accepts older unkeyed clients.
- `result_actions` maps each posted draft ID to the action Results can take.
  `log` and `update` carry a server-generated `href`. A previously standalone
  answer retains its standalone link. `recorded` has no link. Leave these records
  visible in history. A measured zero can be edited without prompting a new entry.
- `channel_followups` maps a channel to its most recent due post missing a goal
  count. Look up that post in `result_actions` for the link. A post must belong to
  this campaign's drafts, be included in its 28-day comparison and have an available
  action. Wait seven days for a newsletter or three days for another channel. A
  result with only clicks can still be missing orders. Once the count arrives,
  show the next eligible post or clear the prompt. Both maps are derived on read.
- `channel_history` shows the last 28 days of posts for this owner, normalized offer,
  audience ID and name, and goal. It can include other campaigns that match those fields.
  It uses the original channel of each distinct posted draft. Explicit post links and
  matching typed answers determine `measured` and `total`. A zero counts. With no reported
  numbers the total is null. A starter with no post ID cannot enter these comparisons.
  Campaigns without a supported goal or comparable posts have no table. A setup draft is
  measured by the setup question (with `primary_count(onboarding)` for a goal without a
  count, as a save stamps it), whichever campaign shows it, so a setup draft not logged yet
  counts as posted, and another campaign's goal never hides it (Dec 26 review).
- `next_change` is the campaign's one next change. On a repeat recommendation, a specific
  experiment for the current channel requires full coverage on that channel and at least
  two posts with a positive goal count, including the latest. This threshold is a product
  choice. The table makes no claim that a channel caused a conversion.
  `channel_history.experiment_channel` is set only for that recommendation. Create
  repeats it beside an editable draft for the same goal and channel without changing the copy.
  Its `why` names the count in the Results page's words ("You reported copies sold on 2 of
  2 Pinterest posts in the last 28 days." for an author).

## Next change (Dec 22, rules through Dec 26, derived on every read)

`CampaignView.next_change` is `{kind, why, keep, change, check_after}`, computed on every
`GET /api/v1/campaigns` read from saved data, with no model call.

- **What decides:** the campaign's posted post that went out last (by `posted_at`; stored order
  breaks ties) and the result matched to that post (`logged_for`).
- **The goal** follows the recorded question on the result. Without that stamp, a
  campaign draft uses its saved goal or its campaign's goal. Setup drafts use
  `document.onboarding.goal` even when opened from a campaign. If that goal has no
  mapped count, the Results page supplies the fallback from `primary_count(onboarding)`.
  - `sales` reads `orders`.
  - `subscribers` reads `signups`.
  - `leads` reads `inquiries`, then `bookings` as the separate step after an inquiry (Dec 23).
    Setup maps both "A booked call" and "A qualified reply" to `leads`. A starter
    with its own goal keeps its question, so a call counts `bookings` directly.
  - The other goals (`readers`, `audience`, `sponsors`, `local`) and no goal use
    `primary_count(onboarding)`. When setup also has no explicit count, an author gets
    `orders` for copies sold, a services business gets `inquiries` and everyone else gets
    `orders`.
- **What to count next** uses the saved starter question until its first report.
  After that, a correction answers the original question and guidance for a future
  post follows current setup. A campaign names the question of its next post (Dec 26
  review): the first draft not posted yet, else a new campaign post, which carries the
  campaign's goal. A setup draft is asked the setup question, and a goal without a count
  falls back to `primary_count(onboarding)`. So a subscribers campaign under a sales setup
  says "Count new signups on your next post" once its setup drafts are out.
- **Only measured counts decide** (`decided_counts`): an unmeasured count or "I don't know"
  never triggers a row.
- **Legacy results:** only their numbers above 0 decide, and they never carry bookings.

The first row that applies wins:

| Observation | `kind` |
|---|---|
| Paused, archived or review-only (the audience left the research) | `none` |
| No posted post | `finish_post` |
| Posted, no result or `status: unknown`, inside the review window (3 days; 7 when the post's channel is `email`) | `wait`, with `check_after` = `posted_at` + window (ISO 8601 UTC) |
| Same, after the window or without a `posted_at` | `measure_next_time` |
| Nobody saw it: reach measured 0 and no measured count above 0 (Dec 23) | `repeat_with_one_change`: keep the opening line and offer, change where or when it's posted |
| Judged by inquiries: bookings measured above 0 (Dec 23) | `repeat_with_one_change` |
| Judged by inquiries: bookings measured 0, inquiries measured above 0 (Dec 23) | `check_path`: the reply |
| Judged by inquiries: bookings measured 0, clicks measured above 0 (Dec 23) | `check_path`: the booking page |
| Reach measured above 0, clicks measured 0, goal count not above 0 | `change_opening` |
| Clicks measured above 0, goal count measured 0 | `check_path` |
| Goal count above 0 | `repeat_with_one_change` |
| Anything the measured fields cannot decide | `measure_next_time` |

**Reach (Dec 23):**
- An unmeasured reach is never "nobody saw it". Zero clicks and a zero goal count without a
  reach could mean nobody saw the post or nobody clicked, which need opposite changes. They read
  `measure_next_time`, and `change` asks to count how many people see the next post.
- A reach of 0 beside a measured count above 0 can't be right, since someone saw the post. It
  decides nothing, and `why` leaves it out.

**Review windows:** 3 days, 7 for `email`, from the Dec 22 brief. No other channel gets its own
window, because the repo has no sourced one (`CLAUDE_NEXT_CHANGE_RULES_DEC23.md`).

**The words:**
- `why` is one plain sentence using only measured numbers, for example "40 people saw it and
  nobody clicked." or "12 people clicked, but we don't know how many ordered."
- Counts use the Results page's words. Authors see "3 copies sold.", "12 people clicked and
  nobody bought a copy." or "Count copies sold on your next post".
- `keep` and `change` are fixed phrases. For `measure_next_time`, `change` names the count the
  page will ask for the next post (see "What to count next"), or reach when clicks were
  counted as 0 and reach was not.
- Copy says "we", never "Muse", with no em dashes and no invented numbers.
- `check_after` is null except for `wait`.

## Review (Dec 9, Claude)

A read-only review of the shipped routes found no exploitable security issue. Its correctness
findings are fixed in `claude/campaign-review-fixes-dec09`, with guards in
`tests/test_campaign_review_fixes.py`:
- long non-Latin titles;
- draft and result matching;
- duplicate active pairs;
- place addresses;
- versions;
- dropped session cookies;
- bad research in Market;
- a workspace save without results.
