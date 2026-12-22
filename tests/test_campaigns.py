"""Campaign continuity (Dec 9, Assignment A): records, next actions, routes and result links.

Uses the synthetic fixtures in tests/fixtures/campaigns/ (an art seller on Pinterest, a
consultant on LinkedIn, an author on a newsletter). No network, no model calls.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.api.main import app
from src.models.campaigns import Campaign, CampaignCreateRequest, CampaignUpdateRequest
from src.services import campaigns as service
from src.services.accounts import AccountSession

FIXTURES = Path(__file__).parent / "fixtures" / "campaigns"
OWNER = "00000000-0000-4000-8000-00000000c0de"
OTHER = "00000000-0000-4000-8000-00000000beef"
SAME_ORIGIN = {"Origin": "http://localhost", "X-Muse-Owner": OWNER}
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)


def fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.json").read_text())


def views(doc: dict[str, Any], *, live: bool = True) -> dict[str, Any]:
    return {c.id: service.view(c, doc, research_live=live) for c in service.campaigns(doc)}


# ---------- next actions on the fixtures ----------


def test_art_seller_is_asked_for_the_photo_post_two_needs() -> None:
    view = views(fixture("art"))["cmp_a1b2c3d4e5f6"]
    assert view.next_action.kind == "add_photo"
    assert view.next_action.post_id == "art-post-2"
    assert view.next_action.label == "Add a photo to post 2"
    assert view.next_action.href == "/today?from=setup&post=art-post-2"
    assert (view.drafts_total, view.drafts_posted, view.results_logged) == (3, 1, 1)


def test_consultant_logs_post_three_after_one_by_id_and_one_by_title() -> None:
    by_id = views(fixture("services"))
    active = by_id["cmp_b1c2d3e4f5a6"]
    assert active.next_action.kind == "log_result"
    assert active.next_action.post_id == "svc-post-3"
    assert active.next_action.href == (
        "/progress?title=GTM+audit&channel=linkedin&post=svc-post-3&campaign=cmp_b1c2d3e4f5a6"
    )
    assert (active.drafts_posted, active.results_logged) == (3, 2)
    paused = by_id["cmp_c1d2e3f4a5b6"]
    assert paused.next_action.kind == "none" and paused.next_action.label == "Paused"


def test_log_link_reads_past_posts_even_when_a_new_draft_needs_finishing() -> None:
    doc = fixture("services")
    research = doc["preferences"]["profile_meta"]["research"]
    waiting = {"id": "new-run", "audience_id": "aud-seed-founders", "posted": False}
    research["past_posts"] = research["first_posts"]
    research["first_posts"] = [waiting]
    campaign = service.campaigns(doc)[0]
    assert service.view(campaign, doc, research_live=True).next_action.kind == "finish_draft"
    expected = (
        "/progress?title=GTM+audit&channel=linkedin&post=svc-post-3&campaign=cmp_b1c2d3e4f5a6"
    )
    assert service.log_link(campaign, doc) == expected
    doc["outcomes"].append(
        {"post_id": "svc-post-3", "title": "GTM audit", "created_at": "2026-12-06"}
    )
    assert service.log_link(campaign, doc) is None


def test_author_finishes_the_newsletter_and_a_stale_campaign_asks_for_review() -> None:
    by_id = views(fixture("author"))
    active = by_id["cmp_d1e2f3a4b5c6"]
    assert active.next_action.kind == "finish_draft"
    assert active.next_action.label == "Finish post 1 of 3"
    assert active.next_action.post_id == "book-post-1"
    stale = by_id["cmp_e1f2a3b4c5d6"]
    assert stale.next_action.kind == "review" and stale.needs_review is True


def test_everything_posted_and_logged_asks_for_the_next_post() -> None:
    doc = fixture("services")
    doc["outcomes"].append(
        {
            "id": "out-svc-3",
            "title": "GTM audit",
            "channel": "linkedin",
            "post_id": "svc-post-3",
            "created_at": "2026-12-05T10:00:00+00:00",
        }
    )
    view = views(doc)["cmp_b1c2d3e4f5a6"]
    assert view.next_action.kind == "next_post"
    assert view.next_action.href == "/today?from=campaign&campaign=cmp_b1c2d3e4f5a6"
    assert view.blocked_by == []
    # The next post is built from saved research with no live call, so research off blocks nothing.
    assert views(doc, live=False)["cmp_b1c2d3e4f5a6"].blocked_by == []


def test_a_result_logged_before_the_post_went_out_does_not_count() -> None:
    posts = [{"id": "p1", "offer_ref": "Mug", "posted": True, "posted_at": "2026-12-05T00:00:00"}]
    early = [{"title": "Mug", "created_at": "2026-12-04T00:00:00"}]
    assert service.logged_posts(posts, early) == {}
    late = [{"title": "Mug", "created_at": "2026-12-06T00:00:00"}]
    assert set(service.logged_posts(posts, late)) == {"p1"}


def test_one_title_only_result_matches_one_draft() -> None:
    posts = [
        {"id": f"p{i}", "offer_ref": "Mug", "posted": True, "posted_at": f"2026-12-0{i}"}
        for i in (1, 2)
    ]
    results = [{"title": "Mug", "created_at": "2026-12-09"}]
    assert set(service.logged_posts(posts, results)) == {"p1"}


def test_copying_or_opening_a_draft_is_never_counted_as_posted() -> None:
    doc = fixture("author")
    view = views(doc)["cmp_d1e2f3a4b5c6"]
    assert view.drafts_posted == 0
    assert all(not p["posted"] for p in service.first_posts(doc))


# ---------- evidence beside the next draft ----------


def test_last_result_orders_post_and_campaign_matches_by_creation_then_date() -> None:
    doc = fixture("services")
    active = doc["campaigns"][0]["id"]
    # The newer setup result is matched by title. Its outcome carries no post id.
    latest = views(doc)[active].last_result
    assert latest["date"] == "2026-12-04" and latest["post_id"] is None
    direct = {"campaign_id": active, "title": "Follow-up", "date": "2026-12-05"}
    doc["outcomes"].insert(0, direct)
    assert views(doc)[active].last_result["title"] == "Follow-up"

    direct["created_at"] = "2026-12-07T10:00:00Z"
    post = {"post_id": "svc-post-3", "date": "2026-12-06", "created_at": "2026-12-07T09:00:00Z"}
    doc["outcomes"].append(post)
    assert views(doc)[active].last_result["title"] == "Follow-up"
    post["created_at"] = direct["created_at"]
    assert views(doc)[active].last_result["post_id"] == "svc-post-3"


def test_last_result_includes_posted_campaign_post_by_id_only() -> None:
    doc = fixture("art")
    campaign_id = doc["campaigns"][0]["id"]
    doc, post, _ = service.create_post(doc, campaign_id, "fixture-post", now=NOW)
    doc, post, _ = service.update_post(doc, campaign_id, post["id"], {"status": "posted"}, now=NOW)
    doc["outcomes"].extend(
        [
            {"post_id": post["id"], "created_at": "2026-12-10"},
            {"post_id": post["id"], "created_at": "2026-12-08", "orders": 2},
        ]
    )
    result = views(doc)[campaign_id].last_result
    assert result["post_id"] == post["id"] and result["orders"] is None


def test_last_result_excludes_another_campaign_even_with_a_matching_title() -> None:
    doc = fixture("services")
    active, paused = (c["id"] for c in doc["campaigns"])
    doc["outcomes"].append(
        {
            "campaign_id": paused,
            "title": "GTM audit",
            "channel": "linkedin",
            "created_at": "2026-12-09",
        }
    )
    by_id = views(doc)
    assert by_id[active].last_result["date"] == "2026-12-04"
    assert by_id[paused].last_result["title"] == "GTM audit"


# ---------- create and update ----------


def create_body(**changes: Any) -> CampaignCreateRequest:
    return CampaignCreateRequest.model_validate(
        {"audience_id": "aud-ops-leads", "request_id": "req-new-0001", **changes}
    )


def test_create_links_the_audiences_drafts_and_uses_the_sellers_defaults() -> None:
    doc = fixture("art")
    new_doc, campaign, created = service.create(
        doc, create_body(audience_id="aud-cafe-owners"), now=NOW
    )
    assert created is True
    assert campaign.id.startswith("cmp_") and len(campaign.id) == 16
    assert campaign.channel == "pinterest"  # the seller's first saved channel
    assert campaign.goal == "sales" and campaign.weekly_minutes == 45
    assert campaign.offer_ref == "Speckled stoneware mug"
    assert campaign.draft_ids == []  # no drafts were written for this audience
    assert campaign.created_at == NOW.isoformat()
    assert len(new_doc["campaigns"]) == len(doc["campaigns"]) + 1
    assert doc["campaigns"] == fixture("art")["campaigns"], "the input document is not mutated"
    view = service.view(campaign, new_doc, research_live=True)
    assert view.next_action.kind == "prepare_draft"


def test_create_takes_the_channel_the_audiences_posts_were_written_for() -> None:
    doc = fixture("services")
    doc["campaigns"] = []
    _doc, campaign, _ = service.create(doc, create_body(audience_id="aud-seed-founders"))
    assert campaign.channel == "linkedin"
    assert campaign.draft_ids == ["svc-post-1", "svc-post-2", "svc-post-3"]


def test_a_retry_with_the_same_request_id_returns_the_same_campaign() -> None:
    doc, first, created = service.create(fixture("art"), create_body(audience_id="aud-cafe-owners"))
    again_doc, again, created_again = service.create(
        doc, create_body(audience_id="aud-cafe-owners")
    )
    assert created and not created_again
    assert again.id == first.id and again_doc is doc
    # A late retry (the first response was lost) after the seller already paused it: still the
    # same campaign, not a second active one.
    paused_doc, _c, _ = service.update(doc, first.id, CampaignUpdateRequest(status="paused"))
    late_doc, late, created_late = service.create(
        paused_doc, create_body(audience_id="aud-cafe-owners")
    )
    assert not created_late and late.id == first.id and late.status == "paused"
    assert late_doc is paused_doc


def test_one_active_campaign_per_audience_and_channel() -> None:
    doc = fixture("art")
    same_doc, existing, created = service.create(
        doc, create_body(audience_id="aud-gift-buyers", request_id="req-other-0001")
    )
    assert not created and existing.id == "cmp_a1b2c3d4e5f6" and same_doc is doc
    _doc, other, created_other = service.create(
        doc,
        create_body(audience_id="aud-gift-buyers", channel="instagram", request_id="req-ig-0001"),
    )
    assert created_other and other.channel == "instagram"


def test_an_unknown_audience_is_refused() -> None:
    with pytest.raises(service.CampaignError) as err:
        service.create(fixture("art"), create_body(audience_id="aud-made-up"))
    assert err.value.status_code == 404


def test_twelve_open_campaigns_is_the_limit_and_archived_ones_do_not_count() -> None:
    doc = fixture("art")
    doc["campaigns"] = []
    for i in range(12):
        doc, _c, created = service.create(
            doc,
            create_body(
                audience_id="aud-gift-buyers",
                channel=["instagram", "facebook", "x", "tiktok", "linkedin", "email"][i % 6],
                request_id=f"req-limit-{i:04d}",
            )
            if i < 6
            else create_body(
                audience_id="aud-cafe-owners",
                channel=["instagram", "facebook", "x", "tiktok", "linkedin", "email"][i % 6],
                request_id=f"req-limit-{i:04d}",
            ),
        )
        assert created
    with pytest.raises(service.CampaignError) as err:
        service.create(
            doc,
            create_body(
                audience_id="aud-gift-buyers", channel="pinterest", request_id="req-x-0001"
            ),
        )
    assert err.value.status_code == 409
    first_id = service.campaigns(doc)[0].id
    doc, _c, _ = service.update(doc, first_id, CampaignUpdateRequest(status="archived"))
    doc, _c, created = service.create(
        doc,
        create_body(audience_id="aud-gift-buyers", channel="pinterest", request_id="req-x-0001"),
    )
    assert created
    # Twelve are open again, so the archived one can't come back until another is archived.
    with pytest.raises(service.CampaignError) as reopen:
        service.update(doc, first_id, CampaignUpdateRequest(status="active"))
    assert reopen.value.status_code == 409


def test_update_changes_only_its_own_fields_and_never_the_drafts() -> None:
    doc = fixture("art")
    before_posts = copy.deepcopy(service.first_posts(doc))
    new_doc, campaign, changed = service.update(
        doc,
        "cmp_a1b2c3d4e5f6",
        CampaignUpdateRequest(channel="instagram", status="paused"),
        now=NOW,
    )
    assert changed and campaign.channel == "instagram" and campaign.status == "paused"
    assert campaign.draft_ids == ["art-post-1", "art-post-2", "art-post-3"]
    assert campaign.updated_at == NOW.isoformat()
    assert service.first_posts(new_doc) == before_posts
    same_doc, _c, unchanged = service.update(
        new_doc, "cmp_a1b2c3d4e5f6", CampaignUpdateRequest(status="paused")
    )
    assert not unchanged and same_doc is new_doc
    with pytest.raises(service.CampaignError) as err:
        service.update(doc, "cmp_000000000000", CampaignUpdateRequest(status="paused"))
    assert err.value.status_code == 404


def test_a_malformed_or_newer_entry_is_kept_untouched() -> None:
    doc = fixture("author")
    odd = {"id": "cmp_ffffffffffff", "from_a_newer_writer": True}
    doc["campaigns"].append(odd)
    assert all(c.id != "cmp_ffffffffffff" for c in service.campaigns(doc))
    new_doc, _c, created = service.create(
        doc, create_body(audience_id="aud-cozy-readers", channel="instagram")
    )
    assert created and odd in new_doc["campaigns"]
    extra = new_doc["campaigns"][0]
    extra["note_from_newer_writer"] = "keep me"
    updated_doc, _c, _ = service.update(
        new_doc, extra["id"], CampaignUpdateRequest(status="paused")
    )
    assert updated_doc["campaigns"][0]["note_from_newer_writer"] == "keep me"


def test_result_links_are_kept_only_when_they_name_the_owners_records() -> None:
    doc = fixture("art")
    assert service.known_post_id(doc, "art-post-2") == "art-post-2"
    assert service.known_post_id(doc, "someone-elses-post") is None
    assert service.known_campaign_id(doc, "cmp_a1b2c3d4e5f6") == "cmp_a1b2c3d4e5f6"
    assert service.known_campaign_id(doc, "cmp_000000000000") is None


# ---------- routes ----------


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    state: dict[str, Any] = {"doc": fixture("art"), "version": 7, "saves": [], "signed_in": True}

    async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = False):
        if not state["signed_in"]:
            raise HTTPException(401, "Create an account and sign in to continue.")
        return AccountSession(
            user_id=OWNER,
            email="owner@example.test",
            email_verified=True,
            access_token="tok",
            session_id=None,
        )

    async def fake_load(account: AccountSession) -> dict[str, Any]:
        assert account.user_id == OWNER
        return {"document": copy.deepcopy(state["doc"]), "version": state["version"]}

    async def fake_save(account, document, expected_version=None, expected_owner=None, **_kw):
        assert expected_version == state["version"] and expected_owner == OWNER
        state["saves"].append(document)
        state["doc"] = copy.deepcopy(document)
        state["version"] += 1
        return {"version": state["version"], "document": document, "owner_id": OWNER}

    def no_model(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("campaign routes never call a model")

    for name, fake in (
        ("resolve_account", fake_resolve),
        ("load_workspace", fake_load),
        ("save_workspace", fake_save),
    ):
        monkeypatch.setattr(f"src.api.campaigns.{name}", fake)
        monkeypatch.setattr(f"src.services.outcomes.{name}", fake, raising=False)
    monkeypatch.setattr("src.api.outcomes.resolve_account", fake_resolve)
    monkeypatch.setattr("src.clients.meta.get_meta_client", no_model)

    async def free_plan(_account: Any) -> float:
        return 0.0

    monkeypatch.setattr("src.api.outcomes._get_account_plan_cost", free_plan)
    yield state


def client() -> TestClient:
    return TestClient(app)


def test_list_projects_only_draft_evidence_and_refreshes_without_saving(
    server: dict[str, Any],
) -> None:
    doc = server["doc"]
    research = service.research(doc)
    research["market_completed_at"] = "2026-12-08T17:00:00-08:00"
    result = doc["outcomes"][0]
    result.update(title="M" * 151, notes="Private fixture note", clicks=0, revenue=48.75)
    del result["reach"]
    with client() as c:
        response = c.get("/api/v1/campaigns", headers={"X-Muse-Owner": OWNER})
        view = response.json()["campaigns"][0]
        assert view["research_checked_at"] == research.pop("market_completed_at")
        assert "Private fixture note" not in response.text
        # A legacy result (no `measured`): its classic numbers as stored, the typed ones null.
        assert view["last_result"] == {
            "title": "M" * 150,
            "channel": "pinterest",
            "date": "2026-12-04",
            "orders": 1,
            "clicks": 0,
            "reach": None,
            "revenue": 48.75,
            "signups": None,
            "inquiries": None,
            "bookings": None,
            "measured": None,
            "status": "reported",
            "legacy": True,
            "post_id": "art-post-1",
        }
        doc["outcomes"].clear()
        refreshed = c.get("/api/v1/campaigns", headers={"X-Muse-Owner": OWNER}).json()
        assert refreshed["campaigns"][0]["research_checked_at"] is None
        assert refreshed["campaigns"][0]["last_result"] is None
    assert server["saves"] == []


def test_a_research_date_that_is_not_a_date_is_not_shown(server: dict[str, Any]) -> None:
    service.research(server["doc"])["market_completed_at"] = "not a date"
    with client() as c:
        response = c.get("/api/v1/campaigns", headers={"X-Muse-Owner": OWNER})
    assert response.json()["campaigns"][0]["research_checked_at"] is None


def test_routes_need_a_signed_in_account(server: dict[str, Any]) -> None:
    server["signed_in"] = False
    with client() as c:
        assert c.get("/api/v1/campaigns").status_code == 401
        body = {
            "audience_id": "aud-cafe-owners",
            "request_id": "req-route-0001",
            "expected_version": 7,
        }
        assert c.post("/api/v1/campaigns", json=body, headers=SAME_ORIGIN).status_code == 401
    assert server["saves"] == []


def test_cross_site_writes_are_refused_before_anything_else(server: dict[str, Any]) -> None:
    body = {"audience_id": "aud-cafe-owners", "request_id": "req-route-0001", "expected_version": 7}
    with client() as c:
        resp = c.post(
            "/api/v1/campaigns",
            json=body,
            headers={"Origin": "https://evil.example", "X-Muse-Owner": OWNER},
        )
        assert resp.status_code == 403
        resp = c.patch(
            "/api/v1/campaigns/cmp_a1b2c3d4e5f6",
            json={"status": "paused", "expected_version": 7},
            headers={"Origin": "https://evil.example", "X-Muse-Owner": OWNER},
        )
        assert resp.status_code == 403
    assert server["saves"] == []


def test_list_create_retry_and_pause(server: dict[str, Any]) -> None:
    with client() as c:
        listed = c.get("/api/v1/campaigns", headers={"X-Muse-Owner": OWNER}).json()
        assert listed["version"] == 7
        assert [v["next_action"]["kind"] for v in listed["campaigns"]] == ["add_photo"]
        body = {
            "audience_id": "aud-cafe-owners",
            "request_id": "req-route-0001",
            "expected_owner": OWNER,
            "expected_version": 7,
        }
        made = c.post("/api/v1/campaigns", json=body, headers=SAME_ORIGIN)
        assert made.status_code == 200, made.text
        made = made.json()
        assert made["created"] is True and made["version"] == 8
        assert made["campaign"]["next_action"]["kind"] == "prepare_draft"
        retry = c.post(
            "/api/v1/campaigns", json={**body, "expected_version": 8}, headers=SAME_ORIGIN
        ).json()
        assert retry["created"] is False and retry["version"] == 8
        assert retry["campaign"]["campaign"]["id"] == made["campaign"]["campaign"]["id"]
        cid = made["campaign"]["campaign"]["id"]
        paused = c.patch(
            f"/api/v1/campaigns/{cid}",
            json={"status": "paused", "expected_owner": OWNER, "expected_version": 8},
            headers=SAME_ORIGIN,
        ).json()
        assert paused["campaign"]["next_action"]["kind"] == "none" and paused["version"] == 9
    assert len(server["saves"]) == 2


def test_a_stale_version_or_another_owner_saves_nothing(server: dict[str, Any]) -> None:
    body = {"audience_id": "aud-cafe-owners", "request_id": "req-route-0001"}
    with client() as c:
        stale = c.post(
            "/api/v1/campaigns",
            json={**body, "expected_owner": OWNER, "expected_version": 3},
            headers=SAME_ORIGIN,
        )
        assert stale.status_code == 409 and stale.json()["server_version"] == 7
        other = c.post(
            "/api/v1/campaigns",
            json={**body, "expected_owner": OTHER, "expected_version": 7},
            headers=SAME_ORIGIN,
        )
        assert other.status_code == 409
        unbound = c.post("/api/v1/campaigns", json=body, headers={"Origin": "http://localhost"})
        assert unbound.status_code == 409
        assert (
            c.patch(
                "/api/v1/campaigns/not-an-id", json={"status": "paused"}, headers=SAME_ORIGIN
            ).status_code
            == 422
        )
    assert server["saves"] == []


def test_logged_results_keep_only_links_to_the_owners_records(server: dict[str, Any]) -> None:
    with client() as c:
        good = c.post(
            "/api/v1/outcomes",
            json={
                "title": "Speckled stoneware mug",
                "channel": "pinterest",
                "post_id": "art-post-3",
                "campaign_id": "cmp_a1b2c3d4e5f6",
            },
            headers=SAME_ORIGIN,
        )
        assert good.status_code == 200, good.text
        bad = c.post(
            "/api/v1/outcomes",
            json={
                "title": "Speckled stoneware mug",
                "post_id": "someone-elses-post",
                "campaign_id": "cmp_000000000000",
            },
            headers=SAME_ORIGIN,
        )
        assert bad.status_code == 200, bad.text
    saved = server["doc"]["outcomes"]
    assert saved[-2]["post_id"] == "art-post-3"
    assert saved[-2]["campaign_id"] == "cmp_a1b2c3d4e5f6"
    assert "post_id" not in saved[-1] and "campaign_id" not in saved[-1]


def test_stored_campaigns_validate_against_the_model() -> None:
    for name in ("art", "services", "author"):
        for raw in fixture(name)["campaigns"]:
            Campaign.model_validate(raw)


def test_campaign_post_routes_save_retry_and_refuse_wrong_owner(server: dict[str, Any]) -> None:
    cid = "cmp_a1b2c3d4e5f6"
    body = {"request_id": "post-route-0001", "expected_owner": OWNER, "expected_version": 7}
    with client() as c:
        path = f"/api/v1/campaigns/{cid}/posts"
        made = c.post(path, json=body, headers=SAME_ORIGIN)
        assert made.status_code == 200, made.text
        post = made.json()["post"]
        assert made.json()["version"] == 8
        retry = c.post(path, json=body, headers=SAME_ORIGIN)
        assert retry.status_code == 200 and retry.json()["post"] == post
        edited = c.patch(
            f"{path}/{post['id']}",
            json={"hook": "My edit", "expected_owner": OWNER, "expected_version": 8},
            headers=SAME_ORIGIN,
        )
        assert edited.status_code == 200 and edited.json()["post"]["status"] == "draft"
        assert (
            c.patch(
                f"{path}/{post['id']}",
                json={"hook": "x" * 181, "expected_owner": OWNER, "expected_version": 9},
                headers=SAME_ORIGIN,
            ).status_code
            == 422
        )
        assert (
            c.patch(
                f"{path}/{post['id']}",
                json={"status": "posted", "expected_owner": OTHER, "expected_version": 9},
                headers=SAME_ORIGIN,
            ).status_code
            == 409
        )
        posted = c.patch(
            f"{path}/{post['id']}",
            json={"status": "posted", "expected_owner": OWNER, "expected_version": 9},
            headers=SAME_ORIGIN,
        )
        assert posted.status_code == 200
        again = c.patch(
            f"{path}/{post['id']}",
            json={"status": "posted", "expected_owner": OWNER, "expected_version": 9},
            headers=SAME_ORIGIN,
        )
        assert again.status_code == 200
        assert again.json()["post"]["posted_at"] == posted.json()["post"]["posted_at"]
        assert (
            c.post(
                path, json={**body, "request_id": "post-route-0002"}, headers=SAME_ORIGIN
            ).status_code
            == 409
        )
        assert (
            c.post(
                path, json=body, headers={**SAME_ORIGIN, "Origin": "https://other.test"}
            ).status_code
            == 403
        )
    assert len(server["doc"]["campaign_posts"]) == 1
    assert len(server["saves"]) == 3


def test_campaign_post_outcome_pair_must_match(server: dict[str, Any]) -> None:
    cid = "cmp_a1b2c3d4e5f6"
    doc, post, _ = service.create_post(server["doc"], cid, "request001")
    server["doc"] = doc
    with client() as c:
        result = c.post(
            "/api/v1/outcomes",
            json={"title": "A post", "post_id": post["id"], "campaign_id": "cmp_000000000000"},
            headers=SAME_ORIGIN,
        )
        assert result.status_code == 200, result.text
    saved = server["doc"]["outcomes"][-1]
    assert "post_id" not in saved and "campaign_id" not in saved


def test_campaign_post_error_keeps_refreshed_session_cookie(
    server: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def refreshed(_request: Any, response: Any, require_verified: bool = False):
        response.set_cookie("muse_session", "renewed", httponly=True)
        return AccountSession(OWNER, "owner@example.test", True, "tok", None)

    monkeypatch.setattr("src.api.campaigns.resolve_account", refreshed)
    with client() as c:
        result = c.post(
            "/api/v1/campaigns/cmp_a1b2c3d4e5f6/posts",
            json={"request_id": "request001", "expected_owner": OWNER, "expected_version": 0},
            headers=SAME_ORIGIN,
        )
    assert result.status_code == 409
    assert "muse_session=renewed" in result.headers.get("set-cookie", "")


def test_campaign_post_id_is_format_checked(server: dict[str, Any]) -> None:
    with client() as c:
        bad = c.patch(
            "/api/v1/campaigns/cmp_a1b2c3d4e5f6/posts/not-a-post",
            json={"status": "posted", "expected_owner": OWNER, "expected_version": 7},
            headers=SAME_ORIGIN,
        )
    assert bad.status_code == 422
    assert server["saves"] == []


def test_campaign_post_null_status_changes_nothing(server: dict[str, Any]) -> None:
    cid = "cmp_a1b2c3d4e5f6"
    doc, post, _ = service.create_post(server["doc"], cid, "request001")
    server["doc"] = doc
    with client() as c:
        result = c.patch(
            f"/api/v1/campaigns/{cid}/posts/{post['id']}",
            json={"status": None, "hook": None, "expected_owner": OWNER, "expected_version": 7},
            headers=SAME_ORIGIN,
        )
    assert result.status_code == 200, result.text
    assert result.json()["post"]["status"] == "draft"
    assert server["saves"] == []


def test_setup_post_with_another_campaign_drops_both_ids(server: dict[str, Any]) -> None:
    server["doc"] = fixture("services")
    with client() as c:
        for cid in ("cmp_c1d2e3f4a5b6", "cmp_b1c2d3e4f5a6"):
            result = c.post(
                "/api/v1/outcomes",
                json={"title": "A post", "post_id": "svc-post-1", "campaign_id": cid},
                headers=SAME_ORIGIN,
            )
            assert result.status_code == 200, result.text
    rejected, accepted = server["doc"]["outcomes"][-2:]
    assert "post_id" not in rejected and "campaign_id" not in rejected
    assert accepted["post_id"] == "svc-post-1"
    assert accepted["campaign_id"] == "cmp_b1c2d3e4f5a6"
