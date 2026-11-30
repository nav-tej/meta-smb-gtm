"""API-only channel import, durable workspace claims/expiry and deterministic video moves."""

from __future__ import annotations

import copy
import json
import logging
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
import respx
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.api import accounts as accounts_api
from src.api import seller_memory as memory_api
from src.api.main import app
from src.clients import youtube as youtube_client
from src.config import get_settings
from src.models.seller import AccessPreferences, DismissSignal, SellerPreferences
from src.services import accounts
from src.services import youtube_channels as channels
from src.services.seller_memory import rank_seller_recommendations

OWNER = "11111111-1111-4111-8111-111111111111"
CHANNEL = "UC" + "a" * 22
PLAYLIST = "UU" + "a" * 22
VID1, VID2 = "AbCdEfGh123", "XyZ_987-654"
KEY = "fictional-channel-api-test-value"
BASE = "https://www.googleapis.com/youtube/v3/"


def record(age: int = 0) -> dict[str, Any]:
    now = datetime.now(UTC)
    return {
        "channel_id": CHANNEL,
        "title": "Northstar Channel",
        "handle": "@northstar",
        "fetched_at": (now - timedelta(days=age)).isoformat(),
        "videos": [
            {
                "video_id": VID1,
                "title": "Newest service guide",
                "published_at": (now - timedelta(days=1)).isoformat(),
                "description": "public",
                "duration": "PT2M",
                "view_count": 10,
            },
            {
                "video_id": VID2,
                "title": "Popular service guide",
                "published_at": (now - timedelta(days=20)).isoformat(),
                "description": "public",
                "duration": "PT4M",
                "view_count": 100,
            },
        ],
    }


