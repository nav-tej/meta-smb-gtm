# A posted starter gets a result and a next step (Claude, Dec 26)

The [combined follow-up](CODEX_RETURN_DEC26.md) extends this route with an optional
goal, closes the return visit in Results and records the reporting rules.

## What was wrong

A visitor writes their first post on our home page, signs up and posts it from Create. "I posted
this" was saved only in their browser, so:

1. the results link named no post, and the result belonged to nothing;
2. Home never asked how that post did, and never said what to change next.

For a seller without a campaign this is the whole product today (`RESEARCH_RUN_LIVE` is off), so
the loop stopped at the first post. Round 11 reported it
(`ANTIGRAVITY_WHOLE_LOOP_DEC23.md`, "Starter post to Results").

## What changed

- **Create:** "I posted this" on the starter's own post saves it to the account. The results link
  then carries `post=<id>`, also after a reload.
  - Only the starter itself counts. Another channel's draft, another post of the week's plan or a
    new item is marked on the device, as before.
  - If the save fails, Create says "Marked posted on this device." Tapping again retries.
- **What is saved:** title, channel, optional goal and date, in `document.starter_posts` (the newest 12). The
  post's words stay in the browser. Setup's card now says "Its words stay in this browser."
- **Results:** a result keeps the starter's id, as it does for a campaign's posts.
- **Home:** the Result row asks "You posted "…". Log how it did", then the box says what to change
  next. It uses the campaigns' own rules (`posted_change` in `src/services/campaigns.py`), so the
  same numbers give the same advice.
- **The weekly email's** Result link names the starter post too. The emails stay off.

**When Home stops showing it:** an active campaign, a later posted setup or campaign post, or a
later result for something else. Advice about a first post shouldn't outlive the work after it.

## The route

`POST /api/v1/starter-posts` `{flow_id, title, channel, starter_goal?, expected_owner}` returns
`{post_id, posted_at, created, version}`.

- Signed in and verified, same-origin (`trusted_mutation`), owner bound, `no-store`.
- The id comes from the starter's own id in that browser, so a second tap returns the saved post
  with its first date.
- It saves at the version it read. After losing a race it reads again once, so another tab's save
  survives. A second loss answers 409.

`GET /api/v1/account/workspace` returns `starter_next`, derived on every read and never stored, so
Home makes no extra call. `PUT` keeps the stored `starter_posts` whatever the page sends.

No SQL, flag, env var, paid call or legal wording changed.

## Tests

- `tests/test_starter_posts.py`: the record, the next change, when it stops showing, the guards,
  races, malformed records, a new account that posts before finishing setup, setup edits.
- `tests/test_starter_posts_e2e.py`: Create, Results and Home in a local browser at 375 and
  1440 px, for a consultant and an author; what isn't the starter; a failed save.
- `scripts/release_check.py`: `starter_posts` (signed out, 401) and `cross_site_starter_posts`
  (403). The checker has 28 checks without `--logs`.
- **Versions:** `today.js` and `welcome.js` `20261226-st1`.

## Open

- **Legal wording, for Nav:** the privacy page lists what the workspace stores ("your logged
  outcomes, and any editor drafts you save to your account"). It doesn't name posts marked posted.
  That was already true for setup and campaign posts.
- **Another device:** the starter itself still lives in one browser. Only a posted one reaches the
  account.
- **Starters posted before this release** stay on the device: their drafts don't say which starter
  they came from.
- **The cohort report and scorecard** start their weeks from setup research's posts. A starter
  counts there only through its `post_marked_posted` event. Counting it fully means deciding when
  "week 1" starts for a seller without research.
