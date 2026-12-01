# Platform direction: a growth studio powered by Muse, any model, any kind of maker (Dec 1)

> **Plan v2 (Dec 1):** read `docs/launch/PLAN_V2_DEC01.md` first. Where it differs from this doc, it wins.

Nav, Dec 1: "it's also not about or shouldn't be called muse it's just powered by muse right now but
it's a growth studio and if we support BYOK we can let users swap models in the future too vs the
default version ... the system must scale ie it could be a book author or an artist or a craftsman
or a services company as a type of user signup who is trying to drive distribution and competitive
research and channel insights".

This updates `MEMORY_PROFILE_PLAN_DEC01.md`, `VALUE_LOOP_DEC01.md` and `DESIGN_DIRECTION_DEC01.md`.

## 1. The product is the studio; Muse is the engine

- **The working name is "Growth Studio"** until Nav picks the final name. The domain and brand
  mark follow that choice.
- **The seller's pages never speak as "Muse":**

  | Today | Instead |
  |---|---|
  | "Muse checks…" | "We check…" |
  | "What Muse remembers" | "Your profile" |
  | "Muse found…" | "We found…" |
  | "Help Muse fill in the gaps" | "Help us fill in the gaps" |

- **"Powered by Muse"** appears only:
  - in the footer and the About and Privacy pages;
  - beside a generated output, as a small "Made with Muse" (or "Made with <model>" under BYOK).
- **Why it matters:**
  - Sellers trust a studio that works for them, not a model.
  - Muse is a Meta model brand, so a separate product name avoids confusion with it (a naming
    and trademark question for Nav, not legal advice).
- **The rename is a copy pass on seller-facing text only.** Code, routes and env names stay.
  - A test bans "Muse" in seller-facing copy outside the allowed spots, like the banned-words
    list.
  - Owner: Antigravity, after setup v2, with Claude on the home.

## 2. Bring your own key (BYOK): any model, our default stays

