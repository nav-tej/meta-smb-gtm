"""Offline quality pre-check contracts; all changed examples are synthetic."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from scripts import research_quality_check as quality

ROOT = Path(__file__).resolve().parents[1]


def fixture(name: str) -> dict:
    return json.loads((ROOT / "tests/fixtures/campaigns" / f"{name}.json").read_text())


def synthetic() -> dict:
    doc = fixture("art")
    doc["preferences"]["memory_entries"] = [
        {
            "key": "offer.item.mug",
            "title": "Speckled stoneware mug",
            "value": "Speckled stoneware mug costs $45. Only 3 left. 12 reviews.",
            "source": "shop_scan",
            "confidence": "observed",
            "source_url": "https://saffronclay.test/shop",
            "image": "/samples/fixture-mug.webp",
        },
        {
            "key": "offer.item.mug2",
            "value": "Second mug",
            "source": "user_input",
            "confidence": "confirmed",
            "image": "/samples/fixture-mug-2.webp",
        },
        {
            "key": "site.about",
            "value": "Made in a small studio.",
            "source": "shop_scan",
            "confidence": "observed",
            "source_url": "https://saffronclay.test/wholesale",
        },
    ]
    return doc


def hard(doc: dict) -> list[quality.Flag]:
    return [f for f in quality.check_document("C1", doc) if f.severity == "hard"]


@pytest.mark.parametrize("name", ["art", "author", "services"])
def test_campaign_fixtures_no_hard_without_page_evidence(name: str) -> None:
    flags = quality.check_document("C1", fixture(name))
    assert not [f for f in flags if f.severity == "hard"]
    assert any(f.severity == "unknown" for f in flags)


def test_setup_research_fixture_has_no_posts_or_hard_flags() -> None:
    research = json.loads((ROOT / "tests/fixtures/research_run/nplusalpha_call1.json").read_text())
    doc = {"preferences": {"profile_meta": {"research": research}}}
    assert not hard(doc)
    assert any(f.severity == "unknown" for f in quality.check_document("C1", doc))


@pytest.mark.parametrize("copy", ["USD 99", "Only 8 left", "500 reviews", "bestselling"])
def test_unsupported_claims(copy: str) -> None:
    doc = synthetic()
    quality.research_of(doc)["first_posts"][0]["hook"] = copy
    assert any(f.text == copy for f in hard(doc))


def test_supported_price_normalized_and_inferred_price_ignored() -> None:
    doc = synthetic()
    quality.research_of(doc)["first_posts"][0]["hook"] = "USD 45.00"
    assert not hard(doc)
    quality.research_of(doc)["first_posts"][0]["hook"] = "45.00"
    assert not hard(doc)
    doc["preferences"]["memory_entries"].append(
        {
            "value": "$99",
            "confidence": "inferred",
            "source": "setup_run",
            "source_url": "https://saffronclay.test/shop",
        }
    )
    quality.research_of(doc)["first_posts"][0]["hook"] = "$99"
    assert any(f.field.endswith("hook") for f in hard(doc))


@pytest.mark.parametrize(
    "field,value",
    [
        ("offer_ref", "Unknown bowl"),
        ("link", "https://other.test/buy"),
        ("channel", "tiktok"),
        ("photo_url", "https://other.test/stolen.jpg"),
    ],
)
def test_wrong_post_facts(field: str, value: str) -> None:
    doc = synthetic()
    quality.research_of(doc)["first_posts"][0][field] = value
    assert any(f.field.endswith(field) for f in hard(doc))


def test_saved_destination_and_original_photo_allowed() -> None:
    doc = synthetic()
    post = quality.research_of(doc)["first_posts"][0]
    post["link"] = "https://market.test/item"
    doc["campaigns"][0]["destinations"] = [{"url": "https://market.test/item"}]
    assert not hard(doc)


def test_audience_source_and_duplicate_soft_flags() -> None:
    doc = synthetic()
    audiences = quality.research_of(doc)["audiences"]
    audiences[0]["source_url"] = ""
    audiences.append(copy.deepcopy(audiences[0]))
    flags = quality.check_document("C1", doc)
    assert any(f.field.endswith("source_url") and f.severity == "soft" for f in flags)
    assert any("Overlaps" in f.reason for f in flags)


def test_missing_evidence_is_unknown() -> None:
    doc = fixture("services")
    quality.research_of(doc)["first_posts"][0]["caption"] = "$99 guaranteed"
    flags = quality.check_document("C1", doc)
    assert any(f.severity == "unknown" and f.text == "$99" for f in flags)
    assert not hard(doc)


def test_refuses_output_inside_checkout() -> None:
    workspace = ROOT / "tests/fixtures/campaigns/services.json"
    output = ROOT / "quality-output-test"
    assert quality.main(["--workspace", str(workspace), "--out", str(output)]) == 1
    assert not output.exists()


def test_render_uses_labels_and_exact_text() -> None:
    doc = synthetic()
    quality.research_of(doc)["first_posts"][0]["hook"] = "Only 8 left"
    md, csv_text = quality.render(quality.check_document("C1", doc), ["C1"])
    assert "Only 8 left" in md and "Only 8 left" in csv_text
    assert "C1" in md


def test_existing_x_copy_limit() -> None:
    doc = synthetic()
    doc["preferences"]["access"]["channels"].append("x")
    post = quality.research_of(doc)["first_posts"][0]
    post["channel"] = "x"
    post["caption"] = "plain words " * 30
    assert any(
        f.field.endswith("copy") and f.severity == "soft" for f in quality.check_document("C1", doc)
    )
