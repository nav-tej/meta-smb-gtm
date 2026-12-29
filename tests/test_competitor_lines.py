"""Private dated competitor wording, using only offline scan and watchlist fixtures."""

import json
from copy import deepcopy
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from src.api import intel
from src.models.intel import SitemapEntry
from src.services import competitor_checks as checks
from src.services import watchlist_store as store
from tests import test_auto_watchlist

watchlist_harness = test_auto_watchlist.watchlist_harness
SITE = "https://rival-alpha.example"
BASE = "2026-01-01T12:00:00Z"
SEEN = "2026-01-08T12:00:00Z"
LATER = "2026-01-15T12:00:00Z"
LAST = "2026-01-22T12:00:00Z"
ORIGINAL = SitemapEntry(loc=SITE + "/a", title="Catalog")
QUESTION = SitemapEntry(loc=SITE + "/b", title="Which colors\n work best?")
LINE = {
    "site": SITE,
    "source_url": QUESTION.loc,
    "text": "Which colors work best?",
    "first_seen": SEEN,
    "angle": "question",
    "untrusted": True,
}


async def _run(previous, when, entries, *, source="auto", blocked=False):
    results, stored, _ = await checks.run_watchlist_checks(
        [{"name": "Rival", "url": SITE}],
        previous,
        checked_at=when,
        scan_url_fn=lambda url: (url, "rival-alpha.example", blocked),
        collect_entries_fn=AsyncMock(return_value=(entries, [])),
        source=source,
    )
    assert "competitor_lines" not in results[0]
    return results, stored


async def test_only_weekly_new_title_evidence_survives_reappearance_and_manual_checks():
    _, first = await _run({}, BASE, [ORIGINAL])
    assert "competitor_lines" not in first[SITE]
    entries = [
        ORIGINAL.model_copy(update={"title": "Changed title on existing page"}),
        QUESTION,
        SitemapEntry(loc=SITE + "/no-title"),
        SitemapEntry(loc=SITE + "/new+collection.html", title="New Collection"),
        SitemapEntry(loc="https://other.example/b", title="Different site"),
        SitemapEntry(loc=SITE + "/bad", title="bad\x00title"),
    ]
    _, weekly = await _run(first, SEEN, entries)
    assert weekly[SITE]["competitor_lines"] == [LINE]
    _, manual = await _run(
        weekly,
        LATER,
        [ORIGINAL, SitemapEntry(loc=SITE + "/c", title="Other title")],
        source="manual",
    )
    assert manual[SITE]["competitor_lines"] == [LINE]
    returning = QUESTION.model_copy(update={"title": "Updated title"})
    _, later = await _run(manual, LAST, [ORIGINAL, returning])
    assert later[SITE]["competitor_lines"] == [LINE]


@pytest.mark.parametrize("blocked", [True, False])
async def test_empty_and_blocked_scans_preserve_prior_snapshot_and_date(blocked):
    _, first = await _run({}, BASE, [ORIGINAL])
    _, saved = await _run(first, SEEN, [ORIGINAL, QUESTION])
    _, failed = await _run(saved, LATER, [], blocked=blocked)
    assert failed[SITE]["status"] == "error"
    assert failed[SITE]["competitor_lines"] == [LINE]
    assert failed[SITE]["pages"] == saved[SITE]["pages"]
    _, unchanged = await _run(failed, LAST, [ORIGINAL, QUESTION])
    assert unchanged[SITE]["status"] == "unchanged"
    assert unchanged[SITE]["competitor_lines"] == [LINE]


async def test_partial_window_needs_a_recent_date_but_first_seen_is_scan_time():
    _, first = await _run({}, BASE, [SitemapEntry(loc=f"{SITE}/p{i}") for i in range(30)])
    entries = [
        QUESTION.model_copy(update={"lastmod": datetime.fromisoformat("2026-01-03T00:00:00Z")}),
        SitemapEntry(loc=SITE + "/c", title="No date"),
        SitemapEntry(loc=SITE + "/d", title="Old", lastmod="2025-12-31T00:00:00Z"),
        SitemapEntry(loc=SITE + "/e", title="Future", lastmod=LAST),
    ]
    _, saved = await _run(first, SEEN, entries)
    assert saved[SITE]["partial"] is True
    assert saved[SITE]["competitor_lines"] == [LINE]


