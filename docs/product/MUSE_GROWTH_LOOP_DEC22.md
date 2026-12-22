# Make the second visit worth it

**Dec 22, 2026 · Product proposal for Muse Growth Studio**

[Resume the work](../launch/MUSE_GROWTH_HANDOFF.md) · [Claude assignment](../launch/claude-muse-first-visit-dec22.md) · [Interactive example](muse-growth-example.html)

Give a creator one useful first post, one place to share it and one way to check whether it
helped. When they return, show what happened and change one thing. Sometimes the right move
is to fix the signup page and keep the post.

> **Example, invented for a walkthrough.** A mystery writer wanted new email subscribers.
> “You reported 18 visits and no signups. Your post offers chapter one, but the form says
> ‘Join my newsletter’. Put the chapter on the signup page. Keep the Instagram post for now.
> Check new signups after the next 18 visits.”

The mismatch is a fact only if the page was checked or the author confirmed it. Otherwise,
ask the author to check. One small result supports a test. It cannot tell us what caused it.

<details>
<summary>See the proposed return visit</summary>

![A sample author campaign with 18 visits and zero signups. Muse suggests checking the form.](muse-growth-example.png)

Open [the standalone HTML](muse-growth-example.html) locally. Choose a seller and switch
between unknown results, no visits, visits only and conversions. Change the opening line
preference, switch sellers and return. No network connection or account required.

</details>

## The decision

**Test a complete subscriber campaign for one author alongside the current sales and consulting
examples.** This exposes the difference between reaching current readers and finding new ones.
It also tests whether Muse can improve a customer's conversion path without making them buy ads.
Keep the current ten-person pilot and compare the same seller's first and second efforts.

