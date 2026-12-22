# Campaign posts release review, Dec 22

Reviewed `0761831..89baed1` against the Dec 22 campaign contract. **Hold this revision** for the owner-switch and workspace-save fixes. The Create handoff and one browser test also depend on the pending UI work.

## High

1. **Home can show the previous owner's campaign under the new owner's name.** `src/api/static/welcome.js:5023-5036`, `:4895-4897`. Open Home as A, change accounts in another tab, then refresh the account in the original tab. Home renders B's workspace before awaiting B's campaigns. The reset leaves A's visible card, result link and cached `thisWeekArgs` intact. A slow request leaves them visible under B's name, and a moves-ready event can redraw them. The epoch check only guards the eventual response. **Smallest fix** — Call `syncFirstMoveCard(false)` as soon as the cached owner differs from the incoming mode owner, before awaiting either read. Clear it on expiry and workspace reset too.

2. **A failed preservation read can erase the entire campaign history.** `src/api/accounts.py:415-425,437`. A setup save has the current version but omits campaigns, posts and outcomes. If the server's preliminary read fails transiently, it substitutes an empty document. A succeeding save with that version replaces the whole row (`supabase/muse_schema.sql:338-344`). The version check passes because nobody else wrote. **Smallest fix** — Propagate the read failure and skip the save. A successful read already represents an absent workspace explicitly.

3. **A general workspace PUT can undo a posted post.** `src/api/accounts.py:420-425`. A current-version PUT with an old draft snapshot can replace posted words and clear `posted_at`. Sending `campaign_posts: []` erases the list and its retry keys. The dedicated PATCH guards and caps never run. **Smallest fix** — Ignore client-supplied `campaign_posts` on general PUT, restoring the stored value even when the key was supplied and removing it when absent on the server. Keep mutations on the dedicated routes.

## Medium

4. **A rejected result pair still advances a campaign.** `src/services/outcomes.py:71-83`, `src/services/campaigns.py:238-256`. With the services fixture's setup results complete, post a LinkedIn campaign draft. Submit its id with the other campaign's id, title “GTM audit” and channel `linkedin`. Both ids disappear, then title matching credits the result to an unlogged post and removes its log prompt. An unknown post paired with a valid campaign also leaves the campaign id behind. A setup post paired with an unrelated valid campaign keeps both ids. **Smallest fix** — Validate the supplied pair before discarding either id, using campaign membership for setup drafts too. Drop both on mismatch and persist a flag excluding rejected links from title matching. Keep genuine legacy title-only results eligible.

5. **Home's saved-post link opens different words in Create at this revision.** `src/api/static/welcome.js:4724-4730`, `src/api/static/today.js:2202,2342-2365,1854`. Edit a saved campaign draft, then follow “Open this post” on a second device. Home sends `from=campaign&post=cpost_…`. Create reads the post parameter only for setup, rebuilds from audience text and leaves the post id unset. “I posted this” never updates that campaign post, so Home keeps offering it. **Smallest fix** — Ship the pending Create integration with this change. Resolve the exact post within its campaign, PATCH that id on explicit posting and carry both ids to Results. Test the click through to reload, beyond the href assertion.

6. **The next draft can send buyers to an older destination.** `src/services/campaigns.py:630-643`. Create drafts A and B, post B with link B, then bring back and post A with link A. The next draft inherits B because the last list element wins. A later setup publication also loses to any earlier campaign publication. **Smallest fix** — Select the maximum parsed `posted_at` across the linked posted records, using stored order only to break ties or when timestamps are missing. Keep the existing destination fallbacks.

7. **Home drops the only active campaign's review action.** `src/api/static/welcome.js:4578,4716-4732`. Pause the author fixture's first campaign. The remaining campaign's audience is gone. The server returns `review`, but Home filters it out and promotes an unrelated setup draft. The Monday email directs the seller to review the campaign. **Smallest fix** — Keep review last in the existing sort and render its label and profile link when no higher-priority action remains.

