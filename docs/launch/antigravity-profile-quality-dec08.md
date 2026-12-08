# Antigravity brief: a profile that reads right (Dec 8)

Coordinator: Claude. Branch `gemini/profile-quality-dec08`.

**Start only from an integration tip that already has your Dec 7 work.** Check:

```bash
git fetch origin
git merge-base --is-ancestor origin/gemini/page-copy-dec07 origin/claude/ux-gap-ad-loop-nov17 && echo ready
```

If it doesn't print `ready`, Claude is still merging; tell Nav and wait. One PR into
`claude/ux-gap-ad-loop-nov17`. Local server only (127.0.0.1). No SQL, env, Vercel or live Muse
calls.

## Why

Plan v2's 10-creator test asks each creator "Is this right about you?" right after setup. Setup
now opens with "<business> in one look" (PR #31), so whatever the free scan gets wrong is the first
thing a creator sees.

On nplusalpha.com (Nav's own site), Claude found four problems on Dec 7:

1. **Article titles shown as results.**
   - "Five systems behind 5× ARR growth…", "How HeyGen scaled from $20M to $100M ARR…" and
     "Building Revenue Engines from $1M to $200M+" are blog post titles.
   - `services_signals()` in `src/services/seller_profile.py` takes any heading with a number and
     a result word as a result (`_RESULT_NUMBER_RE` + `_RESULT_WORD_RE`).
   - `_services_signal_entries()` in `seller_memory.py` then saves them as `proof.result.N`, and the
     "What people say" card shows them beside real client quotes.
2. **A handle with no platform.**
   - "Where you sell and post" shows "navtejs".
   - It's a LinkedIn profile, but the `channels.<platform>` entry's value is the handle alone.
3. **"Contact" is not a policy.**
   - `_POLICY_PATTERNS` in `src/utils/sitemap.py` treats contact and booking links as policies.
   - So the "Policies" card lists "Contact".
4. **The goal banner reads oddly.** It says "(we saw service page: fractional vp marketing +
   revops)", because `renderGoalBanner` in `welcome.js` lowercases the evidence label.

## 1. Score real sites before changing anything

Run the free scan through your local server (`POST /api/v1/profile/scan`, the product's own
guarded path; it honours robots.txt) on:
- **Nav's two sites:** `nplusalpha.com` and `artofsarabjitsingh.com`;
- **up to 4 other public creator sites:** an independent author, a ceramicist or maker, a coach,
  and a newsletter or YouTube creator.

**The scorecard.** For each site, mark every card entry:
- right;
- wrong;
- noise (true but useless);
- missing (on the site, but we didn't find it).

**This repo is public:**
- don't commit third-party text, names or screenshots;
- describe their findings generically ("an article title shown as a result");
- reproduce each pattern with a small synthetic fixture under `tests/fixtures/profile_sites/`.

Nav's two sites may be quoted.

## 2. Fix what the scorecard finds, starting with the four above

- **Results come from results, not articles.**
  - A heading counts as a result only when it sits on a case study, results or testimonials page
    (`case_studies` bucket, or the page's own heading says so), or names a client outcome
    ("helped X go from…").
  - Article and blog titles, plus listing pages that link to articles, become a separate
    "Articles you wrote" list. They're useful later as post ideas, but they're not proof.
  - Keep `proof.result.N` for real results.
- **Every channel names its platform:** "LinkedIn · navtejs", "Instagram · @studio". Fix it
  where the entry is built, so `/welcome`, `/profile` and the setup summary all agree.
- **Policies are policies:** shipping, returns, FAQ and custom orders.
  - Contact and booking links go to the main offer or a "How people reach you" line, not
    "Policies".
  - An empty "Policies" card stays hidden.
- **The goal banner keeps the page's own words:** "Looks like you want more client inquiries
  (your services page: "Fractional VP Marketing + RevOps")". Don't lowercase it or show it as a
  slug.
- Anything else the scorecard ranks as "wrong" on 2 or more sites.

## Tests

- **Each fix:** a synthetic fixture plus a test in `tests/test_profile_ingestion.py` or
  `tests/test_memory_profile.py`.
- **`tests/test_setup_v2_e2e.py` (consultant fixture):**
  - an article title never appears in "What people say";
  - the channel row names its platform;
  - "Policies" doesn't list Contact.
- **`tests/test_setup_smooth_e2e.py` stays green:** the summary still opens with "in one look".

## Mutation checks (report each)

1. Count article headings as results again: the results test fails.
2. Drop the platform from channel values: the channel test fails.
3. Put "contact" back in `_POLICY_PATTERNS`: the policies test fails.
4. Lowercase the goal evidence again: the banner test fails.

## Yours

- `src/services/seller_profile.py`: `services_signals`, goal inference and the profile cards;
- `src/services/seller_memory.py`: scan entries only (`_services_signal_entries`,
  `extract_scan_proposals`);
- `src/utils/sitemap.py`: headings, links, policies;
- `src/api/static/welcome.js` (the goal banner) and `profile.js` (if the cards need it);
- fixtures and tests.

Codex is still finishing `research_run.py`, `usage_meter.py`, the SQL, the email modules and
`vercel.json`. Don't edit those. Codex skips `seller_memory.py` this round, so also apply the copy
audit's two `seller_memory.py` rows (498 and 726).

## Report

`docs/launch/ANTIGRAVITY_PROFILE_QUALITY_DEC08.md`:
- the scorecard before and after for each site (named only for Nav's two);
- screenshots of nplusalpha.com's setup summary at 375 and 1440 px, before and after;
- the full gate, both audits, the 8 Node contracts and the 4 mutations.

Commit and push after each part. Leave nothing uncommitted.
