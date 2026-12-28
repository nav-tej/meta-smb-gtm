"""Offline synthetic checks for aggregate cohort reporting."""

from __future__ import annotations

import csv
import io
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import httpx
import pytest

from scripts import cohort_report as report
from src.config import Settings
from tests.test_creator_test_report import add_campaign_post

MONDAY = datetime(2026, 11, 2, tzinfo=UTC)
IDS = [str(UUID(int=i + 1)) for i in range(7)]


def at(days: int, hours: int = 0) -> str:
    return (MONDAY + timedelta(days=days, hours=hours)).isoformat()


def document(*, posted: bool = False, return_post: bool = False, result: bool = False) -> dict:
    first = {"id": "first", "written_at": at(1), "posted": posted, "posted_at": at(2)}
    later = {"id": "later", "written_at": at(8), "posted": return_post, "posted_at": at(9)}
    return {
        "onboarding": {"completed_at": at(1)},
        "preferences": {
            "profile_meta": {
                "research": {
                    "posts_completed_at": at(1),
                    "first_posts": [first],
                    "past_posts": [later],
                }
            }
        },
        "outcomes": [{"post_id": "first", "created_at": at(10)}] if result else [],
    }


@pytest.mark.parametrize(("day", "expected"), [(7, True), (13, True), (14, False), (15, False)])
def test_campaign_post_return_window(day: int, expected: bool) -> None:
    anchor = MONDAY + timedelta(days=1)
    at_post = anchor + timedelta(days=day)
    doc = add_campaign_post(document(posted=True), at_post)
    assert report.useful_week2(doc, anchor + timedelta(days=22)) is expected
    assert not report.useful_week2(doc, at_post)


def test_campaign_publication_and_linked_result() -> None:
    now = MONDAY + timedelta(days=22)
    doc = add_campaign_post(document(), MONDAY + timedelta(days=3))
    assert not report.useful_week2(doc, now)
    again = add_campaign_post(doc, MONDAY + timedelta(days=9))
    assert report.useful_week2(again, now)
    doc["outcomes"] = [{"post_id": doc["campaign_posts"][0]["id"], "created_at": at(10)}]
    assert report.useful_week2(doc, now)


def test_skipped_campaign_post_and_its_result_do_not_count() -> None:
    doc = add_campaign_post(document(posted=True), MONDAY + timedelta(days=9), "skipped")
    post = doc["campaign_posts"][0]
    post["posted_at"] = at(9)
    doc["outcomes"] = [{"post_id": post["id"], "created_at": at(10)}]
    assert not report.useful_week2(doc, MONDAY + timedelta(days=22))


class FakeBackend:
    def __init__(self) -> None:
        self.docs = {
            owner: document(posted=True, return_post=i == 0, result=i == 1)
            for i, owner in enumerate(IDS)
        }
        self.events = [
            {"owner": IDS[0], "event": "checkout_started", "timestamp": at(3), "workspace": None},
            {"owner": IDS[1], "event": "subscription_paid", "timestamp": at(4), "workspace": None},
            {
                "owner": IDS[2],
                "event": "subscription_paid",
                "timestamp": at(4),
                "workspace": "sample",
            },
        ]

    async def accounts(self, start: datetime, end: datetime) -> list[dict]:
        return [{"id": owner, "created_at": at(1)} for owner in IDS]

    async def document(self, owner: str) -> dict:
        return self.docs[owner]

    async def cohort_events(self) -> list[dict]:
        return self.events


def cells(text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(text)))


@pytest.mark.asyncio
async def test_cohort_week_math_and_counts() -> None:
    backend = FakeBackend()
    csv_text, md = await report.build_report(
        backend, MONDAY, MONDAY + timedelta(days=14), MONDAY + timedelta(days=22), set()
    )
    # One account logged a result without the goal's number (an older result, no goal saved).
    assert cells(csv_text) == [
        ["iso_week", *report.METRICS],
        ["2026-W45", "7", "7", "7", "2", "1", "1", "0", "1"],
    ]
    assert IDS[0] not in csv_text + md
    assert report.week_start(MONDAY + timedelta(days=6, hours=23)).date() == MONDAY.date()
    assert (
        report.week_start(MONDAY + timedelta(days=7)).date() == (MONDAY + timedelta(days=7)).date()
    )


