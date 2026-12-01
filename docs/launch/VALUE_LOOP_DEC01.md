# More value from what Muse makes: one weekly pack, where to share it, where to spend (Dec 1)

> **Plan v2 (Dec 1):** read `docs/launch/PLAN_V2_DEC01.md` first. Where it differs from this doc, it wins.

Nav, Dec 1: "how can we simplify and improve the user experience to drive more value considering
the outputs we generate and how we can help them improve distribution and optimize budget
allocations".

Builds on `MEMORY_PROFILE_PLAN_DEC01.md` (the profile) and `DESIGN_DIRECTION_DEC01.md`.

## The problem in one line

Muse makes many outputs on separate pages:
- the post (`/today`) and the custom studio (`/create`);
- competitor briefs and the Digest;
- moves;
- First ad;
- bid advice from a CSV.

The seller has to work out which matter, where each goes, and whether to spend money. A non-marketer
won't.

## 1. One weekly pack instead of many outputs

Every week (on the home, and by email once the Monday plan email ships) the seller gets **one pack
built from the profile and the week's move:**
- the post in the 2 or 3 shapes their channels need: feed image, story or reel cover, plain
  text;
- a 3-line email to their own list, when the profile found a sign-up;
- **when and where to share it:** "Tuesday evening on Instagram, Thursday as a story, Sunday by
  email";
- one "Copy" per piece, sized and worded for its channel (caption lengths, link rules), plus
  "Download all".

**Three places, not seven:**

| Place | Holds | Absorbs |
|---|---|---|
| **This week** | The pack and its schedule | Today, Create, the move, First ad |
| **Results** | What happened, where to spend | Progress, bid advice |
| **Profile** | What Muse knows | "What Muse remembers", setup edits |

These match decision D3's nav (Home, Create, Results, Profile).

## 2. Distribution (free first, the seller's own channels)

- **Pick at most two channels.** Use the ones on the profile, ranked by the seller's own logged
  results, then by where similar sellers post (competitor checks). Never a list of ten networks.
- **Repurpose one piece of work everywhere it fits.** One photo and one set of words become:
  - the post and the story;
  - a Pinterest pin, for art;
  - a Google Business post, for local services;
  - a marketplace refresh, for Etsy or Amazon: a new listing photo and a price check.
- **Use the levers the seller already has:**
  - an Etsy sale or coupon;
  - an Amazon author page update;
  - a booking link in the bio;
  - a pinned post.

  Muse prepares each one; the seller does it. Muse never posts.
- **Reminders:** a calendar file for the week's slots (`.ics`), and the Monday email. No
  scheduler and no posting access.
- **Close the loop:** "Posted? Where? What happened?" One tap after the slot:
  - Posted, Skipped or Later;
  - then orders, inquiries and clicks when known.

  Next week's channel and time follow what worked.

## 3. Budget (small budgets, plain, real numbers only)

- **Ask once, in the profile gaps:** "How much can you spend on ads a month?" with $0, up to $50,
  $50–200, More, and "Not sure". Weekly time is already asked.
- **Allocate by plain rules over the seller's own numbers.** No projections and no invented ROAS
  (the AGENTS.md product rule).

  | Budget | What Muse suggests |
  |---|---|
  | $0 | Organic only; the pack is the plan. |
  | Up to $50 | Boost the one post that already did best for free. Proof before paying. |
  | $50–200 | Run two posts side by side for a few days, then move the rest to whichever costs less per click, inquiry or order. |
  | Any budget | Keep most of it on what has worked, never all of it on something unproven. |

- **"What each $10 bought,"** shown only from real data:
  - the seller's logged results;
  - a Meta Ads Manager CSV export (the bid advisor already reads it);
  - later, the read-only Meta connection (`AD_CONNECT_ENABLED`).

  Advice is one of: Keep, Lower, Stop, or "Try this week's post instead".
- **"Turn this post into an ad":**
  - the audience is filled from the profile's accepted "Who it's for";
  - a budget preset ("$5 a day for 5 days");
  - the destination is the item's link;
  - the step-by-step copy goes into Meta Ads Manager.

  The seller launches it; Muse stays read-only.

## 4. Measuring value

- **Weekly use:** the share of sellers who copy or download the pack each week, at weeks 1, 2
  and 4.
- **The loop closing:** the share who log a result within 7 days of a pack.
- **For sellers who spend:** cost per result over their first 4 weeks, from their own numbers.
- **The PostHog funnel**, once Nav approves it: sign-up → profile confirmed → first pack copied →
  first result logged → week-2 pack copied.

## 5. Order and owners (after the profile phases A and B)

| Phase | Owner | What |
|---|---|---|
| D1 | Claude | The This-week pack on the home and Create: formats, schedule line, copy per piece. |
| D2 | Codex | Channel ranking from results and the profile, the schedule, `.ics`, the budget rules and the "what $10 bought" maths from logged and CSV data, the email in the pack. |
| D3 | Antigravity | Results: posted/skipped taps, "where to spend", Keep/Lower/Stop, and "Turn this post into an ad". |

**Nav decides:**
- **The money question:** whether to add the ad budget question to the profile gaps.
- **Calendar reminders:** whether to build the `.ics` reminders.
- **The Meta connection:** when to pursue the read-only connection (Meta app review), versus
  staying on CSV.
