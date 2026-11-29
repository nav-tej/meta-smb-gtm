# YouTube channel import — verification report

Completed November29,2026 (PT). Implementation7e20023 on codex/youtube-channel-nov29.
Full gate1150 passed; audits27/27 and20/20; Node contracts8/8; required mutations4/4 caught.
YOUTUBE_API_KEY remains unset; no live API or deployment/setting changes. Nav's activation,
retention/permission review, exact legal additions and quota math are below.

## Resume — November 29, 2026 (PT)

- Read AGENTS, PLAN/STATUS and codex-youtube-channel-nov29.md on origin/claude/ux-gap-ad-loop-nov17 at73a7b89. Created branch codex/youtube-channel-nov29, worktree /Users/nav/muse-worktrees/youtube-channel. Account deletion is done/pushed but not yet on integration: merged origin/codex/account-deletion-nov29 atf961a27 as the required coverage-test dependency; no rebase/force push. Claude coordinates integration.
- Scope: new official API client/models/channel source route; YouTube video-move section of seller_memory.py and source panel in seller-memory.js/css only; necessary asset-version references; narrow privacy/terms YouTube sentences; config/env example, expiry handling at workspace boundary and required tests/checker. Reserved other UI/runtime untouched. Mocked Google API only, no hosted services, paid/model/email calls, env settings changes or deployment.
- Design: public channel local parser; fixed googleapis.com endpoints with API key in x-goog-api-key header, bounded time/bytes, canonical validated IDs/URLs. Workspace CAS claims a server-protected hourly attempt before API calls, surviving failed calls and Remove; generic saves preserve server-owned channel/throttle state. Remove fences in-flight refreshes. Ranking ignores expired30day metadata and all saves prune it. Existing pasted videos/sample unchanged.
- Read official Google docs: Developer Policies III.A/E, channels.list, playlistItems.list and videos.list (1 unit each), API key header guidance. Sources/required legal wording/quota math will be recorded below. No live API called. Next: implement and focused/mutation/browser checks, full gate with local PGlite, checkpoint commits/pushes, audits/8contracts. No active processes.


## Implementation / focused checkpoint

- Official API client/models and channel route implemented; API key is a header, fixed endpoint,20s overall timeout,512KiB per response,25 video bound, rebuilt URLs and sanitized errors. Hourly claim is saved through existing atomic workspace-version RPC before any API call; failed attempts retain the allowance, generic saves preserve server-owned metadata, and Remove changes the request token so in-flight imports cannot restore it. No new SQL or table.
- Channel source panel supports explicit consent, import, count/name/real last-updated date, Refresh(free), Remove, missing-key fallback; pasted links/sample behavior retained. Narrow asset-reference version updates on four loading pages. Ranking shares newest undismissed videos and adds most-watched within90days with other-link editor destination.
- Initial focused79 tests passed. Follow-up found two code issues (wrong internal privacy URL and reload generation increment) and a browser-test entry-point error; fixed. Release-check/legal tests94 passed, local browser then passed375/1440; one newly added dismissal test had a missing import, now fixed. Additional timeout/25-id tests running next. No test assertions weakened.
- Retention matches brief: expired metadata is ignored on read/ranking and purged on the next workspace save, without automatic channel checks. Inactive stored workspaces are not swept by this feature; Nav/Claude must provide an operational purge/refresh process to meet the policy's physical30day storage limit before enabling the key. Legal wording states actual next-save behavior, not an automatic purge. YouTube removal requests have7day deadline; account deletion runbook notes this.
- Next: final focused checks/4mutations, full gate with PGlite, commit/push checkpoint, audits/8contracts and final report. No hosted API calls, settings changes or deployment.


## Nav setup, source review and quota

