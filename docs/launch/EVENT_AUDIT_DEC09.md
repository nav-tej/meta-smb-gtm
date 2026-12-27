# Event audit and event dictionary, Dec 9 2026

Claude, branch `claude/event-audit-dec09`. This is the "validate existing events" step of the
measurement contract in `CODEX_EFFICACY_GROWTH_DEC09.md`. Codex's review found that Create
recorded `post_copied` when the clipboard failed (fixed in PR #42). This audit checked every
other event the same way: what the code does when it fires, against what its name and
properties say.

**Method.** Every `museTrack`, `trackActivation`, `trackEvent`, `trackSafe` and `track(` call
and every `data-track` attribute in `src/api/static`, `analytics.js`'s own events, and the
server's billing events (`src/api/billing.py` through `src/clients/posthog.py`). Each was
traced in code and, where behaviour mattered, checked in Chromium against a local
`127.0.0.1` server with `window.museTrack` or `window.posthog` replaced by a recording stub.
**No PostHog data was queried.** Nothing here says what production received; it says what the
code sends.

## How events reach PostHog (`analytics.js`)

- **Off** unless `/api/v1/analytics/config` returns a key. Never loads on the legal pages
  (`data-analytics="switch-only"`), for Do Not Track, or after "Turn off analytics" (device
  setting `muse.analytics.optout.v1`); `before_send` drops everything in those cases, because
  PostHog ignores `opt_out_capturing()` in cookieless mode.
- **Super properties** registered at load: `app = 'muse-growth-studio'` and
  `page = location.pathname`. An event's own `page` overrides the super property (see Open
  questions: mixed formats).
- **Automatic events:** `$pageview`, `$pageleave`, `$autocapture` (clicks and submits only).
  URLs lose their query and fragment, except `?billing=`.
- **Europe time zones:** cookieless (`cookieless_mode: 'always'`), memory persistence, no person
  profiles, no `identify`.
- **Identity:** elsewhere, `identify(account id, {email_verified})` after sign-in; `reset()` when
  the seller signs out on that page.
- **Before PostHog loads,** up to 50 events wait in a queue and are sent after `register`.
- **Server events** (billing webhooks) go straight to PostHog by account id. Since this audit
  they also carry `app`.

## Misfires fixed in this branch

