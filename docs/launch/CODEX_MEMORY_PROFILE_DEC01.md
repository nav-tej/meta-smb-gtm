# Phase A Report: Seller Memory Profile from Own Pages (Dec 1)

- **Branch:** `gemini/memory-profile-dec01` (from `origin/claude/ux-gap-ad-loop-nov17` at `903d58e`; implemented by Antigravity per `HANDOFF_DEC01.md` because Codex had not started `codex-memory-profile-dec01.md` and Setup v2 depends on Phase A)
- **Brief:** `docs/launch/codex-memory-profile-dec01.md` and `docs/launch/MEMORY_PROFILE_PLAN_DEC01.md` (sections 3–5)

---

## API Shape

All profile routes are mounted under `/api/v1/profile` (`src/api/profile.py`, registered in `src/api/main.py`) and reuse the workspace document's existing `preferences.memory_entries` and `onboarding` records (no new SQL tables).

### 1. `GET /api/v1/profile`
- **Auth & Owner:** Signed in (`require_verified=True`), owner-checked via `X-Muse-Owner` (`409` on owner mismatch), `Cache-Control: no-store`.
- **Response:**
```json
{
  "owner_id": "user-id",
  "version": 1,
  "business_name": "Cedar Ridge Prints",
  "business_type": "products",
  "creator_kind": "art",
  "website_url": "https://cedar-ridge-prints.test/",
  "goal": null,
  "cards": [
    {
      "id": "what_you_sell",
      "title": "What you sell",
      "hidden": false,
      "is_guess": false,
      "entries": [
        {
          "id": "scan-offer-item-1",
          "key": "offer.item.1",
          "label": "Item 1",
          "value": "Misty Harbor Archival Print ($48)",
          "title": "Misty Harbor Archival Print",
          "price": "$48",
          "image": "https://cedar-ridge-prints.test/images/misty-harbor.jpg",
          "url": "https://cedar-ridge-prints.test/products/misty-harbor-print",
          "source": "shop_scan",
          "source_url": "https://cedar-ridge-prints.test/products/misty-harbor-print",
          "scan_date": "2026-12-01",
          "confidence": "observed",
          "status": "proposed",
          "seller_edited": false,
          "data": {"schema_type": "Product", "availability": "InStock"}
        }
      ]
    }
  ],
  "recommendations": [
    {
      "kind": "first_post",
      "title": "Feature Misty Harbor Archival Print in your first post",
      "detail": "It already has a photo, a listed price ($48), a direct link from your pages.",
      "item_id": "scan-offer-item-1",
      "action": {"label": "Make this post", "href": "/today?from=profile&item=scan-offer-item-1"}
    }
  ],
  "summary": null,
  "completeness": {
    "sparse": false,
    "reasons": [],
    "gaps": []
  },
  "goal_inference": {
    "goals": [
      {
        "goal": "sales",
        "confidence": "high",
        "evidence": [{"label": "Cart or checkout link on your site", "source_url": "https://cedar-ridge-prints.test/"}]
      }
    ]
  },
  "dismissed_count": 0
}
```

### 2. `POST /api/v1/profile/scan`
- Runs deterministic **Extraction v2** (`src/utils/sitemap.py` + `src/services/seller_profile.py`) through `scan_guard`, `robots.txt`, SSRF guards, and strict per-page / per-scan caps (`MAX_SCAN_PAGES=12`, `MAX_PRODUCT_PAGE_BYTES=512KB`, 600-char About story, max 5 marked-up quotes, max 10 socials, max 8 policies).
- Merges proposals through `merge_rescan_proposals` + `compute_rescan_diff`: **never overwrites** `seller_edited`, `user_input`, or `dismissed` entries.
- When `PROFILE_SUMMARY_LIVE=false` (default): returns `summary: null` and makes **0 Muse calls**. When `PROFILE_SUMMARY_LIVE=true`: runs at most 1 Muse Spark call per account (input wrapped in `<untrusted_seller_data>`), drops any line without a valid scanned `source_url`, and stores surviving lines as `interpretation` / `inferred` / `proposed` entries.
- Returns `{status_lines, blocked, blocked_reason, pages_read, diff, preserved_edits_count, runs_used: 0, ...profile_payload}`.

### 3. `POST /api/v1/profile/entries/{entry_id}`
- Signed in, owner-checked (`require_binding=True`), CAS `expected_version`-checked (`409` on stale version).
- Body: `{"action": "accept" | "edit" | "dismiss", "value"?: "...", "title"?: "...", "price"?: "...", "url"?: "...", "expected_version": 2, "expected_owner": "user-id"}`.
- `accept`: sets `status: "accepted"`.
- `edit`: updates fields, sets `status: "accepted"`, `seller_edited: true`, `confidence: "confirmed"`.
- `dismiss`: sets `status: "dismissed"` (kept as tombstone so re-scans never revive it; excluded from active cards and Create).

