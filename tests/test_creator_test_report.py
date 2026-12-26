"""Offline operator scorecard, evidence boundaries and privacy contracts."""

from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
import pytest

from scripts import creator_test_report as report
from src.config import Settings
from src.services import campaigns
from tests.test_campaign_posts import fixture

START = datetime(2026, 11, 1, tzinfo=UTC)
END = START + timedelta(days=20)
OWNER = str(UUID(int=1))
EMAILS = [f"invite{i}@example.test" for i in range(10)]


def iso(minutes: int = 0, days: int = 0) -> str:
    return (START + timedelta(minutes=minutes, days=days)).isoformat()


def evidence() -> report.Evidence:
    return report.Evidence(
        document={
            "preferences": {
                "profile_meta": {
                    "research": {
                        "started_at": iso(),
                        "posts_completed_at": iso(10),
                        "feedback": {
                            "profile_right": "yes",
                            "post_as_is": "with_edits",
                            "answered_at": iso(12),
                        },
                        "first_posts": [{"posted": True, "posted_at": iso(days=1)}],
                    }
                }
            },
            "outcomes": [{"created_at": iso(days=8), "notes": EMAILS[0]}],
        },
        events=[
            {
                "event": "post_marked_posted",
                "timestamp": iso(days=1),
                "properties": {"workspace": "own", "edited_share": "under_half"},
            },
            {"event": "checkout_started", "timestamp": iso(days=2), "properties": {}},
        ],
        lifecycle=[
            {
                "kind": "day3_checkin",
                "answer": "edited_and_posted",
                "why": EMAILS[0],
                "answered_at": iso(days=3),
            }
        ],
        billing=[],
    )


def add_campaign_post(doc: dict, at: datetime, status: str = "posted") -> dict:
    source = fixture("services")
    doc["campaigns"] = source["campaigns"]
    campaigns.research(doc)["audiences"] = campaigns.research(source)["audiences"]
    cid = doc["campaigns"][0]["id"]
    request = f"report-{len(campaigns.campaign_posts(doc))}"
    doc, post, _ = campaigns.create_post(doc, cid, request, now=at - timedelta(days=1))
    doc, _, _ = campaigns.update_post(doc, cid, post["id"], {"status": status}, now=at)
    return doc


def test_campaign_posts_by_week_without_inferring_edits() -> None:
    ev = evidence()
    ev.events = ev.lifecycle = None
    ev.document["outcomes"] = []
    campaigns.research(ev.document)["first_posts"] = []
    anchor = START + timedelta(minutes=10)
    for day in (2, 7, 13, 14, 15):
        ev.document = add_campaign_post(ev.document, anchor + timedelta(days=day))
    row = report.score_creator("C1", ev, START, END)
    assert row.published_week1 and row.engaged_week2
    assert (row.campaign_posts_week1, row.campaign_posts_week2) == (1, 2)
    assert row.published_low_edit is None and row.edited_share == "unknown"
    assert "campaign_posts_week1,campaign_posts_week2" in report.render([row], [])
    clipped = report.score_creator(
        "C1", ev, anchor + timedelta(days=7), anchor + timedelta(days=13)
    )
    assert clipped.campaign_posts_week1 is None and clipped.published_week1 is None
    assert clipped.campaign_posts_week2 == 1
    campaigns.research(ev.document).pop("posts_completed_at")
    missing = report.score_creator("C1", ev, START, END)
    assert missing.campaign_posts_week2 is None and missing.engaged_week2 is None


def test_skipped_campaign_posts_never_count() -> None:
    ev = evidence()
    ev.events = ev.lifecycle = None
    ev.document["outcomes"] = []
    campaigns.research(ev.document)["first_posts"] = []
    for day in (2, 8):
        ev.document = add_campaign_post(ev.document, START + timedelta(days=day), "skipped")
        # Even a stale timestamp in a saved document cannot turn a skip into a post.
        ev.document["campaign_posts"][-1]["posted_at"] = iso(days=day)
    row = report.score_creator("C1", ev, START, END)
    assert row.published_week1 is None and row.engaged_week2 is None
    assert (row.campaign_posts_week1, row.campaign_posts_week2) == (0, 0)


class FakeBackend:
    async def users(self, emails: list[str]) -> dict[str, str]:
        return dict.fromkeys(emails, OWNER)

    async def evidence(self, owner: str, start: datetime, end: datetime) -> report.Evidence:
        assert owner == OWNER
        return evidence()


