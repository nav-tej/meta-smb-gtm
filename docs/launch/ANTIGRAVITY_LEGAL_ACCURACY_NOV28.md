# Antigravity Legal Accuracy Report (Nov 28)

- **Brief:** `docs/launch/antigravity-legal-accuracy-nov28.md`
- **Branch:** `gemini/legal-accuracy-nov28`
- **Base:** `origin/claude/ux-gap-ad-loop-nov17` (`0fbae41`)
- **Worktree:** `/Users/nav/muse-worktrees/legal-accuracy`
- **Scope:** Factual code-vs-copy audit of `src/api/static/legal/privacy.html`, `src/api/static/legal/terms.html`, and `src/api/static/legal/refunds.html`. Not legal advice; no new policy promises were added.

---

## Part 1: Claim-by-claim factual audit against the codebase

### Data and storage

| Page & claim | Verdict | Code reference & actual behavior |
| --- | --- | --- |
| `privacy.html` — Account email & password auth via Supabase | **Incomplete (fixed)** | Also supports Google OAuth sign-in (`openid email profile`, verified email check) in `src/services/accounts.py:468-600`, `src/api/accounts.py:204-225`, `src/api/static/account.js:327-344`. |
| `privacy.html` — Saved drafts in local storage on `/today` or `/create`, and workspace draft in Supabase | **Incomplete (fixed)** | Local storage is also written on `/first-ad`, `/progress`, `/welcome`, and `/` (`src/api/static/first-ad.js`, `progress.html:196-203`, `seller-memory.js:187-331`, `muse-shell.js:11-13,583-632`, `digest-signup.js:148`). Supabase `public.muse_workspaces` (`supabase/muse_schema.sql:67-74`, `src/services/accounts.py:385-413`, 3 MB cap) stores business setup (`onboarding`, `preferences`), saved competitors, up to **12 saved competitor briefs** (`src/services/saved_competitors.py:27,298-304`), up to **5 public YouTube video links/titles** (`src/services/youtube_videos.py:35,153-180`), **logged outcomes** (`src/services/outcomes.py:41-79`), and saved editor drafts (`documents`). |
| `privacy.html` — Product photos, prompts & storefront info sent to Meta's Muse Model API (`api.meta.ai`) and optional ComfyUI; demo mode does not send | **Incomplete (fixed)** | Also sends bid CSV metrics (`src/api/bids.py`) and consented voice audio clips to `muse-voice-transcribe-1.0` (`src/api/seller_memory.py:568-601`, `src/api/creative.py:92-102`, `src/clients/meta.py:786-795`); raw voice audio is not stored (`src/api/static/seller-memory.js:887`). |
| `privacy.html` — Competitor crawl data, YouTube links, Meta Ad Library, and `/tmp` temporary caches | **Missing (fixed)** | Server crawls public shop/competitor pages (`src/utils/sitemap.py`), reads public YouTube oEmbed metadata (`src/services/youtube_videos.py:138-142`), and queries Meta's public Ad Library API (`graph.facebook.com/v21.0/ads_archive`, `src/clients/ad_library.py:23,126-183`). Live result cache (24h TTL, `src/config.py:37,118`, `src/services/result_cache.py:87`) and research cache (7 days crawls / 24h daily briefs, `src/services/research_cache.py:34-38,47-49`) live in `/tmp` per Vercel instance and clear on restart. Competitor monitor snapshots are mirrored to private Supabase Storage bucket `muse-state` (`src/services/durable_state.py:22,76-90`, `src/services/digest_email.py:32`). |
| `privacy.html` — Generated images stored privately in Supabase Storage under account | **Verified** | Stored in private bucket `muse-media/<user_id>/<asset>.<ext>` (5 MB cap, served only to owner via `/api/v1/account/media/`, `src/services/media_store.py:23-86`). |
| `privacy.html` — Weekly competitor digest stores email, 1–3 public shop links, hashed IP, double opt-in, unsubscribe link | **Verified** | Matches `supabase/migrations/digest_subscribers.sql:5-16` and `src/services/digest_email.py:56-117,174-180`. |
| `privacy.html` — Usage counts, operation reservations, SHA-256 IP hash in Supabase | **Verified** | Matches `supabase/muse_schema.sql:19-46`, `src/api/demo.py:42-45`, `src/services/usage_meter.py:120-172`. |

