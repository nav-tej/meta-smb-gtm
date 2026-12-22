# Setup research quality pre-check — Dec 22

`scripts/research_quality_check.py` reads saved workspace JSON. Repeat `--workspace file.json` for offline documents, or use `--cohort file` for the ten invited accounts. The operator mode reuses `creator_test_report.py`'s cohort validation, process-only credentials, account lookup, workspace reader and `outside_repo` guard. It reads workspace documents only. Neither mode writes to a workspace, calls a model, or queries analytics. `--out` must name a new directory outside every Git checkout; the script writes `research_quality.md` and `research_quality.csv` there with private permissions. The table and CSV include exact creator text, so keep them on Nav's Mac.

## Evidence and checks

The numeric and claim checks read post `hook`, `caption` and `cta`, plus audience name, buyer reason, suggested content and location. They accept matching prices, percentages, ratings and specified counts or claims only from non-dismissed observed or seller-confirmed memory entries. Inferred and uncertain entries, and entries from setup runs, feedback suggestions, samples and voice demo fixtures, are excluded. Seller-edited entries and seller answers from user input, onboarding questions and voice transcripts count if they are not in those excluded groups. Research prose itself is never evidence. Prices normalize `$45`, `45.00` and `USD 45`; counts match both number and noun, so `only 3 left` matches `3 left` while `12 orders` does not match `12 reviews`. Missing evidence yields `unknown`. The claim vocabulary is deliberately short: bestselling, award-winning, #1, guaranteed and proven. A flag identifies its field, exact matched text and reason.

The offer check resolves `offer_ref` against the saved `research.offer.title`, trimmed and case-insensitive. `offer_source_url` gets a soft flag if it is not an observed saved page. The link check compares an explicit post link with the seller's saved site hosts or exact saved campaign destinations. The channel check compares with saved access channels and `research.presets.main_channel.value`. The art/products image check compares `photo_url` with the original Step 1 photos selected by `research_posts._extract_step1_photos`, using validated `SellerMemoryEntry` models. Missing lists yield `unknown` where a comparison cannot be made. These are origin checks; they cannot determine whether an original image was altered after saving.

Soft flags cover a missing or unread audience source, audience names with at least 80% token overlap, an unverified similar business with a saved market completion date, and X copy over the existing 280-character editor limit. A similar business with no `market_completed_at` is `unknown`. No other channel limit is assumed. The Markdown and CSV always include a summary row for every creator, including `no flags` for a clean creator. The tool does not assign rubric scores or override owner answers.

## Second pass and fixture results

The second pass fixed direct path execution, offer title matching, preset channel location, seller-confirmed evidence, original photo selection, similar business verification, per-creator summaries, count normalization and the realistic model-built fixture. The fixture uses observed `services.1` and `offer.item.mug` entries with an image and price, access channels, a main-channel preset, a market completion date, verified cards and `VerifiedPostDraft` posts. Its memory title differs from the offer card title so a return to memory-based matching fails the clean test. Broken variants run on this fixture.

| Fixture | Hard | Soft | Unknown |
|---|---:|---:|---:|
| Realistic model-built workspace | 0 | 0 | 0 |
| Campaign services | 0 | 0 | 2 |
| Campaign author | 0 | 0 | 1 |
| Campaign art | 0 | 0 | 4 |
| Setup research call-1 | 0 | 0 | 8 |

The campaign fixtures lack saved profile evidence, so those comparisons remain unknown. The setup research fixture contains research output but no saved observed-page list or market completion date. No live data was read.

## Verification and mutations

`tests/test_research_quality_check.py`: **25 passed**. Running it with `tests/test_creator_test_report.py` in a temporary folder inside this worktree gave **75 passed, 2 failed**. The two existing creator-report tests require their temporary cohort and output files outside Git; the requested worktree-only write boundary makes that impossible. Excluding those two gave **75 passed, 2 deselected**. The temporary folder was removed after the run. `ruff check .` and `ruff format --check .` passed. The direct-path subprocess test checks `--help` and the in-repo output refusal; a successful write by path would require writing outside this worktree, so it was not run.

Mutations for Claude to run after commit:

| Mutation | Expected failing test |
|---|---|
| M1: drop the numbers check | `test_unsupported_claims` |
| M2: skip evidence lookup, flag supported numbers | `test_supported_price_normalized_and_inferred_price_ignored` |
| M3: accept any channel | `test_wrong_post_facts` (channel case) |
| M4: allow `--out` inside the repo | `test_refuses_output_inside_checkout` |
| M5: report missing evidence as a pass | `test_missing_evidence_is_unknown` |
| M6: compare `offer_ref` with memory entries again | `test_realistic_workspace_is_clean_and_counts_match_noun` |

No live operator query, model call, or output containing creator text was run here. The checker cannot judge testimonials, image alteration, source freshness, or whether a claim's context truly supports its wording; those require the human rubric review.
