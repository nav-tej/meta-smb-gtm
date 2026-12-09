"""Dec 8 (round 4): Create speaks Newsletter (email), Pinterest and Google Business Profile.

Setup writes first posts for email (books), pinterest (art/craft), and google_business
(services/craft). The content plan model, starter plan, validation, guidance sources, and
route must support all eight channels cleanly.
"""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from src.api.content_plan import router
from src.models.content_plan import ContentPlanRequest, ContentPost
from src.services.content_plan import (
    GUIDANCE,
    SYSTEM_PROMPT,
    TIPS,
    ContentPlanService,
    starter_plan,
)


def _request(**changes: object) -> ContentPlanRequest:
    return ContentPlanRequest.model_validate(
        {
            "product": {
                "title": "The Cedar Lighthouse Mystery",
                "description": "A coastal historical mystery set off the Oregon coast.",
                "destination_url": "https://pinepress.test/books/cedar-lighthouse",
            },
            "channels": ["email"],
            "goal": "sales",
            "business_type": "products",
            "creator_kind": "books",
            **changes,
        }
    )


@pytest.mark.parametrize(
    ("channel", "expected_format", "expected_source_url"),
    [
        ("email", "text", None),
        ("pinterest", "image", "https://business.pinterest.com/creative-best-practices/"),
        ("google_business", "image", "https://support.google.com/business/answer/7342169"),
    ],
)
@pytest.mark.parametrize("business_type", ["products", "services", "both", None])
def test_new_channel_starter_plans_keep_channel_format_tip_cta_and_sources(
    channel: str,
    expected_format: str,
    expected_source_url: str | None,
    business_type: str | None,
) -> None:
    plan = starter_plan(_request(channels=[channel], business_type=business_type))
    assert plan.recommended_channel == channel
    assert plan.recommended_format == expected_format
    assert [post.channel for post in plan.posts] == [channel] * 3
    assert plan.posts[0].format == expected_format
    for post in plan.posts:
        assert "profile link" not in post.cta.lower(), post.cta
        assert post.posting_tip.startswith(TIPS[channel]), post.posting_tip
        assert "—" not in post.posting_tip
        assert "muse" not in post.posting_tip.lower()
    if expected_source_url is None:
        assert channel not in GUIDANCE
        assert plan.sources == []
    else:
        assert plan.sources == [GUIDANCE[channel]]
        assert plan.sources[0].url == expected_source_url


def test_pinterest_rejects_text_only_format_and_accepts_image_and_video() -> None:
    base = {
        "day_offset": 0,
        "channel": "pinterest",
        "hook": "Coastal stoneware mug",
        "caption": "Hand-thrown stoneware mug glazed in sea glass blue.",
        "cta": "See it in my shop.",
        "visual_direction": "Vertical photo of the mug in natural light.",
        "posting_tip": TIPS["pinterest"],
    }
    with pytest.raises(ValidationError, match="Pinterest Pin needs an image or video"):
        ContentPost.model_validate({**base, "format": "text"})
    for fmt in ("image", "video"):
        post = ContentPost.model_validate({**base, "format": fmt})
        assert post.channel == "pinterest" and post.format == fmt


@pytest.mark.parametrize("channel", ["email", "pinterest", "google_business"])
def test_new_channel_tips_make_no_unsupported_claims(channel: str) -> None:
    tip = TIPS[channel].lower()
    assert "%" not in tip and "x more" not in tip and "best time" not in tip
    assert "algorithm" not in tip and "guarantee" not in tip
    assert "—" not in TIPS[channel]
    assert "muse" not in tip


def test_system_prompt_mentions_new_channels() -> None:
    low = SYSTEM_PROMPT.lower()
    assert "pinterest" in low
    assert "newsletter" in low or "email" in low
    assert "google business profile" in low


@pytest.mark.parametrize("channel", ["email", "pinterest", "google_business"])
def test_route_accepts_each_new_channel_without_provider_call(
    monkeypatch: pytest.MonkeyPatch, channel: str
) -> None:
    """Mutation #3 guard: server route accepts google_business, email, and pinterest cleanly."""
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
            "product": {
                "title": "Seasonal Studio Session",
                "destination_url": "https://studio.example/book",
            },
            "channels": [channel],
            "business_type": "services" if channel == "google_business" else "products",
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["mode"] == "starter"
    assert data["recommended_channel"] == channel
    assert {post["channel"] for post in data["posts"]} == {channel}


def test_all_eight_channels_fit_one_request_and_sources_tolerate_email() -> None:
    every = [
        "instagram",
        "facebook",
        "x",
        "tiktok",
        "linkedin",
        "email",
        "pinterest",
        "google_business",
    ]
    req = _request(channels=every)
    assert req.channels == every
    plan = starter_plan(req)
    assert [s.url for s in plan.sources] == [GUIDANCE[ch].url for ch in every if ch in GUIDANCE]
    with pytest.raises(ValidationError):
        _request(channels=["myspace"])
