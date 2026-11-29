# Design critique: Muse Growth Studio (Nov 29)

Claude, using the design-critique skill. Evidence: local screenshots of `/`, `/welcome`, `/today`,
`/create`, `/first-ad`, `/digest`, `/progress` and the account, sign-up and plans dialogs. They
cover 375 and 1440 px, with a guest and a signed-in "both" seller (Kiln & Wheel Pottery, mocked).
Script: Claude's scratchpad `design_shots.py` (local server, no live calls).

## Overall impression

- **What works:** the product is honest and specific. Run costs are stated before every paid
  action, logged results are labelled as the seller's own, and the own home now opens with
  "Your week at …" and a clear "Start here".
- **The biggest opportunity is coherence.** Each page looks and navigates like a different
  app, and the main task on each page sits below context the seller has already seen.

## Usability

| Finding | Severity | Recommendation |
|---|---|---|
| **Five different headers.** Every page has its own nav. Home: Weekly digest, First ad guide, Plans & pricing. `/progress`: Home loop, Daily desk, Weekly digest, First ad guide. `/today`: "← Your plan", "Full studio ↗". `/create`: none. Home never links to Today or Create, the two pages where the work happens. | 🔴 Critical | One shared header rendered by `muse-shell.js` on every page: Home, Today, Create, Digest, Progress, then plans and account. The current page is marked. |
| **One page, many names.** `/today` is "Daily desk", "today's studio", "quick daily desk" and "Daily Post Studio". `/create` is "Full studio" and "Create". | 🔴 Critical | One name per page, used in the nav, titles, buttons and links: Today, Create, Digest, Progress, First ad. |
| **Editors bury the task.** On a phone, `/today` shows "Your context" and the whole daily brief before "One good post today" (about 1,850 px down). `/create` puts the context card and four raw draft buttons above its own title: "Save to account", "Load from account", "Download draft backup", "Recover previous device draft". | 🟡 Moderate | Title and the post task first. Context becomes one collapsible line ("Using: Invite bookings · 45 min/week · Edit"). Drafts show a small status ("Saved on this device · Save to account") with backup and recover in a "More" menu. |
| **The own home opens with zeros.** The first row is "0 pages scanned", "1 competitor", "0 confirmed social channels" and "— price range", above "Start here". On a phone those four cards take most of the first screen. | 🟡 Moderate | Start here first. Show a stat only when it has a value, or turn the zero into its action ("Scan your website", "Confirm your socials"). |
| **Repeated blocks on the own home.** The Research, Create, Improve, Iterate strip is followed by a "1 Research" section, and "Top next move" repeats what "Start here" offers. | 🟡 Moderate | One "Do this next" card. A slim step indicator instead of four large tiles. |
| **The guest hero has four calls to action** (Create free account, See plans, Explore the free demo, 20-second tour). Above it, the sample shop's watchlist ticker ("Watching 4 competitors…") reads like the visitor's own data. | 🟡 Moderate | One primary (Create free account) and one secondary (Explore the demo); plans live in the nav. Hide the ticker for guests or label it "Sample shop". |
| **Empty "Your price positioning" card.** Mostly blank, with the explanation and button at the bottom. | 🟢 Minor | A compact empty state: one sentence plus "Scan shop prices". |
| **`/welcome` header on a phone.** It holds the product name, "Workspace setup · 4 quick steps", "3 runs left" (shown before an account exists), "Explore Sample shop instead", Sign in and Create free account. The title wraps to three lines. | 🟢 Minor | Product name plus one account action. Move "Explore the sample shop" under the form. Don't show runs to a signed-out visitor. |

## Visual hierarchy

- **What draws the eye first.**
  - Guest home: the dark hero headline "See what AI-powered growth looks like." It's strong, but
    it doesn't say what Muse does for the visitor.
  - Own home: the zero stats. That's wrong: "Start here" should be first.
- **Reading flow.** Both editors make the seller read context, brief and ranked moves before
  the place to make the post.
- **Emphasis.**
  - **Primary actions use four colours:** green (Analyze, Continue), orange-brown (Change your
    goal, Use this move, Make this post), blue (Request analysis, Add and analyze) and gold
    (See plans). A seller can't tell which one is the main action.
  - **Pills and badges everywhere:** orange chips on `/today` and `/create`, uppercase kickers
    on every card. They flatten the hierarchy.

## Consistency

| Element | Issue | Recommendation |
|---|---|---|
| **Brand mark** | Two marks: the brown "M" tile with "Muse Growth Studio" (home, setup, progress), and a green "m" circle with a serif "muse GROWTH STUDIO" (today, create). | One mark everywhere. |
| **Display type** | Serif headlines on `/today`, `/create` and the home gallery ("See every social placement…"), bold sans everywhere else. | One display face and one type scale. |
| **Buttons** | Four filled colours for primary actions. `/create`'s draft buttons are unstyled browser buttons. | Button roles: primary (one per screen, green), secondary (outline), quiet (text). Orange only for the seller's own context chips, gold only for plans. |
| **Kickers and pills** | Uppercase letter-spaced kickers on nearly every card, in several colours. | Keep kickers for page sections only; use plain text inside cards. |
| **Grids** | `/progress` puts "Hours logged" alone on a second row. | A five-up row, or 3 + 2. |

## Accessibility (quick read; Antigravity's phone and keyboard pass measures it properly)

- **Colour contrast:** the light grey helper text (for example "Saved snapshot · Nov 3" and
  "Accepts a bare domain…") looks below 4.5:1. Needs measuring.
- **Touch targets:** the primary buttons are large enough. Some inline text links ("Edit",
  "Hide", "Change their Ad Library page") look under 44 px tall on a phone.
- **Text readability:** body text is fine; the 11 to 12 px chips and kickers are hard to read
  on a phone.
- **Wrapping:** "Analyze Claycraft Studio · 1 run" wraps mid-label at 375 px. Use shorter labels
  ("Analyze · 1 run").

## What works well

- **Costs and provenance are explicit:** "Uses 1 run (you have 16 left)", "Results you logged.
  These are not measured automatically", the Transparent ROI rule.
- **`/progress` is the cleanest page:** clear cards, one action ("+ Log a result (30s)"),
  readable history.
- **The plans dialog is clear:** two prices, a "Best value" highlight, and renewal and cancel
  terms in plain words.
- **The setup step on a phone is a clean single column** with one primary button.
- **The footer is the same everywhere,** with the legal links and the analytics switch.

## Priority recommendations

1. **One shell.** A shared header and nav, one name per page, one brand mark, button roles and
   one display face.
   - **Owner:** Antigravity (`muse-shell.js` plus its pages). Claude hands over the header
     lines of `index.html` and `welcome.html`.
   - **Brief:** `antigravity-one-shell-nov29.md`.
2. **Task first in the editors.**
   - `/today` and `/create` open with the post task.
   - Context collapses to one line.
   - Draft saving shows a quiet status.
   - **Owner:** Antigravity, in the same brief.
3. **A simpler own home (Claude, pass 19b).**
   - Start here first, no zero stats, one "Do this next", a slim step indicator.
   - Compact empty states and shorter button labels.
   - Antigravity's six wording findings.
4. **The guest hero (Claude, after Nav's positioning call).** It depends on the homepage title
   decision.
   - One promise that says what Muse does.
   - One primary action.
   - No sample ticker for guests.
5. **Then the phone and keyboard pass** (`antigravity-mobile-keyboard-nov29.md`, already
   written). It goes after the shell, so it measures the final header and buttons.
