#!/usr/bin/env python3
"""Read-only, pseudonymous 10-creator scorecard. Process credentials only; no dotenv.

Private-schema reads can be unavailable without changing Supabase exposure. Such
sources stay unknown, not zero. Never invoke a state-changing billing/usage RPC.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import io
import os
import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol
from uuid import UUID

import httpx
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.config import Settings, get_operator_settings  # noqa: E402
from src.models.outcome import (  # noqa: E402
    decided_counts,
    goal_count,
    primary_count,
    result_goal_count,
)


class ReportError(Exception):
    """Constant diagnostic safe for an operator terminal."""


class Evidence(BaseModel):
    document: dict[str, Any] = Field(default_factory=dict, repr=False)
    lifecycle: list[dict[str, Any]] | None = Field(default=None, repr=False)
    events: list[dict[str, Any]] | None = Field(default=None, repr=False)
    billing: list[dict[str, Any]] | None = Field(default=None, repr=False)
    notes: list[str] = Field(default_factory=list)


class CreatorRow(BaseModel):
    creator: str
    setup_minutes: float | None = None
    setup_10m: bool | None = None
    profile_right: str = "unknown"
    post_as_is: str = "unknown"
    day3_answer: str = "unknown"
    why_count: int = 0
    published_week1: bool | None = None
    edited_share: str = "unknown"
    published_low_edit: bool | None = None
    engaged_week2: bool | None = None
    checkout_clicked: bool | None = None
    billing_state: str = "unknown"
    campaign_posts_week1: int | None = None
    campaign_posts_week2: int | None = None
    goal_result: str = "unknown"


class Backend(Protocol):
    async def users(self, emails: list[str]) -> dict[str, str]: ...
    async def evidence(self, owner: str, start: datetime, end: datetime) -> Evidence: ...


def timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return result.astimezone(UTC) if result.tzinfo else None
    except ValueError:
        return None


def in_window(value: Any, start: datetime, end: datetime) -> bool:
    at = timestamp(value)
    return at is not None and start <= at < end


def mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def records(value: Any) -> list[dict[str, Any]]:
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def campaign_publications(document: dict[str, Any]) -> list[datetime]:
    return [
        at
        for post in records(document.get("campaign_posts"))
        if post.get("status") == "posted" and (at := timestamp(post.get("posted_at")))
    ]


def starter_publications(document: dict[str, Any]) -> dict[str, datetime]:
    """Each saved starter's first publication, independent of setup delivery."""
    posted: dict[str, datetime] = {}
    for post in records(document.get("starter_posts")):
        pid = post.get("id")
        at = timestamp(post.get("posted_at"))
        if (
            isinstance(pid, str)
            and re.fullmatch(r"starter_[0-9a-f]{12}", pid)
            and post.get("posted") is True
            and not post.get("campaign_id")
            and at
        ):
            posted[pid] = min(at, posted.get(pid, at))
    return posted


def choice(value: Any, allowed: set[str]) -> str:
    return value if isinstance(value, str) and value in allowed else "unknown"


def _result_metric(document: dict[str, Any], result: dict[str, Any]) -> str | None:
    """Prefer the goal saved with the result, then resolve older links within this workspace."""
    metric = result_goal_count(result)
    if metric:
        return metric

    fallback = primary_count(document.get("onboarding"))
    pid, cid = result.get("post_id"), result.get("campaign_id")
    if not isinstance(pid, str) or not pid:
        return fallback
    post = next((p for p in records(document.get("campaign_posts")) if p.get("id") == pid), None)
    if not post:
        return fallback  # Setup drafts were judged by the workspace goal.
    if post.get("status") != "posted" or (cid and post.get("campaign_id") != cid):
        return None
    if post.get("goal"):
        return goal_count(post["goal"]) or fallback
    owner = post.get("campaign_id")
    campaign = next(
        (c for c in records(document.get("campaigns")) if owner and c.get("id") == owner), None
    )
    return goal_count(mapping(campaign).get("goal")) or fallback


def result_in_window(result: dict[str, Any], start: datetime, end: datetime) -> bool:
    """A save or correction is one return, even when several timestamps fall in the window."""
    created = timestamp(result.get("created_at"))
    if created is None:
        return False
    times = (timestamp(result.get("updated_at")), timestamp(result.get("first_goal_counted_at")))
    return start <= created < end or any(
        at is not None and created <= at and start <= at < end for at in times
    )


