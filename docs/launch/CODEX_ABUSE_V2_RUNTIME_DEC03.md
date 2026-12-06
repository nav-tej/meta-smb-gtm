# Task 1 runtime checkpoint — 2026-12-03

Owner: Codex runtime worker. Branch codex/abuse-v2-dec03. No commits requested.
Scope: scan_guard.py, usage_meter.py, profile.py, seller_memory.py, intel.py route wiring;
test_scan_guard.py and new API tests. SQL and welcome/profile service belong to other workers.

Initial inspection: clean worktree; profile extraction does not call scan_guard.crawl,
so it needs explicit admission before extraction and must not claim shared crawl cache hits.
Local public cap zero previously discarded DB batch admission. Runtime edits address both.
DB RPC contract: muse_reserve_account_scan(p_user_id, p_count), SQL-owned limits
30/account/10 minutes and 120 account sites/hour globally, separate from public counters.
Verification pending. Next: focused offline route and guard tests, mutation and restore.
No background processes. No live calls, hosted SQL, flags, commits or remote changes.

## Checkpoint 2026-12-03 17:26 PT
First focused run: 62 passed, 3 failed, 1 skipped, 1 deselected.
The new denial tests exposed competitors/check swallowing admission errors inside
per-site failure handling (HTTP 200 with error snapshots). Added explicit batch admission
before that handler; profile already admits explicitly. Next: rerun focused suite and mutation.
Test process 2025 finished. No background process remains.
