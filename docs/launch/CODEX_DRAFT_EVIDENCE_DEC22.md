# Evidence beside a campaign draft, Dec 22

## What changed

- `src/models/campaigns.py:92–93` adds `research_checked_at: str | None` and
  `last_result: dict | None` to `CampaignView`. Both default to null.
- `src/services/campaigns.py:372–379` reads the current `research.market_completed_at`
  and returns its original ISO string when valid. It uses the same post matches as
  `results_logged`. The existing list route at `src/api/campaigns.py:103–121` already
  loads the workspace and matches outcomes once. No new route, storage or call is needed.
- `src/services/campaigns.py:330–354` considers matches for setup and campaign posts
  alongside outcomes linked directly by campaign id. An explicit campaign id wins if
  a shared title or post would put a result on another campaign. The newest
  `created_at` wins, with `date` as the fallback and tiebreaker. No result gives null.
- `docs/launch/CAMPAIGN_CONTRACT_DEC09.md:228–239` documents both fields. Only
  `{title, channel, date, orders, clicks, reach, revenue, post_id}` appears in the
  result. Titles stop at 150 characters. Missing values stay null and logged zeros
  stay zero.

## Verification

The three focused suites passed 81 tests, including four new tests using the art and
services fixtures in `tests/test_campaigns.py`. The GET test at line 399 also checks
that removing the research timestamp and results changes the next response without
a workspace save.

## Mutation checks

All four changes caused assertion failures. Each was restored before the next run.

| Temporary change | What caught it in `tests/test_campaigns.py` |
|---|---|
| Select the oldest outcome | Line 144 expected Dec 4 and received Dec 3. Lines 169 and 184 also failed. |
| Include another campaign’s outcome | Line 184 rejected the paused campaign’s newer result on the active campaign, even though both used the same offer title. |
| Copy notes | Line 412 found the private fixture note in the GET response. |
| Replace absent numbers with zero | Line 169 expected null orders and line 413 expected null reach. |

## Full check

`make check PY=/Users/nav/meta-smb-gtm/.venv/bin` ran in demo mode with local PGlite.
Ruff passed lint and formatting. Of 1,928 tests, 1,730 passed, 87 failed and 111 had
setup errors. None skipped. A second pytest run excluded only the 198 cases
listed below by category. All 1,730 remaining tests passed again.

- The sandbox denied local socket binding in 194 cases. These included 120 browser
  cases and 74 release checks that need the listener at `tests/test_release_check.py:300`.
- Four report tests require temporary files outside Git. This run kept temporary
  files inside the worktree to respect the write restriction, so the reports refused
  those paths. The checks and their path guards are unchanged.

  - `tests/test_cohort_report.py::test_operator_file_outside_repo`
  - `tests/test_cohort_report.py::test_cli_writes_only_outside_checkout`
  - `tests/test_creator_test_report.py::test_files_stay_outside_repo`
  - `tests/test_creator_test_report.py::test_cli_writes_private_csv_without_dotenv_or_network`

<details>
<summary>All 120 browser cases blocked at local server startup</summary>

