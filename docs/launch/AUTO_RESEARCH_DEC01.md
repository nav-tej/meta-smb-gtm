# Auto-research: the studio evaluates itself and tests its own improvements (Dec 1)

> **On hold (Plan v2, Dec 1):** deferred until at least 50 paying sellers come back in week 2. See `docs/launch/PLAN_V2_DEC01.md`. Don't start this brief.

Nav, Dec 1: "make sure the product works similarly to auto research where if it self-evaluates and
adjusts or version tests over time to drive global improvements more efficiently and scalably".

Builds on:
- `PLAYBOOK_LEARNING_DEC01.md`: the playbook, the variants, the outcome ladder.
- `CONTEXT_NETWORK_DEC01.md`: releases, canaries, segments, the cohort minimum.

## 0. Chosen setup (Nav, Dec 1: "the fastest most secure and scalable way … weekly … or daily if usage scales")

The loop runs in two halves, each where it is safest and most reliable.

**1. The engine runs inside the app as a cron route, like the four that exist.**
- **Route:** `GET /api/v1/research/run`.
  - `CRON_SECRET` bearer and a `muse_claim_job` lease.
  - Weekly at first (`0 9 * * 1`); daily later by changing one line in `vercel.json`.
- **It does all the deterministic work, with the service role on the server only:**
  - the aggregation and the cohort minimum;
  - variant weights, sequential tests and automatic stops;
  - canary assignment and comparison.
- **It writes one research packet:** aggregates only, no text, no seller ids, only cells at or
  above the cohort minimum.
- **Kill switch:** `AUTO_RESEARCH_ENABLED=false` (default) freezes weights and ends tests.

**2. The researcher is a scheduled cloud agent (Claude Code routine), weekly, after the engine.**
- **What it can read:** the packet, through `GET /api/v1/research/packet` with its own read-only
  token, `RESEARCH_PACKET_TOKEN`, separate from `CRON_SECRET`.
- **What it does:**
  - writes hypotheses;
  - makes one-change candidate diffs on a branch;
  - runs the offline evals in its own sandbox (repo tests, fixtures, deterministic checks, its own
    judge pass);
  - opens a **PR into the integration branch** with the experiment report.
- **It never:** merges, deploys, holds database, Vercel or Stripe keys, or reads seller text.
  Merges follow the normal release path: full checks, then canary.

**Why this is the fast, secure, scalable choice:**
- **Fast:** it reuses what already exists: the cron pattern, the leases, the PR flow, the gate.
- **Secure:** least privilege throughout:
  - the agent's only inputs are numbers;
  - its only output is a PR;
  - prompt injection has no text to ride in on;
  - the credential pre-push check and the secret-scan test still apply.
- **Scalable:** the engine scales with the app. The agent's work is bounded: it picks the top few
  cells per run, whatever the usage. Going daily is two schedule changes.

**Not chosen for now:**
- **Hermes on Nav's Mac:** asleep or offline means a missed run, and it has broad local access. It
  stays the optional bulk judge later.
- **An agent with database credentials:** too much access.

**Turning it on, in order (nothing runs before its data exists):**
1. **Prerequisites:**
   - the profile (Phase A);
   - playbook v1 (P1, P2);
   - outcome tagging (R1, `codex-auto-research-engine-dec01.md`).
2. **Nav applies the SQL and sets `RESEARCH_PACKET_TOKEN`.** These are hosted changes, so they need
   Nav's OK each time.
3. **Claude creates the weekly routine** from `docs/launch/research-agent-routine.md`, with Nav's
   OK on its cost.
4. **First runs stay offline:** at least 2 runs of offline evals and PRs only. Then
   `AUTO_RESEARCH_ENABLED=true` turns on online tests at the agreed share.

**Nav's earlier questions, now settled:**
- **A4:** a cloud routine plus the in-app engine.
- **A5:** the kill switch starts off.
- **A1:** no separate paid judge budget; the routine's own run is the cost.
- **A2:** at most 10% of drafts, and one test per seller per week.
- **A3:** a human approves text changes until 3 clean cycles.

## 1. The loop

```
 observe ─► hypothesise ─► generate candidates ─► offline evals ─► online test ─► decide ─► release
    ▲                                                                                        │
    └────────────────────────── outcomes, self-scores, feedback ◄────────────────────────────┘
```

1. **Observe (weekly, aggregates only):**
   - cells with weak outcomes or high heavy-edit and regenerate rates;
   - eval failures;
   - profile entries sellers often edit or remove (extraction misses);
   - recommendations nobody acts on;
   - setup drop-off steps.
2. **Hypothesise:** a research agent writes 3 to 10 hypotheses per run, each tied to evidence. For
   example: "artists' Instagram sales posts are edited shorter 60% of the time; try a 40–80-word
   range".
3. **Generate candidates:** each hypothesis becomes a small, typed diff against the current
   release:
   - a playbook cell field;
   - a new structure or call-to-action variant;
   - a prompt change;
   - an extraction rule;
   - a recommendation rule;
   - a setup copy variant.

   One change per candidate, so results are attributable.
