# Design critique, Nov 30 (Claude)

**What was reviewed:**
- the integration branch at `69de7a2`: production `7d72c09` plus "What do you make?" and pass 19b;
- served locally, with the test suite's signed-in fixtures (`prod`: Wild Meadow Prints, products);
- screenshots at 375 px and 1440 px;
- measured: page height, buttons in the first screen, filled button colours, text under 14 px.

Nov 29's critique (`DESIGN_CRITIQUE_NOV29.md`) is mostly done: one shared header, one name per
page, task-first editors, phone and keyboard fixes, and a simpler own home.

## Overall impression

Every page now works, and the shell is consistent. The biggest remaining gap is that the
weekly loop the product is built around is not visible as a loop:
- **What changed:** "Not checked yet".
- **One move:** shown three times on the own home.
- **The draft:** two editors.
- **Logging the result:** only on `/progress`.

A creator who opens Muse on Monday has to assemble the loop themselves.

## Measured

| Page (375 px) | Screens tall | First-screen buttons | Filled button colours | Text under 14 px |
|---|---|---|---|---|
| Guest home | 9.2 | 7 (four calls to action in the hero) | green, gold, blue ×3 | 115 nodes |
| Own home | 4.3 | Analyze (1 run), Open today's studio, Hide | green, orange, blue ×3 | 49 |
| `/today` | 6.2 | Change item or goal, Edit, Add photo | dark green, green, mint | 59 |
| `/create` | 3.5 | 11, including the My workspace / Sample shop switch | dark green ×2, mint | 29 |
| `/digest` | 4.5 | none besides the header | green | 19 |
| `/progress` | 2.0 | + Log a result (30s) | green | 6 |

## Usability

