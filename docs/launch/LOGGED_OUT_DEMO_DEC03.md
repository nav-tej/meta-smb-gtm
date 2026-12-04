# Logged-out demo redesign — Muse Growth Studio

Date: 2026-12-03
Status: design pass + interactive prototype. No repo code changed.
Prototype: `muse-logged-out-demo-prototype.html` in this workspace.
Repo checked: `nav-tej/meta-smb-gtm`, main, `src/api/static/index.html` (4,117 lines), `/today`, `/create`, `/digest`, `/first-ad`, `/welcome`.

## The problem today

The logged-out demo is a spectator experience, not a participant one.

1. **It shows someone else's shop.** The visitor reads Art of Sarabjit Singh's saved outputs. Their own shop does not enter the flow until `/welcome`, which is 4 steps and split from account creation.
2. **The hero CTA is wrong.** "Make today's post" goes to `/today`, not a demo run. "Explore the free demo" scrolls to a very long static page.
3. **Dead buttons teach the visitor the demo does not work.** "Request analysis" is disabled, "Re-check now" is disabled, "Live analysis is off in this demo" appears on three competitor rows. Every disabled control is a reason to leave.
4. **Value is below the fold and buried.** Format gallery first, then the journey, then a hidden "Open full workspace" section. The first post, the price gap, and the ranked next move are minutes of scrolling away.
5. **Numbers are stale and sample-only.** Snapshots are Nov 3. ROAS 3.80x is sample data. "~12 hours saved" is an estimate, not measured, and the page says so in small print.
6. **No outcome, no proof.** The Iterate step is three links. There is no before/after, no logged result, no "here is what happened after you posted".
7. **No personalisation, no carry-over.** A visitor who explores the sample and then signs up retypes everything. The demo does not hand off to onboarding.

Explee's demo is the benchmark to beat, not copy: paste a domain, the agent runs 6 steps in front of you, no signup, no card, about 70 seconds to an email draft, with buyer segments scored by fit. Muse should do the same shape, for organic posts instead of cold email.

## The new demo: "See your week's marketing, in 60 seconds"

One input, one run, one dossier. No account, no card, nothing posted.

### Entry (homepage hero, replaces the current hero)

- Headline: "See your week's marketing, in 60 seconds."
- Subhead: "Paste your shop link. Muse reads what you sell, finds who else sells it, and drafts your first post. No account. No card. Nothing is posted for you."
- One input: shop / website URL, with a primary button "Run the 60-second demo".
- Under it, two honest alternatives: "No website yet? Describe it in one sentence" and "Explore the sample shop".
- Shop-type chips that pre-fill the input: Fine artist, Handmade maker, Etsy seller. These are starting points, not a commitment.
- The sample shop stays, but as a fallback, not the default. One click loads Sarabjit Singh's saved data.

### The run (6 steps, ~60 seconds, progress + ETA shown)

Each step appears as it completes, with a real result, not a spinner. Steps, in order:

1. **Reading your shop** — your link, your listings, your prices. Sample: 72 works, 9 series.
2. **Finding similar sellers** — 4 competitors, 300 pages. SikhiArt, Fine Art America, Pixels, Saatchi Art.
3. **Spotting the price gap** — your $14–$22 prints vs SikhiArt at $60–$2,500. Entry price undercut by $38.
4. **Picking your audience** — 3 audiences scored 0–5, with the reason shown.
5. **Drafting your first post** — Ek Onkar, staged in a collector room. Caption, hashtags, 3 variants.
6. **Ranking your next move** — Empowering Women first, then the $14 starter print.

Technical note: this is the Phase 1 Run API from `docs/launch/EXPLEE_PARITY_DEC03.md` — `POST /api/v1/setup/runs` with an idempotency key, `GET /api/v1/setup/runs/{id}` for progress, ETA, steps, cards, and logs, server-side and resumable, keeping the run through sign-up. The logged-out demo is the first consumer of that API. Until it exists, the prototype runs on saved sample data and says so.

### The dossier (what the visitor gets)

**1. Your shop, as Muse read it.** Company card: what you sell, where you sell, where you post. 72 works, 9 series, 4 competitors, $14–$22 vs $60–$2,500. Labelled Sample when it is the sample shop.

