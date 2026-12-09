# Antigravity: setup reads the link a creator actually pastes (Dec 9, round 5)

## Start only from

Start after you open your create-channels PR. You don't need to wait for Claude to merge it,
because this round shares no files with it. Start from the current integration tip only if this
prints `ready`:

```bash
git fetch origin && git merge-base --is-ancestor ee4bdfc origin/claude/ux-gap-ad-loop-nov17 && echo ready
```

Branch: `gemini/creator-links-dec09` from that tip. Open a PR into `claude/ux-gap-ad-loop-nov17`.

## Why

Plan v2's 10-creator test (5 artists or craftsmen, 3 consultants, 2 authors) starts with "paste
your link". For many creators, that link isn't their own website:

| Creator | Link they're likely to paste | Today |
|---|---|---|
| Artist, maker | an Etsy shop, an Instagram profile | `BLOCKED_SCAN_HOSTS`: "does not allow automatic reading", then "Add my items myself" or "Try another link". The link itself is dropped: not even the channel is saved. |
| Any creator | a link-in-bio page (one page of links to their shop, newsletter and socials) | read as a one-page site. Measure what setup shows. |
| Consultant | a LinkedIn profile | measure it (robots.txt, the response). |
| Author | a newsletter home, an Amazon author page or Goodreads | measure it. |

Only own-site links are scored today (the six-site scorecard). If setup shows nothing true about
the creator, the test's first question ("Is this right about you?") fails before the first post.

**Already fixed (Claude, `ee4bdfc`):** `scan_url` matched blocked hosts by substring, so a seller at
`artbybetsy.com` (it contains "etsy.com") was refused without a fetch. It now matches the host
or a subdomain. Keep that rule for any host you add.

## Do

1. **Measure first: a table of link kinds × what setup shows today.**
   - Run each kind through the local server (`POST /api/v1/profile/scan` on 127.0.0.1), with
     robots.txt honored, as in the scorecard rounds.
   - Kinds:
     - an own site;
     - a link-in-bio page;
     - an Etsy shop;
     - an Instagram profile;
     - a LinkedIn profile;
     - a newsletter home;
     - an Amazon author page;
     - Goodreads.
   - If a host's robots.txt disallows the page, record that as the result and don't fetch it.
   - Only Nav's two sites may be named or quoted in the repo. Describe the others generically and
     rebuild their shape as synthetic fixtures.
2. **A link we can't read still counts.**
   - **Keep the channel:** an Etsy, Instagram, Facebook, LinkedIn or Amazon link the seller pasted
     becomes a "Where you sell and post" entry (platform and handle, from the existing social
     extraction). The entry is marked as from their link, not as read.
   - **One honest line:**
     - It says what we couldn't read and why. The next step stays in place: "Try another link"
       (name two kinds that work, such as your website or your links page) or "Add my items
       myself".
     - Copy says "we", never "Muse", and has no em dashes.
   - **LinkedIn:**
     - if robots.txt or the response refuses automated reading, add `linkedin.com` to
       `BLOCKED_SCAN_HOSTS`, so the seller gets the line at once with no fetch;
     - a consultant's LinkedIn link becomes their `linkedin` channel (Create offers LinkedIn now).
3. **Link-in-bio pages.**
   - **Recognize one by its shape:** a single page that is mostly a list of outbound links to
     other hosts. Don't rely only on a host list.
   - **Then:**
     - every social, shop and newsletter link becomes a channel entry;
     - when one link is the creator's own website or shop on a host we can read, scan that site as
       the primary site, within the same 12-page budget.
   - **The second site:**
     - it is admitted before any fetch, like an `extra_urls` entry (`reserve_scan_crawls`, then
       `admit_scan_batch`);
     - its robots.txt and the SSRF checks apply;
     - if it's refused, keep the links page's result.
   - **The status line says what we read**, for example "We read your links page and
     quiltsbybetsy.com."
4. **Newsletter homes:**
   - read the About text and recent posts as the story and articles;
   - save the newsletter as the seller's newsletter channel (`email`), so an author's first post
     can default to the newsletter cell.
5. **Don't change:**
   - the 12-page cap, robots.txt handling, the SSRF checks, the rate limits or the admission rules
     (a followed site counts like any extra site);
   - what the scan saves, beyond the new channel entries.

## Tests

- **New synthetic fixtures** under `tests/fixtures/profile_sites/`:
  - `link_in_bio` (its own-site link leads to a fixture site, plus Etsy, Instagram and a
    newsletter);
  - `link_in_bio_blocked_site` (its own-site link's robots.txt disallows);
  - `newsletter_home`.
- **New `tests/test_creator_links.py`:**
  - each kind in the table;
  - a blocked link keeps its channel and makes no fetch;
  - the followed site is admitted before I/O;
  - a refused second site keeps the links page's result;
  - the 12-page budget holds across both sites;
  - `linkedin.com`, if you add it, uses the suffix match (`notlinkedin.com` is still read).
- **An e2e test on `/welcome`, at 375 and 1440:**
  - an Etsy link shows the honest line, both next steps and the saved channel;
  - a link-in-bio link shows "We read your links page and …";
  - no overflow at 375.
- Re-run the six-site scorecard: still 0 wrong on all six.

## Mutations (each must fail a test, then revert)

1. **The links page's own-site link isn't followed:** the link-in-bio test fails.
2. **A blocked link's channel isn't saved:** the blocked-link test fails.
3. **The followed site skips robots.txt:** the `link_in_bio_blocked_site` test fails.
4. **The followed site is fetched before admission:** the admission test fails.

## Rules

- Local server only (127.0.0.1). No SQL, env, Vercel or live Muse calls.
- Scans honor robots.txt. Never fetch youtube.com channel pages or feeds.
- No third-party site text in the repo: only Nav's two sites may be named or quoted.

**Your files this round:**
- `src/utils/sitemap.py`, `src/services/seller_profile.py`, `src/services/social_extract.py`;
- the scan parts of `src/services/seller_memory.py`;
- `src/api/intel.py`: only `BLOCKED_SCAN_HOSTS` and `scan_url`;
- `src/api/profile.py`: only the scan route (`/api/v1/profile/scan`);
- `src/api/static/welcome.*`: the blocked line, the next steps and the status line (bump the
  version and update the pins in `tests/`);
- tests and fixtures.

**Not yours:**
- **Your create-channels PR's files:**
  - `today.*`, `src/models/content_plan.py`, `src/services/content_plan.py`;
  - `tests/test_create_saved_channel_e2e.py`, `tests/test_today_destinations_e2e.py`,
    `tests/test_setup_loop_e2e.py`.
- **Codex's files:**
  - `scripts/creator_test_report.py`, `scripts/release_check.py`;
  - the message strings in `src/api/*.py` and `src/services/*.py` outside your scan route;
  - `lifecycle_email.py`, `research_run.py`, `usage_meter.py`, `scan_guard.py` and the SQL.
- **Codex's uncommitted draft** edits `src/api/profile.py` (its imports and
  `confirm_profile_entries`) and `src/api/intel.py`'s message strings. Keep away from those lines.

## Report

`docs/launch/ANTIGRAVITY_CREATOR_LINKS_DEC09.md`:
- the link-kind table, before and after;
- screenshots at 375 and 1440 of an Etsy link and a link-in-bio link on `/welcome`;
- the scorecard rerun;
- the full gate, both audits, the 8 Node contracts and the 4 mutations.

Commit and push after each part. Leave nothing uncommitted, then tell Nav "done" with the PR link.
