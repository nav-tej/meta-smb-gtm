# Setup as a research run, modeled on Explee's onboarding (Dec 3)

**Nav (Dec 3)**, after running Explee's onboarding on his mom's site: "this is a much better
onboarding flow experience and acquisition can you model ours to be more like it? this is the same
idea".

This replaces the chat interview in plan v2 item 1:
- **The new flow:** the seller pastes one link, watches us research their business, and confirms
  or fixes each finding.
- **When questions appear:** only as **Fix** on a card, or when the site gave us nothing.
- **What stays:** everything else in plan v2, including honest inputs, the onboarding cost cap and
  visual makers first.

## What Explee does (Nav's run, 11 screenshots)

- **Start:**
  - "Let's find your first customers";
  - one website box and "Create my project";
  - an "I don't have a website" link;
  - three short promise cards (we research, we build campaigns, we reach out).
- **Left rail:**
  - the business name with a Demo badge;
  - numbered steps: a check when done, a spinner while running;
  - three or four live lines under the running step ("checking 12 candidates", "keeping the 4
    closest");
  - "Wrong company or country?" right under step 1.
- **Main area: one result per step.**
  1. **Company card:** logo, one-line description, country, traffic chart, keywords.
  2. **The product:** three bullets, then "How buyers search" (three queries), then 14
     competitors as a favicon grid with "+2 more".
  3. **Six segment cards**, each with:
     - what to make for them;
     - a pain;
     - three criteria;
     - example names;
     - a company count and "% of your market".
  4. **A table** of companies.
  5. **A table** of people.
  6. **One personal email** per person.
- **While a step runs:** a proof card (price comparison, a customer count, a testimonial).
- **The ask comes at the action** ("Claim $30 credits & send"), with "What happens next": send,
  book meetings, learn and double down.

## Ours: four steps from one link

**The layout:**
- **The rail** shows the business name, a **Fix** button and four steps.
- **The main area** shows the current step's result.
- **At 375 px,** the rail becomes a top bar ("Step 2 of 4 · Finding businesses like yours").
- **Each step's log lines are real work,** returned by the server, never decoration.

### 1. Read your site (free, no account, about 10 to 20 seconds)

- **Where it comes from:** the deterministic profile scan (`/api/v1/profile/scan`).
- **Log lines:** "reading <domain>", "found 23 pages", "found 6 services", "found 9 photos".
- **The card shows:**
  - the name and logo;
  - a one-line description taken from the site's own words;
  - **what you sell or offer:** up to 6 items with photo and price when the page has them;
  - the place, only if the site states it;
  - the channels the site links to.
- **Fix** opens a short edit: name, what you make, a second link.
- **"I don't have a website":** three questions (what you make, who it's for, three photos).
  Etsy, Instagram and Amazon pages are not read.
- **No traffic chart:** we have no traffic data, and we never invent one.

**Built Dec 3 for services sites (Claude).** `POST /api/v1/profile/scan` (free) now returns
`services` and saves these as profile entries:
- the named offers under a "ways to work together" heading (`services.N`);
- the main call to action (`offer.entry`, for example "Book a GTM audit");
- free resources (`offer.free.N`);
- the "for whom" line in the headline (`audience.hint`, a guess the seller confirms);
- headlines with results (`proof.result.N`).

It also fixes four problems:
- the business name now comes from `og:site_name`;
- repeated quotes are de-duplicated;
- a button is never read as a shipping or returns policy;
- services wording no longer says "shop".

On nplusalpha.com this gives:
- **name:** n+α Ventures;
- **offers:** Fractional VP Marketing + RevOps, System build, Advisory;
- **main offer:** Book a GTM audit;
- **free resources:** Outbound Playbook, Velocity Calculator, GTM Framework;
- **for:** "B2B SaaS scaling to $100M+ ARR";
- **results:** three, including the HeyGen 5× ARR headline.

The home "Your context" fills its empty fields from these entries ("Get more GTM audit requests",
the buyer line, "GTM audit", "website"):
- saved answers always win;
- dismissed entries never come back.

**Step 1 calls this scan, and call 1 builds on its entries.**

### 2. Your offer, how buyers search, businesses like yours (onboarding Muse call 1)

- **Your offer:** a title and three bullets, each citing the page it came from.
- **How buyers search:** three to five phrases.
- **Businesses like yours:**
  - candidates from call 1, each checked by a free crawl (live site, similar offer);
  - at most 8 kept, as a favicon grid;
  - the log shows "checking 12, keeping the 6 closest".
- **Every card** has Right, Fix and Not me.

### 3. Who buys from you (same call 1)

- **Three to six audience cards.** For Nav's mom, for example:
  - Gurdwara committees;
  - families gifting for Gurpurab;
  - heritage schools.
- **Each card shows:**
  - what to make for them;
  - why they buy;
  - three signs of a good fit;
  - where they are (channel);
  - example *types*, never invented names.
- **No company counts or "% of your market"** without a real source.
- **The seller picks one or two.** They become the profile's audience entries and the goal, which
  also fills the home "Your context" and `/today` (Nav's Dec 3 complaint).

### 4. Your first posts (onboarding Muse call 2)

- **What gets made:** three drafts for the top audience on their main channel, from the playbook
  cell.
- **Each draft has:**
  - one of the seller's own photos from step 1 (no image generation at setup);
  - the caption;
  - "why this post" (cell, audience);
  - the lineage tag.
- **The actions:**
  - **for a guest:** "Save my studio (free account)";
  - **for a signed-in seller:** Copy, Download, I posted this.
- **"What happens next":** post it yourself, log how it did, and we suggest the next one from what
  worked.

## Call 1 test on nplusalpha.com (Dec 3, Nav approved)

**Ran:** the free scan (12 pages, 19 entries), then one Muse Spark call with the step 2 and 3
schema plus the presets below, then a free robots-respecting check of each similar business.

**Findings for the build:**
- **Reasoning eats the output budget.** Muse Spark used 4,402 of 5,236 output tokens reasoning.
  With a 3,000-token cap the first attempt came back empty (`MetaAPIError: empty message
  content`, which `chat_structured` does not retry). Give call 1 a 6,000-token cap.
- **Cost:** 2,699 tokens in and 5,236 out, about $0.026 at list price. Two calls per onboarding
  stay near $0.05, under the $0.25 target.
- **Presets:** all three right and cited: services (`/services`), leads (the free tools), LinkedIn.
- **Similar businesses:** 5 of 5 live and on topic after the free check (Kalungi, GTM Partners,
  Winning by Design, CS2, OpFocus). They are better than the old directory examples.
- **Audiences:** three, plausible but generic.
- **Offer wording was flattened** ("Part time marketing leader for software firms"). The prompt
  must keep the seller's own terms and the buyer's words (fractional, GTM, RevOps, B2B SaaS):
  plain sentences, expert vocabulary.

**Presets (Nav, Dec 3: "we should be more opinionated similar to the explee flow"):**
- Call 1 returns the business type, the goal and the main channel, each with one cited line.
- Setup shows them already chosen, with the reason: "We think you sell services: your Services
  page lists Fractional VP Marketing + RevOps." Each has Looks right / Change.
- Saved answers always win.
- **The free scan's own guess comes first,** so a guest sees it at step 1. Today
  `scan_site_for_profile` falls back to "art" and products unless every page is a service page.
  That's why a services site got artist wording. Fix that fallback first.

**Seeded:** Nav's own account (workspace version 14):
- **As cards:**
  - the scan entries;
  - the three audience cards, proposed;
  - business type services and goal leads, filled only where empty.
- **Kept in `preferences.profile_meta.research`:** the offer draft, the buyer searches and the
  similar businesses.

## The account and cost

- **Step 1 runs for guests:** it's free, and it's the hook.
- **Steps 2 to 4 need a free, verified account.** This is already our rule for paid calls.
  - The sign-in card sits between step 1 and step 2: "Create your free account to see who buys
    from you and your first posts".
  - Google or an email code, then the run continues where it stopped.
- **Cost:**
  - two Muse calls per onboarding;
  - the plan v2 target is $0.25 and the ceiling $0.50;
  - logged per run, with the daily trial pool.
- **A re-run** of steps 2 to 4 uses the seller's runs.

## Sign-up keeps everything (Nav, Dec 3: "save/persist context after user signup email verification")

**Today:**
- A guest's progress lives only in that browser (`muse.signup_handoff.v1`, 2 hours).
- The confirmation link always lands on `/account`.
- If the link opens in a phone's mail app, another browser or the next day, the guest's work is
  gone.
- Explee avoids this: it emails a sign-in code that is typed into the same tab.

**Ours:**
1. **The run is saved on the server from step 1.**
   - Table `muse_private.setup_runs`:
     - an unguessable run id;
     - the website;
     - each step's cards and the seller's fixes;
     - the IP hash for limits;
     - created and expiry times (7 days).
   - No personal data before sign-up.
   - New SQL needs Nav's OK to apply, and the same PR updates `account_deletion.sql`.
   - The browser keeps only the run id.
2. **Sign-up carries the run:**
   - **Email:** the run id goes into the new user's metadata at sign-up.
   - **Google:** it goes into the OAuth `next` target.
   - **The confirmation link:** it returns to `/welcome?step=2`, not `/account`.
3. **A code in the same tab.** The confirmation email shows a 6-digit code, typed into the
   sign-up card, and keeps the link as a fallback.
   - **Needs:** a change to the Supabase email template and a `verify` endpoint (Nav's OK for the
     auth setting).
4. **On the first verified sign-in, by any path, the server attaches the run to the account.**
   - It writes the profile entries, the onboarding fields and the competitors.
   - Then the run continues at step 2 by itself.
   - **One claim per run:**
     - only the account that signed up with it, or the signed-in guest who started it;
     - never another account.
5. **Tests:**
   - a guest finishes step 1, signs up and verifies in a *new* browser context: the run is
     attached and step 2 starts;
   - an expired or unknown run starts fresh with a plain note;
   - a second account cannot claim the run;
   - the Google path keeps the run.

## The app after setup: the same rail (Nav: "our onboarding and application")

**Explee's app keeps the onboarding rail as its navigation:**
- research;
- competitors;
- the campaigns list with "New campaign";
- customers;
- people;
- emails;
- one banner for the paid step and "What happens next".

**Ours, after setup:**
- **The rail items:**
  1. Your business (the profile);
  2. Similar businesses;
  3. Who buys: the audiences list, with "Add audience";
  4. Posts: this week's drafts for the chosen audience;
  5. Results.
- **One banner:** runs left, or the trial, and "What happens next: post it yourself, log how it
  did, we suggest the next one".
- **What it replaces:**
  - the Home / Create / Digest / Progress / First ad header (D3 is superseded);
  - `/today`, `/create`, `/digest` and `/progress` become rail views over the same workspace.
  - First ad moves under Posts.
- **Order:**
  1. **Phase 1:** the research run and the home page.
  2. **Phase 2:** the rail app, migrating one page at a time, each with its existing tests.

## What we don't copy

- **Pressure tactics:** countdown timers and "only 9 trial spots left this hour" (false scarcity).
- **A card for a free trial.**
- **Invented numbers:** company counts, market shares, traffic, customer counts, testimonials we
  don't have.
- **Sending on the seller's behalf.** We never send to a seller's customers. Finding people and
  their emails needs a lawful data source, so it's parked.
  - A later "places to pitch" list (a muralist's commission prospects, a consultant's target
    firms), which the seller contacts themselves, can come once we have that source.

## While it runs

Show real things only, for example:
- the sample artist's finished example;
- "Free: 3 runs a month, no card";
- "You post it yourself; we never post or email for you".

## The home page: better than explee.com (Nav, Dec 3)

Nav: "ours needs to be better than their home page acquisition flow it's the exact same idea but
powered by muse for now".

**Their home page:**
- **Above the hero:** a "$9 median cost per lead" badge.
- **Hero:** "Get 1 to 3 hot leads in 24 hours free", with two chips (no staff needed, $30 in free
  credits).
- **The start:** a website box and "I don't have a website".
- **Proof:**
  - four customer cards with a quote, leads and cost per lead;
  - a testimonial wall.
- **"We run the entire pipeline":** four rows with an animated example each (learns what you
  sell, figures out who buys it, finds the people, writes the emails).
- **The catch:** a visitor sees nothing about their own business until they sign in with an
  emailed code.

**Where we win:**
1. **Your own result on the home page, before any sign-up.**
   - Step 1 (free) runs inline under the website box: name, what you sell, photos found.
   - Explee asks for an email first.
2. **A real, clickable example instead of animated mock-ups.**
   - "See it on a real shop" plays the saved research run for the three reference sellers: Nav's
     mom's art shop (with her OK), an author, and nplusalpha.com.
   - Every number shown is real.
3. **A promise sized for creators:**
   - **the shape:** "Your first week of posts, from your website, in about 2 minutes. Free.";
   - **chips:** "No marketing experience needed" and "3 free runs, no card";
   - **subline:** "We read your site, find who buys from you, check what similar businesses are
     doing, and write posts you can share today."
4. **The whole loop, not just the first send.**
   - Their pipeline ends at the email.
   - Ours shows five rows, each with a saved real example:
     - learns what you sell;
     - finds who buys it;
     - checks what similar businesses changed;
     - writes this week's posts;
     - learns what worked.
5. **Price shown plainly:**
   - free, then Starter at $12 a month (verify the live Stripe price before it goes on the page);
   - theirs is $89 to $99 a month plus usage.
6. **Phone first.** Many creators will open it on a phone, so the website box, the step 1 result
   and the example must work at 375 px.
7. **Honest proof.**
   - Until the 10-creator test, the page says "Early access: free while we build with our first
     creators".
   - Real results and quotes only, with permission, after the test. No counters or logos we
     don't have.

## The paywall (Nav: "they even have a stronger free trial pay wall")

**Theirs (one overlay):**
- "$30 free credits" and what it buys (estimated replies and meetings);
- a testimonial with results;
- a 5-minute countdown;
- "Only 9 trial spots left this hour";
- a card required ("you won't be charged yet");
- consent to email on the seller's behalf;
- "Start free trial".

**What to take:**
- **It comes at the moment of action, after the value is shown.**
- **It says what the trial buys.** Ours lists deliverables, not invented outcomes:
  - 12 more post drafts this month;
  - weekly checks on 6 similar businesses;
  - unlimited fixes to your profile.
- **One screen:** the plan on the left, payment on the right, "cancel anytime" in plain words.

**What not to take:**
- the countdown (it reset between Nav's screenshots: 6:18, then 4:54);
- the "spots left" bar;
- outcome estimates we can't back.

These are fake urgency, and they don't fit plan v2's honest inputs.

**Decision for Nav: a card-on-file trial.**
- **Explee requires a card for its free trial.** It also filters out fake sign-ups, which helps
  our abuse limits.
- **Option A:**
  - the research run and first 3 posts are free with a verified email (no card);
  - the paywall comes at "Make next week's posts" or "Turn on weekly checks", as a 7-day trial
    with a card, then Starter.
- **Option B:** keep today's 3 free runs with no card.
- **Option A also needs:**
  - a Stripe trial setting (Nav's OK);
  - Terms and Refunds wording (Nav reads the exact text);
  - an auto-renewal reminder email before the first charge;
  - comp codes for family testers.

## Decision for Nav: a "people to pitch" step

**Explee's core is finding the people and writing each an email.** That also fits some of our
sellers, for example:
- a muralist pitching gurdwaras and schools;
- a consultant pitching founders.

**What it needs:**
- a licensed company or people data source (paid; GDPR and CAN-SPAM duties);
- drafts only, with the seller sending from their own email. Plan v2 keeps "we never send for
  you".

**Recommendation:** after the 10-creator test, as step 5 for sellers whose buyers are businesses.

## Parity with Explee's API

The capability-by-capability map, mapped to organic distribution, is in `docs/launch/EXPLEE_PARITY_DEC03.md`. Its Phase 1 list (run API, audiences as campaigns, fit scores, the "what's next" state, usage, feedback) is part of this build.

## The build

- **Backend:** three step endpoints that return `{cards, log}` and save their results as
  profile entries (`source: setup_run`):
  - `site` (free, deterministic);
  - `market` (call 1: steps 2 and 3, verified accounts only);
  - `posts` (call 2).
  - **Resumable:** a reload continues from the last finished step.
- **Frontend:**
  - `/welcome` becomes the rail and main layout, with `tokens.css` (style C).
  - The guest home hero becomes the website box that starts step 1.
- **Owners:**
  - **Antigravity** pivots setup v2 to this: the rail UI, the three step endpoints, and the home
    page. Keep what fits from the uncommitted setup v2 work: the offer guess and the welcome
    rebuild.
  - **Claude** owns:
    - sign-up persistence (`setup_runs`, the claim on verification, the email code);
    - review and merge;
    - the home "Your context" prefill from the saved entries.

## Acceptance

Run on Nav's mom's site and on nplusalpha.com (on local fixtures in tests; live only with Nav's
OK):
- **Speed:** step 1 within 20 s.
- **Cost:** steps 2 and 3 take one Muse call and step 4 one; the logged cost is ≤ $0.25.
- **Content:**
  - a services site's first post is about a real service from its site;
  - every card claim links to its page, or says "our guess".
- **Fixes stick:** a Fix survives a re-run.
- **Layout:** no horizontal scroll at 375 px; the sign-in step resumes the run.
