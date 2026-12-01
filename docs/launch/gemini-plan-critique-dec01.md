# Gemini brief: critique the Dec 1 plan (outside voice)

Nav asked for an outside critique of Claude's Dec 1 plan. You are a reviewer, not a builder: change
no code.

## Read, in this order

1. `docs/launch/DESIGN_REVIEW_DEC01.md`: the evidence (gstack design review).
2. `docs/launch/MEMORY_PROFILE_PLAN_DEC01.md`: one link in, a profile out.
3. `docs/launch/DESIGN_DIRECTION_DEC01.md`: style C, "Clear", was chosen.
4. `docs/launch/VALUE_LOOP_DEC01.md`: the weekly pack, distribution, budget.
5. `docs/launch/PLATFORM_DIRECTION_DEC01.md`: a growth studio powered by Muse, BYOK, the kinds
   registry, inferred goals.
6. `docs/launch/PLAYBOOK_LEARNING_DEC01.md`: the shared playbook.
7. `docs/launch/CONTEXT_NETWORK_DEC01.md`: versioned context and network effects.
8. `docs/launch/AUTO_RESEARCH_DEC01.md`: the self-improving loop and its chosen setup.
9. `docs/launch/HANDOFF_DEC01.md` and AGENTS.md (shipping rules, product rules).

**The target user:** a solo creator who is not a marketer: an artist, an author, a craftsman, a
consultant or services firm, or a content creator. They come for distribution, competitive
research and channel insights.

## Review it three ways

**1. Founder / CEO review:**
- Is the wedge right for the first 100 paying sellers?
- What would you cut, or do first, to reach a seller's first result fastest?
- Where is the plan over-built for today's usage?
  - Network effects, auto-research and BYOK before there are users: what is premature, and what
    must exist from day one so we don't regret it later (for example, version tags on outputs)?
- What would make a seller pay and stay? What would make them churn in week 2?
- Name the riskiest assumption and the cheapest way to test it this week.

**2. Design review:**
- Does the one-link setup with "Here's what we learned", the gaps step and the inferred goal
  really work for a non-marketer on a phone?
- Count the taps to the first post.
- Does style C fit artists and authors whose work is visual?
- What's missing: empty, slow and error states, trust cues, the first-week emails?

**3. Engineering, privacy and risk review:**
- **Sequencing and dependencies:** is the order (profile → playbook → outcomes → engine → research
  routine) right?
- **Privacy:** the cohort minimum, aggregate learning, competitors in the same niche, and
  disclosure.
- **Security:** the research routine's least privilege, prompt injection, BYOK key storage.
- **Cost:** paid calls per sign-up (D1), the routine's runs, crawl load.
- **Failure modes:** what breaks first at 10×, and at 100× usage?

## Output

Write `docs/launch/GEMINI_PLAN_CRITIQUE_DEC01.md` on a new branch `gemini/plan-critique-dec01` from
`origin/claude/ux-gap-ad-loop-nov17`:
- **The top 5 changes you'd make**, ranked, each with why and the smallest version of the fix;
- **Agree / disagree** per plan doc, one line each;
- **The riskiest assumption**, and a one-week test for it;
- **What to cut or defer**, and what to pull earlier.

Be direct; disagreement is the point. Cite the doc and section for each point. Don't edit the plan
docs; Claude reconciles them. Open a PR into `claude/ux-gap-ad-loop-nov17` and tell Nav "done" with
the PR link.