8. **The existing campaign browser test waits for a warning the server removed.** `tests/test_campaign_workspace_e2e.py:290-296`, `src/services/campaigns.py:367-371`. With research off, creating the café campaign returns `prepare_draft` with no blockers. The test waits 15 seconds for a `research_off` element that the card only renders for a returned blocker. **Smallest fix** — Wait for the café card's free draft link and assert the warning is absent. Keep the new free-draft behavior.

## Low

9. **A legitimate channel change produces false hard failures.** `scripts/research_quality_check.py:161-166`, `src/services/campaigns.py:568-570`. Post twice on LinkedIn, then switch the campaign to X. The report flags both historical posts as hard failures even though the contract preserves their original channel. **Smallest fix** — When the campaign changed after creation of the post and no historical channel is available, report the difference as unknown. Keep hard failures for provable mismatches.

10. **The author CTA leaves the known title blank.** `src/services/campaigns.py:626-629`, `data/playbooks/email.newsletter.readers.json:26`, `data/playbooks/instagram.feed.readers.json:28`. The author fixture has a saved book title but gets “Read [book] / Get [book]”. Both readers cells use the omitted token. **Smallest fix** — Substitute `[book]` for a known book offer and leave unresolved placeholders intact.

## Verification

210 focused offline tests passed across campaign posts, routes, review regressions, weekly email, all three reports and Home wiring. In-memory checks reproduced the workspace save arguments, result matches, destination order, channel flags and author CTA. A stubbed Home account switch reproduced the stale card while the second read was pending. I traced the browser journey and stale selector in source without starting a listener.

I found no additional defect in account deletion, copy versus posting, dedicated-route compare-and-set or retry handling, seller text escaping, site links, or the scorecard and cohort publication windows.

## Claude's triage (Dec 22)

Each finding was checked against the code before fixing. Every fix has a test, and breaking
each fix makes a test fail.

| # | Finding | Status |
|---|---|---|
| 1 | Previous owner's card during an account switch | **Fixed** (`claude/home-campaign-dec22`, `5237a45`). The campaigns read now happens before the new owner's workspace is drawn. The error and expired paths empty the card. Mutations J1, J3. |
| 2 | A failed preservation read erases history | **Fixed** (`codex/campaign-posts-dec22`, `f659285`). The save answers 503 and saves nothing. Mutation Q2. |
| 3 | A general PUT can undo a posted post | **Fixed** (`f659285`). `outcomes`, `campaigns` and `campaign_posts` keep their stored values on the general save; no page writes them there. Mutation Q1. |
| 4 | A rejected pair still advances a campaign | **Fixed** (`f659285`). A post that isn't the named campaign's drops both ids, setup drafts included (`campaigns.post_belongs`). Campaign posts match results by id only, because a campaign's posts share the offer's title. Mutations Q3, Q4. An unknown post with a valid campaign keeps the campaign id: a campaign-level result, by the Dec 9 contract. |
| 5 | Home's link opens other words in Create at this revision | **Release gate.** Ships only with Antigravity's round 8 Create integration; its e2e test clicks through to reload. |
| 6 | The next draft can take an older link | **Fixed** (`f659285`). The newest `posted_at` wins. Mutation Q5. |
| 7 | Home drops a campaign's review step | **Fixed** (`5237a45`). The Post row shows "Review the campaign", as the Monday email does. Mutation J2. |
| 8 | The campaign browser test waits for a removed warning | **Round 8.** Its brief updates `tests/test_campaign_workspace_e2e.py`; checked at merge. |
| 9 | A channel change gives false hard failures | **Fixed** (`codex/campaign-metrics-dec22`, `9d4c3f9`). Reported as unknown. Mutation K1. |
| 10 | Author CTAs keep `[book]` | **Fixed** (`f659285`). Mutation Q6. |
