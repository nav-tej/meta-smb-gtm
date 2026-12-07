# Antigravity brief: a calmer guest home, new items on Profile, page copy (Dec 7)

Coordinator: Claude. Branch `gemini/guest-home-copy-dec07` from `origin/claude/ux-gap-ad-loop-nov17`
(`the Dec 7 release` or later). One PR into `claude/ux-gap-ad-loop-nov17`. Local browser tests only
(127.0.0.1). No SQL, env, Vercel or live Muse calls.

## 1. The guest home hero (after your inline demo)

At 375 px the hero now stacks:
- the subtitle;
- the promise line;
- the link box with a filled "Read my pages";
- four business-type chips across three rows;
- "Preview the sample shop dossier";
- a second filled button ("Create free account →").

At 1440 px the header adds a third filled "Create free account". That breaks the Nov 30 rule of
one filled button per view, and the chips push the main action below the fold on a phone.

**Do:**
- **One filled button in the hero:** "Read my pages". The hero's account button
  (`#heroStartFreeBtn`, `.hero-btn-primary`) becomes an outlined button:
  - add `.hero-btn-outline` next to `.hero-btn-primary` in `pricing-modal.css`;
  - keep its id, `data-hero-primary`, `data-track` and the text the shell sets;
  - leave the header button unchanged.
- **Chips after the scan:** hide `.demo-chips-row` until a Step 1 result shows. Then show them
  under "We think you offer …" as "Not right? Pick one:". The scan's own guess still decides
  when the visitor picks nothing.
- **Subtitle:** "We check what similar sellers changed, pick one move that fits your time, and
  draft the post. You review it and post it yourself." (copy audit, top 10 #1).
- **Keep:** the `<title>`, the h1, `.hero-path`, "Explore the free demo ↓", the activation events
  and the signed-out `/` ceiling of 8 calls.

**Tests** (extend `tests/test_logged_out_demo_v2_e2e.py`):
- at 375 and 1440 px, exactly one element in `.logged-out-hero` has the filled button style;
- no chip is visible before a scan, and chips are visible after one;
- "Read my pages" is above the fold at 375 × 812.

## 2. New items reach the profile cards

Your sync applies edits and removals from "What we remember" to the cards. An item **added** there
still shows only after a reload.

**Do it without a network call in the listener** (the AGENTS.md rule for
`muse:workspace-version`):
- add to each card in the profile payload the entry keys it groups, for example `card.keys`;
- in `syncCardsFromMemoryEntries`, place an accepted entry that is on no card into the card whose
  keys include `entry.key`, or a last "Also on your profile" card;
- never place `dismissed` or `proposed` entries.

**Tests:** extend `test_profile_two_way_memory_card_sync_e2e`. An item added in "What we
remember" appears on a card with zero extra `GET /api/v1/profile` calls, for 4 accounts at 375
and 1440 px.

## 3. Page copy from the audit

Apply every `src/api/static/` row of `docs/launch/HERMES_COPY_AUDIT_DEC06.md` (the "Findings by
file" tables). Leave out:
- the `legal/` rows (Nav approves those);
- rows whose suggestion is "Keep";
- the "Local tools" row (Nav decides).

**Rules:**
- Use **"live AI"** for the paid switch unless `docs/launch/HANDOFF_DEC07.md` says Nav chose
  another term.
- Where a row says "Pinned by", change that test's expected text in the same commit and say so
  in the PR.
- Bump the `?v=` of every script you change on every page that loads it, and update the version
  pins (`tests/test_ad_loop_links.py`, `tests/test_state_aware_copy.py`,
  `tests/test_signup_followup_e2e.py`).
- Add `tests/test_seller_copy_we.py`. It fails when `src/api/static/*.html` or `*.js` has "Muse"
  followed by a verb ("Muse can", "could", "couldn't", "is", "checks", "reads", "finds",
  "prepares", "walks", "will", "did", "does", "never", "understood", "returned", "finished",
  "took") outside comments. Keep an explicit allowlist for "Muse Growth Studio", model credits
  and the photo note in `creator.js` 967.

## Mutation checks (report each)

1. Make the hero account button filled again: test 1 fails.
2. Show the chips before a scan: test 1 fails.
3. Drop the placing of new entries in `syncCardsFromMemoryEntries`: test 2 fails.
4. Put "Muse could not save this link." back in `welcome.js`: `test_seller_copy_we.py` fails.

## Report

`docs/launch/ANTIGRAVITY_GUEST_HOME_COPY_DEC07.md`, with:
- the screenshots at 375 and 1440 px (hero before and after a scan, `/profile` after adding an
  item);
- the full gate, both audits, the 8 Node contracts and the 4 mutations.

Commit and push after each part. Leave nothing uncommitted.
