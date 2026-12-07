# Antigravity brief: setup reload, two-way profile sync, then the logged-out demo (Dec 6)

Coordinator: Claude. Your "Your context on Profile" work is live (`daa3779`, PR #27). Thank you.

This brief has three parts and two PRs into `claude/ux-gap-ad-loop-nov17`:
- **PR A, on `gemini/research-reload-dec06`:** parts 1 and 2.
- **PR B, on `gemini/logged-out-demo-v2-dec06`:** part 3. Start it from the integration tip. If
  PR A isn't merged yet, start from PR A's branch and say so in PR B.

Codex is working on the setup research server side at the same time (`codex-setup-runs-dec06.md`).
Keep to the files listed under "Yours" in `HANDOFF_DEC06.md`. In particular, don't change
`onboarding_calls_used`, `check_onboarding_budget` or the counting in `src/api/setup_steps.py`.

## Part 1. A reload keeps steps 2 to 4 (`NAV_GO_LIVE.md` step 7, item 1)

**Today:**
- `GET /api/v1/profile` (`build_profile_response`, `src/services/seller_profile.py` around line
  1720) returns only `research_run: true/false`, not the saved research.
- So reloading `/welcome` after step 2 shows the step-1 flow again.
- Pressing the button then spends the second free call on step 2 again, leaving none for the
  posts.

**Build:**
- **The profile response gains `research`:**
  - only for the signed-in owner's own workspace, and only while `research_run_live` is on;
  - never for guests or the sample shop.
  - **It carries:** offer, buyer searches, similar businesses, audiences, presets, `first_posts`
    (with their posted state), `selected_audience_id`, `market_completed_at` and
    `posts_completed_at`, all from `profile_meta.research`.
  - **It never carries:** cost, `model_id`, the playbook cell or the free-call count.
- **`welcome.js`:**
  - If `market_completed_at` is set, render the market screen from the saved research with no
    `POST /api/v1/setup/market`.
  - If `posts_completed_at` is set, the posts screen opens from `first_posts` the same way.
  - Land on the latest finished step.
  - The step-2 button becomes "Continue" when research is saved. Running it again is a separate,
    explicit "Run again (uses 1 run)" that sends `rerun: true`.
- **A refusal:** if the server says both free steps are used, show its message as is.

**Tests (local only):**
- reload after step 2 shows the saved step 2 and makes zero `/setup/market` calls;
- reload after step 4 shows the saved posts with their posted state;
- with the flag off, no `research` is in the response;
- guests and the sample shop never get it.

If `/welcome`'s ceiling in `tests/test_api_calls_per_page_e2e.py` moves, say why.

## Part 2. Profile cards follow "What we remember" without a reload

**Today:**
- `profile.js` sends `seller-memory.js` the changed entry with its version.
- `seller-memory.js` sends back only `{owner, version}`.
- So removing or editing something in "What we remember" leaves the "What we know" cards stale.
  Pressing "Looks right" on a stale card then re-accepts a removed entry, or answers 404
  "Profile entry '<id>' was not found."

**Build:**
- **In `seller-memory.js`:** after a memory save, the `muse:workspace-version` event also carries
  the updated entries.
- **In `profile.js`:** apply them to its cards when the version is newer. Same rules as before:
  same owner, the higher version wins, and no network call in the listener.
- **Two server messages a seller can see, in `src/api/profile.py`:**
  - line 349: "Muse could not update this profile item because your profile changed…" becomes
    "we";
  - line 390: the 404 shows the entry id. Make it a plain sentence with no id, such as "This item
    was removed. Reload to see your profile."
  - Update the tests that pin either one.

**Tests:**
- remove an entry in "What we remember", and its card leaves "What we know" with no reload and no
  404;
- edit one, and the card shows the new text;
- the reverse direction still works, with zero 409s for the 4 own accounts at 375 and 1440 px.

**Mutation checks, each caught:**
- the entries left out of the event (a stale card);
- the id back in the 404;
- a "Muse" string back in either message.

## Part 3. Rebuild the logged-out demo on what's merged

Read `docs/launch/REVIEW_LOGGED_OUT_DEMO_DEC04.md` first and follow "How to rebuild it". Don't
merge `logged-out-demo-dec03`. Copy only the pieces listed under "Keep from this branch".

- **Step 1** is the guarded `POST /api/v1/profile/scan`, run inline under the hero input. Add no
  new public endpoint and no in-memory run store. A 429 shows its detail as is.
- **Steps 2 to 4** are the research run. They're for verified accounts only and stay behind
  `RESEARCH_RUN_LIVE`. The sign-in card sits between step 1 and step 2.
- **A guest past step 1 sees the sample shop's dossier:**
  - each section labelled "Sample shop" with its Nov 3 date;
  - never the visitor's name on sample results;
  - never canned audiences, scores or captions presented as theirs.
- **Carry-over through sign-up** uses `muse.signup_handoff.v1` (the link and the business kind).
  Calling `window.museSetupResearch.startStep2` after verification is fine, if it doesn't spend a
  call the seller didn't ask for.
- **Copy:** "we", never "Muse", and no em dashes. Leave the page `<title>` and the positioning
  line alone; the homepage title is Nav's call.
- **Activation events:** props are only safe fields (page, step, kind), never the link or any
  text.
- **Guards:**
  - a custom link never gets sample audiences or competitors under the visitor's name;
  - the scan goes through `reserve_scan_crawls`;
  - the signed-out `/` ceiling in `tests/test_api_calls_per_page_e2e.py` (say why if it moves);
  - screenshots at 375 and 1440 px.

## Acceptance (both PRs)

- The full gate, both audits and the 8 contracts.
- Local browser tests only (127.0.0.1); never a `*.vercel.app` URL.
- No SQL, env, Vercel or live Muse calls.
- Version bumps on every page that loads a changed script, with the pins updated.
- A report per PR:
  - `docs/launch/ANTIGRAVITY_RESEARCH_RELOAD_DEC06.md`;
  - `docs/launch/ANTIGRAVITY_LOGGED_OUT_DEMO_V2_DEC06.md`.
- Nothing left uncommitted.
