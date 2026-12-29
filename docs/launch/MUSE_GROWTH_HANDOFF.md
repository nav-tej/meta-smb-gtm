# Muse growth handoff

## Resume here

**Dec 22, 2026, 14:03 PT · Codex · documentation and offline demo ready for review**

[Product recommendation](../product/MUSE_GROWTH_LOOP_DEC22.md) · [Claude brief](claude-muse-first-visit-dec22.md) · [Preview](../product/muse-growth-example.png) · [Interactive file](../product/muse-growth-example.html)

**Review before release.** On `84b43fb`, combined review `89baed1` and server `f659285`, all three synthetic
businesses got identical hook, caption and CTA on two drafts despite a structure change.
The first saved community URL could also become the buyer's link even with eligibility
`not_allowed`. This is an offline branch finding. It does not mean an ad was published.
See the [reproduction](#reproduce-the-proposed-post-behavior) and
[Claude brief](claude-muse-first-visit-dec22.md).

Nav wants a better first visit, a more useful second week and a channel strategy that improves
with each seller's feedback and sales or signups. Compare Monya and Explee and propose a distinct
assignment for Claude. Keep findings and progress in this repo so the work survives a session limit.

- This documentation branch is `codex/muse-growth-loop-dec22`, from `origin/claude/ux-gap-ad-loop-nov17` at `0761831`.
  Local worktree name is `muse-growth-loop-dec22`. Run `git worktree list`, `git status -sb`,
  `git log -4 --oneline` and `git diff` before resuming. Check whether the coordinator has merged
  a newer branch or assigned any of the proposals.
- This branch covers this note, links in [AGENTS.md](../../AGENTS.md) and [README](../../README.md),
  the product recommendation, interactive example, screenshot and proposed Claude brief.
  No application changes in this task. No assignments dispatched.
- Parallel work at integration notes `63d7d30` covers [saved posts](codex-campaign-posts-dec22.md)
  with Claude's review fixes at `b411368` and then `f659285`, Home at `6d9ac64`, reports at `5dd81c7`, and
  Antigravity's Create, campaign cards and mobile sharing in progress. Combined review
  `89baed1` is separate from the released app. [PR 61](https://github.com/nav-tej/meta-smb-gtm/pull/61) covers paid Meta.
  Preserve those scopes. Claude coordinates integration. See the [campaign contract](CAMPAIGN_CONTRACT_DEC09.md).
- **Next for the coordinator.** Run the second reproduction below on the combined campaign
  release candidate. Add regression tests for identical output and venue links if still open.
  Read the [product plan](../product/MUSE_GROWTH_LOOP_DEC22.md) and
  [ten-creator plan](CREATOR_TEST_KIT_DEC09.md). The proposed Claude task is the signed-out
  preview and verification handoff. It can proceed independently of server changes.

## Continue from another session

If this branch is not merged yet, `git fetch origin codex/muse-growth-loop-dec22` and
`git show FETCH_HEAD:docs/launch/MUSE_GROWTH_HANDOFF.md` retrieve the handoff without touching
working files. If it has merged, use the current integration copy. Keep the most recent
checkpoint first. Include the time, owner, branch and revision, file scope, decision, proof,
remaining blockers, next action and any running process. The owner should mark when they yield.
Use a new linked task log for a separate assignment. Keep pilot identities outside the repo.

## Checkpoints

- **14:03 PT, Dec 22 · Codex · ready for handoff.** This strategy pass is complete.
  No running processes or application file ownership. The full offline gate on the `0761831`
  codebase passed lint, format and **1,871 tests**, zero skipped, one Pillow warning from the
  oversized-image rejection fixture. This does not validate the parallel feature branches.
  On this Mac the command was
  `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= YOUTUBE_API_KEY= PYTHONDONTWRITEBYTECODE=1 BILLING_PGLITE_DIR=$HOME/muse-tools/pglite/node_modules/@electric-sql/pglite NO_PROXY=127.0.0.1,localhost make check PY=$HOME/meta-smb-gtm/.venv/bin`.
  Removed the test-only screenshot changes from the diff. Checked the demo and internal links.
  GitHub `main` was `025aa4f`, integration `63d7d30`. The saved-post examples still reproduce
  on `e82b84e` (server code identical to `f659285`). See the
  [parallel review and triage](https://github.com/nav-tej/meta-smb-gtm/blob/e82b84e9335c353fd47a01b12008479bce4dd01e/docs/launch/CODEX_REVIEW_CAMPAIGN_POSTS_DEC22.md).
  Follow-up revisions of the Home and report work are `5237a45` and `9d4c3f9`. Check them on
  integration. The [existing plan](PLAN_V2_DEC01.md) defers aggregate learning. The proposed
  first test uses only the seller's own evidence.

- **13:59 PT, Dec 22.** Re-ran the saved-post example on the server branch at `f659285`.
  It updates link recency and book titles. Both issues above still reproduced in all three
  examples. Re-ran the HTML checks after mobile spacing changes. All 24 combinations passed.
  Preview image is the 1440 px result. To repeat locally, open the HTML and try each of
  Unknown, No visits, Visits only and Converted for all three sellers at 375 and 1440 px.
  Check that a blank differs from zero, invalid numbers stop advice, preferences stay with
  their seller and Reset clears everything. The demo has no dependencies or network requests.

- **13:58 PT, Dec 22.** Added the standalone interactive demo and a README link. The first
  local Chromium check at 375 and 1440 pixels passed 3 examples × 4 scenarios, blank and
  invalid inputs, separate preferences, undo and reset with no external requests or overflow.
  Adjusted the mobile result buttons to two columns after inspection. The full suite generated
  unrelated screenshot diffs in its existing test folder. Restore only those test outputs
  before committing this branch.

- **13:52 PT, Dec 22.** Read the [product plan](../product/MUSE_GROWTH_LOOP_DEC22.md) with the
  newer assignments in AGENTS.md. Both offline checks below reran at `89baed1`. Week-two return
  **now passes** with no browser event thanks to `5dd81c7`. The structure, link, goal and missing
  count issues still reproduced. Superseded the initial reporting proposal with the
  [first-visit assignment](claude-muse-first-visit-dec22.md). Do not assign reporting twice.
  The separate review raised account switching and save preservation issues for the coordinator.
  At last check, the full baseline gate was still running.

- **13:29 PT, Dec 22.** Started `make check` with demo mode, blank model credentials,
  local PGlite and localhost enabled (session 14474). Ruff and format passed on 587 files.
  Pytest pending. For a fresh session without that process, check for a later result above
  before rerunning.

- **13:28 PT, Dec 22.** Added Claude's reporting brief and checked the new post service at
  `84b43fb` on its own branch with the three offline fixtures below. Same copy 3/3, blocked venue
  in the link 3/3. Alerted Nav. No change to the other worktree. The coordinator's saved
  `025aa4f` production check shows 404 for both setup research and lifecycle check-ins as expected
  when off. Running the project checks in the dedicated documentation worktree next.

- **13:26 PT, Dec 22.** Reproduced two failures using the offline check below. The seven campaign
  goals have six playbooks across four goals. An author requesting subscribers gets reader
  guidance in setup. The weekly report misses a synthetic saved follow-up and its linked result
  without a browser event. A result on a setup post passes. This tests compatibility with the
  pending posts format. It says nothing about real retention. The [creator scorecard](../../scripts/creator_test_report.py)
  has a broader engagement measure. Preserve it and add a stricter companion.
  Existing suites passed **99/99** with `python -m pytest -q tests/test_playbooks.py tests/test_campaigns.py tests/test_outcomes_server.py tests/test_cohort_report.py tests/test_creator_test_report.py` in the project venv with demo mode on and model key blank.
  Next write the product plan and Claude's isolated test cases. No processes left running.
- **Analytics check.** Read-only PostHog Trends, UTC Nov 22 through Dec 21, 2026. Total events
  `$pageview` and `auth_dialog_opened` filtered on `app = muse-growth-studio` and
  `$host = meta-smb-gtm.vercel.app`. The host-only control gave the same totals. Too few
  observations to estimate a funnel. Verify tracking with a known, consented journey. Counts
  and query input are in ignored `outputs/muse-growth/analytics-dec22.md` on the original machine.
  Repeat the query on another machine. Never commit customer records or private analytics exports.

- **13:23 PT, Dec 22.** Started the isolated docs worktree and indexed this note from AGENTS.md.
  GitHub `main` resolved to `025aa4f`. `git diff --stat 025aa4f..0761831` showed only docs.
  A read of the public home page matched `src/api/static/index.html` byte for byte with `cmp`.
  This checks the page only. Research and lifecycle email were off in the release record.
  No sign-in, live model, spend, messages, flags, database changes or release in this task.
  Read the Monya public demo and both Explee products. Found that Results accepts clicks and
  inquiries in the same box, has no signup count and saves blanks as zero. See
  [the form](../../src/api/static/progress.html) and [the model](../../src/models/outcome.py).
  No test process running yet.

## Reproduce the baseline offline

From the repo root on `0761831` with the project Python environment active. These are diagnostic
examples, not assertions that future code should keep the behavior. The synthetic documents use
only the fields the baseline report reads. See [the saved-post contract proposal](codex-campaign-posts-dec22.md)
for the complete shape. Re-run on the latest integration before fixing either issue.

```bash
DEMO_MODE=true META_MODEL_API_KEY= python - <<'PY'
from datetime import UTC, datetime
from typing import get_args

from scripts.cohort_report import useful_week2
from src.models.campaigns import CampaignGoal
from src.models.outcome import Outcome
from src.services.playbooks import find_cell, load_cells
from src.services.research_posts import resolve_playbook_cell

print("Goals without a playbook:", sorted(set(get_args(CampaignGoal)) -
                                         {c.goal for c in load_cells().values()}))
for kind, channel, goal in [
    ("books", "instagram", "subscribers"), ("books", "email", "subscribers"),
    ("services", "linkedin", "subscribers"), ("art", "pinterest", "sales"),
    ("services", "linkedin", "leads"), ("books", "email", "readers"),
]:
    setup = resolve_playbook_cell(creator_kind=kind, channel=channel, goal=goal)
    match = find_cell(channel, goal, kind)
    print(kind, channel, goal, "setup:", setup.id, "matched:", match.id if match else None)
print(Outcome(title="No counts supplied").model_dump(include={"reach", "clicks", "orders", "revenue"}))

def day(n):
    return datetime(2026, 12, n, tzinfo=UTC).isoformat()

initial = {"id": "first", "written_at": day(1), "posted": True, "posted_at": day(2)}
second = {"id": "cpost_0123456789abcdef", "campaign_id": "cmp_0123456789ab",
          "created_at": day(8), "status": "posted", "posted_at": day(9)}
doc = {"preferences": {"profile_meta": {"research": {"first_posts": [initial]}}},
       "campaigns": [{"id": second["campaign_id"]}], "campaign_posts": [second],
       "outcomes": [{"post_id": second["id"], "campaign_id": second["campaign_id"],
                     "created_at": day(10)}]}
now = datetime(2026, 12, 16, tzinfo=UTC)
print("Week 2, campaign follow-up with result, no browser event:", useful_week2(doc, now))
doc["outcomes"] = [{"post_id": initial["id"], "created_at": day(10)}]
print("Week 2, setup result control:", useful_week2(doc, now))
PY
```

## Reproduce the proposed post behavior

Use the project environment on `84b43fb`, `89baed1`, `f659285` or a successor, where
`tests/test_campaign_posts.py` exists. This calls the Python services directly and constructs
a synthetic outcome in memory. No account or browser involved. It does not test the UI or send
traffic. Verify against the currently reviewed revision before treating either gap as open.

```bash
DEMO_MODE=true META_MODEL_API_KEY= python - <<'PY'
from copy import deepcopy
from tests.test_campaign_posts import campaigns, fixture

for name in ("author", "art", "services"):
    doc = fixture(name)
    c = next(c for c in campaigns.campaigns(doc) if c.status == "active")
    first, a, _ = campaigns.create_post(doc, c.id, "request001")
    posted, _, _ = campaigns.update_post(first, c.id, a["id"], {"status": "posted"})
    posted.setdefault("outcomes", []).append({"campaign_id": c.id, "post_id": a["id"],
        "title": "Test", "orders": 1, "created_at": posted["campaign_posts"][-1]["posted_at"]})
    _, b, _ = campaigns.create_post(posted, c.id, "request002")
    print(name, a["structure_id"], b["structure_id"], "same copy:",
          all(a[k] == b[k] for k in ("hook", "caption", "cta")))
    variant = deepcopy(doc)
    target = next(v for v in variant["campaigns"] if v["id"] == c.id)
    target["destinations"] = [{"id": "dst_abcdef123456", "kind": "community",
        "url": "https://forum.test/rules", "eligibility": "not_allowed", "added_at": "2026-12-22"}]
    _, draft, _ = campaigns.create_post(variant, c.id, "request003")
    print(name, "with blocked venue:", draft["destination_url"])
PY
```

**Expected after a fix.** Changing structure should produce a useful difference in the words or
explicitly ask for the one missing fact. The new draft must not invent a price, quote, testimonial
or offer. A community, event or submission URL is a place to distribute. It never automatically
becomes the buyer's shop, signup or booking link. Check both the saved-post service and the
[Create fallback](../../src/api/static/today.js). Also cover unknown eligibility, no URL and a
previous post carrying an obsolete or unconfirmed URL.
