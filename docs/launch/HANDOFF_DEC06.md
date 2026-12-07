# Handoff, Dec 6 (afternoon PT)

Production runs `daa3779` (PR #27, "Your context" on Profile). The next goal is turning on
`RESEARCH_RUN_LIVE`, the setup research run (steps 2 to 4). `NAV_GO_LIVE.md` step 7 lists what
must land first:
- the reload fix;
- the free-call count out of the workspace document;
- the similar-business crawl through the scan guard;
- one live test.

**Who does what:**

| Agent | Brief | Branch | Covers |
|---|---|---|---|
| Codex | `codex-setup-runs-dec06.md` | `codex/setup-runs-dec06` | step 7 items 2 and 3, plus the two remaining unguarded crawls |
| Antigravity | `antigravity-research-reload-dec06.md` | `gemini/research-reload-dec06`, then `gemini/logged-out-demo-v2-dec06` | step 7 item 1, two-way profile sync, then the logged-out demo |
| Hermes | `hermes-copy-audit-dec06.md` | `hermes/copy-audit-dec06` | a list of seller-facing "Muse", em dashes and developer words |

**After these land:**
- Claude merges and releases.
- Nav OKs `setup_runs.sql` and the updated `account_deletion.sql`, and one live test on their own
  account (calls 1 and 2, about $0.05).
- Then `RESEARCH_RUN_LIVE=true`.

## Yours (so Codex and Antigravity never edit the same file)

- **Codex:**
  - `src/api/setup_steps.py`;
  - `src/services/research_run.py`;
  - `src/services/usage_meter.py` (`reserve_public_work` only);
  - `src/api/intel.py` (`/ingest-storefront` only);
  - `src/api/seller_memory.py` (the YouTube oEmbed route only);
  - new `supabase/migrations/setup_runs*.sql`, plus `account_deletion.sql`, its rollback and
    `scripts/delete_account.py`;
  - new PGlite tests;
  - `NAV_GO_LIVE.md` step 7.
- **Antigravity:**
  - `src/services/seller_profile.py` (the profile response);
  - `src/api/profile.py` (the two messages);
  - `welcome.*`, `profile.*`, `seller-memory.*`, `index.html` (part 3);
  - their tests and version pins.
- **Hermes:** `docs/launch/HERMES_COPY_AUDIT_DEC06.md` only.
- **A shared test file** (for example `tests/test_api_calls_per_page_e2e.py`): change only your
  own lines and say so in the PR.

## Paste-ready prompts

**Codex:**

> Read AGENTS.md, docs/launch/HANDOFF_DEC06.md and docs/launch/codex-setup-runs-dec06.md on
> origin/claude/ux-gap-ad-loop-nov17, then do the brief on a new branch codex/setup-runs-dec06
> from that tip. Edit only the files HANDOFF_DEC06.md lists for you. No live Muse calls, no SQL
> applied, no env or Vercel changes. Push after each checkpoint, open a PR into
> claude/ux-gap-ad-loop-nov17 when done, leave nothing uncommitted, and tell Nav "done" with the
> PR link.

**Antigravity:**

> Read AGENTS.md, docs/launch/HANDOFF_DEC06.md and docs/launch/antigravity-research-reload-dec06.md
> on origin/claude/ux-gap-ad-loop-nov17. Do parts 1 and 2 on gemini/research-reload-dec06 from
> that tip and open a PR into claude/ux-gap-ad-loop-nov17. Then do part 3 on
> gemini/logged-out-demo-v2-dec06 and open a second PR. Edit only the files HANDOFF_DEC06.md lists
> for you. Local browser tests only (127.0.0.1), no SQL, env, Vercel or live Muse calls. Commit and
> push after each checkpoint, leave nothing uncommitted, and tell Nav "done" with each PR link.

**Hermes:**

> Read AGENTS.md sections 1, 6 and 11, then docs/launch/hermes-copy-audit-dec06.md on
> origin/claude/ux-gap-ad-loop-nov17. Change no code and use no browser. Write
> docs/launch/HERMES_COPY_AUDIT_DEC06.md on a new branch hermes/copy-audit-dec06, committing after
> every few files. Push, open a PR into claude/ux-gap-ad-loop-nov17 if you can, and reply with
> git log --oneline -1.

## Still waiting on Nav (unchanged)

- **Abuse controls v2:** `abuse_controls_v2.sql`, then `account_deletion.sql`, then
  `ABUSE_CONTROLS_DB_ENABLED=true` (`NAV_GO_LIVE.md` step 2).
- **The email code at sign-up** (step 6).
- **The digest:** a Resend domain, `RESEND_API_KEY` and `EMAIL_POSTAL_ADDRESS`.
- **Optional:** weekly watchlist checks (step 5) and `PROFILE_SUMMARY_LIVE`.
- **Decisions:**
  - the Vercel plan before the Dec 21 downgrade reminder (Hobby excludes commercial use);
  - the homepage title;
  - the "people to pitch" step;
  - sending from the seller's own inbox.
