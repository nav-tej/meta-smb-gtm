"""Offline release-check CLI contracts against the real app, with in-memory mutations."""

from __future__ import annotations

import copy
import json
import re
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx
import pytest
import uvicorn
from fastapi import Request, Response
from fastapi.responses import JSONResponse

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "release_check.py"
CHECKS = {
    "pages",
    "assets",
    "versions",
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
}
SECRET_STATE = "fixture-private-oauth-state"
SECRET_CHALLENGE = "fixture-private-code-challenge"

# The checker runs unchanged, but cannot accidentally follow an OAuth redirect off-host.
# This process does not import application configuration or read dotenv files.
CHILD = """
import runpy, socket, sys
original_connect = socket.socket.connect
def local_connect(sock, address):
    if not isinstance(address, tuple) or address[0] != '127.0.0.1':
        print('FORBIDDEN_EXTERNAL_CONNECTION', file=sys.stderr)
        raise AssertionError('Only the fixture server may be contacted')
    return original_connect(sock, address)
socket.socket.connect = local_connect
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name='__main__')
"""


@pytest.fixture
def release_server(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[Callable[..., tuple[str, list[str]]]]:
    """Serve copied app routes; no static file, global route, or durable state mutations."""
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("DEMO_KEY", "")
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "outputs"))
    monkeypatch.setenv("WATCHLIST_AUTO_CHECK_ENABLED", "false")
    monkeypatch.setenv("CRON_SECRET", "")
    from src.api import accounts, intel
    from src.api.main import app
    from src.clients.meta import MetaClient
    from src.config import get_settings
    from src.services import competitor_intel, scan_guard

    get_settings.cache_clear()
    external_calls: list[str] = []

    async def forbidden(*args: Any, **kwargs: Any) -> Any:
        external_calls.append("provider_or_crawl")
        raise AssertionError("Release checks must not call providers or crawl")

    async def snapshot(account: Any) -> dict[str, Any]:
        return {"configured": True, "user": None}

    async def resolve_account(*args: Any, **kwargs: Any) -> None:
        return None

    monkeypatch.setattr(intel, "load_workspace", forbidden)
    monkeypatch.setattr(intel, "save_workspace", forbidden)
    monkeypatch.setattr(accounts, "snapshot", snapshot)
    monkeypatch.setattr(accounts, "resolve_account", resolve_account)
    monkeypatch.setattr(httpx.AsyncClient, "send", forbidden)
    monkeypatch.setattr(competitor_intel.CompetitorIntelService, "analyze", forbidden)
    monkeypatch.setattr(scan_guard, "crawl", forbidden)
    for name in ("chat_structured", "generate_image", "generate_image_workflow", "segment_image"):
        if hasattr(MetaClient, name):
            monkeypatch.setattr(MetaClient, name, forbidden)

    servers: list[tuple[uvicorn.Server, threading.Thread, socket.socket]] = []

    def start(
        mutation: str = "",
        *,
        oauth: str = "valid",
        watchlist_status: int | None = None,
        watchlist_on: bool = False,
        cron_on: bool = False,
        lifecycle_on: bool = False,
    ) -> tuple[str, list[str]]:
        monkeypatch.setenv("WATCHLIST_AUTO_CHECK_ENABLED", str(watchlist_on).lower())
        monkeypatch.setenv("CRON_SECRET", "local-checker-fixture-secret" if cron_on else "")
        monkeypatch.setenv("LIFECYCLE_EMAIL_ENABLED", str(lifecycle_on).lower())
        monkeypatch.setenv("EMAIL_LINK_SECRET", "local-lifecycle-test-signing-secret")
        get_settings.cache_clear()
        fixture_app = copy.copy(app)
        fixture_app.router = copy.copy(app.router)
        fixture_app.router.routes = list(app.router.routes)
        # A shallow-copied router retains its original bound dispatch method.
        fixture_app.router.middleware_stack = fixture_app.router.app
        fixture_app.user_middleware = list(app.user_middleware)
        fixture_app.middleware_stack = None
        if mutation == "missing_progress":
            fixture_app.router.routes = [
                route
                for route in fixture_app.router.routes
                if getattr(route, "path", None) != "/progress"
            ]
        elif mutation == "missing_profile":
            fixture_app.router.routes = [
                route
                for route in fixture_app.router.routes
                if getattr(route, "path", None) != "/profile"
            ]

        async def start_google(request: Request, response: Response, next_path: str | None) -> str:
            callback = str(request.base_url).rstrip("/") + "/api/v1/account/oauth/google/callback"
            if oauth == "wrong_callback":
                callback = "https://wrong.example/api/v1/account/oauth/google/callback"
            host = "accounts.google.com" if oauth != "wrong_host" else "wrong.example"
            response.set_cookie("muse_oauth_state", SECRET_STATE)
            return f"https://{host}/o/oauth2/v2/auth?" + urlencode(
                {
                    "redirect_uri": callback,
                    "state": SECRET_STATE,
                    "code_challenge": SECRET_CHALLENGE,
                    "code_challenge_method": "S256",
                    "response_type": "code",
                }
            )

        monkeypatch.setattr(accounts, "start_google_oauth", start_google)
        requests: list[str] = []

        @fixture_app.middleware("http")
        async def mutate(request: Request, call_next: Any) -> Response:
            path = request.url.path
            requests.append(f"{request.method} {path}")
            if path in {
                "/api/v1/monitor/run",
                "/api/v1/digest/send",
                "/api/v1/watchlist/run",
                "/api/v1/youtube/purge",
                "/api/v1/lifecycle/run",
            }:
                assert request.method == "GET"
                assert not request.headers.get("authorization")
                assert request.headers.get("user-agent") == "Muse-Release-Check/1.0"
            if mutation.startswith("cron_") and path in {
                "/api/v1/monitor/run",
                "/api/v1/digest/send",
                "/api/v1/youtube/purge",
                "/api/v1/lifecycle/run",
            }:
                return Response(status_code=int(mutation.removeprefix("cron_")))
            if (
                mutation.startswith("youtube_")
                and path == "/api/v1/seller-memory/sources/youtube-channel"
            ):
                assert request.method == "POST"
                return Response(status_code=int(mutation.removeprefix("youtube_")))
            if path == "/api/v1/profile/confirm":
                assert request.method == "POST"
                assert not request.headers.get("authorization")
                assert not request.headers.get("cookie")
                assert await request.json() == {
                    "entry_ids": [],
                    "expected_owner": "release-check-signed-out",
                    "expected_version": 0,
                }
                origin = request.headers.get("origin")
                assert origin in {
                    str(request.base_url).rstrip("/"),
                    "https://release-check.example.invalid",
                }
                prefix = (
                    "cross_confirm_"
                    if origin == "https://release-check.example.invalid"
                    else "confirm_"
                )
                if mutation.startswith(prefix):
                    return Response(status_code=int(mutation.removeprefix(prefix)))
            if path == "/api/v1/market":
                assert request.method == "GET"
                assert not request.headers.get("cookie")
                if mutation.startswith("market_"):
                    return Response(status_code=int(mutation.removeprefix("market_")))
            if path == "/api/v1/growth-memory":
                assert request.method == "GET"
                assert not request.headers.get("cookie")
                if mutation.startswith("growth_memory_"):
                    return Response(status_code=int(mutation.removeprefix("growth_memory_")))
            if path == "/api/v1/growth-memory/objective":
                assert request.method == "PUT"
                assert request.headers.get("origin") == "https://release-check.example.invalid"
                if mutation.startswith("cross_growth_memory_"):
                    return Response(status_code=int(mutation.removeprefix("cross_growth_memory_")))
            if path == "/api/v1/voice/profile" and request.method == "PUT":
                assert not request.headers.get("cookie")
                cross = request.headers.get("origin") == "https://release-check.example.invalid"
                prefix = "cross_voice_profile_" if cross else "voice_profile_"
                if mutation.startswith(prefix):
                    return Response(status_code=int(mutation.removeprefix(prefix)))
            if path == "/api/v1/voice/feedback" and request.method == "POST":
                assert not request.headers.get("cookie")
                cross = request.headers.get("origin") == "https://release-check.example.invalid"
                prefix = "cross_voice_feedback_" if cross else "voice_feedback_"
                if mutation.startswith(prefix):
                    return Response(status_code=int(mutation.removeprefix(prefix)))
            if path == "/api/v1/campaigns":
                assert not request.headers.get("authorization")
                assert not request.headers.get("cookie")
                if request.method == "GET" and mutation.startswith("campaigns_"):
                    return Response(status_code=int(mutation.removeprefix("campaigns_")))
                if request.method == "POST":
                    assert request.headers.get("origin") == "https://release-check.example.invalid"
                    if mutation.startswith("cross_campaigns_"):
                        return Response(status_code=int(mutation.removeprefix("cross_campaigns_")))
            if path == "/api/v1/campaigns/cmp_000000000000":
                assert request.method == "PATCH"
                assert not request.headers.get("cookie")
                assert request.headers.get("origin") != "https://release-check.example.invalid"
                if mutation.startswith("update_campaign_"):
                    return Response(status_code=int(mutation.removeprefix("update_campaign_")))
            if path == "/api/v1/campaigns/cmp_000000000000/destinations":
                assert request.method == "POST"
                assert request.headers.get("origin") == "https://release-check.example.invalid"
                if mutation.startswith("cross_destinations_"):
                    return Response(status_code=int(mutation.removeprefix("cross_destinations_")))
            if path == "/api/v1/campaigns/cmp_000000000000/posts":
                assert request.method == "POST"
                assert not request.headers.get("cookie")
                if (
                    mutation.startswith("campaign_posts_")
                    and request.headers.get("origin") != "https://release-check.example.invalid"
                ):
                    return Response(status_code=int(mutation.removeprefix("campaign_posts_")))
                if (
                    mutation.startswith("cross_posts_")
                    and request.headers.get("origin") == "https://release-check.example.invalid"
                ):
                    return Response(status_code=int(mutation.removeprefix("cross_posts_")))
            if path == "/api/v1/starter-posts":
                assert request.method == "POST"
                assert not request.headers.get("cookie")
                cross = request.headers.get("origin") == "https://release-check.example.invalid"
                prefix = "cross_starter_" if cross else "starter_posts_"
                if mutation.startswith(prefix):
                    return Response(status_code=int(mutation.removeprefix(prefix)))
            if mutation.startswith("checkin_") and path == "/api/v1/checkin":
                return Response(status_code=int(mutation.removeprefix("checkin_")))
            if mutation.startswith("research_") and path == "/api/v1/setup/market":
                assert request.method == "POST"
                return Response(status_code=int(mutation.removeprefix("research_")))
            if mutation.startswith("code_") and path == "/api/v1/account/verify-code":
                assert request.method == "POST"
                assert not request.headers.get("origin")
                return Response(status_code=int(mutation.removeprefix("code_")))
            if mutation.startswith("remove_") and path == "/api/v1/competitors/saved/remove":
                assert request.method == "POST"
                assert await request.json() == {"urls": ["https://example.com"]}
                return Response(status_code=int(mutation.removeprefix("remove_")))
            if mutation.startswith("saved_") and path == "/api/v1/competitors/saved":
                assert request.method == "PUT"
                return Response(status_code=int(mutation.removeprefix("saved_")))
            if mutation == "guard_200" and path == "/api/v1/analyze-competitors":
                assert request.method == "POST"
                return JSONResponse({"unexpected_success": True})
            if mutation == "broken_asset" and path == "/static/account.js":
                return Response(status_code=404)
            if mutation == "auth_unconfigured" and path == "/api/v1/account/me":
                return JSONResponse({"configured": False, "user": None})
            if mutation == "auth_user" and path == "/api/v1/account/me":
                return JSONResponse({"configured": True, "user": {"id": "fixture-user"}})
            if watchlist_status is not None and path == "/api/v1/watchlist/run":
                return Response(status_code=watchlist_status)
            response = await call_next(request)
            if path == "/today" and mutation in {"script_version", "missing_link"}:
                body = b"".join([chunk async for chunk in response.body_iterator]).decode()
                if mutation == "script_version":
                    body, count = re.subn(
                        r'(/static/account\.js\?v=)[^"\s]+',
                        r"\g<1>fixture-stale-version",
                        body,
                        count=1,
                    )
                    assert count == 1, "Fixture must mutate an existing shared script"
                else:
                    body += '<a href="/release-fixture-missing-page">Broken page</a>'
                headers = dict(response.headers)
                headers.pop("content-length", None)
                return Response(body, status_code=response.status_code, headers=headers)
            return response

        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        config = uvicorn.Config(fixture_app, log_level="error", lifespan="off", access_log=False)
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        servers.append((server, thread, listener))
        thread.start()
        deadline = time.monotonic() + 10
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert server.started, "Local fixture server did not start"
        return f"http://127.0.0.1:{listener.getsockname()[1]}", requests

    yield start
    for server, thread, listener in servers:
        server.should_exit = True
        thread.join(timeout=10)
        listener.close()
        assert not thread.is_alive(), "Fixture server did not stop"
    assert external_calls == [], "Checker reached a provider or crawler"


