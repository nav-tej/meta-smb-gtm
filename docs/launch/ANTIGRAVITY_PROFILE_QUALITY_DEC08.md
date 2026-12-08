# Antigravity Report: Profile Quality & Real-Site Scorecard (Dec 8)

Branch: `gemini/profile-quality-dec08` (from `origin/claude/ux-gap-ad-loop-nov17` at `9eb7ba1`, after verifying `origin/gemini/page-copy-dec07` is an ancestor)
Target PR: into `claude/ux-gap-ad-loop-nov17`
Brief: `docs/launch/antigravity-profile-quality-dec08.md`

---

## 1. Real-site scorecard (before and after)

All 6 sites were scanned through the local server's own guarded endpoint (`POST /api/v1/profile/scan` on `127.0.0.1`, honouring `robots.txt` and SSRF limits, with zero live Muse calls). Only Nav's two sites (`nplusalpha.com` and `artofsarabjitsingh.com`) are named or quoted; the four third-party public creator sites are described generically with zero third-party names, URLs or page text in the repository, and their patterns are reproduced by synthetic fixtures under `tests/fixtures/profile_sites/`.

### Site 1: `nplusalpha.com` (Nav's consulting site)

| Area | Before | After |
|---|---|---|
| **Right** | Main offer (`Book a GTM audit`), 3 services (`Fractional VP Marketing + RevOps`, `System build`, `Advisory`), 3 free resources (`Velocity Calculator`, `Outbound Playbook`, `GTM Framework`), audience guess (`B2B SaaS scaling to $100M+ ARR`), clean About story, 2 real client quotes (HeyGen, Egnyte). | All right items preserved; quotes now use a comma with no em dash (`”, HeyGen`, `”, Egnyte`); 6 real blog posts captured cleanly in a separate **Articles you wrote** card (`How HeyGen scaled from $20M to $100M ARR: the GTM playbook`, etc.). |
| **Wrong** | (1) 3 non-result headings shown as `proof.result.1/2/3` in **What people say** (`Five systems behind 5× ARR growth at the leader in AI video`, `How HeyGen scaled from $20M to $100M ARR: the GTM playbook`, `Building Revenue Engines from $1M to $200M+`). (2) Channel value was bare `navtejs` without its platform. (3) **Policies** listed `Contact`. (4) Goal banner lowercased the evidence label (`(we saw service page: fractional vp marketing + revops)`). | **0 wrong.** All 3 non-result headings are out of **What people say**; blog posts sit in **Articles you wrote**; channel reads `LinkedIn · navtejs` on the summary, `/welcome` cards and `/profile`; **Policies** is hidden; Contact sits under **How people reach you**; goal banner reads `Looks like you want more client inquiries (your services page: "Fractional VP Marketing + RevOps")`. |
| **Noise** | None beyond the wrong items above. | None. |
| **Missing** | Individual case-study metric lines from deeper `/case-studies/*` pages (within the 12-page free scan cap). | Unchanged (12-page scan cap). |

### Site 2: `artofsarabjitsingh.com` (Nav's art site)

| Area | Before | After |
|---|---|---|
| **Right** | Business name (`ART OF SARABJIT SINGH`), Instagram handle detected (`@artofsarabjitsingh`). | Business name preserved; channel reads `Instagram · @artofsarabjitsingh`; Contact link sits under **How people reach you**. |
| **Wrong** | (1) Bare channel handle (`@artofsarabjitsingh`) without platform name. (2) **Policies** listed `Contact` (`policy.contact`). | **0 wrong.** Channel names its platform (`Instagram · @artofsarabjitsingh`) and empty **Policies** card is hidden. |
| **Noise** | None. | None. |
| **Missing** | Artworks/books and About story (static HTML gallery pages without `Product`/`Book` JSON-LD or price markup). | Unchanged (static gallery markup without schema). |

### Site 3: Independent author (public creator site)

| Area | Before | After |
|---|---|---|
| **Right** | About story; 4 social channels detected; newsletter signup detected. | About story preserved; all 4 social channels name their platform; 6 real blog articles listed under **Articles you wrote**; Contact moved to **How people reach you**. |
| **Wrong** | (1) 5 bare channel handles with no platform names. (2) Opaque 24-character YouTube channel ID shown verbatim as a handle. (3) A Goodreads quote page (`/quotes/...`) extracted as an author profile. (4) **Policies** listed both `Contact` and a newsletter signup (`policy.newsletter`). (5) 3 blog archive blockquotes attributed as `Quote from Permalink` in **What people say**. | **0 wrong.** Every channel names its platform; opaque YouTube channel ID displays `YouTube · Channel linked`; Goodreads `/quotes/` link is ignored; **Policies** is hidden; all 3 fake `Permalink` quotes are filtered out (**What people say** hidden). |
| **Noise** | None beyond the wrong items above. | None. |
| **Missing** | Individual book listings (no `Book` JSON-LD on scanned pages; removing the false Goodreads `/quotes/` link also removed the incidental `books` kind guess, so setup asks/lets the author confirm). | Same static-page limitation without `Book` JSON-LD. |

