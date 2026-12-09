# Antigravity: Create opens every channel setup writes for (Dec 8, round 4)

## Start only from

Your linear-scan work (`fe2ec7f`) is merged into integration. Start from the current tip only if
this prints `ready`:

```bash
git fetch origin && git merge-base --is-ancestor fe2ec7f origin/claude/ux-gap-ad-loop-nov17 && echo ready
```

Branch: `gemini/create-channels-dec08` from that tip. Open a PR into `claude/ux-gap-ad-loop-nov17`.

## Why

Setup drafts each seller's first three posts for a playbook cell's channel (`data/playbooks/`):

| Cell | Channel id | Format | Kinds |
|---|---|---|---|
| `email.newsletter.readers` | `email` | newsletter | books (the author's default) |
| `pinterest.pin.sales` | `pinterest` | pin | art, craft |
| `google_business.post.local` | `google_business` | post | services, craft |
| `linkedin.post.leads` | `linkedin` | post | services (the consultant's default) |
| `instagram.feed.*` | `instagram` | feed | art, craft, books |

**LinkedIn is done** (Claude, PR #35):
- Create has a LinkedIn button;
- the copied post carries the link;
- `#channelTip` has a LinkedIn line;
- `Channel` in `src/models/content_plan.py` accepts it;
- a new draft starts on the seller's first saved channel that Create offers.

**What's still broken.** "Edit in Create" on an `email`, `pinterest` or `google_business` post
opens it as an **Instagram** post:
- Copy adds Instagram's "through the link in my profile" line to a newsletter;
- the canvas is 4:5;
- the posting help is Instagram's.

So the reference author's first post, a newsletter, can't be finished where it opens.

## Do

1. **Create offers three more channels:**
   - Newsletter (id `email`);
   - Pinterest (`pinterest`);
   - Google Business Profile (`google_business`).
2. **A setup post or a move handoff on one of them opens there**, as LinkedIn does today
   (`Object.hasOwn(names, …)` in `today.js`).
3. **Eight buttons don't fit one row at 375 px.** You decide the control. A suggestion:
   - the seller's own channels first (saved `preferences.access.channels`, then the setup
     post's);
   - then the rest under one "More channels" choice.
   - **Keep:** 44 px targets, arrow-key movement, no page overflow at 375, and exactly one
     pressed channel.
4. **Per channel:**
   - **Copied text:**
     - **Newsletter:** the destination link in the text; never a "profile link" line.
     - **Pinterest:** the link belongs in the pin's destination field. Say so in the help line,
       and keep it out of the description unless the seller adds it.
     - **Google Business Profile:** the link goes in the post's button. The help line says so.
   - **Format:** Newsletter defaults to text; Pinterest needs an image or video (vertical);
     Google Business Profile defaults to image.
   - **Posting help:** one `#channelTip` line each, plain and true (no metrics, no best times).
5. **Server (`src/models/content_plan.py`, `src/services/content_plan.py`):**
   - **`Channel` accepts the three ids**, and plans are validated for them (Pinterest isn't
     text-only).
   - **The starter plan:** each channel gets a starter plan with its tip and a CTA that never says
     "profile link".
   - **`GUIDANCE`:** one official source per channel, opened and checked by you:
     - Pinterest's own business best-practices page;
     - Google's own Business Profile posts help page.
     - **Newsletter:** if no official page fits, let the starter plan carry no source for it
       rather than inventing one. Make `sources` tolerate a channel without an entry.
   - **The Muse prompt** lists the new channels' formats in one plain sentence, like LinkedIn's.
6. **Not changing:** the setup research run, the playbooks and what setup saves.

## Tests

- **Extend `tests/test_create_saved_channel_e2e.py` and `tests/test_today_destinations_e2e.py`,
  at 375 and 1440:**
  - each new channel's copied text and help;
  - a setup post on each opens there;
  - a saved channel starts there;
  - no overflow.
- **Unit tests** for the server (like `tests/test_create_linkedin.py`).
- **The setup loop test** (`tests/test_setup_loop_e2e.py`) already asserts that Create opens on the
  setup post's channel. Add a books case on `email` if the fixture allows.

## Mutations (each must fail a test, then revert)

1. **Newsletter copy** gets the profile-link line.
2. **A setup post on `pinterest`** opens on Instagram.
3. **The server rejects `google_business`.**
4. **The new channels sit in one row:** the 375 px overflow check fails.

## Rules

- Local server only (127.0.0.1). No SQL, env, Vercel or live Muse calls.
- Copy says "we", never "Muse", and has no em dashes.

**Your files this round (Claude hands them over):**
- `src/api/static/today.html`, `today.js` (bump past `20261208-li3` and update the pins in
  `tests/`), `today.css`;
- `src/models/content_plan.py`, `src/services/content_plan.py`;
- tests.

**Not yours:**
- Codex's files: `scripts/creator_test_report.py`, `scripts/release_check.py`, `src/api/*.py`
  messages, `lifecycle_email.py`, `research_run.py`, `usage_meter.py`, the SQL.
- Codex's stalled draft also edits two strings in `src/services/content_plan.py`. Keep your
  changes away from those two lines (the starter plan's "not a new Muse analysis" reason and
  the "Muse returned a channel" error).

## Report

`docs/launch/ANTIGRAVITY_CREATE_CHANNELS_DEC08.md`:
- screenshots at 375 and 1440 of the channel control and a newsletter post from setup;
- the source pages you checked;
- the full gate, both audits, the 8 Node contracts and the 4 mutations.

Commit and push after each part. Leave nothing uncommitted, then tell Nav "done" with the PR link.
