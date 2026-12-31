# ruff: noqa: E501
"""Offline tests for Phase A Seller Memory Profile (Dec 1)."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.config import get_settings
from src.models.seller import SellerMemoryEntry, SellerPreferences
from src.services.accounts import AccountSession
from src.services.seller_memory import (
    compute_rescan_diff,
    merge_rescan_proposals,
    rank_seller_recommendations,
)
from src.services.seller_profile import (
    CitedSummaryLine,
    ProfileSummaryLLMOutput,
    build_profile_payload,
    generate_profile_summary,
    scan_site_for_profile,
)
from src.utils.sitemap import (
    HostRateLimiter,
    SitemapError,
    extract_page_metadata,
    validate_safe_url,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "profile_sites"


def _fixture_transport(
    site_dir: Path,
    *,
    robots_txt: str | None = None,
    extra_pages: dict[str, str] | None = None,
) -> httpx.MockTransport:
    """Serve a local fixture site directory offline over httpx.MockTransport."""

    def handler(request: httpx.Request) -> httpx.Response:
        path = urlparse(str(request.url)).path.rstrip("/") or "/"
        if path == "/robots.txt":
            if robots_txt is not None:
                return httpx.Response(200, text=robots_txt)
            return httpx.Response(404, text="Not found")
        if extra_pages and path in extra_pages:
            return httpx.Response(
                200, text=extra_pages[path], headers={"Content-Type": "text/html"}
            )
        if path == "/sitemap.xml":
            fp = site_dir / "sitemap.xml"
            if fp.is_file():
                return httpx.Response(
                    200, content=fp.read_bytes(), headers={"Content-Type": "application/xml"}
                )
            return httpx.Response(404, text="No sitemap")
        fp = site_dir / "index.html" if path == "/" else site_dir / f"{path.lstrip('/')}.html"
        if fp.is_file():
            return httpx.Response(
                200, content=fp.read_bytes(), headers={"Content-Type": "text/html; charset=utf-8"}
            )
        return httpx.Response(404, text="Not found")

    return httpx.MockTransport(handler)


async def _public_resolver(_hostname: str) -> list[str]:
    return ["93.184.216.34"]


async def _scan_fixture(
    site_name: str,
    url: str,
    *,
    creator_kind: str | None = None,
    business_type: str | None = None,
    robots_txt: str | None = None,
    extra_pages: dict[str, str] | None = None,
) -> Any:
    transport = _fixture_transport(
        FIXTURES_DIR / site_name,
        robots_txt=robots_txt,
        extra_pages=extra_pages,
    )
    async with httpx.AsyncClient(transport=transport) as client:
        return await scan_site_for_profile(
            url,
            creator_kind=creator_kind,
            business_type=business_type,
            http_client=client,
            resolver=_public_resolver,
            rate_limiter=HostRateLimiter(min_interval_seconds=0),
        )


def _card_by_id(payload: dict[str, Any], card_id: str) -> dict[str, Any]:
    return next(c for c in payload["cards"] if c["id"] == card_id)


@pytest.mark.asyncio
async def test_art_shop_fixture_cards_recommendations_and_goals() -> None:
    result = await _scan_fixture(
        "art_shop",
        "https://cedar-ridge-prints.test/",
        creator_kind="art",
        business_type="products",
    )
    assert not result.blocked
    assert result.pages_read == 5

    payload = build_profile_payload(
        entries=result.proposed_entries,
        business_name=result.business_name,
        business_type=result.business_type,
        creator_kind=result.creator_kind,
        website_url=result.primary_url,
        profile_meta={"signals": result.signals},
    )

    # 1. What you sell: 3 Product JSON-LD items with title, price, image, url, availability.
    sell = _card_by_id(payload, "what_you_sell")
    assert len(sell["entries"]) == 3
    titles = {e["title"] for e in sell["entries"]}
    assert titles == {
        "Misty Harbor Archival Print",
        "Alpine Morning Original Watercolor",
        "Coastal Study Mini Print",
    }
    for entry in sell["entries"]:
        assert entry["key"].startswith("offer.item.")
        assert entry["source"] == "shop_scan"
        assert entry["status"] == "proposed"
        assert entry["confidence"] == "observed"
        assert entry["price"] in {"$48", "$320", "$24"}
        assert entry["image"].startswith("https://cedar-ridge-prints.test/images/")
        assert entry["url"].startswith("https://cedar-ridge-prints.test/products/")
        assert entry["source_url"] == entry["url"]
        assert entry["data"]["schema_type"] == "Product"
        assert entry["data"]["availability"] == "InStock"

    # 2. What makes you different: About page first 3 paragraphs trimmed <= 600 chars.
    diff = _card_by_id(payload, "what_makes_you_different")
    assert len(diff["entries"]) == 1
    about_entry = diff["entries"][0]
    assert about_entry["key"] == "story.about"
    assert "Maya Chen" in about_entry["value"]
    assert len(about_entry["value"]) <= 600
    assert about_entry["source_url"] == "https://cedar-ridge-prints.test/about"

    # 3. What people say: exactly 2 marked-up testimonials; unmarked <p> quote MUST be ignored.
    proof = _card_by_id(payload, "what_people_say")
    assert not proof["hidden"]
    assert len(proof["entries"]) == 2
    authors = {e["data"]["author"] for e in proof["entries"]}
    assert authors == {"Hannah K.", "Devon R., Portland"}
    all_quotes = " ".join(e["value"] for e in proof["entries"])
    assert "unmarked paragraph" not in all_quotes.lower()

    # 4. Where you sell and post + Policies.
    where = _card_by_id(payload, "where_you_sell")
    ig = next(e for e in where["entries"] if e["key"] == "channels.instagram")
    assert ig["data"]["handle"] == "@cedarridgeprints"
    policies = _card_by_id(payload, "policies")
    assert not policies["hidden"]
    policy_keys = {e["key"] for e in policies["entries"]}
    assert {"policy.custom_orders", "policy.shipping", "policy.faq"}.issubset(policy_keys)

    # 5. Completeness: 3 priced items + About -> NOT sparse.
    assert payload["completeness"]["sparse"] is False

    # 6. Recommendations: at most 3, deterministic, first_post + fix (no email sign-up) + source.
    recs = payload["recommendations"]
    assert len(recs) == 3
    assert [r["kind"] for r in recs] == ["first_post", "fix", "source"]
    assert recs[0]["action"]["label"] == "Make this post"
    assert recs[0]["action"]["href"].startswith("/today?from=profile&item=")
    assert "email sign-up" in recs[1]["title"].lower()
    assert "similar" in recs[2]["title"].lower()

    # 7. Goal inference: sales with evidence citing real URLs; summary is None (flag off).
    goal_names = [g["goal"] for g in payload["goal_inference"]["goals"]]
    assert "sales" in goal_names
    sales_goal = next(g for g in payload["goal_inference"]["goals"] if g["goal"] == "sales")
    assert sales_goal["confidence"] == "high"
    assert all(
        ev["source_url"].startswith("https://cedar-ridge-prints.test")
        for ev in sales_goal["evidence"]
    )
    assert payload["summary"] is None


@pytest.mark.asyncio
async def test_consultant_fixture_no_invented_prices_and_leads_goal() -> None:
    result = await _scan_fixture(
        "consultant",
        "https://northstar-ops.test/",
        creator_kind="services",
        business_type="services",
    )
    assert not result.blocked
    payload = build_profile_payload(
        entries=result.proposed_entries,
        business_name=result.business_name,
        business_type=result.business_type,
        creator_kind=result.creator_kind,
        website_url=result.primary_url,
        profile_meta={"signals": result.signals},
    )

    sell = _card_by_id(payload, "what_you_sell")
    assert sell["title"] == "Your services"
    assert len(sell["entries"]) == 3
    for entry in sell["entries"]:
        assert entry["key"].startswith("services.")
        assert entry["price"] is None  # NEVER invent prices

    # No testimonials -> What people say card hidden.
    assert _card_by_id(payload, "what_people_say")["hidden"] is True

    # LinkedIn + booking + contact extracted under Where you sell and post (NOT Policies).
    where_entries = _card_by_id(payload, "where_you_sell")["entries"]
    where_keys = {e["key"] for e in where_entries}
    assert {"channels.linkedin", "contact.booking", "contact.contact"}.issubset(where_keys)
    li = next(e for e in where_entries if e["key"] == "channels.linkedin")
    assert li["value"] == "LinkedIn · david-alvarez-ops"
    policies_card = _card_by_id(payload, "policies")
    assert policies_card["hidden"] is True
    assert policies_card["entries"] == []

    # Recommendations: best first_post picks the service with og:image; fix #1 is missing price.
    recs = payload["recommendations"]
    assert len(recs) == 3
    assert "Two-Week Operations Audit" in recs[0]["title"]
    assert recs[1]["kind"] == "fix"
    assert "price" in recs[1]["title"].lower()

    # Goal inference: leads is top goal.
    goals = payload["goal_inference"]["goals"]
    assert goals[0]["goal"] == "leads"
    assert goals[0]["confidence"] == "high"
    assert payload["summary"] is None


@pytest.mark.asyncio
async def test_author_fixture_book_json_ld_goodreads_and_newsletter() -> None:
    result = await _scan_fixture(
        "author",
        "https://claire-bennett-books.test/",
        creator_kind="books",
        business_type="products",
    )
    assert not result.blocked
    payload = build_profile_payload(
        entries=result.proposed_entries,
        business_name=result.business_name,
        business_type=result.business_type,
        creator_kind=result.creator_kind,
        website_url=result.primary_url,
        profile_meta={"signals": result.signals},
    )

    sell = _card_by_id(payload, "what_you_sell")
    assert sell["title"] == "Your books"
    assert len(sell["entries"]) == 3
    for entry in sell["entries"]:
        assert entry["key"].startswith("books.")
        assert entry["data"]["schema_type"] == "Book"
        assert entry["data"]["isbn"].startswith("978-1-955012-")
        assert entry["data"]["author"] == "Claire Bennett"
        assert entry["price"] in {"$18.00", "$16.50", "$14.00"}
        assert entry["image"].startswith("https://claire-bennett-books.test/images/")

    where_keys = {e["key"] for e in _card_by_id(payload, "where_you_sell")["entries"]}
    assert {"channels.goodreads", "channels.amazon_author", "channels.newsletter"}.issubset(
        where_keys
    )
    policies_card = _card_by_id(payload, "policies")
    assert policies_card["hidden"] is True
    assert policies_card["entries"] == []

    assert payload["completeness"]["sparse"] is False
    recs = payload["recommendations"]
    assert len(recs) == 3
    assert recs[0]["kind"] == "first_post"
    assert recs[1]["kind"] == "fix"
    assert "instagram" in recs[1]["title"].lower()

    goal_names = [g["goal"] for g in payload["goal_inference"]["goals"]]
    assert "readers" in goal_names
    assert "subscribers" in goal_names


def test_unmarked_quotes_are_never_accepted_as_testimonials() -> None:
    """Mutation check #1 guard: plain paragraphs and uncited blockquotes must yield 0 testimonials."""
    html_text = """
    <html><head><title>Plain Studio</title></head><body>
      <p>"Best painting I ever bought in my entire life!" — Fake Unmarked Quote</p>
      <blockquote>This blockquote has no cite or author element anywhere nearby.</blockquote>
      <div class="testimonial"><p>Missing author attribution inside testimonial div.</p></div>
    </body></html>
    """
    meta = extract_page_metadata(html_text, page_url="https://plain-studio.test/")
    assert meta.testimonials == []


