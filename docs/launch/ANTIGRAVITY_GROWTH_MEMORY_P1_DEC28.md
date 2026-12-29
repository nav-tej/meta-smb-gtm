# Growth Memory P1: Core Service, Protected Storage, and Profile "What we've learned" (Dec 28)

Branch: `gemini/growth-memory-p1-dec28` (from `origin/claude/ux-gap-ad-loop-nov17` at `071b6f8`).
Scope: `GROWTH_MEMORY_PLAN_DEC28.md` P1 (`growth_memory.py`, `document.growth_memory` workspace protection, API routes, and Profile's "What we've learned" panel).

## What changed

- **Models (`src/models/growth_memory.py`):**
  - Added `GrowthMemory`, `LearningItem`, `NextExperiment`, `MemoryHistoryEntry`, `ANGLE_LABELS` (12 shared angles), and API request/response schemas.
- **Service (`src/services/growth_memory.py`):**
  - `memory_context(document)`: builds a bounded prompt context block combining objective, active seller learnings, `untrusted_market_notes` (competitor patterns and market trends kept separate from seller instructions), dismissed learning texts, next experiments, and a compact voice summary.
  - `MEMORY_UPDATES`: shared instruction and JSON schema snippet for any Muse run to return optional `memory_updates` without an extra call.
  - `merge(document, updates, ...)`: deterministic validator and merger that drops fabricated evidence IDs, unlogged or mismatched outcome numbers, `market_trend` items without a competitor/check citation, and unknown experiment angles; computes server-only confidence tiers (`1=early`, `2-3=repeated`, `4+=strong`); keeps `seller_dismissed` learnings dismissed unless genuinely new verified evidence arrives; records bounded version history (last 5); never raises on malformed model output.
  - Seller actions: `read_memory`, `set_objective`, `dismiss_learning`, and `restore_learning`.
- **API & Workspace Protection (`src/api/growth_memory.py`, `src/api/main.py`, `src/api/accounts.py`):**
  - Added owner-bound, CSRF-checked, compare-and-set 409 routes: `GET /api/v1/growth-memory` (`Cache-Control: no-store`), `PUT /api/v1/growth-memory/objective`, `POST /api/v1/growth-memory/learnings/{id}/dismiss`, and `POST /api/v1/growth-memory/learnings/{id}/restore`.
  - Added `"growth_memory"` to protected keys in `PUT /api/v1/account/workspace` so browser workspace saves keep the stored value intact (or omit it if absent).
- **Profile UI (`src/api/static/growth-memory.js`, `src/api/static/growth-memory.css`, `src/api/static/profile.html`):**
  - Added the `#pfLearnedSection` ("What we've learned") panel on `/profile`, hidden in guest and sample modes.
  - Supports editing the seller's objective, reviewing active learnings with kind tags, server confidence badges, and source counts, clicking `"Not true"` to dismiss a learning, and restoring dismissed items from `"Marked not true (N)"`.
  - Uses DOM-only text rendering and outlined buttons (`>= 44 px`), preserving Profile's one-filled-button rule and broadcasting `muse:workspace-version`.

## Verification

- `ruff check .` and `ruff format --check .`: passed.
- Unit, API, and workspace protection tests (`test_growth_memory.py`, `test_no_secrets_committed.py`, `test_brand_tone.py`): 16/16 passed.
- Playwright E2E at 375 and 1440 px on `127.0.0.1` (`test_growth_memory_e2e.py`, `test_frontend_followups_e2e.py`, `test_market_workspace_e2e.py`, `test_claude_files_a11y_e2e.py`): 15/15 passed.
- Launch audits: `launch_account_audit.py` 27/27, `launch_browser_audit.py` 20/20.
- 8/8 Node UI contracts: passed.
- Mutations (`/Users/nav/muse-worktrees/.coordinator/mutations/growth_memory_mutations.py`): 12/12 caught, byte-for-byte restored, unmutated re-verify passed.
