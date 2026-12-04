# Antigravity brief: a seller's own workspace in four places (D3, Dec 4)

**Nav's decisions:**
- **D3, Dec 1:** "nav Home, Create, Results, Profile, after setup v2." Setup v2 shipped Dec 3.
- **Dec 4, on the own home:** "still stale content and dead sections here also the existing site
  experience is clunky and broken".

**What's already fixed (Claude, Dec 4, `claude/own-home-cleanup-dec04`):**
- the Ad results tab shows nothing until the seller's own CSV is in, then only their numbers;
- dead buttons, filler cards and developer copy are gone;
- `tests/test_own_home_full_workspace_e2e.py` walks `/` and every full-workspace tab.

**What's left is the shape.** The own home is still the hackathon page:
- a four-stage journey;
- an "Open full workspace" section with tabs;
- a lot of scrolling before anything a seller can act on.

## Build (one branch, one PR into `claude/ux-gap-ad-loop-nov17`)

A signed-in seller's own workspace becomes four short pages. The top nav reads **Home, Create,
Results, Profile**.

- **Home (`/`):** what to do this week.
  - The "This week's plan" card (changed, one move, the draft, log the result).
  - What changed at the sites they watch.
  - Nothing else.
  - In an own workspace, `#journey` stages and "Open full workspace" are gone.
- **Create (`/today`, with `/create` for custom posts):** unchanged.
- **Results (`/progress`):**
  - logged results;
  - **Ad results**: move the CSV upload, the table and the summary from `#tab-bids` here, keeping
    Claude's own-workspace path (`ownResultsFromMetrics`, no sample brief, cards hidden when
    empty);
  - "No ad running yet? Prepare your first ad" links to `/first-ad`.
- **Profile (new `/profile`):** what we know, and who you watch.
  - **Setup's profile cards**, with Looks right / Edit / Remove (reuse `/api/v1/profile`, `welcome.js`
    renderers or a shared module).
  - **The sites they watch**, each with its saved brief. "Analyze competitor" moves here from
    `#tab-intel`. Keep `sellerContextForAnalysis()` and the Ad Library links.
  - **"Edit setup"** links to `/welcome?edit=1`.
- **Digest and First ad** leave the own top nav. Their routes stay and they are linked from
  Results and Profile.
- **The sample shop and guests are unchanged in this PR.** The guest home gets rebuilt separately
  (`REVIEW_LOGGED_OUT_DEMO_DEC04.md`).

## Acceptance

- **`tests/test_own_home_full_workspace_e2e.py`:** extend it to `/`, `/progress` and `/profile` for the
  same four own accounts at 375 and 1440 px, with zero problems:
  - no sample terms;
  - no developer or model words;
  - no "No data yet" filler;
  - no buttons to hidden places;
  - no empty cards.
- **`tests/test_own_pages_no_sample_e2e.py`:** passes, with `/profile` added.
- **`tests/test_api_calls_per_page_e2e.py`:** ceilings hold, or are raised with the reason in your
  report. `/profile` gets its own ceiling.
- **The own CSV test** passes on `/progress`, not `/`.
- **The nav at 375 px:** four items, no overflow (`tests/test_signup_followup_e2e.py`).
- **The release checker:** `/profile` is added to the pages `scripts/release_check.py` checks, and
  `tests/test_release_check.py` is updated to match.
- **Screenshots** of each page at 375 and 1440 px in your report.
- **Mutation checks, each caught:**
  - the journey shown in an own workspace;
  - the sample brief sent with an own CSV;
  - a fifth nav item.

## Rules

- Follow "Rules for every step" in `docs/launch/antigravity-plan-v2-build-dec01.md`.
- Seller copy says "we", never "Muse". No em dashes. No invented numbers.
- Bump `?v=` on every page that loads a script you change, and update the pins.
- Browser tests run locally only. No SQL, env or settings changes, and no live Muse calls.
- Report in `docs/launch/ANTIGRAVITY_OWN_WORKSPACE_D3_DEC04.md`, then the PR. Leave nothing
  uncommitted.
