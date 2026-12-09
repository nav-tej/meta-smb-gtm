# Antigravity: scan pages in linear time (Dec 8, round 3)

## Start only from

Your plain-pages work (`43d0d84`) is merged into integration as `c8b6133`. Start from the current
tip only if this prints `ready`:

```bash
git fetch origin && git merge-base --is-ancestor 43d0d84 origin/claude/ux-gap-ad-loop-nov17 && echo ready
```

Branch: `gemini/linear-scan-dec08` from that tip. Open a PR into `claude/ux-gap-ad-loop-nov17`.

## Why

The free profile scan is public (`POST /api/v1/profile/scan` and the setup scan need no sign-in).
It parses every fetched page with regular expressions. Several of them have the shape
`<tag[^>]*>…(.*?)…`, and a few nest one unbounded run inside another. On a crafted page, each
starting `<tag` rescans to the end of the page, so time grows with the square of the page size.

Claude measured `extract_page_metadata(html, page_url=…)` on this Mac. Each page is one tag
shape repeated, with no closing `>`:

| Shape (64 KB, `page_url` …/about) | Production (`6a78fcc`) | After plain pages (`c8b6133`) |
|---|---|---|
| `<div ` | 5.9 s | 7.3 s |
| `<div class="` | 4.2 s | 7.8 s |
| `<li ` | 6.8 s | 6.8 s |
| `<li class="` | 4.6 s | 4.7 s |
| `<nav ` | 2.5 s | 5.2 s |
| `<header `, `<footer ` | 1.6 s each | 3.2 s each |
| `<a ` | 4.6 s | 4.7 s |
| `<figure `, `<section `, `<article ` | about 3.2 s each | about 3.2 s each |
| `<script ` | 3.2 s | 3.2 s |
| `<style ` | 1.8 s | 1.8 s |
| `<button ` | 0.9 s | 0.9 s |
| `<h1 `, `<h2 `, `<h3 ` | 0.3 s each | 0.6 s each |
| `<img`, `<meta`, `<span`, `<link`, `<ul`, `<main`, `<picture`, `<source` | 0.00 s | 0.00 s |

| Shape (128 KB) | Production | After plain pages |
|---|---|---|
| `<nav ` (the nav/header/footer strip) | 9.4 s | 19.3 s (the strip now runs twice) |
| `<div class="bio bio …` (unclosed quote, `_PARAGRAPH_DIV_RE`) | 0.01 s | 16.4 s |
| `<p ` | 1.6 s | 1.6 s |

**Why it matters:**
- Subpages are capped at 512 KB (`MAX_PRODUCT_PAGE_BYTES`), so a single page can run past the
  300-second function timeout.
- The parse is CPU-bound on the event loop. The 20-second crawl timeout can't fire while it runs,
  and other requests on the same instance wait.
- Vercel bills active CPU, so the cost is real.

This was already true in production before your branch. Fixing it is now the most useful work in
the code you know best.

## Do

1. **Make every parse of fetched HTML linear in the page size.** That covers:
   - `extract_page_metadata` and everything it calls: story, About section, gallery items, book
     links, headings, CTAs, testimonials, JSON-LD, links, socials;
   - anything else the profile scan, `/ingest-storefront` and competitor checks run on fetched
     HTML.
2. **Suggested ways** (your call):
   - **A single `html.parser.HTMLParser` pass** (linear, already used by `_MiniDOMBuilder`) that
     the extractors read from.
   - **Where a regex must stay:**
     - stop each run at the next tag (`[^<>]` instead of `[^>]`);
     - never nest unbounded runs;
     - give lazy bodies a stop at the next opening tag.
   - **Atomic groups or possessive quantifiers** are fine: production requires Python ≥ 3.11
     (`pyproject.toml`).
   - **Replace the nav/header/footer strip** (`<(?:nav|header|footer)\b[\s\S]*?</…>`, used three
     times) with one left-to-right pass over its opening and closing tags.
3. **Keep the results the same:**
   - every fixture under `tests/fixtures/profile_sites/` and every existing scan test;
   - the six-site scorecard from `ANTIGRAVITY_PLAIN_PAGES_DEC08.md`: rerun it locally and keep
     0 wrong on all six.
4. **Don't change** the 12-page cap, `robots.txt` handling, SSRF checks, rate limits, the scan
   admission, or what the scan saves.

## Tests

- **New `tests/test_scan_parse_linear.py`:**
  - every shape above, each tag in a table both with and without `class="`, at **512 KB**;
  - also `<div class="bio …` with an unclosed quote, `<nav` without a close, and `<!--`
    without a close;
  - each must finish `extract_page_metadata` in **under 1.5 s**, and the gallery path
    (`page_url` ending `/gallery.html`) too;
  - plus a whole fixture-site scan where one page is hostile, finishing in under 10 s.
  - Use `time.perf_counter()` and allow headroom; don't make it flaky.
- **A small benchmark script** (your choice of name under `scripts/`) that prints the tables above
  before and after, for your report.
  - **How Claude measured:** each shape repeated to the size with no closing `>`, wrapped in
    `<html><body>…</body></html>`, then one `extract_page_metadata(html,
    page_url="https://seller.example/about")` call.
  - Pages under 0.15 s aren't worth listing.

## Mutations (each must fail a test, then revert)

1. **Put the old nav/header/footer regex back:** the 512 KB `<nav` case fails.
2. **Put the old `_PARAGRAPH_DIV_RE` back:** the unclosed-quote case fails.
3. **Drop the About-section fallback:** an existing story fixture fails.
4. **Let the gallery extractor read `nav` items:** the static gallery fixture fails.

## Rules

- Local server only (127.0.0.1). No SQL, env, Vercel or live Muse calls.
- Scans honor `robots.txt`.
- No third-party site text in the repo: only Nav's two sites may be named or quoted.

**Your files:**
- `src/utils/sitemap.py`;
- `src/services/seller_profile.py`;
- the scan parts of `src/services/seller_memory.py`;
- `src/services/competitor_intel.py` only where it parses fetched HTML;
- tests, fixtures and the benchmark script.

**Not yours this round:**
- Codex's files: `scripts/creator_test_report.py`, `scripts/release_check.py`, `src/api/*.py`
  messages, `src/services/lifecycle_email.py`, `research_run.py`, `usage_meter.py`, the SQL;
- Claude's: `src/api/static/today.*`, `src/models/content_plan.py`,
  `src/services/content_plan.py`, `src/api/profile.py`.

## Report

`docs/launch/ANTIGRAVITY_LINEAR_SCAN_DEC08.md`:
- the before and after timing tables (64 KB and 512 KB);
- the six-site scorecard rerun;
- the full gate, both audits, the 8 Node contracts and the 4 mutations.

Commit and push after each part. Leave nothing uncommitted, then tell Nav "done" with the PR link.
