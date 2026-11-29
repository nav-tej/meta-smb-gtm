# Integrations and simplification plan (Nov 29)

Open source projects to study first, and which ones we may copy code from: `OSS_REFERENCES_NOV29.md`.

Claude, for Nav. Built on what Muse already has:
- **Setup and context:** saved setup and seller memory.
- **Research:** competitor research and weekly checks (flag off), the Meta Ad Library links, and
  the read-only Meta ad connection (built, needs Meta Business Verification and App Review).
- **Email and jobs:** the weekly digest email (built, needs Resend), and scheduled jobs with
  leases (built, need SQL and `CRON_SECRET`).
- **Plumbing:** Stripe, PostHog, YouTube video links.

## The rules that stay

- **Muse prepares; the seller publishes.** No writes to ad accounts and no sending on a seller's
  behalf to their own customers from Muse's servers.
- **Read-only connections.** Every connection asks for the least access, can be removed by the
  seller, and is named on the privacy page in the same change (`tests/test_legal_accuracy.py`
  enforces this).
- **Honest numbers.** Results are measured or logged, never modelled.
- **An integration earns its place** only if it feeds the weekly loop: what changed, what to do,
  the draft, the result.

## The weekly loop everything feeds

"Your Monday plan", by email and on the home page:
1. what changed at your competitors this week;
2. one move;
3. the post and a customer email already drafted;
4. one tap to log the result.

Most of it is built and switched off: the digest, the competitor checks and the leases. Nav's
`NAV_GO_LIVE.md` steps 2 to 5 turn it on.

## Tier 1: no outside approval needed (build next)

| Add | What the seller gets | Effort |
|---|---|---|
| **Customer email** as a format in Create | Each move also comes as an email to the seller's own customers (subject, preview line, body, HTML and plain text) to paste into Mailchimp, Klaviyo, Shopify Email, Gmail and so on. | Small |
| **Tracked links** | Every link Muse writes carries UTM tags (`utm_source=instagram&utm_medium=social&utm_campaign=muse-<move>`), so visits show up in the seller's own Shopify, Squarespace or GA4 analytics. No integration needed. | Small |
| **Google Ads Transparency link** per competitor | "See their Google ads", next to the existing Meta Ad Library link. A link only; Google has no public API for it. | Small |
| **Google Ads Editor export** | A CSV the seller imports into Google Ads Editor: search campaign, ad groups from the research, keywords, and responsive search ads within Google's limits (30-character headlines, 90-character descriptions). The seller reviews and publishes. | Medium |
| **YouTube channel** (`codex-youtube-channel-nov29.md`) | Muse reads the channel's recent uploads through the YouTube Data API with one key from Nav, and uses them for moves and posts. | Medium |

## Tier 2: OAuth connections (Nav registers each app; Google and Shopify review them)

| Connect | Value | Gate |
|---|---|---|
| **Email platform drafts:** Mailchimp first, then Klaviyo and Kit | "Send to Mailchimp as a draft" creates an unsent campaign in the seller's own account and audience. The seller presses send. Muse never holds their customer list. | Each platform's OAuth app registration |
| **Shopify**, read-only orders | Results fill in automatically from orders that came through Muse's tracked links. Real ROI on Progress, with no typing. | Shopify app review, plus approval to read customer data on orders |
| **Google Search Console**, read-only | "Searches that already find you" become post ideas, which is strong for services businesses. | Google OAuth app verification |
| **Meta ad account and Instagram insights**, read-only (built behind a flag) | Ad and post results arrive without a CSV. | Meta Business Verification and App Review |
| **Google Ads reporting**, read-only | The Bid Advisor reads real Google Ads data instead of a CSV. | Google Ads developer token (Basic access application) and OAuth verification |

## Not now

- **Sending email to a seller's customers from Muse.** Muse would become the processor of
  their customers' personal data: per-seller domain setup, consent records, unsubscribe
  handling, spam risk and data agreements. Draft into their email tool instead.
- **Creating or changing ads.** This means spending a seller's money, is a breaking change to
  "read-only", and needs heavy app review.
- **Auto-posting to Instagram or Facebook.** It's possible later through Meta's publishing API,
  but it needs App Review and carries liability. Keep the one-tap handoff.

## Simplify the experience

1. **Three places, not seven.**
   - **This week** (home): the Monday plan.
   - **Create:** post, email, ad export.
   - **Results** (Progress): log and ROI.
   - The digest becomes the email version of This week. First ad becomes a format in Create.
   - Today merges into This week and Create.
   - Do this after the shared header lands (`antigravity-one-shell-nov29.md`).
2. **Template-first onboarding.** Setup ends on a drafted first post for the seller's own
   business, not on a dashboard.
3. **One activation metric, measured.**
   - **Activated:** first post copied or downloaded within 7 days of sign-up.
   - **PostHog funnel:** sign-up, setup done, first draft, first export, first result logged,
     paid.
   - Every UX change above is judged against it.
4. **Lifecycle email** (after Resend is live): welcome, "your first post is ready", the Monday
   plan, and "how did it go?" three days after an export.
5. **Churn reasons.** The Stripe portal's cancellation survey is now on (Nov 29). Review it
   monthly next to PostHog.

## What carries over from Nav's growth work (Comfy, June 2026 sprint notes)

- **Activation as the lead metric:** D1 activation was the sprint's first target. Here: first
  post exported.
- **Template- and agent-first onboarding** (the May 2026 competitor study): start the user
  inside a finished example of their own, not an empty tool.
- **Lifecycle messaging tied to product events** (the customer.io work).
- **Churn reasons joined to Stripe's cancellation feedback,** not collected from scratch.
- **Goal setting:** hold the conversion rate under rising sign-up volume, and track an absolute
  weekly number (new paying sellers) as the growth goal.
