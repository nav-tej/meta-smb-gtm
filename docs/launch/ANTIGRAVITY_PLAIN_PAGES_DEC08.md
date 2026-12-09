# Antigravity Report: Plain Static Pages, Books Without Schema & 12-Page Coverage (Dec 8, round 2)

Branch: `gemini/plain-pages-dec08` (from `origin/claude/ux-gap-ad-loop-nov17` at `a15af5a`, after confirming `origin/gemini/profile-quality-dec08` is an ancestor)
Target PR: into `claude/ux-gap-ad-loop-nov17`
Brief: `docs/launch/antigravity-plain-pages-dec08.md`

---

## 1. Real-site scorecard (before and after)

All 6 sites were scanned through the local server's guarded endpoint (`POST /api/v1/profile/scan` on `127.0.0.1`, honouring `robots.txt` and SSRF limits, with zero live Muse calls). Only Nav's two sites (`nplusalpha.com` and `artofsarabjitsingh.com`) are named or quoted; the four third-party public creator sites are described generically with zero third-party names, URLs, or page text in the repository, and their patterns are reproduced via synthetic fixtures under `tests/fixtures/profile_sites/`.

### Site 1: `nplusalpha.com` (Nav's consulting site)

| Area | Before | After |
|---|---|---|
| **Right** | `services` kind, 3 services (`Fractional VP Marketing + RevOps`, `System build`, `Advisory`), main offer (`Book a GTM audit`), audience guess, clean About story, 2 real client quotes, 6 blog articles, `LinkedIn · navtejs`, Contact under **How people reach you**, empty **Policies** hidden. | All right items preserved (`services` kind, 3 services, main offer, About, `LinkedIn · navtejs`, Contact, empty **Policies** hidden) plus prioritized 12-page coverage also reaches `/case-studies/heygen` and captures a **3rd real client quote** (`proof=3`, `articles=4`). |
| **Wrong** | 0 | **0** |
| **Noise** | 0 | **0** |
| **Missing** | Deeper individual case-study pages beyond the 12-page cap. | `/case-studies/heygen` now included inside the 12-page budget; remaining case studies stay beyond the 12-page cap. |

### Site 2: `artofsarabjitsingh.com` (Nav's mom's art site)

| Area | Before | After |
|---|---|---|
| **Right** | Business name (`ART OF SARABJIT SINGH`), `Instagram · @artofsarabjitsingh`, Contact under **How people reach you**, empty **Policies** hidden. | **`kind=art`** (`We think you offer products. Your site lists items like “Maharaja Ranjit Singh acrylic on canvas 28x36”.`), **12 real artworks** round-robined across her gallery pages (`Maharaja Ranjit Singh acrylic on canvas 28x36`, `Guru Nanak Dev-Ekonkar`, `Mother Goddess`, `Phulkari Wood Bench`, `Purple Mountain`, `Miles of Smiles`, `Happy Face`, `Celebrating American Tapestry`, `Water color Portrait`, `The Flying Sikhs acrylic on canvas 28x36 award winning work.`, `Guru Nanak Dev-Kirat`, `Goddess of 21st century`) — **12/12 with image URLs and clean gallery/marketplace links, 0 invented prices** — plus her **real About story** from `about.html` (`Sarabjit Singh is a Bay Area, California-based artist...`), and goal banner `Looks like you want more sales (your gallery work: "Maharaja Ranjit Singh acrylic on canvas 28x36")`. |
| **Wrong** | 0 | **0** |
| **Noise** | 0 | **0** |
| **Missing** | Kind unknown (`None`), 0 artworks in **What you sell**, 0 About story in **What makes you different**. | Prices are not printed on the static gallery pages, so **0 prices** are claimed (never invented); setup keeps price range optional on gaps. |

### Site 3: Independent author (public creator site)

| Area | Before | After |
|---|---|---|
| **Right** | About story, 4 platform-named social channels, Contact under **How people reach you**, empty **Policies** hidden, 6 blog articles. | **`kind=books`** (`Your books`, top goal `readers`), **12 books extracted without `Book` JSON-LD** (12/12 cover images, 0 invented prices), About story, platform-named channels, empty **Policies** hidden. |
| **Wrong** | Kind fell back to `art` with only 1 generic item because taxonomy category archives filled the sitemap budget ahead of `/books`. | **0** |
| **Noise** | 0 | **0** |
| **Missing** | Books without `Book` JSON-LD (sitemap spent budget on category archives before static pages). | Resolved within the 12-page cap (static pages sitemap + `/books` prioritized before taxonomy/blog archives). |

### Site 4: Ceramicist / maker (public creator site)

| Area | Before | After |
|---|---|---|
| **Right** | `kind=art`, real Shipping & FAQ policies in **Policies** (`pol=2`). | `kind=art`, **7 real ceramic products** (7/7 images, printed price preserved, 0 invented prices), **About story now read from `/pages/about`** (no longer a blog guest feature), real Shipping & FAQ policies preserved (`pol=2`). |
| **Wrong** | 0 | **0** |
| **Noise** | About story pulled from a blog feature post because `sitemap_articles_1.xml` matched `"art"` ahead of `sitemap_products_1.xml` and `sitemap_pages_1.xml`. | **0** (fixed by token-based child-sitemap ranking + balanced per-bucket child sampling). |
| **Missing** | 0 products in **What you sell** (blog articles sitemap starved products). | 7 real products extracted within the 12-page cap (a few product URLs returned HTTP 429 rate-limit responses on the live store and were cleanly skipped). |

