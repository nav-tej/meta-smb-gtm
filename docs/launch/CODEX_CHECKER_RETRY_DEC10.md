# Release checker transport retry (Dec 10)

## Change

`Transport.request` now retries a `vercel curl` request once after one second when the subprocess times out, cannot start, or returns output without a parseable HTTP status. A parseable HTTP response is returned immediately, including 403, 404, and 500, even if `vercel curl` exits nonzero. After a second transport failure, the request raises `ValueError("request failed")`. The local transport has a separate code path and is unchanged.

The retry relies on the checker's request contract: it sends GETs or mutations whose expected HTTP answer is a refusal. A new test enumerates every POST, PATCH, DELETE, and PUT path sent by `check_api`, checks its expected refusal, and rejects a 200 for every mutation check.

## Tests run

- Mocked transport and mutation contract selection in `tests/test_release_check.py`: **12 passed**. Includes timeout then 200, two timeouts, 500 without retry, invalid output then 200, OSError then 200, nonzero without status then 200, and nonzero with 403 without retry.
- `ruff check .`: passed.
- `ruff format --check .`: passed (568 files).

The full `tests/test_release_check.py` file was not run here because its other tests start a local server, which this sandbox blocks. Claude will run it.

## Mutation checks for Claude

- **M1, retry on any HTTP status:** change the code to retry after a parsed 500; the `500` case in `test_vercel_transport_retries_only_without_http_status` should fail because it expects exactly one subprocess call. The `nonzero_status` case also guards a parsed 403 from a nonzero exit.
- **M2, no retry:** remove the second attempt; the timeout then 200, invalid output then 200, OSError then 200, and nonzero without status then 200 cases in `test_vercel_transport_retries_only_without_http_status` should fail.
- **M3, retry more than once:** allow a third attempt after two timeouts; the two timeouts case in `test_vercel_transport_retries_only_without_http_status` should fail because it expects exactly two subprocess calls and `request failed`.

## Unfinished

Claude still needs to run the full server based test file and the three mutation checks, then commit, push, gate, and release. No network or production actions were taken here.
