# Campaign posts in the creator test, Dec 22

## What changed

- `scripts/cohort_report.py:89` counts a campaign publication on either side of the week 2 boundary. A return still requires an earlier publication before week 2 and another in week 2, or a result logged in week 2 that names a saved post. The lookup at line 98 includes campaign posts and excludes skips. The first-post column still measures setup posts.
- `scripts/creator_test_report.py:55` adds `campaign_posts_week1` and `campaign_posts_week2` to the CSV. Lines 87, 171, 217 and 230 count only status `posted` with a usable `posted_at` and use that evidence for publication and engagement. The four targets and edit evidence stay the same. A zero counts saved marks in the observed interval. Without evidence the original measures stay `NOT YET`.
- Both reports start at the earliest setup delivery, including retained drafts. Week 1 covers days [0, 7) and week 2 covers [7, 14). The scorecard intersects each week with the requested range. A missing anchor or a week outside that range leaves its count unknown. The Day 14 check in `docs/launch/CREATOR_TEST_KIT_DEC09.md:141` explains the columns.
- `scripts/research_quality_check.py:121`, `:146` and `:347` check each campaign post against its campaign's offer, channel and saved destinations. We compare cleaned addresses from the campaign, audience, shop and earlier posted drafts. We start with `campaigns.own_photos` excluding campaign posts, then include earlier photos in stored order so a photo cannot validate itself. Seller links and missing playbooks are informational. We leave seller-edited words unscored. A missing campaign gives an unknown. A channel change after drafting can explain a difference from the current record.
- `src/services/weekly_plan_email.py:77` looks up the selected post in the campaign as well as setup. Both renders already had the action and URL, but they omitted the campaign draft's words and the posted hook. Both cases in `tests/test_weekly_plan_email.py:399` failed before the fix and passed after it. No email was sent.

## Playbook coverage

We ran `campaigns.create_post` for all 56 combinations using synthetic data. Six pairs have a cell and 50 return `none`. The table shows the format and seller kinds for each cell in `data/playbooks/`. A cell ID is `channel.format.goal`. For a different seller kind the match is `other_kind`. A different goal never qualifies.

The channel and goal lists come from `src/models/content_plan.py:10`, `src/models/campaigns.py:17` and `src/services/campaigns.py:50`. The selection runs at `src/services/campaigns.py:611`.

| Channel | sales | leads | audience | readers | subscribers | sponsors | local |
|---|---|---|---|---|---|---|---|
| instagram | feed (art, craft) | none | none | feed (books) | none | none | none |
| facebook | none | none | none | none | none | none | none |
| x | none | none | none | none | none | none | none |
| tiktok | none | none | none | none | none | none | none |
| linkedin | none | post (services) | none | none | none | none | none |
| email | none | none | none | newsletter (books) | none | none | none |
| pinterest | pin (art, craft) | none | none | none | none | none | none |
| google_business | none | none | none | none | none | none | post (services, craft) |

All channels selected in the three fixtures have an exact match for their saved goal. The last column suggests possible follow-up goals on those channels. These are recommendations based on the fixtures alone.

| Fixture | Exact matches | Likely gaps |
|---|---|---|
| Art | Pinterest and Instagram for sales | Instagram or Pinterest for audience growth |
| Services | LinkedIn for leads | LinkedIn for audience growth or newsletter subscribers |
| Author (books) | Email for readers | Email for subscribers or book sales |

Start with Instagram audience growth for artists and LinkedIn audience growth for service providers. Both give sellers a way to build interest before asking for a purchase or inquiry. Then cover email subscribers for authors with a shareable signup link for forwarded newsletters. Each cell needs reviewed sources. We added no cells.

## Verification

The four focused suites passed 139 tests, including 19 new cases. We used synthetic workspaces and created and updated posts through the campaign service. No live accounts, paid calls or hosted services were used.

All five mutations failed the named test. We restored each file before the next change and reran the focused suites.

| Mutation | Test that failed |
|---|---|
| Ignore campaign publications in the cohort | `tests/test_cohort_report.py:46` `test_campaign_post_return_window[7-True]` |
| Count a skipped campaign post on the scorecard | `tests/test_creator_test_report.py:102` `test_skipped_campaign_posts_never_count` |
| Accept a pasted photo by using the post as its own evidence | `tests/test_research_quality_check.py:373` `test_campaign_photo_cannot_validate_itself` |
| Fail a seller-set link | `tests/test_research_quality_check.py:347` `test_campaign_seller_destination_and_no_cell_are_info` |
| Count day 15 as week 2 | `tests/test_cohort_report.py:46` `test_campaign_post_return_window[15-False]` |