| Finding | Severity | Recommendation |
|---|---|---|
| **No weekly loop on the own home.** The first screen is "Start here", then the four steps, "Your context", "Top next move right now" (a different move from Start here's) and "My actions". What changed this week and the last result never appear. | 🔴 Critical | One "This week" card at the top with four rows: **Changed** (new pages at a competitor, or "Check now · free"), **Move** (the one ranked move), **Draft** ("Open your draft" or its saved status), **Result** ("How did Tuesday's post do? Log it · 30 s"). It replaces Start here, Top next move and My actions. Start here's two options become the empty states of Changed and Draft. |
| **Two editors for one job.** `/today` (6.2 screens) and `/create` (3.5 screens plus four steps) both have website import, photo, destinations and the "Using:" line, and each links to the other ("Open Today's post →"). | 🔴 Critical | One editor, as the integrations plan says ("Today merges into This week and Create"). A quick path opens Create at "Make it yours" with the week's move and item filled in; the four steps stay for a custom post. Until then, never link the editors to each other at the top. |
| **Setup work sits above the draft.** `/today` on a phone shows "Add or change website", Find products, Remember this website, Save website only, and Choose an image before the post fields, which start about 1,600 px down. `/create` repeats the website panel in step 1. Setup already saved the website. | 🟡 Moderate | Open on the draft. Website and import move behind "Change item". The "We could not find listings" note becomes one line inside that panel, and it says "below", not "above". |
| **The first result costs a run.** Start here's filled button is "Analyze Brightpath Consulting · 1 run", while the free "Make today's post" is outlined. The activation metric is a first post copied or downloaded. | 🟡 Moderate | Make the free post the primary action and the analysis the secondary. Call it "Today", not "today's studio". |
| **The guest home still has four calls to action** (Create free account, See plans, Explore the free demo, 20-second tour). The plan tiers sit in the hero, and the sample's watchlist ticker ("300 pages analyzed · 2 new listings at SikhiArt") reads as the visitor's own data. The page is 9.2 phone screens with two `h1`s. | 🟡 Moderate | One promise that says what Muse does each week, one primary (Create free account) and one secondary (Explore the demo). Plans stay in the nav. Label the ticker "Sample shop", or hide it for guests. Cut the guest page to the demo loop. |
| **The own ticker repeats a zero and offers the sample.** "0 website pages scanned" and "Switch to Sample shop" sit in the dark bar above the own home. | 🟡 Moderate | Show only real facts there ("Watching 2 competitors · not checked yet · Check now"). Move the sample switch to the account menu. |
| **Setup step 1 has two buttons for one intent.** "Scan my website (free · 0 runs)" and "Continue to socials →". The kind options are ragged pills. | 🟢 Minor | Scan on Continue. Make the four kinds a 2×2 grid of equal cards, each with an example line: "Prints, paintings, pottery"; "Novels, poetry, nonfiction"; "Coaching, consulting, design"; "Some of each". |
| **Two "Add photo" buttons** on `/today`'s empty photo frame. | 🟢 Minor | Keep one. |

## Visual hierarchy

- **What draws the eye first:**
  - **Own home:** the dark watchlist bar, then the orange eyebrow pill, then Start here. It
    should be the week's card.
  - **Guest home:** the gold "See plans" button competes with "Create free account".
- **Emphasis is inverted on the move card.** "Why this fits: Prioritized by watched competitor
  Brightpath Consulting (Similar audience): 'Same clients'" is bold, green and larger than the
  move it explains.
  - Make the reason one plain muted line: "Because Brightpath targets the same clients."
- **Two display faces.** The guest hero uses sans, while section titles and the editors use a
  serif ("One good post today.", "See every social placement"). Pick one display face for
  `h1`/`h2`.

## Consistency

| Element | Issue | Recommendation |
|---|---|---|
| Filled buttons | The own home still fills in green (Analyze), orange (Change your goal) and blue ×3 (Request analysis). | Green fill for the one primary per view; everything else outlined. |
| Words | "runs", "crawl", "FREE CRAWL (0 RUNS)", "Draft & manual mode · 0 runs used", "Starter draft", "(all advertisers)". | Plain words: "free", "uses 1 of your 3 analyses". Never show "crawl". |
| Names | "Open today's studio" and "Open Today's post →". | "Today", as the shell names it. |
| Possessives | "Reach Wild Meadow Prints's buyer audience". | A name ending in s takes an apostrophe only. |
| Creator wording | `/create`'s title is "Something you made. A story worth sharing." for every products seller, including an author. | Book wording for `creator_kind: "books"`, in an author walkthrough like the products and services ones. |

## Accessibility (from the screenshots; Antigravity measures these properly)

- **Text size:** the guest and own homes still have the most text under 14 px: ticker chips,
  "Hide", "Link their exact page", "Edit". Antigravity's Nov 30 brief covers the CSS it was
  handed; the rest is in `index.html` (Claude).
- **Touch targets:** these look smaller than 44 px in the screenshots: Start here's "Hide", the
  ticker's "Switch to Sample shop", and the watchlist row's "Link their exact page" and "Edit".
- **No sideways scrolling** on any page at 375 px.

## What works well

- **Setup:** step 1 reads cleanly on a phone, and "What do you make?" sits right after the
  name, where it shapes everything after it.
- **The "Using:" line** ("Show it as a gift · 30 min a week · Edit") is the right weight for
  context.
- **The shared header** is consistent on every page.
- **`/progress`** is short and has one clear action ("Log a result (30s)").
- **Start here's two options** each say what they cost.

## Priority recommendations

1. **"This week" card on the own home** (Claude: `index.html`, `welcome.js`).
   - Changed, move, draft and result in one card.
   - The free post is primary.
   - It replaces Start here, Top next move and My actions.
   - It is the Monday plan from `INTEGRATIONS_PLAN_NOV29.md`, on screen before it goes by email.
2. **Editors open on the draft** (Antigravity: `today.*`, `creator.*`).
   - Website and import go behind "Change item".
   - No cross-links at the top.
   - One "Add photo".
   - Then one editor: a decision for Nav, because it removes a page.
3. **One primary colour and plain words everywhere** (Antigravity for its pages, Claude for
   `index.html` and `welcome.*`).
4. **Guest home** (Claude): one promise, two calls to action, a labelled sample ticker, a
   shorter page.
5. **Author walkthrough** (Antigravity): book wording for `creator_kind: "books"` on `/today`,
   `/create`, `/digest` and the moves.
   - Also: the possessive fix and a starter draft built from the scanned page titles instead of
     "Something new from …".
6. **Measure it:** a PostHog funnel (sign-up, setup done, first draft, first copy or download,
   first result logged) before and after items 1 and 2.
