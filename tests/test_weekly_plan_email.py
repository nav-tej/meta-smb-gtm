"""Own-workspace plan rendering, with no external calls or sample fallback."""

from __future__ import annotations

import html
import json
from copy import deepcopy
from pathlib import Path
from typing import Any
from unittest.mock import Mock
from urllib.parse import urlencode

import pytest

from src.config import Settings
from src.services import campaigns, digest_email
from src.services import weekly_plan_email as plan


def document(kind: str = "art") -> dict[str, Any]:
    return {
        "onboarding": {
            "business_name": "Willow Studio",
            "business_type": "services" if kind == "services" else "products",
            "creator_kind": kind,
        },
        "preferences": {
            "access": {"minutes_per_week": 5},
            "profile_meta": {
                "research": {
                    "posts_completed_at": "2026-11-30T12:00:00Z",
                    "first_posts": [
                        {
                            "id": "already",
                            "hook": "Already posted",
                            "caption": "Old",
                            "posted": True,
                        },
                        {
                            "id": "next & one",
                            "hook": "My <work>",
                            "caption": "A full caption.\n" + "Last sentence. " * 100,
                            "cta": "See my work",
                            "posted": False,
                        },
                    ],
                }
            },
            "competitor_checks": {
                "https://other.invalid": {"status": "changed", "name": "Another studio"}
            },
        },
        "outcomes": [
            {"title": "First inquiry", "date": "2026-12-02", "clicks": 3},
            {"title": "Older", "date": "2026-11-01"},
        ],
    }


