# Brief (Codex): the campaign's next post, a proposal for Nav (Dec 22)

Coordinator: Claude. Nav asked on Dec 22 to keep Antigravity and Codex working.

**Why:** week 2 of the 10-creator test depends on the next useful post for the same campaign
(see "Retention" in [CODEX_EFFICACY_GROWTH_DEC09.md](CODEX_EFFICACY_GROWTH_DEC09.md)).
- When a campaign's setup drafts are all posted, or it has none, its next action is "Write the
  next post" (`next_post` or `prepare_draft` in `campaigns.view`). That opens
  `/today?from=campaign&campaign=<id>`.
- Nav has to decide whether that post may use a paid run.

This is a written proposal, not code.

- **Branch:** `codex/campaign-next-post-dec22`, already checked out in your worktree.
- **One PR** with only the new document. If `git commit` fails in your sandbox, leave it
  uncommitted. Claude commits it.

## Write `docs/launch/CAMPAIGN_NEXT_POST_DEC22.md`

1. **What happens today**, traced in the code with file:line references:
   - what Create fills in from a campaign: channel, offer, audience, photo, link;
   - what the free starter plan writes, and what a live draft costs in runs;
   - whether a post written in Create is saved anywhere the campaign can see;
   - whether the campaign's next action moves on after that post is copied or marked posted, and
     whether a result logged for it joins the campaign.

   Say plainly where the loop breaks.
2. **At most three options.** For each, give:
   - what the seller sees and does;
   - the cost per post, from the code's own pricing (`src/clients/meta.py` reservations, runs,
     the setup pool). Label every number as an estimate from code constants, never measured;
   - the budget and abuse guards that already apply, and what would be missing;
   - the changes to [CAMPAIGN_CONTRACT_DEC09.md](CAMPAIGN_CONTRACT_DEC09.md): the records, the
     next-action table and the routes;
   - the tests and mutations that would prove it;
   - a rough size, in files and tests.

   Include one option with no model call at all, built from the saved research and the playbook
   cell.
3. **A recommendation** with its reason, and what evidence from the creator test would change it.
4. **Unknowns**, and anything that needs Nav: paid calls, wording, plan limits.

## Rules

- **No code changes.** Read the code. Write only the new document, inside your worktree.
- **No network** and no paid calls. Never read `.env` files.
- **The document is public** (the repo is public), so use fixture names, never real people.
- **Copy rules:** plain words, "we" instead of "Muse" in anything seller-facing, no em dashes, no
  invented numbers.

## Report

The document is the report. Your final answer gives:
- the recommendation;
- the place the loop breaks today;
- the single most important unknown.