@pytest.mark.asyncio
async def test_campaign_only_publications_count_once_per_account_in_window() -> None:
    backend = FakeBackend()
    backend.docs = {owner: document() for owner in IDS}
    now = MONDAY + timedelta(days=22)
    signup = MONDAY + timedelta(days=1)
    first = add_campaign_post(document(), MONDAY + timedelta(days=3))
    backend.docs[IDS[0]] = add_campaign_post(first, MONDAY + timedelta(days=9))
    backend.docs[IDS[1]] = add_campaign_post(document(), signup)
    skipped = add_campaign_post(document(), MONDAY + timedelta(days=3), "skipped")
    skipped["campaign_posts"][0]["posted_at"] = at(3)
    backend.docs[IDS[2]] = skipped
    backend.docs[IDS[3]] = add_campaign_post(document(), signup - timedelta(seconds=1))
    backend.docs[IDS[4]] = add_campaign_post(document(), now)

    csv_text, _ = await report.build_report(backend, MONDAY, MONDAY + timedelta(days=7), now, set())
    # Two accounts published. Only the first also published in week two.
    assert cells(csv_text)[1][3:5] == ["2", "1"]


@pytest.mark.asyncio
async def test_week2_not_yet_until_last_day_plus_fourteen() -> None:
    backend = FakeBackend()
    early, _ = await report.build_report(
        backend, MONDAY, MONDAY + timedelta(days=7), MONDAY + timedelta(days=20, hours=23), set()
    )
    mature, _ = await report.build_report(
        backend, MONDAY, MONDAY + timedelta(days=7), MONDAY + timedelta(days=21), set()
    )
    assert cells(early)[1][4] == "NOT YET"
    assert cells(mature)[1][4] == "2"


@pytest.mark.asyncio
async def test_sample_and_operator_exclusions_and_small_cohort() -> None:
    backend = FakeBackend()
    backend.docs[IDS[3]]["mode"] = "sample"
    csv_text, md = await report.build_report(
        backend, MONDAY, MONDAY + timedelta(days=7), MONDAY + timedelta(days=22), {IDS[0], IDS[1]}
    )
    assert cells(csv_text)[1] == ["2026-W45", *["<5"] * len(report.METRICS)]
    assert all(owner not in csv_text + md for owner in IDS)
    assert "3 signed up" not in md


def test_useful_return_needs_post_or_linked_saved_result() -> None:
    doc = document()
    assert report.useful_week2(doc, MONDAY + timedelta(days=22)) is False
    doc["outcomes"] = [{"created_at": at(10), "post_id": "other"}]
    assert report.useful_week2(doc, MONDAY + timedelta(days=22)) is False
    doc["outcomes"][0]["post_id"] = "first"
    assert report.useful_week2(doc, MONDAY + timedelta(days=22)) is True
    doc["outcomes"] = []
    doc["preferences"]["profile_meta"]["research"]["first_posts"][0]["posted"] = True
    doc["preferences"]["profile_meta"]["research"]["past_posts"][0]["posted"] = True
    assert report.useful_week2(doc, MONDAY + timedelta(days=22)) is True
    doc["preferences"]["profile_meta"]["research"]["past_posts"][0]["posted"] = False
    assert (
        report.useful_week2(
            doc,
            MONDAY + timedelta(days=22),
            [{"timestamp": at(9), "workspace": "own"}],
        )
        is True
    )
    doc["preferences"]["profile_meta"]["research"]["first_posts"][0]["posted"] = False
    assert (
        report.useful_week2(
            doc,
            MONDAY + timedelta(days=22),
            [{"timestamp": at(9), "workspace": "own"}],
        )
        is False
    )


