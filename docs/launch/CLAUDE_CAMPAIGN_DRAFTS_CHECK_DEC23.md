# Campaign drafts release check (Dec 23)

**Release `9382e5a` has problem (a): yes, in a narrower form.** The handoff's exact
reproduction passes (the second draft's words differ for all three businesses). But a draft
under another structure or cell can still repeat an earlier draft's words: the art campaign's
fourth draft repeats its first word for word, an audience with one saved fact gets the same
hook, caption and CTA on its second draft, and the same audience on two cells gets the same
hook and caption. The Dec 22 fix also made the CTA rotate, which puts calls to action whose
conditions we can't check on drafts ("DM me to order or ask about commissions", "Call now
(button)").

**Release `9382e5a` has problem (b): yes, in a narrower form, on the server and in Create.**
The handoff's exact case passes: a campaign's saved place is never used directly, whatever its
eligibility. But a place to share still becomes the next draft's buyer link when it arrives
through another source: an earlier post's link, a setup post's offer page, the saved offer page
or the shop link (a forum page, instagram.com, facebook.com, meetup.com). The emails carry no
buyer link. Create's two campaign fallbacks have no venue check (a page, not fixed here).

**Fixed on `claude/campaign-drafts-check-dec23`** (`a5b0b7f`, `b90290f`), server only, no model
call: 49 new tests, 12/12 mutations caught.

## What was checked

| Revision | What | Where |
|---|---|---|
| `2e05851` | the base (night release candidate) | this branch's worktree |
| `9382e5a` | release PR #65 | a temporary detached worktree, removed with `git worktree remove` |

`9382e5a..2e05851` changes only `src/api/static/` files, so the server code is the same; both
runs below gave the same output. `6855a04` (Dec 22 server fix) and `8b2c5c7` (Create's fallback
fix) are both in `9382e5a`.

All runs: `DEMO_MODE=true META_MODEL_API_KEY= PYTHONDONTWRITEBYTECODE=1`, the project venv, no
network, synthetic fixtures (`tests/fixtures/campaigns/`).

### The handoff's reproduction

`MUSE_GROWTH_HANDOFF.md` (branch `codex/muse-growth-loop-dec22`), "Reproduce the proposed post
behavior", run unchanged from the repo root. Same output on `2e05851`, `9382e5a` and the fix:

```
author note-excerpt-link behind-the-book same copy: False
author with blocked venue: https://riverbooks.test/books
art what-style-use room-idea same copy: False
art with blocked venue: https://saffronclay.test/shop
services problem-change-lesson myth-reality same copy: False
services with blocked venue: https://northside.test/services
```

### Past the handoff's two cases

The handoff asks for unknown eligibility, no URL and an earlier post carrying an unconfirmed
URL too. This script (same setup, `create_post` and `update_post` only) covers those and a
longer campaign:

<details><summary>Reproduction script</summary>

```python
from copy import deepcopy
from itertools import combinations

from tests.test_campaign_posts import campaigns, fixture

W = ("hook", "caption", "cta")
IDS = {"art": "cmp_a1b2c3d4e5f6", "services": "cmp_b1c2d3e4f5a6", "author": "cmp_d1e2f3a4b5c6"}


def run(doc, cid, n, post=True):
    out = []
    for _ in range(n):
        doc, p, _ = campaigns.create_post(doc, cid, f"r{len(doc.get('campaign_posts') or [])}")
        if post:
            doc, _, _ = campaigns.update_post(doc, cid, p["id"], {"status": "posted"})
        out.append(p)
    return doc, out


def same(posts):
    return [
        (i + 1, j + 1)
        for (i, a), (j, b) in combinations(enumerate(posts), 2)
        if a["structure_id"] != b["structure_id"] and all(a[k] == b[k] for k in W)
    ]


print("(a) identical hook, caption and CTA under another structure:")
_, p = run(fixture("art"), IDS["art"], 4)
print("  art, posts 1-4:", same(p))
doc = fixture("art")
campaigns.research(doc)["audiences"][0].pop("why_they_buy")
campaigns.research(doc)["offer"]["bullets"] = []
_, p = run(doc, IDS["art"], 2)
print("  art with one saved fact, posts 1-2:", same(p), [p[1][k] for k in W])
doc = fixture("art")
two = deepcopy(doc["campaigns"][0])
two.update(id="cmp_0a0b0c0d0e0f", channel="instagram", request_id="fixture-art-0002")
doc["campaigns"].append(two)
doc, a, _ = campaigns.create_post(doc, IDS["art"], "r1")
doc, b, _ = campaigns.create_post(doc, two["id"], "r1")
print(
    "  same audience, Pinterest and Instagram cells, same hook and caption:",
    (a["hook"], a["caption"]) == (b["hook"], b["caption"]),
)
print("(a) call to action against the cell's own condition:")
for name, channel, goal in (
    ("art", "instagram", "sales"),
    ("services", "google_business", "local"),
    ("services", "linkedin", "leads"),
):
    doc = fixture(name)
    doc["campaigns"][0].update(channel=channel, goal=goal)
    _, p = run(doc, IDS[name], 2)
    print(f"  {name} on {channel}:", [x["cta"] for x in p])
print("(b) the next draft's buyer link:")
FORUM = "https://forum.test/rules"


def placed(doc):
    doc["campaigns"][0]["destinations"] = [
        {
            "id": "dst_abcdef123456",
            "kind": "community",
            "url": FORUM,
            "eligibility": "not_allowed",
            "added_at": "2026-12-22",
        }
    ]
    return doc


def unposted(doc):
    for q in campaigns.research(doc)["first_posts"]:
        q.pop("posted", None)
        q.pop("posted_at", None)
    return doc


cases = []
for label, link in (("place", FORUM), ("instagram.com", "https://www.instagram.com/p/abc123/")):
    doc = placed(fixture("art"))
    doc, (first,) = run(doc, IDS["art"], 1, post=False)
    doc, _, _ = campaigns.update_post(
        doc, IDS["art"], first["id"], {"destination_url": link, "status": "posted"}
    )
    cases.append((f"earlier post's link is a {label}", doc))
doc = placed(fixture("art"))
for q in campaigns.research(doc)["first_posts"]:
    q.update(
        offer_source_url="https://www.facebook.com/saffronclay",
        posted=True,
        posted_at="2026-12-05T10:00:00+00:00",
    )
cases.append(("setup post's offer page on facebook.com", doc))
doc = placed(unposted(fixture("art")))
campaigns.research(doc)["offer"]["source_url"] = "https://www.meetup.com/saffron-clay-club/"
cases.append(("saved offer page on meetup.com", doc))
doc = placed(unposted(fixture("art")))
campaigns.research(doc)["offer"].pop("source_url")
doc["onboarding"]["shop_urls"] = ["https://instagram.com/saffronclay"]
cases.append(("only shop link on instagram.com", doc))
for label, doc in cases:
    _, d, _ = campaigns.create_post(doc, IDS["art"], "next")
    print(f"  {label}: {d['destination_url']!r} ({d['destination_source']})")
```

</details>

On `9382e5a` (and `2e05851`):

```
(a) identical hook, caption and CTA under another structure:
  art, posts 1-4: [(1, 4)]
  art with one saved fact, posts 1-2: [(1, 2)] ['A pin of the mug in morning light', '', 'Shop the Speckled stoneware mug']
  same audience, Pinterest and Instagram cells, same hook and caption: True
(a) call to action against the cell's own condition:
  art on instagram: ['Shop it: link in bio', 'DM me to order or ask about commissions']
  services on google_business: ['Book (button)', 'Call now (button)']
  services on linkedin: ['If this sounds like your team, message me or book a call (link in my profile)', 'End with one question readers can answer from experience']
(b) the next draft's buyer link:
  earlier post's link is a place: 'https://forum.test/rules' (previous_post)
  earlier post's link is a instagram.com: 'https://www.instagram.com/p/abc123/' (previous_post)
  setup post's offer page on facebook.com: 'https://www.facebook.com/saffronclay' (previous_post)
  saved offer page on meetup.com: 'https://www.meetup.com/saffron-clay-club/' (offer)
  only shop link on instagram.com: 'https://instagram.com/saffronclay' (shop)
```

On the fix (`b90290f`):

```
(a) identical hook, caption and CTA under another structure:
  art, posts 1-4: []
  art with one saved fact, posts 1-2: [] ['[Title: the idea (e.g. a reading nook print)]', 'A pin of the mug in morning light', 'Shop the Speckled stoneware mug']
  same audience, Pinterest and Instagram cells, same hook and caption: False
(a) call to action against the cell's own condition:
  art on instagram: ['Shop it: link in bio', 'Shop it: link in bio']
  services on google_business: ['Learn more (button)', 'Learn more (button)']
  services on linkedin: ['If this sounds like your team, message me or book a call (link in my profile)', 'If this sounds like your team, message me or book a call (link in my profile)']
(b) the next draft's buyer link:
  earlier post's link is a place: 'https://saffronclay.test/shop' (offer)
  earlier post's link is a instagram.com: 'https://saffronclay.test/shop' (offer)
  setup post's offer page on facebook.com: 'https://saffronclay.test/shop' (offer)
  saved offer page on meetup.com: 'https://saffronclay.test' (shop)
  only shop link on instagram.com: '' (none)
```

The playbook cells' own conditions (`when`) for the CTAs above: "DM me to order or ask about
commissions" holds when "the seller takes commissions or has no shop link" (the art fixture has
a shop link and no saved commission work); "Call now (button)" when "the profile has a phone
number"; "Book (button)" when "the seller has a booking link"; "End with one question readers
can answer from experience" is advice to the seller, "when the goal is conversation before
leads".