@pytest.mark.asyncio
async def test_no_email_or_free_text_output() -> None:
    text = await report.build_report(FakeBackend(), EMAILS, START, END)
    assert all(email not in text for email in EMAILS)
    assert OWNER not in text
    assert "C1," in text and "C10," in text
    assert text.count("PASS") == 4
    assert "with_edits,edited_and_posted,1" in text


@pytest.mark.parametrize(
    ("field", "target"),
    [
        ("setup_10m", 7),
        ("published_low_edit", 6),
        ("engaged_week2", 4),
        ("checkout_clicked", 2),
    ],
)
@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_bar_edges(field: str, target: int, delta: int) -> None:
    rows = [
        report.CreatorRow(creator=f"C{i + 1}", **{field: i < target + delta}) for i in range(10)
    ]
    bar = next(x for x in report.totals(rows) if x["measure"] == field)
    assert bar["status"] == ("PASS" if delta >= 0 else "FAIL")
    assert bar["observed"] == target + delta


def test_unknown_bar_is_not_yet() -> None:
    rows = [report.CreatorRow(creator=f"C{i + 1}") for i in range(10)]
    assert {b["status"] for b in report.totals(rows)} == {"NOT YET"}


def test_exact_ten_minutes_and_two_answers() -> None:
    row = report.score_creator("C1", evidence(), START, END)
    assert row.setup_minutes == 10 and row.setup_10m is True
    assert row.profile_right == "yes" and row.post_as_is == "with_edits"
    assert row.published_low_edit is True and row.engaged_week2 is True


def test_one_second_over_ten_fails() -> None:
    ev = evidence()
    ev.document["preferences"]["profile_meta"]["research"]["posts_completed_at"] = (
        START + timedelta(minutes=10, seconds=1)
    ).isoformat()
    assert report.score_creator("C1", ev, START, END).setup_10m is False


def test_no_rewrite_inference_from_flag_or_quality_answer() -> None:
    ev = evidence()
    ev.events = None
    row = report.score_creator("C1", ev, START, END)
    assert row.published_week1 is True and row.published_low_edit is None
    assert row.checkout_clicked is None


def test_over_half_bucket_is_ambiguous_at_half() -> None:
    ev = evidence()
    ev.events[0]["properties"]["edited_share"] = "over_half"
    row = report.score_creator("C1", ev, START, END)
    assert row.edited_share == "over_half" and row.published_low_edit is None


def test_partial_week_is_not_failure() -> None:
    ev = evidence()
    ev.events, ev.lifecycle = [], []
    ev.document["preferences"]["profile_meta"]["research"]["first_posts"] = []
    ev.document["outcomes"] = []
    row = report.score_creator("C1", ev, START, START + timedelta(days=2))
    assert row.published_week1 is None and row.engaged_week2 is None
    mature = report.score_creator("C1", ev, START, END)
    assert mature.published_low_edit is None and mature.engaged_week2 is None


def test_sample_and_out_of_window_do_not_count() -> None:
    ev = evidence()
    ev.document["mode"] = "sample"
    assert report.score_creator("C1", ev, START, END).setup_10m is None
    ev.document.pop("mode")
    ev.events[0]["properties"]["workspace"] = "sample"
    ev.events[1]["timestamp"] = END.isoformat()
    ev.document["outcomes"] = [{"date": iso(days=8), "created_at": END.isoformat()}]
    row = report.score_creator("C1", ev, START, END)
    assert row.published_low_edit is None and row.engaged_week2 is None
    assert row.checkout_clicked is None


def test_unknown_missing_table_does_not_mean_no_engagement() -> None:
    ev = evidence()
    ev.lifecycle, ev.events = None, []
    ev.document["outcomes"] = []
    assert report.score_creator("C1", ev, START, END).engaged_week2 is None


def test_week_boundaries_and_answer_overwrite() -> None:
    ev = evidence()
    ev.document["outcomes"] = []
    ev.lifecycle[0]["answered_at"] = iso(10, 7)
    assert report.score_creator("C1", ev, START, END).engaged_week2 is True
    ev.lifecycle[0]["answered_at"] = iso(10, 14)
    assert report.score_creator("C1", ev, START, END).engaged_week2 is None


def test_checkout_without_setup_still_counts() -> None:
    ev = evidence()
    ev.document = {}
    assert report.score_creator("C1", ev, START, END).checkout_clicked is True