**2. Audiences, editable.** Three audience cards with fit scores 0–5, pain, and reason. Gift buyers 4.6/5 (best fit), Collectors 4.1/5, Heritage & community 3.9/5. Clicking an audience changes the post caption. Copy Explee's segment screen here: it is the screen reviewers call the most useful, and the step that matters most to edit.

**3. Price gap, in one picture.** A single bar: you $14–$22, SikhiArt $60–$2,500. Source line underneath: public listing snapshots (Nov 3), 40 / 35 / 39 prices. No invented precision.

**4. First post, ready to review.** One staged image, three caption variants, format picker (Feed 4:5, Story 9:16, Square 1:1) that changes the preview. Buttons that all work in the demo: Copy caption, Try another variant, Save this draft. "Save" in the demo says plainly: saved in this demo only, create a free account to keep it.

**5. Ranked next moves, with reasons.** High impact: Feature your Empowering Women series (competitors don't have it). High impact: Lead with your $14–$22 Pixels prints (undercuts a $59.99 entry price). Medium: Make a gift-ready post. Each one links to "Make this post".

**6. What a live run would do next.** One honest paragraph: this demo used saved outputs from Nov 3. A live run re-checks your 4 competitors, reads their new listings and prices, and drafts this week's posts from your own products. Plus a "What stays sample, what goes live" disclosure.

### The conversion moment

The CTA appears at the moment of value, after the dossier, not before it:

- "Run this on your shop."
- "Free account. 3 live Muse runs on your own products. No card. Your shop link and audience pick carry over — you do not retype them."
- Primary: "Create a free account". Secondary: "Keep exploring the sample".
- The shop URL, one-sentence description, and chosen audience are carried into `/welcome` pre-filled. This is the sign-up persistence work already planned in `SETUP_RESEARCH_RUN_DEC03.md`.

## Rules for the new demo

- **No dead buttons.** If a control cannot do anything in the demo, hide it. Never show a disabled button with "Live analysis is off in this demo".
- **Every number is labelled.** Sample, Estimate, or Live, on the number itself, not in a footnote. The ~12 hours saved stays, but as an estimate with the working shown: ~1.5 min per competitor page by hand (300 pages ≈ 7.5 h), ~2.5 h to write a brief, ~2 h to draft and design one post.
- **One screen at a time on mobile.** Progress bar at the top, step cards appearing in order, dossier sections in the same order as the run. The current 4,117-line homepage with a sideways-swiping format gallery is the anti-pattern.
- **Human approval everywhere.** Copy, download, post it yourself. Nothing is posted, sent, or published by Muse. That is the trust story against Explee's auto-send.
- **Sample shop is a fallback, not the default.** The demo must work for a visitor with no shop, via the one-sentence path, and for a visitor with a shop link, via the run.
- **Freshness or honesty.** Either re-run the sample snapshots, or date them prominently and say what a live run would refresh. Nov 3 data presented as current is a trust bug.

## What not to build

- Cold email, B2B people search, email/phone lookup. Out of scope, per the parity doc: Resend bans cold outreach, and Muse never collects personal contact data or sends for the seller.
- Auto-publish, auto-send, or ad-account changes. The seller publishes.
- A fake live run. If the run is on saved data, say so on the step itself, not in a footnote at the bottom.

## Acceptance criteria

1. A logged-out visitor can go from homepage to a first post draft in under 60 seconds, without an account.
2. Every button in the demo does something, or is not shown.
3. The visitor's shop link, one-sentence description, and audience pick survive into account creation.
4. Every number in the demo carries a Sample / Estimate / Live label.
5. The demo works on a phone, one screen at a time, with no sideways swipe required to reach the first post.
6. No Nov 3 snapshot is presented as current without a date.

## Suggested build order

1. Hero + run + dossier, on saved sample data, with the truth labels and the carry-over to `/welcome`. This is the prototype in this workspace.
2. Run API (Phase 1, parity doc) so the demo reads a real link.
3. Audience editing and the 3-variant post, with the format picker.
4. Re-run the sample snapshots, or replace them with a fresher sample shop.
5. Measure: demo started, demo completed, first post copied, account created from the demo. Add those four events before launch.
