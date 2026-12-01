# Antigravity brief: setup v2 and Create from the profile (Dec 1, Phase B)

> **Plan v2 (Dec 1):** read `docs/launch/PLAN_V2_DEC01.md` first. Where it differs from this doc, it wins.

Coordinator: Claude. Do this **after** `antigravity-author-walkthrough-nov30.md`.

Read first:
- `docs/launch/MEMORY_PROFILE_PLAN_DEC01.md` (sections 2, 3 and 5);
- `docs/launch/DESIGN_REVIEW_DEC01.md`, findings 003, 004, 007 and 008;
- `docs/launch/codex-memory-profile-dec01.md`, the API you build on.

  If Codex's branch hasn't merged, build against its fixtures and the response shapes in its
  report. Claude merges Codex first.

## Why

A non-marketer should give one link, check what Muse learned, and get a post. Today setup is four
steps, and Create can open on a failure panel with six controls (design review goodwill: 15/100
from the guest home to a first post).

## Branch

`gemini/setup-v2-dec01` from `origin/claude/ux-gap-ad-loop-nov17` at its tip. Open a PR into that
branch when done, with nothing uncommitted.

## Build

1. **Setup (`welcome.html`, `welcome.js`, `welcome.css`; Claude hands these over for this brief,
   except the home code in `welcome.js`: `syncFirstMoveCard` and everything that renders
   `index.html`).**
   - **Screen 1: "Where can Muse see your work?"**
     - One field that takes a website, an Etsy, Shopify, Amazon author or Bookshop page, a YouTube
       channel or an Instagram handle.
     - "What do you make?" (the four kinds, guessed from the link).
     - One button: "Read my pages (free)".
   - **Screen 2: progress lines while it reads.** "Found 14 prints with prices", "Found your About
     page", "Found Instagram @…". Never a spinner alone. A blocked site gets one line and "Add my
     items myself".
   - **Screen 3: "Here's what we learned."** Up to six cards from `GET /api/v1/profile`.
     - Each shows its source link and **Looks right / Edit / Remove**
       (`POST /api/v1/profile/entries/<id>`).
     - "What people say" is hidden when empty.
     - "Who it's for" says it's a guess.
   - **Screen 3a: "Help us fill in the gaps"** when `completeness.sparse` is true (Nav's D2).
     - It comes before the cards, and the seller taps instead of typing.
     - Each gap shows its pre-filled suggestions as chips: confirm, adjust, or add your own.
     - Gaps include one more link (Instagram, Etsy, Amazon author, YouTube) and an optional
       sentence in their words; the existing voice note can fill it.
     - Answers post to `POST /api/v1/profile/answers`.
     - Then Screen 3, now filled.
   - **The goal chip (Nav, Dec 1):** at the top of Screen 3 (or 3a), "Looks like you want <goal>
     (we saw <evidence>) · Change". It uses `goal_inference`, pre-selected, one tap to change. The
     kinds include a creator (YouTube, podcast, newsletter, social).
   - **Screen 4: "Three things to start with"** from `recommendations`. "Make this post" opens
     Create filled in.
   - **Profile, later (Nav's D3):** after this lands, a Profile page (the nav item) edits the same
     cards and gaps at any time. It may reuse "What Muse remembers".
   - **What moves out of setup:** socials, competitors and weekly time become suggestions inside
     the profile, not required steps.
     - `onboarding.business_type`, `creator_kind` and the existing build route keep working.
     - `/welcome?edit=1` opens the profile.
     - Guests keep the sign-up handoff (`muse.signup_handoff.v1`).
2. **Create (`/today`, your files) opens on the profile's post.**
   - The item is the top accepted `offer.*` / `books.*` / `services.*` entry. A proposed one may
     fill the draft, labelled "from your pages".
   - The opening line and words use the accepted voice traits and samples.
   - A failed import is one line ("We couldn't read your shop. Add an item yourself"), not the
     panel.
   - One edit control at the top, not three ("Edit details", "Edit", "Change item").
3. **Words.**
   - **Never on these screens:** "run", "crawl", "watchlist", "digest", "handoff", "placement" or
     a model name.
   - **Costs:** "Free", or "Uses 1 of your 3 analyses".
   - **For authors:** keep your walkthrough's book wording.

## Style

Use direction C, "Clear" (`DESIGN_DIRECTION_DEC01.md`, Nav's choice): Figtree, forest primary, mint surfaces, pill buttons, tap-to-answer chips and one question at a time on a phone. Build from DESIGN.md's tokens once it lands; until then, use those values as CSS custom properties in one place.

## Rules

- **Calls per page:** `tests/test_api_calls_per_page_e2e.py` ceilings do not go up.
- **Data:** the sample shop is unchanged; the own workspace never shows the sample.
- **First-visit import:** the rules in AGENTS.md section 12 hold.
- **Never invented:** quotes, prices, audiences or numbers.
- **Local only:** browser tests on `127.0.0.1`; no deploys or settings.
- **Scope:** ask Claude before touching `index.html`, `muse-shell.js` or the home code in
  `welcome.js`.

## Tests

- **Add** `tests/test_setup_v2_e2e.py`, at 375 px and 1440 px, for the art, consultant and author
  fixtures:
  - one link reaches the profile in at most 2 clicks;
  - every card shows a source link;
  - "Looks right", "Edit" and "Remove" persist after a reload;
  - the 3 recommendations show, and "Make this post" opens Create on that item;
  - Create's opening line field is in the first 900 px on a phone;
  - a blocked site shows one line and "Add my items myself";
  - a sparse site shows "Help us fill in the gaps" with chips already chosen, and answering
    fills the cards;
  - none of the banned words appear on the setup screens.
- **Update, never weaken:**
  - the onboarding, setup-edit, first-visit-import and walkthrough tests;
  - the guest sign-up handoff test.

## Mutation checks (each must fail, then restore)

1. Show a card without its source link.
2. Use a dismissed entry in Create.
3. Put the four-step setup back.
4. Show the import failure panel instead of one line.

## Report

`docs/launch/ANTIGRAVITY_SETUP_V2_DEC01.md`:
- screenshots at 375 px of each setup screen and of Create;
- clicks from the link to the first post;
- the gate, both audits, 8 contracts and the 4 mutations.