@pytest.fixture(autouse=True)
def settings(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = Settings(
        app_url="https://app.invalid",
        email_postal_address="123 Example Street",
        email_reply_to="hello@example.invalid",
    )
    monkeypatch.setattr(plan, "get_settings", lambda: cfg)
    monkeypatch.setattr(digest_email, "get_settings", lambda: cfg)


@pytest.mark.parametrize("kind", ["art", "services", "books"])
def test_four_rows_real_workspace_full_next_post(kind: str) -> None:
    doc = document(kind)
    original = deepcopy(doc)
    rows = plan.plan_rows(doc)
    assert [r[0] for r in rows] == ["Changed", "Move", "Post", "Result"]
    assert "Another studio" in rows[0][1]
    assert rows[1][1] != "Add your business details to choose your next move."
    post = doc["preferences"]["profile_meta"]["research"]["first_posts"][1]
    assert post["caption"] in rows[2][1]
    assert "Already posted" not in rows[2][1]
    assert rows[2][3].endswith("/today?from=setup&post=next+%26+one")
    assert "First inquiry" in rows[3][1] and "3 clicks" in rows[3][1]
    assert doc == original
    subject, body, text = plan.render_weekly_plan(
        doc, "https://app.invalid/unsubscribe", free_account=True
    )
    assert subject == "This week's plan"
    assert "My &lt;work&gt;" in body and "My <work>" not in body
    assert post["caption"] in text
    assert "3 free runs used? Starter is $12 a month" in body
    assert "/?plans=1" in text and "123 Example Street" in text
    assert "Sarabjit" not in text and "Ek Onkar" not in text


def test_empty_and_sample_never_use_sample_ranker(monkeypatch: pytest.MonkeyPatch) -> None:
    rank = Mock(side_effect=AssertionError("No sample ranker"))
    monkeypatch.setattr(plan.seller_memory, "rank_seller_recommendations", rank)
    for doc in (
        {},
        {**document(), "mode": "sample"},
        {"onboarding": {"business_name": "Incomplete"}},
    ):
        _, body, text = plan.render_weekly_plan(doc, "/leave")
        assert "No results logged yet" in text
        assert "Another studio" not in body
        assert "Starter" not in text
    rank.assert_not_called()


def test_over_budget_and_owner_context_reaches_ranker(monkeypatch: pytest.MonkeyPatch) -> None:
    rank = Mock(
        return_value={
            "recommendations": [
                {
                    "title": "Your move",
                    "action": "Your action",
                    "estimated_minutes": 45,
                    "over_budget": True,
                }
            ]
        }
    )
    monkeypatch.setattr(plan.seller_memory, "rank_seller_recommendations", rank)
    row = plan.plan_rows(document("books"))[1]
    assert "Your action" in row[1] and "45 minutes" in row[1] and "Heads up" in row[1]
    assert rank.call_args.kwargs["creator_kind"] == "books"
    assert rank.call_args.kwargs["business_type"] == "products"


def test_no_checks_no_outcomes_and_all_posted() -> None:
    doc = document("services")
    doc["preferences"]["competitor_checks"] = {}
    doc["outcomes"] = []
    doc["preferences"]["profile_meta"]["research"]["first_posts"][1]["posted_at"] = (
        "2026-12-02T00:00:00Z"
    )
    rows = plan.plan_rows(doc)
    assert "No completed checks" in rows[0][1]
    assert rows[2][3] == "https://app.invalid/today"
    assert "Log how it did" in rows[3][1]
    assert rows[3][2] == "Log how it did"


def test_wrong_root_research_is_not_used() -> None:
    doc = document()
    doc["profile_meta"] = doc["preferences"].pop("profile_meta")
    assert plan.first_posts(doc) == []


# ---------- Dec 9: the Post and Result rows follow an active campaign ----------

APP = "https://app.invalid"
CAMPAIGN = "cmp_0123456789ab"
FIXTURES = Path(__file__).parent / "fixtures" / "campaigns"


def draft(n: int, channel: str = "linkedin", **fields: Any) -> dict[str, Any]:
    """A setup draft for the campaign's audience (ASCII words under 80 characters)."""
    return {
        "id": f"setup-post-founders-v{n}",
        "channel": channel,
        "hook": f"Hook for post {n}",
        "caption": f"Caption for post {n}.",
        "cta": "Book a planning call.",
        "offer_ref": "Planning session",
        "audience_id": "aud-founders",
        "posted": False,
        "posted_at": None,
        **fields,
    }


def posted(n: int, **fields: Any) -> dict[str, Any]:
    return draft(n, posted=True, posted_at=f"2026-12-0{n}T15:00:00+00:00", **fields)


def logged(n: int) -> dict[str, Any]:
    """A result logged from the post's own link (post_id), never matched by title."""
    return {
        "id": f"out-{n}",
        "title": "Planning session",
        "date": f"2026-12-0{n + 1}",
        "channel": "linkedin",
        "post_id": f"setup-post-founders-v{n}",
        "campaign_id": CAMPAIGN,
        "created_at": f"2026-12-0{n + 1}T10:00:00+00:00",
    }


def campaign_record(**fields: Any) -> dict[str, Any]:
    return {
        "id": CAMPAIGN,
        "audience_id": "aud-founders",
        "audience_name": "Busy founders",
        "offer_ref": "Planning session",
        "channel": "linkedin",
        "goal": "leads",
        "weekly_minutes": 30,
        "draft_ids": [f"setup-post-founders-v{n}" for n in (1, 2, 3)],
        "status": "active",
        "request_id": "test-campaign-0001",
        "research_rev": "",
        "created_at": "2026-12-02T10:00:00+00:00",
        "updated_at": "2026-12-02T10:00:00+00:00",
        **fields,
    }


def campaign_document(
    posts: list[dict[str, Any]], results: list[dict[str, Any]] | None = None, **campaign: Any
) -> dict[str, Any]:
    doc = document("services")
    research = doc["preferences"]["profile_meta"]["research"]
    research["audiences"] = [{"id": "aud-founders", "name": "Busy founders"}]
    research["first_posts"] = posts
    doc["outcomes"] = results or []
    doc["campaigns"] = [campaign_record(**campaign)]
    return doc


def log_link(n: int) -> str:
    params = {
        "title": "Planning session",
        "channel": "linkedin",
        "post": f"setup-post-founders-v{n}",
        "campaign": CAMPAIGN,
    }
    return APP + "/progress?" + urlencode(params)


@pytest.mark.parametrize(
    "campaigns",
    [
        None,
        [],
        [campaign_record(status="paused")],
        [campaign_record(status="archived")],
        [{"id": "cmp_bad", "status": "active"}],
    ],
)
def test_without_an_active_campaign_the_rows_are_unchanged(
    campaigns: list[dict[str, Any]] | None,
) -> None:
    doc = document()
    before = plan.plan_rows(deepcopy(doc))
    if campaigns is not None:
        doc["campaigns"] = campaigns
    assert plan.plan_rows(doc) == before
    assert before[2][3] == APP + "/today?from=setup&post=next+%26+one"
    assert before[3][3] == APP + "/progress"


@pytest.mark.parametrize(
    ("posts", "results", "campaign", "label", "action", "link"),
    [
        (
            [posted(1), draft(2), draft(3)],
            [logged(1)],
            {},
            "Finish post 2 of 3",
            "Open in Create",
            APP + "/today?from=setup&post=setup-post-founders-v2",
        ),
        (
            [posted(1, channel="pinterest"), draft(2, "pinterest"), draft(3, "pinterest")],
            [logged(1)],
            {"channel": "pinterest"},
            "Add a photo to post 2",
            "Open in Create",
            APP + "/today?from=setup&post=setup-post-founders-v2",
        ),
        (
            [posted(1), posted(2), posted(3)],
            [logged(1), logged(2)],
            {},
            "Log how post 3 did",
            "Log how it did",
            log_link(3),
        ),
        (
            [posted(1), posted(2), posted(3)],
            [logged(1), logged(2), logged(3)],
            {},
            "Write the next post",
            "Open in Create",
            APP + f"/today?from=campaign&campaign={CAMPAIGN}",
        ),
        (
            [],
            [],
            {"draft_ids": []},
            "Write the first post",
            "Open in Create",
            APP + f"/today?from=campaign&campaign={CAMPAIGN}",
        ),
        (
            [posted(1), draft(2), draft(3)],
            [],
            {"audience_id": "aud-gone"},
            "Your research changed. Review this campaign",
            "Review your research",
            APP + "/profile#competitors",
        ),
    ],
)
def test_post_row_follows_the_campaigns_next_action(
    posts: list[dict[str, Any]],
    results: list[dict[str, Any]],
    campaign: dict[str, Any],
    label: str,
    action: str,
    link: str,
) -> None:
    doc = campaign_document(posts, results, **campaign)
    original = deepcopy(doc)
    rows = plan.plan_rows(doc)
    assert doc == original
    title, content, button, href = rows[2]
    channel = "Pinterest" if campaign.get("channel") == "pinterest" else "LinkedIn"
    assert (title, button, href) == ("Post", action, link)
    assert content.startswith(f"Your campaign: Busy founders on {channel}\n{label}")
    if label.startswith(("Finish", "Add a photo")):
        assert "Hook for post 2\n\nCaption for post 2.\n\nBook a planning call." in content
    elif label.startswith("Log how"):
        assert content.endswith("\n\nHook for post 3") and "Caption" not in content
    else:
        assert "Hook for post" not in content
    _, body, text = plan.render_weekly_plan(doc, "https://app.invalid/unsubscribe")
    assert label in text and html.escape(link, quote=True) in body
    assert "Muse" not in content and chr(0x2014) not in content  # no em dash


def test_result_link_names_the_posted_post_still_without_a_result() -> None:
    doc = campaign_document([posted(1), draft(2), draft(3)])
    rows = plan.plan_rows(doc)
    assert "Finish post 2 of 3" in rows[2][1]
    assert rows[3][2:] == ("Log how it did", log_link(1))
    assert rows[3][1] == "No results logged yet. Log how it did after you post."
    doc["outcomes"] = [logged(1)]
    assert plan.plan_rows(doc)[3][3] == APP + "/progress"
    # The log row itself names its post too.
    doc = campaign_document([posted(1), posted(2), draft(3)], [logged(1)])
    assert plan.plan_rows(doc)[3][3] == log_link(2)


def test_result_link_reads_past_posts_after_a_rerun() -> None:
    doc = campaign_document([draft(3)], [logged(1)])
    doc["preferences"]["profile_meta"]["research"]["past_posts"] = [posted(1), posted(2)]
    assert "Finish post" in plan.plan_rows(doc)[2][1]
    assert plan.plan_rows(doc)[3][3] == log_link(2)


def test_without_campaign_only_a_newer_post_gets_a_named_result_link() -> None:
    doc = document()
    doc["preferences"]["profile_meta"]["research"]["first_posts"][0].update(
        {"channel": "linkedin", "offer_ref": "A useful result", "posted_at": "2026-12-03T12:00:00Z"}
    )
    row = plan.plan_rows(doc)[3]
    assert row[3] == APP + "/progress?title=A+useful+result&channel=linkedin&post=already"
    doc["outcomes"][0]["updated_at"] = "2026-12-05T12:00:00Z"
    assert plan.plan_rows(doc)[3][3] == row[3]
    doc["outcomes"][0]["created_at"] = "2026-12-04T12:00:00Z"
    assert plan.plan_rows(doc)[3][3] == APP + "/progress"
    doc["outcomes"][0]["orders"] = 1
    doc["outcomes"][0]["clicks"] = 1
    assert "1 order · 1 click" in plan.plan_rows(doc)[3][1]


def test_a_campaign_with_work_comes_before_one_to_review() -> None:
    doc = campaign_document([posted(1), draft(2), draft(3)], [logged(1)])
    gone = campaign_record(
        id="cmp_aaaaaaaaaaaa", audience_id="aud-gone", draft_ids=[], request_id="test-gone-0001"
    )
    doc["campaigns"].insert(0, gone)
    assert "Finish post 2 of 3" in plan.plan_rows(doc)[2][1]
    doc["campaigns"] = [gone]
    assert plan.plan_rows(doc)[2][2:] == ("Review your research", APP + "/profile#competitors")


@pytest.mark.parametrize(
    ("name", "label", "link"),
    [
        ("art", "Add a photo to post 2", "/today?from=setup&post=art-post-2"),
        ("services", "Log how post", "/progress?"),
        ("author", "Finish post 1 of 3", "/today?from=setup&post=book-post-1"),
    ],
)
def test_campaign_fixtures_follow_their_campaign(name: str, label: str, link: str) -> None:
    doc = json.loads((FIXTURES / f"{name}.json").read_text())
    post_row, result_row = plan.plan_rows(doc)[2:]
    assert post_row[1].startswith("Your campaign: ") and label in post_row[1]
    assert post_row[3].startswith(APP + link)
    if name == "services":
        for href in (post_row[3], result_row[3]):
            assert "post=svc-post-" in href and "campaign=cmp_b1c2d3e4f5a6" in href
    else:
        assert result_row[3] == APP + "/progress"


@pytest.mark.parametrize("free_account", [True, False])
def test_campaign_post_words_and_link_in_pack_and_monday_email(free_account: bool) -> None:
    doc = campaign_document([posted(1)], [logged(1)])
    doc, post, _ = campaigns.create_post(doc, CAMPAIGN, "email-test")
    pid = post["id"]
    doc, _, _ = campaigns.update_post(
        doc, CAMPAIGN, pid, {"hook": "A <new> hook", "caption": "Edited caption", "cta": "Ask us"}
    )
    _, body, text = plan.render_weekly_plan(doc, "/leave", free_account=free_account)
    link = APP + f"/today?from=campaign&campaign={CAMPAIGN}&post={pid}"
    assert "Finish post 2 of 2" in text and link in text and html.escape(link) in body
    assert "A <new> hook\n\nEdited caption\n\nAsk us" in text and "A &lt;new&gt; hook" in body

    doc, _, _ = campaigns.update_post(doc, CAMPAIGN, pid, {"status": "posted"})
    _, body, text = plan.render_weekly_plan(doc, "/leave", free_account=free_account)
    assert "Log how post 2 did\n\nA <new> hook" in text and "Edited caption" not in text
    link = log_link(1).replace("setup-post-founders-v1", pid)
    assert text.count(link) == 2 and body.count(html.escape(link)) == 2


def test_result_row_keeps_a_measured_zero_apart_from_an_unmeasured_count() -> None:
    """Typed results name every count the seller reported, 0 included, and nothing else."""
    doc = document()
    newest = {"title": "Mug post", "date": "2026-12-05", "created_at": "2026-12-05T10:00:00Z"}
    head = "Last logged: Mug post · 2026-12-05"

    def row(result: dict[str, Any]) -> str:
        doc["outcomes"] = [{**newest, **result}]
        return plan.plan_rows(doc)[3][1]

    assert row({"measured": ["orders"], "orders": 0, "status": "reported"}) == head + " · 0 orders"
    # An unmeasured count is left out, even with a stray stored 0.
    stray = {"measured": ["clicks"], "clicks": 3, "orders": 0, "status": "reported"}
    assert row(stray) == head + " · 3 clicks"
    goals = {"measured": ["signups", "inquiries", "bookings"], "signups": 1, "inquiries": 2}
    assert row({**goals, "bookings": 0}) == head + " · 1 signup · 2 inquiries · 0 bookings"
    assert row({"measured": [], "status": "unknown"}) == head + " · numbers not known yet"
    # A legacy result shows only numbers above 0, as before: the old form saved a blank as 0.
    assert row({"orders": 0, "clicks": 2, "reach": 0, "revenue": 0.0}) == head + " · 2 clicks"
    assert row({"orders": 1, "clicks": 1}) == head + " · 1 order · 1 click"


def test_result_row_words_an_authors_orders_as_copies_sold() -> None:
    """Results' and Home's rule (`campaigns._goal_words`): an author's orders are copies sold,
    unless the result was logged as a sale. Other sellers keep orders."""
    newest = {"title": "Launch post", "date": "2026-12-05", "created_at": "2026-12-05T10:00:00Z"}
    head = "Last logged: Launch post · 2026-12-05"

    def row(kind: str, result: dict[str, Any]) -> str:
        doc = document(kind)
        doc["outcomes"] = [{**newest, **result}]
        return plan.plan_rows(doc)[3][1]

    assert row("books", {"orders": 2}) == head + " · 2 copies sold"
    typed = {"measured": ["orders"], "orders": 1, "status": "reported"}
    assert row("books", typed) == head + " · 1 copy sold"
    assert row("books", {"orders": 2, "starter_goal": "sale"}) == head + " · 2 orders"
    assert row("art", {"orders": 2, "starter_goal": "book_sales"}) == head + " · 2 copies sold"
    assert row("services", {"orders": 1, "clicks": 3}) == head + " · 1 order · 3 clicks"
    assert row("art", {"orders": 1}) == head + " · 1 order"