@pytest.mark.parametrize(
    ("bucket", "expected"),
    [
        ("under_5", True),
        ("under_10", True),
        ("under_20", None),
        ("over_20", False),
        # Since Dec 9 setup sends `unknown` when it has no start time (it used to say under_5).
        ("unknown", None),
    ],
)
def test_setup_event_buckets(bucket: str, expected: bool | None) -> None:
    ev = report.Evidence(
        events=[
            {"event": "setup_completed", "timestamp": iso(30), "properties": {"minutes": bucket}}
        ]
    )
    row = report.score_creator("C1", ev, START, END)
    assert row.setup_10m is expected and row.setup_minutes is None


def test_output_rejects_arbitrary_feedback_and_dates() -> None:
    ev = evidence()
    ev.document["preferences"]["profile_meta"]["research"]["feedback"]["profile_right"] = (
        "=cmd|" + EMAILS[0]
    )
    ev.lifecycle[0]["answer"] = EMAILS[0]
    row = report.score_creator("C1", ev, START, END)
    assert row.profile_right == row.day3_answer == "unknown"
    assert report.timestamp("2026-11-01T00:00:00") is None
    assert report.timestamp("bad") is None


@pytest.mark.asyncio
async def test_read_only_adapter_missing_table_posthog_unset() -> None:
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        assert req.method == "GET"
        if req.url.path.endswith("/users"):
            return httpx.Response(200, json={"users": [{"id": OWNER, "email": EMAILS[0]}]})
        if req.url.path.endswith("/muse_workspaces"):
            return httpx.Response(200, json=[{"document": evidence().document}])
        assert req.headers["accept-profile"] == "muse_private"
        return httpx.Response(404, json={"code": "PGRST205"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        backend = report.OperatorBackend(
            Settings(supabase_url="https://db.example.test", supabase_secret_key="fixture"),
            http,
            {},
        )
        owners = await backend.users(EMAILS)
        ev = await backend.evidence(owners[EMAILS[0]], START, END)
    assert ev.lifecycle is None and ev.billing is None and ev.events is None
    assert len(ev.notes) == 3 and len(calls) == 4


@pytest.mark.asyncio
async def test_posthog_select_and_billing_does_not_invent_clicks() -> None:
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        if req.url.host == "us.posthog.com":
            import json

            payload = json.loads(req.content)
            assert req.method == "POST" and req.url.path.endswith("/query/")
            query = payload["query"]["query"]
            assert query.startswith("SELECT ") and OWNER in query
            assert "properties.why" not in query and "properties.email" not in query
            return httpx.Response(200, json={"results": []})
        assert req.method == "GET"
        if req.url.path.endswith("muse_workspaces"):
            return httpx.Response(200, json=[{"document": evidence().document}])
        if req.url.path.endswith("billing_subscriptions"):
            return httpx.Response(200, json=[{"status": "active"}])
        return httpx.Response(200, json=[])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        backend = report.OperatorBackend(
            Settings(supabase_url="https://db.example.test", supabase_secret_key="fixture"),
            http,
            {"POSTHOG_PERSONAL_API_KEY": "fixture", "POSTHOG_PROJECT_ID": "1"},
        )
        ev = await backend.evidence(OWNER, START, END)
    assert report.score_creator("C1", ev, START, END).checkout_clicked is None
    assert report.score_creator("C1", ev, START, END).billing_state == "active"
    assert len(calls) == 4


@pytest.mark.asyncio
async def test_no_mutation_of_sources() -> None:
    ev = evidence()
    before = copy.deepcopy(ev.model_dump())
    report.score_creator("C1", ev, START, END)
    assert ev.model_dump() == before


def test_files_stay_outside_repo(tmp_path: Path) -> None:
    cohort = tmp_path / "cohort.txt"
    cohort.write_text("\n".join(EMAILS))
    assert report.load_cohort(cohort) == EMAILS
    with pytest.raises(report.ReportError):
        report.outside_repo(report.ROOT / "outputs" / "report.csv")
    cohort.write_text("\n".join([EMAILS[0]] * 10))
    with pytest.raises(report.ReportError):
        report.load_cohort(cohort)


def test_cli_errors_never_print_input_or_upstream_secrets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    cohort = tmp_path / "cohort.txt"
    cohort.write_text("\n".join(EMAILS))

    def fail() -> None:
        raise ValueError(EMAILS[0] + " private token")

    monkeypatch.setattr(report, "get_operator_settings", fail)
    assert (
        report.main(
            ["--cohort", str(cohort), "--start", START.isoformat(), "--end", END.isoformat()]
        )
        == 1
    )
    text = capsys.readouterr().err
    assert EMAILS[0] not in text and "private token" not in text


@pytest.mark.asyncio
@pytest.mark.parametrize("code,status", [("PGRST106", 406), ("42P01", 404)])
async def test_private_schema_unavailable_is_unknown(code: str, status: int) -> None:
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(status, json={"code": code}))
    ) as http:
        backend = report.OperatorBackend(
            Settings(supabase_url="https://db.example.test", supabase_secret_key="fixture"),
            http,
            {},
        )
        assert await backend.get("/rest/v1/lifecycle_emails", {}, private=True) is None


