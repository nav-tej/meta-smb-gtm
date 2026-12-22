"""Fixes from the Dec 9 read-only review of the campaign routes (findings 1 to 11).

Synthetic fixtures only (tests/fixtures/campaigns/). No network and no model calls.
"""

from __future__ import annotations

import copy
from typing import Any
from urllib.parse import parse_qs, quote_plus, urlsplit

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.api.main import app
from src.clients.supabase import SupabaseError
from src.models.campaigns import (
    CampaignCreateRequest,
    CampaignUpdateRequest,
    DestinationCreateRequest,
)
from src.services import campaigns as service
from src.services.accounts import AccountSession
from tests.test_campaigns import OTHER, OWNER, SAME_ORIGIN, fixture, server  # noqa: F401

ART = "cmp_a1b2c3d4e5f6"
SECOND = "cmp_f1f2f3f4f5f6"
JAPANESE = "手作りの陶器のマグカップ" * 8  # 96 characters, 9 encoded characters each


def research(doc: dict[str, Any]) -> dict[str, Any]:
    return doc["preferences"]["profile_meta"]["research"]


def views(doc: dict[str, Any]) -> dict[str, Any]:
    logged = service.logged_for(doc)
    return {
        c.id: service.view(c, doc, research_live=True, logged=logged)
        for c in service.campaigns(doc)
    }


def place(url: str = "claysguild.test", **changes: Any) -> DestinationCreateRequest:
    return DestinationCreateRequest(url=url, expected_version=0, **changes)


# ---------- 1. a long title in any script ----------


def test_a_long_title_in_any_script_fits_the_log_link(server: dict[str, Any]) -> None:  # noqa: F811
    doc = fixture("art")
    for post in research(doc)["first_posts"]:
        post.update(offer_ref=JAPANESE, posted=True, posted_at="2026-12-03T15:00:00+00:00")
    doc["outcomes"] = []
    action = views(doc)[ART].next_action
    assert action.kind == "log_result" and len(action.href) <= 2048
    title = parse_qs(urlsplit(action.href).query)["title"][0]
    assert JAPANESE.startswith(title) and len(quote_plus(title)) <= service.LINK_TITLE_ENCODED
    server["doc"] = doc
    with TestClient(app) as client:
        resp = client.get("/api/v1/campaigns", headers={"X-Muse-Owner": OWNER})
    assert resp.status_code == 200, resp.text


