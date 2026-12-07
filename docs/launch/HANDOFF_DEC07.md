# Handoff, Dec 7

The Dec 7 release (see the top of AGENTS.md for its commit and rollback) contains:
- Codex's `setup_runs` ledger and guarded crawls;
- Antigravity's setup reload, profile sync and inline guest demo;
- Claude's whole-word keyword fix.

The Dec 6 assignments are done. Codex and Antigravity are merged. Hermes stalled twice before a
first commit, so Claude wrote the copy audit: `docs/launch/HERMES_COPY_AUDIT_DEC06.md`.

**Who does what:**

| Agent | Brief | Branch | Covers |
|---|---|---|---|
| Antigravity | `antigravity-guest-home-copy-dec07.md` | `gemini/guest-home-copy-dec07` | one filled button in the guest hero, chips after the scan, new items on profile cards, the page copy rows |
| Codex | below | `codex/server-copy-dec07` | the server message rows of the copy audit |
| Hermes | none | | free; the copy audit is done |

**The word for the paid switch:** "live AI" (for example "Turn on live AI (uses 1 run…)"), unless
Nav picks another one here before the agents start.

## Yours (no file is shared)

- **Antigravity:**
  - `src/api/static/` except `legal/`;
  - `src/services/seller_profile.py` (the card `keys` field and the audit's row 1128);
  - their tests and version pins.
- **Codex:**
  - message strings in `src/api/*.py` and `src/services/*.py` except `seller_profile.py`;
  - `tests/test_plain_server_errors.py` and the other tests that pin those strings.
- **Nav:** the `legal/` rows.

## Paste-ready prompts

**Antigravity:**

> Read AGENTS.md, docs/launch/HANDOFF_DEC07.md, docs/launch/antigravity-guest-home-copy-dec07.md
> and docs/launch/HERMES_COPY_AUDIT_DEC06.md on origin/claude/ux-gap-ad-loop-nov17. Do the brief on
> a new branch gemini/guest-home-copy-dec07 from that tip and open a PR into
> claude/ux-gap-ad-loop-nov17. Edit only the files HANDOFF_DEC07.md lists for you. Local browser
> tests only (127.0.0.1), no SQL, env, Vercel or live Muse calls. Commit and push after each part,
> leave nothing uncommitted, and tell Nav "done" with the PR link.

**Codex:**

> Read AGENTS.md, docs/launch/HANDOFF_DEC07.md and docs/launch/HERMES_COPY_AUDIT_DEC06.md on
> origin/claude/ux-gap-ad-loop-nov17. On a new branch codex/server-copy-dec07 from that tip, apply
> every row in the audit for files under src/api/*.py and src/services/*.py (skip rows whose
> suggestion is "Keep", and skip seller_profile.py, which Antigravity owns). Use "live AI" for the
> paid switch unless HANDOFF_DEC07.md says otherwise. Update every test that pins a changed string
> in the same commit, keep tests/test_plain_server_errors.py passing, and add a test that no
> HTTPException detail or user message in those files starts with "Muse" or contains an em dash.
> Run the full gate, both audits and the 8 Node contracts, plus 2 mutation checks (put one old
> string back each time). Write docs/launch/CODEX_SERVER_COPY_DEC07.md, open a PR into
> claude/ux-gap-ad-loop-nov17, leave nothing uncommitted, and tell Nav "done" with the PR link.

## Waiting on Nav

- **Turning on setup research** (`NAV_GO_LIVE.md` step 7; the code is live):
  - apply `setup_runs.sql`, then the updated `account_deletion.sql`;
  - one live test on your account, about $0.05;
  - set `RESEARCH_RUN_LIVE=true`.
- **The legal page rows** in the copy audit.
- **"Local tools"** in the guest header: hide it from sellers, or keep it for the demo.
- **Unchanged:**
  - abuse controls v2 (step 2);
  - the email code (step 6);
  - the digest keys;
  - the Vercel plan before Dec 21;
  - the homepage title;
  - the "people to pitch" step;
  - sending from the seller's own inbox.