### Who processes it

| Processor | Used in code? | Code reference | Listed in `privacy.html` before? |
| --- | --- | --- | --- |
| **Supabase** | Yes | `src/clients/supabase.py`, `src/services/accounts.py`, `src/services/media_store.py`, `src/services/durable_state.py`, `supabase/` | Yes (updated to include snapshots & workspace data) |
| **Google** | Yes | `src/services/accounts.py:468-600` (`accounts.google.com`, `oauth2.googleapis.com`, `openidconnect.googleapis.com`), `src/services/youtube_videos.py:138-142` (`youtube.com/oembed`) | **No (added)** |
| **Stripe** | Yes | `src/api/billing.py:47-60,108-172,322-361` | Yes |
| **Meta (Muse API + Ad Library)** | Yes | `src/clients/meta.py` (`api.meta.ai`), `src/clients/ad_library.py:23` (`graph.facebook.com/v21.0/ads_archive`); note Meta Ads OAuth (`src/api/ad_accounts.py`) is off (`ad_connect_enabled = False`, `src/config.py:22`) | Partial — omitted Ad Library & voice transcription (**updated**) |
| **PostHog** | Yes | `src/api/static/analytics.js:38-85`, `src/clients/posthog.py:21-44`, `src/api/billing.py:364-385` | Yes (updated to note billing events) |
| **Vercel** | Yes | `src/config.py:114-127`, `AGENTS.md:5` | Yes (updated to note `/tmp` caches) |
| **Resend** | Yes | `src/clients/email.py:14-56`, `src/services/digest_email.py:174`, `src/services/alerts.py:19-38` | Yes (updated to include internal failure alerts) |
| **ComfyUI** (optional) | Optional only | `src/clients/comfyui.py:133-151` (default `127.0.0.1:8188`, not hosted by default) | Mentioned as optional in Section 1 |

### Cookies and analytics

| Page & claim | Verdict | Code reference & actual behavior |
| --- | --- | --- |
| `privacy.html` — Cookies `muse_access` and `muse_refresh` | **Incomplete (fixed)** | `src/services/accounts.py:250-262` sets `muse_access` (1h/24h cap) and `muse_refresh` (30d), and also sets `muse_signup` (2d, `/api/v1/account`, `src/services/accounts.py:151-187`) and `muse_oauth_state` (10m, `/`, `src/services/accounts.py:482-490`, cleared at `src/api/accounts.py:221`). Legacy non-account mode sets `muse_credit_id` (`src/api/demo.py:55-62`). |
| `privacy.html` — PostHog product analytics, DNT, URL stripping, account ID only | **Incomplete (fixed)** | `src/api/static/analytics.js:43-53,76-84` initializes PostHog automatically on page load **before any consent banner**, honors `respect_dnt: true`, disables session recording, identifies signed-in users by `user.id` only (`L65`), and strips URL fragments and query params except `?billing=...` (`L16-18`). The backend also sends `checkout_completed`, `subscription_paid`, `payment_failed`, and `subscription_canceled` to PostHog by `user_id` (`src/api/billing.py:364-385`, `src/clients/posthog.py:25-44`). |

### Money (billing, plans, and refunds)