def goal_result(
    document: dict[str, Any], start: datetime | None = None, end: datetime | None = None
) -> str:
    """Credit the first measured goal count in [start, end), including a measured zero."""
    start = start or datetime.min.replace(tzinfo=UTC)
    end = end or datetime.now(UTC)
    status = "no_result"
    for result in records(document.get("outcomes")):
        if not result_in_window(result, start, end):
            continue
        status = "not_counted"
        metric = _result_metric(document, result)
        if not metric or metric not in decided_counts(result):
            continue
        # An unknown answer can acquire its first number weeks after it was logged.
        # For older rows with no such timestamp, use the latest recorded save.
        first = result.get("first_goal_counted_at")
        if first is None:
            first = result.get("updated_at") or result.get("created_at")
        at = timestamp(first)
        created = timestamp(result.get("created_at"))
        if at and created and created <= at and start <= at < end:
            return "counted"
    return status


def score_creator(label: str, evidence: Evidence, start: datetime, end: datetime) -> CreatorRow:
    """Score observed activity within [start,end), never infer missing edit shares."""
    row = CreatorRow(creator=label)
    doc = evidence.document
    if (
        doc.get("mode") in {"sample", "demo"}
        or doc.get("workspace_mode") in {"sample", "demo"}
        or doc.get("is_sample") is True
    ):
        return row
    # A measured 0 counts as reporting the goal; an unmeasured count never reads as 0.
    row.goal_result = goal_result(doc, start, end)
    research = mapping(mapping(mapping(doc.get("preferences")).get("profile_meta")).get("research"))
    all_posts = records(research.get("first_posts")) + records(research.get("past_posts"))
    began, completed = (
        timestamp(research.get("started_at")),
        timestamp(research.get("posts_completed_at")),
    )
    # Retained drafts preserve the first delivery anchor when a later run completes.
    delivered = [t for p in all_posts if (t := timestamp(p.get("written_at")))]
    if completed:
        delivered.append(completed)
    completed = min(delivered) if delivered else None
    if began and completed and start <= began <= completed < end:
        row.setup_minutes = (completed - began).total_seconds() / 60
        row.setup_10m = row.setup_minutes <= 10
    feedback = mapping(research.get("feedback"))
    if in_window(feedback.get("answered_at"), start, end):
        row.profile_right = choice(feedback.get("profile_right"), {"yes", "mostly", "no"})
        row.post_as_is = choice(feedback.get("post_as_is"), {"yes", "with_edits", "no"})
    events = [e for e in records(evidence.events) if in_window(e.get("timestamp"), start, end)]
    if any(e.get("event") == "checkout_started" for e in events):
        row.checkout_clicked = True
    billing_states = {
        choice(
            x.get("status"),
            {
                "active",
                "trialing",
                "past_due",
                "incomplete",
                "incomplete_expired",
                "unpaid",
                "paused",
                "canceled",
            },
        )
        for x in records(evidence.billing)
    }
    row.billing_state = (
        next(iter(billing_states))
        if len(billing_states) == 1
        else (
            "multiple" if billing_states else "none" if evidence.billing is not None else "unknown"
        )
    )
    if row.setup_10m is None:
        buckets = [
            mapping(e.get("properties")).get("minutes")
            for e in events
            if e.get("event") == "setup_completed"
        ]
        if any(b in {"under_5", "under_10"} for b in buckets if isinstance(b, str)):
            row.setup_10m = True
        elif buckets and all(b == "over_20" for b in buckets):
            row.setup_10m = False
    # Lifecycle timing starts when the first posts were delivered, matching the email job.
    # No usable completion timestamp means no invented week boundaries.
    if not completed or not completed < end:
        return row
    week1_end, week2_end = completed + timedelta(days=7), completed + timedelta(days=14)
    w1_start, w1 = max(start, completed), min(end, week1_end)
    w2_start, w2_end = max(start, week1_end), min(end, week2_end)
    # Count saved publications separately. A mark alone says nothing about edits.
    publications = campaign_publications(doc)
    if w1_start < w1:
        row.campaign_posts_week1 = sum(w1_start <= at < w1 for at in publications)
    if w2_start < w2_end:
        row.campaign_posts_week2 = sum(w2_start <= at < w2_end for at in publications)
    events = [e for e in records(evidence.events) if in_window(e.get("timestamp"), start, end)]
    own = [e for e in events if mapping(e.get("properties")).get("workspace") == "own"]
    posts = [
        p
        for p in all_posts
        if p.get("posted") is True and in_window(p.get("posted_at"), w1_start, w1)
    ]
    published = [
        e
        for e in own
        if e.get("event") == "post_marked_posted" and in_window(e.get("timestamp"), w1_start, w1)
    ]
    shares = {
        choice(
            mapping(e.get("properties")).get("edited_share"), {"none", "under_half", "over_half"}
        )
        for e in published
    }
    if shares & {"none", "under_half"}:
        row.edited_share = "none" if "none" in shares else "under_half"
        row.published_low_edit = True
    elif shares:
        row.edited_share = "over_half" if shares == {"over_half"} else "unknown"
        # The existing over_half bucket includes exactly 50%, so it cannot prove >50%.
    day3 = [
        x
        for x in records(evidence.lifecycle)
        if x.get("kind") == "day3_checkin" and in_window(x.get("answered_at"), start, end)
    ]
    if day3:
        answer = max(day3, key=lambda x: timestamp(x.get("answered_at")))
        row.day3_answer = choice(answer.get("answer"), {"posted", "edited_and_posted", "skipped"})
        row.why_count = int(bool(answer.get("why")))
        # "Posted" or "Edited and posted" given in week 1 is week-1 publication. Since Dec 9
        # the answer also marks the post with the answer's time, so a later answer (or the post
        # it marked) never stands in for week 1. "Skipped" proves nothing either way.
        if in_window(answer.get("answered_at"), w1_start, w1) and row.day3_answer in {
            "posted",
            "edited_and_posted",
        }:
            posts.append({})
    starters = starter_publications(doc).values()
    if (
        posts
        or published
        or row.campaign_posts_week1
        or any(w1_start <= at < w1 for at in starters)
    ):
        row.published_week1 = True
    # Both the original save and a correction can establish a return. A link is optional.
    result = any(result_in_window(x, w2_start, w2_end) for x in records(doc.get("outcomes")))
    engagement = (
        result
        or any(in_window(x.get("answered_at"), w2_start, w2_end) for x in day3)
        or any(in_window(x.get("timestamp"), w2_start, w2_end) for x in own)
    )
    if engagement or row.campaign_posts_week2 or any(w2_start <= at < w2_end for at in starters):
        row.engaged_week2 = True
    return row


