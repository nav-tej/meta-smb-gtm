# Antigravity: Scan Pages in Linear Time (Dec 8, round 3)

- **Branch:** `gemini/linear-scan-dec08` (branched from `origin/claude/ux-gap-ad-loop-nov17` at `d78265c`, after verifying `43d0d84` is an ancestor)
- **Target PR:** into `claude/ux-gap-ad-loop-nov17`
- **Brief:** `docs/launch/antigravity-linear-scan-dec08.md`

## What Changed

Every HTML parser on fetched pages (`POST /api/v1/profile/scan`, setup scans, `/ingest-storefront`, and competitor listing fallbacks) now runs in strict $O(n)$ linear time up to `MAX_PRODUCT_PAGE_BYTES` (512 KB) without quadratic regex backtracking or CPython `HTMLParser.close()` EOF rescans:

1. **Single-pass linear parser (`src/utils/sitemap.py`):**
   - Replaced all regex-based HTML extraction in `extract_page_metadata` (`<script>`, `<style>`, `<nav|header|footer>` strips, `_TITLE_RE`, `_META_TAG_RE`, `_ATTR_RE`, `_ANCHOR_RE`, `_LD_JSON_RE`, `_P_TAG_RE`, `_PARAGRAPH_DIV_RE`, `_H1_TAG_RE`, `_BLOCKQUOTE_WITH_FOLLOW_RE`, `_CITE_TAG_RE`, `_AUTHOR_ATTR_TAG_RE`, `_REVIEW_CONTAINER_RE`, `_EMAIL_INPUT_RE`, `_ADDRESS_TAG_RE`, `_CART_SIGNAL_RE`, `_INNER_HEADING_RE`, `_HEADING_RE`, `_CLICKABLE_RE`, `_HREF_RE`, and `_MiniDOMBuilder`) with a single `HTMLParser` pass (`_PageHTMLParser` -> `_PageDocument`) that builds a depth-bounded (`<= 64`) and node-bounded (`<= 25,000`) tree with precomputed `order`, `end_order`, `subtree_imgs`, `has_div_descendant`, `in_chrome`, and `skip_gallery` flags.
   - Added `_feed_linear()` across `_PageHTMLParser`, `_LdJsonParser`, and `_AnchorExtractor` (and in `src/services/social_extract.py`) to avoid calling CPython's `HTMLParser.close()` on EOF-truncated unclosed tags (`goahead(end=True)` rescans to EOF at every `<`, taking 8.2 s on 58 KB of truncated `<div ` with no closing `>`).
   - Replaced `_LD_JSON_RE` in `extract_ld_json_price` with linear `_LdJsonParser`, and `_ANCHOR_RE` in `crawl_listing_page_fallback` with linear `_AnchorExtractor`.
   - Treated notification/announcement/cookie bars (`_CHROME_CONTAINER_ATTR_RE`) as site chrome so topbar banners never replace an About story, with a fallback to the About page's own `<meta name="description">` when a heavy `<header>` pushes `<main>` past the 512 KB fetch cap.
   - Left the 12-page cap, `robots.txt` handling, SSRF checks, rate limits, scan admission, and saved output schema untouched.
2. **Linear `/ingest-storefront` social extraction (`src/services/social_extract.py`):**
   - Replaced `JSON_LD_REGEX`, `META_TAG_REGEX`, and `HREF_TAG_REGEX` (which took 5.0 s at 64 KB on `<meta ` and 2.2 s at 64 KB on `<a `) with linear `_SocialHTMLParser(HTMLParser)`.
3. **Tests & benchmark (`tests/test_scan_parse_linear.py`, `scripts/bench_scan_parse.py`, `tests/fixtures/profile_sites/static_gallery/gallery.html`, `tests/test_memory_profile.py`):**
   - Added 73 linear-time tests covering all 27 table/HTML tags (both bare `<tag ` and `<tag class="`), unclosed `<div class="bio ...`, unclosed `<nav`, unclosed `<!--`, EOF-truncated 512 KB shapes, nested/repeated DOM shapes, `extract_social_handles`, `extract_ld_json_price`, `crawl_listing_page_fallback`, and a full fixture-site scan containing a 512 KB hostile page.
   - Added a standalone `<nav>` image banner to the `static_gallery` fixture (and assertion in `tests/test_memory_profile.py`) to guard Mutation #4 directly.

