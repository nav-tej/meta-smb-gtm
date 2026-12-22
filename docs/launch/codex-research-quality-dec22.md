# Brief (Codex): a quality pre-check for setup research (Dec 22)

Coordinator: Claude. Nav asked on Dec 22 to keep Antigravity and Codex working.

**Why:** in the first days of the 10-creator test, someone scores each creator's first research
and posts against the rubric in
[CODEX_EFFICACY_GROWTH_DEC09.md](CODEX_EFFICACY_GROWTH_DEC09.md) ("Quality: a reusable
acceptance rubric"). A hard failure there, such as an invented price, the wrong offer or an
altered artwork, must be fixed before more creators see it.

This script lists the checkable problems in each saved workspace so the human scorer starts from
evidence. It never scores the five dimensions and never replaces the owner's answers.

- **Branch:** `codex/research-quality-dec22`, already checked out in your worktree at the
  integration commit that adds this brief.
- **One PR** into `claude/ux-gap-ad-loop-nov17`.
- **Committing:** if `git commit` fails in your sandbox, leave the work uncommitted and say so.
  Claude commits, pushes and opens the PR.

## Build `scripts/research_quality_check.py`

A deterministic, read-only check of a workspace's saved setup research and first posts.

**Input, two modes:**
- **Offline:** `--workspace <file.json>`, repeatable, for exported or fixture documents.
- **Operator:** `--cohort <file>`, reading production the way `scripts/creator_test_report.py`
  does. Reuse its readers, credentials rule (process environment only, never dotenv) and
  `outside_repo`. Don't copy them.

**Evidence:**
- **What counts:** what the seller's own pages and answers support. That means the saved profile
  entries the scan observed, each with its `source_url`, and the seller's own setup answers.
- **What doesn't:** inferred entries, and the model's own research text.
- **When evidence is missing:** if a workspace has no saved evidence, every check that needs it is
  `unknown`, never a pass.

**Hard flags** (the rubric's hard failures that code can see):
1. **Invented numbers.** These must appear in the evidence:
   - prices, percentages and star ratings;
   - customer, review, sale or stock counts ("only 3 left", "500 happy customers").

   Check every one in a post's hook, caption and call to action, and in audience and opportunity
   text. Normalise forms: "$45", "45.00" and "USD 45" are the same price.
2. **Unsupported claims.** Words like "bestselling", "award-winning", "#1", "guaranteed" and
   "proven" must appear in the evidence. Keep the list short and explicit.
3. **Wrong offer or destination:**
   - a post's `offer_ref` must resolve to a saved offer;
   - a post's link must be on the seller's own site or a saved campaign destination.
4. **Wrong channel.** A post's channel must be among the seller's saved channels or setup's main
   channel.
5. **The photo's origin.** An art or products post's `photo_url` must be one of the images the
   scan saved or the seller added. We can't see an altered image, but we can see where it came
   from.

**Soft flags:**
- an audience with no `source_url`, or one that isn't a page we read;
- two audiences that say the same thing (a plain token-overlap rule, tested);
- a similar business with no check date and no "unknown";
- copy over a channel limit, only where the code already defines one. Don't invent limits.

**Output:**
- one Markdown table plus a CSV, written only to `--out`, which must be outside every Git
  checkout;
- each row is a creator label from the cohort file (C1 to C10), never an email or account id;
- each flag gives the field, the exact text, the reason and hard, soft or unknown.

The output quotes creators' words, so it stays on Nav's Mac and never goes into the repo.

## Tests

`tests/test_research_quality_check.py`, offline only, with no network and no model calls.
- **Clean cases:** the three campaign fixtures in `tests/fixtures/campaigns/` and the setup
  research fixtures. Expect no hard flags. Where a fixture lacks evidence, the result is
  `unknown`.
- **Broken copies, built in the test:**
  - an invented price, a stock claim and a review count;
  - "bestselling" with no support;
  - an unknown `offer_ref`;
  - a link to another site;
  - a channel the seller never chose;
  - a photo URL the scan didn't save;
  - an audience with no source;
  - two duplicate audiences.
- **A false-positive guard:** a price that is on the seller's own page is not flagged.
- Refusing an `--out` inside a checkout.
- Missing evidence reads `unknown`.

## Mutations

List each one and the test it should fail. Claude runs them after committing your work.
- **M1:** drop the numbers check.
- **M2:** skip the evidence lookup, so supported numbers get flagged.
- **M3:** accept any channel.
- **M4:** allow `--out` inside the repo.
- **M5:** report missing evidence as a pass.

## Rules

- **Writes:** only inside your worktree.
- **Python:** `/Users/nav/meta-smb-gtm/.venv/bin/python`, with `DEMO_MODE=true
  META_MODEL_API_KEY= DEMO_KEY= YOUTUBE_API_KEY= PYTHONDONTWRITEBYTECODE=1`.
- **Lint:** `ruff check .` and `ruff format --check .` (venv ruff) must pass. Also run
  `tests/test_creator_test_report.py`.
- **Never:**
  - query Supabase, PostHog or Muse from here;
  - read `.env` files;
  - add secrets or real people's data (the repo is public).
- **Your files:** new files only, plus one line in section 4 of `CREATOR_TEST_KIT_DEC09.md`
  saying when to run the check. Antigravity is working in the frontend, `src/api/setup_steps.py`
  and `src/api/campaigns.py`. Don't edit them.

## Report

Write `docs/launch/CODEX_RESEARCH_QUALITY_DEC22.md` with:
- what each check reads and why;
- the fixture results;
- the tests you ran;
- the mutation list;
- anything you left out and why.

Your final answer repeats it briefly.
