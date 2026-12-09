# Campaign continuity: the shared contract (Dec 9)

Claude's part 1 of Assignment A in `EXPLEE_UTILITY_SPRINT_DEC09.md` (Codex's packet, which Nav
approved on Dec 9: "just do it"). Antigravity's Assignment B builds its screens against this
contract.

**Status:**
- **Live (PR #39):** campaigns, their next action and result links (A1).
- **Merged for the next release:** Market and destinations (A2).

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
| `draft_ids` | list ≤ 12 | `research.first_posts[].id` values. New drafts are added as they're made. |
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
| `url` | http(s), ≤ 500 | The fragment and credentials are stripped. Private and local hosts are refused. |
| `kind` | `community`, `event`, `publication`, `marketplace`, `other` | |
| `name` | str ≤ 140 | |
| `fit_reason` | str ≤ 240 | Why it fits, in the seller's or research's words. |
| `how_to_take_part` | str ≤ 240 | |
| `eligibility` | `unknown`, `allowed`, `not_allowed` | Defaults to `unknown`. |
| `added_by` | `seller`, `research` | Only `seller` in this release. Automatic discovery comes later. |
| `added_at` | ISO 8601 UTC | |

### Outcome (existing, two optional fields)

`post_id` (a `first_posts[].id`) and `campaign_id`. An outcome without them still counts, as
today. Publication is never inferred from opening a platform or from copying a draft.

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
| No linked draft | `prepare_draft` | `/today?from=campaign&campaign=<id>` (until Create reads it, a normal draft opens) |
| A linked draft that isn't posted | `finish_draft` | `/today?from=setup&post=<id>` |
| An art or craft draft with no `photo_url` | `add_photo` | `/today?from=setup&post=<id>` |
| Posted, with no outcome for that post | `log_result` | `/progress?title=…&channel=…&post=<id>&campaign=<id>` |
| Every linked draft posted and logged | `next_post` | `/today?from=campaign&campaign=<id>` |

**Blocking reasons are separate** (`blocked_by`, a list):
- `research_off`: `RESEARCH_RUN_LIVE` is off;
- `runs_used`: no runs left for a paid draft;
- `budget`: the free setup pool is used for the day.

A blocked step still shows its free alternative (edit the saved draft, write your own).

## Routes

All of them need a signed-in, verified account. Writes also need:
- a same-origin request (`trusted_mutation`);
- `X-Muse-Owner`, plus `expected_owner` and `expected_version` (409 with `server_version`).

Ids in paths and bodies are untrusted, so they are format-checked and looked up in the owner's
own document.

| Route | Does | Notes |
|---|---|---|
| `GET /api/v1/campaigns` | Campaigns, each with `next_action` and `blocked_by` | No model calls, no runs. |
| `POST /api/v1/campaigns` | Create from `{audience_id, channel?, goal?, weekly_minutes?, offer_ref?, request_id}` | Links the audience's existing first posts. With the same `request_id`, the same campaign comes back. One active campaign per audience and channel; another create for it returns the existing one. |
| `PATCH /api/v1/campaigns/{id}` | `status`, `channel`, `goal`, `weekly_minutes` | Changing the channel never rewrites a draft. |
| `POST /api/v1/campaigns/{id}/destinations` | Add a seller destination | 20 at most. |
| `DELETE /api/v1/campaigns/{id}/destinations/{dst}` | Remove one | |
| `GET /api/v1/market` | The Market projection | No model calls, no runs. Signed out, it answers 401. |
| `POST /api/v1/outcomes` (existing) | Accepts `post_id` and `campaign_id` | Checked against the owner's document. Unknown ids are dropped, not stored. |

**Release order:**
- **PR A1:** contract, fixtures, campaign create/update/list, the next action and outcome links
  (Results sends `post` and `campaign` from its link).
- **PR A2:** Market and destinations.

## Upstream changes

- **A setup rerun replaces `research.audiences`:**
  - a campaign whose audience disappeared shows `review`;
  - it is never deleted or rewritten;
  - its drafts stay.
- **A profile edit** never regenerates a draft or overwrites edited copy.

## Fixtures

`tests/fixtures/campaigns/`: synthetic workspace documents for an art seller, a consultant and an
author. Each has research (offer, audiences, similar businesses), first posts on the seller's
channel (Pinterest, LinkedIn, newsletter), some posted and logged, and campaigns in each state.
Names and sites are made up (`.test` domains).

## Not in this contract

- people or email enrichment;
- outreach or sending;
- automatic posting;
- traffic or market-size numbers;
- automatic destination discovery.
