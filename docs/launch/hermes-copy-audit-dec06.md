# Hermes brief: an audit of the words sellers see (Dec 6)

Coordinator: Claude. **Documents only:** change no code, open no browser, make no network calls
beyond `git`. Branch `hermes/copy-audit-dec06` from `origin/claude/ux-gap-ad-loop-nov17`.

## Why

The product is a growth studio *powered by* Muse. Seller-facing copy says "we" or "your profile",
never "Muse". Customer copy has no em dashes and no developer words. Older pages and server
messages still break these rules in places. Claude, Codex and Antigravity will apply the fixes
from your list, so it has to be exact.

## What to read

Write down the commit you audited: `git rev-parse --short origin/claude/ux-gap-ad-loop-nov17`.

1. **Pages and their scripts:** `src/api/static/*.html` and `src/api/static/*.js`. Text a seller
   can see includes:
   - `textContent`, `innerHTML` and template strings;
   - button labels and `aria-label`, `placeholder`, `title` and `alt`;
   - `confirm` text.
2. **Server messages that reach a seller:** strings in `HTTPException(...)`, `detail=` and
   `user_message`, and module constants used for them, in `src/api/*.py` and
   `src/services/*.py`. Example: `src/services/usage_meter.py` lines 21 to 34.
3. **Emails:** the digest, confirmation and alert email text under `src/services/`.

**Skip:**
- code comments, log lines, tests and `docs/`;
- the sample artist's content in `data/samples/`.

**The legal pages** (`privacy.html`, `terms.html`, `refunds.html`): list findings, but mark them
"Nav approves wording" and suggest nothing that changes meaning.

**Useful searches** (run from the repo root, then read each hit in context):

```bash
grep -n "Muse" src/api/static/*.html src/api/static/*.js
grep -n "—" src/api/static/*.html src/api/static/*.js src/api/*.py src/services/*.py
grep -n "Muse\|404\|409\|endpoint\|JSON\|token\|sitemap\|robots" src/api/*.py src/services/*.py
```

Work one file at a time, and commit after every few files so a restart loses nothing.

## What to flag

| Rule | Flag | Keep |
|---|---|---|
| `muse` | "Muse" as the speaker or actor ("Muse reads…", "Live Muse is paused") | "Powered by Muse" in the footer, About and Privacy, and model credits beside a generated output |
| `dash` | an em dash (—), or an en dash used as one, in customer copy | `·` separators, number ranges |
| `dev` | words a non-marketer wouldn't use: API, endpoint, JSON, HTTP codes, token, crawl, sitemap, robots.txt, cache, payload, owner id, entry id, version, null/undefined, LLM, model, run ledger | "website", "page", "check", "your profile" |
| `id` | a raw id, address hash or internal value shown to a seller | |

## The output: `docs/launch/HERMES_COPY_AUDIT_DEC06.md`

1. **At the top:**
   - the commit you audited;
   - counts per rule;
   - the 10 most visible fixes, the ones on `/`, `/welcome`, `/today`, `/create` and `/profile`
     first.
2. **One table per file, with these columns:**
   - `line`;
   - `where it shows` (page and state, such as "/profile, own, after a failed save");
   - `current text` (exact, so it can be found if line numbers move);
   - `suggested text`;
   - `rule`;
   - `pinned by` (run `grep -rn "<a distinctive part of the text>" tests/` and list the test
     files, or "none");
   - `note`.
3. **Suggested text:**
   - says the same thing, in plain words;
   - uses "we" and no em dash;
   - is no longer than the original where possible;
   - never adds a claim, number or promise.
4. **Mark "in flight" in the note column** and suggest nothing for these, because Codex and
   Antigravity are changing them now:
   - `src/api/setup_steps.py`, `src/services/research_run.py`;
   - `reserve_public_work` in `src/services/usage_meter.py`;
   - `src/api/profile.py` lines 349 and 390;
   - `welcome.js`, `seller-memory.js`, `profile.js`.

## When done

1. Commit, then `git push -u origin hermes/copy-audit-dec06`.
2. Open a PR into `claude/ux-gap-ad-loop-nov17` with `gh pr create` if you can. If you can't, tell
   Nav the branch name and reply with `git log --oneline -1`.
3. Leave nothing uncommitted.