| Event | What was wrong | Now | Guard |
|---|---|---|---|
| `result_logged` | Fired whether or not the account saved the result: a refused or failed save still counted, and a signed-out result saved only on this device looked the same as an account's. | Signed in: the result is saved to the account first. A refusal shows the server's plain reason, keeps the form filled and is not counted. New property `saved_to: account \| device` (`device` = signed out or the sample). | `test_event_audit_e2e.py` (1a, 1b), `test_one_editor_e2e.py` |
| `result_logged` (link ids) | A log link's `post` and `campaign` stayed in the address, so every later result on the page was filed under the first post. | Used for one saved result, then removed from the address (with `title` and `channel`) by `history.replaceState`. | `test_event_audit_e2e.py` (1a, 1b) |
| `setup_completed` | With no start time it reported `minutes: under_5`, the best bucket, so an unknown setup counted toward "7/10 within ten minutes". Without a start on this device it timed from step 2's finish, which is later than the start. The describe-your-business path never recorded a start. | No start (another device, blocked storage) or a backwards clock is `minutes: unknown`, which `creator_test_report.py` already treats as unknown. Timed from the first start only. Describing the business starts the clock like "Read my pages". | `test_event_audit_e2e.py` (7b, setup test), `test_creator_test_report.py` |
| `post_started` | `/today` applies the workspace mode twice per load (mode subscription plus `resolve()`), so guests and the sample sent two per page view. | Once per workspace, owner and idea per page load. | `test_event_audit_e2e.py` (2) |
| `post_marked_posted` | Every tap counted, so tapping "I posted this" again on the same post was a second publication (week-1 and week-2 publishing counts). | `/today`: not counted again for a post already marked posted on this device (same item, channel, format and words). `/create`: not counted again for the same placement and words on the page. | `test_event_audit_e2e.py` (2b, 2c) |
| `this_week_*` (own Home) | Since Dec 4 the Move row has a link ("Review profile"), which had no event name, so it sent an event literally called `undefined`. The Post row's `from_move` was true whenever a ranked move existed, even when the button opened a setup post. | `this_week_move_opened` for the Move row. On the Post row `from_move` is true only when the button opens the ranked move. | `test_first_move_card_e2e.py` |
| `checkout_failed` | Sent only for an error reply. A checkout request that never answered left `checkout_started` looking like an abandoned checkout. | Every `checkout_started` ends in the Stripe redirect or one `checkout_failed`; `status: 0` means no answer. | `test_event_audit_e2e.py` (3) |
| `checkout_returned` | Read `?billing=` after `/analytics/config` answered. `account.js` removes it as soon as the account check answers, so whenever that came first the return was lost. | Read when `analytics.js` loads (before `account.js` runs), sent once. | `test_event_audit_e2e.py` (4) |
| `first_post_copied` (home demo) | Fired, and the page said "Sample caption copied", even when the clipboard refused. | Fires only when the clipboard took the caption; otherwise the page says we could not copy and to select the caption. | `test_event_audit_e2e.py` (5), `test_logged_out_demo_v2_e2e.py` |
| `demo_account_created` | Fired when the gate button was clicked, before any account existed, and for signed-in sellers who only went on to setup. | Renamed `demo_signup_clicked` (same properties). Sign-up is `signup_submitted`; the demo's link reaching a signed-in seller's setup is `signup_handoff_adopted {from: home_demo}`. In data sent before this change ships, `demo_account_created` is this click. | `test_event_audit_e2e.py` (5), `test_logged_out_demo_v2_e2e.py` |
| `reco_caption_copied` (sample preview dialog) | Fired before the copy finished and whether or not it worked; the button said "Caption copied!" either way. | Fires only on a real copy (clipboard or a `copy` command that reports success); otherwise the button says the copy did not work. | `test_event_audit_e2e.py` (6) |
| `reco_preview_downloaded` (PNG) | Fired on click; the PNG is drawn after its image loads, and a failed image meant no file. | Fires when the PNG is handed to the browser. | `test_event_audit_e2e.py` (6) |
| `digest_prompt_shown {surface: preview_dialog}` | Fired on a click of the dialog's digest link, so clicks were counted as views. | Fires when the dialog opens (the prompt is always in it); the link click is `cta_clicked {cta: preview_digest_link}`. | `test_event_audit_e2e.py` (6) |
| Server billing events | `checkout_completed`, `subscription_paid`, `payment_failed` and `subscription_canceled` had no `app`, so a funnel filtered on `app = 'muse-growth-studio'` dropped every payment. | They carry `app` (`posthog.APP`, checked against `analytics.js`). | `test_analytics.py` |

Versions: `analytics.js`, `muse-shell.js`, `today.js`, `creator.js`, `welcome.js`,
`demo-run.js` and `reco-actions.js` at `20261209-ea1` on every page that loads them, with the
test pins updated.

## Found and left as they are

| Event | What does not match | Why left, and the fix if wanted |
|---|---|---|
| `live_run_completed` | Fires after a `/create` live draft or scene even when the server answered from its cache (`X-Muse-Cache: hit`, run given back) or a saved fallback (`X-Muse-Fallback`, no run used). `/today`'s live plan and image never send it. | Needs headers plumbed out of `creator.js`'s `request()` and a new call on `/today`. The server's run ledger is the record of runs. Fix: a `served: live \| cached \| fallback` property and the same call on `/today`. |
| `directive_suggested_shown` | Sent at script start on every Home load, including a seller's own workspace, where its section is hidden (`data-sample-only`, since Nov 24). | Means "Home loaded with the steer form in the page", not a view. Fix: send on first visibility, or remove it. Sample Home only. |
| `plan_activated` | A browser observation: the page saw a non-trial plan within about a minute of a `?billing=success` return. It also fires for an account that already had a paid plan if that address is opened again. | By design; payments are the server events (`checkout_completed`, `subscription_paid`). |
| `idea_done` (Create pages) | Sent by every export: downloads, posting instructions, the campaign notes file, "I posted this". `idea_id` repeats the address's `?idea=` without checking it. | Duplicates `post_downloaded` and `post_marked_posted`; use those. Fix if kept: check `idea_id` against the sample ids. |

