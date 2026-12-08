# Antigravity brief: find the work on plain pages (Dec 8, second round)

Coordinator: Claude. Branch `gemini/plain-pages-dec08`.

**Start only from an integration tip that has your profile-quality work:**

```bash
git fetch origin
git merge-base --is-ancestor origin/gemini/profile-quality-dec08 origin/claude/ux-gap-ad-loop-nov17 && echo ready
```

If it doesn't print `ready`, Claude is still merging; tell Nav and wait. One PR into
`claude/ux-gap-ad-loop-nov17`. Local server only (127.0.0.1). No SQL, env, Vercel or live Muse
calls, and no third-party site text in the repo.

## Why

Your Dec 8 scorecard brought "wrong" to 0 on all six sites. Its "missing" rows are now the problem:

- **artofsarabjitsingh.com, the first creator in the 10-creator test (Nav's mom):** no artworks
  and no About story. It's static HTML gallery pages without `Product` or `Book` JSON-LD or price
  markup, so "What you sell" is empty. Without items, setup steps 2 to 4 and the first posts
  can't name a single piece of her work.
- **The author site:** no books without `Book` JSON-LD.
- **The maker sites:** listings outside the top 12 sitemap pages, or rendered by JS.
- **The coach site:** guessed as `art`, because product or collection URLs outweighed the service
  headings.

## Do

1. **Items from plain gallery and listing pages.**
   - **Where to look:** pages that show several works as image plus caption plus link (gallery
     grids, `figure`/`figcaption`, cards with an `alt` and a nearby heading), and `/books`,
     `/shop`, `/gallery`, `/portfolio`, `/collections` pages.
   - **What to take:** title, image, link and a price when one is printed next to it. Never
     invent a price.
   - **Skip:** navigation, logos, social icons and decorative images.
   - **Limits:** cap at about 12 items, and prefer distinct titles.
   - Items land in "What you sell" (or "Your books") as they do from JSON-LD today.
2. **About story on static sites.** When there's no `/about` page, use an "about", "bio",
   "artist statement" or "my story" section on the home page. Keep `_looks_like_byline` (Dec 7).
3. **Books without JSON-LD.** On author sites, read titles from book pages and from cover images
   with captions or headings, plus their retailer links (Amazon, Bookshop, Goodreads book pages,
   not `/quotes/`).
4. **Better coverage within the 12-page budget.** Pick which sitemap pages to read so gallery,
   books, shop and about pages come before blog archives and tag pages. Keep the page cap,
   robots.txt and the scan guard exactly as they are.
5. **Kind guess.** Service headings and a booking or consult call to action outweigh a few
   product or collection URLs, so the coach site reads as `services`. The guess and its evidence
   still show, and the seller's pick still wins.

## Scorecard again

Score the same six sites before and after:
- Nav's two by name (nplusalpha.com and artofsarabjitsingh.com);
- the other four described generically, as in your Dec 8 report.

The bar is artofsarabjitsingh.com showing real artworks with their images and links (and prices
only where the site prints them), plus an About story.

## Tests

- **Synthetic fixtures** in `tests/fixtures/profile_sites/`: a static gallery without schema, an
  author site without `Book` JSON-LD, and a coach site with stray collection URLs. Add tests in
  `tests/test_memory_profile.py` or `tests/test_profile_ingestion.py`.
- **Stay green:**
  - `tests/test_setup_v2_e2e.py`;
  - `tests/test_setup_smooth_e2e.py` (the "in one look" summary);
  - `tests/test_setup_loop_e2e.py`.
- **Never** a price that isn't printed on the page (assert it on the gallery fixture).

## Mutation checks (report each)

1. Drop gallery extraction: the gallery test fails.
2. Invent a price for an unpriced item: the no-invented-price test fails.
3. Read blog archives before gallery pages: the coverage test fails.
4. Let collection URLs outweigh service headings: the kind test fails.

## Yours

- `src/utils/sitemap.py` (page metadata, page selection);
- `src/services/seller_profile.py` (scan items, kind guess);
- `src/services/seller_memory.py` (scan entries only);
- fixtures and tests.

Don't edit Codex's files this round: `scripts/creator_test_report.py`, `scripts/release_check.py`,
`src/api/*.py` messages, `src/services/lifecycle_email.py`, `src/services/research_run.py`,
`src/services/usage_meter.py`, and the SQL.

## Report

`docs/launch/ANTIGRAVITY_PLAIN_PAGES_DEC08.md`:
- the scorecard before and after;
- a screenshot of artofsarabjitsingh.com's setup summary at 375 and 1440 px, before and after;
- the full gate, both audits, the 8 Node contracts and the 4 mutations.

Commit and push after each part, open the PR, leave nothing uncommitted.
