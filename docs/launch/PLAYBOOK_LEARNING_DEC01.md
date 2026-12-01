# The shared playbook: channel strategy that improves with use (Dec 1)

> **Plan v2 (Dec 1):** read `docs/launch/PLAN_V2_DEC01.md` first. Where it differs from this doc, it wins.

Nav, Dec 1: "for our product for each based on the aggregate research we must maintain a global
context around strategy for each channel for each type of goal and call to action and length and
example structure or content style to mirror so that the agent post recommendations improve over
time based on usage growth".

Builds on:
- `PLATFORM_DIRECTION_DEC01.md`: kinds, inferred goals, BYOK.
- `VALUE_LOOP_DEC01.md`: the weekly pack, results.
- `MEMORY_PROFILE_PLAN_DEC01.md`: the seller profile.

## 1. What it is

One versioned **playbook** the whole product reads when it recommends or drafts a post.
- **Keyed by:** channel × format × goal, with overlays by kind.
- **Channels:**
  - Instagram (feed, reel, story), TikTok, YouTube (Shorts, long), Pinterest;
  - Facebook, LinkedIn;
  - email newsletter, Google Business Profile;
  - marketplaces: an Etsy listing or sale, an Amazon author page.
- **Goals:** sales, leads, audience, readers, subscribers, sponsors, local.
- **Kinds:** artist, author, craftsman, solo services, services company, creator, mix.

**Each cell holds:**
- **Strategy:** one or two plain sentences ("Show the piece in use; one clear reason to act
  now").
- **Calls to action:** the options and when each fits. For example, on Instagram links aren't
  clickable in captions, so "link in bio"; email gets a direct link; Google Business gets
  "Call" or "Book".
- **Length:** hook and caption word ranges, video seconds, hashtag counts.
- **Structures:** named shapes to mirror, such as hook → detail → proof → call to action, or
  question → answer → offer, or behind the scenes → result → invite. Each has an id.
- **Style:** voice rules (first person, one emoji at most, specific hashtags).
- **Avoid:** for example fake urgency, invented reviews, more than one call to action, and claims
  the profile can't back.
- **Original examples:** short skeletons we write ourselves. Never text copied from other sellers or
  brands; we mirror patterns, not words.
- **Sources:** platform guidance and our aggregate research, each line cited.
- **Version, review date and confidence.**

## 2. Three layers, so it improves without drifting

1. **Curated (versioned in the repo):** `data/playbooks/<channel>/<format>.<goal>.json`, with kind
   overlays.
   - Hermes writes the first version from public platform guidance and our research.
   - It changes only through reviewed PRs.
2. **Learned (aggregate, automatic, numbers only):** for each cell, how each structure, call to
   action and length bucket performs across sellers, from outcome events.
   - **What it changes:** only the weights for choosing between curated variants, never the text.
   - **When it starts:** only once a cell has enough distinct sellers (default 20, Nav decides). It
     uses a simple explore and exploit (Thompson sampling) with the curated choice as the prior.
3. **Personal (the seller's profile):**
   - their voice, items and proof;
   - their own results and edits, as preference entries.

   The personal layer wins over the learned one for that seller.

**Weekly review:** a job turns strong learned patterns into **proposed playbook changes** ("For
`instagram.feed.sales` among artists, story → detail → link-in-bio beat question-led by 2× on
logged orders across 46 sellers"). Claude or Nav reviews them, then a PR bumps the version.

## 3. Signals (what "it worked" means)

- **Tags on every generated post:** playbook version, cell id, and variant ids (structure, call to
  action, length bucket). This uses the activation events that already exist.
- **Outcome ladder,** strongest first:
  1. a result logged (orders, bookings, sign-ups, copies sold, by goal);
  2. marked posted;
  3. copied or downloaded with light edits;
  4. heavily edited or regenerated (a negative signal);
  5. dismissed.
- **Seller edits are signals too:** shortened, call to action changed, hashtags removed. They're
  stored as deltas (lengths, which part changed), never as text, across sellers.

## 4. Privacy and fairness (non-negotiable)

- **Aggregates never contain text:** only cell ids, variant ids, counts and buckets. One seller's
  words, items or results are never shown to another seller.
- **Disclosure:** the privacy page says that anonymised, aggregated performance of posts improves
  recommendations, and sellers can opt out in Settings. `tests/test_legal_accuracy.py` must pass,
  and Nav reads the sentence before release.
- **Minimum cohort:** no learned weight below the cohort minimum. The sample shop and test accounts
  are excluded.
- **Competitor research feeds patterns only:** for example how often similar sellers post, their
  formats, and whether they run ads, from public pages under the robots rules. It never feeds
  their text as examples.

## 5. How generation uses it (any model, including BYOK)

The prompt gets the chosen playbook cell plus the seller's accepted profile entries and returns
structured output. It records the variant ids. The playbook is model-agnostic, so BYOK providers
use the same context. Evals check that drafts follow the cell (length, call to action, structure)
and break no "avoid" rule. They run on Hermes's reference sellers for every playbook version and
provider.

## 6. Build order and owners

| Step | Owner | What |
|---|---|---|
| P1 | Hermes | First playbook research: one doc per channel × goal with cited platform guidance, plus original skeletons (extends `hermes-reference-profiles-dec01.md`). |
| P2 | Claude | Turn P1 into `data/playbooks/*.json` v1, and the schema and loader (`src/services/playbooks.py`); generation and moves read it. |
| P3 | Codex | Outcome tagging and storage: `supabase/migrations/post_outcomes.sql`, **not applied** until Nav approves; aggregate-only stats; the cohort minimum; the selection weights; the weekly "proposed changes" report. |
| P4 | Antigravity | "Why this post" in plain words on each draft (e.g. "Short story + link in bio: works best for sales on Instagram"), the posted / result taps, and the opt-out in Settings. |

**Order:**
- P1 and P2 can start alongside the profile work.
- P3 after the profile (Phase A).
- P4 with the weekly pack.

## 7. Nav decides

- **Consent and wording:** the privacy sentence for aggregated learning, and whether the opt-out
  is on by default. Recommended: learning on, with a clear opt-out.
- **Storage:** applying `post_outcomes.sql` (hosted SQL).
- **Cohort minimum:** recommended 20 sellers per cell.
- **Human review:** whether playbook text changes always need a human review. Recommended: yes;
  only the weights move automatically.
