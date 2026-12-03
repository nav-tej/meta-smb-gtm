# Antigravity brief: build plan v2 (Dec 1). Codex is out, so this covers Codex's parts too

Coordinator: Claude. Nav approved plan v2 on Dec 1 ("approving the plan changes for now").
**`docs/launch/PLAN_V2_DEC01.md` is the spec;** where an older brief differs, plan v2 wins. The
author walkthrough is deferred: plan v2 starts with visual makers, and authors keep neutral
wording.

## Status (Claude, Dec 2)

- **Merged into integration:**
  - **PR #10:** the author walkthrough.
  - **PR #11:** Phase A, the profile:
    - extraction v2;
    - `/api/v1/profile` with `scan`, `entries/<id>` and `answers`;
    - completeness and gaps with suggestions;
    - recommendations;
    - goal inference;
    - the summary behind `PROFILE_SUMMARY_LIVE`.
- **Claude's fix on top (`7176981`):** the paid summary now runs only for a signed-in, verified
  seller.
- **Step 2 is therefore only what's still missing:**
  - **`POST /api/v1/profile/accept`:** batch accept.
  - **The interview API:** a scripted adaptive question plan by kind and goal; each question
    carries the pre-analysis guess with evidence and 2 alternatives; answers become entries with
    `source: interview`.
  - **The competitor snapshot:** verified suggestions and progressive free checks.
  - **Lineage tags** on drafts and outcomes.
  - **Cost:** logging per onboarding call, the daily trial pool, the $0.25 target and $0.50
    ceiling.
  - **Deploy:** `vercel.json` `includeFiles` gains `data/playbooks/**`.
  - **The per-account spend SQL:** not applied, and it updates `account_deletion.sql`.
- **Step 1 is done by Claude (`716fd48`):** `DESIGN.md` (gstack spec format) and `src/api/static/tokens.css` (`--gs-*` variables), kept in step by `tests/test_design_tokens.py`. Use those variables in setup v2. The Figtree WOFF2 files land once Nav OKs the download; until then the system fallback applies.
- **Fonts:** Figtree is self-hosted (`src/api/static/fonts/`, with `OFL.txt`). Load
  `/static/tokens.css` on the pages you rebuild.
- **Playbook v1 is ready (`691a918`):**
  - six curated cells in `data/playbooks/`;
  - `src/services/playbooks.py`: `find_cell(channel, goal, kind)`, `cells_for(kind)`, and
    `lineage_tag(cell, structure_id, model_id)`.
  - **Use them for the first post:** pick the cell from the seller's main channel and the
    inferred goal. Show "why this post" from the cell's strategy and structure name, and store the
    lineage tag with the draft (plan v2: built from day one).
- **Setup v2 (step 3):** if you started it on the earlier brief, keep going, but follow plan v2:
  insight first, as the interview.

## Dec 3 pivot: build setup v2 as the research run

Nav ran Explee's onboarding on his mom's site and asked us to model ours on it. **Build setup v2 from `docs/launch/SETUP_RESEARCH_RUN_DEC03.md`**: rail and main layout, four steps (read your site, your offer and similar businesses, who buys, first posts), real log lines, Fix on every card, sign-in between steps 1 and 2. Keep what fits from your uncommitted setup v2 work. The chat interview is dropped.

## Nav's Dec 3 test of his own workspace (acceptance for setup v2)

Nav signed in to his consulting workspace (nplusalpha.com, `services`). Nothing used his website.
- **Before:**
  - "Your context" was empty;
  - the post he was offered was not one of his offers.
- **Claude fixed (`seller-memory.js` 20261203-cl1):**
  - the artist examples ("autumn gift prints", "Meadow Mist 8x10 Print", Etsy);
  - the greyed-out YouTube channel import.
- **Setup v2 must close the rest.** For a services seller who finishes the interview:
  - **`/today`:**
    - opens on their top offer from the profile (for example a consulting call or growth
      evaluation), not "choose a service or offer";
    - "why this post" names the playbook cell.
  - **Home "Your context":**
    - goal, target buyer and featured offer come pre-filled from the accepted profile entries;
    - each field shows "From your website" with Change.
    - Claude wires this in `seller-memory.js` once your profile entries land; tell Claude the
      entry keys.
  - **No Muse call is needed for any of this:** the profile scan is deterministic and free.
- **Test it:** use a services fixture site with two service pages and an about page.

## Order: one branch and one PR per step, each from the integration tip after the last merges

