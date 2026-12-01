# Antigravity Report: Independent Author Walkthrough (Nov 30)

- **Branch:** `gemini/author-walkthrough-nov30` (from `origin/claude/ux-gap-ad-loop-nov17`)
- **Brief:** `docs/launch/antigravity-author-walkthrough-nov30.md`
- **Scope:** Author (`creator_kind: "books"`, `business_type: "products"`) walkthrough and fixes across `/today`, `/create`, `/first-ad`, `/digest`, `/progress`, sitemap bucketing, seller-memory moves/routes, and content-plan starter/prompt wording.

---

## Summary of Changes

1. **Book URL bucketing (`src/utils/sitemap.py`)**
   - Added `"books"`, `"book"`, and `"novels"` to the `"products"` first-segment set in `classify_url_bucket`.
   - Bucket type (`UrlBucket`) is unchanged so competitor analysis and setup's `guessBusinessType` treat book pages as products. Services, case studies, listings, collections, blogs, and pages buckets are untouched.
2. **Server `creator_kind` support (`src/models/content_plan.py`, `src/services/content_plan.py`, `src/services/seller_memory.py`, `src/api/seller_memory.py`)**
   - `ContentPlanRequest` accepts optional `creator_kind`. `_is_books(request)` is true only when `business_type is not None and creator_kind == "books"`. Sample shop (`business_type=None`) is unchanged.
   - `content_plan.py`: book-specific starter hooks across all four tones (`warm_story`, `expert_clear`, `polished_premium`, `direct_offer`), book CTAs and visual directions, `"1 copy sold"` / `"N copies sold"` and `"link clicks"` in `performance_insight`, and banned-claim guardrails in `SYSTEM_PROMPT`. Zero banned claims (`bestseller`, awards, star ratings, review counts, `#1`, `now available`, invented release dates).
   - `seller_memory.py`: `rank_seller_recommendations` accepts `creator_kind` (and `_extract_profile_parts` propagates workspace `onboarding.creator_kind` so callers like `daily_brief.py` also render book moves without editing out-of-scope files). Moves keep the **exact same move IDs, `estimated_minutes`, `category`, `base_score`, `over_budget` ("Heads up"), and ranking** as `products`, with author wording:
     - `"Share a short excerpt you choose from <book>"` (`move-similar-audience`)
     - `"The story behind <book>"` (`move-inspiration-story`)
     - `"Ask readers who finished <book> for an honest review"` (`move-commission-invite`)
     - Plus book-worded `move-price-positioning` and `move-catalog-refresh`. Muse never invents excerpts, reviews, or reader quotes.
   - `GET /api/v1/seller-memory` returns `creator_kind`; `POST /api/v1/seller-memory/recommend` accepts optional `creator_kind` and resolves it from the signed-in account's `onboarding.creator_kind` when omitted.
3. **Frontend pages (`today.js`, `creator.js`, `first-ad.js`, `digest.js`, `progress.html`)**
   - All five pages read `onboarding.creator_kind` (only `"books"` changes wording; `null`, `"art"`, `"services"`, `"mix"`, and sample mode stay untouched).
   - **`/today` (`today.js`):** first-visit import picks the first `/books/` page; uses `"choose a book"`, `"Change book"`, `"Find books"`, `"A book by <name>"`, `"Book page"`, `"Bookstore link (Amazon, Bookshop.org…)"`, `"copies sold"` / `"1 copy sold"`, and passes `creator_kind` to `POST /api/v1/content-plan`.
   - **`/create` (`creator.js`):** step 1 asks `"What book are you promoting?"`; uses `"Find books"`, `"Book page"`, `"Bookstore link (Amazon, Bookshop.org…)"`; adds `"Business: independent author."` to `brand_notes` next to `"Offers: Products."`.
   - **`/first-ad` (`first-ad.js`, `first-ad.html`):** loads `creator_kind` from `/api/v1/seller-memory` even when a local draft exists; uses book wording across all four steps and labels `other` destination `"Bookstore link (Amazon, Bookshop.org…)"` (same underlying `"other"` value).
   - **`/digest` (`digest.js`):** labels new/removed book pages as `"New and removed book pages"` and removes `"product"`, `"shop"`, `"artwork"`, and `"orders"` copy for authors.
   - **`/progress` (`progress.html`):** shares `workspace-modes.js`'s in-flight `GET /api/v1/account/workspace` (keeping `/progress` at 5 API calls, within its ceiling of 5, with no `data-setup-check` attribute); displays `"1 copy sold"` / `"N copies sold"` and modal label `"Copies sold"` while keeping the stored `orders` field unchanged.

---

## Findings Table (Author Walkthrough at 375 px and 1440 px)

