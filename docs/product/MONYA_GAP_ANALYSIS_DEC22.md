# Muse Growth Studio vs. Monya.io

**December 22, 2026 | Muse release: `025aa4f` | Integration snapshot: `0761831`**

## Call

Monya's edge is the paid Meta loop: give it a goal and budget, approve the ads, and come back to a review of what they cost per lead.[1][3] Muse can prepare a first ad and analyze a CSV, but the seller has to run the ad in Ads Manager and bring the results back. For someone already buying Meta ads, that's the largest gap.

Don't make that the next sprint. Finish Muse's repeatable campaign loop for artists, consultants, and authors first: choose an audience and offer, make something for a channel the seller already uses, post it, log what happened, and get a usable next post. A seller should be able to repeat that without buying ads or using another model run. That is our bet, not a proven market advantage.

## Where the products differ

**1. Research and rationale: overlap, but Monya makes the evidence easier to see.** Monya says it reads sites, public posts, reviews, forums, and rival ads; its public example connects a specific headline to a website fact, competitor ads, and a forum question.[1] Muse saves researched audiences, an offer, buyer searches, and similar businesses and hands them from Market into Campaigns and Create. Muse already has [evidence in insight previews](../../src/models/creative.py) and [reviewable seller memory](../../src/api/seller_memory.py). The gap is carrying that evidence to the campaign draft itself. The [research quality check](../launch/CODEX_RESEARCH_QUALITY_DEC22.md) flags unsupported facts and mismatched sources offline; it is not an explanation next to the draft. Show a short “Why this post?” with the facts and links that support the hook and the destination. Distinguish observed facts, seller input, and suggestions. Setup research was recorded as off for the [production release](../../AGENTS.md); research-on was rehearsed with fixtures.

**2. Creative: borrow editing and reuse, defer video parity.** Monya shows chat edits, image and video drafts, template remixes, and uploads of the seller's own photos and logo.[1][4] Muse has channel-specific copy and an original-photo workflow with static exports; [First Ad](../../src/api/static/first-ad.html) packages a creative and a manual launch checklist. Carry the right photo, link, and draft rationale into the next post, say where they came from, and keep the seller's edits. Don't turn the editor into a general-purpose chat or build a video pipeline before we see where sellers get stuck.

**3. Launch and spend: the biggest gap, but a separate track.** Monya advertises publishing to Facebook and Instagram from a connected Meta account, owner-set approval modes, and a monthly cap that can be exceeded if spend sync or Meta's response lags. Spend is billed by the ad platform.[2][3] Muse's [Meta OAuth implementation](../../src/api/ad_accounts.py) is read-only and [defaults off](../../src/config.py); it is not a hosted launch or spend-control feature. [First Ad](../../src/api/static/first-ad.html) is a manual handoff. If the cohort wants paid help, prove read-only reporting with a consented tester before planning paused drafts. Make launch and budget increases separate approvals. Don't promise a hard spending cap based on delayed reporting.

**4. Results and follow-up: close the loop we already have.** Monya's first-week example compares cost per lead by ad and flags one above target. The numbers are labelled sample data. It advertises scheduled checks and says saved preferences and prior results can guide the next ad.[1][3] Muse has user-reported Results tied to setup posts, manual Meta CSV analysis, and campaign check-in emails built but recorded as off at release. The [current next-post proposal](../launch/CAMPAIGN_NEXT_POST_DEC22.md) documents the break: a new draft saved only in Create doesn't get a durable campaign post ID, so its result can't move the campaign forward. Finish the existing saved-post work. Show the last result and what the next draft changes. Don't call a self-reported order attributable or claim the app learned a winner from one post.

**5. Distribution beyond paid Meta: Muse's lane.** A [Muse campaign](../launch/CAMPAIGN_CONTRACT_DEC09.md) connects one audience, one offer, and one channel. The workspace also saves destinations such as a community, publication, event, or marketplace, without treating a link as permission to post. The [local browser rehearsal](../launch/ANTIGRAVITY_RESEARCH_TO_RESULT_DEC22.md) covered organic Instagram for art, LinkedIn for services, and newsletter for authors. Monya's public product pages name Meta for connected publishing; this review did not establish what else the private beta can do.[1][3] Lead with the seller's next move on a channel they can use today, not the number of platforms in the editor.

## What to test next

1. **Now: finish the saved next post.** Extend the existing [Dec 22 work](../launch/codex-campaign-posts-dec22.md), not a second campaign system. On art, services, and author fixtures, save a seller-edited next post without a model call, reload on another browser, and verify that copy/export does not mark it posted. Marking posted must offer “Log how it did”; saving a result for that specific post must advance the campaign. Verify that older posts stay linked after “Run again” and a wrong campaign/post pair cannot advance either campaign.
2. **Next: put the evidence and previous result beside the draft.** On those same fixtures, require a seller to be able to point to why the draft fits the audience and where the link and photo came from. If research, results, or permission are missing, say so. Check that the draft makes no unsupported price, inventory, review, or performance claim. Measure whether sellers use the suggested angle as well as whether they can explain it.
3. **Run the existing [10-creator test](../launch/CREATOR_TEST_KIT_DEC09.md) after its go/no-go checks.** Track first publish, a result tied to the post, and independent week-two return through a second post. Report raw counts for each stage and split assisted from unassisted. Ask whether each failure was lack of time, weak content, no usable destination, or trouble publishing or measuring. Add one question: “Did you want to spend on ads but couldn't take the next step here?” Use observed demand to decide whether to prioritize Meta read-only sync, not Monya's sample cost per lead. The cohort tests the workflow, not incremental lift or head-to-head performance.

## What this comparison verified

Monya's terms describe a private beta and say fees are shown at purchase.[2]
The public product pages reviewed did not list subscription prices.[1][3][4]

We did not sign in, connect an ad account, or verify the advertised automations or performance. The Muse baseline is the Dec 22 [release commit](https://github.com/nav-tej/meta-smb-gtm/pull/60) and the integration snapshot above. Production's public health endpoint answered `{"status":"ok"}`; that does not prove authenticated flows or feature flags. The [organic journey test](../../tests/test_research_to_result_e2e.py), [manual ad handoff test](../../tests/test_first_ad_e2e.py), and [Meta connect tests](../../tests/test_ad_networks_meta.py) use local fixtures and mocks. They exercise today's workflows, not the proposed next post. No live model call, email, or ad spend is part of this comparison.

## Sources

[1] https://monya.io — Monya: The distribution agent
[2] https://monya.io/terms — Monya: Terms of Service
[3] https://monya.io/meta-ads-automation — Monya: Meta ads automation
[4] https://monya.io/ai-ad-generator — Monya: AI ad generator