### Site 5: Coach (public creator site)

| Area | Before | After |
|---|---|---|
| **Right** | About story, 3 platform-named channels, 6 articles, empty **Policies** hidden. | **`kind=services`** (service/workshop headings + workshop/consult signals now outweigh stray collection/checkout URLs), **2 workshop/program items**, About story, 3 platform-named channels, 6 articles, empty **Policies** hidden. |
| **Wrong** | Kind guessed `art` because a checkout link / collection URLs outweighed service headings. | **0** |
| **Noise** | 0 | **0** |
| **Missing** | Offerings not surfaced; kind misguessed as `art`. | Resolved (`services` kind + 2 programs/workshops surfaced). |

### Site 6: Newsletter / YouTube creator (public creator site)

| Area | Before | After |
|---|---|---|
| **Right** | About story, 5 social channels + Newsletter + Contact under **Where you sell and post**, empty **Policies** hidden. | **`kind=services`** (courses/challenges/coaching pages), About story, all 5 social channels + Newsletter + Contact preserved, empty **Policies** hidden, zero video/blog-note cards misclassified as products or authored books. |
| **Wrong** | 0 | **0** |
| **Noise** | 0 | **0** |
| **Missing** | Kind unknown (`None`); courses lack `Product`/`Service` schema. | Kind now inferred with evidence; unschema'd external course catalog stays outside the 12-page cap. |

---

## 2. Before and after screenshots (`artofsarabjitsingh.com`)

Captured from the local `127.0.0.1` server at 375 px (mobile) and 1440 px (desktop) after scanning `https://www.artofsarabjitsingh.com/`:

- Before (375 px): `docs/launch/screenshots/plain-pages-dec08/artofsarabjitsingh-summary-before-375.png`
- After (375 px): `docs/launch/screenshots/plain-pages-dec08/artofsarabjitsingh-summary-after-375.png`
- Before (1440 px): `docs/launch/screenshots/plain-pages-dec08/artofsarabjitsingh-summary-before-1440.png`
- After (1440 px): `docs/launch/screenshots/plain-pages-dec08/artofsarabjitsingh-summary-after-1440.png`

