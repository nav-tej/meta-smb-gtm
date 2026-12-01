# Codex brief: the seller profile from their own pages (Dec 1, Phase A)

> **Plan v2 (Dec 1):** read `docs/launch/PLAN_V2_DEC01.md` first. Where it differs from this doc, it wins.

Coordinator: Claude. This comes **before** `codex-monday-plan-email-nov30.md`: the email's "This
week's post" should come from this profile.

Read first:
- `docs/launch/MEMORY_PROFILE_PLAN_DEC01.md` (sections 3 to 5);
- `docs/launch/DESIGN_REVIEW_DEC01.md`, finding 005;
- `src/models/seller.py` (`SellerMemoryEntry`);
- `src/services/seller_memory.py` (`extract_scan_proposals`, `compute_rescan_diff`);
- `src/api/seller_memory.py` (`/scan`);
- `src/utils/sitemap.py` (`extract_page_metadata`, `extract_ld_json_price`);
- AGENTS.md: the scan guard rules and the Shipping rules.

## Why

Setup reads the seller's website and then forgets almost everything. The memory dialog says "None
saved" under "Observed facts". Nav wants the seller's existing content to become a profile that
drives posts, moves and ads, so a non-marketer checks facts instead of typing them.

## Branch

`codex/memory-profile-dec01` from `origin/claude/ux-gap-ad-loop-nov17` at its tip. Open a PR into
that branch when done (`gh pr create --base claude/ux-gap-ad-loop-nov17`), with nothing left
uncommitted.

## Build

1. **Extraction v2: deterministic, free, through `scan_guard` and the robots rules as today.**
   Extend the page reading so each page also yields, when present:
   - **Images:** `og:image`, plus product, book and service JSON-LD (name, price or price range,
     image, availability, ISBN, author, `@type`).
   - **Story:** the About or story page (path or nav link named about, story, bio or "meet"): its
     first three paragraphs, trimmed to 600 characters.
   - **Proof:** testimonials only when marked up (`blockquote` with a cite or author nearby,
     `Review` JSON-LD, or elements named review or testimonial). Keep the exact text and the
     author or source, and the page URL.
   - **Channels:** social links (Instagram, Facebook, TikTok, YouTube, LinkedIn, Pinterest,
     Substack, Goodreads, Amazon author) from links on the page.
   - **Policies:** FAQ, shipping, returns, custom orders and booking or contact links (link and
     heading only).
   - **Limits:** a cap per page and per scan, so documents stay under the workspace size limits.
     Never fetch a page the robots rules forbid.
2. **Proposals.** `extract_scan_proposals` turns those into `SellerMemoryEntry` items with:
   - `source: shop_scan`, `source_url`, `scan_date`;
   - `status: proposed`;
   - `confidence: observed` (or `inferred` for anything derived).

   **Keys by card:**

   | Card | Keys |
   |---|---|
   | What you sell | `offer.item.<n>` (title, price, image, url as structured fields), `books.<n>` (`creator_kind` books), `services.<n>` |
   | What makes you different | `story.about` |
   | What people say | `proof.quote.<n>` |
   | Where you sell and post | `channels.<platform>` |
   | Policies | `policy.<kind>` |

   - **Existing rules:** re-scans go through `compute_rescan_diff` as now.
   - **Never overwrite:** an entry the seller edited (`seller_edited`) or dismissed.
3. **The profile API.**
   - **`GET /api/v1/profile`:** signed in, owner checked. It returns:
     - the cards (sections, each with entries and their status);
     - `recommendations` (below);
     - `summary` (below; null when off).
   - **`POST /api/v1/profile/entries/<id>`:** accept, edit or dismiss one entry, with version
     and owner checks like other workspace writes.
   - **Reuse:** the memory entries already in the workspace document. No new table.
