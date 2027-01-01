"""Unit, API, and static contract tests for Profile site removal and watched-site draft evidence."""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.api import intel
from src.api.main import app
from src.services import campaigns, playbooks, post_suggestions, watchlist_store
from src.services.accounts import AccountSession
from src.services.saved_competitors import remove_saved_competitors

NOW = datetime(2027, 1, 1, 18, 0, tzinfo=UTC)


def _doc_with_checks() -> dict[str, Any]:
    return {
        "onboarding": {
            "business_name": "Northstar Advisory",
            "business_type": "services",
            "completed_at": "2026-12-10T10:00:00Z",
            "competitors": [
                {
                    "name": "Brightpath Consulting",
                    "url": "https://brightpath.test/",
                    "reason": "Fractional B2B peers",
                    "selected": True,
                },
                {
                    "name": "Demand Curve",
                    "url": "https://www.demandcurve.test",
                    "reason": "Growth advisory",
                    "selected": True,
                },
            ],
        },
        "preferences": {
            "goal": "More client inquiries",
            "competitor_entries": [
                {
                    "name": "Brightpath Consulting",
                    "url": "https://brightpath.test/",
                    "role": "similar_audience",
                    "rationale": "Strong B2B case studies",
                    "selected": True,
                },
                {
                    "name": "Demand Curve",
                    "url": "https://www.demandcurve.test",
                    "role": "price_reference",
                    "rationale": "Growth playbooks",
                    "selected": True,
                },
            ],
            "watch": {
                "competitor_urls": [
                    "https://brightpath.test/",
                    "https://www.demandcurve.test",
                ]
            },
            "competitor_checks": {
                "https://www.brightpath.test": {
                    "status": "changed",
                    "checked_at": "2026-12-30T10:00:00Z",
                },
                "custom-key-brightpath": {
                    "url": "https://brightpath.test",
                    "status": "unchanged",
                    "checked_at": "2026-12-28T10:00:00Z",
                },
                "https://demandcurve.test": {
                    "url": "https://www.demandcurve.test",
                    "status": "unchanged",
                    "checked_at": "2026-12-30T10:00:00Z",
                },
            },
        },
        "briefs": {
            "https://brightpath.test/": {"summary": "Brightpath focuses on B2B pipeline audits."}
        },
    }


def test_remove_saved_competitors_strips_legacy_competitor_checks_and_keeps_briefs() -> None:
    doc = _doc_with_checks()
    before = copy.deepcopy(doc)

    out, removed = remove_saved_competitors(doc, ["https://brightpath.test"])

    assert removed == ["Brightpath Consulting"]
    assert doc == before, "remove_saved_competitors must not mutate its input"
    assert [c["url"] for c in out["onboarding"]["competitors"]] == ["https://www.demandcurve.test"]
    assert [e["url"] for e in out["preferences"]["competitor_entries"]] == [
        "https://www.demandcurve.test"
    ]
    assert out["preferences"]["watch"]["competitor_urls"] == ["https://www.demandcurve.test"]
    # Both the normalized-key check and the inner-url check for brightpath are gone.
    assert list(out["preferences"]["competitor_checks"].keys()) == ["https://demandcurve.test"]
    # Saved briefs stay intact so re-adding later can still open "View analysis".
    assert "https://brightpath.test/" in out["briefs"]