```text
tests/test_ad_loop_links.py::test_ad_loop_links_375_and_1440_own_and_sample_e2e
tests/test_any_business_home_e2e.py::test_a_competitor_row_links_their_exact_meta_ad_library_page_e2e
tests/test_any_business_home_e2e.py::test_a_finished_analysis_is_saved_and_becomes_the_competitor_note_e2e
tests/test_any_business_home_e2e.py::test_context_fields_fill_in_from_the_scanned_profile_e2e
tests/test_any_business_home_e2e.py::test_editing_setup_keeps_what_the_home_saved_on_each_competitor_e2e
tests/test_any_business_home_e2e.py::test_guest_subtitle_survives_a_slow_account_check_e2e
tests/test_any_business_home_e2e.py::test_home_today_progress_and_digest_fit_a_services_business_e2e
tests/test_any_business_home_e2e.py::test_malformed_setup_fields_still_render_the_own_home_e2e
tests/test_any_business_home_e2e.py::test_old_example_competitors_are_removed_in_one_click_e2e
tests/test_any_business_home_e2e.py::test_one_filled_button_google_ads_links_and_a_shorter_guest_page_e2e
tests/test_any_business_home_e2e.py::test_own_home_starts_with_the_next_step_not_zero_stats_e2e
tests/test_any_business_home_e2e.py::test_own_workspace_shows_no_sample_shop_and_flags_old_example_e2e
tests/test_api_calls_per_page_e2e.py::test_calls_per_page_stay_low_and_pages_go_quiet_e2e
tests/test_author_walkthrough_e2e.py::test_author_walkthrough_browser_e2e
tests/test_auto_watchlist_e2e.py::test_digest_and_today_auto_watchlist_375_and_1440_e2e[False]
tests/test_auto_watchlist_e2e.py::test_digest_and_today_auto_watchlist_375_and_1440_e2e[True]
tests/test_both_walkthrough_e2e.py::test_both_walkthrough_and_legal_analytics_e2e
tests/test_brand_tone_e2e.py::test_brand_tone_setup_today_create_and_sample_e2e
tests/test_campaign_workspace_e2e.py::test_account_isolation_and_stale_response_guard_e2e
tests/test_campaign_workspace_e2e.py::test_campaign_lifecycle_destinations_conflicts_past_posts_and_upstream_edits_e2e
tests/test_campaign_workspace_e2e.py::test_five_action_journey_all_three_fixtures_375_and_1440_e2e
tests/test_claude_files_a11y_e2e.py::test_claude_files_a11y_e2e
tests/test_competitor_research_any_business.py::test_own_ad_check_survives_sample_presets_arriving_late_e2e
tests/test_competitor_research_any_business.py::test_own_workspace_diagnostics_honest_ads_and_business_type_e2e
tests/test_competitor_signup_loop_e2e.py::test_signup_loop_and_real_suggestions_e2e
tests/test_copy_events_e2e.py::test_copy_buttons_record_copy_or_download_e2e
tests/test_create_any_business.py::test_create_and_first_ad_own_vs_sample_copy_and_upload_caption_e2e
tests/test_create_destinations_and_context_e2e.py::test_create_destinations_muse_context_and_legacy_draft_e2e
tests/test_create_saved_channel_e2e.py::test_create_starts_on_the_saved_channel[1440]
tests/test_create_saved_channel_e2e.py::test_create_starts_on_the_saved_channel[375]
tests/test_creator_links.py::test_welcome_etsy_blocked_and_link_in_bio_e2e_at_375_and_1440
tests/test_digest_preview_e2e.py::test_digest_preview_account_switch_and_race_regressions_e2e
tests/test_digest_preview_e2e.py::test_digest_preview_and_draft_preferences_mobile_and_desktop_e2e
tests/test_digest_saved_context_e2e.py::test_digest_uses_saved_ad_library_pages_and_analysis_notes_e2e
tests/test_editor_idea_handoff.py::test_all_5_demo_ideas_in_creator_e2e[1440]
tests/test_editor_idea_handoff.py::test_all_5_demo_ideas_in_creator_e2e[375]
tests/test_editor_idea_handoff.py::test_today_idea_handoff_e2e
tests/test_event_audit_e2e.py::test_events_match_what_happened_e2e
tests/test_event_audit_e2e.py::test_setup_time_is_unknown_without_a_start_e2e
tests/test_first_ad_e2e.py::test_first_ad_4_step_workflow_validation_persistence_and_exports_e2e
tests/test_first_move_card_e2e.py::test_first_move_card_e2e
tests/test_first_visit_import_e2e.py::test_first_visit_brings_in_the_sellers_listings_e2e
tests/test_first_visit_import_e2e.py::test_the_wizard_saves_the_shop_and_the_first_today_visit_uses_it_e2e
tests/test_guest_journey_fixes_e2e.py::test_guest_journey_report_fixes_e2e
tests/test_home_campaign_e2e.py::test_home_follows_the_active_campaign_e2e
tests/test_insight_previews.py::test_insight_previews_browser_ui[1440]
tests/test_insight_previews.py::test_insight_previews_browser_ui[375]
tests/test_legal_accuracy.py::test_legal_pages_and_footer_links_load_cleanly_e2e
tests/test_legal_links_and_shell_e2e.py::test_legal_links_and_shell_leftovers_e2e
tests/test_logged_out_demo_v2_e2e.py::test_logged_out_demo_v2_step1_gate_sample_dossier_and_handoff_e2e
tests/test_market_workspace_e2e.py::test_shared_stage_nav_and_market_e2e
tests/test_meta_connect_phase1a.py::test_tab_bids_browser_375_and_1440_flag_off_and_on
tests/test_mobile_keyboard_e2e.py::test_mobile_keyboard_accessibility_e2e
tests/test_non_sample_artist.py::test_watercolor_artist_browser_isolation_and_account_switch
tests/test_one_editor_e2e.py::test_one_editor_layout_handoffs_and_activation_events_e2e
tests/test_one_shell_e2e.py::test_one_shell_navigation_and_editors_e2e
tests/test_over_budget_handoff_e2e.py::test_over_budget_move_says_heads_up_on_home_and_in_create_e2e
tests/test_own_competitor_checks.py::test_own_digest_competitor_checks_e2e
tests/test_own_home_full_workspace_e2e.py::test_own_csv_is_read_alone_and_shows_only_the_sellers_numbers_e2e
tests/test_own_home_full_workspace_e2e.py::test_own_home_and_full_workspace_have_no_sample_dead_or_dev_copy_e2e
tests/test_own_home_full_workspace_e2e.py::test_profile_context_panel_persists_edits_youtube_and_shares_version_e2e
tests/test_own_pages_no_sample_e2e.py::test_own_pages_never_show_sample_shop_and_sample_mode_keeps_sample_e2e
tests/test_plans_link_e2e.py::test_plans_link_opens_the_plans_e2e
tests/test_products_walkthrough_e2e.py::test_products_walkthrough_fits_non_artist_shop_e2e
tests/test_profile_anchor_e2e.py::test_profile_competitors_link_lands_on_the_sites_e2e
tests/test_promotion_guidance_e2e.py::test_promotion_guidance_5_click_handoff_truthfulness_and_isolation_e2e
tests/test_research_reload_dec06_e2e.py::test_profile_two_way_memory_card_sync_e2e
tests/test_research_reload_dec06_e2e.py::test_setup_reload_keeps_step2_and_step4_and_rerun_e2e
tests/test_research_run_step_c_e2e.py::test_step_c_full_flow_guest_gate_carryover_and_posts[viewport0]
tests/test_research_run_step_c_e2e.py::test_step_c_full_flow_guest_gate_carryover_and_posts[viewport1]
tests/test_research_to_result_e2e.py::test_research_off_empty_states_work_and_promise_no_research_e2e
tests/test_research_to_result_e2e.py::test_research_on_full_journey_all_three_businesses_375_and_1440_e2e
tests/test_results_channels_e2e.py::test_results_log_every_create_channel_e2e
tests/test_results_channels_e2e.py::test_results_send_the_links_post_and_campaign_e2e
tests/test_seller_memory_e2e.py::test_batch1_corrections_security_merge_drafts_and_handoff_e2e
tests/test_seller_memory_e2e.py::test_seller_memory_full_mobile_multi_browser_workflow
tests/test_seo_and_digest_ui.py::test_digest_and_home_habit_browser_ui[1440]
tests/test_seo_and_digest_ui.py::test_digest_and_home_habit_browser_ui[375]
tests/test_services_walkthrough_e2e.py::test_services_walkthrough_fits_any_services_business_e2e
tests/test_setup_demo_state_e2e.py::test_dashboard_before_setup_is_an_explicit_demo_e2e
tests/test_setup_edit_and_offer_e2e.py::test_setup_edit_and_offer_e2e
tests/test_setup_loop_e2e.py::test_setup_loop_four_accounts_and_screenshots_e2e
tests/test_setup_smooth_e2e.py::test_setup_from_link_description_and_known
tests/test_setup_v2_e2e.py::test_setup_v2_full_browser_flows_at_375_and_1440
tests/test_shop_image_suggestions_e2e.py::test_shop_image_suggestions_sample_own_fallback_isolation_and_export_e2e
tests/test_signed_out_links_e2e.py::test_signed_out_links_offer_sign_in_e2e
tests/test_signup_followup_e2e.py::test_375px_add_photo_action_and_real_fixture_first_export
tests/test_signup_followup_e2e.py::test_mobile_375_dialog_forgot_password_and_retry_feedback
tests/test_signup_followup_e2e.py::test_signed_out_privacy_reset_reload_back_and_account_b
tests/test_state_aware_copy.py::test_four_visitor_states_and_sample_freshness_e2e
tests/test_steer_answer_e2e.py::test_steer_card_answers_with_actionable_moves_e2e
tests/test_steer_voice_progress.py::test_steer_voice_progress_ui
tests/test_today_any_business_e2e.py::test_today_fits_services_and_products_sellers_e2e
tests/test_today_brief_states_e2e.py::test_today_brief_and_draft_row_fit_each_state_e2e
tests/test_today_destinations_e2e.py::test_today_destinations_and_wording[1440]
tests/test_today_destinations_e2e.py::test_today_destinations_and_wording[375]
tests/test_today_own_brief_e2e.py::test_today_own_brief_e2e[failure-failure-1440]
tests/test_today_own_brief_e2e.py::test_today_own_brief_e2e[failure-failure-375]
tests/test_today_own_brief_e2e.py::test_today_own_brief_e2e[guard-delayed-1440]
tests/test_today_own_brief_e2e.py::test_today_own_brief_e2e[guard-delayed-375]
tests/test_today_own_brief_e2e.py::test_today_own_brief_e2e[own-budget-1440]
tests/test_today_own_brief_e2e.py::test_today_own_brief_e2e[own-budget-375]
tests/test_today_own_brief_e2e.py::test_today_own_brief_e2e[own-products-1440]
tests/test_today_own_brief_e2e.py::test_today_own_brief_e2e[own-products-375]
tests/test_today_own_brief_e2e.py::test_today_own_brief_e2e[own-services-1440]
tests/test_today_own_brief_e2e.py::test_today_own_brief_e2e[own-services-375]
tests/test_today_own_brief_e2e.py::test_today_own_brief_e2e[states--1440]
tests/test_today_own_brief_e2e.py::test_today_own_brief_e2e[states--375]
tests/test_today_own_brief_e2e.py::test_today_own_brief_e2e[states-sample-1440]
tests/test_today_own_brief_e2e.py::test_today_own_brief_e2e[states-sample-375]
tests/test_today_own_brief_e2e.py::test_today_own_brief_e2e[states-setup-1440]
tests/test_today_own_brief_e2e.py::test_today_own_brief_e2e[states-setup-375]
tests/test_welcome_onboarding.py::test_welcome_onboarding_full_flow_and_honest_workspace[1440]
tests/test_welcome_onboarding.py::test_welcome_onboarding_full_flow_and_honest_workspace[375]
tests/test_workspace_modes_e2e.py::test_guest_sample_formats_and_presenter_immunity_e2e[1440]
tests/test_workspace_modes_e2e.py::test_guest_sample_formats_and_presenter_immunity_e2e[375]
tests/test_workspace_modes_e2e.py::test_signed_in_workspace_modes_isolation_import_and_auth_safety_e2e[1440]
tests/test_workspace_modes_e2e.py::test_signed_in_workspace_modes_isolation_import_and_auth_safety_e2e[375]
tests/test_youtube_channel_e2e.py::test_channel_panel_add_refresh_remove_375_and_1440
tests/test_youtube_videos_e2e.py::test_youtube_pasted_links_memory_modal_375_and_1440_own_and_sample_e2e
```

</details>