| Page & claim | Verdict | Code reference & actual behavior |
| --- | --- | --- |
| `terms.html` & `refunds.html` — Free trial: 3 free Muse runs; saved demo & local editing use 0 runs | **Verified** | `src/config.py:67` (`trial_runs: int = 3`), `supabase/migrations/run_refunds.sql:37,63`. |
| `terms.html` & `refunds.html` — Starter: $12/month or $108/year ($9/month billed annually), 20 runs/month, monthly reset even on annual plans, auto-renewing via Stripe | **Verified** | `src/api/static/muse-shell.js:290-295`, `src/api/billing.py:27-38,131-144`, `supabase/migrations/billing_repair.sql:86-95`. |
| `terms.html` & `refunds.html` — Cancel anytime by emailing `help@nplusalpha.com`; access continues through end of paid period | **Verified** | No UI button calls `/api/v1/billing/portal` (`src/api/billing.py:154-171` exists in backend only); `billing_periods` (`supabase/migrations/billing_repair.sql:77-96`) keeps access active through `period_end`. |
| `refunds.html` — Service outages: "If a technical failure on our side consumed a paid run without delivering a result, contact help@nplusalpha.com and we will add the run back" | **Contradicts code (fixed)** | `supabase/migrations/run_refunds.sql:1-20,98-118`, `src/api/demo.py:101-105,147-156`, and `src/api/static/account.js:590-591` **automatically restore** failed runs, cache hits, and saved fallbacks so they do not count against the user's plan; abandoned/crashed runs also stop counting after 20 minutes. Emailing support is only needed if a failed run still appears counted. |

### Accounts, deletion, ages, contacts, and dates

| Page & claim | Verdict | Code reference & actual behavior |
| --- | --- | --- |
| `terms.html:59` — "You can stop using the service and delete your account at any time." | **Misleading (fixed)** | No self-serve account delete endpoint or button exists in `src/api/accounts.py` or `src/api/static/account.js`; deletion is requested by emailing `help@nplusalpha.com` as stated in `privacy.html:49`. |
| `privacy.html:49` — Email `help@nplusalpha.com` to request deletion within 30 days | **Matches process (operator-manual)** | `auth.users` deletion cascades `public.muse_workspaces` and `muse_private.entitlements` (`supabase/muse_schema.sql:51,68`), `src/services/media_store.py:89-99` provides `delete_owner_media(user_id)`. Note `muse_private.operations` and `muse_private.digest_subscribers` do not cascade automatically (flagged under "Needs Nav's decision"). |
| Ages (16+ account / 18+ to buy), company name (`n Plus Alpha LLC`), contact (`help@nplusalpha.com`), statement descriptor (`NPLUSALPHA.COM`) | **Consistent across app & legal pages** | `n Plus Alpha LLC` and `help@nplusalpha.com` match `src/config.py:85-89` and footers across `index.html`, `today.html`, `creator.html`, `digest.html`. Age limits and `NPLUSALPHA.COM` are policy/Stripe-dashboard settings (noted under "Needs Nav's decision"). |
| All 3 pages — "Last updated November 9, 2026." | **Outdated (fixed)** | Updated to `"Last updated November 28, 2026."` on all three edited pages (and updated the 3 date-pin lines in `tests/test_legal_pages.py`). |

---

## Part 2: Every changed sentence

### `src/api/static/legal/privacy.html`

1. **Last updated banner (`L20`)**
   - **Before:** `Last updated November 9, 2026.`
   - **After:** `Last updated November 28, 2026.`
   - **Code reference:** Updated to reflect today's factual revisions.
2. **Account email & sign-in session (`L26`)**
   - **Before:** `When you create an account, your email address and password authentication are managed via Supabase. Sign-in sessions use same-origin HttpOnly cookies (muse_access and muse_refresh). We do not use advertising trackers.`
   - **After:** `When you create an account, you can sign in with email and password or with Google (managed via Supabase). Sign-in uses same-origin HttpOnly cookies: muse_access and muse_refresh for your session, plus short-lived security cookies during email signup (muse_signup) and Google sign-in (muse_oauth_state). We do not use advertising trackers.`
   - **Code reference:** `src/services/accounts.py:151-187,250-262,468-600`, `src/api/accounts.py:204-225`.
3. **Saved workspace & device drafts (`L27`)**
   - **Before:** `Saved drafts: While you edit on /today or /create, your draft is saved in your browser’s local storage on your device. When you sign in and click Save to account, your workspace draft is stored in our Supabase database tied to your account ID so you can load it on another device.`
   - **After:** `Saved workspace & device drafts: While you edit on /today, /create, /first-ad, or /progress, drafts and preferences are saved in your browser’s local storage on your device. When you sign in, your Supabase workspace (capped at 3 MB) stores your business setup, saved competitors, up to 12 saved competitor briefs, any public YouTube video links you add, your logged outcomes, and any editor drafts you save to your account.`
   - **Code reference:** `supabase/muse_schema.sql:67-74`, `src/services/accounts.py:394`, `src/services/saved_competitors.py:27,298-304`, `src/services/youtube_videos.py:35`, `src/services/outcomes.py:41-79`, `src/api/static/first-ad.js`, `src/api/static/progress.html:196-203`.
