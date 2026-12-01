# One link in, a profile out, posts and ads from it (Dec 1)

Nav, Dec 1: "my target user is not the most sophisticated so i want to align on the core points of
value, simplify and add recommendations to the ingestion flow and scrape context from their
existing content to build a memory profile that then drives post and content creation and ads."

Evidence: `docs/launch/DESIGN_REVIEW_DEC01.md`. That design review scores the path from the guest
home to a first post at 15/100 goodwill.

## 1. Three promises (everything else supports these)

1. **"Muse learns your business from what you already have."** Your website, shop page, book
   pages, YouTube or Instagram become your profile. You check it; you don't fill it in.
2. **"Every week, one post ready to copy, in your words."** It uses your item, your photo, your
   sentences and your link.
3. **"And one thing to do next."** One move, from what similar sellers are doing and what your
   own pages are missing. Ads help is the same move, turned into an ad.

**Copy rules on the seller's first screens:**
- Never "run", "crawl", "watchlist", "digest", "handoff", "placement" or a model name.
- Costs read "Free", or "Uses 1 of your 3 analyses".

## 2. Simplify (what goes, what merges)

- **Setup:** four steps become one required step (one link and "What do you make?"). Then a
  profile to check, then three recommendations.
  - Socials, competitors and weekly time become suggestions inside the profile ("Add your
    Instagram so posts match it", "Muse found 3 similar sellers. Watch them?").
- **Home** (own workspace):
  - "This week's plan" leads with the post: the move and the post in one row, then the result,
    then "What changed" as a quiet row.
  - The Research / Create / Improve / Iterate tiles and "My actions" are the sample's teaching
    loop: hidden for a seller with a profile.
  - A small "What Muse knows about you · Edit" card replaces "Your context".
- **Nav** (Nav decides, D3):
  - Home, Create, Results, Profile.
  - "Digest" folds into Home's "What changed".
  - "First ad" becomes "Turn this post into an ad" inside Create.
- **Create (`/today`):** opens on the post built from the profile. A failed import is one line
  ("Muse couldn't read your shop. Add an item yourself"), never a panel of six controls.

## 3. The new setup (ingestion with recommendations)

1. **"Where can Muse see your work?"** One field that takes any of these:
   - a website;
   - an Etsy, Shopify, Amazon author or Bookshop page;
   - a YouTube channel;
   - an Instagram handle.

   Plus "What do you make?" (art, books, services, a mix), guessed from the link and easy to
   change. One button: "Read my pages (free)".
2. **While it reads (10 to 20 s): show what it finds, line by line.** For example:
   - "Found 14 prints with prices"
   - "Found your About page"
   - "Found Instagram @wildmeadow"

   Never a spinner alone. If a site blocks reading, say so in one line and offer "Add my items
   myself".
3. **"Here's what Muse learned."** The profile, as up to six short cards. Each card shows where
   it came from (a link) and three actions: **Looks right / Edit / Remove**.
   - **What you sell:** the top items with photo, price and link (books for authors, services
     for consultants).
   - **Who it's for:** a guess, labelled as one, from the seller's own words.
   - **How you talk:** three traits, plus two of the seller's own sentences, quoted.
   - **What makes you different:** from the About or story page.
   - **What people say:** real quotes found on the seller's pages, with the page. Never
     invented; the card is hidden when none are found.
   - **Where you sell and post:** links and handles.
4. **"Three things to start with"** (recommendations):
   - **Your first post:** "<best item> as a gift idea" → "Make this post" (opens Create,
     filled in).
   - **One fix that helps sales**, from what the pages are missing, for example:
     - "2 of your 14 prints show no price";
     - "Your Instagram isn't linked from your site";
     - "No About story: add 3 sentences";
     - "No way to get updates by email".
   - **One source to add:** "Add your YouTube channel / Instagram so posts sound like you", or
     "Watch 2 similar sellers".
5. **Done:** the home, with the post ready.

## 4. The profile (reuse what exists)

- **The data:** `SellerMemoryEntry` (`src/models/seller.py`) already has:
  - `kind`: observation, interpretation, preference or goal;
  - `source` (`shop_scan`), `source_url`, `confidence` and `status` (proposed, accepted,
    dismissed);
  - `/seller-memory/scan` and the "What Muse remembers" dialog.

  The profile is those entries grouped into the six cards above by `key` prefix (`offer.*`,
  `audience.*`, `voice.*`, `story.*`, `proof.*`, `channels.*`, plus `books.*` / `services.*`).
- **Proposed until confirmed:** scan results stay `proposed` until the seller taps
  "Looks right". Only `accepted` entries drive posts and ads; `proposed` entries can fill a
  draft but are labelled.
- **Extraction, deterministic and free, always on:** through `scan_guard` and the robots rules,
  as today.
  - page titles and meta descriptions;
  - product and book JSON-LD (name, price, image, availability, ISBN);
  - `og:image`;
  - the About or story page's first paragraphs;
  - testimonials marked up as quotes or reviews, with author;
  - social links;
  - FAQ, shipping, custom-order and booking links;
  - the YouTube import that already exists (API key).
- **Summary, one Muse Spark call per new account:** "who it's for", the voice traits and "what
  makes you different", written only from the extracted text, each line citing a source URL.
  - **Paid by us, not the seller's runs:** this is Nav's decision **D1**, so it's behind
    `PROFILE_SUMMARY_LIVE=false` until Nav says yes.
  - **Without it:** the profile shows the deterministic cards only.
- **Recommendations: plain rules over the profile, no model call.** Missing price, missing About,
  missing social link, items without photos, no email sign-up. The best first-post item is the
  one with a photo, a price and a title.

## 5. How the profile drives posts, content and ads

- **Create (`/today`):** fills in from accepted entries only.
  - **Item:** the top profile item.
  - **Opening line and words:** use the voice samples and traits.
  - **Link:** the item's page.
  - **Proof line:** only from accepted quotes.
- **Moves (`rank_seller_recommendations`):** use profile facts, for example:
  - "share an excerpt you choose" when book pages exist;
  - "tell the story behind X" when an About story exists;
  - "add prices" when prices are missing.
- **Ads (First ad, then "Turn this post into an ad"):**
  - the audience is filled from accepted "Who it's for";
  - the creative is this week's post;
  - the budget wording is plain.

  Read-only Meta rules unchanged; Muse never posts or runs ads.
- **Custom post (`/create`):** `brand_notes` take accepted entries as facts.
- **Monday plan email (Codex, queued):** "This week's post" comes from the profile.

## 6. Who does what

| Phase | Owner | Brief |
|---|---|---|
| A. Extraction v2, profile API, recommendation rules (deterministic; summary behind a flag) | Codex | `codex-memory-profile-dec01.md` |
| B. Setup v2 screens, and Create opening on the profile's post | Antigravity, after the author walkthrough | `antigravity-setup-v2-dec01.md` |
| C. Home: post first, profile card, teaching loop hidden for own sellers, a DESIGN.md and type pass | Claude | this plan |
| Ground truth: expected profiles for the three reference sellers, and a teardown of three onboarding flows | Hermes | `hermes-reference-profiles-dec01.md` |

**Order:**
- **Phase A** first: Codex, as soon as its usage returns (ahead of the Monday email). If Codex
  stays out, Claude takes it.
- **Phase B** builds against A's API and fixtures; it can start on fixtures while A lands.
- **Phase C** starts now.

## 7. Nav's decisions

- **D1:** one Muse Spark summary call per new account, paid by us, so the profile has "who it's
  for", voice traits and "what makes you different" on day one.
  - **Recommended:** yes. It's about one call per sign-up, capped and logged.
  - **Alternatively:** deterministic cards only until the seller spends a run.
- **D2:** setup goes to one required step (link and kind); socials, competitors and time move
  to suggestions. **Recommended:** yes.
- **D3:** nav becomes Home, Create, Results, Profile, with Digest folded into Home and First ad
  under Create. **Recommended:** yes, after Phase B.
