# Make the output real: fixes from the two-seller eval (Dec 28)

## What the eval found

**Run:** on candidate `5418ad8`, for nplusalpha.com (consulting) and artofsarabjitsingh.com (an art
shop). It used the product's own code on 127.0.0.1, plus three approved live Muse calls ($0.08).

**Where the full report is:** `/Users/nav/muse-worktrees/.coordinator/evals/two_sellers_dec28/report.md`,
with its scripts and outputs. It lives outside this public repo because it quotes both sites.

**Verdict:** not meaningful or personalized enough yet, and not close to Monya or Explee.
- **Good:** the free scan and the art shop's live research. Its buyer searches were "Maharaja
  Ranjit Singh painting" and "Guru Nanak Dev painting", and its audiences included Sikh diaspora
  home collectors and devotional buyers.
- **Not good:** what a seller gets as a post.

| Bar (set before the run) | Result |
|---|---|
| No invented claim | Pass |
| Names the seller's work, average 1.5 or more | Fail for nplusalpha (1.0) |
| Postable with light edits, 1.5 or more | Fail (0.29) |
| Wouldn't fit a competitor, 1.5 or more | Fail (0.86; nplusalpha 0.0) |
| 70% or more of requested suggestions kept | Fail (0 of 15) |

## Causes and fixes, ranked by effect on "meaningful and personalized"

1. **Setup's second call never answers live.**
   - **What happened:** both live calls used all 6,000 output tokens on reasoning and returned an
     empty answer (`finish_reason: length`).
   - **Why it isn't caught:** `MetaClient` raises before any cut-answer retry, and Call 2 was never
     live-tested before.
   - **Fix:**
     - ask for less: shorter drafts and compact suggestions;
     - raise the cap toward the client's 8,192;
     - treat an empty answer cut at the cap as retryable once, with a smaller request.
   - **Proof:** one live call per seller (Nav's OK).
2. **A failed call strands the seller.**
   - Setup stays unfinished, so Home shows the sample shop.
   - For the art seller, that sample is her own shop from the Nov 3 snapshot, and Home calls it
     "not yours".
   - **Fix:**
     - setup finishes without first posts and offers "Try again";
     - Home never shows the sample to a seller who has a profile;
     - Home never calls a seller's own site a sample.
   - **Separately (SQL, needs Nav's OK):** billed failures aren't counted against the daily pool.
3. **Campaign drafts paste research notes into posts.**
   - `create_post` uses the audience's `what_to_make` (an instruction to us), `why_they_buy`
     (third person) and the offer bullets (fragments) as post text, word for word. Example: "Post
     on how to plan a new market launch step by step."
   - **Fix:** never post `what_to_make` or third-person lines. Drafts are first-person lines built
     per structure step from:
     - setup's suggestions (fix 4);
     - otherwise the seller's own scanned words (service and item descriptions, the About story);
     - otherwise the ask.

     Facts become the evidence shown beside a line, not the line.
4. **Suggestions can never be reached.**
   - **Why:** drafts use them only once saved facts run out. In 6 drafts facts never ran out
     (5 facts, 2 structures, and revisits reuse facts), so 0 of 6 drafts used a seeded
     suggestion. Draft 6 also repeats draft 2.
   - **Fix:** use the suggestion first and never repeat a line within a campaign.
5. **Market proposed Instagram for a LinkedIn consultant.**
   - **Why:** `_default_channel` falls back to Instagram, and `filter_presets` dropped the
     LinkedIn preset because it had no source. Instagram plus leads then has no playbook, so
     there's no structure and no call to action.
   - **Fix:** use the research preset (keep a channel preset without a source as a labelled
     guess), then the audience's `where_they_are`, then the scanned channels.
6. **The seller's own offer words get paraphrased.**
   - Call 1 turned "Fractional VP Marketing + RevOps" into "Part time marketing leader for
     software firms", and turned the art offer into a list.
   - Market labels the paraphrase "Observed".
   - **Fix:** keep the scanned offer name, check it against scan entries, use one offer for drafts
     and suggestions, and label a paraphrase "our reading".
7. **No line says why it was written.**
   - **What we have:** the data exists (`opened_with`, bullet `source_url`, buyer searches,
     `inspired_by`, `example_lines`), but Create shows only "Built from your saved research".
   - **What's misleading:** the structure label names a pattern the words don't follow.
   - **Fix:** show per-line evidence, the way Monya ties a headline to a site fact, a competitor
     ad and a forum question:
     - the fact and its page;
     - the buyer search it serves;
     - the similar business's pattern.
8. **History changes nothing.**
   - A posted, edited post with 2 inquiries, or a skip, left every later draft identical to the
     control.
   - **Fix:** `GROWTH_MEMORY_PLAN_DEC28.md`, P0:
     - keep the generated words;
     - compute the rewrite on the server;
     - add skip reasons;
     - score angles from the seller's own results.
9. **The starter isn't worth posting.**
   - **What's wrong:**
     - the opening is just the offer title;
     - there's no photo, though 12 were found;
     - the Instagram caption has a raw link;
     - the art starter calls a Fine Art America link "your own site".
   - **Fix:** an opening from their services or About text, a scanned photo, no raw links in
     Instagram captions, and the right source labels.
   - PR #84 (cloud session) is reworking the first visit, so this goes there.
10. **Scan accuracy:**
    - the founder's own line counted as a client quote;
    - a sketchbook counted as a book;
    - "art or handmade" on home but "products" in setup for the same scan.
11. **Voice is never captured.** Both sellers got the same default voice profile. The fix:
    - build it from their pages at setup with `build_voice_profile`;
    - pass it to Call 2;
    - apply the voice guide's checks (`GROWTH_MEMORY_PLAN_DEC28.md`, Voice).
12. **Aggregate learning can't be computed yet:**
    - generated versus edited words;
    - each suggestion's fate;
    - `inspired_by` on first posts;
    - a words-free join of results with structure, source and competitor angle.

## Assignments

| Fix | Owner | Files | Notes |
|---|---|---|---|
| 1, 2 (code), 3, 4, 5, 6, 11 (capture and prompt), 8 (signal capture) | Claude subagent, branch `claude/make-it-real-dec28` from `5418ad8` | `research_posts.py`, `research_run.py`, `clients/meta.py`, `setup_steps.py`, `campaigns.py`, `post_suggestions.py`, `voice_profile.py` | Overlaps Codex's #85 in `campaigns.py`. Claude merges. |
| 7 | Antigravity, after the server fields land | `today.js`, `campaign-workspace.js` | Per-line evidence and honest labels |
| 9, 10 | PR #84's cloud session (first visit, `seller_profile.py`), or Antigravity once #84 merges | `demo-run.js`, `seller_profile.py` | Relay the eval's starter and scan findings |
| 12, 8 (report) | Codex, after #85 | `scripts/cohort_report.py`, analytics labels | Counts only; never `outcomes.title` |
| 2 (SQL) | Claude drafts; Nav approves | `setup_daily_pool.sql` | Hosted SQL needs Nav's OK |

## Acceptance

Rerun the same two-seller eval and scripts (`phase2.py`, `flow.py`, the S5 loop) on the merged
branch. Required:
- **Bars:** every bar above passes.
- **Call 2:** it answers live for both sellers. This needs Nav's OK for about $0.06 to $0.15.
- **The loop:** a posted result changes the next draft's angle, and a skip is counted.
- **Home:** never shows the sample to a seller with a profile.
- **Usual checks:** the gate, both audits, the 8 contracts, mutation checks for each fix, and the
  preview check.
