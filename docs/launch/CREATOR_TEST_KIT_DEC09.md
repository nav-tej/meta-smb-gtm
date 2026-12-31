# Creator test kit (Dec 9)

Nav's kit for the 10-creator test in [plan v2](PLAN_V2_DEC01.md) ("The riskiest assumption"): 5
artists or craftsmen, 3 consultants, 2 authors. Measures come from that plan and
[Codex's assessment](CODEX_EFFICACY_GROWTH_DEC09.md).

- **Nav sends every message.** Agents never contact creators or send anything.
- **Nothing about a creator goes in this public repo.** Names, emails, answers and the sheet stay in
  a private folder outside every Git checkout, such as `~/private/muse-creator-test/`. Agents see
  C-labels only.
- **Days count per creator,** from the day they save their first posts (Day 0).

## 1. Go/no-go before the first invite

| # | Item | Who | How to verify |
|---|---|---|---|
| 1 | Production is healthy | Claude | `release_check.py --logs --cron on` passes. Note the commit in the sheet. |
| 2 | Setup research is on ([go-live](NAV_GO_LIVE.md) step 7) | Nav sets `RESEARCH_RUN_LIVE=true`; Claude redeploys | The ~$0.05 test on Nav's account: steps 2 to 4 finish, a reload makes no new call, `release_check.py --research on` passes. Anything wrong: flag off, no invites. |
| 3 | A new creator gets through | Nav (about $0.05 more, Nav's OK) | Signed out: sign up from the invite link with an address outside the Supabase team (its built-in mailer reaches only team addresses), confirm the email, then reach the first posts and answer both questions. |
| 4 | Their links get read | Nav | Try each kind your ten use (own site, Etsy, Instagram) in the signed-out home page's free scan. If one is refused, ask for another link or a short description. |
| 5 | Checkout works | Nav | Signed in, `/?plans=1` opens the plans and Starter reaches Stripe. Close without paying. |
| 6 | Check-in mode chosen | Nav, with Claude | The email steps below are done, or manual mode is noted in the sheet. |
| 7 | Private files and a scorecard dry run | Nav | The sheet and cohort file sit outside every Git checkout. A dry run with the row 3 address plus nine `cN@example.com` lines shows that row's setup minutes and answers. Note any "unavailable" line. |
| 8 | Ten have consented | Nav | 5, 3 and 2 by segment, each "I'm in" received before the link goes out. |

**Check-in mode: one for all ten, chosen before the first invite.**
- **Email:** every step under "Test emails" in [go-live](NAV_GO_LIVE.md):
  - `EMAIL_LINK_SECRET`, a verified Resend domain, `RESEND_API_KEY` and `EMAIL_POSTAL_ADDRESS`;
  - Nav's review of the `scripts/lifecycle_dry_run.py` previews and a check-in privacy sentence
    (the privacy page lacks one);
  - Nav's OK for `LIFECYCLE_EMAIL_ENABLED=true`, then Claude's
    `release_check.py --lifecycle on --cron on`.
- **Manual, if any of that is missing:** Nav sends the Day-3 and week-2 notes by hand (section 5)
  and records each answer in the sheet. This cohort's retention is then assisted.
- **In email mode,** a creator whose email doesn't arrive gets the manual note and is marked
  assisted.

Not blockers: the campaign-emails brief, the event audit and the creator-links round; note who
started before or after each ships.

## 2. Invite

Send each separately; never CC creators together.

> **Subject:** Would you try a small marketing helper for two weeks?
>
> Hi <first name>,
>
> We're building a small AI marketing helper for solo creators and would value your honest take.
>
> **What we'd ask:**
> - **Once, about 10 minutes:** create a free account, paste your website, check what we learned
>   about your work and get three first posts. Two short questions at the end.
> - **Three days later:** one short question by email.
> - **A week later:** your next post and a quick check-in, with an optional link to a paid plan. You
>   never have to buy anything.
>
> **What we keep:** your account email, what we read from your public pages, the posts and results
> you save, your answers, and which steps you use (you can turn that off in the page footer). We'll
> review what setup made for you to judge its quality. Our notes use a code, not your name, and
> stay private. We'd quote you or show your work only with your OK.
>
> **You can stop any time.** Reply "stop" and we won't write again. Ask, and we'll delete your
> account and notes within 30 days.
>
> **No promises.** It may not bring you more sales. We want to learn whether it helps.
>
> To try it, reply "I'm in". That means: *"I'm 18 or older. I agree to try this for two weeks,
> answer a few short questions and have how it went kept in private notes. I can stop any time."*
>
> Nav

**Consent line:** the quoted sentence; record the reply's date.

**After "I'm in":**

> Thanks! Here's the link: https://meta-smb-gtm.vercel.app/welcome. Please sign up with this email
> address so we can match your answers. If your link can't be read, choose "No website? Describe
> your business instead".

## 3. Private observation sheet

One row per creator. C-labels follow the cohort file's line order, which the scorecard uses.

| Column | Enter |
|---|---|
| C-label | C1 to C10 |
| Segment | art or craft, consultant, author |
| Consent | date of "I'm in" |
| Link type pasted | own site, shop page, marketplace, social, link-in-bio, or described |
| Setup start, finish | UTC times (saved setup) and minutes (scorecard `setup_minutes`; excludes sign-up) |
| First useful result | what (a fact, a buyer idea, a post) and when, or "none" |
| Owner answers | "Is this right about you?" and "Would you post this as-is?" |
| Rubric | 0 to 2 each: factual grounding, buyer and opportunity fit, channel and action fit, voice and visual fidelity, readiness and effort; total of 10 |
| Hard failures | what and where, or "none" |
| Edits | none, small or most rewritten; minutes if known |
| Published week 1 | yes, no or unknown; evidence ("I posted this", the Day-3 answer, a public link they shared) |
| Week-2 useful return | yes, no or unknown; what (another post, a saved edit or export, a logged result) |
| Checkout | click date; settled payment date, kept separate |
| Check-in mode | email or manual; Nav's assist minutes |
| Notes | what stopped them, their words, warm or cold contact |

**Scoring:** 2 is usable as supplied, 1 needs material edits, 0 fails. Hard failures: an invented
price, stock, testimonial or result; an unsupported claim; another seller's details; altered
artwork shown as unchanged; the wrong offer, person or channel in an action.
- Score from their saved setup (Supabase table view; look, don't edit) and their answers.
- A second scorer rates at least three cases alone, from a copy without names or links. Then
  reconcile.

## 4. Run sheet

**Before Day 0:** "I'm in", then add the address to the cohort file (its line is the C-label), then
send the link. Suggested: invite three first, one per segment, and check their Day 0 before
inviting the other seven.

**Day 0 (first posts saved)**
Run `scripts/research_quality_check.py` on the saved workspace before scoring the rubric or inviting more creators; keep its quoted output outside Git.
- **Check:** their scorecard row and saved setup. **Send:** nothing more.
- **Record:** link type, setup times, owner answers, first useful result, rubric, hard failures.
- **A hard failure:** pause invites and fix it (Claude gets the C-label, never the name), then
  continue.

**Any day:** one nudge at most for someone who doesn't start. After a "stop", send nothing more; in
email mode Claude also stops the product's emails (a hosted write, Nav's OK). Both stay in the ten.

**Day 3**
- **Email mode:** the product sends "Did you share your first post?" at the first daily run (16:00
  UTC) after 3 days. Check Resend shows it delivered. **Manual mode:** send the Day-3 note.
- **Record:** the answer and any reason, published week 1 with evidence, edits.

**Day 7**
- **Email mode:** the week-2 pack ("This week's plan", with the plans link) goes out the same way;
  check delivery. **Manual mode:** send the week-2 note.
- **Record:** the reply, any result they report, any checkout click.

**Day 14**
- **Check:** run the scorecard. Week 2 is days 7 to 14. Count a second "I posted this", a saved edit
  or reviewed export, or a logged result; a page view or email open doesn't count. **Send:**
  nothing.
- **Record:** week-2 useful return, with evidence.
- Check `campaign_posts_week1` and `campaign_posts_week2` for saved posts marked posted in each week. Ask separately how much the creator rewrote.

**Day 28 (from setup start)**
- **Check:** Stripe, for a settled, non-refunded payment per cohort account. A checkout click, trial
  or saved card isn't a payment.
- **Send:** "Thanks for trying it. One last question: what would make it worth using every week? If
  you want your account and our notes deleted, just say so."
- **Record:** payment, their answer, total assist minutes. After the last creator's Day 28, decide
  (section 6) and write a one-page failure summary with C-labels only.

**Running the scorecard** ([how it works](CODEX_CREATOR_TEST_REPORT_DEC08.md)): read only, from any
checkout with the script. Keys are typed, never saved.

```bash
export SUPABASE_URL='<project URL>' POSTHOG_PROJECT_ID=325503
read -rs SUPABASE_SECRET_KEY && export SUPABASE_SECRET_KEY
read -rs POSTHOG_PERSONAL_API_KEY && export POSTHOG_PERSONAL_API_KEY
/Users/nav/meta-smb-gtm/.venv/bin/python scripts/creator_test_report.py \
  --cohort "$HOME/private/muse-creator-test/cohort.txt" \
  --start <first invite date>T00:00:00Z --end "$(date -u +%Y-%m-%dT%H:00:00Z)" \
  --out "$HOME/private/muse-creator-test/report-$(date +%m%d-%H%M).csv"
```

- The cohort file holds exactly ten addresses, one per line, in C-label order.
- NOT YET is unknown, never a pass; fill gaps from replies. Without PostHog, edits and checkout
  stay unknown.
- If the lifecycle table is unavailable, take Day-3 answers from replies or a read-only query
  (Claude, with Nav's OK).

## 5. Manual check-ins (manual mode only)

**Day 3**

> **Subject:** Did you post it?
>
> Hi <first name>, one quick question: did you share your first post?
>
> Reply with one: posted as is / posted with small edits / rewrote most of it / not yet. If not
> yet, a few words on what got in the way would help, but aren't needed.
>
> Reply "stop" and we won't write again.
>
> Nav

**Week 2 (Day 7)**

> **Subject:** Your next post is ready
>
> Hi <first name>, your next post is waiting on your home page: https://meta-smb-gtm.vercel.app/
>
> One question: what happened after your first post? Nothing yet / likes or comments / a message or
> inquiry / a sale.
>
> After your 3 free runs, Starter is $12 a month for 20 runs:
> https://meta-smb-gtm.vercel.app/?plans=1. It's optional, and the test stays free.
>
> Reply "stop" and we won't write again.
>
> Nav

In the sheet: "posted as is" means no edits, "posted with small edits" under half, "rewrote most of
it" over half, and "not yet" skipped.

## 6. Decision rules

Score each bar once its window has closed for all ten. The denominator stays 10: anyone who stops
or never starts counts as not met. Unknown is not a pass; ask the creator first.

| Bar (plan v2) | Pass | Matures | Stricter companion (Codex), shown beside it |
|---|---|---|---|
| Setup in 10 minutes or less | 7 of 10 | Day 0 | Excludes sign-up; list the slowest and why |
| Published week 1, rewriting no more than half | 6 of 10 | Day 7 | Labelled self-report. The product's "over half" includes exactly half; use their answer. |
| Engaged in week 2 | 4 of 10 | Day 14 | Useful returns only (the Day 14 check) |
| Clicked checkout | 2 of 10 | Day 28 | Settled, non-refunded payments, counted separately |

- **Quality:** report how many cases reach 8 of 10 on the rubric with no hard failure and owner
  acceptance. Any hard failure stops new invites until fixed.
- **Manual mode** results are assisted; report them apart from email results.
- **All four pass:** run a second batch of ten makers on the same journey (Codex's experiment 2),
  tracking assist minutes. It's a learning gate, not proof of demand.
- **Any bar fails:** stop building new machinery. Read the answers and notes, find the dominant
  failure, fix it and retest.
- **A step wasn't delivered** (research or email broke): move the calendar; it isn't a product
  failure.

| Failure pattern | Next |
|---|---|
| Few finish setup in time | Cut friction before first value: link types, waits, where they stopped |
| "Not right about me", or low grounding or fit scores | Fix offer, buyer and source quality before more traffic |
| Posts accepted, few published | Fix photos, editing and the channel handoff; ask if they have an audience there |
| Published, few useful week-2 returns | Improve the next action and what week 2 delivers; separate undelivered emails from unwanted content |
| Use or clicks, little payment | Look at weekly value, the free and paid line, price and checkout errors separately |
| Published, no business result | Check reach, offer and distribution before more posts; never claim a sales lift |
