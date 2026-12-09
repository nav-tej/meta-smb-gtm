# Closing the Explee gap: efficacy, usage and growth

Assessment date: December 9, 2026, America/Los_Angeles. Local source/test baseline: `934182b`. Final upstream status check: `4afbcc4`, which additionally contains A2 Market/destinations. Owner: Codex. Scope: assessment and execution plan only. No runtime, hosted configuration, paid calls or outreach changed by this work.

The earlier [utility sprint](EXPLEE_UTILITY_SPRINT_DEC09.md) was a necessary implementation plan, but it was not a complete growth assessment. A connected workflow cannot establish that the recommendations are good, that people publish them, that they return, or that acquiring them is economical. This assessment supplies those missing tests. It does not claim that Muse has achieved Explee's efficacy; neither product has a comparable, independently measured outcome baseline here.

The immediate priority is to finish the already assigned journey, make the enabled experience explicit, and run the existing ten-creator test. More acquisition should follow evidence of repeated useful publishing. Our smallest credible promise is: understand my business, show me one well-supported opportunity, help me publish it, and make next week's decision easier.

## What Explee demonstrates, and what it does not

The supplied December 3 screenshots show a coherent progression from a website to research, competitors, campaign choices, companies, people and an editable email. A persistent business summary and completion states make the work legible. The final draft is specific enough for a user to assess before activation. This is stronger than a dashboard that offers unrelated tools and asks the seller to assemble a strategy.

Explee's current homepage advertises B2B prospecting through research, contact discovery, personalized outreach and meeting booking. It presents customer outcome claims and a free starting allowance. These are vendor statements, not independently verified benchmarks. Its definition of a hot lead is broader than a booked meeting. [Explee homepage](https://explee.com/), read December 9.

The distinction matters: Muse currently helps a seller prepare and manually publish content. Matching the effectiveness of that task is measurable. Claiming equal sales automation would require contact data, delivery infrastructure, reply handling and downstream attribution that this assessment has not established for Muse. Adding those would be a separate product decision, with different costs and operational responsibilities.

The screenshots also reveal quality questions worth testing:

- “Heritage schools” and “Cultural schools,” and “Gurdwara committees” and “Sikh gurdwaras,” may overlap. The six displayed percentages sum to 104%. Overlap or rounding could explain this; the screen does not explain the denominator. Do not present guessed audience sizes as established market facts.
- A country inferred from the seller's website is not necessarily the seller's intended buyer geography. Ask the owner to confirm market and delivery constraints before making a recommendation depend on them.
- The draft moves from the artist's murals and storytelling art toward event posters and community listings. That might be a useful offer, but it needs the artist's confirmation. Personalization should not silently change what someone sells.
- The screenshots' estimated replies and meetings, testimonial results, countdown and remaining trial slots do not prove repeatable outcomes or genuine scarcity. Muse should show evidence and real limits, and avoid manufacturing urgency.
- The sequence is a demonstration of visible progress, not a measured latency distribution. Screenshot timestamps cannot establish typical completion time, reliability or cost.