def totals(rows: list[CreatorRow]) -> list[dict[str, Any]]:
    result = []
    for field, target in (
        ("setup_10m", 7),
        ("published_low_edit", 6),
        ("engaged_week2", 4),
        ("checkout_clicked", 2),
    ):
        values = [getattr(row, field) for row in rows]
        count, unknown = values.count(True), values.count(None)
        status = "PASS" if count >= target else "FAIL" if count + unknown < target else "NOT YET"
        result.append(
            {
                "measure": field,
                "observed": count,
                "target": target,
                "unknown": unknown,
                "status": status,
            }
        )
    return result


def render(rows: list[CreatorRow], notes: list[str]) -> str:
    """Only validated enums, booleans, counts and generated row labels leave memory."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(CreatorRow.model_fields)
    for row in rows:
        writer.writerow(
            "NOT YET" if value is None else value for value in row.model_dump().values()
        )
    writer.writerow([])
    writer.writerow(["measure", "observed", "target", "unknown", "status"])
    for total in totals(rows):
        writer.writerow(total.values())
    for note in sorted(set(notes)):
        writer.writerow(["NOTE", note])
    return output.getvalue()


def safe_origin(value: str) -> str:
    url = httpx.URL(value)
    if (
        url.scheme != "https"
        or not url.host
        or url.username
        or url.password
        or url.query
        or url.fragment
        or url.path not in {"", "/"}
    ):
        raise ReportError("Use an HTTPS service origin without a path or credentials.")
    return str(url).rstrip("/")


class OperatorBackend:
    """Supabase GETs only; the optional PostHog POST contains a fixed SELECT query."""

    def __init__(self, settings: Settings, http: httpx.AsyncClient, env: dict[str, str]) -> None:
        if not settings.supabase_url or not settings.supabase_secret_key:
            raise ReportError("Set existing Supabase operator credentials in the process.")
        self.origin, self.key, self.http = (
            safe_origin(settings.supabase_url),
            settings.supabase_secret_key,
            http,
        )
        self.ph_key = env.get("POSTHOG_PERSONAL_API_KEY", "")
        self.ph_project = env.get("POSTHOG_PROJECT_ID", "")
        self.ph_origin = safe_origin(env.get("POSTHOG_QUERY_HOST", "https://us.posthog.com"))
        if self.ph_key and self.ph_project and not self.ph_project.isdigit():
            raise ReportError("PostHog project id must be numeric.")

    async def get(self, path: str, params: dict[str, str | int], *, private: bool = False) -> Any:
        headers = {"apikey": self.key, "Accept-Profile": "muse_private" if private else "public"}
        if self.key.startswith("eyJ"):
            headers["Authorization"] = "Bearer " + self.key
        response = await self.http.get(self.origin + path, params=params, headers=headers)
        if private and response.status_code in {400, 404, 406}:
            code = response.json().get("code")
            if code in {"PGRST106", "PGRST205", "42P01"}:
                return None
        response.raise_for_status()
        return response.json()

    async def users(self, emails: list[str]) -> dict[str, str]:
        found, seen = {}, set()
        for page in range(1, 1001):
            data = await self.get("/auth/v1/admin/users", {"page": page, "per_page": 1000})
            users = data.get("users")
            if not isinstance(users, list):
                raise ReportError("Account lookup returned invalid data.")
            for user in users:
                email = str(user.get("email", "")).strip().lower()
                if email in emails:
                    found[email] = str(UUID(user["id"]))
            if len(found) == len(emails) or len(users) < 1000:
                return found
            ids = {u.get("id") for u in users}
            if not ids - seen:
                raise ReportError("Account lookup pagination did not advance.")
            seen |= ids
        raise ReportError("Account lookup exceeded its page limit.")

    async def events(
        self, owner: str, start: datetime, end: datetime
    ) -> list[dict[str, Any]] | None:
        if not self.ph_key or not self.ph_project:
            return None
        # UUID/date serialization allows no arbitrary HogQL supplied by cohort files.
        owner = str(UUID(owner))
        query = (
            "SELECT event, timestamp, properties.workspace, "
            "properties.edited_share, properties.minutes "
            f"FROM events WHERE distinct_id = '{owner}' "
            f"AND timestamp >= toDateTime('{start.strftime('%Y-%m-%d %H:%M:%S')}') "
            f"AND timestamp < toDateTime('{end.strftime('%Y-%m-%d %H:%M:%S')}') "
            "AND (properties.workspace = 'own' OR event IN ('checkout_started','setup_completed')) "
            "ORDER BY timestamp LIMIT 10001"
        )
        response = await self.http.post(
            f"{self.ph_origin}/api/projects/{self.ph_project}/query/",
            headers={"Authorization": "Bearer " + self.ph_key},
            json={"query": {"kind": "HogQLQuery", "query": query}},
        )
        response.raise_for_status()
        data = response.json()
        rows = data.get("results")
        if not isinstance(rows, list) or len(rows) > 10000 or data.get("hasMore"):
            raise ReportError("Analytics result incomplete; use a smaller date window.")
        return [
            {
                "event": e[0],
                "timestamp": e[1],
                "properties": {"workspace": e[2], "edited_share": e[3], "minutes": e[4]},
            }
            for e in rows
        ]

    async def evidence(self, owner: str, start: datetime, end: datetime) -> Evidence:
        owner = str(UUID(owner))
        ws = await self.get(
            "/rest/v1/muse_workspaces", {"user_id": "eq." + owner, "select": "document"}
        )
        lifecycle = await self.get(
            "/rest/v1/lifecycle_emails",
            {"user_id": "eq." + owner, "select": "kind,answer,why,answered_at", "limit": 3},
            private=True,
        )
        # Billing stores subscription status and invoice payments, not checkout starts.
        # Read that state for context without counting it as an in-window click.
        billing = await self.get(
            "/rest/v1/billing_subscriptions",
            {"user_id": "eq." + owner, "select": "status", "limit": 1001},
            private=True,
        )
        if billing is not None and len(billing) > 1000:
            raise ReportError("Billing result incomplete.")
        notes = []
        if lifecycle is None:
            notes.append(
                "Lifecycle table missing or private schema unavailable; answers unknown. "
                "No schema settings changed."
            )
        if billing is None:
            notes.append("Private billing reads unavailable; checkout needs analytics evidence.")
        events = await self.events(owner, start, end)
        if events is None:
            notes.append("PostHog not configured; editing and checkout evidence may be unknown.")
        return Evidence(
            document=ws[0]["document"] if ws else {},
            lifecycle=lifecycle,
            events=events,
            billing=billing,
            notes=notes,
        )


async def build_report(backend: Backend, emails: list[str], start: datetime, end: datetime) -> str:
    owners = await backend.users(emails)
    rows, notes = [], []
    for index, email in enumerate(emails, 1):
        owner = owners.get(email)
        evidence = await backend.evidence(owner, start, end) if owner else Evidence()
        rows.append(score_creator(f"C{index}", evidence, start, end))
        notes.extend(evidence.notes)
    notes.append(
        "Weeks start at first-post completion; timestamps use UTC and the end is exclusive."
    )
    notes.append(
        "A saved starter marked posted can establish publication or a return. "
        "It leaves campaign counts and edit share unchanged."
    )
    notes.append(
        "Unknown is not failure. Missing/opted-out analytics cannot prove no real-world activity."
    )
    notes.append(
        "over_half includes exactly half in current instrumentation; "
        "no pass inferred from that bucket."
    )
    notes.append(
        "Billing state is current context only; checkout clicks require dated PostHog events."
    )
    notes.append(
        "goal_result counted means a result first reported the goal's number in this window. "
        "An explicit 0 counts. A zero saved by the old form may have been blank."
    )
    return render(rows, notes)


def outside_repo(path: Path) -> Path:
    path = path.expanduser().resolve()
    roots = [ROOT, Path(__file__).resolve().parents[1]]
    # Reject paths in any Git checkout, including the shared primary checkout.
    if any((parent / ".git").exists() for parent in (path.parent, *path.parents)) or any(
        path.is_relative_to(root) for root in roots
    ):
        raise ReportError("Keep cohort and output files outside Git repositories.")
    return path


def load_cohort(path: Path) -> list[str]:
    text = outside_repo(path).read_text()
    emails = [line.strip().lower() for line in text.splitlines() if line.strip()]
    if (
        len(emails) != 10
        or len(set(emails)) != 10
        or any(
            len(email) > 254
            or email.count("@") != 1
            or any(c.isspace() for c in email)
            or not all(email.split("@"))
            for email in emails
        )
    ):
        raise ReportError("Provide exactly 10 unique invited email addresses, one per line.")
    return emails


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cohort", type=Path, required=True)
    parser.add_argument("--start", required=True, help="Inclusive ISO UTC timestamp")
    parser.add_argument(
        "--end", required=True, help="Exclusive ISO UTC timestamp, not in the future"
    )
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        start, end = timestamp(args.start), timestamp(args.end)
        if not start or not end or not start < end <= datetime.now(UTC):
            raise ReportError(
                "Use an ordered, timezone-aware date window ending no later than now."
            )
        emails = load_cohort(args.cohort)
        output = outside_repo(args.out) if args.out else None
        if output and output.exists():
            raise ReportError("Output already exists; choose a new file.")

        async def run() -> str:
            async with httpx.AsyncClient(timeout=30, follow_redirects=False) as http:
                backend = OperatorBackend(get_operator_settings(), http, dict(os.environ))
                return await build_report(backend, emails, start, end)

        report = asyncio.run(run())
        if output:
            fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as stream:
                stream.write(report)
        else:
            print(report, end="")
        return 0
    except ReportError as err:
        print(str(err), file=sys.stderr)
    except Exception:
        # Upstream URLs, bodies, identities and exception text may contain secrets.
        print(
            "Report unavailable. Check operator access and input files; no changes made.",
            file=sys.stderr,
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