### Site 4: Ceramicist / maker (public creator site)

| Area | Before | After |
|---|---|---|
| **Right** | `art` kind inferred; real Shipping and FAQ policies in **Policies**. | Preserved intact: Shipping and FAQ stay in **Policies** (confirming real policies still show); 1 blog entry captured in **Articles you wrote**. |
| **Wrong** | None. | **0 wrong.** |
| **Noise** | About story pulled from a blog feature post when no dedicated `/about` page was in the top 12 URLs. | Unchanged (single-site edge case). |
| **Missing** | Individual ceramics listings and social links (JS-rendered / outside top 12 sitemap pages). | Unchanged. |

### Site 5: Coach (public creator site)

| Area | Before | After |
|---|---|---|
| **Right** | About story; 3 social channels detected. | About story preserved; all 3 channels name their platform (`YouTube · ...`, `Instagram · ...`, `Facebook · ...`) so identical handles across platforms no longer look like duplicates; 6 articles captured in **Articles you wrote**. |
| **Wrong** | 3 bare channel handles without platform names (two identical handles on different platforms looked like duplicates). | **0 wrong** on channels/policies/proof. |
| **Noise** | None. | None. |
| **Missing** | Kind guessed `art` instead of `services`/`creator` because scanned pages matched product/collection URLs without service headings. | Unchanged (single-site edge case). |

### Site 6: Newsletter / YouTube creator (public creator site)

| Area | Before | After |
|---|---|---|
| **Right** | About story; 5 social channels and newsletter signup detected. | About story preserved; all 5 social channels plus `Newsletter` name their platform in **Where you sell and post**; Contact sits under **How people reach you**. |
| **Wrong** | (1) 5 bare handles without platform names (creating duplicate-looking rows across platforms). (2) Opaque 24-character YouTube channel ID shown verbatim. (3) **Policies** listed both newsletter signup (`policy.newsletter`) and `Contact` (`policy.contact`). | **0 wrong.** Every channel names its platform; YouTube ID displays `YouTube · Channel linked`; **Policies** is hidden; `subscribers` goal still inferred. |
| **Noise** | None. | None. |
| **Missing** | Courses/products not structured as `Product`/`Service` schema on top 12 pages. | Unchanged. |

---

## 2. Before and after screenshots (`nplusalpha.com`)

Captured from the local `127.0.0.1` server at 375 px (mobile) and 1440 px (desktop) right after scanning `https://nplusalpha.com/`:

- Before (375 px): `docs/launch/screenshots/profile-quality-dec08/nplusalpha-summary-before-375.png`
- After (375 px): `docs/launch/screenshots/profile-quality-dec08/nplusalpha-summary-after-375.png`
- Before (1440 px): `docs/launch/screenshots/profile-quality-dec08/nplusalpha-summary-before-1440.png`
- After (1440 px): `docs/launch/screenshots/profile-quality-dec08/nplusalpha-summary-after-1440.png`

Visible changes verified in both after screenshots:
1. Summary opens with **n+α Ventures in one look**, showing `Where you sell and post: LinkedIn · navtejs` and `How people reach you: Contact`, with the primary action above the fold at 1440 px.
2. Goal banner reads `Looks like you want more client inquiries (your services page: "Fractional VP Marketing + RevOps")`.
3. **What people say** contains only the 2 real client quotes (no em dashes, no blog/article titles).
4. **Articles you wrote** lists 6 blog posts from `/blog/...` as a separate card.
5. **Policies** card is completely hidden.

---

## 3. Fixes shipped

- **Results vs articles (`src/utils/sitemap.py`, `src/services/seller_profile.py`, `src/services/seller_memory.py`):**
  - `services_signals()` now accepts a heading as `proof.result.N` only when it sits on a `case_studies`/results/testimonials page (`case_studies` bucket or page H1 says so) or states a client outcome (`"Helped X go from..."`, `"3× pipeline growth ... at a ..."`), never on blog pages, article links, or listicle/guide/about headings.
  - Same-origin article links (`/blog/<slug>`, `/articles/<slug>`, `/writing/<slug>`, etc.) and blog listing headings are collected separately into `content.article.N` and rendered in their own **Articles you wrote** card (hidden when empty). Blog article links also skip `_POLICY_PATTERNS` so articles mentioning "delivery" or "returns" never become store policies.