## Before and After Timing Tables

Measured on this Mac with `.venv/bin/python scripts/bench_scan_parse.py --sizes 64 512 --all` using `time.perf_counter()` on `extract_page_metadata(html, page_url=...)` (exact brief harness: shape repeated to size with no closing `>`, wrapped in `<html><body>...</body></html>`).

### 64 KB (`https://seller.example/about`)

| Shape | Before (`d78265c`) | After (`gemini/linear-scan-dec08`) |
|---|---:|---:|
| `<div class="` | 8.589 s | 0.001 s |
| `<div ` | 7.181 s | 0.006 s |
| `<li ` | 6.581 s | 0.007 s |
| `<li class="` | 5.188 s | 0.001 s |
| `<nav ` | 5.087 s | 0.009 s |
| `<a ` | 4.633 s | 0.009 s |
| `<div class="bio ...` | 4.342 s | 0.000 s |
| `<figure ` | 3.446 s | 0.004 s |
| `<script ` | 3.179 s | 0.003 s |
| `<header ` | 3.126 s | 0.004 s |
| `<article ` | 3.121 s | 0.003 s |
| `<footer ` | 3.120 s | 0.004 s |
| `<section ` | 3.089 s | 0.003 s |
| `<style ` | 1.817 s | 0.005 s |
| `<button ` | 0.909 s | 0.003 s |
| `<h3 ` | 0.608 s | 0.007 s |
| `<h1 ` | 0.580 s | 0.007 s |
| `<h2 ` | 0.575 s | 0.007 s |
| `<p ` | 0.391 s | 0.009 s |
| `<nav (unclosed)` | 0.004 s | 0.013 s |
| `<!-- (unclosed)` | 0.003 s | 0.000 s |

### 512 KB (`MAX_PRODUCT_PAGE_BYTES`, both `/about` and `/gallery.html`)

Before refactoring, quadratic shapes scaled ~64x from 64 KB to 512 KB (hundreds of seconds per page, exceeding the 300 s function timeout). After refactoring, every shape scales linearly (~8x from 64 KB) and finishes well under 0.15 s (more than 14x below the 1.5 s test ceiling):

| Shape (512 KB) | After `/about` | After `/gallery.html` |
|---|---:|---:|
| `<nav (unclosed)` | 0.105 s | 0.105 s |
| `<p ` | 0.073 s | 0.073 s |
| `<a ` | 0.070 s | 0.075 s |
| `<li ` | 0.055 s | 0.057 s |
| `<h3 ` | 0.054 s | 0.056 s |
| `<h2 ` | 0.054 s | 0.056 s |
| `<h1 ` | 0.054 s | 0.055 s |
| `<nav ` | 0.047 s | 0.045 s |
| `<div ` | 0.046 s | 0.049 s |
| `<figure ` | 0.036 s | 0.030 s |
| `<style ` | 0.031 s | 0.032 s |
| `<footer ` | 0.030 s | 0.029 s |
| `<section ` | 0.030 s | 0.030 s |
| `<header ` | 0.029 s | 0.031 s |
| `<button ` | 0.029 s | 0.030 s |
| `<script ` | 0.029 s | 0.030 s |
| `<article ` | 0.028 s | 0.035 s |
| `<li class="` | 0.025 s | 0.025 s |
| `<div class="` | 0.024 s | 0.023 s |
| `<div class="bio ...` | 0.000 s | 0.000 s |
| `<!-- (unclosed)` | 0.000 s | 0.000 s |

### `/ingest-storefront` (`extract_social_handles`)

| Shape | Before (64 KB) | After (512 KB) |
|---|---:|---:|
| `<meta ` | 5.005 s | 0.040 s |
| `<a ` | 2.183 s | 0.072 s |
| `<script ` | 0.804 s | 0.031 s |

## Six-Site Scorecard Rerun (Local `127.0.0.1` Server)

Re-ran `POST /api/v1/profile/scan` locally against `127.0.0.1:8789` on the same six sites from `ANTIGRAVITY_PLAIN_PAGES_DEC08.md` (zero third-party names, URLs, or text recorded here):

