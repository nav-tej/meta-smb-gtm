# Antigravity Report: "Both" Walkthrough, Maker Wording, and Legal Analytics Switch (Nov 28)

- **Branch:** `gemini/both-walkthrough-nov28` (branched from `origin/claude/ux-gap-ad-loop-nov17` at `d97d157`)
- **Worktree:** `/Users/nav/muse-worktrees/both-walkthrough`
- **Brief:** `docs/launch/antigravity-both-walkthrough-nov28.md`
- **Persona walked:** **Kiln & Wheel Pottery** (`business_type: "both"`, `https://kilnandwheel.test`, sells stoneware mugs online and teaches weekend pottery wheel classes) across `/welcome?edit=1`, `/`, `/today`, `/create`, `/first-ad`, `/digest`, and `/progress` at 375 px and 1440 px in own workspace.
- **Unchanged guarantees:** `business_type: null` (sample artist), `products` (except Part 2 non-artist moves in `seller_memory.py`), and `services` keep every prior string. Zero em-dashes added in customer-facing copy.
- **Ownership released:** Returning `src/services/seller_memory.py` to Claude.

---

## Part 1: Every Changed Customer-Facing Sentence (`business_type: "both"`)

### `src/api/static/today.js`

| Element / Location | Before (treated `both` as pure shop) | After (`business_type: "both"`) |
| --- | --- | --- |
| `label[for="sellerName"]` | `Your name / shop` | `Your name / business` |
| `#goal option[value="visits"]` | `Shop visits` | `Website or shop visits` |
| `#quickFindItems` | `Find products` | `Find items or pages` |
| `#productName` placeholder | `Name the item you are sharing` | `Name the product or service` |
| `label[for="shopUrl"]` | `Shop or product link` | `Website or shop link` |
| `#readListing` | `Use this listing` | `Use this page or listing` |
| `#shopUrl` / `#quickShopUrl` placeholder | `https://your-shop.com` | `https://your-website.com` |
| `#resultsDetails > p.muted` | `From your channel insights or shop. Saved on this device.` | `From your channel insights, shop or website. Saved on this device.` |
| `label[for="salesGoal"]` | `Weekly sales target (optional)` | `Weekly sales or bookings goal (optional)` |
| `.sources > p` | `Starter drafts use your item and channel guidance. Live Muse can write a fresh plan after you enable it below. A post or a sales target does not guarantee sales.` | `Starter drafts use your product or service and channel guidance. Live Muse can write a fresh plan after you enable it below. A post or a goal does not guarantee sales or bookings.` |
| `#insightTitle` & `#resultsSource` count labels | `{clicks} shop clicks · {sales} sales` / `weekly goal: {n} sales` | `{clicks} link clicks · {sales} sales or bookings` / `weekly goal: {n} sales or bookings` |
| `ownStarterPlan()` insight next action | `Share one post on {ch}, then note visits or replies.` | `Share one post on {ch}, then note visits, replies or bookings.` |
| `ownStarterPlan()` link CTA | `See details at {url}.` / `Save this post or reply to ask about it.` | `See details or book at {url}.` / `Save this post or reply to ask about products and bookings.` |
| `ownStarterPlan()` Day 0 / Day 2 / Day 5 captions & tips | Pure shop wording (`what {shop} makes`, `Lead with a clean photo of the item`, `Show materials, a detail, or the item in a real space`) | Product + class/service wording (`what {shop} makes and offers`, `Lead with a clear photo of what you make or offer, then add one close-up detail.`, `Share how it is made or what a session looks like, and who it is for.`, `Show materials, a detail, or people working with you.`) |
| `resetToNeutralToday()` `why_this` | `Start with one item from {shopName}, or bring in items from your website above.` / `Add your website above, choose an item, or enter details manually.` | `Start with one product or service from {shopName}, or bring in pages from your website above.` / `Add your website above, choose a product or service, or enter details manually.` |

### `src/api/static/creator.js`