4. **Product photos, prompts, voice notes & AI generation (`L28`)**
   - **Before:** `Product photos, prompts & AI generation: When you run a live AI generation or analysis, the product photo, text prompt, or public storefront information you submit is sent to Meta’s Muse Model API (api.meta.ai) to generate your copy, image, or brief (and to a configured ComfyUI server if optional variant workflows are used). Saved demo mode does not send your photos to external AI providers.`
   - **After:** `Product photos, prompts, voice notes & AI generation: When you run a live AI generation, analysis, or consented voice note transcription, the photo, text prompt, ad metrics, audio clip, or public site summary you submit is sent to Meta’s Muse Model API (api.meta.ai) (and to a configured ComfyUI server if optional variant workflows are used). Raw voice audio is not stored, and saved demo mode does not send your data to external AI providers.`
   - **Code reference:** `src/clients/meta.py:786-795`, `src/api/seller_memory.py:568-601`, `src/api/creative.py:92-102`, `src/api/bids.py`, `src/api/static/seller-memory.js:887`.
5. **Public site checks & temporary caches (`L29`, added bullet)**
   - **Before:** *(not disclosed)*
   - **After:** `Public site checks & temporary caches: When you enter shop, competitor, or YouTube links, the server reads those public pages (and Meta’s public Ad Library API when configured). Temporary caches for live results (up to 24 hours) and research crawls (up to 7 days) live in /tmp per Vercel server instance and clear when an instance restarts; competitor monitor snapshots are mirrored in private Supabase Storage.`
   - **Code reference:** `src/clients/ad_library.py:23,126-183`, `src/services/youtube_videos.py:138-142`, `src/config.py:37,114-122`, `src/services/result_cache.py:87`, `src/services/research_cache.py:34-38,47-49`, `src/services/durable_state.py:22,76-90`.
6. **Product analytics (`L34`)**
   - **Before:** `When enabled, we use PostHog to understand how the app is used: pages viewed, buttons clicked, and steps such as signing up, opening plans, starting checkout and completing a run. Signed-in visitors are identified by an internal account ID, never by email. We do not record your screen, we never send what you type, we remove sign-in links and other URL details before sending, and we honor your browser’s Do Not Track setting.`
   - **After:** `When enabled, PostHog loads automatically on page load (there is no separate consent banner) to record pages viewed, clicks, and steps such as signing up, opening plans, starting checkout, and completing a run, and the server also records subscription billing events by internal account ID. Signed-in visitors are identified by an internal account ID, never by email. We do not record your screen, we never send what you type, we strip sign-in tokens and query parameters (other than billing return status) before sending, and we honor your browser’s Do Not Track setting.`
   - **Code reference:** `src/api/static/analytics.js:16-18,43-53,76-84`, `src/api/billing.py:364-385`, `src/clients/posthog.py:25-44`.
7. **Section 2 — Service providers we rely on (`L37-L46`)**
   - **Before:** Listed Supabase (draft/image storage, digest, accounting), Stripe, Meta (Muse API), PostHog (product analytics), Vercel (hosting/delivery), Resend (digest + confirmation). **Google was missing.**
   - **After:** Added **Google** (Google sign-in & public YouTube video metadata), updated **Supabase** (workspace data & competitor snapshots), updated **Meta (Muse API and Ad Library)** (voice transcription & Ad Library lookups), updated **PostHog** (product & billing analytics), updated **Vercel** (`/tmp` caches), and updated **Resend** (internal service failure alerts).
   - **Code reference:** `src/services/accounts.py:468-600`, `src/services/youtube_videos.py:138-142`, `src/clients/ad_library.py:23`, `src/services/durable_state.py:22`, `src/clients/posthog.py:25-44`, `src/services/alerts.py:19-38`, `src/config.py:114-122`.