| Borrow | Apply in Muse |
|---|---|
| [Explee](https://explee.com/) starts with a website or description and shows a path from a buyer segment to a lead. [Explee Ads](https://paid.explee.com/) includes the landing page or form. | Let the seller see the buyer, a usable opening line and the exact action a customer will take before signup. Check where that action leads. |
| [Monya's walkthrough](https://monya.io/) connects research to a headline, saves a requested preference and returns to a target on a set date. Its example favors leads over clicks. | Remember edits with permission. Replace the spending cap with the seller's available time. Set a review date. Show the outcome and the evidence for the next change. |

These are public product demonstrations. Monya labels the performance illustration as sample
data. We did not test either service inside an account. Defer automated publishing, ad spend,
cold outreach and a larger channel catalog until the basic journey works.

## What broke in review

Source baseline `025aa4f`, documentation through `0761831`. Checked saved posts at `84b43fb`,
combined review `89baed1` and server revision `f659285`. [Reproduction and checks](../launch/MUSE_GROWTH_HANDOFF.md)
are in the repo. These observations describe code and offline fixtures, not customer behavior.

| Priority | Evidence | Change and acceptance |
|---|---|---|
| Before first signup | [Guest scan](../../src/api/static/demo-run.js) shows facts. Its signed-out gate promises competitor research and three posts even when research is off. The release check recorded research and lifecycle email off. | Show a free preview grounded in one real detail and say what saving unlocks. With research off, offer the editable starter and skip the research promise. No invented source, live call or forced repeat of the URL. |
| Before the next-post release | In all three synthetic businesses on `84b43fb`, a different structure produced the same hook, caption and CTA. A consultant's caption was an internal explanation of why buyers buy. | Make the structure change the customer-facing words. Preview the difference. If the only available material is an instruction, ask for the missing excerpt, example or image. A placeholder cannot pass as finished copy. Preserve edits. |
| Before routing traffic | [Campaign destinations](../../src/models/campaigns.py) describe places to participate. [Create](../../src/api/static/today.js) can use the first one as the product link. On `84b43fb` the first community marked `not_allowed` became the link in 3/3 offline cases. | Keep “Where to share” separate from “Where buyers go”. Never infer a buyer URL from a venue or research citation. Block promotion where disallowed. For unknown rules show a verification task. Require a confirmed customer link or an explicit reply action. |
| Before learning from results | [The six playbooks](../../data/playbooks/) cover four of seven goals across eight selectable channels. Setup can [fall back](../../src/services/research_posts.py) from subscribers to readers on Instagram or email and to leads on LinkedIn. Saved posts can have no matching cell. | Use one resolver in setup and follow-ups. Test the Instagram subscriber example manually with a confirmed signup page. For unsupported combinations explain the gap, offer a manual draft or ask to switch. Never silently change the goal. |
| Before reporting impact | [Results](../../src/api/static/progress.html) combines clicks with inquiries and orders with bookings. [The model](../../src/models/outcome.py) defaults blanks to zero. The [cohort report](../../scripts/cohort_report.py) at the release missed the saved-post format. The review at `89baed1` passes that example. | Ask for the goal's result first. Keep unknown distinct from zero. Keep the reporting fix. Track a stricter repeat with two distinct same-campaign posts separately. |

The later server fix at `f659285` improved book title substitution and the choice of a prior
post's link. Both the repeated words and the community-link fallback still reproduced on
that revision. Test the services again at the release candidate.

## One customer journey

1. **Try.** Paste a website, shop or creator link, or describe the offer. Return one editable
   sentence about the buyer and offer, the source, one reasonable channel and one post preview.
   Ask only the missing question that could change the recommendation. For an author, ask
   “Do you want new subscribers or more readers for this book?” Show time required.
2. **Save.** “Save my campaign” leads to verification. Carry the seller's corrected offer,
   goal, channel, approved action and draft through verification. Resume that exact draft.
   Keep the existing short-lived handoff. For a different device, claim it only with a verified
   owner-bound handoff or explain what to re-enter. Never import a different owner's draft.
3. **Publish.** Home opens the unfinished action. Show the selected post, why this audience,
   and the precise channel instructions. Preview the buyer's next step on mobile. Fix a broken
   link or conflicting offer before sharing. “Copy” and “I posted this” stay separate.
4. **Review.** After an appropriate interval ask one question tied to the exact post. “How many
   new subscribers?” Keep “0”, “I don't know” and “Check later” distinct. Visits, effort and
   revenue are optional. An unmeasurable post can still lead to a next action. No forced zeros.
5. **Return.** Home and any opted-in reminder open the same decision. Show the previous result,
   one change, one thing kept, why and when to check again. Let the owner keep, edit, skip with
   a reason, or undo. A seller who has not posted needs help finishing, not a results request.

## Give each channel a job

Use channels the seller can actually operate. Start with one, and suggest one additional placement
only if the owner has time, permission and a working buyer path. These are pilot hypotheses.

| Seller and outcome | First distribution test | Buyer action and evidence | Follow-up |
|---|---|---|---|
| Author, new subscribers | Instagram excerpt or a guest feature in an approved partner newsletter | Open the chapter signup page. Record visits and confirmed new opt-ins. | If visits arrive without opt-ins, check the form and delivery promise. An email to the existing list tests referrals only with a specific share link. |
| Artist, orders | Pinterest pin showing the piece in a room, linked to the exact listing | Record outbound visits, orders and optional reported revenue for that item. | With little reach, test a use-specific title and allow more time. With visits and zero orders, check the item, price and shipping before creating more pins. |
| Consultant, qualified inquiries | LinkedIn post answering a buyer's actual question | Invite a reply or use one booking page. Record qualified replies and held calls separately. | Ask which replies were a fit. Adjust the buyer qualification line before changing channels. |
| Existing readers, book sales | Email with a seller-approved excerpt and one book link | Record delivered messages, book-page visits and reported copies sold. | Keep the excerpt if it helped. Test one new subject or an approved partner placement separately. |

Keep the current one-channel campaign. When trying a second channel, make a linked campaign
for the same offer and audience. Adapt the asset and call to action to the new setting. Copy
only approved business facts. Keep channel preferences and metrics separate. Show both under
the same offer so the seller can compare time spent and downstream outcomes.

Give every placement a separate ID. A tagged link can distinguish traffic sources where links
work. A reply keyword, optional code or manual result covers other cases. Use an opaque campaign
or placement token, never customer details. A click is evidence of traffic only. A signup or
sale needs a seller report or a matched confirmation from a form or storefront. Deduplicate
retries and overlap. Leave unlinked conversions unassigned. Add one read-only import later
where pilot participants already count results.

## How personalization improves

Build on [seller memory](../../src/services/seller_memory.py), [preferences](../../src/models/seller.py),
[voice](../../src/services/voice_profile.py) and the [campaign record](../launch/CAMPAIGN_CONTRACT_DEC09.md).
Keep the seller's private workspace as the source of truth. Product analytics can be switched off.

| Evidence | What it changes | What the seller controls |
|---|---|---|
| Confirmed offer, audience, channels, original media and time | Eligible actions and factual claims | Edit, override this draft, or forget. Show source and date. A new scan proposes changes. |
| Repeated edits, accepted drafts and skip reasons | A suggestion such as “Keep LinkedIn intros under two lines?” | Apply once, remember on this channel, or dismiss. A skip for lack of time says nothing about sales. |
| Posted version, placement, measured window and linked result | The next experiment for this offer and goal | Inspect evidence, correct the count, mark uncertain, or exclude a one-off promotion. |

**Precedence.** Apply hard restrictions first. Then use draft overrides, campaign settings,
channel preferences and business defaults, in that order. Inference comes last. Expire temporary
offers. An Instagram preference must not shorten a newsletter. A refusal or deletion must
stop affecting future suggestions. Preserve the original posted version as history until deleted.

**Minimal data change.** Freeze goal, offer, audience, channel, format, playbook version, CTA,
confirmed buyer action and placement on the post at publication. Connect each outcome to owner,
campaign, post, placement, type, nullable count, source and observation window. Use a retry key.
An updated cumulative count supersedes the prior snapshot of that window. Never add the two.
Legacy ambiguous fields stay visible as legacy evidence. Do not backfill missing signups with zero.

**A useful first release.** Start with new confirmed email opt-ins for subscribers, orders
for sales and qualified inquiries for leads. Keep bookings as a separate step. For a broader
goal such as audience, ask which outcome matters before comparing posts. Keep the initial
policy explicit and testable. Run it on saved data with no model call. Measure how often the
seller accepts the recommendation, changes it, shares it and reports the intended result.
Review skipped recommendations with their reasons. Use repeated edits to improve fit. Use
results to guide distribution. Keep the two signals separate.

**Decision order.** Filter inaccessible channels, stale offers, disallowed venues and time limits.
Prefer a channel with an existing reachable audience and a confirmed path to the chosen outcome.
For a new seller, label the first pick as a hypothesis. Then use this order.

| Observation | Next action |
|---|---|
| No post yet, or measurement missing | Resume the draft, fix the blocker or add a way to measure next time. |
| Too early or too little exposure | Wait for the agreed review window or test one additional eligible placement. |
| Views but no visits or qualified replies | Change the opening or the call to action. Keep the offer and placement. |
| Visits but zero confirmed actions | Check the form, message match or checkout on mobile. Hold the post constant. |
| Relevant outcomes reported | Repeat the promising idea with one change. After repeated comparable results, test a second channel with its own link. |

Compare like goals, similar windows, the same offer and equivalent evidence sources. Show raw
counts and denominators. Use effort per business outcome when known. Never rank impressions
against orders, infer a buyer preference from a copy click or declare a winner from one result.
Recompute after corrections. A manually logged result is a report, not causal lift.

**When to share learning across sellers.** [Plan v2](../launch/PLAN_V2_DEC01.md) defers learned
weights and broad playbook expansion until at least 50 paying sellers return in week two.
For now, use the six reviewed playbooks and the seller's own approved context. The subscriber
example is a proposed manual test. Later follow the [shared playbook plan](../launch/PLAYBOOK_LEARNING_DEC01.md).
Use only consented aggregate counts for comparable formats and goals. Exclude samples and
operators. Check minimum distinct sellers per variant, missing results and exposure bias.
Use reviewed defaults if evidence is thin. Never transfer a seller's text, links or customer
details into someone else's suggestions. Review any proposed default against held-out
campaigns and keep a way to roll it back.

## Build and measure in order

[Integration notes](https://github.com/nav-tej/meta-smb-gtm/blob/63d7d30e848ecff271ee298667e1aa998c066edb/AGENTS.md#L164-L197) at `63d7d30` describe the separate review branches.
Do not duplicate the Home card (`6d9ac64`), campaign reports (`5dd81c7`), editor or share sheet.
Retest owner switching, history preservation and campaign result matching after the separate
server and Home fixes at `f659285` and `5237a45` before rollout.
The extra reporting question is narrower than general engagement. Of the sellers with a full
14 days since first delivery, how many posted two distinct IDs for the same campaign, one
in each seven-day period? Also count how many logged the second result. Keep unknowns visible.

| Order | Proposed owner | Deliverable and proof |
|---|---|---|
| 1 · in parallel | Claude | Coordinate the saved-post review. Own the [guest preview and verification handoff](../launch/claude-muse-first-visit-dec22.md). Prove a corrected starter survives sign-in with research off. |
| 1 · post work | Codex | Finish the saved-post contract, separate venue and buyer action, verify useful copy, and test three distinct examples. Keep the free path. |
| 2 · first campaign | Codex + Antigravity, separate scopes | Codex handles goal matching, nullable typed outcomes and the next-action rule. Antigravity finishes Create and mobile sharing, then the goal-specific result form and one return card. Reuse Claude’s active campaign on Home. |
| 3 · pilot | Nav and Claude | Follow the [creator kit](../launch/CREATOR_TEST_KIT_DEC09.md) and [go-live checklist](../launch/NAV_GO_LIVE.md). Rehearse a fresh external signup, delivery, result and cross-device return. Separate assisted check-ins. Nav controls live actions and invitations. |

**Measure two different businesses.**

- **Muse acquisition and retention.** Track real scan → own preview → verified account →
  saved campaign → explicit first post → linked result → second post on that campaign → settled
  payment. Use [existing events](../launch/EVENT_AUDIT_DEC09.md) and account records. Exclude samples
  and operators. Count distinct owners where possible and report identity coverage. Preserve the
  pilot's 7/10 setup within ten minutes, 6/10 publish week one with at most half rewritten, 4/10
  week-two engagement and 2/10 checkout clicks. Count paid customers separately. Log time saved
  and the reason a person stopped. Do not call checkout clicks sales.
- **Creator outcomes.** By goal and placement, count posts actually shared, distinct eligible
  placements used, visits, confirmed or reported signups, qualified inquiries, orders, revenue
  and time spent. Report unknowns and how many creators could measure a result. Compare second
  efforts to the first with counts and rates. A ten-person pilot tests usability and repeat use.

**Grow Muse itself after the first cohort.** Find the segment that returns with the least help.
With permission, show one anonymized first-to-second post example on its own landing page.
Partner with one relevant creator group or newsletter. Give each source a separate link to try
the same preview with the visitor's offer. Compare weekly verified accounts, first publications,
repeat publishers and new paying accounts by source alongside rates. Hold conversion at baseline
as volume grows. Offer a paid upgrade when the seller wants more research or several campaigns,
after they have seen the free return visit work. Keep the first repeat useful without payment.
