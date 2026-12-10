# Antigravity Report: Setup Reads the Link a Creator Actually Pastes (Dec 9, round 5)

Branch: `gemini/creator-links-dec09` (from `origin/claude/ux-gap-ad-loop-nov17` at `20bdf25`)
Target PR: into `claude/ux-gap-ad-loop-nov17`
Brief: `docs/launch/antigravity-creator-links-dec09.md`

---

## 1. Link-kind measurement table (before and after)

All 8 link kinds were measured through the local server (`POST /api/v1/profile/scan` on `127.0.0.1`), honoring `robots.txt` and SSRF guards, with zero live Muse calls. Only Nav's two sites (`nplusalpha.com` and `artofsarabjitsingh.com`) are named or quoted; third-party public links are described generically and covered by offline synthetic fixtures under `tests/fixtures/profile_sites/`.

| Link kind | Before | After |
|---|---|---|
| **Own site (services: `nplusalpha.com`)** | 12 pages read, `services`, 3 services, main offer (`Book a GTM audit`), About, 5 quotes, 4 articles, `LinkedIn · navtejs`, Contact. | Identical (12 pages read, 0 wrong, all facts preserved). |
| **Own site (art: `artofsarabjitsingh.com`)** | 12 pages read, `art`, 12 artworks, About, `Instagram · @artofsarabjitsingh`, Contact. | 12 pages read, `art`, 12 artworks, About, plus her linked `Etsy · ArtOfSarabjitSingh` shop alongside `Instagram · @artofsarabjitsingh` and Contact (0 wrong). |
| **Link-in-bio page (robots-disallowed host)** | `robots.txt` disallowed `/`; returned `blocked=true`, `business_name="Linktr"`, 0 channels. | `robots.txt` honored (zero page fetches); `blocked=true`, empty `business_name`, honest line naming website and links page, both next steps preserved. |
| **Link-in-bio page (readable single-page hub, synthetic fixture `link_in_bio`)** | Read as a 1-page sparse site (or crawled a shared host's sitemap); own-site link never followed; Etsy link not extracted. | Recognized by shape (outbound-link ratio + short bio, no host list required); skips links-host sitemap; admits own-site link before I/O (`reserve_scan_crawls` then `admit_scan_batch`), scans it inside the 12-page budget, merges Etsy + Instagram + newsletter channels, and leads with `"We read your links page and quiltsbybetsy.test."`. If refused by admission or `robots.txt`, keeps the links page's result (`link_in_bio_blocked_site`). |
| **Etsy shop** | `BLOCKED_SCAN_HOSTS` refused with 0 fetches; Etsy link dropped (`where_count=0`). | 0 fetches; `blocked=true`; honest line saying what we couldn't read, why, and naming website or links page + add items myself; saves `Etsy · <Shop>` under **Where you sell and post** marked `From your link (not read)` (`source="user_input"`, `from_pasted_link=true`, `page_read=false`) and records `etsy` in `preferences.access.channels`. |
| **Instagram profile** | `BLOCKED_SCAN_HOSTS` refused with 0 fetches; Instagram handle dropped (`where_count=0`). | 0 fetches; `blocked=true`; honest line; saves `Instagram · @<handle>` under **Where you sell and post** marked `From your link (not read)` and records `instagram` in `preferences.access.channels`. |
| **LinkedIn profile** | Fetched `robots.txt` (which disallows `/` for `*`); returned `blocked=true`, `business_name="Linkedin"`, 0 channels. | `linkedin.com` added to `BLOCKED_SCAN_HOSTS` (suffix-matched so `notlinkedin.com` is still read); 0 fetches; honest line; saves `LinkedIn · <slug>` marked `From your link (not read)` and records `linkedin` in `preferences.access.channels`. |
| **Newsletter home (Substack & custom-domain Substack)** | Read 12 pages, misguessed `art` with 5 fake items from essay `<figure>` images, 0 articles (missed `/p/<slug>`), and saved another writer's Substack mentioned inside a post instead of the creator's newsletter. | Recognized as a newsletter home (host, generator/title marker, or subscribe form + `/p/` posts); reads `/about` as `story.about` and 6 recent posts into **Articles you wrote** (`content.article.*`), 0 fake gallery items, skips social links inside essay bodies, and saves the publication as `channels.email` (`Newsletter · <Name>`) plus `email` in `preferences.access.channels`. |
| **Amazon author page** | Attempted `sitemap.xml` (500) and author page (429/404) taking ~20s; returned `blocked=true`, `business_name="Amazon"`, 0 channels. | Reads pasted URL first, stops immediately on 429 without sitemap crawl; `blocked=true`, honest line, saves `Amazon Author · <handle>` marked `From your link (not read)` and records `amazon_author` in `preferences.access.channels`. |
| **Goodreads author page** | Downloaded 4 site-wide author sitemaps and fetched 11 unrelated authors (all HTTP 202 WAF challenge); returned `blocked=false`, `pages_read=0`, `business_name="Goodreads"`, 0 channels. | Reads pasted URL first, stops immediately on HTTP 202 empty body without downloading site-wide sitemaps; `blocked=true`, honest line, saves `Goodreads · <Author>` marked `From your link (not read)`. |

---

## 2. Screenshots on `/welcome` (375 px and 1440 px)

Captured from the local `127.0.0.1` server using offline fixtures via `CAPTURE_CREATOR_LINKS_SHOTS=1 pytest tests/test_creator_links.py`:

- Etsy blocked link (375 px): `docs/launch/screenshots/creator-links-dec09/etsy-blocked-375.png`
- Etsy blocked link (1440 px): `docs/launch/screenshots/creator-links-dec09/etsy-blocked-1440.png`
- Link-in-bio page following `quiltsbybetsy.test` (375 px): `docs/launch/screenshots/creator-links-dec09/link-in-bio-375.png`
- Link-in-bio page following `quiltsbybetsy.test` (1440 px): `docs/launch/screenshots/creator-links-dec09/link-in-bio-1440.png`

Verified visually at both viewports:
1. Etsy blocked view shows the honest line naming website and links page, the saved channel box (`Saved under Where you sell and post: Etsy · QuiltsByBetsy (from your link, not read).`), and both next-step buttons (`Add my items myself`, `Try another link`), with zero horizontal overflow at 375 px.
2. Link-in-bio view shows `We read your links page and quiltsbybetsy.test.` in `#wkProfileScanSummary`, lists the followed site's items and About story alongside Etsy, Instagram, and Substack under **Where you sell and post**, keeps the primary action button above the fold at 1440 px, and has zero horizontal overflow at 375 px.

---

## 3. Six-site scorecard rerun

- `nplusalpha.com`: 12 pages read, `services`, 3 services, About, 5 client quotes, 4 articles, 0 policies, `LinkedIn · navtejs`, Contact. **0 wrong.**
- `artofsarabjitsingh.com`: 12 pages read, `art`, 12 artworks, About, 0 policies, `Etsy · ArtOfSarabjitSingh`, `Instagram · @artofsarabjitsingh`, Contact. **0 wrong.**
- Four synthetic creator-site shapes (`plain_author`, `art_shop`, `coach_collections`, `articles_and_channels`, verified in `tests/test_memory_profile.py` 32/32 passed): **0 wrong.**

---

## 4. Verification gates

| Check | Result |
|---|---|
| `ruff check .` | **PASS** (All checks passed) |
| `ruff format --check .` | **PASS** (558 files already formatted) |
| Related pytest suites (`test_creator_links.py`, `test_memory_profile.py`, `test_scan_url_hosts.py`, `test_social_extract.py`, `test_scan_parse_linear.py`, `test_ad_loop_links.py`, `test_account_scan_api.py`, `test_unreadable_site_errors.py`, `test_welcome_onboarding.py`, `test_brand_tone.py`, `test_no_secrets_committed.py`, `test_setup_v2_e2e.py`, `test_setup_smooth_e2e.py`, `test_seller_memory_e2e.py`) | **PASS** (195 passed, 0 failed; full `make check` left for Claude's coordinator gate per standing rules) |
| `/usr/bin/python3 tests/launch_browser_audit.py` | **PASS** (20 passed, 0 failed) |
| `/usr/bin/python3 tests/launch_account_audit.py` | **PASS** (27 passed, 0 failed) |
| Standalone Node `.cjs` contracts (`account_ui_contract`, `creator_artist_feedback`, `creator_import_sprint`, `creator_journey_smoke`, `editor_drafts_contract`, `muse_shell_resilience`, `shared_get_contract`, `today_studio_contract`, `ui_polish_contract`) | **PASS** (9/9 passed) |

---

## 5. Mutation checks (all 4 proven `rc=1` and reverted)

| # | Mutation | Guard test | Exit code | Reverted |
|---|---|---|---|---|
| 1 | Links page's own-site link is not followed (`followed_url = None` in `src/services/seller_profile.py`) | `pytest tests/test_creator_links.py -k test_link_in_bio_recognized_by_shape_and_follows_own_site` | `rc=1` (1 failed) | Yes |
| 2 | Blocked link's channel entry is not saved (drop `proposed_entries.append(entry)` in `build_blocked_link_result`) | `pytest tests/test_creator_links.py -k test_blocked_host_keeps_channel_with_zero_fetch_and_honest_wording` | `rc=1` (4 failed) | Yes |
| 3 | Followed site skips `robots.txt` check (`if allow_follow_link_in_bio and not robots.is_allowed(normalized)`) | `pytest tests/test_creator_links.py -k test_link_in_bio_blocked_second_site_honors_robots_and_keeps_links_result` | `rc=1` (1 failed) | Yes |
| 4 | Followed site is fetched before admission (`admit_extra_site` moved after `scan_site_for_profile`) | `pytest tests/test_creator_links.py -k test_link_in_bio_followed_site_admitted_before_any_io` | `rc=1` (1 failed) | Yes |
