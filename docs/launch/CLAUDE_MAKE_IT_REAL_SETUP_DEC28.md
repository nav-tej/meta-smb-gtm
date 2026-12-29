# Make it real: the setup side (Claude subagent, finished by Antigravity, Dec 28)

Branch `claude/make-it-real-dec28` from `5418ad8`. Plan: `MAKE_IT_REAL_DEC28.md` (fixes 1, 2, 5,
6 and 11). The campaign-draft fixes (3, 4) run in parallel on `claude/real-drafts-dec28`; this
branch stays out of `src/services/campaigns.py` and `post_suggestions.for_draft`.

Claude started fix 1 before hitting its weekly usage limit (last edit Dec 28 at 14:09 PT).
Antigravity picked up the branch per `HANDOFF_DEC28.md`, finished fixes 1, 6, 11, 5 and 2, ran
the approved live Call 2 verification, and ran the mutation checks and browser audits.

## Dec 29 setup recovery

Branch `codex/setup-recovery-dec29` starts at `54e1435` on #88. Eight tracked files had
unpublished follow-ups in the Dec 28 setup worktree. I applied its diff in a separate
worktree and verified the two patches matched before making fixes. The original worktree
remains untouched. The Dec 28 checks below describe the earlier revision.

- The posts step now saves a reconciled offer back to older research when its title
  changes. Market, setup drafts and saved suggestions then use the same title. The
  original wording stays in `reading`. The prompt omits old setup summaries from
  alternative offers and takes a price only from an entry with the chosen name.
- `title_observed` separates a matched profile title from wording suggested during setup.
  Matching retains Unicode vowel marks. Test cases cover Gurmukhi and Devanagari names.
- A fresh voice read applies saved adjustments once before preserving individual field
  edits. Phrase checks match complete words and still honor punctuation-only rules.
- The recovered tests initially failed because two synthetic memory entries lacked
  `value`. I fixed those fixtures, a lint error and formatting. Added coverage includes
  a malformed older reading, independent voice edits and similarly spelled titles.

**Offline verification on Dec 29** passed 199 tests across the suites below. Ruff passed
both checks. Eight temporary mutations in memory all triggered the intended tests. They
covered offer persistence, cross-offer price fallback, old summaries, vowel marks, voice
adjustments, literal punctuation, word boundaries and observed-title provenance.

```bash
python -m pytest -q -p no:cacheprovider \
  tests/test_call2_answers.py tests/test_post_suggestions.py tests/test_voice_profile.py \
  tests/test_research_run_step_a.py tests/test_research_run_step_b.py \
  tests/test_research_run_review.py tests/test_research_quality_check.py \
  tests/test_token_cap_and_call_cache.py tests/test_no_secrets_committed.py tests/test_brand_tone.py
ruff check .
ruff format --check .
```

**Integration work remains.** Wire `title_observed` through Market and its UI, preserving
an unknown state for older documents. Recheck seller field ownership with the voice editor
and rerun the integrated gate. This follow-up made no hosted requests, model calls, UI
changes, flag changes or deployments.

## Dec 28 status

| Fix | What | State |
|---|---|---|
| 1 | Call 2 answers: smaller request, 8,192 cap, one cut retry (`CutRetry`, `MetaOutputCutError`) with openings only | done |
| 6 | The seller's own offer name (`reconcile_offer`), `reading`, one unified offer in Call 2 | done |
| 11 | Voice built from scanned text (`build_voice_from_entries`, seller edits win), voice guide in Call 2, humanizer & voice validator drops | done |
| 5 | A channel preset without a source kept as `guessed: true` (`source_url: null`) | done |
| live | `verify_call2.py --live`, one Call 2 per seller (Nav approved, $0.20 cap) | done ($0.09055 total; both sellers answered, 100% suggestions kept) |
| 2 | Setup finishes without first posts, "Try again" on Step 4, Home never shows the sample to a seller with a profile, Home never calls a seller's own site a sample | done (browser verified at 375 and 1440 px) |
| mut | `/Users/nav/muse-worktrees/.coordinator/mutations/make_it_real_setup_mutations.py` | done (14/14 caught; unmutated 113/113 passed) |