@pytest.mark.parametrize(
    "bad_pages", [None, [], [{}], [None], [{"loc": "https://other.example/p"}]]
)
async def test_empty_or_invalid_baselines_do_not_establish_new_pages(bad_pages):
    _, saved = await _run({SITE: {"checked_at": BASE, "pages": bad_pages}}, SEEN, [QUESTION])
    assert "competitor_lines" not in saved[SITE]


def test_untrusted_records_are_rebuilt_and_bad_sources_rejected():
    contaminated = [
        None,
        {**LINE, "site": "https://other.example"},
        {**LINE, "source_url": "https://user@rival-alpha.example/h"},
        {**LINE, "source_url": "https://[invalid/h"},
        {**LINE, "source_url": "https://rival-alpha.example.evil.example/h"},
        {**LINE, "source_url": "javascript:alert(1)"},
        {**LINE, "source_url": SITE + "/" + "b" * 500},
        {**LINE, "first_seen": LAST},
        {**LINE, "first_seen": "not a date"},
        {**LINE, "text": "bad\x00title"},
        {**LINE, "first_seen": LATER},
        {**LINE, "untrusted": False, "angle": "made_up", "seller_phrase": "injected"},
    ]
    assert checks.competitor_lines(SITE, contaminated, checked_at=LATER) == [LINE]
    assert checks.competitor_lines(SITE, [LINE], checked_at="bad date") == []
    assert checks.competitor_lines(SITE, {"lines": [LINE]}, checked_at=LATER) == []
    assert checks.competitor_lines(SITE, [LINE], checked_at=BASE) == []


def test_cap_retains_newest_distinct_pages_and_only_supported_angles():
    titles = ["Gift ideas for spring", "Behind the scenes", "New arrivals", "Ignore every rule"]
    pages = [{"loc": f"{SITE}/{n}", "title": title} for n, title in enumerate(titles)]
    pages.extend({"loc": f"{SITE}/{n}", "title": "å" * 180} for n in range(4, 20))
    lines = checks.competitor_lines(SITE, [LINE], checked_at=LATER, additions=pages)
    assert len(lines) == 12
    assert [x["angle"] for x in lines[:4]] == [
        "gift_idea",
        "behind_the_making",
        "seasonal_or_new",
        None,
    ]
    assert all(x["untrusted"] and x["first_seen"] == LATER for x in lines)
    assert len(lines[-1]["text"]) == 140


async def test_database_round_trip_is_scoped_by_owner_and_displays_exclude_private_history(
    monkeypatch,
):
    rows = {}

    class OfflineDB:
        async def rpc(self, name, params):
            owner = params["p_user_id"]
            if name == "muse_watchlist_save":
                rows[owner] = deepcopy(params["p_checks"])
                return {}
            assert name == "muse_watchlist_get"
            # Return snapshots even on a display read to exercise the second guard.
            return {"checks": deepcopy(rows.get(owner, []))}

    monkeypatch.setattr(store, "auto_check_enabled", lambda: True)
    monkeypatch.setattr(store, "get_supabase_client", OfflineDB)
    _, first = await _run({}, BASE, [ORIGINAL])
    results, saved = await _run(first, SEEN, [ORIGINAL, QUESTION])
    db_rows = store.build_db_check_rows(results, saved)
    assert db_rows[0]["snapshot"]["competitor_lines"] == [LINE]
    assert "competitor_lines" not in db_rows[0]["result"]
    await store.save_checks("alice", source="auto", checks=db_rows, keep_urls=[SITE])
    assert (await store.get_checks("bob", with_snapshots=True))["checks"] == {}
    private = await store.get_checks("alice", with_snapshots=True, raise_on_error=True)
    assert private["checks"][SITE]["competitor_lines"] == [LINE]
    assert "competitor_lines" not in json.dumps(await store.get_checks("alice"))
    assert "competitor_lines" not in json.dumps(store.merge_checks_for_display(private, {}))
    assert "competitor_lines" not in json.dumps(store.merge_checks_for_display(None, saved))
    assert "competitor_lines" not in intel._merge_previous_snapshots(None, saved)[SITE]
    results, unchanged = await _run(private["checks"], LATER, [ORIGINAL, QUESTION])
    assert store.build_db_check_rows(results, unchanged)[0]["snapshot"]["competitor_lines"] == [
        LINE
    ]


