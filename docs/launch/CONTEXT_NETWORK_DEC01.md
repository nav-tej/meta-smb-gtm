# Versioned context and network effects (Dec 1)

> **On hold (Plan v2, Dec 1):** deferred until at least 50 paying sellers come back in week 2. See `docs/launch/PLAN_V2_DEC01.md`. Don't start this brief.

Nav, Dec 1: "how do we also build in version control and context aggregation or curation locally
based on the global improvements based on all customer usage i want this to be a network effects
product".

Builds on `PLAYBOOK_LEARNING_DEC01.md` (the playbook) and `MEMORY_PROFILE_PLAN_DEC01.md` (the
seller profile).

## 1. Three layers of context, versioned like code

| Layer | Holds | Versioned how | Who changes it |
|---|---|---|---|
| **Global** | Curated playbook text (channel × format × goal), prompts, eval set | Git: PRs, CI evals, tags. A **context release** = curated git SHA + a learned-weights snapshot id + the prompt version. | Reviewed PRs; weights from aggregates |
| **Segment** (kind × goal × channel, later niche and region) | Learned weights and benchmarks for that cohort | Append-only snapshots (`context_snapshots`: id, parent id, created, cohort size) | The weekly aggregation job, only when the cohort minimum is met |
| **Local** (one seller) | Accepted profile entries, personal preferences from their edits and results, overrides, the pinned release | The workspace document's version (already owner- and version-checked), plus a `context_base` pointer to the release it was merged from | The seller, and merges from new releases |

**Every generated output records `{release, segment snapshot, local version, model}`.** That makes
any draft reproducible, attributes outcomes to the right version, and lets a bad release be rolled
back.

## 2. Global improvements flow down: a merge, never an overwrite

- **When a release lands,** each seller's local context rebases onto it, like `git pull --rebase`:
  - **Non-conflicting improvements apply automatically:** new call-to-action options, better
    length ranges, new structures, new channels for their kind.
  - **The seller's choices win conflicts:** a call to action they changed, a style they set, a
    channel they turned off. Those are local overrides, kept and labelled.
  - **One plain line on the home, sometimes:** "Your post suggestions got an update: shorter
    captions for Instagram". It has an **Undo**, which pins the previous release for that seller.
- **Safe rollout (canary):**
  1. A new release goes to about 10% of sellers, picked by a stable hash of the account id.
  2. Their outcome rate is compared with the rest for 1 to 2 weeks.
  3. It's promoted to everyone, or rolled back by moving the release pointer.

  Release notes live in `data/playbooks/CHANGELOG.md`.
- **Gates before any canary:** evals must pass on Hermes's reference sellers and the fixtures, for
  every release and every model (BYOK included).

## 3. Local usage flows up: aggregates only

Local learning produces signals:
- which variant was used;
- the outcome ladder;
- the shape of the seller's edits (lengths, which part changed), never the text.

The weekly job aggregates them per segment:
- **The cohort minimum:** default 20 distinct sellers, excluding the sample and test accounts.
- **Small cells:** noise is added where a cell is near the minimum.
- **Results:** a new segment snapshot (weights and benchmarks), plus **proposed** text changes for
  human review. Those become the next release.

## 4. Network effects: why each new customer makes it better for every customer

1. **Sharper recommendations per niche.** Every cell gets more data. New niches (e.g. "potters,
   local sales") get their own tuned weights once they reach the cohort minimum, instead of
   borrowing from the nearest kind.
2. **A better first day.** A new seller starts from a profile and a playbook tuned by every seller
   like them who came before. Watch time-to-first-result fall as the network grows; that's the
   metric that proves it.
3. **Shared competitive research.** Public competitor and similar-seller pages are read once and
   shared by everyone who watches them (`research_cache.sql` exists, not applied). That's fresher
   and cheaper for each seller.
   - "Sellers like you also watch X" appears only for public sites watched by at least the cohort
     minimum, and never reveals who watches.
4. **Benchmarks and channel insights** from aggregates. For example, "Artists like you post about
   2× a week; Pinterest drives a third of logged orders for them; prints sit at $40–120". Always
   cohort-sized, always labelled "from N similar sellers".
5. **Model choice gets cheaper to evaluate.** Every BYOK provider is scored on the same releases
   and outcomes, so the default model and the recommended providers improve with use.

**Guardrails, because sellers in a niche compete:**
- **No one sees another seller's strategy, content, competitors or results.** Only cohort
  aggregates.
- **Disclosure and opt-out:** the privacy page discloses it, with an opt-out in Settings. Opted-out
  sellers still get global releases; their data just doesn't feed them.
- **Wording:** "from N similar sellers", never invented figures.

## 5. What the seller sees (curating locally, in plain words)

- **Profile → "How we write your posts":**
  - **The facts it shows:** "Short stories, link in bio, 2–3 hashtags, Tuesdays and Thursdays".
  - **Each fact** has a reason ("works best for sales among artists like you", or "you set this")
    and a change control.
  - **One switch:** "Use the latest improvements (recommended)".
- **History:** a simple history of updates, each with Undo.

## 6. Build order and owners (after the profile and with the playbook)

| Step | Owner | What |
|---|---|---|
| N1 | Claude | Release manifest (git SHA + weights snapshot id + prompt version); the output tags; the CHANGELOG; the eval gate in CI. |
| N2 | Codex | `context_snapshots`, outcomes and aggregation (`post_outcomes.sql` and `context_snapshots.sql`, **not applied** until Nav approves); the cohort minimum and noise; the canary assignment and comparison; the local rebase and merge with overrides. |
| N3 | Antigravity | "How we write your posts", the update line with Undo, history, and the opt-out. |
| N4 | Hermes | Grow the eval set (reference sellers per kind) and the niche benchmark research. |

## 7. Nav decides

- **Disclosure and default:** the privacy sentence for aggregate learning and shared research, and
  the default. Recommended: on, with an opt-out.
- **Hosted SQL:** applying `post_outcomes.sql`, `context_snapshots.sql` and `research_cache.sql`.
- **Canary size and window:** recommended 10% for 1 to 2 weeks.
- **"Sellers like you also watch":** whether to show it at all. Recommended: yes, cohort-gated,
  public sites only.