## Event dictionary

"Signed in" means a verified account; "guest" means signed out. Every browser event also
carries `app` and `page` (the path) and PostHog's own properties. Events marked *(fixed)*
changed in this branch.

### Results (`/progress`)

| Event | Fires when | Properties | Proves | Does not prove |
|---|---|---|---|---|
| `result_logged` *(fixed)* | A logged result was saved: to the account (signed in, server said OK) or to this device (guest or sample). Never fires on "Check later". | `page: progress`, `workspace: own \| sample`, `channel` (form id, 40 chars), `has_orders`, `counted: yes \| no \| unknown`, `saved_to: account \| device` | The seller reported a result, whether the goal count (or orders on the legacy form) was counted (`yes`, 0 included; `no`, left blank; `unknown`, "I don't know"), and where it is kept. | That the numbers are true, that the result belongs to a post (ids are kept by the server only for the owner's own posts), or that a device result ever reaches an account. |
| `result_updated` (Dec 24) | The server accepted a correction to a saved post or starter result. Replayed saves (`already_saved`), refused edits and failed requests emit neither save event. | Same fields as `result_logged`, account only. No IDs, titles or raw counts. | The creator revisited an answer. An explicit zero is counted. | A new post, a new customer or a second conversion. |

**Typed results (Dec 22; `CLAUDE_TYPED_RESULTS_DEC22.md`, `ANTIGRAVITY_TYPED_RESULTS_UI_DEC22.md`):**
- `has_orders` stays for backward compatibility, and `counted: yes | no | unknown` sits beside
  it (enum values only, never raw counts) so "0 counted" (`has_orders: false, counted: yes`),
  "not counted" (`has_orders: false, counted: no`), and "I don't know"
  (`has_orders: false, counted: unknown`) stay apart.
- "Check later" saves nothing and fires no event.

### Create (`/today`) and Custom post (`/create`)

| Event | Fires when | Properties | Proves | Does not prove |
|---|---|---|---|---|
| `post_started` *(fixed)* | `/today` opened its editor: once per workspace, owner and idea per load. Own workspace: every open, a recovered draft included. Sample: a fresh draft or an idea link only. Never on `/create` in a browser. | `idea_id` or null, `goal` (when no idea), `source: today` | Create was opened. | A new draft, any edit, or intent to post. |
| `post_copied` | The clipboard accepted the post text (`/today` copy buttons, `/create` "Copy caption", which also tries the `copy` command). | `page: today \| create`, `workspace`, `platform`, `from_move` | The text reached the clipboard. | That it was pasted or posted. |
| `post_downloaded` | A file was handed to the browser: the post image or six-second clip (`/today`, the caption is copied or saved alongside), a `/create` PNG, or `/today`'s caption `.txt` when the clipboard refused. | same as `post_copied` | A download was started. | That the file was saved (the person can cancel) or posted. |
| `post_shared` | The phone share sheet finished, was cancelled, or failed (`navigator.share` on `/today`). | `page: today`, `workspace`, `platform`, `format` (`image \| video \| text`), `from_move`, `outcome: shared \| cancelled \| failed`, `caption_copied` | Whether the share sheet resolved, was dismissed, or errored, and whether the caption reached the clipboard first. | That the post was published in the destination app (sharing never marks a post posted). |
| `post_marked_posted` *(fixed)* | "I posted this", once per post (see the fixes table). | same, plus `edited_share: none \| under_half \| over_half` (word overlap with the draft) | The seller says they posted it. | Publication (self-report), or the exact edit share: `over_half` includes exactly half. |
| `idea_done` | Any export or "I posted this" (see "Found and left"); also "Mark done" in My actions (`action_id` only). | `action_id`, `idea_id` | An export happened on that idea. | Anything `post_downloaded` / `post_marked_posted` don't already say. |
| `live_run_completed` | A `/create` live draft or scene came back (see "Found and left"). | `label`, `accounts` | A live request answered. | That a run was used or that the result was new. |

`from_move` on these events: a move handoff, the handoff id or an idea opened this post.
`platform` on `/create` is Instagram or Facebook only (its placements).

### Own Home: "This week's plan" card

| Event | Fires when | Properties | Proves | Does not prove |
|---|---|---|---|---|
| `this_week_changes_opened` | A link in the Changed row: see or check changes (digest), or add, analyze or view a competitor (Profile). | `from_move`: a ranked move was on the card | The seller acted on the Changed row. | Which of its links, or that a check or analysis ran. |
| `this_week_move_opened` *(new name)* | The Move row's "Review profile". | same | The seller opened Profile from the Move row. | That they read or changed anything. |
| `this_week_post_opened` *(fixed)* | The Post row's button. | `from_move`: true only when it opened the ranked move (false for a setup post); `from_campaign` (Dec 22): it opened the active campaign's next step | The seller opened a post to work on. | That they finished it. |
| `this_week_result_opened` | The Result row's link to Results. | `from_move`: a ranked move was on the card; `from_campaign` (Dec 22): the link logs a campaign's post, with its post and campaign ids | The seller opened the log form. | That a result was saved (`result_logged`). |

### Setup (`/welcome`)

| Event | Fires when | Properties | Proves | Does not prove |
|---|---|---|---|---|
| `setup_completed` *(fixed)* | Step 4 delivered the first posts, not on "Run again". Steps 2 to 4 exist only with `RESEARCH_RUN_LIVE` on, which is off in production (Dec 8 notes), so it does not fire there today. | `minutes: under_5 \| under_10 \| under_20 \| over_20 \| unknown`, from the first start on this device or the start saved with the research | First posts were delivered, and roughly how long setup took. | Completion of the step-1-only flow (no event; use `onboarding.completed_at`), or that the posts are any good (`setup_feedback`). |
| `setup_feedback` | The server saved an answer to "Is your profile right?" or "Would you post this as is?". | `profile_right`, `post_as_is` (fixed choices) | The seller's answers. | Publication. |
| `signup_handoff_adopted` | A signed-in seller without finished setup picked up a guest's note from this device (2-hour window). | `from: wizard \| home_demo \| home_starter \| unknown` | The guest's link or answers carried into an account on this device. | A new account (an existing one without setup also adopts). |
| `guest_preview_restored` *(Dec 22)* | Setup adopted a starter saved on the signed-out home: at once for the owner the note names, or after the seller's "Yes, it's mine". Once per starter: the note is removed when adopted. | `page: welcome`, `kind`, `bound: owner \| confirmed` | One verified, resumed starter for this owner on this device. | Anything on another device; visitors who turned analytics off are not counted, so totals are a floor. |

### Home demo, signed out (`demo-run.js`)

All carry only `page: home`, `step`, `kind`.

| Event | Fires when | `step` / `kind` | Proves | Does not prove |
|---|---|---|---|---|
| `demo_started` | A valid link was submitted, or the sample was opened. | `scan` / `auto`; `sample`, `sample_dossier` / `sample` | Interest in a reading. | That it finished. |
| `demo_completed` | The free scan answered, or the sample opened (sent with `demo_started`, so the sample's pair is instant). | `scan` / scanned kind; `sample` / `sample` | A reading was shown. | That it was right or read. |
| `first_post_copied` *(fixed)* | The clipboard took the sample caption. Every copy, not only the first. | `sample_post` / the format id (`feed_4x5`, ...) | A sample caption was copied. | Anything about the visitor's own business. |
| `demo_signup_clicked` *(renamed)* | "Save my starter" on the visitor's own preview (Dec 22; before, "Create free account to continue" or "Continue to setup") or the sample's "Create free account". | `preview_save` (was `step2_gate`), `sample_signup` / chosen or scanned kind, else `auto` | The visitor clicked toward sign-up. | An account (`signup_submitted`, `email_confirmed`). |
| `guest_preview_shown` *(Dec 22)* | The visitor's own preview first has an offer, once per scan or typed offer. Never for the sample. | Only `page: home`, `kind` (a business kind or `auto`), `research: on \| off \| unknown`, `source: scan \| typed`. Values outside these lists are dropped. | A real own preview was shown. | That it was read, edited or liked. |

### Sample Home: ranked ideas and the preview dialog (`reco-actions.js`)

| Event | Fires when | Properties | Proves | Does not prove |
|---|---|---|---|---|
| `reco_preview_open` | A ranked idea's preview opened. | `reco_id`, `rank`, `placement` | The preview was opened. | |
| `digest_prompt_shown` *(fixed)* | The digest prompt was put on screen: the preview dialog opened, Home's loop card was inserted, or `/digest`'s sign-up section was shown. | `surface: preview_dialog \| home_loop \| digest` | The prompt was rendered. | That it was seen (it may be below the fold). |
| `reco_caption_copied` *(fixed)* | The sample caption reached the clipboard. | `reco_id` | A copy. | |
| `reco_preview_downloaded` *(fixed for PNG)* | The PNG was handed to the browser, or the instructions `.txt` was. | `reco_id`, `format: png \| txt`, `placement` (PNG) | A download started. | That the file was kept. |
| `reco_placement_switched`, `reco_compare_toggled` | A placement button; the competitor compare toggle. | `reco_id`, `placement` / `shown` | UI use. | |
| `voice_feedback_submitted` | A thumb or a tone chip. | `rating`, `adjustment`, `reco_id` | A preference, kept on this device only. | That later drafts used it. |
| `directive_suggested_shown` | See "Found and left". | `surface: home_research` | Home loaded. | That the steer form was visible. |
| `directive_created` | The question parsed (no run). | `source: typed \| chip`, `focus` | A question was understood. | That the answer helped. |
| `directive_rejected` | The question did not parse, or the request failed. | `reason`: the server's message or the browser's network error text | A refusal or failure. | |
| `directive_move_opened` | A suggested move's link. | `focus` | A click. | |
| `directive_confirmed` | "Confirm focus". | `cost: free` | Saved on this device only. | Saved to the account. |
| `digest_subscribed` | The subscribe request was accepted (Home inline or `/digest`). | `surface`; on `/digest` also `frequency`, `topics`, `shops` | A pending subscription (double opt-in). | Confirmation (`digest_email_link {result: confirmed}`) or delivery. |
| `digest_email_link` | `/digest` opened from an email link. | `result: confirmed \| unsubscribed \| link-invalid` | The link was used. | |

### Account (`account.js`)

| Event | Fires when | Properties | Proves | Does not prove |
|---|---|---|---|---|
| `auth_dialog_opened` | The account dialog opened for any reason (a button, a gate, a sign-in prompt). | `mode` | The dialog was shown. | That the visitor asked for it. |
| `signup_submitted` | The server accepted a sign-up. | none | A sign-up request. | A new or confirmed account. |
| `signed_in` | Password sign-in; sign-up that returned a session; a Google return. | `provider` for Google returns (from the `?oauth=` value) | A session started on this device. | |
| `email_confirmed` | An email link signed the visitor in (not a password reset or Google), or the 6-digit code was accepted. | `method: code` for the code | The address was confirmed. | |
| `confirmation_resent`, `password_reset_requested` | The server accepted the request. | none | A request. | That an email went out: the answer is the same whether or not the address exists. |
| `oauth_started` | Before asking the server for the Google address. | `provider`, `mode` | An attempt (failures follow as `auth_failed`). | |
| `auth_failed` | The server refused or did not answer. | `mode`, `status` (0 = no answer), `attempt` (not for Google) | A failed attempt. | Form mistakes caught before sending (not counted). |
| `session_expired` | The session lapsed while the tab was open (at most once per 5 s). | none | | |
| `runs_exhausted` | A live action was refused for lack of runs. | `plan` | A gate was hit (once per attempt). | One per account. |
| `plan_activated` | See "Found and left". | `plan` | The page showed a paid plan. | Payment. |
| `plan_activation_slow` | A success return still showed the free plan after about a minute. | none | The webhook was slow or missing for this visit. | |

### Plans and checkout (`muse-shell.js`, `analytics.js`)

| Event | Fires when | Properties | Proves | Does not prove |
|---|---|---|---|---|
| `plans_viewed` | The plans dialog opened: a click (See plans, Get more runs, Gift), an automatic open (no runs left, 402) or `/?plans=1` (`from: link`, once; the parameter is removed). | `mode: plans \| gift`, `from` (links only), `accounts`, `signed_in` | Plans were shown. | That the visitor chose to look; automatic opens have no `from`. |
| `checkout_started` | A plan button, signed in and confirmed, before the checkout request. | `plan`, `interval` | Checkout intent. | A Stripe session or payment. |
| `checkout_failed` *(fixed)* | The checkout request failed. | `plan`, `interval`, `status` (0 = no answer) | That this start went nowhere. | |
| `checkout_returned` *(fixed)* | A page opened with `?billing=success` or `cancelled`. | `result` | A return address was opened. | Payment: anyone can open the address. |

### Named clicks (`cta_clicked`)

`cta_clicked {cta, page}` for any element with `data-track`: `hero_primary`, `hero_plans`,
`header_signup`, `nav_plans`, `nav_first_ad` (guest and sample nav), `plan_month`,
`plan_year`, `account_edit_setup`, `account_manage_subscription`, `today_first_ad`,
`create_first_ad`, `digest_subscribe` and, since this branch, `preview_digest_link`. It
records the click, not what followed.

### Server (`src/api/billing.py`, verified Stripe webhooks)

Sent once per recorded (non-duplicate) webhook event, by account id, with `$lib: muse-server`,
`plan`, `stripe_event` and, since this branch, `app`.

| Event | Stripe event | Proves | Does not prove |
|---|---|---|---|
| `checkout_completed` | Checkout session completed | A completed checkout was recorded. | Settled money (use `subscription_paid`). |
| `subscription_paid` | Invoice paid (`interval: month \| year`) | A paid invoice, renewals included. | The first payment (take each account's first) or that it was not refunded later (no refund event). |
| `payment_failed` | Invoice payment failed | A failed charge. | |
| `subscription_canceled` | Subscription canceled | The cancellation was recorded. | When paid access ends. |

## Open questions

1. **The app filter.**
   - Every browser event should carry `app` through `register`, and the server's billing
     events now do too.
   - Not yet checked: that the very first `$pageview` of each load has it. `register` is queued
     behind `init` in the loader stub, and PostHog's library defers that pageview by a tick,
     so it should, but this was not observed.
   - To check: one consented test visit in PostHog, as Codex's contract asks, before any
     funnel is read. Not done here (no production queries).
2. **Identity across devices.**
   - Joined: events after `identify` on that device, and server events (by account id).
   - Not joined:
     - a guest's events on one device and the same person's account on another;
     - a guest's results saved only on a device (now marked `saved_to: device`).
   - Not checked: whether PostHog attaches a device's pre-sign-in, personless events
     (`person_profiles: identified_only`) to the person after `identify`.
   - A sign-out in another tab is not seen by this page: later anonymous events on that
     device keep the previous account's id until a page where that seller was identified
     signs out.
3. **Cookieless visitors in Europe.** No `identify` and no device storage, so their browser
   events never join their account. The server's billing events still identify the account
   by id, so their payments cannot be tied to their visits. Within-day joins depend on
   PostHog's cookieless hash (project setting, mode 2, set Nov 28).
4. **Opt-out and Do Not Track.**
   - The browser respects both.
   - Server billing events do not: they do not know a device's switch. The privacy page
     says server billing events are recorded by account id "to run the service".
   - Nav to decide whether an account-level opt-out should also stop them.
5. **Staff and sample exclusion.**
   - Nothing marks Nav's or a tester's account as staff.
   - Only the activation events carry `workspace: sample | own`. Auth, plans, checkout,
     `cta_clicked` and autocapture don't, and the sample is also used signed in.
   - Suggested: a PostHog cohort of staff account ids, plus `workspace` as a super property.
     Neither is built here: no dashboards, and PostHog settings need Nav.
6. **`page` has two formats.**
   - The `page` super property is the path (`/today`). Activation events override it with
     `today`, `create`, `progress` or `home`. `idea_*` events use the path.
   - A filter on one format misses the other. `$pathname` is the reliable page.
7. **Setup completion in production.** `setup_completed` cannot fire while `RESEARCH_RUN_LIVE`
   is off. The step-1-only flow sends no completion event, so setup completion comes from
   the workspace (`onboarding.completed_at`), not PostHog, until the flag is on.
8. **Autocapture text.** `$autocapture` sends the clicked element's text, which can include
   business and competitor names (for example "Analyze Kiln Row Ceramics · 1 run"). It never
   sends typed text. Nav to decide whether element text should be masked.
9. **Duplicates that remain by design.** `idea_adjusted` always comes with `idea_accepted`.
   `demo_started` and `demo_completed` arrive together for the sample. `idea_done` repeats
   each export.

## Checks run

- `ruff check .`, `ruff format --check .` and the 8 Node contracts.
- `tests/test_event_audit_e2e.py` (new; two browser tests on local servers only).
- Every test that references the touched events or the bumped versions:
  - `test_analytics.py` and `test_creator_test_report.py`;
  - `test_first_move_card_e2e.py`, `test_one_editor_e2e.py`, `test_copy_events_e2e.py`;
  - `test_logged_out_demo_v2_e2e.py`, `test_plans_link_e2e.py`;
  - `test_legal_links_and_shell_e2e.py`, `test_editor_idea_handoff.py`;
  - `test_setup_loop_e2e.py`, `test_mobile_keyboard_e2e.py`;
  - the version-pin checks in the walkthrough, shell, ad-loop and copy tests;
  - `test_seller_copy_we.py`, `test_plain_server_errors.py`, `test_legal_accuracy.py` and
    `test_no_secrets_committed.py`.
- Mutations, one per fix. Each was reverted alone on a clean tree, its guard was run, and the
  file was restored with `git checkout`. A baseline run passed first. All 19 failed their
  guard, each at its own assertion:

  | # | Reverted | Guard failed because |
  |---|---|---|
  | 1 | Results ignores a refused save | no error shown; the refusal counted as saved |
  | 2 | Log link kept after the save | `post=post_1` still in the address |
  | 3 | `saved_to` never `account` | signed-in saves reported `device` |
  | 4 | `post_started` not deduplicated | two per guest `/today` load |
  | 5 | `/today` "I posted this" re-counts | two `post_marked_posted` for one post |
  | 6 | `/create` "I posted this" re-counts | two `post_marked_posted` for one post |
  | 7 | Demo copy counted when refused | `first_post_copied` with a refused clipboard |
  | 8 | Gate click named `demo_account_created` | no `demo_signup_clicked` |
  | 9 | No start reported as `under_5` | `minutes: under_5` |
  | 10 | Step 2's finish used as the start | `minutes: under_5` |
  | 11 | Describing does not start the clock | no start time saved |
  | 12 | Move row without a name | an unnamed event |
  | 13 | `from_move` true for a setup post | `from_move: true` |
  | 14 | No `checkout_failed` without an answer | no failure event |
  | 15 | `checkout_returned` read after config | the return was lost |
  | 16 | Preview copy counted when refused | `reco_caption_copied` |
  | 17 | PNG counted on click | `reco_preview_downloaded` with no file |
  | 18 | Dialog prompt not recorded on open | no `digest_prompt_shown` |
  | 19 | Server events without `app` | `app` missing |