4. **Offline evals (cheap, safe, every candidate):**
   - **Deterministic checks:**
     - length;
     - one call to action;
     - banned claims;
     - every factual claim traceable to an accepted profile entry;
     - no text from other sellers;
     - prompt-injection cases from crawled pages.
   - **Judge rubric:**
     - fits the playbook cell;
     - matches the seller's voice samples;
     - clear to a non-marketer.

     It's pairwise against the current release, on fixtures for every kind and on Hermes's
     reference sellers.
   - **Replay on logs (off-policy evaluation):** variant selection logs its probability, so a
     candidate's expected outcome rate can be estimated from past outcomes before it's deployed.
   - **Gate:** only candidates that beat the current release offline, and break no hard rule, go
     on.
5. **Online test (small, guarded):** winners enter as new variants with a small exploration share,
   or as a 10% canary for release-level changes.
   - **Sequential testing:** stop early when the result is clear.
   - **Guardrails stop a test automatically:**
     - the heavy-edit or regenerate rate rises;
     - the dismiss rate rises;
     - opt-outs or errors rise;
     - any hard-rule violation occurs.
6. **Decide and release:**
   - **Automatic:** variant weights, allocation, and retiring losers.
   - **Proposed:** text, prompt and rule changes become a PR with the full experiment report;
     Claude or Nav approves (Nav's rule), then they ship in the next release.
   - **Low-risk classes:** these could auto-merge later if Nav allows it (decision A3); for
     example, length ranges within fixed bounds.
7. **Feed back:** outcomes, per-output self-scores and quick in-product reasons ("Too long", "Not
   my voice", "Wrong product") become the next run's observations.

## 2. Self-evaluation inside the product (every output, every seller)

- **Before a seller sees a draft,** a fast checker scores it:
  - grounded in their profile;
  - fits the cell;
  - the right length and one call to action;
  - no banned claims.

  A failure regenerates once, then falls back to the safe template; it never shows the bad draft.
- **The scores are logged with the output's version tags.** That gives the loop millions of cheap
  labels as usage grows, in addition to slower real outcomes.
- **Quick reasons on Edit and Regenerate:** one tap ("Too long", "Not my voice", "Wrong item", "Wrong
  call to action") turns frustration into labelled data.

## 3. Why it scales efficiently

- **Spend where it matters.** Each run ranks cells by traffic × the gap to the best variant ×
  uncertainty, and tests the top few.
- **Shared priors.** A cell inherits from its kind and goal (a hierarchy), so small niches start
  smart and need fewer samples.
- **Offline first.** Most bad ideas die in evals and log replay, at near-zero cost to sellers.
- **Cheap judges, local where possible.** Bulk offline evals can run on a local model (Hermes and
  Qwen on Nav's Mac) and on cached outputs. Paid model calls for judging stay under a weekly cap
  Nav sets.
- **Everything is versioned and reproducible.** An experiment registry (`experiments/<id>.yaml`
  in the repo; results in the database) records for each experiment:
  - the hypothesis;
  - the diff;
  - the eval report;
  - the online result;
  - the decision;
  - the release it shipped in.

  Rollback is moving a pointer.

## 4. Hard limits the loop can never change

- **Never invented:** facts, reviews, prices, audiences or numbers.
- **Never copied:** other sellers' or brands' text.
- **Never posts:** never writes to ad accounts or sends to a seller's customers.
- **Privacy:** no learning below the cohort minimum, and no single seller's data visible to anyone
  else.
- **Kill switch:** `AUTO_RESEARCH_ENABLED` (default off) pauses all online tests and freezes
  weights at the last release.

## 5. Build order and owners

| Step | Owner | What |
|---|---|---|
| R1 | Codex | Experiment registry and schema; output version tags and self-scores; the offline eval harness (deterministic checks, judge interface, pairwise); selection logs with propensities; guardrail metrics. |
| R2 | Claude | The research agent: a weekly run that reads aggregates, writes hypotheses, generates candidate diffs, runs offline evals and opens PRs with reports. It could run as a scheduled agent, with Nav's OK on cost. |
| R3 | Codex | Online allocation, sequential tests, automatic stops, canary promotion and rollback (with `CONTEXT_NETWORK_DEC01.md`, N2). |
| R4 | Antigravity | The quick-reason taps on Edit and Regenerate; "Why this post"; the opt-out. |
| R5 | Hermes | A local judge and bulk eval runs on Nav's Mac; a growing eval set per kind. |

**When:** after the profile (Phase A) and the playbook v1 (P1, P2), because the loop needs
something to improve and outcomes to learn from.

## 6. Nav decides

- **A1: the weekly budget** for paid model calls in offline evals and judging. Recommended: start
  small and fixed, with local judges first.
- **A2: the exploration share online.** Recommended: at most 10% of drafts, and never more than one
  test per seller per week.
- **A3: auto-merge** for low-risk changes (bounded length or weight tweaks), or always a human.
  Recommended: human until 3 clean cycles, then allow bounded classes.
- **A4: where the research agent runs:** a scheduled cloud agent, or locally with Hermes.
- **A5: the kill switch default.** Recommended: off until R1 and R3 are tested.
