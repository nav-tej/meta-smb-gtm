#!/usr/bin/env python3
"""Read-only weekly account cohorts; private inputs and count-only output."""

from __future__ import annotations

import argparse
import asyncio
import csv
import io
import os
import sys
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.creator_test_report import (  # noqa: E402
    OperatorBackend,
    ReportError,
    campaign_publications,
    get_operator_settings,
    goal_result,
    in_window,
    mapping,
    outside_repo,
    records,
    result_in_window,
    starter_publications,
    timestamp,
)
from scripts.what_works import WhatWorks  # noqa: E402

# Deliberately constant: no account id, date, file contents or CLI text enters HogQL.
EVENT_QUERY = (
    "SELECT distinct_id, event, timestamp, properties.workspace FROM events "
    "WHERE properties.app = 'muse-growth-studio' "
    "AND (properties.workspace IS NULL OR properties.workspace != 'sample') "
    "AND event IN ('checkout_started', 'subscription_paid', 'post_marked_posted') "
    "ORDER BY timestamp DESC LIMIT 10001"
)
METRICS = (
    "signed_up",
    "finished_setup",
    "first_post_published",
    "useful_week2_return",
    "checkout_started",
    "settled_payment",
    # Dec 22, typed results: accounts whose results reported the goal's count (0 included), and
    # accounts with results that never did.
    "goal_counted",
    "goal_not_counted",
)


def week_start(at: datetime) -> datetime:
    day = at.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    return day - timedelta(days=day.weekday())


def posts(document: dict[str, Any]) -> list[dict[str, Any]]:
    research = mapping(
        mapping(mapping(document.get("preferences")).get("profile_meta")).get("research")
    )
    return records(research.get("first_posts")) + records(research.get("past_posts"))


def sample(document: dict[str, Any]) -> bool:
    return (
        document.get("mode") in {"sample", "demo"}
        or document.get("workspace_mode") in {"sample", "demo"}
        or document.get("is_sample") is True
    )


def useful_week2(
    document: dict[str, Any], now: datetime, post_events: list[dict[str, Any]] | None = None
) -> bool:
    research = mapping(
        mapping(mapping(document.get("preferences")).get("profile_meta")).get("research")
    )
    all_posts = posts(document)
    anchors = [t for p in all_posts if (t := timestamp(p.get("written_at")))]
    if completed := timestamp(research.get("posts_completed_at")):
        anchors.append(completed)
    if not anchors:
        return False
    anchor = min(anchors)
    start, end = anchor + timedelta(days=7), min(anchor + timedelta(days=14), now)
    if start >= end:
        return False
    # A campaign or starter publication is evidence of posting, never of setup delivery.
    starters = starter_publications(document)
    published = (
        campaign_publications(document)
        + list(starters.values())
        + [
            at
            for p in all_posts
            if p.get("posted") is True and (at := timestamp(p.get("posted_at")))
        ]
    )
    published_before = any(at < start for at in published)
    posted_in_week2 = any(start <= at < end for at in published) or any(
        in_window(e.get("timestamp"), start, end) for e in post_events or []
    )
    if published_before and posted_in_week2:
        return True
    linked = all_posts + [
        p for p in records(document.get("campaign_posts")) if p.get("status") != "skipped"
    ]
    known = {p["id"] for p in linked if isinstance(p.get("id"), str) and p["id"]}
    for outcome in records(document.get("outcomes")):
        pid = outcome.get("post_id")
        if not isinstance(pid, str) or not result_in_window(outcome, start, end):
            continue
        if pid in starters:
            created = timestamp(outcome.get("created_at"))
            if not outcome.get("campaign_id") and created and starters[pid] <= created:
                return True
        elif pid in known:
            return True
    return False


class CohortBackend(OperatorBackend):
    """Reuse the scorecard's credential validation and Supabase GET reader."""

    async def accounts(self, start: datetime, end: datetime) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        seen: set[str] = set()
        for page in range(1, 1001):
            data = await self.get("/auth/v1/admin/users", {"page": page, "per_page": 1000})
            users = data.get("users")
            if not isinstance(users, list):
                raise ReportError("Account lookup returned invalid data.")
            for user in users:
                owner = str(UUID(user["id"]))
                if owner in seen:
                    raise ReportError("Account lookup pagination did not advance.")
                seen.add(owner)
                if timestamp(user.get("created_at")) is None:
                    raise ReportError("Account lookup returned invalid data.")
                if in_window(user.get("created_at"), start, end):
                    found.append({"id": owner, "created_at": user["created_at"]})
            if len(users) < 1000:
                return found
        raise ReportError("Account lookup exceeded its page limit.")

    async def document(self, owner: str) -> dict[str, Any]:
        rows = await self.get(
            "/rest/v1/muse_workspaces", {"user_id": "eq." + str(UUID(owner)), "select": "document"}
        )
        if not isinstance(rows, list) or len(rows) > 1:
            raise ReportError("Workspace lookup returned invalid data.")
        return mapping(rows[0].get("document")) if rows else {}

    async def cohort_events(self) -> list[dict[str, Any]]:
        if not self.ph_key or not self.ph_project:
            raise ReportError("Set PostHog operator credentials in the process.")
        response = await self.http.post(
            f"{self.ph_origin}/api/projects/{self.ph_project}/query/",
            headers={"Authorization": "Bearer " + self.ph_key},
            json={"query": {"kind": "HogQLQuery", "query": EVENT_QUERY}},
        )
        response.raise_for_status()
        data = response.json()
        rows = data.get("results")
        if not isinstance(rows, list) or len(rows) > 10000 or data.get("hasMore"):
            raise ReportError("Analytics result incomplete; no report written.")
        if any(not isinstance(row, list) or len(row) != 4 for row in rows):
            raise ReportError("Analytics result invalid; no report written.")
        return [
            {"owner": row[0], "event": row[1], "timestamp": row[2], "workspace": row[3]}
            for row in rows
        ]