### `src/api/static/legal/terms.html`

1. **Last updated banner (`L20`)**
   - **Before:** `Last updated November 9, 2026.`
   - **After:** `Last updated November 28, 2026.`
   - **Code reference:** Updated to reflect today's revision.
2. **Section 7 — Suspension & termination (`L59`)**
   - **Before:** `You can stop using the service and delete your account at any time.`
   - **After:** `You can stop using the service at any time, and you can request account deletion by emailing help@nplusalpha.com from your account email.`
   - **Code reference:** `src/api/accounts.py` and `src/api/static/account.js` have no self-serve account-deletion endpoint or UI; matches `privacy.html:49`.

### `src/api/static/legal/refunds.html`

1. **Last updated banner (`L20`)**
   - **Before:** `Last updated November 9, 2026.`
   - **After:** `Last updated November 28, 2026.`
   - **Code reference:** Updated to reflect today's revision.
2. **Section 3 — Failed runs & service outages (`L39`)**
   - **Before:** `Service outages: If a technical failure on our side consumed a paid run without delivering a result, contact help@nplusalpha.com and we will add the run back to your account. If an outage stops you from using most of a paid period, we refund the affected charge.`
   - **After:** `Failed runs & service outages: Runs that fail on our side, return a cached result, or fall back to a saved example are automatically restored and do not count against your plan (abandoned requests also clear after 20 minutes). If a failed run still appears counted, email help@nplusalpha.com and we will restore it; if an outage stops you from using most of a paid period, we refund the affected charge.`
   - **Code reference:** `supabase/migrations/run_refunds.sql:1-20,98-118`, `src/api/demo.py:101-105,147-156`, `src/api/static/account.js:590-591`.

*(Also updated the 3 `"Last updated November 9, 2026"` string pins in `tests/test_legal_pages.py:20,34,48` to `"Last updated November 28, 2026"` so the existing legal test matches the updated dates.)*

---

## Report-only items (Claude's Do-Not-Touch files)

1. **No analytics consent banner (`src/api/static/analytics.js:76-84`):** PostHog loads automatically on page load whenever `/api/v1/analytics/config` returns `enabled: true`. There is no opt-in/consent banner (only browser Do Not Track via `respect_dnt: true`).
2. **Missing legal links in sign-up dialog (`src/api/static/account.js:444-488`):** The Create Account / Sign In modal (`ma-dialog`) has no links to `/static/legal/terms.html` or `/static/legal/privacy.html` before submitting signup or clicking Continue with Google.
3. **Missing legal links in pricing / checkout dialog (`src/api/static/muse-shell.js:356-393`):** The Plans modal (`ms-pricing`) displays `"Secure checkout via Stripe for n Plus Alpha LLC. Cancel anytime; runs reset monthly."` without links to `/static/legal/terms.html`, `/static/legal/privacy.html`, or `/static/legal/refunds.html` before calling `buyPlan()`.
4. **Missing legal footer on 3 app pages (`src/api/static/first-ad.html`, `src/api/static/progress.html`, `src/api/static/welcome.html`):** Unlike `index.html`, `today.html`, `creator.html`, and `digest.html`, these three pages have no `.site-footer` linking to `/static/legal/terms.html`, `/static/legal/privacy.html`, and `/static/legal/refunds.html`.

---

## Needs Nav's decision

No new promises were added to the legal pages for any of the items below:

1. **Analytics consent banner:** Decide whether to add an opt-in cookie/analytics banner before PostHog initializes (e.g., for EEA/UK visitors) or keep DNT-only.
2. **Self-serve cancellation (`POST /api/v1/billing/portal`):** The Stripe Customer Portal route already exists in `src/api/billing.py:154-171`, but no button in the UI calls it. Decide whether to wire a "Manage / Cancel subscription" button in the account dialog (helpful for California ARL click-to-cancel compliance) and then update `terms.html` / `refunds.html` once live.
3. **Data retention & deletion mechanics:**
   - Decide a concrete retention period for inactive accounts, `muse_private.operations` usage rows (which do not `ON DELETE CASCADE` when `auth.users` is deleted), and unsubscribed `muse_private.digest_subscribers` rows (`status = 'unsubscribed'` currently retains email + `ip_hash`).
   - Decide whether to add a self-serve "Delete my account" route or an operator script that deletes `auth.users`, `media_store.delete_owner_media()`, `muse_private.operations`, and `muse_private.digest_subscribers` together to fulfill the existing 30-day deletion promise reliably.
