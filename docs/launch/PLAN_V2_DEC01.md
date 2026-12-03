# Plan v2 (Dec 1): reconciled after Gemini's critique

> **Dec 3 (Nav): setup is now a research run modeled on Explee's onboarding, and the guest home must beat explee.com.** Spec: `docs/launch/SETUP_RESEARCH_RUN_DEC03.md`. It replaces the chat interview in item 1; everything else here stands.

Claude reconciled `GEMINI_PLAN_CRITIQUE_DEC01.md` (merged at `159e513`) into the plan. **This file
overrides the Dec 1 plan docs where they differ.** Claude verified Gemini's code claims:
- `BLOCKED_SCAN_HOSTS` in `src/api/intel.py`;
- `scan_url` turning "@handle" into an invalid URL;
- `SellerMemoryEntry.value` `max_length=320`;
- `vercel.json` `includeFiles` covering only `src` and `data/samples`.

## What changes

1. **Insight first, then the post (Nav, Dec 1).** This replaces Gemini's "post first". Nav: "i
   don't think the first thing on signup a user wants to do is post they want to understand the
   competitive insights and reference context summary that will guide the post creation and make
   sure it's curated correctly".

   The first screen after the link is the value moment:
   - **"Here's what we learned about you":** the reference context, curated.
     - Up to six short facts: what you sell (with photos and prices), who it's for, how you talk,
       what makes you different, what people say, where you sell and post.
     - **Each fact** shows its source page and a confidence mark ("we're not sure" on guesses).
       It's editable in place.
     - **The inferred goal** sits at the top: "Looks like you want more sales from your shop · Change".
     - **One "Looks right" saves it all**; any single fact can be fixed with one tap.
   - **"Your competitive picture":** 2 or 3 similar sellers. Each shows:
     - what they sell;
     - their prices next to yours;
     - how often they add new items (from their sitemaps);
     - where they post (links on their sites);
     - "See their ads" on Meta Ad Library and Google Ads Transparency (links only).

     **Plus one line of channel insight,** e.g. "All 3 are on Pinterest; you're not" or "2 of 3
     offer free shipping".
     - **Similar sellers come from:**
       - the seller's own picks ("Add one you know", as a paste or chip);
       - suggestions from the gated summary call (D1), **each verified before it's shown**
         (it resolves, isn't the seller, and robots allows reading). Never an invented shop.
     - **Checks:** they run free, through `scan_guard`. Results arrive progressively, so the
       profile shows at once and each competitor fills in as it's read.
   - **Then "Make my first post from this":** the post says how the context shaped it ("Your
     Meadow print, as a gift idea, because 2 of 3 similar sellers lead with gifts; for Instagram,
     where they post most"). One tap to copy.
   - **Tap budget:** link → (read, about 20 to 40 s, with live progress lines) → scan the insight
     screen → "Looks right" → "Make my first post" → Copy. About **4 taps** to a post that's grounded
     in curated context.
   - **Gaps:** at most 3 chip questions, only when a fact the post needs is missing.

   **The insight screen is delivered as a short AI interview (Nav, Dec 1).** Nav: "it can be an ai
   chat user interview similar to the known app user onboarding flow if we need to build a profile
   in that way ideally over 5-10 minutes max interview style".
   - **Shape:**
     - one question at a time, in a chat, with quick-reply chips and free text (style C);
     - a progress line ("about 6 minutes left");
     - skip any question; stop and resume later;
     - 5 to 10 minutes and roughly 8 to 15 turns, never more.
   - **Grounded, so it confirms rather than interrogates.** It opens with what we already read:
     "I read your site: 14 prints, $40 to $120, mostly landscapes. Right?" It walks through each
     fact and each competitor as a message, with **Right / Fix / Not me** chips.
   - **It asks only what the pages can't tell us:**
     - who buys;
     - which shops they see as competition;
     - where they post now;
     - what worked before;
     - their weekly time and ad budget;
     - one or two sentences in their own words, which become real voice samples.
   - **Output:** the curated profile entries (`source: interview`, accepted), the confirmed goal, the
     verified competitors and the channels. It ends on the summary ("Your context" and "Your
     competitive picture"), then "Make my first post from this".
   - **Cost and safety:**
     - **A scripted, adaptive question plan:** branching by kind and goal from rules, so most turns
       need no model call.
     - **At most 2 model calls:** one to pull structured facts from the free text, one optional
       follow-up. They come from the gated trial budget (D1 rules: verified email, a daily cap).
     - **Data kept:** the transcript isn't stored; only the extracted facts the seller approves
       are, plus the voice samples they mark as theirs. The voice-note option keeps the existing
       rule: raw audio is never saved.
   - **The fallback for sellers with no website** is this same interview with one photo.

   **Every question comes with our best guess (Nav, Dec 1).** Nav asked whether it should "analyze
   their link or shop before and suggest an answer for each … especially if a novice artist or
   author isn't able to easily start to articulate this".
   - **Analyse first, ask second.** Before the first message, a pre-analysis reads everything we
     have:
     - their pages: titles, descriptions, prices, About text, reviews, links;
     - the platform they sell on;
     - their channels;
     - the similar sellers we found.

     It drafts a **suggested answer for every question**, using the one gated summary call (D1,
     which moves here). Each suggestion carries its evidence and a confidence.
   - **Each question shows the guess as a pre-selected chip,** in the seller's kind's words: buyers
     or collectors (art), readers (books), clients (services), viewers or subscribers (creators).
     - **2 alternatives** sit alongside it, plus "Something else".
     - **"Why we think this":** the evidence behind the guess, for example "Your titles mention
       'gift' 6 times; your prices ($40 to $120) fit gift buyers".
     - **The seller just taps:** Right, another chip, or a quick edit.
   - **"Not sure, help me think"** asks one plain question instead: "The last time someone bought
     from you, who were they buying for?" The answer becomes the fact.
   - **Voice without the jargon.** We take one sentence from their own pages and show it in 3
     short versions (warm, expert, playful). They pick the one that sounds like them, and that sets
     the tone. Nobody is asked to "describe your brand voice".
   - **Guesses that come with a suggestion:**
     - who buys, reads or hires;
     - where they find you;
     - what makes you different;
     - price position;
     - the goal;
     - similar sellers (verified);
     - weekly time;
     - an ad budget, defaulting to $0 with an example.
   - **Guesses are labelled until confirmed.** They're never used as facts before that.
   - **We measure how many guesses sellers accept versus change.** That's the profile-quality
     metric now, and a signal for the learning loop later.
   - **The model budget is unchanged:** at most 2 calls (the pre-analysis, and an optional
     extraction of free text at the end).
2. **Honest inputs.**
   - **Screen 1 says:** "Paste your website, Shopify or Bookshop link".
   - **A first-class "I sell on Etsy, Amazon or Instagram (no website)" path:** one photo plus a
     bio or listing blurb, or three chips.
   - **YouTube:** only once `YOUTUBE_API_KEY` is live.
   - **Etsy and Instagram stay blocked hosts.** We honour their rules.
3. **Step 0 before any new feature: make production safe (Nav).**
   - Apply `abuse_controls.sql`, `digest_send_lease.sql` and `account_deletion.sql`.
   - Set `ABUSE_CONTROLS_DB_ENABLED=true`, `SCAN_CACHE_SECONDS=900`, `CRON_SECRET`,
     `RESEND_API_KEY` and `EMAIL_POSTAL_ADDRESS`.
   - Decide the Vercel plan before Dec 21: Hobby excludes commercial use.
4. **D1 (the profile summary call) is gated:**
   - verified email only;
   - a **separate daily trial budget**, isolated from paying customers' `credit_pool`;
   - at most 2,048 output tokens.
5. **Engineering fixes, folded into Phase A:**
   - **For guests:** `POST /seller-memory/scan` returns the profile payload, so guest setup works
     with no extra call.
   - **Batch accept:** `POST /api/v1/profile/accept`, with no per-card writes and so no version
     conflicts.
   - **Story text:** in a structured field, or widen `value`.
   - **Images:** remote `og:image` URLs go through the same-origin `/api/v1/product-reference` path,
     so `/today`'s canvas download isn't tainted.
   - **Deploy:** `vercel.json` `includeFiles` covers `data/playbooks/**`.
   - **Deletion:** **every new SQL migration updates `account_deletion.sql` in the same PR.**
6. **No shared research cache.** `research_cache.py` is per account and holds seller context. Any
   future sharing would be a new, separate cache of public competitor facts only.
7. **The wedge: visual solo makers first** (artists and craftsmen) for the first 50 paying
   sellers. Authors, services and creators keep working with neutral wording; no bespoke
   workflows yet.
8. **Real AI by default on the first 3 free posts** (the existing 3 free runs, no increase), not a
   buried checkbox, once Step 0's abuse controls are live.
   - **Starter is sold as the weekly deliverable:** "Weekly ready-to-post packs, AI visuals and
     Monday competitor updates (up to 20 AI creations a month)".
9. **Email is the retention engine. Pull it earlier:**
   - the Monday email carries **the post itself** (caption and photo) and **signed 1-tap links**:
     Posted / Skip / Got a sale or inquiry;
   - a Day-1 welcome if no post was copied on day 0;
   - a Day-3 one-tap check-in.
10. **Design: one reconciled `DESIGN.md` before Phase B or C writes CSS (Step 0.5).**
    - Figtree, self-hosted, 400 / 600 / 800.
    - Forest `#0f4d2e` **only** for the one primary call to action.
    - **Pure white and neutral stone `#f6f6f4` around all artwork and post cards.**
    - Mint `#eef7ea` only on small non-visual status pills.
    - These supersede the older lines in `DESIGN_DIRECTION_DEC01.md`.
11. **Navigation: three tabs.** This week (home and the post pack), Results, Profile. "Custom post"
    is a secondary link inside This week. This proposes replacing D3's four items, pending Nav's
    OK.

## Onboarding cost cap (Nav, Dec 1)

**Nav: "we will use a first muse call for onboarding to assess this and can use another as a part of
the interaction we want to cap the onboarding cost to <25 cents a user".**

- **Two Muse Spark calls at most per new account:**
  1. **The pre-analysis:** guesses with evidence for every interview question, plus the summary.
  2. **One during the interview:** extracting the free text and an optional follow-up.

  This replaces "D1: one summary call". The gating still applies: verified email, and a separate
  daily trial pool kept apart from paying customers' `credit_pool`.
- **A target of $0.25 per new user** (Nav: "that's the ideal token or spend budget goal or target
  per new user onboarding"), with a separate **safety ceiling of $0.50 per account** in the ledger
  that is never exceeded.
- **The price, checked Dec 1 (secondary sources; confirm on Meta's own rate card,
  developer.meta.com/ai/products/meta-model-api):** Muse Spark 1.1 to 1.3 standard is about **$1.25
  per million input tokens and $4.25 per million output tokens**, with cached input about $0.15 per
  million. Sources: eesel.ai's Muse Spark 1.3 pricing write-up; AI Weekly ("$1.25/$4.25 per M
  tokens"); InfoWorld on the 1.1 launch.
- **What the two calls cost at those rates:**

  | Call | Input | Output | Cost |
  |---|---|---|---|
  | Pre-analysis | about 6K tokens | about 1.2K tokens | about $0.013 |
  | Interview call | about 3K tokens | about 0.6K tokens | about $0.006 |
  | **Total** | | | **about $0.02 per user**, about a tenth of the target |

  Even ten times the tokens stays under $0.25.
- **What that leaves room for, within the target:**
  - **a richer pre-analysis:** more evidence, plus the competitors' facts, still under about $0.05;
  - **one Muse Image visual** for the first post, if its price fits the rest (check Muse Image
    pricing first).
- **Fix the reservation constant.** `src/clients/meta.py` reserves `SPARK_RESERVATION_MICROS = 250_000`
  ($0.25) per call, about ten times the real cost of a full 4K-token answer (about $0.02 plus
  input). That over-reserves the shared $100 pool for everyone.
  - Make the rates configurable: `SPARK_INPUT_USD_PER_M` and `SPARK_OUTPUT_USD_PER_M`.
  - Reserve from the capped token estimate; settle to the usage the API reports.
- **Still the same rules:**
  - token caps on every call, and structured JSON;
  - a call that would cross the ceiling is skipped, and the interview falls back to deterministic
    guesses;
  - log the actual cost per onboarding, and report the median and 95th percentile in the test.
    The target is a 95th percentile under $0.25.

## Spend guardrails per account (Nav, Dec 1)

Nav: "lets fix that budget issue for free users for a paid user it should be relative to their spend
cap but sessions should have soft guardrails or warnings or checks".

- **Done now (`795021e`, code only):** Muse Spark reservations are priced from each request
  (input size, output cap, list price, 2× margin) instead of a flat $0.25 per 4K block. The shared
  pool lasts about ten times longer at the same real spend.
- **Free users:** onboarding target under $0.25, with a ceiling of $0.50 per account (above).
  The ceiling needs a per-account total in the ledger: `muse_reserve_provider` checks the
  account's lifetime trial spend. That's SQL, so it's Codex's work and isn't applied without Nav.
- **Paid users:** a monthly AI spend cap **relative to what they pay**.
  - **Default:** 40% of the plan price. Starter at $12 gives about $4.80 of model spend a month,
    which is plenty at about $0.02 to $0.10 a draft.
  - **Paid runs stay the unit the seller sees.** The dollar cap is the backstop behind them.
- **Soft guardrails in a session (UI and checks, no hard stop until the cap):**
  - **Before a costly action** (an image, a long analysis): the cost in plain words, "Uses 1 of
    your 20 creations this month".
  - **At 50% and 80% of the monthly cap:** a quiet note and an email.
  - **At 100%:** paid features pause until renewal or an upgrade; free drafting keeps working.
  - **A busy session** (more than 10 paid actions in an hour): one "Still going? This session
    used 10 creations" check before continuing.
  - **Repeats:** an action already done with the same inputs reuses the result for free (the call
    cache that exists).
- **Owners:**
  - Codex: the ledger SQL for per-account caps, plus the account-deletion update, not applied
    until Nav.
  - Antigravity: the warnings and checks UI, in style C.

## Deferred until at least 50 paying sellers come back in week 2

These are designed (the docs stay as the later plan), not built:
- **BYOK:** keep only a clean Python `Protocol` around `MetaClient`; no UI, vault or legal text.
- **The kinds registry beyond today's 4 `creator_kind` values.**
- **The context network:** snapshots, canaries, noise, rebase and Undo UI, "Sellers like you also
  watch", benchmarks.
- **The auto-research engine and research routine:** `codex-auto-research-engine-dec01.md` and
  `research-agent-routine.md` are on hold.
- **Learned playbook weights,** and any playbook beyond about 6 cells.
- **`.ics` reminders and new CSV bid-advisor work.**

## Built from day one (cheap insurance for later)

- **Output lineage tags** on every draft and outcome: `{playbook_version, prompt_version, cell_id,
  variant_id, model_id}`. These are fields only; no new tables.
- **Static playbook v1:** about 6 cells (artists and craftsmen, authors, solo services × their two
  main channels) in `data/playbooks/`, curated, with Hermes's research as the source.

## The riskiest assumption, tested this week (asynchronously, through the interview)

- **The assumption:** solo creators will trust the context we build, publish a post made from it,
  come back in week 2, and pay $12/month.
- **The test:** 10 real creators (5 artists or craftsmen, 3 consultants, 2 authors; Nav sends the
  invites). **No phone calls.** Each one:
  - **Day 0:** pastes their link and does the AI interview, then gets their context, competitive
    picture and first post. The interview ends with 2 consented research questions: "Is this right
    about you?" and "Would you post this as-is?"
  - **Day 3:** a one-tap email check-in (Posted / Edited and posted / Skipped, and why).
  - **Day 7 or 8:** the week-2 pack by email, with a checkout link.
- **Pass:**
  - at least 7 of 10 finish the interview in 10 minutes or less;
  - at least 6 publish week 1 without rewriting more than half;
  - at least 4 engage in week 2;
  - at least 2 click checkout.
- **Fail:** stop building machinery, and read the interview answers for why.

## The order now

| Step | Who | What |
|---|---|---|
| 0 | Nav | Production safety (item 3); decide the Vercel plan |
| 0.5 | Claude, or Antigravity if Claude is out | `DESIGN.md` (item 10) |
| A | Codex, or Antigravity if Codex is still out | The profile, with item 5's fixes, lineage tags and the gated D1, **plus the setup competitor snapshot and the interview API** (question plan, answers → entries, at most 2 gated model calls): verified suggestions, progressive free checks, and the channel-insight line from rules over the checks |
| B | Antigravity | Setup v2, **insight first as a 5 to 10 minute AI interview** (chat, quick replies, progress, resume), then the summary and the first post |
| E | Codex | The Monday email with the post inline and 1-tap links, plus Day-1 and Day-3 (item 9) |
| P | Hermes, then Claude | Playbook v1, about 6 cells |
| T | Nav (invites) and Claude | The 10-creator test, run asynchronously through the interview |

## Approved (Nav, Dec 1: "approving the plan changes for now")

The recommended defaults stand:
- the deferrals;
- the three-tab nav;
- real AI on the first 3 free posts, after Step 0;
- two onboarding calls: a $0.25 target and a $0.50 ceiling, with a $5 a day trial pool by default;
- visual makers first;
- a paid spend cap at 40% of the plan price, with soft session checks;
- the asynchronous interview test.

**Builder:** Antigravity, while Codex is out: `antigravity-plan-v2-build-dec01.md`.

## Dec 3 updates

- **The Vercel plan: stay on Pro.**
  - **Why:** Vercel's fair-use guidelines restrict Hobby to non-commercial personal use, and
    all commercial use needs Pro or Enterprise (vercel.com/docs/limits/fair-use-guidelines).
    Muse takes Stripe payments, so it's commercial.
  - **Cost:** Pro is about $20 a month for one seat.
  - **Ways to cut cost without breaking the terms:** keep one seat, keep functions short, use the
    CDN cache. If the cost ever matters more than the convenience, a commercial-OK free tier
    elsewhere would mean a migration.
- **The 10-creator test:** the first invite is Nav's mom (the art shop). She signs up with her
  own account; her own workspace is separate from the built-in sample shop, and the own
  workspace never shows the sample.
- **The order of the test (Nav, Dec 3):**
  1. Nav's mom and/or sister try the product first. They use today's setup now, as a baseline, and
     again on setup v2 once it lands, which gives a before and after.
  2. Then Nav reaches out to creators from Hermes's list (`hermes-prospect-list-dec03.md`). The list
     lives on Nav's Mac, outside the repo.
- **Step 0:**
  - **Claude:** applies the SQL through the Supabase connector Nav authorizes, sets the
    non-secret switches and redeploys.
  - **Nav:** sets the secrets (`CRON_SECRET`, `RESEND_API_KEY`) and the postal address, and
    verifies the Resend domain.

## Nav decides (open)

- **Step 0:** production safety (SQL and env).
- **The Vercel plan** before Dec 21.
- **The 10 creators to invite.**


- **Adopt the deferrals:** recommended yes.
- **Three-tab nav** instead of D3's four: recommended yes.
- **Real AI by default on the first 3 free posts,** after Step 0: recommended yes.
- **The daily trial pool size:** for example $5 a day, which is about 20 or more onboardings at under $0.25 each.
- **Wedge on visual makers first:** recommended yes.
- **Run the 10-creator test:** who to invite.
