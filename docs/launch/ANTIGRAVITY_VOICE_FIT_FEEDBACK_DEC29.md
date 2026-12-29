# Dec 29: Voice P1 Fit Scoring, Mechanical Rules, Edit Learning, and "Sounds like you?" on Create

Branch: `gemini/voice-fit-and-feedback-dec29` (built on `origin/gemini/voice-editor-dec28`, PR #87).
Scope: Remaining Voice P1 items from `GROWTH_MEMORY_PLAN_DEC28.md` (Voice):
- deterministic voice-fit scoring and mechanical rule engine;
- suggestion ranking combining voice fit and angle scores;
- repeated-edit rule learning (3+ identical word swaps across posted drafts, remembering declined rules);
- `"Sounds like you?"` one-tap feedback on Create drafts, saved as `voice` learnings with draft evidence.

## What changed

### Deterministic voice engine (`src/services/voice_fit.py`)
- `apply_mechanical_rules(text, voice_profile)`:
  - Replaces em dashes with commas outside quoted spans.
  - Applies mechanical seller rules (`"Say X, not Y"`, `"Use X instead of Y"`, `"Call them X, not Y"`, `"Replace Y with X"`, `"No exclamation marks"`, `"No emojis"`, `"No hashtags"`).
  - Re-checks cleaned text against `humanizer.BANNED_AI_WORDS`, `humanizer.INFLATED_CLAIMS`, `voice_profile.words_to_avoid`, `phrases_to_avoid`, emoji/hashtag settings, and ban rules (`"Never say X"`, `"Avoid X"`).
- `score_voice_fit(text, voice_profile)`: 0..1 deterministic score weighing violation cleanliness, `recurring_words` overlap, sentence length proximity to `avg_sentence_words`, formality alignment, emoji/hashtag settings, and `caption_length`.
- `rank_suggestions(suggestions, voice_profile, angle_scores=None)`: ranks candidate suggestions by `0.55 * voice_fit + 0.45 * angle_weight` (or pure `voice_fit` when no angle scores exist).
- `detect_repeated_edit_rules(posts, voice_profile)`: detects single-word swaps the seller made across 3+ distinct posted drafts (skipping saved and previously declined rules).
- `extract_posted_sample_lines(posts, voice_profile)`: extracts short seller-rewritten opening lines from posted drafts as voice example lines.

### Model & API (`src/models/voice.py`, `src/api/voice.py`)
- Additive fields on `VoiceProfile`: `declined_rules` (remembers declined rule suggestions) and `feedback_log` (recent draft feedback records).
- `GET /api/v1/voice/profile`: now includes `pending_rules` detected from posted drafts.
- `POST /api/v1/voice/feedback`: owner-bound, version-checked endpoint recording one-tap `"Sounds like you?"` feedback (`sounds_like_me`, `more_casual`, `more_formal`, `shorter`, `not_my_voice`), saving the draft id as evidence in `growth_memory.learnings` (`kind: "voice"`, server confidence `early`/`repeated`/`strong`), updating adjustments/sample lines, and returning any `pending_rules`.
- `POST /api/v1/voice/rules/decide`: owner-bound, version-checked endpoint to accept a proposed rule (tagged `field_sources.rules = "learned"`) or decline it (`declined_rules`) so we never ask again.

### Create UI (`src/api/static/voice-feedback.js`, `src/api/static/voice-feedback.css`, `src/api/static/today.html`)
- Standalone bar `#voiceFeedbackBar` (`"Sounds like you?"`) mounted in `today.html` with zero changes to `today.js` (no merge conflicts with PRs #89/#90/#92/#95) and **zero network requests on page load** (preserving the `/today` API-calls ceiling).
- Hidden in sample mode and when signed out; never sends starter-post words off-device; 44px touch targets at 375px; plain `"we"` copy with no em dashes.

## Verification

- `ruff check .` and `ruff format --check`: passed.
- Unit & API tests (`test_voice_fit_and_feedback.py`, `test_voice_profile.py`, `test_no_secrets_committed.py`, `test_seller_copy_we.py`): 18/18 passed.
- Playwright E2E at 375 and 1440 px (`test_voice_feedback_e2e.py`, `test_voice_editor_e2e.py`, `test_one_shell_e2e.py`, `test_starter_in_create_e2e.py`, `test_api_calls_per_page_e2e.py`): 15/15 passed (confirming zero extra API calls on `/today` load).
- Audits: `launch_account_audit.py` 27/27, `launch_browser_audit.py` 20/20.
- 8/8 Node UI contracts passed.
- Mutations (`/Users/nav/muse-worktrees/.coordinator/mutations/voice_fit_and_feedback_mutations.py`): 12/12 caught, byte-for-byte restored, unmutated re-verify 10/10 passed.