### 4. `POST /api/v1/profile/answers`
- Signed in, owner-checked, optional CAS `expected_version`.
- Body: `{"answers": [{"key": "offer.focus", "values": ["Prints", "Originals"], "value": ""}], "goal": "sales", "expected_version": 1, "expected_owner": "user-id"}`.
- Stores each answer as a `SellerMemoryEntry` with `source: "user_input"`, `status: "accepted"`, `seller_edited: true` (never overwritten on re-scan) and stores confirmed `goal` in `onboarding.goal` (validated against `sales`, `leads`, `audience`, `readers`, `subscribers`, `sponsors`, `local`).

---

## What Each Card Holds

| Card ID | Title | Entry Keys | Behavior |
| --- | --- | --- | --- |
| `what_you_sell` | `"What you sell"` (`"Your books"` for `books`, `"Your services"` for `services`) | `offer.item.<n>`, `books.<n>`, `services.<n>`, `offer.focus`, `offer.price_range` | Structured `title`, `price` (never invented), `image` (`og:image` / JSON-LD), `url`, `data` (`schema_type`, `availability`, `isbn`, `author`) |
| `who_its_for` | `"Who it's for"` | `audience.*`, `audience_hypothesis` | `is_guess: true` when inferred; hidden when empty |
| `how_you_talk` | `"How you talk"` | `voice.*`, `caption_length`, `subjects_to_avoid` | Accepted traits/samples feed `POST /api/v1/content-plan` for own workspaces only; hidden when empty |
| `what_makes_you_different` | `"What makes you different"` | `story.about`, `story.different`, `story.*` | First 3 paragraphs of About/story/bio/meet page trimmed to 600 chars |
| `what_people_say` | `"What people say"` | `proof.quote.<n>` | Strictly marked-up quotes only (`Review` JSON-LD, cited `<blockquote>`, or `review`/`testimonial` container with author); **hidden when empty** |
| `where_you_sell` | `"Where you sell and post"` | `channels.<platform>`, `linked_socials` | Instagram, Facebook, TikTok, YouTube, LinkedIn, Pinterest, Substack, Goodreads, Amazon Author |
| `policies` | `"Policies"` | `policy.<kind>` | FAQ, shipping, returns, custom orders, booking, contact, newsletter (link + heading only); hidden when empty |

---

## Example Responses per Offline Fixture (`tests/fixtures/profile_sites/`)

### 1. Art Shop (`cedar-ridge-prints.test`, `creator_kind: "art"`)
- **Cards:**
  - `what_you_sell`: 3 Product JSON-LD entries (`Misty Harbor Archival Print` `$48`, `Alpine Morning Original Watercolor` `$320`, `Coastal Study Mini Print` `$24`), each with `image`, `url`, `availability: "InStock"`.
  - `what_makes_you_different`: `story.about` (519 chars from `/about`).
  - `what_people_say` (`hidden: false`): **2** marked-up quotes (`Hannah K.` via `Review` JSON-LD, `Devon R., Portland` via `<blockquote>` + `<figcaption><cite>`). The unmarked `<p>` quote on the page is ignored.
  - `where_you_sell`: `channels.instagram` (`@cedarridgeprints`).
  - `policies`: `policy.custom_orders`, `policy.shipping`, `policy.faq`.
- **Recommendations (3):**
  1. `first_post`: `"Feature Misty Harbor Archival Print in your first post"` -> `Make this post` (`/today?from=profile&item=scan-offer-item-1`)
  2. `fix`: `"No email sign-up link found on your website"` -> `Add a link`
  3. `source`: `"Watch 2 similar sellers"` -> `Add peers` (`/digest`)
- **Completeness:** `sparse: false`.
- **Goal inference:** `[{"goal": "sales", "confidence": "high", ...}, {"goal": "audience", "confidence": "medium", ...}]`.
- **Summary:** `null` (`PROFILE_SUMMARY_LIVE=false`).

### 2. Consultant (`northstar-ops.test`, `creator_kind: "services"`)
- **Cards:**
  - `what_you_sell` (`"Your services"`): 3 `services.<n>` entries (`Two-Week Operations Audit`, `Quarterly Ops Advisory`, `Team Onboarding Workshop`), all with `price: null` (never invented).
  - `what_makes_you_different`: `story.about` from `/about`.
  - `what_people_say`: `hidden: true` (0 testimonials).
  - `where_you_sell`: `channels.linkedin` (`david-alvarez-ops`).
  - `policies`: `policy.booking` (Calendly), `policy.contact`.
- **Recommendations (3):**
  1. `first_post`: `"Introduce Two-Week Operations Audit in your first post"` (picked first because it has an `og:image`).
  2. `fix`: `"None of your 3 services show a starting price"` -> `Review items`.
  3. `source`: `"Add your YouTube channel"` -> `Add YouTube`.