@pytest.mark.asyncio
async def test_bad_credentials_are_not_missing_evidence() -> None:
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(401, json={"code": "PGRST301"}))
    ) as http:
        backend = report.OperatorBackend(
            Settings(supabase_url="https://db.example.test", supabase_secret_key="fixture"),
            http,
            {},
        )
        with pytest.raises(httpx.HTTPStatusError):
            await backend.get("/rest/v1/lifecycle_emails", {}, private=True)


@pytest.mark.asyncio
async def test_analytics_truncation_fails_instead_of_undercounting() -> None:
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"results": [], "hasMore": True})
        )
    ) as http:
        backend = report.OperatorBackend(
            Settings(supabase_url="https://db.example.test", supabase_secret_key="fixture"),
            http,
            {"POSTHOG_PERSONAL_API_KEY": "fixture", "POSTHOG_PROJECT_ID": "1"},
        )
        with pytest.raises(report.ReportError):
            await backend.events(OWNER, START, END)


def test_cli_writes_private_csv_without_dotenv_or_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cohort = tmp_path / "cohort.txt"
    cohort.write_text("\n".join(EMAILS))
    output = tmp_path / "report.csv"
    monkeypatch.setattr(report, "OperatorBackend", lambda *args: FakeBackend())
    monkeypatch.setattr(report, "get_operator_settings", lambda: Settings())
    argv = [
        "--cohort",
        str(cohort),
        "--start",
        START.isoformat(),
        "--end",
        END.isoformat(),
        "--out",
        str(output),
    ]
    assert report.main(argv) == 0
    assert output.stat().st_mode & 0o777 == 0o600
    assert EMAILS[0] not in output.read_text()
    assert report.main(argv) == 1  # never overwrite a prior report


def test_symlink_to_repo_output_rejected(tmp_path: Path) -> None:
    link = tmp_path / "reports"
    link.symlink_to(report.ROOT, target_is_directory=True)
    with pytest.raises(report.ReportError):
        report.outside_repo(link / "private.csv")


def test_week_two_window_keeps_earlier_completion_anchor() -> None:
    ev = evidence()
    row = report.score_creator("C1", ev, START + timedelta(days=7), END)
    assert row.engaged_week2 is True
    assert row.published_week1 is None  # old post lies outside requested window
    assert row.day3_answer == "unknown"  # old answer is outside the window too


def test_empty_analytics_never_proves_no_activity() -> None:
    ev = evidence()
    ev.events, ev.lifecycle = [], []
    ev.document["outcomes"] = []
    ev.document["preferences"]["profile_meta"]["research"]["first_posts"] = []
    row = report.score_creator("C1", ev, START, END)
    assert row.published_week1 is None
    assert row.published_low_edit is None
    assert row.engaged_week2 is None
    assert row.checkout_clicked is None


def only(
    *,
    outcomes: list[dict[str, Any]] | None = None,
    lifecycle: list[dict[str, Any]] | None = None,
    first_posts: list[dict[str, Any]] | None = None,
) -> report.Evidence:
    """Setup finished at START + 10 minutes and only this evidence (None: no answers table)."""
    research = {"posts_completed_at": iso(10), "first_posts": first_posts or []}
    return report.Evidence(
        document={
            "preferences": {"profile_meta": {"research": research}},
            "outcomes": outcomes or [],
        },
        events=[],
        lifecycle=lifecycle,
        billing=[],
    )


def day3(answer: str, answered_at: str) -> list[dict[str, Any]]:
    return [{"kind": "day3_checkin", "answer": answer, "answered_at": answered_at}]


def marked(posted_at: str) -> dict[str, Any]:
    """The first post a Day-3 answer marked: posted at the answer's time."""
    return {"id": "setup-post-v1", "posted": True, "posted_at": posted_at}


