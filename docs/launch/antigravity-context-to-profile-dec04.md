# Antigravity brief: move "Your context" to Profile (D3 follow-up, Dec 4)

D3 (`gemini/own-workspace-d3-dec04`) was merged with one change from Claude's review:
- **What happened:** your branch hid `#smContextPanel` on the own Home without giving it another
  home. That panel holds the goal, time, audience, destination and YouTube videos, so sellers lost
  the only place to edit them.
- **The stopgap:** it stays on Home, under the two D3 cards, for now.
- **The guard:** `tests/test_own_home_full_workspace_e2e.py` fails if it is hidden there.

## Build (one branch, one PR into `claude/ux-gap-ad-loop-nov17`)

- **Profile gets a "Your context" section** between "What we know" and "Sites you watch". It
  renders `seller-memory.js`'s context panel:
  - give `renderHomeUI` a mount point (`#smContextMount`) that it prefers over `#journey`;
  - load `seller-memory.js` and `seller-memory.css` on `profile.html`;
  - render only the context panel there, not the ranked moves.
- **One workspace version per page.** `profile.js` and `seller-memory.js` each track their own
  `version` today, so on one page a card confirmation followed by a goal edit would hit a 409.
  - Share it: after any successful save, dispatch
    `window.dispatchEvent(new CustomEvent('muse:workspace-version', {detail: {owner, version}}))`.
  - Both scripts listen and take the higher version for the same owner.
  - No network calls in the listener.
- **Home:** remove `#smContextPanel` from the own Home once Profile has it. In
  `test_own_home_full_workspace_e2e.py`, change the guard to "visible on `/profile`, hidden on
  `/`".
- **Copy in that panel says "we":**
  - "What we remember";
  - "We rank your moves by …";
  - "We use this note when we rank your moves";
  - "We read the title of each video you paste".

  Update the tests that assert the old strings: `test_claude_files_a11y_e2e.py`,
  `test_any_business_home_e2e.py`, `test_youtube_videos_e2e.py`.

## Acceptance

- **The context panel on `/profile`:** for the 4 own accounts at 375 and 1440 px, edit the goal,
  edit the minutes, paste a YouTube link and save, each persisting after a reload. Then confirm a
  profile card and edit the goal in either order with no 409 dialog.
- **`tests/test_api_calls_per_page_e2e.py`:** raise `/profile`'s own ceiling by the seller-memory
  read only, and say why.
- **Mutation checks, each caught:**
  - the version event not dispatched (a 409 appears);
  - the panel left on Home;
  - a "Muse" string back in the panel.
- **The usual:** full gate, both audits, 8 contracts, local browser tests only, no SQL/env/live
  calls, version bumps and pins, and a report in
  `docs/launch/ANTIGRAVITY_CONTEXT_TO_PROFILE_DEC04.md`.
