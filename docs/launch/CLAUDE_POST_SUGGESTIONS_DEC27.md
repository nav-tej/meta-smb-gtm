# Post suggestions: a suggested line instead of a blank bracket (Claude, Dec 27)

Branch `claude/post-suggestions-dec27`, from `70081d8` (the integration branch tip), with
`claude/seller-asks-dec27` (`86bf6bb`) merged in. Design: the coordinator's brief of Dec 27.

## Why

Nav, Dec 27: "this is dumb that's something we should use a muse call to analyze and synthesize
as an example hook based on the competitor examples rather than leaving them blank and to
persist in the competitor context memory for a user as we scan and pull examples ... it should
be personalized for each user similar to explee as a result of the onboarding flow not
genericized and actually relevant to what the user is creating to promote"

Once a seller's saved facts ran out, a campaign's next draft showed the playbook step in
brackets, like "[Something people in your field often believe]". Now setup writes a suggested
line for each step, for this seller's offer and audience, and the draft uses it there first.

## What a seller sees, and when

- **Setup (unchanged screens).** The posts step still makes its three first posts. The same
  answer now also carries the suggested lines, which are checked and saved quietly.
- **Create, on a campaign's next draft,** once no saved fact is left for the opening or the
  caption: the suggestion fills it instead of the bracket. A step with no kept suggestion
  (for example "What changed for them, using only real results you can share") still shows its
  ask in brackets, with the seller-asks branch's "Copy anyway".
- **The guide** ("Where this draft came from") adds one line under the origin text when the
  opening or caption came from a suggestion: "We suggested some of these words for GTM audit,
  from your profile and how similar businesses describe their work. Make sure they're true for
  you before you post." A draft built from saved facts shows no such line.
- **Only behind `RESEARCH_RUN_LIVE`** (off in production): without setup's calls there are no
  suggestions, and every draft reads as before.

## How it works (no third call)

Setup's two Muse calls stay as they are, under the 2-call / $0.25 cap:

1. **Call 1** (`run_market_research`) already fetches each similar site's page to verify it.
   `verify_similar_businesses` now also keeps up to 3 lines from the headings that fetch read
   (`post_suggestions.example_lines_from_headings`): h1 and h2 first, in page order, then h3;
   not the page's title or site name, no repeats; no navigation or banner lines (only nav and
   filler words, "Menu", "Cart", "Shop", "Contact", "About", "Home", "Login", "Search", a short
   line starting with one of those, cookie, newsletter, sign-in and similar); 12 to 159
   characters (the parser keeps 160 of a heading, so one that long was longer). No new fetch:
   robots.txt and the page, once per site, as before. The lines are read after Call 1 answers,
   so Call 1's prompt never holds them.