Current public pricing describes a pay-as-you-go outreach offering and a separate database product. It should not be reduced to the older $99 Growth modal in the screenshots. The relevant lesson is understandable value and cost before commitment, not adopting that exact plan. [Explee pricing](https://explee.com/pricing), read December 9.

Explee also exposes a market exploration tool and an affiliate program offering 20% of net revenue for the first twelve months, with partner materials and attribution. These are observable distribution mechanisms; their incremental traffic and customer acquisition performance are unknown. [Segments Explorer](https://explee.com/tools/explorer); [affiliate program](https://explee.com/affiliate?src=footer), read December 9.

## Muse's current gap, corrected for work already shipped

“Implemented” below means source exists at the local baseline, except the explicitly noted newer A2 integration update. Production statements are attributed to the coordinator's release record, not a new hosted audit. Local automated success does not prove that a gated feature is enabled or that real users benefit.

| Area | Evidence at this baseline | Remaining question or action |
|---|---|---|
| Business and market research | Structured offers, buyer searches, audience rationales and source references in `src/models/research_run.py`; candidate-site verification exists | Test whether cited pages support the actual claims and whether comparisons are commercially relevant. Reachable domains alone do not establish this. |
| Research activation | Coordinator records setup-related SQL applied December 8; `RESEARCH_RUN_LIVE` remains off | Readiness depends on the separate bounded live test and configuration approval in the go-live plan. Do not assign already-applied SQL again or describe live research as generally enabled. |
| Campaign persistence | A1 is implemented in `src/models/campaigns.py`, `src/services/campaigns.py`, `src/api/campaigns.py`; coordinator reports PR #39 released | Verify the complete visible journey after the frontend lands. Do not rebuild the campaign store. |
| Market and destinations | Final upstream check at `4afbcc4`: A2 is merged for the next release; the updated contract records this status | Confirm release and frontend behavior. Destinations are seller-added in this release; automatic discovery is not implemented. Do not assign A2 construction again. |
| Shared journey | Antigravity owns Profile → Market → Campaign → Post → Result | Complete its existing five-action acceptance at mobile and desktop sizes, including saved edits and account changes. |
| Publishing handoff | Setup drafts open by id; additional Create channels and post-linked results are implemented | Measure whether creators can actually publish without losing context. Download or copy is not publication. |
| Continuing the campaign | A follow-up brief exists for campaign-aware week-2/Monday emails and post-specific Day-3 answers | Complete that brief separately. Email configuration and `LIFECYCLE_EMAIL_ENABLED` remain separate dependencies; code does not mean delivery is active. |
| Measurement | Browser events and the read-only ten-creator scorecard exist | Validate event meanings, identity coverage and cohort maturity before quoting conversion. No production baseline was established in this assessment. |
| Acquisition and monetization | Existing plan selects visual makers and a $12 Starter proposition | Test willingness to publish repeatedly and pay. No acquisition efficiency, paid conversion or retention rate is established here. |

Primary internal references: [campaign contract](CAMPAIGN_CONTRACT_DEC09.md), [frontend assignment](antigravity-campaign-workspace-dec09.md), [email assignment](codex-campaign-emails-dec09.md), [go-live checklist](NAV_GO_LIVE.md), [December 1 decisions](PLAN_V2_DEC01.md), and current `AGENTS.md` release notes. The later research run and campaign assignments supersede the December 1 plan's interview and navigation implementation details.

## Positioning and the product promise

Keep the approved focus on visual solo makers for the first fifty paying sellers. Preserve the consultant and author paths, but do not let their different needs drive three simultaneous acquisition strategies. The planned 5-maker / 3-consultant / 2-author test is useful for finding failures; five makers cannot establish the whole maker market's demand.

A proposed promise to test, not copy already shipped:

> See what could help your shop this week, then turn it into a post you can use.

Show the seller's work and a concrete opportunity early. Preserve Nav's insight-first decision: one supported observation, why it matters for this seller, the suggested action, then the editable post. Defer unnecessary account or channel questions until needed, while retaining current ownership and cost controls. Keep a no-website path and editable inferred facts.

The first useful result should answer five questions: what we learned, where it came from, who the opportunity is for, what the owner should do, and what they will get next. During waiting, show real completed stages and recoverable errors. A timeout should preserve completed work and expose the retry's cost; it should not erase the whole setup.

Do not promise sales or invent a time saving before measuring them. For a creator with no audience, attractive copy alone may achieve little. Qualification should record their existing channel, ability to fulfill the offer, current posting frequency and goal. An inexperienced creator may need a credible place to publish before more variants. This is why destination fit belongs in the campaign, not just a format dropdown.

## Quality: a reusable acceptance rubric

Use the same evaluation packet for every case: owner-confirmed offer, intended buyers and geography, existing channels, factual source pages, image rights/originals, and one task. Record missing information rather than filling it in. For the first cohort, use ten consented real businesses plus the three existing offline fixtures for regression coverage. Keep identifiable source packets and feedback private; publish anonymized aggregates or examples only with permission.

Score each first research-and-post package on the five dimensions below. Scores are 0 (fails), 1 (needs material edits), or 2 (usable as supplied). A proposed review bar is at least 8/10, no factual hard failure, and separate owner acceptance. This is our decision rule, not an industry benchmark or an observed result.

| Dimension | What earns 2 | What to record when it fails |
|---|---|---|
| Factual grounding | Offer, constraints and claims match evidence; uncertainty is visible; sources support the sentence | Unsupported claim, stale fact, incorrect inference, or missing owner confirmation |
| Buyer and opportunity fit | The suggested buyer can plausibly buy this offer; the reason is specific and materially different from other suggestions | Duplicate segments, wrong geography, weak buying need, or changed offer |
| Channel and action fit | The creator can use the suggested channel; format, link, image and next action are appropriate | Missing audience access, wrong placement, unavailable destination, or unusable asset |
| Voice and visual fidelity | Language is recognizably the creator's; the artwork/product remains faithful; generated changes are clearly represented | Generic copy, cultural/context error, altered original, or unsupported product depiction |
| Readiness and effort | Creator can reach a usable export and publish with little editing; there is one clear next action | Re-entry, lost edits, excessive rewrite, difficult handoff, or unclear completion |

Hard failures include invented prices, stock, testimonials or performance; an unsupported material claim; another seller's private context; an altered artwork presented as unchanged; or the wrong offer/recipient/channel in a consequential action. Fix affected outputs before expanding exposure. A good average cannot cancel a hard failure.

Capture owner answers separately: “Is this right about your business?”, “Would you publish this?”, “What did you change?”, and “What stopped you?” Record edit time as well as edit amount. A short rewrite can take twenty minutes, and a large deliberate voice change can still be useful. Do not use an LLM's own rating as the only quality judge. Have a second reviewer independently score at least three cases and reconcile disagreements.

For a fair comparison, freeze the same input packet and task, retain model/prompt versions, randomize output order and hide tool names from reviewers. Compare Muse with the creator's usual method and one generic assistant workflow under a declared time budget. Explee can be compared on the shared research/audience/draft tasks using the supplied evidence or an explicitly authorized future run. It cannot serve as a like-for-like benchmark for organic publishing outcomes from these screenshots. No new Explee campaign or paid model run is authorized by this assessment.

Report factual-error counts, owner acceptance, median and slowest observed completion/edit times, and per-case failures. With ten cases, avoid presenting a precise p95 as a reliable population estimate. Offline fixtures establish repeatability, not real-world output quality.

## Measurement contract: useful activity before volume

The proposed primary usage measure is returning publishing creators: distinct own-workspace creators who report at least one published post in each of two consecutive seven-day windows. Accompany it with qualified inquiries and sales where creators can report them. Publication is an early utility signal; business outcomes remain the longer-term test.

Use UTC timestamps and elapsed cohort windows; display report dates in America/Los_Angeles. Let S be first setup start and T be delivery of the first usable post pack. Retain the existing ten-person cohort denominator and show unknown and immature cases explicitly. Do not quietly remove dropouts to improve percentages. For aggregate rates, show both eligible n and observed n, along with collection coverage.

| Measure | Definition and window | Evidence and limitation |
|---|---|---|
| Acquisition | Qualified visitors and setup starts by declared source and maker segment | Source attribution requires payload validation. Anonymous traffic and identified owners are not interchangeable. |
| Setup completion | Owners completing setup / owners starting it; report within 24 hours of S | Existing `setup_completed` and workspace timestamps help. A started but uncompleted case requires follow-up, not an invented completion time. |
| Time to first value | First entry to owner-accepted useful insight, and S to first usable pack, separately | Existing scorecard measures research `started_at` to `posts_completed_at`; it does not measure every signup or pre-research delay. Add end-to-end timing in the study. |
| Output acceptance | Owner would publish without material correction, plus rubric score | Existing feedback and consented study answers; publishing intent alone is not publication. |
| Handoff | Usable export/copy after review / completed packs | Existing `post_downloaded` and `post_copied`; confirm success semantics before treating them as successful handoffs. |
| Week-1 publishing | At least one owner-reported publication in [T, T+7 days); report low-edit subset separately | Posted record, explicit Day-3 answer or own-workspace event. Label self-report; a public URL supplied voluntarily can corroborate. |
| Week-2 useful return | Another publish, meaningful post work, or a post-linked result in [T+7, T+14 days) | Proposed stricter companion to the existing broad “engaged” score. A pageview or email open alone does not qualify. For “meaningful post work,” require a successfully saved edit or reviewed usable export, not merely opening the editor. |
| Paid conversion | First settled, non-refunded payment by S+28 days / cohort starts with 28 days of follow-up | Billing evidence, not checkout clicks, `trialing`, or a saved card. Report checkout intent separately. |
| Business outcome | Qualified inquiry, sale or other owner-chosen outcome linked to post/campaign over 28 days | Count zero only if the owner reports zero. Record baseline audience and spend; association is not causal lift. |
| Economics | Actual variable cost per completed setup, published creator and retained payer | Include failed attempts/retries and the share of free trials; show coverage and costs still unknown. |

Existing approved decision bars remain 7/10 completing setup within ten minutes, 6/10 publishing in week 1 without rewriting more than half, 4/10 engaging in week 2, and 2/10 clicking checkout. They are learning gates, not statistical proof of market fit. Checkout intent is not willingness to pay demonstrated by payment. Preserve original definitions for the running experiment and publish the stricter companion measures alongside them.

At this baseline, `scripts/creator_test_report.py` conservatively leaves missing evidence unknown. Its week-2 engagement can include any event tagged `workspace=own` and an outcome not necessarily tied to a post. Its edit bucket cannot distinguish exactly half from more than half. Do not present that report as already implementing every definition above. The pending campaign-email brief already owns changes to post-linked result handling; coordinate any additional metric work with that owner.

The source audit found `post_copied` can fire when a clipboard fallback downloads the caption, so its name alone cannot establish a literal clipboard success. `plan_activated` is a UI observation, not authoritative collected revenue. Event names are evidence of intended instrumentation, not proof that production is receiving them correctly.

`analytics.js` honors opt-out and Do Not Track and uses cookieless operation in European time zones. Some anonymous journeys cannot reliably join to accounts or later visits. Preserve those choices. Before computing funnels, validate the app/environment filter, event duplication, event timestamps, account transitions, and sample/staff exclusions against consented test actions. URLs are scrubbed; determine whether the SDK separately captures safe campaign attribution rather than assuming that all UTM data is lost or retained. Never add raw query strings, email addresses, content or authentication tokens to analytics.

**PostHog:** Muse production sends to project `nav-dev` (325503), which it shares with nplusalpha.com
(recorded in `AGENTS.md` on Nov 28; confirmed in Claude's review, Dec 9).
- **The filter:** every Muse event carries the super property `app = 'muse-growth-studio'`
  (`analytics.js`). A funnel without that filter counts nplusalpha.com traffic too.
- **The baseline is unknown, not zero:** no product activity or conversion data was queried for
  this assessment.
- **Next:** inspect the approved metric definitions first, then produce aggregate setup,
  publication and mature week-2 cohorts with that filter.
- Keep private cohort data out of the public repository.

## Retention: a useful reason to return

The weekly loop should continue the same campaign: what changed or what the seller learned, the next appropriate post, and one simple result question. Preserve the offer, image, channel, edits and previous outcome. This accumulated, owner-corrected context is a plausible advantage over a generic assistant, but it must improve the next recommendation in the evaluation. Start by applying explicit feedback and simple rules; do not claim learned optimization from a handful of self-reported results. Do not regenerate a generic pack just because a week elapsed. If no new market signal exists, say so and offer a relevant next step from the current campaign.

The existing campaign-email assignment addresses a real continuity failure: a Day-3 “Posted” answer should update the exact owner's post, and week-2 email should follow the campaign's next action. Its owner-bound tokens, compare-and-set updates and GET-without-mutation rules are part of making this trustworthy. Those requirements belong to that assignment, not a second competing implementation here.

Email delivery needs its own readiness evidence before the study depends on it: reviewed content, correct deep links, authorized sender configuration and controlled delivery. If it remains disabled, record that the retention treatment was not delivered. A Nav-operated, consented manual follow-up could support a separate concierge test, but assisted retention must be reported separately and messages require authorization.

For Day 3, ask whether the creator posted and what prevented it. For week 2, include something worth using before asking for payment. Record delivery failure, no relevant content, no time, channel difficulty and no perceived benefit separately. Email opens are not the retention outcome. A reminder can increase clicks while the product remains unhelpful.

## Acquisition experiments, in order

These are proposed experiments, not dispatched work, authorized messages or spending commitments. Hours are planning ceilings. Keep one primary segment, one promise and one source tag per experiment. Measure qualified starts, publication, useful return, payment and operator time. Change one major factor between batches; ten users are not enough for a credible multi-arm conversion test.

| Order | Experiment and concrete output | Proposed effort / cash | Decision rule |
|---|---|---|---|
| 1 | Complete the approved ten-person asynchronous cohort; one observation sheet per creator, one failure summary | Nav's existing invites; about 3 hours of analysis, existing approved model limits | Evaluate original 7/6/4/2 bars after windows mature. If one fails, investigate and repair the dominant failure before adding acquisition machinery. Unknowns are not passes. |
| 2 | Test a second batch of ten makers using the repaired journey; collect two detailed, permissioned before/after stories | About 4 hours of coordination and analysis; no paid media | Proposed bar: at least 6 report a usable week-1 publish and 4 a useful week-2 return. Track actual payment. This supports another small test, not a market-fit claim. |
| 3 | Offer one practical post-planning resource through two relevant maker communities or newsletters, with the host's agreement | Up to 4 hours preparation; propose organic placements first | Evaluate after 20 attributable qualified setup starts have matured. If fewer than 12 publish in week 1 or 8 return usefully in week 2, diagnose source fit versus product failure before adding partners. Low traffic is inconclusive, not a conversion failure. |
| 4 | Publish two evidence-based maker examples and one reusable planning page/tool, each leading to the same first useful result | Up to 6 hours content work; no new live-AI subsidy | Review qualified starts and downstream publication over 4–6 weeks. Search indexing and traffic may take longer; do not promise growth within the first month or infer efficacy from impressions. |
| 5 | Ask a small set of returning creators whether they would introduce one peer; prepare a trackable referral link only after evidence of demand | Up to 2 hours; no reward program initially | Count referred creators who publish and return, not shares. If users will not recommend it, learn why before building affiliate management. Any reward needs a separately costed cap. |
| Later | A bounded paid acquisition test for the single best-performing segment/message | Budget not authorized or estimated yet | Start only with mature paid cohorts, observed contribution margin and an explicit cash ceiling. Stop when the approved loss cap is reached; never extrapolate from cheap clicks. |

The 12/20 and 8/20 partner rules are proposed operating thresholds derived from the existing 60% and 40% learning bars, not statistical confidence bounds. Always show counts and uncertainty. A second cohort can reveal whether the first cohort's founder attention or personal relationship drove the result. Record assistance minutes and compare assisted and unassisted behavior.

Public examples should show the input, supported insight, creator's edits, final published artifact, elapsed effort, and honestly reported outcome. The creator's unchanged artwork matters more than a dramatic generated transformation. A demonstration of the product doing useful work is a stronger initial acquisition asset than an unsupported “grow your sales” promise.

A focused public tool could help a maker choose a posting angle or organize an existing product story without requiring a paid model call just to browse. Use genuine utility and clear next steps; do not mass-produce thin location or keyword pages. Compare sources on retained publishers and retained payers. Partner distribution and public tools are hypotheses inspired by observable competitor mechanisms, not evidence that those mechanisms caused Explee's growth.

## Pricing and unit economics

Retain the current plan as the starting hypothesis rather than changing price and onboarding together. Explain the free allowance, what the weekly deliverable includes, and when payment begins. First show enough seller-specific value for a purchase decision. Make usage limits and renewal terms understandable; no artificial scarcity or guaranteed financial outcomes.

The approved planning price is $12/month with a model-cost cap of 40%, or $4.80. That leaves $7.20 before payment fees, infrastructure, support, refunds and acquisition. It is not a measured margin. The onboarding target is p95 under $0.25 with a $0.50 ceiling and the existing $5/day trial pool; these are plan constraints, not measurements produced here. [Cost and pricing decisions](PLAN_V2_DEC01.md).

Use these formulas with actual cohort data:

- Monthly contribution per payer = collected revenue less refunds, payment costs, model/render costs, variable infrastructure and attributable support/delivery costs.
- Trial subsidy per new payer = all acquisition-cohort free-trial variable costs, including failures, divided by new settled payers. If no one pays, report the cost and zero payers; do not invent a finite cost per payer.
- Fully loaded acquisition cost per new payer = (total cohort media, partner/reward and priced acquisition labor costs / new settled payers) + trial subsidy per new payer. Keep acquisition labor separate from ongoing support, and add the per-payer trial subsidy only once.
- Payback months = fully loaded acquisition cost / monthly contribution, only when contribution is positive. Treat a proposed three-month ceiling as a planning choice until retention is known.

For illustration only, 100 trials at $0.25 cost $25. If five become payers, the trial subsidy is $5 per payer before media or labor. At a hypothetical $5 monthly contribution and a three-month payback ceiling, the acquisition ceiling is $15 total, leaving $10 after that trial subsidy. Neither the conversion nor the contribution in this example is observed.

Copying a 20% affiliate rate onto a $12 plan would consume $2.40 per paying month before other costs. That may or may not be viable; a percentage copied from a different product is not an economics model. Start with measured referrals and a small partner test. Avoid lifetime-value calculations based on a few weeks of churn data. Show one-, two- and three-month contribution scenarios instead.

## Thirty-day sequence and ownership

Day 0 below means the start of the agreed study, after dependencies are ready. The cohort windows start from each creator's own timestamps. If research or delivery activation is delayed, move the study calendar; do not label undelivered treatments as product failures or pretend week-2 data exists early.

| Timing | Work | Owner / status | Exit evidence |
|---|---|---|---|
| Before cohort | Release/check merged Market/destinations; finish the visible campaign journey and campaign email continuity | Claude A2 merged for release; Antigravity B; email brief for Codex or Antigravity, ownership to be acknowledged | Existing assignment acceptance, exact integrated commit and release evidence; no duplicate campaign implementation |
| Before cohort | Resolve live research and lifecycle delivery dependencies | Coordinator and Nav under existing go-live boundaries | Explicitly approved bounded test/configuration actions, then real behavior evidence. Already-applied SQL stays recorded as applied. |
| Days 0–3 | Verify measurement semantics and score ten first outputs; record first useful result and edit effort | Proposed measurement owner, coordinated with the email/report owner; Nav runs consented study | Ten case rows, source coverage, rubric findings and reproducible aggregate definitions |
| Days 3–7 | Observe publishing, diagnose first major drop-off and fix one dominant cause | Current runtime owner for the relevant files | Publication evidence or explicit reason for each observed case; report missing cases |
| Days 7–14 | Deliver the campaign-specific second-week action and evaluate returns | Email/journey owners and Nav | Mature original 7/6/4/2 scorecard plus stricter useful-return and payment measures |
| Days 14–28 | Run the next ten-maker batch if the first gate supports it; prepare permissioned examples and two partner conversations | Nav or an explicitly assigned growth operator | Replication with assistance tracked; a small channel cohort only when product readiness supports it |
| Days 28–30 | Review costs, actual payments, mature retention and dominant failures | Coordinator with Nav | Continue one channel, repair the product, or reconsider the target problem; make the decision explicit |

This assessment does not take the frontend, campaign backend, email or scorecard implementation scopes. Suggested follow-on measurement work should have one acknowledged owner and additive contracts: validate existing events, introduce only missing action-specific events/properties, and add a private aggregate cohort report. Reuse the existing read-only scorecard before proposing another analytics platform or dashboard.

Priorities are: P0 finish and activate the usable journey with truthful measurement; P1 prove output quality and repeated publishing; P2 replicate with a focused audience and one acquisition channel; P3 consider deeper integrations after observing the manual handoff as a material constraint. Keep new lead databases, autonomous outreach, broad vertical expansion, complex referrals and paid scaling out of the immediate sprint.

## How the next decision should change with the evidence

- Good research, few setup completions: reduce friction and ambiguity around first value; inspect failures and wait time before adding more research depth.
- Completed setup, rejected suggestions: fix offer/buyer/source quality. More traffic will produce more disappointed users.
- Accepted drafts, few publications: fix image readiness, editing and destination handoff; ask whether the creator has a reachable audience and permission to post there.
- Week-1 publication, few useful returns: improve the next campaign action and delivered value. Separate missing emails from content nobody wants.
- Repeated use, little payment: investigate perceived weekly value, free-versus-paid boundaries, affordability and checkout failures separately. Do not treat price as the only explanation.
- Happy paying creators, weak acquisition: invest in a repeatable maker-specific proof asset and distribution channel, then test spend against observed economics.
- Publishing with no business benefit: inspect reach, offer, distribution and the outcome window before producing more posts. A productivity tool may still be valuable, but do not market demonstrated sales lift without evidence.

What remains unknown: Muse's production activation/retention/revenue baseline; the actual enabled and delivered experience for new users; representative output acceptance and editing effort; business outcome lift; channel economics; and Explee's independently measured conversion or retention. The report is an actionable assessment and study design, not a claim that those unknowns are resolved.

## Resume checkpoints and verification

### December 9 — resume and evidence review

- Created isolated branch `codex/efficacy-growth-dec09` at `934182b`; preserved the shared workspace and all other agents' changes.
- Read the requested `HANDOFF_CURRENT.md` from the shared workspace. It is the historical November 16 coordination record and is absent from this newer integration checkout. Current integration `AGENTS.md` and December assignment records establish the newer state. Read the launch plan/status and later decisions before writing.
- Reviewed campaign/research/analytics/scorecard source, current assignments and coordinator release evidence. Current-state findings distinguish source evidence, coordinator reports and unverified runtime behavior.
- Read public Explee homepage, pricing, affiliate and explorer pages on December 9. Muse's public page was unavailable through the web reader; no hosted browser session was used.
- Used the PostHog querying skill; project identity clarification remains pending. No analytics baseline queried or inferred.

### December 9 — assessment written; verification running

- Changed only this document. Added quality rubric, metric definitions, acquisition experiments, economics, sequencing, dependencies and failure-driven decisions.
- Full offline gate started before document writing with process/session `41408`; log `/tmp/efficacy-growth-gate.log`.
- Exact command: `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite make PY=/Users/nav/meta-smb-gtm/.venv/bin check`.
- Gate is still running; no pass claimed yet. No hosted calls, real sends or new paid generation performed.
- Next executable steps: inspect gate completion, validate document links/claims and diff, preserve any generated screenshot changes separately, commit this document and open one PR into the integration branch. Publish verification and release document ownership at handoff.

### December 9 — measurement and economics review

- Relative-link check: all seven relative document links resolve (six unique targets); no trailing whitespace. Public sources are linked beside the claims they support.
- Rechecked the existing scorecard's timing, broad week-2 activity and edit-bucket limitations against source. Distinguished proposed metrics from implemented ones.
- Corrected acquisition-cost units so the per-payer trial subsidy is added once after dividing cohort acquisition costs by new payers. Checked illustrative arithmetic: $12 × 40% = $4.80; $12 − $4.80 = $7.20; 100 × $0.25 / 5 = $5.
- Full gate still running in session `41408`; latest observed progress passed the halfway point without a displayed failure. Next: await final exit, clean only known generated screenshots, then commit and PR.

### December 9 — final upstream status reconciliation

- `git fetch origin` succeeded. Integration advanced to `4afbcc4` while the local gate ran. Its updated campaign contract records A1 as live and A2 Market/destinations as merged for the next release. Updated the assessment and schedule accordingly.
- Did not merge runtime changes into the in-progress gate. The reported test result will apply to local baseline `934182b` plus this documentation, not to the newer integration runtime. A2 production release and frontend acceptance are not newly verified here.
- Scope remains this document only. Next: complete the local gate and publish the documentation PR.

### December 9 — final verification and handoff

- Required offline gate completed with exit 0: **1,660 passed, one expected Pillow oversized-image warning, 769.99 seconds**. Ruff lint passed; format check passed for 551 files. Log: `/tmp/efficacy-growth-gate.log`. Session `41408` has finished.
- Gate covers local runtime baseline `934182b`, not the later upstream A2 runtime. This PR changes documentation only. No runtime acceptance, production analytics or efficacy is implied by the automated gate.
- Validated all seven relative links (six unique targets), all five cited source-file paths, document whitespace, and the percentage/cost arithmetic.
- The completed suite changed sixteen tracked PNGs, including eight from the late-running setup-loop test. Verified those additional paths against `tests/test_setup_loop_e2e.py`. Backed up all sixteen under `/tmp/efficacy-growth-generated-screenshots`, then restored only those generated paths. They are excluded from this PR.
- Assessment complete. Document scope is released for coordinator review; no runtime file ownership was taken. Remaining publication steps are the branch push and documentation PR. The next substantive work is the existing journey/email assignments and the consented cohort, with live/configuration actions remaining subject to their established authorization boundaries.

### December 9 — coordinator review (Claude)

- **Verified against the repo:**
  - **Plan v2's numbers** (`PLAN_V2_DEC01.md`):
    - $12 Starter with a 40% model-cost cap ($4.80);
    - a $0.25 onboarding target with a $0.50 ceiling;
    - the $5-a-day trial pool;
    - visual makers first for the first 50 paying sellers.
  - **The shipped state:**
    - A1 is live (PR #39), and A2 is merged with its release pending.
    - The campaign emails brief is open to Codex or Antigravity.
  - **The `post_copied` finding:** `copyText()` in `today.js` returns `false` when the clipboard
    fails and `caption.txt` is downloaded instead, but the caller tracks `post_copied` either way.
    Claude will tag the event with how the text left the page, in a later change.
- **Corrected:** the PostHog project is known (see "Measurement contract"). Muse filters on
  `app = 'muse-growth-studio'`.
- **Merged into `claude/ux-gap-ad-loop-nov17`** as documentation. The proposed measurement owner and
  the experiments are not dispatched; they wait on the journey and email work this document lists
  as dependencies.