| Surface | Before | After | File(s) |
| --- | --- | --- | --- |
| Sitemap bucketing | `/books/<slug>`, `/book/<slug>`, `/novels/<slug>` classified as `other`, so first-visit import found zero books | Classified as `products` (same `UrlBucket` union; existing buckets unchanged) | `src/utils/sitemap.py` |
| `/today` (Create) | Showed `"choose an item"`, `"Change item"`, `"Find products"`, `"Product page"`, `"orders"` | Auto-imports first book; shows `"Change book"`, `"Find books"`, `"Book page"`, `"Bookstore link (Amazon, Bookshop.org…)"`, `"copies sold"` | `src/api/static/today.js`, `today.html` |
| `/create` (Custom post) | Asked `"What product are you promoting?"`, `"Find products"`, no author fact in `brand_notes` | Asks `"What book are you promoting?"`, `"Find books"`, `"Book page"`, `"Bookstore link (Amazon, Bookshop.org…)"`, adds `"Business: independent author."` to `brand_notes` | `src/api/static/creator.js`, `creator.html` |
| `/first-ad` | Referred to `"your product"`, `"shop"`, `"orders"`, `"Other website"` | Refers to `"your book"`, `"author website"`, `"copies sold"`, `"Bookstore link (Amazon, Bookshop.org…)"` (stored value still `"other"`) | `src/api/static/first-ad.js`, `first-ad.html` |
| `/digest` | Showed `"New and removed products"`, shop wording | Shows `"New and removed book pages"` and author-safe copy | `src/api/static/digest.js`, `digest.html` |
| `/progress` | Logged results displayed `"1 order"` / `"N orders"` and modal asked `"Orders"` | Displays `"1 copy sold"` / `"N copies sold"` and modal asks `"Copies sold"` (stored field `orders` unchanged; 5 API calls total) | `src/api/static/progress.html` |
| Moves ranker | Used shop moves (`"Invite custom orders"`, `"ready-to-gift angle"`) | Book moves with identical move IDs, minutes, category, and ranking (`"Share a short excerpt you choose from ..."`, `"The story behind ..."`, `"Ask readers who finished ... for an honest review"`) | `src/services/seller_memory.py`, `src/api/seller_memory.py` |
| Content plan starter | Generic product hooks and `"sales"`/`"shop clicks"` | Book starter hooks (title, description, reader question), zero banned claims, `"copies sold"` / `"link clicks"` | `src/models/content_plan.py`, `src/services/content_plan.py` |

---

## Screenshots (375 px Phone)

### `/today` (Create) for Independent Author
![Author /today at 375px](screenshots/author-walkthrough-nov30/today-375.png)

### `/create` (Custom post) for Independent Author
![Author /create at 375px](screenshots/author-walkthrough-nov30/create-375.png)

---

## Strings for Claude (Out-of-Scope Files)

Per the brief, `welcome.js`, `index.html`, and `muse-shell.js` were not edited. Here are the exact strings needed for `creator_kind === "books"` (when `business_type !== null` and not in sample mode):

### 1. `src/api/static/welcome.js` (Home "This week's plan" card & workspace badges)
Note: The **Move** row on Home's "This week's plan" card already receives book-worded moves automatically from `POST /api/v1/seller-memory/recommend` because the server reads `onboarding.creator_kind` from the signed-in workspace.
- **Line 1632 (`kickerEl`):** currently `'Your shop'` -> for `creator_kind === 'books'`, use `'Your books'` (or `'Your author workspace'`).
- **Line 2137 (`badge.textContent`):** currently `'Your shop'` -> for `creator_kind === 'books'`, use `'Your books'`.
- **Line 2302 (`syncFirstMoveCard` Result row):**
  - Current: `` `${newest.orders} ${Number(newest.orders) === 1 ? 'order' : 'orders'}` ``
  - For `onboarding?.creator_kind === 'books'`: `` `${newest.orders} ${Number(newest.orders) === 1 ? 'copy sold' : 'copies sold'}` ``
- **Any Home action/CTA copy on "This week's plan"** referencing `"shop"` or `"item"`: keep `"Open Create"` / `"Change setup"` neutral, or use `"book"` when naming the promoted item.

### 2. `src/api/static/muse-shell.js` (Daily Growth Brief logged results on `/today`)
- **Line 1223 (`#msBrief .ms-trend`):**
  - Current: `` const ordersText = ordersNum === 1 ? '1 order' : `${ordersNum} orders`; ``
  - For `creator_kind === 'books'`: `` const ordersText = ordersNum === 1 ? '1 copy sold' : `${ordersNum} copies sold`; ``
  - Note: `#msBrief` moves already use book wording via `seller_memory.py`, so only the logged-outcome unit string in `muse-shell.js` still prints `"order"` / `"orders"` when an author has logged outcomes.

