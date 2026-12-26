# First visit: the visitor's own post before sign-up (Claude, Dec 22)

Brief: [claude-muse-first-visit-dec22.md](claude-muse-first-visit-dec22.md) (Nav's Codex,
PR #62). Branch `claude/first-visit-dec22`, worktree `/Users/nav/muse-worktrees/first-visit-dec22`,
built on the campaign-posts release candidate (`claude/rc-campaign-posts-dec22`). PR into
`claude/ux-gap-ad-loop-nov17`.

## What a visitor sees now

1. **The free scan, unchanged.** `POST /api/v1/profile/scan` with `persist: false` (guarded by
   `reserve_scan_crawls`). No new endpoint, model, crawl or publishing call.
2. **One card: "Your first post"** (`#demoPreviewCard`, `demo-run.js`), under the Step 1 summary:
   - **1. The offer.** It shows the first offer the scan read (`what_you_sell` entries: items,
     books, services). Other offers are in a picker, the name is editable, and the page it came
     from is linked. A renamed offer keeps its page and link but drops the page's description
     from the opening, so words about another item never carry over.
   - **2. The one question.** "What should this post get you?" changes the customer action:
     - an author picks New subscribers or Book sales;
     - a consultant picks A qualified reply or A booked call;
     - an artist or a seller of products picks A sale or A message from a buyer.

     The starting pick is labelled. It comes from the scan's evidence: the site's main button,
     a booking link, or `goal_inference` (for example "a cart or checkout link on your site").
     Without evidence it says "Our starting pick".
   - **3. Your post.** Each part comes from a stated source:
     - the channel: one found on the site, or the visitor's pick;
     - an editable opening: the offer's title plus its page's own description;
     - the customer action;
     - who it's for: the scan's audience line, labelled a guess, or the visitor's words, never
       invented;
     - why this post;
     - the source.
3. **One primary button: "Save my starter".** The sample stays a separate outline button.

## Rules the code keeps

- **Only real fields.** Every text in the preview is a scan field (`title`, `data.description`,
  `main_offer.data.cta`, `contact.*`, `channels.*`, `offer.free.*`, `audience.hint`) or the
  visitor's input. Never shown:
  - availability (`data.availability` is ignored);
  - prices in the opening;
  - quotes or results;
  - bracketed instructions or sample shop text.
- **A place to share is never the buyer's link.** Social profiles, communities and event pages
  (`VENUE_HOSTS`: Instagram, Facebook, LinkedIn, X, TikTok, Pinterest, YouTube, Reddit, Meetup,
  Eventbrite, Discord, Goodreads and similar) are refused, whether they come from the scan or
  are pasted.
- **A missing link is asked for.** When no buyer link exists, the post asks "Add the link buyers
  should use, or ask for a reply". "Save my starter" will not save until there is a safe link
  or a reply.
- **Promises follow the research flag.** The scan's `research_run` decides the state: `true` is
  on, `false` is off, and a missing value is unknown, treated as off. The promise under the
  button, the sign-up dialog message and setup agree.
  - **Off or unknown:** setup reopens the starter for review. Nothing about research, three
    posts, a saved campaign or another device.
  - **On:** the same, plus "setup can check similar businesses and who buys from you. That step
    is optional and free the first time, and we ask before running it."
  - The starter handoff always carries `want_research: false`, so research never starts on its
    own. The sample's "Create free account" no longer sets it either.
- **Events carry fixed values only.** `guest_preview_shown {page, kind, research, source}`, once
  per scan, never for the sample. `trackPreview` drops any value outside its lists, so no URL
  or typed text can be sent. Rows are in [EVENT_AUDIT_DEC09.md](EVENT_AUDIT_DEC09.md).

## Through verification (`welcome.js`)

- **The handoff.** "Save my starter" writes `muse.signup_handoff.v1`. It contains:
  - `from: home_starter`, `owner_id` (only when someone is signed in), `goal`, `creator_kind`,
    `website_url` and `want_research: false`;
  - `starter {v: 1, saved_at, flow_id, offer, goal, goal_label, channel, buyer, action, opening,
    reason, research}`.

  Shops added on home ride along. A new scan writes a new note and drops the old starter.
- **Setup reads the note without taking it** (`peekSignupHandoff`). It checks the starter field
  by field: known fields, bounded text, http(s) links, at most 2 hours old (`validStarter`).
- **What happens next depends on the note:**

  | The note | Setup does |
  |---|---|
  | Names another account | Leaves it untouched and shows nothing |
  | Names this account | Adopts it at once |
  | Names nobody (the usual case: the visitor was signed out) | Asks "Did you make a starter post in this browser?", showing only the age and the site's host. The post appears only after "Yes, it's mine"; "No, discard it" deletes the note. |
  | Older than 2 hours | Is removed, with "more than 2 hours old … Add your link below to start again" |
- **Adopting:**
  - fills only empty setup answers (`shop_urls`, `creator_kind`, `goal`);
  - moves the starter to the owner's own key, `muse.starter.v1:<owner>`, and removes the note;
  - fires `signup_handoff_adopted {from: home_starter}` and `guest_preview_restored {page,
    kind, bound: owner | confirmed}` once.
  - A starter already restored (same `flow_id`) or a newer one is kept.
- **The review panel.** `#wkStarterPanel` sits above setup until setup is finished. It shows
  the post, the offer and its page, the goal, the channel, who it's for and why, with "Copy
  post" and "Remove". Reloads show the same starter and fire nothing again.
- **No server change** (Dec 26: marking it posted in Create now saves its title, channel and
  date; `CLAUDE_STARTER_POSTS_DEC26.md`). The starter never goes into the workspace document or a
  URL. The onboarding build ignores unknown fields (`extra="ignore"`), and setup's own answers are saved
  as before.

## Tests and proof

- **`tests/test_first_visit_preview_e2e.py`** (new, 6 browser tests, local server, fixture
  sites):
  - **Three businesses at 375 and 1440 px:** art (`art_shop`), author (`author`) and consultant
    (`consultant`). Each checks:
    - its own offer, opening words, goals, action and link, source and reason;
    - no sample text, "Muse", em dash, brackets, "3 posts" or "Available now";
    - the research-off promise;
    - a 44 px button and no overflow;
    - the exact `guest_preview_shown` properties;
    - a screenshot in `outputs/first_visit_preview_e2e/`.

    Also: the author's newsletter link for New subscribers, with no channel guessed.
  - **Research on, off and unknown:** the card state, the promise and the sign-up dialog
    message. The handoff keeps `want_research: false`, and no research call is made.
  - **Recovery:**
    - a weak scan asks for the offer, then for a link, and refuses an Instagram link;
    - a venue (Meetup) and a bad address are refused, and a reply works;
    - a blocked link (etsy.com) gives the visitor's-words path;
    - a 429 shows the server's words and "Describe one offer instead".
  - **Edit, verify and resume:**
    - the visitor edits the offer, goal, channel, buyer and opening, then saves;
    - setup asks first, without showing the copy;
    - "Yes" restores every edit once, and the website fills the link box;
    - Copy works;
    - two reloads show the same starter with no second event, no research and no setup calls;
    - owner B in the same browser sees nothing.
  - **Owners:**
    - a note bound to A is invisible to B and adopted by A;
    - a newer restored starter wins over an older note;
    - Remove works;
    - expired and discarded notes keep nothing.
  - **Analytics off on the device:** the flow works and nothing reaches PostHog. The sample's
    sign-up never makes a starter and keeps one already saved. Click events carry no link or
    offer words.
- **`tests/test_logged_out_demo_v2_e2e.py`** follows the new screen: `#demoPreviewCard`, then
  "Save my starter" writes `home_starter` with `want_research: false`. Its older handoff guards
  (A and B) still pass.
- **Version pins.** `demo-run.js`, `demo-run.css`, `welcome.js` and `welcome.css` are
  `20261222-fv1`, pinned in `test_logged_out_demo_v2_e2e.py` and `test_ad_loop_links.py`.
- **Mutations:** see the checkpoint below. The brief's three (the research flag guard, a
  dropped correction, switched owners) are among them.