- **Default:** the studio runs on Muse (Meta's models) and spends the seller's runs, as today.
- **BYOK:** a seller can add their own key for another provider. Their requests then use that
  model, and **don't** use the studio's runs.
- **Shape:**
  - **One model interface:** `src/clients/models/` with text, vision and image roles.
    `src/clients/meta.py` becomes the default adapter; the others sit behind
    `BYOK_ENABLED=false`.
  - **Prompts:** provider-neutral, with JSON-schema outputs.
  - **Capabilities by provider:** a role a provider lacks (e.g. segmentation) falls back to the
    default or turns off, and the page says so.
  - **Keys** are stored like the ad-account tokens:
    - encrypted with `MultiFernet` in `muse_private`, through service-role RPCs;
    - never returned to the page (last 4 characters only);
    - never logged;
    - checked by one call the seller starts.
  - **Quality gate:** a provider is enabled only after it passes the profile and post evals on
    Hermes's three reference sellers (`hermes-reference-profiles-dec01.md`).
  - **Legal, in the same change:**
    - The privacy page names each provider a seller can choose, and that their data goes to that
      provider (`tests/test_legal_accuracy.py` enforces it).
    - The terms say the seller is bound by their provider's terms.
- **UI:** Settings → "AI model: Default (Muse) · Use my own key". There's no model talk anywhere
  else.
- **Nav decides:**
  - which providers first (one, for a start);
  - whether BYOK is a plan feature;
  - when it ships (it needs SQL and an encryption key, so Nav's OK).

## 3. Any kind of maker: a registry, not branches

- **Today:** wording and moves branch in code per type: `business_type` products, services or
  both, and `creator_kind` art, books, services or mix, through the walkthrough passes in
  `today.js`, `creator.js`, `seller_memory.py` and `digest.js`. That doesn't scale to craftsmen,
  service companies and whatever comes next.
- **Next:** one **business kinds registry** (`data/kinds/<kind>.json`, read by
  `src/services/business_kinds.py`, served by `GET /api/v1/kinds`):

  | Kind | Says | Results | Typical channels | Competitors look like |
  |---|---|---|---|---|
  | Artist | print, original, piece | orders | Instagram, Pinterest, Etsy | similar shops and artists |
  | Author | book, series | copies sold | newsletter, Goodreads, Amazon, Instagram | authors in the genre |
  | Craftsman (furniture, jewelry, pottery, woodwork) | piece, commission, class | orders, commissions | Instagram, Etsy, local markets, Google Business | makers nearby and online |
  | Services (solo) | service, package | inquiries, bookings | LinkedIn, website, Google Business | firms offering the same service |
  | Services company (a team) | service, case study | leads, booked calls | LinkedIn, website, Google | agencies and firms in the niche |
  | Creator (YouTube, podcast, newsletter, social) | video, episode, issue, post | subscribers, views, sign-ups, sponsor inquiries | YouTube, Instagram, TikTok, newsletter, podcast apps | creators in the same niche |
| A mix | from the two kinds chosen | both | both | both |

- **Each kind also carries:**
  - its extraction hints: URL patterns and JSON-LD types;
  - its marketplaces;
  - competitor discovery hints;
  - move templates (stable ids);
  - budget presets;
  - banned claims;
  - a fixture site.
- **The distribution goal is inferred, not asked (Nav, Dec 1).** Nav: "3 could also just be a
  creator we must infer the type of distribution they are looking to drive through the onboarding
  profiling".
  - **The goals:**
    - sales from a shop;
    - bookings or leads;
    - audience growth (followers, subscribers, views);
    - readers and book sales;
    - newsletter sign-ups;
    - sponsor or brand deals;
    - local visits.
  - **Inferred from the profile's evidence:**

    | Evidence on their pages | Goal |
    |---|---|
    | Prices and a cart | sales |
    | A booking or contact form, a services page | leads |
    | A YouTube channel, a podcast feed or a social-first site | audience |
    | Book pages, or Amazon and Goodreads links | readers |
    | A sign-up form | subscribers |
    | A media kit or "work with me" page | sponsors |
    | An address or Google Business link | local |

  - **How it's shown:** setup shows the inferred goal (one, maybe two) as pre-selected chips with
    the evidence: "Looks like you want more sales from your shop (we saw prices and a cart) ·
    Change".
  - **What it drives:**
    - the moves;
    - which channels the weekly pack targets;
    - the result units (orders, bookings, subscribers, copies sold);
    - the budget rules.
  - **It replaces** the manual goal question in "how you work". `onboarding.goal` stays as the
    stored answer.
- **Setup's "What do you make or offer?"** comes from the registry. `business_type` is derived from
  it, so older code keeps working.
- **Migration:** the per-type branches move to the registry one page at a time. Each kind gets a
  fixture and a generated walkthrough test, so adding a kind means data plus a fixture, not code
  in five files.
- **Owners:**
  - Codex: the registry and its API, after the profile (Phase A). It uses the same kinds.
  - Antigravity: moves each page's wording onto it.

## 4. The three things every kind comes for

| Pillar | What the seller gets | Where |
|---|---|---|
| **Distribution** | One weekly pack (the post in their channels' shapes, an email for their list, when and where to share it) | This week (`VALUE_LOOP_DEC01.md`) |
| **Competitive research** | Similar sellers found by kind; what they changed, charge and advertise (Meta Ad Library and Google Ads Transparency links); one move from it | This week, "What changed" |
| **Channel insights** | Which channels work for them (their logged results) and which channels similar sellers use (links on their sites, ad presence, posting cadence); where to spend a small budget | Results |

## 5. Order (no change to the current assignments)

1. Profile (Codex, Phase A) and setup v2 (Antigravity, Phase B). Both already use "kind"; the
   copy in their briefs now says "we", not "Muse".
2. Kinds registry (Codex) and the rename copy pass (Antigravity and Claude).
3. The weekly pack and Results (`VALUE_LOOP_DEC01.md`).
4. BYOK, behind its flag, after Nav picks providers.
