# Open source references before we build (Nov 29)

Claude, for Nav. Each project was checked through GitHub's API on Nov 29 (license file, last
push, language), and folder layouts were read where cited. This pairs with
`INTEGRATIONS_PLAN_NOV29.md`: for each feature, what to study and whether we may copy code.

## The license rule first

- **Muse is `AGPL-3.0-only`** (LICENSE, pyproject). Nav is weighing a private repo.
- **Ideas and architecture can be learned from any project.** Code is different:
  - **Copy code or take dependencies only from permissive projects** (MIT, Apache-2.0, BSD),
    with attribution.
  - **Copyleft projects (GPL, AGPL) are for reading only.** Copying their code would bind those
    parts of Muse to their license for good. A private GitHub repo doesn't remove AGPL duties
    toward the people using the hosted service.
  - **Never copy from source-available licenses or "ee" folders:** Elastic License 2.0 (Nango,
    Airbyte), n8n's Sustainable Use License, and the enterprise folders inside Novu, Dub,
    Activepieces and Twenty.
- **Not legal advice.** Have counsel confirm before copying any copyleft code.

## By feature

| Muse feature | Study | License (Nov 29) | What to take | Copy code? |
|---|---|---|---|---|
| **Competitor checks v2:** price, stock and content changes | **changedetection.io** (Python, active) | Apache-2.0 | Its `processors/` split: `text_json_diff`, `restock_diff` (price and stock), `image_ssim_diff`. Noise filters (ignore text, CSS or JSON selectors), per-watch intervals, notification templates. | Yes, same language. |
| Prices and page context | **extruct**, **price-parser** (Zyte), **trafilatura** | BSD-3, BSD-3, Apache-2.0 | Prices from JSON-LD `Product`/`Offer` data instead of guessing from titles. The main text of a services page for context. | Use as Python dependencies. |
| Marketing automation model: Monday plan, lifecycle email | **Mautic** (PHP/Symfony, release 7.2.3 on Nov 25) | GPL-3.0-or-later | Campaigns are a trigger, then decisions or conditions, then actions with delays (`CampaignBundle/Event`). Do-Not-Contact and frequency rules (`ChannelBundle`). The contact timeline. An integration framework with an auth layer and a sync engine (`IntegrationsBundle/Auth`, `Sync`). | Read only. |
| Lifecycle journeys and digests | **Dittofeed** (TypeScript) | MIT | Journeys as declarative steps (event trigger, wait, send) with segments and templates. The full stack runs ClickHouse, Temporal and Redpanda, so copy the model, not the infrastructure: our lease-based scheduler can run a small journeys table. | Yes, but rewrite small. |
| Digest batching and preferences | **Novu** core (TypeScript) | MIT core plus enterprise folder | A digest engine that batches many events into one message, and subscriber preferences per channel. | Core only. |
| Newsletter sending, if it's ever on our servers | **listmonk** (Go), Keila, Plunk, useSend | AGPL-3.0 | Double opt-in, bounce handling, per-sender rate limits, one simple Postgres schema. Not planned: we draft into the seller's email tool. | Read only. |
| Customer email drafts | **MJML** | MIT | Email markup that renders the same in Gmail and Outlook and pastes into Mailchimp or Klaviyo. | Use as a tool. |
| Tracked links | **Shlink** (PHP), **Umami** (TypeScript); **Dub**, **Plausible** | MIT, MIT; AGPL plus enterprise, AGPL | A redirect writes a click event, which is attributed to a campaign by UTM. Plausible and Umami show cookieless daily-salt visitor hashing, which is what PostHog's cookieless mode does. v1 needs only UTM tags. | Shlink and Umami yes; the others read only. |
| Publishing and post insights, if ever | **Postiz** (TypeScript, about 43k stars) | AGPL-3.0 | One interface per network (`social.integrations.interface.ts`) with about 35 providers, including Instagram, Facebook, Google Business Profile (`gmb`), YouTube and listmonk: authorize, refresh, post, analytics. | Read only. |
| OAuth connectors (Tier 2: Mailchimp, Shopify, Google) | **Activepieces** "pieces"; **Nango**, **Airbyte** | MIT core; ELv2, ELv2 | Token refresh, per-provider rate limits, incremental sync cursors. Activepieces pieces show working API calls for Mailchimp and Shopify. Nango could be bought as a service instead of building token handling. | Activepieces core yes; Nango and Airbyte never. |
| Light CRM for service inquiries, later | **Twenty** | AGPL plus commercial files | The object and timeline model. | Read only. |

## Avoid

- **yt-dlp and youtube-transcript-api:** they scrape YouTube outside its API, which breaks our
  robots.txt rule and YouTube's terms. Use the YouTube Data API only.
- **Running Mautic or another full suite for sellers.** It's a marketer's tool:
  - contacts, forms, landing pages, SMS;
  - PHP, MySQL and cron per instance;
  - Muse would become the sender.

  Muse's seller needs one move a week. Borrow Mautic's campaign and Do-Not-Contact model, not
  the product.

## What this changes in the plan

1. **Competitor checks v2** (new, high value for products sellers): changedetection.io's
   processor model, plus extruct and price-parser for real prices.
   - Price changes: "Claycraft cut mug prices 15%".
   - Back-in-stock and new-page alerts.
   - Trafilatura for services pages.
   - All of it stays inside `scan_guard` and the robots rules.
2. **Monday plan and lifecycle email:** a small journeys table (Dittofeed and Mautic model) run
   by the existing lease scheduler. No Temporal and no ClickHouse.
3. **Customer email drafts:** MJML-rendered HTML.
4. **Tier 2 connectors:** one provider interface (Postiz and Activepieces pattern): authorize,
   refresh, read. Tokens go in the existing encrypted store
   (`ad_connections.py`, `MultiFernet`). Before building, decide whether Nango-as-a-service is
   worth paying for.
5. **Each build brief names the projects to read first** instead of holding a separate study
   phase.
