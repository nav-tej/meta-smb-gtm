---
name: Growth Studio (powered by Muse)
version: 1
direction: "C, Clear (Nav, Dec 1): plain sentences, big buttons, tap-to-answer chips, one question at a time"
colors:
  ink: "#0f2a1d"
  muted: "#4a5a51"
  line: "#dde3df"
  surface: "#ffffff"
  stone: "#f6f6f4"
  primary: "#0f4d2e"
  primary-ink: "#ffffff"
  primary-hover: "#0b3a22"
  mint: "#eef7ea"
  selected: "#c9efb6"
  focus: "#2f6fd6"
  success: "#0f4d2e"
  warning: "#8a5a00"
  warning-surface: "#fff6e0"
  error: "#b42318"
  error-surface: "#fdecea"
typography:
  display:
    family: Figtree
    weight: "800"
    size: 28px
    line-height: "1.2"
  title:
    family: Figtree
    weight: "800"
    size: 22px
    line-height: "1.25"
  body:
    family: Figtree
    weight: "400"
    size: 16px
    line-height: "1.55"
  label:
    family: Figtree
    weight: "600"
    size: 14px
    line-height: "1.4"
  scale: "14 / 16 / 18 / 22 / 28 / 36"
rounded:
  sm: 8px
  md: 12px
  card: 16px
  pill: 999px
spacing:
  "1": 4px
  "2": 8px
  "3": 12px
  "4": 16px
  "6": 24px
  "8": 32px
  "12": 48px
components:
  button-primary: "colors.primary fill, colors.primary-ink text, rounded.pill, 48px tall, label weight 800. One per view."
  button-outline: "1.5px colors.primary border, colors.primary text, transparent fill, rounded.pill, 44px tall"
  button-text: "colors.primary, underlined on hover and focus"
  chip: "1.5px colors.ink border, rounded.pill, 40px tall; selected = colors.selected fill"
  chat-bubble: "studio: colors.stone; seller: colors.mint; rounded.card; max 75% width"
  fact-card: "colors.surface, 1px colors.line, rounded.card; source link and confidence; Right / Fix / Not me chips"
  post-card: "image first on colors.surface or colors.stone (never mint), caption, one Copy button"
  warning-note: "colors.warning-surface, colors.warning text, rounded.md, never blocks free drafting"
---

# Growth Studio design system

The look for every seller-facing page: style C, "Clear", chosen by Nav on Dec 1, with Gemini's
fixes from plan v2 (`docs/launch/PLAN_V2_DEC01.md`, item 10). The tokens above are normative;
`src/api/static/tokens.css` mirrors them as CSS custom properties, and
`tests/test_design_tokens.py` keeps the two in step.

## Principles

1. **One thing to do per screen.** One filled button (`button-primary`); everything else is
   outline or text.
2. **Plain sentences.** Write what the seller gets, in their words. Never "run", "crawl",
   "watchlist", "digest", "handoff", "placement" or a model name on a seller's first screens.
   Never "Muse" as the speaker: the studio says "we".
3. **The seller's work is the colour.** Artwork, book covers and product photos sit on white or
   stone. Mint is only for small, non-visual status pills and the seller's chat bubbles, so it
   never tints their work.
4. **Tap, don't type.** Questions come one at a time with chips. Every chip question has
   "Something else" and "Not sure, help me think".
5. **Show where it came from.** Every fact we state about a seller shows its source and whether
   it's a guess.

## Type

Figtree, self-hosted Latin-subset WOFF2 in `src/api/static/fonts/` (SIL Open Font License).
- **Weights:** 400, 600, 800.
- **Fallback:** `"Figtree", system-ui, -apple-system, "Segoe UI", sans-serif`.
- **Scale:** 14 / 16 / 18 / 22 / 28 / 36 px.
- **The 800 weight** is for the one line that matters on a screen, the H1 and the primary button.
- **Body text** is 16 px; nothing a seller must read is under 14 px.
- **Headings** get `text-wrap: balance`.
- **One H1 per page.**

No fonts are loaded from Google's servers: that would add a processor to the privacy page
(`tests/test_legal_accuracy.py`).

## Colour and contrast

- **Forest `primary`** carries the one primary action, and success states.
- **`ink`** on white measures 15.6:1, and **`muted`** on white 7:1.
- **White on `primary`** measures 9.9:1.
- **`warning`** and **`error`** pass AA on their surfaces.
- **Focus:** a 2 px `focus` outline with a 2 px offset on every interactive element.

## Layout and spacing

- **Spacing:** the 4/8 scale above. Groups are laid out with gap, not margins.
- **Phone first:**
  - 16 px side gutters;
  - 44 px minimum targets (48 px for the primary button);
  - no sideways scroll.
- **Cards only when the card is the thing you act on:** a fact card, a post card or a competitor
  row. Sections are separated by space and type.

## Components

These are described in the front matter. They live in `tokens.css` as variables first; pages adopt
them as they're rebuilt (setup v2 first, then This week, Results and Profile).

## States

- **Loading:** progress lines that say what's happening ("Found 14 prints with prices"), never a
  bare spinner.
- **Empty:** one sentence and one action.
- **Error:**
  - what went wrong and what to do, in plain words;
  - a failed import is one line, never a panel of controls.
- **Warnings** (spend guardrails) are `warning-note`. Free drafting is never blocked.

## Motion

- **Transitions:** 150 to 200 ms ease-out on colour and opacity only.
- **Reduced motion:** honour `prefers-reduced-motion`.
- **No decorative animation.**
