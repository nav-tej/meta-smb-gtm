# One link in, a profile out, posts and ads from it (Dec 1)

> **Plan v2 (Dec 1):** read `docs/launch/PLAN_V2_DEC01.md` first. Where it differs from this doc, it wins.

Nav, Dec 1: "my target user is not the most sophisticated so i want to align on the core points of
value, simplify and add recommendations to the ingestion flow and scrape context from their
existing content to build a memory profile that then drives post and content creation and ads."

Evidence: `docs/launch/DESIGN_REVIEW_DEC01.md`. That design review scores the path from the guest
home to a first post at 15/100 goodwill.

## 1. Three promises (everything else supports these)

1. **"We learn your business from what you already have."** Your website, shop page, book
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
  ("We couldn't read your shop. Add an item yourself"), never a panel of six controls.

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
3. **"Here's what we learned."** The profile, as up to six short cards. Each card shows where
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

### When the pages are too sparse (Nav, Dec 1, decision D2)

Nav: "in case the website or shop page is too sparse we may need a fallback to make this a relevant
onboarding step and be able to prefill or recommend to make it faster and simpler where possible
and just have the user confirm, adjust or add and modify from settings later as context adapts
per user over time."

- **When it shows:** a scan counts as sparse when it finds any of:
  - fewer than 3 items, books or services;
  - no About or story text;
  - no prices for a products seller;
  - a site that blocks reading;
  - no link at all.

  Then step 3 opens with **"Help us fill in the gaps"** before the profile cards.
- **Every gap comes pre-filled, so the seller taps rather than types.** The defaults come from
  "What do you make?", the link's host and whatever the scan did find. Each gap can be confirmed,
  adjusted or added to:
  - **What you make most:** chips such as prints, originals, commissions, classes (art); novels,
    a series, nonfiction, poetry (books); a named service, a package, workshops (services).
  - **Price range:** buckets suggested from any prices found or typical for the kind, plus
    "I'd rather not say".
  - **Who usually buys:** gift buyers, collectors, local people, small businesses, readers of
    <genre>.
  - **Where you sell and post:** the platforms detected, plus common ones.
  - **How you sound:** the four brand tones that exist.
  - **One more link:** an Instagram, Etsy, Amazon author or YouTube link. A second source often
    fills the rest, and Muse reads it the same way.
  - **One sentence in your words** (optional; the existing voice note can fill it).
- **How answers are stored:** as profile entries, `source: user_input`, `status: accepted`. The
  seller sees the same six cards next, now filled.
- **Later:** the **Profile** page (settings, D3) edits everything. The profile adapts over time:
  - a re-scan proposes changes as a diff the seller accepts;
  - logged results and dismissed moves become preference entries;
  - each new source (Instagram, YouTube, a new book page) adds proposals.

  Nothing a seller edited or dismissed is overwritten.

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

## 7. Nav's decisions (answered Dec 1)

- **D1: yes, one Muse Spark summary call per account,** at our cost. Codex builds it behind
  `PROFILE_SUMMARY_LIVE`; Claude turns it on in production after Phase A ships and its checks
  pass. Nav approved that env change with this answer.
- **D2: one link step, plus a pre-filled "fill in the gaps" step when the pages are sparse**
  (section 3). Everything stays editable later in Profile, and the profile adapts over time.
- **D3: yes, after setup v2 lands:** Home, Create, Results, Profile, with Digest folded into Home
  and First ad under Create.
