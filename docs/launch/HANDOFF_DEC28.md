# Handoff, Dec 28: Claude's weekly usage is running out

Read this, `AGENTS.md`, `MAKE_IT_REAL_DEC28.md` and `GROWTH_MEMORY_PLAN_DEC28.md` before anything else.
This file is enough to carry on without Claude.

## State (Dec 28, about 2:30 PM PT)

- **Production runs `5418ad8`** (PR #83, Nav: "release it"). It's verified:
  `release_check.py --logs --cron on` 29/29, no 5xx, new scripts served.
  - **Rollback:** `vercel rollback meta-smb-3ed0h3pi3-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- **Integration** (`claude/ux-gap-ad-loop-nov17`) is `5418ad8` plus the Dec 28 docs.
- **Open PRs from Nav's other sessions:**
  - **#84,** cloud Claude session, draft: a shorter first visit and honest suggestions.
  - **#85,** Codex, draft: returning sellers, results on the right offer, checkout links.

  Both are based on `70081d8` and must merge the current integration first. Their likely conflicts are
  `today.js` version pins, `campaigns.py` and `research_quality_check.py`.
- **In-flight Claude branches,** both from `5418ad8` and pushed as they go:
  - **`claude/make-it-real-dec28`, setup calls.** It covers fixes 1, 2, 5 (the preset), 6 and 11 from
    `MAKE_IT_REAL_DEC28.md`:
    - setup's second call answers (cap, compact output, retry on an empty answer cut at the cap);
    - setup finishes when that call fails, and Home never shows the sample to a seller with a profile;
    - the seller's own offer words;
    - voice built from their pages.

    Status and commands: `docs/launch/CLAUDE_MAKE_IT_REAL_SETUP_DEC28.md` on that branch.
  - **`claude/real-drafts-dec28`, campaign drafts.** It covers fixes 3, 4, 5 and 8:
    - first-person drafts per structure step, with research notes kept as evidence only;
    - suggestions first, never a repeated line;
    - the seller's real channel;
    - `generated` words, a server `edited_share` and `skip_reason`;
    - the next angle chosen from the campaign's own results.

    Status: `docs/launch/CLAUDE_REAL_DRAFTS_DEC28.md` on that branch.
- **Two-seller eval** (nplusalpha.com and artofsarabjitsingh.com, on `5418ad8`):
  - **Report:** `/Users/nav/muse-worktrees/.coordinator/evals/two_sellers_dec28/report.md`. It's on
    Nav's Mac, outside the repo, because it quotes both sites.
  - **Scripts:** in the same folder:
    - `phase2.py --replay-live` reruns the drafts for free;
    - `verify_call2.py --live` makes one live Call 2 per seller.

## If Claude is out: who finishes what

| Work | Who | How |
|---|---|---|
| `claude/real-drafts-dec28` | Codex (it built campaign posts) | Read the branch's report doc, finish the open items, run its tests and `/Users/nav/muse-worktrees/.coordinator/mutations/real_drafts_mutations.py <worktree>`, push, open a PR into integration |
| `claude/make-it-real-dec28` | Antigravity (it built the setup research run) | Same, with `make_it_real_setup_mutations.py`. `verify_call2.py --live` has Nav's OK (Dec 28, at most $0.20 total) |
| Merging and releasing | Whoever coordinates: Codex, or Claude when back | The steps below |

## Next assignments (paste-ready)

**Codex, after #85:**
1. Merge `origin/claude/ux-gap-ad-loop-nov17` into `codex/return-results-dec27`. Resolve the conflicts (bump
   `today.js` once, with every pin following), rerun your checks and mark #85 ready.
2. Build "what works", a words-free operator report (`MAKE_IT_REAL_DEC28.md` fix 12, `GROWTH_MEMORY_PLAN_DEC28.md`
   "Across sellers"). Extend `scripts/cohort_report.py` with tables of posted rate, median `edited_share`, skip
   reasons and result rate, broken down:
   - by `structure_id`, cell, channel and kind;
   - by `hook_source` and `caption_source`;
   - by suggestion `inspired_by`.

   Hide any group under 5. Never read `outcomes.title` or any words. Read the drafts branch's new fields
   (`generated`, `edited_share`, `skip_reason`, `angle_reason`) as optional. Tests use fixtures, and you write
   a mutation script.
3. Dated competitor lines for trends (growth memory P2 groundwork): when a weekly watched-site check finds new
   pages (`src/services/competitor_checks.py`), keep their titles as competitor lines with `first_seen` and the
   site, capped, untrusted, never shown as the seller's words. Report which SQL and flags paid-account weekly
   checks need (`watchlist_checks.sql`, `WATCHLIST_AUTO_CHECK_ENABLED`); don't apply or set them.

**Antigravity:**
1. Build Profile's "Your voice" editor, the voice guide's P1 UI (`GROWTH_MEMORY_PLAN_DEC28.md`, Voice). It edits
   the existing `VoiceProfile` fields (tone, formality, emojis, hashtags, caption length, words to use and
   avoid, phrases to avoid, sample lines) through `src/api/voice.py`. Add `rules` (up to 10 short lines) and
   `sign_off` as additive fields. The seller's edits win, and the profile stays out of
   `PUT /api/v1/account/workspace` (it has its own route). Test at 375 and 1440 px on 127.0.0.1. Coordinate with
   `claude/make-it-real-dec28`, which builds the profile at setup.
2. Once `claude/real-drafts-dec28` merges: show each line's `evidence` (fact and page, buyer search, competitor
   pattern) and the post's `angle_reason` in Create and on campaign cards. Add one-tap skip reasons. Labels must
   be honest: no structure label the words don't follow, and "Our reading" for paraphrases.

**PR #84's cloud session** (it owns the first visit): fixes 9 and 10 from `MAKE_IT_REAL_DEC28.md`:
- a starter worth posting: an opening from the services or About text, a scanned photo, no raw link in an
  Instagram caption, the right source label;
- scan accuracy: a founder's own line isn't a client quote, a sketchbook isn't a book, and home and setup
  agree on the kind.

## Merging and releasing (whoever coordinates)

1. **Merge order:** #85, the two fix branches, then #84. Bump `today.js` once.
2. **Full gate on the exact commit:** `CHECK_DIR=<worktree> BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite NO_PROXY=127.0.0.1,localhost PYTHONDONTWRITEBYTECODE=1 /Users/nav/muse-worktrees/.coordinator/run_checks.sh <log>`.
   It runs pytest, both audits and the 8 contracts, in about 20 minutes. Rerun any browser test that fails under
   load on its own.
3. **Mutation scripts** for each change, rerun on the merged commit. Read other scripts as text; never import
   them.
4. **Push the branch.** Then `/usr/bin/python3 /Users/nav/muse-worktrees/.coordinator/wait_deploy.py <sha> preview 900`,
   then `scripts/release_check.py --base <preview url> --transport vercel` (cron off).
5. **Rerun the two-seller eval.** Every bar in `MAKE_IT_REAL_DEC28.md` must pass. Live calls need Nav's OK.
6. **PR into integration,** then fast-forward integration. Then a PR from integration to `main`.
   - **Nav must say "release <sha>":** the auto-mode classifier blocks Claude's push to `main` without it.
   - Then `git push origin <sha>:refs/heads/main` (fast-forward only), `wait_deploy.py <sha> production 900`, and
     `release_check.py --base https://meta-smb-gtm.vercel.app --logs --cron on`.
   - Roll back on any failure.
7. **Update `AGENTS.md`** with the release entry, the Obsidian vault (`Log.md` newest first, `Meta Hackathon.md`,
   `Welcome.md`), and tell Nav the rollback command.

## Waiting on Nav

- **`RESEARCH_RUN_LIVE`.** It goes on only after the make-it-real fixes, the two paid-path fixes in `NAV_GO_LIVE.md`
  step 7, and a live test.
- **Emails:** the Resend domain and keys, `EMAIL_LINK_SECRET`, the postal address, a check-in privacy sentence, then
  `LIFECYCLE_EMAIL_ENABLED`.
- **Paid-account weekly checks** for the growth memory refresh: `watchlist_checks.sql` and
  `WATCHLIST_AUTO_CHECK_ENABLED`, then `GROWTH_MEMORY_LIVE`.
- **SQL that counts billed setup failures against the daily pool.** Not drafted yet. Hosted SQL needs Nav's OK.
- **The 10-creator test invites.**

## Rules that matter most here

- Never push to `main` or integration as an agent. Nav approves each release by SHA.
- Restore mutations from memory, never with `git checkout --`. Never import mutation scripts.
- No paid Muse calls without Nav's OK (live Call 2 verification is approved up to $0.20).
- No secrets in this public repo. Site text from the eval stays outside it.
- Seller copy says "we", never "Muse". No em dashes. Never invent metrics.
