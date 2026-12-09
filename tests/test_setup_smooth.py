"""Setup feels smooth from a link, a description or what we know (Dec 7, Nav: "not as smooth as
the Explee experience for onboarding from a url or context or from known").

- The About story skips byline lines, so the summary doesn't open with "Founder · City · Firm".
- `POST /api/v1/profile/confirm` confirms, in one save, only what was read from the seller's own
  pages; guesses and decided entries are untouched, and a stale version gets 409.
- The gap questions pre-select only evidence (channels found, the style default).
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.models.seller import SellerMemoryEntry
from src.services.seller_profile import build_profile_completeness
from src.utils.sitemap import extract_page_metadata

ABOUT_HTML = """<html><head><title>About | Ridgeline</title></head><body>
<nav><p>Home · Services · About · Contact links here</p></nav>
<h1>About</h1>
<p>Founder &amp; Managing Partner San Francisco, California · Ridgeline Advisory</p>
<p>Dana Reyes helps climate startups raise their Series A with a clear go-to-market story.</p>
<p>Before Ridgeline, Dana led marketing at three climate companies.</p>
</body></html>"""


def test_about_story_skips_byline_lines() -> None:
    meta = extract_page_metadata(ABOUT_HTML, page_url="https://ridgeline.test/about")
    assert meta.story_excerpt
    assert meta.story_excerpt.startswith("Dana Reyes helps climate startups"), meta.story_excerpt
    assert "Managing Partner" not in meta.story_excerpt


def test_about_story_keeps_short_real_sentences() -> None:
    html = ABOUT_HTML.replace(
        "<p>Founder &amp; Managing Partner San Francisco, California · Ridgeline Advisory</p>",
        "<p>I paint the Maine coast every morning.</p>",
    )
    meta = extract_page_metadata(html, page_url="https://ridgeline.test/about")
    assert meta.story_excerpt and meta.story_excerpt.startswith("I paint the Maine coast")


def _entry(entry_id: str, key: str, **kw: Any) -> SellerMemoryEntry:
    base: dict[str, Any] = {
        "id": entry_id,
        "key": key,
        "label": key,
        "value": f"value {entry_id}",
        "kind": "observation",
        "scope": "shop_default",
        "source": "shop_scan",
        "confidence": "observed",
        "status": "proposed",
    }
    base.update(kw)
    return SellerMemoryEntry(**base)


def test_gaps_preselect_only_evidence() -> None:
    entries = [_entry("c1", "channels.instagram", value="instagram.com/ridgeline")]
    gaps = {
        g["key"]: g
        for g in build_profile_completeness(entries, creator_kind="services", website_url="x")[
            "gaps"
        ]
    }
    assert gaps["channels.active"]["preselect"] == ["Instagram"]
    assert gaps["voice.tone"]["preselect"] == ["Warm & story-led"]
    for key in ("offer.focus", "offer.price_range", "audience.who"):
        if key in gaps:
            assert not gaps[key].get("preselect"), key


@pytest.fixture
def confirm_client(monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, dict[str, Any]]:
    from src.api import profile as profile_api
    from src.api.main import app
    from src.models.seller import SellerPreferences
    from src.models.voice import VoiceProfile
    from src.services.accounts import AccountSession

    store: dict[str, Any] = {"version": 7, "saves": 0, "document": {}}
    entries = [
        _entry("read-1", "services.1", title="Fractional CMO"),
        _entry("read-2", "proof.quote.1"),
        _entry("guess-1", "audience.hint", kind="interpretation", confidence="inferred"),
        _entry("done-1", "story.about", status="dismissed"),
        _entry("mine-1", "offer.focus", status="accepted", confidence="confirmed"),
    ]
    account = AccountSession(
        user_id="u-1",
        email="dana@ridgeline.test",
        email_verified=True,
        access_token="test-token",
        session_id=None,
    )

    async def fake_resolve(*_a: Any, **_k: Any) -> AccountSession:
        return account

    async def fake_load(_account: Any) -> Any:
        pref = SellerPreferences(
            memory_entries=[e.model_copy() for e in store.get("entries", entries)]
        )
        ws = {"version": store["version"], "document": dict(store["document"])}
        return ws, pref, VoiceProfile(), [], {}

    async def fake_save(_account: Any, doc: dict[str, Any], **_k: Any) -> dict[str, Any]:
        store["saves"] += 1
        store["version"] += 1
        store["document"] = doc
        store["entries"] = [
            SellerMemoryEntry(**e) for e in doc["preferences"].get("memory_entries", [])
        ]
        return {"version": store["version"]}

    monkeypatch.setattr(profile_api, "resolve_account", fake_resolve)
    monkeypatch.setattr(profile_api, "_load_account_state", fake_load)
    monkeypatch.setattr(profile_api, "save_workspace", fake_save)
    monkeypatch.setattr(profile_api, "verify_workspace_owner", lambda *a, **k: None)
    return TestClient(app), store


def _statuses(store: dict[str, Any]) -> dict[str, str]:
    return {e.id: e.status for e in store["entries"]}


def test_confirm_accepts_only_facts_read_from_pages(confirm_client: Any) -> None:
    client, store = confirm_client
    ids = ["read-1", "read-2", "guess-1", "done-1", "mine-1"]
    resp = client.post(
        "/api/v1/profile/confirm",
        json={"entry_ids": ids, "expected_owner": "u-1", "expected_version": 7},
        headers={"X-Muse-Owner": "u-1", "Origin": "http://localhost"},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["confirmed_count"] == 2
    assert data["version"] == 8
    assert store["saves"] == 1
    statuses = _statuses(store)
    assert statuses["read-1"] == "accepted" and statuses["read-2"] == "accepted"
    assert statuses["guess-1"] == "proposed", "a guess stays the seller's to check"
    assert statuses["done-1"] == "dismissed", "a removed entry never comes back"
    assert statuses["mine-1"] == "accepted"


def test_confirm_with_stale_version_is_409_and_saves_nothing(confirm_client: Any) -> None:
    client, store = confirm_client
    resp = client.post(
        "/api/v1/profile/confirm",
        json={"entry_ids": ["read-1"], "expected_owner": "u-1", "expected_version": 6},
        headers={"X-Muse-Owner": "u-1", "Origin": "http://localhost"},
    )
    assert resp.status_code == 409
    assert resp.json()["server_version"] == 7
    assert store["saves"] == 0


def test_confirm_with_nothing_to_confirm_does_not_bump_the_version(confirm_client: Any) -> None:
    client, store = confirm_client
    resp = client.post(
        "/api/v1/profile/confirm",
        json={"entry_ids": ["guess-1", "mine-1"], "expected_owner": "u-1", "expected_version": 7},
        headers={"X-Muse-Owner": "u-1", "Origin": "http://localhost"},
    )
    assert resp.status_code == 200
    assert resp.json()["confirmed_count"] == 0
    assert store["saves"] == 0


def test_channel_answers_save_as_channel_ids() -> None:
    """Dec 8: "My own website" was saved as the channel "my own website", so moves read
    "Post on My Own Website"; chip labels now map to the ids the ranker and editors use."""
    from src.api.profile import _sync_accepted_entry_to_prefs
    from src.models.seller import SellerPreferences
    from src.models.voice import VoiceProfile

    pref = SellerPreferences()
    entry = _entry(
        "user-channels",
        "channels.active",
        value="LinkedIn, My own website, Amazon Author, Newsletter, Instagram and TikTok, LinkedIn",
        status="accepted",
        source="user_input",
        confidence="confirmed",
    )
    _sync_accepted_entry_to_prefs(entry, pref, VoiceProfile())
    assert pref.access.channels == [
        "linkedin",
        "website",
        "amazon_author",
        "newsletter",
        "instagram",
        "tiktok",
    ]