1. In Nav's Google Cloud project for Muse Growth Studio (use a dedicated project/key), enable YouTube Data API v3, create a server API key and restrict its API access to YouTube Data API v3. Never use a browser referrer restriction for this server call; use an IP restriction only with verified fixed egress. Keep it out of browser code and logs; set YOUTUBE_API_KEY through Nav's separately approved deployment settings process. No key/project/settings were created here.
2. Review the YouTube legal additions and retention/removal procedure before activation. Import uses public data, no YouTube OAuth/login, and explicit policy/terms consent. Remove is immediate through the source panel; support YouTube API-data requests within7days. Account deletion removes the whole workspace (coverage test retained from f961a27). Inactive workspace API-data expiry needs an operational purge/refresh process: next-save cleanup alone is not a timed physical purge.
3. The hourly attempt claim uses atomic workspace versions across workers and remains after failed API calls/Remove. Server save routes protect its fields. Deployments must also prevent direct authenticated table writes bypassing that server boundary: the existing unapplied abuse_controls.sql revokes those writes; include that DB permission review/application in Nav's activation review. No hosted permission change performed.
4. Normal successful refresh: channels.list1 + playlistItems.list1 + batched videos.list1 =3 units for up to25 videos. With10,000 units/day shared quota, at most3,333 complete refreshes use9,999 units before other consumers/errors. Empty uploads use2 requests, not25 individual video calls. Each account is limited to one attempt/hour; rejected hourly calls and Remove make zero Google requests. No polling or background refresh is added.

