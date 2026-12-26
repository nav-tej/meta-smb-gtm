# Campaign continuity: the shared contract (Dec 9)

Claude's part 1 of Assignment A in `EXPLEE_UTILITY_SPRINT_DEC09.md` (Codex's packet, which Nav
approved on Dec 9: "just do it"). Antigravity's Assignment B builds its screens against this
contract.

**Status:**
- **Live (PR #39):** campaigns, their next action and result links (A1).
- **Merged for the next release:** Market and destinations (A2).
- **Built, not merged (Dec 22, `claude/typed-results-dec22`):** typed results and the
  campaign's next change. Report: `CLAUDE_TYPED_RESULTS_DEC22.md`.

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

`post_id` (a `first_posts[].id`) and `campaign_id`. An outcome without them still counts, as
today. Publication is never inferred from opening a platform or from copying a draft.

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

- **"Check later"** saves nothing. The page keeps it as a reminder only.
- **`POST /api/v1/outcomes`:**
  - With `measured` (or `status`) the request is typed. Exactly the counts it lists are numbers.
    Any other count must be null or left out.
  - `status: unknown` carries no numbers.
  - A refusal is a plain 422: "Add a number for each result you counted.", "Send only the
    numbers you counted.", "Add a number you counted, or choose I don't know." or "A result you
    don't know yet has no numbers."
  - Without `measured` or `status` it is a legacy client (today's progress page) and is stored
    exactly as before: a missing classic count is 0, there is no `measured` or `status`, and a
    null number is still refused. A legacy request with `signups`, `inquiries` or `bookings`
    gets 422 "Say which numbers you counted to log signups, inquiries or bookings."
  - `known_post_id`, `known_campaign_id` and the mismatched-pair rule apply as before.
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
  - `net_roi_usd` stays null until a result reported revenue.

**How a result meets its post** (matched once per workspace, one result per post):
- by `post_id`;
- otherwise by the whole title (or the 80 characters a log link carries), on the same
  platform (`instagram` meets `instagram_feed`), posted before the result was logged;
- never a result logged before the posts were written (`research.posts_completed_at`): "Run
  again" gives new posts the ids of the old ones.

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
| `GET /api/v1/campaigns` | Campaigns, each with `posts`, `next_action`, `next_change` and `blocked_by` | No model calls, no runs. |
| `POST /api/v1/campaigns/{id}/posts` | Make and save a playbook draft | `request_id`, owner and version bound. A retry returns the same post. |
| `PATCH /api/v1/campaigns/{id}/posts/{post}` | Edit words, destination, known photo or status | A posted post's words and time are fixed. |
| `POST /api/v1/campaigns` | Create from `{audience_id, channel?, goal?, weekly_minutes?, offer_ref?, request_id}` | Links the audience's existing first posts. With the same `request_id`, the same campaign comes back. One active campaign per audience and channel; another create for it returns the existing one. |
| `PATCH /api/v1/campaigns/{id}` | `status`, `channel`, `goal`, `weekly_minutes` | Changing the channel never rewrites a draft. A resume or channel change that would make a second active campaign for the same audience and channel gets 409. |
| `POST /api/v1/campaigns/{id}/destinations` | Add a seller destination | 20 at most. |
| `DELETE /api/v1/campaigns/{id}/destinations/{dst}` | Remove one | Send a JSON body with `expected_owner` and `expected_version` (without one: 422). |
| `GET /api/v1/market` | The Market projection | No model calls, no runs. Signed out, it answers 401. |
| `POST /api/v1/outcomes` (existing) | Accepts `post_id` and `campaign_id`, and since Dec 22 typed counts (`measured`, `status`) | Ids are checked against the owner's document; unknown ids are dropped, not stored. A typed request names exactly its numbers (see Outcome). |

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

`document.starter_posts[]` holds the visitor's own first posts once marked posted: `id`
(`starter_` plus 12 hex characters), `offer_ref`, `channel`, `posted` and `posted_at`, never the
words. The newest 12 stay. They belong to no campaign, and no campaign counts their results. A
result may name one (`known_post_id`), and its next change uses the campaigns' rule
(`posted_change`). A workspace PUT never changes the list. Rules and route:
`CLAUDE_STARTER_POSTS_DEC26.md`.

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
| `audience_id`, `offer_ref`, `channel`, `format` | strings | Saved campaign and research references; format comes from the cell when available. |
| `source`, `cell_match`, `cell_id`, `cell_version` | strings / integer / null | `playbook`; match is `exact`, `other_kind` or `none`. Cell id and version are absent for `none`. |
| `structure_id`, `structure_name`, `structure_steps`, `revisit` | strings / list / boolean | Guidance beside the words. Use an unused structure first, then least recently used. |
| `hook`, `caption`, `cta`, `opened_with` | strings | Seller editable (not `opened_with`), at most 180, 1,200 and 220 characters. The words are only saved facts, in this order: the audience's `what_to_make`, its `why_they_buy`, then the offer page's bullets (only when the campaign's offer is that offer). A draft's angle is its cell and structure (`none` without a cell). The hook is the first fact no earlier campaign post for this audience and offer opened with, across campaigns; else, on a revisit, the fact this angle opened with longest ago. A fact another angle opened with is never reused, so another structure or cell never opens alike (Dec 23). With no fact left for its angle, the hook asks for the structure's first step in brackets for the seller to fill in ("[A belief in the field]"; reviewed cell wording, never a claim); without a cell it is empty. The caption holds up to two more facts in order after the hook (the first two when the hook asks). `opened_with` keeps the fact the draft opened with (`""` when it asked), so an edit never frees it; older posts count by their hook. The CTA is the cell's default one (its `when` starts with "default"), with known offer placeholders filled: the others hold only when a fact we may not have is true (commissions, a phone number, a booking link, readers who have the book). |
| `destination_url`, `destination_source` | string | The buyer's link, a clean public URL. In order: the link the last posted post sent buyers to (`previous_post`; a campaign post's only when its own source was a buyer link), the offer's page (`offer`), the first usable saved shop link of the first 10 (`shop`), else blank (`none`). A seller can replace it (`seller`). A place to share is never the buyer's link, whichever source it comes through (Dec 23): a place saved on any campaign (a community, event or submission page, matched as a page: scheme, `www.` and a trailing slash don't count), whatever its eligibility, or an address on a venue host (`campaigns.VENUE_HOSTS`, the same list as `VENUE_HOSTS` in `demo-run.js` and `today.js`, subdomains included). The page an audience was seen on is never a candidate. |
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
  over a shared post or title match. Order by `created_at`, using `date` for missing or tied
  timestamps. Return null if there is no result. Otherwise return exactly
  `{title, channel, date, orders, clicks, reach, revenue, signups, inquiries, bookings,
  measured, status, legacy, post_id}` from the outcome (the typed fields since Dec 22).
  Cap the title at 150 characters, preserve logged numbers including zero, and use null
  for missing fields. A typed result's unmeasured counts are null. Omit notes and all other
  ids.
- `next_change` is the campaign's one next change; see below.

## Next change (Dec 22, rules added Dec 23 and Dec 26; derived on every read, never stored)

`CampaignView.next_change` is `{kind, why, keep, change, check_after}`, computed on every
`GET /api/v1/campaigns` read from saved data, with no model call.

- **What decides:** the campaign's posted post that went out last (by `posted_at`; stored order
  breaks ties) and the result matched to that post (`logged_for`).
- **The count that judges a result (Dec 26):** the question the seller answered when they logged
  it (the stored `primary_metric`), else the one Results asks now (`primary_count`, from
  `document.onboarding`, not the campaign's own `goal`). So every goal has a count:
  - `sales` reads `orders`;
  - `subscribers` reads `signups`;
  - `leads` reads `inquiries`, then `bookings` as the separate step after an inquiry (Dec 23).
    Setup has no bookings goal: the guest starter's "A booked call" and "A qualified reply"
    both save `leads`;
  - the other goals (`readers`, `audience`, `sponsors`, `local`) and no goal read `inquiries` for
    a services business and `orders` for everyone else. Before Dec 26 they had no count, so an
    author who wants readers was asked "How many copies sold?" and then told we had no numbers.
- **What to count next** always follows the current question, even when the last result answered an
  older one.
- **An author's orders are copies:** "2 copies sold.", "nobody bought a copy".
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
- `keep` and `change` are fixed phrases. For `measure_next_time`, `change` names the goal's
  count, or reach when clicks were counted as 0 and reach was not.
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
