# Design review, Dec 1 (gstack /design-review)

Claude ran gstack's `/design-review` (v1.105.6, gstack's headless browser) against a local fixture
server (`127.0.0.1`, never `*.vercel.app`).

- **Viewports:** 375 px and 1440 px.
- **Guest pages:** home and setup (`/welcome`).
- **Art seller's pages** (fixture `prod`, Wild Meadow Prints): home, the "What Muse remembers"
  memory dialog, Create (`/today`) and First ad.
- **Lens:** Nav's target user, a solo creator who is not a marketer (an art shop, a consultant,
  an independent author).

## Scores

| Category | Grade | Why |
|---|---|---|
| Visual hierarchy | D | The guest home led with another shop's watchlist strip; the own home opens on a chore; `/today` can open on a failure note. |
| Typography | C+ | The body and page headings use the system font, the serif Fraunces is on one heading, and 35 elements fall back to Times. Two H1s on the guest home; heading sizes jump 54 / 28.8 / 16 / 38 / 21.6 / 17.3 px. |
| Spacing and layout | C | Stacked cards everywhere (steps, "Your context", "My actions", Research). |
| Color and contrast | B | Contrast fixed Nov 30; one filled primary per view since pass 21. |
| Interaction states | C | 43 targets under 44 px on the guest home; three edit buttons at the top of `/today` ("Edit details", "Edit", "Change item"). |
| Responsive | B | No sideways scroll; the formats now swipe. |
| Content and microcopy | D | "run(s)" 5 times on the own home, plus "watchlist", "Digest", "Muse Spark" and "handoff". The memory dialog says "None saved" after setup read the site. |
| AI slop | C | Hero eyebrow chip with ✦, a radial-glow hero, coloured left borders on step tiles, and the cream / serif / terracotta "first AI look". |
| Motion | B | Reduced motion honoured since Nov 30. |
| Performance feel | not measured | |

- **Design score: C.**
- **AI slop score: C.** "Competent, but it looks like many AI-built tools."

## First impression (guest, 1440 px)

- **The message:** "a polished AI marketing tool, but busy before it's clear."
- **My eye went to:**
  1. the dark watchlist strip above the hero;
  2. the headline;
  3. the green "Create free account".

  The strip outranked the promise.
- **One word:** crowded.
- **Weight:** 883 words, and 11 header items for a guest.

## Goodwill (a new seller, from the guest home to a first post)

```
Goodwill: 70 ████████████████████░░░░░░░░░░
  Guest home   70 → 55  (-10 another shop's watchlist before the promise, -5 "runs")
  Setup        55 → 35  (-10 four steps, three of them asking for things Muse could find,
                         -5 "primary marketplace shop URL", -5 nothing shown back until the end)
  Home         35 → 20  (-15 opens on "2 competitors: not checked yet … Uses 1 run")
  Create       20 → 15  (-10 failure note and six controls before the post, +5 free and says so)
  FINAL: 15/100 (critical)
```

## Findings

| # | Impact | Finding | Status |
|---|---|---|---|
| 001 | high | `updateHeroCtas` (`muse-shell.js`) replaced the hosted subtitle for good whenever it drew before the account check answered. That was always the case, so production guests read "Everything here runs on saved Muse results, free." instead of the promise. | **Fixed** `47b29b1` |
| 002 | high | Guests met another shop's watchlist strip ("Watching 4 competitors (6 catalog & shop pages tracked)", "300 pages analyzed") above the promise. | **Fixed** `47b29b1` (hidden for guests) |
| 003 | high | The own home's "This week's plan" opens on a chore: "2 competitors: not checked yet. … Uses 1 run (you have 3 left)", with two buttons, before the move and the post. The move reads like marketer-speak ("Reach … buyer audience with a ready-to-gift angle"). | Plan: post first (Claude, Phase C) |
| 004 | high | `/today`, when the website could not be read, opens on "We could not find listings …" plus Find products, Enter details manually, Try sample shop, Remember this website and Save website only, before any post. Three edit buttons sit at the top. | Antigravity, setup v2 brief |
| 005 | high | The memory profile is hidden and empty. "What Muse remembers" sits behind a button under a card that explains ranking. After setup read the website, "Observed facts (from your pages)", "Interpretations" and "Preferences" all say "None saved". `/seller-memory/scan` only turns page titles and price hints into entries. | `MEMORY_PROFILE_PLAN_DEC01.md` |
| 006 | medium | Setup step 1 used developer wording: "Website or primary marketplace shop URL", "Accepts a bare domain or full https:// link", "without spending a run". | **Fixed** `47b29b1` |
| 007 | medium | Setup is four steps (business, socials, competitors, how you work). Three of them ask for things Muse could find or suggest later. | Plan: one required step |
| 008 | medium | Jargon on the seller's pages: "run(s)", "watchlist", "Digest" (in the nav), "Muse Spark" (`/today`), "handoff" (`/first-ad`). | Plan: a words list in the setup v2 and home briefs |
| 009 | medium | The own home's eyebrow repeated the business name above "Your week at …". | **Fixed** `47b29b1` |
| 010 | medium | Typography has no system: the system font as the main face, one serif heading, Times fallbacks, two H1s. | Claude: a DESIGN.md and a type pass |
| 011 | medium | Cards for everything; coloured left borders on the step tiles and "My actions"; a ✦ eyebrow chip in the hero. | Claude: home simplification |
| 012 | medium | 11 header items for a guest at 1440 px (Home, Create, Digest, Progress, First ad, bell, sample switcher, Local tools, Plans, Sign in, Create free account). | Nav decision D3 |
| 013 | polish | 111 text items under 14 px on the guest home (mostly the sample demo's chips). | Later |

## Quick wins shipped (`47b29b1`)

- **FINDING-001:** the guest subtitle race. The old code fails
  `test_guest_subtitle_survives_a_slow_account_check_e2e`.
- **FINDING-002:** the guest strip.
- **FINDING-006:** setup wording.
- **FINDING-009:** the duplicate eyebrow.

## Not run

- **The outside-voice (Codex) pass:** Codex is out of usage.
- **impeccable's detector:** not installed.
- **A DESIGN.md:** none exists. Claude will write one from the rendered system in Phase C.

## What it means

The pages are close to fine one by one. The problem is the order of work they ask of the seller:
- **Today:** link a site, then add socials, pick competitors, set time, check competitors, spend
  a run, choose an item, then write.
- **The product's promise:** "Muse learns your business, drafts this week's post in your words,
  and tells you one thing to do next."

The plan to close that gap is `docs/launch/MEMORY_PROFILE_PLAN_DEC01.md`.