@pytest.mark.parametrize(
    ("created", "expected"),
    [(iso(10, 7), True), (iso(9, 14), True), (iso(9, 7), None), (iso(10, 14), None)],
)
def test_post_linked_result_counts_in_week_two_only(created: str, expected: bool | None) -> None:
    result = {"title": "Planning session", "post_id": "setup-post-v1", "created_at": created}
    row = report.score_creator("C1", only(outcomes=[result]), START, END)
    assert row.engaged_week2 is expected
    assert row.published_week1 is None  # a result is not proof of a week-1 post


def test_week_two_result_counts_by_when_it_was_logged() -> None:
    # No post id: it still counts, as the approved week-2 bar always did.
    backdated = {"title": "Planning session", "date": iso(0, 3)[:10], "created_at": iso(0, 9)}
    assert report.score_creator("C1", only(outcomes=[backdated]), START, END).engaged_week2
    # A typed date alone is not when the result was logged.
    typed_only = {"title": "Planning session", "date": iso(0, 9)[:10]}
    row = report.score_creator("C1", only(outcomes=[typed_only]), START, END)
    assert row.engaged_week2 is None


@pytest.mark.parametrize(
    ("answer", "expected"),
    [("posted", True), ("edited_and_posted", True), ("skipped", None)],
)
def test_day3_answer_in_week_one_is_week_one_publication(
    answer: str, expected: bool | None
) -> None:
    row = report.score_creator("C1", only(lifecycle=day3(answer, iso(0, 3))), START, END)
    assert row.day3_answer == answer and row.published_week1 is expected
    assert row.published_low_edit is None  # an answer never stands in for the edit share
    assert row.engaged_week2 is None


def test_day3_answer_after_week_one_and_the_post_it_marked_stay_unknown() -> None:
    late = iso(0, 8)
    evidence = only(lifecycle=day3("posted", late), first_posts=[marked(late)])
    row = report.score_creator("C1", evidence, START, END)
    assert row.published_week1 is None and row.engaged_week2 is True


def test_day3_answer_and_the_post_it_marked_in_week_one_are_one_publication() -> None:
    early = iso(0, 4)
    evidence = only(lifecycle=day3("posted", early), first_posts=[marked(early)])
    assert report.score_creator("C1", evidence, START, END).published_week1 is True
    # Without the private answers table, the post the answer marked is the evidence.
    alone = only(first_posts=[marked(early)])
    row = report.score_creator("C1", alone, START, END)
    assert row.published_week1 is True and row.day3_answer == "unknown"


def test_goal_result_counts_a_measured_zero_but_never_an_unmeasured_count() -> None:
    ev = evidence()
    ev.document["onboarding"] = {"goal": "sales"}
    typed = {"created_at": iso(days=8), "status": "reported"}

    def result(*outcomes: dict[str, Any]) -> str:
        ev.document["outcomes"] = list(outcomes)
        return report.score_creator("C1", ev, START, END).goal_result

    assert result({**typed, "measured": ["orders"], "orders": 0}) == "counted"
    assert result({**typed, "measured": ["clicks"], "clicks": 4, "orders": 0}) == "not_counted"
    assert result({**typed, "measured": [], "status": "unknown"}) == "not_counted"
    # An older result's 0 may be a blank the old form saved; a number above 0 was typed in.
    assert result({"created_at": iso(days=8), "orders": 0, "clicks": 4}) == "not_counted"
    assert result({"created_at": iso(days=8), "orders": 3}) == "counted"
    assert result(
        {**typed, "measured": ["orders"], "orders": 2, "created_at": END.isoformat()}
    ) == ("no_result")
    # An author who wants readers is asked for copies sold, so that answer counts (Dec 26).
    ev.document["onboarding"] = {"goal": "readers", "creator_kind": "books"}
    assert result({**typed, "measured": ["orders"], "orders": 2}) == "counted"
    # The question they answered at the time wins over a goal changed since.
    ev.document["onboarding"]["goal"] = "subscribers"
    assert result({**typed, "measured": ["orders"], "orders": 2}) == "not_counted"
    asked_orders = {**typed, "measured": ["orders"], "orders": 2, "primary_metric": "orders"}
    assert result(asked_orders) == "counted"
    row = report.score_creator("C1", ev, START, END)
    assert report.render([row], []).splitlines()[0].endswith(",goal_result")