| Element / Location | Before (treated `both` as pure shop) | After (`business_type: "both"`) |
| --- | --- | --- |
| `document.title` | `Create Your Next Shop Post \| Muse Growth Studio` | `Create Your Next Post \| Muse Growth Studio` |
| `#importProducts` | `Find products` | `Find items & pages` |
| `#saveWebsiteOnlyBtn` | `Save website to my shop` | `Save website` |
| `#sellerName` placeholder | `Your shop` | `Your business or shop` |
| `label[for="sellerName"]` | `Your shop or name` | `Your business or shop name` |
| `#shopUrl` placeholder | `https://your-shop.com` | `https://your-website.com` |
| `#productLink` placeholder | `https://your-shop.com/product` | `https://your-website.com/offer` |
| `#productDescription` placeholder | `What it is, how it’s made, or what it means to you.` | `What this product or service is, how it’s made or offered, and who it’s for.` |
| Step 1 button `[data-step="0"]` | `1 Your product` | `1 Your offer` |
| Step 2 `[data-goal="visit"]` | `Bring people to my shop` / `Show the product and give people a clear next step.` | `Bring people to my website` / `Show your product or service and give people a clear next step.` |
| `#generateButton` (`previewSceneButtonLabel`) | `Preview a product scene` | `Preview a scene` |
| `#reviewedLabelText` | `I’ve compared the image with the original and checked the selected shop, price and wording.` | `I’ve compared the image with the original and checked the selected destination, price and wording.` |
| `#postingPlanNote` | `You can finish with one post. Prices and inventory are not synced between shops; sales and reach are not measured here.` | `You can finish with one post. Prices and availability are not synced automatically; sales, bookings and reach are not measured here.` |

### `src/api/static/first-ad.js`

| Element / Location | Before (fell through to generic/consulting fallback) | After (`business_type: "both"`) |
| --- | --- | --- |
| `#faOutcomeInquiriesDesc` | `Best when you take custom inquiries, book calls, or sell via messages without online checkout.` | `Best when you take custom orders, class bookings, or inquiries via messages without online checkout.` |
| `#faOutcomeVisitsDesc` | `Best when people should read a page, see your work, or book a call first.` | `Best when people should browse your products, classes, or booking pages first.` |
| `#faProductName` placeholder | `e.g., AI growth audit, consultation, or featured product` | `e.g., Featured product, weekend class, or custom order` |
| `#faCta` placeholder | `e.g., Learn more, Send message, Book a call` | `e.g., Shop now, Book a spot, Send message` |
| `#faAudience` placeholder | `e.g., Small business owners looking for marketing help or local buyers` | `e.g., Local shoppers looking for handmade goods, classes, or gifts` |

### `src/api/static/digest.js`

| Element / Location | Before | After (`business_type: "both"`) |
| --- | --- | --- |
| `document.title` | `Weekly competitor digest for small shops \| Muse Growth Studio` | `Weekly competitor digest \| Muse Growth Studio` |

### `src/api/static/progress.html`

- Already clean for `both` (`Clicks / inquiries` and `Orders / bookings`); only bumped `analytics.js?v=20261128-ag4`.

---

## Claude's-File Findings (Not Edited)

Reported for Claude per file-ownership rules (none of these lines were edited):

1. `src/api/static/welcome.html:7`
   - **Current:** `<title>Set Up Your Shop — Muse Growth Studio</title>`
   - **Suggested:** `<title>Set Up Your Business | Muse Growth Studio</title>` (removes shop-only wording and em-dash).
2. `src/api/static/welcome.html:76`
   - **Current:** `Muse words its research and post ideas for what you offer. You can change this later in Edit shop setup.`
   - **Suggested:** `Muse words its research and post ideas for what you offer. You can change this later in Edit setup.` (matches the renamed account menu item).
3. `src/api/static/welcome.html:85`
   - **Current:** `Scan my shop (free · 0 runs)`
   - **Suggested:** `Scan my website (free · 0 runs)` (or swap dynamically when `business_type` is `services` or `both`).
4. `src/api/static/welcome.js:2077`
   - **Current:** `badge.textContent = setupDone ? (onboarding?.business_type === 'services' ? 'Your business' : 'Your shop') : 'Finish setup';`
   - **Suggested:** Treat `'both'` as `'Your business'` (`onboarding?.business_type === 'services' || onboarding?.business_type === 'both' ? 'Your business' : 'Your shop'`).
5. `src/api/static/index.html:6,12,19`
   - **Current:** `Muse Growth Studio | AI marketing help for makers and artists` (title, `og:title`, `twitter:title`).
   - **Suggested:** `Muse Growth Studio | AI marketing help for small businesses` (or similar all-business framing).
6. `src/api/static/index.html:2674`
   - **Current:** `` `${o.business_type === 'services' ? 'Pages include' : 'Products include'}: ${titles.join('; ')}.` ``
   - **Suggested:** Use `'Products and pages include'` when `o.business_type === 'both'`.

