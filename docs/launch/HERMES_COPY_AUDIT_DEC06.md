# Copy audit: the words sellers see (Dec 7)

Written by Claude from `docs/launch/hermes-copy-audit-dec06.md`. Hermes stalled twice before a
first commit, so Claude took it over. Audited commit: `d16e9c3` (the integration branch after
Codex's PR #28, Antigravity's research reload and guest demo, and Claude's keyword fix).

Nothing here is applied yet. Each row quotes the exact current text so it can be found when line
numbers move. "Pinned by" lists test files that contain that text; change the test in the same
commit.

## Counts

Rows, not occurrences (a row can cover several lines):

| Rule | Rows |
|---|---|
| `muse` ("Muse" as the speaker or actor) | 190 |
| `dash` (em dash in customer copy) | 17 |
| `dev` (developer words) | 16 |
| `id` (raw ids shown to a seller) | 0 found |

**Skipped, as the brief says:**
- the product name "Muse Growth Studio" (29 places: titles, header, footer, emails; Nav decides
  the name);
- model credits beside outputs ("Muse Spark", "Muse Image", "Muse Vision": 40 places);
- comments, logs, code identifiers, `X-Muse-*` headers and API docs (Swagger);
- the operator alert email (`alerts.py`).

## One wording decision first: "live Muse" becomes "live AI"

About 40 rows are the paid switch: "Enable live Muse AI", "Live Muse is paused", "3 free Muse
runs". The suggestions use **"live AI"** for the switch and **"runs"** on their own. Settle this once
before applying, because it repeats across `today.*`, `creator.*`, `usage_meter.py` and the plans
dialog. Plain alternatives: "live drafts", or just "uses 1 run".

## Top 10 (most seen: `/`, `/welcome`, `/today`, `/create`, `/profile`)

1. **Guest home hero subtitle** (`index.html` 1233): "Muse checks what similar sellers
   changed…" becomes "We check what similar sellers changed, pick one move… and draft the post."
2. **Guest hero path and the plans dialog:** "3 live Muse runs" (`index.html` 1271, `muse-shell.js`
   1623), "Your 3 free Muse runs work now" (350), "20 Muse runs every month" (291).
3. **The live box on `/today` and `/create`** (`today.html` 49, `creator.html` 41, plus nine notes in
   `today.js` and eight in `creator.js`): "Muse AI & account status", "Enable live Muse AI".
4. **Every refused live action** (`usage_meter.py` 21 to 34, 100, 114): "Live Muse is paused",
   "Your 3 free Muse runs are used", "Confirm your email to use live Muse".
5. **The sign-up and sign-in dialogs** (`account.js` 202): "unlock 3 free Muse runs", "Sign in to
   generate with Muse".
6. **`/today` buttons and links** (`today.html` 28, 47): "Create a scene with Muse", "what Muse
   suggests".
7. **`/create` steps** (`creator.html` 21, 23, 24): "Muse prepares your files", "Use live Muse",
   "Write a fresh draft with Muse".
8. **Setup gaps** (`welcome.js` 3494, 3495, 3539): "Muse found no prices", "Tell Muse which shops".
9. **"What Muse remembers"** (`index.html` 3193): the dialog is already "What we remember", so the
   competitor-analysis confirmation names a place that no longer exists.
10. **"Local tools" in the guest header** (`index.html` 2214 to 2228): a developer dialog showing
    `ComfyUIClient`, port 8188 and "Meta Muse API workflows". Hide it from sellers (Nav decides
    if it stays for the demo).

## Who applies what

- **Antigravity:** every `src/api/static/` row, plus `seller_profile.py` 1128 (part 5 of
  `docs/launch/antigravity-setup-loop-dec07.md`).
- **Codex:** the server messages in `src/api/` and `src/services/` (part 5 of
  `docs/launch/codex-trial-pool-emails-dec07.md`). Several are
  pinned by `tests/test_plain_server_errors.py`; keep that test's rules.
- **Nav:** the legal pages (`src/api/static/legal/`, 12 rows at the end). They have no em dashes;
  they say "Muse uses…", "3 free Muse runs" and "your Muse account". Every row is marked "Nav
  approves wording" and changes no meaning. "3 free runs" and "20 runs" should change only
  together with the app and the plans dialog, so the pages and the app say the same thing.

## Findings by file

### `src/api/static/index.html`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 1233 | / signed out, hero | `Muse checks what similar sellers changed, picks one move that fits your time, and drafts the post.` | We check what similar sellers changed, pick one move that fits your time, and draft the post. | muse | `test_logged_out_demo_v2_e2e.py` | Top 10. Left untouched by the demo rebuild on purpose. |
| 1271 | / signed out, hero path | `<strong>3 live Muse runs</strong>` | <strong>3 live runs</strong> | muse | none | Same text in muse-shell.js 1623. |
| 1287 | / signed in, setup not finished (#setupHero) | `Muse then brings in your listings` | We then bring in your listings | muse | none |  |
| 1295 | / signed in, setup not finished (#setupHero) | `Try a live Muse run` | Try a live run | muse | none |  |
| 1299 | / signed out, bridge under the hero | `Saved Muse outputs, no account needed` | Saved results, no account needed | muse | none |  |
| 1529, 1537 | / sample shop (guests and signed-in demo), Research step | `Ask Muse what to do next` | Ask what to do next | muse | `test_any_business_home_e2e.py`, `test_state_aware_copy.py`, `test_steer_answer_e2e.py` | Heading and the input's aria-label. |
| 1533 | / sample shop (guests and signed-in demo), Research step | `Muse matches it to the moves on this page` | We match it to the moves on this page | muse | none |  |
| 1567 | / sample shop (guests and signed-in demo), Create step | `Loading saved Muse ads…` | Loading saved sample ads… | muse | none |  |
| 1592 | / sample shop (guests and signed-in demo), Improve step | `Adapted from Muse’s Etsy suggestion; Etsy is closed.` | Adapted from an earlier Etsy suggestion; Etsy is closed. | muse | none | Sample content. |
| 1658 | / sample shop (guests and signed-in demo), full workspace note | `Interactive demo: saved Muse outputs and sample campaign data.` | Interactive demo: saved results and sample campaign data. | muse | none |  |
| 1665 | / sample shop (guests and signed-in demo), full workspace | `These accounts are not connected to Muse` | These accounts are not connected here | muse | none | Same sentence in creator.html 17. |
| 1663, 4168 | / sample shop (guests and signed-in demo), full workspace title | `Multi-Channel Growth Workspace` | · Growth workspace (drop the em dash before it) | dash | none | 4168 builds the same title in JS. |
| 1737 | / sample shop (guests and signed-in demo), full workspace Step 0 | `Ingest Your Website, Marketplace Shop Pages & Socials as Reference for Muse` | Add your website, shop pages and socials | muse, dev | none | Sample only; hidden in own mode. |
| 1738 | / sample shop (guests and signed-in demo), full workspace Step 0 | `Muse crawls allowed pages live` | We read the pages each site allows | muse, dev | none |  |
| 1742, 4268, 4298 | / sample shop (guests and signed-in demo), full workspace Step 0 button | `Audit IG / FB / Saatchi Screenshot (Muse Vision)` | Check a screenshot of your Instagram, Facebook or Saatchi page | muse | none | 4268 is the busy label ("Auditing screenshot with Muse Vision..."). |
| 1785 | / sample shop (guests and signed-in demo), full workspace Step 0 | `(24 sitemap pages)` | (24 pages) | dev | none |  |
| 1987 | / sample shop (guests and signed-in demo), campaign pack video option | `Instant 9:16 Collector Pan + Muse Audio Chime (Zero Wait)` | Instant 9:16 slow pan with a chime (no wait) | muse | none |  |
| 2214-2228 | / signed out and sample, header "Local tools" dialog | `Extend Muse creatives with ComfyUI` | Hide "Local tools" (header button and dialog) from sellers | muse, dev | none | Top 10. The dialog shows `ComfyUIClient`, port 8188 and "Meta Muse API workflows". It is a developer feature; Nav decides whether it stays for the demo. |
| 2349 | / any live action that fails with a bare HTTP code | `Muse could not finish this right now. Your inputs are safe; try again shortly.` | We couldn't finish this right now. Your inputs are safe; try again shortly. | muse | none |  |
| 2374 | / toast when live results fall back to saved ones | `Live Muse was unavailable, so saved results are shown. No run was used.` | Live AI was unavailable, so we showed saved results. No run was used. | muse | `test_run_refunds.py` | See the "live AI" note at the top. |
| 2439 | / own workspace, competitor ads note | `Muse can only count a shop's ads when they reached the EU` | We can only count a shop's ads when they reached the EU | muse | none |  |
| 2472 | / own workspace, competitor ads status | `Muse can't count ads on this site yet.` | We can't count ads on this site yet. | muse | none |  |
| 2476 | / own workspace, competitor ads status | `Muse couldn't reach Meta's Ad Library just now.` | We couldn't reach Meta's Ad Library just now. | muse | none |  |
| 2539 | / own workspace, no website saved | `so Muse can scan your public pages.` | so we can read your public pages. | muse, dev | none |  |
| 2620 | / own workspace, empty watchlist | `Add a shop to watch and Muse will link to its Meta ads here.` | Add a shop to watch and we'll link to its Meta ads here. | muse | none |  |
| 2899 | / own workspace, add competitor | `Muse checks their website and compares it with yours. Uses 1 run.` | We check their website and compare it with yours. Uses 1 run. | muse | none |  |
| 3057, 3062 | / own workspace, saving a competitor note fails | `Muse could not save this.` | We couldn't save this. | muse | none | Two strings: "Try again." and "Check your connection and try again." |
| 3084, 3089 | / own workspace, removing old examples fails | `Muse could not remove them.` | We couldn't remove them. | muse | none | Same in welcome.js 3423. |
| 3193 | / own workspace, after a competitor analysis | `this competitor’s note in What Muse remembers` | this competitor’s note in What we remember | muse | none | Top 10. The dialog is already called "What we remember", so this one is also out of date. |
| 3421 | / sample shop (guests and signed-in demo), ad gallery (screen readers) | `View saved Muse ad:` | View saved sample ad: | muse | none |  |
| 3783 | / sample shop (guests and signed-in demo), campaign pack toast | `Copied Google Rich-Snippet JSON-LD VisualArtwork + Product Schema!` | Copied the product details for search engines. | dev | none |  |
| 3842 | / own workspace, Ad results, Meta connected | `Read-only: Muse can see your ad results but cannot change anything in your ad account.` | Read-only: we can see your ad results but can't change anything in your ad account. | muse | none | Behind AD_CONNECT_ENABLED (off). |
| 3844 | / own workspace, Ad results, after disconnect | `Disconnected. Muse no longer has access to this ad account.` | Disconnected. We no longer have access to this ad account. | muse | `test_meta_connect_phase1a.py` | Behind AD_CONNECT_ENABLED (off). |
| 3845 | / own workspace, Ad results, Meta rate limit | `Meta asked Muse to slow down. Try again in a minute.` | Meta asked us to slow down. Try again in a minute. | muse | `test_meta_connect_phase1a.py` | Same in ad_accounts.py 354. Flag off. |
| 3846 | / own workspace, Ad results, missing permission | `Meta did not give Muse access to this ad account's results.` | Meta didn't give us access to this ad account's results. | muse | `test_meta_connect_phase1a.py` | Same in ad_accounts.py 360. Flag off. |
| 3851 | / own workspace, Ad results, wrong account | `started from a different Muse account. Try again from this account.` | started from a different account. Try again from this one. | muse | none | Same in ad_connections.py 305. Flag off. |
| 4248 | / sample shop (guests and signed-in demo), Step 0 result | `Live Storefront Reference Ingested` | We read your pages | dev | none | Rest of the line: "(N pages crawled across N channels)" becomes "(N pages across N channels)". |
| 1307, 1316-1380, 3291-3313 | / sample shop (guests and signed-in demo), sample creatives | `Ek Onkar — Collector room scene` | Ek Onkar: Collector room scene (same for Naam Japo and Kirat Karo) | dash | none | Sample content. 1307 also has "Illustrative saved AI scene — never scraped": use a full stop. |
| 1894 | / sample shop (guests and signed-in demo), artwork studio output | `orchids—ready for $75–$125 collector checkout` | orchids, ready for $75 to $125 collector checkout | dash | none | Sample content. |
| 2102-2142, 2550-2551 | / sample shop (guests and signed-in demo), campaign pack exports and quoted competitor ads | `Sample badge — verify exhibition details before publishing` | Keep | dash | none | Exported sample copy and real competitor ad titles quoted as found. |
| 2709, 2710, 2762 | / Ad results tables, empty cell | `'—'` | Keep | dash | `launch_browser_audit.py`, `test_ad_creative_and_social.py`, `test_ad_loop_links.py`, `test_ad_networks_meta.py`, `test_ad_status_saved_counts.py`, `test_any_business_home_e2e.py`, `test_author_walkthrough_e2e.py`, `test_auto_watchlist.py`, `test_both_walkthrough_e2e.py`, `test_brand_tone.py`, `test_competitor_research_any_business.py`, `test_competitor_signup_loop_e2e.py`, `test_create_any_business.py`, `test_create_destinations_and_context_e2e.py`, `test_digest_email.py`, `test_digest_preview_e2e.py`, `test_first_ad_e2e.py`, `test_first_move_card_e2e.py`, `test_humanizer.py`, `test_legal_accuracy.py`, `test_memory_profile.py`, `test_meta_connect_phase1a.py`, `test_pass15_wording.py`, `test_plain_server_errors.py`, `test_products_walkthrough_e2e.py`, `test_promotion_guidance_e2e.py`, `test_research_run_review.py`, `test_research_run_step_c_e2e.py`, `test_scan_guard.py`, `test_seller_memory.py`, `test_setup_demo_state_e2e.py`, `test_setup_edit_and_offer_e2e.py`, `test_shop_image_suggestions_e2e.py`, `test_steer_answer_e2e.py`, `test_steer_voice_progress.py`, `test_time_budget_ranking.py`, `test_today_brief_states_e2e.py`, `test_voice_profile.py`, `test_welcome_onboarding.py` | An empty table cell, not prose. |

### `src/api/static/muse-shell.js`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 67 | every page, live request timed out (408) | `Muse is taking longer than expected. Your inputs are safe; try again in a minute.` | This is taking longer than expected. Your inputs are safe; try again in a minute. | muse | none |  |
| 73 | every page, 502 | `Muse could not finish this right now. Your inputs are safe; try again in a minute.` | We couldn't finish this right now. Your inputs are safe; try again in a minute. | muse | none |  |
| 74 | every page, 503 | `Muse is busy or not available right now. Saved results still work.` | Live AI is busy or unavailable right now. Saved results still work. | muse | none |  |
| 129 | every page, request fails offline | `You seem to be offline or Muse could not be reached. Your work is safe; try again.` | You seem to be offline, or we couldn't connect. Your work is safe; try again. | muse | none |  |
| 239 | every page, runs menu | `Muse checks your runs before any live call.` | We check your runs before any live call. | muse | none |  |
| 274 | every page, runs menu while loading | `Loading saved Muse results · no live call` | Loading saved results · no live call | muse | none |  |
| 291 | every page, plans dialog | `20 Muse runs every month` | 20 live runs every month | muse | none | Plan wording; not a legal page. |
| 350 | every page, plans dialog before paid plans open | `Your 3 free Muse runs work now.` | Your 3 free runs work now. | muse | none |  |
| 492 | local demo mode only, sign-up dialog | `and Muse counts your runs.` | and we count your runs. | muse | none | Not shown on the hosted site. |
| 707 | every page, dismiss a move | `Why dismiss? (helps Muse refine recommendations)` | Why dismiss? (helps us improve your suggestions) | muse | none |  |
| 935 | / sample shop (guests and signed-in demo), first-visit tour | `Muse is your growth loop:` | This is your growth loop: | muse | none |  |
| 937 | / sample shop (guests and signed-in demo), first-visit tour | `Start from ads Muse already made` | Start from ads we already made | muse | none | "Muse Image staged your paintings" on the same line is a model credit beside the images: keep. |
| 1023 | /today sample brief | `No Muse credit is used to read it.` | Reading it uses no runs. | muse | none |  |
| 1038 | /today sample brief, watchlist chip | `fresh: 'Fresh Muse brief'` | fresh: 'Fresh brief' | muse | none | Sample only. AGENTS.md says own checks never map to `fresh`; keep that rule. |
| 1298 | /today own, no item picked yet | `Pick an item or service from your site and Muse drafts the words.` | Pick an item or service from your site and we draft the words. | muse | none |  |
| 1367 | /today sample brief source note | `Muse checks again when you run a re-check; it does not watch continuously.` | We check again when you run a re-check; we don't watch continuously. | muse | none |  |
| 1379 | /today own and signed out, brief card | `Reading a brief never uses a Muse credit.` | Reading a brief never uses a run. | muse | none |  |
| 1616 | / signed out, hero subtitle swap | `Everything here runs on saved Muse results, free.` | Everything here runs on saved results, free. | muse | none |  |
| 1623 | / signed out, hero path | `strong.textContent = '3 live Muse runs'` | strong.textContent = '3 live runs' | muse | none | Same as index.html 1271. |
| 2211 | every page, offline banner | `Reconnect to generate with Muse.` | Reconnect to generate. | muse | none |  |
| 2222 | every page, back online toast | `Back online. You can continue with Muse.` | Back online. You can carry on. | muse | none |  |

### `src/api/static/today.html`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 28 | /today, image ideas | `Create a scene with Muse</button>` | Create a scene</button> | muse | none | Top 10. |
| 42 | /today, research direction | `What should Muse look for?` | What should we look for? | muse | none |  |
| 47 | /today, under the results | `what Muse suggests →` | what we suggest → | muse | none | Top 10. |
| 48 | /today, "How these suggestions work" | `Live Muse can write a fresh plan after you enable it below.` | Live AI can write a fresh plan once you turn it on below. | muse | none | Same sentence in today.js 251, 253, 255, 256. |
| 49 | /today and /create, live box | `Muse AI &amp; account status` | Live AI &amp; account status | muse | none | Top 10. Same block in creator.html 41. The aria-label "Muse live generation status" becomes "Live AI status". |
| 49 | /today and /create, live box | `Enable live Muse AI (uses` | Turn on live AI (uses | muse | none | Top 10. |
| 49 | /today and /create, live box | `Write a fresh plan with Muse Spark (1 run)` | Write a fresh plan (1 run) | muse | none | A button, not an output, so no model credit. |
| 49 | /today and /create, live box | `Checking your account and live Muse availability…` | Checking your account… | muse | none | creator.html 41 says "Checking your account eligibility and live Muse availability…". |

### `src/api/static/today.js`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 793 | /today, live request after the session ended | `Your session expired before Muse started, so no run was used.` | Your session expired before we started, so no run was used. | muse | none | Same in creator.js 1491, research.js 37; account.js 705 says "ended". |
| 795 | /today, live request 5xx | `Muse is temporarily unavailable right now. No run was used` | Live AI is unavailable right now. No run was used | muse | `test_ux_error_loading_a11y.py` | Same in creator.js 1497, research.js 39. |
| 800 | /today, live request timed out | `Muse timed out and may still be processing. Check completion before paying for another request.` | This timed out and may still be finishing. Check your saved results before starting another paid request. | muse | none |  |
| 801 | /today, offline | `You appear to be offline or Muse could not be reached.` | You appear to be offline, or we couldn't connect. | muse | none | Same in creator.js 1504, research.js 45. |
| 816 | /today, live plan running | `Muse is writing three posts from your item and goal…` | Writing three posts from your item and goal… | muse | none |  |
| 822 | /today, live plan done | `Muse plan ready. Check the words and make them yours.` | Your plan is ready. Check the words and make them yours. | muse | none |  |
| 871 | /today, under a generated image | `'Muse scene · compare it with your photo'` | Keep | muse | none | A model credit beside a generated output is allowed. |
| 1486, 1505, 1509, 1518, 1526, 1529, 1534, 1535, 1539 | /today and /create, live box | `live Muse AI` | live AI | muse | none | Nine notes; 1518 says "live Muse request". Top 10 with the live box. |
| 1546 | /today, new scene running | `Muse is creating a new scene. This is a billed image request…` | Creating a new scene. This is a paid image request… | muse | none |  |
| 1569 | /today, new scene done | `notice(isEffectiveSample() ? 'Muse scene ready.` | notice(isEffectiveSample() ? 'New scene ready. | muse | none | Both branches of the line start "Muse scene ready.". |
| 410-463, 1018-1020 | /today sample shop | `Ek Onkar — Original artwork` | Ek Onkar: Original artwork (and the other sample titles) | dash | none | Sample content; same block in creator.js 398-451, 992-994 and reco-actions.js 25, 133. |

### `src/api/static/creator.html`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 17 | /create sample shop, channel note | `These accounts are not connected to Muse.` | These accounts are not connected here. | muse | none |  |
| 21 | /create, step 1 | `Muse prepares your files; you post them yourself.` | We prepare your files; you post them yourself. | muse | none | Top 10. |
| 23 | /create, step 2 | `Use live Muse to write a fresh draft from your details.` | Use live AI to write a fresh draft from your details. | muse | none |  |
| 24 | /create, writing help | `(optional): Muse draft and scene description` | (optional): AI draft and scene description | muse | none |  |
| 24 | /create, writing help | `Write a fresh draft with Muse</button>` | Write a fresh draft</button> | muse | none |  |
| 25 | /create, last step | `Muse walks you through outcome, audience and budget` | We walk you through outcome, audience and budget | muse | none |  |
| 25 | /create sample shop, last step | `See all saved Muse ads →` | See all saved sample ads → | muse | none | "the saved Muse Spark brief" on the same line is a source credit: keep. |
| 41 | /today and /create, live box | `Use live Muse AI when drafting or creating an image` | Use live AI when drafting or creating an image | muse | none | Also "Muse AI &amp; account status" and "live Muse availability" as in today.html 49. |

### `src/api/static/creator.js`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 967 | /create, under the photo | `A live request sends it to Muse only when you choose to generate.` | Keep | muse | `creator_journey_smoke.cjs` | Names where the photo goes, like the Privacy page. Keep. |
| 1324 | /create, product import fails | `Muse could not check ${host} right now.` | We couldn't check ${host} right now. | muse | none |  |
| 1487 | /create, image too large | `Muse finished, but the image was too large to send to this tab.` | The image finished but was too large to send to this tab. | muse | none |  |
| 1499 | /create, live request fails | `Muse could not complete this request right now.` | We couldn't complete this request right now. | muse | none |  |
| 1580, 1787, 1792, 1803, 1823, 1824, 1831, 1911 | /today and /create, live box | `Live Muse AI` | Live AI | muse | `creator_journey_smoke.cjs` | Eight notes and the mode badge ("Live Muse AI · 1 run per generation"); some say "live Muse AI". |
| 1582 | /create, live draft running | `Muse is writing your draft.` | Writing your draft. | muse | none |  |
| 1590 | /create sample shop, saved image | `Saved Muse image from this example.` | Saved image from this example. | muse | none |  |
| 1593 | /create, live scene running | `Muse is creating your scene.` | Creating your scene. | muse | none |  |
| 1599 | /create, no image returned | `Muse returned no image.` | No image came back. | muse | none |  |
| 1600 | /create, saved example instead of a new image | `The server returned a saved example, not a new image.` | We got a saved example, not a new image. | dev | none |  |
| 1604 | /create, image missing | `Muse finished, but the image did not come through.` | The image did not come through. | muse | none |  |
| 1617 | /create, under a generated image | `Generated with ${creative.produced_by \|\| 'Muse'}.` | Keep | muse | `creator_journey_smoke.cjs` | Model credit beside an output. |

### `src/api/static/account.js`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 75 | every page, account request timed out | `Muse took too long to answer.` | This took too long. | muse | none |  |
| 166 | account dialog | `'Muse generation available'` | 'Live AI available' | muse | none |  |
| 201 | account dialog title | `account: 'Your Muse account'` | account: 'Your account' | muse | none |  |
| 202 | sign-up dialog | `Save your work and unlock 3 free Muse runs.` | Save your work and unlock 3 free runs. | muse | none | Top 10. |
| 202 | sign-in dialog | `Sign in to generate with Muse and save your work.` | Sign in to generate and save your work. | muse | none | Top 10. |
| 273 | every page, live action while signed out | `Create an account or sign in to make a new Muse generation.` | Create an account or sign in to generate something new. | muse | none |  |
| 705 | every page, session ended | `Your session ended before Muse started` | Your session ended before we started | muse | `test_run_refunds.py` |  |

### `src/api/static/welcome.js`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 121 | /welcome, saving a link fails | `'Muse could not save this link.'` | 'We couldn't save this link.' | muse | none |  |
| 3293 | /welcome, "Three things to start with", no prices | `s3Strong.textContent = priceRange \|\| '—';` | s3Strong.textContent = priceRange \|\| 'Not found yet'; | dash | none |  |
| 3423 | /welcome, removing old examples fails | `'Muse could not remove them. Try again.'` | 'We couldn't remove them. Try again.' | muse | none |  |
| 3494 | /welcome gaps, services site with no prices | `Muse found no prices on your website.` | We found no prices on your website. | muse | none | Top 10. |
| 3495 | /welcome gaps, products site with no prices | `so Muse can compare your price range against competitors.` | so we can compare your price range with competitors. | muse | none | Top 10. |
| 3539 | /welcome gaps, competitors | `Tell Muse which shops sell similar products so it can rank your highest-impact moves.` | Tell us which shops sell similar products so we can rank your best moves. | muse | none | Top 10. |

### `src/api/static/workspace-modes.js`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 326 | every page, setup not finished notice | `Finish setup so Muse can bring in your listings` | Finish setup so we can bring in your listings | muse | none |  |

### `src/api/static/seller-memory.js`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 1198 | "What we remember", rescan changes | ``Before: ${d.before_value \|\| '—'} → New scan: ${d.after_value \|\| '—'}`` | Use 'Not set' instead of '—' | dash | none |  |
| 2761, 2763 | save conflict dialog, weekly time | `minutes_per_week ?? '—'` | minutes_per_week ?? 'Not set' | dash | none |  |

### `src/api/static/digest.html`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 8 | /digest meta description (search results) | `Free with your Muse account.` | Free with your account. | muse | none |  |
| 60 | /digest, draft settings | `stores preferences in your Muse workspace` | stores preferences in your workspace | muse | none |  |
| 145 | /digest signed out | `A free Muse account is required to subscribe.` | You need a free account to subscribe. | muse | none | Same in digest-signup.js 123. |

### `src/api/static/digest.js`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 278, 279 | /digest, weekly checks on | `Muse checks your watchlist once a week.` | We check your watchlist once a week. | muse | `test_auto_watchlist.py`, `test_auto_watchlist_e2e.py` | Same in daily_brief.py 149. |
| 386 | /digest own, no changes | `Muse checked their public pages and found no new, removed, or repriced pages.` | We checked their public pages and found no new, removed or repriced pages. | muse | none | Same in competitor_checks.py 468. |
| 395 | /digest own, first check | `Muse now knows ${totalPages} public pages across your watchlist.` | We now know ${totalPages} public pages across your watchlist. | muse | `test_auto_watchlist.py`, `test_own_competitor_checks.py`, `test_own_sources.py`, `test_youtube_videos.py` | Same in competitor_checks.py 478. |
| 408 | /digest own, never checked | `No Muse runs are used.` | No runs are used. | muse | none |  |
| 687 | /digest, request fails | `Could not reach Muse right now. Try again shortly.` | We couldn't connect right now. Try again shortly. | muse | none |  |

### `src/api/static/first-ad.html`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 29 | /first-ad intro | `Muse never logs into your Meta account, asks for passwords, or publishes automatically.` | We never log into your Meta account, ask for passwords, or publish anything for you. | muse | none |  |
| 184 | /first-ad export step | `Muse does not connect to Meta, transfer this ad automatically, verify your Meta policy status, or spend money.` | We don't connect to Meta, send this ad anywhere, check your Meta policy status, or spend money. | muse | none |  |

### `src/api/static/first-ad.js`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 208 | /first-ad budget hint | `Muse spends $0` | we spend $0 | muse | none |  |
| 257 | /first-ad checklist | `(Muse cannot verify or log into Meta)` | (we can't check these or log into Meta) | muse | none |  |
| 701 | /first-ad exported checklist | `Draft only: Muse did not connect to Meta or spend any money` | Draft only: nothing was sent to Meta and no money was spent | muse | none |  |

### `src/api/static/reco-actions.js`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 45 | / sample shop (guests and signed-in demo), move source | `Based on SikhiArt crawl (Nov 3)` | Based on SikhiArt's pages (Nov 3) | dev | none |  |
| 1024 | / own workspace, services move | `Muse reads a competitor\u2019s public pages` | We read a competitor\u2019s public pages | muse | none |  |
| 1090 | / sample shop (guests and signed-in demo), "Ask what to do next" answer | `'Muse understood: '` | 'We understood: ' | muse | none |  |
| 1099 | / sample shop (guests and signed-in demo), "Ask what to do next" error | `'Muse could not use that question: '` | 'We couldn't use that question: ' | muse | none |  |

### `src/api/static/research.js`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 82 | research example page | `Saved live Muse example. No new call made.` | Saved example. Nothing new was run. | muse | none |  |

### `src/services/usage_meter.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 21 | every live action, runs check fails | `Muse couldn't check your remaining runs. Try again in a minute.` | We couldn't check your remaining runs. Try again in a minute. | muse | `test_plain_server_errors.py` | Top 10 (with the rest of this file). Same in accounts.py 375. |
| 22 | every live action | `Muse couldn't start that live request.` | We couldn't start that live request. | muse | `test_plain_server_errors.py` |  |
| 23 | every live action | `Muse couldn't finish recording this run.` | We couldn't finish recording this run. | muse | `test_plain_server_errors.py` |  |
| 27 | every live action, live paused | `Live Muse is paused. Saved drafts still work.` | Live AI is paused. Saved drafts still work. | muse | none |  |
| 29 | every live action, free runs used | `Your 3 free Muse runs are used.` | Your 3 free runs are used. | muse | none |  |
| 32 | every live action, request already running | `Your earlier Muse request is still running.` | Your earlier request is still running. | muse | none |  |
| 33 | every live action, email not confirmed | `Confirm your email to use live Muse.` | Confirm your email to use live AI. | muse | none |  |
| 34, 167 | every live action, signed out | `Create an account and sign in to use live Muse.` | Create an account and sign in to use live AI. | muse | `test_research_run_review.py` |  |
| 100 | every live action, global cap | `Live Muse is busy right now.` | Live AI is busy right now. | muse | none |  |
| 114 | every live action, run not found | `Muse couldn't find that run.` | We couldn't find that run. | muse | `test_plain_server_errors.py` |  |

### `src/services/accounts.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 112 | account dialog opened inside a frame | `Open Muse in its own tab to manage your account.` | Open this site in its own tab to manage your account. | muse | none |  |
| 242, 276, 279 | sign-in fails | `Muse couldn't complete sign-in.` | We couldn't complete sign-in. | muse | `test_plain_server_errors.py` |  |
| 351 | live action, email not confirmed | `Confirm your email to use live Muse and save your work.` | Confirm your email to use live AI and save your work. | muse | none |  |
| 458 | saving when storage is full | `Muse can't save more data right now.` | We can't save more data right now. | muse | `test_abuse_controls.py` |  |
| 502, 509, 520 | Google sign-in fails | `Muse couldn't confirm that Google sign-in request.` | We couldn't confirm that Google sign-in request. | muse | `test_plain_server_errors.py` |  |
| 661 | Google sign-in fails | `Could not create your Muse session.` | We couldn't sign you in. | muse | none |  |

### `src/api/accounts.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 118 | sign-up, email sent | `the link opens Muse signed in.` | the link opens your account signed in. | muse | none |  |

### `src/api/bids.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 73 | / Ad results, bad CSV | `Muse couldn't read the campaign file.` | We couldn't read the campaign file. | muse | `test_demo_mode.py`, `test_plain_server_errors.py` |  |

### `src/api/content_plan.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 71 | /today, malformed request only | `A Muse plan needs both use_muse=true and ?live=true` | Something went wrong starting the plan. Reload and try again. | muse, dev | none | Only a malformed request reaches it. |

### `src/api/credits.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 76 | runs menu, signed out | `Runs are tracked on your Muse account.` | Runs are tracked on your account. | muse | none |  |
| 121 | runs menu | `Runs on Muse accounts are added through checkout.` | Runs are added through checkout. | muse | none |  |
| 21-22 | runs menu, local demo | `Credits are tracked on this server.` | Check whether a seller can see this; if so: "Runs are saved for this demo only and can reset." | muse, dev | none | Says "server instance" and "Hosted live Muse". |

### `src/api/demo.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 160 | live action without access | `This session doesn't have access to live Muse.` | This session doesn't have access to live AI. | muse | `test_plain_server_errors.py` |  |
| 165 | live action, unverified | `Live Muse needs a verified account here.` | Live AI needs a confirmed email. | muse | none |  |
| 187 | live action without access | `or try again with live Muse access.` | or try again with live AI access. | muse | `test_plain_server_errors.py` |  |

### `src/api/digest_email.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 200, 257 | /digest settings save fails | `Muse couldn't use those digest settings.` | We couldn't use those digest settings. | muse | `test_plain_server_errors.py` |  |

### `src/api/intel.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 108 | / and setup, social link pasted | `Muse can't read those pages` | We can't read those pages | muse | none |  |
| 382 | setup and editors, site blocks reading | `so Muse did not scan it.` | so we didn't read it. | muse, dev | `test_scan_guard.py` |  |
| 671, 676 | /digest own, check fails | `Muse couldn't check your watchlist right now.` | We couldn't check your watchlist right now. | muse | `test_auto_watchlist.py` |  |
| 1065-1411 | / sample shop (guests and signed-in demo), saved sample ads | `'Golden Temple Sunset Framed Canvas — Ready to Hang' ($129+)` | Keep quoted competitor titles; use ": " in our own sample headlines | dash | none | Sample content. |

### `src/api/main.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 217 | every page, Muse error | `Muse couldn't finish this request right now.` | We couldn't finish this request right now. | muse | none |  |
| 243 | every page, live AI not set up | `Live Muse is not configured on this server.` | Live AI isn't available here. | muse, dev | none |  |
| 327 | / and setup, site blocks reading | `so Muse can't read it.` | so we can't read it. | muse | none |  |
| 331 | / and setup, site unreadable | `Muse couldn't read that site's public pages.` | We couldn't read that site's public pages. | muse | `test_api.py` |  |

### `src/api/onboarding.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 242, 285 | /welcome, saving setup fails | `Muse couldn't save your setup changes.` | We couldn't save your setup changes. | muse | `test_plain_server_errors.py` | 285 says "couldn't finish saving your setup". |

### `src/api/research_targets.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 32 | /welcome, saved example | `Saved live Muse rehearsal for nplusalpha.com. No new research or API call.` | Saved example for nplusalpha.com. No new research was run. | muse, dev | none |  |

### `src/api/seller_memory.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 314 | "What we remember", replace fails | `Muse couldn't replace your saved business details.` | We couldn't replace your saved business details. | muse | `test_plain_server_errors.py` |  |

### `src/services/ad_connections.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 381, 384, 389, 444 | / own workspace, Ad results (flag off) | `Muse couldn't save that Meta ad account connection.` | We couldn't save that Meta ad account connection. | muse | `test_plain_server_errors.py` | 384 and 389 say "update". |

### `src/api/ad_accounts.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 369 | / own workspace, Ad results (flag off) | `more results than Muse can load at once.` | more results than we can load at once. | muse | none |  |

### `src/services/competitor_checks.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 187, 189 | /digest and /profile, watched site | `Muse saved {page_count} of their pages (they have more)` | We saved {page_count} of their pages (they have more) | muse | none | 189: "Muse now knows" becomes "We now know". |
| 322 | /digest, large site | `so Muse counts only` | so we count only | muse | none |  |

### `src/services/content_plan.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 483, 486 | /today starter plan | `This is a starter template, not a new Muse analysis.` | This is a starter template, not a new analysis. | muse | none |  |
| 529 | /today live plan | `Muse returned a channel you did not select.` | The new plan was for a channel you didn't pick. | muse | none |  |

### `src/services/daily_brief.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 148 | /today own, watchlist note | `Muse checks your watchlist when you press Check now (free) on your digest.` | We check your watchlist when you press Check now (free) on your digest. | muse | `test_own_sources.py` |  |
| 379 | /today sample brief | `Fresh Muse brief (` | Fresh brief ( | muse | none |  |
| 623 | /today sample brief source | `. No new Muse call was made to build this brief.` | . Nothing new was run to build this brief. | muse | none | 619: "fresh live Muse analyses from the 24-hour cache" becomes "fresh analyses saved in the last day" (dev). |

### `src/services/demo.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 269 | / sample, snapshot brief | `Computed in Python from the snapshot; no Muse call was made.` | Built from the saved snapshot; nothing new was run. | muse, dev | none | 256 says "do not read the pages with Muse". |

### `src/services/digest_email.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 159 | /digest, update fails | `Muse couldn't update your email digest.` | We couldn't update your email digest. | muse | `test_plain_server_errors.py` |  |
| 493 | weekly digest email, a changed page | `f" — {html.escape(str(change.before))}` | f": {html.escape(str(change.before))} | dash | none |  |
| 514 | weekly digest email, call to action | `Turn this into a post in Muse →` | Turn this into a post → | muse | none |  |

### `src/services/digest_preview.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 181 | /digest preview | `Draft paused — no emails scheduled` | Draft paused: no emails scheduled | dash | none |  |
| 401 | /digest preview, a change | `f"{title} — {before} → {after}"` | f"{title}: {before} → {after}" | dash | none |  |
| 426 | /digest preview subject | `[Preview — Draft paused]` | [Preview · Draft paused] | dash | none |  |
| 519 | /digest preview | `Preview generated from your saved Muse workspace` | Preview made from your saved workspace | muse | none |  |
| 613 | /digest preview, unchecked site | `Not checked yet — previews never crawl shops automatically.` | Not checked yet. Previews never check shops on their own. | dash, dev | none |  |
| 651 | /digest preview, old check | `(stale — older than 14 days)` | (older than 14 days) | dash | none |  |

### `src/services/product_reference.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 60 | /create, product import | `Muse couldn't read that product page.` | We couldn't read that product page. | muse | none |  |
| 64 | /create, product import | `so Muse can't import this product.` | so we can't import this product. | muse | none |  |
| 72 | /create, product import | `Muse couldn't use that address.` | We couldn't use that address. | muse | none |  |

### `src/services/research_targets.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 51, 98 | /welcome, suggested competitors | `Muse suggestions from your website snapshot` | Suggestions from your website snapshot | muse | none |  |

### `src/services/scan_guard.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 231 | every website check, timeout | `Muse couldn't finish checking this website in time.` | We couldn't finish checking this website in time. | muse | none |  |
| 249 | every website check, too many at once | `Muse is checking many websites. Please try again shortly.` | We're checking many websites. Please try again shortly. | muse | none |  |

### `src/services/seller_memory.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 498 | /welcome and /profile, testimonial card | `f"“{q_text}” — {q_author}"` | f"“{q_text}”, {q_author}" | dash | none |  |
| 726 | /welcome gaps, why we ask | `Decides whether Muse leads with commissions, gifts, or shop visits.` | Decides whether we lead with commissions, gifts or shop visits. | muse | none |  |

### `src/services/seller_profile.py`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 1128 | /welcome and /profile, YouTube gap | `so Muse can suggest posts in your own voice.` | so we can suggest posts in your own voice. | muse | none |  |

### `src/api/static/legal/privacy.html`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 42 | /legal/privacy, YouTube | `Muse uses YouTube API Services to import public channe` | We use YouTube API Services to import public channel… | muse | none | Nav approves wording. Same meaning; "we" is n Plus Alpha LLC, named at the top of the page. |
| 42 | /legal/privacy, YouTube | `to delete it from Muse.` | to delete it from your account. | muse | none | Nav approves wording.  |
| 44 | /legal/privacy, processors | `when you run live Muse requests` | Keep | muse | none | Nav approves wording. Names the processor in the Meta row. Change only together with the "live AI" decision. |
| 52 | /legal/privacy, retention | `because Muse needs them to provide the service.` | because we need them to provide the service. | muse | none | Nav approves wording.  |

### `src/api/static/legal/terms.html`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 37 | /legal/terms, YouTube | `<p>Muse uses YouTube API Services` | <p>We use YouTube API Services | muse | none | Nav approves wording.  |
| 37 | /legal/terms, YouTube | `Muse reads and stores the public metadata` | We read and store the public metadata | muse | none | Nav approves wording.  |
| 43 | /legal/terms, free trial | `3 free Muse runs` | 3 free runs | muse | none | Nav approves wording. Only together with the same change in the app and the plans dialog. |
| 41, 44 | /legal/terms, plans | `Muse Starter plan` | Keep | muse | none | Nav approves wording. The plan's name; it follows whatever the product is called. |
| 44 | /legal/terms, plans | `20 Muse runs per month` | 20 runs per month | muse | `test_legal_pages.py` | Nav approves wording. Only together with the plans dialog (muse-shell.js 291). |

### `src/api/static/legal/refunds.html`

| line | where it shows | current text | suggested text | rule | pinned by | note |
|---|---|---|---|---|---|---|
| 26 | /legal/refunds, free trial | `free trial of 3 Muse runs` | free trial of 3 runs | muse | `test_legal_pages.py` | Nav approves wording.  |
| 30 | /legal/refunds, plans | `for 20 Muse runs per month` | for 20 runs per month | muse | none | Nav approves wording. "Muse Starter" on the same line is the plan name: keep. |
| 44 | /legal/refunds, how to ask | `from the email address on your Muse account.` | from the email address on your account. | muse | none | Nav approves wording.  |
