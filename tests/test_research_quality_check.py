"""Offline quality pre-check contracts; all changed examples are synthetic."""

from __future__ import annotations

import copy
import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import research_quality_check as quality
from src.models.research_posts import VerifiedPostDraft
from src.models.research_run import (
    VerifiedAudienceCard,
    VerifiedOfferCard,
    VerifiedPreset,
    VerifiedSimilarBusiness,
)
from src.models.seller import SellerMemoryEntry
from src.services import campaigns

ROOT = Path(__file__).resolve().parents[1]


def fixture(name: str) -> dict:
    return json.loads((ROOT / "tests/fixtures/campaigns" / f"{name}.json").read_text())


def synthetic() -> dict:
    doc = fixture("art")
    entries = [
        SellerMemoryEntry(
            id="mug",
            key="offer.item.mug",
            label="Mug",
            title="Handmade mug listing",
            value="Speckled stoneware mug costs $45. 3 left. 12 reviews.",
            price="$45",
            source="shop_scan",
            confidence="observed",
            source_url="https://saffronclay.test/shop",
            image="https://saffronclay.test/images/mug.webp",
        ),
        SellerMemoryEntry(
            id="service",
            key="services.1",
            label="Wholesale",
            value="Wholesale cups",
            source="shop_scan",
            confidence="observed",
            source_url="https://saffronclay.test/wholesale",
        ),
        SellerMemoryEntry(
            id="seller",
            key="site.about",
            label="About",
            value="Made in a small studio.",
            source="voice_transcript",
            confidence="confirmed",
            seller_edited=True,
        ),
    ]
    doc["preferences"]["memory_entries"] = [e.model_dump(mode="json") for e in entries]
    research = quality.research_of(doc)
    research["offer"] = VerifiedOfferCard(
        title="Speckled stoneware mug", source_url="https://saffronclay.test/shop"
    ).model_dump(mode="json")
    research["presets"] = {
        "main_channel": VerifiedPreset(
            value="pinterest", reason="Seller chose it", source_url="https://saffronclay.test/shop"
        ).model_dump(mode="json")
    }
    research["similar_businesses"] = [
        VerifiedSimilarBusiness.model_validate(research["similar_businesses"][0]).model_dump(
            mode="json"
        )
    ]
    research["audiences"] = [
        VerifiedAudienceCard.model_validate(a).model_dump(mode="json")
        for a in research["audiences"]
    ]
    research["first_posts"] = [
        VerifiedPostDraft.model_validate(
            {
                **p,
                "photo_url": "https://saffronclay.test/images/mug.webp" if p["photo_url"] else None,
                "offer_source_url": "https://saffronclay.test/shop",
            }
        ).model_dump(mode="json")
        for p in research["first_posts"]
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


def test_realistic_workspace_is_clean_and_counts_match_noun() -> None:
    doc = synthetic()
    assert not hard(doc)
    post = quality.research_of(doc)["first_posts"][0]
    post["hook"] = "Only 3 left"
    post["caption"] = "12 reviews"
    assert not hard(doc)
    post["caption"] = "12 orders"
    assert any(f.text == "12 orders" for f in hard(doc))


def test_main_channel_preset_and_verified_market() -> None:
    doc = synthetic()
    doc["preferences"]["access"]["channels"] = []
    assert not hard(doc)
    research = quality.research_of(doc)
    research["similar_businesses"][0]["verified"] = False
    assert any(
        f.severity == "soft" and f.field.startswith("similar_businesses")
        for f in quality.check_document("C1", doc)
    )
    research.pop("market_completed_at")
    assert any(
        f.severity == "unknown" and f.field.startswith("similar_businesses")
        for f in quality.check_document("C1", doc)
    )


def test_seller_confirmed_entry_counts_but_inferred_does_not() -> None:
    doc = synthetic()
    doc["preferences"]["memory_entries"].append(
        SellerMemoryEntry(
            id="confirmed",
            key="seller.note",
            label="Note",
            value="Guaranteed results",
            source="voice_transcript",
            confidence="confirmed",
            seller_edited=True,
        ).model_dump(mode="json")
    )
    post = quality.research_of(doc)["first_posts"][0]
    post["hook"] = "Guaranteed results"
    assert not hard(doc)
    doc["preferences"]["memory_entries"][-1]["confidence"] = "inferred"
    assert any(f.field.endswith("hook") for f in hard(doc))


def test_offer_source_must_be_observed_page() -> None:
    doc = synthetic()
    quality.research_of(doc)["first_posts"][0]["offer_source_url"] = "https://other.test"
    assert any(
        f.field.endswith("offer_source_url") and f.severity == "soft"
        for f in quality.check_document("C1", doc)
    )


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


@pytest.mark.parametrize(
    "hostile",
    ['=HYPERLINK("https://evil.test","see")', "+1 call now", "-2+3", "@SUM(A1)", "\t=1+1"],
)
def test_csv_never_starts_a_cell_with_a_formula(hostile: str) -> None:
    flag = quality.Flag("C1", "first_posts[1].caption", hostile, "price absent", "hard")
    _, csv_text = quality.render([flag], ["C1"])
    row = next(r for r in csv_text.splitlines() if r.startswith("C1,first_posts"))
    cells = next(csv.reader([row]))
    assert cells[2] == "'" + hostile


def test_markdown_shows_page_html_as_text() -> None:
    flag = quality.Flag(
        "C1", "first_posts[1].hook", "<img src=x onerror=alert(1)> & co", "r", "soft"
    )
    md, _ = quality.render([flag], ["C1"])
    assert "<img" not in md and "&lt;img src=x onerror=alert(1)&gt; &amp; co" in md


def test_confirmed_entry_page_counts_as_read() -> None:
    doc = synthetic()
    entries = doc["preferences"]["memory_entries"]
    cited = quality.research_of(doc)["audiences"][0]["source_url"]
    for entry in entries:
        if entry.get("source_url") == cited:
            entry["confidence"] = "confirmed"
    flags = quality.check_document("C1", doc)
    assert not any(f.field == "audiences[1].source_url" for f in flags)


def test_render_has_summary_for_every_creator() -> None:
    md, csv_text = quality.render([], ["C1", "C2"])
    assert "| C1 | summary |  | no flags | summary |" in md
    assert "| C2 | summary |  | no flags | summary |" in md
    assert "C1,summary,,no flags,summary" in csv_text
    assert "—" not in md


def test_script_starts_by_path_without_writing(tmp_path: Path) -> None:
    script = ROOT / "scripts/research_quality_check.py"
    help_result = subprocess.run(
        [sys.executable, str(script), "--help"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert help_result.returncode == 0
    assert "--workspace" in help_result.stdout
    workspace = ROOT / "tests/fixtures/campaigns/art.json"
    refused = subprocess.run(
        [
            sys.executable,
            str(script),
            "--workspace",
            str(workspace),
            "--out",
            str(ROOT / "quality-output-test"),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert refused.returncode == 1
    assert "No module named" not in refused.stderr


def test_existing_x_copy_limit() -> None:
    doc = synthetic()
    doc["preferences"]["access"]["channels"].append("x")
    post = quality.research_of(doc)["first_posts"][0]
    post["channel"] = "x"
    post["caption"] = "plain words " * 30
    assert any(
        f.field.endswith("copy") and f.severity == "soft" for f in quality.check_document("C1", doc)
    )


@pytest.mark.parametrize("name", ["art", "services", "author"])
def test_each_campaign_post_has_a_row(name: str) -> None:
    doc = fixture(name)
    cid = doc["campaigns"][0]["id"]
    doc, _, _ = campaigns.create_post(doc, cid, "quality-1")
    doc, _, _ = campaigns.create_post(doc, cid, "quality-2")
    flags = quality.check_document("C1", doc)
    assert [(f.field, f.severity) for f in flags if f.field.startswith("campaign_posts")] == [
        ("campaign_posts[1]", "info"),
        ("campaign_posts[2]", "info"),
    ]


def test_campaign_seller_destination_and_no_cell_are_info() -> None:
    doc = synthetic()
    doc["campaigns"][0]["goal"] = "sponsors"
    cid = doc["campaigns"][0]["id"]
    doc, post, _ = campaigns.create_post(doc, cid, "quality-1")
    doc, _, _ = campaigns.update_post(
        doc,
        cid,
        post["id"],
        {
            # Create's marker: the seller typed this link (Dec 26).
            "destination_url": "https://seller.test/choose",
            "destination_source": "seller",
            "hook": "500 reviews",
            "caption": "Only 8 left",
            "cta": "Save 50%",
            "status": "posted",
        },
    )
    doc, later, _ = campaigns.create_post(doc, cid, "quality-2")
    # The seller's own link is carried over as theirs.
    assert (later["destination_url"], later["destination_source"]) == (
        "https://seller.test/choose",
        "seller",
    )
    flags = quality.check_document("C1", doc)
    assert not [f for f in flags if f.severity == "hard"]
    info = {f.field: f for f in flags if f.severity == "info"}
    assert info["campaign_posts[1].destination_url"].text == "https://seller.test/choose"
    assert "No playbook" in info["campaign_posts[2].cell_match"].reason


def test_campaign_photo_cannot_validate_itself() -> None:
    doc = synthetic()
    cid = doc["campaigns"][0]["id"]
    doc, post, _ = campaigns.create_post(doc, cid, "quality-1")
    doc, edited, _ = campaigns.update_post(
        doc, cid, post["id"], {"photo_url": doc["preferences"]["memory_entries"][0]["image"]}
    )
    assert not hard(doc)
    edited["photo_url"] = "https://pasted.test/image.jpg"
    assert [f.field for f in hard(doc)] == ["campaign_posts[1].photo_url"]


def test_campaign_checks_exact_offer_channel_and_link() -> None:
    doc = fixture("services")
    cid = doc["campaigns"][0]["id"]
    doc, post, _ = campaigns.create_post(doc, cid, "quality-1")
    assert post["destination_source"] == "offer"
    post.update(offer_ref="Other", channel="x", destination_url="https://northside.test/unseen")
    assert {f.field for f in hard(doc)} == {
        "campaign_posts[1].offer_ref",
        "campaign_posts[1].channel",
        "campaign_posts[1].destination_url",
    }


@pytest.mark.parametrize("source", ["shop", "offer", "previous_post"])
def test_campaign_saved_destinations(source: str) -> None:
    doc = fixture("services")
    campaign = doc["campaigns"][0]
    cid = campaign["id"]
    if source == "shop":
        campaigns.research(doc)["offer"].pop("source_url")
        doc["onboarding"]["shop_urls"] = ["https://Northside.test/store#section"]
    elif source == "offer":
        doc, _, _ = campaigns.add_destination(
            doc, cid, campaigns.DestinationCreateRequest(url="https://place.test/group")
        )
    else:
        research = campaigns.research(doc)
        last = research["first_posts"].pop()
        last["offer_source_url"] = "https://northside.test/book"
        research["past_posts"] = [last]
    doc, post, _ = campaigns.create_post(doc, cid, "quality-1")
    assert post["destination_source"] == source
    assert not hard(doc)


def test_campaign_channel_switched_after_posts_is_unknown_not_hard() -> None:
    """Codex review, Dec 22: a channel switch keeps old posts on their channel."""
    doc = fixture("services")
    cid = doc["campaigns"][0]["id"]
    doc, _, _ = campaigns.create_post(doc, cid, "quality-1")
    doc["campaigns"][0]["channel"] = "x"
    doc["campaigns"][0]["updated_at"] = "2099-01-01T00:00:00+00:00"
    assert "campaign_posts[1].channel" not in {f.field for f in hard(doc)}
    flags = quality.check_document("C1", doc)
    switched = [f for f in flags if f.field == "campaign_posts[1].channel"]
    assert [(f.severity, f.reason) for f in switched] == [
        ("unknown", "Campaign changed after this post")
    ]


def test_a_campaign_post_linking_a_place_to_share_fails() -> None:
    """An automatic pick may not send buyers to a saved place to share."""
    doc = fixture("services")
    cid = doc["campaigns"][0]["id"]
    doc, _, _ = campaigns.add_destination(
        doc, cid, campaigns.DestinationCreateRequest(url="https://place.test/group")
    )
    doc, post, _ = campaigns.create_post(doc, cid, "quality-1")
    assert post["destination_url"] != "https://place.test/group"
    doc["campaign_posts"][-1].update(destination_url="https://place.test/group")
    flags = [f for f in hard(doc) if f.field == "campaign_posts[1].destination_url"]
    assert [f.reason for f in flags] == ["A place to share, not a buyer link"]


@pytest.mark.parametrize(
    ("source", "reason"),
    [("seller", "Seller chose the destination"), ("edited", "Changed in Create")],
)
def test_a_link_the_seller_set_is_never_a_failure(source: str, reason: str) -> None:
    """Dec 26 (Nav: a typed link is always kept): a link the seller typed or changed in Create
    is theirs, a saved place to share or an unsaved page included. Only our picks can fail."""
    doc = fixture("services")
    cid = doc["campaigns"][0]["id"]
    doc, _, _ = campaigns.add_destination(
        doc, cid, campaigns.DestinationCreateRequest(url="https://place.test/group")
    )
    doc, _, _ = campaigns.create_post(doc, cid, "quality-1")
    # The report numbers campaign posts from 1; this is the last one.
    field = f"campaign_posts[{len(doc['campaign_posts'])}].destination_url"
    for url in ("https://place.test/group", "https://elsewhere.test/order"):
        doc["campaign_posts"][-1].update(destination_url=url, destination_source=source)
        flags = [f for f in quality.check_document("C1", doc) if f.field == field]
        assert [(f.severity, f.reason) for f in flags] == [("info", reason)]


@pytest.mark.parametrize(
    "url", ["https://forum.test/shop", "https://instagram.com/shop/", "https://shop.test/#/buy"]
)
def test_marked_seller_link_is_allowed_on_the_post_and_next_draft(url: str) -> None:
    doc = fixture("services")
    cid = doc["campaigns"][0]["id"]
    doc, _, _ = campaigns.add_destination(
        doc, cid, campaigns.DestinationCreateRequest(url="https://forum.test/shop")
    )
    doc, draft, _ = campaigns.create_post(doc, cid, "quality-1")
    doc, _, _ = campaigns.update_post(
        doc,
        cid,
        draft["id"],
        {"destination_url": url, "destination_source": "seller", "status": "posted"},
    )
    doc, _, _ = campaigns.create_post(doc, cid, "quality-2")
    flags = [f for f in quality.campaign_flags("C1", doc) if f.field.endswith(".destination_url")]
    assert [(f.text, f.severity) for f in flags] == [(url, "info")] * 2


@pytest.mark.parametrize("source", ["seller", "shop", "edited"])
@pytest.mark.parametrize("url", ["https://localhost/private", "https://name:pass@shop.test/"])
def test_malformed_destination_is_hard_and_omitted_from_the_report(source: str, url: str) -> None:
    doc = fixture("services")
    doc, post, _ = campaigns.create_post(doc, doc["campaigns"][0]["id"], "quality-1")
    post.update(destination_url=url, destination_source=source)
    flags = [f for f in hard(doc) if f.field.endswith(".destination_url")]
    assert [(f.text, f.reason) for f in flags] == [("", "Invalid public destination")]


@pytest.mark.parametrize("url", ["https://m.facebook.com/group", "https://www.forum.test/group/"])
def test_automatic_place_fails_even_if_saved_as_a_shop(url: str) -> None:
    doc = fixture("services")
    other = {**doc["campaigns"][0], "id": "cmp_bbbbbbbbbbbb", "destinations": []}
    doc["campaigns"].append(other)
    doc, _, _ = campaigns.add_destination(
        doc, other["id"], campaigns.DestinationCreateRequest(url="http://forum.test/group")
    )
    doc["onboarding"]["shop_urls"] = [url]
    doc, post, _ = campaigns.create_post(doc, doc["campaigns"][0]["id"], "quality-1")
    post.update(destination_url=url, destination_source="shop")
    flags = [f for f in hard(doc) if f.field.endswith(".destination_url")]
    assert [f.reason for f in flags] == ["A place to share, not a buyer link"]


@pytest.mark.parametrize("venue", [True, False])
def test_older_edit_is_info_and_automatic_reuse_still_checks_venues(venue: bool) -> None:
    doc = fixture("services")
    cid = doc["campaigns"][0]["id"]
    doc, draft, _ = campaigns.create_post(doc, cid, "quality-1")
    url = "https://meetup.com/shop/" if venue else "https://shop.test/order"
    doc, _, _ = campaigns.update_post(
        doc, cid, draft["id"], {"destination_url": url, "status": "posted"}
    )
    doc, later, _ = campaigns.create_post(doc, cid, "quality-2")
    if venue:
        later.update(destination_url=url, destination_source="previous_post")
    else:
        assert later["destination_url"] == url
    flags = [f for f in quality.campaign_flags("C1", doc) if f.field.endswith(".destination_url")]
    assert [f.severity for f in flags] == (["info", "hard"] if venue else ["info"])


def test_results_a_measured_zero_is_checked_and_an_unmeasured_count_is_invented() -> None:
    doc = fixture("art")
    typed = {"title": "Mug", "created_at": "2026-12-05T10:00:00Z", "status": "reported"}
    doc["outcomes"] = [
        {**typed, "measured": ["orders"], "orders": 0},
        {**typed, "measured": ["clicks"], "clicks": 3, "orders": 0},
        {**typed, "measured": ["clicks", "signups"], "clicks": 3},
        {**typed, "status": "unknown", "measured": []},
        {"title": "Mug", "reach": 140, "clicks": 0, "orders": 1, "revenue": 48.0},
    ]
    flags = {
        (f.field, f.text, f.reason, f.severity)
        for f in quality.check_document("C1", doc)
        if f.field.startswith("outcomes")
    }
    assert flags == {
        ("outcomes[1]", "orders", "Checked result", "info"),
        ("outcomes[2].orders", "orders", "Not a number the seller counted", "hard"),
        ("outcomes[3].signups", "signups", "Counted, but no number was saved", "unknown"),
        ("outcomes[4]", "I don't know", "Checked result", "info"),
        ("outcomes[5].clicks", "0", "Older result: this 0 may be a blank", "unknown"),
    }
