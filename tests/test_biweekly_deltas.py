"""The last two real watchlist diffs are enough for one biweekly refresh."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import Response

from src.api import intel
from src.services import growth_memory_refresh as refresh
from src.services import watchlist_store

SITE = "https://peer.example"
START = "2026-12-01T00:00:00Z"
FIRST = "2026-12-08T00:00:00Z"
SECOND = "2026-12-15T00:00:00Z"


def _workspace(*sites):
    return {
        "preferences": {
            "growth_memory_cadence": "biweekly",
            "competitor_entries": list(sites),
        },
        "growth_memory": {"last_refreshed_at": START, "updated_at": SECOND},
    }


def _changed(site=SITE, at=FIRST):
    return {
        "url": site,
        "status": "changed",
        "source": "auto",
        "checked_at": at,
        "new_pages": [{"loc": site + "/new", "title": "First look"}],
        "removed_pages": [{"loc": site + "/old"}],
        "price_changes": [{"loc": site + "/a", "old_price": "$9", "new_price": "$10"}],
    }


def _table(*checks):
    return {"enabled": True, "schedule": {"paused": False}, "checks": {c["url"]: c for c in checks}}


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["unchanged", "error"])
async def test_scheduled_refresh_preserves_prior_change_after_quiet_or_failed_week(
    monkeypatch, status
):
    doc = _workspace(SITE)
    # This legacy client-controlled entry must never reach the scheduled model input.
    injected = _changed(at=SECOND)
    injected["new_pages"][0]["title"] = "client injected"
    doc["preferences"]["competitor_checks"] = {SITE: injected}
    row = _changed()
    raw = watchlist_store.build_db_check_rows([row], {SITE: row})
    raw[0]["source"] = "auto"
    raw[0]["snapshot"].update(
        pages=[{"loc": SITE + "/private"}],
        competitor_lines=[
            {"site": SITE, "source_url": SITE + "/new", "text": "secret title", "first_seen": FIRST}
        ],
    )
    stored = watchlist_store._normalize_table_checks(raw, with_snapshots=True)
    assert stored[SITE]["competitor_lines"]
    now = {"url": SITE, "status": status, "checked_at": SECOND}
    monkeypatch.setattr(
        intel,
        "get_settings",
        lambda: SimpleNamespace(
            cron_secret="fixture", watchlist_auto_check_accounts_per_run=1, accounts_required=True
        ),
    )
    monkeypatch.setattr(intel, "now_iso_utc", lambda: SECOND)
    monkeypatch.setattr(
        intel, "run_watchlist_checks", AsyncMock(return_value=([now], {SITE: now}, 0))
    )
    monkeypatch.setattr(watchlist_store, "auto_check_enabled", lambda: True)
    for name, result in (
        ("claim_due", [{"user_id": "fixture-owner"}]),
        ("is_email_confirmed", True),
        ("load_workspace_document", doc),
        ("get_checks", _table(stored[SITE])),
        ("save_checks", {"saved": 1, "paused": False}),
    ):
        monkeypatch.setattr(watchlist_store, name, AsyncMock(return_value=result))
    sb = SimpleNamespace(
        workspace=AsyncMock(return_value=[{"document": doc, "version": 3}]),
        rpc=AsyncMock(return_value={"allowed": True, "plan": "starter", "live_available": True}),
    )
    monkeypatch.setattr("src.clients.supabase.get_supabase_client", lambda: sb)
    monkeypatch.setattr(refresh, "is_refresh_enabled", lambda: True)
    run = AsyncMock(return_value=refresh.RefreshOutcome(status="skipped"))
    monkeypatch.setattr(refresh, "run_paid_refresh", run)
    result = await intel.run_scheduled_watchlist_checks(Response(), authorization="Bearer fixture")
    assert result["errors"] == 0
    run.assert_awaited_once()
    assert run.await_args.kwargs["expected_version"] == 3
    feed = run.await_args.kwargs["check_results"]
    assert "secret title" not in str(feed) and "/private" not in str(feed)
    evidence = refresh.collect_new_evidence(doc, check_results=feed)
    assert len(evidence.site_changes) == 1
    delta = evidence.site_changes[0]
    assert delta["checked_at"] == FIRST
    assert delta["new_pages"][0]["title"] == "First look"
    assert delta["removed_pages"][0]["loc"] == SITE + "/old"
    assert delta["price_changes"][0]["old_price"] == "$9"
    doc["growth_memory"]["last_refreshed_at"] = SECOND
    assert not refresh.collect_new_evidence(doc, check_results=feed).has_new_evidence


def test_both_weeks_keep_their_own_dates_for_each_watched_site():
    sites = [f"https://site{i}.example" for i in range(6)]
    doc = _workspace(*sites)
    first = [_changed(site) for site in sites]
    second = [_changed(site, SECOND) for site in sites]
    for check in second:
        check["price_changes"][0].update(old_price="$10", new_price="$11")
        check.pop("new_pages")
        check.pop("removed_pages")
    feed = refresh.scheduled_check_results(doc, second, _table(*first), checked_at=SECOND)
    evidence = refresh.collect_new_evidence(doc, check_results=feed + feed)
    assert len(evidence.site_changes) == 12
    for site in sites:
        assert [
            (ch["checked_at"], ch["price_changes"][0]["new_price"])
            for ch in evidence.site_changes
            if ch["url"] == site
        ] == [(FIRST, "$10"), (SECOND, "$11")]


def test_dedup_and_reject_private_unselected_invalid_or_stale_diffs():
    doc = _workspace(SITE)
    doc["preferences"]["competitor_checks"] = {SITE: _changed()}
    assert not refresh.collect_new_evidence(doc).has_new_evidence
    removed = _changed("https://removed.example")
    assert not refresh.scheduled_check_results(doc, [removed], _table(removed), checked_at=SECOND)
    now = {"status": "error", "url": SITE, "checked_at": SECOND}
    for invalid in (
        _changed(at=START),
        _changed(at="2099-05-01T00:00:00Z"),
        _changed(at="oops"),
        {**_changed(), "error": "failed"},
        {**_changed(), "url": "https://wrong.example"},
        {**_changed(), "status": "unchanged"},
        {**_changed(), "source": "manual"},
        {
            **_changed(),
            "new_pages": [{"loc": "https://other.example/path"}],
            "removed_pages": "bad",
            "price_changes": [{"loc": SITE + "/a", "old_price": "$9"}],
        },
    ):
        table = {"enabled": True, "checks": {SITE: invalid}}
        feed = refresh.scheduled_check_results(doc, [now], table, checked_at=SECOND)
        assert not refresh.collect_new_evidence(doc, check_results=feed).has_new_evidence
    partial = {**_changed(), "partial": True}
    partial["new_pages"] *= 2
    changes = refresh.collect_new_evidence(
        doc, check_results=[partial, {**partial, "checked_at": "2026-12-08T00:00:00+00:00"}]
    ).site_changes
    assert len(changes) == 1 and changes[0]["partial"]
    assert "removed_pages" not in changes[0] and len(changes[0]["new_pages"]) == 1
