"""Phase 1 Run API + Logged-out 60-second demo service tests.

Covers docs/launch/LOGGED_OUT_DEMO_DEC03.md and docs/launch/EXPLEE_PARITY_DEC03.md Phase 1:
- POST /api/v1/setup/runs with Idempotency-Key (201 create, 200 idempotent replay)
- GET  /api/v1/setup/runs/{run_id} progressive 6-step reveal + ?instant=true
- POST /api/v1/setup/runs/{run_id}/selection persistence
- Sample shop, one-sentence (no website), live URL (mocked scan), and blocked URL modes
- Truth-in-advertising labels ([live], [sample], [estimate]) and Nov 3, 2026 dates
- Exact Art of Sarabjit Singh numbers (zero invented numbers)
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.services import setup_runs


@pytest.fixture(autouse=True)
def _clean_setup_runs_store():
    setup_runs.reset_setup_runs_store()
    yield
    setup_runs.reset_setup_runs_store()


def test_setup_runs_rejects_empty_input():
    client = TestClient(app)
    resp = client.post("/api/v1/setup/runs", json={})
    assert resp.status_code == 422


def test_setup_runs_idempotency_key_replays_same_run():
    client = TestClient(app)
    first = client.post(
        "/api/v1/setup/runs",
        headers={"Idempotency-Key": "demo-idem-key-1"},
        json={"use_sample": True},
    )
    assert first.status_code == 201
    data1 = first.json()
    assert data1["run_id"]
    assert data1["idempotent_replay"] is False
    assert len(data1["steps"]) == 6

    replay = client.post(
        "/api/v1/setup/runs",
        headers={"Idempotency-Key": "demo-idem-key-1"},
        json={"use_sample": True},
    )
    assert replay.status_code == 200
    data2 = replay.json()
    assert data2["run_id"] == data1["run_id"]
    assert data2["idempotent_replay"] is True


def test_sample_run_contains_exact_verified_numbers_labels_and_dates():
    client = TestClient(app)
    created = client.post(
        "/api/v1/setup/runs",
        headers={"Idempotency-Key": "sample-run-1"},
        json={"use_sample": True},
    )
    assert created.status_code == 201
    run_id = created.json()["run_id"]

    # Instant completion returns full 6-step run + full dossier
    done = client.get(f"/api/v1/setup/runs/{run_id}?instant=true")
    assert done.status_code == 200
    body = done.json()

    assert body["status"] == "completed"
    assert body["progress_pct"] == 100
    assert body["eta_seconds"] == 0
    assert body["mode"] == "sample"
    assert len(body["steps"]) == 6
    assert [s["title"] for s in body["steps"]] == [
        "Reading your shop",
        "Finding similar sellers",
        "Spotting the price gap",
        "Picking your audience",
        "Drafting your first post",
        "Ranking your next move",
    ]
    assert all(s["status"] == "completed" for s in body["steps"])
    assert all(s["source_label"] in {"[live]", "[sample]", "[estimate]"} for s in body["steps"])
    assert all(s["summary"] and s["logs"] for s in body["steps"])

    dossier = body["dossier"]
    # 1. Shop card with verified Art of Sarabjit Singh facts & truth labels
    shop = dossier["shop_card"]
    assert shop["name"] == "Art of Sarabjit Singh"
    stat_values = [st["value"] for st in shop["stats"]]
    assert "72 works" in stat_values
    assert "9 series" in stat_values
    assert "4 competitors" in stat_values
    assert "$14–$22 vs $60–$2,500" in stat_values
    assert all(st["label"] in {"[sample]", "[estimate]", "[live]"} for st in shop["stats"])

    # Time saved estimate with full arithmetic working
    ts = shop["time_saved"]
    assert ts["value"] == "~12 hours saved"
    assert ts["label"] == "[estimate]"
    assert "7.5 h" in ts["working"]
    assert "2.5 h" in ts["working"]
    assert "2 h" in ts["working"]

    # 2. Three audiences scored 0-5 with 3 caption variants each
    audiences = dossier["audiences"]
    assert len(audiences) == 3
    assert [a["name"] for a in audiences] == [
        "Gift buyers",
        "Collectors",
        "Heritage & community",
    ]
    for aud in audiences:
        assert 0.0 <= aud["fit_score"] <= 5.0
        assert aud["max_score"] == 5
        assert aud["label"] in {"[sample]", "[estimate]", "[live]"}
        assert aud["pain"]
        assert aud["reason"]
        assert len(aud["caption_variants"]) == 3

    # 3. Price gap dated Nov 3, 2026
    pg = dossier["price_gap"]
    assert pg["snapshot_date"] == "Nov 3, 2026"
    assert pg["label"] == "[sample]"
    assert "$14–$22" in pg["headline"]
    assert "$60–$2,500" in pg["headline"]
    assert "Nov 3, 2026" in pg["source_line"]
    assert "40 Manjot" in pg["source_line"]
    assert "35 Gurinderpreet" in pg["source_line"]
    assert "39 SikhiArt" in pg["source_line"]
    assert all(b["label"] in {"[sample]", "[live]", "[estimate]"} for b in pg["bars"])

    # 4. First post with Ek Onkar image + 3 formats
    fp = dossier["first_post"]
    assert fp["item_title"] == "Ek Onkar"
    assert fp["snapshot_date"] == "Nov 3, 2026"
    assert fp["label"] == "[sample]"
    assert [f["id"] for f in fp["formats"]] == ["feed_4x5", "story_9x16", "square_1x1"]
    assert [f["label"] for f in fp["formats"]] == ["Feed 4:5", "Story 9:16", "Square 1:1"]

    # 5. Ranked next moves
    moves = dossier["ranked_moves"]
    assert len(moves) == 3
    assert "Empowering Women" in moves[0]["title"]
    assert all(m["reason"] and m["href"] for m in moves)

    # 6. What a live run would do next + Conversion carry-over copy
    ln = dossier["live_next"]
    assert ln["snapshot_date"] == "Nov 3, 2026"
    assert ln["stays_sample"] and ln["goes_live"]

    conv = dossier["conversion"]
    assert conv["headline"] == "Run this on your shop."
    assert "3 live Muse runs" in conv["copy"]
    assert "No card" in conv["copy"]
    assert "you do not retype them" in conv["copy"]


def test_one_sentence_run_without_website():
    client = TestClient(app)
    resp = client.post(
        "/api/v1/setup/runs",
        headers={"Idempotency-Key": "sentence-run-1"},
        json={
            "description": "Small-batch stoneware mugs and ceramic bowls glazed in Portland.",
            "shop_type": "handmade_maker",
            "use_sample": False,
        },
    )
    assert resp.status_code == 201
    run_id = resp.json()["run_id"]
    done = client.get(f"/api/v1/setup/runs/{run_id}?instant=true").json()

    assert done["mode"] == "description"
    assert done["input"]["website_url"] == ""
    assert "stoneware mugs" in done["input"]["description"]
    assert done["steps"][0]["source_label"] == "[estimate]"
    assert done["dossier"]["shop_card"]["label"] == "[estimate]"
    assert "stoneware mugs" in done["dossier"]["shop_card"]["what_you_sell"]
    # Captions adapt to the user's sentence rather than pretending to be Sarabjit's shop
    gift_caption = done["dossier"]["audiences"][0]["caption_variants"][0]["caption"]
    assert "stoneware mugs" in gift_caption.lower()


def test_real_url_run_labels_step1_live_and_never_invents_live_competitors(monkeypatch):
    def fake_scan_url(raw_url: str):
        return (raw_url, "kilnandwheel.example", False)

    async def fake_scan(website_url: str, **_kwargs):
        return SimpleNamespace(
            business_name="Kiln & Wheel Pottery",
            website_url=website_url,
            blocked=False,
            blocked_reason="",
            pages_read=3,
            discovered_items=[
                {"title": "Speckled Stoneware Mug", "price": "$38", "image": ""},
                {"title": "Pour-Over Dripper", "price": "$44", "image": ""},
            ],
            story_about={"text": "Wheel-thrown stoneware for daily rituals."},
            social_links=[{"platform": "instagram", "url": "https://instagram.com/kilnwheel"}],
            status_lines=[
                "Read kilnandwheel.example (3 public pages).",
                "Found 2 products and About page.",
            ],
        )

    monkeypatch.setattr(setup_runs, "scan_url", fake_scan_url)
    monkeypatch.setattr(setup_runs, "scan_site_for_profile", fake_scan)
    client = TestClient(app)
    resp = client.post(
        "/api/v1/setup/runs",
        headers={"Idempotency-Key": "live-url-1"},
        json={"website_url": "https://kilnandwheel.example/"},
    )
    assert resp.status_code == 201
    run_id = resp.json()["run_id"]
    done = client.get(f"/api/v1/setup/runs/{run_id}?instant=true").json()

    assert done["mode"] == "live_step1"
    assert done["steps"][0]["source_label"] == "[live]"
    assert done["dossier"]["shop_card"]["name"] == "Kiln & Wheel Pottery"
    assert done["dossier"]["shop_card"]["label"] == "[live]"
    assert done["dossier"]["first_post"]["item_title"] == "Speckled Stoneware Mug"
    # Competitors & price gap remain honestly labeled [sample] with Nov 3, 2026 date
    assert done["steps"][1]["source_label"] == "[sample]"
    assert done["dossier"]["price_gap"]["label"] == "[sample]"
    assert done["dossier"]["price_gap"]["snapshot_date"] == "Nov 3, 2026"


def test_blocked_url_run_surfaces_honest_notice_and_completes(monkeypatch):
    def fake_scan_url(raw_url: str):
        return (raw_url, "blocked-shop.example", False)

    async def fake_blocked_scan(website_url: str, **_kwargs):
        return SimpleNamespace(
            business_name="Blocked Shop",
            website_url=website_url,
            blocked=True,
            blocked_reason="That site blocked automatic page reading (HTTP 403).",
            pages_read=0,
            discovered_items=[],
            story_about={},
            social_links=[],
            status_lines=["That site blocked automatic page reading (HTTP 403)."],
        )

    monkeypatch.setattr(setup_runs, "scan_url", fake_scan_url)
    monkeypatch.setattr(setup_runs, "scan_site_for_profile", fake_blocked_scan)
    client = TestClient(app)
    resp = client.post(
        "/api/v1/setup/runs",
        headers={"Idempotency-Key": "blocked-url-1"},
        json={"website_url": "https://blocked-shop.example/"},
    )
    assert resp.status_code == 201
    done = client.get(f"/api/v1/setup/runs/{resp.json()['run_id']}?instant=true").json()

    assert done["mode"] == "fallback_url"
    assert done["steps"][0]["source_label"] == "[estimate]"
    assert "403" in done["steps"][0]["summary"] or "blocked" in done["steps"][0]["summary"].lower()
    assert done["status"] == "completed"


def test_selection_endpoint_updates_state_and_404s_unknown_run():
    client = TestClient(app)
    missing = client.get("/api/v1/setup/runs/does-not-exist")
    assert missing.status_code == 404

    created = client.post(
        "/api/v1/setup/runs",
        headers={"Idempotency-Key": "sel-run-1"},
        json={"use_sample": True},
    ).json()
    run_id = created["run_id"]

    updated = client.post(
        f"/api/v1/setup/runs/{run_id}/selection",
        json={"audience_id": "collectors", "format_id": "story_9x16", "variant_index": 2},
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["selection"] == {
        "audience_id": "collectors",
        "format_id": "story_9x16",
        "variant_index": 2,
    }