1. **`DESIGN.md` and tokens** (`gemini/design-md-dec01`). Plan v2 item 10, style C.
   - **Type:** Figtree, self-hosted Latin-subset WOFF2 (400 / 600 / 800, SIL OFL), in
     `src/api/static/fonts/`. No Google CDN.
   - **Colour:**
     - forest `#0f4d2e` only for the one primary action;
     - white and stone `#f6f6f4` around artwork;
     - mint `#eef7ea` only on small status pills;
     - ink `#0f2a1d`;
     - semantic success, warning and error.
   - **Type scale:** 14 / 16 / 18 / 22 / 28 / 36.
   - **Shape and spacing:** pills, 16 px card radius, a 4/8 spacing scale.
   - **Components:**
     - Button (primary, outline, text);
     - Chip;
     - Chat bubble and quick reply;
     - Fact card (source, confidence, Right / Fix / Not me);
     - Competitor row;
     - Post card (image-first);
     - Warning note;
     - empty, loading and error states.
   - **Deliverables:** `src/api/static/tokens.css` with CSS custom properties, and a `DESIGN.md`
     in the repo root. No page restyle in this step.
2. **The profile and interview backend** (`gemini/profile-interview-dec01`). This is Codex's
   `codex-memory-profile-dec01.md` as amended by plan v2 items 1, 2 and 5, the onboarding cost
   cap, and spend guardrails.
   - **Extraction v2 and recommendation rules:** deterministic.
   - **`POST /seller-memory/scan`:** returns the profile payload, for guests too.
   - **`POST /api/v1/profile/accept`:** batch accept.
   - **Pre-analysis:** onboarding Muse call 1 suggests an answer with evidence for every interview
     question, plus 2 or 3 verified similar sellers. Interview call 2 extracts the free text.
     - At most 2 calls.
     - Trimmed input of about 6K tokens; output caps of about 1,200 and about 600.
     - Verified email only; a separate daily trial pool (default $5 a day).
     - A target under $0.25 per user and a ceiling of $0.50.
     - Log the actual cost per onboarding.
   - **The interview API:** a scripted adaptive question plan by kind and goal; answers become
     entries (`source: interview`); the transcript is not stored.
   - **The competitor snapshot:** progressive free checks through `scan_guard`, and the
     channel-insight line from rules.
   - **Inferred goal:** `goal_inference` with evidence.
   - **Images:** through `/api/v1/product-reference` (same origin).
   - **Lineage tags** on drafts and outcomes: `{playbook_version, prompt_version, cell_id,
     variant_id, model_id}`.
   - **Config:** `vercel.json` `includeFiles` gains `data/playbooks/**`.
   - **Per-account spend SQL** (free ceiling; paid cap at 40% of the plan price):
     - a new migration plus rollback, **not applied**;
     - it updates `account_deletion.sql` in the same PR.
   - **Fakes only:** no live Muse calls in tests.
3. **Setup v2, insight first, as a 5 to 10 minute AI interview** (`gemini/setup-v2-dec01`):
   - Screens per plan v2 item 1, in style C.
   - **Screen 1:** honest inputs, plus the no-website path (one photo plus a bio or chips).
   - **Progress lines** while reading.
   - **The chat:** grounded in what we read; every question pre-filled with our guess, its
     evidence and 2 alternatives; "Not sure, help me think"; voice picked from 3 versions of
     their own sentence; skip, stop and resume.
   - **The summary:** "Your context" and "Your competitive picture" with one "Looks right".
   - **Then "Make my first post from this"** on Create, saying how the context shaped it.
   - **Three-tab nav** (This week, Results, Profile) in `muse-shell.js` once this lands.
     Claude hands over `index.html`, `welcome.*` and `muse-shell.js` for this step.
4. **The spend guardrails UI** (`gemini/spend-guardrails-dec01`):
   - "Uses 1 of your N creations this month" before costly actions;
   - the 50% and 80% notes;
   - the pause at 100% with free drafting kept;
   - the "Still going?" check after 10 paid actions in an hour.

## Rules for every step

- **Hosted changes:** no live Muse calls in tests (fakes), no SQL applied, no env, Vercel,
  Stripe or Supabase changes, no deploys.
- **Never invented:** facts, reviews, prices, audiences or numbers.
- **Etsy and Instagram stay blocked hosts.**
- **Calls per page:** `tests/test_api_calls_per_page_e2e.py` ceilings do not go up.
- **Data:** the sample shop is unchanged; the own workspace never shows the sample.
- **Copy:** seller-facing copy says "we" or "your profile", never "Muse" (plan: platform
  direction).
- **Each step has:**
  - tests at 375 px and 1440 px;
  - the mutation checks named in its source brief (or 3 of your own: a guess without
    evidence, a third model call, a dismissed fact used in a post);
  - the full gate (`BILLING_PGLITE_DIR` set), both audits and the 8 Node contracts;
  - a report in `docs/launch/ANTIGRAVITY_<STEP>_DEC01.md`.
- **Commits:** commit and push after each checkpoint, and leave nothing uncommitted. Open a PR
  into `claude/ux-gap-ad-loop-nov17` per step and tell Nav "done" with the PR link. Never push to
  `main` or the integration branch.