## Open for the owner of each part

- **Cross-device.** The starter lives in this browser only, and the copy says so.
  - Today, a confirmation link opened on another device finds no starter, and setup starts
    from the link screen.
  - Keeping it across devices needs a server field (for example `onboarding.starter`) saved
    with the onboarding build, then read back by setup.
  - Not built here: this brief keeps auth and saved-post routes unchanged.
- **Create.** The starter is copied, not opened in Create. Opening it there needs a carry-over
  that `today.js` reads (Antigravity owns `today.js` this round).
- **Bound notes are rare.** The home page hides the guest demo once someone is signed in, so
  in practice every note names nobody and setup asks.
- **The old "home_demo + want_research" path is legacy.** Notes written before this release
  can still start research for two hours. Nothing new writes it.
- **Pilot measure.** Compare, with denominators:
  - real previews (`guest_preview_shown`);
  - verified resumes (`guest_preview_restored`);
  - first posts actually shared;
  - the time to the first useful post.

  Opted-out visitors are missing from all of them.

## Checkpoint

- **Dec 22, evening · Claude.**
  - **Done:** the preview, the handoff, setup's adoption and review, the tests and docs.
  - **Proof:**
    - 13/13 on the guest, setup loop and event audit browser suites;
    - mutations in `~/muse-worktrees/.coordinator/logs/first_visit_mutations.log`.
  - **Next:**
    - the full gate on the branch;
    - the PR into integration;
    - it ships after the campaign-posts release.