### 3. Optional server pass-through (`src/services/daily_brief.py:250`, `src/services/digest_preview.py:553`)
- Both already receive book moves automatically because `_extract_profile_parts` in `src/services/seller_memory.py` attaches `onboarding.creator_kind` to `pref`. Claude can optionally pass `creator_kind=onboarding.get("creator_kind")` explicitly in a future cleanup.

---

## Script Versions Updated

All bumped to `20261201-ag1`:
- `src/api/static/today.html` -> `today.js?v=20261201-ag1`
- `src/api/static/creator.html` -> `creator.js?v=20261201-ag1`
- `src/api/static/first-ad.html` -> `first-ad.js?v=20261201-ag1`
- `src/api/static/digest.html` -> `digest.js?v=20261201-ag1`
- Matching version pins updated in `tests/test_ad_loop_links.py`, `tests/test_both_walkthrough_e2e.py`, `tests/test_create_any_business.py`, `tests/test_one_shell_e2e.py`, `tests/test_own_competitor_checks.py`, `tests/test_products_walkthrough_e2e.py`, and `tests/test_author_walkthrough_e2e.py`.

---

## Mutation Checks (All 4 Failed as Expected, Then Restored)

1. **Remove `"books"` from the products segments in `src/utils/sitemap.py`**
   - Command: temporarily removed `"books"` from `classify_url_bucket` and ran `.venv/bin/pytest tests/test_author_walkthrough_e2e.py -k test_sitemap_book_buckets`
   - Result: **FAILED** (`AssertionError: assert 'other' == 'products'` for `https://author.example/books/the-quiet-year`). Restored and re-passed.
2. **Show `"Change item"` for an author in `src/api/static/today.js`**
   - Command: temporarily changed `isBooks() ? 'Change book' : ...` to return `'Change item'` and ran `.venv/bin/pytest tests/test_author_walkthrough_e2e.py -k test_author_walkthrough_browser_e2e`
   - Result: **FAILED** (`AssertionError: Expected 'Change book' at 375px, got 'Change item'`). Restored and re-passed.
3. **Let the starter hook say `"bestseller"` in `src/services/content_plan.py`**
   - Command: temporarily inserted `"bestseller"` into a books starter hook in `_tone_hooks` and ran `.venv/bin/pytest tests/test_author_walkthrough_e2e.py -k test_content_plan_books_starter_hooks`
   - Result: **FAILED** (`AssertionError: ... matched banned claim \bbest[\s-]?sellers?\b`). Restored and re-passed.
4. **Give an author a different move ID than the same products move in `src/services/seller_memory.py`**
   - Command: temporarily changed `move-similar-audience` to `move-book-excerpt` for books and ran `.venv/bin/pytest tests/test_author_walkthrough_e2e.py -k test_seller_memory_books_moves`
   - Result: **FAILED** (`AssertionError: assert [r["id"] for r in books["recommendations"]] == [r["id"] for r in prod["recommendations"]]`). Restored and re-passed.

---

## Verification Gate Results

- **Full gate (`BILLING_PGLITE_DIR=... NO_PROXY=127.0.0.1,localhost make check`):**
  - `ruff check .`: All checks passed
  - `ruff format --check .`: 432 files already formatted
  - `pytest`: **1,185 passed, 0 failed** (including `tests/test_author_walkthrough_e2e.py` 7/7, `tests/test_seller_memory_e2e.py`, and `tests/test_state_aware_copy.py`)
- **Launch account audit (`tests/launch_account_audit.py`):** **27 passed, 0 failed**.
- **Launch browser audit (`tests/launch_browser_audit.py`):** **20 passed, 0 failed**.
- **Node `.cjs` contracts (10/10 passed):**
  - `tests/account_ui_contract.cjs`
  - `tests/creator_artist_feedback.cjs`
  - `tests/creator_import_sprint.cjs`
  - `tests/creator_journey_smoke.cjs`
  - `tests/creator_studio_contract.cjs src/api/static/creator.js`
  - `tests/editor_drafts_contract.cjs`
  - `tests/muse_shell_resilience.cjs`
  - `tests/shared_get_contract.cjs`
  - `tests/today_studio_contract.cjs`
  - `tests/ui_polish_contract.cjs`
- **Targeted regression checks:** `test_api_calls_per_page_e2e.py`, `test_setup_demo_state_e2e.py`, `test_products_walkthrough_e2e.py`, `test_services_walkthrough_e2e.py`, `test_both_walkthrough_e2e.py`, and `test_author_walkthrough_e2e.py` all passed (API call ceilings unchanged; `/progress` at 5 calls).
