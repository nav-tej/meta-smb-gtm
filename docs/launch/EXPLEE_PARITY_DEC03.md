# Explee parity, mapped to organic distribution (Dec 3)

**Nav:** "theirs is more focused on lead gen and cold email whereas ours is going to be more around
organic distribution but whatever we can scope replicating from what they've built to have or
maintain parity with their offering we should too".

**Source:** Explee's public API reference (`api.explee.com/public/api/docs`, read Dec 3), plus
Nav's run of their app. Their API is about 90 endpoints. Explee:
- finds companies and people;
- finds emails and phones;
- runs cold-email campaigns from its own mailboxes;
- manages the replies;
- bills per credit ($0.01).

**Our rule stays:** we prepare, and the seller publishes. We never send for the seller and never
collect personal contact data.

## Status

**have** = live today · **partial** · **build** = planned below · **skip** = not for us.

| Explee capability | Our organic version | Status | Phase |
|---|---|---|---|
| Create a project from a domain, or from business / customer / place answers when there is no website (202, then poll until ready) | The research run from one link, or three answers ("I don't have a website") | partial (setup v1) | 1 |
| Async tasks with progress, ETA and `task_id`; idempotency keys | The research run reports progress and ETA, is resumable, and one click starts it once | build | 1 |
| Plain language to structured filters (free) | "Describe your business in a sentence" turns into kind, offer and audiences, editable | build | 1 |
| Company search from a definition, scoring each criterion 0 to 5 with reasoning | "Similar businesses": candidates verified by a free crawl, each scored on 3 fit criteria with the reason shown | partial (research targets) | 1 |
| Companies by domain (enrichment) | Profile scan of the seller's site and each watched site | have | – |
| Campaigns: targeting, brief, language, schedule | **Audiences as campaigns:** each audience has a brief, a main channel, a posting cadence and the playbook cell | build | 1 |
| The campaign's first email, plus a preview for 3 leads | The audience's first post, plus 3 variants (playbook structures) to pick from | build | 1 |
| Approve the lead list, then sending starts | Approve the week's plan; drafts are ready to post | partial (This week's plan) | 1 |
| Campaign status: send state, blocking reason, next action, allowed actions | One "what's next" state per audience ("needs a photo", "out of runs", "post due Thursday") | partial | 1 |
| Balance, today's spend, usage by day | Runs left, spend this month, cost per onboarding, usage by day | partial (runs left) | 1 |
| Feedback endpoint | "Send feedback" in the app (for the 10-creator test) | build | 1 |
| Start, stop, archive and unarchive campaigns; daily budget; monthly cap | Pause, archive or restore an audience; minutes per week; monthly run cap | partial (time budget) | 2 |
| Campaign and project analytics: sends, replies, reply rate, hot leads, spend, cost per lead | Posts prepared, posts published, results (inquiries, bookings, orders, followers), minutes, runs, cost per result | partial (`/progress`) | 2 |
| Per-step and per-variant email performance | Per playbook structure and cell results from the lineage tags already on every draft | partial (tags only) | 2 |
| Inbox, hot leads, lead status (Hot / Demo / Won / Lost), notes | A results log per post: inquiry, booked, sold, with notes. We can't read DMs until channels connect | partial (log a result) | 2 |
| Import your own leads (30k, async, per-row outcome) | Import past posts and their numbers (Instagram / LinkedIn / YouTube exports, CSV), so we learn what worked | partial (YouTube links) | 2 |
| Suppression and dedup lists | "Don't post about" and "don't repeat within N weeks" lists; excluded competitors | partial (subjects to avoid) | 2 |
| Autopilot | Weekly autopilot that *prepares* next week's drafts and emails the seller; never publishes | build | 2 |
| Auto-reply | Suggested replies to comments (drafts only) | skip for now | 3 |
| Webhooks (hot lead, reply, meeting booked, lead erased) | Webhooks or Zapier: plan ready, competitor changed, result logged | build | 3 |
| Public API with keys, rate limits, `/me` | Public API and MCP server, so a seller's own agent (Claude, ChatGPT) can run the studio | build | 3 |
| GDPR erasure, with an erased event | Self-serve "Delete my account" (today operator-run) | partial | 2 |
| People search, email and phone lookup, find-and-enrich | Out for organic. A later "places to pitch" step needs a licensed data source and sends nothing | skip | – |
| Sending infrastructure (domains, mailboxes, warm-up) and cold sending | Out: the seller publishes on their own channels | skip | – |