def load_operators(path: Path | None) -> set[str]:
    if path is None:
        return set()
    return {
        str(UUID(line.strip()))
        for line in outside_repo(path).read_text().splitlines()
        if line.strip()
    }


def safe_count(value: int, size: int) -> str:
    return "<5" if size < 5 else str(value)


async def build_report(
    backend: CohortBackend, start: datetime, end: datetime, now: datetime, operators: set[str]
) -> tuple[str, str]:
    accounts = [
        account for account in await backend.accounts(start, end) if account["id"] not in operators
    ]
    events = defaultdict(set)
    post_events: dict[str, list[dict[str, Any]]] = defaultdict(list)
    owners = {account["id"] for account in accounts}
    for event in await backend.cohort_events():
        if (
            event["owner"] in owners
            and event["workspace"] != "sample"
            and event["event"] in {"checkout_started", "subscription_paid", "post_marked_posted"}
            and in_window(event["timestamp"], start, now)
        ):
            events[event["owner"]].add(event["event"])
            if event["event"] == "post_marked_posted" and event["workspace"] == "own":
                post_events[event["owner"]].append(event)
    cohorts: dict[datetime, list[dict[str, bool]]] = defaultdict(list)
    works = WhatWorks()
    for account in accounts:
        owner = account["id"]
        document = await backend.document(owner)
        if sample(document):
            continue
        all_posts = posts(document)
        signup = timestamp(account["created_at"])
        works.add(document, signup, now)
        goal = goal_result(document, start=signup, end=now)
        cohorts[week_start(signup)].append(
            {
                "signed_up": True,
                "finished_setup": timestamp(mapping(document.get("onboarding")).get("completed_at"))
                is not None,
                "first_post_published": any(p.get("posted") is True for p in all_posts)
                or any(signup <= at < now for at in campaign_publications(document))
                or any(signup <= at < now for at in starter_publications(document).values()),
                "useful_week2_return": useful_week2(document, now, post_events[owner]),
                "checkout_started": "checkout_started" in events[owner],
                "settled_payment": "subscription_paid" in events[owner],
                "goal_counted": goal == "counted",
                "goal_not_counted": goal == "not_counted",
            }
        )
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(("iso_week", *METRICS))
    summary = [
        "# Weekly signup cohorts",
        "",
        "UTC account creation weeks. Counts are distinct accounts; "
        "<5 suppresses every count in a cohort under five accounts.",
        "",
    ]
    for week, rows in sorted(cohorts.items()):
        size = len(rows)
        mature = now >= week + timedelta(days=21)
        values = [
            "NOT YET"
            if metric == "useful_week2_return" and not mature
            else safe_count(sum(row[metric] for row in rows), size)
            for metric in METRICS
        ]
        label = f"{week.isocalendar().year}-W{week.isocalendar().week:02d}"
        writer.writerow((label, *values))
        summary.append(
            f"- {label}: {values[0]} signed up; {values[3]} useful week-2 returns; "
            f"{values[5]} settled payments."
        )
    summary.extend(
        (
            "",
            "Campaign posts and saved starters marked posted count toward first publication. "
            "Week 2 is days 7–14 after first posts were delivered. It counts another marked "
            "post or a save or correction to a linked result. Copies, downloads, views and opens "
            "do not establish a reviewed export. Payment means a recorded paid invoice; "
            "refunds are not represented by these events.",
            "",
            "Goal counted means the creator reported the goal's number by the report date, "
            "including an explicit 0. Goal not counted means they logged a result without that "
            "number. A zero saved by the old form may have been blank.",
            "",
        )
    )
    summary.extend(works.markdown())
    return output.getvalue(), "\n".join(summary)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True, help="Inclusive UTC account creation timestamp")
    parser.add_argument("--end", required=True, help="Exclusive UTC account creation timestamp")
    parser.add_argument(
        "--operators", type=Path, help="File of operator account UUIDs, one per line"
    )
    parser.add_argument(
        "--out", type=Path, required=True, help="New output prefix outside every Git checkout"
    )
    args = parser.parse_args(argv)
    try:
        start, end = timestamp(args.start), timestamp(args.end)
        now = datetime.now(UTC)
        if not start or not end or not start < end <= now:
            raise ReportError(
                "Use an ordered, timezone-aware account window ending no later than now."
            )
        operators = load_operators(args.operators)
        prefix = outside_repo(args.out)
        csv_path, md_path = (
            outside_repo(Path(str(prefix) + ".csv")),
            outside_repo(Path(str(prefix) + ".md")),
        )
        if csv_path.exists() or md_path.exists():
            raise ReportError("Output already exists; choose a new path.")

        async def run() -> tuple[str, str]:
            async with httpx.AsyncClient(timeout=30, follow_redirects=False) as http:
                backend = CohortBackend(get_operator_settings(), http, dict(os.environ))
                return await build_report(backend, start, end, now, operators)

        csv_text, md_text = asyncio.run(run())
        for path, content in ((csv_path, csv_text), (md_path, md_text)):
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as stream:
                stream.write(content)
        return 0
    except ReportError as err:
        print(str(err), file=sys.stderr)
    except Exception:
        print(
            "Report unavailable. Check operator access and input; no report written.",
            file=sys.stderr,
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
