"""scan_url blocks only hosts that refuse automated reading.

A seller whose own domain merely contains one of those names must still be read: artbybetsy.com
contains "etsy.com", and a substring test refused it before Dec 9.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.api.intel import scan_url
from src.api.main import app
from src.services import scan_guard
from src.services.seller_profile import ProfileScanResult


@pytest.mark.parametrize(
    "raw",
    [
        "https://www.etsy.com/shop/wildmeadow",
        "etsy.com/shop/wildmeadow",
        "https://ETSY.COM/listing/1/wild-meadow-mug",
        "https://www.etsy.com./shop/wildmeadow",
        "https://m.facebook.com/wildmeadow",
        "@instagram.com/wildmeadow",
        "https://www.saatchiart.com/wildmeadow",
    ],
)
def test_marketplace_and_social_hosts_stay_blocked(raw: str) -> None:
    assert scan_url(raw)[2] is True


@pytest.mark.parametrize(
    "raw",
    [
        "https://artbybetsy.com",
        "quiltsbybetsy.com/about",
        "https://www.artbybetsy.com/gallery",
        "https://notfacebook.com",
        "https://myinstagram.com",
        "https://instagram.com.wildmeadow.test",
        "https://wildmeadow.test",
    ],
)
def test_seller_domains_containing_a_blocked_name_are_read(raw: str) -> None:
    assert scan_url(raw)[2] is False


def test_host_comes_back_lowercase_without_a_trailing_dot() -> None:
    assert scan_url("https://WWW.ArtByBetsy.COM./about")[1] == "www.artbybetsy.com"


@pytest.fixture
def scanned(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    seen: list[str] = []

    async def fake_scan(url: str, **_kwargs: Any) -> ProfileScanResult:
        seen.append(url)
        return ProfileScanResult(
            primary_url=url,
            business_name="Quilts by Betsy",
            creator_kind=None,
            business_type=None,
            pages_read=1,
        )

    monkeypatch.setattr("src.api.profile.scan_site_for_profile", fake_scan)
    scan_guard.reset()
    yield seen
    scan_guard.reset()


def _scan(url: str) -> dict[str, Any]:
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/profile/scan",
            json={"website_url": url, "business_name": "Quilts by Betsy", "persist": False},
        )
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_setup_scan_reads_a_seller_domain_that_contains_etsy(scanned: list[str]) -> None:
    body = _scan("https://quiltsbybetsy.com")
    assert scanned == ["https://quiltsbybetsy.com"]
    assert not body.get("blocked")


def test_setup_scan_still_refuses_an_etsy_shop_without_reading_it(scanned: list[str]) -> None:
    body = _scan("https://www.etsy.com/shop/wildmeadow")
    assert scanned == []
    assert body["blocked"] is True
    assert body["blocked_reason"].startswith("www.etsy.com does not allow automatic reading.")
