"""Owner/hash storage reuse with fake immutable storage; no hosted calls."""

from __future__ import annotations

import asyncio
import base64
import hashlib
from pathlib import Path

import pytest

from src.clients.supabase import SupabaseError
from src.services import media_store
from tests.test_media_store import OTHER, OWNER, _creative_set, _data_url, _png


class ImmutableStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.puts: list[str] = []
        self.reads: list[str] = []
        self.lose_ack = False
        self.fail_reads = False

    async def get_object(self, bucket: str, name: str) -> bytes | None:
        assert bucket == media_store.BUCKET
        self.reads.append(name)
        if self.fail_reads:
            raise SupabaseError(503, "unavailable")
        return self.objects.get(name)

    async def put_object(self, bucket: str, name: str, data: bytes, mime: str) -> None:
        assert bucket == media_store.BUCKET and mime == "image/png"
        self.puts.append(name)
        if name in self.objects:
            raise SupabaseError(409, "already exists")
        self.objects[name] = data
        if self.lose_ack:
            raise SupabaseError(503, "acknowledgement lost")


@pytest.fixture
def storage(monkeypatch: pytest.MonkeyPatch) -> ImmutableStorage:
    fake = ImmutableStorage()
    monkeypatch.setattr(media_store, "get_supabase_client", lambda: fake)
    return fake


@pytest.mark.asyncio
async def test_same_owner_cached_replay_does_not_upload_again(storage: ImmutableStorage) -> None:
    cached = _creative_set(_data_url())
    first = await media_store.store_creatives(cached, OWNER)
    second = await media_store.store_creatives(cached, OWNER)
    third = await media_store.store_creatives(first, OWNER)
    asset = hashlib.sha256(_png()).hexdigest() + ".png"
    assert len(storage.puts) == 1
    assert list(storage.objects) == [f"{OWNER}/{asset}"]
    assert first == second == third
    assert first.creatives[0].media_asset_url == media_store.MEDIA_ROUTE + asset
    assert first.creatives[0].media_data_url == cached.creatives[0].media_data_url
    assert cached.creatives[0].media_asset_url is None


@pytest.mark.asyncio
async def test_shared_cache_has_one_separate_copy_per_owner(storage: ImmutableStorage) -> None:
    cached = _creative_set(_data_url())
    first = await media_store.store_creatives(cached, OWNER)
    second = await media_store.store_creatives(first, OTHER)
    await media_store.store_creatives(cached, OTHER)
    assert len(storage.puts) == 2
    assert {name.split("/")[0] for name in storage.objects} == {OWNER, OTHER}
    asset = first.creatives[0].media_asset_url.rsplit("/", 1)[1]
    assert second.creatives[0].media_asset_url == first.creatives[0].media_asset_url
    assert await media_store.read_asset(OWNER, asset) == (_png(), "image/png")
    assert await media_store.read_asset(OTHER, asset) == (_png(), "image/png")


@pytest.mark.asyncio
async def test_changed_image_gets_a_new_hash_and_upload(storage: ImmutableStorage) -> None:
    image = (Path(__file__).parent / "fixtures/product_photo.png").read_bytes()
    assert image != _png()
    changed = "data:image/png;base64," + base64.b64encode(image).decode()
    first = await media_store.store_creatives(_creative_set(_data_url()), OWNER)
    second = await media_store.store_creatives(_creative_set(changed), OWNER)
    assert len(storage.puts) == 2
    assert first.creatives[0].media_asset_url != second.creatives[0].media_asset_url
    assert f"{OWNER}/{hashlib.sha256(image).hexdigest()}.png" in storage.objects


@pytest.mark.asyncio
async def test_concurrent_misses_reuse_the_immutable_winner(
    storage: ImmutableStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    original_get = storage.get_object
    both_missed = asyncio.Event()
    misses = 0

    async def simultaneous_get(bucket: str, name: str) -> bytes | None:
        nonlocal misses
        if misses < 2:
            misses += 1
            if misses == 2:
                both_missed.set()
            await both_missed.wait()
            return None
        return await original_get(bucket, name)

    monkeypatch.setattr(storage, "get_object", simultaneous_get)
    first, second = await asyncio.wait_for(
        asyncio.gather(
            media_store.store_creatives(_creative_set(_data_url()), OWNER),
            media_store.store_creatives(_creative_set(_data_url()), OWNER),
        ),
        timeout=2,
    )
    assert len(storage.objects) == 1
    assert len(storage.puts) == 2  # both tried create; only one immutable object exists
    assert first == second and first.creatives[0].media_asset_url


@pytest.mark.asyncio
async def test_lost_upload_acknowledgement_reuses_existing_content(
    storage: ImmutableStorage,
) -> None:
    storage.lose_ack = True
    result = await media_store.store_creatives(_creative_set(_data_url()), OWNER)
    assert result.creatives[0].media_asset_url and len(storage.objects) == 1
    await media_store.store_creatives(_creative_set(_data_url()), OWNER)
    assert len(storage.puts) == 1


@pytest.mark.asyncio
async def test_hash_content_mismatch_is_never_overwritten(storage: ImmutableStorage) -> None:
    storage.objects[f"{OWNER}/{hashlib.sha256(_png()).hexdigest()}.png"] = b"wrong content"
    result = await media_store.store_creatives(_creative_set(_data_url()), OWNER)
    assert result.creatives[0].media_data_url and result.creatives[0].media_asset_url is None
    assert storage.puts == []


@pytest.mark.asyncio
async def test_failed_owner_copy_clears_a_previous_owners_reference(
    storage: ImmutableStorage,
) -> None:
    first = await media_store.store_creatives(_creative_set(_data_url()), OWNER)
    storage.fail_reads = True
    result = await media_store.store_creatives(first, OTHER)
    assert result.creatives[0].media_asset_url is None
    assert result.creatives[0].media_data_url == _data_url()
    assert len(storage.puts) == 1


@pytest.mark.asyncio
async def test_legacy_uuid_named_images_remain_readable(storage: ImmutableStorage) -> None:
    asset = "a" * 32 + ".png"
    storage.objects[f"{OWNER}/{asset}"] = _png()
    assert await media_store.read_asset(OWNER, asset) == (_png(), "image/png")
    assert await media_store.read_asset(OTHER, asset) is None