Visible changes verified in both after screenshots:
1. Header guess switches from `"What do you offer? We couldn't tell from your pages."` to **`We think you offer products. Your site lists items like “Maharaja Ranjit Singh acrylic on canvas 28x36”. See the page`**.
2. **ART OF SARABJIT SINGH in one look** now opens with real **What you sell** artwork titles, **What makes you different** (artist bio from `about.html`), **Where you sell and post** (`Instagram · @artofsarabjitsingh`), and **How people reach you** (`Contact`), with the primary button above the fold at 1440 px.
3. Goal banner reads **`Looks like you want more sales (your gallery work: "Maharaja Ranjit Singh acrylic on canvas 28x36")`**.
4. **What you sell** lists 12 real artworks across her series with clean gallery/marketplace `Source:` links, real image URLs (verified `200 image/jpeg`; the local server's strict CSP `img-src 'self'` blocks cross-origin thumbnails in local preview), and **zero invented prices**.
5. **What makes you different** shows her complete artist bio from `artofsarabjitsingh.com/about.html`.

---

## 3. Fixes shipped

- **Plain gallery & listing items (`src/utils/sitemap.py`, `src/services/seller_profile.py`, `src/services/seller_memory.py`):**
  - Added `_MiniDOMBuilder` + `_extract_gallery_items()` using stdlib `html.parser.HTMLParser` to extract artworks, prints, and books from `<figure>`/`<figcaption>`, explicit gallery tiles (`galleryImageHolder`, `artwork-card`, `portfolio-item`, `book-card`, `product-card`), and grid cards on `/books`, `/shop`, `/gallery`, `/portfolio`, `/art`, `/prints` pages.
  - Skips nav/header/footer/cookie containers, decorative/logo/icon/SVG/small (`<48px`) images, blog/video/donate/team links, and lightbox `.jpg` zoom links (keeping gallery page URLs as `Source:`).
  - Extracts prices **only** when printed inside the item's own card/figure (`_CARD_PRICE_RE`, excluding `$20M+` ARR strings); never invents a price.
  - Deduplicates by `(url, normalized_title)` in `seller_memory.py` so multiple artworks sharing a gallery page URL survive while preferring distinct titles up to 12, and round-robins across gallery pages in `seller_profile.py`.
- **About story on static sites (`src/utils/sitemap.py`, `src/services/seller_profile.py`):**
  - `_collect_story_paragraphs()` reads both `<p>` tags and static-builder `<div class="paragraph">` blocks (fixing Weebly's `about.html`) while keeping `_looks_like_byline()` and skipping blog posts (`/blogs/...`).
  - Added `_extract_home_about_section()` fallback for sites with no `/about` page, reading an `"About"`, `"Bio"`, `"Artist statement"`, or `"My story"` section on the home page (always preferring a dedicated `/about` page when one exists).
- **Books without JSON-LD (`src/utils/sitemap.py`, `src/services/seller_profile.py`):**
  - Added `is_book_retailer_url()` recognizing Bookshop, Barnes & Noble, IndieBound, Powell's, Waterstones, Kobo, Audible, Sketchbook Project, Goodreads `/book/` (never `/quotes/`), and Amazon `/dp/`/`/gp/product/` book links.
  - Book cards on `/books` pages and standalone book pages with cover images + retailer links emit `schema_type="Book"` (`books.N` in **Your books**), while excluding `/book-notes/` / `/book-reviews/` reading-list blogs and `/book` calendar redirects.
- **12-page coverage prioritization (`src/utils/sitemap.py`, `src/services/seller_profile.py`):**
  - Added whole-token `prioritize_child_sitemaps()` (fixing the `"art"`-in-`"articles"` bug that starved Shopify product/page sitemaps and WordPress static-page sitemaps) and `discover_profile_sitemap_entries()` sampling up to 2 children per bucket across top-ranked child sitemaps while keeping `MAX_SCAN_PAGES = 12`, `robots.txt`, SSRF checks, and rate limits unchanged.
  - Added `profile_url_priority()` + `select_profile_pages()` ranking About, gallery, books, shop, products, and services ahead of collections, blog archives, date archives, tag/category pages, and legal boilerplate while preserving original site order per tier.
- **Kind guess (`src/services/seller_profile.py`):**
  - `guess_business_kind()` excludes `collections` URLs from `_is_product_item()`, classifies coaching/workshop/course/program/training headings (`_SERVICE_HEADING_RE`), CTAs (`_SERVICE_CTA_RE`), and items (`_is_service_item()`) as service evidence, and lets service headings + a booking/consult/workshop CTA outweigh a few stray collection or unpriced product URLs. The seller's own choice always wins.
  - `infer_distribution_goals()` infers `sales` for 3+ unpriced gallery artworks and avoids letting a single sketchbook outrank 11 artworks on an artist's portfolio.
- **Synthetic fixtures & tests:**
  - Added `tests/fixtures/profile_sites/static_gallery/`, `plain_author/`, and `coach_collections/` plus 5 focused tests in `tests/test_memory_profile.py`.
  - Verified `tests/test_setup_v2_e2e.py`, `tests/test_setup_smooth_e2e.py`, and `tests/test_setup_loop_e2e.py` all stay green.

---

## 4. Verification gates

| Gate | Result |
|---|---|
| `make check` (`ruff check .`, `ruff format --check .`, `pytest` with `BILLING_PGLITE_DIR`) | **PASS** — `ruff check .` clean, `522 files already formatted`, **1413 passed, 0 failed** |
| `/usr/bin/python3 tests/launch_browser_audit.py` | **PASS** — **20 passed, 0 failed** |
| `/usr/bin/python3 tests/launch_account_audit.py` | **PASS** — **27 passed, 0 failed** |
| Standalone Node `.cjs` contracts (`account_ui_contract`, `creator_artist_feedback`, `creator_import_sprint`, `creator_journey_smoke`, `editor_drafts_contract`, `muse_shell_resilience`, `shared_get_contract`, `today_studio_contract`, `ui_polish_contract`) | **PASS** — **9/9 passed** (plus `creator_studio_contract.cjs`, `portal_demo_smoke.cjs`, and `youtube_purge_sql.cjs` verified inside `pytest`) |

---

## 5. Mutation checks (all 4 proven `rc=1` and reverted)

| # | Mutation | Guard test | Exit code | Reverted |
|---|---|---|---|---|
| 1 | Drop gallery extraction (`_extract_gallery_items` returns `[]` in `src/utils/sitemap.py`) | `pytest tests/test_memory_profile.py -k test_static_gallery_extracts_works_and_homepage_statement_without_schema` | `rc=1` (1 failed) | Yes |
| 2 | Invent a fallback price (`"$25"`) for unpriced gallery items in `src/utils/sitemap.py` | `pytest tests/test_memory_profile.py -k test_static_gallery_never_invents_prices_for_unpriced_items` | `rc=1` (1 failed) | Yes |
| 3 | Rank blog archives (`bucket == "blogs"`) at priority `(0, 0)` before gallery pages in `src/utils/sitemap.py` | `pytest tests/test_memory_profile.py -k test_twelve_page_coverage_reads_gallery_books_shop_before_blog_archives` | `rc=1` (1 failed) | Yes |
| 4 | Count `collections` URLs as product items in `_is_product_item()` (`src/services/seller_profile.py`) so collections outweigh service headings | `pytest tests/test_memory_profile.py -k test_coach_service_headings_and_consult_cta_outweigh_collection_urls` | `rc=1` (1 failed) | Yes |