## Why

**(a)** `create_post` chose the words by the campaign's post count alone (`position %
len(facts)`), and the CTA the same way. The structure and the cell never entered into it. Three
saved facts rotate on a period of 3 and two structures on a period of 2, so posts 1 and 4 match
under different structures. One saved fact never rotates. A second campaign starts its count at
0 again. The CTA rotation ignored each CTA's `when`.

**(b)** `6855a04` removed the campaign's places and the audience's page as candidates, but kept
the remaining candidates unchecked: the last posted post's link (a seller-typed link counts as a
buyer link, `seller`), a setup post's `offer_source_url`, the saved offer's `source_url` and the
first shop link. Research and onboarding are page-written data, so any of them can be a place
to share. Nothing on the server knew the venue hosts that `demo-run.js` and `today.js` refuse.

## Fixes (`src/services/campaigns.py`, `src/services/playbooks.py`)

**`a5b0b7f`: another structure or cell never repeats a draft's opening.**
- A draft's angle is its playbook cell and structure (`none` without a cell).
- The hook is the first saved fact no earlier campaign post for this audience and offer opened
  with, across campaigns. On a revisit it is the fact this angle opened with longest ago.
- A fact another angle opened with is never reused, so two drafts with different structures or
  cells never open alike.
- With no fact left for its angle, the hook asks for the structure's first step in brackets,
  for the seller to fill in. It uses the cell's own reviewed wording
  (`playbooks.opening_ask`), for example "[A belief in the field]". Without a cell the hook
  stays empty.
- Words are still only saved facts: the audience's `what_to_make`, its `why_they_buy`, the
  offer page's bullets for that offer.
- `opened_with` (new, stored, not editable) keeps the fact a draft opened with, so a seller's
  edit never frees it. Posts made before count by their hook.
- The CTA is the cell's default one (`playbooks.default_cta`: its `when` starts with
  "default"). Each of the six cells has exactly one.

**`b90290f`: a place to share never arrives as the buyer's link through another source.**
- Every candidate is refused when it is a place saved on any campaign, whatever its
  eligibility, or an address on a venue host. The candidates are the last post's buyer link,
  the offer page and the saved shop links.
- Places are matched as pages: the scheme, `www.` and a trailing slash don't count.
- `campaigns.VENUE_HOSTS` is the client's list (`demo-run.js`, `today.js`), subdomains
  included, with a parity test. Lookalike spellings are caught after IDNA cleaning.
- The first usable of the first 10 shop links wins, else the link is blank (`none`).
- A seller can still type any public link by hand (`seller`). It is never carried forward when
  it is a place to share.

`docs/launch/CAMPAIGN_CONTRACT_DEC09.md`: the `hook, caption, cta, opened_with` and
`destination_url` rows say all of this.

**Checked and not open:**
- **The emails.** `weekly_plan_email` (week-2 pack, Monday) and `lifecycle_email` (Day 3)
  read no link field: no `destination_url`, `offer_source_url`, `shop_urls` or destinations.
  Their links are app links. A new test renders the weekly email for a seller with a saved
  place and venue links, and checks every web link is an app link.
- **Home's data.** `GET /api/v1/campaigns` returns the posts `create_post` saved, so the fix
  covers it (tested through `campaigns.view`). Home's `welcome.js` reads no campaign post link.

## Tests and results

| Command | Result |
|---|---|
| `pytest tests/test_campaign_draft_variety.py` (new) | 49 passed |
| Same file on `9382e5a` (copied into the temporary worktree, then deleted) | 38 failed, 11 passed. Some fail only because the new helpers (`is_venue_host`, `opening_ask`, `default_cta`) don't exist there. The script above is the behaviour evidence. |
| `pytest` on the new file plus `test_campaign_posts`, `test_campaigns`, `test_playbooks`, `test_research_quality_check`, `test_weekly_plan_email`, `test_creator_test_report`, `test_campaign_review_fixes`, `test_cohort_report`, `test_create_buyer_link`, `test_lifecycle_email`, `test_lifecycle_routes`, `test_lifecycle_dry_run`, `test_outcomes_server`, `test_seller_copy_we`, `test_no_secrets_committed` | 380 passed |
| `pytest tests/test_research_run_step_a.py tests/test_research_run_step_b.py tests/test_research_run_review.py` | 10 passed |
| Browser, local 127.0.0.1 only: `test_campaign_posts_e2e.py`, `test_home_campaign_e2e.py` | 4 passed |
| Browser: `test_campaign_workspace_e2e.py`, `test_research_to_result_e2e.py`, `test_mobile_share_e2e.py`, `test_draft_evidence_e2e.py` | 9 passed |
| `ruff check` and `ruff format --check` on the touched files | clean |

No tracked screenshot changed. The full gate was not run here (the coordinator runs it on the
merged candidate).

**What the new tests pin:**
- **(a), words:**
  - the handoff's two drafts;
  - no two structures share an opening over 8 drafts, for all three businesses;
  - one saved fact makes the next structure ask;
  - no saved facts, so each structure asks its own step;
  - a second cell for the same audience;
  - a channel change mid-campaign;
  - an edited hook keeps its fact (`opened_with` isn't in the PATCH model);
  - posts made before `opened_with`;
  - revisits;
  - drafts without a cell rotate and never ask;
  - words are only saved facts or the structure's own first step;
  - every reviewed structure asks differently.
- **(a), CTA:** one default per cell, and no draft takes a CTA whose condition we lack.
- **(b):**
  - the handoff's place for each eligibility;
  - a place or venue through an earlier post's seller link (`http://www.` and trailing-slash
    spellings included), a setup post's offer page and the saved offer page;
  - a venue shop link gives way to the next one, or to none;
  - a place saved on another campaign;
  - venue host matching, lookalike spellings, parity with both pages' lists;
  - Home's data and the weekly email.

