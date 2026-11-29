# Competitor Intelligence System

## Purpose

Flow 1 turns a competitor's public web presence into a structured `CompetitorBrief` that tells a seller what their competitor is investing in and where there are gaps to exploit. The flow does three things: discover URLs, compute deterministic signals in Python, and feed those signals to Muse Spark for recommendations ([AGENTS.md §4](AGENTS.md)).

## Three discovery modes

The service accepts three kinds of input, each with a different crawl strategy (`src/services/competitor_intel.py`):

1. **Site root** (`shop.example.com`): fetch `robots.txt` → `/sitemap.xml` → `/sitemap_index.xml`, recursing through indexes up to three levels deep. A single sitemap produces `SitemapEntry` objects (`loc`, `lastmod`, `priority`) typed into URL buckets (`products`, `listings`, `collections`, `blogs`, `pages`, `other`).

2. **Marketplace profile** (`fineartamerica.com/profiles/<artist>/...`): read one page, extract `<a href>` links belonging to the artist, discard site-wide sitemaps. This avoids crawling the entire marketplace.

3. **Pasted URL list**: accept a list of URLs directly, optionally alongside a site root or profile.

All modes honor `robots.txt` and respect SSRF guards (`src/utils/sitemap.py`): the crawler resolves each host, rejects private/loopback/link-local/metadata IP ranges, re-checks on every redirect, and caps response sizes at 10 MB per sitemap ([src/utils/sitemap.py](src/utils/sitemap.py)). XML is parsed with `defusedxml`, never `xml.etree` directly on fetched content.

## Signal computation

After discovery, the service computes deterministic Python metrics before any LLM call:

- **URL count by bucket** (using `Counter` from the standard library)
- **Last-modified recency buckets** (30-day, 90-day windows via `timedelta`)
- **Publishing cadence** (median days between updates per bucket)
- **Category growth** (new URLs appearing in `collections` and `products` over time)
- **Seasonal signals** (URLs with keywords like "holiday", "gift", "valentine" in their last-modified context)

These computed numbers are passed to the LLM — no arithmetic happens in prompts. The LLM receives a structured summary, not raw XML.

## Brief generation

The service sends URL+title batches to Muse Spark 1.3 (`src/clients/meta.py`) and asks for a structured `CompetitorBrief`:

```
"Produce a CompetitorBrief with: signals (computed in Python),
 gaps the seller can exploit, 3-5 concrete content or listing ideas,
 each idea with a one-line 'why'."
```

The response is parsed with `CompetitorBriefLLMOutput.model_validate_json(...)`, with one retry on validation failure ([AGENTS.md §6](AGENTS.md)).

## Platform notes

- **Shopify**: `/sitemap.xml` is an index of product/collection/blog sitemaps; the crawler recurses into the index automatically.
- **Etsy / FineArtAmerica**: shops may not have per-shop sitemaps. The service falls back to crawling the shop's listing pages politely using HTML `<title>` and `<a>` extraction, or accepts a pasted URL list.
- Fixture sitemaps live in `tests/fixtures/` for each platform shape.

## Security posture

The crawler treats all fetched content as untrusted:

- XML parsed with `defusedxml` to guard against billion-laughs and external entities
- SSRF protection: only `http`/`https`, resolve host, refuse private ranges, re-check on redirect ([src/utils/sitemap.py](src/utils/sitemap.py))
- Response size caps: 10 MB per sitemap, 64 KB for HTML `<head>`, 512 KB for product pages
- Polite crawling: honor `robots.txt`, send `CRAWLER_USER_AGENT`, rate-limit per host
- Prompt injection: competitor page content is wrapped in delimiters, labeled untrusted, never triggers tool calls ([AGENTS.md §10](AGENTS.md))

## OSS inspiration

`changedetection.io` (Apache-2.0) informs the processor split for diffing content: `text_json_diff`, `restock_diff` (price/stock), `image_ssim_diff`. Noise filters use CSS or JSON selectors, per-watch intervals, and notification templates. The project's approach to per-change detection maps closely to the monitor's snapshot-diff pattern. Price extraction borrows from `extruct` (BSD-3) and `price-parser` (Zyte, BSD-3), reading `Product`/`Offer` JSON-LD data rather than guessing from titles ([docs/launch/OSS_REFERENCES_NOV29.md](docs/launch/OSS_REFERENCES_NOV29.md)).

## Layering

```
/api/intel.py (route: POST /analyze-competitors)
  → competitor_intel.py (service: crawl → signals → brief)
    → sitemap.py (utils: fetch, parse, SSRF guard)
    → meta.py (client: Muse Spark chat_structured)
  → intel.py (Pydantic models: CompetitorBrief, CompetitorSignals, SitemapEntry)
```
