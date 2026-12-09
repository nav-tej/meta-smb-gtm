# Handoff, Dec 7

The Dec 7 release (see the top of AGENTS.md for its commit and rollback) contains:
- Codex's `setup_runs` ledger and guarded crawls;
- Antigravity's setup reload, profile sync and inline guest demo;
- Claude's whole-word keyword fix.

The Dec 6 assignments are done. Hermes stalled twice before a first commit, so Claude wrote the
copy audit: `docs/launch/HERMES_COPY_AUDIT_DEC06.md`.

**Why this round (Nav said yes, Dec 7):** setup research is about to go on, and plan v2's
10-creator test asks whether creators post in week 1, come back in week 2 and click checkout. But
everything setup produces stays on `/welcome`:
- the similar businesses it finds never reach the watchlist;
- the first posts can't be opened in Create;
- "Mark posted" never reaches Home or Results.

The test's emails don't exist. Free setup calls also share the $100 budget paying sellers use.

**Who does what:**

| Agent | Brief | Branch | Covers |
|---|---|---|---|
| Antigravity | `antigravity-setup-loop-dec07.md` | `gemini/setup-loop-dec07`, then `gemini/page-copy-dec07` | the guest hero; setup results reach Watch, Create and Home; the test's two questions, edit share and setup time; new items on profile cards; then the page copy rows |
| Codex | `codex-trial-pool-emails-dec07.md` | `codex/trial-pool-emails-dec07` | a $5-a-day budget for free setup calls; the Day-3 check-in and week-2 pack emails, built and off; then the server copy rows |
| Hermes | none | | free |

**The word for the paid switch:** "live AI" (for example "Turn on live AI (uses 1 run…)"), unless
Nav picks another one here before the agents start.

## Update, Dec 8 (second round)

- **Done:** Antigravity `gemini/profile-quality-dec08` (0 wrong on all six scored sites) and Codex
  PR #32 (`setup_daily_pool.sql` and the lifecycle emails, both off). Claude merges and releases
  both. Each new brief checks that its previous work is in before starting.
- **Antigravity next:** `antigravity-plain-pages-dec08.md`.
  - Find items and the About story on plain pages without schema: artofsarabjitsingh.com showed
    none.
  - Books without `Book` JSON-LD.
  - Page choice within the 12-page budget.
  - The coach site guessed as art.
- **Codex next:** `codex-creator-test-report-dec08.md`.
  - A read-only operator report that scores the 10-creator test against plan v2's four bars.
  - A `profile_confirm` release check.
  - The server wording rows skipped on Dec 7.

**Antigravity prompt:**

> Read AGENTS.md and docs/launch/antigravity-plain-pages-dec08.md on
> origin/claude/ux-gap-ad-loop-nov17. Run the "Start only from" check in the brief; if it prints
> ready, do the brief on a new branch gemini/plain-pages-dec08 from that tip and open a PR into
> claude/ux-gap-ad-loop-nov17. Local server only (127.0.0.1), no SQL, env, Vercel or live Muse
> calls, and no third-party site text in the repo. Commit and push after each part, leave nothing
> uncommitted, and tell Nav "done" with the PR link.

**Codex prompt:**

> Read AGENTS.md and docs/launch/codex-creator-test-report-dec08.md on
> origin/claude/ux-gap-ad-loop-nov17. Run the "Start only from" check in the brief; if it prints
> ready, do the brief on a new branch codex/creator-test-report-dec08 from that tip. Read-only
> against hosted data, no SQL applied, no env or Vercel changes, no live Muse calls, no emails.
> Push after each part, open a PR into claude/ux-gap-ad-loop-nov17, leave nothing uncommitted,
> and tell Nav "done" with the PR link.

## Update, Dec 8

- **Antigravity:** done with `antigravity-setup-loop-dec07.md` (both branches pushed). Claude
  merges and releases them. **Next:** `antigravity-profile-quality-dec08.md`, on branch
  `gemini/profile-quality-dec08`, which starts after the merge (the brief has the check).
- **Codex:** stopped on a usage limit Dec 7 with uncommitted work. `setup_runs.sql` is applied
  in production now, so the daily budget moves to a new `setup_daily_pool.sql`. Skip the
  `seller_memory.py` copy rows; Antigravity has them.

**Antigravity prompt:**

> Read AGENTS.md and docs/launch/antigravity-profile-quality-dec08.md on
> origin/claude/ux-gap-ad-loop-nov17. Run the "Start only from" check in the brief; if it prints
> ready, do the brief on a new branch gemini/profile-quality-dec08 from that tip and open a PR into
> claude/ux-gap-ad-loop-nov17. Local server only (127.0.0.1), no SQL, env, Vercel or live Muse
> calls, and no third-party site text in the repo. Commit and push after each part, leave nothing
> uncommitted, and tell Nav "done" with the PR link.

