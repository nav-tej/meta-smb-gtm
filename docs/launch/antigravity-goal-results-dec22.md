# Antigravity | Make Results answer the seller's question

**Dec 22, 2026 · Assigned by Nav.** This is a separate PR from Create and phone sharing.
If you already own a round, finish that work in its worktree first. Claude owns the guest
preview. Codex owns the Python API on `codex/goal-outcomes-dec22`. Read
[AGENTS.md](../../AGENTS.md) and [the API checkpoint](CODEX_GOAL_OUTCOMES_DEC22.md). Confirm
your scope and record progress in `docs/launch/AGY_GOAL_RESULTS_DEC22.md` as you work.

## Paste into Agy

> Build a goal-specific Results page for Muse. Use a fresh `gemini/goal-results-dec22`
> worktree from the latest integration. Change only `src/api/static/progress.html`, a new
> focused browser test, your test evidence and checkpoint. Follow the contract in
> `docs/launch/antigravity-goal-results-dec22.md` on `codex/goal-outcomes-dec22`.
> Start with the result that matters to this seller. Separate signups, qualified inquiries,
> bookings, orders, clicks and reach. Preserve unknown versus zero. After save, show one
> suggested next action for this post. Verify mobile, desktop, reload, wrong-account and
> failure paths. Do not edit Python, Create, Home, signup, email, analytics setup or sharing.
> No live calls, deployment or messages. Return a PR to the integration branch and leave a
> dated repo checkpoint with evidence.

## Interaction

1. Keep the exact campaign, post and channel from a valid link. Resolve the campaign from the
   current owner's loaded workspace. A query string alone cannot establish the goal. Use a
   simple editable result selector when the goal is unclear. Preserve a manual, unlinked path.
2. Lead with one question. For subscribers ask “How many new signups?” For leads, start with
   qualified inquiries and allow bookings separately. For sales, ask for orders or copies sold.
   Keep reach, clicks, revenue and the other counts optional. Keep the current notes, time and
   channel behavior where available. Never collapse inquiries into clicks or bookings into orders.
3. Show zero only when entered. Blank means unknown. “Check later” closes or defers without
   submitting, marking a result or firing a success event. If only some counts are known, save
   just those. A blank primary metric stays unknown even when clicks were reported.
4. Render the saved record, including an explicit zero. Never turn absent revenue into a loss.
   Show a reported-revenue subtotal only when known. With incomplete revenue, explain coverage.
   A legacy record with combined labels must remain recognizable. Never fabricate historical signups.
5. Show a short next step. Unknown → check how the seller measures the action. Zero clicks →
   check reach and the link. Clicks with zero signups → check the signup promise and form on
   mobile. Orders or bookings reported → repeat the offer with one change. Keep the existing
   route to the campaign. Treat these as suggestions, with no causal or guaranteed sales claims.

## Contract for the same release

Use the current GET and POST on `/api/v1/outcomes`, existing credentials and `X-Muse-Owner`.
No extra request. The new form sends `metrics_version: 2`. Send the selected `primary_metric`
even when a different count is the only known number. Accepted primary names are
`signups`, `qualified_inquiries`, `bookings`, `orders`, `clicks`, `reach` and `revenue`.
Use snake case throughout. Unknown numbers are omitted or null, never an empty string. Counts
are whole nonnegative numbers. Revenue is nonnegative USD. Zero is valid. At least one
observation is required. Minutes alone do not count. For example, with no campaign link:

```json
{
  "title": "Opening chapter",
  "channel": "instagram",
  "metrics_version": 2,
  "primary_metric": "signups",
  "clicks": 18,
  "signups": 0,
  "request_id": "demo-signups-001"
}
```

- Keep `post_id` and `campaign_id` on valid links. Use a fresh opaque `request_id` per
  submission (8–64 letters, digits, underscores or hyphens). Reuse it on identical retries.
  Change the key if the seller changes the submission. Never expose these IDs to analytics.
  A matching retry returns the original outcome. Deduplicate the local list by outcome ID.
  A changed submission under the same key or a stale link returns 409. Keep the form intact.
- POST returns `{outcome, summary}`. GET returns `{outcomes, summary}`. Use the same fields
  on device and account records. A missing version or 1 means legacy. Read unknown numbers
  with null checks. `summary.reported_counts` counts reports with each metric, including zeros.
  `net_roi_usd` can be null. Never replace null with local revenue minus plan cost.
- Optional `summary.channel_history` is computed from this owner's explicitly linked v2
  reports. One row per `campaign_id`, `channel` and `primary_metric`. It gives
  `posts_with_results`, `measured_posts` and `recent`, up to two distinct posts, most recently
  reported first. Each has `post_id`, `date` and `value` for that goal. A later report replaces
  the earlier one in this comparison. A null value means we still need the goal measurement.
  Use this only as context. Sample sizes and observation windows do not support ranking channels.
- Keep failed forms intact. No success state or event until the matching owner gets a valid save.
  An old server may silently ignore new fields. Check for a v2 response and release with the API.
  Preserve the sample/device distinction and existing opt-out behavior. No new raw analytics data.

## Proof before handoff

Local browser tests at 375 and 1440 px with synthetic data. Check a writer with 18 clicks and
0 signups, an artist with 2 orders and unknown revenue, a consultant with 3 qualified inquiries
and 1 booking. Also cover a blank, deferred, offline, mismatched-owner and retried result, an
old record, cross-account switches, reload and navigation back to the same campaign. Confirm
no extra page-load calls. Run against the real local API branch before the combined release.
Report any mismatch to Claude with the branch and reproduction. Keep all test data synthetic.