@pytest.fixture
def key(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("YOUTUBE_API_KEY", KEY)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def google(key: None) -> Any:
    requests: list[httpx.Request] = []
    fixture = SimpleNamespace(
        status=200, missing=False, empty=False, removed=False, timeout=False, requests=requests
    )

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if getattr(fixture, "timeout", False):
            raise httpx.ReadTimeout(KEY, request=request)
        assert request.url.host == "www.googleapis.com", (
            "Channel import fetched a prohibited page/feed"
        )
        assert request.url.path.startswith("/youtube/v3/")
        assert request.headers["x-goog-api-key"] == KEY and KEY not in str(request.url)
        if fixture.status != 200:
            return httpx.Response(fixture.status, json={"error": {"message": KEY}})
        endpoint = request.url.path.rsplit("/", 1)[1]
        if endpoint == "channels":
            assert request.url.params["part"] == "snippet,contentDetails,statistics"
            data = (
                []
                if fixture.missing
                else [
                    {
                        "id": CHANNEL,
                        "snippet": {"title": "Northstar Channel", "customUrl": "@northstar"},
                        "contentDetails": {"relatedPlaylists": {"uploads": PLAYLIST}},
                    }
                ]
            )
        elif endpoint == "playlistItems":
            assert (
                request.url.params["maxResults"] == "25"
                and request.url.params["playlistId"] == PLAYLIST
            )
            data = (
                []
                if fixture.empty
                else [{"contentDetails": {"videoId": vid}} for vid in (VID1, VID2)]
            )
        elif endpoint == "videos":
            assert request.url.params["part"] == "snippet,contentDetails,statistics"
            data = [
                {
                    "id": v["video_id"],
                    "snippet": {
                        "channelId": CHANNEL,
                        "title": v["title"],
                        "description": "<b>" + "d" * 400 + "</b>",
                        "publishedAt": v["published_at"],
                    },
                    "contentDetails": {"duration": v["duration"]},
                    "statistics": {"viewCount": str(v["view_count"])},
                }
                for v in record()["videos"]
            ]
            if fixture.removed:
                data = data[:1]
        else:
            pytest.fail("Unexpected YouTube API endpoint")
        return httpx.Response(200, json={"items": data})

    with respx.mock(assert_all_called=False) as router:
        router.route().mock(side_effect=handle)
        yield fixture


class Workspace:
    def __init__(self) -> None:
        self.version = 1
        self.doc = {
            "onboarding": {
                "business_type": "services",
                "business_name": "Northstar",
                "completed_at": "2026-11-20T10:00:00Z",
            },
            "preferences": {"custom_flag": "preserve", "access": {"channels": ["instagram"]}},
            "voice_profile": {},
        }
        self.writes = 0

    async def workspace(self, user_id: str) -> list[dict[str, Any]]:
        assert user_id == OWNER
        return [{"document": copy.deepcopy(self.doc), "version": self.version}]

    async def rpc(self, name: str, params: dict[str, Any]) -> dict[str, Any]:
        assert name == "muse_save_workspace" and params["p_user_id"] == OWNER
        if params["p_expected_version"] != self.version:
            return {"allowed": False, "status_code": 409}
        assert len(json.dumps(params["p_document"]).encode()) < 3 * 1024 * 1024
        self.doc = copy.deepcopy(params["p_document"])
        self.version += 1
        self.writes += 1
        return {"allowed": True, "version": self.version}


@pytest.fixture
def route(monkeypatch: pytest.MonkeyPatch, google: Any) -> Any:
    ws = Workspace()
    account = accounts.AccountSession(OWNER, "fixture@example.invalid", True, "fixture", None)

    async def resolve(request: Any, response: Any, require_verified: bool = False) -> Any:
        if request.headers.get("x-test-signed-out"):
            if require_verified:
                raise HTTPException(401, "Sign in first.")
            return None
        return account

    monkeypatch.setattr(accounts, "get_supabase_client", lambda: ws)
    monkeypatch.setattr(memory_api, "resolve_account", resolve)
    monkeypatch.setattr(accounts_api, "resolve_account", resolve)
    client = TestClient(app)

    def post(**kwargs: Any) -> Any:
        body = {
            "channel": "@northstar",
            "consent": True,
            "expected_owner": OWNER,
            "expected_version": ws.version,
            **kwargs,
        }
        return client.post(
            "/api/v1/seller-memory/sources/youtube-channel",
            json=body,
            headers={"X-Muse-Owner": OWNER},
        )

    return SimpleNamespace(ws=ws, client=client, post=post, account=account, google=google)


@pytest.mark.parametrize(
    "raw,kind,value",
    [
        ("@northstar", "forHandle", "@northstar"),
        ("https://www.youtube.com/@northstar", "forHandle", "@northstar"),
        ("https://youtube.com/channel/" + CHANNEL, "id", CHANNEL),
        (CHANNEL, "id", CHANNEL),
        ("https://www.youtube.com/@café/", "forHandle", "@café"),
    ],
)
def test_parse_channel(raw: str, kind: str, value: str) -> None:
    assert channels.parse_channel(raw) == (kind, value)


@pytest.mark.parametrize(
    "raw",
    [
        "https://evil.test/@northstar",
        "https://www.youtube.com/feeds/videos.xml",
        "https://www.youtube.com/watch?v=" + VID1,
        "javascript:alert(1)",
        "https://user:pass@youtube.com/@northstar",
        "https://youtube.com:443/@northstar",
        "https://youtube.com/@northstar?key=wrong",
        "@bad/handle",
        "https://youtube.com/channel/short",
    ],
)
def test_parse_rejects_other_inputs(raw: str) -> None:
    with pytest.raises(youtube_client.YouTubeChannelError):
        channels.parse_channel(raw)


@pytest.mark.asyncio
async def test_api_only_reads_and_never_logs_or_returns_key(google: Any, caplog: Any) -> None:
    with caplog.at_level(logging.DEBUG):
        result = await channels.import_channel("@northstar")
    assert len(google.requests) == 3
    assert len(result.videos) == 2 and len(result.videos[0].description) == 300
    assert result.videos[0].url == "https://www.youtube.com/watch?v=" + VID1
    assert result.videos[0].thumbnail_url == "https://i.ytimg.com/vi/" + VID1 + "/hqdefault.jpg"
    assert KEY not in caplog.text and KEY not in result.model_dump_json()


@pytest.mark.asyncio
async def test_empty_private_removed_and_quota(google: Any, caplog: Any) -> None:
    google.missing = True
    with pytest.raises(youtube_client.YouTubeChannelError, match="public channel"):
        await channels.import_channel("@northstar")
    google.missing = False
    google.empty = True
    assert not (await channels.import_channel("@northstar")).videos
    google.empty = False
    google.removed = True
    assert len((await channels.import_channel("@northstar")).videos) == 1
    google.status = 403
    with pytest.raises(youtube_client.YouTubeChannelError) as error:
        await channels.import_channel("@northstar")
    assert KEY not in str(error.value) and KEY not in caplog.text


def test_missing_key_keeps_pasted_flow_available(
    route: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("YOUTUBE_API_KEY", "")
    get_settings.cache_clear()
    result = route.post()
    assert result.status_code == 503 and result.json()["detail"] == youtube_client.MISSING_KEY
    assert route.ws.writes == 0 and not route.google.requests
    assert route.client.get("/api/v1/seller-memory").json()["youtube_channel_configured"] is False


def test_hourly_limit_survives_refresh_remove_and_failure(route: Any) -> None:
    assert route.post().status_code == 200
    before = len(route.google.requests)
    assert route.post().status_code == 429
    assert route.post(remove=True).status_code == 200
    assert route.post().status_code == 429 and len(route.google.requests) == before
    route.ws.doc["preferences"]["content_sources"][channels.REFRESH_KEY]["attempted_at"] = (
        datetime.now(UTC) - timedelta(hours=2)
    ).isoformat()
    route.google.status = 403
    assert route.post().status_code == 503
    assert route.post().status_code == 429


def test_route_owner_version_and_consent_guards(route: Any) -> None:
    assert route.post(expected_owner="other").status_code == 409
    assert route.post(expected_version=0).status_code == 409
    assert route.post(consent=False).status_code == 400
    response = route.client.post(
        "/api/v1/seller-memory/sources/youtube-channel",
        json={
            "channel": "@northstar",
            "consent": True,
            "expected_owner": OWNER,
            "expected_version": 1,
        },
        headers={"x-test-signed-out": "yes"},
    )
    assert response.status_code == 401 and not route.google.requests


@pytest.mark.asyncio
async def test_generic_save_preserves_server_claim_and_prunes_expiry(route: Any) -> None:
    assert route.post().status_code == 200
    actual = copy.deepcopy(route.ws.doc["preferences"]["content_sources"])
    forged = {"preferences": {"content_sources": {"youtube_channel": {"fetched_at": "forged"}}}}
    await accounts.save_workspace(route.account, forged, route.ws.version, OWNER)
    assert route.ws.doc["preferences"]["content_sources"] == actual
    route.ws.doc["preferences"]["content_sources"][channels.CHANNEL_KEY] = record(31)
    await accounts.save_workspace(route.account, {"preferences": {}}, route.ws.version, OWNER)
    assert channels.CHANNEL_KEY not in route.ws.doc["preferences"]["content_sources"]


@pytest.mark.asyncio
async def test_stale_workspace_save_cannot_restore_purged_channel(route: Any) -> None:
    assert route.post().status_code == 200
    stale = copy.deepcopy(route.ws.doc)
    version = route.ws.version
    # The scheduled purge removes only API data without changing workspace version.
    del route.ws.doc["preferences"]["content_sources"][channels.CHANNEL_KEY]
    await accounts.save_workspace(route.account, stale, version, OWNER)
    assert channels.CHANNEL_KEY not in route.ws.doc["preferences"]["content_sources"]
    assert channels.REFRESH_KEY in route.ws.doc["preferences"]["content_sources"]


def test_expired_data_never_ranks_and_sample_is_unchanged() -> None:
    def rank(raw: dict[str, Any], sample: bool = False) -> dict[str, Any]:
        return rank_seller_recommendations(
            business_type=None if sample else "services",
            preferences=SellerPreferences(
                access=AccessPreferences(channels=["instagram"]),
                content_sources={channels.CHANNEL_KEY: raw},
            ),
        )

    fresh = rank(record())
    moves = {m["id"]: m for m in fresh["recommendations"]}
    assert moves["move-share-video"]["video_id"] == VID1
    assert moves["move-most-watched-video"]["video_id"] == VID2
    assert moves["move-most-watched-video"]["editor_defaults"]["destination"] == "other"
    assert moves["move-most-watched-video"]["editor_defaults"]["destination_url"].endswith(VID2)
    assert not any("video" in m["id"] for m in rank(record(31))["recommendations"])
    assert rank(record(), True) == rank(record(31), True)
    old = record()
    old["videos"][1]["published_at"] = (datetime.now(UTC) - timedelta(days=91)).isoformat()
    assert (
        next(m for m in rank(old)["recommendations"] if m["id"] == "move-most-watched-video")[
            "video_id"
        ]
        == VID1
    )


def test_expired_channel_dropped_on_next_save_helper() -> None:
    doc = {
        "preferences": {
            "content_sources": {channels.CHANNEL_KEY: record(31), "youtube": {"videos": []}}
        }
    }
    clean = channels.prune_workspace(doc)
    assert channels.CHANNEL_KEY not in clean["preferences"]["content_sources"]
    assert (
        "youtube" in clean["preferences"]["content_sources"]
        and channels.CHANNEL_KEY in doc["preferences"]["content_sources"]
    )


def test_legal_youtube_disclosures() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "src/api/static/legal"
    for page in ("privacy.html", "terms.html"):
        text = (root / page).read_text()
        assert "YouTube API Services" in text and "https://www.youtube.com/t/terms" in text
        assert "https://policies.google.com/privacy" in text and "remove" in text.lower()
    assert "within 7 days" in (root / "privacy.html").read_text()


@pytest.mark.asyncio
async def test_concurrent_refresh_claims_only_call_google_once(route: Any) -> None:
    import asyncio

    version = route.ws.version
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:

        async def run() -> httpx.Response:
            return await client.post(
                "/api/v1/seller-memory/sources/youtube-channel",
                headers={"X-Muse-Owner": OWNER},
                json={
                    "channel": "@northstar",
                    "consent": True,
                    "expected_owner": OWNER,
                    "expected_version": version,
                },
            )

        responses = await asyncio.gather(run(), run())
    assert sorted(r.status_code for r in responses) == [200, 409]
    assert len(route.google.requests) == 3


@pytest.mark.asyncio
async def test_remove_fences_an_in_flight_refresh(
    route: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    entered, finish = asyncio.Event(), asyncio.Event()
    original = channels.import_channel

    async def delayed(raw: str) -> Any:
        entered.set()
        await finish.wait()
        return await original(raw)

    monkeypatch.setattr(channels, "import_channel", delayed)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:

        async def post(**extras: Any) -> httpx.Response:
            return await client.post(
                "/api/v1/seller-memory/sources/youtube-channel",
                headers={"X-Muse-Owner": OWNER},
                json={
                    "channel": "@northstar",
                    "consent": True,
                    "expected_owner": OWNER,
                    "expected_version": route.ws.version,
                    **extras,
                },
            )

        task = asyncio.create_task(post())
        await asyncio.wait_for(entered.wait(), 2)
        assert (await post(remove=True)).status_code == 200
        finish.set()
        assert (await task).status_code == 409
    assert channels.CHANNEL_KEY not in route.ws.doc["preferences"]["content_sources"]


@pytest.mark.asyncio
async def test_api_size_timeout_and_untrusted_urls_are_safe(
    google: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(youtube_client, "MAX_RESPONSE_BYTES", 10)
    with pytest.raises(youtube_client.YouTubeChannelError, match="too much data"):
        await channels.import_channel("@northstar")
    monkeypatch.setattr(youtube_client, "MAX_RESPONSE_BYTES", 512 * 1024)
    raw = record()
    raw["url"] = "https://evil.invalid/channel"
    raw["videos"][0]["url"] = "https://evil.invalid/video"
    raw["videos"][0]["thumbnail_url"] = "https://evil.invalid/thumb"
    clean = channels.current_channel(raw)
    assert "evil.invalid" not in clean.model_dump_json()
    future = record()
    future["fetched_at"] = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    assert channels.current_channel(future) is None


def test_video_moves_honor_video_title_and_action_id_dismissal() -> None:
    pref = SellerPreferences(
        access=AccessPreferences(channels=["instagram"]),
        content_sources={channels.CHANNEL_KEY: record()},
    )
    first = rank_seller_recommendations(business_type="services", preferences=pref)
    share = next(m for m in first["recommendations"] if m["id"] == "move-share-video")
    second = rank_seller_recommendations(
        business_type="services",
        preferences=pref,
        dismiss_signals=[DismissSignal(id="move-share-video:" + VID1)],
    )
    assert (
        next(m for m in second["recommendations"] if m["id"] == "move-share-video")["video_id"]
        == VID2
    )
    from src.services.seller_memory import _js_action_id

    last = rank_seller_recommendations(
        business_type="services",
        preferences=pref,
        dismiss_signals=[
            DismissSignal(id=_js_action_id(share["title"])),
            DismissSignal(id="move-most-watched-video"),
        ],
    )
    assert not any(m["id"] == "move-most-watched-video" for m in last["recommendations"])


@pytest.mark.asyncio
async def test_timeout_does_not_expose_key(google: Any, caplog: Any) -> None:
    google.timeout = True
    with pytest.raises(youtube_client.YouTubeChannelError, match="too long") as error:
        await channels.import_channel("@northstar")
    assert KEY not in str(error.value) and KEY not in caplog.text


@pytest.mark.asyncio
@respx.mock
async def test_import_is_bounded_to_25_public_video_ids(key: None) -> None:
    ids = [f"V{n:010d}" for n in range(50)]
    now = datetime.now(UTC).isoformat()
    respx.get(BASE + "channels").respond(
        200,
        json={
            "items": [
                {
                    "id": CHANNEL,
                    "snippet": {"title": "Bounded"},
                    "contentDetails": {"relatedPlaylists": {"uploads": PLAYLIST}},
                }
            ]
        },
    )
    respx.get(BASE + "playlistItems").respond(
        200, json={"items": [{"contentDetails": {"videoId": vid}} for vid in ids]}
    )
    route = respx.get(BASE + "videos").respond(
        200,
        json={
            "items": [
                {
                    "id": vid,
                    "snippet": {"title": "Video", "channelId": CHANNEL, "publishedAt": now},
                    "statistics": {"viewCount": "5"},
                }
                for vid in ids
            ]
        },
    )
    result = await channels.import_channel("@northstar")
    assert (
        len(result.videos) == 25 and len(route.calls[0].request.url.params["id"].split(",")) == 25
    )