## Mutations

Script: `/Users/nav/muse-worktrees/.coordinator/mutations/campaign_drafts_mutations.py`. Log:
`/Users/nav/muse-worktrees/.coordinator/logs/campaign_drafts_mutations.log`. Each mutation
replaces one exact snippet, runs its named focused test, and restores the file from an
in-memory copy (never `git checkout`). Every run gets an empty bytecode cache.

**12/12 caught** on `b90290f`. Both files were restored byte for byte, and the unmutated file
passed 49/49.

| # | Mutation | Caught by |
|---|---|---|
| CD-M1 | another angle's fact reused once the facts run out | `test_no_two_structures_share_an_opening_over_a_whole_campaign` |
| CD-M2 | no ask: a structure with no fact left opens with nothing | `test_with_no_saved_facts_each_structure_asks_its_own_step` |
| CD-M3 | only this campaign's posts count | `test_a_second_cell_for_the_same_audience_opens_with_another_fact` |
| CD-M4 | `opened_with` ignored, so an edit frees the fact | `test_a_sellers_edit_never_frees_a_fact_for_another_structure` |
| CD-M5 | the CTA rotates again | `test_no_draft_takes_a_call_to_action_that_needs_a_fact_we_lack` |
| CD-M6 | the default CTA is just the first one | same |
| CD-M7 | a venue host address can be the buyer's link | `test_a_place_to_share_never_arrives_through_another_source` |
| CD-M8 | a saved place can be the buyer's link | same |
| CD-M9 | places matched exactly (scheme, `www.`, slash) | `test_a_place_saved_on_another_campaign_is_never_a_buyer_link_either` |
| CD-M10 | only the first campaign's places count | same |
| CD-M11 | only the first shop link is tried | `test_a_venue_shop_link_gives_way_to_the_next_shop_link_or_none` |
| CD-M12 | venue hosts matched as substrings | `test_venue_hosts_match_whole_names_and_subdomains` |