4. **Live Stripe descriptor & postal address:** Confirm in the live Stripe dashboard that the statement descriptor is set to `NPLUSALPHA.COM` (not set in repo code), and confirm `EMAIL_POSTAL_ADDRESS` is configured in production for CAN-SPAM footers on digest emails (`src/services/digest_email.py:169-171`).
5. **Age / terms acceptance at signup:** `terms.html` sets 16+ for accounts and 18+ to buy, but `account.js` collects no confirmation checkbox. Decide whether to add an agreement notice or checkbox.
6. **Future feature flags:** Before turning on `AD_CONNECT_ENABLED` (`src/config.py:22`, Meta Ads OAuth token storage) or `WATCHLIST_AUTO_CHECK_ENABLED` (`src/config.py:99`, weekly background watchlist crawls), update `privacy.html` and `terms.html` to cover them.

---

## Tests, Mutation Check & Gate Results

- **New tests:** `tests/test_legal_accuracy.py`
  - `test_privacy_policy_names_every_code_processor`: checks `src/` markers for all 7 active third-party processors (`Supabase`, `Stripe`, `Google`, `PostHog`, `Resend`, `Vercel`, `Meta`) plus Ad Library and YouTube, and asserts each is disclosed in `privacy.html` Section 2.
  - `test_legal_pages_factual_disclosures_and_no_em_dashes`: pins cookie names, workspace/brief caps, `/tmp` caches, no-banner PostHog disclosure, automatic failed-run restoration, email-based deletion, Nov 28 date, and zero em-dashes.
  - `test_legal_pages_and_footer_links_load_cleanly_e2e`: local Chromium test at `375px` and `1440px` verifying all 3 legal pages return HTTP 200 with zero sideways overflow and zero page errors, and every `/static/legal/*` footer link on `/`, `/today`, `/create`, and `/digest` resolves to HTTP 200.
- **Processor mutation check:**
  - Command: remove the `<li><strong>Google:</strong> ...</li>` line from `src/api/static/legal/privacy.html`, then run `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= /Users/nav/meta-smb-gtm/.venv/bin/pytest -q --tb=short tests/test_legal_accuracy.py -k processor`.
  - Result: **FAILED as expected (`MUT_PROCESSOR_EXIT=1`)** — `AssertionError: Processor 'Google' is used in src/services/accounts.py but missing from privacy.html Section 2 (Service providers we rely on)`. Restored cleanly with `git checkout -- src/api/static/legal/privacy.html` (`git diff --exit-code` = 0).
- **Full offline gate** (`DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= make PY=/Users/nav/meta-smb-gtm/.venv/bin check`):
  - `ruff check .` — **All checks passed**
  - `ruff format --check .` — **364 files already formatted**
  - `pytest` — **974 passed, 3 skipped, 0 failed**
- **Launch audits (offline, `/usr/bin/python3`):**
  - `tests/launch_account_audit.py` — **27 passed, 0 failed**
  - `tests/launch_browser_audit.py` — **20 passed, 0 failed**
- **Node contracts (10/10 passed):**
  - `account_ui_contract.cjs`, `creator_artist_feedback.cjs`, `creator_import_sprint.cjs`, `creator_journey_smoke.cjs`, `creator_studio_contract.cjs`, `editor_drafts_contract.cjs`, `muse_shell_resilience.cjs`, `shared_get_contract.cjs`, `today_studio_contract.cjs`, `ui_polish_contract.cjs` — **all PASS**.

---

## Ownership released

All changes on `gemini/legal-accuracy-nov28` are committed, verified, and pushed. No files outside `src/api/static/legal/`, the report, and legal tests were modified; no deploys, live calls, or `.env` reads occurred. Ownership is released back to Claude.