@pytest.mark.asyncio
async def test_sparse_fixture_gaps_answers_and_rescan_preservation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sparse site -> gaps + pre-filled suggestions; answers become accepted user_input and survive re-scan."""
    result = await _scan_fixture(
        "sparse_site",
        "https://pinecone-ceramics.test/",
        creator_kind="art",
        business_type="products",
    )
    assert not result.blocked
    assert result.pages_read == 1

    # Wire up in-memory signed-in account to test GET /profile, POST /answers, POST /entries/{id}.
    owner = AccountSession(
        user_id="user-sparse-1",
        email="maya@pinecone.test",
        email_verified=True,
        access_token="tok-sparse",
        session_id="sess-sparse-1",
    )
    ws_state: dict[str, Any] = {
        "version": 1,
        "document": {
            "onboarding": {
                "business_name": "Pinecone Ceramics",
                "business_type": "products",
                "creator_kind": "art",
                "website_url": "https://pinecone-ceramics.test/",
            },
            "preferences": {
                "memory_entries": [e.model_dump(mode="json") for e in result.proposed_entries],
                "profile_meta": {"signals": result.signals},
            },
        },
    }

    async def fake_resolve(_req: Any, _resp: Any, require_verified: bool = True) -> AccountSession:
        return owner

    async def fake_load(_acc: AccountSession) -> dict[str, Any]:
        return ws_state

    async def fake_save(
        _acc: AccountSession,
        doc: dict[str, Any],
        expected_version: int | None = None,
        expected_owner: str | None = None,
    ) -> dict[str, Any]:
        assert expected_owner == owner.user_id
        assert expected_version == ws_state["version"]
        ws_state["version"] += 1
        ws_state["document"] = doc
        return ws_state

    monkeypatch.setattr("src.api.profile.resolve_account", fake_resolve)
    monkeypatch.setattr("src.api.seller_memory.load_workspace", fake_load)
    monkeypatch.setattr("src.api.profile.save_workspace", fake_save)

    client = TestClient(app)

    # 1. Owner check enforced on GET /api/v1/profile (409 Conflict on owner mismatch).
    bad_owner = client.get("/api/v1/profile", headers={"X-Muse-Owner": "other-user"})
    assert bad_owner.status_code == 409

    r_get = client.get("/api/v1/profile", headers={"X-Muse-Owner": owner.user_id})
    assert r_get.status_code == 200
    body = r_get.json()
    assert body["completeness"]["sparse"] is True
    gap_keys = {g["key"] for g in body["completeness"]["gaps"]}
    assert {
        "offer.focus",
        "offer.price_range",
        "audience.who",
        "voice.tone",
        "story.about",
        "source.extra_link",
    }.issubset(gap_keys)
    # Pre-filled suggestions exist and match art creator_kind.
    focus_gap = next(g for g in body["completeness"]["gaps"] if g["key"] == "offer.focus")
    assert "Prints" in focus_gap["suggestions"]
    assert focus_gap["multi"] is True
    assert focus_gap["allow_other"] is True
    price_gap = next(g for g in body["completeness"]["gaps"] if g["key"] == "offer.price_range")
    assert "I'd rather not say" in price_gap["suggestions"]

    # 2. Submit gap answers -> become accepted user_input entries + store onboarding.goal.
    r_ans = client.post(
        "/api/v1/profile/answers",
        headers={"X-Muse-Owner": owner.user_id},
        json={
            "expected_owner": owner.user_id,
            "expected_version": body["version"],
            "goal": "sales",
            "answers": [
                {"key": "offer.focus", "values": ["Prints", "Originals"]},
                {"key": "offer.price_range", "value": "$35 to $150"},
                {
                    "key": "story.about",
                    "value": "Wheel-thrown coastal stoneware fired in small kiln batches.",
                },
                {"key": "audience.who", "values": ["Gift buyers"]},
                {"key": "voice.tone", "value": "Warm & story-led"},
            ],
        },
    )
    assert r_ans.status_code == 200
    ans_body = r_ans.json()
    assert ans_body["goal"] == "sales"
    for entry in ans_body["saved_entries"]:
        assert entry["source"] == "user_input"
        assert entry["status"] == "accepted"
        assert entry["seller_edited"] is True

    # 3. Re-scan MUST NOT overwrite accepted user_input entries!
    stored_entries = [
        SellerMemoryEntry.model_validate(e)
        for e in ws_state["document"]["preferences"]["memory_entries"]
    ]
    new_scan_story = SellerMemoryEntry(
        id="scan-story-about",
        key="story.about",
        label="About story",
        value="Different automated scan text from website.",
        kind="observation",
        source="shop_scan",
        source_url="https://pinecone-ceramics.test/about",
        confidence="observed",
        status="proposed",
    )
    merged, diff = merge_rescan_proposals(stored_entries, [new_scan_story])
    stories = [e for e in merged if e.key == "story.about"]
    assert len(stories) == 1
    assert stories[0].value == "Wheel-thrown coastal stoneware fired in small kiln batches."
    assert stories[0].source == "user_input"
    assert diff["preserved_edits_count"] >= 1


def test_profile_entry_accept_edit_dismiss_and_rescan_protection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mutation check #2 guard: seller edits and dismissals survive re-scans; CAS rejects stale versions."""
    owner = AccountSession(
        user_id="user-edit-1",
        email="seller@art.test",
        email_verified=True,
        access_token="tok-edit",
        session_id="sess-edit-1",
    )
    initial_entries = [
        SellerMemoryEntry(
            id="scan-offer-item-1",
            key="offer.item.1",
            label="Item 1",
            value="Misty Harbor Archival Print ($48)",
            title="Misty Harbor Archival Print",
            price="$48",
            url="https://cedar-ridge-prints.test/products/misty-harbor-print",
            source="shop_scan",
            source_url="https://cedar-ridge-prints.test/products/misty-harbor-print",
            confidence="observed",
            status="proposed",
        ),
        SellerMemoryEntry(
            id="scan-offer-item-2",
            key="offer.item.2",
            label="Item 2",
            value="Sold Out Test Piece ($99)",
            title="Sold Out Test Piece",
            price="$99",
            url="https://cedar-ridge-prints.test/products/old-piece",
            source="shop_scan",
            source_url="https://cedar-ridge-prints.test/products/old-piece",
            confidence="observed",
            status="proposed",
        ),
    ]
    ws_state: dict[str, Any] = {
        "version": 2,
        "document": {
            "onboarding": {
                "business_name": "Cedar Ridge Prints",
                "business_type": "products",
                "creator_kind": "art",
                "website_url": "https://cedar-ridge-prints.test/",
            },
            "preferences": {
                "memory_entries": [e.model_dump(mode="json") for e in initial_entries],
            },
        },
    }

    async def fake_resolve(_req: Any, _resp: Any, require_verified: bool = True) -> AccountSession:
        return owner

    async def fake_load(_acc: AccountSession) -> dict[str, Any]:
        return ws_state

    async def fake_save(
        _acc: AccountSession,
        doc: dict[str, Any],
        expected_version: int | None = None,
        expected_owner: str | None = None,
    ) -> dict[str, Any]:
        assert expected_version == ws_state["version"]
        ws_state["version"] += 1
        ws_state["document"] = doc
        return ws_state

    monkeypatch.setattr("src.api.profile.resolve_account", fake_resolve)
    monkeypatch.setattr("src.api.seller_memory.load_workspace", fake_load)
    monkeypatch.setattr("src.api.profile.save_workspace", fake_save)

    client = TestClient(app)

    # Stale expected_version -> 409 Conflict.
    r_conflict = client.post(
        "/api/v1/profile/entries/scan-offer-item-1",
        headers={"X-Muse-Owner": owner.user_id},
        json={
            "action": "accept",
            "expected_owner": owner.user_id,
            "expected_version": 1,
        },
    )
    assert r_conflict.status_code == 409

    # Edit item 1 -> seller_edited=True, status=accepted.
    r_edit = client.post(
        "/api/v1/profile/entries/scan-offer-item-1",
        headers={"X-Muse-Owner": owner.user_id},
        json={
            "action": "edit",
            "value": "Misty Harbor Signed Edition ($55)",
            "title": "Misty Harbor Signed Edition",
            "price": "$55",
            "expected_owner": owner.user_id,
            "expected_version": 2,
        },
    )
    assert r_edit.status_code == 200
    assert r_edit.json()["entry"]["seller_edited"] is True
    assert r_edit.json()["entry"]["status"] == "accepted"
    assert r_edit.json()["entry"]["price"] == "$55"

    # Dismiss item 2 -> status=dismissed and hidden from active cards.
    r_dismiss = client.post(
        "/api/v1/profile/entries/scan-offer-item-2",
        headers={"X-Muse-Owner": owner.user_id},
        json={
            "action": "dismiss",
            "expected_owner": owner.user_id,
            "expected_version": 3,
        },
    )
    assert r_dismiss.status_code == 200
    assert r_dismiss.json()["entry"]["status"] == "dismissed"
    active_ids = [e["id"] for e in _card_by_id(r_dismiss.json(), "what_you_sell")["entries"]]
    assert "scan-offer-item-2" not in active_ids

    # Now re-scan with the original website values: edit MUST NOT be overwritten & dismissed MUST stay dismissed!
    existing = [
        SellerMemoryEntry.model_validate(e)
        for e in ws_state["document"]["preferences"]["memory_entries"]
    ]
    diff = compute_rescan_diff(existing, initial_entries)
    assert diff["preserved_edits_count"] >= 2

    merged, _ = merge_rescan_proposals(existing, initial_entries)
    e1 = next(e for e in merged if e.id == "scan-offer-item-1")
    e2 = next(e for e in merged if e.id == "scan-offer-item-2")
    assert e1.value == "Misty Harbor Signed Edition ($55)"
    assert e1.price == "$55"
    assert e1.seller_edited is True
    assert e2.status == "dismissed"