4. **Recommendations: plain rules, no model call, at most 3.**
   - **First post:** the best item, meaning one with a photo, a price and a title.
   - **One fix,** in priority order:
     1. items without a price;
     2. no About story;
     3. Instagram (or the seller's main channel) not linked from the site;
     4. no email sign-up link;
     5. items without photos.
   - **One source to add:** an Instagram or YouTube not yet given, or "watch 2 similar sellers"
     when none are watched.
   - **Wording:** each one is a plain sentence plus an action
     (`{"kind","title","detail","action":{"label","href"}}`), worded for `creator_kind`.
5. **The summary, behind `PROFILE_SUMMARY_LIVE=false`.** Nav approved it (D1, Dec 1);
   Claude turns the flag on in production after this ships and passes its checks.
   - **When on:** one Muse Spark call per account, ever (re-runs only by the seller's request,
     then counted as a run). It writes "who it's for", three voice traits and "what makes you
     different".
   - **Input:** only the extracted text, wrapped as untrusted content.
   - **Output:** each line must cite one of the source URLs; drop any line that doesn't. Stored as
     `interpretation` entries, `confidence: inferred`, `status: proposed`.
   - **When off:** `summary` is null and nothing calls Muse. Tests prove both, with a fake
     client only.
6. **Gaps and pre-filled suggestions (Nav's D2).**
   - **`GET /api/v1/profile` also returns `completeness`:**
     - `sparse`: true or false;
     - `gaps`: a list of `{key, question, suggestions[], multi, allow_other}`.
   - **Sparse:** any of the following is true:
     - fewer than 3 items, books or services;
     - no About text;
     - no prices for a products seller;
     - the site was blocked or not given.
   - **Suggestions are pre-filled, never invented facts:**
     - chips worded for `creator_kind` (art, books, services, mix);
     - price buckets from found prices, else plain ranges plus "I'd rather not say";
     - audiences and platforms (the detected ones first);
     - the four brand tones;
     - "add one more link".
   - **The inferred distribution goal (Nav, Dec 1):** `GET /api/v1/profile` also returns
     `goal_inference`:
     - `{goals: [{goal, confidence, evidence: [{label, source_url}]}]}`;
     - goals: `sales`, `leads`, `audience`, `readers`, `subscribers`, `sponsors`, `local`.
     - It's derived by plain rules from extracted evidence (cart and prices, booking or contact,
       YouTube or podcast or social-first, book pages, sign-up form, media kit, address).
     - The kind list includes `creator`.
     - The seller's confirmed choice is stored in `onboarding.goal`.
   - **Answers** post to `POST /api/v1/profile/answers` and become entries with
     `source: user_input`, `status: accepted`.
   - **Over time:** a later scan of a second link (Instagram, Etsy, YouTube) adds proposals the
     same way. Logged results and dismissed moves may add `preference` entries.
     - Never overwrite what the seller set.
7. **Feeding the existing consumers (server side only).**
   - `rank_seller_recommendations` may use accepted `offer.*`, `story.about` and `books.*` facts.
     Keep move ids stable.
   - `POST /api/v1/content-plan` may take the accepted voice traits and samples for an own
     workspace.
   - **Never:** a proposed or dismissed entry, the sample shop, or invented text.

## Rules

- **No hosted calls:**
  - no live Muse calls (fakes only);
  - no SQL;
  - no env, Vercel or Supabase changes.
- **Content rules:**
  - Crawled content is untrusted data.
  - Never invent reviews, prices, ratings, sales or audiences.
- **Calls per page:** `tests/test_api_calls_per_page_e2e.py` ceilings do not go up. If setup needs
  `GET /profile`, replace a call; don't add one.
- **Scope:**
  - Edit only the files listed in "Read first" (plus `src/api/main.py` to register the route),
    your new files and your tests.
  - Ask Claude before touching `welcome.js`, `index.html` or the editors' JS. Antigravity
    builds the UI on your API in Phase B.

## Tests (offline)

- **Fixture sites:** three local fixture sites in `tests/fixtures/`, built from public
  structures, not copied pages:
  - an art shop with product JSON-LD, an About page, two marked-up testimonials and an Instagram
    footer link;
  - a consultant with services, a booking link and a LinkedIn link, and no prices;
  - an author with three Book JSON-LD pages, a Goodreads link and a newsletter link.
- **Per fixture:** the expected cards and the three recommendations.
- **Sparse fixture:** a sparse site (one page, no prices, no About) returns `sparse: true`, its gaps
  and pre-filled suggestions. Answering them yields accepted `user_input` entries, and a re-scan
  leaves them alone.
- **Never invented:**
  - no quote without markup;
  - no price that isn't on the page;
  - dismissed entries stay dismissed after a re-scan;
  - seller edits survive a re-scan.
- **The summary flag:** off means no Muse call and `summary: null`. On (fake client) means each
  line cites a source, and uncited lines are dropped.
- **Safety:** the robots and SSRF rules still hold (reuse the existing scan guard tests).

## Mutation checks (each must fail, then restore)

1. Accept a testimonial with no markup.
2. Overwrite a seller-edited entry on re-scan.
3. Call Muse with `PROFILE_SUMMARY_LIVE` off.
4. Keep a summary line with no source URL.

## Report

`docs/launch/CODEX_MEMORY_PROFILE_DEC01.md`:
- the API shape, with an example response for each fixture;
- what each card holds;
- the run, gate (`BILLING_PGLITE_DIR` set), both audits, 8 contracts and the 4 mutations.