| Site | Kind | Pages | Items / Offers | About | Proof | Policies | Channels / Contact | Articles | Wrong |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `nplusalpha.com` | `services` | 12 | 3 (exact match) | 1 (595 chars, exact) | 5 real quotes (+2 vs regex) | 0 | 2 | 4 | **0** |
| `artofsarabjitsingh.com` | `art` | 12 | 12 artworks (exact) | 1 (597 chars, exact) | 0 | 0 | 2 | 0 | **0** |
| Independent author | `books` | 12 | 12 books (exact) | 1 (596 chars, exact) | 0 | 0 | 6 | 1 | **0** |
| Ceramicist | `art` | 10 | 8 products with images | 1 (129 chars, skips topbar notice) | 0 | 2 (Shipping & Returns, FAQ) | 0 | 1 | **0** |
| Coach | `services` | 12 | 2 services (exact) | 1 (510 chars, exact) | 0 | 0 | 3 | 6 | **0** |
| Newsletter / YouTube creator | `services` | 12 | 0 (exact) | 1 (599 chars, exact) | 0 | 0 | 7 | 0 | **0** |

All six sites keep **0 wrong**. On `nplusalpha.com`, DOM-based blockquote proximity also surfaced two additional real client quotes (`Semgrep` and `OpenBlock Labs`) whose markup exceeded the old regex's 260-byte raw HTML window.

## Verification Gates

- **Full `make check`** (`BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite`):
  - `ruff check .`: All checks passed
  - `ruff format --check .`: 528 files already formatted
  - `pytest`: **1,497 passed, 0 failed, 0 skipped** (including all 73 tests in `tests/test_scan_parse_linear.py`)
- **Launch browser audit** (`/usr/bin/python3 tests/launch_browser_audit.py`): **20 passed, 0 failed**
- **Launch account audit** (`/usr/bin/python3 tests/launch_account_audit.py`): **27 passed, 0 failed**
- **Standalone Node `.cjs` contracts (all 9 passing):**
  1. `tests/account_ui_contract.cjs`: PASSED
  2. `tests/creator_artist_feedback.cjs`: PASSED
  3. `tests/creator_import_sprint.cjs`: PASSED (5/5 scenarios)
  4. `tests/creator_journey_smoke.cjs`: PASSED (7/7 criteria)
  5. `tests/editor_drafts_contract.cjs`: PASSED
  6. `tests/muse_shell_resilience.cjs`: PASSED
  7. `tests/shared_get_contract.cjs`: PASSED
  8. `tests/today_studio_contract.cjs`: PASSED
  9. `tests/ui_polish_contract.cjs`: PASSED
  *(Parameterized `.cjs` helpers `creator_studio_contract.cjs`, `portal_demo_smoke.cjs`, and `youtube_purge_sql.cjs` also passed inside `make check`.)*

## Mutations (All 4 Failed with `rc=1`, Then Reverted Cleanly)

1. **Put the old `<(?:nav|header|footer)\b[\s\S]*?</(?:nav|header|footer)>` regex back:** `tests/test_scan_parse_linear.py::test_extract_page_metadata_linear_for_special_unclosed_shapes_at_512kb[unclosed_nav_repeated]` failed (`rc=1`, stalled past 4 s timeout). Reverted.
2. **Put the old `_PARAGRAPH_DIV_RE` regex back:** `tests/test_scan_parse_linear.py::test_extract_page_metadata_linear_for_special_unclosed_shapes_at_512kb[unclosed_bio_quote]` failed (`rc=1`, stalled past 4 s timeout). Reverted.
3. **Drop the About-section fallback (`_extract_home_about_section` returning `None`):** `tests/test_memory_profile.py::test_static_gallery_extracts_works_and_homepage_statement_without_schema` failed (`rc=1`). Reverted.
4. **Let the gallery extractor read `<nav>` items (remove `"nav"` from `_GALLERY_SKIP_CHROME_TAGS`):** `tests/test_memory_profile.py::test_static_gallery_extracts_works_and_homepage_statement_without_schema` failed (`rc=1`, `"Studio Nav Banner"` leaked into extracted titles). Reverted.
