# Handoff, Dec 1

> **Read `PLAN_V2_DEC01.md` first** (reconciled after Gemini's critique). It sets the order now: Step 0 production safety (Nav), `DESIGN.md`, the profile insight-first (your context and your competitive picture, curated, then the post), the Monday email with the post inline, playbook v1 about 6 cells, and the 10-creator test. Network, auto-research, BYOK and kinds expansion are on hold.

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

**Auto-research setup (Nav: fastest, most secure, scalable; weekly):**
- **Engine:** in the app as a cron route, `/api/v1/research/run`. Codex builds it: `codex-auto-research-engine-dec01.md`, after the profile and playbook v1.
- **Researcher:** a scheduled Claude Code routine with only a read-only packet token, opening PRs (`research-agent-routine.md`).
- **Turning it on:** offline-only first, kill switch off.

**Auto-research (Nav, Dec 1):** `AUTO_RESEARCH_DEC01.md`. The loop: observe → hypothesise → candidates → offline evals (checks, judge, log replay) → guarded online tests → decide → release. Every output is self-checked before a seller sees it; there's an experiment registry and a kill switch; text changes still need a human.

**Network effects (Nav, Dec 1):** `CONTEXT_NETWORK_DEC01.md`. Global, segment and local context, versioned like code. Releases are canaried and roll back; local copies rebase on new releases while keeping the seller's overrides; usage flows up as cohort-gated aggregates; competitive research is shared; benchmarks come from N similar sellers.

**Shared playbook (Nav, Dec 1):** `PLAYBOOK_LEARNING_DEC01.md`. It holds channel × goal × kind strategy, calls to action, length and structures. Curated text changes by PR; only the weights learn from aggregate, text-free outcomes. Hermes researches v1, Claude builds the loader, Codex the outcomes, Antigravity "why this post".

**Platform (Nav, Dec 1):** `PLATFORM_DIRECTION_DEC01.md`. It's a growth studio powered by Muse; seller-facing copy says "we", not "Muse"; BYOK model swap later; a business kinds registry for artists, authors, craftsmen and services companies.

**Value loop (after the profile phases):** `VALUE_LOOP_DEC01.md` (one weekly pack, where to share it, where to spend).

**Style chosen (Nav, Dec 1): C, "Clear"** (see `DESIGN_DIRECTION_DEC01.md`).

**Design direction:** `DESIGN_DIRECTION_DEC01.md` (borrow principles from real design systems, never a brand's look; a DESIGN.md comes first, then the home, setup v2 and the guest story).

## If Claude is out of usage

- **Agents:** keep working from these briefs. Open a PR into `claude/ux-gap-ad-loop-nov17` when done
  and leave nothing uncommitted. Merges and releases wait for Claude.
- **Phase A is the dependency** for setup v2. If Codex has not started it when Antigravity finishes
  the author walkthrough, Antigravity does `codex-memory-profile-dec01.md` first (on
  `gemini/memory-profile-dec01`), then setup v2.

## Paste-ready prompts

**Antigravity, build plan v2 (Codex is out; this supersedes the earlier Antigravity prompts):**

> Read AGENTS.md, docs/launch/PLAN_V2_DEC01.md and docs/launch/antigravity-plan-v2-build-dec01.md on
> origin/claude/ux-gap-ad-loop-nov17, then build its four steps in order (DESIGN.md and tokens; the profile and
> interview backend; setup v2 as the insight-first AI interview; the spend guardrails UI), each on its own
> branch from the integration tip and its own PR into claude/ux-gap-ad-loop-nov17. No live model calls, no SQL
> applied, no env or Vercel changes. Commit and push after each checkpoint, leave nothing uncommitted, and tell
> Nav "done" with each PR link.

**Gemini (plan critique, outside voice; any free Gemini/Antigravity session):**

> Read docs/launch/gemini-plan-critique-dec01.md on origin/claude/ux-gap-ad-loop-nov17 and do it: critique the
> Dec 1 plan as a founder, a designer and an engineer. Change no code. Write docs/launch/GEMINI_PLAN_CRITIQUE_DEC01.md
> on a new branch gemini/plan-critique-dec01, open a PR into claude/ux-gap-ad-loop-nov17, and tell Nav "done"
> with the PR link.

**Claude, when back:** reconcile Gemini's critique, then run gstack `/autoplan` (CEO, design, eng)
on the reconciled plan, and update the plan docs.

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

## Nav's decisions (answered Dec 1)

- **D1: yes, one paid Muse Spark summary call per account.** Claude turns `PROFILE_SUMMARY_LIVE`
  on after Phase A ships and passes its checks.
- **D2: one link step, plus a pre-filled "fill in the gaps" step** when the pages are sparse
  (confirm, adjust or add). Everything is editable later in Profile, and the profile adapts over
  time.
- **D3: Home, Create, Results, Profile, after setup v2 lands.**
