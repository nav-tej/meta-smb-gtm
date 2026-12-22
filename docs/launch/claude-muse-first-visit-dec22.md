# Claude assignment proposal | Show my post before I sign up

**Ready to assign. No work dispatched.** Dec 22, 2026. The saved-post service, mobile sharing,
Home campaign card and reporting already have owners. This is the signed-out experience.

## Paste into Claude

> Build one PR for Muse's first visit. After a real free scan, use one supported fact to show
> one editable post opening, its intended buyer, a channel, a customer action and a short reason
> before asking for an account. Make every signup promise accurate with setup research on or off.
> Keep the seller's choice through same-device verification and reopen the same preview. No extra
> model, crawl or publishing call. Follow docs/launch/claude-muse-first-visit-dec22.md. Show
> desktop and phone evidence for an artist, author and consultant, including blocked scans and
> a wrong-account test. Leave saved posts, outcomes, reporting and campaign screens to the
> current owners. Record decisions, tests, branch, open work and the next step in the repo.

## Why this is a separate job

At `025aa4f`, [the guest gate](../../src/api/static/demo-run.js) uses the research flag for
a verified visitor. A signed-out visitor still sees promises of research and three posts in
the gate title, body and signup dialog. The free scan already returns fact cards. The
[existing handoff](../../src/api/static/welcome.js) can carry a site and business kind for two
hours on the same device. At the Dec 22 release, the research and check-in flags were off.

Start from the latest integration in an isolated worktree. Read [AGENTS.md](../../AGENTS.md)
and the [growth handoff](MUSE_GROWTH_HANDOFF.md). Check in there before editing. The first
reviewed campaign reports already support saved posts at `5dd81c7`. Do not rebuild them.

## One screen, one next action

1. After the guarded scan, surface one confirmed or sourced offer. Ask the one question whose
   answer changes the action. An author can choose “New subscribers” or “Book sales”. A
   consultant can choose a qualified reply or a booked call. Let the visitor correct the offer.
   A URL or business category alone is insufficient evidence of a buyer, price or promise.
2. Show a compact example built only from real fields. Label assumptions. For example, **if
   the author confirms the chapter offer**, try “Read chapter one of [verified title] free.
   Get the chapter by email.” Show why, which channel, the signup action and the source. Render
   the actual title. Never display bracketed instructions, fabricated proof, invented testimonials,
   inferred availability or a competitor's offer. If a necessary fact is missing, ask for it.
   A place to share is never automatically the customer link.
3. Show one primary button. With research off, “Save my starter” must reopen the preview for
   review in setup. With it on, explain the optional research step and its real cost before
   running it. Keep the sample path separate. Do not promise a saved campaign, three posts or
   cross-device recovery until that path is actually available. Respect existing scan limits.
4. Preserve the correction, goal, channel and preview through same-browser verification using
   the smallest validated handoff. Keep the two-hour limit. Bind to the initiating flow. Ask for
   confirmation before adoption if account ownership cannot be established. No auto-attach on
   a shared browser, no overwrite of an existing account or newer draft. On expiry, blocked
   storage or another device, explain the recovery step. Never put business copy in the URL,
   analytics or logs. If the existing handoff cannot safely carry the draft, show a review
   step and explicitly record what remains for the account owner to implement.

## File boundaries

- Start with [demo-run.js](../../src/api/static/demo-run.js), its styling and
  [guest tests](../../tests/test_logged_out_demo_v2_e2e.py). Check version pins.
  Coordinate the tiny signup adoption change in [welcome.js](../../src/api/static/welcome.js)
  **after** the Home card work lands. Keep campaign state out of guest storage.
- Reuse the existing scan. Do not add a second strategy engine. If Codex's goal-specific
  playbook is unavailable, show the seller's own confirmed words with an honest manual step.
  No changes to auth internals, saved-post routes, reports, paid calls, hosted flags or emails.
- Reuse the [event dictionary](EVENT_AUDIT_DEC09.md). Keep the real scan separate from the
  sample. If needed add one visibility event for an actual own preview and one for successfully
  restoring it. Use only approved enum values. Count one verified, resumed starter per owner
  where observable. Track opt-outs as missing coverage. Button taps do not establish signups.

## Acceptance

| Case | Expected |
|---|---|
| Artist, author, consultant at 375 and 1440 px | A different grounded example and action for each. Preview appears before signup. No horizontal overflow. |
| Research off, on or unknown | Gate title, copy, account dialog and resume agree. No modeled work before approval. Unknown uses the starter. |
| Unsupported goal, weak scan, 429 or blocked link | Manual correction or clear recovery. No generic sample passed off as personal. |
| Edit, verify, resume, reload twice | Exact accepted choice restored once. No new paid work, duplicate draft or attribution to another owner. |
| Wrong owner, expired handoff, opt-out, sample path | Private copy stays private. No lost saved work or misleading analytics. |
| Buyer action missing, unverified venue, bad URL | Ask for a safe link or reply action. A venue never fills the buyer link. |

Run the affected local browser tests, API call ceiling tests and repo checks. Prove that
removing the flag guard, dropping a correction or switching owners fails a test. Return the PR
against the integration branch with evidence, remaining limits and a checkpoint.
For the first creator pilot, compare real previews, verified resumes, actual first publications
and time to first useful post. Use counts with denominators. A lack of traffic cannot establish
a conversion lift.