Official sources checked November29 (public documentation only):
- [Developer Policies III.A/E](https://developers.google.com/youtube/terms/developer-policies): disclosure/consent links, public-data30day retention, removal within7days.
- [channels.list](https://developers.google.com/youtube/v3/docs/channels/list), [playlistItems.list](https://developers.google.com/youtube/v3/docs/playlistItems/list), [videos.list](https://developers.google.com/youtube/v3/docs/videos/list): fixed API endpoints and1unit per list call.
- [API overview](https://developers.google.com/youtube/data/getting-started): default10,000unit/day pool for these endpoints. [API key guidance](https://docs.cloud.google.com/docs/authentication/api-keys-best-practices): key in x-goog-api-key header, not request URL. No live API verification was performed.

## Exact legal additions

Only the following new YouTube sentences were added; existing legal dates and other copy were preserved.

privacy.html:
```html
<li><strong>YouTube API Services (Google):</strong> Muse uses YouTube API Services to import public channel names, handles and up to 25 recent videos, including titles, publication dates, short descriptions, durations and view counts, into your private workspace to suggest posts. Channel import does not use YouTube sign-in or download videos. See the <a href="https://policies.google.com/privacy" target="_blank" rel="noopener noreferrer">Google Privacy Policy</a> and <a href="https://www.youtube.com/t/terms" target="_blank" rel="noopener noreferrer">YouTube Terms of Service</a>. Use Refresh to update imported data or Remove in your YouTube source panel to delete it from Muse. Channel data older than 30 days is not used and is deleted on your next workspace save unless refreshed. You can also request removal at <a href="mailto:help@nplusalpha.com">help@nplusalpha.com</a>; YouTube API data removal requests are completed as soon as possible and within 7 days. You can manage other Google account permissions at <a href="https://security.google.com/settings/security/permissions" target="_blank" rel="noopener noreferrer">Google security settings</a>; public channel import does not request those permissions.</li>
```

terms.html:
```html
<p>Muse uses YouTube API Services for public channel imports. By using this feature, you agree to be bound by the <a href="https://www.youtube.com/t/terms" target="_blank" rel="noopener noreferrer">YouTube Terms of Service</a>. The <a href="https://policies.google.com/privacy" target="_blank" rel="noopener noreferrer">Google Privacy Policy</a> applies to Google's processing. Muse reads and stores the public metadata described in our <a href="/static/legal/privacy.html">Privacy Policy</a>; you can refresh or remove imported channel data in your YouTube source panel.</p>
```

## Final-source verification start

- Focused155 passed in18.64s, including channel browser375/1440, old pasted links, release checker and account-deletion schema coverage. Required4mutations caught and restored: API-host change to prohibited YouTube page, retain expired data, log key, skip hourly limit. /tmp/codex-youtube-channel-mutations.json and per-mutation logs.
- New signed-out channel route guard is in release_check.py, including mutation tests for unexpected200/500. Asset version pins updated for owned seller-memory.js only. Starting full gate with local PGlite and empty process YouTube key; no source edits planned during gate. Next: collect gate, commit/push checkpoint, audits/8contracts, final report.

- All8 Node contracts passed on final source, /tmp/codex-youtube-channel-contracts.log (editor_drafts_contract, account_ui_contract, today_studio_contract, muse_shell_resilience, ui_polish_contract, shared_get_contract, creator_journey_smoke, creator_studio_contract with src/api/static/creator.js). Full gate running session92957, /tmp/codex-youtube-channel-gate.log. Command: DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= YOUTUBE_API_KEY= BILLING_PGLITE_DIR=/Users/nav/muse-tools/pglite/node_modules/@electric-sql/pglite make PY=/Users/nav/meta-smb-gtm/.venv/bin check.


## Full-gate checkpoint — November29 (PT)

- Full gate completed0 in session92957: **1150 passed,0skipped,1existing Pillow size warning in616.96s**; lint/format clean404 files. /tmp/codex-youtube-channel-gate.log. Exact command above includes BILLING_PGLITE_DIR and empty process YOUTUBE_API_KEY; API tests use fictional credentials and respx. No runtime edits during gate.
- All4 required source mutations caught/restored, all8 Node contracts passed. Existing pasted-video/sample tests, current legal tests, account-deletion tests and new route release-check mutations passed in the full gate. No new SQL or hosted changes.
- Committing/pushing implementation now. Next commands: `DEMO_MODE=true META_MODEL_API_KEY= DEMO_KEY= YOUTUBE_API_KEY= /usr/bin/python3 tests/launch_account_audit.py --output /tmp/codex-youtube-channel-account-nov29` and corresponding `tests/launch_browser_audit.py --output /tmp/codex-youtube-channel-browser-nov29`, serially. Both frozen local UI/fixture APIs. Then final report commit/push. No processes active before launch.

- Implementation committed/pushed as7e20023 (local HEAD matched origin/codex/youtube-channel-nov29). Serial audits running in session49760; logs /tmp/codex-youtube-channel-account-audit.log then /tmp/codex-youtube-channel-browser-audit.log. Next: verify both JSON reports, final report commit/push, confirm clean matching branch.


## Completed verification — November29 (PT)

- Source7e20023: full gate **1150 passed,0skipped,1existing Pillow warning in616.96s**, lint/format clean404 files. /tmp/codex-youtube-channel-gate.log. All required new/legacy tests including local375/1440 channel import-refresh-remove flow, sample/pasted video regression, legal accuracy, account deletion and release guard passed.
- Both standalone audits against7e20023 completed0 in session49760: account **27 passed,0failed**; browser **20 passed,0failed**. /tmp/codex-youtube-channel-account-nov29/report.json and /tmp/codex-youtube-channel-browser-nov29/report.json (screenshots/requests alongside). Frozen local UI/fixture APIs only. No active sessions remain.
- Node contracts **8/8 passed**: editor_drafts_contract.cjs, account_ui_contract.cjs, today_studio_contract.cjs, muse_shell_resilience.cjs, ui_polish_contract.cjs, shared_get_contract.cjs, creator_journey_smoke.cjs, creator_studio_contract.cjs src/api/static/creator.js, all via node tests/. /tmp/codex-youtube-channel-contracts.log.
- Required mutations **4/4 caught/restored**: prohibited YouTube page host fails API-only request assertion; keeping31day-old data fails next-save purge assertion; logging the fictional test key fails log redaction assertion; skipping hourly limit fails429 assertion. /tmp/codex-youtube-channel-mutations.json plus per-mutation logs. No modified/mutant source remains. All Google API traffic mocked by respx, including errors/timeouts and browser backend calls. Public documentation was consulted separately; no live channel metadata/API was queried.
- Implemented: local handle/URL/ID parsing; official three-list API pipeline with bounded responses/time,25videos, canonical URLs, field caps and no raw Google errors/key output; workspace CAS attempts and cancellation fencing, protected server save metadata, fresh-only ranking/newest-undismissed and90day-most-viewed move; next-save expiry cleanup; explicit UI consent/Refresh/Remove and missing-key pasted-link fallback. The release checker now tests this route's signed-out401 without running import.
- Scope: seller_memory.py video sections only; seller-memory.js source panel/state and owned CSS; four pages changed only to bump those asset references; legal pages changed only by the two recorded YouTube additions. Other reserved assets/routes untouched. No new SQL/table; channel deletion remains covered by workspace deletion. Account-deletion branch dependencyf961a27 merged without rebase/force. New env field/example only; no actual env file or hosted configuration changed.
- Activation review: configure a dedicated restricted server key, approve legal copy and support7day YouTube-data removals, provide idle-workspace30day physical purge/refresh operations (the implemented rule is ignore immediately/drop next save), and close direct workspace table writes as described above. These are explicit deployment prerequisites, not claims of hosted compliance/testing. No automatic channel watching, polling or background refresh is added.
- Implementation pushed at7e20023; final report checkpoint follows on the same authorized branch. Claude coordinates integration. No hosted Google/Supabase/Vercel/Stripe mutations, real email/model calls, deployment or main/production push occurred.