## Open (for the coordinator and Nav)

> **Item 1 is fixed (Dec 25, `claude/lucid-hypatia-g8xkb9`).** `firstBuyerLink` in `today.js`
> applies the server's rule to all three paths: the offer page, then each saved shop link, never
> a venue host or a place saved on any campaign, else no link. Nine browser cases in
> `tests/test_create_buyer_link.py`; 7/7 mutations caught, the old code included.

1. **Create's campaign fallbacks have no venue or place check (a page; not changed here, no
   static files in this scope).** In `src/api/static/today.js` at `9382e5a`:
   - the setup post path, line 3463: `matchedSetupPost.offer_source_url || state.shopWebsiteUrl`;
   - the plain campaign handoff, line 3544: `safeURL(offerPage || state.shopWebsiteUrl)`.

   On `2e05851` these are lines 3681 and 3762. A facebook.com offer page or an instagram.com
   shop link becomes Create's link there. The profile item path (line 3589, 3810 on
   `2e05851`) is the same.

   **Fix:** run these through the starter's `starterBuyerLink` (`today.js` line 192 on
   `2e05851`) and skip the campaign's saved places. Server-built campaign posts are covered by
   this branch.
2. **A seller can type a place to share into a post's link by hand** (PATCH, `seller`). The
   server keeps it for that post and never carries it forward. `scripts/research_quality_check.py`
   flags a saved place there as a hard failure.

   **Product call:** refuse it with a plain sentence? An Instagram-DM seller or an event
   organiser may want such a link.
3. **New seller-facing words for Nav's review.**
   - The bracketed asks come from the cells' reviewed steps, for example "[Title: the idea
     (e.g. a reading nook print)]" and "[The client's problem in the first 140 characters]".
     They show in Create's hook field and in the weekly email's Post row.
   - They keep the cells' character guidance (140, 125, 50). These are instructions, not
     claims.
4. **Two saved facts still give two drafts the same two sentences in another order** (services
   and author: the opening differs, the body is the other fact).
   - More saved facts would help: buyer searches, the offer title, or a reviewed map from each
     structure's first step to the fact that fits it. For example, LinkedIn's "the client's
     problem" fits `why_they_buy` better than `what_to_make`.
   - Not done: it is new wording and an editorial call.
5. **The newsletter cell's default CTA** "Read [book] / Get [book]" fills as "Read The Cedar
   Lighthouse Mystery / Get The Cedar Lighthouse Mystery": two alternatives on one line. This
   is cell wording, unchanged.
6. **Merge note.** The next-change subagent also edits `src/services/campaigns.py`
   (`def next_change`). This branch touches the constants under `BUYER_LINK_SOURCES`, new
   helpers just above `create_post`, and `create_post` itself. No overlap is expected.
