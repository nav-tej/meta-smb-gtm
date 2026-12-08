"""Own-workspace plan rendering, with no external calls or sample fallback."""

from __future__ import annotations

from copy import deepcopy
from typing import Any
from unittest.mock import Mock

import pytest

from src.config import Settings
from src.services import digest_email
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
    assert "Log a result" in rows[3][1]


def test_wrong_root_research_is_not_used() -> None:
    doc = document()
    doc["profile_meta"] = doc["preferences"].pop("profile_meta")
    assert plan.first_posts(doc) == []