def test_one_unreadable_campaign_never_breaks_a_list_or_a_save(
    server: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(*_args: Any, **_kwargs: Any) -> Any:
        raise ValueError("a record that doesn't read")

    monkeypatch.setattr(service, "view", broken)
    with TestClient(app) as client:
        listed = client.get("/api/v1/campaigns", headers={"X-Muse-Owner": OWNER})
        assert listed.status_code == 200, listed.text
        (item,) = listed.json()["campaigns"]
        assert item["next_action"]["kind"] == "none" and item["next_action"]["href"] == ""
        paused = client.patch(
            f"/api/v1/campaigns/{ART}",
            json={"status": "paused", "expected_owner": OWNER, "expected_version": 7},
            headers=SAME_ORIGIN,
        )
    assert paused.status_code == 200, paused.text
    assert len(server["saves"]) == 1 and paused.json()["version"] == 8


# ---------- 2. drafts and results that belong to the campaign ----------


def test_posts_written_after_the_campaign_started_join_it() -> None:
    doc = fixture("art")
    doc["campaigns"][0]["draft_ids"] = []
    view = views(doc)[ART]
    assert view.drafts_total == 3 and view.next_action.kind != "prepare_draft"


def test_a_result_from_before_the_posts_were_written_never_counts_for_them() -> None:
    doc = fixture("art")
    assert views(doc)[ART].results_logged == 1
    research(doc)["posts_completed_at"] = "2026-12-05T00:00:00+00:00"  # "Run again" after it
    assert views(doc)[ART].results_logged == 0


# ---------- 3. title-only results ----------


def test_title_only_results_need_the_whole_title_and_the_same_platform() -> None:
    post = {
        "id": "p1",
        "offer_ref": "Spring sale on prints",
        "channel": "pinterest",
        "posted": True,
        "posted_at": "2026-12-01T00:00:00+00:00",
    }

    def matched(title: str, channel: str, posts: list[dict[str, Any]] | None = None) -> set[str]:
        result = {"title": title, "channel": channel, "created_at": "2026-12-02T00:00:00+00:00"}
        return set(service.logged_posts(posts or [post], [result]))

    assert matched("Spr", "pinterest") == set()
    assert matched("Spring sale on prints", "instagram_feed") == set()
    assert matched("spring  SALE on prints", "pinterest") == {"p1"}
    assert matched("Spring sale on prints", "") == {"p1"}  # older results have no channel
    instagram = [{**post, "channel": "instagram"}]
    assert matched("Spring sale on prints", "instagram_feed", instagram) == {"p1"}


def test_one_title_only_result_is_counted_once_across_campaigns() -> None:
    doc = fixture("art")
    base = research(doc)["first_posts"][0]
    research(doc)["first_posts"] = [
        {**base, "id": "mug-a", "audience_id": "aud-gift-buyers", "posted_at": "2026-12-02"},
        {**base, "id": "mug-b", "audience_id": "aud-cafe-owners", "posted_at": "2026-12-03"},
    ]
    doc["outcomes"] = [
        {"title": base["offer_ref"], "channel": "pinterest", "created_at": "2026-12-05"}
    ]
    cafe = copy.deepcopy(doc["campaigns"][0])
    cafe.update(id=SECOND, audience_id="aud-cafe-owners", request_id="req-cafe-00001")
    cafe["draft_ids"] = ["mug-b"]
    doc["campaigns"][0]["draft_ids"] = ["mug-a"]
    doc["campaigns"].append(cafe)
    by_id = views(doc)
    assert by_id[ART].results_logged + by_id[SECOND].results_logged == 1


# ---------- 4. one active campaign per audience and channel ----------


def test_a_resume_or_channel_change_never_makes_a_second_active_pair() -> None:
    doc, second, created = service.create(
        fixture("art"),
        CampaignCreateRequest(
            audience_id="aud-gift-buyers", request_id="req-second-0001", channel="instagram"
        ),
    )
    assert created
    with pytest.raises(service.CampaignError) as err:
        service.update(doc, second.id, CampaignUpdateRequest(channel="pinterest"))
    assert err.value.status_code == 409
    paused, _c, _ = service.update(doc, second.id, CampaignUpdateRequest(status="paused"))
    moved, _c, _ = service.update(paused, second.id, CampaignUpdateRequest(channel="pinterest"))
    with pytest.raises(service.CampaignError):
        service.update(moved, second.id, CampaignUpdateRequest(status="active"))


# ---------- 5 and 8. destinations ----------


@pytest.mark.parametrize(
    "url",
    [
        "0x7f.0.0.1",
        "0177.0.0.1",
        "127.1",
        "１２７.０.０.１",
        "x.ｌｏｃａｌｈｏｓｔ",
        "http://[::127.0.0.1]/",
        "http://[64:ff9b::7f00:1]/",
        "http://[2606:4700:4700::1111]/events",
        "claysguild.test/a b",
        "claysguild.test/\x01x",
        "router.lan/admin",
    ],
)
def test_every_spelling_of_an_address_without_a_public_name_is_refused(url: str) -> None:
    with pytest.raises(service.CampaignError) as err:
        service.clean_destination_url(url)
    assert err.value.status_code == 422


def test_addresses_keep_their_query_and_come_out_ascii() -> None:
    clean = service.clean_destination_url
    assert clean("example.com/e?next=https://x.test") == "https://example.com/e?next=https://x.test"
    assert clean("https://例え.jp/パス") == "https://xn--r8jz45g.jp/%E3%83%91%E3%82%B9"


def test_an_address_too_long_after_cleaning_is_a_plain_422(server: dict[str, Any]) -> None:  # noqa: F811
    body = {"url": "claysguild.test/" + "a" * 480, "expected_owner": OWNER, "expected_version": 7}
    with TestClient(app) as client:
        resp = client.post(f"/api/v1/campaigns/{ART}/destinations", json=body, headers=SAME_ORIGIN)
    assert resp.status_code == 422 and resp.json()["detail"] == service.TOO_LONG
    assert server["saves"] == []


def test_place_notes_lose_control_characters_and_a_full_list_refuses_more(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _doc, dst, _ = service.add_destination(fixture("art"), ART, place(name="Clay\x01 guild\x07"))
    assert dst.name == "Clay guild"
    monkeypatch.setattr(service, "CAMPAIGNS_BYTE_BUDGET", 500)
    with pytest.raises(service.CampaignError) as err:
        service.add_destination(fixture("art"), ART, place())
    assert err.value.status_code == 409 and err.value.detail == service.FULL


def test_a_destination_kind_from_a_newer_writer_keeps_the_campaign() -> None:
    doc, _dst, _ = service.add_destination(fixture("art"), ART, place())
    doc["campaigns"][0]["destinations"][0]["kind"] = "podcast"
    (campaign,) = [c for c in service.campaigns(doc) if c.id == ART]
    assert campaign.destinations[0].kind == "podcast"
    _doc, paused, changed = service.update(doc, ART, CampaignUpdateRequest(status="paused"))
    assert changed and paused.destinations[0].kind == "podcast"


# ---------- 6 and 7. versions and headers ----------


def test_a_write_without_a_version_gets_the_current_one(server: dict[str, Any]) -> None:  # noqa: F811
    with TestClient(app) as client:
        resp = client.patch(
            f"/api/v1/campaigns/{ART}",
            json={"status": "paused", "expected_owner": OWNER},
            headers=SAME_ORIGIN,
        )
    assert resp.status_code == 409 and resp.json()["server_version"] == 7
    assert resp.headers["cache-control"] == "no-store"
    assert server["saves"] == []


def test_a_write_that_loses_a_race_gets_the_winning_version(
    server: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def raced(*_args: Any, **_kwargs: Any) -> Any:
        server["version"] = 9  # another tab saved between our read and our save
        raise HTTPException(409, "Your workspace changed. Reload before saving.")

    monkeypatch.setattr("src.api.campaigns.save_workspace", raced)
    with TestClient(app) as client:
        resp = client.patch(
            f"/api/v1/campaigns/{ART}",
            json={"status": "paused", "expected_owner": OWNER, "expected_version": 7},
            headers=SAME_ORIGIN,
        )
    assert resp.status_code == 409 and resp.json()["server_version"] == 9


class RefreshingAuth:
    """Supabase for one expired session: the refresh rotates both tokens."""

    async def auth(self, path: str, method: str = "GET", *_args: Any, **kwargs: Any) -> Any:
        if path == "user":
            if kwargs.get("access_token") == "fresh-access":
                return {
                    "id": OWNER,
                    "email": "owner@example.test",
                    "email_confirmed_at": "2026-12-01T00:00:00Z",
                }
            raise SupabaseError(401, "Sign in again to continue.")
        if path.startswith("token?grant_type=refresh_token"):
            return {"access_token": "fresh-access", "refresh_token": "fresh-refresh"}
        raise AssertionError(path)


def test_an_error_after_a_session_refresh_still_carries_the_new_cookies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("src.services.accounts.get_supabase_client", RefreshingAuth)
    with TestClient(app) as client:
        client.cookies.set("muse_access", "expired-access")
        client.cookies.set("muse_refresh", "rotated-refresh")
        resp = client.get("/api/v1/campaigns", headers={"X-Muse-Owner": OTHER})
    assert resp.status_code >= 400
    cookies = resp.headers.get_list("set-cookie")
    assert any(c.startswith("muse_access=fresh-access") for c in cookies), cookies
    assert any(c.startswith("muse_refresh=fresh-refresh") for c in cookies), cookies


# ---------- 9. Market reads bad research as missing ----------


def test_market_and_create_read_bad_research_as_missing() -> None:
    doc = fixture("art")
    card = research(doc)["audiences"][0]
    card["fit_signs"] = "not a list"
    card["source_url"] = "https://claysguild.test/" + "a" * 600
    research(doc)["similar_businesses"].insert(0, {"url": "javascript:alert(1)", "name": "x"})
    result = service.market(doc)
    first = next(o for o in result.opportunities if o.audience_id == card["id"])
    assert first.fit_signs == [] and first.observed is None
    assert result.comparisons and all(c.url.startswith("https://") for c in result.comparisons)
    doc["onboarding"] = {"goal": ["sales"]}
    _doc, campaign, _ = service.create(
        doc, CampaignCreateRequest(audience_id="aud-cafe-owners", request_id="req-goal-00001")
    )
    assert campaign.goal == "audience"


# ---------- the workspace save that could erase results ----------


def test_a_workspace_save_without_results_or_campaigns_keeps_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stored = fixture("services")
    stored["campaign_posts"] = [{"id": "cpost_fixture", "hook": "Saved words"}]
    saved: dict[str, Any] = {}

    async def fake_resolve(*_args: Any, **_kwargs: Any) -> AccountSession:
        return AccountSession(OWNER, "owner@example.test", True, "tok", None)

    async def fake_load(_account: Any) -> dict[str, Any]:
        return {"document": copy.deepcopy(stored), "version": 4}

    async def fake_save(_account: Any, document: dict[str, Any], *_args: Any, **_kw: Any):
        saved["doc"] = document
        return {"version": 5, "document": document, "owner_id": OWNER}

    for name, fake in (
        ("resolve_account", fake_resolve),
        ("load_workspace", fake_load),
        ("save_workspace", fake_save),
    ):
        monkeypatch.setattr(f"src.api.accounts.{name}", fake)
    body = {"document": {"onboarding": {}}, "expected_version": 4, "expected_owner": OWNER}
    with TestClient(app) as client:
        resp = client.put("/api/v1/account/workspace", json=body, headers=SAME_ORIGIN)
    assert resp.status_code == 200, resp.text
    assert saved["doc"]["outcomes"] == stored["outcomes"]
    assert saved["doc"]["campaigns"] == stored["campaigns"]
    assert saved["doc"]["campaign_posts"] == stored["campaign_posts"]


def _patch_workspace(monkeypatch: pytest.MonkeyPatch, load: Any, saved: dict[str, Any]) -> None:
    async def fake_resolve(*_args: Any, **_kwargs: Any) -> AccountSession:
        return AccountSession(OWNER, "owner@example.test", True, "tok", None)

    async def fake_save(_account: Any, document: dict[str, Any], *_args: Any, **_kw: Any):
        saved["doc"] = document
        return {"version": 5, "document": document, "owner_id": OWNER}

    for name, fake in (
        ("resolve_account", fake_resolve),
        ("load_workspace", load),
        ("save_workspace", fake_save),
    ):
        monkeypatch.setattr(f"src.api.accounts.{name}", fake)


def test_a_workspace_save_never_changes_campaign_records(monkeypatch: pytest.MonkeyPatch) -> None:
    """Dec 22 review: an old copy (a page that took a newer version without reloading) can't
    undo a posted post, and a page can't add records the server never had."""
    stored = fixture("services")
    stored["campaign_posts"] = [
        {"id": "cpost_fixture", "hook": "Posted words", "status": "posted", "posted_at": "x"}
    ]
    saved: dict[str, Any] = {}

    async def fake_load(_account: Any) -> dict[str, Any]:
        return {"document": copy.deepcopy(stored), "version": 4}

    _patch_workspace(monkeypatch, fake_load, saved)
    stale = copy.deepcopy(stored)
    stale["campaign_posts"] = [{"id": "cpost_fixture", "hook": "Old draft", "status": "draft"}]
    stale["outcomes"] = []
    stale["campaigns"] = []
    body = {"document": stale, "expected_version": 4, "expected_owner": OWNER}
    with TestClient(app) as client:
        resp = client.put("/api/v1/account/workspace", json=body, headers=SAME_ORIGIN)
        assert resp.status_code == 200, resp.text
        for key in ("campaign_posts", "outcomes", "campaigns"):
            assert saved["doc"][key] == stored[key], key
        del stored["campaign_posts"]
        body["document"] = {"onboarding": {}, "campaign_posts": [{"id": "cpost_forged"}]}
        resp = client.put("/api/v1/account/workspace", json=body, headers=SAME_ORIGIN)
        assert resp.status_code == 200, resp.text
        assert "campaign_posts" not in saved["doc"]


def test_a_workspace_save_is_refused_when_the_stored_workspace_does_not_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Dec 22 review: a failed read used to stand in an empty document, so the save erased
    results, campaigns and posts."""
    saved: dict[str, Any] = {}

    async def failing_load(_account: Any) -> dict[str, Any]:
        raise RuntimeError("storage unavailable")

    _patch_workspace(monkeypatch, failing_load, saved)
    body = {"document": {"onboarding": {}}, "expected_version": 4, "expected_owner": OWNER}
    with TestClient(app) as client:
        resp = client.put("/api/v1/account/workspace", json=body, headers=SAME_ORIGIN)
    assert resp.status_code == 503, resp.text
    assert "Try again" in resp.json()["detail"]
    assert saved == {}
