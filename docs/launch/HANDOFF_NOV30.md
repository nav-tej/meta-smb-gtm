# Handoff, Nov 30

- **Production:** `7d72c09` (released Nov 29 evening with Nav's "release 7d72c09").
  - Contents: account deletion, one shared header, the phone and keyboard pass, and the YouTube
    channel import (off without `YOUTUBE_API_KEY`).
  - Rollback is in AGENTS.md.
- **Integration:** `claude/ux-gap-ad-loop-nov17`. Agents branch from its tip and never push to it.
- **Don't release:** no pushes to `main` without Nav's explicit "release <sha>".

## Assignments

| Agent | Brief | Branch | Files |
|---|---|---|---|
| Codex | `docs/launch/codex-youtube-purge-nov30.md` | `codex/youtube-purge-nov30` | the new SQL, the purge job, one privacy sentence, NAV_GO_LIVE |
| Antigravity | `docs/launch/antigravity-claude-files-a11y-nov30.md` | `gemini/claude-files-a11y-nov30` | seller-memory dialogs and CSS, `portal-journey.css`, `reco-actions.css` |
| Hermes | push its notes (below) | `hermes/architecture-notes-nov29` | `docs/research/` only |
| Claude | "What do you make?" setup, then pass 19b (simpler own home) | `claude/ux-gap-ad-loop-nov17` | `welcome.*`, `index.html`, onboarding |

## Paste-ready prompts

**Codex:**

> Read AGENTS.md and docs/launch/HANDOFF_NOV30.md, then do docs/launch/codex-youtube-purge-nov30.md
> on a new branch codex/youtube-purge-nov30 from origin/claude/ux-gap-ad-loop-nov17. No hosted
> calls, no SQL applied, no env or Vercel changes. Push your branch after each checkpoint and tell
> Nav "done" with the final SHA.

**Antigravity:**

> Read AGENTS.md and docs/launch/HANDOFF_NOV30.md, then do
> docs/launch/antigravity-claude-files-a11y-nov30.md on a new branch gemini/claude-files-a11y-nov30
> from origin/claude/ux-gap-ad-loop-nov17. Edit only the files that brief hands you. Local browser
> tests only. Push your branch after each checkpoint and tell Nav "done" with the final SHA.

**Hermes:**

> Your branch hermes/architecture-notes-nov29 was never pushed to GitHub. In the folder where you
> wrote the four notes, run `git status` and `git log --oneline -5`, commit anything under
> docs/research/ that is not committed, then `git push -u origin hermes/architecture-notes-nov29`.
> Reply with the output of `git log --oneline -1` and `git ls-remote origin hermes/architecture-notes-nov29`.
> Change nothing else and start no new work.
>
> If you can't push (no GitHub access on that machine), say so and paste the four files' paths
> and line counts; Claude will arrange a transfer.

## Claude's queue

1. **"What do you make?"** Setup step 1 offers four kinds:
   - Art and handmade;
   - Books and writing;
   - Services and expertise;
   - A mix.

   Each kind sets `business_type` and a new `creator_kind`, and the wording follows it.
2. **Pass 19b:** a simpler own home.
   - Includes the `index.html` items from Antigravity's Nov 29 section 2: the `#jrSteerInput`
     label, 44 px steer button, `p.eyebrow` contrast and `.sample-format-*` text size.
   - Plus `.wk-hint` in `welcome.css`.
3. **Merge** Codex's and Antigravity's branches when they report, with full checks and
   mutations, then ask Nav for the release.

## Nav's steps, unchanged

- **YouTube:** create a restricted YouTube Data API key and review the YouTube legal sentences.
  Setting the key waits for Codex's purge job and its SQL.
- **Hosted setup (`NAV_GO_LIVE.md`):**
  - abuse controls SQL;
  - digest send lease SQL;
  - `CRON_SECRET`;
  - Resend and a postal address.
- **Accounts and services:**
  - Semgrep onboarding;
  - Hermes's GitHub access.
- **Vercel:** check Hobby's commercial-use rules before the Dec 21 downgrade.