- **Goal inference:** `[{"goal": "leads", "confidence": "high", ...}]`.
- **Summary:** `null`.

### 3. Independent Author (`claire-bennett-books.test`, `creator_kind: "books"`)
- **Cards:**
  - `what_you_sell` (`"Your books"`): 3 `books.<n>` entries (`Lanterns at Low Tide` `$18.00`, `The Glass Orchard` `$16.50`, `Winter Ferry Stories` `$14.00`) with `schema_type: "Book"`, `isbn`, `author: "Claire Bennett"`, `image`, `url`.
  - `what_makes_you_different`: `story.about` from `/about`.
  - `what_people_say`: `hidden: true`.
  - `where_you_sell`: `channels.goodreads`, `channels.amazon_author`.
  - `policies`: `policy.newsletter`.
- **Recommendations (3):**
  1. `first_post`: `"Start with a post about Lanterns at Low Tide"` -> `Make this post`.
  2. `fix`: `"Your Instagram is not linked from your website"` -> `Add Instagram`.
  3. `source`: `"Add your Instagram"` -> `Add Instagram`.
- **Completeness:** `sparse: false`.
- **Goal inference:** `[{"goal": "readers", "confidence": "high", ...}, {"goal": "subscribers", "confidence": "medium", ...}]`.
- **Summary:** `null`.

### 4. Sparse Site (`pinecone-ceramics.test`, 1 page, no prices, no About)
- **Completeness:** `sparse: true`, `reasons: ["fewer_than_3_items", "no_about_story", "no_prices"]`, with 7 pre-filled gaps (`offer.focus`, `offer.price_range` including `"I'd rather not say"`, `audience.who`, `channels.active`, `voice.tone` with all 4 brand tones, `story.about`, `source.extra_link`).
- Posting answers to `POST /api/v1/profile/answers` saves them as `source: "user_input"`, `status: "accepted"`, `seller_edited: true`, stores `onboarding.goal`, and survives subsequent re-scans untouched.

---

## Feeding Existing Consumers (Server Side Only)

- `rank_seller_recommendations` (`src/services/seller_memory.py`): uses accepted `offer.item.*`, `books.*`, `services.*`, and `story.about` for own workspaces (`business_type is not None`) while keeping all move IDs stable; ignores `proposed` and `dismissed` entries and never affects the sample shop (`business_type=None`).
- `POST /api/v1/content-plan` (`src/api/content_plan.py`, `src/services/content_plan.py`, `src/models/content_plan.py`): attaches accepted `voice.trait.*` and `voice.sample.*` entries for signed-in own workspaces only; ignores `proposed`/`dismissed` entries and never touches the sample shop.

---

## Mutation Checks (All 4 Failed as Expected, Then Restored)

1. **Accept a testimonial with no markup** (`src/utils/sitemap.py`: accept plain `<p>` in `_extract_marked_testimonials`):
   - `pytest tests/test_memory_profile.py -k test_unmarked_quotes_are_never_accepted_as_testimonials` -> **FAILED** (exit code 1). Restored cleanly.
2. **Overwrite a seller-edited entry on re-scan** (`src/services/seller_memory.py`: overwrite `seller_edited` entry in `merge_rescan_proposals`):
   - `pytest tests/test_memory_profile.py -k test_profile_entry_accept_edit_dismiss_and_rescan_protection` -> **FAILED** (`AssertionError: assert 'Misty Harbor...l Print ($48)' == 'Misty Harbor...Edition ($55)'`). Restored cleanly.
3. **Call Muse with `PROFILE_SUMMARY_LIVE` off** (`src/services/seller_profile.py`: bypass `profile_summary_live` gate):
   - `pytest tests/test_memory_profile.py -k test_summary_flag_off_never_calls_muse_and_on_drops_uncited_lines` -> **FAILED** (`AssertionError: Muse client must NEVER be called when PROFILE_SUMMARY_LIVE=false`). Restored cleanly.
4. **Keep a summary line with no source URL** (`src/services/seller_profile.py`: skip URL validation in `_filter_cited_lines`):
   - `pytest tests/test_memory_profile.py -k test_summary_flag_off_never_calls_muse_and_on_drops_uncited_lines` -> **FAILED** (`AssertionError: assert 2 == 1`). Restored cleanly.

---

## Verification Gate Results

- **Full gate (`NO_PROXY=127.0.0.1,localhost BILLING_PGLITE_DIR=... make check`):**
  - `ruff check .`: All checks passed
  - `ruff format --check .`: 443 files already formatted
  - `pytest`: **1,187 passed, 0 failed** (including `tests/test_memory_profile.py` 9/9, `tests/test_seller_memory.py`, `tests/test_sitemap.py`, `tests/test_scan_guard.py`, `tests/test_api_calls_per_page_e2e.py`)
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