---

## Part 2: Every Changed Sentence in `src/services/seller_memory.py`

(`business_type: None` sample artist and `business_type: "services"` `_services_moves` remain byte-for-byte unchanged.)

| Field | Before (`products` & `both`) | After (`products`) | After (`both`) |
| --- | --- | --- | --- |
| `subject_label` fallback | `{business_name} featured work` | `{business_name}'s best seller` | `{business_name}'s best seller` |
| Move A `comp_a_name` fallback | `watched shops` | `watched shops` | `watched businesses` |
| Move A `title` (with price) | `Lead with your {short_price} entry work against {comp_a_name}` | `Lead with your {short_price} entry offer against {comp_a_name}` | `Lead with your {short_price} entry offer against {comp_a_name}` |
| Move A `action` | `...and link straight to your listing.` | `...and link straight to your listing.` | `...and link straight to your product or booking page.` |
| Move A `cta` (no price) | `See listing` | `See listing` | `See options` |
| Move B `title` | `Reach {business_name}'s buyer audience with a ready-to-gift angle` | unchanged | `Reach {business_name}'s audience with a gift or class angle` |
| Move B `action` | `Share {subject_label} on {channel_title} showing how buyers place or gift it in a real home setting.` | unchanged | `Share {subject_label} on {channel_title} showing how people buy, gift, or book it.` |
| Move B `cta` | `Explore gift option` | unchanged | `Explore gift or booking option` |
| Move C `comp_c_name` fallback | `inspiring studios` | `similar shops` | `similar businesses` |
| Move C `title` | `Share your studio story behind {subject_label}` | `Share the story behind {subject_label}` | `Share the story behind {subject_label}` |
| Move C `cta` | `Read studio story` | `Read the story` | `Read the story` |
| Move D `title` | `Invite custom commissions for {business_name}` | `Invite custom orders for {business_name}` | `Invite bookings or custom orders for {business_name}` |
| Move D `action` | `Show {subject_label} on {channel_title} and invite buyers to message for custom sizes without quoting an upfront commission price.` | `Show {subject_label} on {channel_title} and invite buyers to message for custom options without quoting an upfront custom price.` | `Show {subject_label} on {channel_title} and invite people to message about bookings, services, or custom orders.` |
| Move D `cta` | `Message for a custom piece` | `Message for a custom order` | `Ask about bookings or custom orders` |
| Story reason | `Matches your studio storytelling focus` | `Matches your storytelling focus` | `Matches your storytelling focus` |
| Commission/inquiry reason | `Matches your commission goal` | `Matches your custom order goal` | `Matches your goal of more bookings or inquiries` (also triggers on `_SERVICES_INQUIRY_WORDS` for `both`) |
| Missing product fact | `Product not specified. Choose a product or artwork.` | `Product not specified. Choose an item to feature.` | `Offer not specified. Choose a product or service.` |

---

## Part 3: Legal-Page Switch-Only Analytics & Do Not Track Footer Text

- **`src/api/static/analytics.js` (`v=20261128-ag4`):**
  - Added `switchOnly` detection (`data-analytics="switch-only"`). In switch-only mode, `startAnalytics()` exits immediately without calling `/api/v1/analytics/config` or loading PostHog, and clicking `"Turn on analytics"` only clears `muse.analytics.optout.v1` and updates the button label without fetching config or loading PostHog.
  - Added `<script src="/static/analytics.js?v=20261128-ag4" data-analytics="switch-only" defer></script>` to `src/api/static/legal/privacy.html`, `src/api/static/legal/terms.html`, and `src/api/static/legal/refunds.html`.
  - Under Do Not Track (`isDoNotTrack()`), `mountFooterToggle()` appends `<span data-analytics-dnt="1">Analytics off (Do Not Track)</span>` instead of a `<button data-analytics-toggle="1">` reading `"Turn off analytics"`.

| Condition | Before | After |
| --- | --- | --- |
| Footer on `privacy.html`, `terms.html`, `refunds.html` | No analytics switch | `Turn off analytics` / `Turn on analytics` button (`switch-only` mode; 0 `/api/v1/analytics/config` requests, 0 PostHog requests) |
| Footer when browser Do Not Track is enabled | `<button>Turn off analytics</button>` | `<span>Analytics off (Do Not Track)</span>` (plain text, no toggle button) |

---

## Script Versions (`20261128-ag4`)

