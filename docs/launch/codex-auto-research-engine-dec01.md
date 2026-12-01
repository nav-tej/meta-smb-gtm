# Codex brief: the auto-research engine (R1 + R3, Dec 1)

> **On hold (Plan v2, Dec 1):** deferred until at least 50 paying sellers come back in week 2. See `docs/launch/PLAN_V2_DEC01.md`. Don't start this brief.

Coordinator: Claude. **When:** after `codex-memory-profile-dec01.md` and playbook v1 (P2). It needs
outputs and outcomes to work on.

Read first:
- `docs/launch/AUTO_RESEARCH_DEC01.md`, section 0 (the chosen setup) and section 1;
- `docs/launch/PLAYBOOK_LEARNING_DEC01.md`;
- `docs/launch/CONTEXT_NETWORK_DEC01.md`;
- AGENTS.md: scheduled jobs and job leases.

## Build (all off by default)

1. **Tags on every generated output:** `{release, segment_snapshot, local_version, model, cell,
   variants, propensity, self_score}`. It rides the existing activation events. The outcome ladder
   comes from logged results, posted, copied with light or heavy edits, regenerated and dismissed,
   plus the quick-reason taps.
2. **Storage:** `supabase/migrations/post_outcomes.sql` and `context_snapshots.sql` plus rollbacks,
   **not applied**.
   - Service-role RPCs only.
   - Ids, counts and buckets; no text.
3. **The engine route `GET /api/v1/research/run`:**
   - the same `CRON_SECRET` rule as the other cron routes (404 when unset), a `muse_claim_job`
     lease, and a cap per run;
   - **work:** aggregation with the cohort minimum (default 20) and noise near it; variant weights
     (Thompson sampling with the curated prior); sequential tests with automatic stops on the
     guardrail metrics; canary assignment and comparison;
   - **output:** one research packet.

   With `AUTO_RESEARCH_ENABLED` false it only computes and stores the packet (no weight or test
   changes). Add it to `vercel.json` weekly (`0 9 * * 1`) and to `release_check.py` (404/401).
4. **The packet route `GET /api/v1/research/packet`:**
   - `RESEARCH_PACKET_TOKEN` bearer (404 when unset), read-only, returning the latest packet;
   - **contents:** cells at or above the cohort minimum, the metrics per variant, the guardrails,
     eval failures by rule id, setup drop-off counts and profile-correction rates by key;
   - **never:** text, seller ids, URLs of seller pages, or anything below the cohort minimum.
5. **The offline eval harness (`scripts/research_eval.py`):**
   - **Deterministic checks:**
     - length;
     - one call to action;
     - banned claims;
     - grounding in accepted profile entries;
     - no copied text;
     - prompt-injection cases.
   - **Pairwise against the current release** on the fixtures and the reference sellers.
   - **Log replay (inverse propensity) from the outcome tables.**
   - **Machine-readable output** for the research agent's PR report.
6. **The experiment registry:** `experiments/<id>.yaml` (hypothesis, diff, eval, online result,
   decision, release), plus a table for online results.

## Rules

- **No hosted changes:** no live model calls (fakes), no SQL applied, no env, Vercel or Supabase
  changes.
- **Privacy:** the privacy sentence for aggregate learning goes in the same change.
  `tests/test_legal_accuracy.py` must pass; Nav reads it.
- **Done:** open a PR into `claude/ux-gap-ad-loop-nov17`, with nothing left uncommitted.

## Tests

- **Cron routes:** 404 when unset and 401 with a wrong secret, for both routes.
- **The packet:** never contains text or ids, and never a cell below the cohort minimum. These are
  property tests over random inputs.
- **The kill switch:** with it off, no weights move.
- **Stops:** guardrail breaches stop a test.
- **Log replay:** matches a known synthetic case.
- **Leases:** two concurrent engine runs process once.

## Mutation checks (each must fail, then restore)

1. Include a below-minimum cell in the packet.
2. Put a caption into the packet.
3. Move weights with the kill switch off.
4. Skip the lease.

## Report

`docs/launch/CODEX_AUTO_RESEARCH_ENGINE_DEC01.md`: an example packet, eval output and test counts.
