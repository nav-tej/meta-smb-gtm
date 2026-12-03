"""Offline unit & API contract tests for the Setup Research Run and Explee Parity Phase 1 (1-5).

Covers:
1. Run API: POST /api/v1/setup/runs with Idempotency-Key, GET /api/v1/setup/runs/{id} progress/ETA,
   resumability, single-claim ownership isolation, blocked hosts, and 3-question no-website flow.
2. One-sentence description: POST /api/v1/setup/describe deterministic parsing + refinement flag.
3. Fit criteria: verified free crawl of similar businesses scored 0-5 on 3 criteria with reasons.
4. Audiences as campaigns: brief, channel, cadence, playbook cell, first post + 3 variants with
   5-field lineage tags, week approval, <= 2 Muse calls, <= $0.25 cost, Fix survives re-run, and
   dismissed entries never appear in posts.
5. "What's next" state machine per audience (needs_account, needs_photo, out_of_runs,
   needs_approval, post_due, waiting_for_result).
6. Batch accept: POST /api/v1/profile/accept.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.api.main import app
from src.config import get_settings
from src.models.seller import SellerMemoryEntry
from src.services import setup_research, setup_run_store
from src.services.accounts import AccountSession

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "profile_sites"


def _fixture_transport(site_map: dict[str, Path], extra_html: dict[str, str] | None = None):
    """Build an offline httpx.MockTransport serving local fixture directories by hostname."""
    extras = extra_html or {}

    def handler(request: httpx.Request) -> httpx.Response:
        host = (request.url.host or "").lower()
        path = request.url.path or "/"
        key = f"{host}{path}"
        if key in extras:
            return httpx.Response(200, text=extras[key], headers={"content-type": "text/html"})
        if host == "robots-blocked.test":
            if path == "/robots.txt":
                return httpx.Response(
                    200, text="User-agent: *\nDisallow: /\n", headers={"content-type": "text/plain"}
                )
            return httpx.Response(200, text="<html><title>Blocked</title></html>")
        if host == "dead-site.test":
            return httpx.Response(503, text="unavailable")

        folder = site_map.get(host)
        if folder is None:
            return httpx.Response(404, text="not found")
        if path == "/robots.txt":
            return httpx.Response(
                200, text="User-agent: *\nAllow: /\n", headers={"content-type": "text/plain"}
            )
        rel = "index.html" if path in {"", "/"} else path.lstrip("/")
        target = folder / rel
        if not target.is_file() and (folder / f"{rel}.html").is_file():
            target = folder / f"{rel}.html"
        if not target.is_file():
            return httpx.Response(404, text="missing")
        ctype = "application/xml" if target.suffix == ".xml" else "text/html"
        return httpx.Response(
            200, text=target.read_text(encoding="utf-8"), headers={"content-type": ctype}
        )

    return httpx.MockTransport(handler)


async def _public_resolver(_host: str) -> list[str]:
    return ["93.184.216.34"]


class _FakeMetaClient:
    """Offline mock MetaClient counting calls and returning structured LLM outputs."""

    def __init__(self, *, kind: str = "services") -> None:
        self.kind = kind
        self.calls: list[str] = []

    async def chat_structured(
        self,
        *,
        messages: list[dict[str, Any]],
        response_model: type[Any],
        max_output_tokens: int = 1200,
    ) -> Any:
        name = response_model.__name__
        self.calls.append(name)
        if name == "_MarketResearchLLMOutput":
            if self.kind == "services":
                return response_model.model_validate(
                    {
                        "offer_title": "Fractional VP Marketing & GTM Systems",
                        "offer_bullets": [
                            {
                                "text": "Fractional VP Marketing + RevOps for scaling B2B SaaS",
                                "source_url": "https://ridgeline-advisory.test/services",
                            },
                            {
                                "text": "Book a GTM audit as the clear entry step",
                                "source_url": "https://ridgeline-advisory.test/",
                            },
                            {
                                "text": "Invented citation should become a guess",
                                "source_url": "https://made-up-domain.invalid/fake",
                            },
                        ],
                        "how_buyers_search": [
                            "fractional vp marketing b2b saas",
                            "revops system build consultant",
                            "b2b gtm audit",
                        ],
                        "similar_candidates": [
                            {
                                "name": "Peer Growth Advisory",
                                "url": "https://peer-advisory.test",
                                "reason": "B2B SaaS GTM and RevOps consulting",
                            },
                            {
                                "name": "Blocked Robots Co",
                                "url": "https://robots-blocked.test",
                                "reason": "Disallowed by robots.txt",
                            },
                            {
                                "name": "Blocked Etsy Shop",
                                "url": "https://www.etsy.com/shop/example",
                                "reason": "Blocked host",
                            },
                            {
                                "name": "Self Domain",
                                "url": "https://ridgeline-advisory.test",
                                "reason": "Own domain must be excluded",
                            },
                            {
                                "name": "Dead Site",
                                "url": "https://dead-site.test",
                                "reason": "Unreachable",
                            },
                        ],
                        "audiences": [
                            {
                                "name": "B2B SaaS founders scaling past $10M ARR",
                                "brief": "Weekly LinkedIn breakdowns on RevOps and GTM audits.",
                                "what_to_make": "One bottleneck breakdown tied to GTM audits",
                                "why_they_buy": "Need senior GTM help without a 6-month search",
                                "fit_signs": [
                                    "Hiring first marketing ops lead",
                                    "Pipeline stalled despite traffic",
                                    "Looking for a GTM audit",
                                ],
                                "example_types": ["Series A/B SaaS founders", "CROs"],
                                "channel": "linkedin",
                                "cadence": "2 posts a week · Tue & Thu",
                                "due_day": "Thursday",
                                "source_url": "https://ridgeline-advisory.test/",
                            },
                            {
                                "name": "Heads of Marketing rebuilding RevOps",
                                "brief": "Practical systems notes leading to System build.",
                                "what_to_make": "Myth vs reality posts on attribution and routing",
                                "why_they_buy": "Want clean CRM handoffs across sales & marketing",
                                "fit_signs": [
                                    "Downloads outbound playbooks",
                                    "Migrating CRM tools",
                                    "Comparing fractional vs agency",
                                ],
                                "example_types": ["VPs of Marketing", "Growth leads"],
                                "channel": "linkedin",
                                "cadence": "1 post a week · Wed",
                                "due_day": "Wednesday",
                                "source_url": None,
                            },
                            {
                                "name": "Regional B2B leadership teams",
                                "brief": "Direct advisory overview on Google Business.",
                                "what_to_make": "Clear advisory service update with booking button",
                                "why_they_buy": "Prefer direct local referrals and proof",
                                "fit_signs": [
                                    "Searches fractional CMO locally",
                                    "Checks case studies",
                                    "Books intro audits",
                                ],
                                "example_types": ["Regional B2B firms"],
                                "channel": "google_business",
                                "cadence": "1 update a week · Fri",
                                "due_day": "Friday",
                                "source_url": None,
                            },
                        ],
                    }
                )
            return response_model.model_validate(
                {
                    "offer_title": "Original Paintings & Archival Prints",
                    "offer_bullets": [
                        {
                            "text": "Handcrafted archival art prints with clear pricing",
                            "source_url": "https://cedar-ridge-prints.test/",
                        }
                    ],
                    "how_buyers_search": ["spiritual art prints", "meaningful housewarming gift"],
                    "similar_candidates": [
                        {
                            "name": "Canvas & Hearth Studio",
                            "url": "https://peer-art.test",
                            "reason": "Archival art prints and room styling",
                        }
                    ],
                    "audiences": [
                        {
                            "name": "Families gifting for Gurpurab and housewarmings",
                            "brief": "Styled room photos with print size and price.",
                            "what_to_make": "Warm room scene showing the framed print",
                            "why_they_buy": "Want meaningful heirloom gifts for family homes",
                            "fit_signs": [
                                "Shops ahead of family occasions",
                                "Saves room decor ideas",
                                "Values artist story",
                            ],
                            "example_types": ["Family gift shoppers", "New homeowners"],
                            "channel": "instagram",
                            "cadence": "2 posts a week · Tue & Thu",
                            "due_day": "Thursday",
                            "source_url": "https://cedar-ridge-prints.test/",
                        },
                        {
                            "name": "Home decor collectors",
                            "brief": "Pinterest room ideas linking directly to the print page.",
                            "what_to_make": "Detail shot + framing ideas",
                            "why_they_buy": "Looking for serene centerpiece art",
                            "fit_signs": [
                                "Pins living room art",
                                "Checks print dimensions",
                                "Buys sets",
                            ],
                            "example_types": ["Interior-minded buyers"],
                            "channel": "pinterest",
                            "cadence": "2 pins a week · Mon & Thu",
                            "due_day": "Thursday",
                            "source_url": None,
                        },
                        {
                            "name": "Community & cultural organizations",
                            "brief": "Studio process posts inviting commission inquiries.",
                            "what_to_make": "Close-up brushwork and story behind the piece",
                            "why_they_buy": "Commission large originals for shared spaces",
                            "fit_signs": [
                                "Follows cultural artists",
                                "Asks about large sizes",
                                "Shares work",
                            ],
                            "example_types": ["Community committees", "Heritage schools"],
                            "channel": "instagram",
                            "cadence": "1 post a week · Sat",
                            "due_day": "Saturday",
                            "source_url": None,
                        },
                    ],
                }
            )
        if name == "_FirstPostsLLMOutput":
            user_text = messages[-1]["content"]
            payload = json.loads(
                user_text.split("<untrusted_seller_data>\n", 1)[1].split(
                    "\n</untrusted_seller_data>", 1
                )[0]
            )
            offer_title = payload["offer"]["title"]
            structs = payload["requested_structures"]
            return response_model.model_validate(
                {
                    "variants": [
                        {
                            "structure_id": structs[0]["structure_id"],
                            "hook": f"{offer_title}: where most teams get stuck first.",
                            "caption": (
                                f"{offer_title} solves the core bottleneck cleanly for buyers."
                            ),
                            "cta": payload["playbook_cell"]["ctas"][0],
                        },
                        {
                            "structure_id": structs[1]["structure_id"],
                            "hook": f"A myth about {offer_title} and what works instead.",
                            "caption": (
                                f"What we actually see delivering results with {offer_title}."
                            ),
                            "cta": payload["playbook_cell"]["ctas"][0],
                        },
                        {
                            "structure_id": structs[2]["structure_id"],
                            "hook": f"Quick question about {offer_title}:",
                            "caption": f"How are you approaching {offer_title} this quarter?",
                            "cta": payload["playbook_cell"]["ctas"][-1],
                        },
                    ]
                }
            )
        raise AssertionError(f"Unexpected model {name}")


@pytest.fixture
def isolated_runs_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    runs_dir = tmp_path / "setup_runs"
    monkeypatch.setenv("SETUP_RUNS_DIR", str(runs_dir))
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("META_MODEL_API_KEY", "")
    monkeypatch.setenv("DEMO_KEY", "")
    get_settings.cache_clear()
    yield runs_dir
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Parity Item 2: One-sentence description -> editable structured profile
# ---------------------------------------------------------------------------


def test_describe_business_sentence_art_services_and_ambiguous(isolated_runs_env: Path) -> None:
    client = TestClient(app)

    art_resp = client.post(
        "/api/v1/setup/describe",
        json={
            "sentence": (
                "I paint Sikh spiritual art prints ($45 to $140) for families gifting for "
                "Gurpurab and housewarmings in San Jose on Instagram."
            )
        },
    )
    assert art_resp.status_code == 200
    art_data = art_resp.json()
    assert art_data["runs_used"] == 0
    assert art_data["muse_calls_used"] == 0
    p = art_data["profile"]
    assert p["creator_kind"] == "art"
    assert p["business_type"] == "products"
    assert p["price_range"] == "$45 to $140"
    assert p["location"] == "San Jose"
    assert "instagram" in p["channels"]
    assert len(p["audiences"]) >= 1
    assert p["deterministic"] is True
    assert p["needs_muse_refinement"] is False

    svc_resp = client.post(
        "/api/v1/setup/describe",
        json={
            "sentence": "Fractional VP Marketing and GTM audits for B2B SaaS founders on LinkedIn."
        },
    )
    assert svc_resp.status_code == 200
    sp = svc_resp.json()["profile"]
    assert sp["creator_kind"] == "services"
    assert sp["goal"] == "leads"
    assert "linkedin" in sp["channels"]
    assert any("saas" in a["name"].lower() for a in sp["audiences"])

    vague_resp = client.post(
        "/api/v1/setup/describe",
        json={"sentence": "We help people"},
    )
    assert vague_resp.status_code == 200
    vp = vague_resp.json()["profile"]
    assert vp["needs_muse_refinement"] is True
    assert vp["price_range"] is None
    assert vp["location"] is None


# ---------------------------------------------------------------------------
# Parity Item 5: Deterministic "what's next" state machine per audience
# ---------------------------------------------------------------------------


def test_whats_next_state_machine_covers_all_parity_states() -> None:
    s1 = setup_research.compute_audience_whats_next(
        audience_id="aud-1",
        channel="instagram",
        due_day="Thursday",
        authenticated=False,
        has_photo=False,
        runs_remaining=3,
        has_drafts=False,
        week_approved=False,
        any_posted=False,
    )
    assert s1.state == "needs_account"
    assert s1.blocking_reason

    s2 = setup_research.compute_audience_whats_next(
        audience_id="aud-1",
        channel="instagram",
        due_day="Thursday",
        authenticated=True,
        has_photo=False,
        runs_remaining=3,
        has_drafts=True,
        week_approved=False,
        any_posted=False,
    )
    assert s2.state == "needs_photo"
    assert s2.label == "Needs a photo"
    assert "add_photo" in s2.allowed_actions

    s3 = setup_research.compute_audience_whats_next(
        audience_id="aud-1",
        channel="linkedin",
        due_day="Thursday",
        authenticated=True,
        has_photo=False,
        runs_remaining=0,
        has_drafts=False,
        week_approved=False,
        any_posted=False,
    )
    assert s3.state == "out_of_runs"
    assert s3.label == "Out of runs"

    s4 = setup_research.compute_audience_whats_next(
        audience_id="aud-1",
        channel="linkedin",
        due_day="Thursday",
        authenticated=True,
        has_photo=False,
        runs_remaining=3,
        has_drafts=True,
        week_approved=False,
        any_posted=False,
    )
    assert s4.state == "needs_approval"
    assert "approve_week" in s4.allowed_actions

    s5 = setup_research.compute_audience_whats_next(
        audience_id="aud-1",
        channel="linkedin",
        due_day="Thursday",
        authenticated=True,
        has_photo=False,
        runs_remaining=3,
        has_drafts=True,
        week_approved=True,
        any_posted=False,
    )
    assert s5.state == "post_due"
    assert s5.label == "Post due Thursday"
    assert "copy_post" in s5.allowed_actions

    s6 = setup_research.compute_audience_whats_next(
        audience_id="aud-1",
        channel="linkedin",
        due_day="Thursday",
        authenticated=True,
        has_photo=False,
        runs_remaining=3,
        has_drafts=True,
        week_approved=True,
        any_posted=True,
    )
    assert s6.state == "waiting_for_result"
    assert s6.label == "Log how it did"
    assert s6.next_action_href == "/progress"


# ---------------------------------------------------------------------------
# Full 4-step pipeline: services fixture + art fixture + fit scores + cost cap + Fix survival
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_services_research_run_full_loop_fit_scores_fixes_and_cap(
    isolated_runs_env: Path,
) -> None:
    transport = _fixture_transport(
        {"ridgeline-advisory.test": FIXTURES_DIR / "fractional_services"},
        extra_html={
            "peer-advisory.test/": (
                "<html><head><title>Peer Advisory | Fractional VP Marketing & RevOps</title>"
                '<meta name="description" content="B2B SaaS GTM audits and RevOps system build '
                'for scaling SaaS founders.">'
                "</head><body><h1>Fractional VP Marketing & GTM Systems</h1>"
                '<a href="https://linkedin.com/company/peer-advisory">LinkedIn</a>'
                "</body></html>"
            ),
            "peer-advisory.test/robots.txt": "User-agent: *\nAllow: /\n",
        },
    )
    fake_meta = _FakeMetaClient(kind="services")

    async with httpx.AsyncClient(transport=transport) as http:
        run = setup_research.create_new_run(
            website_url="https://ridgeline-advisory.test",
            creator_kind="services",
            idempotency_key="svc-idem-1",
            owner_id="user-svc-1",
            runs_remaining=3,
        )
        setup_run_store.save_run(run)

        # Step 1: Free deterministic reading of services site
        run = await setup_research.run_step_site(
            run, authenticated=True, http_client=http, resolver=_public_resolver
        )
        assert run.site_card is not None
        assert run.site_card.business_name == "Ridgeline Advisory"
        assert run.site_card.main_offer and "growth audit" in run.site_card.main_offer["text"]
        assert len(run.site_card.offers) >= 3
        assert run.muse_calls_used == 0
        assert run.cost_usd == 0.0
        assert run.progress_pct == 25

        # Seller fixes business name and dismisses the top offer BEFORE Step 2 & re-run
        dismissed_offer = run.site_card.offers[0]
        dismissed_title = dismissed_offer["title"]
        run = setup_research.apply_card_fix(
            run,
            target_id="site",
            target_kind="site",
            action="fix",
            fields={"business_name": "n+alpha Growth Advisory"},
            authenticated=True,
        )
        run = setup_research.apply_card_fix(
            run,
            target_id=dismissed_offer["id"],
            target_kind="item",
            action="dismiss",
            authenticated=True,
        )

        # Re-run Step 1: Fix MUST survive and dismissed item stays dismissed!
        run = await setup_research.run_step_site(
            run, authenticated=True, http_client=http, resolver=_public_resolver
        )
        assert run.site_card.business_name == "n+alpha Growth Advisory"
        active_titles = [o["title"] for o in run.site_card.offers if o.get("status") != "dismissed"]
        assert dismissed_title not in active_titles

        # Steps 2 & 3: Call 1 + free crawl verification & 3 fit scores (0-5)
        run = await setup_research.run_step_market(
            run,
            authenticated=True,
            client=fake_meta,  # type: ignore[arg-type]
            http_client=http,
            resolver=_public_resolver,
        )
        assert run.muse_calls_used == 1
        assert run.cost_usd <= 0.25
        assert run.offer_card is not None
        # Invented citation must have been stripped and marked is_guess=True
        fake_bullet = next(b for b in run.offer_card.bullets if "Invented citation" in b.text)
        assert fake_bullet.source_url is None
        assert fake_bullet.is_guess is True

        # Only verified live non-blocked non-self similar site kept, scored 0-5 on 3 criteria
        assert len(run.similar_businesses) == 1
        peer = run.similar_businesses[0]
        assert peer.domain == "peer-advisory.test"
        assert peer.verified is True
        assert len(peer.fit_scores) == 3
        for fs in peer.fit_scores:
            assert 0 <= fs.score <= 5
            assert fs.reason.strip()
        assert 0.0 <= peer.overall_fit_score <= 5.0

        # Audiences as campaigns with playbook cell and whats_next
        assert len(run.audiences) == 3
        top_aud = run.audiences[0]
        assert top_aud.channel == "linkedin"
        assert top_aud.playbook_cell["id"] == "linkedin.post.leads"
        assert top_aud.cadence

        # Also dismiss the current top offer right before Step 4 (without re-running Step 1)
        second_dismissed = run.site_card.offers[0]
        second_dismissed_title = second_dismissed["title"]
        run = setup_research.apply_card_fix(
            run,
            target_id=second_dismissed["id"],
            target_kind="item",
            action="dismiss",
            authenticated=True,
        )
        active_titles = [o["title"] for o in run.site_card.offers if o.get("status") != "dismissed"]
        assert second_dismissed_title not in active_titles

        # Step 4: Call 2 -> first post + 3 variants with 5-field lineage tags
        run = await setup_research.run_step_posts(
            run,
            authenticated=True,
            client=fake_meta,  # type: ignore[arg-type]
        )
        assert run.muse_calls_used == 2
        assert run.cost_usd <= 0.25
        assert run.progress_pct == 100
        assert len(run.first_posts) == 3
        assert run.audiences[0].first_post is not None
        assert len(run.audiences[0].variants) == 3
        for draft in run.audiences[0].variants:
            # First post must be about a real service, NEVER any dismissed item!
            assert draft.offer_ref in active_titles
            assert dismissed_title not in draft.offer_ref
            assert dismissed_title not in draft.caption
            assert second_dismissed_title not in draft.offer_ref
            assert second_dismissed_title not in draft.caption
            assert "linkedin.post.leads" in draft.why_this_post
            assert set(draft.lineage_tag.keys()) == {
                "playbook_version",
                "prompt_version",
                "cell_id",
                "variant_id",
                "model_id",
            }
            assert draft.lineage_tag["cell_id"] == "linkedin.post.leads"

        # Strict 2-call ceiling: forcing another Step 4 call MUST NOT invoke a 3rd Muse call!
        calls_before = len(fake_meta.calls)
        run = await setup_research.run_step_posts(
            run,
            authenticated=True,
            force=True,
            client=fake_meta,  # type: ignore[arg-type]
        )
        assert len(fake_meta.calls) == calls_before == 2
        assert run.muse_calls_used == 2

        # Approve this week -> whats_next flips to "Post due Thursday" + workspace sync
        run = setup_research.approve_audience_week(run)
        assert run.audiences[0].week_approved is True
        assert run.audiences[0].whats_next.state == "post_due"
        assert run.audiences[0].whats_next.label == "Post due Thursday"

        ws_doc = setup_research.apply_run_to_workspace_doc(run, {}, complete_onboarding=True)
        assert ws_doc["onboarding"]["completed"] is True
        assert ws_doc["onboarding"]["business_name"] == "n+alpha Growth Advisory"
        assert ws_doc["onboarding"]["creator_kind"] == "services"
        assert len(ws_doc["preferences"]["audience_campaigns"]) == 3
        assert any(e.get("source") == "setup_run" for e in ws_doc["preferences"]["memory_entries"])


@pytest.mark.asyncio
async def test_art_shop_research_run_uses_own_photo_and_instagram_cell(
    isolated_runs_env: Path,
) -> None:
    transport = _fixture_transport(
        {"cedar-ridge-prints.test": FIXTURES_DIR / "art_shop"},
        extra_html={
            "peer-art.test/": (
                "<html><head><title>Canvas & Hearth | Fine Art Prints</title>"
                '<meta name="description" content="Original paintings and archival art prints '
                '$45 to $120 for warm homes.">'
                "</head><body><h1>Archival Art Prints</h1>"
                '<a href="https://instagram.com/canvashearth">Instagram</a></body></html>'
            ),
            "peer-art.test/robots.txt": "User-agent: *\nAllow: /\n",
        },
    )
    fake_meta = _FakeMetaClient(kind="art")

    async with httpx.AsyncClient(transport=transport) as http:
        run = setup_research.create_new_run(
            website_url="https://cedar-ridge-prints.test",
            creator_kind="art",
            owner_id="user-art-1",
            runs_remaining=3,
        )
        setup_run_store.save_run(run)
        run = await setup_research.run_step_site(
            run, authenticated=True, http_client=http, resolver=_public_resolver
        )
        assert run.site_card is not None
        assert len(run.site_card.offers) >= 1

        run = await setup_research.run_step_market(
            run,
            authenticated=True,
            client=fake_meta,  # type: ignore[arg-type]
            http_client=http,
            resolver=_public_resolver,
        )
        assert len(run.similar_businesses) == 1
        assert run.similar_businesses[0].fit_scores[0].score >= 2
        assert run.audiences[0].playbook_cell["id"] == "instagram.feed.sales"

        run = await setup_research.run_step_posts(
            run,
            authenticated=True,
            client=fake_meta,  # type: ignore[arg-type]
        )
        assert len(run.first_posts) == 3
        struct_ids = [v.structure_id for v in run.first_posts]
        assert struct_ids == ["scene-detail-cta", "story-proof-cta", "gift-idea-cta"]


# ---------------------------------------------------------------------------
# HTTP Run API: Idempotency key, single-claim ownership, blocked hosts, batch accept
# ---------------------------------------------------------------------------


def test_run_api_idempotency_claim_isolation_and_blocked_hosts(
    monkeypatch: pytest.MonkeyPatch, isolated_runs_env: Path
) -> None:
    stores: dict[str, dict[str, Any]] = {
        "acct-a": {"version": 1, "document": {}},
        "acct-b": {"version": 1, "document": {}},
    }
    users = {
        "acct-a": AccountSession(
            user_id="acct-a",
            email="a@example.test",
            email_verified=True,
            access_token="t-a",
            session_id=None,
        ),
        "acct-b": AccountSession(
            user_id="acct-b",
            email="b@example.test",
            email_verified=True,
            access_token="t-b",
            session_id=None,
        ),
    }

    async def fake_resolve(request: Any, _response: Any = None, require_verified: bool = False):
        uid = request.headers.get("x-test-user")
        if uid in users:
            return users[uid]
        if require_verified:
            raise HTTPException(401, "Sign in required.")
        return None

    async def fake_load(account: AccountSession) -> dict[str, Any]:
        return json.loads(json.dumps(stores[account.user_id]))

    async def fake_save(
        account: AccountSession, doc: dict[str, Any], **_kwargs: Any
    ) -> dict[str, Any]:
        slot = stores[account.user_id]
        slot["document"] = json.loads(json.dumps(doc))
        slot["version"] += 1
        return json.loads(json.dumps(slot))

    async def fake_snapshot(account: AccountSession | None) -> dict[str, Any]:
        if account is None:
            return {"configured": True, "user": None}
        return {"configured": True, "user": {"id": account.user_id}, "usage": {"remaining": 3}}

    for mod_path in ("src.api.setup_runs", "src.api.profile"):
        monkeypatch.setattr(f"{mod_path}.resolve_account", fake_resolve)
        if mod_path == "src.api.setup_runs":
            monkeypatch.setattr(f"{mod_path}.load_workspace", fake_load)
            monkeypatch.setattr(f"{mod_path}.save_workspace", fake_save)
            monkeypatch.setattr(f"{mod_path}.snapshot", fake_snapshot)
        else:
            monkeypatch.setattr(f"{mod_path}.save_workspace", fake_save)

    client = TestClient(app)

    # 1. Guest starts run via 3-question no-website flow with an Idempotency-Key
    r1 = client.post(
        "/api/v1/setup/runs",
        headers={"Idempotency-Key": "idem-guest-123"},
        json={
            "no_website_answers": {
                "business_name": "Cedar Kiln Studio",
                "what_you_make": "Handmade stoneware mugs ($42)",
                "who_its_for": "Coffee lovers and gift shoppers",
                "creator_kind": "art",
            }
        },
    )
    assert r1.status_code == 200
    d1 = r1.json()
    run_id = d1["run_id"]
    assert d1["idempotent_replay"] is False
    assert d1["progress_pct"] == 25
    assert d1["status"] == "needs_account"

    # Duplicate click with same Idempotency-Key returns exact same run_id!
    r2 = client.post(
        "/api/v1/setup/runs",
        headers={"Idempotency-Key": "idem-guest-123"},
        json={
            "no_website_answers": {
                "business_name": "Cedar Kiln Studio",
                "what_you_make": "Handmade stoneware mugs ($42)",
                "who_its_for": "Coffee lovers and gift shoppers",
                "creator_kind": "art",
            }
        },
    )
    assert r2.status_code == 200
    assert r2.json()["run_id"] == run_id
    assert r2.json()["idempotent_replay"] is True

    # 2. Guest cannot call paid Step 2 (/steps/market) -> 401
    r_unauth = client.post(f"/api/v1/setup/runs/{run_id}/steps/market", json={})
    assert r_unauth.status_code == 401

    # 3. Account A claims the guest run; Account B is blocked with 403!
    r_claim = client.post(
        f"/api/v1/setup/runs/{run_id}/claim",
        headers={"x-test-user": "acct-a", "X-Muse-Owner": "acct-a"},
    )
    assert r_claim.status_code == 200
    assert r_claim.json()["owner_id"] == "acct-a"

    r_other_claim = client.post(
        f"/api/v1/setup/runs/{run_id}/claim",
        headers={"x-test-user": "acct-b", "X-Muse-Owner": "acct-b"},
    )
    assert r_other_claim.status_code == 403

    r_other_get = client.get(
        f"/api/v1/setup/runs/{run_id}",
        headers={"x-test-user": "acct-b", "X-Muse-Owner": "acct-b"},
    )
    assert r_other_get.status_code == 403

    # 4. Unknown run_id returns 404 with plain note
    r_missing = client.get("/api/v1/setup/runs/nonexistent_run_token_123456")
    assert r_missing.status_code == 404

    # 5. Blocked hosts (Etsy, Instagram, Amazon) are never crawled
    for blocked_url in (
        "https://www.etsy.com/shop/MyArtShop",
        "https://instagram.com/myartshop",
        "https://www.amazon.com/dp/B001",
    ):
        rb = client.post("/api/v1/setup/runs", json={"website_url": blocked_url})
        assert rb.status_code == 200
        assert rb.json()["cards"]["site"]["blocked"] is True
        assert rb.json()["cards"]["site"]["pages_read"] == 0

    # 6. Account A completes Steps 2-4 + approve-week via API
    r_mkt = client.post(
        f"/api/v1/setup/runs/{run_id}/steps/market",
        headers={"x-test-user": "acct-a", "X-Muse-Owner": "acct-a"},
        json={},
    )
    assert r_mkt.status_code == 200
    assert len(r_mkt.json()["audiences"]) >= 3

    r_posts = client.post(
        f"/api/v1/setup/runs/{run_id}/steps/posts",
        headers={"x-test-user": "acct-a", "X-Muse-Owner": "acct-a"},
        json={},
    )
    assert r_posts.status_code == 200
    posts_data = r_posts.json()
    assert len(posts_data["first_posts"]) == 3
    first_post_id = posts_data["first_posts"][0]["id"]

    r_appr = client.post(
        f"/api/v1/setup/runs/{run_id}/approve-week",
        headers={"x-test-user": "acct-a", "X-Muse-Owner": "acct-a"},
        json={},
    )
    assert r_appr.status_code == 200
    assert r_appr.json()["approved"] is True
    assert stores["acct-a"]["document"]["onboarding"]["completed"] is True

    r_posted = client.post(
        f"/api/v1/setup/runs/{run_id}/posts/{first_post_id}/posted",
        headers={"x-test-user": "acct-a", "X-Muse-Owner": "acct-a"},
        json={},
    )
    assert r_posted.status_code == 200
    assert r_posted.json()["audiences"][0]["whats_next"]["state"] == "waiting_for_result"


def test_profile_batch_accept_endpoint(
    monkeypatch: pytest.MonkeyPatch, isolated_runs_env: Path
) -> None:
    account = AccountSession(
        user_id="acct-batch",
        email="batch@example.test",
        email_verified=True,
        access_token="tok",
        session_id=None,
    )
    ws_store: dict[str, Any] = {
        "version": 2,
        "document": {
            "onboarding": {"business_name": "Batch Studio", "creator_kind": "art"},
            "preferences": {
                "memory_entries": [
                    SellerMemoryEntry(
                        id="e-1", key="offer.item.1", label="Item 1", value="Mug", status="proposed"
                    ).model_dump(mode="json"),
                    SellerMemoryEntry(
                        id="e-2",
                        key="offer.item.2",
                        label="Item 2",
                        value="Bowl",
                        status="proposed",
                    ).model_dump(mode="json"),
                    SellerMemoryEntry(
                        id="e-3",
                        key="offer.item.3",
                        label="Dismissed",
                        value="Old",
                        status="dismissed",
                    ).model_dump(mode="json"),
                ]
            },
        },
    }

    async def fake_resolve(_req: Any, _resp: Any = None, require_verified: bool = False):
        return account

    async def fake_load(_acct: AccountSession):
        return json.loads(json.dumps(ws_store))

    async def fake_save(_acct: AccountSession, doc: dict[str, Any], **_kw: Any):
        ws_store["document"] = json.loads(json.dumps(doc))
        ws_store["version"] += 1
        return json.loads(json.dumps(ws_store))

    monkeypatch.setattr("src.api.profile.resolve_account", fake_resolve)
    monkeypatch.setattr("src.api.seller_memory.load_workspace", fake_load)
    monkeypatch.setattr("src.api.profile.save_workspace", fake_save)

    client = TestClient(app)
    resp = client.post(
        "/api/v1/profile/accept",
        headers={"X-Muse-Owner": "acct-batch"},
        json={
            "accept_all_proposed": True,
            "expected_version": 2,
            "expected_owner": "acct-batch",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["accepted_count"] == 2
    assert set(body["accepted_ids"]) == {"e-1", "e-2"}
    # Dismissed entry stays dismissed
    stored_entries = ws_store["document"]["preferences"]["memory_entries"]
    assert next(e for e in stored_entries if e["id"] == "e-3")["status"] == "dismissed"