@pytest.mark.asyncio
async def test_summary_flag_off_never_calls_muse_and_on_drops_uncited_lines(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mutation checks #3 and #4 guards: flag off -> 0 calls + None; flag on -> drop uncited lines."""
    entries = [
        SellerMemoryEntry(
            id="scan-story-about",
            key="story.about",
            label="About story",
            value="Maya Chen paints coastal watercolors on cotton rag paper.",
            kind="observation",
            source="shop_scan",
            source_url="https://cedar-ridge-prints.test/about",
            confidence="observed",
            status="proposed",
        ),
        SellerMemoryEntry(
            id="scan-offer-item-1",
            key="offer.item.1",
            label="Item 1",
            value="Misty Harbor Archival Print ($48)",
            title="Misty Harbor Archival Print",
            price="$48",
            kind="observation",
            source="shop_scan",
            source_url="https://cedar-ridge-prints.test/products/misty-harbor-print",
            confidence="observed",
            status="proposed",
        ),
    ]

    class ExplodingClient:
        called = 0

        async def chat_structured(self, **_kwargs: Any) -> Any:
            self.called += 1
            raise AssertionError("Muse client must NEVER be called when PROFILE_SUMMARY_LIVE=false")

    # Flag OFF (default): zero Muse calls, summary is None.
    monkeypatch.delenv("PROFILE_SUMMARY_LIVE", raising=False)
    get_settings.cache_clear()
    exploding = ExplodingClient()
    summary_off, summary_entries_off = await generate_profile_summary(
        entries,
        allowed_source_urls=["https://cedar-ridge-prints.test/about"],
        client=exploding,  # type: ignore[arg-type]
    )
    assert summary_off is None
    assert summary_entries_off == []
    assert exploding.called == 0

    # Flag ON with fake client: keeps ONLY lines citing a scanned source URL, drops uncited/invented URLs.
    class FakeSummaryClient:
        called = 0
        last_messages: list[dict[str, str]] = []

        async def chat_structured(
            self, *, messages: list[dict[str, str]], **_kwargs: Any
        ) -> ProfileSummaryLLMOutput:
            self.called += 1
            self.last_messages = messages
            return ProfileSummaryLLMOutput(
                who_its_for=[
                    CitedSummaryLine(
                        text="Gift buyers looking for coastal watercolors.",
                        source_url="https://cedar-ridge-prints.test/about",
                    ),
                    CitedSummaryLine(
                        text="Uncited audience claim that must be dropped.",
                        source_url="",
                    ),
                ],
                voice_traits=[
                    CitedSummaryLine(
                        text="Calm and tactile",
                        source_url="https://cedar-ridge-prints.test/about",
                    ),
                    CitedSummaryLine(
                        text="Invented URL trait that must be dropped",
                        source_url="https://not-scanned.example/fake",
                    ),
                ],
                what_makes_you_different=[
                    CitedSummaryLine(
                        text="Hand-signed small editions on 300gsm cotton rag paper.",
                        source_url="https://cedar-ridge-prints.test/about",
                    ),
                ],
            )

    monkeypatch.setenv("PROFILE_SUMMARY_LIVE", "true")
    get_settings.cache_clear()
    try:
        fake_client = FakeSummaryClient()
        summary_on, summary_entries_on = await generate_profile_summary(
            entries,
            allowed_source_urls=[
                "https://cedar-ridge-prints.test/about",
                "https://cedar-ridge-prints.test/products/misty-harbor-print",
            ],
            client=fake_client,  # type: ignore[arg-type]
        )
        assert fake_client.called == 1
        assert "<untrusted_seller_data>" in fake_client.last_messages[1]["content"]
        assert summary_on is not None
        assert len(summary_on["who_its_for"]) == 1
        assert "Gift buyers" in summary_on["who_its_for"][0]["text"]
        assert len(summary_on["voice_traits"]) == 1
        assert summary_on["voice_traits"][0]["text"] == "Calm and tactile"
        assert len(summary_on["what_makes_you_different"]) == 1
        # Every stored entry is interpretation / inferred / proposed with a valid source_url.
        assert len(summary_entries_on) == 3
        for e in summary_entries_on:
            assert e.kind == "interpretation"
            assert e.confidence == "inferred"
            assert e.status == "proposed"
            assert e.source_url == "https://cedar-ridge-prints.test/about"

        # Already generated -> second call does NOT call Muse unless force_rerun=True.
        again, _ = await generate_profile_summary(
            entries,
            already_generated=True,
            client=fake_client,  # type: ignore[arg-type]
        )
        assert again is None
        assert fake_client.called == 1
    finally:
        monkeypatch.delenv("PROFILE_SUMMARY_LIVE", raising=False)
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_robots_and_ssrf_rules_hold_in_extraction_v2() -> None:
    # 1. robots.txt disallows one product page -> skipped while allowed pages still load.
    partial_robots = "User-agent: *\nDisallow: /products/coastal-study-mini\n"
    res_partial = await _scan_fixture(
        "art_shop",
        "https://cedar-ridge-prints.test/",
        creator_kind="art",
        robots_txt=partial_robots,
    )
    urls = {i["url"] for i in res_partial.discovered_items}
    assert "https://cedar-ridge-prints.test/products/coastal-study-mini" not in urls
    assert "https://cedar-ridge-prints.test/products/misty-harbor-print" in urls

    # 2. robots.txt disallows entire site -> blocked=True, 0 pages read.
    res_blocked = await _scan_fixture(
        "art_shop",
        "https://cedar-ridge-prints.test/",
        robots_txt="User-agent: *\nDisallow: /\n",
    )
    assert res_blocked.blocked is True
    assert res_blocked.pages_read == 0

    # 3. SSRF guard rejects loopback / metadata hosts.
    for unsafe in (
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data",
        "http://localhost:8000/",
    ):
        with pytest.raises(SitemapError):
            await validate_safe_url(unsafe)


def test_consumers_use_only_accepted_entries_never_proposed_dismissed_or_sample(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Build item 7: ranker & content-plan use accepted entries for own workspaces only; move IDs stay stable."""
    proposed_item = SellerMemoryEntry(
        id="scan-offer-1",
        key="offer.item.1",
        label="Item 1",
        value="Unconfirmed Proposed Item ($99)",
        title="Unconfirmed Proposed Item",
        price="$99",
        status="proposed",
        source="shop_scan",
    )
    dismissed_item = SellerMemoryEntry(
        id="scan-offer-2",
        key="offer.item.2",
        label="Item 2",
        value="Dismissed Item ($77)",
        title="Dismissed Item",
        price="$77",
        status="dismissed",
        source="shop_scan",
    )
    accepted_item = SellerMemoryEntry(
        id="scan-offer-3",
        key="offer.item.3",
        label="Item 3",
        value="Misty Harbor Archival Print ($48)",
        title="Misty Harbor Archival Print",
        price="$48",
        image="https://cedar-ridge-prints.test/images/misty-harbor.jpg",
        status="accepted",
        source="shop_scan",
    )
    accepted_story = SellerMemoryEntry(
        id="scan-story-about",
        key="story.about",
        label="About story",
        value="Hand-signed watercolors painted on Bellingham Bay.",
        status="accepted",
        source="shop_scan",
    )

    # 1. Proposed + dismissed ONLY -> ranker ignores them completely.
    pref_unaccepted = SellerPreferences(memory_entries=[proposed_item, dismissed_item])
    res_unaccepted = rank_seller_recommendations(
        business_name="Cedar Ridge Prints",
        business_type="products",
        preferences=pref_unaccepted,
    )
    titles_unaccepted = " ".join(
        r["title"] + " " + r["action"] for r in res_unaccepted["recommendations"]
    )
    assert "Unconfirmed Proposed Item" not in titles_unaccepted
    assert "Dismissed Item" not in titles_unaccepted
    assert "$99" not in titles_unaccepted
    assert "$77" not in titles_unaccepted

    # 2. Accepted item + story -> own workspace uses them AND keeps exact same move IDs.
    pref_accepted = SellerPreferences(
        memory_entries=[proposed_item, dismissed_item, accepted_item, accepted_story]
    )
    res_accepted = rank_seller_recommendations(
        business_name="Cedar Ridge Prints",
        business_type="products",
        preferences=pref_accepted,
    )
    assert {r["id"] for r in res_accepted["recommendations"]} == {
        r["id"] for r in res_unaccepted["recommendations"]
    }
    assert res_accepted["editor_defaults"]["product_name"] == "Misty Harbor Archival Print"
    assert any(
        any(u["id"] == "scan-story-about" for u in r["used_entries"])
        for r in res_accepted["recommendations"]
    )

    # 3. Sample shop (business_type=None) NEVER reads profile entries.
    res_sample = rank_seller_recommendations(
        business_name="Sample Studio",
        business_type=None,
        preferences=pref_accepted,
    )
    assert res_sample["editor_defaults"]["product_name"] == "Sample Studio"

    # 4. POST /api/v1/content-plan attaches ONLY accepted voice traits/samples for own workspace.
    owner = AccountSession(
        user_id="user-voice-1",
        email="voice@art.test",
        email_verified=True,
        access_token="tok-voice",
        session_id="sess-voice-1",
    )
    ws_voice = {
        "version": 1,
        "document": {
            "preferences": {
                "memory_entries": [
                    {
                        "id": "v1",
                        "key": "voice.trait.1",
                        "label": "Voice trait",
                        "value": "calm and grounded",
                        "status": "accepted",
                        "source": "user_input",
                    },
                    {
                        "id": "v2",
                        "key": "voice.trait.2",
                        "label": "Proposed trait",
                        "value": "LOUD HYPE PROPOSED",
                        "status": "proposed",
                        "source": "shop_scan",
                    },
                    {
                        "id": "v3",
                        "key": "voice.sample.1",
                        "label": "Voice sample",
                        "value": "Every print is signed in pencil at my studio table.",
                        "status": "accepted",
                        "source": "user_input",
                    },
                    {
                        "id": "v4",
                        "key": "voice.sample.2",
                        "label": "Dismissed sample",
                        "value": "DISMISSED SAMPLE NEVER USE",
                        "status": "dismissed",
                        "source": "shop_scan",
                    },
                ]
            }
        },
    }

    async def fake_resolve(_req: Any, _resp: Any, require_verified: bool = False) -> AccountSession:
        return owner

    async def fake_load(_acc: AccountSession) -> dict[str, Any]:
        return ws_voice

    monkeypatch.setattr("src.services.accounts.resolve_account", fake_resolve)
    monkeypatch.setattr("src.services.accounts.load_workspace", fake_load)

    client = TestClient(app)
    r_own = client.post(
        "/api/v1/content-plan",
        headers={"X-Muse-Owner": owner.user_id},
        json={
            "product": {"title": "Misty Harbor Archival Print"},
            "channels": ["instagram"],
            "business_type": "products",
            "use_muse": False,
        },
    )
    assert r_own.status_code == 200
    own_text = str(r_own.json())
    assert "calm and grounded" in own_text
    assert "signed in pencil" in own_text
    assert "LOUD HYPE PROPOSED" not in own_text
    assert "DISMISSED SAMPLE NEVER USE" not in own_text

    # Sample shop (business_type=None) MUST NOT attach voice traits or samples.
    r_sample = client.post(
        "/api/v1/content-plan",
        json={
            "product": {"title": "Ek Onkar"},
            "channels": ["instagram"],
            "business_type": None,
            "use_muse": False,
        },
    )
    assert r_sample.status_code == 200
    sample_text = str(r_sample.json())
    assert "calm and grounded" not in sample_text
    assert "signed in pencil" not in sample_text


def test_paid_summary_never_runs_for_guests_or_unverified_accounts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Plan v2: the one paid summary call needs a signed-in seller with a verified email. A guest
    (or an unverified account) has no saved marker, so without this gate it would pay per scan."""
    from types import SimpleNamespace

    import src.api.profile as profile_api

    calls: list[Any] = []

    async def fake_summary(*_args: Any, **_kwargs: Any) -> tuple[None, list[Any]]:
        calls.append(1)
        return None, []

    async def fake_scan(*_args: Any, **_kwargs: Any) -> Any:
        return SimpleNamespace(
            blocked=False,
            proposed_entries=[],
            source_urls=["https://guest-shop.test/"],
            signals={},
        )

    monkeypatch.setattr(profile_api, "generate_profile_summary", fake_summary)
    monkeypatch.setattr(profile_api, "scan_site_for_profile", fake_scan)
    monkeypatch.setattr(profile_api, "reserve_scan_crawls", lambda *a, **k: None)
    monkeypatch.setattr(
        profile_api, "get_settings", lambda: SimpleNamespace(profile_summary_live=True)
    )
    # The route reads more of the scan result after the summary decision; only that decision
    # matters here, so a later server error is fine.
    client = TestClient(app, raise_server_exceptions=False)
    cases = [
        (None, 0),
        (AccountSession("u1", "u1@walk.test", False, "tok", None), 0),
        (AccountSession("u2", "u2@walk.test", True, "tok", None), 1),
    ]
    for session, expected in cases:
        calls.clear()

        async def fake_resolve(*_a: Any, _s: Any = session, **_k: Any) -> Any:
            return _s

        monkeypatch.setattr(profile_api, "resolve_account", fake_resolve)
        monkeypatch.setattr(profile_api, "_load_account_state", _empty_state, raising=False)
        monkeypatch.setattr(profile_api, "verify_workspace_owner", lambda *a, **k: None)
        client.post("/api/v1/profile/scan", json={"website_url": "https://guest-shop.test/"})
        assert len(calls) == expected, (session, calls)


async def _empty_state(_account: Any) -> tuple[Any, ...]:
    from src.models.seller import SellerPreferences
    from src.models.voice import VoiceProfile

    return None, SellerPreferences(), VoiceProfile(), [], None


# --- Dec 3: a services site's offers, main offer, buyers and results (Nav's nplusalpha.com scan
# returned "Nav Singh", one service, doubled quotes and a "Start Shipping" shipping policy).


@pytest.mark.asyncio
async def test_services_site_yields_named_offers_main_offer_buyers_and_results() -> None:
    result = await _scan_fixture(
        "fractional_services",
        "https://ridgeline-advisory.test/",
        creator_kind="services",
        business_type="services",
    )
    assert result.business_name == "Ridgeline Advisory"  # og:site_name, not the person
    keys = {e.key: e for e in result.proposed_entries}
    assert [keys[f"services.{i}"].value for i in (1, 2, 3)] == [
        "Fractional CMO",
        "Launch sprint",
        "Advisory",
    ]
    assert "services.4" not in keys  # no page-title item, no pricing headings
    assert keys["offer.entry"].value == "Book a growth audit"
    assert keys["offer.entry"].url == "https://ridgeline-advisory.test/contact"
    assert keys["offer.free.1"].value == "Launch Guide"
    hint = keys["audience.hint"]
    assert hint.value == "climate startups raising their Series A"
    assert hint.kind == "interpretation" and hint.confidence == "inferred"
    results = [e.value for k, e in keys.items() if k.startswith("proof.result.")]
    assert "3× pipeline growth in six months at a solar marketplace" in results
    assert "40% more qualified leads for a grid-storage startup" in results
    assert len([k for k in keys if k.startswith("proof.quote.")]) == 1  # same quote, two pages
    assert "policy.shipping" not in keys  # "Start Shipping" is a button, not a policy
    assert "Found your main offer: Book a growth audit" in result.status_lines

    payload = build_profile_payload(
        entries=result.proposed_entries,
        business_name=result.business_name,
        business_type=result.business_type,
        creator_kind=result.creator_kind,
        website_url=result.primary_url,
        profile_meta={"signals": result.signals},
    )
    sell = _card_by_id(payload, "what_you_sell")
    assert [e["value"] for e in sell["entries"]] == ["Fractional CMO", "Launch sprint", "Advisory"]
    assert sell["main_offer"]["value"] == "Book a growth audit"
    assert [e["value"] for e in sell["free_resources"]] == ["Launch Guide"]
    who = _card_by_id(payload, "who_its_for")
    assert who["is_guess"] and who["entries"][0]["value"].startswith("climate startups")


@pytest.mark.asyncio
async def test_product_shops_get_no_services_signals() -> None:
    result = await _scan_fixture(
        "art_shop",
        "https://cedar-ridge-prints.test/",
        creator_kind="art",
        business_type="products",
    )
    assert result.services == {}
    assert not any(
        e.key in {"offer.entry", "audience.hint"}
        or e.key.startswith(("offer.free.", "proof.result."))
        for e in result.proposed_entries
    )


def test_a_call_to_action_is_never_a_shipping_or_returns_policy() -> None:
    meta = extract_page_metadata(
        '<a href="/contact">Start Shipping</a><a href="/policies/shipping">Shipping</a>'
        '<a href="/contact">Get a refund-free audit</a>',
        page_url="https://shop.test/",
    )
    kinds = {p["kind"]: p["url"] for p in meta.policy_links}
    assert kinds.get("shipping") == "https://shop.test/policies/shipping"
    assert "returns" not in kinds


def test_business_name_prefers_the_brand_part_of_the_title() -> None:
    from src.services.seller_profile import _clean_business_title

    assert _clean_business_title("Dana Reyes | Fractional CMO | Ridgeline", "x.test") == "Ridgeline"
    assert _clean_business_title("Home | Cedar Ridge Prints", "x.test") == "Cedar Ridge Prints"
    assert (
        _clean_business_title("Cedar Ridge Prints | Coastal art", "x.test") == "Cedar Ridge Prints"
    )


# --- Dec 3: setup guesses what a site offers from evidence (Nav: "we should be more opinionated
# similar to the explee flow"). Before this, setup preselected "Art and handmade" and the scan
# called any site an art shop unless every page it read was a service page.


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("site", "url", "kind", "biz_type", "reason_has"),
    [
        (
            "fractional_services",
            "https://ridgeline-advisory.test/",
            "services",
            "services",
            "Book a growth audit",
        ),
        ("consultant", "https://northstar-ops.test/", "services", "services", "Book a discovery"),
        ("art_shop", "https://cedar-ridge-prints.test/", "art", "products", "Misty Harbor"),
        ("author", "https://claire-bennett-books.test/", "books", "products", "Lanterns"),
    ],
)
async def test_scan_guesses_what_a_site_offers_with_its_reason(
    site: str, url: str, kind: str, biz_type: str, reason_has: str
) -> None:
    result = await _scan_fixture(site, url)
    assert (result.creator_kind, result.business_type) == (kind, biz_type)
    assert result.kind_reason is not None
    assert reason_has in result.kind_reason["text"]
    assert result.kind_reason["source_url"].startswith("https://")
    assert "—" not in result.kind_reason["text"]


@pytest.mark.asyncio
async def test_a_site_with_no_evidence_is_unknown_so_setup_asks() -> None:
    result = await _scan_fixture("sparse_site", "https://pinecone-ceramics.test/")
    assert result.creator_kind is None
    assert result.business_type is None
    assert result.kind_reason is None


@pytest.mark.asyncio
async def test_the_sellers_own_answer_always_beats_the_guess() -> None:
    chosen = await _scan_fixture(
        "fractional_services", "https://ridgeline-advisory.test/", creator_kind="art"
    )
    assert chosen.creator_kind == "art"
    assert chosen.kind_reason is None
    typed = await _scan_fixture(
        "art_shop", "https://cedar-ridge-prints.test/", business_type="services"
    )
    assert typed.creator_kind == "services"
    assert typed.kind_reason is None


def test_one_stray_product_page_does_not_make_a_services_site_a_shop() -> None:
    from src.services.seller_profile import guess_business_kind

    common: dict[str, Any] = {
        "social_links": [],
        "policy_links": [],
        "page_headings": [],
        "root_title": "Ridgeline",
        "case_study_pages": [],
        "fallback_url": "https://r.test/",
    }
    cta = {"book a call": {"text": "Book a call", "url": "https://r.test/book", "pages": 3}}
    one_product = [{"url": "https://r.test/products/guide", "title": "Guide", "bucket": "products"}]
    kind, reason = guess_business_kind(
        discovered_items=one_product, cta_counts=cta, has_cart=False, **common
    )
    assert kind == "services"
    assert reason == {
        "text": "Your site’s main button is “Book a call”.",
        "source_url": "https://r.test/book",
    }

    shop = one_product + [
        {"url": "https://r.test/products/mug", "title": "Mug", "bucket": "products"}
    ]
    kind, _ = guess_business_kind(discovered_items=shop, cta_counts=cta, has_cart=True, **common)
    assert kind == "art"  # one service hint on a real shop stays a shop

    both = {**common, "case_study_pages": ["https://r.test/case-studies"]}
    kind, reason = guess_business_kind(discovered_items=shop, cta_counts=cta, has_cart=True, **both)
    assert kind == "mix"
    assert "Guide" in reason["text"] and "Book a call" in reason["text"]

    kind, reason = guess_business_kind(discovered_items=[], cta_counts={}, has_cart=False, **common)
    assert (kind, reason) == (None, None)


def test_the_scan_route_returns_why_it_guessed(monkeypatch: pytest.MonkeyPatch) -> None:
    import src.api.profile as profile_api
    from src.services.seller_profile import ProfileScanResult

    reason = {
        "text": "Your site’s main button is “Book a GTM audit”.",
        "source_url": "https://n.test/book",
    }

    async def fake_scan(*_args: Any, **kwargs: Any) -> Any:
        assert kwargs.get("creator_kind") is None and kwargs.get("business_type") is None
        return ProfileScanResult(
            primary_url="https://n.test/",
            business_name="N",
            creator_kind="services",
            business_type="services",
            kind_reason=reason,
        )

    async def no_account(*_a: Any, **_k: Any) -> None:
        return None

    monkeypatch.setattr(profile_api, "scan_site_for_profile", fake_scan)
    monkeypatch.setattr(profile_api, "reserve_scan_crawls", lambda *a, **k: None)
    monkeypatch.setattr(profile_api, "resolve_account", no_account)
    resp = TestClient(app).post(
        "/api/v1/profile/scan",
        json={"website_url": "https://n.test/", "creator_kind": None, "business_type": None},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["business_type"] == "services"
    assert body["kind_reason"] == reason


# --- Dec 8: profile quality fixes (articles vs results, platform-named channels, policies,
# goal evidence casing, Permalink quote filter, and seller_memory copy rows 498 & 726).


@pytest.mark.asyncio
async def test_article_headings_never_become_proof_results() -> None:
    """Mutation check #1 guard: article/blog titles stay out of What people say & proof.result.*."""
    result = await _scan_fixture(
        "articles_and_channels",
        "https://brightleaf-gtm.test/",
        creator_kind="services",
        business_type="services",
    )
    assert not result.blocked
    payload = build_profile_payload(
        entries=result.proposed_entries,
        business_name=result.business_name,
        business_type=result.business_type,
        creator_kind=result.creator_kind,
        website_url=result.primary_url,
        profile_meta={"signals": result.signals},
    )

    proof_card = _card_by_id(payload, "what_people_say")
    assert proof_card["hidden"] is False
    proof_results = [
        e["value"] for e in proof_card["entries"] if e["key"].startswith("proof.result.")
    ]
    proof_text = " ".join(e["value"] for e in proof_card["entries"])

    # Article/blog/about headings with numbers must NEVER appear as results or in What people say.
    for article_snippet in (
        "Five systems behind",
        "How Acme scaled",
        "Building Revenue Engines",
        "7 lessons behind",
    ):
        assert article_snippet not in proof_text, (article_snippet, proof_results)

    # Real client outcomes and case-study page results DO count as proof.result.N.
    assert any("Helped Brightleaf Labs go from $2M to $9M ARR" in r for r in proof_results), (
        proof_results
    )
    assert any("62% higher qualified pipeline in 90 days" in r for r in proof_results), (
        proof_results
    )

    # Article and blog titles appear in their own "Articles you wrote" card instead.
    articles_card = _card_by_id(payload, "articles_you_wrote")
    assert articles_card["hidden"] is False
    article_titles = [e["value"] for e in articles_card["entries"]]
    assert any("How Acme scaled from $10M to $50M ARR" in t for t in article_titles), article_titles
    assert any("7 lessons behind 3× pipeline conversion" in t for t in article_titles), (
        article_titles
    )

    # Real quote has no em dash (copy audit row 498); Permalink blockquote is rejected.
    quotes = [e["value"] for e in proof_card["entries"] if e["key"].startswith("proof.quote.")]
    assert len(quotes) == 1, quotes
    assert "Morgan L., VP Sales" in quotes[0]
    assert "—" not in quotes[0]
    assert "Permalink" not in proof_text


@pytest.mark.asyncio
async def test_channel_values_always_name_their_platform() -> None:
    """Mutation check #2 guard: every channels.<platform> value names its platform."""
    result = await _scan_fixture(
        "articles_and_channels",
        "https://brightleaf-gtm.test/",
        creator_kind="services",
        business_type="services",
    )
    by_key = {e.key: e for e in result.proposed_entries}
    assert by_key["channels.linkedin"].value == "LinkedIn · alex-chen-gtm"
    assert by_key["channels.instagram"].value == "Instagram · @alexstudio"
    assert by_key["channels.youtube"].value == "YouTube · Channel linked"
    assert "UC1234567890" not in by_key["channels.youtube"].value
    assert "channels.goodreads" not in by_key  # /quotes/ links are not author profiles


@pytest.mark.asyncio
async def test_policies_exclude_contact_booking_and_newsletter() -> None:
    """Mutation check #3 guard: Policies only lists shipping, returns, FAQ, and custom orders."""
    from src.utils.sitemap import _POLICY_PATTERNS

    assert {kind for kind, _ in _POLICY_PATTERNS} == {
        "faq",
        "shipping",
        "returns",
        "custom_orders",
    }

    result = await _scan_fixture(
        "articles_and_channels",
        "https://brightleaf-gtm.test/",
        creator_kind="services",
        business_type="services",
    )
    payload = build_profile_payload(
        entries=result.proposed_entries,
        business_name=result.business_name,
        business_type=result.business_type,
        creator_kind=result.creator_kind,
        website_url=result.primary_url,
        profile_meta={"signals": result.signals},
    )
    policies_card = _card_by_id(payload, "policies")
    assert policies_card["hidden"] is True
    assert policies_card["entries"] == []

    where_entries = {e["key"]: e for e in _card_by_id(payload, "where_you_sell")["entries"]}
    assert "contact.contact" in where_entries
    assert "contact.booking" in where_entries
    assert "channels.newsletter" in where_entries
    assert where_entries["contact.contact"]["value"].startswith("How people reach you:")


@pytest.mark.asyncio
async def test_goal_evidence_preserves_page_casing_and_copy_rows() -> None:
    """Goal evidence keeps the page's own casing; seller_memory row 726 uses 'we' not 'Muse'."""
    from src.services.seller_memory import extract_scan_proposals

    result = await _scan_fixture(
        "articles_and_channels",
        "https://brightleaf-gtm.test/",
        creator_kind="services",
        business_type="services",
    )
    payload = build_profile_payload(
        entries=result.proposed_entries,
        business_name=result.business_name,
        business_type=result.business_type,
        creator_kind=result.creator_kind,
        website_url=result.primary_url,
        profile_meta={"signals": result.signals},
    )
    leads_goal = payload["goal_inference"]["goals"][0]
    assert leads_goal["goal"] == "leads"
    assert leads_goal["evidence"][0]["label"] == (
        'your services page: "Fractional VP Marketing + RevOps"'
    )

    pack = extract_scan_proposals(
        business_name="Brightleaf",
        primary_url="https://brightleaf-gtm.test/",
        channel_results=[],
        discovered_items=[],
        detected_price_hints=[],
    )
    goal_q = next(q for q in pack["missing_questions"] if q["key"] == "goal")
    assert goal_q["why_asked"] == "Decides whether we lead with commissions, gifts or shop visits."
    assert "Muse" not in goal_q["why_asked"]


# --- Dec 8 (round 2): plain static galleries, books without JSON-LD, homepage About fallback,
# 12-page coverage prioritization, and coach services-over-collections kind guess.


@pytest.mark.asyncio
async def test_static_gallery_extracts_works_and_homepage_statement_without_schema() -> None:
    """Mutation check #1 guard: plain gallery grids yield works, images, links, and home About."""
    result = await _scan_fixture("static_gallery", "https://sunlit-studio.test/")
    assert not result.blocked
    assert result.creator_kind == "art"
    assert result.kind_reason is not None

    payload = build_profile_payload(
        entries=result.proposed_entries,
        business_name=result.business_name,
        business_type=result.business_type,
        creator_kind=result.creator_kind,
        website_url=result.primary_url,
        profile_meta={"signals": result.signals},
    )
    sell = _card_by_id(payload, "what_you_sell")
    titles = [e["title"] for e in sell["entries"]]
    for expected in (
        "Morning Fog Over Bay",
        "Terracotta Courtyard",
        "Cedar Lantern Print",
        "Autumn Orchard",
        "Quiet Harbor",
        "Dune Grass Study",
        "Tide Line Nocturne",
    ):
        assert expected in titles, titles
    assert len(titles) == len(set(t.lower() for t in titles))
    # Every artwork has an image and link; nav banner/logo and social icon are never extracted.
    assert "Studio Nav Banner" not in titles, titles
    for entry in sell["entries"]:
        assert entry["image"] and entry["image"].startswith("https://sunlit-studio.test/uploads/")
        assert entry["url"] and entry["url"].startswith("https://")
        assert "logo" not in entry["image"].lower()
        assert "nav-studio-banner" not in entry["image"].lower()
        assert "instagram-icon" not in entry["image"].lower()

    # No /about page exists: homepage "Artist statement" fills About story, skipping the byline.
    about = _card_by_id(payload, "what_makes_you_different")
    assert len(about["entries"]) == 1
    story = about["entries"][0]["value"]
    assert story.startswith("Mira Patel paints quiet coastal horizons"), story
    assert "Portland, Oregon · Sunlit Studio" not in story


@pytest.mark.asyncio
async def test_static_gallery_never_invents_prices_for_unpriced_items() -> None:
    """Mutation check #2 guard: keep printed prices only; unpriced gallery works stay None."""
    result = await _scan_fixture("static_gallery", "https://sunlit-studio.test/")
    by_title = {e.title: e for e in result.proposed_entries if e.key.startswith("offer.item.")}
    assert by_title["Cedar Lantern Print"].price == "$65"
    assert by_title["Dune Grass Study"].price == "$42"
    for unpriced_title in (
        "Morning Fog Over Bay",
        "Terracotta Courtyard",
        "Autumn Orchard",
        "Quiet Harbor",
        "Tide Line Nocturne",
    ):
        assert by_title[unpriced_title].price is None, (
            unpriced_title,
            by_title[unpriced_title].price,
        )


@pytest.mark.asyncio
async def test_twelve_page_coverage_reads_gallery_books_shop_before_blog_archives() -> None:
    """Mutation check #3 guard: gallery, books, shop, and about pages beat blog/tag archives."""
    from src.utils.sitemap import prioritize_child_sitemaps, select_profile_pages

    ordered_sitemaps = prioritize_child_sitemaps(
        [
            "https://shop.test/sitemap_articles_1.xml",
            "https://shop.test/wp-sitemap-taxonomies-category-1.xml",
            "https://shop.test/sitemap_blogs_1.xml",
            "https://shop.test/sitemap_pages_1.xml",
            "https://shop.test/sitemap_products_1.xml",
        ]
    )
    assert ordered_sitemaps[0].endswith("sitemap_products_1.xml"), ordered_sitemaps
    assert ordered_sitemaps[1].endswith("sitemap_pages_1.xml"), ordered_sitemaps
    assert ordered_sitemaps.index("https://shop.test/sitemap_articles_1.xml") > 1

    # 14 blog/tag/date URLs listed before gallery/books/shop/about must NOT crowd them out.
    candidates = [(f"https://maker.test/blog/post-{i}", "blogs") for i in range(1, 13)] + [
        ("https://maker.test/tag/ceramics", "other"),
        ("https://maker.test/2021/news", "other"),
        ("https://maker.test/about", "pages"),
        ("https://maker.test/gallery", "other"),
        ("https://maker.test/books", "products"),
        ("https://maker.test/shop", "collections"),
    ]
    picked = [
        u for u, _b, _ab in select_profile_pages(candidates, primary_url="https://maker.test/")
    ]
    assert len(picked) == 11  # 12-page cap minus root
    for must_have in (
        "https://maker.test/about",
        "https://maker.test/gallery",
        "https://maker.test/books",
        "https://maker.test/shop",
    ):
        assert must_have in picked[:4], picked

    # End-to-end scan on static_gallery (sitemap puts 14 blog/tag URLs ahead of /gallery & /prints).
    result = await _scan_fixture("static_gallery", "https://sunlit-studio.test/")
    assert len(result.source_urls) <= 12
    assert "https://sunlit-studio.test/gallery" in result.source_urls
    assert "https://sunlit-studio.test/prints" in result.source_urls


@pytest.mark.asyncio
async def test_plain_author_without_book_json_ld_extracts_books_retailers_and_static_bio() -> None:
    """Author site with zero Book JSON-LD still yields Your books, retailer links & static bio."""
    result = await _scan_fixture("plain_author", "https://nora-alvarez-writes.test/")
    assert not result.blocked
    assert result.creator_kind == "books"

    payload = build_profile_payload(
        entries=result.proposed_entries,
        business_name=result.business_name,
        business_type=result.business_type,
        creator_kind=result.creator_kind,
        website_url=result.primary_url,
        profile_meta={"signals": result.signals},
    )
    sell = _card_by_id(payload, "what_you_sell")
    assert sell["title"] == "Your books"
    by_title = {e["title"]: e for e in sell["entries"]}
    assert {
        "The Salt Ledger",
        "Paper Harbors",
        "Winter Correspondence",
        "Lantern Road",
    }.issubset(set(by_title))
    for entry in sell["entries"]:
        assert entry["key"].startswith("books.")
        assert entry["image"] and entry["image"].startswith("https://nora-alvarez-writes.test/")
    assert by_title["The Salt Ledger"]["price"] == "$24"
    assert by_title["Paper Harbors"]["price"] is None
    assert by_title["Winter Correspondence"]["price"] is None
    assert "bookshop.org" in by_title["The Salt Ledger"]["url"]
    assert "goodreads.com/book/" in by_title["Paper Harbors"]["url"]
    assert "amazon.com/dp/" in by_title["Winter Correspondence"]["url"]

    # Goodreads /quotes/ link is ignored; static <div class="paragraph"> bio is extracted.
    where_keys = {e["key"] for e in _card_by_id(payload, "where_you_sell")["entries"]}
    assert "channels.goodreads" not in where_keys
    about = _card_by_id(payload, "what_makes_you_different")
    assert len(about["entries"]) == 1
    assert "maritime memory" in about["entries"][0]["value"]


@pytest.mark.asyncio
async def test_coach_service_headings_and_consult_cta_outweigh_collection_urls() -> None:
    """Mutation check #4 guard: service headings + booking CTA beat stray collection URLs."""
    from src.services.seller_profile import guess_business_kind

    result = await _scan_fixture("coach_collections", "https://harbor-coaching.test/")
    assert not result.blocked
    assert result.creator_kind == "services"
    assert result.kind_reason is not None
    assert (
        "Book a consult" in result.kind_reason["text"] or "Coaching" in result.kind_reason["text"]
    )

    # Direct check: collection URLs in discovered_items must NOT outweigh service headings.
    kind, reason = guess_business_kind(
        discovered_items=[
            {"url": "https://coach.test/collections/a", "title": "A", "bucket": "collections"},
            {"url": "https://coach.test/collections/b", "title": "B", "bucket": "collections"},
            {"url": "https://coach.test/collections/c", "title": "C", "bucket": "collections"},
            {"url": "https://coach.test/collections/d", "title": "D", "bucket": "collections"},
        ],
        social_links=[],
        policy_links=[],
        contact_links=[{"kind": "booking", "label": "Book a consult", "url": "https://cal.com/x"}],
        page_headings=[("https://coach.test/", "other", [(2, "1:1 Executive Coaching")])],
        cta_counts={
            "book a consult": {"text": "Book a consult", "url": "https://cal.com/x", "pages": 2}
        },
        root_title="Harbor Coaching",
        has_cart=True,
        case_study_pages=[],
        fallback_url="https://coach.test/",
    )
    assert kind == "services", (kind, reason)
    assert reason is not None

    # Seller's own pick always wins over the guess.
    chosen = await _scan_fixture(
        "coach_collections", "https://harbor-coaching.test/", creator_kind="art"
    )
    assert chosen.creator_kind == "art"
    assert chosen.kind_reason is None


def test_about_story_skips_notification_bar_and_falls_back_to_meta_description() -> None:
    """Notification/announcement bars are site chrome, never a seller's About story."""
    html_doc = """
    <html>
      <head>
        <title>About Us | Kiln &amp; Coast</title>
        <meta name="description" content="Kiln &amp; Coast throws stoneware tableware in small batches on the Oregon coast.">
      </head>
      <body>
        <div class="notification-bar">
          <p>Holiday order cutoff is Friday at noon for December delivery.</p>
        </div>
        <header><nav><a href="/shop">Shop</a></nav>
    """
    meta = extract_page_metadata(html_doc, page_url="https://kiln-coast.test/pages/about")
    assert meta.story_excerpt == (
        "Kiln & Coast throws stoneware tableware in small batches on the Oregon coast."
    )
