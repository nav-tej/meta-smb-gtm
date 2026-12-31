# Dec 31 run ownership follow-up

Based on integration `8685d04` after #103. This follow-up covers the three routes
that started personalizing runs in #101 without checking the owner of the open tab.
Setup and profile scans already check the supplied seller binding and remain unchanged.

- Create, research discovery, and competitor analysis send `X-Muse-Owner` from the
  current account in the seller's own workspace. The server verifies the account
  and compares the owner before reading voice, loading growth memory or generating
  a personalized response. A mismatch returns 409.
- Guest, sample and legacy calls without a binding still use the existing run
  authorization. They cannot read or write seller memory through these routes.
  Missing business type still means an unpersonalized content plan.
- A late result cannot populate another owner's editor, shortlist, browser storage,
  or saved brief. Switching workspace clears the prior brief.
- The server keeps owner and version checks when it saves a valid learning.
  A failed workspace read falls back to an unpersonalized run without a memory write.

Offline checks passed on the branch. The 84 cases across test_run_owner,
test_content_plan, test_memory_profile, test_research_targets,
test_growth_memory_p1_wiring, test_ux_error_loading_a11y and test_api use synthetic
or mocked services. The Node contracts research_owner, today_studio_contract and
editor_drafts_contract passed. The new contract changes accounts during a pending
shortlist and switches to sample during a pending analysis. Ruff and git diff checks
passed. No hosted account, provider call or deployment was used.
