"""Scheduled-job and digest readiness checks with no providers, mail or hosted database."""

from __future__ import annotations

import json
import os
import runpy
import shutil
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import AsyncMock
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient

from src.api import monitor as monitor_api
from src.api.main import app
from src.clients import email
from src.config import get_settings
from src.services import alerts, digest_email, watchlist_store

ROOT = Path(__file__).resolve().parents[1]
OFF = "Scheduled jobs are off until the cron secret is set."
ROUTES = ("/api/v1/monitor/run", "/api/v1/digest/send", "/api/v1/watchlist/run")


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize(
    ("secret", "authorization", "status"),
    [
        ("", None, 404),
        ("   ", "Bearer fixture", 404),
        ("fixture", None, 401),
        ("fixture", "Bearer wrong", 401),
        ("fixture", "Basic fixture", 401),
        ("fixture", "Bearer fixture", 200),
    ],
)
def test_scheduled_jobs_require_configured_exact_bearer_before_work(
    monkeypatch: pytest.MonkeyPatch,
    route: str,
    secret: str,
    authorization: str | None,
    status: int,
) -> None:
    monkeypatch.setenv("CRON_SECRET", secret)
    get_settings.cache_clear()
    run = AsyncMock(
        return_value={"run_id": "fixture", "checked_at": "2026-11-28", "trigger": "cron"}
    )
    weekly = AsyncMock(return_value={"due": 0, "sent": 0, "failed": 0, "shops": 0})
    claim = AsyncMock(return_value=[])
    hydrate = AsyncMock()
    monkeypatch.setattr(monitor_api, "_run_or_cooldown", run)
    monkeypatch.setattr(monitor_api.job_leases, "claim_monitor", AsyncMock(return_value=True))
    monkeypatch.setattr(monitor_api.job_leases, "release_monitor", AsyncMock())
    monkeypatch.setattr(digest_email, "run_weekly", weekly)
    monkeypatch.setattr(watchlist_store, "auto_check_enabled", lambda: True)
    monkeypatch.setattr(watchlist_store, "claim_due", claim)
    monkeypatch.setattr("src.services.durable_state.hydrate_monitor", hydrate)
    headers = {"User-Agent": "vercel-cron/1.0"}
    if authorization is not None:
        headers["Authorization"] = authorization
    response = TestClient(app).get(route, headers=headers)
    assert response.status_code == status
    if status == 404:
        assert response.json() == {"detail": OFF}
    expected = 1 if status == 200 else 0
    assert run.await_count + weekly.await_count + claim.await_count == expected
    if status != 200:
        hydrate.assert_not_awaited()


