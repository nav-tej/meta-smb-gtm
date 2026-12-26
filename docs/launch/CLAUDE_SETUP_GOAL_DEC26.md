# The setup goal reaches the rest of the app (Claude, Dec 26)

## What was wrong

1. **The goal picked in setup stopped at setup.** Setup saves `onboarding.goal`. The ranked moves,
   the digest, Profile's "Your context" and Create's context bar read only `preferences.goal`,
   which holds what a seller types there. A seller who only did setup had no goal on those pages.
2. **Create showed a move's angle as the goal.** An author who wants subscribers read "Using: Show
   it as a gift".
3. **The digest ranked without the business type**, so a consultant was told to "Invite custom
   commissions".
4. **An author who wants readers never got a next change.** Results asked "How many copies sold?"
   and then said "We don't have the numbers to judge your last post."
5. **Profile had extra filled buttons** ("Edit setup", "Save as shop default") competing with the
   campaign's next step.

## What changed

- **One place turns the setup goal into words:** `SETUP_GOAL_WORDS` and `setup_goal()` in
  `src/services/seller_memory.py`. A test compares the words with `GOAL_LABELS` in `welcome.js`.
- **`GET /api/v1/seller-memory`** returns `setup_goal` and `setup_goal_words`, apart from
  `preferences.goal`. Reading or saving the context never turns the setup goal into a typed one, so
  a later change in setup still shows.
- **The ranker takes `setup_goal`.** A goal the seller typed always wins. Only `leads` moves the
  ranking (the inquiry move, for a services or mixed business). The other goals match no single
  move, so they change nothing, and Profile then says "Your goal is more readers. We rank your
  moves by your 30 minutes a week." instead of claiming the goal ranks them.
- **The daily brief, digest preview and weekly email** pass the setup goal. The digest preview also
  passes the business type.
- **Create's bar** shows the draft's goal, else the seller's, else setup's. Never a move's angle.
- **The next change** is judged by the question the seller answered. Rules:
  `CAMPAIGN_CONTRACT_DEC09.md`, "Next change". `scripts/creator_test_report.py` counts goals the
  same way, so `goal_result` can now read `counted` for authors.
- **Profile:** the header and context buttons are outlined.
- **Versions:** `seller-memory.js` and `profile.css` `20261226-sg1`.

No SQL, flag, env var, paid call or legal wording changed.

## Tests

`tests/test_setup_goal.py`: the words, the ranking, the three emails and briefs, the next change,
and Create and Profile in a local browser at 375 and 1440 px for an art shop, a consultant and an
author. Tests that pinned the old behaviour were changed on purpose:

- `test_typed_results.py`, `test_next_change_rules.py`, `test_result_guarantees.py`,
  `test_creator_test_report.py`: goals without a count now have one.
- `test_any_business_home_e2e.py`: expected "Goal: Share what you do" for a seller whose goal is
  "More client inquiries".

## Open

- **Results page (Codex has `progress.html`):** a consultant without a goal, or with a goal such as
  `audience`, is asked "How many orders or bookings?" and the page saves `orders`. The server's
  `primary_count` says `inquiries` for them. The stored answer still wins, so nothing is misjudged,
  but the page and the server should ask for the same thing.