@pytest.mark.asyncio
async def test_fixed_query_app_and_sample_filters() -> None:
    queries = []

    def handler(req: httpx.Request) -> httpx.Response:
        queries.append(json.loads(req.content)["query"]["query"])
        return httpx.Response(200, json={"results": [[IDS[0], "subscription_paid", at(4), None]]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        backend = report.CohortBackend(
            Settings(supabase_url="https://db.example.test", supabase_secret_key="fixture"),
            http,
            {"POSTHOG_PERSONAL_API_KEY": "fixture", "POSTHOG_PROJECT_ID": "1"},
        )
        assert (await backend.cohort_events())[0]["owner"] == IDS[0]
    assert queries == [report.EVENT_QUERY]
    assert "properties.app = 'muse-growth-studio'" in queries[0]
    assert "properties.workspace != 'sample'" in queries[0]
    assert all(
        event in queries[0]
        for event in ("checkout_started", "subscription_paid", "post_marked_posted")
    )
    assert IDS[0] not in queries[0] and "{" not in queries[0]


@pytest.mark.asyncio
async def test_account_reader_uses_created_at_and_get_only() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.method == "GET" and req.url.path.endswith("/auth/v1/admin/users")
        return httpx.Response(
            200,
            json={
                "users": [
                    {"id": IDS[0], "created_at": at(1), "email": "fixture@example.test"},
                    {"id": IDS[1], "created_at": at(8), "email": "other@example.test"},
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        backend = report.CohortBackend(
            Settings(supabase_url="https://db.example.test", supabase_secret_key="fixture"),
            http,
            {},
        )
        assert await backend.accounts(MONDAY, MONDAY + timedelta(days=7)) == [
            {"id": IDS[0], "created_at": at(1)}
        ]


@pytest.mark.asyncio
async def test_query_truncation_fails_closed() -> None:
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"results": [], "hasMore": True})
        )
    ) as http:
        backend = report.CohortBackend(
            Settings(supabase_url="https://db.example.test", supabase_secret_key="fixture"),
            http,
            {"POSTHOG_PERSONAL_API_KEY": "fixture", "POSTHOG_PROJECT_ID": "1"},
        )
        with pytest.raises(report.ReportError):
            await backend.cohort_events()


def test_output_path_refuses_checkout_and_symlink(tmp_path: Path) -> None:
    with pytest.raises(report.ReportError):
        report.outside_repo(report.Path(__file__).resolve().parents[1] / "cohort")
    link = tmp_path / "reports"
    link.symlink_to(report.Path(__file__).resolve().parents[1], target_is_directory=True)
    with pytest.raises(report.ReportError):
        report.outside_repo(link / "cohort.csv")


def test_operator_file_outside_repo(tmp_path: Path) -> None:
    path = tmp_path / "operators.txt"
    path.write_text(IDS[0] + "\n" + IDS[1] + "\n")
    assert report.load_operators(path) == set(IDS[:2])


def test_cli_writes_only_outside_checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(report, "CohortBackend", lambda *args: FakeBackend())
    monkeypatch.setattr(report, "get_operator_settings", lambda: Settings())
    args = [
        "--start",
        MONDAY.isoformat(),
        "--end",
        (MONDAY + timedelta(days=7)).isoformat(),
        "--out",
        str(tmp_path / "cohorts"),
    ]
    assert report.main(args) == 0
    assert (tmp_path / "cohorts.csv").exists()
    assert (tmp_path / "cohorts.md").exists()
    assert (tmp_path / "cohorts.csv").stat().st_mode & 0o777 == 0o600
    assert report.main(args) == 1
    assert report.main([*args[:-1], str(Path(__file__).resolve().parents[1] / "cohorts")]) == 1


def test_empty_account_window_is_not_a_personal_data_dump() -> None:
    assert report.safe_count(0, 3) == "<5"


@pytest.mark.asyncio
async def test_goal_counted_keeps_a_measured_zero_apart_from_an_unmeasured_count() -> None:
    backend = FakeBackend()
    typed = {"post_id": "first", "created_at": at(10), "status": "reported"}
    legacy = {"post_id": "first", "created_at": at(10)}
    results = [
        [{**typed, "measured": ["orders"], "orders": 0}],  # a measured 0 counts
        [{**typed, "measured": ["clicks"], "clicks": 4, "orders": 0}],  # orders not counted
        [{**legacy, "orders": 0, "clicks": 4}],  # an older 0 may be a blank
        [{**legacy, "orders": 2}],  # an older number above 0 was typed in
        [{**typed, "status": "unknown", "measured": []}],  # "I don't know"
        [],
        [],
    ]
    for owner, outcomes in zip(IDS, results, strict=True):
        backend.docs[owner]["outcomes"] = outcomes
        backend.docs[owner]["onboarding"]["goal"] = "sales"
    csv_text, md = await report.build_report(
        backend, MONDAY, MONDAY + timedelta(days=7), MONDAY + timedelta(days=22), set()
    )
    header, row = cells(csv_text)
    values = dict(zip(header, row, strict=True))
    assert (values["goal_counted"], values["goal_not_counted"]) == ("2", "3")
    assert "Goal counted means" in md