- **Platform-named channels + scorecard fixes on 2+ sites (`src/services/seller_memory.py`, `src/utils/sitemap.py`):**
  - `_format_channel_value()` builds `channels.<platform>` values with the platform name (`"LinkedIn · navtejs"`, `"Instagram · @studio"`) at creation time so `/welcome`, `/profile` and `#wkProfileSummary` all agree.
  - Opaque YouTube channel IDs (`UC[A-Za-z0-9_-]{20,}`) render as `"YouTube · Channel linked"` instead of leaking raw IDs (fixed on 2 sites).
  - `_classify_social_link()` ignores non-author Goodreads paths (`/quotes/`, `/book/`, etc.).
  - `_extract_marked_testimonials()` rejects generic anchor labels (`Permalink`, `Read more`, `Share`, etc.) as testimonial authors.
- **Policies are policies (`src/utils/sitemap.py`, `src/services/seller_profile.py`, `src/services/seller_memory.py`):**
  - `_POLICY_PATTERNS` keeps only `faq`, `shipping`, `returns`, and `custom_orders`.
  - Contact and booking links extract into `contact_links` -> `contact.contact` / `contact.booking` (**How people reach you** under **Where you sell and post** and in `#wkProfileSummary`) while keeping booking evidence for `guess_business_kind()` and `infer_distribution_goals()`.
  - Newsletter links extract into `newsletter_links` -> `channels.newsletter` (keeping `has_email_signup = True` and `subscribers` goal inference) instead of `policy.newsletter` (fixed on 2 sites).
  - Empty **Policies** card stays hidden.
- **Goal banner keeps page's own words (`src/services/seller_profile.py`, `src/api/static/welcome.js`):**
  - `infer_distribution_goals()` formats evidence cleanly with original casing (e.g. `your services page: "Fractional VP Marketing + RevOps"`).
  - `renderGoalBanner()` in `welcome.js` no longer lowercases `evLabel` (`Looks like you want ${goalText} (${evLabel})`), with `welcome.js` version pin bumped to `20261208-pq1`.
- **Copy-audit rows in `src/services/seller_memory.py`:**
  - Row 498: `value=f"“{q_text}”, {q_author}"[:600]` (removed em dash).
  - Row 726: `"why_asked": "Decides whether we lead with commissions, gifts or shop visits."` (`"we"`, never `"Muse"`).
- **Synthetic fixtures & tests:**
  - Added `tests/fixtures/profile_sites/articles_and_channels/` reproducing all scorecard patterns.
  - Added 4 focused tests in `tests/test_memory_profile.py` and extended `tests/test_setup_v2_e2e.py` (consultant fixture at 375 and 1440 px). `tests/test_setup_smooth_e2e.py` stayed green.

---

## 4. Verification gates

| Gate | Result |
|---|---|
| `make check` (`ruff check .`, `ruff format --check .`, `pytest` with `BILLING_PGLITE_DIR`) | **PASS** — `ruff check .` clean, `508 files already formatted`, **1327 passed, 0 failed** |
| `/usr/bin/python3 tests/launch_browser_audit.py` | **PASS** — **20 passed, 0 failed** |
| `/usr/bin/python3 tests/launch_account_audit.py` | **PASS** — **27 passed, 0 failed** |
| Standalone Node `.cjs` contracts (`account_ui_contract`, `creator_artist_feedback`, `creator_import_sprint`, `creator_journey_smoke`, `editor_drafts_contract`, `muse_shell_resilience`, `shared_get_contract`, `today_studio_contract`, `ui_polish_contract`) | **PASS** — **9/9 passed** (plus `creator_studio_contract.cjs`, `portal_demo_smoke.cjs`, and `youtube_purge_sql.cjs` verified inside `pytest`) |

---

## 5. Mutation checks (all 4 proven `rc=1` and reverted)

| # | Mutation | Guard test | Exit code | Reverted |
|---|---|---|---|---|
| 1 | Count article headings as results again in `src/services/seller_profile.py` (`services_signals`) | `pytest tests/test_memory_profile.py -k test_article_headings_never_become_proof_results` | `rc=1` (1 failed) | Yes |
| 2 | Drop the platform from channel values in `src/services/seller_memory.py` (`extract_scan_proposals`) | `pytest tests/test_memory_profile.py -k test_channel_values_always_name_their_platform` | `rc=1` (1 failed) | Yes |
| 3 | Put `"contact"` back in `_POLICY_PATTERNS` in `src/utils/sitemap.py` | `pytest tests/test_memory_profile.py -k test_policies_exclude_contact_booking_and_newsletter` | `rc=1` (1 failed) | Yes |
| 4 | Lowercase `evLabel` again in `src/api/static/welcome.js` (`renderGoalBanner`) | `pytest tests/test_setup_v2_e2e.py -k test_setup_v2_full_browser_flows_at_375_and_1440` | `rc=1` (1 failed) | Yes |