## Live Call 2 verification (Dec 28, approved cap $0.20)

Script: `/Users/nav/muse-worktrees/.coordinator/evals/two_sellers_dec28/verify_call2.py --worktree /Users/nav/muse-worktrees/make-it-real-dec28 --live`.
Replayed cached Step 1 scans and recorded Call 1 replies (zero crawls, zero Call 1 spend), then
ran one live Call 2 per seller. Detailed outputs stay outside the public repo in
`/Users/nav/muse-worktrees/.coordinator/evals/two_sellers_dec28/out/verify_call2_live/`.

| Seller | Cell | Attempts | Tokens (in / out, finish) | CutRetry used | Drafts | Kept suggestions | Live cost |
|---|---|---|---|---|---|---|---|
| Services seller | `linkedin.post.leads` | 1 | 1,891 / 5,552 (`stop`) | No | 3 | 5 / 5 (0 drops) | $0.02596 |
| Art shop seller | `instagram.feed.sales` | 2 | 1,881 / 8,192 (`length`), 1,803 / 5,923 (`stop`) | Yes | 3 | 3 / 3 (0 drops) | $0.06459 |
| **Total** | | | | | **6** | **8 / 8 (100%)** | **$0.09055** |

## Verification

- `ruff check .` and `ruff format --check .`: clean.
- Unit & API suites (`tests/test_call2_answers.py`, `tests/test_post_suggestions.py`, `tests/test_research_run_step_a.py`, `tests/test_research_run_step_b.py`, `tests/test_token_cap_and_call_cache.py`, `tests/test_voice_profile.py`, `tests/test_research_run_review.py`, `tests/test_research_quality_check.py`, `tests/test_no_secrets_committed.py`, `tests/test_brand_tone.py`, `tests/test_setup_smooth.py`): all passed.
- Playwright browser tests on `127.0.0.1` at 375 and 1440 px (`tests/test_setup_failure_recovery_e2e.py`, `tests/test_setup_demo_state_e2e.py`, `tests/test_research_run_step_c_e2e.py`, `tests/test_ad_loop_links.py`, `tests/test_typed_results_ui_e2e.py`, `tests/test_whole_loop_e2e.py`): all passed.
- Launch audits: `tests/launch_account_audit.py` 27/27 passed; `tests/launch_browser_audit.py` 20/20 passed.
- Node UI contracts: 8/8 passed.
- Mutations (`/Users/nav/muse-worktrees/.coordinator/mutations/make_it_real_setup_mutations.py`): 14/14 caught, files restored byte for byte, unmutated run 113/113 passed.

## Commands

```bash
cd /Users/nav/muse-worktrees/make-it-real-dec28
export DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= YOUTUBE_API_KEY= PYTHONDONTWRITEBYTECODE=1 NO_PROXY=127.0.0.1,localhost
/Users/nav/meta-smb-gtm/.venv/bin/ruff check . && /Users/nav/meta-smb-gtm/.venv/bin/ruff format --check .
/Users/nav/meta-smb-gtm/.venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_call2_answers.py tests/test_post_suggestions.py tests/test_research_run_step_a.py \
  tests/test_research_run_step_b.py tests/test_setup_failure_recovery_e2e.py \
  tests/test_setup_demo_state_e2e.py tests/test_research_run_step_c_e2e.py \
  tests/test_ad_loop_links.py tests/test_typed_results_ui_e2e.py tests/test_whole_loop_e2e.py
/Users/nav/meta-smb-gtm/.venv/bin/python /Users/nav/muse-worktrees/.coordinator/mutations/make_it_real_setup_mutations.py /Users/nav/muse-worktrees/make-it-real-dec28
/usr/bin/python3 tests/launch_account_audit.py
/usr/bin/python3 tests/launch_browser_audit.py
```