**Codex resume prompt:**

> Resume codex/trial-pool-emails-dec07 in /Users/nav/muse-worktrees/trial-pool-emails-dec07.
> setup_runs.sql is applied in production: don't edit it. Revert your setup_runs.sql and
> setup_runs_rollback.sql edits and move the daily budget into a new
> supabase/migrations/setup_daily_pool.sql plus rollback (see the updated
> docs/launch/codex-trial-pool-emails-dec07.md on origin/claude/ux-gap-ad-loop-nov17). Skip the
> seller_memory.py copy rows. Finish the lifecycle service so the routes import, run the checks,
> then commit, push and open the PR.

**Claude changed setup while you work (released Dec 7 as PR #31, `379fd83`):**
- `welcome.html`, `welcome.js` and `welcome.css` (`20261207-sm1`): the profile summary, the
  describe path, the email prefill and evidence-only chip pre-selection;
- `src/api/profile.py` (new `/confirm`) and `src/services/seller_profile.py` (`preselect` on two
  gaps);
- `src/utils/sitemap.py`.

Antigravity: rebase or merge the integration tip before opening your PR, keep both changes in
`welcome.*`, and bump past `20261207-sm1`. Claude resolves anything left at merge.

## Yours (no file is shared)

- **Antigravity:**
  - `src/api/static/` except `legal/`;
  - `src/api/setup_steps.py` (the posted route and a new feedback route only);
  - `src/services/seller_profile.py` (`card.keys` and the audit's row 1128);
  - their tests and version pins.
- **Codex:**
  - `src/services/research_run.py`, `src/services/usage_meter.py`;
  - new lifecycle email modules and routes, `src/config.py`, `.env.example`;
  - the new `setup_daily_pool*.sql` and `lifecycle_emails*.sql`, `account_deletion*.sql`,
    `scripts/delete_account.py`;
  - `vercel.json` crons, `scripts/release_check.py`, `scripts/lifecycle_dry_run.py`;
  - the server copy rows, outside Antigravity's two Python files.
- **A shared test file** (for example `tests/test_api_calls_per_page_e2e.py`): change only your own
  lines and say so in the PR.
- **Nav:** the `legal/` rows of the copy audit.

## Paste-ready prompts

**Antigravity:**

> Read AGENTS.md, docs/launch/HANDOFF_DEC07.md and docs/launch/antigravity-setup-loop-dec07.md on
> origin/claude/ux-gap-ad-loop-nov17. Do parts 1 to 4 on a new branch gemini/setup-loop-dec07 from
> that tip and open a PR into claude/ux-gap-ad-loop-nov17. After Claude merges it, do part 5 on
> gemini/page-copy-dec07 and open a second PR. Edit only the files HANDOFF_DEC07.md lists for you.
> Local browser tests only (127.0.0.1), no SQL, env, Vercel or live Muse calls. Commit and push
> after each part, leave nothing uncommitted, and tell Nav "done" with each PR link.

**Codex:**

> Read AGENTS.md, docs/launch/HANDOFF_DEC07.md and docs/launch/codex-trial-pool-emails-dec07.md on
> origin/claude/ux-gap-ad-loop-nov17, then do the brief on a new branch codex/trial-pool-emails-dec07
> from that tip. Edit only the files HANDOFF_DEC07.md lists for you. No SQL applied, no env or
> Vercel changes, no live Muse calls and no real email sends. Push after each part, open a PR into
> claude/ux-gap-ad-loop-nov17 when done, leave nothing uncommitted, and tell Nav "done" with the
> PR link.

## Waiting on Nav

- **Turning on setup research** (`NAV_GO_LIVE.md` step 7; the code is live):
  - **SQL, all applied** (Nav's OK each time):
    - Dec 7: `setup_runs.sql` and `account_deletion.sql`;
    - Dec 8: `setup_daily_pool.sql`, `lifecycle_emails.sql` and the updated
      `account_deletion.sql`.
  - **Left:**
    - set `RESEARCH_RUN_LIVE=true`;
    - one live test on your account, about $0.05.
- **For the test emails** (the code is live and `lifecycle_emails.sql` is applied):
  - `EMAIL_LINK_SECRET`;
  - the Resend domain, `RESEND_API_KEY` and `EMAIL_POSTAL_ADDRESS`;
  - then the flag.
- **The 10 creators to invite** (plan v2; your mom's shop first).
- **The legal page rows** in the copy audit.
- **"Local tools"** in the guest header: hide it from sellers, or keep it for the demo.
- **Unchanged:**
  - abuse controls v2 (step 2);
  - the email code (step 6);
  - the Vercel plan before Dec 21;
  - the homepage title;
  - the "people to pitch" step;
  - sending from the seller's own inbox.