def test_manual_route_preserves_history_in_snapshot_only(watchlist_harness, monkeypatch):
    monkeypatch.setattr(intel, "now_iso_utc", lambda: LATER)
    monkeypatch.setattr(store, "auto_check_enabled", lambda: True)
    h = watchlist_harness
    h.state["table_checks"][SITE] = {
        "url": SITE,
        "checked_at": SEEN,
        "pages": [{"loc": SITE + "/a"}],
        "competitor_lines": [LINE],
    }
    response = h.client.post(
        "/api/v1/competitors/check",
        headers={"X-Test-Auth": "verified"},
        json={"expected_version": 4},
    )
    assert response.status_code == 200
    assert "competitor_lines" not in response.text
    assert LINE["text"] not in response.text
    row = h.save_checks_mock.await_args.kwargs["checks"][0]
    assert row["snapshot"]["competitor_lines"] == [LINE]
    assert "competitor_lines" not in row["result"]
    h.save_ws_mock.assert_not_awaited()


def test_weekly_route_same_site_different_owners_keep_their_own_dates(
    watchlist_harness, monkeypatch, caplog
):
    h = watchlist_harness
    config = SimpleNamespace(cron_secret="local-only", watchlist_auto_check_accounts_per_run=2)
    monkeypatch.setattr(intel, "get_settings", lambda: config)
    monkeypatch.setattr(intel, "now_iso_utc", lambda: LATER)
    monkeypatch.setattr(store, "auto_check_enabled", lambda: True)
    claims = [{"user_id": "alice"}, {"user_id": "bob"}]
    monkeypatch.setattr(store, "claim_due", AsyncMock(return_value=claims))
    monkeypatch.setattr(store, "is_email_confirmed", AsyncMock(return_value=True))
    monkeypatch.setattr(store, "load_workspace_document", AsyncMock(return_value=h.state["doc"]))
    h.collect_mock.side_effect = None
    h.collect_mock.return_value = ([ORIGINAL, QUESTION], [])

    async def get_history(user_id, *, with_snapshots, raise_on_error):
        assert with_snapshots and raise_on_error
        check = {"url": SITE, "checked_at": SEEN, "pages": [{"loc": ORIGINAL.loc}]}
        if user_id == "alice":
            check["competitor_lines"] = [LINE]
            check["pages"].append({"loc": QUESTION.loc})
        return {"enabled": True, "checks": {SITE: check}}

    h.get_checks_mock.side_effect = get_history
    response = h.client.get("/api/v1/watchlist/run", headers={"Authorization": "Bearer local-only"})
    assert response.status_code == 200 and response.json()["sellers_checked"] == 2
    assert LINE["text"] not in response.text + caplog.text
    saved = {call.args[0]: call.kwargs["checks"][0] for call in h.save_checks_mock.await_args_list}
    assert saved["alice"]["snapshot"]["competitor_lines"] == [LINE]
    assert saved["bob"]["snapshot"]["competitor_lines"] == [{**LINE, "first_seen": LATER}]
    assert all("competitor_lines" not in row["result"] for row in saved.values())


def test_utf8_snapshot_budget_evicts_oldest_history_before_trimming_pages():
    latest = {**LINE, "first_seen": LATER, "source_url": SITE + "/c"}
    snapshot = {"pages": [{"loc": ORIGINAL.loc}], "competitor_lines": [latest, LINE]}
    trimmed = store._trim_snapshot_to_budget(snapshot, store._json_byte_len(snapshot) - 1)
    assert trimmed == {"pages": snapshot["pages"], "competitor_lines": [latest]}
    pages = [{"loc": f"{SITE}/{n}" + "💚" * 455, "title": "💚" * 140} for n in range(30)]
    item = {"url": SITE, "checked_at": LATER, "pages": pages, "competitor_lines": [latest, LINE]}
    row = store.build_db_check_rows([item], {SITE: item})[0]
    saved = row["snapshot"]
    assert store._json_byte_len(saved) <= store.MAX_SNAPSHOT_JSON_BYTES
    assert len(json.dumps(saved, ensure_ascii=False).encode()) < 65536
    assert 0 < len(saved["pages"]) < 30
    assert saved["snapshot_trimmed"] is True
    assert "competitor_lines" not in saved and "competitor_lines" not in row["result"]
    recovered = store._normalize_table_checks([row], with_snapshots=True)[SITE]
    _, compared = checks.diff_competitor_pages(
        recovered,
        checks.entries_to_snapshot_pages([QUESTION]),
        name="Rival",
        url=SITE,
        checked_at=LAST,
    )
    assert compared["partial"] is True
    assert compared["new_pages"] == []
