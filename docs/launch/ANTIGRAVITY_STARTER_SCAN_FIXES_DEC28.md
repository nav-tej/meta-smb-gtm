# Dec 28 Fixes 9 & 10: A Starter Worth Posting + Scan Accuracy

Branch: `gemini/starter-and-scan-fixes-dec28` (from `origin/claude/ux-gap-ad-loop-nov17` at `071b6f8`).
Scope: `MAKE_IT_REAL_DEC28.md` fixes 9 and 10 (taken while Claude is out until Dec 30 4pm).

## What changed

### Fix 10: Scan accuracy
- **Sketchbook is not a book (`src/utils/sitemap.py`, `src/services/seller_profile.py`):**
  - Removed `sketchbookproject.com` from `_BOOK_RETAILER_DOMAINS`.
  - Added `_SKETCHBOOK_RE` guard in gallery and single-page classification so sketchbook items never receive `schema_type="Book"` or trigger `creator_kind="books"`.
- **Founder's own line excluded from client quotes (`src/services/seller_profile.py`):**
  - Added `_is_self_attributed_quote()` to filter quotes attributed to the site's own founder/owner/maker (bare self-role like `"Founder"` without an external company, matching the site's business name/host, or matching the About story subject), while keeping genuine client quotes including clients who are founders at other companies (`"Founder at BrightLeaf"`).
- **Service descriptions & crawled gallery source URLs (`src/utils/sitemap.py`, `src/services/seller_profile.py`, `src/services/seller_memory.py`):**
  - Added `_extract_heading_descriptions()` so service offers discovered under headings capture the paragraph right under each service heading as their description.
  - Gallery items linking to third-party marketplaces (such as Fine Art America or Saatchi Art) keep the external buy URL in `url` and the actual crawled page on the seller's site in `source_url`.
- **Home and Setup agree on `art` kind (`src/api/static/welcome.js`):**
  - Aligned `KIND_GUESS_WORDS.art` (and `business_type` preset label when `creator_kind === "art"`) with Home (`demo-run.js`) so both say `art or handmade work`.

### Fix 9: A starter worth posting
- **Grounded opening (`src/api/static/demo-run.js`):**
  - Uses the offer's service/item description when available, and falls back to the first sentence of `story.about` for scanned offers without a description instead of emitting a bare title stub.
- **Scanned photo (`src/api/static/demo-run.js`, `src/api/static/demo-run.css`, `src/api/static/welcome.js`):**
  - Displays the scanned item photo (`#demoPreviewPhotoWrap`) in the starter preview and saves `photo_url` in the starter handoff.
- **No raw links in Instagram captions (`src/api/static/demo-run.js`, `src/api/static/welcome.js`):**
  - On Instagram, `#demoPreviewAction` and copied starter text say `(link in bio).` with zero raw URL in the caption; the URL is shown separately in `#demoPreviewBioLink` (`Link for your bio`).
- **Honest third-party source labels (`src/api/static/demo-run.js`):**
  - Compares buyer-link host against the scanned website host so external links (Fine Art America, Calendly, etc.) say `the <host> link listed on your site`, never `from your own site`, and `Read from` names the crawled page on the seller's own site.

## Verification

- `ruff check .` and `ruff format --check .`: passed.
- Unit & scan suite (`test_starter_and_scan_fixes_dec28.py`, `test_memory_profile.py`, `test_profile_ingestion.py`, `test_seller_memory.py`, `test_sitemap.py`, `test_scan_parse_linear.py`, `test_scan_url_hosts.py`, `test_seller_copy_we.py`, `test_no_secrets_committed.py`, `test_brand_tone.py`, `test_typed_links.py`): 202/202 passed.
- Playwright E2E at 375 and 1440 px on `127.0.0.1` (`test_starter_and_scan_fixes_dec28.py`, `test_first_visit_preview_e2e.py`, `test_logged_out_demo_v2_e2e.py`, `test_setup_v2_e2e.py`, `test_setup_smooth_e2e.py`, `test_ad_loop_links.py`, `test_typed_results_ui_e2e.py`, `test_whole_loop_e2e.py`): 26/26 passed.
- Launch audits: `launch_account_audit.py` 27/27, `launch_browser_audit.py` 20/20.
- 8/8 Node UI contracts: passed.
- Mutations (`/Users/nav/muse-worktrees/.coordinator/mutations/starter_and_scan_fixes_mutations.py`): 14/14 caught, byte-for-byte restored, unmutated re-verify passed.

## Dec 29 follow-up for Open in Create

On `eb3c2cf`, Setup kept the scanned photo and Instagram caption, but Create cleared the photo
and restored the buyer URL in the caption. The local follow-up on `codex/starter-handoff-dec29`
changes how Create reads the starter from the current owner's browser storage.

- Instagram keeps the destination in the editor and uses one link-in-bio cue in the caption.
  LinkedIn and Facebook keep the buyer URL in the copy. Reply-only starters have no link.
- Create loads a public photo anonymously without a referrer. Canvas export requires the image
  host to allow cross-origin access. If the image cannot load, Create offers upload and keeps
  the words. Reopening a starter preserves the seller's edits.
- `tests/test_starter_and_scan_fixes_dec28.py` follows the Open in Create link from Setup at
  375 and 1440 px. It checks the canvas pixels, PNG download, clipboard, buyer destination,
  device edits and private visitor text with a synthetic shop and intercepted photo.
  `tests/test_starter_in_create_e2e.py` covers bad and unavailable photos and links per channel.
- The `today.js` cache pin is `20261229-sh1`. When integrating the draft evidence work, retain
  its separate CSS and campaign workspace pins and use one fresh script pin across all pages
  and version tests.