- `analytics.js?v=20261128-ag4`: `index.html` (script line only), `welcome.html` (script line only), `today.html`, `creator.html`, `first-ad.html`, `digest.html`, `progress.html`, plus `legal/privacy.html`, `legal/terms.html`, `legal/refunds.html` (`data-analytics="switch-only"`).
- `today.js?v=20261128-ag4`: `today.html`
- `creator.js?v=20261128-ag4`: `creator.html`
- `first-ad.js?v=20261128-ag4`: `first-ad.html`
- `digest.js?v=20261128-ag4`: `digest.html`
- Unchanged: `account.js?v=20261128-ag3`, `muse-shell.js?v=20261128-ag3`.
- Updated version pins in `tests/test_legal_links_and_shell_e2e.py`, `tests/test_products_walkthrough_e2e.py`, `tests/test_create_any_business.py`, `tests/test_ad_loop_links.py`, `tests/test_own_competitor_checks.py`, and added `tests/test_both_walkthrough_e2e.py`.

---

## Mutation Checks (3 / 3 Killed & Restored)

1. **Put `"studio story"` back for `products` in `src/services/seller_memory.py`**
   - Command: `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /Users/nav/meta-smb-gtm/.venv/bin/pytest -q tests/test_both_walkthrough_e2e.py -k test_seller_memory_maker_words_by_business_type`
   - Result: **FAILED (exit 1)** — `AssertionError: 'studio story' is contained here` in `test_seller_memory_maker_words_by_business_type`. Restored cleanly with `git checkout -- src/services/seller_memory.py`.
2. **Load PostHog in switch-only mode in `src/api/static/analytics.js`** (removed `switchOnly ||` from `startAnalytics()`)
   - Command: `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /Users/nav/meta-smb-gtm/.venv/bin/pytest -q tests/test_both_walkthrough_e2e.py -k test_both_walkthrough_and_legal_analytics_e2e`
   - Result: **FAILED (exit 1)** — `AssertionError: Legal page fetched config: [.../api/v1/analytics/config]` in `test_both_walkthrough_and_legal_analytics_e2e`. Restored cleanly with `git checkout -- src/api/static/analytics.js`.
3. **Show toggle button under Do Not Track in `src/api/static/analytics.js`** (bypassed `if (isDoNotTrack())` in `mountFooterToggle()`)
   - Command: `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /Users/nav/meta-smb-gtm/.venv/bin/pytest -q tests/test_both_walkthrough_e2e.py -k test_both_walkthrough_and_legal_analytics_e2e`
   - Result: **FAILED (exit 1)** — `AssertionError: Missing DNT span on /` in `test_both_walkthrough_and_legal_analytics_e2e`. Restored cleanly with `git checkout -- src/api/static/analytics.js`.

---

## Verification Gate Results

- **Full `make check` with PGlite:**
  - Command: `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite make PY=/Users/nav/meta-smb-gtm/.venv/bin check`
  - Result: **`ruff check .` passed, `ruff format --check .` passed (379 files), `1065 passed, 0 failed, 0 skipped` (503.47s)** — includes `test_both_walkthrough_e2e.py` (3/3), `test_products_walkthrough_e2e.py` (2/2), `test_services_walkthrough_e2e.py` (1/1), `test_legal_links_and_shell_e2e.py` (2/2), `test_api_calls_per_page_e2e.py` (1/1, ceilings unchanged), and all PGlite SQL tests.
- **Launch account audit:** `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /usr/bin/python3 tests/launch_account_audit.py` → **27 passed, 0 failed**.
- **Launch browser audit:** `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /usr/bin/python3 tests/launch_browser_audit.py` → **20 passed, 0 failed**.
- **Node contracts (10 / 10 passed):**
  - `tests/account_ui_contract.cjs` — PASSED
  - `tests/creator_artist_feedback.cjs` — PASSED
  - `tests/creator_import_sprint.cjs` — PASSED (5/5)
  - `tests/creator_journey_smoke.cjs` — PASSED (7/7)
  - `tests/creator_studio_contract.cjs src/api/static/creator.js` — PASSED
  - `tests/editor_drafts_contract.cjs` — PASSED
  - `tests/muse_shell_resilience.cjs` — PASSED
  - `tests/shared_get_contract.cjs` — PASSED
  - `tests/today_studio_contract.cjs` — PASSED
  - `tests/ui_polish_contract.cjs` — PASSED