@pytest.mark.parametrize("route", ROUTES)
def test_forged_cron_agent_without_secret_never_runs_job(
    route: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CRON_SECRET", "")
    get_settings.cache_clear()
    forbidden = AsyncMock(side_effect=AssertionError("Scheduler executed without secret"))
    monkeypatch.setattr(monitor_api, "_run_or_cooldown", forbidden)
    monkeypatch.setattr(digest_email, "run_weekly", forbidden)
    monkeypatch.setattr(watchlist_store, "auto_check_enabled", lambda: True)
    monkeypatch.setattr(watchlist_store, "claim_due", forbidden)
    response = TestClient(app).get(route, headers={"User-Agent": "vercel-cron/1.0"})
    assert response.status_code == 404
    forbidden.assert_not_awaited()


@pytest.mark.parametrize("path", ["confirmation", "weekly", "alert"])
@pytest.mark.asyncio
async def test_missing_postal_address_refuses_mail_before_any_work(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    path: str,
) -> None:
    monkeypatch.setenv("EMAIL_POSTAL_ADDRESS", " ")
    monkeypatch.setenv("RESEND_API_KEY", "fictional-test-key")
    monkeypatch.setenv("EMAIL_TOKEN_SECRET", "fictional-test-key")
    monkeypatch.setenv("ALERT_EMAIL", "operator@example.invalid")
    get_settings.cache_clear()
    monkeypatch.setattr(digest_email, "configured", lambda: True)
    send = AsyncMock(side_effect=AssertionError("Mail must not send"))
    rpc = AsyncMock(side_effect=AssertionError("No database work without postal address"))
    monkeypatch.setattr(email, "send", send)
    monkeypatch.setattr(digest_email, "_rpc", rpc)
    if path == "confirmation":
        assert (
            await digest_email.send_confirmation(
                "a@example.invalid", "fixture", ["https://shop.invalid"]
            )
            is False
        )
    elif path == "weekly":
        assert (await digest_email.run_weekly())["sent"] == 0
    else:
        assert await alerts.alert("Fixture alert", "Fixture detail") is False
    send.assert_not_awaited()
    rpc.assert_not_awaited()
    assert "EMAIL_POSTAL_ADDRESS is not set" in caplog.text


class Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []
        self.images: list[dict[str, str | None]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "a" and values.get("href"):
            self.hrefs.append(unescape(values["href"] or ""))
        if tag == "img":
            self.images.append(values)


def test_dry_run_uses_fixtures_and_renders_working_unsubscribe_postal_reply(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    preview = runpy.run_path(
        str(ROOT / "scripts/digest_dry_run.py"), run_name="digest_preview_tests"
    )
    monkeypatch.setattr(sys, "argv", ["digest_dry_run.py", "--output", str(tmp_path)])
    assert preview["main"]() == 0
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert len(manifest) == 6
    settings = preview["PREVIEW_SETTINGS"]
    monkeypatch.setattr(digest_email, "get_settings", lambda: settings)
    rpc = AsyncMock(return_value={"allowed": True})
    monkeypatch.setattr(digest_email, "_rpc", rpc)
    for item in manifest:
        body = (tmp_path / item["html"]).read_text()
        text = (tmp_path / item["text"]).read_text()
        assert settings.email_postal_address in body and settings.email_postal_address in text
        assert settings.email_reply_to in body and settings.email_reply_to in text
        parser = Links()
        parser.feed(body)
        assert parser.images == [], "No unmentioned tracking pixels or remote images"
        assert "mailto:" + settings.email_reply_to in parser.hrefs
        leave = next(link for link in parser.hrefs if "/digest/unsubscribe?" in link)
        parsed = urlsplit(leave)
        assert parsed.hostname == "muse-dry-run.invalid"
        response = TestClient(app).get(parsed.path + "?" + parsed.query, follow_redirects=False)
        assert response.status_code == 303
        assert response.headers["location"] == "/digest?email=unsubscribed"
    assert rpc.await_count == 6


@pytest.mark.asyncio
async def test_shop_snapshot_is_reused_until_six_days_then_recrawled() -> None:
    preview = runpy.run_path(
        str(ROOT / "scripts/digest_dry_run.py"), run_name="digest_preview_tests"
    )
    store = preview["FixtureStore"]({})
    now = datetime(2026, 11, 28, tzinfo=UTC)
    fetch = AsyncMock(return_value=[])
    await digest_email.check_shop("https://fixture.invalid", store, fetch, now)
    await digest_email.check_shop(
        "https://fixture.invalid", store, fetch, now + timedelta(days=6, seconds=-1)
    )
    assert fetch.await_count == 1
    await digest_email.check_shop("https://fixture.invalid", store, fetch, now + timedelta(days=6))
    assert fetch.await_count == 2


def test_six_day_sql_delivery_boundary_on_local_pglite() -> None:
    base = os.environ.get("BILLING_PGLITE_DIR", "")
    if not shutil.which("node") or not Path(base, "dist/index.js").is_file():
        pytest.skip("Set BILLING_PGLITE_DIR to local PGlite")
    result = subprocess.run(
        ["node", str(ROOT / "tests/digest_schedule_sql.mjs")],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr[-2000:]
    assert "six-day delivery boundary passed" in result.stdout


@pytest.mark.parametrize("secret", ["", "fixture"])
def test_disabled_watchlist_stays_404_without_work(
    monkeypatch: pytest.MonkeyPatch,
    secret: str,
) -> None:
    monkeypatch.setenv("CRON_SECRET", secret)
    get_settings.cache_clear()
    monkeypatch.setattr(watchlist_store, "auto_check_enabled", lambda: False)
    forbidden = AsyncMock(side_effect=AssertionError("Disabled watchlist must not run"))
    monkeypatch.setattr(watchlist_store, "claim_due", forbidden)
    response = TestClient(app).get(
        "/api/v1/watchlist/run", headers={"User-Agent": "vercel-cron/1.0"}
    )
    assert response.status_code == 404
    forbidden.assert_not_awaited()
