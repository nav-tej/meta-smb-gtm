"""Dec 8: Create speaks LinkedIn.

Setup drafts a services seller's first posts for LinkedIn (playbook cell linkedin.post.leads) and
Home's services moves say "Post on LinkedIn", but Create only offered Instagram, Facebook, X and
TikTok: the post opened as an Instagram post and copied with "the link in my profile".
"""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from src.api.content_plan import router
from src.models.content_plan import ContentPlanRequest
from src.services.content_plan import GUIDANCE, TIPS, ContentPlanService, starter_plan


def _request(**changes: object) -> ContentPlanRequest:
    return ContentPlanRequest.model_validate(
        {
            "product": {
                "title": "Homepage Positioning Audit",
                "description": "A two-week review of how your homepage explains what you do.",
                "destination_url": "https://nplusalpha.test/audit",
            },
            "channels": ["linkedin"],
            "goal": "inquiries",
            "business_type": "services",
            **changes,
        }
    )


@pytest.mark.parametrize("business_type", ["services", "both", "products", None])
def test_linkedin_starter_plan_stays_on_linkedin(business_type: str | None) -> None:
    plan = starter_plan(_request(business_type=business_type))
    assert plan.recommended_channel == "linkedin"
    assert [post.channel for post in plan.posts] == ["linkedin"] * 3
    assert plan.recommended_format == "image"
    for post in plan.posts:
        # LinkedIn posts carry their link; "profile link" is Instagram's workaround.
        assert "profile link" not in post.cta.lower(), post.cta
        assert post.posting_tip.startswith(TIPS["linkedin"]), post.posting_tip
    assert plan.sources == [GUIDANCE["linkedin"]]
    assert plan.sources[0].url == (
        "https://business.linkedin.com/advertise/linkedin-pages/best-practices"
    )


def test_linkedin_tip_makes_no_claims_the_source_does_not() -> None:
    tip = TIPS["linkedin"].lower()
    assert "%" not in tip and "x more" not in tip and "best time" not in tip
    assert "algorithm" not in tip and "guarantee" not in tip


def test_route_accepts_linkedin_without_a_provider_call(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        ContentPlanService,
        "generate",
        AsyncMock(side_effect=AssertionError("No live call allowed")),
    )
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    response = TestClient(app).post(
        "/api/v1/content-plan",
        json={
            "product": {"title": "Homepage Positioning Audit"},
            "channels": ["linkedin"],
            "business_type": "services",
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["mode"] == "starter"
    assert data["recommended_channel"] == "linkedin"
    assert {post["channel"] for post in data["posts"]} == {"linkedin"}


def test_all_five_channels_fit_one_request_and_unknown_ones_do_not() -> None:
    every = ["instagram", "facebook", "x", "tiktok", "linkedin"]
    assert _request(channels=every).channels == every
    with pytest.raises(ValidationError):
        _request(channels=["unknown_channel"])