def run_check(
    base: str,
    *,
    skip_oauth: bool = True,
    json_output: bool = True,
    watchlist: str = "off",
    cron: str | None = None,
    lifecycle: str = "off",
) -> subprocess.CompletedProcess[str]:
    assert SCRIPT.is_file(), (
        "Parent must finish scripts/release_check.py before running these tests"
    )
    command = [
        sys.executable,
        "-B",
        "-c",
        CHILD,
        str(SCRIPT),
        "--base",
        base,
        "--transport",
        "http",
        "--watchlist",
        watchlist,
    ]
    command += ["--lifecycle", lifecycle]
    if json_output:
        command.append("--json")
    if skip_oauth:
        command.append("--skip-oauth")
    if cron is not None:
        command += ["--cron", cron]
    result = subprocess.run(
        command,
        cwd=ROOT,
        env={
            "DEMO_MODE": "true",
            "META_MODEL_API_KEY": "",
            "DEMO_KEY": "",
            "PYTHONIOENCODING": "utf-8",
        },
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert "FORBIDDEN_EXTERNAL_CONNECTION" not in result.stderr, result.stderr
    return result


def report(result: subprocess.CompletedProcess[str]) -> dict[str, dict[str, Any]]:
    data = json.loads(result.stdout)
    assert isinstance(data["ok"], bool)
    assert isinstance(data["checks"], list)
    checks = {item["name"]: item for item in data["checks"]}
    assert set(checks) == CHECKS
    assert len(checks) == len(data["checks"])
    for item in checks.values():
        assert isinstance(item["ok"], bool)
        assert isinstance(item["detail"], str)
    assert data["ok"] == all(item["ok"] for item in checks.values())
    assert result.returncode == (0 if data["ok"] else 1), result.stderr
    return checks


def test_release_check_passes_real_app(release_server: Callable[..., Any]) -> None:
    base, requests = release_server()
    result = run_check(base)
    checks = report(result)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "skipped" in checks["oauth"]["detail"].lower()
    assert "GET /api/v1/account/oauth/google" not in requests
    assert requests.count("POST /api/v1/profile/confirm") == 2
    assert "GET /api/v1/campaigns" in requests and "POST /api/v1/campaigns" in requests
    assert "GET /api/v1/market" in requests
    assert "PATCH /api/v1/campaigns/cmp_000000000000" in requests
    assert "POST /api/v1/campaigns/cmp_000000000000/destinations" in requests
    assert requests.count("POST /api/v1/campaigns/cmp_000000000000/posts") == 2
    assert "POST /api/v1/competitors/saved/remove" in requests
    assert "POST /api/v1/analyze-competitors" in requests
    assert "GET /api/v1/watchlist/run" in requests
    for page in ("/progress", "/profile", "/today", "/create", "/portal", "/api/v1/health"):
        assert f"GET {page}" in requests


@pytest.mark.parametrize(
    ("mutation", "failed_check"),
    [
        ("missing_progress", "pages"),
        ("missing_profile", "pages"),
        ("script_version", "versions"),
        ("guard_200", "ad_library"),
        ("missing_link", "pages"),
        ("broken_asset", "assets"),
        ("auth_unconfigured", "account"),
        ("auth_user", "account"),
        ("saved_200", "saved_competitor"),
        ("saved_500", "saved_competitor"),
        ("remove_200", "remove_competitor"),
        ("remove_500", "remove_competitor"),
        ("youtube_200", "youtube_channel"),
        ("youtube_500", "youtube_channel"),
        ("code_200", "cross_site_code"),
        ("code_500", "cross_site_code"),
        ("research_200", "setup_research"),
        ("research_401", "setup_research"),
        ("confirm_200", "profile_confirm"),
        ("confirm_403", "profile_confirm"),
        ("confirm_500", "profile_confirm"),
        ("cross_confirm_200", "cross_site_profile_confirm"),
        ("cross_confirm_401", "cross_site_profile_confirm"),
        ("cross_confirm_500", "cross_site_profile_confirm"),
        ("campaigns_200", "campaigns"),
        ("campaigns_500", "campaigns"),
        ("cross_campaigns_200", "cross_site_campaigns"),
        ("cross_campaigns_401", "cross_site_campaigns"),
        ("update_campaign_200", "campaign_update"),
        ("update_campaign_500", "campaign_update"),
        ("cross_destinations_200", "cross_site_destinations"),
        ("cross_destinations_401", "cross_site_destinations"),
        ("campaign_posts_200", "campaign_posts"),
        ("campaign_posts_500", "campaign_posts"),
        ("cross_posts_200", "cross_site_campaign_posts"),
        ("cross_posts_401", "cross_site_campaign_posts"),
        ("starter_posts_200", "starter_posts"),
        ("starter_posts_500", "starter_posts"),
        ("cross_starter_200", "cross_site_starter_posts"),
        ("cross_starter_401", "cross_site_starter_posts"),
        ("market_200", "market"),
        ("market_500", "market"),
    ],
)
def test_release_mutations_fail_correct_check(
    release_server: Callable[..., Any], mutation: str, failed_check: str
) -> None:
    base, _ = release_server(mutation)
    result = run_check(base)
    checks = report(result)
    assert result.returncode == 1, result.stdout
    assert checks[failed_check]["ok"] is False, result.stdout
    assert {name for name, check in checks.items() if not check["ok"]} == {failed_check}


@pytest.mark.parametrize("status", [200, 500])
def test_watchlist_unsafe_status_fails(release_server: Callable[..., Any], status: int) -> None:
    base, _ = release_server(watchlist_status=status)
    result = run_check(base)
    checks = report(result)
    assert result.returncode == 1, result.stdout
    assert checks["watchlist"]["ok"] is False


@pytest.mark.parametrize("oauth", ["valid", "wrong_host", "wrong_callback"])
@pytest.mark.parametrize("json_output", [True, False])
def test_oauth_validates_redirect_and_never_prints_secrets(
    release_server: Callable[..., Any], oauth: str, json_output: bool
) -> None:
    base, requests = release_server(oauth=oauth)
    result = run_check(base, skip_oauth=False, json_output=json_output)
    assert result.returncode == (0 if oauth == "valid" else 1), result.stdout + result.stderr
    if json_output:
        checks = report(result)
        assert checks["oauth"]["ok"] is (oauth == "valid")
    else:
        assert "PASS" in result.stdout
        if oauth != "valid":
            assert "FAIL" in result.stdout
    assert "GET /api/v1/account/oauth/google" in requests
    assert "GET /api/v1/account/oauth/google/callback" not in requests
    for secret in (SECRET_STATE, SECRET_CHALLENGE, "muse_oauth_state"):
        assert secret not in result.stdout + result.stderr


@pytest.mark.parametrize(("mode", "status"), [("off", 401), ("on", 404)])
def test_watchlist_wrong_mode_fails(
    release_server: Callable[..., Any], mode: str, status: int
) -> None:
    base, _ = release_server(watchlist_status=status, cron_on=True)
    checks = report(run_check(base, watchlist=mode, cron="on"))
    assert checks["watchlist"]["ok"] is False


def test_watchlist_on_refuses_without_secret(release_server: Callable[..., Any]) -> None:
    base, requests = release_server(watchlist_on=True)
    result = run_check(base, watchlist="on")
    checks = report(result)
    assert result.returncode == 0, result.stdout
    assert checks["watchlist"]["ok"] is True
    assert "PUT /api/v1/competitors/saved" in requests


@pytest.fixture
def checker() -> dict[str, Any]:
    import runpy

    return runpy.run_path(str(SCRIPT), run_name="release_check_tests")


def test_vercel_transport_keeps_status_and_never_follows_redirects(
    checker: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    commands = []

    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        commands.append(command)
        assert kwargs["capture_output"] is True
        return subprocess.CompletedProcess(
            command,
            0,
            b"HTTP/1.1 200 Connection established\r\n\r\n"
            b"HTTP/2 302 Found\r\nLocation: https://accounts.google.com/?state=private\r\n"
            b"Set-Cookie: secret=private\r\n\r\n",
        )

    monkeypatch.setattr(subprocess, "run", run)
    # This reserved local name is never resolved: the CLI process is fully mocked.
    transport = checker["Transport"]("https://preview.example.test", "vercel")
    reply = transport.request("/api/v1/account/oauth/google")
    assert reply.status == 302
    command = commands[0]
    assert command[:5] == [
        "vercel",
        "curl",
        "/api/v1/account/oauth/google",
        "--deployment",
        "https://preview.example.test",
    ]
    assert command[command.index("--max-redirs") + 1] == "0"
    assert "--location" not in command
    assert "--include" in command


@pytest.mark.parametrize(
    "outcomes,expected_calls,expected_status",
    [
        (["timeout", "200"], 2, 200),
        (["timeout", "timeout"], 2, None),
        (["500"], 1, 500),
        (["invalid", "200"], 2, 200),
        (["oserror", "200"], 2, 200),
        (["nonzero", "200"], 2, 200),
        (["nonzero_status"], 1, 403),
    ],
)
def test_vercel_transport_retries_only_without_http_status(
    checker: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    outcomes: list[str],
    expected_calls: int,
    expected_status: int | None,
) -> None:
    calls = []
    sleeps = []

    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        calls.append(command)
        outcome = outcomes[len(calls) - 1]
        if outcome == "timeout":
            raise subprocess.TimeoutExpired(command, 30)
        if outcome == "invalid":
            return subprocess.CompletedProcess(command, 0, b"not an HTTP response")
        if outcome == "oserror":
            raise OSError("spawn failed")
        if outcome == "nonzero":
            return subprocess.CompletedProcess(command, 1, b"curl failed")
        if outcome == "nonzero_status":
            return subprocess.CompletedProcess(command, 1, b"HTTP/2 403 Forbidden\r\n\r\n")
        return subprocess.CompletedProcess(command, 0, f"HTTP/2 {outcome} Test\r\n\r\n".encode())

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(checker["time"], "sleep", sleeps.append)
    transport = checker["Transport"]("https://preview.example.test", "vercel")
    if expected_status is None:
        with pytest.raises(ValueError, match="request failed"):
            transport.request("/static/test.css")
    else:
        assert transport.request("/static/test.css").status == expected_status
    assert len(calls) == expected_calls
    assert sleeps == ([1] if expected_calls == 2 else [])


@pytest.mark.parametrize("accepted", [False, True])
def test_checker_mutations_all_expect_refusal(checker: dict[str, Any], accepted: bool) -> None:
    from types import SimpleNamespace

    # Each entry is a method/path actually sent by check_api, with its refusal status.
    refusals = {
        ("POST", "/api/v1/analyze-competitors"): 422,
        ("PUT", "/api/v1/competitors/saved"): 401,
        ("POST", "/api/v1/seller-memory/sources/youtube-channel"): 401,
        ("POST", "/api/v1/account/verify-code"): 403,
        ("POST", "/api/v1/profile/confirm"): 401,
        ("PATCH", "/api/v1/campaigns/cmp_000000000000"): 401,
        ("POST", "/api/v1/campaigns/cmp_000000000000/destinations"): 403,
        ("POST", "/api/v1/campaigns/cmp_000000000000/posts"): 401,
        ("POST", "/api/v1/campaigns"): 403,
        ("POST", "/api/v1/starter-posts"): 401,
        ("POST", "/api/v1/setup/market"): 404,
        ("POST", "/api/v1/competitors/saved/remove"): 401,
        ("PUT", "/api/v1/growth-memory/objective"): 403,
        ("PUT", "/api/v1/voice/profile"): 401,
        ("POST", "/api/v1/voice/feedback"): 401,
    }
    # Also sent from another site, where the refusal is 403.
    cross_site_too = {
        "/api/v1/campaigns/cmp_000000000000/posts",
        "/api/v1/starter-posts",
        "/api/v1/voice/profile",
        "/api/v1/voice/feedback",
    }
    mutation_checks = {
        "ad_library",
        "saved_competitor",
        "youtube_channel",
        "cross_site_code",
        "profile_confirm",
        "cross_site_profile_confirm",
        "campaign_update",
        "campaign_posts",
        "cross_site_campaign_posts",
        "starter_posts",
        "cross_site_starter_posts",
        "cross_site_destinations",
        "cross_site_campaigns",
        "setup_research",
        "remove_competitor",
        "cross_site_growth_memory",
        "voice_profile_update",
        "cross_site_voice_profile",
        "voice_feedback",
        "cross_site_voice_feedback",
    }

    sent = []
    base = "https://preview.example.test"

    def request(path: str, method: str = "GET", data: object = None, **kwargs: Any) -> Any:
        if method in {"POST", "PATCH", "DELETE", "PUT"}:
            sent.append((method, path))
            assert (method, path) in refusals
            status = 200 if accepted else refusals[(method, path)]
            if path == "/api/v1/profile/confirm" and kwargs.get("origin") != base:
                status = 200 if accepted else 403
            if path in cross_site_too and kwargs.get("origin") != base:
                status = 200 if accepted else 403
            body = (
                json.dumps({"detail": checker["SOCIAL_REFUSAL"]}).encode()
                if path == "/api/v1/analyze-competitors"
                else b"{}"
            )
            return checker["Reply"](status, {}, body)
        return checker["Reply"](404, {}, b"{}")

    transport = SimpleNamespace(base=base, request=request)
    checks = {c.name: c for c in checker["check_api"](transport, "off", True)}
    assert set(sent) == set(refusals)
    assert all(checks[name].ok is not accepted for name in mutation_checks)


@pytest.mark.parametrize("status", [401, 404, 422, 500])
def test_transport_parses_expected_http_errors(checker: dict[str, Any], status: int) -> None:
    raw = f"HTTP/2 {status} Response\r\nContent-Type: application/json\r\n\r\n{{}}".encode()
    reply = checker["parse_http"](raw)
    assert reply.status == status
    assert reply.data() == {}


@pytest.mark.parametrize(
    ("payload", "ok", "detail"),
    [
        ("[]", True, "No 5xx"),
        ('[{"statusCode":200,"path":"/"}]', True, "No 5xx"),
        ('{"statusCode":500,"method":"GET","path":"/users/alice"}', False, "GET /[redacted]"),
        ('{"statusCode":503,"method":"GET","path":"/today?token=private"}', False, "GET /today"),
        (
            '{"statusCode":500,"method":"POST","path":"/api/users/alice@example.test"}',
            False,
            "POST /[redacted]",
        ),
        ('{"email":"private@example.test"}', False, "schema unrecognized"),
        ("not json containing private", False, "schema unrecognized"),
    ],
)
def test_logs_fail_closed_and_redact(
    checker: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    payload: str,
    ok: bool,
    detail: str,
) -> None:
    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        assert command == [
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
            "--environment",
            "production",
            "--limit",
            "1000",
            "--json",
        ]
        # Flat legacy fixtures still test redaction, with an explicit completed window.
        try:
            entries = json.loads(payload)
            if not isinstance(entries, list):
                entries = [entries]
            entries.append({"type": "summary", "pagination": {"hasMore": False}})
            output = json.dumps(entries)
        except ValueError:
            output = payload
        return subprocess.CompletedProcess(command, 0, output)

    monkeypatch.setattr(subprocess, "run", run)
    result = checker["check_logs"]()
    assert result.ok is ok
    assert detail in result.detail
    assert "private" not in result.detail
    assert "alice" not in result.detail


def test_oauth_unknown_parameters_not_echoed(checker: dict[str, Any]) -> None:
    from types import SimpleNamespace

    callback = "http://localhost/api/v1/account/oauth/google/callback"
    location = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(
        {
            "redirect_uri": callback,
            "state": SECRET_STATE,
            "code_challenge": SECRET_CHALLENGE,
            "login_hint": "private@example.test",
            "unknown": "private-token",
        }
    )
    transport = SimpleNamespace(
        base="http://localhost",
        request=lambda path: checker["Reply"](302, {"location": location}, b""),
    )
    result = checker["check_oauth"](transport)
    assert result.ok
    for private in (SECRET_STATE, SECRET_CHALLENGE, "private", "login_hint", "state"):
        assert private not in result.detail


@pytest.mark.parametrize(
    ("records", "ok"),
    [
        (
            [
                {"type": "request", "data": {"httpStatus": 200, "requestPath": "/"}},
                {"type": "summary", "pagination": {"hasMore": False}, "excludedIntervals": []},
            ],
            True,
        ),
        (
            [
                {
                    "type": "request",
                    "data": {
                        "httpStatus": 503,
                        "requestMethod": "GET",
                        "requestPath": "/today?private=token",
                    },
                },
                {"type": "summary", "pagination": {"hasMore": False}, "excludedIntervals": []},
            ],
            False,
        ),
        ([{"type": "summary", "pagination": {"hasMore": True}}], False),
        ([{"type": "summary", "excludedIntervals": [{"start": "private"}]}], False),
        ([{"type": "warning", "message": "private"}], False),
    ],
)
def test_logs_current_cli_ndjson(
    checker: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    records: list[dict[str, Any]],
    ok: bool,
) -> None:
    payload = "\n".join(json.dumps(record) for record in records)
    monkeypatch.setattr(
        subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess(args[0], 0, payload)
    )
    result = checker["check_logs"]()
    assert result.ok is ok
    assert "private" not in result.detail
    if any(record.get("data", {}).get("httpStatus") == 503 for record in records):
        assert result.detail == "GET /today"


@pytest.mark.parametrize("second_page_error", [False, True])
def test_logs_pages_follow_cursor(
    checker: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    second_page_error: bool,
) -> None:
    commands: list[list[str]] = []
    cursor = "fixture-private-pagination-cursor"

    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        assert command[command.index("--limit") + 1] == "1000"
        if len(commands) == 1:
            assert command[command.index("--query") + 1] == "httpStatus >= 500"
            assert command[command.index("--environment") + 1] == "production"
            assert "--next" not in command
            records = [
                {
                    "type": "summary",
                    "recordsReturned": 0,
                    "pagination": {"hasMore": True, "next": cursor},
                    "excludedIntervals": [],
                }
            ]
        else:
            assert command == [
                "vercel",
                "logs",
                "requests",
                "--next",
                cursor,
                "--limit",
                "1000",
                "--json",
            ]
            records = (
                [
                    {
                        "type": "request",
                        "data": {
                            "httpStatus": 503,
                            "requestMethod": "POST",
                            "requestPath": "/api/v1/competitors/saved/remove?token=private",
                            "email": "private@example.test",
                            "cookie": "private",
                        },
                    }
                ]
                if second_page_error
                else []
            )
            records.append(
                {
                    "type": "summary",
                    "recordsReturned": len(records),
                    "pagination": {"hasMore": False},
                    "excludedIntervals": [],
                }
            )
        return subprocess.CompletedProcess(
            command, 0, "\n".join(json.dumps(record) for record in records)
        )

    monkeypatch.setattr(subprocess, "run", run)
    result = checker["check_logs"]()
    assert len(commands) == 2
    assert result.ok is (not second_page_error)
    assert result.detail == (
        "POST /api/v1/competitors/saved/remove"
        if second_page_error
        else "No 5xx in the last 15 minutes"
    )
    assert "private" not in result.detail


def test_logs_filtered_empty_window_passes(
    checker: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        assert command[command.index("--query") + 1] == "httpStatus >= 500"
        return subprocess.CompletedProcess(
            command,
            0,
            json.dumps(
                {
                    "type": "summary",
                    "recordsReturned": 0,
                    "pagination": {"hasMore": False},
                    "excludedIntervals": [],
                }
            ),
        )

    monkeypatch.setattr(subprocess, "run", run)
    assert checker["check_logs"]().ok is True


def test_logs_more_than_ten_pages_fails_closed(
    checker: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    commands = []

    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        return subprocess.CompletedProcess(
            command,
            0,
            json.dumps(
                {
                    "type": "summary",
                    "recordsReturned": 0,
                    "pagination": {"hasMore": True, "next": f"private-cursor-{len(commands)}"},
                    "excludedIntervals": [],
                }
            ),
        )

    monkeypatch.setattr(subprocess, "run", run)
    result = checker["check_logs"]()
    assert result.ok is False
    assert "10-page limit" in result.detail
    assert len(commands) == 10
    assert "private" not in result.detail


@pytest.mark.parametrize(
    "defect", ["missing_cursor", "repeated_cursor", "missing_summary", "cli_failure"]
)
def test_logs_incomplete_pages_fail_closed(
    checker: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    defect: str,
) -> None:
    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        pagination = {"hasMore": True}
        if defect == "repeated_cursor":
            pagination["next"] = "fixture-private-cursor"
        records = {"type": "summary", "pagination": pagination}
        return subprocess.CompletedProcess(
            command,
            1 if defect == "cli_failure" else 0,
            "" if defect == "missing_summary" else json.dumps(records),
            "private diagnostic",
        )

    monkeypatch.setattr(subprocess, "run", run)
    result = checker["check_logs"]()
    assert result.ok is False
    assert "private" not in result.detail


@pytest.mark.parametrize("status", [200, 302, 403, 404, 500, 503])
def test_scheduled_job_checks_reject_success_redirect_or_server_error(
    release_server: Callable[..., Any], status: int
) -> None:
    base, requests = release_server(f"cron_{status}", cron_on=True)
    checks = report(run_check(base, cron="on"))
    assert checks["monitor_cron"]["ok"] is False
    assert checks["digest_cron"]["ok"] is False
    assert checks["youtube_purge_cron"]["ok"] is False
    assert "GET /api/v1/monitor/run" in requests
    assert "GET /api/v1/digest/send" in requests


def test_vercel_scheduled_probes_clear_credentials_and_set_ordinary_agent(
    checker: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        assert command[2] in {"/api/v1/monitor/run", "/api/v1/digest/send"}
        assert "Authorization:" in command
        assert "User-Agent: Muse-Release-Check/1.0" in command
        assert all(
            "vercel-cron" not in part.lower() and "bearer " not in part.lower() for part in command
        )
        assert command[command.index("--") + 1] == "--disable"
        assert command[command.index("--request") + 1] == "GET"
        assert command[command.index("--max-redirs") + 1] == "0"
        return subprocess.CompletedProcess(command, 0, b"HTTP/2 401 Unauthorized\r\n\r\n{}")

    monkeypatch.setattr(subprocess, "run", run)
    transport = checker["Transport"]("https://hosted-fixture.invalid", "vercel")
    assert transport.request("/api/v1/monitor/run").status == 401
    assert transport.request("/api/v1/digest/send").status == 401


@pytest.mark.parametrize(
    ("cron", "watchlist"), [("off", "off"), ("off", "on"), ("on", "off"), ("on", "on")]
)
def test_cron_and_watchlist_modes_compose_without_enabling_disabled_jobs(
    release_server: Callable[..., Any],
    cron: str,
    watchlist: str,
) -> None:
    base, requests = release_server(cron_on=cron == "on", watchlist_on=watchlist == "on")
    result = run_check(base, cron=cron, watchlist=watchlist)
    assert result.returncode == 0, result.stdout + result.stderr
    checks = report(result)
    assert all(
        checks[name]["ok"]
        for name in ("monitor_cron", "digest_cron", "youtube_purge_cron", "watchlist")
    )
    assert "GET /api/v1/monitor/run" in requests and "GET /api/v1/digest/send" in requests


@pytest.mark.parametrize("status", [200, 302, 401, 403, 500, 503])
def test_cron_off_rejects_success_mismatch_and_5xx(
    release_server: Callable[..., Any],
    status: int,
) -> None:
    base, _ = release_server(f"cron_{status}")
    checks = report(run_check(base))
    assert checks["monitor_cron"]["ok"] is False
    assert checks["digest_cron"]["ok"] is False
    assert checks["youtube_purge_cron"]["ok"] is False


@pytest.mark.parametrize("lifecycle", ["off", "on"])
def test_lifecycle_release_check_modes(release_server: Callable[..., Any], lifecycle: str) -> None:
    base, requests = release_server(cron_on=True, lifecycle_on=lifecycle == "on")
    result = run_check(base, cron="on", lifecycle=lifecycle)
    assert result.returncode == 0, result.stdout + result.stderr
    checks = report(result)
    assert checks["checkin"]["ok"] and checks["lifecycle_cron"]["ok"]
    assert "GET /api/v1/checkin" in requests
    assert "POST /api/v1/checkin" not in requests


@pytest.mark.parametrize("status", [200, 302, 401, 403, 500, 503])
def test_checkin_release_check_rejects_wrong_status(
    release_server: Callable[..., Any], status: int
) -> None:
    base, _ = release_server(f"checkin_{status}", lifecycle_on=True)
    assert not report(run_check(base, lifecycle="on"))["checkin"]["ok"]


@pytest.mark.parametrize(
    "origin", ["https://preview.example.test", "https://release-check.example.invalid"]
)
def test_vercel_profile_confirm_sends_origin(
    checker: dict[str, Any], monkeypatch: pytest.MonkeyPatch, origin: str
) -> None:
    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        assert command[2] == "/api/v1/profile/confirm"
        assert command[command.index("--request") + 1] == "POST"
        assert f"Origin: {origin}" in command
        assert "Authorization:" in command
        assert "Content-Type: application/json" in command
        assert json.loads(command[command.index("--data") + 1]) == {"entry_ids": []}
        return subprocess.CompletedProcess(command, 0, b"HTTP/2 401 Unauthorized\r\n\r\n{}")

    monkeypatch.setattr(subprocess, "run", run)
    transport = checker["Transport"]("https://preview.example.test", "vercel")
    assert (
        transport.request(
            "/api/v1/profile/confirm", "POST", {"entry_ids": []}, origin=origin
        ).status
        == 401
    )


@pytest.mark.parametrize(
    "name,expected", [("profile_confirm", 401), ("cross_site_profile_confirm", 403)]
)
@pytest.mark.parametrize("status", [200, 302, 401, 403, 404, 422, 500, 503])
def test_profile_confirm_status_contract(
    checker: dict[str, Any], name: str, expected: int, status: int
) -> None:
    from types import SimpleNamespace

    calls = []

    def request(path: str, method: str = "GET", data: object = None, **kwargs: Any) -> Any:
        if path == "/api/v1/profile/confirm":
            calls.append((method, data, kwargs))
            return checker["Reply"](status, {}, b"{}")
        return checker["Reply"](404, {}, b"{}")

    transport = SimpleNamespace(base="http://127.0.0.1", request=request)
    checks = {check.name: check for check in checker["check_api"](transport, "off", True)}
    assert checks[name].ok is (status == expected)
    assert len(calls) == 2
    assert all(method == "POST" and data["entry_ids"] == [] for method, data, _ in calls)
    assert [kwargs["origin"] for _, _, kwargs in calls] == [
        transport.base,
        "https://release-check.example.invalid",
    ]


@pytest.mark.parametrize(
    ("name", "mutation_prefix", "bad_status"),
    [
        ("growth_memory", "growth_memory_", 200),
        ("cross_site_growth_memory", "cross_growth_memory_", 401),
        ("voice_profile_update", "voice_profile_", 200),
        ("cross_site_voice_profile", "cross_voice_profile_", 401),
        ("voice_feedback", "voice_feedback_", 200),
        ("cross_site_voice_feedback", "cross_voice_feedback_", 401),
    ],
)
def test_growth_memory_and_voice_release_checks_reject_wrong_status(
    release_server: Callable[..., Any],
    name: str,
    mutation_prefix: str,
    bad_status: int,
) -> None:
    base, _ = release_server(f"{mutation_prefix}{bad_status}")
    checks = report(run_check(base))
    assert checks[name]["ok"] is False
