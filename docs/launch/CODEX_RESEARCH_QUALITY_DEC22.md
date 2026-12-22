# Setup research quality pre-check — Dec 22

`scripts/research_quality_check.py` reads saved workspace JSON. Repeat `--workspace file.json` for offline documents, or use `--cohort file` for the ten invited accounts. The operator mode reuses `creator_test_report.py`'s cohort validation, process-only credentials, account lookup, workspace reader and `outside_repo` guard. It reads workspace documents only. Neither mode writes to a workspace, calls a model, or queries analytics. `--out` must name a new directory outside every Git checkout; the script writes `research_quality.md` and `research_quality.csv` there with private permissions. The table and CSV include exact creator text, so keep them on Nav's Mac.

## Evidence and checks

The numeric and claim checks read post `hook`, `caption` and `cta`, plus audience name, buyer reason, suggested content and location. They accept matching prices, percentages, ratings and specified counts or claims only from saved seller answers or observed profile entries with a source URL. Inferred entries and the model's research prose are excluded. Prices normalize `$45`, `45.00` and `USD 45`; missing evidence yields `unknown`. The claim vocabulary is deliberately short: bestselling, award-winning, #1, guaranteed and proven. A flag identifies its field, exact matched text and reason.

The offer check resolves `offer_ref` against saved offer entries. The link check compares an explicit post link with the seller's saved site hosts or exact saved campaign destinations. The channel check compares with saved access channels and setup's main channel. The art/products image check compares `photo_url` with saved scan images or seller-added images. Missing lists yield `unknown` where a comparison cannot be made. These are origin checks; they cannot determine whether an original image was altered after saving.

Soft flags cover a missing or unread audience source, audience names with at least 80% token overlap, a similar business without a check date or explicit unknown status, and X copy over the existing 280-character editor limit. No other channel limit is assumed. The tool does not assign rubric scores or override owner answers.

## Fixture results

| Fixture | Hard | Soft | Unknown |
|---|---:|---:|---:|
| Campaign services | 0 | 0 | 5 |
| Campaign author | 0 | 0 | 4 |
| Campaign art | 0 | 0 | 7 |
| Setup research call-1 | 0 | 5 | 3 |

The campaign fixtures lack saved profile evidence, so offer and claim comparisons remain unknown. The setup research fixture contains research output but no saved observed-page list, so its audience sources remain unknown and its unchecked similar businesses receive soft flags. No live data was read.

## Verification and mutations

`tests/test_research_quality_check.py` covers clean and broken synthetic copies, price normalization, inferred evidence exclusion, saved destinations and images, missing evidence, duplicate audiences, X length, rendering and output refusal. Together with `tests/test_creator_test_report.py`: **71 passed**. Repository lint and format checks passed (`ruff check .`; `ruff format --check .`).

Mutations for Claude to run after commit:

| Mutation | Expected failing test |
|---|---|
| M1: drop the numbers check | `test_unsupported_claims` |
| M2: skip evidence lookup, flag supported numbers | `test_supported_price_normalized_and_inferred_price_ignored` |
| M3: accept any channel | `test_wrong_post_facts` (channel case) |
| M4: allow `--out` inside the repo | `test_refuses_output_inside_checkout` |
| M5: report missing evidence as a pass | `test_missing_evidence_is_unknown` |

No live operator query, model call, or output containing creator text was run here. The checker cannot judge testimonials, image alteration, source freshness, or whether a claim's context truly supports its wording; those require the human rubric review.
