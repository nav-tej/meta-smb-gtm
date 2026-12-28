# Playbook changelog

## v2 (2026-12-27, Claude)

Every structure step gets a seller-facing ask (`asks`, one line per step, in the same order), in
Nav's wording (Dec 27, option A). Create shows them in brackets once the seller's saved facts run
out and lists them in the campaign guide. The steps, strategy, calls to action, limits and sources
are unchanged; the paid model and the lineage tag still read the steps.

**Why:** the bracket prompts were the steps themselves, written for our reviewers, not for
sellers: "[A belief in the field]", "[Preheader: the key message in the first 55 characters, not a
repeat of the subject]", "[What the seller sees instead, from their own work]".

**Rules** (`PlaybookStructure`): one ask per step, each 1 to 80 characters, starting with a
capital letter, with no brackets. The last ask is the call to action: it is listed in the guide
but never asked in brackets, since a draft carries its own call to action.

## v1 (2026-12-03, Claude)

Six curated cells (plan v2), written from public platform guidance with sources and a confidence
per source:
- Instagram feed and Pinterest pins, for artists and craftsmen selling;
- the email newsletter and Instagram feed, for authors finding readers;
- LinkedIn posts, for solo services finding leads;
- Google Business Profile posts, for local services.

**Caveats:**
- Several limits come from secondary sources (marked `secondary`).
- Caption-link behaviour on Instagram is marked `unverified` until confirmed on Instagram's help
  pages.
- Text changes need a reviewed PR; nothing learns automatically yet (plan v2 defers learned
  weights).