Additional guards cover linked results and skips at `tests/test_cohort_report.py:54`, clipped windows and unknown edit shares at `tests/test_creator_test_report.py:79`, and fixture rows, mismatches and saved destinations at `tests/test_research_quality_check.py:335`, `:385` and `:399`.

## Local server tests for Claude

`make check PY=/Users/nav/meta-smb-gtm/.venv/bin` passed lint and formatting with demo mode and local PGlite enabled. Pytest passed 1,720 cases. The sandbox denied local server startup in 193 cases (83 failures and 110 setup errors, all `PermissionError`). A second run excluding only those 193 cases passed all 1,720 remaining tests. Of the blocked cases, 74 were release checks using the loopback listener at `tests/test_release_check.py:300`. The other 119 were browser cases in the following files. Counts include parameter variants.

| Browser test files under `tests/` | Cases per file |
|---|---|
| `test_today_own_brief_e2e.py` | 16 |
| `test_any_business_home_e2e.py` | 11 |
| `test_workspace_modes_e2e.py` | 4 |
| `test_campaign_workspace_e2e.py`, `test_editor_idea_handoff.py`, `test_own_home_full_workspace_e2e.py` | 3 |
| `test_signup_followup_e2e.py` | 3 |
| `test_auto_watchlist_e2e.py`, `test_competitor_research_any_business.py`, `test_create_saved_channel_e2e.py` | 2 |
| `test_digest_preview_e2e.py`, `test_event_audit_e2e.py`, `test_first_visit_import_e2e.py` | 2 |
| `test_insight_previews.py`, `test_research_reload_dec06_e2e.py`, `test_research_run_step_c_e2e.py` | 2 |
| `test_research_to_result_e2e.py`, `test_results_channels_e2e.py`, `test_seller_memory_e2e.py` | 2 |
| `test_seo_and_digest_ui.py`, `test_today_destinations_e2e.py`, `test_welcome_onboarding.py` | 2 |
| `test_ad_loop_links.py`, `test_api_calls_per_page_e2e.py`, `test_author_walkthrough_e2e.py` | 1 |
| `test_both_walkthrough_e2e.py`, `test_brand_tone_e2e.py`, `test_claude_files_a11y_e2e.py` | 1 |
| `test_competitor_signup_loop_e2e.py`, `test_copy_events_e2e.py`, `test_create_any_business.py` | 1 |
| `test_create_destinations_and_context_e2e.py`, `test_creator_links.py`, `test_digest_saved_context_e2e.py` | 1 |
| `test_first_ad_e2e.py`, `test_first_move_card_e2e.py`, `test_guest_journey_fixes_e2e.py` | 1 |
| `test_legal_accuracy.py`, `test_legal_links_and_shell_e2e.py`, `test_logged_out_demo_v2_e2e.py` | 1 |
| `test_market_workspace_e2e.py`, `test_meta_connect_phase1a.py`, `test_mobile_keyboard_e2e.py` | 1 |
| `test_non_sample_artist.py`, `test_one_editor_e2e.py`, `test_one_shell_e2e.py` | 1 |
| `test_over_budget_handoff_e2e.py`, `test_own_competitor_checks.py`, `test_own_pages_no_sample_e2e.py` | 1 |
| `test_plans_link_e2e.py`, `test_products_walkthrough_e2e.py`, `test_profile_anchor_e2e.py` | 1 |
| `test_promotion_guidance_e2e.py`, `test_services_walkthrough_e2e.py`, `test_setup_demo_state_e2e.py` | 1 |
| `test_setup_edit_and_offer_e2e.py`, `test_setup_loop_e2e.py`, `test_setup_smooth_e2e.py` | 1 |
| `test_setup_v2_e2e.py`, `test_shop_image_suggestions_e2e.py`, `test_signed_out_links_e2e.py` | 1 |
| `test_state_aware_copy.py`, `test_steer_answer_e2e.py`, `test_steer_voice_progress.py` | 1 |
| `test_today_any_business_e2e.py`, `test_today_brief_states_e2e.py`, `test_youtube_channel_e2e.py` | 1 |
| `test_youtube_videos_e2e.py` | 1 |