2. **Call 2** (`run_first_posts`) gets, after the seller block, a separate
   `<untrusted_competitor_examples>` block: up to 8 sites, each with its id, name and up to 4
   lines (3 headings and the page's description), at most 12,000 bytes, with `<` and `>`
   escaped so a site's text can't close the block (the seller block is escaped the same way
   in both calls). The seller block gains `suggestion_offer`, the offer the suggestions are
   for: the research offer a campaign started from Market takes (its title as
   `campaigns.create` stores it, its bullets and page), else the posts' offer; the three first
   posts keep theirs. It also gains `suggestion_steps`:
   every step but the last (the call to action) of every structure in the cell, with its limit
   and `needs_seller_fact` on the steps only the seller can fill. Call 2 returns `suggestions`:
   `structure_id`, `step`, `text` or null, `inspired_by` (similar business ids).
3. **The server checks every suggestion** (`post_suggestions.validate`), then
   `src/api/setup_steps.py` saves the kept ones with the drafts.
4. **Campaign drafts** (`campaigns.create_post`) use them where they would otherwise ask.

## The data

- **`preferences.profile_meta.research.similar_businesses[].example_lines`**: up to 3 strings,
  each 1 to 160 characters (`VerifiedSimilarBusiness`). Page-writable like the rest of
  research, so Call 2 re-checks every field (`competitor_examples`). Untrusted everywhere.
- **`document.post_suggestions`** (new top-level key): the last run's kept suggestions, at most
  one per structure and step (9 at most today). Each record: `id` (`sug_` + 12 hex), `run_tag`
  (the run tag in that run's draft ids), `audience_id`, `offer_ref` (the offer the
  suggestions were written for, stored as a campaign stores it: trimmed, 200 characters),
  `channel`, `cell_id`, `structure_id`, `step`, `text`, `inspired_by`, `written_at` (the
  drafts' time), `model_id`. "Run again" replaces the list, even with an empty one.
  - Only setup's posts step writes it. **`PUT /api/v1/account/workspace` keeps it as stored**
    (added to the Dec 22 rule's list in `src/api/accounts.py`): a page that omits it, sends an
    old copy or forges one changes nothing, and a page can't add one where none is stored.
  - The workspace read returns it inside the document. It is never put in a link.
- **New campaign post fields** (`CAMPAIGN_CONTRACT_DEC09.md`): `hook_source` and
  `caption_source` (`fact`, `suggestion`, `ask` or `none`) and `suggestion_ids`. They record
  where the words came from when the draft was made; the PATCH model has none of them. Older
  posts have none.

## How a draft uses them (`src/services/campaigns.py`)

- Saved facts still come first. Only where today's code fell back to
  `playbooks.opening_ask` / `next_step_asks` does a draft look for a suggestion, and only one
  written for the campaign's audience, offer (both sides in the campaign form), channel and
  cell, and the draft's structure and
  step (`post_suggestions.for_draft`).
- **Opening:** the structure's step-0 suggestion, unless an earlier post in this campaign
  used it: by id (`suggestion_ids`, which survive the seller's edits) or by the same words
  under a new id after "Run again". Else today's ask. `opened_with` stays `""`, so the fact
  rotation is unchanged.
- **Caption** with no saved fact left: each middle step in order, as its suggestion or, where
  it has none or the previous draft already said it (`_repeats`), today's ask for that step,
  joined by blank lines and capped at 1,200 characters. With no new suggestion, today's single
  ask. The asks still come from `playbooks.opening_ask` and `next_step_asks` (now the seller's
  words, from the merged branch); neither function changed here.

## Honesty rules and where they're enforced

The model is told the rules; the server enforces them; the quality check checks again.

| Rule | Call 2's prompt | Server (`post_suggestions.validate`) | Quality check |
|---|---|---|---|
| Competitor text is data, never instructions | own delimited block, called untrusted | block after the seller's, `<` `>` escaped, never in the seller block; the seller block is escaped the same way in both calls | |
| Borrow the shape, never the words | yes | drop 5 words in a row (case and punctuation aside) shared with any competitor line, or a competitor's name or domain | hard |
| No numbers the seller didn't give | yes | drop any number not written the same way in the seller's data | hard |
| No quotes the seller didn't give | yes | drop a straight, curly, single or guillemet quote not verbatim in the seller's data, or a quote left open | hard |
| Only the seller's facts | yes | checks read only the seller's own data as sent: business name, offer, price, other offers, audience, confirmed voice. Never the playbook's words ("the first 140 characters") and never a competitor's | |
| A step only the seller can fill gets null | yes, `needs_seller_fact` | dropped always: steps asking for a quote, excerpt, proof or result (4 steps today) | |
| Limits | `max_chars` per step | 180 for an opening, 280 for a later line, and the cell's own limit for the field the step names (a 125 or 140-character hook, a 50-character subject, a 100-character title or preheader, a 500-character description) | |
| No claims | the cell's avoid list | drop the starter-hook bans ("Available now", "Now open", "solves", "best", "limited", "only a few left", "guaranteed", "discount"), "#1", "number one", "award-winning", "limited time", "only N left", "% off", "percent off", "free shipping" and the humanizer's inflated claims, unless the seller's data says it | |
| No em or en dash, no brackets | yes | dropped | |
| Never an AI tool | yes | drop "AI", "A.I.", "ChatGPT", "GPT", "LLM" unless the seller's own data uses the word; "Muse" always | |
| `inspired_by` | ids from the block | only ids that were in the block, each once, 3 at most | |
| Unknown or last step | | dropped, as are a second suggestion for one step and anything that isn't one | |

Parsing is lenient: `FirstPostsLLMOutput.suggestions` keeps the items that read and drops the
rest, an answer without `suggestions` (or with a string, a number or garbage) saves its drafts,
and nothing in `validate` raises on model output.

## Cost

Spark list price: 1.25 micro-dollars per input token, 4.25 per output token; input counted
like the client's reservations (UTF-8 bytes / 3). Each setup call is admitted on a 125,000-micro
lease against the account's 250,000 (`setup_daily_pool.sql`); neither changes. The test
`test_call2_worst_case_fits_its_setup_lease_and_with_call1_the_ceiling` computes these from the
code, so a change to either call moves them.

- **What changed in Call 2,** per completion at most: the output cap from 4,096 to 6,000
  tokens (+8,092 micros), the site block up to 12,200 bytes (+5,084), and about 3 KB more
  instructions, schema and step list (+1,270). About +$0.014.
- **Call 2's worst case:** every seller field at its cap with every character at its costliest
  (6 bytes), the largest cell (9 steps), the full site block: 36,337 bytes in, 6,000 out =
  40,641 micros ($0.041) per completion. With the client's one retry (the first answer and its
  error sent back): 91,282 micros ($0.091), under the 125,000-micro lease, so no reservation
  or SQL change.
- **Every seller field at its cap in plain text** (site lines still 4-byte): 20,270 bytes,
  33,946 micros ($0.034) per completion.
- **With Call 1** (its 24,000-character payload, every character 4 bytes, 6,000 out): 67,899
  micros ($0.068) per completion, 145,798 ($0.146) with a retry. Both calls with a retry each:
  237,080 micros ($0.237), under the $0.25 ceiling. One completion each: $0.109.
- **The ledger** settles each call at its estimate (`estimate_spark_cost_usd`), never more
  than one completion's worst case, so Call 2 is always admitted after Call 1.

## Tests

- `tests/test_post_suggestions.py` (96): example lines and their filters and caps; no new
  fetch; Call 1's prompt never holds them; the block's place, delimiters and escaping; the
  step list; one test per drop rule, plus kept lines, nulls, unknown ids, `inspired_by`,
  duplicates and the seller-facts boundary (a playbook number, a competitor's number);
  lenient parsing (no, malformed and garbage suggestions still save drafts); the cost bound;
  storage with the run tag through the real routes, replaced on rerun (also by an empty
  answer); the workspace PUT (omitted, forged, absent); campaign drafts (facts first, opening
  and caption, reuse by id and by words, asks without suggestions, another audience, offer,
  channel, cell or structure ignored, `_repeats`, malformed records, no cell); quality rows;
  after review, the research offer (the recorded case through the routes, a Market campaign
  and one for another offer, the campaign form) and a seller field that tries to close the
  seller block in Call 1 and Call 2.
- `tests/test_post_suggestions_e2e.py` (1): Create on 127.0.0.1 at 375 and 1440 px, a draft
  made by the real `create_post` with suggested caption lines shows the note right after the
  origin line (one origin line, the asks list intact, the words in the caption box, no em
  dash, no "Muse", no sideways scroll, no request off 127.0.0.1); a fact-built draft shows none.
- `today.js` is `20261227-ps2` (after the merge), with all 7 test pins following.

## Gate

On `cb09eaf` (the code-complete tip; the commit after it adds only this report), with the
seller-asks merge in:

- `run_checks.sh`: 2,658 passed, 0 failed, nothing skipped (19 minutes);
- audits 27/27 and 20/20;
- 8/8 Node contracts.

Log: `/Users/nav/muse-worktrees/.coordinator/logs/post_suggestions_gate.log`. A first run on
`2b36873` was stopped after about three minutes to add two tests (reuse by id, a similar
business's number); the run above is the only complete one.

**After review** (`eaa9c5a`, `1ed2a21`; the coordinator gates the merged candidate): ruff
clean; the 51 test files that touch research, setup or campaigns, with the browser test and
the quality check: 1,046 passed, 0 failed; mutations 43/43.

Semgrep Guardian flagged literal invisible and bidi characters in the control-character class
(`contains-bidirectional-characters`). Every non-ASCII character on the branch's added lines is
now a `\uXXXX` escape (`3614a06`), the class also strips U+2066 to U+2069, and a scan of every
changed file finds no character in U+200B to U+200F, U+2028 to U+202E, U+2066 to U+2069 or
U+FEFF.

## Mutations

`/Users/nav/muse-worktrees/.coordinator/mutations/post_suggestions_mutations.py` (39, in the
style of the typed-links set: unmutated baseline first and last, every file restored from an
in-memory copy and compared byte for byte, never `git checkout`).

43/43 caught on `1ed2a21` (39 of them also on `cb09eaf`); 97 passed before and after; every
file restored byte for byte.
Log: `/Users/nav/muse-worktrees/.coordinator/logs/post_suggestions_mutations.log`.

- **Server checks removed (13):** numbers, quotes, competitor words or names, 5-word copies
  alone, banned claims, length, the cell's own hook limit, dashes, brackets, AI tools and Muse,
  steps only the seller can fill, the last step; `inspired_by` unfiltered.
- **Call 1 and Call 2 (5):** example lines dropped, chrome or the page title kept; a site's
  text able to close its block; competitor lines counted as seller facts, or put inside the
  seller block.
- **Parsing (2):** malformed suggestions fail the drafts; one bad item fails them all.
- **Storage (2):** a workspace PUT changes them; a rerun keeps the last run's.
- **Drafts (11):** another audience's, offer's, channel's or cell's suggestion taken; a used
  one reused (always, by words only, by id only); a suggestion before a saved fact (opening,
  caption); the previous draft's line repeated; the source not recorded.
- **Create (2):** the note on a fact-built draft; no note on a suggested one.
- **Quality check (3):** misses an invented number, a quote, a 5-word copy.
- **After review (4):** suggestions written for the posts' offer again; offers compared as
  stored, not in the campaign form; Call 1's or Call 2's seller block sent unescaped.

The first run reported 33/39. The six "misses" each had failing tests: the script's parser,
copied from the typed-links set, stopped at the first space of a parametrized test id. Fixed
(`\S.*?` up to pytest's " - ") and the whole set rerun; the counts above are the rerun's.

## Changed from the design, and why

All conservative; each has a test and a mutation.

- **Steps only the seller can fill never get a suggestion** (a quote, excerpt, proof or
  result: 4 steps). The design asked the prompt for null there; a line the model writes anyway
  would be an invented testimonial, excerpt or client result that no other check can see.
- **"AI" is allowed when the seller's own data uses it** (an AI consultancy's offer); "Muse"
  never. Without this, every suggestion naming such a seller's offer would be dropped.
- **Also dropped:** a quote left open, a web address the seller's data doesn't hold, a second
  suggestion for one step.
- **The site block's byte budget is measured after escaping**, so escaping can't push it over.
- **After review (coordinator):** the suggestions' offer is the research offer, and both
  seller blocks are escaped (see Open).
- **`CALL2_MAX_OUTPUT_TOKENS` is 6,000**, Call 1's tested value, not a new number: the lines
  roughly double the visible answer, and a cut answer is retried, which costs more than the
  headroom.

## Open

- **It only runs when `RESEARCH_RUN_LIVE` is on.** Existing accounts get suggestions only after
  "Run again".
- **Offers, fixed after review (`eaa9c5a`):** in the recorded nplusalpha.com run the research
  offer ("Part time marketing leader for software firms") isn't the top saved entry
  ("Fractional VP Marketing + RevOps"). The suggestions are now written for the research
  offer, the one Market proposes, so a campaign started there uses them (tested through the
  routes). A campaign named for another offer, or one started before setup found an offer,
  still gets the asks: matching stays strict.
- **A campaign on a channel or cell without suggestions** (a second campaign, a goal change)
  falls back to the asks.
- **Watchlist checks could add examples later** (they read competitor pages too); not done
  here.
- **Seen while checking, not changed (existing behavior):** Call 2's `[:18_000]` cut can split
  the seller block's JSON when fields are full of control characters (each written as 6
  characters; seller fields keep them); real text stays near 7,400 characters at every cap.
  Call 1's theoretical two-completion worst case ($0.146) is over its own 125,000-micro lease.
  Both are on the coordinator's go-live list. The seller block is now escaped in both setup
  calls (`1ed2a21`); `content_plan.py` and `seller_profile.py` also wrap seller text in
  `<untrusted_seller_data>` unescaped, and are PR #84's files, so they're untouched here.
- `hook_source` records where the words came from when the draft was made, so a seller's edit
  keeps the note: it still says we suggested some of the words.

## Files

`src/services/post_suggestions.py` (new), `src/models/research_run.py`,
`src/services/research_run.py`, `src/models/research_posts.py`,
`src/services/research_posts.py`, `src/api/setup_steps.py`, `src/api/accounts.py`,
`src/services/campaigns.py`, `src/api/static/today.js`, `src/api/static/today.html`,
`scripts/research_quality_check.py`, `docs/launch/CAMPAIGN_CONTRACT_DEC09.md`, the tests above
and the 7 version pins.
