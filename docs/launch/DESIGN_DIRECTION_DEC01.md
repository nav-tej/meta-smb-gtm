# Design direction and next steps (Dec 1)

> **Plan v2 (Dec 1):** read `docs/launch/PLAN_V2_DEC01.md` first. Where it differs from this doc, it wins.

**Inputs:**
- `DESIGN_REVIEW_DEC01.md`: design C, AI slop C, no type system, cards everywhere.
- `MEMORY_PROFILE_PLAN_DEC01.md`.
- The `popular-web-designs` skill in NousResearch/hermes-agent (MIT; it credits
  VoltAgent/awesome-design-md). That skill catalogs 54 real brands' systems.

**Rule:** we borrow principles, never a brand's look. Muse must not resemble Airbnb, Notion or any
other brand, and we copy no template text.

## Decision (Nav, Dec 1): direction C, "Clear"

Nav compared four directions on the same seller's week
(https://claude.ai/artifact/Q8CBawQshnSM1QW1HJi5h1, private to Nav) and chose **C, "Clear"**: "C
also feels better and simpler".

- **Feel:** big plain sentences, big buttons, and tap-to-answer chips, one question at a time.
- **Type:** Figtree (SIL OFL, self-hosted WOFF2), weights 400 / 600 / 800. The heavy weight is only
  for the one line that matters on each screen.
- **Colour tokens to start from:**
  - ink `#0f2a1d`;
  - primary forest `#0f4d2e` (white text on it passes AA with room);
  - surface white;
  - soft surface mint `#eef7ea`;
  - selected `#c9efb6`.

  Semantic success, warning and error colours are separate from these.
- **Shape:**
  - pill buttons;
  - 16 px radius on the few cards that are the thing you act on;
  - 1.5 px outlined chips.
- **Keep from A:** the seller's own photo stays prominent inside the post card, so it doesn't read
  as a bank app. A distinctive mark comes with the final name.
- **Next:** DESIGN.md is written from this direction first, and setup v2, the home and the weekly
  pack build on it.

## Where Muse sits today

The review found the "first AI look":
- cream ground, a serif display and a terracotta accent;
- the system font for everything else;
- cards for everything.

That's close to the catalog's "Claude" entry (warm terracotta, editorial). For a seller who isn't a
marketer it reads as a tool to study, not a helper.

## What to borrow, and from whom (principles only)

| Need for our seller | Reference in the catalog | Principle we take |
|---|---|---|
| Their work is the hero | Airbnb (photography-driven, warm, rounded), Pinterest (image-first) | The seller's own photos lead every screen: the profile's "What you sell", the post preview, the home's post row. No decorative art, no stock images. |
| Calm reading of a plan and a profile | Notion (warm minimalism, soft surfaces), Mintlify (reading-optimised) | Layout without boxes: sections separated by space and type, not cards. Cards only when the card is the thing you act on (a profile card with "Looks right"). |
| Plain, trustworthy steps and costs | Wise (bright green accent, friendly and clear) | One green for the one action, plain numbers ("Uses 1 of your 3 analyses"), short sentences, nothing hidden. Our green (`#1b6e44`) stays. |
| Tap, don't type | Intercom (conversational), Airtable (friendly, structured) | The "fill in the gaps" step as chips and short questions, one at a time on a phone. |

**Not for us:** the dark developer looks (Linear, Vercel, Supabase), gradient-led brands (Stripe,
Cursor, Raycast), and full monospace (xAI, OpenCode). Each is right for its audience; ours is
creators on a phone.

## Next steps, in order

1. **DESIGN.md (Claude; Antigravity if Claude is out).** Run gstack `/design-consultation` to
   propose it, then write it in the repo root. It covers:
   - **One UI typeface:** DM Sans or Instrument Sans, self-hosted WOFF2 (SIL OFL). Fonts from
     Google's CDN would add a processor to the privacy page (`tests/test_legal_accuracy.py`).
   - **Weights and a scale:** weights 400/600/700 for hierarchy, and one scale: 14 / 16 / 18 / 22
     / 28 / 36 px.
   - **Display:** at most one display face for the H1 only, or none.
   - **Colour tokens:**
     - green primary;
     - warm neutrals that aren't cream;
     - one highlight accent used sparingly;
     - success, warning and error.
   - **Spacing, radius and shadow:** a 4/8 spacing scale, radii 8/12/16 by nesting, and shadows
     with an offset (no glows).
   - **Components:**
     - Button: primary, outline and text;
     - the This-week row;
     - Profile card (source link, plus Looks right / Edit / Remove);
     - Chip (tap to confirm);
     - Post preview (image-first);
     - one empty state, one loading state and one error state.
   - **The banned-words list** from the plan.
2. **The home (Claude's Phase C), on those tokens:**
   - "This week's plan" as rows without boxes, led by the post with the seller's photo.
   - A profile summary ("What Muse knows about you · Edit").
   - The teaching loop and stacked cards hidden for own sellers.
   - One H1, and a real type scale.
3. **Setup v2 and Create (Antigravity, Phase B), on the same tokens.** The profile cards show the
   seller's photos; the gaps step is chips.
4. **The guest home as one story, not a demo dump.** Three frames from the sample shop:
   - its page → "Here's what Muse learned" → this week's post.

   Then one button. The format gallery, the loop tiles and the full sample workspace move behind
   "Explore the full demo". Target: under 4 phone screens, from 7.6.
5. **Words:** run the `design:ux-copy` skill over setup, the profile and Create after Phase B
   lands; keep the banned-words test.
6. **Measure:**
   - Re-run gstack `/design-review` in regression mode against the Dec 1 baseline
     (`~/.gstack/projects/nav-tej-meta-smb-gtm/designs/design-audit-20261201/design-baseline.json`)
     after each phase. Target: design B, AI slop B, and goodwill above 60.
   - The PostHog funnel (sign-up → setup done → profile confirmed → first post copied → first
     result) once Nav OKs creating it.

## Optional, Nav's call

- **`/design-shotgun`** (gstack) generates several visual variants of the home or setup for Nav to
  pick from. It may need gstack's designer binary and an image model; check the cost before
  running it.
