# Plan v2 (Dec 1): reconciled after Gemini's critique

Claude reconciled `GEMINI_PLAN_CRITIQUE_DEC01.md` (merged at `159e513`) into the plan. **This file
overrides the Dec 1 plan docs where they differ.** Claude verified Gemini's code claims:
- `BLOCKED_SCAN_HOSTS` in `src/api/intel.py`;
- `scan_url` turning "@handle" into an invalid URL;
- `SellerMemoryEntry.value` `max_length=320`;
- `vercel.json` `includeFiles` covering only `src` and `data/samples`.

## What changes

1. **Post first, profile second.** A seller's link leads straight to **one ready-to-copy post**
   built from `proposed` facts, labelled "From your site · tap anything to fix".
   - **One primary action:** Copy post.
   - **The profile cards, inferred goal and fixes** sit below the post.
   - **One "Looks right, save profile" batch button** replaces six separate accepts.
   - **Gaps:** at most 3 chip questions, and only when the post can't be made without them.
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

## The riskiest assumption, tested this week (Nav and Claude)

- **The assumption:** solo creators will trust a generated post, publish it themselves, come back
  in week 2, and pay $12/month.
- **The test:** 10 real creators (5 artists or craftsmen, 3 consultants, 2 authors; start from
  Nav's network).
  - **Day 1:** a 15-minute phone session to watch them paste their real link and get one real
    post.
  - **Day 3:** a one-tap check-in.
  - **Day 7 or 8:** the week-2 pack by email, with a checkout link.
- **Pass:**
  - at least 6 of 10 publish week 1 without rewriting more than half;
  - at least 4 of 10 engage in week 2;
  - at least 2 of 10 click checkout.
- **Fail:** stop building machinery and interview them.

## The order now

| Step | Who | What |
|---|---|---|
| 0 | Nav | Production safety (item 3); decide the Vercel plan |
| 0.5 | Claude, or Antigravity if Claude is out | `DESIGN.md` (item 10) |
| A | Codex, or Antigravity if Codex is still out | The profile, with item 5's fixes, lineage tags and the gated D1 |
| B | Antigravity | Setup v2, post first (items 1, 2, 11), after the author walkthrough |
| E | Codex | The Monday email with the post inline and 1-tap links, plus Day-1 and Day-3 (item 9) |
| P | Hermes, then Claude | Playbook v1, about 6 cells |
| T | Nav and Claude | The 10-creator week test |

## Nav decides

- **Adopt the deferrals:** recommended yes.
- **Three-tab nav** instead of D3's four: recommended yes.
- **Real AI by default on the first 3 free posts,** after Step 0: recommended yes.
- **D1 gating and a daily trial budget for summaries:** an amount, recommended small, for example
  $5 a day.
- **Wedge on visual makers first:** recommended yes.
- **Run the 10-creator test:** who to invite.
