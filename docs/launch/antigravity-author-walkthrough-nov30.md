# Antigravity brief: the independent author walkthrough (Nov 30)

Coordinator: Claude. Do this after `antigravity-claude-files-a11y-nov30.md`.

Read first:
- AGENTS.md section 12: business type, the services and "both" walkthroughs, brand tone, `/today`;
- your own `ANTIGRAVITY_SERVICES_WALKTHROUGH_NOV28.md` and `ANTIGRAVITY_BOTH_WALKTHROUGH_NOV28.md`
  (this is the same pattern for a fourth kind of seller);
- `docs/launch/DESIGN_CRITIQUE_NOV30.md`.

## Why

Nav's three reference sellers are an artist's shop, a consultant and an independent book author.
Setup now asks "What do you make?" and stores `onboarding.creator_kind` (`art`, `books`,
`services`, `mix`). For `books` it sets `business_type: "products"`, so an author gets product
wording everywhere:
- "choose an item", "Find products", "Product from <name>";
- shop moves, and results counted as orders.

Worse, the first visit to the post editor finds nothing to start from. `classify_url_bucket`
(`src/utils/sitemap.py`) puts `/books/<title>` in `other`, not `products`, so an author's own
book pages never become listings.

## Branch

`gemini/author-walkthrough-nov30` from `origin/claude/ux-gap-ad-loop-nov17` at its tip. That tip
includes your one-editor merge (`/today` is Create, `/create` is Custom post) and Codex's YouTube
purge.

## Build

1. **Book pages are the author's listings.**
   - In `classify_url_bucket`, a first path segment of `books`, `book` or `novels` is `products`.
   - The bucket type does not change. Competitor analysis and setup's `guessBusinessType` see
     book pages as the products they are.
   - Check that no existing bucket test changes meaning: the services and case-study buckets
     stay as they are.
2. **Read `creator_kind`** from the workspace `onboarding` wherever the page already reads
   `business_type`:
   - pages: `/today`, `/create`, `/first-ad`, `/digest`, `/progress`;
   - server: `POST /api/v1/content-plan` and `POST /api/v1/seller-memory/recommend` take an
     optional `creator_kind`, and `GET /api/v1/seller-memory` returns it.
   - Only `books` changes anything. `null`, `art`, `services` and `mix` keep today's wording
     exactly, and the sample shop never reads it.
3. **Book wording (`creator_kind: "books"` only):**
   - "book" for the item: "choose a book", "Change book", "Find books", "A book by <name>",
     "Book page" for the destination link;
   - the `other` destination reads "Bookstore link (Amazon, Bookshop.org…)". No new destination
     values: links, saved offers and older drafts keep working;
   - results: "copies sold" where products say orders. The stored field is unchanged, and
     singular or plural still holds ("1 copy sold");
   - starter hooks (`content_plan.py`) for a book: the title, the author's own description, a
     reader question. Never "bestseller", awards, star ratings, review counts, "#1", "now
     available" or a release date the page doesn't give. Ban these in the test, as the
     brand-tone test does.
   - `/create` brand notes add the fact "Business: independent author" next to the business
     type.
4. **Moves for authors** (`rank_seller_recommendations`, `src/services/seller_memory.py`).
   - Same move ids, minutes and ranking as products; wording only, like the "both" walkthrough.
     Dismissals keep matching.
   - Words to use: "Share a short excerpt you choose from <book>", "The story behind <book>",
     "Ask readers who finished <book> for an honest review".
   - Muse never writes an excerpt, review or reader quote as if it came from the book or a
     reader. The seller pastes or picks those.
   - `over_budget` still says "Heads up".
5. **Home "This week's plan" card** (`welcome.js`, Claude's file): don't edit it. List in your
   report the strings the card would need for books; Claude adds them.

## Rules

- **Calls per page:** `tests/test_api_calls_per_page_e2e.py` ceilings do not go up.
- **First-visit import:** the rules in AGENTS.md section 12 hold; only the bucketing changes.
- **Never invented:** no metrics, reviews, ratings, rankings or sales figures, and sample data
  timestamps stay truthful.
- **Scope:** edit only `today.js`, `creator.js`, `first-ad.js`, `digest.js`, `progress.html`,
  `src/utils/sitemap.py`, `src/services/seller_memory.py`, `src/services/content_plan.py`,
  `src/api/content_plan.py`, `src/api/seller_memory.py`, their CSS, version pins and your tests.
  Ask Claude before touching `welcome.js`, `index.html` or `muse-shell.js`.

## Tests

- **Browser walkthrough:** add `tests/test_author_walkthrough_e2e.py` at 375 px and 1440 px with
  an author workspace (`creator_kind: "books"`, a website with three `/books/` pages, served
  locally). Check:
  - `/today` starts on the first book from the first-visit import;
  - the item line says "Change book";
  - `/create` step 1 says "What book are you promoting?" or similar;
  - `/progress` says "copies sold";
  - no "product", "shop", "artwork" or "orders" on any of the five pages;
  - none of the banned claims.
- **Server tests:**
  - the ranker words books moves and keeps the same ids;
  - content-plan starter hooks for books carry no banned claims;
  - `classify_url_bucket("https://author.example/books/the-quiet-year") == "products"`.
- **Unchanged:** the products, services, "both" and sample walkthrough tests pass unchanged.

## Mutation checks (each must fail, then restore)

1. Remove `books` from the products segments.
2. Show "Change item" for an author.
3. Let the starter hook say "bestseller".
4. Give an author a different move id than the same products move.

## Report

- Write it to `docs/launch/ANTIGRAVITY_AUTHOR_WALKTHROUGH_NOV30.md`: screenshots at 375 px of
  `/today` and `/create` for the author, and the home card strings for Claude.
- **Before you report:** run the full gate (`BILLING_PGLITE_DIR` set), both audits, all 8 Node
  contracts and the four mutations.
- **Local only:** browser tests on `127.0.0.1` only; no deploys, settings or paid calls.
- **Commits:** commit and push after each checkpoint, and never leave work uncommitted when you
  report done. Never push to the integration branch or `main`.