## Email sending: what Resend allows (checked Dec 3)

**Resend's acceptable use policy:**
- bans unsolicited messages "including cold outreach";
- bans purchased or scraped lists;
- mail only to recipients who explicitly opted in;
- complaints must stay under 0.08% and bounces under 4%, or the account "may be shut down
  without warning".

**Consequences:**
- **Cold sending through Resend is out.** One seller's cold list could also shut down the Resend
  account that nplusalpha.com mail would share.
- **Domain warm-up is a different product.** Explee buys lookalike domains, sets up mailboxes and
  warms them up. Resend offers none of that, and building it is months of work.

**What Explee itself uses (public DNS, Dec 3).** They publish no list of subprocessors: their
privacy policy and compliance FAQ name no providers.
- **Their own product mail** (for example the sign-in code Nav received) goes through **Resend**:
  - `resend._domainkey.explee.com`;
  - `send.explee.com` with SPF `include:amazonses.com` and the Amazon SES feedback MX, which is
    Resend's standard setup.
- **Company mail:** Google Workspace and Zoho.
- **Cold outreach does not go through Resend.** Their API has `domain-suggestions` ("suggest free
  .com domains and the package to order"), `domain-availability` and `mailboxes`, and their page
  says "pre-warmed domains".
- **So they buy separate domains for each customer** and send from real mailboxes on them. The
  mailbox vendor isn't public.
- **"Extend Resend" therefore can't copy their outbound.** That would be a domain-and-mailbox
  business:
  - buying domains;
  - DNS;
  - mailbox seats per customer;
  - warm-up;
  - rotation;
  - reply sync;
  - suppression.
- **If parity is ever needed,** integrate the seller's own outbound tool account through its API
  (they connect their account; we push approved drafts). Don't build the infrastructure.

**What fits instead:**
1. **Quick (about a day; Phase 1 or 2): outreach the seller sends from their own inbox.**
   - Each pitch or collaboration draft gets "Copy" and "Open in Gmail / Outlook".
   - Newsletter drafts export to the tools sellers already use (Kit, Mailchimp, Substack,
     Beehiiv).
   - Low volume, from a warmed personal inbox: it delivers.
   - The seller remains the sender, so CAN-SPAM and GDPR duties stay theirs; we show a one-line
     reminder.
2. **Medium (1 to 2 weeks, needs Nav's approvals): email to the seller's own opted-in list,
   through Resend Broadcasts.**
   - **Isolation:** a separate Resend account from our transactional mail.
   - **The seller's side:**
     - a consent statement on import;
     - their postal address;
     - unsubscribe handled.
   - **Limits:**
     - small caps at first;
     - sending pauses automatically near the complaint limit.
3. **Not planned:** cold sending, bought mailboxes, warm-up networks.

## The organic counterparts Explee lacks (our edge)

- **Where your buyers gather.** Public places only (hashtags, communities, newsletters, podcasts,
  fairs and events), per audience. This is the organic version of "find the people".
- **What similar businesses changed.** Weekly competitor checks, which we already have.
- **The playbook.** Per channel, format and goal, with lineage. It improves from results across
  sellers.
- **The visual maker's flow.** The seller's own photos turned into posts.

## Phase 1 build list (with the research run)

1. **Run API:**
   - `POST /api/v1/setup/runs` takes a domain or three answers and an idempotency key, and returns
     `run_id`.
   - `GET /api/v1/setup/runs/{id}` returns progress, ETA, steps, cards and logs.
   - Server-side and resumable.
   - It keeps the run through sign-up (`SETUP_RESEARCH_RUN_DEC03.md`).
2. **The one-sentence description** turns into a structured profile (free when deterministic;
   otherwise it joins Muse call 1).
3. **Fit criteria:** similar businesses are scored 0 to 5 on three criteria, with reasons.
4. **Audiences as campaigns:**
   - brief, channel, cadence, cell;
   - the first post plus 3 variants;
   - approve the week.
5. **The "what's next" state** per audience.
6. **Usage:** runs left, month spend, cost per onboarding, usage by day.
7. **"Send feedback"** in the app.

**Owners:**
- **Antigravity:** items 1 to 5, with the research run.
- **Claude:**
  - sign-up persistence;
  - usage (item 6);
  - feedback (item 7).