def test_remove_route_strips_legacy_checks_and_forgets_db_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slot: dict[str, Any] = {"document": _doc_with_checks(), "version": 4, "owner_id": "u-rm-1"}
    forgotten: list[tuple[str, list[str]]] = []
    account = AccountSession(
        user_id="u-rm-1",
        email="u-rm-1@example.test",
        email_verified=True,
        access_token="tok",
        session_id=None,
    )

    async def fake_resolve(_req: Any, _resp: Any = None, require_verified: bool = True):
        return account

    async def fake_load(_session: AccountSession) -> dict[str, Any]:
        return json.loads(json.dumps(slot))

    async def fake_save(
        _session: AccountSession, doc: dict[str, Any], **_kw: Any
    ) -> dict[str, Any]:
        slot["document"] = json.loads(json.dumps(doc))
        slot["version"] += 1
        return json.loads(json.dumps(slot))

    async def fake_forget(user_id: str, site_urls: list[str]) -> bool:
        forgotten.append((user_id, list(site_urls)))
        return True

    monkeypatch.setattr(intel, "resolve_account", fake_resolve)
    monkeypatch.setattr(intel, "load_workspace", fake_load)
    monkeypatch.setattr(intel, "save_workspace", fake_save)
    monkeypatch.setattr(watchlist_store, "forget_sites", fake_forget)

    resp = TestClient(app).post(
        "/api/v1/competitors/saved/remove",
        json={"urls": ["https://brightpath.test/"]},
        headers={"X-Muse-Owner": "u-rm-1"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["removed"] == ["Brightpath Consulting"]
    assert list(slot["document"]["preferences"]["competitor_checks"].keys()) == [
        "https://demandcurve.test"
    ]
    assert forgotten == [("u-rm-1", ["https://brightpath.test"])]


def _campaign_doc_for_evidence() -> dict[str, Any]:
    cell = playbooks.find_cell("linkedin", "leads", "services")
    assert cell is not None
    return {
        "onboarding": {
            "business_name": "Northstar Advisory",
            "business_type": "services",
            "creator_kind": "services",
            "goal": "leads",
            "completed_at": "2026-12-10T10:00:00Z",
            "website_url": "https://northstar.test",
            "competitors": [
                {
                    "name": "Peer RevOps",
                    "url": "https://peerrevops.example",
                    "selected": True,
                },
                {
                    "name": "",
                    "url": "https://www.signalcraft.example/",
                    "selected": True,
                },
                {
                    "name": "Unselected Peer",
                    "url": "https://unselected.example",
                    "selected": False,
                },
            ],
        },
        "preferences": {
            "competitor_entries": [
                {
                    "name": "Peer RevOps",
                    "url": "https://peerrevops.example",
                    "selected": True,
                },
                {
                    "name": "Unselected Peer",
                    "url": "https://unselected.example",
                    "selected": False,
                },
            ],
            "profile_meta": {
                "research": {
                    "market_completed_at": "2026-12-10T10:05:00Z",
                    "similar_businesses": [
                        {
                            "id": "sim-1",
                            "name": "Kalungi",
                            "domain": "kalungi.example",
                            "url": "https://kalungi.example",
                            "verified": True,
                        },
                        {
                            "id": "sim-unverified",
                            "name": "Ghost Agency",
                            "domain": "ghost.example",
                            "url": "https://ghost.example",
                            "verified": False,
                        },
                    ],
                    "audiences": [
                        {
                            "id": "aud-1",
                            "name": "Seed B2B founders",
                            "where_they_spend_time": ["LinkedIn"],
                        }
                    ],
                }
            },
        },
        "campaigns": [
            {
                "id": "cmp_111111111111",
                "audience_id": "aud-1",
                "audience_name": "Seed B2B founders",
                "offer_ref": "Fractional GTM advisory",
                "channel": "linkedin",
                "goal": "leads",
                "status": "active",
                "request_id": "req_cmp_11111111",
                "created_at": "2026-12-15T10:00:00Z",
                "updated_at": "2026-12-15T10:00:00Z",
            }
        ],
        "post_suggestions": [
            {
                "id": "sug_a1b2c3d4e5f6",
                "run_tag": "gm_refresh_1",
                "audience_id": "aud-1",
                "offer_ref": post_suggestions.offer_key("Fractional GTM advisory"),
                "channel": "linkedin",
                "cell_id": cell.id,
                "structure_id": "problem-change-lesson",
                "step": 0,
                "text": "Most teams buy dashboards before mapping where sales handoffs stall.",
                "inspired_by": [
                    "https://www.peerrevops.example/",
                    "https://signalcraft.example",
                    "https://unselected.example",
                ],
                "written_at": "2027-01-01T12:00:00Z",
                "model_id": "muse-test",
                "experiment": True,
                "source": "growth_memory_refresh",
                "angle": "client_problem",
                "reason": "Test a new opening after a change on a site you watch.",
                "evidence": ["https://peerrevops.example"],
            }
        ],
        "campaign_posts": [],
    }


def test_campaigns_competitors_resolves_watched_site_urls_and_skips_unselected_or_unknown() -> None:
    doc = _campaign_doc_for_evidence()

    # Direct helper check: watched-site URLs resolve, unselected/unknown/unverified do not.
    resolved = campaigns._competitors(
        doc,
        {
            "inspired_by": [
                "https://www.peerrevops.example/",
                "https://signalcraft.example",
                "https://unselected.example",
            ]
        },
    )
    assert resolved == (
        {
            "kind": "competitor",
            "text": "Peer RevOps",
            "source_url": "https://peerrevops.example",
        },
        {
            "kind": "competitor",
            "text": "signalcraft.example",
            "source_url": "https://www.signalcraft.example/",
        },
    )

    # Deduplicates when both similar_businesses ID and its URL appear together.
    deduped = campaigns._competitors(
        doc,
        {"inspired_by": ["sim-1", "https://www.kalungi.example/", "https://unknown-site.example"]},
    )
    assert deduped == (
        {
            "kind": "competitor",
            "text": "Kalungi",
            "source_url": "https://kalungi.example",
        },
    )

    # Unverified similar business is never surfaced when not on the seller's watchlist.
    assert (
        campaigns._competitors(doc, {"inspired_by": ["sim-unverified", "https://ghost.example"]})
        == ()
    )

    # End-to-end through create_post: Create's draft evidence sidebar receives the watched site.
    _, post, created = campaigns.create_post(doc, "cmp_111111111111", "req_ev_1", now=NOW)
    assert created is True
    assert post["inspired_by_competitor"] is True
    competitor_chips = [e for e in post["evidence"] if e.get("kind") == "competitor"]
    assert competitor_chips == [
        {
            "kind": "competitor",
            "text": "Peer RevOps",
            "source_url": "https://peerrevops.example",
        },
        {
            "kind": "competitor",
            "text": "signalcraft.example",
            "source_url": "https://www.signalcraft.example/",
        },
    ]

    # Removing the watched site stops it from showing up as an active competitor chip on new drafts.
    doc_after_rm, _ = remove_saved_competitors(doc, ["https://peerrevops.example"])
    after_chips = campaigns._competitors(
        doc_after_rm,
        {"inspired_by": ["https://peerrevops.example"]},
    )
    assert after_chips == ()


def test_bad_stored_port_does_not_break_a_new_draft_or_supply_a_citation() -> None:
    doc = _doc_with_checks()
    url = "https://peer.example:xyz"
    doc["preferences"]["competitor_entries"].append({"url": url, "name": "Invalid"})
    assert campaigns._competitors(doc, {"inspired_by": [url]}) == ()
    assert campaigns._competitors(doc, {"inspired_by": []}) == ()


def test_removing_a_site_keeps_checks_for_other_ports_and_paths() -> None:
    doc = _doc_with_checks()
    other = [
        "https://brightpath.test:8443",
        "https://brightpath.test/store",
        "https://brightpath.test/?shop=other",
    ]
    checks = doc["preferences"]["competitor_checks"]
    checks.update({url: {"url": url} for url in other})
    result, _ = remove_saved_competitors(doc, ["https://brightpath.test"])
    saved = result["preferences"]["competitor_checks"]
    assert all(url in saved for url in other)
    assert "https://www.brightpath.test" not in saved
