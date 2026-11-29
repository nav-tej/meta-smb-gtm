# Qwen (local) brief: architecture notes from open source projects, in your own words (Nov 29)

Coordinator: Claude. You are the **reader**, not a builder. You read four open source projects
and write architecture notes. Codex and Antigravity then build Muse's own code from your notes
and our codebase, without reading those projects' source. Read AGENTS.md sections 1, 4, 10 and
11, and `docs/launch/OSS_REFERENCES_NOV29.md`, first.

## Setup (Nav does this once)

- **A model:** a local Qwen coding model through Ollama (installed on this Mac, no model pulled
  yet). A ~30B coder model at 4-bit is about 19 GB and fits in 36 GB of RAM.
- **A harness:** Qwen Code or LM Studio, pointed at Ollama's local endpoint.
- **The sources:** clone into a separate folder outside the Muse repo:
  - `/Users/nav/muse-research/src/mautic` (github.com/mautic/mautic);
  - `/Users/nav/muse-research/src/changedetection.io` (github.com/dgtlmoon/changedetection.io);
  - `/Users/nav/muse-research/src/dittofeed` (github.com/dittofeed/dittofeed);
  - `/Users/nav/muse-research/src/activepieces` (github.com/activepieces/activepieces).
- **Never run** their install scripts, tests or code. Read only.
- **Worktree:** `/Users/nav/muse-worktrees/research-notes` from
  `origin/claude/ux-gap-ad-loop-nov17`, on branch `qwen/architecture-notes-nov29`.

## Rules

- **Write only under `docs/research/` in your worktree.** No edits anywhere else, no browser,
  no network beyond the clones above, no hosted URLs, never push to `main`. Commit and push
  your branch after each note.
- **Mautic is GPL-3.0: describe it in your own words.** Use plain-language pseudo-code at most,
  and never paste or closely paraphrase its code.
- **changedetection.io (Apache-2.0), Dittofeed (MIT) and Activepieces (MIT core):** you may
  quote short snippets under 15 lines, each with its file path and license.
- **Never read** Activepieces' `packages/ee/` or `packages/server/api/src/app/ee`, or any other
  enterprise folder.
- **Every claim names the file it came from,** so Claude can check it. If unsure, say so.

## The four notes

Each note uses these sections:
1. **Purpose.**
2. **Entities and fields.**
3. **The state machine.**
4. **Scheduling and idempotency.**
5. **Failure handling and retries.**
6. **Edge cases their tests or code guard against.** This section is the most valuable.
7. **What Muse needs.**
8. **What Muse should skip.**
9. **Where it maps in Muse:**
   - `src/services/competitor_checks.py` and `scan_guard.py`;
   - `job_leases.py` and `digest_email.py`;
   - `ad_connections.py`.

The notes:

1. **`docs/research/changedetection-processors.md`:**
   - `changedetectionio/processors/` (`text_json_diff`, `restock_diff`, `image_ssim_diff`,
     `base.py`, `difference_base.py`);
   - how a watch stores history;
   - ignore and trigger filters;
   - how price and stock are read;
   - how noise is kept out of notifications.
2. **`docs/research/mautic-campaigns-and-consent.md`:**
   - `app/bundles/CampaignBundle` (events, the executioner, scheduling of delayed actions,
     decisions versus conditions versus actions);
   - `app/bundles/ChannelBundle` and LeadBundle's Do-Not-Contact (frequency rules, channel
     preferences);
   - `app/bundles/IntegrationsBundle` (`Auth`, `Sync`): how an integration is described,
     authorized and synced.
3. **`docs/research/dittofeed-journeys.md`:**
   - journeys, segments and the messaging steps in `packages/backend-lib`;
   - how a wait step and a send step stay idempotent;
   - what the "lite" deployment drops.
   - Muse will run this on Postgres plus its own lease scheduler, with no Temporal or ClickHouse.
4. **`docs/research/activepieces-mailchimp-shopify.md`:**
   - the community pieces for Mailchimp and Shopify: auth type, token refresh, the exact
     endpoints for creating a draft campaign (Mailchimp) and reading orders (Shopify);
   - rate limits and pagination.

Then tell Nav "done". Claude reviews every note against the cited files before anyone builds
from it.
