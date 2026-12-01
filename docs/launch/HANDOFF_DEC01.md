# Handoff, Dec 1

- **Production:** `91541c8` (PR #7), auto-released Nov 30. Shipping rules: AGENTS.md, top.
- **Integration:** `claude/ux-gap-ad-loop-nov17`. Agents open PRs into it, never into `main`.
- **Today's direction (Nav):** align on the core value for a non-marketer, simplify setup, and
  build a memory profile from the seller's own content that drives posts, content and ads.
  - The evidence: `DESIGN_REVIEW_DEC01.md` (gstack design review: design C, AI slop C,
    goodwill 15/100 from the guest home to a first post).
  - The plan: `MEMORY_PROFILE_PLAN_DEC01.md`.

## Assignments, in order

| Agent | Now | Next |
|---|---|---|
| Antigravity | `antigravity-author-walkthrough-nov30.md` | `antigravity-setup-v2-dec01.md` (setup v2, Create from the profile) |
| Codex | `codex-memory-profile-dec01.md` (Phase A: extraction v2, profile API, recommendations) | `codex-monday-plan-email-nov30.md` |
| Hermes | push `hermes/architecture-notes-nov29`, then `hermes-reference-profiles-dec01.md` | |
| Claude | Phase C: home post-first, a profile card, the teaching loop hidden for own sellers, a DESIGN.md and type pass; merges and auto-releases | Phase A if Codex stays out |

## Paste-ready prompts

**Antigravity** (if the author walkthrough hasn't started, start it; then this one):

> Read AGENTS.md and docs/launch/HANDOFF_DEC01.md. Do docs/launch/antigravity-author-walkthrough-nov30.md on
> gemini/author-walkthrough-nov30, then docs/launch/antigravity-setup-v2-dec01.md on gemini/setup-v2-dec01, each
> from origin/claude/ux-gap-ad-loop-nov17 at its tip. Local browser tests only. Commit and push after each
> checkpoint, open a PR into claude/ux-gap-ad-loop-nov17 when each is done, leave nothing uncommitted, and
> tell Nav "done" with the PR link.

**Codex:**

> Read AGENTS.md and docs/launch/HANDOFF_DEC01.md, then do docs/launch/codex-memory-profile-dec01.md on a new
> branch codex/memory-profile-dec01 from origin/claude/ux-gap-ad-loop-nov17. No live Muse calls, no SQL, no env
> or Vercel changes. Push after each checkpoint, open a PR into claude/ux-gap-ad-loop-nov17 when done, leave
> nothing uncommitted, and tell Nav "done" with the PR link. Then do docs/launch/codex-monday-plan-email-nov30.md
> the same way.

**Hermes:**

> First push your branch hermes/architecture-notes-nov29 (git status, commit anything under docs/research/,
> git push -u origin hermes/architecture-notes-nov29). Then read docs/launch/hermes-reference-profiles-dec01.md
> on origin/claude/ux-gap-ad-loop-nov17 and write the two documents on a new branch
> hermes/reference-profiles-dec01. Ask Nav which independent author to use. Push and reply with
> git log --oneline -1.

## Nav's decisions (from `MEMORY_PROFILE_PLAN_DEC01.md`)

- **D1:** one paid Muse Spark summary call per new account ("who it's for", voice, what makes you
  different). Built behind `PROFILE_SUMMARY_LIVE=false` until Nav says yes.
- **D2:** setup goes to one required step.
- **D3:** nav becomes Home, Create, Results, Profile.
