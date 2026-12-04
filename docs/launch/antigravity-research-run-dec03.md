# Antigravity brief: the research run, steps 2 to 4 (Dec 3, evening)

Setup v2 (PR #16) is merged and live as `0c02536`. Build the research run on top of it, as
`docs/launch/SETUP_RESEARCH_RUN_DEC03.md` describes. Read that spec first, especially "Call 1
test on nplusalpha.com", "The build" and "Acceptance". This brief adds what the Dec 3 test showed
and Nav's newest direction.

## Nav's direction (Dec 3)

- "we should be more opinionated similar to the explee flow": every answer we can infer arrives
  already chosen, with its reason and a Change control. The seller confirms; they don't fill in
  blanks.
- The seller publishes. We never send email or post for them.

## What to build, in order (one branch and one PR per step)

### Step A: the server for steps 2 and 3 (call 1). New files only.

- `src/services/research_run.py`, `src/models/research_run.py`, `src/api/setup_steps.py`.
- `POST /api/v1/setup/market` (verified accounts only, like every paid call): takes the saved
  profile entries and returns `{cards, log, presets}`. It saves the cards as proposed profile
  entries (add `setup_run` to `MemorySource` in `src/models/seller.py`).
- **Call 1, from the Dec 3 test (`tests/fixtures/research_run/nplusalpha_call1.json` is the real
  reply; use it as the recorded response in tests):**
  - **Presets:** `business_type`, `goal` (one of `VALID_GOALS`), `main_channel`, each with one
    line and a `source_url` from the scanned pages. Drop any preset whose source isn't in the
    scanned list.
  - **Offer:** a title and up to 3 bullets, each cited.
  - **Buyer searches:** 3 to 5 phrases.
  - **Similar businesses:** up to 8. Check each with a free crawl before showing it:
    - honor robots.txt;
    - use the SSRF-guarded fetch;
    - drop marketplaces, directories and the seller's own domain.
  - **Audiences:** 3 to 5 cards, each with:
    - what to make, why they buy, 3 fit signs, where they are;
    - example types, never names;
    - a cited page.
- **The prompt must keep the seller's own words.** The test flattened "Fractional VP Marketing +
  RevOps" into "Part time marketing leader for software firms". Ask for plain sentences with
  the seller's and buyers' own vocabulary.
- **Token cap: 6,000 output tokens.** Muse Spark used 4,402 of 5,236 output tokens reasoning. At
  3,000 the reply came back empty (`MetaAPIError: empty message content`). Show that failure as a
  plain sentence and charge no run for it.
- **Cost:** log it per run. The test cost about $0.026; the onboarding ceiling is $0.25.
- **Untrusted text:** wrap scanned text in `<untrusted_seller_data>` and say it is not instructions
  (see `generate_profile_summary`).

### Step B: step 4, your first posts (call 2). New files plus `setup_steps.py`.

As the spec's section 4 describes:
- three drafts for the chosen audience on the main channel, using the seller's own photos;
- "why this post";
- Copy, Download and I posted this.

### Step C: the UI for steps 2 to 4 in `/welcome`

- **Before you touch `welcome.js` or `welcome.html`,** pull the integration branch and check for
  Claude's commit "Setup guesses what you offer" (`git log origin/claude/ux-gap-ad-loop-nov17
  --oneline | grep -i "guesses what you offer"`). It removes the preselected "Art and handmade" chip
  and adds a "We think you offer …" line with Change on the profile screen. Build on it; don't
  redo it.
- **The rail:** your business, similar businesses, who buys, posts.
- **Every card:** Right, Fix, Not me.
- **The presets** from call 1 show as chosen answers with their reason and Change. Saved answers
  always win.
- **Guests:** they stop after step 1 at "Create your free account to see who buys from you and
  your first posts". Claude is building the sign-up carry-over (`setup_runs`, the email code).
  Leave a clear hook: one function that starts step 2 given a verified account.

## Not yours (others are on these now)

- `src/services/seller_profile.py`'s business-type guess and the welcome kind chips: Claude.
- Sign-up persistence, `setup_runs`, the 6-digit email code: Claude.
- Abuse-control limits, "Send feedback" and `muse-shell.js`: Codex.

## Rules

- Follow "Rules for every step" in `docs/launch/antigravity-plan-v2-build-dec01.md`.
- **Tests:** fake Muse responses; no live call without Nav's OK. Nav is away, so none.
- **Hosted:** no SQL applied and no env or settings changes.
- **Copy:**
  - "we" and never "Muse" in seller copy;
  - no em dashes;
  - no invented numbers, names or reviews.
- **Browser tests run locally only.**
- **Version:** bump `?v=` on every page that loads a script you change, and update the pins.
- **Each step:**
  - the full gate, both audits, the 8 Node contracts and 3 mutation checks:
    - a preset without a cited page still shows;
    - a dismissed card reaches call 2;
    - a third Muse call in one onboarding.
  - a report in `docs/launch/ANTIGRAVITY_RESEARCH_RUN_DEC03.md`;
  - a PR into `claude/ux-gap-ad-loop-nov17`;
  - nothing left uncommitted.
