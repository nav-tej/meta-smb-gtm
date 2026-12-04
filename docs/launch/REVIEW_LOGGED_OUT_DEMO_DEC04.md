# Review: the logged-out demo branch (Dec 4, Claude)

Branch `logged-out-demo-dec03` (`6c24ed5`, Antigravity), built from `LOGGED_OUT_DEMO_DEC03.md`.
No PR was opened. **Not merged.** The direction in the spec is right: one link in, a run you
watch, a dossier, then the sign-up offer at the moment of value. This build fakes the parts that
are meant to be about the visitor's own business, and its public endpoint skips the scan guards.

## What blocks a merge

1. **Custom shops get canned results.** A visitor who pastes their own link gets the same three
   audiences for every business ("Thoughtful gift buyers 4.5/5, Best fit", then collectors and
   community). The scores are fixed numbers labelled `[estimate]`, but nothing is estimated.
   - A consulting site such as nplusalpha.com would be told its best buyers are gift shoppers.
   - The captions say things the visitor never said: "Every piece is reviewed and packed by the
     maker".
   - This breaks "never invent metrics" and plan v2's honest inputs.
2. **"Finds who else sells it" isn't true.** Every competitor, price gap and ranked move comes
   from the sample artist's Nov 3 snapshots. A custom shop's second move cites the sample
   artist's price gap: "leading with an approachable entry price unlocked gift buyers".
3. **The public scan skips the guards.** `POST /api/v1/setup/runs` needs no sign-in and calls
   `scan_site_for_profile` directly. It never goes through `reserve_scan_crawls()` or
   `scan_guard`, which AGENTS.md requires for every public crawl, so the per-visitor cap and
   the crawl cache don't apply.
4. **The run lives in one server's memory.**
   - `setup_runs.py` keeps runs in an in-process `OrderedDict`.
   - On Vercel, `GET /api/v1/setup/runs/{id}` can reach another instance and get 404.
   - Nothing survives sign-up, which the spec's carry-over needs.
5. **Copy:**
   - the hero says "Muse reads what you sell" (seller copy says "we");
   - templated hooks contain em dashes ("Made to gift, made to keep — …").
6. **Stale base.** Built on `0c02536`, before:
   - the business-type guess (`b0623ee`);
   - the email code (`5beca01`);
   - the research run (merged Dec 4).

   `index.html`, `welcome.js` and `welcome.css` would conflict.

## How to rebuild it on what's merged now

- **Step 1 is already real and free.** Use the guarded `/api/v1/profile/scan` (name, what you
  sell, photos, the "We think you offer …" guess with its reason). Run it inline under the hero
  input.
- **Steps 2 to 4 are the research run** (`/api/v1/setup/market`, `/api/v1/setup/posts`): real
  similar businesses checked by a free crawl, cited audiences, three drafts. These calls are paid,
  so they need a verified account and stay behind `RESEARCH_RUN_LIVE`.
  - The sign-in card sits between step 1 and step 2, as in `SETUP_RESEARCH_RUN_DEC03.md`.
- **For a guest, past step 1, show the sample shop's dossier.**
  - Label it "Sample shop" on each section, with its Nov 3 date.
  - Never put the visitor's name on sample results.
- **Carry-over through sign-up:**
  - The durable run record (`setup_runs` in Supabase) is Claude's next task, with the email code.
  - It needs Nav's OK for the SQL.
  - Until then, `muse.signup_handoff.v1` carries the link and kind.
- **Keep from this branch:**
  - the hero layout and the "No account. No card. Nothing is posted for you." promise (with "we");
  - the shop-type chips;
  - the format picker;
  - "every number carries Sample, Estimate or Live";
  - the 4 activation events.
