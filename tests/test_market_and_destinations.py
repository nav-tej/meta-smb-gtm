"""Campaigns, PR A2 (Dec 9): the Market projection and a campaign's destinations.

Market lays out saved setup research to choose from, with where and when each claim was read;
destinations are public places a seller adds to a campaign. No network, no model calls.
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
from src.models.campaigns import DestinationCreateRequest
from src.services import campaigns as service
from src.services.accounts import AccountSession

FIXTURES = Path(__file__).parent / "fixtures" / "campaigns"
OWNER = "00000000-0000-4000-8000-00000000c0de"
SAME_ORIGIN = {"Origin": "http://localhost", "X-Muse-Owner": OWNER}
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
ART = "cmp_a1b2c3d4e5f6"


def fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.json").read_text())


# ---------- Market ----------


def test_market_keeps_what_was_read_apart_from_what_was_inferred() -> None:
    document = fixture("art")
    offer = service.research(document)["offer"]
    assert service.market(document).offer.title_observed is False
    offer.update(title_observed="true", reading=["invalid"])
    assert service.market(document).offer.title_observed is False
    assert service.market(document).offer.reading is None
    offer.update(title_observed=True, reading="Stoneware for a gift")
    market = service.market(document)
    assert market.offer.title_observed and market.offer.reading == "Stoneware for a gift"
    assert market.offer is not None and market.offer.title == "Speckled stoneware mug"
    assert market.buyer_searches == [
        {"phrase": "handmade mug gift", "why": "Gift shoppers search this way"}
    ]
    by_audience = {o.audience_id: o for o in market.opportunities}
    gift = by_audience["aud-gift-buyers"]
    assert gift.observed is not None
    assert gift.observed.source_url == "https://saffronclay.test/shop"
    assert gift.observed.checked_at == "2026-12-01T09:00:00+00:00"
    assert gift.inferred == "They look for handmade gifts they can't find in stores"
    assert gift.proposed.channel == "pinterest" and gift.campaign_id == ART
    cafe = by_audience["aud-cafe-owners"]
    assert cafe.campaign_id is None
    assert cafe.proposed.channel == "pinterest"  # no posts for it: the seller's first channel


def test_comparisons_carry_the_sellers_own_check_or_unknown() -> None:
    market = service.market(fixture("art"))
    (kiln,) = market.comparisons
    assert kiln.name == "Kiln Corner" and kiln.url == "https://kilncorner.test"
    assert kiln.check_status == "unchanged"
    assert kiln.checked_at == "2026-12-05T08:00:00+00:00"
    doc = fixture("art")
    doc["preferences"]["competitor_checks"] = {}
    (unchecked,) = service.market(doc).comparisons
    assert unchecked.check_status is None and unchecked.checked_at is None


def test_an_audience_without_a_source_page_is_unknown_even_with_a_research_date() -> None:
    doc = fixture("author")
    doc["preferences"]["profile_meta"]["research"]["audiences"][0]["source_url"] = ""
    market = service.market(doc)
    assert market.research_rev == "2026-12-01T09:00:00+00:00"
    assert [o.observed for o in market.opportunities] == [None]


def test_missing_evidence_is_unknown_never_made_up() -> None:
    doc = fixture("author")
    research = doc["preferences"]["profile_meta"]["research"]
    research["audiences"][0]["source_url"] = ""
    del research["market_completed_at"]
    market = service.market(doc)
    assert market.research_rev == ""
    assert all(o.observed is None for o in market.opportunities)
    empty = service.market({})
    assert empty.offer is None and empty.opportunities == [] and empty.comparisons == []


# ---------- destinations ----------


def body(url: str, **changes: Any) -> DestinationCreateRequest:
    return DestinationCreateRequest.model_validate({"url": url, "name": "Clay Guild", **changes})


def test_a_destination_is_kept_with_a_clean_public_address() -> None:
    doc, dst, changed = service.add_destination(
        fixture("art"), ART, body("Claysguild.test/events#june", kind="community"), now=NOW
    )
    assert changed and dst.id.startswith("dst_") and len(dst.id) == 16
    assert dst.url == "https://claysguild.test/events"
    assert dst.eligibility == "unknown" and dst.added_by == "seller"
    (campaign,) = [c for c in service.campaigns(doc) if c.id == ART]
    assert campaign.destinations == [dst] and campaign.updated_at == NOW.isoformat()
    again_doc, again, changed_again = service.add_destination(
        doc, ART, body("https://claysguild.test/events")
    )
    assert not changed_again and again.id == dst.id and again_doc is doc


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "ftp://claysguild.test",
        "http://localhost:8000/x",
        "http://10.0.0.5/admin",
        "http://169.254.169.254/latest",
        "http://[::1]/",
        "https://seller@claysguild.test",
        "http://intranet/",
        "https://claysguild.test:99999",
    ],
)
def test_private_local_or_odd_addresses_are_refused(url: str) -> None:
    with pytest.raises(service.CampaignError) as err:
        service.add_destination(fixture("art"), ART, body(url))
    assert err.value.status_code == 422


def test_twenty_places_at_most_and_removal() -> None:
    doc = fixture("art")
    for i in range(20):
        doc, _dst, changed = service.add_destination(doc, ART, body(f"https://place{i}.test"))
        assert changed
    with pytest.raises(service.CampaignError) as err:
        service.add_destination(doc, ART, body("https://one-more.test"))
    assert err.value.status_code == 409
    first = service.campaigns(doc)[0].destinations[0]
    doc, campaign = service.remove_destination(doc, ART, first.id)
    assert len(campaign.destinations) == 19 and first.id not in {
        d.id for d in campaign.destinations
    }
    with pytest.raises(service.CampaignError) as gone:
        service.remove_destination(doc, ART, first.id)
    assert gone.value.status_code == 404


def test_destinations_survive_a_status_change() -> None:
    from src.models.campaigns import CampaignUpdateRequest

    doc, dst, _ = service.add_destination(fixture("art"), ART, body("https://claysguild.test"))
    doc, campaign, _ = service.update(doc, ART, CampaignUpdateRequest(status="paused"))
    assert [d.id for d in campaign.destinations] == [dst.id]


# ---------- routes ----------


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    state: dict[str, Any] = {"doc": fixture("art"), "version": 3, "saves": 0, "signed_in": True}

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
        return {"document": copy.deepcopy(state["doc"]), "version": state["version"]}

    async def fake_save(account, document, expected_version=None, expected_owner=None, **_kw):
        assert expected_version == state["version"] and expected_owner == OWNER
        state["doc"] = copy.deepcopy(document)
        state["version"] += 1
        state["saves"] += 1
        return {"version": state["version"], "document": document, "owner_id": OWNER}

    def no_model(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("market and destinations never call a model")

    monkeypatch.setattr("src.api.campaigns.resolve_account", fake_resolve)
    monkeypatch.setattr("src.api.campaigns.load_workspace", fake_load)
    monkeypatch.setattr("src.api.campaigns.save_workspace", fake_save)
    monkeypatch.setattr("src.clients.meta.get_meta_client", no_model)
    yield state


def test_market_route_reads_without_saving(server: dict[str, Any]) -> None:
    with TestClient(app) as client:
        resp = client.get("/api/v1/market", headers={"X-Muse-Owner": OWNER})
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["version"] == 3 and len(data["opportunities"]) == 2
        assert resp.headers["cache-control"] == "no-store"
        server["signed_in"] = False
        assert client.get("/api/v1/market").status_code == 401
    assert server["saves"] == 0


def test_destination_routes_guard_and_save(server: dict[str, Any]) -> None:
    payload = {"url": "claysguild.test", "expected_owner": OWNER, "expected_version": 3}
    with TestClient(app) as client:
        cross = client.post(
            f"/api/v1/campaigns/{ART}/destinations",
            json=payload,
            headers={"Origin": "https://evil.example", "X-Muse-Owner": OWNER},
        )
        assert cross.status_code == 403
        stale = client.post(
            f"/api/v1/campaigns/{ART}/destinations",
            json={**payload, "expected_version": 1},
            headers=SAME_ORIGIN,
        )
        assert stale.status_code == 409 and stale.json()["server_version"] == 3
        added = client.post(
            f"/api/v1/campaigns/{ART}/destinations", json=payload, headers=SAME_ORIGIN
        )
        assert added.status_code == 200, added.text
        dst = added.json()["campaign"]["campaign"]["destinations"][0]
        assert dst["url"] == "https://claysguild.test" and added.json()["version"] == 4
        bad = client.post(
            f"/api/v1/campaigns/{ART}/destinations",
            json={**payload, "url": "http://10.0.0.1/", "expected_version": 4},
            headers=SAME_ORIGIN,
        )
        assert bad.status_code == 422
        removed = client.request(
            "DELETE",
            f"/api/v1/campaigns/{ART}/destinations/{dst['id']}",
            json={"expected_owner": OWNER, "expected_version": 4},
            headers=SAME_ORIGIN,
        )
        assert removed.status_code == 200, removed.text
        assert removed.json()["campaign"]["campaign"]["destinations"] == []
        assert (
            client.request(
                "DELETE",
                f"/api/v1/campaigns/{ART}/destinations/not-an-id",
                json={},
                headers=SAME_ORIGIN,
            ).status_code
            == 422
        )
    assert server["saves"] == 2
