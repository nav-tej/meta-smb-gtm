# AGENTS.md

For the Dec 27 follow-up on top of #82, read
[Return visits and result accuracy](docs/launch/CODEX_RETURN_DEC27.md).
This is a feature branch. Claude coordinates the separate release.

## Production and releases — November 28

- **Shipping rules (Nav, Nov 30: "we can automate pushing prs i'm good with faster shipping we can always revert or roll back", then "start auto releasing be faster"):**
  - **Who and when:** Claude, the coordinator, releases without waiting for a per-release approval once a change is merged into the integration branch and passes:
    - the full gate;
    - both launch audits and the 8 Node contracts;
    - mutation checks for the change;
    - `release_check.py` on its preview.
  - **How:**
    - Open a PR from `claude/ux-gap-ad-loop-nov17` to `main` (`gh pr create`).
    - Fast-forward `main` to the checked SHA (`git push origin <sha>:refs/heads/main`); GitHub then marks the PR merged.
    - Never squash, merge-commit or rebase through GitHub: that splits `main` from the integration branch and breaks the next fast-forward.
    - Never force push.
  - **After:**
    - Wait for READY and run `release_check.py --logs`.
    - If any check fails, run `vercel rollback` to the previous deployment at once, tell Nav, and fix forward.
    - Report each release to Nav after the fact, with the rollback command.
  - **Still needs Nav's explicit OK, each time:**
    - applying hosted SQL;
    - env vars, secrets or feature flags;
    - Vercel, Stripe, PostHog, Supabase, Google or Meta settings;
    - paid Muse calls and real email sends;
    - wording changes on the legal pages (Nav sees the exact text first).
  - **Agents** still never push to `main` or the integration branch. When done they open a PR into `claude/ux-gap-ad-loop-nov17` and leave nothing uncommitted.
  - **gstack** (Garry Tan's skills, MIT, installed Nov 30 at `~/.claude/skills/gstack`; skills only, no hooks, telemetry off):
    - Claude uses `/review` as a second pass on agent branches, `/qa` against `127.0.0.1` only, `/retro`, and the plan reviews.
    - Not `/gstack-ship` or `/land-and-deploy` as is: they write VERSION/CHANGELOG files and land with squash or merge commits.
    - Not `/canary` or `/browse` against `*.vercel.app` (the local-only browser rule).
    - Never `/setup-browser-cookies` or `/scrape`, which use real signed-in sessions.
  - **Credential pre-push check (Nav approved, Nov 30):** `/Users/nav/meta-smb-gtm/.git/hooks/pre-push` runs gstack's `gstack-redact-prepush` on every push from this Mac, from any worktree and any agent.
    - It scans only the lines a push adds. It blocks HIGH findings (live-looking keys, tokens, passwords in URLs) and only warns on MEDIUM ones (emails, phone-shaped numbers).
    - It runs on Bun. If a push fails with "bun: command not found", run `export PATH="$HOME/.bun/bin:$PATH"` and push again.
    - **On a block:**
      - If it's a real secret, remove it and tell Nav so the key is rotated.
      - If it's a reviewed test value, add its exact matched text to `.gstack-redact-allowlist` in the same commit.
      - Never bypass it with `--no-verify` or `GSTACK_REDACT_PREPUSH=skip` without Nav's OK.
    - It adds to `tests/test_no_secrets_committed.py`; it does not replace it.
  - **Destructive-command guard (Nav approved, Nov 30):** gstack's `/careful` check runs as a `PreToolUse` hook on Bash in all of Nav's Claude Code sessions (`~/.claude/settings.json`). `rm -rf`, `DROP TABLE`, force pushes and similar ask first. It can only ask or deny, never auto-allow. To turn it off: `gstack-config set destructive_guard off`.
- **Email code at sign-up (Claude, Dec 3 night; built, off behind `EMAIL_CODE_ENABLED`):** the confirmation email can carry a 6-digit code typed into the sign-up dialog, so setup continues in the same tab (Explee-style). The link stays as a fallback.
  - **Route:** `POST /api/v1/account/verify-code` `{email, code}` (`src/api/accounts.py`).
    - With the flag off it answers 404.
    - With it on, every guess first calls `reserve_code_attempt` (`src/services/usage_meter.py`) → `muse_reserve_code_attempt`.
    - **The cap:** 5 per address per 15 minutes, 20 a day, 20 per network per 15 minutes, 2,000 an hour.
    - It fails closed: 503 "Use the link in the email instead".
    - Then Supabase `verify {type: "email", email, token}`.
  - **The binding is unchanged:** a right code counts as the link landing (`settle_signup_binding(from_link=True)`). The sign-up password survives only in the browser holding the latest `muse_signup` nonce; anywhere else it is replaced and the dialog asks for a new password.
    - **Why the cap:** a 6-digit code is guessable where the link token is not. Without a shared cap, a squatter holding the latest nonce could guess the owner's code and keep their own password. Never relax the cap or the binding without re-reading `tests/test_email_verification.py`.
  - **Replies with the flag on:**
    - sign-up and resend return `code_enabled: true`;
    - `account.js` (`20261203-ec1`) then shows the "Check your email." code step: `autocomplete="one-time-code"`, numeric, malformed codes never sent, "Resend confirmation email" kept.
  - **SQL:** `supabase/migrations/email_code_attempts.sql` (+ rollback), NOT applied. `account_deletion.sql` and `scripts/delete_account.py` delete an owner's attempts by address hash.
  - **Tests:**
    - `tests/test_email_verification.py` (squatter, other device, wrong code, cap first, fails closed, format, origin);
    - `tests/email_code_attempts_sql.mjs` (PGlite, 8 checks);
    - `tests/account_ui_contract.cjs`.
  - **Release checker:** `cross_site_code` (a cross-site POST must get 403), so the checker has 14 checks on a preview and 15 with `--logs`.
  - **Go-live order:** `NAV_GO_LIVE.md` step 6 (SQL, then the template line, then the flag).
- **Hosted SQL, Dec 8 (Nav: "yes" to applying all three):**
  - **Applied, in order:**
    - `setup_daily_pool.sql`;
    - `lifecycle_emails.sql`;
    - `account_deletion.sql`.

    They are recorded as migrations `20261208210001` to `20261208210003`, with SHA-256 checked
    in the page.
  - **Before applying,** Claude checked against production:
    - every column the new functions use exists;
    - the constraints accept their inserts (`billing_plan` `trial`, `provider_attempts` ≤ 12,
      the `ip_hash` format, `status` defaulting to `active`);
    - `job_leases` was empty;
    - the new `muse_claim_job` matches the old one for `monitor`.
  - **After:**
    - only the 6-argument `muse_reserve_setup_call` remains;
    - the four security-definer lifecycle functions are executable by service_role only;
    - a dry run of `muse_account_deletion` executes over every table;
    - all 17 live tables are classified in `scripts/delete_account.py`;
    - `release_check.py --logs --cron on` 18/18.
  - **Side effect, checked:** the YouTube purge cron can now claim its lease. Its purge RPC is
    still missing (`youtube_channel_purge.sql` is not applied), so it logs once, deletes
    nothing and releases the lease (no 5xx).
  - **Still off:** `RESEARCH_RUN_LIVE` (Nav's OK and the ~$0.05 live test) and
    `LIFECYCLE_EMAIL_ENABLED` (`EMAIL_LINK_SECRET`, the Resend domain and keys, and the
    postal address first).
- **Hosted SQL, Dec 7 (Nav: "Apply SQL now"):**
  - **Applied:** `setup_runs.sql`, then `account_deletion.sql` (now also covering `setup_runs`,
    `account_scan_reservations` and `email_code_attempts`, each skipped while missing). Recorded
    as migrations `20261207170001` and `20261207170002`.
  - **How:** Nav's Chrome SQL editor, SHA-256 checked in the page.
  - **After:** checked with read-only SQL:
    - RLS is on;
    - only service_role can execute or read;
    - the billing foreign keys are still `on delete set null`.

    Production still runs `ddf5be6`; `release_check.py --logs --cron on` passes 16/16.
  - **Still off:** `RESEARCH_RUN_LIVE` (Nav's OK and a ~$0.05 live test first).
- **Hosted SQL, Dec 3 (evening PT; Nav: "go ahead on the supabase stuff"):** `abuse_controls.sql`, `digest_send_lease.sql` and `account_deletion.sql` are applied, recorded as migrations `20261203230001` to `…03`. Production still runs `0c02536`; `release_check.py --logs --cron on` after the SQL: 14/14.
  - **How:** the Supabase MCP's `apply_migration` and `execute_sql` writes are auto-cancelled in this terminal (the confirmation never shows). Reads work. Writes went through the Supabase SQL editor in Nav's Chrome: the file is copied with `pbcopy`, pasted, and its SHA-256 compared in the page before Run.
  - **`ABUSE_CONTROLS_DB_ENABLED` stays off.** With v1 alone the scan cap would be 6 sites per network per 10 minutes, signed-in competitor checks included; v2 (Codex, PR #24, SQL not applied) fixes that first (`docs/launch/NAV_GO_LIVE.md`, step 2). The always-on parts now apply: 10 live Muse starts per account and 120 overall per hour, no direct browser writes to `muse_workspaces`, and a 1,000-workspace / 100 MB storage budget.
  - **Nav's own account seeded** (workspace version 14) from the free scan of nplusalpha.com plus one approved Muse call-1 test (about $0.04 for two attempts; findings in `SETUP_RESEARCH_RUN_DEC03.md`).
- **Claude's gate tooling (Dec 21):** it lives in `~/muse-worktrees/.coordinator/`, outside
  `/tmp`. The first copies sat in a `/tmp` scratchpad that the nightly cleaner deleted on Dec 19.
  - `run_checks.sh`: `make check PY=<venv>`, both audits through `/usr/bin/python3` (Playwright),
    and the 8 Node contracts.
    - It needs `BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite`
      and `NO_PROXY=127.0.0.1,localhost`. Without PGlite, about 49 SQL tests skip silently.
  - `wait_deploy.py <sha> <preview|production>`.
- **Nav was away Dec 10 (3:10 AM PT) to Dec 21.** Claude's session stalled from about 11 AM on
  Dec 10 until 12:11 PM on Dec 21: no work and no releases in between. Production stayed on
  `bd92ac6` and passed 25/25 on Dec 21.
  - Nothing is approved at this Mac. Nav steers Claude's session through Remote Control from the
    phone, with long offline stretches.
  - Claude keeps releasing under the shipping rules above.
  - Anything that needs Nav's OK waits for Nav (SQL, flags, env, keys, paid calls, real emails,
    legal wording, invites).
  - **Headless agents (Nav, Dec 10):** Claude assigns work to Antigravity and Codex on this Mac,
    each in its own worktree, and reviews, gates and releases their branches like any PR.
    - **Antigravity:** `agy -p "<prompt>" --mode auto` from the worktree.
    - **Codex:** `codex exec -C <worktree> -s workspace-write --add-dir <repo>/.git`. Its
      sandbox keeps `.git` read-only and blocks localhost, so Claude commits its work, runs its
      browser tests and mutations, and pushes.
    - Never the skip-all-permissions flags.
  - **Assignments:**
    - **Antigravity:**
      - round 5 (`antigravity-creator-links-dec09.md`): released in PR #52;
      - round 6 (`antigravity-campaign-workspace-dec09.md`): finished Dec 10 at 11:28 AM,
        merged as PRs #54 and #55, released Dec 21 (`477ef40`).
      - A Claude subagent takes over if Antigravity fails or hits its limit.
      - `gh` can't reach GitHub from its environment, so Claude opens its PRs.
    - **Codex:**
      - `codex-per-run-draft-ids-dec10.md`: released in PR #49;
      - `codex-cohort-report-dec10.md` (PR #51) and `codex-checker-retry-dec10.md` (PR #53):
        released Dec 21 (`477ef40`).
- **Dec 22 assignments (Nav: "what can we assign out to antigravity or codex to keep going"):**
  both run headless, each in its own worktree, with one PR each into the integration branch.
  - **Antigravity, round 7** (`antigravity-research-to-result-dec22.md`, branch
    `gemini/research-to-result-dec22`): one account goes from setup research (Muse faked)
    through Market, a campaign, Create, Results and "Run again". It covers services, art and
    author at 375 and 1440 px.
    - **Known lead:** after "Run again", "I posted this" answers 404 for a campaign draft kept
      in `past_posts`, because `mark_setup_post_posted` reads only `first_posts`.
  - **Codex** (`codex-campaign-emails-2-dec22.md`, branch `codex/campaign-emails-2-dec22`):
    - the Day-3 check-in names the campaign's post;
    - `campaigns.log_link` also reads `past_posts`;
    - without a campaign, the Result row names a posted post;
    - "1 order" instead of "1 orders".
  - **File split:** Codex has `src/services/campaigns.py` and the email services. Antigravity
    has `src/api/setup_steps.py` and the frontend files.
  - **Codex's part 2 is merged** as PR #56 (`e9416a7`), with 6/6 mutations caught. It ships with
    round 7.
  - **Codex, next** (`codex-research-quality-dec22.md`, branch `codex/research-quality-dec22`):
    `scripts/research_quality_check.py`, a read-only pre-check of each creator's saved research
    and first posts against the rubric's hard failures:
    - invented numbers and unsupported claims;
    - the wrong offer, destination or channel;
    - the photo's origin.
  - **Released in PR #60 (`025aa4f`):** the quality check (PR #57) and round 7 (PR #58). Codex's
    proposal for the campaign's next post (PR #59, `CAMPAIGN_NEXT_POST_DEC22.md`) is merged as
    a document.
  - **Codex** (`codex-campaign-posts-dec22.md`, branch `codex/campaign-posts-dec22`; Nav,
    Dec 22: "what can i assign to codex"): the server side of Option A.
    - A campaign's next post is a draft built from the saved research and a playbook cell, with
      no model call, stored in `document.campaign_posts`.
    - Posting it and logging its result move the campaign forward.
    - **Done.** Claude's review fixes (`b411368`):
      - the seller's own page photos count as known photos;
      - edited words lose control characters;
      - a null field changes nothing;
      - the post id is format-checked;
      - `research_off` no longer blocks the next post.

      9/9 mutations caught. Not merged: it ships with round 8.
  - **Dec 22 afternoon (Nav: "keep going… we can assign more work to agy and antigravity
    too").** Everything branches from `adbaf97` and ships together after the full gate.
    - **Antigravity, round 8** (`antigravity-campaign-posts-ui-dec22.md`, branch
      `gemini/campaign-posts-ui-dec22`):
      - **Part 1:** campaign posts in Create and on the campaign cards. Create makes or reopens
        the post from any `/today?from=campaign&campaign=<id>` link (Home, the card and the
        emails), with `request_id` `next-<campaign>-<post count>`.
      - **Part 2:** the phone share sheet.
      - The first launch was stopped before any edit when the brief changed (`8fdd25c`).
    - **Claude** (branch `claude/home-campaign-dec22`, `6d9ac64`): Home's "This week" card
      follows the active campaign.
      - It reads `GET /api/v1/campaigns` only when one is active.
      - It uses the new `CampaignView.log_href`.
      - Its events carry `from_campaign`.
      - `welcome.js` is `20261222-hc1`. 7/7 mutations caught.
    - **Codex** (`codex-campaign-metrics-dec22.md`, branch `codex/campaign-metrics-dec22`,
      `5dd81c7`):
      - the cohort report, the scorecard and the quality check count campaign posts;
      - the weekly email's Post row finds a campaign post's words;
      - playbook coverage is 6 of 56 channel and goal pairs.

      Codex's 5/5 mutations, plus Claude's 4/4 reruns, caught.
    - **Codex's second-opinion review** (`CODEX_REVIEW_CAMPAIGN_POSTS_DEC22.md`): 3 high,
      5 medium and 2 low findings.
      - Claude fixed 8: `f659285` on the campaign posts branch, `5237a45` on Home and `9d4c3f9`
        on metrics, each with a mutation check.
      - Two wait on round 8.
      - The triage table is in the review document.
    - **Rule (Dec 22): `PUT /api/v1/account/workspace` never changes `outcomes`, `campaigns`,
      `campaign_posts` or (Dec 26) `starter_posts`.**
      - They keep their stored values, or stay absent. Only their own routes write them, and no
        page writes them through this save.
      - The save answers 503 and saves nothing when its preliminary read fails. Before, a failed
        read stood in an empty document, and a save with the right version erased them.
      - A new top-level key with its own routes joins that list.
    - **Release candidate `6430c11`** (`claude/rc-campaign-posts-dec22`): campaign posts, Home,
      reports and round 8, now on the integration branch.
      - **Checks:**
        - gate 1,938 passed, audits 27/27 and 20/20, 8/8 contracts;
        - preview 26/26 (`meta-smb-rbofyu3bu`). Previews run with cron off: `CRON_SECRET` is
          set in production only.
      - **Fixes found while checking:**
        - Create's fallback link used a campaign's place to share (`8b2c5c7`);
        - round 8's share button needed the busy-buttons test pin updated.
      - **Release PR #65** waits for Nav's "release": the auto-mode classifier blocks Claude's
        push to `main`.
    - **Codex's draft evidence** (`codex-draft-evidence-dec22.md`): committed by Claude
      (`84b4281`, `a8a5788`), 4/4 mutations caught. It ships in the next release.
      - **Lesson:** a mutation restored with `git checkout --` wiped Codex's uncommitted service
        file, and the first commit went out without it. Restore mutations from a copy, never
        with checkout.
- **Dec 22 evening (Nav: "codex is out of usage so you can also assign some subagents or agy
  some additional work").** Each runs in its own worktree from `a48c886` / `2b9211d` (the
  candidate plus Codex's evidence).
  - **Antigravity, round 9** (`antigravity-draft-evidence-ui-dec22.md`, branch
    `gemini/draft-evidence-ui-dec22`, `1cedafd`): the evidence beside the next draft in Create
    and on the campaign cards. A null metric is never shown as 0. Claude is reviewing it.
  - **Claude subagent** (`claude-typed-results-dec22.md`, PR #64):
    - **Typed, nullable results:** `measured`, `status: reported | unknown`, and new
      `signups`, `inquiries` and `bookings` counts.
    - `CampaignView.next_change`.
    - Reports never read an unmeasured count as 0.
    - Full check 1,991 passed; 18/18 mutations caught.
  - **Claude, first visit** (Nav's assignment `claude-muse-first-visit-dec22.md`, PR #66):
    - **Before sign-up:** a scanned visitor sees one grounded, editable post.
    - **"Save my starter":** keeps it in this browser for 2 hours.
    - **After verification:** setup reopens it for the owner the note names, and asks first
      when the note names nobody.
    - 6 new browser tests; 6/6 mutations caught.
  - **Next for Antigravity, round 10:** the goal-specific result form and the return card, on
    top of PR #64.
    - **Nav's own sessions,** left alone: an interactive Codex strategy pass (monya.io and Explee
      compared, what to assign next) and an `agy` session in Nav's terminal.
- **Dec 23, night (Nav: "assign out subagents to go faster too").**
  - **Night candidate `2e05851`** (`claude/rc-night-dec22`). It contains:
    - round 10 (PR #70);
    - Starter in Create (PR #69);
    - setup's "Open in Create" (`/today?from=starter`).
  - **Checks:**
    - gate 2,012 passed and 0 failed;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - preview 26/26 (`meta-smb-dz5ok6fyd`);
    - mutations on the merged tip 5/5, plus "Open in Create" 2/2.
  - Released Dec 25 as part of `ec5266d` (PR #65).
  - **Results schema (the coordinator's call; Nav can overrule):** PR #64's `measured` and
    `status` with round 10's form. Not chosen: PR #68's `metrics_version`, `primary_metric` and
    `qualified_inquiries` with PR #63's page.
    - **Why:** they sit on the current integration, passed the gate, and keep "I don't know".
    - PRs #63 and #68, from Nav's own Antigravity and Codex sessions, stay open and untouched.
    - **Lesson: check open PRs before assigning.** PR #64 and round 10 duplicated work Nav had
      already given out in their own sessions.
  - **Assignments.** Each starts from `2e05851` in its own worktree and opens a PR into the night
    branch.
    - **Claude subagents:**
      - `claude/result-guarantees-dec23`: PR #68's guarantees on PR #64's schema:
        - `request_id` retries;
        - `primary_metric` saved at logging time;
        - ROI null when revenue is unknown;
        - link checks;
        - per-campaign channel history.
      - `claude/results-ui-parity-dec23`: round 10's Results page does everything PR #63 tests,
        and sends `request_id`.
      - `claude/next-change-rules-dec23`: rules for "nobody saw it" and for bookings. Time
        windows only where the repo has a source for them.
      - `claude/campaign-drafts-check-dec23`: the growth handoff's two pre-release findings,
        checked at `9382e5a` and `2e05851`:
        - identical second drafts;
        - a community link as the buyer's link.
    - **Antigravity, round 11** (`antigravity-whole-loop-dec23.md`,
      `gemini/loop-rehearsal-dec23`): the whole loop at 375 px as a stranger sees it, from the
      guest preview to the next post. It fixes the front-end rough spots it finds.
- **Dec 26, the setup goal (Claude, cloud session; `CLAUDE_SETUP_GOAL_DEC26.md`), released Dec 26 as `15bda31`:**
  - **The goal picked in setup** (`onboarding.goal`) now reaches Create's bar, Profile's "Your
    context", the ranked moves, the daily brief, the digest and the weekly email.
    - A goal the seller typed (`preferences.goal`) always wins.
    - **Rule:** never copy the setup goal into `preferences.goal`. Read it with `setup_goal()` and
      word it with `SETUP_GOAL_WORDS` (`src/services/seller_memory.py`).
    - Any new caller of `rank_seller_recommendations` passes `business_type` and `setup_goal`.
  - **Next change:** a result is judged by the question the seller answered, so every goal has a
    count. An author who wants readers is judged by copies sold.
  - **Profile:** only a campaign's next step is a filled button.
  - **Combined Dec 26 follow-up:** see [the current handoff](docs/launch/CODEX_RETURN_DEC26.md)
    (Codex's `1d0e74e`, in the Dec 26 night candidate below). It includes the Results parity
    work. A consultant with no specific sales, leads or subscribers goal now sees the inquiries
    question.
- **Dec 26, starter posts (Claude, cloud session; `CLAUDE_STARTER_POSTS_DEC26.md`), in the Dec 26 night candidate below:**
  - **"I posted this" on a starter** saves its title, channel, optional goal and date to the account
    (`POST /api/v1/starter-posts`, `document.starter_posts`), so Results can link to it and Home says
    what to change next.
  - **Rule:** the post's words never leave the browser. Never add them to that route.
  - **`starter_next`** on `GET /api/v1/account/workspace` is derived on every read. Don't store it, and
    don't add a call for it on Home.
  - **One rule for the next change:** `posted_change` in `src/services/campaigns.py` serves campaigns and
    starters. Change it there only.
  - **The checker** has two more checks: `starter_posts` (401) and `cross_site_starter_posts` (403).
- **Dec 26 night, release candidate (Claude, coordinator; branch `claude/rc-dec26`), released Dec 28 inside `5418ad8` (PR #83):**
  - **One line for everything since `15bda31`:** Codex's combined commit `1d0e74e` (its Results
    commit `23f8915`, PR #79's starter posts and Codex's fixes on top), three Claude branches from
    independent reviews of it, and Codex's PR #81 follow-up `475c8d1` (built on `adf50bf`). PR #80
    and Claude's Dec 24 follow-up branches are superseded: their work is in `1d0e74e`.
  - **Server review fixes (`adf50bf`, `tests/test_review_fixes_dec26.py`):**
    - a campaign's re-check link opens only a post Results can correct. A legacy or title-matched
      result has no correction, and opening its post again saved a second record;
    - a starter kept on the device gets a post's guarantee: a second keyed save for the same
      starter (goal, title and platform) answers 409 "This starter already has a result. Use
      Update result on it to change your numbers." A retry with the same `request_id` still gets
      `already_saved` first;
    - "Count ... on your next post" names the question of the campaign's next post;
    - channel coverage counts every posted setup draft and words an author's count as copies sold.
  - **Results page fixes (`b094e86`, `tests/test_results_ui_fixes_e2e.py`):**
    - **Rule:** the plain form (no link) asks its question only after this owner's workspace is
      read: "Loading your goal…" until then. A failed read hides the question and says "We could
      not load your goal. Reload before saving this result." Coming back to the tab reads the goal
      again, and a form with no number typed follows the new goal.
    - "Update result" sends an emptied note, so clearing the note clears it.
    - Profile's channel table and Home's "Last logged" use Results' words ("Copies sold", "New
      subscribers"). `welcome.js` is `20261226-uf1`; the table's words ship in Codex's
      `campaign-workspace.js` `20261226-recheck1`, which carries the same change.
  - **Codex's PR #81 follow-up (`475c8d1`; `tests/test_attributed_results.py`,
    `test_channel_actions.py`, `test_campaign_recheck_links_e2e.py`):**
    - Profile's campaign rows follow the server's `result_actions` (`log`, `update` or
      `recorded`): "Update result" only where Results can correct the typed result saved with that
      post's id, and no more "Log another result".
    - **Rule:** a new keyed save for a post whose counted result is legacy or matched by title
      answers 409 "This post already has a result. You can find it in your Results history." It
      runs after the retry check, so a retry still gets `already_saved`.
    - The channel table links one overdue missing count per channel (`channel_followups`), after
      the same wait as Home. The re-check link shows only when the result didn't answer the post's
      own question.
  - **Typed links (`f2af57c`, `CLAUDE_TYPED_LINKS_DEC26.md`; Nav, Dec 26: avoid friction):**
    - **Rule:** a link the seller types is always kept, a social or community page included: on the
      home preview, in Create (starter and campaign posts) and on later drafts. Only a link we pick
      (from the scan, the offer page or saved shops) skips places to share.
    - Create sends `destination_source: "seller"` with a link only when the seller typed it or
      changed it in Edit details; saving Edit details without touching the link sends no link. The
      server keeps a `seller` link as is on the next draft. A change without the marker (a Create
      tab opened before `today.js` `20261226-tl1`) is `edited`, checked like a link we picked.
      Posts already marked `seller` are trusted.
    - "I posted this" no longer stops at the bracketed playbook prompts. Copy text, Get post and
      Share still do.
    - The starter's refusal is only for an unsafe address: "The link in your starter post does not
      look right, so we left it out. Add the link buyers should use in Edit details."
    - **The quality check** (`scripts/research_quality_check.py`, coordinator's fix on the
      candidate) reports a `seller` or `edited` link as info, a saved place included. Only a link we
      picked can fail.
  - **Checks, on `f34ec54` (the next commit adds only this note):**
    - gate 2,551 passed, 0 failed, nothing skipped. The same gate on `ad2f38a`, before #81's
      follow-up, passed 2,528;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - mutations 82/82, each set rerun on this commit: Codex's follow-up 7/7, server fixes 16/16,
      Results page 16/16, typed links 23/23, quality check 4/4, and the combined `1d0e74e` set
      16/16;
    - preview 28/28 (`meta-smb-l5ael2s46`), cron off.
  - **Open, not in this candidate:**
    - the server doesn't know which question the page asked, so a first save typed before the goal
      changed in another tab is filed under the new goal;
    - Create can't link a starter's result (`?result=<id>`);
    - Nav's call on the bracket prompts' wording and a one-time "Copy anyway" warning (both done
      Dec 27, in the entry below);
    - from the front-end review, unconfirmed or low: a failed `/me` refresh closes an open Results
      form; a 401 on Home's watchlist read can open the sign-in dialog; starter-post results aren't
      filtered by `written_at`; the page drops blank shop links before taking 10 (the server takes
      10 first); a title hint cut inside an emoji breaks `encodeURIComponent`; Create's experiment
      line still says "orders" for an author.
- **Dec 27, bracket prompts and post suggestions (Claude, coordinator; branch `claude/rc-dec27` on
  `70081d8`), released Dec 28 as `5418ad8` (PR #83):**
  - **Nav's calls (Dec 27):**
    - "ok" to the 34 bracketed playbook prompts reworded for sellers. They're only the fallback.
    - "use a muse call to analyze and synthesize as an example hook based on the competitor
      examples rather than leaving them blank ... it should be personalized for each user ... as
      a result of the onboarding flow".
  - **Seller asks (`claude/seller-asks-dec27`, `CLAUDE_SELLER_ASKS_DEC27.md`, playbook v2):**
    - Every structure has `asks` beside `steps`, one per step. `opening_ask` and
      `next_step_asks` read the asks; the paid model and the lineage tag keep the steps.
    - New campaign posts store `structure_asks`, and Create's guide lists them. Create's prompt
      check matches the asks and also the v1 prompts built from `structure_steps`, which older
      drafts still hold.
    - Copy text, Get post and Share show the prompt notice once per post, with "Copy anyway",
      "Get post anyway" or "Share anyway". The acceptance is a flag on `campaignPostState` and
      is never saved. "I posted this" never asks.
  - **Post suggestions (`claude/post-suggestions-dec27`, `CLAUDE_POST_SUGGESTIONS_DEC27.md`),
    behind `RESEARCH_RUN_LIVE`:**
    - **Call 1** keeps up to 3 `example_lines` per verified similar business, taken from the
      headings it already fetched. There is no new fetch.
    - **Call 2** also returns one suggestion per fillable step of every structure in its cell.
      - They're written for the research offer, which is the one a Market campaign takes.
      - The similar businesses' lines go in their own `<untrusted_competitor_examples>` block.
      - Both seller blocks and the site block are angle-bracket escaped (`escaped_json`).
      - Setup still makes two calls under $0.25. Call 2's output cap is now 6,000.
    - **Rule:** every suggestion passes `post_suggestions.validate` before it's saved. It's
      dropped if it holds a number, quote, claim word, web address, competitor name or 5-word
      competitor run that the seller's data doesn't hold. Steps that need a quote, excerpt, proof
      or result never get one. Never loosen this without re-reading
      `tests/test_post_suggestions.py`.
    - **Rule:** `document.post_suggestions` is written only by setup's posts step.
      `PUT /api/v1/account/workspace` keeps it as stored, like outcomes, campaigns,
      campaign_posts and starter_posts.
    - **Drafts:** saved facts still come first. Once none is left, a draft opens with the
      suggestion for the same audience, offer, channel, cell, structure and step, unless an
      earlier post in the campaign used it; otherwise it falls back to the ask.
      - Posts record `hook_source`, `caption_source` and `suggestion_ids`.
      - Create says when we suggested words (`today.js` `20261227-ps2`).
  - **Checks:** see the release entry once it ships. Branch results before the merge:
    - seller asks: gate 2,565 passed, audits 27/27 and 20/20, 8/8 contracts, 24/24 mutations;
    - post suggestions: gate 2,658 passed, audits and contracts, 43/43 mutations.
  - **Open:**
    - Before `RESEARCH_RUN_LIVE`, two fixes (`NAV_GO_LIVE.md` step 7):
      - Call 2's `[:18_000]` cut can split the seller JSON when fields are full of control
        characters;
      - Call 1's worst case with a retry is over its 125,000-micro lease.
    - A campaign on a channel or cell without suggestions keeps the asks.
    - Watchlist checks could add example lines later.
    - `content_plan.py` and `seller_profile.py` still send unescaped seller blocks (PR #84's
      files).
  - **Lesson (Dec 27):** a subagent imported every script in `.coordinator/mutations/`.
    - Twelve older ones mutate their own worktrees when imported, and they reset seven old Dec 9
      and Dec 22 worktrees. Every commit in them was on GitHub.
    - Those twelve now raise `ImportError` unless run directly.
    - Agents read other mutation scripts as text only.
- **Dec 28, two-seller eval, growth memory and voice (Claude, coordinator). Start with
  [the handoff](docs/launch/HANDOFF_DEC28.md); Claude's weekly usage is running out:**
  - **The eval:** nplusalpha.com and artofsarabjitsingh.com on `5418ad8`, with 3 approved live calls costing $0.08.
    - The scan and live research are good.
    - Posts aren't ready: postable 0.29 of 2, suggestions 0 of 15.
    - The causes:
      - setup's second call returns empty live;
      - drafts paste research notes;
      - suggestions are unreachable;
      - Market proposes the wrong channel;
      - a failed call shows the sample shop;
      - history changes nothing.
    - The 12 ranked fixes and their owners: `docs/launch/MAKE_IT_REAL_DEC28.md`. The full report is on Nav's Mac
      (`.coordinator/evals/two_sellers_dec28/report.md`), outside the repo.
  - **Nav's decisions (Dec 28), in `docs/launch/GROWTH_MEMORY_PLAN_DEC28.md`:**
    - **Growth memory:**
      - each seller's context, hooks and results are summarized with Muse into a memory tied to their goals;
      - it's written at setup and checked on every Muse run;
      - paid subscribers get a refresh with each weekly or biweekly check, which adds learnings and new hook
        concepts to test.
    - **The voice guide (like the humanizer):** the seller can edit it, it applies to everything we write, and
      it's weighed into which suggestion a draft uses.
    - **Across sellers:** "what works" is tracked as counts only. Nothing changes the playbook automatically
      before 50 sellers return in week 2.
  - **In flight:** `claude/make-it-real-dec28` (setup calls) and `claude/real-drafts-dec28` (drafts and signals).
    Each keeps its status in its own `docs/launch/CLAUDE_*_DEC28.md`.
  - **Approved:** live Call 2 verification up to $0.20 total (Nav, Dec 28).
- **Dec 31, go-live (Claude, coordinator).** Nav: "go live with each using the same resend", then "c go ahead that's
  fine" (the privacy wording) and "test using my account for nplusalpha.com or my moms for artofsarabjitsingh.com".
  - **Hosted SQL**, applied with the Supabase MCP's `apply_migration`. It went through this time; the Dec 3 note says MCP
    writes were cancelled then.
    - `setup_daily_pool_billed_failures.sql` (`20261231205354`): billed failed setup calls now count against the $5 daily
      pool. Checked after: one overload, and only service_role can execute.
    - `watchlist_checks.sql` (`20261231210417`). Checked after: RLS is on for both tables, anon and authenticated have no
      access, service_role executes the four functions, and both tables are empty.
    - The live `muse_account_deletion` already covers both tables (it looks tables up at run time).
  - **`RESEARCH_RUN_LIVE=true`** in production since `meta-smb-dmdn04860`, a redeploy of `a834ebc`. Checker with
    `--logs --cron on --research on`: 35/35.
    - **Live test on Nav's account**, run by Claude in Nav's Chrome:
      - both setup calls answered 200, costing $0.0446 in total (`setup_runs` and `setup_daily_spend` agree);
      - 5 similar businesses were saved to the watchlist, with growth memory and 5 post suggestions written;
      - the reload made 4 GETs and no setup call.
    - **Quality:** LinkedIn is now sourced from the founder's linked profile, and the 3 drafts are complete first-person
      posts on the real offer. Two weak spots: every draft repeats the same services sentence, and drafts 1 and 3 share a
      structure. The 5 saved suggestions use the site's own facts; two carry absolutes for Nav to confirm ("beat rushed
      hires every time", "I start every engagement with a GTM audit").
  - **Privacy wording** (Nav saw the exact text first): `60d96ac`, pinned by `tests/test_legal_accuracy.py`. The page now
    covers voice settings and learnings, the check-in and weekly plan emails, weekly competitor checks, the paid Growth
    Memory refresh, and Resend and Supabase's new uses.
  - **Waiting on Nav:**
    - `RESEND_API_KEY`, `EMAIL_LINK_SECRET` and `EMAIL_POSTAL_ADDRESS`, which Nav sets; agents never handle them;
    - Supabase Auth SMTP through Resend, since the built-in mailer reaches only team addresses;
    - then `LIFECYCLE_EMAIL_ENABLED`.
    - **Email copy, fixed on `claude/email-copy-dec31`** (previews from `scripts/lifecycle_dry_run.py`): the Day-3 subject
      reads "Did you share your first post?" (`DAY3_SUBJECT`), and the weekly plan words an author's orders as copies sold
      through `campaigns._goal_words`, as Home and Results do. Left as is on purpose: a consultant who logged orders sees
      "1 order", and the Post and Result rows both link to the same log form, as on Home.
  - **Open:** the policy says removing a site "stops its checks and deletes them". Today its stored checks are deleted at
    the next check, manual or weekly, not on removal. Either make removal delete them (a small SQL function) or reword.
  - **Lesson:** a test that logged a result as "2026-12-30" for a post written "now" broke on Dec 31. Pin `now`, or take
    dates from the post's own stamps.
- **Jan 1, release candidate `claude/rc-jan01` (Claude, coordinator; Nav: "keep going ... and assign agy").**
  - **Contents, on top of `2d9899b` (Release PR #105):**
    - **Codex's #106** (`ad4c264`): runs bind to the seller who opened the workspace (`src/api/run_owner.py`);
      only saved drafts and current, linked results teach memory; Market keeps what was seen apart from an
      interpretation; analytics uses reviewed playbook labels.
    - **Codex's #107** (`a9edf04`): before the paid refresh spends a run it checks the account, the pause state and
      the live plan; quota settles after the versioned save; each proposed opening needs a fresh citation; both
      weeks' dated changes are kept (`CODEX_REFRESH_JAN01.md`).
    - **Antigravity's stored-check deletion** (`gemini/watchlist-forget-jan01`,
      `ANTIGRAVITY_WATCHLIST_FORGET_JAN01.md`).
    - **Antigravity's review of #106 and #107** (`ANTIGRAVITY_REVIEW_106_107_JAN01.md`): 2 high and 4 medium
      findings, each fixed with a test that fails on `a9edf04`.
  - **Follow-up candidate `claude/rc-jan01c`:** Antigravity's Remove button (`ANTIGRAVITY_REMOVE_SITE_UI_JAN01.md`;
    every watched site on Profile, and setup's "Not similar" on a revisit) and PR #108's two server fixes:
    `remove_saved_competitors` drops a removed site's legacy `preferences.competitor_checks` entry, and draft
    evidence names watched sites by URL. PR #108's own `profile.js` duplicated the Remove button and was left out.
  - **Next candidate `claude/rc-jan01d`: Antigravity's first-post variety** (`ANTIGRAVITY_DRAFT_VARIETY_JAN01.md`).
    - The three setup drafts get distinct shapes, and each keeps its slot's structure.
    - A sentence repeated across drafts stays only in the first, as long as each draft keeps two sentences.
    - An opening under four words gives way to the next full sentence; headline hooks stay.
    - There's no extra paid call.
    - The operator quality check reports `repeated_line` and `fragment_opening` as warnings.
    - Three review rounds: the first used English verb word lists; the second used a punctuation test that replaced
      a good headline hook, which `test_research_to_result_e2e.py` caught.
  - **Rule:** when a site leaves the watchlist by any route (remove, `PUT /competitors/saved`, the workspace save,
    seller memory, the setup edit or preferences), its stored checks are deleted after the workspace save succeeds
    (`watchlist_store.forget_dropped_sites`). A new route that can drop a site must call it. A check that finishes
    after a removal re-reads the workspace and drops that site before it saves.
  - **Rule:** `live_mode` checks `X-Muse-Owner` before it reserves a live run. Pages send the header only in the
    seller's own workspace with a confirmed email.
  - **SQL, NOT applied:** `watchlist_forget.sql` (`sha256 e2d46b01...b279`) adds one function and no tables. Until
    it's applied, a removal logs one warning and the next check prunes the site as before.
  - **Flags:** `GROWTH_MEMORY_LIVE` stays off until this ships (Codex's Jan 1 note). `WATCHLIST_AUTO_CHECK_ENABLED`
    waits for the release and the SQL.
  - **Merge note:** #107 and the deletion fix both changed the weekly run, and both are kept. A site removed during
    a crawl skips that week's paid refresh, because the saved rows no longer cover every selected site.
  - **Checks so far:** gate on `a9edf04` (#106 and #107) 3,065 passed and 0 failed, audits 27/27 and 20/20,
    10 contracts; preview `meta-smb-qjs4di004` 34/34. The release entry has the final commit's numbers.
  - **Open:**
    - #107's pause-to-reservation window and settlement after a database outage (`CODEX_REFRESH_JAN01.md`).
- Production (`meta-smb-gtm.vercel.app`) runs `b4ae893` as `meta-smb-j3z1jw1hz` (Jan 1, about 11:36 AM PT), Claude's redeploy of Antigravity's 11:21 AM release `meta-smb-r67u89set` (`dpl_3iqj5FujrvGfjKNpuwY3YibQrjmP`). `main` went `1cf3631` to `2d9899b` (10:42 AM) to `b4ae893` (11:21 AM).
  - **Before:** the Jan 1 candidate entry above: gate 3,090 passed and 0 failed, mutations 50/50, preview 34/34.
  - **Hosted SQL:** `watchlist_forget.sql`, applied by Claude with the Supabase MCP on Nav's OK ("this is what agy is
    blocked on that you can continue with"). Migration `20270101193448`. Checked after: security invoker, empty
    search_path, only service_role executes, one overload.
  - **Flags in this deployment:** `WATCHLIST_AUTO_CHECK_ENABLED=true` (Claude), plus `GROWTH_MEMORY_LIVE`, `RESEND_API_KEY`
    and `EMAIL_LINK_SECRET`, which Nav's session set after the 11:21 AM build.
  - **Still off:** `LIFECYCLE_EMAIL_ENABLED` and `EMAIL_POSTAL_ADDRESS` (Nav picks the address), and Supabase Auth SMTP
    (Nav pastes the Resend key). With no postal address, the digest and alerts still refuse to send.
  - **After:** `release_check.py --logs --cron on --research on --watchlist on` 35/35.
  - **Rollback:** `vercel rollback meta-smb-r67u89set-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects` (same code, new flags off).
- Previous: `1cf3631`, deployment `dpl_2iVnMWtaUqUQUVnMFgnkZZrU7ar8` (`meta-smb-h9c1b86f0`), released Jan 1 (2:05 AM PT) by Antigravity. Nav: "release 1cf3631 ... enable RESEARCH_RUN_LIVE".
  - **Before:** PR #104's checks on `4193589` and `1cf3631` (no `src/` difference): the 2 date tests fixed in
    `1cf3631`, audits 27/27 and 20/20, 10 contracts, mutations 5/5, preview 34/34. Claude's gate on `0747b13`
    (same `src/`): 2,968 passed.
  - **After:** `release_check.py --logs --cron on --research on` 35/35 (Antigravity, then Claude at about 2:15 AM),
    no 5xx. `RESEARCH_RUN_LIVE=true` carries over.
  - **Rollback:** `vercel rollback meta-smb-dmdn04860-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects` (`a834ebc` with research on).
- Previous: `a834ebc`, deployment `dpl_3jxHzp8U843u6TbsVpEgbTNecXog` (`meta-smb-r8uyl1nl1`), released Dec 29 (4:09 PM PT) as PR #103 by Antigravity, and redeployed Dec 31 with the research flag as `meta-smb-dmdn04860`. Nav: "release a834ebc".
  - **Before, on `a834ebc`:**
    - gate 2,960 passed, 0 failed, 0 skipped (PGlite 0.4.4);
    - audits 27/27 and 20/20;
    - 10 Node contracts (8 in `run_checks.sh` plus `growth_memory_ui_contract.cjs` and `voice_ui_contract.cjs`);
    - mutations: 48/48 (`growth_memory_p1_wiring` 13/13, `growth_memory_p2_refresh` 13/13, `make_it_real_setup` 14/14, `review_hardening_dec29` 8/8);
    - preview 28/28 (`meta-smb-fh6xe148e`, cron off);
    - free two-seller offline replay eval (`$0.00` spend): passed.
  - **After:** `release_check.py --logs --cron on` 29/29, no 5xx.
  - **Contents:** PR #101 (`7a18ce3`: Growth Memory P1 wiring across all 6 live Muse runs, Setup Call 2 zero-extra-call seeding, multi-candidate ranked fallback in `post_suggestions.for_draft_candidates` + `campaigns.draft_lines`, untrusted block escaping, owner/memory-scoped cache keys) and PR #102 (`a834ebc`: Growth Memory P2 paid weekly/biweekly refresh strictly behind `GROWTH_MEMORY_LIVE=false` with cron timeout/budget/409/price-change hardening + weekly email `"What we learned"` section). Follow-up PR #104 (`b4fe612`, release checker guards + Results modal + author wording) remains open into integration.
  - **Rollback:** `vercel rollback meta-smb-uhvr9lbhe-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `9358671`, deployment `dpl_BRk125d8dSB7kFiDnTTjY17zhTWd` (`meta-smb-uhvr9lbhe`), released Dec 29 (12:56 PM PT) as PR #100 by Antigravity. Nav: "release 9358671".
  - **Before, on `8407234` / `9358671` (zero `src/` diff between them):**
    - gate 2,943 passed and 1 failed on `8407234` (`test_typed_results_ui_e2e.py` UTC-vs-local month boundary), fixed in `4d22fec` and re-passed 4/4 on `9358671`;
    - audits 27/27 and 20/20;
    - 10 Node contracts (8 existing plus `growth_memory_ui_contract.cjs` and `voice_ui_contract.cjs`);
    - mutations: 8/8 review hardening (`review_hardening_dec29_mutations.py`), plus all combined feature mutation suites green;
    - preview 28/28 (`meta-smb-4aene4khq`, cron off);
    - free two-seller offline replay eval (`$0.00` spend): passed.
  - **After:** `release_check.py --logs --cron on` 29/29, no 5xx. Production serves `today.js` `20261229-rc1`, `welcome.js` `20261229-rc1`, `campaign-workspace.js` `20261228-ev1`, `voice-editor.js` `20261229-ve2`, `voice-feedback.js` `20261229-vf2`, and `growth-memory.js` `20261229-gm2`.
  - **Contents:** PR #99 (merges all 13 Dec 27-29 PRs #85 and #87-#98: Codex return visits, Make It Real setup & real campaign drafts, Voice P1 editor/fit/feedback, draft evidence & skip reasons, starter & scan accuracy fixes + photo/IG handoff, Growth Memory P1, what-works cohort report & dated competitor lines, billed-failures SQL drafted NOT APPLIED, analytics lineage labels & Home Next test row, plus Codex `memory-review-dec29` and Voice API/UI security/session hardening). Follow-up PRs open into integration: PR #101 (Growth Memory P1 wiring across all 6 live runs + closed Voice/Memory loop) and PR #102 (Growth Memory P2 paid refresh behind `GROWTH_MEMORY_LIVE=false` + weekly email section).
  - **Rollback:** `vercel rollback meta-smb-6ci5j1id1-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `5418ad8`, deployment `dpl_HK4LVZF1K7NKQ7aDccKSqd8UGMLR` (`meta-smb-6ci5j1id1`), released Dec 28 (about 2 PM PT) as PR #83 by Claude. Nav: "release it".
  - **Before, on `5418ad8`:**
    - gate 2,661 passed and 1 failed: the research journey browser test, a 10 s wait under load, which passed
      3 of 3 alone;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - mutations 110/110;
    - preview 28/28 (`meta-smb-eyql3tyno`).
  - **After:** `release_check.py --logs --cron on` 29/29, no 5xx. Production serves `today.js` `20261227-ps2` and
    `campaign-workspace.js` `20261226-recheck1`.
  - **Contents:** the Dec 26 night candidate (`70081d8`, PR #82) and the Dec 27 entry above (PR #86).
  - **Rollback:** `vercel rollback meta-smb-3ed0h3pi3-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `15bda31`, deployment `dpl_2QKxkeuAu7dDcsYPpiSVA6PYz4HS` (`meta-smb-3ed0h3pi3`), released Dec 26 (10:05 AM PT) as PR #78 by Claude in a cloud session. Nav approved the exact release command.
  - **Before, on `15bda31`:**
    - gate 2,282 of 2,282, nothing skipped;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - mutations 14/14;
    - preview 26/26 (`meta-smb-giubfbteu`).
  - **After:**
    - `release_check.py --cron on` 26/26. `--logs` needs the Vercel CLI, so Vercel's runtime
      errors were read through its connector instead (none).
  - **Contents:** PR #77 (the setup goal) and PR #76 (the Dec 25 release notes).
  - **Switchover, for whoever checks next:** in the first seconds after a release, a new page can
    still get an old script. `seller-memory.js` did once, then matched `15bda31`. Compare the
    changed files with the commit again about 30 seconds after the page updates.
  - **Rollback:** `vercel rollback meta-smb-fi0ltm7in-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `ec5266d`, deployment `dpl_HGCftZQ1nGoCkd3MaHC1nnEjsaQ6` (`meta-smb-fi0ltm7in`), released Dec 25 (6:16 PM PT) as PR #65 by Claude in a cloud session. Nav: "release PR #65 once codex's preview check passes".
  - **Before, on `ec5266d`:**
    - gate: 2,223 tests, nothing skipped. 2,221 passed in the full run; the other 2
      (`test_create_saved_channel_e2e`) failed only because the container's `/usr/bin/python3` had
      no Playwright, and passed once it was installed;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - mutations: PR #75 7/7; PRs #71 to #74 in their reports;
    - preview 26/26 (`meta-smb-db0jggkj6`), run by Claude. Codex's own output wasn't seen.
  - **After:**
    - `release_check.py --cron on` 26/26. `--logs` needs the Vercel CLI, so it wasn't run: Vercel's
      runtime errors were read through its connector instead (none).
  - **Contents:** `9382e5a` (PR #65's Dec 22 notes) plus the night candidate:
    - PRs #69 and #70: the starter in Create, and the typed result form with the next change;
    - PRs #71 to #74: next-change rules, the whole-loop fixes, draft variety, result guarantees;
    - **PR #75 (Claude):** Create's setup, campaign and profile paths never use a place to share as
      the buyer's link (`firstBuyerLink` in `today.js` `20261225-bl1`, the server's `_buyer_url` rule).
  - **Open:**
    - `claude/results-ui-parity-dec23` was never pushed. It may be on Nav's Mac: look there before
      redoing it. Until it lands, Results sends no `request_id` and doesn't show `link_note`. The
      new 409s do show their reason and keep the form filled.
    - A blank new draft in Create still starts on the seller's saved website, even a social page.
  - **Rollback:** `vercel rollback meta-smb-4h8a8mxgl-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `025aa4f`, deployment `dpl_AWqyLGRzwwmnC3AH4mUs2tJjyqvL` (`meta-smb-4h8a8mxgl`), released Dec 22 (1:10 PM PT) as PR #60. The auto-mode classifier blocked Claude's push to `main`, so it waited for Nav's "release".
  - **Before:**
    - gate 1871 on `025aa4f`, nothing skipped;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - mutations:
      - round 7 5/5, rerun by Claude on the merged tip;
      - emails part 2 6/6;
      - quality check 9/9;
    - preview 24/24 (`meta-smb-31aysa0km`).
  - **After:**
    - `release_check.py --logs --cron on` 25/25;
    - the live `/profile` serves `campaign-workspace.js` and `profile.js` at `20261222-r2r1`.
  - **Contents:**
    - **Antigravity round 7, PR #58** (headless via `agy`;
      `ANTIGRAVITY_RESEARCH_TO_RESULT_DEC22.md`):
      - **The rehearsal:** `tests/test_research_to_result_e2e.py`, covering services, art and
        author at 375 and 1440 px.
      - **Fix:** "I posted this" on a campaign draft kept in `past_posts` no longer answers 404.
      - **Fix:** `posted_at` never moves once set.
      - **Fix:** with research off, Market and campaigns offer Create.
    - **Codex PR #56** (`CODEX_CAMPAIGN_EMAILS_2_DEC22.md`):
      - the Day-3 check-in names the campaign's post;
      - `campaigns.log_link` reads `past_posts`;
      - without a campaign, the Result row names a posted post;
      - "1 order".

      The emails stay off.
    - **Codex PR #57** (`CODEX_RESEARCH_QUALITY_DEC22.md`): `scripts/research_quality_check.py`,
      a read-only operator pre-check of saved research and first posts. Claude made its CSV and
      Markdown safe to open in a spreadsheet (`csv_cell`, `md_cell`).
  - **Rollback:** `vercel rollback meta-smb-mjr9t1rzi-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `477ef40`, deployment `dpl_FoFk3qpR2vxZLuq5qTYAcHnUEG8k` (`meta-smb-mjr9t1rzi`), auto-released Dec 21 (2:33 PM PT) as PR #52. The PR stayed open after round 5 and was reused.
  - **Before:**
    - gate 1826 on `477ef40`, nothing skipped;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - mutations: round 6 4/4 plus Claude's 2/2, cohort report 5/5, checker retry 3/3;
    - preview 24/24 (`meta-smb-3ixbyiu5n`).
  - **After:** `release_check.py --logs --cron on` 25/25.
  - **Contents:**
    - **Antigravity round 6 (headless via `agy`), PRs #54 and #55**
      (`ANTIGRAVITY_CAMPAIGN_WORKSPACE_DEC09.md`):
      - the stage bar in the shared header (own workspace);
      - the Market view and campaign cards on `/profile`;
      - Create opens a campaign's drafts, with three post states; a copy or export never
        marks a post posted;
      - Results links back to the campaign;
      - `/profile` call ceiling 9.
    - **Codex PR #51:** the read-only weekly cohort report.
    - **Codex PR #53:** the checker retries a failed transport once.
    - **Claude:** two older tests updated for round 6 (`477ef40`).
  - **Rollback:** `vercel rollback meta-smb-1m930uq1s-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `bd92ac6`, deployment `dpl_66THW8cS1mBjS6U6znhW325S8BLQ` (`meta-smb-1m930uq1s`), auto-released Dec 10 (10:48 AM PT) as PR #52.
  - **Before:**
    - gate 1801 on `933ae38` (`bd92ac6` adds a brief);
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - mutations: Antigravity 4/4, Claude 4/4;
    - preview 24/24 (`meta-smb-i077m5q36`) on the third run. The first two each had different
      single `vercel curl` transport failures under load.
  - **After:** `release_check.py --logs --cron on` 25/25.
  - **Contents: Antigravity round 5 (headless via `agy`), PR #50**
    (`ANTIGRAVITY_CREATOR_LINKS_DEC09.md`):
    - blocked platform links keep the pasted channel, with plain wording and no fetch;
      `linkedin.com` is blocked;
    - link-in-bio pages are read by shape, and one own site is followed within the 12-page
      budget;
    - newsletter homes give an About page, articles and an email channel.
    - **Claude's fix, a rule:** a second site is followed only through the caller's admission
      hook (`admit_extra_site`). Without one, nothing is followed.
  - **Rollback:** `vercel rollback meta-smb-p4ld5xhof-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `ab0e2a2`, deployment `dpl_8FmwhfHn2zQNaofKYj873qcgD5JD` (`meta-smb-p4ld5xhof`), auto-released Dec 10 (3:03 AM PT) as PR #49.
  - **Before:**
    - gate 1785 on `ab0e2a2`;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - preview 24/24 (`meta-smb-32d213xux`), after one transport failure on an unchanged
      asset.
  - **After:** `release_check.py --logs --cron on` 25/25.
  - **Contents:**
    - **PR #46 (Claude subagent): campaign emails**, off behind `LIFECYCLE_EMAIL_ENABLED`
      (`CAMPAIGN_EMAILS_DEC09.md`):
      - the week-2 pack and Monday email follow the active campaign;
      - a Day-3 "Posted" marks the post its signed link names (post id and title hash,
        compare-and-set, never on GET or Skipped).
    - **PR #48 (Codex): per-run setup draft ids**, behind `RESEARCH_RUN_LIVE`
      (`CODEX_PER_RUN_DRAFT_IDS_DEC10.md`):
      - ids are tagged per run, and drafts carry `written_at`;
      - referenced old drafts move to `research.past_posts`;
      - campaigns and the scorecard read both lists.
      - It clears the last open item before the research flag in `CAMPAIGN_CONTRACT_DEC09.md`.
  - **Rollback:** `vercel rollback meta-smb-q64mk4vmt-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `38c7573`, deployment `dpl_BoHfHs66r5yfnV6MvZwgyKFp5Npc` (`meta-smb-q64mk4vmt`), auto-released Dec 10 (2:41 AM PT) as PR #47.
  - **Before:**
    - **Gate on `20bdf25`:** 1715 passed. Its one failure,
      `test_seller_memory_e2e::test_batch1_corrections_security_merge_drafts_and_handoff_e2e`,
      was a 10 s wait under load from Antigravity and Codex runs. It passed on two reruns and on
      the `df910af` gate.
    - Audits 27/27 and 20/20, 8/8 contracts.
    - Mutations 19/19 plus Claude's 4/4 on the merged tip.
    - Preview 24/24 (`meta-smb-r0u1qn7s7`).
  - **After:** `release_check.py --logs --cron on` 25/25.
  - **Contents:**
    - **PR #45 (Claude subagent): the event audit** (`EVENT_AUDIT_DEC09.md`):
      - Results saves to the account before counting, and `result_logged` carries `saved_to`;
      - a log link's ids apply to one result;
      - server payment events carry `app`;
      - setup time without a start is `unknown`;
      - double fires are gone, and success-only events fire only on success.
    - **Claude:** a 401 on Results says "Sign in again", and
      `test_steer_voice_progress` checks refused and accepted saves.
    - **Rule:** a signed-in result is counted only after the account saved it.
  - **Rollback:** `vercel rollback meta-smb-l1mp4ncwf-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `0974bb1`, deployment `dpl_Hf1uDPEQQ2PDVBSoLtgYnu6AdgcL` (`meta-smb-l1mp4ncwf`), auto-released Dec 10 (1 AM PT) as PR #44.
  - **Before:**
    - gate 1712 on `0974bb1`;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - 20/20 mutations;
    - preview 24/24 (`meta-smb-djfnw2ftw`).
  - **After:** `release_check.py --logs --cron on` 25/25. New: `campaign_update` (signed-out
    PATCH, 401) and `cross_site_destinations` (403).
  - **Contents:**
    - **Claude, fixes from a read-only review of the campaign routes** (no exploitable issue;
      guards in `tests/test_campaign_review_fixes.py`):
      - long non-Latin titles no longer 500 the list (the link carries 80 characters, 360
        encoded);
      - one unreadable campaign no longer breaks a list or a save;
      - later drafts join their campaign by audience;
      - results are matched once per workspace; anything logged before the posts were written
        doesn't count;
      - title-only results need the whole title on the same platform;
      - a resume or channel change can't make a second active pair (409);
      - places refuse IP addresses in any spelling, local names and control characters, store
        IDNA hosts, and fit a 1 MB budget;
      - every write without a version, or one that loses a race, gets 409 with
        `server_version`;
      - Market reads bad research as missing, and its proposal is `proposed{channel,
        offer_ref}`.
    - **Rule: session cookies survive error answers.** `resolve_account` remembers the session
      cookies a refresh sets or clears (`SESSION_COOKIE_NAMES`). `KeepSessionCookies` (pure
      ASGI, `src/api/main.py`) adds them to any response that lost them. Without it, a route that
      answers a JSONResponse or raises after a refresh leaves the browser holding a refresh
      token Supabase already rotated. A new session cookie goes in `SESSION_COOKIE_NAMES`.
    - **Rule: `PUT /api/v1/account/workspace` keeps `outcomes` and `campaigns`** when a page
      sends a document without them. Setup's save after a failed reload could have erased them.
      A new top-level key with its own routes joins that list.
    - **PR #43 (Claude subagent):** `CREATOR_TEST_KIT_DEC09.md`, Nav's 10-creator test kit.
    - **Open before `RESEARCH_RUN_LIVE`:** per-run setup draft ids, so posted history survives
      "Run again" (`CAMPAIGN_CONTRACT_DEC09.md`).
  - **Rollback:** `vercel rollback meta-smb-5ual4mqho-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `fa0081c`, deployment `dpl_Bj9UmeWK26nX7gwxbryUJfw5Z71Z` (`meta-smb-5ual4mqho`), auto-released Dec 9 (late afternoon PT) as PR #42.
  - **Before:**
    - gate 1681 on `fa0081c`;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - 2/2 mutations;
    - preview 22/22 (`meta-smb-af69hib5k`).
  - **After:** `release_check.py --logs --cron on` 23/23.
  - **Contents (Claude, from Codex's efficacy review):**
    - **The copy event:** Create records `post_copied` only when the clipboard worked. The
      `.txt` fallback records `post_downloaded`, and the event properties are unchanged.
    - **The notice:** the text path no longer says "Text ready" after saving a file.
    - **Version:** `today.js` `20261209-ce1`.
    - **Guard:** `tests/test_copy_events_e2e.py`.
  - **Rollback:** `vercel rollback meta-smb-2e0poem1n-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `18de683`, deployment `dpl_CJumKc3FCAFtGyyPurzuLxwUhtpd` (`meta-smb-2e0poem1n`), auto-released Dec 9 (afternoon PT) as PR #41.
  - **Before:**
    - gate 1680 on `4afbcc4` (`18de683` adds documents);
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - A2's 7/7 mutations;
    - preview 22/22 (`meta-smb-3owy8iz67`).
  - **After:** `release_check.py --logs --cron on` 23/23, with the new `market` (signed-out 401)
    check.
  - **Contents:**
    - **Claude, campaigns PR A2:**
      - **`GET /api/v1/market`:** the offer, buyer searches, comparisons (with the seller's own
        check or unknown) and one opportunity per audience.
        - Observed (a page and the date it was read) is kept apart from inferred.
        - No crawl, model call or run.
      - **`POST/DELETE /api/v1/campaigns/{id}/destinations`:** public http(s) places a seller
        adds.
        - Credentials and fragments are stripped, and private or local hosts are refused.
        - Kept once, 20 at most; eligibility stays unknown.
    - **Codex PR #40:** `CODEX_EFFICACY_GROWTH_DEC09.md` (a quality rubric, measurement contract,
      experiments and a 30-day plan).
      - Claude reviewed it.
      - Correction: Muse's PostHog project is `nav-dev` (shared with nplusalpha.com), so funnels
        filter on `app = 'muse-growth-studio'`.
  - **Rollback:** `vercel rollback meta-smb-602mhe2y0-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `1bb6540`, deployment `dpl_EYu87FDWmw31KcFJyU1K8MQ5u7h9` (`meta-smb-602mhe2y0`), auto-released Dec 9 (midday PT) as PR #39.
  - **Before:**
    - gate 1660 on `1bb6540`;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - 13/13 mutations rerun on `1bb6540`;
    - preview 21/21 (`meta-smb-i6iz0asex`).
  - **After:** `release_check.py --logs --cron on` 22/22, with the new `campaigns` (signed-out
    401) and `cross_site_campaigns` (403) checks.
  - **Contents (Claude):**
    - **Campaigns, Assignment A PR A1** (`docs/launch/CAMPAIGN_CONTRACT_DEC09.md`):
      - **The record:** one setup audience, offer and channel, stored in `document.campaigns`
        (models `src/models/campaigns.py`, rules `src/services/campaigns.py`, routes
        `src/api/campaigns.py`).
      - **Links, not copies:** it links the audience's `research.first_posts` and
        `document.outcomes` by id.
      - **The next action** is derived on every read (finish, add a photo, log the result, next
        post, or review when the audience is gone).
      - **Routes:** `GET/POST/PATCH /api/v1/campaigns`, signed in and verified.
        - Writes need `trusted_mutation`, the owner binding and the expected version (409 with
          `server_version`).
        - Retries are idempotent on `request_id`, with one active campaign per audience and
          channel.
        - 12 open and 30 stored at most.
      - **No screen yet:** Antigravity's round 6 builds it.
      - **Fixtures:** `tests/fixtures/campaigns/` (art on Pinterest, a consultant on LinkedIn, an
        author on a newsletter).
    - **Results linked to their posts:**
      - outcomes take `post_id` and `campaign_id`, kept only when they name the owner's own
        records (`known_post_id`, `known_campaign_id`);
      - Create's, Home's and campaigns' log links name the post, and `progress.html` sends the
        ids.
    - **Signed-out links:** Create ("Sign in to open this post from your setup.") and Results ("You're
      signed out, so this result stays on this device.") each offer Sign in.
  - **Versions:** `today.js` and `welcome.js` `20261209-cp1`.
  - **Rollback:** `vercel rollback meta-smb-60jlnazes-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `d4806e9`, deployment `dpl_6im9Hi3ijRrDKgRxn7546vnbm5eN` (`meta-smb-60jlnazes`), auto-released Dec 9 (morning PT) as PR #38.
  - **Before:**
    - gate 1632 on `37d1819` (`d4806e9` adds two documents);
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - mutations rerun on `37d1819`: Antigravity 4/4, Claude 11/11, Codex 4/4;
    - previews 19/19 (`meta-smb-kmk5cz8w0`, `meta-smb-pnxacib1o`).
  - **After:** `release_check.py --logs --cron on` 20/20, with the new `profile_confirm` (401)
    and `cross_site_profile_confirm` (403) checks.
  - **Contents:**
    - **Antigravity `gemini/create-channels-dec08`:** Create offers Newsletter (`email`),
      Pinterest and Google Business Profile.
      - A setup post or a move on one of them opens there, with its own copy rules and help line.
      - Pinterest has a 2:3 canvas.
      - The channel control puts the seller's channels first and the rest under "More channels".
      - `Channel` takes up to 8.
      - Report: `ANTIGRAVITY_CREATE_CHANNELS_DEC08.md`.
    - **Codex PR #37:**
      - `scripts/creator_test_report.py`, the read-only 10-creator scorecard (C1 to C10, no
        emails);
      - `POST /api/v1/profile/confirm` now calls `trusted_mutation` before auth, closing a
        cross-site gap;
      - server messages say "we" and "live AI";
      - the planning packet `EXPLEE_UTILITY_SPRINT_DEC09.md` (Nav, Dec 9: "just do it").
    - **Claude:**
      - **The scan's blocked hosts match by host or subdomain** (`scan_url`): `artbybetsy.com`
        was refused as "etsy.com".
      - **`/?plans=1` opens the plans** after the account check (`openPlansFromLink` in
        `muse-shell.js`): the week-2 pack and the Monday email link there.
      - **`/profile#competitors` lands on the sites** (`jumpToLinkedSection` in `profile.js`).
      - **Results logs every Create channel**, and the log links from Create and Home carry
        `channel` (Create ids; Instagram and Facebook map to feed posts).
  - **Versions:**
    - `today.js`, `welcome.js` and `muse-shell.js`: `20261209-rc1`;
    - `today.css`: `20261208-ch2`;
    - `profile.js`: `20261209-pf1`.
  - **Rollback:** `vercel rollback meta-smb-7jusn9u6n-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- **Dec 9 assignments:**
  - **Antigravity:**
    - round 5: `antigravity-creator-links-dec09.md`;
    - then round 6: `antigravity-campaign-workspace-dec09.md` (Assignment B).
  - **Claude:** Assignment A, campaign continuity (`CAMPAIGN_CONTRACT_DEC09.md`), released as
    PR #39 and PR #41.
  - **Claude subagents (Dec 9, late afternoon; Nav asked for them):** each opens one PR into
    the integration branch for Claude to review, gate and release.
    - `claude/campaign-emails-dec09`: the campaign emails brief (`codex-campaign-emails-dec09.md`).
      Codex and Antigravity skip it.
    - `claude/event-audit-dec09`: every analytics event checked against what it claims
      (`EVENT_AUDIT_DEC09.md`).
    - `claude/creator-test-kit-dec09`: Nav's 10-creator test kit (`CREATOR_TEST_KIT_DEC09.md`).
      Released in PR #44.
    - A read-only security review of the campaign routes. Its findings were fixed and released
      in PR #44.
  - **Codex:** out of usage again after PR #40.
- Previous: `3e03adf`, deployment `dpl_3UaanoBPqnd7Qhk7V3tQDYi5yg7p` (`meta-smb-7jusn9u6n`), auto-released Dec 8 (night PT) as PR #36.
  - **Before:**
    - gate 1497 on `3e03adf`;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - Antigravity's 4/4 mutations, rerun after the merge;
    - preview 17/17 (`meta-smb-9qxqp0e1o`).
  - **After:**
    - `release_check.py --logs --cron on` 18/18;
    - a signed-out production scan of nplusalpha.com: 12 pages, services ("Book a GTM
      audit"), 3 services, 5 client quotes, 4 articles, 0 runs.
  - **Contents (Antigravity `gemini/linear-scan-dec08`):** the scan parses fetched HTML in linear
    time.
    - One `HTMLParser` pass (depth 64, 25,000 nodes) replaces the regex extraction in
      `extract_page_metadata`, the JSON-LD price, the listing fallback and `/ingest-storefront`'s
      social extraction (`src/services/social_extract.py`).
    - It never calls CPython's `HTMLParser.close()` on a truncated tail (`_feed_linear`).
    - Notification, announcement and cookie bars count as chrome.
  - **Measured:**
    - a crafted 64 KB page that took 3 to 9 s now takes at most 0.013 s;
    - 512 KB hostile pages take at most 0.15 s;
    - an ordinary 191 KB page takes 24 ms.

    Guards: `tests/test_scan_parse_linear.py` (73 tests, a SIGALRM hard timeout) and
    `scripts/bench_scan_parse.py`.
  - **Rule from now on:** never parse fetched HTML with a regex that has an unbounded run before a
    required closing token (`<tag[^>]*>…`, `[\s\S]*?</tag>`). Use the shared parse
    (`_parse_html_document`) or `_feed_linear` with an `HTMLParser`, and add the new shape to
    `tests/test_scan_parse_linear.py`.
  - **Rollback:** `vercel rollback meta-smb-3wvkuaoos-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `d78265c`, deployment `dpl_9CS2bUqCUqFKwrPCE1me3t6NZyoH` (`meta-smb-3wvkuaoos`), auto-released Dec 8 (evening PT) as PR #35.
  - **Before:**
    - gate 1423 on `d78265c`;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - mutations: Claude 9/9 (LinkedIn 5, saved channel 4), Antigravity's 4/4 rerun after the
      merge;
    - preview 17/17 (`meta-smb-8w0vb78md`).
  - **After:** `release_check.py --logs --cron on` 18/18.
  - **Contents:**
    - **Antigravity `gemini/plain-pages-dec08`:** the scan reads items, books and About stories
      from plain pages without schema.
      - artofsarabjitsingh.com goes from no kind, 0 artworks and no About to kind art, 12
        artworks and her bio.
      - Authors' books are found without `Book` JSON-LD, and the coach reads as services.
      - 12-page coverage reaches About, gallery, books and shop before archives.
      - 0 wrong on all six scored sites (`ANTIGRAVITY_PLAIN_PAGES_DEC08.md`).
    - **Claude, LinkedIn in Create:**
      - setup's LinkedIn posts and Home's "Post on LinkedIn" moves open there;
      - the copied post carries the link;
      - `Channel` accepts `linkedin` (up to five per request), with LinkedIn's Pages
        best-practices page as its source;
      - `#channelTip` has a LinkedIn line.
    - **Claude, new drafts:** a new draft starts on the first saved channel Create offers. A
      recovered draft, a setup post's channel and a handoff's channel win.
    - **Claude, channel ids:** setup's channel answers save as ids (`_channel_ids` in
      `src/api/profile.py`).
    - **Claude, test fixture:** the setup loop fixture uses the production offer card id.
  - **Known (fixed in PR #36):** a crafted page can slow the scan's regex parsing.
    - **Production already:** 3 to 7 s per 64 KB on several tag shapes.
    - **This release:** the nav/header/footer strip and `_PARAGRAPH_DIV_RE` about double that.
      Normal pages take about 30 ms per 190 KB.
    - **Fix:** `docs/launch/antigravity-linear-scan-dec08.md`.
  - **Versions:** `today.js` `20261208-li3`; `seller-memory.js` `20261208-ch1` on all five
    pages.
  - **Rollback:** `vercel rollback meta-smb-ldgxxmy7v-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `6a78fcc`, deployment `dpl_5cUuRtbrCd165KKCidrAjtBnW97c` (`meta-smb-ldgxxmy7v`), auto-released Dec 8 (afternoon PT) as PR #34.
  - **Before:**
    - gate 1408 on `6a78fcc`;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - mutations: Codex 6/6, Antigravity 4/4, and Claude's 4/4 after the merge;
    - preview 17/17 (`meta-smb-2vsbb0mxf`).
  - **After:** `release_check.py --logs --cron on` 18/18 (new: `lifecycle_cron` 401, `checkin`
    404 with lifecycle off).
  - **Contents:**
    - **Codex PR #32:**
      - the daily free-setup pool (`setup_daily_pool.sql` + rollback, NOT applied);
      - the Day-3 check-in and week-2 pack emails behind `LIFECYCLE_EMAIL_ENABLED` (off), in
        `src/services/lifecycle_email.py`, `src/api/lifecycle_email.py` and
        `src/services/weekly_plan_email.py`;
      - the `lifecycle_emails.sql` table (NOT applied), the daily `/api/v1/lifecycle/run`
        cron and `scripts/lifecycle_dry_run.py`.
    - **Antigravity `gemini/profile-quality-dec08`:** the six-site scorecard, then:
      - articles move out of "What people say" into "Articles you wrote";
      - every channel names its platform;
      - Contact and newsletter are no longer policies;
      - no "Permalink" quotes;
      - the goal banner keeps the page's words.
    - **Claude:**
      - step 2 has no per-card "Right" (Continue accepts the offer, then saves the
        watchlist), with "Not similar" and no repeated offer title;
      - step 3 says "Use this one";
      - steps 2 and 3 have sticky actions;
      - the posts step saves its channel when none is saved.
  - **Go-live order now:** `setup_daily_pool.sql`, `lifecycle_emails.sql`, the updated
    `account_deletion.sql`, then `RESEARCH_RUN_LIVE`.
    - The runtime passes `p_daily_pool_micros`, so until the pool SQL is applied a setup call
      fails closed with no paid call.
    - The deletion function only checks that live tables are a subset of the script's list, so
      the newer script is compatible.
  - **Versions:** `welcome.js` `20261208-pq2`, `welcome.css` `20261208-cl1`.
  - **Rollback:** `vercel rollback meta-smb-dhktc8vc0-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `d5b11d7`, deployment `dpl_6jKFTnbvve7JLgBWqvkVwATQzuHL` (`meta-smb-dhktc8vc0`), auto-released Dec 8 (morning PT) as PR #33.
  - **Before:**
    - gate 1323 on `d5b11d7`;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - mutations: Antigravity 5/5, plus Claude's 4/4 after the merge;
    - preview 15/15 (`meta-smb-hfy423wx0`).
  - **After:** `release_check.py --logs --cron on` 16/16.
  - **Contents:** Antigravity's `gemini/setup-loop-dec07` and `gemini/page-copy-dec07` (report:
    `docs/launch/ANTIGRAVITY_SETUP_LOOP_DEC07.md`).
    - **Guest hero:** one filled button, with chips after the scan.
    - **Setup feeds the loop:**
      - "Watch for changes (free)" saves similar businesses through `PUT /competitors/saved`;
      - `/today?from=setup&post=` opens a first post;
      - "I posted this" marks the setup post posted;
      - Home shows "Post N of 3 is ready" and a pre-filled log link.
    - **The test's measures:**
      - `POST /api/v1/setup/feedback` (404 with the flag off; stored in
        `research.feedback`);
      - `edited_share` on `post_marked_posted`;
      - a `setup_completed` minutes bucket.
    - **Profile:** cards place new items from "What we remember" (`card.keys`).
    - **Copy:** the audit's page rows ("we", "live AI"), guarded by
      `tests/test_seller_copy_we.py`. Legal pages untouched.
  - **Versions:** `welcome.js` `20261208-cp3`, `welcome.css` `20261208-sl2`, `today.js` and
    `profile.js` `20261207-sl1`.
  - **Rollback:** `vercel rollback meta-smb-7ktdx07vv-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `379fd83`, deployment `dpl_Dt9Xptu2q9DUeaQnhdQKNd3hzQQG` (`meta-smb-7ktdx07vv`), auto-released Dec 7 (afternoon PT) as PR #31.
  - **Before:**
    - gate 1320 on `379fd83`;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - 10/10 mutations;
    - preview 15/15 (`meta-smb-l6kfsofo4`).
  - **After:** `release_check.py --logs --cron on` 16/16.
  - **Contents (Claude; Nav: setup "is still not as smooth as the explee experience for onboarding
    from a url or context or from known"):**
    - **From a link:**
      - The profile opens with `#wkProfileSummary` ("<business> in one look", up to 7 rows from
        the cards, guesses labelled) and the actions row right under it. The cards follow as
        "Everything we read". `#wkProfileGoalBanner` now sits there too.
      - Continue (`wkToRecsBtn`, `wkStartMarketBtn`) first calls `confirmReadFacts()`, which
        sends one `POST /api/v1/profile/confirm {entry_ids, expected_owner, expected_version}`.
      - The route accepts only `proposed` + `observed` + non-interpretation entries, in one
        save. With nothing to confirm it does not save and does not bump the version.
      - A 409 gets one retry at `server_version`.
      - Guests update locally.
    - **From a description:** `#wkSkipLinkBtn` ("No website? Describe your business
      instead") opens `#wkDescribeBox`; the link field and "Read my pages" step aside, so
      there is one filled button.
      - `parseDescription()` in `welcome.js` reads, deterministically:
        - the kind;
        - channels;
        - who it's for (never a price, channel or duration);
        - the price;
        - product chips the seller names.
      - The results become the gap questions' `preselect` and `prefill`.
      - A bare link is scanned instead.
    - **From what we know:** a signed-in work email's domain fills `#wkWorkLink` (hint "From
      your email address…"); it is not read until the seller presses the button. Free mail,
      `.edu`/`.gov`, `.test` and `example.*` fill nothing.
    - **Gap chips are pre-selected only from `gap.preselect`:**
      - channels found;
      - the default tone;
      - the seller's own words.

      Before, the first chip was pre-selected, which invented "Products" and "Under $35".
      `tests/test_setup_v2_e2e.py` now asserts none for focus, price and buyers.
    - **The About story** skips byline paragraphs (`_looks_like_byline` in
      `src/utils/sitemap.py`).
  - **Versions:** `welcome.js` and `welcome.css` are at `20261207-sm1`.
  - **Tests:** `tests/test_setup_smooth.py` (route, byline, preselect) and
    `tests/test_setup_smooth_e2e.py` (Chromium 375 and 1440: summary, Continue above the cards,
    one confirm, describe, prefill).
  - **Not yet in `release_check.py`:** the new route (Codex owns the checker this round). Claude
    adds a signed-out check after Codex's PR merges.
  - **Rollback:** `vercel rollback meta-smb-7r2b2yfnr-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `ddf5be6`, deployment `dpl_5v9chJ6Emee8HncMwy7nwJ5VGvgx` (`meta-smb-7r2b2yfnr`), auto-released Dec 7 (morning PT) as PR #29.
  - **Before:**
    - gate 1313 on `d16e9c3` (`ddf5be6` adds docs only);
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - 7/7 mutations;
    - preview 15/15 (`meta-smb-c4cgy2xyo`).
  - **After:** `release_check.py --logs --cron on` 16/16.
  - **Contents:**
    - **Codex's `setup_runs` ledger (PR #28):**
      - Free setup calls are reserved in `muse_private.setup_runs`, keyed by account, before the
        call, and settled after it, so tabs, saves and failures can't change the count.
      - The similar-business check admits through `reserve_scan_crawls(..., use_cache=False)`
        and `admit_scan_batch()` before any fetch.
      - `/ingest-storefront` and the YouTube oEmbed reads pass the server-resolved account.
      - The SQL (`setup_runs.sql`, plus the updated `account_deletion.sql`) is NOT applied.
        Hosted setup calls fail closed until it is, and `RESEARCH_RUN_LIVE` stays off.
    - **Antigravity's setup reload:**
      - The profile response carries saved `research` (an allowlist with no cost, model or
        count) for the owner while the flag is on.
      - `/welcome` lands on the latest finished step with no setup POST. "Run again (uses 1
        run)" sends `rerun: true`.
      - `muse:workspace-version` now also carries `memoryEntries`, and `profile.js` applies
        edits and removals to the cards.
    - **Antigravity's guest demo:**
      - The guest home reads a pasted link inline (`demo-run.js` / `demo-run.css`
        `20261206-demo2`) through the guarded `/api/v1/profile/scan`.
      - A sample dossier is labelled "Sample shop · Nov 3".
      - `muse.signup_handoff.v1` starts step 2 after sign-up only with `want_research: true`.
    - **Claude's review:**
      - Scan and note keywords match whole words (`_GIFT_RE`, `_COMMISSION_RE` in
        `seller_memory.py`). "art" in "startups" had told a consultant their work may appeal to
        gift buyers.
      - Codex's ledger fixture is wired into Antigravity's two new browser tests.
  - **Versions:** `welcome.js` `20261206-rr2`; `seller-memory.js` and `profile.js`
    `20261206-rr1`.
  - **Rollback:** `vercel rollback meta-smb-eap7208zw-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `daa3779`, deployment `dpl_4cbV4gqCrJBLuSKBoqDUByMfZSSY` (`meta-smb-eap7208zw`), auto-released Dec 6 (afternoon PT) as PR #27.
  - **Before:**
    - gate 1277 on `daa3779`;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - 4/4 mutations;
    - preview 15/15 (`meta-smb-jl13daxat`).
  - **After:** `release_check.py --logs --cron on` 16/16.
  - **Contents:** Antigravity's D3 follow-up (`gemini/context-to-profile-dec04`). "Your context" leaves the own Home for `/profile`, with one workspace version shared by `profile.js` and `seller-memory.js`, and "we" instead of "Muse" in the panel and memory dialog. Details: the "Your context on Profile" note below.
  - **Claude's review:** one "Your context" heading on `/profile` (the card repeated it), plus a check for it. Known gap for the next Antigravity brief: "What we remember" changes leave the profile cards stale until reload.
  - **Rollback:** `vercel rollback meta-smb-liavj6nh7-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `2920a48`, deployment `dpl_FEHCZSYuRXkuHFPwjb2iLoL9AFty` (`meta-smb-liavj6nh7`), auto-released Dec 5 (evening PT) as PR #26.
  - **Before:**
    - gate 1276 on `466acb4` (`2920a48` adds docs only), the PGlite v2 contract included;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - 9/9 mutations;
    - preview 15/15 (`meta-smb-jo5ut54nk`).
  - **After:** `release_check.py --logs --cron on` 16/16.
  - **Contents:** Codex's abuse controls v2 code (PR #24, `codex/abuse-v2-dec03`). With the flag off, the only live change is that a verified seller's scans use a per-server limit for their account instead of their network's. The v2 SQL and the updated `account_deletion.sql` are NOT applied (`NAV_GO_LIVE.md` step 2: code, then both SQL files, then the flag). Admission rules: the "Abuse controls" note below.
  - **Claude's review:**
    - v1 and the rollback functions are identical;
    - deletion skips a missing table;
    - `NAV_GO_LIVE.md` step 2 rewritten (missing spaces, order, rollback).
  - **Rollback:** `vercel rollback meta-smb-6m31rm386-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `94b2526`, deployment `dpl_DiEEDn8e3bmsDGU2sAb9Ei3XuUvz` (`meta-smb-6m31rm386`), auto-released Dec 4 (evening PT) as PR #25.
  - **Before:**
    - gate 1254;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - 4/4 mutations;
    - preview 15/15 (14 pages).
  - **After:** `release_check.py --logs --cron on` 16/16.
  - **Contents:** D3 (Antigravity, `gemini/own-workspace-d3-dec04`). A seller's own workspace is now **Home, Create, Results, Profile** (`OWN_SHELL_NAV_ITEMS` in `muse-shell.js` `20261204-d3`). Guests and the sample shop are unchanged.
    - **Home:** `#firstMoveCard` plus `#ownHomeChangesCard`. In own mode, `.jr-loop`, `#loop-*`, `.ms-workspace-bar` and `#workspaceDetail` are hidden.
    - **Results (`/progress`):** logged results plus Ad results, with the own CSV path kept.
    - **Profile (new `/profile`, `profile.js`/`profile.css`):**
      - profile cards (Looks right / Edit / Remove);
      - sites you watch (briefs, Analyze 1 run, notes, Ad Library and Google ads links, old-example removal, add a site).
    - **Digest and First ad** left the own nav; their routes stay.
    - **The release checker** checks `/profile` (14 pages).
  - **Claude's review:**
    - **`#smContextPanel` stays visible on the own Home.** The branch hid it with no other home: the goal, time, audience, destination and YouTube videos could no longer be edited, and the tests forced it visible.
    - It moves to Profile with one shared workspace version per `docs/launch/antigravity-context-to-profile-dec04.md`. `tests/test_own_home_full_workspace_e2e.py` fails if it is hidden on `/` until then.
    - **Done (Antigravity, `gemini/context-to-profile-dec04`, Dec 5):** see "Your context on Profile" below.
- **Your context on Profile (Antigravity, `gemini/context-to-profile-dec04`; Claude's review Dec 6):**
  - **Where:** `#smContextPanel` (goal, weekly time, target buyer, offer, destination, YouTube videos, "What we remember") renders into `#smContextMount` in `#pfContextSection` on `/profile`, between "What we know" and "Sites you watch". It is hidden on the own Home (`index.html` CSS) and never shown to guests or the sample shop on `/profile` (no `GET /api/v1/seller-memory` there). On `/profile` it renders no ranked moves or watchlist controls and calls no `/recommend`.
  - **One workspace version:** every save in `profile.js` and `seller-memory.js` dispatches `muse:workspace-version` `{owner, version}`. Both adopt the higher version for the same owner and make no network call in the listener. A card action also sends the updated `entry`, and a sites change sends `competitorEntries`, so the next context save never 409s or overwrites them. Any new save on `/profile` must publish its version the same way.
  - **Known gap (next Antigravity brief):** the other direction carries only the version. A change made in "What we remember" leaves the "What we know" cards stale until reload; "Looks right" on a stale card re-accepts a removed entry, and a deleted one answers 404 with its id.
  - **Copy:** the panel and the memory dialog say "we", never "Muse". The card doesn't repeat the section's "Your context" heading (Claude).
  - **Guards:** `tests/test_own_home_full_workspace_e2e.py` (hidden on own `/`, shown on `/profile`, no "Muse", one "Your context" heading; edits, a YouTube paste and card/goal saves in both orders with zero 409s for 4 accounts at 375 and 1440 px). `/profile` own ceiling is 7 calls in `tests/test_api_calls_per_page_e2e.py`. `seller-memory.js` is `20261205-cp1` on all five pages.
    - The competitor-name link is http(s) only.
  - **Rollback:** `vercel rollback meta-smb-gc1yoh6f0-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `afab57e`, deployment `dpl_3GPAAo1HWGZtZ26oJG72Ncx1Hf4J` (`meta-smb-gc1yoh6f0`), auto-released Dec 4 (afternoon PT) as PR #23.
  - **Before:**
    - gate 1253;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - 6/6 mutations;
    - preview 15/15.
  - **After:** `release_check.py --logs --cron on` 16/16. The logs check now reads production only.
  - **Contents (Nav, Dec 4: "still stale content and dead sections here"):**
    - **Own home "Ad results" (`#tab-bids`):**
      - The sample caption, the empty table and banner, and the advice cards stay hidden until the seller's own CSV is in (`data-bids-results`, `data-has-results`). "Review sample advice" is sample only.
      - **An own CSV is sent with `competitor_brief: null` and `deterministic_only: true`, under the seller's name.** Before, it carried the sample brief, and without a live run the server answered with the sample's saved advice.
      - It renders through `ownResultsFromMetrics`; empty cards are hidden.
    - **Plain words in both modes.** Flags go through `BID_FLAG_LABELS`.
    - **Dead buttons and filler:**
      - in own mode, budget moves link to Ads Manager and audiences to Create (`OWN_CONTAINER_DEFAULTS` in `muse-shell.js`);
      - `.finding-item[data-empty]` gets no button;
      - own cards get no "No data yet" filler.
    - **Versions:** `welcome.js` and `muse-shell.js` are `20261204-oh1`.
    - **Guards:**
      - `tests/test_own_home_full_workspace_e2e.py` walks `/` and every full-workspace tab for 4 own accounts at 375 and 1440 px (sample terms, dev words, filler, dead buttons, empty boxes) and uploads an own CSV;
      - extend it to every page the D3 restructure adds.
  - **Next:** `docs/launch/antigravity-own-workspace-d3-dec04.md` (D3: Home, Create, Results, Profile; the full workspace leaves own mode).
  - **Rollback:** `vercel rollback meta-smb-iaf2mr1jt-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `b774836`, deployment `dpl_2FhUhbHS1Sg9u4NVui94b15HGfy2` (`meta-smb-iaf2mr1jt`), auto-released Dec 4 (midday PT) as PR #22.
  - **Before:**
    - gate 1251;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - mutations: 7 for the research run plus the telemetry shim;
    - preview 15/15 (`meta-smb-nlgzxapw4`, checked with cron off).
  - **After:** `release_check.py --logs --cron on` 16/16.
    - The first logs read failed on 5xx from the broken first preview; the checker read every environment.
    - On a rerun outside that window there were no production 5xx.
  - **Contents:**
    - **Antigravity's setup research run (steps 2 to 4)**, behind `RESEARCH_RUN_LIVE` (off). With it off, `/api/v1/setup/market` and `/api/v1/setup/posts` answer 404, and `/welcome` keeps the step-1 flow. Every profile response carries `research_run`; `welcome.js` is `20261204-rr3`.
    - **Claude's review:**
      - setup's free Muse calls now open a run-ledger operation; without one, production would have refused them with "sign in to use live Muse";
      - free calls finish `refunded`, re-runs `completed`;
      - plain post wording;
      - the `setup_research` checker check.
    - **The build fix:**
      - Builds from Dec 4 vendor a Vercel Python runtime that registers its own OpenTelemetry logger provider.
      - FastAPI's native telemetry then raised a TypeError on every request.
      - `src/api/main.py` turns that telemetry off, and the FastAPI floor is now 0.162.2. Guard: `tests/test_host_telemetry_shim.py`.
      - **Any rollback target older than this release lacks the fix, but its runtime is already vendored, so it still runs.**
    - **Docs:** `NAV_GO_LIVE.md` step 7, which lists what must land before the research flag goes on, and `REVIEW_LOGGED_OUT_DEMO_DEC04.md`. That branch is not merged.
  - **Rollback:** `vercel rollback meta-smb-q9vsik4hz-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `5beca01`, deployment `dpl_GiCNALUkQmhPEtwQaMNat5QqsJFN` (`meta-smb-q9vsik4hz`), auto-released Dec 3 (night PT) as PR #21.
  - **Before:** on `8a27e2e` (later commits are docs only):
    - gate 1235;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - 5/5 mutations;
    - preview 14/14.
  - **After:**
    - `release_check.py --logs --cron on` 15/15;
    - a same-origin `POST /api/v1/account/verify-code` answers 404 (flag off).
  - **Contents:**
    - the email code at sign-up, built and off (see "Email code at sign-up" above);
    - `account.js` `20261203-ec1`;
    - PR #19's audit `docs/launch/AGENT_ACCOUNT_READINESS_DEC03.md`.
  - **Rollback:** `vercel rollback meta-smb-dz55yw467-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `b0623ee`, deployment `dpl_9yXnebMkfML7ukNvAAYJ6BMt155N` (`meta-smb-dz55yw467`), auto-released Dec 3 (evening PT) as PR #20.
  - **Before:**
    - gate 1219;
    - audits 27/27 and 20/20;
    - 8/8 contracts;
    - 4/4 mutations;
    - preview 13/13.
  - **After:**
    - `release_check.py --logs --cron on` 14/14;
    - a signed-out production scan of nplusalpha.com returns `services` with `kind_reason` "Your site's main button is "Book a GTM audit"" and `runs_used` 0.
  - **Contents (Nav, Dec 3: "we should be more opinionated similar to the explee flow"):**
    - Setup no longer preselects "Art and handmade". The old default told every scan "art/products", so services sites were saved as products.
    - With no answer from the seller, `guess_business_kind` in `seller_profile.py` decides from evidence and returns `kind_reason` `{text, source_url}`:
      - services: a main "Book a …" button, a listed offer, a services page, a booking link or case studies;
      - products: product pages or a cart;
      - books: a book page.
    - With no evidence, the type is `None` and setup asks.
    - `#wkKindGuess` (profile screen) and `#wkGapsKindGuess` (gaps screen) say "We think you offer X. <reason>. See the page · Change". The seller's pick saves through the onboarding build and always wins.
    - `welcome.js` and `welcome.css` are at `20261203-kg1`.
  - **Rollback:** `vercel rollback meta-smb-o0z01q6l7-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `0c02536`, deployment `dpl_D9Jf2tmGh5FPNCxNUjLUF5Z6eXcG` (`meta-smb-o0z01q6l7`), auto-released Dec 3 (afternoon PT) as PR #18.
  - **Before:** gate 1211, both audits, 8/8 contracts, 3/3 mutations, preview 13/13.
  - **After:** `release_check.py --logs --cron on` 14/14.
  - **Contents:** Antigravity's setup v2 (PR #16):
    - one link, live progress lines from the free `/api/v1/profile/scan`;
    - profile cards with sources and Looks right / Edit / Remove;
    - gap questions;
    - "Three things to start with";
    - `/today?from=profile&item=` opens Create on the top non-dismissed profile item and sends only confirmed voice traits.
  - **Claude's review:**
    - heading "Where can we see your work?";
    - `welcome.js` bumped to `20261203-sv2`;
    - guards for unconfirmed traits and `javascript:` source links in `tests/test_setup_v2_e2e.py`.
  - **Next:** the research-run pivot (`docs/launch/SETUP_RESEARCH_RUN_DEC03.md`) builds on this flow.
  - **Rollback:** `vercel rollback meta-smb-igorz6hy8-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `385589a`, deployment `dpl_9Ezpee51indyvyGDtheRTpqKyCef` (`meta-smb-igorz6hy8`), auto-released Dec 3 (midday PT) as PR #17.
  - **Before:** gate 1209, both audits, 8/8 contracts, 9/9 mutations, preview 13/13.
  - **After:** `release_check.py --logs --cron on` 14/14.
  - **Contents:** the free profile scan reads services sites. It saves these as profile entries: named offers (`services.N`), `offer.entry`, `offer.free.N`, `audience.hint` (inferred), `proof.result.N`.
    - **Name:** `og:site_name` first.
    - **Fixes:** quotes de-duplicated; a call to action is never a shipping or returns policy.
    - **Home "Your context":** empty fields fill in from the profile; saved answers win and dismissed entries never return (`seller-memory.js` 20261203-cl2).
  - **Rollback:** `vercel rollback meta-smb-qzxp9q6rd-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `102bc05`, deployment `dpl_3NJiTg9Ze4XVzd57RAQGeYiyitFu` (`meta-smb-qzxp9q6rd`), auto-released Dec 3 (late morning PT) as PR #15.
  - **Before:** on `5b41941` (later commits are docs only): gate 1204, both audits, 8/8 contracts, 2/2 mutations, preview 13/13.
  - **After:** `release_check.py --logs --cron on` 14/14.
  - **Contents:** own workspaces get context examples for their business type (`seller-memory.js` 20261203-cl1); the greyed-out YouTube channel import is hidden until `YOUTUBE_API_KEY` is set; docs `SETUP_RESEARCH_RUN_DEC03.md`, `EXPLEE_PARITY_DEC03.md`, `COMPETITOR_EXPLEE_DEC03.md`, the Hermes prospect brief.
  - **`CRON_SECRET` is set in production (Nav, Dec 3)** and live from this deploy. Run the checker with `--cron on` from now on. The four crons make no Muse calls. Until Step 0's SQL is applied: the monitor runs without its lease, the purge deletes nothing, and the digest sends nothing (no `RESEND_API_KEY` or `EMAIL_POSTAL_ADDRESS`).
  - **Rollback:** `vercel rollback meta-smb-g4ae80o8h-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `33c426e`, deployment `dpl_Ekq2SbRxnuWLdnHZTJZ7HsjZpm3B` (`meta-smb-g4ae80o8h`), auto-released Dec 3 as PR #14.
  - **Before:** gate 1204, both audits, 8/8 contracts, preview 13/13.
  - **After:** `release_check.py --logs` 14/14.
  - **Contents:**
    - `DESIGN.md` and `tokens.css` (style C);
    - self-hosted Figtree with `OFL.txt` (served as `application/octet-stream`; register `font/woff2` when pages adopt the tokens);
    - playbook v1 (`data/playbooks`, `src/services/playbooks.py`);
    - `/create` keeps edits made while the workspace loads (the handoff-test flake's root cause).
  - **Rollback:** `vercel rollback meta-smb-2rhn4esff-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `5211fec`, deployment `dpl_7F7Bnny9AaDydsHrcGMwRR5b9kzc` (`meta-smb-2rhn4esff`), auto-released Dec 2 as PR #13.
  - **Before:** gate 1195, both audits, 8/8 contracts, preview 13/13.
  - **After:** `release_check.py --logs` 14/14.
  - **Contents:** Antigravity's author walkthrough (PR #10) and Phase A seller profile (PR #11, `/api/v1/profile`; the summary is behind `PROFILE_SUMMARY_LIVE`, off), plus Claude's verified-only gate on the paid summary.
  - **Rollback:** `vercel rollback meta-smb-7fe57m6id-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `3e6c82d`, deployment `dpl_9tavVGWcHH4xihhLzckvWKzfRU47` (`meta-smb-7fe57m6id`), auto-released Dec 1 (afternoon PT) as PR #12.
  - **Before:** gate 1178, both audits, 8/8 contracts, preview 13/13.
  - **After:** `release_check.py --logs` 14/14.
  - **Contents:** Muse Spark reservations priced from each request (`src/clients/meta.py`) instead of a flat $0.25 per 4K block, plus the plan v2 docs.
  - **Rollback:** `vercel rollback meta-smb-hgkmhaod3-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects`.
- Previous: `7846e58`, deployment `dpl_5LoKKcYPUmkJxPPHWtU426CpNLsR` (`meta-smb-hgkmhaod3`), auto-released Dec 1 (morning PT) by Claude as PR #8.
  - **Before:** on `47b29b1`: gate 1178, both audits, 8/8 contracts, the subtitle-race and guest-strip mutations caught, preview 13/13.
  - **After:** `release_check.py --logs` 14/14.
  - **Contents:** the design review's quick wins (the guest subtitle race in `muse-shell.js` 20261201-dr1, the guest strip, the own eyebrow, setup wording) and the Dec 1 docs.
  - **Rollback:** `vercel rollback meta-smb-qlsqf5qo1-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects` (back to `91541c8`).
- Previous: `91541c8`, deployment `dpl_EVRXthcoBYjG1ypPvJTzFKbCRxC6` (`meta-smb-qlsqf5qo1`), auto-released Nov 30 (afternoon PT) by Claude as PR #7.
  - **Before:** gate 1177, both audits, 8/8 contracts, the a11y brief's 4/4 mutations, `release_check.py` 13/13 on its preview.
  - **After:** `release_check.py --logs` 14/14.
  - **Contents:** Antigravity's accessibility pass (native seller-memory dialogs, 44 px targets, contrast, 14 px text, reduced motion) and outlined setup buttons.
  - **Rollback:** `vercel rollback meta-smb-cof45l2o8-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects` (back to `7536c26`).
- Previous: `7536c26`, deployment `dpl_RQ2LjT69DpNZzYSXCczetfemqjw5` (`meta-smb-cof45l2o8`), auto-released Nov 30 (afternoon PT) by Claude as PR #6 under the shipping rules above.
  - **Before:** gate 1175, both audits, 8/8 contracts, 5/5 mutations, `release_check.py` 13/13 on its preview.
  - **After:** `release_check.py --logs` 14/14.
  - **Contents:** pass 21 (one filled button per view, plain words, "See their Google ads" links, a shorter guest page).
  - **Rollback:** `vercel rollback meta-smb-dse3tv8kc-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects` (back to `2243b19`).
- Previous: `2243b19`, deployment `dpl_3X9AANwVyaWVHtNFqhotuR5UexMx` (`meta-smb-dse3tv8kc`), released Nov 30 (midday PT) by Claude with Nav's explicit approval ("release 2243b19") as PR #5, fast-forwarding `main`.
  - **Before:** on `6c60627` (`2243b19` adds only a document): gate 1174, both audits, 8/8 contracts, mutations 4/4 (one editor) and 3/3 (purge); `release_check.py` 13/13 on its preview.
  - **After:** `release_check.py --logs` 14/14.
  - **Contents:** Antigravity's one editor and the activation events, Codex's YouTube data purge (SQL not applied, route 404 until `CRON_SECRET`), and Claude's handoff race fix.
  - **Rollback:** `vercel rollback meta-smb-dm9eivdmm-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects` (back to `77d7da2`).
- Previous: `77d7da2`, deployment `dpl_62iMeNmN4j2CeD9TgtyrhfWTdAm1` (`meta-smb-dm9eivdmm`), released Nov 30 (early morning PT) by Claude with Nav's explicit approval ("release 77d7da2") by fast-forwarding `main`. Before: gate 1159, both audits, 8/8 contracts on `2153a9e` (`77d7da2` adds only documents) and `release_check.py` 12/12 on its preview; after: `release_check.py --logs` 13/13. Contents: "What do you make?" setup (`onboarding.creator_kind`), pass 19b (simpler own home), pass 20 ("This week's plan" card: changed, move, post, result; it replaces Start here and hides the separate top move card), the guest home (one promise, two actions, "Sample shop" on the sample watchlist bar), plain setup wording, the possessive fix and the This week activation events. Rollback: `vercel rollback meta-smb-eymv5y6kh-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects` (back to `7d72c09`). Previous: `7d72c09`, deployment `dpl_CJ9JuSUESPCgA7WgUUrzJdecbsdW` (`meta-smb-eymv5y6kh`), released Nov 29 (evening PT) by Claude with Nav's explicit approval ("release 7d72c09") by fast-forwarding `main`. Before: gate 1156 passed with one load timeout that passed on rerun, both audits, 8/8 contracts on `29b5bee` (`7d72c09` adds only documents) and `release_check.py` 12/12 on its preview; after: `release_check.py --logs` 13/13. Contents: Codex's account deletion (operator-run, billing kept), Antigravity's one shared header and task-first editors, the phone and keyboard pass, and Codex's YouTube channel import (off until `YOUTUBE_API_KEY` is set). Rollback: `vercel rollback meta-smb-d1ofk744c-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects` (back to `7161263`). Previous: `7161263`, deployment `dpl_DfkNSXMAuYfHmTjd3uweCyNbRRBc` (`meta-smb-d1ofk744c`), released Nov 29 (afternoon PT) by Claude with Nav's explicit approval ("release 7161263") by fast-forwarding `main`. Before: gate 1090, both audits, 8/8 contracts on `635e6c8` (`7161263` adds only documents) and `release_check.py` 11/11 on its preview; after: `release_check.py --logs` 12/12. Contents: the job leases and both-walkthrough merges, the title "AI marketing help for small businesses and creators", the services `/today` fix (no "Featured Artwork"), setup wording. Rollback: `vercel rollback meta-smb-3zkk1fbn9-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects` (back to `57b67b9`). Previous: `57b67b9`, deployment `dpl_CTZAgtpi5dp8PLywaX1XeFFJ1Yxr` (`meta-smb-3zkk1fbn9`), released Nov 29 just after midnight PT ("release it"). Before: gate 1062, both audits, 8/8 contracts and `release_check.py` 11/11 on its preview; after: `release_check.py --logs` 12/12. Contents: the analytics opt-out fix (PostHog ignores `opt_out_capturing()` in cookieless mode, so `before_send` drops every event once the visitor opts out or sends Do Not Track). Rollback: `vercel rollback meta-smb-3z1wb5myo-navtejs-6321s-projects.vercel.app --scope navtejs-6321s-projects` (back to `7017ee9`). Previous: `dpl_DuP4nfugWHzG7GW7hkap668X5L6X` (`7017ee9`, Nov 28 late evening, "go ahead and release it": Codex's scheduled jobs and abuse controls, Antigravity's sign-up terms, Manage subscription and analytics opt-out, Nav's retention sentence). Nov 28, at Nav's request, Claude turned on PostHog cookieless tracking (`cookieless_server_hash_mode: 2`) in project `nav-dev` (325503), which Muse shares with nplusalpha.com; non-cookieless clients are unaffected. Stripe's live customer portal default configuration `bpc_1UhFAHPxYcxRFPXnY0fxlGtO` was saved Nov 29 by Claude (Nav entered the sign-in code); the account-wide Business details (portal name and legal links) are untouched. Nav's hosted go-live steps, in order: `docs/launch/NAV_GO_LIVE.md`. Earlier: `dpl_vvj2edf1mSGcyZ3KeTwnrn9pxgsT` (`18a6e6d`); `dpl_ENUk2gLdXNvGiZiUT95Z3dH5aPdg` (`6f491f1`); `dpl_GFxs5ygaFWskd11HhGrWJz2KPD72` (`69b3561`); `dpl_5UxecFkkRrgQqphRwsB8rRMSjapW` (`3fb9707`). A rollback leaves `main` ahead of production, so fast-forward `main` only to the next approved release.
- `release_check.py --logs` asks Vercel for `httpStatus >= 500` only and follows `--next` pages (Codex, merged Nov 28); it passed on the `6f491f1` release.
- Release steps: `docs/launch/RELEASE.md`. Check every preview and release with the read-only `scripts/release_check.py` (Codex, merged Nov 28): `--base <immutable preview URL> --transport vercel` before, and `--logs` against production after. It checks pages, assets, shared script versions, signed-out account, the Google callback, the Ad Library guard, the three cron routes and the signed-out saved-competitor route. Cron modes (Codex, merged Nov 28): `--cron off` (default) expects 404 from `/monitor/run`, `/digest/send` and `/watchlist/run` while `CRON_SECRET` is unset; after Nav adds it, use `--cron on` (401 for monitor and digest; watchlist 401 only with `--watchlist on`, else 404). The checker never sends a bearer or a `vercel-cron` User-Agent. A new route a seller sees, or a new guard, belongs in it (`tests/test_release_check.py`).
- Scheduled jobs (Codex, merged Nov 28): with no `CRON_SECRET` all three cron routes answer 404 "Scheduled jobs are off until the cron secret is set." and do no work (the old `vercel-cron` User-Agent fallback is gone, so the weekly monitor stops in production until Nav adds the secret); with it set, only `Authorization: Bearer <secret>` runs them. Digest and operator alert email refuse to send without `EMAIL_POSTAL_ADDRESS`; confirmation emails carry an unsubscribe link and List-Unsubscribe headers. `scripts/digest_dry_run.py` renders fixture previews offline. Send claims (Codex, merged Nov 29, `src/services/job_leases.py`, `supabase/migrations/digest_send_lease.sql`, not applied): the digest claims due subscribers before crawling or sending (`muse_digest_claim`, row locks, 600 s lease renewed before each send, settle per outcome), retries reuse a stable `delivery_id` as the Resend idempotency key, and the zero-runs pause notice is tracked in `pause_notified`. With mail configured but the claim RPC missing, the run sends nothing, alerts once and answers 200 `skipped: send_claims_unavailable`. The monitor cron takes a 300 s run lease (`muse_claim_job`) and falls back to today's behaviour when the RPC is missing. Apply the SQL before Nav adds mail keys. Generated images are stored once per owner at `<owner>/<sha256>.<ext>` (`media_store.store_creatives`); a failed copy never keeps another owner's media URL.
- Abuse controls (Codex, merged Nov 28): durable public-work limits (`muse_reserve_public_work` for sign-up, resend and recovery email and hosted public scans) run only with `ABUSE_CONTROLS_DB_ENABLED=true`, default false, and need `supabase/migrations/abuse_controls.sql` first (order: apply SQL, release, set the flag, run the checker, then consider `SCAN_CACHE_SECONDS=900`; keep `SCANS_PER_VISITOR_PER_10_MIN` at 20, not 6). **v2 (Codex, PR #24; `abuse_controls_v2.sql` + rollback, not applied):** `reserve_scan_crawls(..., account=)` sends a server-verified account (`account.email_verified`, never a request field) to `muse_reserve_account_scan` (30 sites per account per 10 minutes) instead of the network budget (now 20 per 10 minutes); both ledgers share the 120-site hourly ceiling; the workspace ceiling is 10,000. With the flag on, DB admission runs even when the local cap is 0. A scanner that doesn't fetch through `scan_guard.crawl()` passes `use_cache=False` and awaits `scan_guard.admit_scan_batch()` before any I/O (profile scan, own competitor checks). `/ingest-storefront` and the YouTube oEmbed reads still pass no account, so a signed-in seller's editor import uses the network budget. Always on: identical in-flight crawls are shared, each crawl stops at 20 s (the site gets the usual "add items yourself" note), at most 16 distinct crawls per instance (503 beyond), bounded email throttles, the file credit ledger journals each hold; a valid demo key on a hosted deployment without `ACCOUNTS_REQUIRED` gets 503. Free runs stay at 3.
- Design critique (Claude, Nov 29, `docs/launch/DESIGN_CRITIQUE_NOV29.md`): every page has its own header, nav and brand mark, the same page has several names ("Daily desk", "today's studio"...), primary actions use four colours, and the editors put context above the post task. Order of work: Antigravity's `antigravity-one-shell-nov29.md` (shared header in `muse-shell.js`, one name per page, button roles, task-first editors; Claude hands over the `<header>` of `index.html` and `welcome.html` for it), Claude's pass 19b (simpler own home), then Antigravity's `antigravity-mobile-keyboard-nov29.md`.
- The GitHub repo is **public again since Dec 3 (evening PT)**, at Nav's request, so Muse can read it.
  - **Before the switch:** a scan of all 553 commits found no real keys, tokens or passwords; the only matches were test values. No `.env` files are tracked. It had been private from Nov 29.
  - **Now on:** GitHub secret scanning and push protection.
  - **Everything here is public, history included.** Never commit secrets, customer data or anything Nav wouldn't publish. Internal plans in `docs/` are public too.
  - **`tests/test_no_secrets_committed.py`** stays in the gate: no live Stripe, Resend, Google, Meta, Supabase, GitHub, Slack or AWS keys, no JWTs or private keys, and no tracked `.env` files (placeholders containing test, fake, example, dummy or placeholder are allowed). Semgrep (Nav's own `nav-tej` organization, separate from any Semgrep company account) is the deeper scanner once Nav onboards the repo with managed scans; Muse isn't a project there yet. Learning from open source is unaffected; the rule stays: copy code only from MIT, Apache or BSD projects (`docs/launch/OSS_REFERENCES_NOV29.md`).
- First vertical (Nav, Nov 29): creators, not restaurants. The three reference sellers are an artist's shop (Nav's mom's art shop), an expert's services (Nav's consulting, nplusalpha.com) and an independent book author. Wording, moves and integrations are judged against those three.
- Positioning (Nav, Nov 29): "AI marketing help for small businesses and creators" (home title, social titles, JSON-LD, hero eyebrow). Integrations and simplification plan: `docs/launch/INTEGRATIONS_PLAN_NOV29.md` (Tier 1 needs no outside approval; Tier 2 OAuth needs Nav's app registrations; never send to a seller's customers from Muse or write to ad accounts). YouTube channels: only through the YouTube Data API v3 with `YOUTUBE_API_KEY` (`docs/launch/codex-youtube-channel-nov29.md`); never fetch youtube.com channel pages or feeds.
- **Dec 7 assignments: `docs/launch/HANDOFF_DEC07.md`.**
  - **Why:** setup research's output stayed on `/welcome` (no watchlist, no Create handoff, posted
    state invisible to Home), the 10-creator test's emails didn't exist, and free setup calls shared
    paying sellers' budget.
  - **Antigravity:** `antigravity-setup-loop-dec07.md`.
    - The guest hero has one filled button.
    - Setup results reach the watchlist, Create and Home.
    - It adds the test's two questions, an edit-share bucket and a setup-time bucket.
    - New items reach the profile cards.
    - Then the page copy rows, in a second PR.
  - **Codex:** `codex-trial-pool-emails-dec07.md`.
    - A $5-a-day budget for free setup calls, inside the still-unapplied `setup_runs.sql`.
    - The Day-3 check-in and week-2 pack emails, built and off, in a new `lifecycle_emails`
      table.
    - Then the server copy rows.
  - **The copy audit:** `docs/launch/HERMES_COPY_AUDIT_DEC06.md`, written by Claude after Hermes
    stalled. It uses "live AI" for the paid switch until Nav picks a word, and its legal page rows
    wait for Nav.
- **Dec 6 assignments: `docs/launch/HANDOFF_DEC06.md`.** Done: Codex and Antigravity merged
  Dec 7; Hermes stalled.
  - **Who:** Codex (`setup_runs` ledger and the last unguarded crawls), Antigravity (setup reload,
    two-way profile sync, then the logged-out demo) and Hermes (seller-facing copy audit).
  - **File ownership** and the paste-ready prompts are in that file.
  - **Why:** together they clear `NAV_GO_LIVE.md` step 7 items 1 to 3 before `RESEARCH_RUN_LIVE`.
- **Dec 1 assignments and direction: `docs/launch/HANDOFF_DEC01.md`.**
  - **Plan v2 overrides the Dec 1 docs:** `docs/launch/PLAN_V2_DEC01.md`, reconciled after Gemini's critique (post first; honest inputs; Step 0 production safety; D1 gated; visual makers first; network, auto-research and BYOK on hold). **Every new SQL migration updates `account_deletion.sql` in the same PR.**
  - **Naming (Nav):** the product is a growth studio *powered by* Muse. New seller-facing copy says "we" or "your profile", never "Muse"; "Powered by Muse" goes only in the footer, About and Privacy, and beside generated outputs. Plan: `docs/launch/PLATFORM_DIRECTION_DEC01.md` (BYOK, business kinds registry).
  - **Design review:** `docs/launch/DESIGN_REVIEW_DEC01.md` (gstack).
  - **Plan:** `docs/launch/MEMORY_PROFILE_PLAN_DEC01.md` (one link in, a profile out, posts and ads from it).
  - **Nav's decisions (Dec 1):**
    - **D1:** one paid Muse Spark profile summary per account; Claude may turn `PROFILE_SUMMARY_LIVE` on in production after Phase A passes its checks.
    - **D2:** a one-link setup, plus a pre-filled "fill in the gaps" step for sparse sites.
    - **D3:** nav Home, Create, Results, Profile, after setup v2.
- **Nov 30 assignments: `docs/launch/HANDOFF_NOV30.md`** (Codex: YouTube data purge job; Antigravity: accessibility fixes in files Claude hands over; Hermes: push the notes branch; Claude: "What do you make?" setup and pass 19b).
- **One editor (Antigravity, merged Nov 30, not yet released):**
  - **Pages:** the nav has one "Create" item pointing to `/today`, current on both `/today` and `/create`. `/today` is titled "Create" ("Make this week's post") and opens on the post. The website and import controls sit in the "Change item" panel (`#changeItemToggle` / `#todayWebsiteBar`), closed when a website or item is saved. `/create` is "Custom post", with "← Quick post" and "Free draft".
  - **Move handoffs:** every ranked move link, `topMoveHref` and the own brief links open `/today?…sm_handoff=`. The `#todayMoveBanner` banner reads "Why this fits" or "Heads up" (`over_budget`). "Custom post with more options" (`#customPostLink`) passes the handoff, or a `from=today` carry-over in sessionStorage, on to `/create`.
  - **Activation events:** `post_copied`, `post_downloaded`, `post_marked_posted` (`/today`, `/create`) and `result_logged` (`/progress`). Props are only `page`, `workspace`, `platform`, `from_move`, plus `channel` and `has_orders` for results; never post text.
  - **Tests:** `tests/test_one_editor_e2e.py`. A test that clicks the import controls on `/today` must open "Change item" first.
- **YouTube data purge (Codex, merged Nov 30, not yet released; SQL not applied):** `GET /api/v1/youtube/purge`, the fourth cron at 12:00 UTC, deletes channel snapshots older than 29 days.
  - It follows the same `CRON_SECRET` rule as the other jobs and takes a `muse_claim_job` lease.
  - It runs 500-row batches, at most 10,000 per run.
  - With the RPC missing it deletes nothing and logs once.
  - SQL: `supabase/migrations/youtube_channel_purge.sql` plus a rollback, after `digest_send_lease.sql`.
  - Reads also expire at 29 days.
  - `release_check.py` checks the route; it is 404 until `CRON_SECRET`, so with it the checker has 13 checks before release and 14 with `--logs`.
  - Order before `YOUTUBE_API_KEY`: `NAV_GO_LIVE.md`, "YouTube channel data".
- Integration branch: `claude/ux-gap-ad-loop-nov17` (Claude coordinates). Agents branch from it and never push to it.
- The GitHub repo is connected, so every branch push builds a protected preview. **Vercel's production branch is `main`, and `main` now equals production** (fast-forwarded to `69b3561` on Nov 28 with Nav's OK, so the repo and Nav's GitHub profile show the live work). A push or merge to `main` deploys production. Release path (since Nov 30, Nav's auto-release decision; see "Shipping rules" at the top): run every check on the exact commit and its preview, open the PR to `main`, fast-forward `main` to that commit (`git push origin <sha>:main`, never a force push), wait for READY, run `release_check.py --logs` against production and roll back on any failure. Only the coordinator (Claude) pushes to `main`. The `production` branch plan is dropped unless Nav revives it.
- Not applied to hosted Supabase: `watchlist_checks.sql`, `ad_account_connections.sql`, `research_cache.sql` and `youtube_channel_purge.sql`; their features are off or don't use those tables. Applied: `run_refunds.sql`, `billing_repair.sql`, the earlier schema, and (Dec 3) `abuse_controls.sql`, `digest_send_lease.sql` and `account_deletion.sql`.
- The main Mac checkout is detached and dirty. Preserve it and work in an isolated worktree from an exact ref.
- Historical: the Nov 16 coordination handoff is `docs/launch/HANDOFF_CURRENT.md` on `codex/coordination-nov16`. It is documentation only; never deploy or reset an implementation branch to it.


## Active launch sprint, November 7–8, 2026

Read [the launch plan](docs/launch/PLAN.md) and [current assignments](docs/launch/STATUS.md) before editing. These supersede historical sprint assignments and file reservations below for launch work. User authorized parallel corrective work and launch preparation. Codex coordinates integration and release. Respect exclusive write scopes, preserve existing changes, and report evidence in your own launch status. External agent assignments are pending until acknowledged. Keep paid calls and remote mutations within the authorization boundaries in the plan.


### Required progress checkpoints

Nav requires restartable logs for all launch agents, including after usage-limit interruptions.
- Darwin owns docs/launch/BILLING.md, Boyle owns docs/launch/DRAFTS.md, and Popper owns docs/launch/QA.md. Coordinator maintains docs/launch/STATUS.md.
- Write a dated Resume checkpoint when starting or resuming, after every meaningful edit or test, before long operations, and before handoff. Checkpoint proactively because an abrupt usage limit can prevent a final write.
- Include task/state, changed file paths, completed work, exact verification commands/results, blockers, next executable step, and running process/session IDs when applicable. Distinguish verified facts from plans. Never log secrets.
- Resume by reading this file, PLAN.md, STATUS.md and the agent's checkpoint, then inspect current diffs and process state before continuing. Preserve other agents' edits and avoid repeating verified work.
- A usage-limit failure means interrupted, not completed. Coordinator records it and reuses the same assignment on resume.


### Cross-agent takeover

Claude, Gemini/Antigravity and Hermes may resume launch work from this repository. Read docs/launch/PLAN.md, STATUS.md and the relevant BILLING.md, DRAFTS.md or QA.md checkpoint first. CLAUDE.md and GEMINI.md link to this file; other agents should explicitly open AGENTS.md.

1. Inspect git status/diff and current evidence. Uncommitted work on this Mac is part of the handoff.
2. Confirm the current owner has stopped or yielded before editing its scope. A stale timestamp or queued message alone does not establish that the owner stopped. If ownership is unclear, do read-only review and request coordination.
3. Claim the interrupted assignment in STATUS.md with your agent name, date/time, previous owner, exact file scope and next step. Preserve prior history. Claiming a Markdown row is coordination, not an atomic lock; recheck before edits and use an isolated worktree for concurrent work.
4. Continue the existing task log, adding your identity and checkpoint. Verify current behavior before relying on prior claims. Follow the same scope, verification and approval boundaries.
5. Before yielding, record remaining steps and explicitly release ownership. The coordinator verifies integration and deployment.

Suggested handoffs when their owner yields: Claude can take billing review, Antigravity can take editor persistence, and Hermes can take the reproducible QA/novice rehearsal. These are mappings, not confirmed dispatches. On another machine, sync the exact changes and logs first; git pull alone cannot obtain uncommitted work.


Context for any AI coding agent working in this repo (Claude Code, Gemini CLI, Qwen Code, Hermes, or a local model). `CLAUDE.md`, `GEMINI.md`, and `QWEN.md` are symlinks to this file, so there is one source of truth. Read it fully before making changes.


## November 3 resource-aware sprint override (latest coordination)

Nav requested a creator-first polish sprint with limited Claude usage, Gemini Flash 3.8 available (Argon exhausted), and manually relayed local Hermes work. Read `docs/creator-polish/RESOURCE_PLAN.md` and your `*-assignment.txt`. These override earlier shared-main instructions and broad ownership assignments for this sprint.

- Codex owns portal UX, campaign state/exports, remaining backend integration and final release.
- Claude has ONE 20–30 minute bounded media-delivery task: `src/api/media_delivery.py`, `src/api/creative.py`, additive fields in `src/models/creative.py`, `tests/test_live_media_delivery.py`. Reserve these files until handoff. No broad backend refactor.
- Gemini Flash owns NEW `tests/creator_journey_smoke.cjs`, `tests/test_creator_journey.py` and its QA report; no portal/runtime edits or edits to Claude's test.
- Hermes owns `docs/creator-polish/hermes-*`: product fact audit, plain-language copy, novice/rehearsal packets, and latest priority E2E demo brief joining implemented ingestion, research, creative and bid analysis. Mark shipped vs proposed gaps. No app/data/workflow edits. Model identity must be checked on the execution host.
- All write their own status in `docs/creator-polish/`. Prepared prompts are not acknowledged work. Nav relays prompts and statuses. Do not overwrite another agent's files or push to main; prefer isolated worktrees and let Codex integrate. No paid calls or public deployment under these assignment prompts.
- First-product recommendation: Ek Onkar 12x12 print. Website offer exists; current stock/price needs artist confirmation. Repo 432px preview is not a print master. Do not present generated art as the unchanged original or a contact form as working checkout.


---

## 1. What this project is

**Meta SMB GTM** is an AI growth-ops copilot for small online sellers: people running shops on Etsy, Shopify, and FineArtAmerica who do their own marketing and can't afford an agency or a growth hire.

It does three jobs:

1. **Competitor Intel.** Crawl a competitor's sitemap, figure out what content and products they are investing in (new collections, landing pages, blog topics, seasonal pushes), and turn that into a content strategy brief using **Muse Spark**.
2. **Ad Creative Studio.** Take a product photo, segment the product with **SAM 3.1**, and generate on-brand ad creatives and variants with **Muse Image** plus **ComfyUI** workflows running open-weight models.
3. **Bid Advisor.** Read a seller's campaign performance data and have **Muse Spark** recommend bid and budget changes, with the reasoning shown so the seller can decide.

The user is a solo seller, not a marketer. Every output should be something they can act on in five minutes: plain language, a clear next step, no jargon without a one-line explanation.

---

## 2. Hackathon context (read this before scoping any work)

- **Event:** Meta Global AI Developer Hackathon (run by Cerebral Valley)
- **Submission deadline:** **Wednesday, Nov 4 2026, 9:00 PM ET.** Hard deadline.
- **Deliverable:** public repo (AGPL-3.0) plus a **3-minute demo video**
- **Judging:**

| Criterion | Weight | What it means for how we build |
|---|---|---|
| Impact | 30% | Solve a real, painful SMB problem. Show a before/after a seller would care about. |
| Use of Meta AI tooling | 25% | Muse Spark, Muse Image, and SAM 3.1 should each do real work, visibly, in the demo. Not a token call. |
| Demo | 25% | The 3-minute video must flow. Every flow needs a happy path that works reliably on demo data. |
| Technical depth | 20% | Real pipeline (crawl, segment, generate, analyze), structured outputs, tests. |

**Scope rules that follow from this:**

- **Demo path first.** A flow that works end to end on sample data beats three half-built flows. If you are choosing between polish and a working path, build the working path.
- **Each flow must be demoable in under 60 seconds.** Three flows, about a minute each, fits the video.
- **Meta tooling is the star.** Where Muse Spark, Muse Image, or SAM could do a step, prefer them over another provider. ComfyUI is there for advanced variant workflows Muse Image doesn't cover (batch variants, upscaling, style transfer with open-weight models), not as a replacement.
- **No gold-plating.** No auth system, no multi-tenant DB, no billing. A local single-user app is fine.
- **Keep sample data in the repo** (`data/samples/`, create it when needed) so the demo never depends on a live third-party site being up.

---

## 3. Tech stack

| Layer | Choice | Notes |
|---|---|---|
| Language | Python 3.11+ (3.12 recommended) | Type hints everywhere. |
| API | FastAPI + Uvicorn | Async routes. |
| HTTP | httpx (async) | For crawling and any non-OpenAI-SDK calls. |
| LLM / vision | Meta Model API at `https://api.meta.ai/v1` | OpenAI-compatible, so we use the `openai` Python SDK with `base_url` overridden. |
| Reasoning | **Muse Spark 1.3** | Competitor analysis, bid recommendations, creative briefs and prompts. |
| Image generation | **Muse Image 1.0** | Primary ad creative generation. |
| Segmentation | **SAM 3.1** | Cut the product out of the seller's photo so it can be placed in new scenes. |
| Advanced workflows | **ComfyUI** (local or hosted) | Workflow JSON in `workflows/`, driven via the ComfyUI HTTP API. |
| Models / validation | Pydantic v2 | All service inputs/outputs and all LLM structured outputs. |
| Config | python-dotenv | Loaded once in `src/config.py`. |
| Tests | pytest, pytest-asyncio, respx | No live network in tests. |
| Lint / format | ruff | Config in `pyproject.toml`. |

### Meta Model API: verified endpoints & model IDs (2026-11-03)

Model IDs and endpoint shapes have been **verified live** against `https://api.meta.ai/v1`:
- **`GET /v1/models`** returns: `muse-spark-1.3`, `muse-image-1.0`, `sam-3.1`, `muse-wonder-1.0`, `muse-voice-transcribe-1.0`, `muse-spark-1.3-contributor`, `muse-spark-1.2`, `muse-spark-1.1`.
- **`muse-spark-1.3` (`POST /v1/chat/completions`):** Text & Vision structured JSON output (`response_format={"type": "json_object"}`).
- **`muse-image-1.0` (`POST /v1/images/generations`, `POST /v1/images/edits`, & `POST /v1/responses`):**
  - `/v1/images/generations` takes `{"model": "muse-image-1.0", "prompt": "...", "size": "1024x1024"}` (rejects `"image"` key with HTTP 400).
  - `/v1/images/edits` takes `{"model": "muse-image-1.0", "prompt": "...", "images": [{"image_url": "data:image/...;base64,..."}]}` to restage an existing product/artwork photo.
  - `/v1/responses` takes `{"model": "muse-image-1.0", "reasoning": {"effort": "high"}, "input": [{"role": "user", "content": [{"type": "input_text", "text": "..."}, {"type": "input_image", "image_url": "data:..."}, ...]}]}` and returns both a `reasoning` summary trace and an `image_generation_call` base64 result (`MetaClient.generate_image_workflow()`). Powers all 3 Meta Model API Playground workflows (*Product visuals*, *Restore image*, *Multi-Image combine*) with zero Comfy Cloud subscription.
- **`muse-voice-transcribe-1.0` (`POST /v1/audio/transcriptions`):**
  - Accepts multipart `file` + `model="muse-voice-transcribe-1.0"` and returns `{"text": "..."}` (`MetaClient.transcribe_audio()`).
- **`sam-3.1` (`POST /v1/responses`):**
  - `/v1/images/segmentations` returns 404; `/v1/images/edits` returns `"The model sam-3.1 is not available on this endpoint. Use /v1/responses."`
  - `/v1/responses` takes `{"model": "sam-3.1", "input": [{"role": "user", "content": [{"type": "input_text", "text": "..."}, {"type": "input_image", "image_url": "data:..."}]}]}` and returns `<|box;x1=...;y1=...;x2=...;y2=...;w=...;h=...|><|mask;...|>` inside `output[*].content[*].text`.

All Meta API access goes through **one client module** (`src/clients/meta.py`). Services never construct their own `OpenAI(...)` client.

---

## 4. Architecture

```
                    ┌──────────────────────────────┐
                    │        FastAPI (src/api)      │
                    │  /intel   /creative   /bids   │
                    └──────┬───────────┬───────────┬┘
                           │           │           │
            ┌──────────────▼┐  ┌───────▼───────┐  ┌▼──────────────┐
            │ competitor_   │  │ ad_creative   │  │ bid_advisor   │
            │ intel service │  │ service       │  │ service       │
            └──┬─────────┬──┘  └──┬───┬─────┬──┘  └──┬─────────┬──┘
               │         │        │   │     │        │         │
        ┌──────▼──┐  ┌───▼────────▼┐  │  ┌──▼─────┐  │   ┌─────▼──────┐
        │ sitemap │  │ Meta client │◄─┘  │ComfyUI │  │   │ perf data  │
        │ crawler │  │ (Spark/     │◄────┼────────┼──┘   │ loader     │
        │ (utils) │  │ Image/SAM)  │     │ client │      │ (CSV/API)  │
        └─────────┘  └─────────────┘     └────────┘      └────────────┘
```

Layering rule: **routes → services → clients/utils.** Routes are thin (validate, call a service, return a model). Services hold the logic and are unit-testable with mocked clients. Clients wrap external APIs and nothing else.

### Flow 1: Competitor Intel (`src/services/competitor_intel.py`)

1. Input: a competitor domain or sitemap URL, plus the seller's own shop URL or a short description.
2. Discover sitemaps: `robots.txt` `Sitemap:` lines, then `/sitemap.xml`, then `/sitemap_index.xml`. Recurse into sitemap indexes.
3. Parse `<url>` entries (`loc`, `lastmod`) into Pydantic models. Bucket URLs by path pattern (`/products/`, `/collections/`, `/blogs/`, `/listing/`, etc.) and by `lastmod` recency.
4. Derive signals: what's new in the last 30/90 days, which categories are growing, publishing cadence, seasonal themes.
5. Send the **structured summary** (not raw XML) to Muse Spark and ask for a structured brief: what they're doubling down on, gaps the seller can exploit, 3 to 5 concrete content or listing ideas.
6. Output: `CompetitorBrief` model (signals plus recommendations, each recommendation with a one-line "why").

Platform notes: Shopify exposes `/sitemap.xml` as an index of product/collection/blog sitemaps. Etsy and FineArtAmerica shop pages may not have a per-shop sitemap; fall back to crawling the shop's listing pages politely, or accept a pasted list of URLs. Keep a fixture sitemap in `tests/fixtures/` for each platform shape.

### Flow 2: Ad Creative Studio (`src/services/ad_creative.py`)

1. Input: a product image, product title/description, target platform/placement (Facebook feed, Instagram story, Reels cover, etc.), optional brand notes.
2. **SAM 3.1** segments the product, producing a mask plus a cutout PNG.
3. **Muse Spark** writes a creative brief and N image prompts (scene, mood, copy overlay suggestions) tuned to the placement.
4. **Muse Image** generates the base creatives with the product composited into the scene.
5. **ComfyUI** (optional, per workflow) produces variants: aspect-ratio crops for each placement, background swaps, upscaling, style variants with open-weight models. Workflow JSON lives in `workflows/`; the service fills in the input node values and submits via `POST /prompt`, then polls `/history/{prompt_id}`.
6. Output: `CreativeSet` model with image paths/URLs, the prompt used for each, suggested headline/primary text, and which model produced it.

Generated images go in `outputs/` (gitignored). Never commit generated images except deliberate demo assets in `data/samples/`.

### Flow 3: Bid Advisor (`src/services/bid_advisor.py`)

1. Input: campaign performance data. **Start with CSV upload** (the Meta Ads Manager export format) since it needs no OAuth and is reliable for the demo. A Meta Marketing API pull (`META_ADS_ACCESS_TOKEN`, `META_AD_ACCOUNT_ID`) is a stretch goal.
2. Normalize into `CampaignPerformance` models: spend, impressions, clicks, CTR, CPC, CPM, conversions, CPA, ROAS, per ad set and per day.
3. Compute deterministic metrics in Python first (trend, efficiency vs. account average, spend pacing, fatigue signals like falling CTR at steady frequency). **Do not ask the LLM to do arithmetic.** It gets the computed numbers.
4. **Muse Spark** turns the metrics into recommendations: raise/lower/hold budget, change bid strategy (lowest cost vs. cost cap vs. bid cap), pause or refresh creative. Each recommendation must cite the metric that triggered it and give an expected direction of impact, never an invented number.
5. Output: `BidRecommendations` model.

**The Bid Advisor recommends; it never applies changes to a live ad account.** Any future "apply" action requires explicit user confirmation in the UI and is out of scope for the hackathon.

---

## 5. Repository layout

```
src/
  config.py              # Settings loaded from env (single source of config)
  main.py                # Uvicorn entry point re-exporting src.api.main:app
  api/                   # FastAPI app + routers (/api/v1/*) + Customer Portal static UI
    main.py              # App factory, GET / & /portal, /samples mount, error handlers, /health
    intel.py             # POST /analyze-competitors, /ingest-storefront, /audit-seller, /audit-screenshot, GET /demo-presets
    creative.py          # POST /generate-ads (Phase 1 draft & Phase 2 render), POST /transcribe-voice
    bids.py              # POST /bid-advice (JSON) & POST /bid-advice/csv (Meta Ads Manager CSV)
    static/index.html    # Lovable-style Customer Portal (Muse Growth Studio)
  services/
    competitor_intel.py  # Flow 1: Sitemap + profile/URL-list crawl -> CompetitorBrief
    ad_creative.py       # Flow 2: SAM 3.1 + Muse Spark + Muse Image (/v1/responses) + ComfyUI
    bid_advisor.py       # Flow 3: Deterministic ad metrics + CSV parser + Muse Spark -> BidRecommendation
    seller_audit.py      # Multi-channel seller website/marketplace/social + Vision screenshot audit
  clients/
    meta.py              # Meta Model API wrapper (Muse Spark text/vision, Muse Image, Voice, SAM 3.1)
    comfyui.py           # ComfyUI HTTP API wrapper (/upload/image, /prompt, /history, /view)
    ad_library.py        # Meta Ad Library Graph API client (/ads_archive IG/FB ad longevity)
  models/
    intel.py             # CompetitorBrief, CompetitorSignals, ResearchBrief, Evidence, etc.
    creative.py          # GenerateAdsRequest, EditableCreativeBrief, Creative, CreativeSet
    bids.py              # CampaignPerformance, PerformanceMetrics, BidRecommendation
    seller.py            # SellerProfile, SellerDiagnostics, SellerFootprintAudit, ScreenshotAnalysis
  utils/
    sitemap.py           # SSRF-guarded fetch, RFC 9309 robots.txt, defusedxml + HTML metadata
scripts/
  demo_flow.py           # Printable CLI report (make demo; supports --live and --skip-llm)
  demo_sarabjit_singh.py # Full 4-stage closed-loop E2E runner (--dry-run offline or --live)
docs/
  CLAUDE_HANDOFF_330PM.md # 3:30 PM PT multi-agent handoff brief for Claude & Hermes
  DEMO_VIDEO_SCRIPT.md    # 3-minute hackathon pitch & click script for http://localhost:8000/
tests/                   # 92 offline pytest tests mirroring src/. Fixtures in tests/fixtures/
workflows/               # 9 ComfyUI API-format JSON templates (sam3, krea3, krea2, ideogram4, ltx2.5, minimax_h3)
data/samples/            # Real demo snapshots + 6 live Muse Image 1.0 WebP visuals + CSV export
outputs/                 # Generated artifacts, gitignored
```

---

## 6. Code conventions

- **Type hints on every function signature.** `from __future__ import annotations` at the top of modules that need forward references.
- **Pydantic v2 models for every boundary:** API request/response, service input/output, and every LLM structured output. Parse LLM JSON with `Model.model_validate_json(...)`; on a validation failure, retry once with the error appended, then raise a typed error.
- **Async by default** for anything doing I/O. One shared `httpx.AsyncClient` per client module, with explicit timeouts. No `requests`.
- **Prompts live next to the service that uses them** as module-level constants or in a `prompts/` subpackage if they grow. Keep them versioned in git, never built from untrusted strings without delimiting (see Security).
- **No arithmetic in prompts.** Compute numbers in Python, pass them in.
- **Errors:** define narrow exception classes per client (`MetaAPIError`, `ComfyUIError`, `SitemapError`). Routes translate them to HTTP errors. Don't swallow exceptions.
- **Logging:** stdlib `logging`, module-level `logger = logging.getLogger(__name__)`. Never log API keys, tokens, or full request headers.
- **Naming:** `snake_case` modules and functions, `PascalCase` models, `UPPER_SNAKE` constants. Route paths are nouns (`/intel/briefs`, `/creative/sets`, `/bids/recommendations`).
- **Small functions, few comments.** Comment *why*, not *what*. Docstrings on public service functions.
- **Dependencies:** add runtime deps to `requirements.txt`, dev deps to `requirements-dev.txt`. Justify any new dependency in the PR or commit message. Prefer the stdlib.

---

## 7. Quality gates

Run before every commit. All must pass.

```bash
make check        # = lint + format check + tests
```

Or individually:

```bash
ruff check .
ruff format --check .
pytest
```

Rules:

- **Tests never hit the network.** Mock Meta and ComfyUI with `respx` (httpx) or by injecting a fake client. Crawler tests use fixture XML in `tests/fixtures/`.
- **Every service gets tests for its happy path and at least one failure path** (bad sitemap, Meta API error, malformed LLM JSON, empty CSV).
- **LLM output parsing is tested** with recorded example responses, including a malformed one.
- New routes get a `TestClient` test.
- Don't mark a task done if tests are failing. If something can't be tested offline, say so explicitly.

---

## 8. Running locally

```bash
make setup                        # uv venv (Python 3.12) + install deps
cp .env.example .env              # then fill in META_MODEL_API_KEY
make dev                          # uvicorn with reload on :8000
open http://localhost:8000/docs   # FastAPI Swagger UI
```

ComfyUI (only needed for Flow 2 variants): run ComfyUI locally (default `http://127.0.0.1:8188`) or point `COMFYUI_BASE_URL` at a hosted instance. Flows 1 and 3 work without it.

---

## 9. Environment variables

Canonical list is `.env.example`. Summary:

| Variable | Required | Purpose |
|---|---|---|
| `META_MODEL_API_KEY` | yes | Meta Model API key |
| `META_MODEL_API_BASE_URL` | no | Defaults to `https://api.meta.ai/v1` |
| `MUSE_SPARK_MODEL` | yes | Muse Spark 1.3 model ID (verify, see section 3) |
| `MUSE_IMAGE_MODEL` | yes | Muse Image 1.0 model ID (verify) |
| `SAM_MODEL` | yes | SAM 3.1 model ID (verify) |
| `COMFYUI_BASE_URL` | Flow 2 variants | ComfyUI server URL |
| `COMFYUI_API_KEY` | if hosted | Auth for a hosted ComfyUI endpoint |
| `META_ADS_ACCESS_TOKEN` | stretch | Marketing API pull for Bid Advisor |
| `META_AD_ACCOUNT_ID` | stretch | Ad account (`act_...`) |
| `CRAWLER_USER_AGENT` | no | Identifies our crawler honestly |
| `CRAWLER_MAX_URLS` | no | Cap on URLs parsed per crawl |
| `OUTPUT_DIR` | no | Where generated assets are written (`/tmp/outputs` on Vercel) |
| `LOG_LEVEL` | no | `INFO` by default |
| `DEMO_MODE` | no | Defaults to `true` (serves saved live results in `data/samples/` to protect API credits) |
| `DEMO_KEY` | live unlock | Header value (`X-Demo-Key` + `?live=true`) to unlock real live Muse API calls in demo mode |
| `LIVE_CALLS_PER_HOUR` | no | Hourly live call cap when `DEMO_KEY` is used (default `5`) |
| `SCAN_CACHE_SECONDS` / `SCANS_PER_VISITOR_PER_10_MIN` | no | Public website scan guards, per running instance (default `0`, off; see `src/services/scan_guard.py`) |
| `RESULT_CACHE_ENABLED` / `RESULT_CACHE_DIR` / `RESULT_CACHE_TTL_SECONDS` | no | 24h route + per-Muse-call cache (`data/cache`, `/tmp/muse-cache` on Vercel) |
| `CREDITS_ENABLED` / `CREDITS_DIR` / `PRESENTER_CREDITS` / `MAX_CREDIT_BALANCE` | no | Server-side run credits checked before every live Muse call (`/api/v1/credits`) |
| `MONITOR_DIR` / `MONITOR_COOLDOWN_SECONDS` / `CRON_SECRET` | no | Competitor monitor change log and weekly cron (`/api/v1/monitor`) |
| `WATCHLIST_AUTO_CHECK_ENABLED` / `WATCHLIST_AUTO_CHECK_ACCOUNTS_PER_RUN` | no | Weekly automatic own-watchlist checks stored in `muse_private.watchlist_checks` (default `false` / `10`; cron `GET /api/v1/watchlist/run`) |

Read env only in `src/config.py`. Everything else imports settings from there.

---

## 10. Security and safety rules

This app fetches arbitrary URLs, parses untrusted XML, and feeds third-party content to an LLM. Treat all of that as hostile.

- **Never commit secrets.** `.env` is gitignored. Don't paste keys into code, tests, fixtures, or docs.
- **XML:** parse sitemaps with `defusedxml`, never `xml.etree` directly on fetched content (billion laughs, external entities).
- **SSRF:** the crawler only fetches `http`/`https`, resolves the host and refuses private, loopback, link-local, and metadata IP ranges, and re-checks on every redirect.
- **Limits:** response size cap (for example 10 MB per sitemap, gzip-decompressed size included), `CRAWLER_MAX_URLS`, max sitemap index depth, request timeouts.
- **Be a polite crawler:** honor `robots.txt`, send `CRAWLER_USER_AGENT`, rate-limit per host. We read public sitemaps; we don't scrape behind logins or bypass bot protection.
- **Prompt injection:** competitor page content is data. Wrap it in clear delimiters in prompts, tell the model it is untrusted, and never let it trigger tool calls or actions.
- **Uploads:** validate image MIME type and size; never trust the filename.
- **Ad accounts:** read-only. No writes to a live Meta ad account (see Flow 3).

---

## 11. How to work in this repo (for agents)

- **Read before writing.** Check the relevant service docstring and this file's flow section before implementing.
- **Stay in scope.** Implement the flow you were asked for. Note other issues instead of fixing them in the same change.
- **Match the layering** (routes → services → clients/utils). If you're tempted to call Meta from a route, stop.
- **Update docs when facts change.** If you confirm a model ID, endpoint, or env var, update `.env.example`, section 3, and section 9 in the same change.
- **Commits:** small, imperative subject (`Add sitemap index recursion`), body says why. Run `make check` first.
- **Ask, don't guess,** on anything that changes the demo story or the Meta tooling usage. Those are 50% of the score.
- **Local models (Qwen/Hermes):** if your context is small, read sections 2, 4 (the flow you're on), 6, and 7 at minimum.
- **Worktrees in `/tmp` lose files.** macOS runs `tmp_cleaner` every night at midnight and deletes files in `/tmp` that have not been modified for a few days. On Nov 21 it deleted 323 tracked files from Claude's worktree, including its `.git` link, and the `.git` links of 18 older worktrees (`git worktree list` marks them `prunable`). Commit and push before you stop; never leave a report uncommitted overnight. Put new worktrees under `/Users/nav/muse-worktrees/` when your sandbox allows it. To repair a damaged one: write `gitdir: /Users/nav/meta-smb-gtm/.git/worktrees/<name>` into its `.git` file, check `git status` shows only deletions (` D`), then `git restore .`. Do not run `git worktree prune`.
- **Vercel usage & browser testing guardrails (mandatory):**
  - **Local-only automated browser tests:** All Playwright / E2E / visual verification tests must start a local `127.0.0.1` server (`uvicorn`) and never target `*.vercel.app`.
  - **Mandatory remote tab cleanup:** Any agent that opens a `*.vercel.app` URL in headless Chrome or Playwright for manual smoke verification **must** close the tab/browser context (or navigate to `about:blank`) before ending its turn. Never leave background tabs open on live preview or production deployments.
  - **No network calls inside state-change listeners:** Event listeners on `muse:account-change`, `account-change`, or `muse:workspace-mode-change` must read `window.museAccount.getSnapshot()` (or await `window.museAccount.ready()` once on initial load) and must **never** call `window.museAccount.refresh()`. Calling `refresh()` inside a `muse:account-change` listener creates an infinite `/api/v1/account/me` loop.
  - **No unapproved deploys or Vercel mutations:** Never run `vercel deploy` or change Vercel project settings/env vars without Nav's explicit approval.
  - **Calls per page view are guarded:** every `/api/v1` call is one function run. `tests/test_api_calls_per_page_e2e.py` holds each page's load count (7 pages x signed out, own, sample) to a ceiling, forbids repeats, 20 s of idle calls and account-change chains. If a change needs more calls, raise the ceiling in that test and say why in your report.
  - **Identical GETs in flight are shared** by `account.js`'s fetch wrapper (key: account epoch and user, full URL, headers other than `Content-Type`). Nothing is cached after the response; do not add page-lifetime caches, polling or timers to cut calls.
  - **Public website scans are guarded:** `POST /ingest-storefront` and `POST /seller-memory/scan` need no sign-in (setup and the editors scan before an account exists). Both call `reserve_scan_crawls()` in `src/api/intel.py` with every address they would crawl and fetch through `scan_guard.crawl()` (`src/services/scan_guard.py`). `SCAN_CACHE_SECONDS` reuses a successful crawl of the same website (a bigger page cap answers a smaller one; failures are never cached); `SCANS_PER_VISITOR_PER_10_MIN` refuses a visitor over the cap with 429 and `Retry-After` before any crawl. Both are 0 (off) until Nav sets them, both are in memory per running instance, and a refused request still runs the function (a firewall rate limit is what stops requests before the function). A new crawl anywhere must go through the same two calls. Pages show the 429 detail as is and never record a refused first-visit scan as tried. Tests: `tests/test_scan_guard.py`.
  - **CDN caching only for responses that are the same for everyone:** `cache_for_everyone()` in `src/api/cache_policy.py` (`Vercel-CDN-Cache-Control` for 5 minutes; browsers get `public, max-age=0`; never put `stale-while-revalidate` in `Cache-Control`, a local browser then revalidates in the background and Playwright's `networkidle` never arrives). Only on routes that never read the account, cookies or a demo key and never set a cookie (the CDN cache key ignores cookies); add the route to `tests/test_shared_api_cache.py`. A seller's own data and rebuilds use `never_cache()`.

---

## 12. Current status & multi-agent coordination (updated 2026-11-16)

### UX-gap pass (2026-11-16, Claude, branch `claude/ux-gap-nov16`)
- Sections 2 and 5 above are hackathon-era. The app now has accounts, billing, seller memory and these pages: `/` (home loop), `/welcome` (onboarding), `/today` (daily desk), `/create` (full studio), `/first-ad` (guided ad preparation), `/digest`, `/progress`. `/creator` redirects to `/create`.
- `/first-ad` had no inbound link. It is now linked from the home nav, `/today`, the last step of `/create`, and `/progress`.
- Cross-page links that must keep the visitor in the same workspace (sample example vs. their own) use `data-mode-link="/path"`. `workspace-modes.js` rewrites their `href` on load and on every mode change. Use it for new cross-page links instead of hardcoding `?workspace=sample`.
- Any new header or nav item must be checked at 375px. A fourth link in the `/today` header overflows the page and fails `tests/test_signup_followup_e2e.py`.
- Product rules that still hold: Muse prepares and exports; the seller publishes. No "Launch campaign" success state, no projected ROAS, no sample timestamps moved to today without a recrawl, and no increase to free runs while abuse controls are unresolved.
- First visit to an editor on a device: `GET /api/v1/account/workspace` returns `listing_import.first_visit` (`listing_import_hint` in `src/api/accounts.py`), true when the account has a saved shop website. It is derived on every read and never stored, so it follows the seller to any device and covers accounts that finished setup earlier. `/today` then starts on the seller's first listing and `/create` lists their listings, each once per account on that device, without a click. Rules for anyone touching this:
  - Never scan a shop without that signal. A saved shop website in the document is not enough: browser tests that mock the workspace response omit the field, and an unmocked scan would reach the real site. A test that serves the real workspace route with a saved shop website will trigger the import; seed `muse.autoimport.tried.v1:<ownerId>` if the import is not its subject (see `tests/test_shop_image_suggestions_e2e.py`).
  - Each editor calls `museModes.finishAutoImport(ownerId, page)` once it has tried, including on failure. That is remembered on the device only (drafts are per device). It is not recorded when the editor could not try (busy, offline, sample workspace open, workspace or account switched mid-scan). Do not move this into the workspace document: every workspace write bumps the version, and seller memory opens a conflict dialog on a version it did not expect.
  - The scan is the public `/api/v1/ingest-storefront` crawl. It must never use a Muse run, and it must not lock the page while it runs.
  - `/today` replaces the item only while the draft is still the untouched placeholder (no photo, no edits). The photo is offered, never chosen for the seller.
- Dashboard before setup (Nav's decision, 2026-11-16): a signed-in seller who has not finished onboarding and opens `/` sees the sample shop as an explicit demo. `welcome.js` (`applyHomeModeState`) switches to the sample workspace and calls `museModes.setSetupPending(ownerId)`; the mode banner then moves directly under the page header and reads "Demo data … Finish setup", linking to `/welcome`. Rules:
  - Arriving from sign-in still goes to the wizard: the `/account` landing, an OAuth return, and a sign-in made on the home page itself.
  - Only a page that has read the account's workspace may call `setSetupPending`. Every other page asks through `museModes.checkSetupPending(ownerId)` (one workspace read per account per page load): `workspace-modes.js` calls it from `notify()` whenever the state is `account_sample`, and `today.js` / `creator.js` also call it in their sample branch. Pages that decide from their own workspace read opt out with `<html data-setup-check="page">` (`index.html`, `welcome.html`). The notice there reads "This page shows…" and keeps "Open my workspace", because those pages work before setup.
  - Do not render the seller's empty workspace on the dashboard before setup, and do not offer "Back to my workspace" there: there is nothing to go back to.
  - The demo dashboard shows `#setupHero` ("Finish setup to see your own shop here.") instead of the logged-out hero and its "no account needed" line (`syncSetupHero` in `welcome.js`).
  - In their own workspace, a seller who has not finished setup gets `#museSetupNotice` ("Setup not finished", "Finish setup") under the header on every page except home and the wizard. It is separate from `#museModeBanner`, which stays hidden in the own workspace. `/today` and `/create` (`<html data-setup-check="editor">`) report through `museModes.noteSetup(ownerId, workspace)` from the read they already make.
- Ad loop (Antigravity, `gemini/ad-loop-nov16`, report `docs/launch/ANTIGRAVITY_AD_LOOP_NOV16.md`): "No ad running yet? Prepare your first ad" links on home (`#loop-improve`, `#loop-iterate`, `#tab-bids`, signed-in Create and Improve stages), and the first-ad guide's last step points back to the bid advice CSV upload (`/#tab-bids`, opened by `openTabFromHash` in `index.html`). Tests: `tests/test_ad_loop_links.py`.
- Setup step 3 suggestions (Nav's decision, 2026-11-17): `wkDiscoverCompBtn` calls `/api/v1/research-targets?live=true` with the seller's own shop website (1 run); results are added unticked. Never fill suggestions from `/api/v1/research-example` (that is the saved nplusalpha.com example) or invented shops. Guests get a free-account prompt; `muse.signup_handoff.v1` (2 hours, written by `welcome.js` and `index.html`) lets the wizard adopt the guest's progress and added shops after sign-in.
- Home after setup: `#firstMoveCard` (`syncFirstMoveCard` in `welcome.js`) must be emptied, not only hidden, when it hides (privacy reset test). Seller rows in `#sellerList` carry `data-url`; never derive the shop to analyze from the row's first link (it is the Meta Ad Library link); `sellerKey` skips `.jr-meta-ad-link`. `POST /api/v1/analyze-competitors` refuses Facebook, Instagram and Meta Ad Library links with a plain 422 before any crawl (`is_social_link` in `src/api/intel.py`), and every `SitemapError` reaches the seller as one of two plain sentences in `src/api/main.py`, never robots.txt rules, addresses or resolver output (`tests/test_unreadable_site_errors.py`). Live analyses from home send `sellerContextForAnalysis()` (index.html): the seller's own shop from the workspace `onboarding`, and the sample artist's context only in the sample shop. `#competitorSnapshotsNote`, `#addCompetitorBtn` and `#addCompetitorCost` are worded by `refreshVisitorCopy()` in index.html only. Setup records `onboarding.business_type` (`products`, `services`, `both`; step 1 "What do you offer?", guessed by `guessBusinessType` in welcome.js, the seller's choice wins). A finished setup is edited at `/welcome?edit=1` ("Edit shop setup" in the account dialog): the wizard loads the saved answers and its last step posts `edit: true` to `/api/v1/onboarding/build`, which saves them and keeps `completed_at`; without `edit` a second build stays a no-op. The directive parser has a `leads` focus; keep `OWN_BY_FOCUS` and `SAMPLE_BY_FOCUS` in reco-actions.js in step with `FocusArea`.
- `today.js`: `buildPlan` returns early while the page is locked. After an import use `planAfterImport()`, which releases the lock and rebuilds only a missing plan, so a paid Muse plan is never overwritten. Before this fix "Find products" left "Your next three posts" empty.
- Business type (`onboarding.business_type`: `products`, `services`, `both` or null) now also shapes `/today` and the suggested moves. `today.js` keeps it in `ownBusinessType`; until the seller picks an item the product carries `placeholder: true` (label "<business> · choose an item / a service or offer"), `buildPlan` uses the local starter plan for it, and the server never gets the placeholder as a title. A services workspace skips the first-visit listing scan. `POST /api/v1/content-plan` and `POST /api/v1/seller-memory/recommend` take an optional `business_type`; `GET /api/v1/seller-memory` returns it. `business_type: null` (the sample artist, older clients) keeps every original wording and move; `_services_moves` in `src/services/seller_memory.py` replaces the shop moves for `services`.
- Competitor research (Antigravity, merged Nov 19): `classify_url_bucket` has `services` and `case_studies` buckets; `POST /api/v1/analyze-competitors` takes an optional `business_type` that picks the services or both prompts in `competitor_intel.py` (`null` keeps the original prompts exactly); home sends it from the own workspace only. In the own workspace home calls `GET /api/v1/competitors/ads` per watched shop (free, no run). Meta's Ad Library API returns ordinary ads only if they reached the EU (cited in `ANTIGRAVITY_COMPETITOR_RESEARCH_NOV19.md`), and hosted has no `META_ADS_ACCESS_TOKEN`, so the usual state is `no_token`. `formatAdStatusSummary` in index.html words every status for sellers and never shows the server's message; a seller row gets a status line only when Muse counted ads.
- `/create` per workspace (Antigravity, merged Nov 20): the sample artist's rules ("Etsy is closed", artwork notes, sample competitor brief) reach Muse only when `isSampleArtist()` (`!state.custom && state.workspace === 'sarabjit_singh'`). Own workspaces send factual `brand_notes` (business name, `onboarding.business_type`, goal, destination, generic safety rules) and offer `website`, `booking`, `etsy`, `shopify`, `other`; the sample keeps Pixels, Fine Art America, Saatchi Art, "Artist website" and "My shop / inquiry page". Old own-workspace drafts with `pixels`/`fineartamerica`/`saatchi` load as `other` with the link kept. Guarded by `tests/test_create_destinations_and_context_e2e.py`.
- `/today` brief and draft row (Claude, pass 14, Nov 20): `/today` builds a daily brief for the sample shop only. A seller's own workspace and signed-out visitors get a short card (no columns, no Re-check) whose links jump to the editor or open the sample brief. The focus card takes Accept/Dismiss/Archive/Adjust only while it holds a real idea (`#msBrief .ms-move[data-idea]`), re-keyed on every new idea. The draft row lives in the editor under "I posted this"; `settleDraftStatus()` in `today.js` sets its line and which buttons show. Guarded by `tests/test_today_brief_states_e2e.py`.
- Weekly time budget (Antigravity, merged Nov 20; Claude passes 15 and 16): the ranker marks `over_budget` when a move takes more minutes than the seller's `access.minutes_per_week`. Wherever the move's reason is shown it is labelled "Heads up", not "Why this fits" (`whyLabel()` in seller-memory.js, the `/create` guidance box through the handoff's `over_budget`, the digest fit note). Any new handoff must carry `over_budget` with `why_this_fits`; `tests/test_over_budget_handoff_e2e.py` covers home and `/create`.
- Ad account connections (Argon, merged Nov 19): spec and Nav decisions in `docs/launch/AD_NETWORKS_SPEC.md`. `src/clients/ad_networks/` is a read-only Meta client behind `AD_CONNECT_ENABLED` (default false). Phase 1a (merged Nov 20, `2a272dc`): `src/api/ad_accounts.py` mounts `/api/v1/ad-accounts/meta/*` only when the flag is on (404 otherwise); `src/services/ad_connections.py` encrypts tokens with `MultiFernet` (`AD_TOKEN_ENCRYPTION_KEY`) into `muse_private.ad_account_connections` through service_role RPCs (`supabase/migrations/ad_account_connections.sql`, not applied); OAuth state is HMAC-signed, cookie-matched, user-bound and 10 minutes long. Meta app: "Muse Growth Studio", App ID 1113987174851049, development mode, redirect URIs registered for production and the preview alias; never connect any other business portfolio on Nav's account. Follow-ups (merged Nov 20, `7a3681b`): `META_LOGIN_CONFIG_ID` switches the dialog to `config_id`; callback errors redirect to `/?ad_connect_error=<code>#tab-bids` (fixed code list), never JSON; the plain-wording filter in `#tab-bids` is for server messages only, never the seller's own account names. `ads_read` only. No write methods until Nav approves the safety model in the spec.
- Own workspace never shows the sample shop (Claude, pass 18, Nov 22): blocks that only make sense for the sample artist carry `data-sample-only`, and a rule at the top of `index.html`'s `<style>` hides them when `html[data-muse-mode="account_own"]`; `data-own-only` is the reverse. This covers the full workspace's demo note, the artist KPIs, Step 0 ingest, playbook, diagnostics, the artwork studio, the campaign pack, "Local tools" and, since Nov 24, "Ask Muse what to do next" (`#jrSteerResearch`: in an own workspace it only pointed back to `/today` and knew nothing about the seller's competitors or offer). Keep `#tab-intel`'s competitor brief visible: "Analyze competitor" renders there. Ad Library links and `/competitors/ads` queries go through `adLibraryQuery(name, url)` (`index.html`, mirrored in `welcome.js`): a name of up to two words, else the brand in the web address. The old n+α example competitors (clutch.co, upwork.com, toptal.com) get `#oldExampleCompetitorsNote` above `#sellerList`, never inside it (seller memory decorates rows by position). Its "Remove these examples" button calls `POST /api/v1/competitors/saved/remove` (`remove_saved_competitors` in `src/services/saved_competitors.py`: both lists and the watch addresses; saved briefs stay) and redraws the rows from the returned `onboarding`. Editing setup must never put older answers back: `welcome.js` (`withSavedContext`) loads each competitor's current note, role and Ad Library page from `preferences.competitor_entries` (plus competitors added only there) and the step 4 answers from the live preferences, and `_merged_preferences` in `src/api/onboarding.py` keeps every field setup doesn't manage (`keep_saved_context`: Ad Library page, saved analysis) on the kept competitors. Before Nov 28 a setup save dropped all of them. "What Muse remembers" opens with "From your setup" (`renderSetupFacts` in `seller-memory.js`). Guarded by `tests/test_any_business_home_e2e.py`.
- Own `/today` briefs read the account workspace once per load without shared caches or Muse calls, use the saved-context ranker and carry `over_budget` through the studio handoff. `muse-shell.js` is at `20261128-ag3` (Antigravity; before that `20261126-uxgap25`) (pass 19: home watchlist rows show the seller's own saved check; the unbuilt own brief says "Your brief", not "Your shop's brief"); `seller-memory.js` and `seller-memory.css` are at `20261126-uxgap26` (Claude: a saved analysis refreshes the competitor card's note; each card shows "Your note: …" with Edit, which opens the role menu and note box) (includes pass 18 and pasted YouTube video links + video move handoff).
- Legal links and shell wording (Antigravity, merged Nov 28): the sign-up dialog has Terms and Privacy links and the plans dialog has Terms, Privacy and Refunds; every page has the legal footer; logged results show channel names and singular or plural ("1 order"). `account.js` and `muse-shell.js` are at `20261128-ag3` (`analytics.js` at `20261128-ag4`) (pins: `tests/test_signup_followup_e2e.py`, `tests/test_state_aware_copy.py`). Part 3 (merged Nov 28, Nav's decisions): sign-up mode shows "By creating an account or continuing with Google, you agree to the Terms of Service and Privacy Policy, and confirm you're at least 16."; the plans dialog says plans renew until cancelled, where to cancel, and the 18+ and Terms/Refund Policy agreement; "Manage subscription" (account dialog, signed-in non-`trial` plans outside the sample shop) posts to `/api/v1/billing/portal` and follows the Stripe portal URL (409 "This account has no subscription yet."). Analytics: PostHog loads on every page with no banner; Europe time zones (`Europe/*` plus the listed Atlantic, Africa, Asia and Arctic zones) get `cookieless_mode: 'always'` with memory persistence and no person profiles; every `footer.site-footer` gets "Turn off analytics" / "Turn on analytics" (`muse.analytics.optout.v1` on the device; opted out, PostHog never loads); Do Not Track gets nothing. The legal pages load `analytics.js` with `data-analytics="switch-only"`: the footer switch works there but PostHog never loads and `/analytics/config` is never fetched; Do Not Track shows plain text "Analytics off (Do Not Track)" (Antigravity, merged Nov 29; `analytics.js` at `20261128-ag4`). Nav's steps: PostHog's cookieless setting, Stripe's live customer portal. Tests: `tests/test_legal_links_and_shell_e2e.py`, `tests/test_legal_accuracy.py`.
- Legal pages (Antigravity, merged Nov 28; Nav reads them before release): `privacy.html`, `terms.html` and `refunds.html` were checked claim by claim against the code (`docs/launch/ANTIGRAVITY_LEGAL_ACCURACY_NOV28.md`). `tests/test_legal_accuracy.py` fails when the code uses a processor the privacy page doesn't name: a new provider (or turning on `AD_CONNECT_ENABLED` or `WATCHLIST_AUTO_CHECK_ENABLED`) needs a policy update in the same change. Open for Nav: an analytics consent banner, a cancel button for the existing Stripe portal route, retention and a reliable deletion script, and a terms notice at sign-up.
- "Both" walkthrough (Antigravity, merged Nov 29): a seller with `business_type: "both"` gets products-and-services wording on `/today`, `/create`, `/first-ad` and `/digest` (`today.js`, `creator.js`, `first-ad.js` at `20261128-ag4`), and `rank_seller_recommendations` words its moves for `products` and `both` without artist terms ("the story behind …", "custom orders", "bookings or custom orders"); `business_type: null` (the sample) and `services` are unchanged. Guarded by `tests/test_both_walkthrough_e2e.py` and the products and services walkthrough tests.
- Services walkthrough (Antigravity, merged Nov 28): `/today`, `/create`, `/first-ad`, `/digest` and `/progress` word results, goals and destinations for a `services` business (products and the sample unchanged). `/progress` plan cost comes from `_get_account_plan_cost` in `src/api/outcomes.py`: a free account is stored as plan `trial` and costs $0 (Claude fixed this at merge; the branch keyed on `free`, which production never returns); Starter $12, Unlimited $29 (that price is not verified against Stripe; Growth falls to the $12 default). Server errors a seller can see are plain sentences (Codex, merged Nov 28, `tests/test_plain_server_errors.py`); `usage_meter._rpc` passes only reviewed database messages and maps the rest by `code`.
- Brand tone (Antigravity, merged Nov 28): setup offers `warm_story` "Warm & story-led" (default), `expert_clear`, `polished_premium`, `direct_offer`; old saves `collector_gallery` and `direct_gift` load as `polished_premium` and `direct_offer`. `src/services/brand_tone.py` is the one list (labels, one-line guides, `normalize_tone`, which ignores the voice profile's `casual`/`formal`/`neutral`); `creator.js` mirrors it and `tests/test_brand_tone.py` checks parity. Own workspaces only: `/today` sends `tone` to `POST /api/v1/content-plan` (the free starter plan's hooks and calls to action change, and paid runs get the guide line), `/create` adds `Tone: <label>. <guide>` to `brand_notes`. `business_type: null` (the sample) ignores it. Starter hooks never state what the seller didn't give (no "Available now", "Now open", "solves"; banned in the test).
- Own `/today` watchlist (Antigravity item 1, merged Nov 23; Claude chips): each watched site shows its saved digest check from `preferences.competitor_checks` (`_own_watch_items` in `src/services/daily_brief.py`): none saved "Not checked yet", `first_check` "First check", `changed` "Changed", `unchanged` "No change", `error` "Couldn't check". Never map an own check to `fresh` ("Fresh Muse brief" is the sample brief's chip). The overnight note says checks happen when the seller presses "Check now (free)" on the digest, plus "Last check: <date>". Guarded by `tests/test_own_sources.py` and `tests/test_today_own_brief_e2e.py`.
- YouTube videos (Antigravity, merged Nov 25; Argon started it): YouTube's robots.txt disallows `/feeds/videos.xml` for every crawler, and this app honors robots.txt, so never fetch YouTube feeds, channel pages or `/youtubei/`. The seller pastes up to 5 video links on their memory panel (`POST /api/v1/seller-memory/sources/youtube`), and Muse reads each title through YouTube's oEmbed endpoint (`src/services/youtube_videos.py`: robots checked first, host re-checked after redirects, no key, watch and thumbnail URLs rebuilt from the ID, never taken from the response). Saved videos live in `preferences.content_sources.youtube`. `rank_seller_recommendations` adds `move-share-video` for a seller with a `business_type` and saved videos (never the sample), using the newest video not dismissed. Dismissals match by exact title, `move-share-video:<id>` or the shell's `actionId`; `_js_action_id` mirrors `muse-shell.js` in UTF-16, and `tests/test_youtube_videos.py` checks parity by reading `actionId` from the shell (change both together). The move opens `/create` with the video title and watch URL under destination `other` ("Other link"); a handoff that sets a destination loads that destination's saved offer first, so the seller's website link survives. Copy never says Muse watches the channel or finds new videos.
- Own competitor checks (Antigravity, merged Nov 23; Claude fix `1d589f7`; weekly auto-check behind `WATCHLIST_AUTO_CHECK_ENABLED`): `POST /api/v1/competitors/check` (signed in and verified, `reserve_scan_crawls` + `scan_guard.crawl`, up to 6 competitors x 30 pages, 0 runs) saves one snapshot per watched site in `preferences.competitor_checks` when the flag is off, or in `muse_private.watchlist_checks` without bumping workspace version when the flag is on (`src/services/competitor_checks.py`, `src/services/watchlist_store.py`). A crawl that fills the 30-page window marks the check `partial`: it never reports removed pages and counts a page as new only when its sitemap date is on or after the last check ("new or updated"). Say "automatic" or "once a week" only when the server returns `auto_check.enabled`; with the flag off, nothing checks automatically and copy must never say it does. The weekly run (`GET /api/v1/watchlist/run`, daily cron at 13:00 UTC, merged Nov 25) needs `supabase/migrations/watchlist_checks.sql`, which is NOT applied: applying it, deploying, and setting `WATCHLIST_AUTO_CHECK_ENABLED=true` each need Nav's approval, in that order. Failure rules: an Auth lookup error or a failed table read saves nothing (the button answers 503); each site gets 20 s; sellers stop starting at 160 s so a worst-case seller ends by 280 s; leftover leases are claimed last; rows are trimmed under the SQL size caps. Guarded by `tests/test_own_competitor_checks.py`, `tests/test_auto_watchlist.py` and `tests/watchlist_sql.mjs` (local PGlite only).
- Changed scripts carry `?v=<date>-uxgapN` (`welcome.js` at `20261128-uxgap28` (Claude: pass 19 own home heading "Your week at …", a malformed field never leaves the sample shop showing; competitor rows link their exact Meta Ad Library page once the seller pastes it; Nov 28: one-click removal of the old example competitors, and setup edits keep what the home saved); `digest.js` at `20261128-ag1` (Antigravity, Nov 28: services title and topic; earlier: weekly auto-check UI behind `auto_check.enabled`; own cards show the linked Ad Library page, the saved note and "From your analysis"); `today.js`, `creator.js` and `first-ad.js` at `20261128-ag2` (Antigravity, Nov 28: products wording for a seller who isn't an artist, `tests/test_products_walkthrough_e2e.py`; services wording on `/today`, `/create` and `/first-ad`, `tests/test_services_walkthrough_e2e.py`; Nov 27 brand tone; Nov 26 no sample shop on own pages, `tests/test_own_pages_no_sample_e2e.py`); `reco-actions.js` at `20261121-uxgap19` (Claude, pass 17: wording for any business and the home contradictions; `20261121-uxgap18` was the refused-scan handling); `account.js` and `research.js` at `20261120-uxgap17` (Claude, pass 16b plain wording, on top of Codex's `/today` destinations); `digest-signup.js` at `20261122-ag1` (Antigravity, watchlist prefill); `workspace-modes.js` at `20261117-uxgap6`; `welcome.css` at `20261118-uxgap12`; `today.css` at `20261120-uxgap14`). `tests/test_ad_loop_links.py` pins the `welcome.js` and `first-ad.js` versions and `tests/test_create_any_business.py` pins `creator.js`; update them when you bump. Bump the version on every page that loads a script you change. `account.js` (and the `account.css` version) are pinned by `tests/test_signup_followup_e2e.py`; update the pin when you change them, and `tests/test_state_aware_copy.py` pins `reco-actions.js` and `muse-shell.js`.

### Post-hackathon resilience pass (2026-11-06, Claude)
- Synthesis Spark calls (competitor brief, seller audit, bid advice, creative brief, content
  plan) use `SYNTHESIS_OUTPUT_TOKENS=8192`; batch extraction keeps 4096. A truncated reply
  (`finish_reason=length`) retries once asking for a shorter answer instead of echoing it.
- `src/clients/meta.py` checks a call-level cache (endpoint + params hash) before every Muse
  request; routes also fall back to stale cache, then saved demo data, when Muse fails.
- Server-side credits: `src/services/credits.py`, `/api/v1/credits` (GET, `/spend`, `/add`).
- `/api/v1/monitor`, `/api/v1/weekly-digest`, and daily brief v2 (overnight changes, top 3
  actions, trends from the synthetic sample campaign, focus of the day).
- Known limit: on Vercel the cache, credit ledger and monitor log live in per-instance `/tmp`.

### Current status (Nov 4, afternoon)
- Commit c74374d on main, 181 tests pass, pushed to origin
- Nav deploying to Vercel via CLI (npx vercel --prod)
- README.md and DEMO_VIDEO_SCRIPT.md updated with honest claims
- /create flow has destination picker, series, IG/FB handoff
- /today daily post desk added (independent of /create)
- Media delivery fix committed (double path bug resolved)

### Active assignments
- Gemini (Antigravity): CSS polish on /create and /today — own only CSS files and minor HTML class tweaks
- Hermes: Record 3-min demo video per docs/DEMO_VIDEO_SCRIPT.md, DEMO_MODE=true always
- Claude: QA and coordination, all review packets complete
- Nav: Deploy to Vercel, rehearse, post video to X by 9 PM ET

### Rules (unchanged)
- No paid API calls without explicit Nav approval
- DEMO_MODE=true for all recording
- No secret changes, no license changes
- Check this file before starting work
