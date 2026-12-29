#!/usr/bin/env python3
"""Check release surfaces without signing in, following redirects, or using AI runs."""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

PAGES = (
    "/",
    "/today",
    "/create",
    "/digest",
    "/welcome",
    "/first-ad",
    "/account",
    "/progress",
    "/profile",
    "/portal",
    "/static/legal/privacy.html",
    "/static/legal/terms.html",
    "/static/legal/refunds.html",
    "/api/v1/health",
)
SOCIAL_REFUSAL = (
    "That is a Facebook or Instagram link. We can't read those pages, so use the "
    "competitor's own website instead. No run was used."
)
CHECK_USER_AGENT = "Muse-Release-Check/1.0"
MAX_BYTES = 5_000_000


@dataclass
class Check:
    name: str
    ok: bool
    detail: str


@dataclass
class Reply:
    status: int
    headers: dict[str, str]
    body: bytes

    def data(self) -> object:
        return json.loads(self.body)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


class References(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []
        self.assets: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "a" and values.get("href"):
            self.links.append(values["href"] or "")
        if tag == "script" and values.get("src"):
            self.assets.append(values["src"] or "")
        if tag == "link" and "stylesheet" in (values.get("rel") or "").split():
            self.assets.append(values.get("href") or "")


def parse_http(raw: bytes) -> Reply:
    """Parse curl's included headers, including proxy/interim header blocks."""
    while True:
        header, separator, body = raw.partition(b"\r\n\r\n")
        if not separator:
            raise ValueError("Missing HTTP headers")
        lines = header.decode("iso-8859-1").splitlines()
        status = int(lines[0].split()[1])
        headers = dict(
            (key.strip().lower(), value.strip())
            for line in lines[1:]
            if ":" in line
            for key, value in [line.split(":", 1)]
        )
        if body.startswith(b"HTTP/"):
            raw = body
            continue
        return Reply(status, headers, body)


class Transport:
    def __init__(self, base: str, mode: str) -> None:
        self.base, self.mode = base, mode
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def request(
        self, path: str, method: str = "GET", data: object = None, *, origin: str | None = None
    ) -> Reply:
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("Only same-origin paths are allowed")
        body = json.dumps(data).encode() if data is not None else None
        if self.mode == "vercel":
            command = [
                "vercel",
                "curl",
                path,
                "--deployment",
                self.base,
                "--",
                "--disable",
                "--header",
                f"User-Agent: {CHECK_USER_AGENT}",
                "--header",
                "Authorization:",
                "--request",
                method,
                "--include",
                "--max-redirs",
                "0",
                "--max-time",
                "20",
                "--silent",
            ]
            if body is not None:
                command += ["--header", "Content-Type: application/json", "--data", body.decode()]
            if origin is not None:
                command += ["--header", f"Origin: {origin}"]
            # A retry is safe only while no parseable HTTP answer exists. The checker sends only
            # GETs or mutations that must be refused; keep the refusal contract tested.
            for attempt in range(2):
                try:
                    result = subprocess.run(command, capture_output=True, timeout=30, check=False)
                    return parse_http(result.stdout)
                except (subprocess.TimeoutExpired, OSError, ValueError, IndexError) as error:
                    if attempt:
                        raise ValueError("request failed") from error
                    time.sleep(1)
            raise AssertionError("unreachable")
        request = Request(
            self.base + path,
            data=body,
            method=method,
            headers={
                "User-Agent": CHECK_USER_AGENT,
                **({"Origin": origin} if origin is not None else {}),
                **({"Content-Type": "application/json"} if body is not None else {}),
            },
        )
        try:
            response = self.opener.open(request, timeout=20)
        except HTTPError as error:
            response = error
        with response:
            content = response.read(MAX_BYTES + 1)
            if len(content) > MAX_BYTES:
                raise ValueError("Response exceeds check limit")
            return Reply(
                response.code, {k.lower(): v for k, v in response.headers.items()}, content
            )


def local_reference(base: str, page: str, value: str) -> str | None:
    if not value or value.startswith("#"):
        return None
    target = urlsplit(urljoin(base + page, value))
    if (target.scheme, target.netloc) != (urlsplit(base).scheme, urlsplit(base).netloc):
        return None
    # Query strings/fragments cannot select additional routes and are never printed.
    return target.path or "/"


def check_surfaces(transport: Transport) -> list[Check]:
    pending = list(PAGES)
    seen: set[str] = set()
    failures: list[str] = []
    assets: set[str] = set()
    versions: dict[str, set[tuple[str, ...]]] = {}
    while pending:
        page = pending.pop(0)
        if page in seen:
            continue
        seen.add(page)
        if len(seen) > 100:
            failures.append("Page discovery limit exceeded")
            break
        try:
            reply = transport.request(page)
            if reply.status != 200:
                failures.append(f"{page}: HTTP {reply.status}")
                continue
            if "text/html" not in reply.headers.get("content-type", ""):
                continue
            refs = References()
            refs.feed(reply.body.decode("utf-8"))
            for link in refs.links:
                target = local_reference(transport.base, page, link)
                if (
                    target
                    and not target.startswith(("/api/", "/static/", "/samples/"))
                    or target
                    and target.endswith(".html")
                ):
                    pending.append(target)
            for asset in refs.assets:
                path = local_reference(transport.base, page, asset)
                if path and path.startswith("/static/"):
                    query = urlsplit(urljoin(transport.base + page, asset)).query
                    assets.add(path + ("?" + query if query else ""))
                    if path.endswith(".js"):
                        versions.setdefault(path, set()).add(tuple(parse_qs(query).get("v", [])))
        except Exception:
            failures.append(f"{page}: request or page parsing failed")
    broken_assets = []
    for asset in sorted(assets):
        try:
            status = transport.request(asset).status
            if status != 200:
                broken_assets.append(f"{urlsplit(asset).path}: HTTP {status}")
        except Exception:
            broken_assets.append(f"{urlsplit(asset).path}: request failed")
    inconsistent = [path for path, values in versions.items() if len(values) > 1]
    return [
        Check("pages", not failures, "; ".join(failures) or f"{len(seen)} routes returned 200"),
        Check(
            "assets",
            not broken_assets and bool(assets),
            "; ".join(broken_assets) or f"{len(assets)} script/stylesheet references returned 200",
        ),
        Check(
            "versions", not inconsistent, "; ".join(inconsistent) or "Shared script versions agree"
        ),
    ]


def check_oauth(transport: Transport) -> Check:
    reply = transport.request("/api/v1/account/oauth/google")
    location = urlsplit(reply.headers.get("location", ""))
    query = parse_qs(location.query)
    callback = transport.base + "/api/v1/account/oauth/google/callback"
    valid = (
        reply.status == 302
        and location.scheme == "https"
        and location.netloc == "accounts.google.com"
        and query.get("redirect_uri") == [callback]
    )
    # Allowlist output fields: unknown query values can also contain credentials.
    safe = (
        urlunsplit(
            (
                "https",
                "accounts.google.com",
                location.path,
                urlencode({"redirect_uri": callback}),
                "",
            )
        )
        if valid
        else ""
    )
    return Check("oauth", valid, safe if valid else "Google redirect or callback did not match")


def check_api(
    transport: Transport,
    watchlist: str,
    skip_oauth: bool,
    cron: str = "off",
    research: str = "off",
    lifecycle: str = "off",
) -> list[Check]:
    checks = []
    for name in (
        "account",
        "oauth",
        "ad_library",
        "watchlist",
        "monitor_cron",
        "digest_cron",
        "youtube_purge_cron",
        "lifecycle_cron",
        "checkin",
        "saved_competitor",
        "remove_competitor",
        "youtube_channel",
        "cross_site_code",
        "setup_research",
        "profile_confirm",
        "cross_site_profile_confirm",
        "campaigns",
        "cross_site_campaigns",
        "campaign_update",
        "campaign_posts",
        "cross_site_campaign_posts",
        "cross_site_destinations",
        "starter_posts",
        "cross_site_starter_posts",
        "market",
        "growth_memory",
        "cross_site_growth_memory",
        "voice_profile_update",
        "cross_site_voice_profile",
        "voice_feedback",
        "cross_site_voice_feedback",
    ):
        try:
            if name == "account":
                reply = transport.request("/api/v1/account/me")
                data = reply.data()
                ok = (
                    reply.status == 200
                    and isinstance(data, dict)
                    and data.get("configured") is True
                    and "user" in data
                    and data["user"] is None
                )
                check = Check(
                    name, ok, "Configured and signed out" if ok else "Account state mismatch"
                )
            elif name == "oauth":
                check = (
                    Check(name, True, "Skipped for local development")
                    if skip_oauth
                    else check_oauth(transport)
                )
            elif name == "ad_library":
                reply = transport.request(
                    "/api/v1/analyze-competitors",
                    "POST",
                    {
                        "competitor_url": "https://www.facebook.com/ads/library/?view_all_page_id=123",
                        "seller_description": "Local release check",
                    },
                )
                ok = reply.status == 422 and reply.data() == {"detail": SOCIAL_REFUSAL}
                check = Check(
                    name,
                    ok,
                    f"HTTP {reply.status}; social-link refusal "
                    + ("matched" if ok else "did not match"),
                )
            elif name == "watchlist":
                expected = 401 if cron == "on" and watchlist == "on" else 404
                status = transport.request("/api/v1/watchlist/run").status
                check = Check(
                    name,
                    status == expected,
                    f"HTTP {status}; expected {expected} (cron {cron}, watchlist {watchlist})",
                )
            elif name in {"monitor_cron", "digest_cron", "youtube_purge_cron", "lifecycle_cron"}:
                path = {
                    "monitor_cron": "/api/v1/monitor/run",
                    "digest_cron": "/api/v1/digest/send",
                    "youtube_purge_cron": "/api/v1/youtube/purge",
                    "lifecycle_cron": "/api/v1/lifecycle/run",
                }[name]
                reply = transport.request(path)
                expected = 401 if cron == "on" else 404
                check = Check(
                    name,
                    reply.status == expected,
                    f"HTTP {reply.status}; expected {expected} (cron {cron})",
                )
            elif name == "checkin":
                reply = transport.request("/api/v1/checkin?t=invalid-release-check")
                expected = 400 if lifecycle == "on" else 404
                plain = lifecycle == "off" or "This link is no longer valid" in reply.body.decode(
                    "utf-8", errors="replace"
                )
                check = Check(
                    name,
                    reply.status == expected and plain,
                    f"HTTP {reply.status}; expected {expected} (lifecycle {lifecycle})",
                )
            elif name == "saved_competitor":
                status = transport.request(
                    "/api/v1/competitors/saved",
                    "PUT",
                    {
                        "competitor_url": "https://example.com",
                        "name": "Example",
                    },
                ).status
                check = Check(name, status == 401, f"HTTP {status}; expected signed-out 401")
            elif name == "youtube_channel":
                status = transport.request(
                    "/api/v1/seller-memory/sources/youtube-channel",
                    "POST",
                    {
                        "channel": "@releasecheck",
                        "expected_owner": "release-check-signed-out",
                        "expected_version": 0,
                        "consent": False,
                    },
                ).status
                check = Check(name, status == 401, f"HTTP {status}; expected signed-out 401")
            elif name == "cross_site_code":
                # The email-code sign-in must refuse a request from another site, flag on or off.
                status = transport.request(
                    "/api/v1/account/verify-code",
                    "POST",
                    {"email": "release-check@example.invalid", "code": "000000"},
                ).status
                check = Check(name, status == 403, f"HTTP {status}; expected cross-site 403")
            elif name in {"profile_confirm", "cross_site_profile_confirm"}:
                cross_site = name == "cross_site_profile_confirm"
                expected = 403 if cross_site else 401
                status = transport.request(
                    "/api/v1/profile/confirm",
                    "POST",
                    {
                        "entry_ids": [],
                        "expected_owner": "release-check-signed-out",
                        "expected_version": 0,
                    },
                    origin="https://release-check.example.invalid"
                    if cross_site
                    else transport.base,
                ).status
                check = Check(name, status == expected, f"HTTP {status}; expected {expected}")
            elif name == "campaigns":
                # A seller's campaigns (Dec 9): never readable signed out.
                status = transport.request("/api/v1/campaigns").status
                check = Check(name, status == 401, f"HTTP {status}; expected signed-out 401")
            elif name == "campaign_update":
                # Changing a campaign (Dec 9 review): a same-site PATCH signed out gets 401.
                status = transport.request(
                    "/api/v1/campaigns/cmp_000000000000",
                    "PATCH",
                    {"status": "paused", "expected_version": 0},
                    origin=transport.base,
                ).status
                check = Check(name, status == 401, f"HTTP {status}; expected signed-out 401")
            elif name in {"campaign_posts", "cross_site_campaign_posts"}:
                cross_site = name == "cross_site_campaign_posts"
                status = transport.request(
                    "/api/v1/campaigns/cmp_000000000000/posts",
                    "POST",
                    {"request_id": "releasecheck1", "expected_version": 0},
                    origin="https://release-check.example.invalid"
                    if cross_site
                    else transport.base,
                ).status
                expected = 403 if cross_site else 401
                check = Check(name, status == expected, f"HTTP {status}; expected {expected}")
            elif name in {"starter_posts", "cross_site_starter_posts"}:
                # Saving a starter post (Dec 26): signed out 401, another site 403.
                cross_site = name == "cross_site_starter_posts"
                status = transport.request(
                    "/api/v1/starter-posts",
                    "POST",
                    {"flow_id": "releasecheck1", "title": "Release check", "channel": "instagram"},
                    origin="https://release-check.example.invalid"
                    if cross_site
                    else transport.base,
                ).status
                expected = 403 if cross_site else 401
                check = Check(name, status == expected, f"HTTP {status}; expected {expected}")
            elif name == "cross_site_destinations":
                # Adding a place to a campaign must refuse another site before anything else.
                status = transport.request(
                    "/api/v1/campaigns/cmp_000000000000/destinations",
                    "POST",
                    {"url": "release-check.example.invalid", "expected_version": 0},
                    origin="https://release-check.example.invalid",
                ).status
                check = Check(name, status == 403, f"HTTP {status}; expected cross-site 403")
            elif name == "market":
                # The Market view of saved research (Dec 9): never readable signed out.
                status = transport.request("/api/v1/market").status
                check = Check(name, status == 401, f"HTTP {status}; expected signed-out 401")
            elif name == "growth_memory":
                # Seller growth memory (Dec 28): never readable signed out.
                status = transport.request("/api/v1/growth-memory").status
                check = Check(name, status == 401, f"HTTP {status}; expected signed-out 401")
            elif name == "cross_site_growth_memory":
                # Updating growth memory objective must refuse cross-site requests first.
                status = transport.request(
                    "/api/v1/growth-memory/objective",
                    "PUT",
                    {
                        "objective": "Release check objective",
                        "expected_owner": "release-check-signed-out",
                        "expected_version": 0,
                    },
                    origin="https://release-check.example.invalid",
                ).status
                check = Check(name, status == 403, f"HTTP {status}; expected cross-site 403")
            elif name in {"voice_profile_update", "cross_site_voice_profile"}:
                cross_site = name == "cross_site_voice_profile"
                expected = 403 if cross_site else 401
                status = transport.request(
                    "/api/v1/voice/profile",
                    "PUT",
                    {
                        "tone": "expert_clear",
                        "expected_owner": "release-check-signed-out",
                        "expected_version": 0,
                    },
                    origin="https://release-check.example.invalid"
                    if cross_site
                    else transport.base,
                ).status
                check = Check(name, status == expected, f"HTTP {status}; expected {expected}")
            elif name in {"voice_feedback", "cross_site_voice_feedback"}:
                cross_site = name == "cross_site_voice_feedback"
                expected = 403 if cross_site else 401
                status = transport.request(
                    "/api/v1/voice/feedback",
                    "POST",
                    {
                        "choice": "sounds_like_me",
                        "expected_owner": "release-check-signed-out",
                        "expected_version": 0,
                    },
                    origin="https://release-check.example.invalid"
                    if cross_site
                    else transport.base,
                ).status
                check = Check(name, status == expected, f"HTTP {status}; expected {expected}")
            elif name == "cross_site_campaigns":
                # Creating one must refuse another site before anything else.
                status = transport.request(
                    "/api/v1/campaigns",
                    "POST",
                    {"audience_id": "release-check", "request_id": "release-check-0001"},
                    origin="https://release-check.example.invalid",
                ).status
                check = Check(name, status == 403, f"HTTP {status}; expected cross-site 403")
            elif name == "setup_research":
                # Setup steps 2 to 4 make paid Muse calls: 404 until RESEARCH_RUN_LIVE is on,
                # then signed-out 401. Never a 200 for a signed-out request.
                expected = 401 if research == "on" else 404
                status = transport.request("/api/v1/setup/market", "POST", {}).status
                check = Check(
                    name,
                    status == expected,
                    f"HTTP {status}; expected {expected} (research {research})",
                )
            else:
                status = transport.request(
                    "/api/v1/competitors/saved/remove", "POST", {"urls": ["https://example.com"]}
                ).status
                check = Check(name, status == 401, f"HTTP {status}; expected signed-out 401")
        except Exception:
            check = Check(name, False, "Request failed or response was invalid")
        checks.append(check)
    return checks


def check_logs() -> Check:
    """Read the complete filtered window; only method and vetted paths leave the parser."""
    command = [
        "vercel",
        "logs",
        "requests",
        "-p",
        "meta-smb-gtm",
        "--scope",
        "navtejs-6321s-projects",
        "--since",
        "15m",
        "--query",
        "httpStatus >= 500",
        # Production only: a broken preview's 5xx must not fail a healthy release (Dec 4).
        "--environment",
        "production",
        "--limit",
        "1000",
        "--json",
    ]
    failures: list[str] = []
    cursors: set[str] = set()
    known_paths = set(PAGES) | {
        "/api/v1/account/me",
        "/api/v1/account/oauth/google",
        "/api/v1/analyze-competitors",
        "/api/v1/watchlist/run",
        "/api/v1/competitors/saved",
        "/api/v1/competitors/saved/remove",
        "/api/v1/growth-memory",
        "/api/v1/growth-memory/objective",
        "/api/v1/voice/profile",
        "/api/v1/voice/feedback",
    }
    try:
        for _page in range(10):
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=45,
                check=False,
            )
            if result.returncode:
                raise ValueError("Log command failed")
            try:
                parsed = json.loads(result.stdout)
            except ValueError:
                parsed = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
            if isinstance(parsed, dict):
                parsed = parsed.get("logs", parsed.get("requests", [parsed]))
            if not isinstance(parsed, list):
                raise ValueError("Unknown log schema")
            summary = None
            for item in parsed:
                if not isinstance(item, dict):
                    raise ValueError("Unknown log entry")
                if item.get("type") == "summary":
                    if summary is not None or item.get("excludedIntervals"):
                        raise ValueError("Log window incomplete")
                    summary = item
                    continue
                if "type" in item:
                    if item["type"] != "request" or not isinstance(item.get("data"), dict):
                        raise ValueError("Unknown record type or incomplete logs")
                    item = item["data"]
                status = item.get(
                    "httpStatus",
                    item.get("statusCode", item.get("status", item.get("responseStatusCode"))),
                )
                if status is None:
                    raise ValueError("Missing request status")
                if 500 <= int(status) <= 599:
                    method = item.get("requestMethod", item.get("method", "UNKNOWN"))
                    method = (
                        method
                        if method in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
                        else "UNKNOWN"
                    )
                    raw_path = item.get("requestPath", item.get("path", "/"))
                    path = urlsplit(str(raw_path)).path
                    if path not in known_paths:
                        path = "/[redacted]"
                    failures.append(f"{method} {path}")
            if summary is None or not isinstance(summary.get("pagination"), dict):
                raise ValueError("Missing log completion summary")
            pagination = summary["pagination"]
            if pagination.get("hasMore") is False:
                return Check(
                    "logs",
                    not failures,
                    "; ".join(failures) or "No 5xx in the last 15 minutes",
                )
            cursor = pagination.get("next")
            if (
                pagination.get("hasMore") is not True
                or not isinstance(cursor, str)
                or not cursor.strip()
                or cursor in cursors
            ):
                raise ValueError("Invalid pagination")
            cursors.add(cursor)
            # The CLI cursor carries the original project, team, filter and time window.
            # --query/--project/--since conflict with --next and must not be repeated.
            command = ["vercel", "logs", "requests", "--next", cursor, "--limit", "1000", "--json"]
        return Check("logs", False, "Request logs incomplete (10-page limit)")
    except Exception:
        return Check("logs", False, "Request logs unavailable or schema unrecognized")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="https://meta-smb-gtm.vercel.app")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--logs", action="store_true")
    parser.add_argument("--skip-oauth", action="store_true")
    parser.add_argument("--watchlist", choices=("on", "off"), default="off")
    parser.add_argument("--cron", choices=("off", "on"), default="off")
    parser.add_argument("--research", choices=("off", "on"), default="off")
    parser.add_argument("--lifecycle", choices=("off", "on"), default="off")
    parser.add_argument("--transport", choices=("http", "vercel"), default="http")
    args = parser.parse_args()
    base = args.base.rstrip("/")
    url = urlsplit(base)
    if (
        url.scheme not in {"http", "https"}
        or not url.hostname
        or url.username
        or url.password
        or url.query
        or url.fragment
        or url.path
    ):
        parser.error(
            "--base must be an HTTP(S) origin without credentials, path, query or fragment"
        )
    if args.skip_oauth and url.hostname not in {"127.0.0.1", "localhost", "::1"}:
        parser.error("--skip-oauth is only allowed on loopback")
    transport = Transport(base, args.transport)
    checks = check_surfaces(transport) + check_api(
        transport, args.watchlist, args.skip_oauth, args.cron, args.research, args.lifecycle
    )
    if args.logs:
        checks.append(check_logs())
    ok = all(check.ok for check in checks)
    if args.json:
        print(json.dumps({"ok": ok, "checks": [asdict(check) for check in checks]}))
    else:
        for check in checks:
            print(f"{'PASS' if check.ok else 'FAIL'}  {check.name:17} {check.detail}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
