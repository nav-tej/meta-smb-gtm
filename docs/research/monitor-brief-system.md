# Watchlist Monitor & Daily Brief System

## Purpose

The monitor tracks competitor changes over time (new listings, removed listings, price updates, ad activity) and the daily brief assembles those signals — plus performance trends and competitor intelligence — into a single "Your Daily Growth Brief" delivered to `/today`. The brief is read-only: no LLM calls, no credits spent ([src/services/competitor_monitor.py](src/services/competitor_monitor.py), [src/services/daily_brief.py](src/services/daily_brief.py)).

## Competitor Monitor

The monitor runs on a schedule (cron or manual trigger). For each watched shop, it:

1. **Crawls** the shop's public sitemap or profile page using the same SSRF-guarded crawler as Competitor Intel (`src/utils/sitemap.py`)
2. **Compares** the current snapshot against the previous one (saved as `snapshots/<slug>.json`)
3. **Records** changes as typed events: `new_listing`, `removed_listing`, `price_change`, `ad_new`, `ad_stopped`
4. **Logs** to `changelog.json` (newest runs first), keeping up to 60 runs and 20 changes per kind

The watchlist is defined as a list of `(name, url, where, snapshot_file)` tuples. In the sample data, the watchlist includes four sellers: SikhiArt.com (own shop), Gurinderpreet Kaur (Fine Art America), Manjot Singh Sachdeva (Fine Art America/Pixels), and Gurdish Pannu (Saatchi Art) ([src/services/competitor_monitor.py](src/services/competitor_monitor.py)).

### Storage

- **Local**: `MONITOR_DIR` holds `changelog.json` and `snapshots/<slug>.json`
- **Vercel**: files live in per-instance `/tmp` (ephemeral)
- **Supabase**: routes mirror files to the private `muse-state` bucket via `durable_state.py`, so history survives new instances

### Crawling parameters

- `CRAWL_MAX_URLS = 300` per check
- `CRAWL_TITLE_FETCHES = 8` concurrent title extractions
- `CHECK_TIMEOUT_SECONDS = 120.0`
- `MAX_RUNS_KEPT = 60`, `MAX_CHANGES_PER_KIND = 20`

### Ad monitoring

When `META_ADS_ACCESS_TOKEN` is set, the monitor compares active ads through the Meta Ad Library. Without a token, ads are reported as "not checked" — never guessed or inferred.

### Change model

```
ListingChange {
  kind: new_listing | removed_listing | price_change
  url: str
  title: str
  before: str | None   # e.g., old price
  after: str | None    # e.g., new price
}
```

`ad_new` and `ad_stopped` changes come from the Ad Library and use `SocialAdSummary` models (ad ID, page name, platforms, days running, headline, body excerpt) from `src/models/intel.py`.

### OSS inspiration

The monitor's snapshot-diff pattern maps closely to `changedetection.io`'s processor model (Apache-2.0), which splits diffs into `text_json_diff`, `restock_diff` (price/stock), and `image_ssim_diff` with noise filters and per-watch intervals. The project's approach to per-change detection — snapshot comparison rather than stream processing — is directly applicable ([docs/launch/OSS_REFERENCES_NOV29.md](docs/launch/OSS_REFERENCES_NOV29.md)).

## Daily Brief

The brief for `/today` is assembled from four sources. It is built at most once per day, cached per UTC day, and refreshed only when inputs change ([src/services/daily_brief.py](src/services/daily_brief.py)):

### 1. Watchlist status

Each competitor from the watchlist is shown with a status:
- `new`: first time seeing this competitor
- `first`: first check ever (no prior snapshot)
- `fresh`: checked recently with no changes
- `changed`: has new listings, removed listings, or price changes

### 2. Overnight changes

From the monitor's changelog: new listings, price updates, and ad changes logged in the last 24 hours. Each change shows the kind, URL, title, and before/after values where applicable.

### 3. Performance trends

Deterministic metrics from the sample campaign export (synthetic data, labeled as such), computed in Python by the Bid Advisor. Shows:
- Top-performing ad sets (highest ROAS)
- Ad sets needing attention (highest CPA, fatigue signals)
- Budget pacing trends

### 4. Top 3 actions

Ranked moves derived from the signals above. Each action has:
- `title`: the suggested action
- `reason`: why this move matters now
- `href`: link to the relevant page
- `impact`: high/medium/low

A "focus of the day" is the single highest-impact action.

## Brief caching

The brief is cached per UTC day. `refresh=True` rebuilds only when inputs changed (new monitor run or fresh analysis). Each section falls back to saved data independently, so one bad input never breaks the brief.

```python
BRIEF_VERSION = 2
SAMPLE_CAMPAIGN = Path("data/samples/sarabjit_singh_campaign.json")
```

## Brief model

```
DailyBrief {
  watchlist: list[WatchItem]
  overnight_changes: list[OvernightChange]
  performance_trends: list[PerformanceNote]
  top_actions: list[DailyMove]
  focus_of_day: str
  version: int
}
```

## Layering

```
/api/daily_brief.py (route: GET /today/brief)
  → daily_brief.py (service: assemble brief from cached/monitored data)
    → competitor_monitor.py (service: crawl → diff → change log)
    → result_cache.py (service: 24h TTL route-level caching)
    → accounts.py (service: AccountSession, workspace loading)
  → intel.py (Pydantic models: SitemapEntry, CompetitorBrief, SocialAdSummary)
```

## Security

- Same SSRF guards as Competitor Intel (`src/utils/sitemap.py`)
- No LLM calls in the brief path — reading never spends credits
- Ads are never guessed; if `META_ADS_ACCESS_TOKEN` is missing, ads are reported as unchecked
- Per-host rate limiting and polite crawling

## OSS inspiration

The digest batching model draws from Novu (MIT core), which batches many events into one message with subscriber preferences per channel. The key insight: a small `changelog.json` with newest-first ordering mirrors Novu's approach of accumulating events and emitting them as a single digest. Dittofeed (MIT) inspires the declarative journey model — events trigger, waits happen, then actions fire — but our implementation is a simple changelog table, not a full workflow engine ([docs/launch/OSS_REFERENCES_NOV29.md](docs/launch/OSS_REFERENCES_NOV29.md)).
